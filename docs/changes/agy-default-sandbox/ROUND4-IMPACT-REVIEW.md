# 第四轮增量只读复核 (影响面)

任务标识: `agy-round4-impact`. 复核者: 独立审核会话 (未参与实现), 信箱 `01a237c0-bb6e-7016-9140-f2e63c4aea82`.
报告时间: 2026-12-03T02:3xZ. 新文件; 未改产品源码/其他文档; 未提交. 只写本报告与 `/tmp/round4-review-p4/`.

## 0. 口径与冻结

- HEAD `37a6bf8ce851439372b18cff88987fc3394e9725`; 工作区 17 tracked 修改 + 2 项未跟踪; `git diff HEAD` 1251 行.
- 冻结: `/tmp/round4-review-p4/freeze.txt` (全部被审文件 sha256), `tracked.diff`, `round4-delta.diff` (相对我第三轮冻结的 87 行增量).
- 增量范围 (与我第三轮冻结哈希比对, 逐文件): **只有** `agent_config/runtime.py`、`agent_config/template.py`、`tests/test_swt_agy.py` 变化; `image-prep.py`、`swt.py`、`common.py`、`launch.py`、其余测试与 7 份 skill 文档哈希**完全相同**; 文档变化仅 `REQUIREMENTS.md`(R2 改写)、`ROUND3.md`、`VALIDATION.md`、新增 `ROUND4.md` — 均属宿主已批准项.
- 作者原件: `/tmp/agy-evidence-rework/round4/` (before/final 快照、`round4.diff`、`summary.json`、stdout+exit). 我按其 `SHA256SUMS` 实跑 `sha256sum -c`: 13 项 `OK`, exit 0; 其 `before/` 三份文件 sha256 与我第三轮冻结**逐一相同** (证据链起点一致).
- 边界: 只读; 未建容器/netns, 未构建/拉镜像, 未联网, 未装依赖; 旧证据 (`/tmp/agy-race-diag`, `/tmp/agy-evidence-rework/round3`) 未改.

## 1. 只读探测收严后是否误拒正常容器形态 —— 否

- 代码: `runtime.py:204-208 _agy_directory_safe` (HOME 起须属主 bolo 且 `mode & 0o022 == 0`) + `runtime.py:210-253 agy_copy_state` 改为从 `/` 逐段 `O_DIRECTORY|O_NOFOLLOW`+`dir_fd` 只读打开, 与写入共用同一判定; 不创建/不 chmod. 写入侧只把原来的两段目录检查替换成对该函数的调用 (`runtime.py:306-307`), 写入/换名/清理结构未变.
- 我的实跑 (`/tmp/round4-review-p4/token_behaviour.py`, 20 项全过, 真实 runtime + 隔离临时 HOME/真实文件):
  - 0755 与 0700 各一例 + 叶目录 0700: probe `legal`, 写入 `updated`/`injected` 正常 (T9 四种组合全 legal; T1/T6).
  - 老容器 `agy.auth=absent` 首次补入路径: `.gemini` 0755 且无副本 → update 模式 `injected`, 补入后 probe `legal` (T8a/T8b); `.gemini` 缺失 → 新建两级 0700 属主 bolo (T1f).
  - probe 不改副本内容/mtime/目录权限 (作者新测试也断言同点; 我的 T9 前后状态比对一致).
- 结论: 正常容器形态不会被误拒; 收严只在"目录组/他人可写"时拒绝, 且该拒绝语义与写入一致 (见 §4 N1 闭合).

## 2. 该改动是否只影响 agy 相关动作 —— 是

- 增量只落在 `agy_copy_state` / `agy_token` 与 `template.image_agy_supported` docstring; `runtime.main` 的 `install/check/state/validate` 分支、`install_payload`、`checked_path` 均未改 (哈希比对 + delta 走查).
- 命令层未变 (`swt.py` 哈希相同). 我复跑上轮 7 例退出码口径, 全部不变: 新命令缺 podman / 缺 uv → **2**; resume 缺 podman / 缺 herdr → 4; terminate 缺 podman → 4; birth 缺 podman / 缺 uv → 4 (`exitcode_check.py` RESULT: ALL PASS).
- 旧容器不受影响: `runtime.py` 是镜像内文件, 旧镜像容器继续用旧副本; 旧镜像容器仍然 0 次 podman 调用、不写 `agy` 记录 (`old_container_check.py` PASS); 旧 fixed_meta 仍越门禁到 `configure_repo` (`gate_check.py` G3).

