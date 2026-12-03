# 第三轮返工增量复核 (旧行为 / 旧记录 / 影响面)

任务标识: `agy-round3-impact`. 复核者: 独立审核会话 (未参与实现), 信箱 `01a237c0-bb6e-7016-9140-f2e63c4aea82`.
报告时间: 2026-12-03T02:2xZ. 新文件, 未改其他文档/源码, 未提交.

## 0. 口径与我审的版本

- HEAD: `37a6bf8ce851439372b18cff88987fc3394e9725` (未变). 工作区 17 个 tracked 修改 + 2 项未跟踪 (`docs/changes/agy-default-sandbox/`, `tests/test_swt_agy.py`), `git diff HEAD` 1227 行.
- 冻结指纹与相对第二轮的增量: `/tmp/round3-review-p4/freeze.txt` (含全部被审文件 sha256), `tracked.diff`, `round3-delta.diff` (352 行, 标出本轮相对第二轮增量: `runtime.agy_token` 重写, `image-prep` RUN 块重写, `template.image_agy_supported` 非零抛错, `swt.main` 新命令缺依赖转 2, list 旧记录未知行, 新测试 3 件).
- 本轮新增改动文件 (相对第二轮): `tests/test_agent_templates.py` (+69), `tests/test_swt_list.py` (+30); `tests/README.md` 未再变.
- 边界: 只读; 未建容器/netns, 未构建/拉镜像, 未联网, 未装依赖, 未改 `~/.agents/skills`, 未 commit/stash/reset; 既有 `/tmp` 证据只读 (我对 `/tmp/agy-evidence-rework` 只做了 `cat`/`ls`/`sha256sum -c`).

## 1. 旧行为是否被本轮改动破坏: 否 (逐项)

### 1.1 新增"从 / 逐段打开 HOME 链"是否会在正常容器误拒 —— 否 (正常容器); 软链 HOME 会新增拒绝 (见 1.2)

- 代码: `runtime.py:259-285` 从 `/` 逐段 `O_RDONLY|O_DIRECTORY|O_NOFOLLOW` + `dir_fd`, HOME 起 `fstat` 校验 uid==bolo 且 `mode & 0o022 == 0`, 新建目录只经 dir_fd (`mkdir 0o700` + `fchown`).
- 我的实跑 (`/tmp/round3-review-p4/token_behaviour.py`, 14 项全过, 真实 runtime + 隔离临时 HOME):
  - 正常容器形态 (HOME `/home/bolo` 0755 真目录, `.gemini` 存在或缺失): `injected` / `exists` / `updated` 全部正常, 副本 600 属主 bolo.
  - `.gemini` 与叶目录都不存在时: 两级新建均 0700 且属主 bolo (T1f).
  - HOME 0755 / `.gemini` 0755 未被改权限, 只有叶目录被设为 0700 (T1c).
- 结论: 产品容器 (Debian slim, `/home/bolo` 由 useradd 建为真目录 0755) 不会被误拒.

### 1.2 HOME 或祖先含软链 —— 是, 行为变化: 现在会拒绝

- 我的实跑 T3: HOME 本身是指向真实目录的软链 → `SYMLINK` 拒绝 ("客户端目录/文件不得是符号链接"); T4: HOME 不存在 → `DIR_OPEN` 拒绝 (第二轮之前会经 `checked_path(create=True)` 自动建).
- 影响评估: 产品容器 HOME 固定 `/home/bolo` 真目录, 故**不构成产品旧行为回归**; 但任何把容器 HOME/祖先软链化, 或 HOME 缺失的环境 (自制镜像/诊断夹具) 现在会 fail-closed. 旧代码对 home 以上的祖先不做软链检查, 这是本轮收紧的边界.

### 1.3 叶目录被 fchmod 0o700 —— 是, 会改变既有容器内目录状态

- 我的实跑 T6: 既有叶目录 0755 + 合法 600 副本 → `updated` 成功, 且叶目录从 0755 变为 0700 (我记录 before/after: `leaf 493 → 448`, HOME 与 `.gemini` 仍 493/493).
- 影响: 只影响 bolo 自有的叶目录, agy 以 bolo 运行仍在 0700 内可写; 不改 HOME/`.gemini`; 不涉及其他用户. 且第二轮 `checked_path(create=True)` 也有等价 `chmod(parent, 0700)` 行为, 所以不是本轮新引入的回归, 但确实存在"既有容器目录权限被收紧"的事实.

### 1.4 resume 完全不碰 agy —— 是

