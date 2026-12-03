# 验证记录 (agy 新沙盒默认支持, 源码改造 + 返工批次)

记录时间: 2026-12-03 (返工后重写, 取代 2026-12-02 初版). 环境: 本容器 swt-agy-default-sandbox, Python 3.11.2, unittest 入口 (pytest/gherkin 未安装, 未擅自安装依赖, 未运行全仓 conftest 清理钩子). 命令均以仓库根 `/home/bolo/Workspace/feat/agy-default-sandbox` (分支 feat/agy-default-sandbox, HEAD 37a6bf8c, 全部改动为工作区未提交) 为 cwd.

## 证据来源与历史更正 (保留纠错来由)

- **历史原始日志未保留**: 2026-12-02 首轮全部 unittest 运行未重定向落盘, 原件不存在; 首轮报告的跳过项归属 (PiParserTests) 与理由 ("/opt/swt-agent-bin/pi 不存在") 是未实测推断, 与容器实况相反 (该路径是有效软链, 实测存在; 独立审核实跑原件在 /tmp/review-agy/evidence/). 本文件全部数字以本文所列**新复跑 -v 原件**为准, 新原件不冒充历史留证.
- **新复跑原件 (仓库外)**: `/tmp/agy-evidence-rework/g8-final/` 三份 (combined5 / quick10 / m04m07m09), 各含完整命令, UTC, python/内核版本, 逐用例 -v 输出, exit 码; `g10-recheck/` 为 X3a 竞态红态复现与修复后复跑 (含独立子目录与修复前源码快照 sha256), 诊断者原红态在 `/tmp/agy-race-diag/runs/` 与 `docs/changes/agy-default-sandbox/RACE-DIAGNOSIS.md`. 仓库外证据随容器 rm 消失, 本文件引用其路径与关键摘要.

## 统一计数 (unittest 原始 Ran/failures/skipped)

| 运行 | 模块/类 | Ran | failures | skipped | 备注 |
| --- | --- | --- | --- | --- | --- |
| combined5 (g8-final) | test_swt_agy + test_agent_templates + _fixture + _codex_validation + _safety | 145 | 3 | 1 | 141 用例 ok; 失败事件 3 条来自 2 个用例 (见下) |
| quick10 (g8-final) | list/birth_env/stage_env/env_docs/llm_select_mount/old_mechanism/m08_delivery/m08_headed/web_access/novnc_access | 142 | 0 | 0 | OK |
| m04m07m09 (g8-final) | m04.ArgumentGuard + m09.TestWsFrameDecode + m07 六个非 E2E 类 | 38 | 1 | 0 | test_unreachable_netns_reported, 环境性 (stash 全部改动后同样失败) |

failures=3 的构成 (2 个失败测试方法, 3 条失败事件):
- `LifecycleTests.test_verified_birth_reentry_uses_frozen_snapshot_not_latest_template` (1)
- `ResumeTests.test_new_and_old_ready_resume_are_separate`: legacy=False 与 legacy=True 两个 subTest 场景 (2)

skipped=1 的唯一条目 (-v 原件逐字): `NativeContainerValidationTests.test_native_install_check_and_codex_parser_in_disposable_offline_container` ... skipped '真实容器验收须显式指定已批准的本地镜像' (SWT_AGENT_PARSER_IMAGE 未设). 上述 3 条基线失败与 tests/README.md 已知基线记录一致, 未修未绕, 未删断言.

## 返工红绿对照 (fix-bugs 链, 红态原件见 g10-recheck 与本轮过程输出)

| 项 | 红态 (修复前实测) | 修复 | 绿态 (同检查复跑) |
| --- | --- | --- | --- |
| X1 首次补入假失败 | 公开入口 + 真实 runtime 处理器: absent 目标首确认 rc3 "未生效", 容器已写入, 记录仍 absent | 宿主 overwrite 接受 injected/updated, 首次/覆盖分开表述 | test_first_confirm_fills_missing_copy_and_record: rc0 + 记录 injected + 容器文件=TOKEN |
| C1/X3b 按名 exec | 注入/探测命令用容器名 | inject/probe/agy_running 全部 64 位完整 ID (guard 返回值/记录 ID) | 多用例断言命令含 CID 且不含容器名; test_record_without_full_container_id_is_partial |
| C3 非法目标报 exists | 容器侧 644/目录非更新模式返回 exists | 两种模式都拒绝 (固定原因) | test_illegal_target_refused_in_both_modes... (rc2 + 原副本保留) |
| F16/F17 重入改写 | injected 重入被宿主源删除改成 absent; 644 把重入打成 PARTIAL | 已有决定保留, absent 不补注, 记录缺失经 token check 只读探测收敛 | test_completed_decision..., test_previous_absent..., test_missing_record_converges... |
| C4/X2 异常协议 | 探测 TemplateError 逃出退出协议; 超时谎称"未改动" | 未知收口 (PARTIAL/exit2), OSError(未改动)与超时(结果未知)分开, 不自动重试 | test_probe_failure..., test_timeout..., test_podman_broken... |
| X3a 上轮仅叶目录竞态 (结论已收窄) | 合规复现 leaks: overwrite 4/600, fresh 2/1500 (flip), idle 对照 600/600 leaks=0 | 上轮仅钉住叶目录, 未封祖先层; 第三轮修复与新证据见 ROUND3.md | 上轮叶层 flip 1000×2 leaks=0, 不证明祖先层安全; 第三轮另测祖先/叶/idle |

