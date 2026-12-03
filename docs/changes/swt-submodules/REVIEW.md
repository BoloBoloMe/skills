# SWT 显式子模块接入 - 独立审查报告

- 审查者: 独立审核会话 (未参与实现), pi session `01a23c16-50e6-7755-9705-43715baa1130`
- 被审对象: 源仓 `/home/bolo/Workspace/skills/skills-main`, 基线 `HEAD=b3b763a25fd768d5f6eda0d265693c9e6b8c0ed2`, 未提交改动
- 权威需求: `/tmp/skills/handoff/2026-12-03-swt-submodule-decisions.md` (盘问已结束)
- 审查方式: 只读. 未改成品/测试, 未提交/推送/同步部署, 未操作业务容器, 未运行 m12 真实夹具与 `tests/conftest.py`
- 结论 (修订于 21:50, 见 0.1): 核心安全机制方向正确且有独立复现证据; 但成品未完成: `network update` 等维护入口对子模块容器结构性失败 (R8), 接入子模块会删除子模块宿主仓既有的 `uploadpack.hideRefs` (R9); 另有全局 birth 锁并发回归 (R1), 生命周期缺口 (R2), 证据待补 (R3) 与测试断言/诊断质量问题. 未发现未登记仓被开放或容器内数据丢失的缺陷.

## 0. 审查快照与实读清单

工作树在审查期间仍在变动, 以下为本次判定的精确快照 (审查时各文件 mtime/sha1):

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `workflow/use-sandbox-worktree/scripts/swt.py` | 294+/49- | 最后一次修改 21:27:35, 两次取 diff 时行数统计一致, 全文可按此快照复核 |
| `tests/test_swt_submodules.py` | 新增 (325→333 行, 审查中仍在改), 末次 sha1 `e54f21c` | 见 R3 的证据时序; 行号按 333 行快照 |
| `docs/changes/swt-submodules/VALIDATION.md` | 新增 1877 字节, sha1 `febf5d8` | 仍是"实施中"占位, 见 R3 |
| `workflow/use-sandbox-worktree/SKILL.md` / `reference/birth.md` / `reference/ops.md` | +2 / 10+1- / 1+1- | 与代码行为一致, 见第 1 节 |
| `docs/changes/use-sandbox-worktree/DECISIONS.md` | +8 (D061) | 审查中新增 |
| `docs/language/UBIQUITOUS_LANGUAGE.md` | 1+1- | 词条"git 守护进程"补子模块口径 |
| `tests/README.md` / `tests/run` | 7+1- / 1+1- | 套件映射加入 `test_swt_submodules.py` |

实读的 `swt.py` hunk 与函数: `daemon_export_paths`(905) `daemon_pids_for_serve_path`(923) `start_daemon`(979) `mother_git_dir`(1207) `daemon_base_path`(1214) `fixed_git_remote`(1222) `submodule_mother_matches`(1228) `resolve_submodules`(1240) `submodule_fingerprint`(1286) `configure_submodules`(1292) `assert_mothers_available`(1300) `birth`(3953-4430) `clone_probe_command`(3638) `verify_container_clone`(3700) `assert_container_clone`(3748) `submodule_clone_guard`(4578) `ssh_container_git_status`(4584) `podman_container_state`(4671) `terminate_dirty`(4849) `dirty_explanation`(4862) `stop_pair_daemons`(4958) `terminate`(5063) `daemon_state`(5173) `resume_git_ready`(5351) `collect_resume_daemons`(5442) `resume_probe`(5474) `resume`(5507) `mothers_states`(5842) `build_state`(5898) `list_sandbox`(6073) `acquire_lock`(6621) `main`(6650). 另读未改动的 `validate_config_before_resources`(559) `configure_repo`(603) `place_daemon_export_ok`(1165) `resolve_repo`(263) `runtime_mother`(428) `expected_*_config`(476/486) 作为上下文.

读过的测试与参照: `tests/test_swt_submodules.py` 全文, `tests/README.md`, `tests/run`, `tests/conftest.py` 的 `pytest_sessionfinish`, `tests/test_swt_m12.py` 失败用例栈, `docs/changes/use-sandbox-worktree/DECISIONS.md` D061, `/home/bolo/.agents/skills/verification-contract/reference/tests.md`, `/home/bolo/.agents/skills/code-review/reference/fowler-baseline.md`.

我做的独立复现 (全部在 `/tmp/swt-rv2` + `/tmp/swt-review-fix` + `/tmp/swt-lock` 自有临时 Git 夹具, 未动 host 配置, 未建容器, daemon 结束后已终止):

1. daemon 精确认证: 用实现自身的 `resolve_submodules`/`daemon_base_path`/`fixed_git_remote`/`mother_git_dir` 拼出真实命令, `--strict-paths` + 三个私有 gitdir 导出 + `git-daemon-export-ok`.
2. 容器侧序列: `git clone` 父仓 -> gitlink 空目录 -> `git clone` 子模块 -> `submodule.<name>.url/.active` -> `submodule absorbgitdirs`, 再验证 guard 与推送回流.
3. `resolve_submodules` 直接调用 (11 个映射样本).
4. 全局 birth 锁竞争复现 (对照 m12 失败用例).

## 0.1 审查期间的两次重大现场变更 (已并入本报告)

我在 21:46 发首版结论信后, 实现方又落了两处变更, 直接改变结论, 已在 21:50 完成改写:

1. `docs/changes/swt-submodules/VALIDATION.md` 已从占位补成实体记录 (5421 字节), 自述“未完成交付”. 因此本报告 R3 的首版措辞 (说它是占位) 作废, 改为按当前文本重审.
2. 新增 `docs/changes/swt-submodules/IMPACT-REVIEW.md` (另一审核者, 范围是“旧行为影响”, 与我这边“Spec/规范/测试红线”不重叠但交叉). 我独立复核了它涉及我职责范围的几条, 结果见第 2.4 节; 凡我未亲自验证的不引用为证据.
3. 因 VALIDATION.md 自报的网络维护红态, 我新读 `NetworkHost.checks`(6504-6520) 并独立确认了 R8.

