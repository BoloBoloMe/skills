# 第三轮返工增量独立复核 (agy-round3-review)

复核性质: 未提交工作区独立审核. 基准 `HEAD=37a6bf8ce851439372b18cff88987fc3394e9725` (实跑 `git rev-parse`, 复核期间未变).
差异来源: `git diff HEAD --` (17 个 tracked 文件, 839 insertions / 14 deletions) + 未跟踪 `tests/test_swt_agy.py` 与 `docs/changes/agy-default-sandbox/`.
复核者: 独立会话 `01a237c0-aa81-71a5-ba94-bb308735e55e`, 未参与实现. 只读源码/测试/作者证据; 未建容器/netns, 未构建拉镜像, 未联网, 未装依赖, 未改 `~/.agents/skills`, 未 commit/stash/reset; `/tmp/agy-evidence-rework` 与 `/tmp/rework-review-p3` 只读 (未在其中写入任何文件, 运行的 import 命中已有 `.pyc`, 未产生新 `__pycache__`).
本轮原件: `/tmp/round3-review-p3/` (含 `# cmd/# UTC/# exit` 头与 exit 码). 作者自报数字全部未采信.

## 硬阻断

**无.** 上轮两条硬阻断 H1 (X3a 祖先层软链替换) 与 H2 (base Containerfile 不可构建) 均已闭合, 见"已核实通过" 1 与 2.

## 已证实缺陷 (次要)

1. **ROUND3.md 对 `initial-tests` 的作废原因部分不准确**: `ROUND3.md:11` 说 "三个错误来自原夹具没有建立容器 HOME". 我读 `round3/initial-tests.stdout`: `test_fresh_injection_persists_record_and_uses_full_id` 与 `test_first_confirm_fills_missing_copy_and_record` 是 `AGY_ERR_DIR_OPEN` (缺 HOME, 与作者说法一致), 但 `test_support_marker_probe_reads_label_only` 是**旧期望未更新** (它调 `image_agy_supported` 期待 `False`, 新实现按非零返回码抛 `TemplateError`). 影响: 作废原因把一条"测试期望随实现更新"错记成夹具问题, 不掩盖真红.
2. **无效/中间运行清单不完整**: `round3/agy.stdout` (Ran 46, 1 failure) 与 `round3/targeted.stdout` (Ran 71, 1 failure) 未出现在 `ROUND3.md` 的作废清单, 也没有列入计数表. 我读了失败内容: 两者都是同一条真红 `test_main_without_podman_exits_two` (`4 != 2`), 即小项 1 修复前的中间态, 已被 `agy-final` (48/0/0/0) 与 `targeted-final` (74/0/0/0) 取代. 结论: 属漏列而非掩盖 (它们恰恰是红态证据), 但清单应写全, 否则复核者无法对齐每个非零 exit.
3. **`image_agy_supported` docstring 窄于实现**: `template.py:445-455` docstring 写 "inspect 命令不能执行/超时时抛 TemplateError ... 标记缺失或非 1 返回 False", 实现却是**任何非零返回码**都抛 (含镜像不存在), 只有 `returncode == 0` 且输出为空才返回 False. 交付说明应写准 (影响: 镜像不存在这类输入得到 "结果未知" 而不是 "缺标记", 语义正确但文档口径不符).
4. **非映射 OSError 的残余出口未写进交付说明**: `runtime.py:330-337` 只映射 ELOOP/ENOTDIR (→ `AGY_ERR_SYMLINK`), ENOENT (→ `AGY_ERR_DIR_OPEN`), EEXIST (→ `AGY_ERR_TARGET_EXISTS`), 其余 (EFBIG/EACCES/ENOSPC/EMFILE...) 仍以裸 `OSError` 离开 `agy_token`, 由 `runtime.main` 统一成 "FAIL 模板安装/验收失败, 原始诊断已隐藏" exit 2, 宿主报 "原因未知, 结果未知, 须复核容器副本". 作者新回归 `test_failed_update_cleans_temporary_and_preserves_copy` (`tests/test_swt_agy.py:424-446`, 真实 `RLIMIT_FSIZE`) 正好固化了这条路径 (测试里显式 `except OSError: exit 2`). 行为安全 (不泄露/原副本保留), 但 `ROUND3.md:87` 的范围声明没提这条出口.

