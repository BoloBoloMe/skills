# 返工批次独立复核 (agy-rework-review-r2)

复核性质: 未提交工作区独立审核 (作者全部改动仍在工作区, 不是提交). 基准 `HEAD=37a6bf8ce851439372b18cff88987fc3394e9725` (实跑 `git rev-parse`, 复核期间未变).
差异来源: `git diff HEAD --` (15 个 tracked 文件, 709 insertions) + 未跟踪 `tests/test_swt_agy.py` (44 条) 与 `docs/changes/agy-default-sandbox/`.
复核者: 独立会话 `01a237c0-aa81-71a5-ba94-bb308735e55e`, 未参与实现. 只读代码与作者证据; 未改作者文件, 未提交, 未建容器/netns, 未构建/拉镜像, 未联网, 未装依赖, 未注入真实凭据; `/tmp/agy-race-diag` 与 `/tmp/agy-evidence-rework` 只读.
本轮原件: `/tmp/rework-review-p3/` (含 exit 码), 一次性探针脚本也在该目录.
说明: 作者自报数字全部未采信, 下列结论均来自我自己的实跑或原始数据读取.

## 硬阻断

### H1 [已证实] X3a 未闭合: dirfd 只钉住叶目录, 叶的父目录仍按字符串解析, 祖先层软链替换后仍泄漏

- 位置: `workflow/use-sandbox-worktree/scripts/agent_config/runtime.py:253` (`state = agy_copy_state(HOME)`), `:258` (`path = checked_path(HOME, AGY_TOKEN_REL, create=True, owner=owner)`), `:269` (`parent_fd = os.open(str(path.parent), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)`), `:274-287` (dir_fd 内建临时文件 + `os.rename(..., src_dir_fd=parent_fd, dst_dir_fd=parent_fd)`), `:290-302` (新副本 `os.open(filename, ..., dir_fd=parent_fd)`).
- 事实: `O_NOFOLLOW` 只作用于 `os.open` 的**最后一个**路径分量. 因此钉住 `.../.gemini/antigravity-cli` 能挡住"叶目录被换软链", 但 `str(path.parent)` 这一次字符串解析仍会跟随被替换的祖先目录 (`.gemini`), 后续所有 dir_fd 相对写都会落进祖先软链的目标.
- 代码与文档的宣称因此过宽: `runtime.py:241-244` docstring "不再按字符串路径重新解析父目录; 字符串路径事后被翻转也写不到软链目标", `docs/changes/agy-default-sandbox/README.md:17` "写入经 dirfd 钉住已检查目录 (X3a/G10), 不重新跟随软链".
- 我的合规并发复现 (只设 `runtime.HOME`/`AGY_SUPPORT_FILE` 环境接缝; `checked_path`/`agy_token`/文件写入全真实; 独立子进程真实 `rename`+`symlink` 翻转; 无钩子/无 sleep 注入/无预设返回值; 断言 = 成功返回时 evil 目录不得收到本次唯一 payload):
  - A `--flip-level ancestor` (翻转 `home/.gemini`), overwrite, 600 次: 成功 49, **leaks 38** (all `updated`), 泄漏占成功调用 78%.
  - B `--flip-level leaf` (翻转 `home/.gemini/antigravity-cli`, 作者修的那一层), overwrite, 600 次: 成功 157, **leaks 0** → 修复在其目标层确实有效.
  - C 对照 `--flip-level ancestor --attacker idle`: 600/600 成功, **leaks 0** → 假阳性排除.
  - D `--flip-level ancestor`, fresh, 600 次: 成功 26, **leaks 7** (all `injected`) → 新副本分支同样泄漏.
  - 原始输出: `/tmp/rework-review-p3/runs/2026*-A-ancestor-overwrite/{summary.json,victim.log,attacker.log}` (同目录 B/C/D), 命令与 exit 见 `/tmp/rework-review-p3/runs/*.stdout`; 脚本 `/tmp/rework-review-p3/agy_ancestor_swap_race.py`.
  - 泄漏实物: `.../A-ancestor-overwrite/root/evil/antigravity-cli/antigravity-oauth-token`, mode 600 uid 1001, 内容 `TOKEN-00000592`; 调用返回 `{"status":"updated"}`.
  - 第二批复跑 (带 "# cmd/# UTC/# exit" 头, exit 均为 0): A2 祖先层 overwrite 600 次 → 成功 45, **leaks 30**; B2 叶层 overwrite 600 次 → 成功 197, **leaks 0**; C2 祖先层 idle 对照 → 600/600 成功, **leaks 0**; D2 祖先层 fresh 600 次 → 成功 21, **leaks 5** (all injected). 原件 `/tmp/rework-review-p3/runs/20261203T*-{A2,B2,C2,D2}-*.stdout` (含 exit 码) 与同名目录 `summary.json`.