## 1. Spec 与验证证据

### 1.1 逐条对照已确认决策 (Q1-Q5)

| 决策 | 实现落点 | 判定 |
| --- | --- | --- |
| Q1 只支持 `.gitmodules` 直接登记的子模块, 支持多级路径, 不递归 | `resolve_submodules`(1240) 读 `<source>:.gitmodules` 的 `submodule.*.path`, 再用 `ls-tree -z <source> -- <path>` 要求唯一 `160000 commit` 行且路径完全相同 | 通过. 我实测 `payment-channel/cz_sdk` 通过; `README.md`/`payment-channel`(目录)/未登记路径 均被 code 2 拒绝 |
| Q2 显式可重复映射, 母体由用户给出, 不猜 URL | `birth --submodule PATH MOTHER`, `action=append,nargs=2`(4482); `submodule_mother_matches`(1228) 要求 `--show-toplevel` == 母体目录且 `resolve_repo(母体)` 与记录一致 | 通过. 实测 traversal/绝对路径/重复路径/重复母体/子目录当母体/母体缺分支 全部 code 2 |
| Q3 子模块用母体当前分支, SWT 不切宿主分支 | `resolve_submodules` 只读 `symbolic-ref --short HEAD`, 不执行任何 checkout/switch; `resume`/`podman_container_state` 用 `submodule_mother_matches` 复核, 不符即拒 | 通过. 代码中无对子模块母体的写分支操作 |
| Q4 初始化取母体最新提交, 父仓旧 gitlink 不阻止 | clone 目标是 `item["branch"]`, `assert_container_clone` 只用 `host_branch_head(母体, 分支)` 校验, 不比较 gitlink; 测试夹具刻意让子仓领先父仓 gitlink | 通过. 我的复现里父仓 clone 后 `git -C parent status` 在 gitlink 落后时会显示子模块条目, 与 Q4 描述一致 |
| Q5 单容器/单 daemon/单桥; 精确开放; 逐仓生命周期; 母体独占 | `start_daemon`(979) 单进程多 export; `configure_submodules`(1292) 逐仓 `configure_repo`; `assert_mothers_available`(1300) 跨角色查占用; `podman_container_state`(4671)+`terminate_dirty`(4849) 逐仓脏检查 | 基本通过, 两个缺口见 R1/R2 |

`--submodule` 未出现在旧参数/同名分支/固定双仓等被否决形态中, 未引入并排独立仓库支持: 路径必须是 gitlink, 因此"任意目录映射"不通.

### 1.2 安全边界: 未登记仓拒绝与映射绑定 (已独立证实)

这是本次改动最关键的一条, 我用与实现同源的命令行在自有夹具上实测:

- 三个 export 私有 gitdir 可 `git ls-remote`/`clone`; 返回的 refs 为各母体分支 (读面开放, 无 `uploadpack.hideRefs`) ✓
- 共同 base-path 下的未登记仓库 (`other/hidden`, 且我刻意写入 `.git/git-daemon-export-ok`) 被拒: `fatal: 无法读取远程仓库` ✓
- 母体工作树内嵌套仓库 (`pmother/nested/repo`, 同样带 export-ok) 被拒 ✓
- 主仓根本身 (base-path/repos/proj) 被拒 (只导出私有 gitdir, 不导出仓库目录) ✓
- 未登记的 `<path>.git` 变体被拒 ✓
- `--strict-paths` 缺失 export-ok 时连正牌 export 也会被拒 (实测报 `access denied or repository not exported`), 而 `place_daemon_export_ok`(1165) 正是落在私有 gitdir 内, 与实现注释一致, 说明这条链路是必要且正确的

推送写面 (每个子模块母体独立生效, 与主仓同口径):

- 推到本对分支: 成功, 且母体工作树 HEAD 前移, `status --porcelain` 为空 (Git 原生 updateInstead 回流) ✓
- 新分支 / tag / 删分支: `deny updating a hidden ref` / `deletion prohibited` 拒绝 ✓
- 真 non-ff (`branch -f` 后推): 被 `receive.denyNonFastForwards` 拒绝 ✓
- 母体工作树脏时: `Working directory has unstaged changes` 拒绝 ✓

过程识别: `daemon_export_paths`(905) 在真实 `/proc/<pid>/cmdline` 上把私有 gitdir 正确映射回母体工作树目录, `daemon_pids_for_serve_path` 对两个登记母体各返回同一 daemon pid, 对无关目录返回空 ✓.

对现存活业务 daemon 的只读校验 (本机另有 `cz_sdk`/`cz_risk_discern` 的旧形态 daemon 在跑, pid 2827240/3943663/4014254): 新逻辑把它们的 export 目录 (工作树目录, 非 gitdir) 正确原样识别, 未发生误映射; 对无关临时母体返回空集. 即扩大到"扫全部 git daemon"后不会把无关 daemon 误归到某个母体, 也不会因旧形态路径形态而漏认.

### 1.3 容器侧检出/回流序列 (已用真实 git 复现, 未开容器)

- 父仓 `git clone` 会为 gitlink 生成**空目录** (`payment-channel/cz_sdk` 存在且为空) — 因此 `assert_container_clone` 的 `empty` 例外 (3752-3753) 是必要的, 否则重入必然误判"现场存在"
- 子模块 clone 进该空目录 -> `submodule.sdk-layer.url/active` -> `absorbgitdirs`: `.git` 由目录变为文件并迁到父仓 `.git/modules/<name>`; 再次 `absorbgitdirs` 幂等 ✓
- 之后 `submodule_clone_guard` 的 `--show-toplevel`/`symbolic-ref` 两条件成立 ✓
- 从子模块检出 `push origin HEAD` 回流到其母体分支, 母体工作树同步前移 ✓; 推隐藏 ref 被拒 ✓