## 判断性

1. **退出码口径只在一条命令上改变**: `swt.py:6422-6427` 只对 `agy-auth-update` 把 `SwtEnvError`(4) 转成 `PreconditionError`(2), 其他命令缺依赖仍是 4. 这是任务明确要求且 `ROUND3.md:8` 已声明, 但会造成命令间不一致, 后续若要统一需另议.
2. **`token check` 仍走 `checked_path` 字符串检查**: `agy_copy_state` (`runtime.py:204-230`) 与写入路径解耦, 只读无写入风险; 但 `inject_agy_for_birth` 用它的结果决定 "记录收敛为 exists", 探测与落记录之间可漂移. `ROUND3.md:87` 已把只读 token check 列为不在本轮修复范围, 可接受.
3. **HOME 以上的目录只拒软链**: 逐段 open 时 `in_home` 只对 HOME 及其下两级校验属主/权限 (`runtime.py:283`), `/home` 等上级只靠 `O_NOFOLLOW`. 若镜像把 `/home` 设为可写, 同用户可替换 HOME 目录项 (不支持 rename 已打开 fd 的重定向, 但会换掉后续调用的目标). 属声明内的信任边界, 不算缺口, 提示后续若要更强可加属主校验.
4. **若真实 agy 自己把 `.gemini`/`antigravity-cli` 建成软链, 新代码会拒绝注入** (fail-closed, `AGY_ERR_SYMLINK`), 是否与真实 agy 行为冲突未验证 (真容器缺口). 现存文档已声明软链一律拒绝, 口径自洽.
5. **新回归测试引入 `uv` 子进程**: `test_failed_update_cleans_temporary_and_preserves_copy` 用 `subprocess.run(["uv", "run", "--no-project", "--offline", "python", "-c", ...])`; 行为真实 (真实内核限流), 但比同套件其他用例重且依赖 PATH 里的 `uv`. 仍属既有工具链, 不算引入新栈.
6. **两处遗留桩**: `tests/test_agent_templates_safety.py:782` 的 `agy_gate` 桩仍无断言 (上轮已记, 未扩大); `AgyGateBirthTests` 仍以 `swt.container_exists` 桩表达 "容器已存在" (上轮判断, 未变). 都不影响本轮结论.
7. **证据目录里 4 条"未列"非零 exit 属预期红态**: `doc-red`/`snapshot-red`/`generator-red`/`h1-regression-red`/`regression-red-valid`/`mutation-status` 都是小项红态与变异检查, `ROUND3.md` 表格已按项对应 (个别只写了文件名). 只有上面"已证实缺陷 2"的两条属漏列.

## 已核实通过

