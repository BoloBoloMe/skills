# 第三轮返工交付

日期: 2026-12-03. 作者工作区, HEAD 37a6bf8c, 未提交. 本轮只修改 runtime.py/template.py/image-prep.py/swt.py, 三个测试文件与本变更文档. 未修改其他已有改动, 不改 install_payload, 不改真实 skills. 未建容器/netns, 未构建/拉镜像, 未联网下载/装依赖, 未读取/注入真实凭据. 宿主协作只走规定信箱.

## 先记录现场冲突

1. 任务要求旧 SHA256SUMS 改相对文件名, 同时禁止改旧证据. 遵守只读边界: 复制两份原快照到 `round3/snapshot-corrected`, 新 SHA256SUMS 仅含实际相对文件名, 不动旧目录. 新旧文件哈希相同.
2. 无 podman 的旧公开 main 实测 exit4, 不是任务要求的 exit2. 局部将 agy-auth-update 分支缺 podman/uv 的环境错误转前置拒绝 exit2, 不改变其他命令缺依赖的约定.
3. REQUIREMENTS R2 原记 SHA256 固定摘要, 当前镜像实现为官方 manifest 的 SHA512. 第三轮保留版本相等 + SHA512 校验, 未核验 R2 的固定 SHA256. 第四轮按宿主决定将 R2 对齐为依赖官方清单的完整性校验, 不是独立摘要钉扎; 旧 SHA256 对象不明, 不作为验收条件, 未增加下载/联网.
4. 当前目录未装 patch. 重建冻结红态副本时改用已有 git apply, 未安装依赖. 第一次 `regression-red.stdout` 因未应用 patch, 实际跑到 HEAD 基线而不是返工前状态, 已作废. 有效原件是 `regression-red-valid.stdout`: 从 HEAD 文件 + p4/tracked.diff 还原, 三个关键源码哈希与 p4/freeze.txt 一致.
5. `initial-tests.stdout` 的 3 个错误中, 2 个是夹具没建容器 HOME (`test_fresh_injection_persists_record_and_uses_full_id`/`test_first_confirm_fills_missing_copy_and_record`), 1 个是旧期望 (`test_support_marker_probe_reads_label_only` 仍期待 inspect 非零返回 False, 实现已改抛 TemplateError). 生产 HOME 必须存在, 因此夹具补建真实 HOME, 不令产品悄悄新建系统 HOME; 旧期望按已确认的探测未知语义更新. 该中间运行不作为最终结论. `new-red.stdout` 测试类名写错作废; `list-red.stdout` 混有假 Podman 不识别 git 的夹具错误, 也不计最终红绿. 全部保留而不清场.
6. `round3/agy.stdout` 为 Ran46/failures1/skipped0/exit1, `round3/targeted.stdout` 为 Ran71/failures1/skipped0/exit1. 两条都是 `test_main_without_podman_exits_two` 的 main exit4 中间红态 (`4 != 2`), 分别已被 `agy-final`/`targeted-final` 取代, 不代表最终结论; 原件保留, 不把真红当作夹具错误作废.

## 红态 -> 修复 -> 绿态, 每项对应原件

原件统一前缀 `/tmp/agy-evidence-rework/round3/`, stdout 与同名 `.exit` 配套. 所有 Python 命令用 `uv run --no-project --offline python`. 下文测试都从仓库根运行, 红态从 `round3/red-source` 运行相同入口. 冻结源码副本只用于回放, 不是修改旧证据.