### 1.4 验证证据现状

`/tmp` 现有日志 (按时间):

| 日志 | 时间 | 结果 | 归属 |
| --- | --- | --- | --- |
| `swt-submodules-regression.log` / `-regression-final.log` | 21:18 / 21:40 | 128 passed, 11 subtests | 快层回归, 稳定复现 |
| `swt-submodules-m12.log` / `-m12-serial.log` | 21:18 / 21:42 | 26 passed, 55 deselected | 串行 m12 快层 |
| `swt-submodules-m12-final.log` | 21:40 | **1 failed**, 25 passed | 见 R1, 并发下被全局锁打破 |
| `swt-submodules-strict-e2e.log` | 21:27 | 1 failed (argv 断言) | 测试断言写错 (`<母体>/.git`), 非实现错 |
| `swt-submodules-third-rerun.log` / `-fourth.log` | 21:37 / 21:41 | 10 passed (49.31s / 59.59s) | 全文件通过 (含 1 条真容器 e2e) |
| `swt-submodules-e2e.log` | 21:19 | 1 passed | 旧版 (非 strict) 线索, 不作结论 |

结论: strict-gitdir 版 e2e 已**至少两次真绿**, 但最后一次绿 (21:41:26) 早于测试文件最后修改 (21:41:50), 见 R3.

`tests/README.md` 声称的"日志保留于 `/tmp/swt-submodules-*`"与事实相符; `base:2026.12.03-1` 镜像 `Created 11 hours ago`, 早于本任务, 属复用既有镜像, 未新增镜像 ✓.

## 2. 代码规范与设计坏味道

### 2.1 已证实缺陷

#### R1 (中) 全局 birth 锁把跨仓/跨测试并发变成硬失败, 已打破既有回归断言

- 位置: `acquire_lock`(6621-6640) 新增 `all_mothers` 分支, 锁文件为 `Path(tempfile.gettempdir())/f"swt-birth-mothers-{os.getuid()}.lock"`; `main`(6669) 在每次 `birth` 前获取.
- 影响面: 锁按 **uid 全局** 而非按仓/按母体集合. 任何仓 (含不同主仓) 的 birth 进行中, 另一次 birth 立刻以 `PreconditionError` 失败, 不等待.
- 已证实证据 (两路互相印证):
  1. 实现方自己的日志 `/tmp/swt-submodules-m12-final.log`: `TestS1CliFlags.test_birth_accepts_base_flag_before_not_implemented` 失败, 断言 `stderr.splitlines()[0].startswith("FAIL NOT-IMPLEMENTED birth")` 不成立, 返回码仍是 2. 同一套件串行重跑 (`-m12-serial.log`, 21:42) 26 passed.
  2. 我的对照复现 (自有夹具, 不涉容器): 外部 `flock -x /tmp/swt-birth-mothers-$(id -u).lock` 占锁后跑 `swt birth --repo <tmp> --branch feature/x --base origin/main` 得到 `FAIL LOCKED 当前主仓已有变更操作 (pid=...)` exit 2; 放开后同命令得到 `FAIL NOT-IMPLEMENTED birth` exit 2. 即 m12 的失败原因就是锁竞争, 不是断言逻辑变了.
- 附带问题: LOCKED 文案写"当前主仓已有变更操作", 但该锁已是全机同用户范围, 文案与实际范围不符, 会误导排障.
- 仓库语境放大风险: 本仓默认就是多 agent 会话并行 (`tests/run` 映射里 m12/e2e 共存, 其他会话随时跑 birth). 这属于"给既有单仓流程引入了新的跨仓耦合", 与"原有单仓用法不变"的口径冲突.
- 建议 (按代价从低到高): 只对 `args.submodule` 非空的 birth 取全局锁 (普通单仓 birth 保持原并发), 并修正文案; 若坚持全量串行, 至少要: 文案改为"本机已有 birth 在进行", 在 `reference/birth.md` 记录该失败模式, 并评估 m12 的 `NOT-IMPLEMENTED` 用例是否需要改为不依赖 stderr 第一行.

#### R2 (中低) terminate/resume 收 daemon 不覆盖子模块母体, 与 birth 前置不一致

- 位置: `stop_pair_daemons`(4958) 只按 `mother` + 记录 pid 收集; `collect_resume_daemons`(5442) 同理, 且两者的 `remaining` 复查也只查主母体. 对比: `birth`(4004-4007) 新增"子模块母体已有 daemon 即拒绝新建", `daemon_state`(5184) 新增把 `runtime.submodules` 的母体加入 `serve_candidates`.
- 后果: 若存在一个只服务子模块母体的残余 daemon 而 `runtime.daemon.pid` 已丢失 (典型来源: `start_daemon` 成功后、写 runtime 前被中断; 或人工起过 daemon), 则
  - `terminate` 会照流程报 `stage=idle`, 但该 daemon 继续导出子模块私有 gitdir;
  - `status` 仍会把它显示为存活 daemon (因为 daemon_state 认子模块母体), 与实际"已终结"自相矛盾;
  - 之后任何要接该母体的 birth 会被 4007 拒绝, 只能人工找 pid 清理.
- 数据安全方向是 fail-closed (不会丢数据), 属于生命周期闭环缺一项.
- 建议: 把 `runtime.get("submodules")` 的 `mother_dir` 一并加入 `stop_pair_daemons`/`collect_resume_daemons` 的 `pids`/`remaining` 候选, 与 `daemon_state` 保持同一口径.

#### R3 (中, 修订) 验证记录已补但自述未完成, 且当前测试修订仍无绿证

