# agy_token 父目录替换风险: 合规并发红态诊断

任务: `agy-default-sandbox-race-diagnosis` (用户已批准返工与 Q7=A/Q8=A). 角色: 独立诊断者, 不修产品代码.
诊断时间 (UTC): 2026-12-03T00:17:02Z ~ 00:18:30Z. 报告写入时仓库 `HEAD` 仍为 `37a6bf8ce851439372b18cff88987fc3394e9725`, 本任务只新增本文件, 未改 `CODE-REVIEW.md`, 未改功能测试, 未提交.
前次 `probe_dir_swap.py` 通过替换 `runtime.checked_path` 安排时序, 属内部替换, 该等级证据已作废, 本报告不引用其结论.

## 1. 结论摘要

**红态已合规复现**: 独立子进程真实并发地在隔离临时目录里 `rename` + `symlink` 翻转 `agy_token` 的叶目录; 在翻转期间, `runtime.agy_token` 仍**成功返回** `injected`/`updated`, 但本次唯一 payload 落在攻击者指定的另一临时目录, HOME 侧真实副本没有该次内容.
4 次翻转运行的命中: `5/600`, `4/600` (fresh 分支), `7/1000` (`leaks/iterations`), 均在 0.3 秒内完成; 对照运行 (攻击者不翻转) `600` 次 `0` 命中.
根因是已识别的代码风险: `checked_path` 只做一次软链检查, 之后写入按字符串路径重新解析父目录, 无 dirfd/`openat`/事后复检.

## 2. 环境

| 项 | 值 |
| --- | --- |
| 内核/架构 | `Linux 7.0.0-44-generic #44-Ubuntu SMP PREEMPT_DYNAMIC Fri Nov 6 02:38:04 UTC 2026 x86_64 GNU/Linux` |
| Python | 3.11.2 |
| CPU | 16 核 |
| 运行方式 | `uv run --no-project --offline python ...` (未装任何依赖) |
| 数据 | 假 token (`TOKEN-%08d`, 14 字节), 全部在 `/tmp/agy-race-diag/` 隔离目录 |
| 未做 | 不读真实认证文件, 不联网, 不建容器/netns, 不改系统配置, 不改作者代码, 未提升权限 |

## 3. 待测代码路径 (只读)

- `workflow/use-sandbox-worktree/scripts/agent_config/runtime.py:210` `checked_path(HOME, AGY_TOKEN_REL, create=True, owner=owner)`: 软链检查只发生这一次, 且在建目录之前.
- `runtime.py:217-218` 全新注入: `os.open(path, O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW, 0o600)` — `O_NOFOLLOW` 只作用于最后一个路径分量, **不保护父目录**.
- `runtime.py:233-234` 非更新模式直接返回 `exists`.
- `runtime.py:242-251` 指定更新: `tempfile.mkstemp(dir=path.parent)` + `os.replace(temporary, path)` — `path.parent` 与 `path` 都是字符串, 每次重新解析.
- 生产调用侧: `swt.py:1872` 以 `podman exec -i --user root <container_name> ... token [update]` 运行上述代码 (本次未在真容器验证, 见第 8 节).

## 4. 假设与判定 (先排序后验证, 单变量)

| 编号 | 可证伪假设 | 预测 | 判定 |
| --- | --- | --- | --- |
| H1 | `agy_token(overwrite=True)` 在 `checked_path` 通过后叶目录被换成软链时, 成功返回且内容写进攻击者目录, HOME 真实副本丢失 | 出现 `status=updated` 且 evil 收到该次 payload | **成立** (r2/r5, 共 10 次 updated 型命中) |
| H2 | 同一机制对 fresh 分支 (`overwrite=False`) 成立 | 出现 `status=injected` 且 evil 收到 payload | **成立** (r4 4 次, r2/r5 各 1 次) |
| H3 | 无需给内部函数注入 sleep/钩子, 仅外部并发翻转即可在有限迭代内命中 | 数百次迭代内 `leaks > 0` | **成立** (最慢 600 次内 4~5 次) |
| H4 | 假阳性排除: 同 harness 下攻击者不翻转时命中为 0 | 对照运行 `leaks=0` 且 `success=iterations` | **成立** (r3: 600/600 成功, 0 命中) |
| H5 | harness 自身可能缺陷: 若攻击者被对端 `mkdir` 挡住会停在错误分支, 命中为 0 | 早期版本应显示 `flips` 停滞 + 大量 `ENOTEMPTY`/`EEXIST` | **成立** (r1: 4000 次 0 命中, 攻击者 `flips=1757` 但 `errors=284190`; r1 的 0 命中是 harness 自缺陷, 已排除, 不作为"未复现") |