## 3. R2 改写后是否还有第三处不一致说法 —— 事实层面没有; 仅一处措辞可再收窄 (判断性)

- `REQUIREMENTS.md:14-16` 现为: "版本必须等于 1.5.22; 用官方清单自带的 SHA512 校验下载包. 这是依赖官方清单的完整性校验, 不是独立摘要钉扎; ... 原记载的 SHA256 … 未经本轮核实, 其钉的对象不明, 因此不作为验收条件." — 与实现 (`image-prep.py` 版本相等 + manifest sha512) 一致.
- `VALIDATION.md` 新增"已知限制与后续"段与 `ROUND4.md` 第 2 项同样口径 (不构成独立钉扎, 镜像批次联网后再升级). `SKILL.md` / `delivery.md` / `ENV.md` / `risks.md` / `agent-templates.md` 无任何摘要钉扎表述 (`grep 钉扎|SHA` 仅命中下列两处).
- 两处可读性残留 (不是事实冲突, 判断性):
  - `reference/image-prep.md:15` 仍写 "版本与钉扎不符/摘要不符即构建失败". 事实正确 (版本固定常量 + manifest sha512), 但在 R2 已声明"不是独立摘要钉扎"之后, "钉扎"一词容易被读成摘要钉扎; 建议改为 "版本与固定常量不符 / 清单摘要不符".
  - `docs/changes/agy-default-sandbox/README.md:24` "固定 1.5.22 + 摘要校验" 同样笼统但不算错.
- 另核: `grep 315ce537 --include=*.py` 仍零命中 (实现不依赖旧 SHA256, 与 R2 新写法一致).

## 4. 三条已知限制的写法与我实测数字是否相符 —— 相符, 未写轻

- rename 真目录: `VALIDATION.md` 写 "overwrite 两轮各 600 次, 成功与原路径缺失均为 599/598", 并注明 "不是本轮作者新实跑, 原件说明见 ROUND3-IMPACT-REVIEW.md N3 与 /tmp/round3-review-p4/leaf_move_race.py". 与我第三轮实测 (599/600、598/600, idle 0/600) **逐数相符**, 且没有把"payload 不在 canonical 而记录 updated"写成"仅理论可能".
- `agy_running`: `VALIDATION.md` 写 "名称/路径匹配可漏掉真实进程, fail-open 即漏检后仍可能允许更新; 非 0/1 仍拒绝, 不是所有错误都放行" — 与代码 `swt.py:1942-1953` 一致, 比"fail-open"笼统说法更准确, 没有写轻.
- 未映射 OSError: `VALIDATION.md` 与 `runtime.py` docstring 都写明 EFBIG/EACCES 等仍原样抛, 由调用方泛化处理, `runtime.main` 脱敏 exit 2, 不宣称所有异常都有固定原因 — 与我第三轮读码一致.
- 我另确认作者没有借文档改动扩大承诺: ROUND4.md 明说 "H1/H2 独立复核已通过的部分不重做…不冒充新的独立复核/用户验收".

## 5. 有无越界改动已通过的结构或旧证据 —— 无

- 已通过结构: `image-prep.py` 哈希与第三轮相同, 我的 HB1 生成器验证 (`hb1_verify.py`: `sh -n` 11 条 RUN、三项提取、版本错/摘要错/成功路径) 对当前代码重跑仍 **ALL PASS**; 门禁/旧记录/列表/收据结构 (swt.py) 未改, 相关复跑全过.
- 旧证据: `/tmp/agy-evidence-rework/round3/snapshot-corrected` 的 `sha256sum -c` 仍 2 项 OK; `/tmp/agy-race-diag` 目录 mtime 仍 00:17 (未改); round4 `before/` 与我第三轮冻结哈希一致, 未事后改快照.
- 我自己的第三轮报告本轮只追加过"用户裁决记录"一节 (§10), 未改结论; 其他审核文档由各自会话维护, 我不触碰.

## 6. 我自己的测试实跑 (与作者自报对照)

| 运行 | 我的原始结果 | 与作者 ROUND4 自报 |
| --- | --- | --- |
| `tests.test_swt_agy` | Ran 49, OK, exit 0 | 49/0/0/0 一致 |
| combined5 | Ran 152, `FAILED (failures=3, skipped=1)`, exit 1 | 152/3/1/1 一致; 失败仍是原 3 条 (born 重入 1 + resume legacy×2) |
| quick10 | Ran 143, OK, exit 0 | 本轮作者未报, 我补: 无回归 |
| m04.ArgumentGuard + m09.TestWsFrameDecode + m07 六个非 E2E 类 | Ran 38, `FAILED (failures=1)` | 唯一失败仍是 `test_unreachable_netns_reported` (netns 环境项) |