- `VALIDATION.md` 现已是实体记录 (基线/环境/旧通过点/红态/可复跑入口), 这一点比首版进步. 但它自己写明“未完成交付”, 并且把旧绿跑明确标为“不是最终修订版通过证据”.
- 具体缺口 (我按日志时间核对): 最近一次全绿 e2e `/tmp/swt-submodules-fourth.log` 为 21:41:26, 而 `tests/test_swt_submodules.py` 在审查期间仍被编辑: 307 行 → 325 行 (sha1 `94dfa59`) → 333 行 (sha1 `e54f21c`, 新增 `cli()` 的 network 前缀/`NETWORK` 行解析与 `ssh()` 逐命令落盘 `ssh.log`); VALIDATION 也自述“此记录早于追加 SSH 留证与 network 用例”. `swt.py` 自 21:27:35 未再变 (sha1 `57e1cbf`), 代码侧有 21:37/21:41 两次绿证.
- 另: `VALIDATION.md` 引用了 `/tmp/swt-submodules-network.log`、`-network-red3.log`、`/tmp/swt-submodules-uop0y8rr/` 等日志, 我核对了确实存在; 但它写“旧 network_e2e 7 条环境前置错误”属于未验证, 这一点已写清, 合格.
- 交付前需: 冻结测试文件, 对冻结版补一次全绿 e2e, 把新结果与未验证边界回写本文件; 尤其必须把 R8 修好后的 `network update --confirm` 真红变绿写进去.

#### R4 (中低, 测试) `expected=2` 只认退出码, 会被无关前置失败假通过

- 位置: `tests/test_swt_submodules.py:211` (9 个参数化用例) 以及 `:262` `:263` `:267` `:307` `:330`.
- 依据: 所有 `PreconditionError` 都是 exit 2 + `FAIL ...` (swt.py:165-167, 6700-6702). R1 的复现证明"锁竞争"这个与用例目标无关的原因同样给出 exit 2; `NOT-IMPLEMENTED` 也是 2.
- 危害: 9 个"映射非法必须被拒"的用例在锁竞争时会因为无关原因通过 (三个附加断言 `runtime` 无文件/母体 HEAD 未变/podman 无同名容器 在锁竞争下自然成立). 本仓并行会话是常态, 这不是理论风险.
- 建议: 断言失败原因 (stderr 含具体拒绝文本, 如"子模块路径非法"/"不是主仓直接登记的 Git 子模块"/"母体已被未终结容器占用"), 或给 `cli()` 加 `expected_message=` 参数.

#### R5 (低) 子模块 resume 失败时诊断为空

- 位置: `resume_probe`(5474-5496) 把 `submodule_clone_guard` 的前缀拼在 `remote set-url` 前, 失败时报 `容器 remote 更新失败: {stderr}`; 当 guard (`--show-toplevel`/分支不符) 自己失败时 git 根本没执行, `stderr` 为空, 用户看到的是 "容器 remote 更新失败: " 且不带哪个仓/哪个路径.
- 对比: `assert_container_clone` 的 PARTIAL 消息带 `clone_dir`, 属良好范例.
- 建议: 在 `resume_probe` 的错误串里带 `record.get("path")` 与 `clone_dir`; 子模块分支单独报"子模块检出/分支与记录不符, 已保留现场".

#### R6 (低) `/tmp` 全局锁的健壮性与 fd 处理

- `acquire_lock` 现在对**普通仓锁**也改用 `os.open(..., O_NOFOLLOW, 0o600)` 与 `"r+"`. 对仓锁是无害的统一. 但全局锁落在 `/tmp`, 同机其他用户可预先创建同名文件 (`/tmp/swt-birth-mothers-1000.lock`) 或符号链接, 我的同 uid 无法打开, 结果是通过 `except OSError` 变成 `FAIL [Errno 13]/[Errno 40]` exit 2, 而不是清晰的 LOCKED. 属于可用性小坑, 不是越权.
- 另外 `os.fdopen` 之后若 `fcntl.flock` 抛非 `BlockingIOError`, fd 未关闭 (进程随即退出, 影响极小).
- 建议: 全局锁改放 `records_root` 之外的私有目录 (如 `~/.agents/sandbox-worktree/birth-<uid>.lock`), 或在 OSError 时给出明确指引.

#### R7 (低, 覆盖缺口) 被改动的进程识别函数没有快层单测

- `daemon_export_paths`(905) 与 `daemon_pids_for_serve_path`(923) 的匹配口径**整体换掉** (从"base-path + 末位参数"改成"逐个 /proc argv 精确比对"), 单仓路径也在用, 且下游是 `stop_daemon_pids`(1145) 这种会杀进程的动作.
- 现有 `tests/` 里 `daemon_pids_for_serve_path` 只作为**假实现**出现在 `test_agent_templates_safety.py:767,1043`, 没有真实覆盖. 唯一真实覆盖是新增 e2e 的 argv 断言.
- 建议: 给 `daemon_export_paths` 抽一个可注入 argv 的纯函数 (或接受 `/proc` 文本), 加几条快层用例: 单仓母体目录导出 / 私有 gitdir 导出 / `.git` 目录导出 / 无关 daemon; 这样单仓回归不必依赖真容器.