1. **H1 闭合 (逐段 dirfd)**, 我用自己的 harness (`/tmp/rework-review-p3/agy_ancestor_swap_race.py`, 只设 `runtime.HOME`/`AGY_SUPPORT_FILE` 环境接缝, `checked_path`/`agy_token`/文件写入全真实, 独立子进程真实 rename+symlink, 无钩子/无 sleep/无预设返回值; 断言 = 成功返回时 evil 目录不得收到本次唯一 payload). 本轮 600 次 × 4 组, 原件 `/tmp/round3-review-p3/runs/2026*-{ancestor-overwrite,ancestor-fresh,leaf-overwrite,ancestor-idle-control}/`:
   - ancestor + overwrite + flip: success 183, refused 417, other_error 0, **leaks 0**.
   - ancestor + fresh + flip: success 301, refused 299, other_error 0, **leaks 0**.
   - leaf + overwrite + flip: success 63, refused 537, other_error 0, **leaks 0**.
   - ancestor + idle 对照: success 600, **leaks 0**.
   - 对照红 (冻结 `round3/red-source`, runtime.py 哈希 `dc5461b6...`, 即上轮叶层修复后状态): ancestor + overwrite + flip 600 次 → success 63, **leaks 38** (`round3-review-p3/runs/redsource-ancestor-overwrite`, 用于证明红态真实且 harness 未退化).
   - 判定 (a): 是, 从 `/` 起逐段 `os.open(..., O_DIRECTORY|O_NOFOLLOW, dir_fd=parent_fd)` 到 `HOME/.gemini/antigravity-cli` (`runtime.py:260-285`), 新建目录也经 `os.mkdir(..., dir_fd=parent_fd)` (`:272`).
   - 判定 (b): 是, 目标状态在**叶句柄**上重查: `os.stat(filename, dir_fd=parent_fd, follow_symlinks=False)` + 软链/常规/600/属主逐项 (`runtime.py:287-300`), 不再用 `checked_path` 的旧结论授权写入.
   - 判定 (c): 无, 写入/换名/临时清理全部走相对名 + dir_fd (`:304-325`, `finally` 的 `os.unlink(temporary, dir_fd=parent_fd)` `:343`); 唯一绝对路径是只读打开 `/`.
   - 判定 (d): 竞态相关的 ELOOP/ENOTDIR/ENOENT/EEXIST 都有固定映射 (`:328-336`), 本轮 4 组运行 `other_error` 全为 0 (上轮同 harness 是 167-390), 说明竞态错误已被固定原因吸收; 其余 errno 仍是裸 OSError 出口 (见"已证实缺陷 4"), 由 `runtime.main` 统一脱敏, 不逃出退出协议 (仍 exit 2, 宿主按"结果未知"处理).
   - 判定 (e): 无误拒. 实测 HOME 0755 + 已存在 `.gemini` 0755 + 正确属主 → 注入/覆盖/exists/check 全部正常 (`/tmp/round3-review-p3/perms-check.txt`); 组可写 `.gemini` (0775) 被拒 (fail-closed, 预期).
2. **H2 闭合 (生成器)**, 我自己生成并逐个检查:
   - 生成 101 行 `BASE.Containerfile`, 11 段 RUN, **每段 `sh -n` 全部 OK** (含 agy 段 19 物理行 / 18 续行, 无提前断行); 生成文本无 `chr(1)`, 无 `{{`/`}}`.
   - 自造 manifest 实跑三条 sed 提取: `version=1.5.22`, `url=...agy-1.5.22-linux_amd64.tar.gz`, `sha512=abc123def456`; 版本 1.5.23 时 `match=no` (钉扎门禁有效).
   - 原件: `/tmp/round3-review-p3/{generator-check.txt,generator-check2.txt,BASE.Containerfile,agy-run.sh,manifest.json}`.
   - **新增回归测试真的会红** (变异检查, 不改仓库): 把 `BASE_CONTAINERFILE` 的 `\\1` 改回 SOH → 两条生成器测试 **2 failures**; `\\n` 改回真换行 → 1 failure (RUN 段解析报错); 单花括号改回 `{{` → 2 failures; 还原后复跑全绿 (`/tmp/round3-review-p3/mutation-check2.txt`). 变异采用与 `ROUND3.md` 描述的返工方向相反的三个单点改动, 逐项命中.
   - 说明: 变异检查第一次尝试 (`mutation-check.txt`) 因函数 `__globals__` 与 runner 重新 `setUpClass` 而无效 (三种变异都仍绿), 那次原件不作结论; 有效原件是 `mutation-check2.txt` (先 `setUpClass` 再禁用重载).