- 作者的绿态为什么没发现: `g10-recheck/20261203T003226Z-postfix-{overwrite,fresh}-flip-1000` 的 attacker 日志 errno 直方图为 `{"17":131,"39":2}` / `{"17":63,"39":1}`, 与我的**叶层**翻转签名一致 (我的 A 祖先层只有 1 个 error) → 作者复跑只翻了叶层, 未测祖先层.
- 结论: X3a 按"检查后按字符串重新解析父目录"这一风险**未闭合**. 需沿目录链逐段钉 dirfd (先 `openat(.gemini, O_DIRECTORY|O_NOFOLLOW)`, 再 `openat(fd, "antigravity-cli", O_DIRECTORY|O_NOFOLLOW)`, 写入与换名都用该 fd), 或等价地在写入前用 dirfd 复检每一段; 并在修复后用同一 harness 的 `--flip-level ancestor` 取得 leaks=0.
- 证据级别: 实跑 (合规并发) + 代码阅读; 未在真容器/root 下跑 (见未验证范围), 但机制只依赖容器内 bolo 对自己 `~/.gemini` 的写权限.

### H2 [已证实] image-prep 的 base Containerfile 生成结果不可构建 (三处独立缺陷)

- 位置: `workflow/use-sandbox-worktree/scripts/image-prep.py:322,326,327,328` (`|| {{ echo ...; exit 1; }}`), `:323-325` (sed 反向引用), `:336-339` (`printf '#!/bin/sh\nexec ...\n'`), `:340` (`LABEL run.sandbox-worktree.agy-support="1"`); 生成器 `BASE_CONTAINERFILE` (`:267`) 是普通字符串, **不走任何 format 模板**, 且漂移自检 `:377-380` 只查子串, 抓不到下列问题.
- 缺陷 1 (致命): 源码里的 `\1` 是 Python 八进制转义, 渲染后变成 SOH 控制字符 (`chr(1)`). 实测生成文本: `sed -n 's/.*"version"...".*/\x01/p'`; 于是 `version/url/sha512` 永远取不到真值 → `[ "$version" = "$AGY_CLI_VERSION" ]` 必然失败, 构建立即中止.
- 缺陷 2 (致命): `printf '#!/bin/sh\nexec ...\n'` 里的 `\n` 同样被 Python 解释成真实换行, 生成出的 Dockerfile `RUN` 在第 53 行之后裂成 6 个物理行且没有 `\` 续行 (实测: 第 53 行 `printf '#!/bin/sh` 结束于未闭合单引号, 第 54/56/58 行会各自成为一条 Dockerfile 指令) → podman 解析报未知指令.
- 缺陷 3 (诊断失真): `{{`/`}}` 原样进入 shell. 实测 `sh -c 'false || {{ echo GOT; exit 1; }}'` → `{{: not found` (退出 1), 即所有 `AGY-MANIFEST-UNREACHABLE`/`AGY-PIN-MISMATCH`/`AGY-DOWNLOAD-FAILED` 文案都不会出现, 换成 shell 报错; 成功路径不受影响.
- 原件: `/tmp/rework-review-p3/containerfile-check.txt` (生成文本 + `chr(1)` 检测 + 跨行清单), `generated-run.sh` (`sh -n` → `Syntax error: Unterminated quoted string`, exit 2), `brace-exec.sh`/`brace-ok.sh` (单/双花括号执行对照).
- 与上游对照: `/tmp/agy-evidence-rework/g9-install-sh/install.sh:130-138` 的 `parse_json_key` 与作者 sed 同式 (shell 单引号里 `\1` 原样到 sed), 所以这是 Python 字面量转写错误, 不是方案错误; 修法是把 `\1`/`\n` 写成 `\\1`/`\\n`, 花括号改单层 `{ ...; }`.
- 结论: 修好参数化之前, 基础镜像批次不可能产出带 agy 的镜像; 而新 birth 门禁 (`swt.py:4040-4042`) 又要求该标记 → 阻断镜像批次.
- 证据级别: 代码阅读 + 本地生成文本/`sh -n` 实跑 (未构建镜像, 不需要网络与容器即可判定).