### 2.2 判断性坏味道 (非阻断, 记录取舍)
- **Data Clumps / Primitive Obsession**: 子模块条目全程是裸 dict (`path/name/repo/mother_dir/branch/remote/clone_dir`), 在 `resolve_submodules` -> `birth` -> `submodule_fingerprint` -> `podman_container_state` -> `mothers_states` 之间传 6-7 个键. 更诚实的做法是一个小 NamedTuple/dataclass. 但仓库现状 (runtime 就是 dict, `agent-template`/`network` 同理) 与 lazy-dev 的最小 diff 要求下, 我倾向**现在不改**, 只在新增字段时注意别把 `remote`/`clone_dir` 与"母体事实"混在一起 (前者是容器侧派生值, 后者是宿主事实).
- **重复数据**: `dirty["submodules"]`(4760) 与 `containers[].submodules`(4787) 是同一份列表的两次挂载, 消费方 (`status` 打印与测试) 两边都读, 存在不一致风险. 判断性, 低.
- **冗余条件**: `start_daemon(mother_dir, submodules) if submodules else start_daemon(mother_dir)` 出现三次 (4255, 4296, 5694), 而 `start_daemon` 的第二参数默认已是 `None`, 直接 `start_daemon(mother_dir, submodules)` 等价. 可安全删除的判断性简化, 与"最小 diff"同向.
- **长函数/多职责**: `resolve_submodules`(1240-1285) 一个函数做了 7 件事 (解 .gitmodules / 校验路径字面量 / 校验 gitlink / 解析母体仓库 / 校验母体与分支 / 校验干净 / 校验既有 config). 因为是顺序 fail-closed 且每步都短路, 拆分收益有限; 记录为 Divergent Change 观察点.
- **隐式耦合**: `daemon_base_path(mother, submodules, repo=None)` 的 `repo or resolve_repo(str(mother))` 让 birth 走"显式 repo"、resume 走"从母体反推". 我实测两条路径对同一夹具给出相同 base-path (`/tmp/swt-rv2/repos`), 且 `fixed_git_remote` 单仓形式未变 (`git://127.0.0.1:9418/<母体目录名>`), 所以当前无漂移; 但这是一个"参数可选却改变结果"的隐式契约, 若将来母体不是主仓的 worktree 就会静默失配. 建议加一行注释或断言.

### 2.3 维护入口与宿主数据保护 (已证实, 见 R8/R9)

#### R8 (高, 阻断) `network update` 等维护入口对子模块容器必然失败, 且会把 runtime 卡成 recovery-required

- 代码证据 (我独立确认, 不依赖自测报告): `NetworkHost.checks`(swt.py:6511) 仍用 `fixed_git_remote(Path(target.pair["mother"]["dir"]))` 重算单仓形态 remote, 而子模块模式的记录 remote 是 `fixed_git_remote(mother_dir, base_path, git_dir=True)` (4381; resume 同口径 5565). 两者字符串永不相等 → 6513 总是抛 `NetworkError("记录不是本对固定 Git 桥, 不访问真远端", 3)`.
- 触发面: `network_update.py:422` 的 `verified()` 在**已应用规则之后**逐个跑 `host.checks`, 任一项非通过即 exit 3 并 `mark_required` → `network-change.phase = recovery-required`. 即不止是“跳过检查”, 而是网络变更不提交 + 留下恢复事务.
- 实际后果: 子模块容器无法用正常入口增删白名单/修正规则; 该对进入 recovery 后还会挡住后续 `birth`/`resume` (`require_no_pending`).
- 与本次改动的因果关系: 单仓模式仍相等, 是“新形态没贯穿所有旧入口”造成的单向失效 — 属典型 “Shotgun Surgery 没做全”.
- 建议修法: 6511 改用记录自身的 remote (`target.record["remote"]`, 并在前缀断言它等于重算值), 或多传 base_path/git_dir; 修完必须补一条回归: 子模块 birth → `network update --confirm` → exit 0 且 runtime 已提交 (当前 e2e 完全没盖这一条).
- 已实现方自测同向: `/tmp/swt-submodules-network-red3.log` 报同一错误码与文案, 可交叉印证.

#### R9 (中, 宿主数据保护) 接入子模块会静默删除子模块宿主仓既有的 `uploadpack.hideRefs`

- 路径: `configure_submodules`(1292) → `configure_repo`(603) → `clear_read_hiding`(512-526) 对**子模块仓及其母体**执行 `git config --unset-all uploadpack.hideRefs`, 且 `validate_config_before_resources` 的期望集合不包含该键, 因此**无提示, 无收据, 无回滚保留**.
- 我用自己的临时夹具实测 (只改我的临时仓): 子模块仓 `config` 设 `uploadpack.hideRefs=refs/heads/secret`, 母体 `config.worktree` 设 `refs/tags/private`; 调 `swt.configure_repo(...)` 后两层均为空, 即原值被删.
- 风险: 子模块宿主仓是“用户自己的另一个仓” (示例里的 SDK), 其 hideRefs 可能是用户为自己的推送镜像/发布流程设定的, 与 SWT 无关; SWT 现在不仅删掉它, 还让容器可读原先隐藏的 refs. 对主仓这是既有语义, 对第三方仓是新授权, 交接文档没授予这一点.
- 建议: 子模块仓/母体上有 `uploadpack.hideRefs` 时拒绝并报告 (fail-closed), 或在 birth 前单独征得同意; 至少写入 birth.md 的副作用清单.

### 2.4 疑点 (未证实, 不作阻断)

- **默认入口会加载全机卷清理钩子**: `tests/test_swt_submodules.py` 文件头自述"不加载全机清理钩子", `tests/README.md` 给出的跑法带 `--confcutdir=/tmp`; 但同一改动把该文件加进了 `tests/run` 的 RULES 与 README 映射表, 即默认入口会在 `tests/` 根下收集它, 从而加载 `tests/conftest.py`, 其 `pytest_sessionfinish` 会删除**本轮所有新建 podman 卷**并按 `swt-m12-test-` 模式 pkill. 该钩子代码确定存在, 但"是否实际伤到并行业务资源"取决于同时段是否有别的会话新建卷, 我未观测到实际损害. 与 m12/network_e2e 已在这个入口下的既有事实同类, 所以判为疑点/口径不一致: 要么保留映射并修正文件头与 README 的说法, 要么在 README 注明默认入口不享受该隔离.
- **`sandbox-worktree.mothers` 标签塞 JSON 数组**: 用于跨角色占用检查的兜底 (`assert_mothers_available` 1300-1327). podman 标签值可含 JSON, 读取端 `json.loads` 有 try/except, 我未在实际 podman 上验证该标签值能原样往返 (未操作容器). 若被 podman 截断/转义, 会走 `raise "容器母体登记不可读"`, 方向是 fail-closed, 但会把 birth 卡住. 建议在 e2e 里直接 `podman inspect` 断言该标签可解析 (当前 e2e 没覆盖).
- **外来 daemon 的空格分隔 `--base-path /x`**: `daemon_export_paths` 把所有以 `/` 开头的 argv 当 export 路径; 本实现的命令用 `--base-path=` 等号形式, 不受影响, 但手工起的 daemon 若用空格形式, `/x` 会被当 export. 只可能造成误识别 (方向偏保守), 未观测到实例.
- **子模块仓级 config 的副作用**: `configure_repo` 会把 `receive.denyCurrentBranch/denyNonFastForwards/denyDeletes/extensions.worktreeConfig` 写进子模块**仓级** config (与其他 worktree 共享), 而 `validate_config_before_resources` 会拒绝已有异值. 与既有主仓口径一致, 但对"用户自己也在该 SDK 仓里开发"的场景是新影响面 (其中 `uploadpack.hideRefs` 的删除已升级为 R9); 未观察到实际冲突.