## 新增回归清单 (tests/test_swt_agy.py 44 条 + safety 套件 AgyGateBirthTests 4 条)

- HostSourceTests: 宿主源缺失/空/644/目录/属主/软链 -> absent 继续 (Q7=A) 且零容器写入; update 模式不合规源前置拒绝; 合法源经 stdin 单通道按完整 ID 注入.
- ContainerTokenTests: 真实文件层; fresh/exists/updated 语义与 600/700 权限; 非法目标两模式拒绝; token check 只读探测 (missing/legal/illegal+固定原因); 软链目录链拒绝; 支持标记/空内容; X3a 静态叶目录替换拒绝且攻击目录零落盘; main 动作契约.
- LaunchEntryTests: agy-d 固定参数前置; agy 环境 (无网关 Key/固定 AGY_ 变量/业务环境透传/共用凭据拒启).
- BirthGateTests: label 只读探测; 探测失败抛 TemplateError 不冒充不支持; 门禁文案.
- BirthInjectionTests: 真实 inject_agy_for_birth + FakeContainerAgent (token/check 路由真实 runtime 处理器); 注入落记录/完整 ID; 源不可用 absent; 已有决定保留; absent 不补注; 记录缺失收敛; 非法副本 PARTIAL; 旧镜像跳过; 探测未知 PARTIAL.
- UpdateCommandTests: 真实公开入口 + 真实处理器; DECIDE 确认流; X1 首次补入; 覆盖; 非法目标拒绝; 超时结果未知且不重试; OSError 未改动; 源变化重开; 完整 ID/能力绑定/retired/停止/运行中/源缺失/无标记/探测未知逐项拒绝; 无泄密.
- AgyGateBirthTests (safety 套件): 真实 birth 入口 + 真实门禁; 旧镜像全新 birth 拒绝且资源零写入/记录未建; 带标记通过门禁到下一门; Q8=A 旧 fixed_meta PARTIAL (容器未建/已建) 不触门禁.

边界替换声明: 仅替换真正外部边界 — Podman 进程/inspect (假边界把 token/check 请求路由进真实 runtime 处理器, 不伪造状态), execve, 宿主 HOME 环境, 容器 root/契约文件常量; timeout/OSError 用例在真实 run_bytes 之下打 subprocess 边界. runtime 记录, DECIDE 收据, 宿主源, 容器副本全为隔离临时目录真实文件; 未 mock 内部协作者.

## 未验证范围 (如实)

- 镜像层: image-prep 生成器改动属本批源码 (见 README 方案表), 但未构建/拉取镜像, 镜像内 agy 安装/运行/label 真实输出形态 (T6) 未验证; 新 birth 门禁对现有镜像必然拒绝属预期 fail-closed.
- 官方安装来源: 经已放行网络查证 antigravity.google 文档 (见 README 方案表与本批查证记录); 分发格式以查证结果为准, 未执行安装脚本/下载二进制.
- 真实凭据/登录/续期/多容器并发/真实模型任务/Pi 委派小任务均未验证; 真容器内 root 与 bolo 同用户竞态的可利用性未在真容器复现 (RACE-DIAGNOSIS 第 10 节限制原样适用).
- pytest 风格快件 (test_swt_herdr, test_swt_network_update) 与全部 e2e (m12, m04/m07/m09 E2E 类, network_e2e, clone_verify 等) 未跑 (依赖未装/授权不含建容器).

### 已知限制与后续 (第四轮按宿主决定补记)