## 已证实缺陷 (次要)

1. **T8 未闭合**: 新子命令的 CLI 装配仍无测试. `tests/test_swt_agy.py` 全部用例直接调 `swt.agy_auth_update(...)` 或 `parse_args`, 没有一条经 `swt.main(["agy-auth-update", ...])` 走 `require_command("podman"/"uv")` + `acquire_lock` + 分发 (`swt.py:6424-6427`). 位置: `tests/test_swt_agy.py:751-940`; 证据: `grep -n "swt.main(\[" tests/test_swt_agy.py` 无命中. 影响: 新命令若漏了 require_command/锁, 套件不会红.
2. **VALIDATION 证据表漏列两条异常 run**: `g10-recheck/20261203T002646Z-flip-overwrite600` (leaks 1, other_error 474) 与 `20261203T002658Z-idle-overwrite600` (success 0, other_error 600) 未在 `VALIDATION.md:35` 出现. 我读了原始 `summary.json`: 前者 `other_errors` 为 `FileNotFoundError`/`FileExistsError` 混合, 后者 600 条全是 `FileExistsError` — 都发生在 `agy_copy_state` 的 HOME 接缝修复 (快照 UTC 00:29:05) **之前**, 属失效 harness/旧代码状态. 结论不受影响 (见"已核实通过"第 6 条), 但证据表应显式标注作废, 否则留下无法解释的 1 vs 4 与 success=0.
3. **源码快照的 `sha256sum -c` 按存盘形态跑不通**: `/tmp/agy-evidence-rework/g10-recheck/source-snapshot/SHA256SUMS` 里写的是仓库相对路径 (`workflow/.../runtime.py`), 实际文件名是 `runtime.py.pre-x3afix`, 直接 `-c` 报 `FAILED open or read` (exit 1). 把两个快照文件按实际文件名重算, 哈希与 SHA256SUMS 逐字相同 (`runtime.py.pre-x3afix` = `6d2caa39...`, `swt.py.pre-x3afix` = `835c346b...`), 当前仓库文件哈希已不同 (`dc5461b6...` / `f667890c...`) → 快照与"修复前/已修复"的关系可验证, 只是校验命令不可直接复跑. 建议补一行映射说明或改存相对快照目录的路径.
4. **`inject_agy_token` 非更新模式下"源缺失"与"源不可用"的告知不一致**: `swt.py:1880-1885` 缺文件时直接 `return "absent"` 且不打印; `swt.py:1886-1893` 其它不可用会打 `[SWT] agy: 宿主凭据不可用 (...)`. Q7=A 语义都正确, 只是缺文件时少一行固定原因, 交付时无法区分"没有文件"与"文件不合规".

## 判断性