### 2.5 与 IMPACT-REVIEW.md 的交叉核对

`IMPACT-REVIEW.md` 的职责是“旧行为影响”, 不是本条审查的替代. 我亲自复核并在本报告内承接的部分:

| 对方条目 | 我的复核 | 结论 |
| --- | --- | --- |
| R1 子模块容器 `network update` 必败 | 我读 6511/4381/5565 并核 `network_update.py:405-424` 的 `verified()` 顺序 | 确认, 记为 R8 |
| R2 改写子模块宿主仓共享 config 并删 `uploadpack.hideRefs` | 我用临时夹具实测删除行为 | 确认, 记为 R9; 另附“删后容器可读原先隐藏 refs”的授权面 |
| R3 retired 残留容器挡新 birth | 我读 `assert_mothers_available`(1318-1327): podman `ps -a` 行命中 `(repo, branch)` 即拒, 唯一豁免是“同名 且 本 runtime 有容器记录”. 即**异名** retired 残留会挡新 birth | 确认 (限异名), 属于旧单仓流程收紧, 建议把 `retired` 行排除或允许同名/同名回收 |
| R4 无关 runtime JSON 损坏让全部 birth 失败 | `load_runtime` 遇错抛 `PreconditionError`, 而 1300-1316 的新循环对**所有** runtime 文件调它 | 确认, 方向是 fail-closed, 属设计取舍, 但应在 birth.md 写明失败面 |
| R5 进程识别放宽 | 我用本机现存活业务 daemon 只读验证无误映射 (第 1.2 节) | 部分异议: 放宽主要是“多读 /proc”, 误杀条件仍是“export 路径等于本对母体”; 我认为风险等级比对方估计的低, 但进程识别仍应有快层单测 (R7) |
| R6 不可读 `gitdir` 文件 | `daemon_export_paths:916` 的 `read_text()` 不在 try 内, 权限错/非 UTF-8 会冒到 `main` 的 `except OSError` → exit 2 | 确认, 并入 R6 的健壮性条目 |
| R8 疑点: resume 修不了子模块仓仓级 legacy `receive.hideRefs` | 未复核 | 不采信, 留作疑点 |

## 3. 测试代码红线核查 (按 `verification-contract/reference/tests.md` 四条)

| 红线 | 判定 | 依据 |
| --- | --- | --- |
| 1 功能测试与手动验证代码严格隔离 | 基本通过, 一处口径不一致 | 用例在 `tests/` 且已接入 `tests/run` 与 README 映射; 夹具只清自己的容器 ID/进程/临时目录, 不按宽泛名字清理 (`Fixture.close` 152-177 用随机名 + repo label + `/proc` 命令行含本临时根双条件). 文件头"不加载全机清理钩子"与默认入口的实际行为不符, 见 2.3 第一条 |
| 2 沿用既有语言与测试栈 | 通过 | pytest + 真实 git + 真实 podman/ssh, 复用 `tests/fixtures/agent_template_harness.FakeAgentTemplate` (与 m12 同源), 未引入新技术栈 |
| 3 持久层不得用替身 | 通过 (边界需说明) | 无 DB; 真实 Git 仓/真实 podman 容器/真实 ssh/receive-pack 都是真件. 唯一替身是 agent 模板与假模型网关 (`FakeAgentTemplate`), 属被测接缝之外的既有夹具惯例; 代价是"模板安装完成度"在本套件里未真验, 与 m12 相同口径 |
| 4 只过公开接缝/预期独立真相源/隔离/不吞异常 | 部分通过, 见 R4 R5 与下列两点 | 主链走 CLI + ssh + podman + 真 git ✓; 但 (a) `expected=2` 只认退出码, 可被锁竞争假通过 (R4); (b) `:243` 用 `git rev-parse --absolute-git-dir` 复算期望值 — 与被测实现 `mother_git_dir`(1207) 是同一表达式, 属"用同一逻辑重算预期", 真正的独立证据其实是紧随其后的 denied 断言 (248/254), 建议保留 denied 那几条, 并把 argv 断言降级为"含 --strict-paths 且不含 --export-all" |

补充观察 (非红线):

- 用例不吞异常/不 skip 凑绿 ✓; `f.cli` 把每次 stdout/stderr 落盘 `cli-NN-<action>.log` ✓, 当前修订还额外落盘 `ssh.log` ✓, 可复查.
- 覆盖已到位 (按 333 行快照): 映射非法 9 类; 未登记仓/嵌套仓拒绝; 跨角色母体占用 (双向); 重入换映射拒绝; 重入不丢未提交数据; 子模块不可达阻终结; 父仓干净但子模块未回流仍阻终结; 四类非法推送逐一被拒; resume 修三仓 remote/配置且不动容器提交; 单仓旧流程仍可用 (322-327); 单仓容器占住 SDK 母体后父仓 birth 被拒 (330).
- 覆盖缺口: (1) `.gitmodules` 里重复 path / 已声明但树里不是 gitlink 的用例; (2) 同一子模块仓两个不同 worktree 同时作为两条 `--submodule` (应允许) 的正例; (3) `sandbox-worktree.mothers` 标签可解析性; (4) 子模块 `--submodule` 参数与 `--base` 同时出现的组合; (5) `daemon_export_paths` 的快层单测 (R7).
- 桩/替身边界: 用例读 `records/runtime/*.json` 与 STATE JSON 作为接缝, 属本仓既有约定 (m12 同), 可接受.