- `git diff` 与 round3 增量均未触及 `resume` (在 delta 中与 resume 相关 hunk 数 = 0); `grep -n agy swt.py` 在 `terminate`(4817)/`resume`(5277) 函数体内零命中; `resume_decision_fingerprint` 只取 name/podman-id/state/retired, 收据不受新记录键影响.

### 1.5 旧 fixed_meta 记录 Q8 路径仍越门禁 —— 是

- 门禁仍是 `if not fixed_meta:` (`swt.py:4040-4041`). 我的 G3 (公开 `main` 入口, 只替换 Podman/进程边界): 旧 fixed_meta + 容器未建 + 无标记镜像 → 不报 agy 门禁, 到达首个资源点 `configure_repo`, runtime 未改写 (stage 仍 daemon, containers 未变).

### 1.6 旧镜像容器仍不被注入 / 不按名 exec / 不要求 label —— 是

- 我的 `old_container_check.py`: 记录无 agy + 所属镜像无 label → `inject_agy_for_birth` 直接返回, **0 次 podman 调用**, runtime 文件字节级未变, stderr 仍是 "容器镜像无 agy 支持, 不注入凭据 (既有旧容器, 保持原流程)".
- 全部 exec 仍用 guard 返回的 64 位完整 ID (我的 S10, 无容器名); 旧记录在 update 前置被拒 (作者同类用例 + 我的 S2/S4 显示重入对既有决定 0 次 exec).

### 1.7 require_command 改动的作用域 —— 是, 只影响新命令

- 代码: `swt.py:6418-6424` 的 try/except 只包在 `agy-auth-update` 分支内; birth/resume/terminate 的 `require_command` 不变.
- 我的实跑 (`exitcode_check.py`, 7 例全过): agy-auth-update 缺 podman / 缺 uv → exit **2**; resume 缺 podman / 缺 herdr → 4; terminate 缺 podman → 4; birth 缺 podman / 缺 uv → 4. 其他命令退出码约定未被动到.

### 1.8 CONTRACT —— 仍为 2

- `common.py:12 CONTRACT = 2`, 未改; `CONTRACT_LABEL`/`image_compatible` 判据未改; 旧的运行容器不会被要求新契约. 本轮 `TOOL_ACTIONS` 未再变.

## 2. 新命令与状态口径 (必查项 2)

| 项 | 结论 | 我的证据 |
| --- | --- | --- |
| 失败是否保留原副本 | 是 | S7 (容器侧 644 → exit 2, 原副本字节不变), T2/T5/T7 (目录/软链/目标软链拒绝, 原副本保留) |
| 首次补入 vs 覆盖 | 是, 分开表述 | S1b (`--confirm` → rc0, 记录 `injected`, 副本=源内容), 覆盖 → `updated` |
| 退出码 2/3 语义 | 一致 | update: 0/1/2, 无 3; birth 注入未知仍是 PARTIAL(3) (S6), 与既有 PARTIAL 语义一致 |
| 超时不得说"未改动" | 是 | S8: `agy 凭据注入超时, 结果未知, 须复核容器副本后再试` (无"未改动") |
| Podman 不可执行 | 是 | S9: `... 未改动容器凭据` (OSError 语义正确) |
| 完整 ID | 是 | S10: 所有 exec 命令只有 64 位 ID, 无容器名 |
| status/list 旧记录未知 | 是 | `tests.test_swt_list.TestListRunningEntries.test_agy_new_record_and_legacy_unknown` 我实跑 OK; list 行文 "agy 凭据副本: 未知 (旧记录无状态, 不代表未登录)"; STATE 中 `containers[].agy = null` (未知), 新记录为 `{"auth": ...}` |
| 脱敏 | 是 | S1/S7/S8 输出只含白名单固定原因; 收据指纹只含 size/mtime; 未见内容/摘要 |

## 3. F 系列 + HB1/HB2 三态 (逐项)