1. **X1 之后的状态语义**: `token update` 在无副本时回 `injected`, 有合法副本回 `updated`; 宿主 `inject_agy_token` 只把 `exists` 当失败 (`swt.py:1913-1914`). 语义自洽, 但 `agy.auth` 现在承载"这次调用做了什么"而非"当前状态": 同一容器连续两次 update 会得到 `injected` → `updated` 两个值, 记录值不表示副本是否合法. `delivery.md:18` 已按四种取值解释, 可接受; 若后续要按记录判断可交付性, 需另外的字段 (仅提示, 不要求本轮改).
2. **更新分支不在 dirfd 后复检目标属性**: `state` 由 `agy_copy_state` 在 `os.open(parent)` 之前判定 (`runtime.py:253-258`), dirfd 打开后直接建临时文件并换名 (`:274-287`). 期间目标被换成 0644/他人属主时仍会被换名覆盖 (不泄漏内容, 因为 rename 不跟随软链). 属窄化后残留的 TOCTOU, 与 H1 同一修法可一并收口.
3. **`agy_running` 仍是检查时点 (C9 未闭合)**: `swt.py:1944-1947` 探测 + `swt.py:2041` 只在确认前调用一次, 写入后不复检; 用户可在检查后立刻启动 agy. 文档已写明"前提: agy 已退出", 风险未扩大.
4. **C8 决策记录未补齐**: `docs/adr/0009-swt-five-subcommands-decision-receipt.md` 仍写"五个子命令", 新增第 6 个 `agy-auth-update` 只有 `REQUIREMENTS.md:53-54` 的 Q7/Q8 与 R6, 没有 ADR/decision 记录. 属文档批次, 不影响代码 (按 item7 不计本轮违规, 仅提示).
5. **`image_agy_supported` 的 docstring 已改对**: `template.py:445-449` 现写明"不能执行/超时时抛 TemplateError, 不静默当不支持", 与 C4 修复一致 (已核实通过), 保留此条仅为记录改动已吸收.
6. **T7 未变**: 新测试仍用 `mock.patch.object(self.swt.Path, "home", ...)` (`tests/test_swt_agy.py:579,741`) 全局替换 `pathlib.Path.home`; `HostSourceTests` 里 `inject_agy_token` 的源路径因此只验证了后缀常量. 建议改 `mock.patch.dict(os.environ, {"HOME": ...})` 走真实 `Path.home()`.
7. **`tests/test_agent_templates_safety.py:782` 的 `agy_gate` 桩仍未被断言**: `LifecycleTests` 用桩替换 `template.image_agy_required` 以免旧用例撞新门禁, 该桩无任何断言 (死桩). 门禁行为已由新的 `AgyGateBirthTests` 覆盖, 故只是冗余/易误导, 建议删桩或改替换 `template.captured`.
8. **`AgyGateBirthTests` 用 `mock.patch.object(self.swt, "container_exists", ...)` 表达"容器已存在"**: 这是状态探针接缝 (`swt.py:3276-3278` 仅 `podman inspect` 的薄包装), 且既有套件 (同文件 :924/:968) 同风格; 不等同红线 4 的"mock 内部协作者", 但严格说可改由 `swt.run` 的 inspect 应答表达. 仅提示.
9. **S8 的边界在文档里仍不够精确**: `agent-templates.md:23` 说固定 `AGY_CLI_DISABLE_AUTO_UPDATE=true`, 未写"只在固定入口 wrapper 内生效, 直接跑镜像内 agy 二进制不受控". 属镜像批次待落地, 文档建议加半句限定.
10. **`AGY_SUPPORT_LABEL` 两个定义**: `template.py:21` 与 `image-prep.py:44` 各写一份字符串; 现在一致, 但标签只能有一处真相源 (建议 image-prep 从 `agent_config.template` import).
11. **`BirthInjectionTests` 直接调内部函数 `inject_agy_for_birth`**: 注入与 `initialize_agent_template` 的相对顺序 (`swt.py:4213-4214`) 没有经 `birth()` 的用例覆盖 (AgyGateBirthTests 只到门禁就停). 建议补一条真实 `birth` 入口断言"注入先于模板初始化, 注入失败即 PARTIAL 且不标 born".

## 已核实通过