| 项 | 改了什么 | 红态复现/原件 | 绿态命令/原件 |
| --- | --- | --- | --- |
| H1 | 不再用 checked_path 的旧字符串检查来授权写入. 从 `/` 逐段 open 到 HOME/.gemini/antigravity-cli, 每段 O_DIRECTORY/O_NOFOLLOW/dir_fd; HOME 起 fstat 检查目录类型/bolo 属主/无组或他人写权限; 目标 stat 也经叶句柄且不跟软链. 新建目录/凭据/换名/临时清理均经句柄. exists/updated/injected 保持. | `red-ancestor`: 同复核 harness ancestor/overwrite/flip/600, success10/leaks6/exit0, 注意 harness 自身不因泄漏退非零. `h1-regression-red.stdout`: 2/1/0/1, 不安全 HOME 原返回 exists. | 下面八组 harness; `agy-final.stdout` 48/0/0/0. 新增真实内核 RLIMIT_FSIZE 写入失败回归, 原副本不变/临时文件清掉, 没替换文件 API. |
| H2 | 单层 shell 分组; Python 字符串双反斜杠保留 sed 回引/printf 换行/物理 RUN 续行; 保留版本相等门禁/sha512sum/最后支持文件. | `sh -n /tmp/rework-review-p3/generated-run.sh`, `generator-red.stdout` exit2; 有效红态两条生成器回归, 结构断言失败且正确样例也不能安装. | `generator-check.py` 写 base.Containerfile/11 个 run-NN.sh, 逐个 sh -n, 三条 sed 实跑; `generator.stdout` exit0. `TemplateTest.test_generated_*` 两条: 版本错/摘要错不写标记, 全成功才写标记与 payload. |
| 小1 main 装配 | 公开 main 缺 podman exit2, 无容器副本落盘; 不替换 require_command/锁/分发. | `UpdateCommandTests.test_main_without_podman_exits_two`, 冻结源 exit4 导致断言失败. | 同用例绿态见 regression-green/agy-final. 临时真 git 仓库 + 只替换外部 shutil.which 的 podman 可用性. |
| 小2 异常运行记账 | VALIDATION 补 00:26:46/00:26:58 两条, 原始统计/作废原因/不计对照写清. | `doc-check.py /tmp/rework-review-p4/VALIDATION.md`, doc-red exit1. | `doc-check.py docs/changes/agy-default-sandbox/VALIDATION.md`, doc-green exit0, 文档检查非 unittest. |
| 小3 SHA256SUMS | 不破坏只读原件, 新副本中的校验表用实际相对文件名. | 在旧 source-snapshot 执行 sha256sum -c SHA256SUMS, snapshot-red exit1. | `cd /tmp/agy-evidence-rework/round3/snapshot-corrected && sha256sum -c SHA256SUMS`, snapshot-check 两项 OK/exit0. |
| 小4 源提示 | 缺失和不可用统一经真实 read_host_agy_token, 打固定原因/不复制/未登录; birth/重入/list 都先要求准备合规宿主源, 再更新, 不暗示不合规源也可补. | HostSourceTests.test_missing_source_reports_absent_without_touching_podman 冻结源无提示而失败; list absent 旧提示也失败. | 同用例 + 不可用源原回归 + list 新回归, 见 regression-green/agy-final/targeted-final. |
| 小5 status/list | 真记录 agy 透出, list 旧记录明确未知, 不断言未登录; 测试从公开 list main 与 podman_container_state 读真实记录. | TestListRunningEntries.test_agy_new_record_and_legacy_unknown 在旧文案/旧记录两场景失败; 另实删 status 的 agy 透出会使新记录断言失败, 见 mutation-status.stdout. | 同用例覆盖 injected/absent/无字段; regression-green/quick10, 不 mock 持久层. |
| 小6 探测未知 | image inspect 非零抛脱敏 TemplateError, update 明确结果未知; 正常返回但缺 label 才是不支持. | UpdateCommandTests.test_nonzero_image_probe_is_unknown_not_unsupported 冻结源误报缺标记, 断言失败. | 同用例 + BirthGateTests 正常空标签/不能执行回归, regression-green/agy-final. |

## 统一计数

下表顺序 Ran/failures/skipped/exit, errors 均为0. 失败事件可能来自 subTest, 不等于失败方法数.

| 原件 stem | Ran | failures | skipped | exit |
| --- | --- | --- | --- | --- |
| agy-final | 48 | 0 | 0 | 0 |
| targeted-final | 74 | 0 | 0 | 0 |
| combined5 | 151 | 3 | 1 | 1 |
| quick10 | 143 | 0 | 0 | 0 |
| m04m07m09 | 38 | 1 | 0 | 1 |
| regression-red-valid | 6 | 7 | 0 | 1 |
| regression-green | 6 | 0 | 0 | 0 |
| h1-regression-red | 2 | 1 | 0 | 1 |

combined5 唯一失败仍是 LifecycleTests.test_verified_birth_reentry_uses_frozen_snapshot_not_latest_template (1) 与 ResumeTests.test_new_and_old_ready_resume_are_separate 的两种 legacy (2). m04 唯一失败仍是 test_unreachable_netns_reported. 不修/不删断言/不绕过. 跳过仍是显式镜像未批准的原生容器解析验收.

## H1 并发全量数据