## 4. 结论与交付建议

- 方向与核心安全机制成立: 单容器/单 daemon/单桥 + `--strict-paths` 只导出登记母体的私有 gitdir, 未登记仓与嵌套仓在带 export-ok 的情况下仍被拒; 写面 `receive.hideRefs` 逐仓生效, updateInstead 正常回流; 生命周期逐仓检查覆盖 status/resume/terminate; 数据保护是"只增不删 + PARTIAL 保留".
- 阻断项 (建议修完再收尾):
  1. R8 网络维护入口对子模块必败并卡 recovery (代码级确定, 非偶发);
  2. R9 静默删除子模块宿主仓既有 `uploadpack.hideRefs` (数据/授权面, 至少改为拒绝或先征得同意);
  3. R1 全局 birth 锁造成的跨仓/跨测试硬失败 (已实测打破 m12 既有断言), 至少缩小范围或修文案 + 文档;
  4. R3 冻结测试文件后补一次全绿 e2e + `network update` 真红变绿, 回写 VALIDATION.md.
- 建议同批修 (代价小, 收益明确):
  5. R2 子模块母体 daemon 收尾口径;
  6. R4 断言具体失败原因 (防假通过);
  7. R5 子模块 resume 诊断带路径;
  8. 删掉三处 `start_daemon(...) if submodules else ...` 冗余三元 (2.2).
- 可后续再议: R6 锁文件位置与 `gitdir` 读盘保护, R7 进程识别快层单测, 2.4 的四条疑点, 2.5 里 retired 残留/损坏 runtime 两条失败面.

审查期间我未修改成品与测试, 只写本报告. 若需要, 我可以只读复核上述任一修复点.

---

# 第二轮复核 (授权修复后)

- 回信地址/任务: `01a23b9b-8f2c-7009-ba2b-7e452a28550e` / `swt-submodules-review` 第二轮
- 复核基线 (自己核对, 非采信声明): `swt.py` sha256 `28943a01f6ee073427f7fccbfee0f04bca36775d4a6e3264696eff622f517228`, `tests/test_swt_submodules.py` sha256 `e93e35cc516a899bd873aa79201b0dc49e06baf10e14fd8667ab4dddae4f4b84`, `HEAD=b3b763a` 未提交, 两者与作者给出的冻结值逐字一致
- 冻结/运行时序 (mtime 对照): `swt.py` 21:53:34, 测试 21:55:34, `fix2` 21:55:53 启动 → 21:57:14 exit 0. 即绿跑覆盖的就是这次冻结的字节.
- 本轮范围: 只判定"授权修复是否生效 / 是否引入实现错误或回归". 未跑容器、未跑 m12 重资源、未加载 `tests/conftest.py`, 未改成品与测试. 证据来源: 只读代码 + 自有临时 Git 夹具 + 作者保留的 `/tmp` 日志与夹具目录.

## R2-0 逐项结论

| 首轮编号 | 结论 | 我的独立依据 |
| --- | --- | --- |
| R8 网络维护入口 | **已修复, 验证通过** | 代码 6544/6551 对主仓与每个子仓都用 `daemon_base_path(mother, submodules)` + `git_dir=True` 重算并对记录断言, 之后才 ls-remote; 保留 `/tmp/swt-submodules-zdkmg4kg/cli-03-network.log` `stage":"updated"` (允许项 `198.51.100.20/32` 真落地) 与 `cli-05-network.log` `stage":"recovered"`, 旧错误串出现 0 次 |
| R9 删用户 `uploadpack.hideRefs` | **已修复** | `validate_submodule_config`(1296-1303) 先拒后写; `configure_submodules`(1306-1314) 改成两段: 全部校验通过才逐个 `configure_repo`; `birth`(4299) 与 `resume`(5548) 都在动资源前调用. 我在自有夹具上调 `validate_submodule_config`, 得到 exit 2 "不自动删除", 且 `config --get-all` 原值 `refs/heads/keepme` 保留 |
| R1 全局锁并发回归 | **已修复** | 全局锁只在 `birth` 的"新 runtime"分支短段持有 (4295), `main` 里已无 `birth_lock`; `--base` 的 NOT-IMPLEMENTED 在 3986 就返回, 根本不经锁. 新增 `test_precondition_is_not_blocked_by_other_repository_registration` 在**外部持锁**下仍拿到 "NOT-IMPLEMENTED birth" —— 这是确定性证明, 不依赖时序. `acquire_lock`(6664) 仓级仍是快速拒绝, 全局锁最多 10 秒并有一次性提示 |
| R4 `expected=2` 假通过 | **已修复** | `cli()` 增 `message=` 断言 stderr 具体原因; 9 类非法映射各自对应真实文案 (我逐条对过代码里的 `PreconditionError` 文本); 占用/固定映射/resume 失败也都带原因断言 |
| R5 子模块 resume 空诊断 | **已修复** | 5525 报错改为 `容器 remote 更新失败 ({clone_dir}), 检出/分支与记录不符或无法修改, 已保留现场: ...`; e2e 断言 `expected=3, message=extra` (clone_dir) |
| R6 读盘保护 | **已修复 (按取舍局部化)** | 905-922 只在 `gitdir` 读取处 try, `OSError`/`UnicodeError` 打一行 stderr 后跳过该 path; `shlex.split` 的 `ValueError` 也兜住. 我实造权限 000 与二进制 `gitdir` 两个导出目录: 都只告警、返回空集、不抛; 正常导出路径不受影响 |
| R2 daemon 清理范围 | **用户裁决关闭, 不再要求** | 用户明确不扩大; 我复核结论是取舍成立: 正常出生只有一个 daemon 且同时导出主母体, `daemon_pids_for_serve_path(主母体)` 已能命中同一 pid |
| R3 证据记录 | **已补齐** | `VALIDATION.md` 21:59 版有冻结 sha、fix2 结果、锁证据、读面保护、诊断、保留取舍与未验证; 并主动写明 recover 的事务是夹具构造、不是真实中断, 边界诚实 |
| R7 / 裸 dict / 注入接口 / 重构 | **用户裁决不动, 不再要求** | 与"最小 diff"一致 |