1. **C1 闭合 (完整容器 ID)**: `inject_agy_token(container_id)` 校验 64 位 hex (`swt.py:1877-1878`), birth 传 `record["podman-id"]` (`swt.py:1977-1979`), update 传 `guard()` 返回 cid (`swt.py:2030`, `:2075`), `probe_agy_copy`/`agy_running` 同样按 ID. 我的端到端探针 (真实 `runtime.main` + 真实文件层, 只换 Podman 进程): 全部 exec 命令含 CID (`exec_all_full_id=true`, 5 条命令), 无按名写入. 原件 `/tmp/rework-review-p3/probe_x1_c1.out`.
2. **X1 闭合 (缺凭据首次补注入)**: 同一探针: `agy.auth=absent` + 宿主源合规 → 首发 `--confirm` exit 0, 容器副本存在且内容=TOKEN, mode 0600, 记录 `{"auth":"injected"}`, stdout "原无副本, 已首次注入". 与作者 `test_first_confirm_fills_missing_copy_and_record` 一致 (该用例经真实 `runtime.main`, 不伪造状态). 原件同上.
3. **C4 闭合 (异常不逃出固定退出协议)**: `image_agy_supported` 的两处调用都被收口 (`swt.py:1962-1965` birth → `SwtError(3)`; `swt.py:2032-2035` update → `PreconditionError`), `probe_agy_copy` 同样收口 (`swt.py:1980-1983`); 新测试 `test_probe_failure_raises...`/`test_probe_failure_reports_unknown_as_partial` 覆盖. docstring 同步改正.
4. **T1 闭合 (不 mock 同文件内部协作者)**: 新测试对这些名字的替换只有 `swt.run`/`swt.run_bytes`/`swt.subprocess.run`/`swt.Path.home`/`swt.os.getuid`/`swt.container_exists`(见判断性 8) 与 `runtime.HOME`/`AGY_SUPPORT_FILE`/`tool_ready` 环境接缝; 没有替换 `inject_agy_token`/`inject_agy_for_birth`/`agy_token`/`checked_path`.
5. **T9 闭合 (集成路径过真实容器侧文件层)**: `FakeContainerAgent.run_bytes`/`run` 把 `token`/`token check` 请求路由到真实 `runtime.main` (`tests/test_swt_agy.py:96-124,150-160`), 真实临时 HOME + 真实支持标记, 不返回预设状态; `tests/test_swt_agy.py:775-795` 的 X1 用例因此能真失败/真通过 (我的探针复现了同一路径).
6. **验证证据可复核 (S1/S2)**: 我自己实跑 `tests.test_swt_agy` = Ran 44 / OK / exit 0; 4 模块基线 = Ran 101 / failures 3 / skipped 1 / exit 1 (失败仍是同 3 条事件, 2 个用例: `LifecycleTests.test_verified_birth_reentry...` 与 `ResumeTests.test_new_and_old_ready_resume_are_separate` 的 legacy=False/True); quick10 = Ran 142 / OK / exit 0; m04+m09 = Ran 15 / 1 失败; m07 六类 = Ran 23 / OK (合计 Ran 38 / 1 失败). 跳过唯一项 = `NativeContainerValidationTests.test_native_install_check_and_codex_parser_in_disposable_offline_container`, 与 `VALIDATION.md:16-17` 一致. `VALIDATION.md` 表格三行 (145/142/38) 与 `g8-final/` 三份 -final 原件逐格一致, 原件含 cmd/UTC/branch/HEAD/python/内核, 逐用例 -v 与 `# exit=`; 145=141+3+1 计数自洽 (失败事件 3 来自 2 个用例). 原件: `/tmp/rework-review-p3/runs/*.txt` 与 `/tmp/agy-evidence-rework/g8-final/`.
7. **C2 闭合 (文案单一来源)**: 拒绝文案改为 `common.py:39-49` 常量, 容器实现与宿主白名单同源 (`swt.py:1798-1802`), 不再两处手写.
8. **C3 闭合 (非法目标两模式都拒绝)**: `agy_token` 先做 `agy_copy_state`, `illegal` 时直接抛固定原因 (`runtime.py:253-256`); 非更新模式不再把目录/0644 报成 `exists`. 测试 `test_illegal_target_refused_in_both_modes_with_original_preserved` 覆盖四种非法形态且原副本保留.
9. **C5 闭合 (不再按名重复探测)**: 新门禁不再调 `container_exists` (`swt.py:4040-4042`), 只剩后续 `container_existed = container_exists(args.name)` 一处 (既有形态), 注入/探测全部按 ID.
10. **C6 闭合 (状态集合单一定义)**: `common.py:50` `AGY_AUTH_STATUSES = ("absent","injected","exists","updated")`, `delivery.md:18` 四种状态 + "无字段" 全列; `swt list` 与 `podman_container_state` 均透出 `agy` (`swt.py:4556`, `:5971-5977`).
11. **S5 闭合 (交付口径与实现一致, 且有 CLI 出口)**: 同上; `agy-auth-update` 的首次/覆盖分开表述 (`swt.py:2082-2087`).
12. **X2 闭合 (超时不再谎称未改动)**: `swt.py:1823-1833` 把 OSError ("未改动") 与 TimeoutExpired ("结果未知, 须复核") 分开; 测试 `test_timeout_reports_unknown_and_never_retries` 在真实 `run_bytes` 下只替换 `subprocess.run` 边界, 断言"结果未知", 不出现"未改动", 且只尝试 1 次.
13. **X3b 闭合**: 同上第 1 条 (所有 exec/inspect 绑定完整 ID 或经 guard 校验 ID).
14. **T2 闭合 (新门禁经公开 birth 入口断言可观察行为)**: 新增 `AgyGateBirthTests` (`tests/test_agent_templates_safety.py:1017-1117`) 走真实 `swt.birth(...)`, 只替换镜像 label 探测 (`template.captured`) 与主机凭据读取, 断言: 旧镜像全新 birth → `PreconditionError` 含"agy 支持标记"/"不重贴旧镜像标签", `runtime_file` 未创建, agent-templates 目录未创建; 带标记镜像 → 走到下一道门 (`客户端 Key 缺失`); Q8=A 的 fixed_meta 重入 (容器未建/已建) 都不触门禁. 没有 `assert_called*` 次数断言.
15. **测试红线 (本轮新增部分)**: 无新增 skip; 无删断言 (safety 套件 diff 仅新增 `AgyGateBirthTests` 与 2 行桩); 无持久层替身 (runtime 记录/收据/宿主源/容器副本均为临时目录真实文件); 无"预设返回值自证" (FakeContainerAgent 路由真实处理器); 3 条基线失败仍在, 未被修掉或绕过.
16. **Q7/Q8 已落档**: `REQUIREMENTS.md:53-54` 明确 Q7=A (宿主源不可用 → 拒绝复制但 birth 继续, 记 absent; 不得把 Podman 超时/写入失败吞成 absent) 与 Q8=A (fixed_meta 未被强制 agy); 与实现 (`swt.py:1886-1893`, `:4040-4042`) 一致, 文档未超前.
17. **install 路径未被扩散修改**: `install_payload` (`runtime.py:89-97`) 与 `checked_path` 的既有行为未变 (`AGY_ERR_SYMLINK` 常量值等于原文案), 新 dirfd 逻辑只落在 `agy_token`/`agy_copy_state`.