| run-dir | iterations | success | refused | other_error | leaks | harness exit |
| --- | --- | --- | --- | --- | --- | --- |
| ancestor-fresh-flip | 600 | 325 | 275 | 0 | 0 | 0 |
| ancestor-fresh-idle | 600 | 600 | 0 | 0 | 0 | 0 |
| ancestor-overwrite-flip | 600 | 121 | 479 | 0 | 0 | 0 |
| ancestor-overwrite-idle | 600 | 600 | 0 | 0 | 0 | 0 |
| author-leaf-fresh | 1000 | 723 | 277 | 0 | 0 | 0 |
| author-leaf-overwrite | 1000 | 111 | 889 | 0 | 0 | 0 |
| leaf-fresh-flip | 600 | 394 | 206 | 0 | 0 | 0 |
| leaf-overwrite-flip | 600 | 115 | 485 | 0 | 0 | 0 |
| red-ancestor | 600 | 10 | 200 | 390 | 6 | 0 |

每组保留 summary.json/victim.log/attacker.log/真实文件, 同名 stdout/exit. red-ancestor 是改前, 其余为改后. 祖先/叶各模式非零 success, idle600/600, 不是全拒绝假绿.

复核 harness 命令模板 (level=ancestor/leaf, mode=overwrite/fresh, attacker=flip/idle, 参数同原复核):

```sh
uv run --no-project --offline python /tmp/rework-review-p3/agy_ancestor_swap_race.py --role run --run-dir /tmp/agy-evidence-rework/round3/<tag> --flip-level <level> --iterations 600 --mode <mode> --attacker <attacker> --time-budget 90
```

作者原叶 harness 两模式:

```sh
uv run --no-project --offline python /tmp/agy-race-diag/agy_parent_swap_race.py --role run --run-dir /tmp/agy-evidence-rework/round3/<new-tag> --iterations 1000 --mode <overwrite-or-fresh> --attacker flip --time-budget 90
```

不要用已有 tag 重跑, harness 会重建它自己的 root. 新取 tag 或在 round3 新子目录下跑.

## 快层复跑命令

```sh
uv run --no-project --offline python -m unittest -v tests.test_swt_agy tests.test_agent_templates tests.test_swt_list
uv run --no-project --offline python -m unittest -v tests.test_swt_agy tests.test_agent_templates tests.test_agent_templates_fixture tests.test_agent_templates_codex_validation tests.test_agent_templates_safety
uv run --no-project --offline python -m unittest -v tests.test_swt_list tests.test_swt_birth_env tests.test_swt_stage_env tests.test_env_docs tests.test_swt_llm_select_mount tests.test_old_mechanism_retired tests.test_swt_m08_delivery tests.test_swt_m08_headed tests.test_swt_web_access tests.test_swt_novnc_access
uv run --no-project --offline python -m unittest -v tests.test_swt_m04.ArgumentGuardTestCase tests.test_swt_m09.TestWsFrameDecode tests.test_swt_m07.TestPredicates tests.test_swt_m07.TestRequirementsParse tests.test_swt_m07.TestDisplayRequirementsBrowser tests.test_swt_m07.TestBuildIdAndSlug tests.test_swt_m07.TestGenerate tests.test_swt_m07.TestStageContextExcludes
uv run --no-project --offline python /tmp/agy-evidence-rework/round3/generator-check.py
```

## 结论范围与复核缺口

- 目录句柄防止这条链上的软链替换重定向写入, 不阻止同用户移动已钉目录, 不保证移动后凭据仍在原字符串路径. HOME 以上只拒软链, 不改属主/权限. HOME 起不安全目录拒绝而非接管. install_payload/只读 token check/宿主源路径的竞态不在本轮修复范围.
- 镜像只验证生成文本及隔离安装脚本, curl 是外部边界假响应, 真 sha512sum/install/chmod/文件层实跑. 未构建镜像/未运行官方二进制/未验证真实 root 与 bolo 场景, 不宣称真实凭据已可用.
- 作者自查 diff/调用方/旧套件, 没有把自查称为独立复核. 已向规定 host 会话发只读独立复核请求, 信件 913abad854b04792b364c7dde3d61a1b; 本轮禁止联网, 未启动调用网关的新代理. 独立复核与用户验收尚未完成.
- 源码/测试最终哈希另存 round3/SHA256SUMS, 总汇 summary.json. 原件随容器 rm 可能消失; 本仓文档不冒充原始日志.

六项有效红绿的精确复跑入口: `sh /tmp/agy-evidence-rework/round3/replay-tests.sh`. 仓库根运行是绿态 6/0/0/0, `round3/red-source` 下运行是冻结红态 6/7/0/1. 文档检查/快照检查/并发 harness 不混入 unittest 的 Ran 数.