| 项 | 三态 | 本轮证据 |
| --- | --- | --- |
| HB1 生成器产物不可构建 | **闭合** | 我独立复跑 (`hb1_verify.py`, 全 PASS): 生成的 base Containerfile 无 0x01、无 `{{`/`}}`、11 条 RUN 全部 `sh -n` 通过、真实 sed 提取 version/url/sha512 正确; 端到端 (假 curl + 真 sha512sum): 版本不符 → 失败, 摘要不符 → 失败, 全对 → 二进制落位 + `/etc/swt-agy-support` 写 `1`; label 与 support 同源 |
| HB2 祖先目录软链竞态 | **闭合** | 我的 `/tmp/rework-review-p4/ancestor_race.py` 对当前代码复跑: ancestor flip 600 次两轮 leaks **0 / 0** (`success 173/127, refused 427/473, other 0`, flips 4714/3793), idle 对照 600/600 leaks 0; 叶级: overwrite 153/600、fresh 364/600 均 leaks 0, idle 0 |
| F2 旧 PARTIAL 被门禁拒 | 仍闭合 | G3 |
| F4 宿主源不可用打 PARTIAL | 仍闭合 | S3 + Q7=A 路径; 文案改为 "须先准备合规宿主源, 再用 agy-auth-update 补" (实测 stderr 一致) |
| F5 agy_running fail-open | **未闭合** | `agy_running` 仍是 `pgrep -x agy || pgrep -f '[/]opt/swt-agent-bin/agy'` (`swt.py:1942-1953`), 未变; 真实 agy 进程形态仍未知 (镜像未构建) |
| F6 四值 vs 文档 | 仍闭合 | `AGY_AUTH_STATUSES` 一处定义; delivery.md 列全 4 值; list/STATE 用同一元组 |
| F7 status/list 透出 | 仍闭合 (本轮补了测试) | 上轮 S1 缺口已补: `test_swt_list` 新用例 (我实跑 OK) + 旧记录未知行 |
| F8 生产侧/marker 一致性 | **闭合** | HB1 修好后 label 与 `/etc/swt-agy-support` 同源产出; match 判据同 label (`image-prep.py:886-892`); 判据一致 |
| F9 update 拒绝落 PARTIAL | 仍闭合 | S7 = exit 2 |
| F10 重复/死代码 | **部分闭合** | 校验逻辑仍三处 (auth 前置 lstat 仍在 `swt.py:2043-2049`); `AGY_COPY_STATES` 仍零使用; `if not args.name` 仍在 (`swt.py:2001`); 判断性, 不阻断 |
| F11 ADR/领域语言/birth.md | **未闭合** | `grep -rn agy docs/adr docs/language` 仍零命中; `reference/birth.md` 中 "agy" 计数 0 (birth 必读文档仍无新前置) |
| F13 born 重入红测 | **未闭合** | 仍是同 3 条基线失败 (见 §6) |
| F16 重入改写记录 | 仍闭合 | S2 (`injected` + 宿主源删 → 记录不变, 0 次 exec) |
| F17 重入重验宿主源 | 仍闭合 | S3 (`injected` + 源 644 → 不打断) |
| 上轮 S2 (probe rc≠0 静默当不支持) | **闭合** | `template.py:446-452` 现在 rc≠0 抛脱敏 TemplateError; update 侧转 "结果未知, 拒绝更新" |
| 上轮 §7.1 / §7.2 / §7.3 | 仍闭合 | S1b 一次确认成功; FakeContainerAgent 走真实 runtime.main; AgyGateBirthTests 走公开 birth 入口 |

## 4. 规格冲突: REQUIREMENTS R2 的固定 SHA256 vs 实现 (真冲突, 需用户决策)

- 规格: `REQUIREMENTS.md:14` "固定 1.5.22 并校验 SHA256 `315ce537334df8812d7936b417e2e1adb6327fd4671b1826227b954b8163fb7f`".
- 实现 (`image-prep.py:320-340`): 取官方 manifest, 只做 (a) manifest `version == "1.5.22"` 相等, (b) 用 manifest 自带的 `sha512` 校验下载物. 全仓 `grep 315ce537 --include=*.py` 零命中.
- 判断: **不等价, 是真冲突**. 版本相等 + 同源摘要只能防"版本号不符/传输损坏"; 摘要与产物来自同一服务器, 无法发现"同版本号被换内容"的供应链替换, 也无法发现上游把 1.5.22 的 manifest 一起改掉. R2 的钉扎摘要才是"内容身份"校验. 作者在 `ROUND3.md` 已自认不宣称核验过 R2 的 SHA256, 说明这是已知偏离, 不是误标.
- 需要用户决策的问题 (原文, 我不代答):
  > R2 要求 "固定 1.5.22 并校验 SHA256 315ce537...", 现实现只比对官方 manifest 的 version==1.5.22 并用 manifest 自带 SHA512 校验, 不核验这个钉扎 SHA256. 两者不等价: 后者无法发现"同版本号内容被替换/上游 manifest 被改". 请决定: (A) 保留现实现, 把 R2 改写成"版本相等 + 官方 manifest SHA512", 明确不做摘要钉扎; (B) 授权一次网络下载, 计算并钉扎 1.5.22 产物摘要 (SHA256 或 SHA512) 进代码/构建, 构建时与钉扎值比对 (需说明钉的是哪个文件/解包前后); (C) 其他要求. 另请确认 `315ce537...` 原本钉的是哪个对象 (下载包/解包后的二进制), 以便决定 (B) 的比对对象.