- 未映射的 OSError (如 EFBIG/EACCES, 也包括 ENOSPC/EMFILE) 仍从 `agy_token` 原样抛出, 由调用方泛化处理. `runtime.main` 脱敏为 exit 2, 宿主按原因/结果未知提示复核副本. 只有代码已映射的 errno 才有固定原因, 不宣称所有异常都走固定原因. 既有 RLIMIT_FSIZE 回归验证了 EFBIG 路径保留原副本并清理临时文件, 未逐一注入其余 errno.
- rename 真目录 (非软链) 后写入仍跟着被搬走的目录走, payload 可能不在 canonical 路径 (即原来的固定路径), 宿主仍可能记 updated. 独立复核实际为 overwrite 两轮各 600 次, 成功与原路径缺失均为 599/598; 不是本轮作者新实跑, 原件说明见 `ROUND3-IMPACT-REVIEW.md` N3 与 `/tmp/round3-review-p4/leaf_move_race.py`. 触发前提是能在 HOME 内 rename 目录项, 即容器用户本身有该权限; 这是同权限进程造成的写入完整性/记账限制, 不是软链重定向泄漏. 宿主接受此限制, 不再扩防护.
- `agy_running` 的进程名称/路径匹配仍是 fail-open 方向, 即漏掉真实 agy 进程时可能当成未运行并允许更新. 真实进程形态尚未验证; 当前最终返回码 1 被当作未运行, 非 0/1 仍拒绝, 不等于所有探测错误都被放行. 本轮不修, 不把现有探测宣称为已证明 agy 退出.
- 只读探测与写入在"HOME 本身不存在"这一组合下说法不一致: 探测报 missing, 写入报 DIR_OPEN. 本产品中 HOME 必然存在 (容器固定 /home/bolo), 该组合不可达, 故不改为一致, 仅记录. 由 ROUND4-IMPACT-REVIEW 提出, 宿主判定接受.
- R2 现按宿主决定对齐为版本相等 + 官方清单自带 SHA512, 不构成独立摘要钉扎. 后续镜像批次联网时, 须将实际产物摘要记为固定值, 明确校验的是下载包还是解包后的二进制, 再升级为真钉扎. 本轮不下载/不联网, 不核验旧 SHA256.

## 第三轮更正与新复跑

- `g10-recheck/20261203T002646Z-flip-overwrite600`: success=74, other_error=474, leaks=1; `20261203T002658Z-idle-overwrite600`: success=0, other_error=600, leaks=0. 两条都早于 00:29:05 HOME 接缝修正, 旧探测与写入 HOME 不一致, idle 也全败, 属失效运行, 不计修复前后有效对照. 原件保留, 不用后来的绿态掩盖它们.
- 原 `g10-recheck/source-snapshot/SHA256SUMS` 指向仓库相对路径, 但快照实际是扁平文件名. 该目录按本轮边界只读, 未改原件. 可直接校验的同内容副本在 `/tmp/agy-evidence-rework/round3/snapshot-corrected/`, 在该目录执行 `sha256sum -c SHA256SUMS` exit 0, 两项 OK; 红态 exit 1 保留.
- 本轮计数: agy 48/0/0/0, targeted 74/0/0/0, combined5 151/3/1/1, quick10 143/0/0/0, m04m07m09 38/1/0/1 (依次 Ran/failures/skipped/exit). combined5 与 m04 的失败名仍为原有基线, 未修未绕.
- X3a 当前范围: 从根逐段打开 HOME 与 `.gemini/antigravity-cli`, 每段 O_DIRECTORY|O_NOFOLLOW, HOME 起以 fstat 校验实际句柄属主/权限/类型, 目标状态也在叶句柄下重新检查. 凭据写入/换名/临时清理只经该句柄. 不再依赖 checked_path 的旧字符串检查结论, 不宣称能阻止同用户把已打开目录搬走, 不覆盖 install_payload/只读 token check/宿主源读取.
- 祖先层 overwrite/fresh 各 600, 各自 idle 各 600, 叶层两模式各 600, 作者原叶 harness 两模式各 1000, 全部 leaks=0/other_error=0/exit0; idle 各 success600. 这是本地隔离文件层结果, 不推广成真容器/root 实测.
- image-prep: 公开生成函数产物的全部 11 个 RUN 经 sh -n; 样例 manifest 三项提取实跑; 假 curl 边界 + 真实 sha512sum/install/chmod 的版本错/摘要错/成功路径实跑, 只有成功路径产生支持文件. 不等于镜像构建或官方二进制验证.
- 全部命令/红绿逐项/失败运行说明/原件路径见 [ROUND3.md](ROUND3.md), 汇总 `/tmp/agy-evidence-rework/round3/summary.json`. 未建容器/netns, 未构建/拉镜像, 未联网下载, 未安装依赖, 未用真实凭据, 未提交.

## 第四轮收尾复跑

- 只读 `token check` 现逐段打开目录, 与写入共用 HOME 起的目录类型/属主/权限规则. `.gemini` 0775: 探测 illegal + 固定 DIR_OPEN 原因, 更新同样拒绝; 0755/0700仍合法, 叶目录0700, 探测不改文件/权限. 其余写入流程不重排.
- 新回归红态 1/1/0/1 -> 绿态 1/0/0/0; 最终 agy 49/0/0/0, combined5 152/3/1/1 (Ran/failures/skipped/exit). 失败与跳过仍为上述原有基线, 未修未绕; m04本轮未跑/未改.
- 逐项改动/红态/复跑命令/原件见 [ROUND4.md](ROUND4.md), 证据根 `/tmp/agy-evidence-rework/round4/`, 文档8项检查不混入功能测试计数.