3. **六小项 6/6 通过** (逐项自验):
   - 小 1 main 缺 podman exit 2: `tests/test_swt_agy.py:978-989` 经 `swt.main(["agy-auth-update", ...])` 断言 exit 2 + 提示含 "podman" + 未落容器副本; 只替换 `shutil.which` (外部可用性探测) 与真实 `git init` 建立的仓库 (`/tmp/round3-review-p3/runs/agy.txt` 全绿).
   - 小 2 VALIDATION 补记失效运行: `VALIDATION.md:56` 列出 `00:26:46` (success 74/other 474/leaks 1) 与 `00:26:58` (success 0/other 600/leaks 0), 写明早于 00:29:05 HOME 接缝修正, 不计对照; 与我上轮读到的原始 `summary.json` 一致.
   - 小 3 SHA256SUMS 可直接 `-c`: `round3/snapshot-corrected` 用实际文件名后 `sha256sum -c SHA256SUMS` → 2 项 OK / exit 0; `round3/SHA256SUMS` 对 `final-source/` 同样逐项 OK (`/tmp/agy-evidence-rework/round3/final-check.stdout`).
   - 小 4 源缺失与不可用文案统一: 两条路径都经真实 `read_host_agy_token` (`swt.py:1879-1892`), 非更新模式统一打 "宿主凭据不可用 (...) ... agy 未登录"; `test_missing_source_reports_absent_without_touching_podman` 与 `test_unusable_source_skips_copy_but_continues_birth` 断言同一文案; 覆盖模式仍前置拒绝.
   - 小 5 status/list 透出: `swt.py:5968-5977` list 分项 + `podman_container_state` 的 `agy` 字段; `tests/test_swt_list.py:247-274` 从真实 list main 与 `podman_container_state` 读真实记录, 覆盖 injected/absent/无字段三种, 旧记录报"未知"而非"未登录".
   - 小 6 探测异常不再静默当不支持: `template.py:452-455` 非零返回码抛脱敏 `TemplateError`; `test_nonzero_image_probe_is_unknown_not_unsupported` 断言 "结果未知" 且不出现 "缺 agy 支持标记", 不透出 `private diagnostic`.
4. **计数与作者自报一致** (我的实跑, `/tmp/round3-review-p3/runs/`):
   - `tests.test_swt_agy`: Ran 48 / OK / exit 0.
   - combined5: Ran 151 / failures 3 / skipped 1 / exit 1; 3 条失败事件仍是同 2 个用例 (`LifecycleTests.test_verified_birth_reentry_uses_frozen_snapshot_not_latest_template`, `ResumeTests.test_new_and_old_ready_resume_are_separate` 的 legacy=False/True), 跳过唯一项仍是 `NativeContainerValidationTests.test_native_install_check_and_codex_parser_in_disposable_offline_container`.
   - quick10: Ran 143 / OK / exit 0. targeted (agy + agent_templates + list): Ran 74 / OK / exit 0.
   - m04/m07/m09 组: Ran 38 / failures 1 / exit 1, 仍是 `test_unreachable_netns_reported` 环境性失败.