## 5. SHA256SUMS 重组: 满足"可 sha256sum -c 跑通", 证据链未破坏

- 旧表原地不可跑: 在 `g10-recheck/source-snapshot` 里执行 `sha256sum -c SHA256SUMS` 报两条 `FAILED open or read` (表内路径是仓库相对路径 `workflow/...`, 快照文件实际叫 `*.pre-x3afix`).
- 新副本可跑: `cd round3/snapshot-corrected && sha256sum -c SHA256SUMS` → `runtime.py.pre-x3afix: OK`, `swt.py.pre-x3afix: OK`, exit 0.
- 证据链: 旧目录未改 (mtime 仍 00:29, 与 `SHA256SUMS` 内两值一致); 新副本两份文件哈希与旧文件逐一相同 (`6d2caa39...`, `835c346b...`); 副本以 "corrected" 命名并在 ROUND3.md 说明来由, 不冒充原物. 结论: 满足, 且旧的不可跑表保留原样 (问题被记录而非抹掉).

## 6. 计数与基线 (我自己实跑, 不采信作者)

| 运行 | 我的原始结果 |
| --- | --- |
| `tests.test_swt_agy` | Ran 48, OK, exit 0 |
| combined5 (agy + templates + fixture + codex_validation + safety) | Ran 151, `FAILED (failures=3, skipped=1)`, exit 1 — 失败仍是原 3 条 (`LifecycleTests.test_verified_birth_reentry_uses_frozen_snapshot_not_latest_template` 1 条 + `ResumeTests.test_new_and_old_ready_resume_are_separate` legacy=False/True 2 条) |
| quick10 | Ran 143, OK, exit 0 |
| m04.ArgumentGuard + m09.TestWsFrameDecode + m07 六个非 E2E 类 | Ran 38, `FAILED (failures=1)`, exit 1 — 唯一失败仍是 `test_unreachable_netns_reported` (netns 环境项) |

计数与作者 `ROUND3.md`/`round3/summary.json` 一致; 我另抽查 `round3/*/summary.json`: `ancestor-overwrite-flip` 121/479/0 leaks、`ancestor-fresh-flip` 325/275/0、`author-leaf-overwrite` 111/889/0、`red-ancestor` leaks 6 (改前红态), 与文档表相符 —— 但仍以我自己的复跑为准.

## 7. 本轮新发现

### N1 (次要, 条件性) `.gemini` 组可写 (如 umask 002) 时 update 会拒绝, 而 probe 仍报 legal

- 我的 `probe_vs_write.py`: `.gemini` 0775 + 合法 600 副本 → `token check` 返回 `{"status":"legal"}`, 而 `token update` 拒绝 `DIR_OPEN`, 原副本保留.
- 后果: ① 用户级 umask 002 下, 若 agy 已把 `.gemini` 建成 0775, `agy-auth-update` 会以 "目录不能安全打开" 拒绝, 需先 chmod; ② `inject_agy_for_birth` 可能先把记录收敛成 `exists` (probe legal), 之后 update 却拒绝 → 记录说"有副本"但更新不可用, 属可解释但不一致的组合.
- 证据级别 4 (真实 runtime + 真实文件). 不涉旧容器.

### N2 (次要) HOME 软链/缺失由"可用"变为"拒绝"

- T3/T4. 产品容器不触发; 若未来镜像或环境把 `/home/bolo` 做成软链 (或诊断夹具不建 HOME), 现在 fail-closed. 这是有意的收紧, 建议在 risks/维护文档写一句, 免得排障时误判.

### N3 (次要/已知限制, 作者已在 docstring 声明) 目录被"搬走+重建"时副本落在旧目录, 宿主仍收到成功

- 我的 `leaf_move_race.py` (攻击者只用真实 `rename`+`mkdir`, 不造软链): overwrite 600 次两轮, 成功 599/598 次, 其中 payload 不在 canonical 路径的 599/598 次 (被搬走目录内的副本随后被攻击者删除); idle 对照 600/600 success, 0 次缺失.
- 含义: dirfd 钉住的是"打开时的那个目录", 目录被搬走后写入不会落到新路径; 记录仍可能写 updated, canonical 路径可能没有副本. 作者 docstring 已明写 "不保证目录被搬走后仍在原路径", 属**已知限制**, 不是上轮 HB2 那类"写进软链目标"的漏洞; 威胁模型里攻击者与用户同权, 本就能读凭据, 故影响是完整性/记账而非新增泄密.