## 5. Harness 与合规性

脚本 (单文件, 一次性, 在系统临时目录, 不入库): `/tmp/agy-race-diag/agy_parent_swap_race.py`

- **victim (被诊断对象)**: 直接调用真实 `agent_config.runtime.agy_token(data, overwrite=...)`, 有界循环 `N` 次, 每次 payload 唯一 (`TOKEN-%08d`).
- **attacker (真实外部并发)**: 独立子进程紧循环, 用真实 `os.rename` / `os.symlink` / `os.unlink` 在 `home/.gemini/antigravity-cli` 的 **真目录** 与 **指向 `root/evil` 的软链** 之间翻转; 每次循环只做文件系统操作, 不与被测进程通信, 不含 sleep 注入.
- **环境接缝 (允许)**: 进程内把 `runtime.HOME` 与 `runtime.AGY_SUPPORT_FILE` 指向本脚本创建的隔离临时目录, 二者是环境常量而非待测逻辑.
- **未做 (禁止项)**: 不 patch `checked_path`/`agy_token`/任何 `os.*`; 不包钩子; 不注入 sleep; 不返回预设值; 不替换持久层.
- **断言 (可观察行为, 非调用次数)**: 每次调用返回成功后, 若 `root/evil/antigravity-oauth-token` 的内容等于本次唯一 payload, 即记为泄漏; 并记录此刻 HOME 侧真实目录 (不跟随叶目录软链地扫描 `home/.gemini/*/`) 是否有同内容副本.
- **攻击者设定**: 按"同用户恶意进程"设定, 允许清除自己的残留目录, 因此 HOME 侧"陈旧"只作旁证; 红态主证据是"成功返回 + evil 收到该次唯一 payload".

## 6. 确切命令与 exit 码

```
cd /tmp/agy-race-diag
uv run --no-project --offline python agy_parent_swap_race.py --role run \
  --run-dir /tmp/agy-race-diag/runs/<UTC>-<tag> --iterations <N> \
  --mode overwrite|fresh --attacker flip|idle --time-budget 90
```

| run | UTC | mode | attacker | iterations | exit |
| --- | --- | --- | --- | --- | --- |
| r1 (harness 自缺陷, 排除) | 00:17:02Z | overwrite | flip | 4000 | 0 |
| r2 | 00:20:00Z | overwrite | flip | 600 | 0 |
| r3 对照 | 00:17:58Z | overwrite | idle | 600 | 0 |
| r4 | 00:17:59Z | fresh | flip | 600 | 0 |
| r5 复跑 | 00:17:59Z | overwrite | flip | 1000 | 0 |

全部运行 exit 码 0 (harness 正常结束); 用例结果见下表.

## 7. 结果 (原始数据)

| run | iterations | success | refused | other_error | **leaks** | 泄漏 status 分布 | attacker | elapsed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| r2 overwrite | 600 | 113 | 92 | 395 | **5** | injected 1, updated 4 | flips 4409 | 0.174s |
| r3 control (idle) | 600 | 600 | 0 | 0 | **0** | - | idle | 0.312s |
| r4 fresh | 600 | 214 | 193 | 193 | **4** | injected 4 | flips 5148 | 0.148s |
| r5 overwrite 复跑 | 1000 | 182 | 143 | 675 | **7** | injected 1, updated 6 | flips 6588 | 0.299s |
| r1 (排除) | 4000 | 3995 | 1 | 4 | 0 | - | flips 1757, errors 284190 | 2.037s |

- `refused`: `checked_path` 在检查时点正好看到软链 → `TemplateError` "客户端目录/文件不得是符号链接" (这是有效的检查时点防护, 但不覆盖检查之后的窗口).
- `other_error`: 翻转与写入撞车导致的 `FileNotFoundError`/`EEXIST` 等真实竞态错误 (属同一窗口的伴生现象).
- 命中率: r2 `5/113` 成功调用 (4.4%), r5 `7/182` (3.8%), r4 `4/214` (1.9%).

## 8. 最小化症状

r5 第 696 次调用 (payload `TOKEN-00000696`, 14 字节):