## 未验证范围

- 真容器/真 root/真 Podman: 未建容器 (授权禁止), 因此 `podman exec --user root ... token` 的真实行为, 容器内 root 与 bolo 同用户竞态的实战利用未复现; H1 的机制只依赖 bolo 对自己 `~/.gemini` 的写权限, 但未在真容器取得红态.
- 镜像构建: 未构建/未拉取; H2 由生成文本 + 本地 `sh -n` 判定, 未经 podman 实跑; 清单/二进制域名网络未开通.
- 真实 Google 凭据/登录/自动续期/多容器并发/真实模型任务/Pi 委派任务均未验证 (与 `VALIDATION.md` 一致).
- T6 (真实 podman `--format` 在无标签时的输出形态) 与 agent 的真实 CLI 语义 (agy-d 固定参数位置) 仍未验证.
- pytest 风格快件 (`test_swt_herdr`/`test_swt_network_update`) 与全部 e2e 未跑 (依赖/授权).

## 汇总

- 硬阻断: **2 项** — H1 (X3a 祖先层仍未闭合, 且代码/README 宣称与实跑相反), H2 (image-prep 生成的 base Containerfile 三处缺陷, 必然构建失败).
- 已证实缺陷 (次要): 4 项 — T8 未闭合, VALIDATION 漏列两条异常 run, 源码快照校验命令不可直接复跑, 缺文件与不可用源告知不一致.
- 判断性: 11 项 (状态语义, 更新分支复检, C9, C8, image_agy_supported docstring 记录项, T7, 死桩, container_exists 桩, S8 边界, 标签双定义, 注入顺序覆盖).
- 已核实通过: 17 项, 含上轮 5 个硬阻断 (C1/C4/X1/T1/T9) **全部闭合** (5/5), 以及 C2/C3/C5/C6/S1/S2/S5/X2/X3b/T2 与既有 3 条基线失败未变, 无新 skip/删断言.
- 上轮次要项三态 (17 项): 闭合 = C2 C3 C5 C6 C7 S1 S2 S5 T2 X2 X3b (11 项); 未闭合 = C8 C9 S8 T6 T7 T8 (6 项, 其中 S8/T6 属镜像批次, C8/T7/T8 属文档/测试批次, 按 item7 不计本轮违规); 改成新问题 = 无.
- 未闭合合计 (含硬阻断, 去重): **11 项** = 硬阻断 2 (H1, H2) + 已证实次要 4 (含 T8) + 上轮次要未闭合 5 (C8, C9, S8, T6, T7).
- 能否进入镜像批次: **不能**. 先修 H1 (逐段 dirfd, 用祖先层 harness 复跑到 leaks=0) 与 H2 (转义/花括号, 生成物本地 `sh -n` 通过), 再按已批准网络实跑一次镜像构建并用真容器复跑两种层级的竞态与首次补注入; 在此之前 `match` 会因缺 label 拒绝 REUSE 而新 birth 门禁又必然拒绝, 镜像批次无法闭环.
- `HEAD` 仍 `37a6bf8ce851439372b18cff88987fc3394e9725`; 本轮只新增本文件, 未改 `CODE-REVIEW.md`/`IMPACT-REVIEW.md`/`VALIDATION.md`/`REQUIREMENTS.md`/`README.md` 与任何测试或产品代码.