### N4 (判断性) 校验逻辑仍三处 + 死常量 + 跨文件重复 label

- `swt.py:2043-2049` update 前置 lstat 与 `runtime.read_host_agy_token` 的 fstat 校验重复; `AGY_COPY_STATES` (common.py:55) 零使用; `AGY_SUPPORT_LABEL` 在 `image-prep.py:50` 与 `template.py:21` 各写一份, 无交叉断言; `swt.py:2001 if not args.name` 与 argparse `required=True` 重复. 均不阻断.

### N5 (判断性) list 对旧记录新增一行

- 旧记录 (`agy` 字段缺失) 现在在 `/list-sandbox` 入口多一行 "agy 凭据副本: 未知 (旧记录无状态, 不代表未登录)". 属有意的新信息行, 不误报登录状态; 若有外部按行数/文本精确比对 list 输出的消费方需知悉 (仓内未见此类消费方).

## 8. 未验证范围

- 未构建/拉取镜像: HB1 的"闭合"指生成器产物通过 `sh -n` + 三项提取 + 假 curl 端到端, 不等于真 `podman build` 成功; 镜像内 agy 真实运行/label 真实输出/profile 后的 `.gemini` 权限 (N1 触发面) 未验证.
- 未建容器: Podman 边界全部替换; `podman exec --user root` 的真实权限/竞态可利用性未在真容器复现; `agy_running` 对真实 agy 进程形态未验证 (F5 仍开).
- 未联网: 官方 manifest/1.5.22 线上可达性与内容未验证 (只读存档 install.sh + 假响应); R2 钉扎摘要对象未确认.
- 未跑 pytest 风格快层与 E2E; 未做多模型交叉 (本轮不派子代理).

## 9. 结论

- **旧行为是否受损: 否**. 依据: 正常容器形态不被新链打开误拒 (14 项行为实测); 旧镜像容器 0 次 podman 调用、无新记录、不要求 label; resume 完全不碰 agy 且收据字段未变; 旧 fixed_meta 记录仍按 Q8 越门禁走原镜像; CONTRACT 仍 2; 除新命令外退出码约定未变; 旧快层 143 OK、基线 3 条失败逐条未变. 有三处需要知悉的行为变化/收紧: 叶目录 fchmod 0700 (第二轮已有等价行为), HOME 软链/缺失改为拒绝, list 旧记录多一行"未知".
- **硬阻断: 0 项** (上轮 HB1、HB2 均已闭合, 由我自己的独立复跑证明). 残余风险按上文归入 次要/已知限制 (N1/N2/N3).
- **待用户决策 1 项**: R2 钉扎 SHA256 与实现的 manifest SHA512 不等价 (见 §4 的问题原文); 在用户裁决前, 实现不能宣称满足 R2 的摘要钉扎条款.
- **旧容器 / 旧记录是否被破坏: 否**.
MD
## 10. 用户裁决记录 (2026-12-03T02:17Z, 宿主来信)

只作记录, 由作者后续执行, 本轮审核不代改任何产品/其他文档:

1. **R2 摘要钉扎**: 选 (A) — 保留现实现 (版本相等 + 官方 manifest SHA512), 把 `REQUIREMENTS.md` R2 改写成与实现一致, 并写明代价 (完整性依赖官方清单本身, 不构成独立摘要钉扎). 理由: 本轮未批网络, 也未确认 `315ce537...` 原本钉的对象; 待将来镜像批次联网时把实际产物 SHA512 记为固定值, 再升级为真钉扎. 影响: 本报告 §4 的待决策项关闭, 但"钉扎摘要"条款在规格改写前仍属未满足.
2. **N1 (.gemini 组可写 → probe 报 legal 而 update 拒绝)**: 定为功能不一致, **不作为已知限制**, 归下一轮小修 (让 probe 与 update 用同一判定).
3. **N3 (rename 真目录后 payload 不在 canonical)**: 接受为已知限制 (作者 docstring 已声明), 不再扩防护.
4. **F5 (agy_running fail-open 方向) 与 F11 (ADR/领域语言/birth.md 决策记录)**: 本轮不做.

后续安排: 我保持待命; 若 p3 报出需返工项, 下一轮只复核被改动的那几处增量 (不再全量重审).