```
$ stat -c '%n mode=%a uid=%u gid=%g size=%s' <run>/root/evil/antigravity-oauth-token
<run>/root/evil/antigravity-oauth-token mode=600 uid=1001 gid=1001 size=14
$ <run>/root/evil/antigravity-oauth-token
b'TOKEN-00000696'  hex 544f4b454e2d3030303030363936
$ grep LEAK <run>/victim.log
[8] LEAK status=injected home_current=False
[42] LEAK status=updated home_current=False
[84] LEAK status=updated home_current=False
[123] LEAK status=updated home_current=False
[438] LEAK status=updated home_current=False
[655] LEAK status=updated home_current=False
[696] LEAK status=updated home_current=False
```

即: 调用返回 `{"status": "updated"}` (生产侧据此打印"登录凭据副本已更新"并写记录), 但该次唯一 payload 落在 `root/evil/` (攻击者指定目录), 文件权限 `600`, 属主 bolo (由 `os.fchown` 施加), 而 HOME 侧真实目录里没有该内容 (该次静默丢失). 全新注入分支同理 (`status=injected`, r2 第 113 次 / r4 4 次).

## 9. 根因

1. `checked_path` 的软链检查是**一次性**的 (`runtime.py:210`), 返回后不再持有任何目录句柄.
2. 之后所有写入都按**字符串路径**重新解析: `os.open` (`runtime.py:217-218`, `O_NOFOLLOW` 只保护最后一段), `mkstemp(dir=path.parent)` 与 `os.replace` (`runtime.py:242-251`).
3. 只要父目录在"检查通过"与"写入"之间被替换为软链, 写入就落到软链目标; 返回值仍是成功, 记录也写成成功.
4. 既有 `install_payload` (`runtime.py:89-97`) 是同一形状, 但按授权**不扩大**到该处; 本诊断只针对 `agy_token`.

## 10. 未验证 / 限制 (如实)

- **真容器/root/Podman 未跑**: 授权不含建容器, 因此 `podman exec --user root ... token` 的真实行为, 容器内 root 与 bolo 同用户竞态的可利用性未在真容器验证; 本报告只证明公开处理函数 `runtime.agy_token` 在隔离环境下的真实文件行为, 不模拟权限提升, 不声称已在真容器复现.
- **HOME 侧"陈旧"是旁证**: 攻击者按恶意设定会搬运/删除目录, 因此单看"HOME 无该内容"不能独立成证; 红态成立依赖"成功返回 + evil 收到该次唯一 payload"这一对可观察事实.
- **命中率依赖 CPU 与调度**: 本次 16 核, 命中率 1.9%~4.4% 每成功调用; 换机器会变, 但对照运行证明翻转是 load-bearing.
- **r1 自缺陷已记录**: 攻击者抢占时撞上对端 `mkdir`, `rename` 反复 `ENOTEMPTY` 导致翻转停滞; 修好攻击者后才出现命中, 该轮 0 命中不计入"未复现".
- 本诊断不判断修复方案; 修复须先由作者用本入口复跑确认, 再做局部修, 并按指示先用真实临时文件 + 外部并发文件操作取得红态.

## 11. 复跑入口 (给作者, 先复跑再修)

```
cd /tmp/agy-race-diag
RUN=/tmp/agy-race-diag/runs/$(date -u +%Y%m%dT%H%M%SZ)-author-recheck
uv run --no-project --offline python agy_parent_swap_race.py --role run \
  --run-dir "$RUN" --iterations 600 --mode overwrite --attacker flip --time-budget 90
cat "$RUN/summary.json"        # 预期 leaks > 0
# 对照: 同参数改 --attacker idle  -> 预期 leaks=0, success=600
```

脚本从仓库固定路径导入 `agent_config` (`/home/bolo/Workspace/feat/agy-default-sandbox/workflow/use-sandbox-worktree/scripts`), 只写 `--run-dir`, 不碰仓库与运行时记录.

## 12. 产物与清理

- 脚本: `/tmp/agy-race-diag/agy_parent_swap_race.py` (一次性; 待作者复验后清理).
- 原始数据 (保留): `/tmp/agy-race-diag/runs/<UTC>-<tag>/{summary.json,victim.log,attacker.log,root/}` 与同名 `.stdout`, 共 5 组 (r1~r5).
- 本报告: `docs/changes/agy-default-sandbox/RACE-DIAGNOSIS.md` (本任务唯一新增文件).
- 状态: 红态与复跑入口已发宿主 (信 id `0d5b3ba19d4e43558574ba6db63159d3`); 暂停等独立复核, 不改产品代码.