## R2-1 单仓回归核对 (逐处确认没被带坏)

- `fixed_git_remote(mother)` 单仓形式仍为 `git://127.0.0.1:9418/<母体目录名>` (我在夹具上直接调用确认); `daemon_base_path(mother, [])` 返回 `mother.parent`.
- `start_daemon` 单仓命令只多一个空展开, `--strict-paths`/多 export 均不进入; `daemon_export_paths` 对旧形态 daemon 的 export 目录仍原样映射 —— 我对本机现存活 3 个业务 daemon (2827240/3943663/4014254) 只读调用, 解析结果仍是各自母体目录, 无误映射、无漏认.
- `NetworkHost.checks` 无子模块时与旧式 `fixed_git_remote(mother)` 完全等价, 单仓 `network` 路径未变.
- `--base` 早退位置 (3986) 在 `find_mother`/锁/子模块解析之前, m12 这条旧契约不受新增代码影响.
- `assert_mothers_available`(1317) 的 retired 兼容: podman 行名若只出现在各 runtime 的 `retired` 记录里就跳过 (1343), 同时 `active_names` 兜住"同名但仍有活跃记录"的情况; 与旧 `birth_active_container_conflict` 的语义一致, 不倒退.
- 锁顺序: 仓级 (main, 快速拒绝) → 全局 (birth 内, 有界等待), 全局永远是内层且别无等待者, 无死锁; 全局锁在 `with` 退出即释放, 镜像准备 (4109) 与容器/daemon/初始化都不在锁内.
- 并发副作用: 抢占失败的一方在花完镜像准备后才报错 (检查点被有意放到锁内), 属预期取舍, 无正确性问题.

## R2-2 本轮残留观察 (均非阻断, 不要求改)

1. **`NetworkHost.checks` 新增的 git 调用异常类型没归一到 NetworkError**. 6544/6551 走 `daemon_base_path` → `resolve_repo(mother)` 与 `mother_git_dir`, 母体目录不在/不可读时抛 `PreconditionError` (SwtError). `network_update.py:375/504` 的 except 元组不含 SwtError, 所以它会越过 `verified()` 那一层的 rollback/`mark_required`, 最后被 `network_command` 的 `except SwtError` (`swt.py:6599`) 接住, 结果: NETWORK 输出 stage=rejected + exit 2, runtime 里 `network-change` 保持 `phase=applied` (可在 `network recover` 里继续处理, 因为 recover 接受 applied). 影响仅限"母体被删/改名时, network 报的是 rejected 而不是 recovery-required", 无数据风险. 一行可修 (在 checks 里把这两个调用包成 NetworkError), 不改也可接受.
2. **两处用户可见行为变化未进 `reference/birth.md`**: (a) 子模块母体已有 `uploadpack.hideRefs` 时 birth/resume 直接拒绝; (b) 全局母体登记锁最多等 10 秒并打提示, 超时报 LOCKED. 文档侧仍是首轮的文本 (diff 统计未变). 只是文档落后于行为, 不影响实现正确性.
3. **`daemon_export_paths` 读取失败时的方向**: 读不到 `gitdir` 时该 export 从结果里消失, 即"看不见这个 daemon" → terminate 可能漏杀, birth 可能误判无 daemon. 这是本轮按取舍做的局部保护, 概率极低 (需要自己 owner 的 gitdir 文件权限异常或非 UTF-8), 我把它记在案, 不建议现在扩.
4. **`VALIDATION.md` 历史段落里仍留 "尚待修正" 字样** (m12 并发锁那条), 与新增小节"不再复现"并存. 属历史叙述未回填, 建议顺手改词避免误读.

## R2-3 未覆盖 / 证据边界 (声明, 不当作通过证据)

- 我没有跑容器、没有跑 m12 重资源、没有加载 `tests/conftest.py`; 容器内行为本轮只靠作者保留的 `/tmp/swt-submodules-zdkmg4kg/` (CLI/ssh/工作树) 与 `fix2` 日志, 我核对了其中的 network 四个 CLI 结果与 final 断言口径, 但未重跑.
- `network recover` 的待恢复事务由夹具按真实规则/网络空间构造 (`VALIDATION.md` 亦如此声明), 不等于"进程在 apply 中被杀后能自愈"的真实中断验证. 这是既有的验证边界, 不是本轮新缺陷.
- 同一子仓两个不同母体分支同时接入只在作者的手动脚本 (`/tmp/swt-submodules-same-repo.py`, 不计入功能测试通过数) 里验过; 若将来要写进功能测试, 属新增覆盖, 不在本轮判定范围.

## R2-4 结论

- 本轮修改与用户授权的最小修复范围一致, 未见新增实现错误、未见单仓行为回归; 首轮两条阻断项 (R8/R9) 与并发回归 (R1) 均已闭合, 且我用自己的独立手段复核过 (函数级夹具 + 保留日志两条线).
- 从"是否可交验"的角度: 代码层面我不再持有阻断意见; 剩余 4 条观察与 3 条证据边界都不要求改动. 正式验收与部署由用户决定, 我不做提交/部署动作.