5. **诚实修正到位**: `README.md:17`, `VALIDATION.md:59`, `runtime.py:241-244` 已把原先 "不重新按字符串解析父目录/父目录已防护" 改成实测范围 ("从根逐段以 O_NOFOLLOW 钉住...", "不保证被搬走目录仍在原路径", "不覆盖 install_payload/只读 token check/宿主源读取"). `ROUND3.md:87` 同口径.
6. **作废运行审计**: 4 条作废 (`regression-red` 未应用 patch, `initial-tests` 夹具缺 HOME, `new-red` 类名写错, `list-red` 假 Podman 不识别 git) 全部有原件; 我逐条核对: `regression-red` 确为对 HEAD 基线的运行 (被 `regression-red-valid` 用 `red-source` 取代, 后者我独立复现红态 38 leaks); `new-red` 是 `unittest.loader._FailedTest` 类名错误; `list-red` 是 `fake run 未预期命令: ['git', ...]` 夹具错误, 最终测试用真实 git 委托修正. 没有用"作废"掩盖真红 (见"已证实缺陷 2" 的两条漏列, 性质是补齐).
7. **测试红线 (本轮新增/修改部分)**: 未 mock 被测函数 (`agy_token`/`inject_agy_token`/`inject_agy_for_birth`/`checked_path`/`agy_copy_state` 均未被替换); 替换的只有 `swt.run`/`run_bytes`/`template.captured`/`swt.Path.home`/`swt.os.getuid`/`runtime.HOME`/`AGY_SUPPORT_FILE`/`tool_ready`/`launch.HOME`/`shutil.which`/`subprocess.run` 等外部或环境边界; 无新增 `assert_called*`/调用次数断言; 无持久层替身 (runtime 记录/收据/宿主源/容器副本均为临时目录真实文件); 无预设返回值自证 (`FakeContainerAgent` 把 token/check 路由进真实 `runtime.main`, 生成器测试用真实 shell + 假 curl 二进制); 无新增 skip; 测试 diff 无删除断言 (safety 套件唯一 `-` 行是把 `inject_agy_for_birth` 加进既有元组).
8. **范围判断**: `tests/test_swt_list.py` 的 30 行属要求内 (list/status 透出是 `delivery.md:18` 已声明行为, 上轮 S5/小 5 的修复配套); `tests/test_agent_templates.py` 的 69 行为 H2 硬阻断的回归测试, 加在既有 image-prep 套件里, 未改产品行为 → 不越界.
9. **来源一致**: `round3/final-source/` 与当前工作区逐文件 SHA256 相同 (runtime.py/swt.py/template.py/image-prep.py/三个测试/VALIDATION.md/ROUND3.md 共 9 个文件全部 SAME), `round3/SHA256SUMS` 可逐项 `-c`; 冻结红态 `red-source` 的 runtime.py 哈希 `dc5461b6...` 与我上轮记录的"叶层修复后"状态一致, 红态来源可信.

## 未验证范围

- 真容器/真 root/真 Podman: 未建容器, `podman exec --user root ... token` 的真实行为与真容器内竞态未复现; H1 的结论建立在隔离目录 + 真实文件 API + 真实并发进程上.
- 镜像构建: 未构建/未拉取 (网络未批准); H2 只验证生成文本, `sh -n`, 隔离安装脚本与假 curl 响应, 未运行官方二进制/真 sha512sum 对真 payload.
- 真实 Google 凭据/登录/续期/多容器并发/真实模型任务/Pi 委派任务未验证; T6 (真实 podman `--format` 输出形态) 仍未验证.
- pytest 风格快件与全部 e2e 未跑.

## 汇总

- 硬阻断: **0 项**; 上轮 H1/H2 均已闭合 (H1: 我 4 组 600 次 leaks 全 0, 冻结红态 38 leaks; H2: 11 段 RUN `sh -n` 全 OK, 三条 sed 提取正确, 回归测试对三种单点回退均变红).
- 已证实缺陷 (次要): 4 项 (ROUND3.md 对 initial-tests 作废原因部分不准, 两条中间红态运行未列, docstring 窄于实现, 非映射 OSError 出口未写入范围声明).
- 判断性: 7 项 (退出码仅一条命令改口径, token check 仍字符串检查, HOME 以上只拒软链, 真 agy 软链行为未知, 测试引入 uv 子进程, 两处遗留桩, 其余非零 exit 属预期红态).
- 已核实通过: 9 组 (H1(a)-(e), H2 生成与回归可变红, 六小项 6/6, 计数与失败/跳过逐条一致, 诚实修正, 作废清单审计, 测试红线, 范围判断, 证据来源一致).
- 结论: 源码层两条硬阻断已闭合, 六小项 6/6, 无新硬阻断; 可进入镜像批次, 但镜像批次本身仍需网络批准后的真实构建与真容器复验.
- `HEAD` 仍 `37a6bf8ce851439372b18cff88987fc3394e9725`; 本轮只新增本文件, 未改源码/测试/其他文档.