另: 作者新回归 `ContainerTokenTests.test_check_and_update_agree_on_intermediate_directory_permissions` 我单独跑 OK; 我自己的 probe/update 一致性用例 (`probe_vs_write.py`) 对当前代码 PASS.

## 7. F / HB 三态 (本轮)

| 项 | 三态 | 依据 |
| --- | --- | --- |
| N1 (probe 报 legal 但 update 拒绝) | **闭合** | `.gemini` 0775: probe 返回 `{"status":"illegal","reason":DIR_OPEN}`, update exit 2 同原因, 原副本保留 (`probe_vs_write.py` PASS); 0755/0700 与叶 0700 全 legal |
| HB1 生成器不可构建 | 仍闭合 | image-prep 哈希未变 + `hb1_verify.py` 重跑 ALL PASS |
| HB2 祖先软链竞态 | 仍闭合 | runtime 写入结构未变; 第三轮实测 ancestor flip 0/600×2 仍适用 (本轮未动该路径, 我未重跑并发) |
| F2 / F4 / F6 / F7 / F9 / F16 / F17 / §7.1–§7.3 | 仍闭合 | 旧记录/门禁/收据/状态列表复跑全过 (§1、§5) |
| F5 `agy_running` fail-open | 未闭合 (宿主决定不修, 文档已如实记) | 代码未改; VALIDATION 措辞与代码相符 |
| F11 ADR/领域语言/birth.md | 未闭合 (宿主决定本轮不做) | `grep agy docs/adr docs/language` 仍零命中; `birth.md` 计数 0 |
| F13 born 重入红测 | 未闭合 (既有基线, 仍 3 条) | combined5 失败清单逐条相同 |
| N3 真目录搬走 | 已知限制 (宿主接受) | 文档数字与我实测相符 (599/598) |
| F10 重复/死常量 | 仍部分闭合 (判断性, 不阻断) | `AGY_COPY_STATES` 仍零使用; 跨文件 label 常量重复未变 |

## 8. 本轮唯一新发现 (判断性, 不阻断)

- `.gemini` 或 HOME 缺失时, probe 把任何 `ENOENT` 记为 `missing`, 而写入在 **HOME 缺失** 时返回 `DIR_OPEN` (`probe_edge.py`: HOME 缺失 → probe `missing`, write `DIR_OPEN`; `.gemini` 缺失 → probe `missing`, write `injected`). 产品容器 HOME 必然存在 (`/home/bolo` 由 useradd 建), 所以这是不可达组合下的残留小不对称, 不构成误拒或越权; 若要彻底统一, 可在 probe 里把 HOME 段的 ENOENT 映射为 illegal/DIR_OPEN.
- `reference/image-prep.md:15` 的 "钉扎" 措辞可再收窄 (见 §3), 避免与 R2 的 "不是独立摘要钉扎" 阅读冲突.

## 9. 未验证范围

- 未构建/拉镜像: HB1 的"闭合"仅指生成器产物 (`sh -n` + 提取 + 假 curl 端到端); 镜像内 agy 真实运行/label 真实形态/`.gemini` 真实 umask 未验.
- 未建容器: Podman 边界全部替换; `podman exec --user root` 真实权限与竞态可利用性未在真容器复现; `agy_running` 真实进程形态未验 (F5).
- 未联网: 官方 manifest/1.5.22 线上内容、钉扎摘要对象未验 (R2 已按宿主决定降级为"依赖官方清单的完整性校验").
- 本轮未重跑并发 harness (写入路径相对第三轮只把两段目录检查替换为等价函数调用, 且第三轮我已实测 0 泄漏); 未跑 pytest 风格快层/全部 E2E; 未做多模型交叉.

## 10. 结论

- **旧行为仍无受损**: 正常容器 0755/0700 与叶 0700 全部可用, 老容器 absent 首次补入可用; 其余命令退出码与行为未变; 旧镜像容器不注入/不按名 exec; resume 与旧 fixed_meta/Q8 路径未动; 旧证据与新快照哈希链一致.
- **阻断项: 0**. N1 已闭合; 仅剩判断性措辞 (image-prep.md "钉扎") 与不可达组合的 probe ENOENT 小不对称.