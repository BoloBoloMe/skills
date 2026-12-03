# 旧行为影响独立审核 (SWT 显式子模块接入, 未提交工作区)

记录时间: 2026-12-03. 审核者: 独立审核会话 (未参与实现与修复), 独立信箱 pi/mailbox session `01a23c1a-bfdf-7096-aa62-e36299ef7168`.

本目录无上轮 IMPACT-REVIEW 记录, 本轮为首轮, 不存在上轮闭环核对项.

## 0. 审核基线 (不是提交审查)

- HEAD 基准: `b3b763a25fd768d5f6eda0d265693c9e6b8c0ed2`. 本轮全程未改动 HEAD, 未 commit/stash/reset/clean, 未改作者任何文件.
- 被审对象 = 未提交工作区. 审核开始时的快照: `git diff HEAD` 的 5 个 tracked 文件 (`tests/README.md`, `workflow/use-sandbox-worktree/{SKILL.md,reference/birth.md,reference/ops.md,scripts/swt.py}`, swt.py 净 294+/49-) + 未跟踪 `docs/changes/swt-submodules/` 与 `tests/test_swt_submodules.py` (307 行).
- **审核期间工作区继续前移** (作者会话在改): 之后又出现 ` M docs/changes/use-sandbox-worktree/DECISIONS.md` (新增 D061), ` M docs/language/UBIQUITOUS_LANGUAGE.md`, ` M tests/run` (把新测试接入 swt.py 改动面). 已复核: `swt.py` 仍是同一份 343 行改动 (净 294+/49-, sha256 `6356ffb2...`), 我引用的行号全部有效; 前移的三处只影响下面 R7 的判断, 已在 R7 内更新, 其余结论不受影响.
- 收信后复核的最终态 (2026-12-03 21:47 后): `swt.py` sha256 `6356ffb2...` 仍未变; `tests/test_swt_submodules.py` 已从 307 行改到 333 行 (sha256 `97c8c649...`, 新增 `network update` 用例与 `NETWORK` 行解析), 我阅读的 307 行版本的行号不再指向同一内容, 但本报告不依赖测试行号; `VALIDATION.md` 已从占位改为实证据 (sha256 `e858861a...`); 目录内另有另一路审核的 `REVIEW.md` (我只读它第 2 节, 避免重复发现与重复定级, 不合并小节).
- 权威规格: `/tmp/skills/handoff/2026-12-03-swt-submodule-decisions.md` (用户已结束盘问, 取代旧交接的同名分支/固定双仓/独立主仓参数方案). 作者证据 `docs/changes/swt-submodules/VALIDATION.md` 只作待核实材料.
- 仓库规范: 本仓 `AGENTS.md`, `workflow/use-sandbox-worktree/reference/{birth,ops,maintenance}.md`, `docs/changes/use-sandbox-worktree/DECISIONS.md` (D008/D049/D054/D058), `tests/README.md`.
- 审核契约输入: `code-review/reference/{reviewer-briefs,fowler-baseline}.md`, `blast-radius/SKILL.md`, `verification-contract/reference/tests.md`, `SAFETY.md`.

### 本轮边界 (未越权)

只读源码与文档; 只写本报告与 `/tmp/swt-impact/` 证据脚本. 未跑仓内 pytest / m12 / e2e / conftest, 未创建或操作任何容器/netns/nft, 未 build/pull 镜像, 未改 host git config, 未同步部署. 临时 Git 夹具与临时 `git daemon` 全部在我自己的 `/tmp/swt-impact*` 目录与 127.0.0.1 随机端口, 实验结束后进程已终止 (复核: `pgrep -af 'swt-impact'` 零命中, 只剩用户既有 3 个业务 daemon).

## 1. 做了什么 (读了什么, 跑了什么, 未覆盖什么)

### 1.1 通读的新增/改动函数 (工作区行号)

| 位置 | 内容 |
| --- | --- |
| swt.py:905-921 | 新增 `daemon_export_paths` (读 `/proc/<pid>/cmdline`, 反解 gitdir/`.git` → 母体) |
| swt.py:923-941 | 重写 `daemon_pids_for_serve_path` (pgrep 从 `git[ -]daemon.*--base-path=<父目录>` 放宽为全机 `git[ -]daemon` + 精确 export 集合比较) |
| swt.py:979-1030 | `start_daemon(mother, submodules)`: 子模块模式用共同 base-path + `--strict-paths` + 导出各母体真实 gitdir; 单仓分支 argv 未加新参数 |
| swt.py:1207-1226 | 新增 `mother_git_dir` / `daemon_base_path` / `fixed_git_remote(..., git_dir=True)` |
| swt.py:1228-1298 | 新增 `submodule_mother_matches` / `resolve_submodules` / `submodule_fingerprint` / `configure_submodules` |
| swt.py:1300-1331 | 新增 `assert_mothers_available` (跨 runtime + `podman ps -a` 双查独占) |
| swt.py:3697-3775 | `verify_container_clone` / `assert_container_clone` 增可选 `clone_dir`, 子模块允许父仓 clone 出的空占位目录 |
| swt.py:3976-4016, 4034-4040, 4102-4110, 4249-4300, 4378-4410 | birth: 解析映射 → base-path/remote/clone_dir 推导 → 独占检查 → 每阶段 `configure_submodules` → 收据 fingerprint 追加 → 容器级 `submodules`/`submodules-ready` → 逐仓 clone + `submodule.<name>.url` + `absorbgitdirs` |
| swt.py:4578-4587 | 新增 `submodule_clone_guard` (身份/分支不符即返回非零, 用于 status/resume 探针) |
| swt.py:4600-4605, 5365-5375, 5487-5500 | `ssh_container_git_status` / `resume_git_ready` / `resume_probe` 前置该 guard |
| swt.py:4684, 4746-4790 | `podman_container_state`: 容器记录改为副本 + 逐仓 dirty 汇总 |
| swt.py:4855-4870 | `terminate_dirty` / `dirty_explanation` 递归子模块 |
| swt.py:5180-5200 | `daemon_state`: serve_candidates 追加子模块母体 |
| swt.py:5248+, 5514-5570, 5671-5745 | `resume`: 子模块母体一致性前置、daemon/config/git 就绪纳入子模块、恢复路径逐仓 `resume_probe` |
| swt.py:5870+, 5931+, 6225+ | `mothers_states` / `build_state` / `list_sandbox` 增可选 `submodules` 展示 |
| swt.py:6621-6640, 6662-6690 | `acquire_lock(all_mothers=)` + birth 全局锁 (`/tmp/swt-birth-mothers-<uid>.lock`, 0600, O_NOFOLLOW) |

同时通读了它们依赖的既有函数: `resolve_repo`/`runtime_mother`/`mother_state_from_runtime`/`expected_{repo,pair}_config`/`validate_config_before_resources`/`configure_repo`/`clear_read_hiding`/`pair_config_matches`/`find_mother`/`birth_active_container_conflict`/`live_repo_containers`/`place_daemon_export_ok`/`migrate_legacy_pairs`/`update_legacy_container_remote`/`stop_pair_daemons`/`collect_resume_daemons`/`terminate_container_candidates`/`NetworkHost.checks`(swt.py:6511)/`network_update.py` 的 `execute/update/recover/verified`(352-573).

### 1.2 跑过的命令 (全部只读或只碰我自己的临时夹具)

| 脚本 | 目的 | 结果 |
| --- | --- | --- |
| `/tmp/swt-impact/proof1_single_repo.py` | 基线版 (`git show HEAD:...swt.py`) 与工作区版单仓行为逐字对比 | 7 项全 PASS (remote / daemon argv / clone 首条 SSH 命令 / dirty 语义) |
| `/tmp/swt-impact/proof2_pids.py` | 自建 4 个临时 daemon (旧形态 A/B, 新形态 C, 第三方 E) 验证识别与 gitdir 导出实效 | 18 项全 PASS, 含真实 clone + push 边界 |
| `/tmp/swt-impact/proof3_readfail.py` | 新 `daemon_export_paths` 的读盘失败面 | 1 项证实 (PermissionError 未被捕获), 1 项证伪 (符号链接环不抛错) |
| `/tmp/swt-impact/proof4_locks.py` | 全局 birth 锁 / 无关损坏 runtime / retired 残留容器 | 全 PASS (含两进程互斥实测) |
| `/tmp/swt-impact/proof5_side_effects.py` | 子模块仓被写入/删除的既有配置 + network 入口 remote 形态 | 3 项 PASS |
| `/tmp/swt-impact/proof6_live_host.py` | 真机现状 (3 个业务 daemon, 2 个同仓兄弟母体) 只读识别对比 | 基线/工作区 PID 集合完全一致 |

### 1.3 未覆盖 (缺口)

- 未跑仓内任何测试 (`tests/test_swt_submodules.py`, m12, e2e, 快层); 未验证 `/tmp/swt-submodules-regression.log` (128 passed) 的实际覆盖范围, 该日志只有计数.
- `/tmp/swt-submodules-e2e.log` 只作线索: 按交接说明它是 strict-gitdir 改版前的通过记录, 本轮未把它当证据.
- 未创建/操作容器, 未走真实 `birth/resume/terminate` 端到端; 因此"子模块容器在真实 SWT 链路里的完整生命周期"对我仍是**未运行**.
- 未做多模型交叉 (本轮明确不派子代理, 记录该能力缺口).

## 2. 关键安全事实与证据级别

级别: 1 口头, 2 真实 file:line, 3 逐步走查, 4 跑真实代码的可失败证明, 5 运行中应用复现.

| # | 事实 | 级别 | 停步原因 |
| --- | --- | --- | --- |
| S1 | 未传 `--submodule` 时, 单仓 daemon argv / 容器 remote / clone 存在性探针命令与基线**逐字相同** | 4 | 已证明 (proof1), 只 monkeypatch 了 Popen/reserve_port/ssh_command |
| S2 | 未传 `--submodule` 时 `terminate_dirty` / `dirty_explanation` 输出与基线相同 | 4 | proof1 |
| S3 | 新进程识别在**真机现状**上与基线给出相同 PID 集合 (3 个业务 daemon, 含同仓兄弟母体) | 5 | 只读调用查询函数, 未杀进程; proof6 |
| S4 | 新 gitdir 形态 (`--strict-paths` + 私有 gitdir 导出 + `git-daemon-export-ok`) 可被容器 clone; 工作树级 `receive.hideRefs` 仍生效 (新分支/tag 被拒), `updateInstead` 正常落地母体工作树 | 5 | 我自己临时夹具内真 daemon + 真 clone/push (proof2); 未在 SWT CLI 链路里复现 |
| S5 | 同 base-path 下未导出的仓库 (`--strict-paths`) 访问被拒 | 5 | proof2 |
| S6 | 子模块模式 daemon 仍能被"母体目录"识别, 因此 `terminate`/`resume` 能收掉它 (否则会留活 daemon 继续对外提供写面) | 5 | proof2 (daemon C 同时被 mother_a/mother_c 命中) |
| S7 | 旧 runtime (无 `submodules` 字段) 的所有新消费点都走 `.get(...)` 或空默认, 不会被读崩 | 3 | 逐点走查 4684/4746/4787/5184/5248/5870/5931/6225; 新键都是可选附加 |
| S8 | `--force` 强拆机制未被绕过, 且强拆收据 fingerprint 已包含子模块逐仓 dirty (不会用旧票据放行) | 3 | 走查 swt.py:5076-5089 与 4875-4904 (`"dirty": target.get("dirty", {})` 含递归结果) |
| S9 | 子模块容器在 `network update/recover` 上必然失败 (见 R1) | 3+4+作者证据 | 代码走查 + proof5 证明两串 remote 不等; 作者红态日志 `/tmp/swt-submodules-network-red3.log` (我读了尾部: exit 3, 错误串"记录不是本对固定 Git 桥, 不访问真远端", 原夹具 `/tmp/swt-submodules-uop0y8rr/`, 写入 recovery-required) 与我的走查完全一致; 我本人仍未在容器内复跑 |
| S11 | 全局 birth 锁让**既有回归用例**在并发环境下失败 (见 R9) | 4 | 我自己持锁 + 真 CLI 复现: 同一命令锁被占时 `exit=2 FAIL LOCKED 当前主仓已有变更操作 (pid=708555)`, 释放后 `exit=2 FAIL NOT-IMPLEMENTED birth`; `tests/test_swt_m12.py:1652` 正是断言后者 |
| S10 | `git daemon` 每个实例会被 pgrep 匹配到 2 个 PID (父 + 同 argv 子进程) | 5 | proof2/6; 基线版同样如此, 属既有现象, 不是本次回归 |

## 3. 风险 (按我判断的影响排序)

### R1 (应修, 新功能经共享入口失效) 子模块容器的 `network update` / `network recover` 必然失败, 可能把 runtime 卡成 `recovery-required`, 进而挡住该对 `birth`/`resume`

- 位置: 记录 remote 在 swt.py:4381 用 `fixed_git_remote(mother_dir, base_path, git_dir=True)` 写入 gitdir 形态 (如 `git://127.0.0.1:9418/library/.git/worktrees/library-sdk`); 而 `NetworkHost.checks` 在 swt.py:6511 仍用 `fixed_git_remote(Path(target.pair["mother"]["dir"]))` (如 `.../library-sdk`) 与 `record["remote"]` 比对, 不等即 `NetworkError("记录不是本对固定 Git 桥, 不访问真远端", 3)`.
- 连锁: `network_update.py:422` 在 `verified()` 里跑该检查 → 502-517 的 except 分支回滚时又调一次 `verified(before)` → 再失败 → `mark_required()` 写 `network-change.phase="recovery-required"`; `recover()` (558-561) 同样跑 `verified` → 再失败. 之后 `birth`/`resume` 的 `require_no_pending(runtime)` 会拒绝该 runtime, 唯一出路是 `terminate` (脏检查仍需先 push).
- 证据: proof5 末段 (两串字面不等), 加代码走查. 概率: 只要子模块容器上用 `swt network update` 就 100% 触发 (需要 whitelist + 运行中). 代价: 该容器无法再改网络规则, 且 birth/resume 被挡.
- 复现: `uv run --no-project python /tmp/swt-impact/proof5_side_effects.py` 看最后两行.

### R2 (应裁决, 对"别人的仓"的破坏性副作用) 接入子模块会改写子模块宿主仓的共享 config, 并**删除**该仓既有的 `uploadpack.hideRefs`

- 位置: `configure_submodules` (swt.py:1292-1297) 对每个子模块母体调 `configure_repo(子模块主仓, 母体, 分支)` → 写 `receive.denyCurrentBranch=updateInstead`/`denyNonFastForwards`/`denyDeletes`/`extensions.worktreeConfig` 到**子模块仓的共享 config**, 并在 swt.py:610 调 `clear_read_hiding`, 后者 (swt.py:512-524) 对仓级 `uploadpack.hideRefs` 直接 `--unset-all`.
- 证据 (level 4, proof5): 在临时子模块仓预置 `uploadpack.hideRefs=refs/heads/secret` 与 `^refs/heads/public`, 调一次 `configure_repo` 后两条**全部消失**, 同时 `denyCurrentBranch=updateInstead`/`worktreeConfig=true` 被写死. 这些写入 terminate 也不回滚 (与主仓既有形态同构).
- 判断: 主仓上这套行为是既有设计 (D008/D058), 但本次把同一行为扩到用户没交给 SWT 的子模块仓. 对 SWT 自己遗留键 (`!refs/heads/*` 形态) 的作者已在 `resolve_submodules` 里 fail-closed 拒绝 (`legacy_pair_branches`); 但对**用户自有**的读面隐藏值没有任何保护, 会被静默清除.
- 概率: 用子模块接入的仓若配过 `uploadpack.hideRefs` 即必中; 无该键则只有 deny 三键与 worktreeConfig 的持久改写. 代价: 用户既有访问策略被无声删除, terminate 不恢复. 需用户裁决这是否可接受, 或改为拒绝/备份.

### R3 (需裁决, 旧单仓流程收紧) 旧 `switch` 遗留的 retired 残留容器, 现在会挡住同仓同分支的新 birth

- 位置: `assert_mothers_available` swt.py:1327-1331 用 `podman ps -a` (含停止容器), 且**不看 retired**, 唯一放行是"同名且本 runtime 已登记容器". 基线版 `birth_active_container_conflict` (swt.py:846-887) 只把未 retired 记录与 `podman ps`(无 `-a`) 当活跃.
- 证据 (level 4, proof4 第 1 节): 同一 runtime 内只有一条 `retired: true` 记录 + 该停止容器存在时, 基线返回 `None` (允许新 birth), 工作区抛 `PreconditionError("母体已有容器 swt-old-retired")`.
- 概率: 只有历史遗留 (terminate_container_candidates 注释明确承认这类残留存在) 才触发; `terminate` 可清, 但提示文案"母体已有容器 X"不提示"这是 retired 残留/怎么清", 易误判为不能新建. 属收紧而非放宽, 不会造成数据损失.

### R4 (低, 新失败面) 任意一个无关 runtime JSON 损坏, 会让**所有** birth 直接失败

- 位置: swt.py:1309-1311 遍历 `runtime_json_files(records_root)` 用严格 `load_runtime`; 而基线 birth 只 `load_runtime(runtime_file)` (swt.py:3970).
- 证据 (level 4, proof4 第 2 节): 在 records-root 放 `{not json` 的无关文件后, 基线能继续, 工作区抛 `runtime 状态不可读取: .../unrelated.json`.
- 概率低 (写入是原子的 `FileStore().write`); 代价: 全局 birth 停摆, 且错误指向别的仓的文件.

### R5 (低, 误伤面扩大) 进程识别从"同 base-path 的 daemon"放宽到"全机 git daemon", terminate/resume 可能杀掉第三方 daemon, birth 会因第三方 daemon 而拒绝

- 位置: swt.py:923-941 (pgrep 放宽) + `stop_pair_daemons` (swt.py:4963-4979) / `collect_resume_daemons` (5435-5467) 对匹配到的 PID 一律 `SIGTERM`→`SIGKILL`.
- 证据 (level 5, proof2): 我起了一个 `--base-path=/tmp <mother>` 的第三方 daemon E, 基线版对 `mother_a` 匹配为空, 工作区版匹配到 E → 若跑 terminate/resume 就会杀它. 反面同样成立: 若用户已在该母体上跑自己的 daemon, 新 birth 会以 "母体 X 已有存活 daemon" 拒绝 (fail-closed, 可恢复).
- 概率低 (需第三方 daemon 显式把该母体列为 export). 代价: 用户的推送/只读服务被意外终止. 这是原注释"防误伤同父目录其他母体/他仓 daemon"的边界变动, 建议至少记入 ops.md 已知影响.

### R6 (低, 读盘失败面) export 目录里存在不可读的 `gitdir` 普通文件时, birth/status/resume/terminate 全部以 exit 2 中止

- 位置: swt.py:914-918: `(path/"gitdir").is_file()` 后直接 `read_text()`, 无 try/except; 基线版对 `resolve()` 有 `except OSError: continue` (HEAD swt.py:924-928).
- 证据 (level 4, proof3): 构造该文件 0600→000 后, `daemon_export_paths` 抛 `PermissionError`; `main` 只把它翻成 `FAIL ...` + exit 2 (swt.py:6698-6700), 整个命令中止.
- 触发条件罕见 (工作树根下恰好有名为 `gitdir` 的普通文件且不可读/非 UTF-8). 另: 我原本怀疑的"符号链接环触发 resolve OSError"被证伪 — 现代 Python 的 `resolve()` 不抛错, 基线那层 try/except 实际是死代码.

### R7 (低, 决策记录 — 审核期间已由作者补齐, 部分残留) DECISIONS.md 的 D008/D049/D058 口径

审核开始时只改了 `SKILL.md`/`birth.md`/`ops.md`, 账本仍写"每对一个 daemon 服务母体目录""容器 remote 恒定 `git://127.0.0.1:9418/<仓库名>`"; 子模块模式实际是"一个 daemon 服务多个私有 gitdir + `--strict-paths`", 主仓容器 remote 也变成 gitdir 相对路径.
审核期间作者已补: `DECISIONS.md` 新增 **D061** (明确 D008/D049/D058 的服务范围扩展, 共同 base-path 不开放其他仓库, 子模块模式用私有 gitdir + `--strict-paths`), `UBIQUITOUS_LANGUAGE.md` 的"git 守护进程"词条同步. 该记录缺口**基本闭合**.
残留: D061 只扩展了范围表述, 没有落到 D049 那条"容器 remote 恒定 `<仓库名>`"的具体串上 — R1 的根因 (swt.py:6511 仍按旧串比对) 仍在代码里. 记录本身不再算缺陷, R1 要改的是代码.

### R8 (疑点, 未证实) resume 修复路径不处理子模块仓仓级的 legacy `receive.hideRefs`

`resolve_submodules` 在 birth 时用 `legacy_pair_branches(子模块仓)` fail-closed 拒绝; 但 `resume` 的 `configure_submodules`/`configure_repo` 只校验 worktree 层与仓级四键, 不会清或拒子模块仓仓级的旧 `receive.hideRefs`. 若用户在创建**之后**手工加上该键, 理论上可能得到"仓级 + worktree 级"叠加的写面, 具体是放宽还是收紧我未实测, 不据此阻断.

### R9 (应修, 已证实的旧行为破坏 — 本报告最重一条) 新增的全局 birth 锁把跨仓/跨会话并发变成硬失败, 已打破仓库内既有回归断言

- 位置: `acquire_lock` 的 `all_mothers` 分支 (swt.py:6621-6637, 锁文件 `/tmp/swt-birth-mothers-<uid>.lock`) + `main` 在每次 birth 前取得 (swt.py:6669). 锁按**同用户全局**而非按仓/母体集合, `LOCK_NB` 非阻塞, 拿不到立刻 `PreconditionError`.
- 旧行为: 不同主仓 (甚至同仓不同母体) 的两次 birth 可同时进行, 与"本机是否有别的会话在 birth"无关.
- 证据:
  1. 我的复现 (level 4): 外部持锁后跑真 CLI `swt birth --repo <tmp> --branch feature/x --base origin/main`, 得到 `exit=2 FAIL LOCKED 当前主仓已有变更操作 (pid=708555)`; 锁释放后同命令 `exit=2 FAIL NOT-IMPLEMENTED birth`.
  2. 仓库内既有用例 `tests/test_swt_m12.py:1652` (`TestS1CliFlags.test_birth_accepts_base_flag_before_not_implemented`) 断言 stderr 首行是 `FAIL NOT-IMPLEMENTED birth`; 拿不到锁就变 `LOCKED`, 断言失败 (作者 `/tmp/swt-submodules-m12-final.log`: 1 failed, 25 passed; 串行 `-m12-serial.log` 26 passed). 即新锁改变了既有单仓用例的可观察行为, 与"原单仓用法不变"直接冲突.
  3. 作者已在 `VALIDATION.md` 记入"并发试跑曾有 1 条因新增全局 birth 锁非阻塞竞争失败".
- 附带: 文案写"当前主仓已有变更操作", 实际范围是全机同用户, 误导排障.
- 概率: 本仓默认多会话并行, 并行即命中. 代价: 无关会话 birth fail-fast (不丢数据), 但回归与自动化会被误判成代码回归.
- 备注: 另一路审核 `REVIEW.md` 把它记为该报告 R1, 用外部 flock 独立复现; 两边编号体系不同, 结论一致.

## 4. 已排除项

| 查过的东西 | 结论 | 级别 |
| --- | --- | --- |
| 单仓 daemon argv (`start_daemon` 无 submodules 分支) | 与基线逐字相同, 无 `--strict-paths`, base-path/导出目录不变 | 4 |
| 单仓容器 remote 与 resume 侧 `fixed_git_remote` | `git://127.0.0.1:9418/<母体目录名>` 不变 (birth/resume/网络检查三处同串) | 4 |
| 单仓 `assert_container_clone` 存在性探针 | 首条 SSH 命令与基线逐字相同 (空 `clone_dir` 展开为 `""`) | 4 |
| `podman_container_state` 改 `records.append({**record})` | 只新建副本, 无调用方依赖对象同一性 (terminate 从 runtime 重新取 `record` 写回, 见 swt.py:5087-5093) | 3 |
| 旧 runtime 无 `submodules` 键 | 所有新消费点都有 `.get(...)`/空默认; `terminate_dirty`/`dirty_explanation`/`build_state`/`mothers_states`/`list_sandbox` 对旧记录输出不变 | 3 |
| 旧形态 daemon (base-path=主仓父目录 + 导出母体目录) 识别 | 真机 3 个业务 daemon 上与基线 PID 集合完全一致; 同仓兄弟母体不互相误伤 | 5 |
| 子模块模式 daemon 能否被母体目录收掉 (terminate/resume 前提) | 能 (gitdir 反解回母体目录) | 5 |
| `--strict-paths` + 私有 gitdir 导出是否真的安全可用 | 可 clone; 新分支/tag 被拒; 本分支 updateInstead 落地母体; 未导出仓库被拒 | 5 |
| 强拆 (terminate --force) 确认机制 | 未被绕过; 收据 fingerprint 含逐仓 dirty, 状态变化即废票 | 3 |
| 全局锁的持锁时长 | 只在一次 birth 调用期间持有; 出 DECIDE 提前返回即释放, 不跨进程等待 | 3 |
| 主仓/子模块角色互换的独占检查 | runtime 与 podman label 双查均在; 作者测试里有对应断言, 我未运行 | 3 (未运行) |

## 5. 未证实的缺口 (不以有限搜索充当安全证明)

1. 未运行作者 test / e2e: `test_real_submodule_lifecycle_and_push_boundaries` 断言过的完整 CLI 链路 (birth → push → status → terminate → resume) 我一条都没跑, 因此 R1/R3 之外的真实链路行为只能靠走查.
2. `docs/changes/swt-submodules/VALIDATION.md` 在我首轮阅读时是占位 (结果段"实施中. 尚无新能力通过证据"), 收信时已改为实证据 (核心 e2e 10 passed / 快层 128 / m12 串行 26 / 网络红态 / 并发失败记录). 该缺口按作者自报已闭合, 但:**这些都是作者自报计数, 我一条没复跑**; 我的旧行为结论仍只依赖本报告第 2/4 节的独立证明.
3. 未验证 strict-gitdir 版 e2e 是否通过 (交接说明正在重跑). 我只证明了机制本身 (S4/S5/S6), 没证明 SWT 把它接起来后每一步都对.
4. R8 的写面叠加效果未实测.
5. `assert_mothers_available` 里 `sandbox-worktree.mothers` label 解析失败 (空串/非 JSON) 会抛"容器母体登记不可读": 本版只会写合法 JSON, 我未构造真实容器去触发, 只列作走查观察.

## 6. 最便宜的复现 (合并前先跑这三条)

```bash
# 1) 单仓行为是否真的没变 (基线版 vs 工作区版逐字对比, 只 monkeypatch 外部边界)
uv run --no-project python /tmp/swt-impact/proof1_single_repo.py

# 2) 进程识别与 gitdir 导出实效 (自建临时 daemon, 只 127.0.0.1, 结束自清)
uv run --no-project python /tmp/swt-impact/proof2_pids.py

# 3) 全局锁 / 无关损坏 runtime / retired 残留容器三条收紧
uv run --no-project python /tmp/swt-impact/proof4_locks.py
```

R1 的最小静态复现 (不需要容器): 在任一子模块模式 runtime 里比较 `record["remote"]` 与 `fixed_git_remote(母体目录)`, 两者必不相等, 即 `swt network update` 必失败.

## 7. 结论 (本节只作旧行为影响结论, 不替代功能验收与测试红线专审)

- 单仓既有路径 (birth/resume/status/terminate 的 argv、remote、clone 探针、脏检查语义、daemon 识别) 在**串行/无并发**场景下未发现破坏: 逐字等价 + 真机识别一致. 但 R9 证明并发场景下既有用例的可观察行为已变, 属已证实的旧行为破坏.
- 需要作者修的 2 条: R9 (全局锁跨仓硬失败, 已打破 `test_swt_m12.py:1652` 的既有断言, 文案也误导), R1 (子模块容器网络维护必然失败并可能卡住 birth/resume).
- 需要用户裁决的 2 条: R2 (改写/删除子模块仓既有 git config, 尤其静默清 `uploadpack.hideRefs`), R3 (retired 残留容器挡住新 birth).
- 可接受但建议记账的低风险: R4, R5, R6, R7; R8 留作疑点.
- 本报告未移动目标提交 HEAD, 未提交任何内容.
---

# 第二轮复核 (2026-12-03, 作者按用户授权修复后)

审核者同上, 未参与实现与修复. 本轮只判"确证的实现错误 / 违反已定要求 / 回归", 不为低风险观察扩范围.

## 2.0 复核基线

- HEAD 仍 `b3b763a25fd768d5f6eda0d265693c9e6b8c0ed2`, 未提交, 我未改动任何产品/测试文件.
- 冻结声明实测吻合: `swt.py` sha256 `28943a01f6ee073427f7fccbfee0f04bca36775d4a6e3264696eff622f517228`, `tests/test_swt_submodules.py` sha256 `e93e35cc516a899bd873aa79201b0dc49e06baf10e14fd8667ab4dddae4f4b84`.
- swt.py 本轮改动量 444 行 (上轮 343): 我读了完整 `git diff HEAD` 与受影响的完整调用链 (`resolve_submodules`/`validate_submodule_config`/`configure_submodules`/`assert_mothers_available`/`birth` 新 birth 段/`resume`/`NetworkHost.checks`/`acquire_lock`/`main`/`daemon_export_paths`).
- 作者证据 (我读过尾部, 只作线索): 核心 e2e `/tmp/swt-submodules-fix2.log` = 13 passed in 80.36s, `.exit` = 0; 快层 `/tmp/swt-submodules-regression-fix.log` = 128 passed; m12 `/tmp/swt-submodules-m12-fix.log` = 26 passed (与 e2e 并行跑). 我未复跑其中任何一条.
- 本轮新证据脚本: `/tmp/swt-impact/proof7_round2.py` (逐条修复点), `proof8_malformed.py` (损坏记录形状), `proof9_repo_lock.py` (仓级锁语义); 另复跑首轮 `proof1`/`proof6`.

## 2.1 首轮发现的核准结果 (逐条)

| 首轮项 | 本轮状态 | 我的独立证据 |
| --- | --- | --- |
| R9 全局锁跨仓硬失败 + 打破 m12 断言 | **已修复** | proof7: 锁被占时子进程等待 10.1s 后超时, 文案改为"本机母体登记等待超时, 请重试 birth"且不再出现"当前主仓", 等待期间有一行 stderr 提示; 同一被占锁下 `birth --base` 的 NOT-IMPLEMENTED 前置 0.2s 返回原断言 (证明锁已不在 main); proof9: `main` 里已无 `birth_lock`, `all_mothers=True` 全文件只剩 1 处调用点 (birth 登记段). 作者并行 m12 26 passed 与此一致 |
| R1 子模块容器 network update/recover 必失败 | **已修复** | proof7: 单仓 checks 算式与 HEAD 逐字相同 (`git://127.0.0.1:9418/project-feature`); 子仓 birth 写入的 remote 与 checks 重算的 remote 相等; `daemon_base_path` 不传 repo 与传 repo 结果一致 (commonpath 收敛). 作者 e2e 新增的 network update/recover 用例 13 passed 覆盖真入口 |
| R2 静默删除子模块仓既有 `uploadpack.hideRefs` | **已修复 (改为拒绝)** | proof7: 仓级与母体 worktree 级 `uploadpack.hideRefs` 均被 `validate_submodule_config` 拒绝, 用户值原样保留 (两条值前后一致); 干净子仓放行且写面就位; 两个子仓中后一个冲突时前一个也不被顺手改动 (先全量校验后写). `reference/birth.md` 已补"已有异值拒绝覆盖 / 不静默删除用户读权限设置" |
| R3 retired 残留容器挡住新 birth | **已修复** | proof7: 只有 retired 残留容器时允许新 birth; 同名活跃容器仍被拒; retired 与活跃并存时仍拒 (独占未放宽) |
| R6 读盘错误未捕获导致全命令中止 | **已修复** | proof7: 不可读 `gitdir` 只打一行 stderr 并跳过 (返回空集, 不抛); pgrep 文本引号不闭合时 `shlex.split` 失败返回空集 |
| R7 决策记录失同步 | **已闭合** | `DECISIONS.md` D061 + `UBIQUITOUS_LANGUAGE.md` + `reference/{birth,ops}.md` 已覆盖服务范围、gitdir 拓扑、锁语义、配置拒绝口径 |
| R8 resume 不处理子模块仓 legacy `receive.hideRefs` | **已闭合 (改为拒绝)** | `validate_submodule_config` 在 `resume` 顶部逐仓调用, legacy 形态直接 PreconditionError, 不再走"仓级+worktree 级叠加"的未知口径 |
| R4 无关损坏 runtime 挡住全部 birth | **保留未修** (不在用户授权范围) | 见下 2.2, 且本轮新增一处同族未兜底错误 |
| R5 进程识别放宽到全机 git daemon 的误伤面 | **保留** (用户明确不扩大 daemon 清理范围) | 正常场景只有一个同时导出全部仓的 daemon, 主母体已能匹配; 我首轮已证机制, 本轮不重提为缺陷 |

## 2.2 本轮新发现 (确证实现错误, 低概率, 不阻断)

### N1 `assert_mothers_available` 对损坏的 `containers` 形状无兜底, 会抛未捕获异常 (traceback), 且每次 birth 都遍历全部 runtime

- 位置: swt.py:1328-1330 (冻结版). 本轮为"retired 兼容"新加的三行:
  `records = data.get("containers", [])` → 直接 `for item in records` 取 `item.get(...)`, 无 `isinstance(records, list)` / `isinstance(item, dict)` 兜底.
- 证据 (level 4, `/tmp/swt-impact/proof8_malformed.py`): 在 records-root 里放一个无关 runtime 文件, 分别把 `containers` 写成 `null` / 字典 / 字符串, 调 `assert_mothers_available` 得到
  `TypeError: 'NoneType' object is not iterable` / `AttributeError: 'str' object has no attribute 'get'` (两次). `main` 只捕获 `SwtError`/`OSError`, 所以是 traceback (非 exit 2 的 FAIL 文案).
- 与既有约定不一致: 同函数上一步 `load_runtime` 对不可读/非对象文件已经规范地转成 `PreconditionError("runtime 状态不可读取")`; HEAD 的 `birth_active_container_conflict` 也有 `if not isinstance(records, list): records = []`.
- 覆盖率: 因为 `assert_mothers_available` 现在每次 birth 都遍历所有 runtime, 一个坏文件的代价是**全部 birth 停摆** (与 R4 同一族). 概率很低 (runtime 由 `FileStore().write` 原子写入, 只可能来自人工改坏/外部损坏).
- 建议 (最小 diff, 一行): `records = [item for item in data.get("containers") or [] if isinstance(item, dict)]`, 与 HEAD 同口径.
- 定性: 新代码路径引入的确证实现错误, 影响面低, **我不据此阻断**, 请作者决定是否顺手补.

## 2.3 旧行为影响: 本轮未发现新增回归

| 核对项 | 结果 | 证据 |
| --- | --- | --- |
| 单仓 daemon argv / 容器 remote / clone 探针命令 / dirty 语义 | 与 HEAD 逐字相同 (本轮复跑) | proof1 全 PASS |
| 单仓 `NetworkHost.checks` 的 remote 算式 | 与 HEAD 逐字相同 | proof7 第 1 节 |
| 真机业务 daemon 识别 (3 个 daemon, 2 个同仓兄弟母体) | 与基线 PID 集合完全一致 | proof6 复跑全一致 |
| 仓级锁语义 (快速拒绝 + 原文案) | 未变: 重复获取立刻 `LOCKED 当前主仓已有变更操作 (pid=...)` | proof9 |
| 全局锁持锁范围 | 只在"新 birth 的占用检查到 runtime 登记"之间; 镜像准备/容器创建/初始化/重入路径都不持全局锁 | 代码走查 (birth 新 birth 段 `with` 边界) + proof7 |
| 早于锁的第一次 `assert_mothers_available` | 只作提前失败优化, 锁内会重做, 不构成绕过 | 代码走查 (swt.py:4029 与 4300 附近两次调用) |
| `validate_submodule_config` 对"缺失配置"的处理 | 放行 (只拒绝冲突值), 所以配置漂移仍由 resume 修复, 不会把可修复状态判死 | proof7 第 3 节 |

行为收紧提示 (按用户已授权取舍, 不算回归): 子模块仓一旦被用户加上 `uploadpack.hideRefs` 或 legacy 形态配置, `resume` 现在会在资源变更前 exit 2 拒绝, 而不是先修桥再报错; 方向是 fail-closed 且文案指明仓路径, 与"先拒绝不删用户值"一致.

## 2.4 本轮未覆盖

- 未运行作者任何测试 (e2e / 快层 / m12), 未创建或操作容器, 未跑 conftest; 上面"作者证据"只是我读了日志尾部.
- 未在真实容器内验证 `network update/recover` 的完整链路, 只证明了 remote 拓扑算式一致 (算式一致是它成立的必要条件).
- 未复现多会话同时真 birth 的排队场景 (只验证了锁的等待/超时与调用位置).

## 2.5 第二轮结论

- 首轮 9 项中 7 项 (R1/R2/R3/R6/R7/R8/R9) 已修复并经我独立复核; R4/R5 按用户取舍保留.
- 本轮未发现新增旧行为回归; 单仓等价性与真机识别第二轮复跑仍全 PASS.
- 新增确证实现错误 1 条: N1 (`containers` 形状无兜底 → traceback), 低概率, 不阻断, 建议一行兜底.
- 本报告未移动目标提交 HEAD, 未提交任何内容.

---

# 第三轮复核 (2026-12-03, 只核 N1 两行修复与新增用例)

范围和上两轮一致: 只读, 未改产品/测试, 未建容器, 未提交, HEAD 仍 `b3b763a25fd768d5f6eda0d265693c9e6b8c0ed2`. 本轮按收尾请求只核 N1 与新增原因断言, 其他已通过项不重开.

## 3.1 冻结与改动范围

- 实测冻结吻合: `swt.py` sha256 `6f00306eb033e51f5e7ca5376d12b0996ed666a240298b9559d1124e5393dc9f`, `tests/test_swt_submodules.py` sha256 `529f0dc8d3da481c4273f003a858b42040a54e8a37ce148ce1cadea25442c2de`.
- 改动范围核对 (不是逐字节 diff, 我没有上轮冻结副本): `git diff --stat HEAD` 的插入行从 400 增至 402, 净增 2 行, 全部落在 swt.py 的 `assert_mothers_available`; 测试文件按我上轮读过的锚点复核, 第 111 行未移, 222 行之后的锚点一律右移 10 行, 即只插入了一个 9 行参数化用例 (4 例) 加空行, 未见其他改动.
- 修复实文 (swt.py:1328-1330):
  `records = data.get("containers", [])` -> `if not isinstance(records, list) or any(not isinstance(item, dict) for item in records): raise PreconditionError(f"runtime 容器清单不可读, 无法检查母体占用: {path}")`.
  方向是"明确拒绝", 不是过滤/空列表跳过, 与函数 docstring"损坏记录不当作空闲"一致.

## 3.2 N1 核准 (证明脚本 `/tmp/swt-impact/proof10_round3.py`)

| 输入 | 结果 |
| --- | --- |
| `containers` = `null` / dict / str / `["bad"]` / `[null]` | 5 种全部 `PreconditionError: runtime 容器清单不可读, ...`, 无未捕获异常 |
| `containers` 缺键 / `[]` / `[{"name": "x"}]` / `[{"name": "y", "retired": true}]` | 4 种全部放行 (不误拒: 老记录 `containers: []` 与只有 retired 记录的情形仍按上轮语义工作) |
| 真 CLI (`swt birth` + 坏 runtime 文件) | `rc=2`, stderr 首行 `FAIL runtime 容器清单不可读, 无法检查母体占用: <path>`, 无 `Traceback` |

结论: N1 已修复, 失败面从 traceback 收敛成带路径的明确拒绝.

## 3.3 新增用例核对

`tests/test_swt_submodules.py:226-233` 新增 `test_malformed_occupancy_record_is_rejected_without_traceback`, 4 个参数 (`None`/`{}`/`"bad"`/`["bad"]`), 用 `expected=2` + `message="runtime 容器清单不可读"` 断言原因, 并断言 stderr 无 `Traceback`, 以及 records-root 里只有该夹具自己写的文件. 与我实测的 4 类红态一一对应; 另有一层"不误拒"只由产品侧保证, 未进测试 (可接受, 不要求扩用例).

## 3.4 本轮未覆盖 / 仍开放

- 最终 e2e: 我开始本轮时 `/tmp/swt-submodules-final.log` 只有 15 行夹具行且无 `.exit`; 我写完本节前复核到该跑已完结: 汇总行 `17 passed in 83.10s (0:01:23)`, `/tmp/swt-submodules-final.exit` = `0`, 夹具行 17. 这是**作者自跑结果, 我只读日志尾部, 未复跑**, 按留证纪律记为线索级, 不作我的独立证据; 结论上它支持"N1 未破坏既有链路", 不改变上一句的边界.
- 前两轮保留项不变: R4 (无关损坏 runtime 会挡住全部 birth, 现在是干净的 exit 2 而非 traceback) 与 R5 (进程识别误伤面) 按用户取舍保留; 本轮不重开.

## 3.5 第三轮结论

- N1 两行修复生效且方向正确 (拒绝, 不跳过), 合法记录不被误拒, 真 CLI 无 traceback.
- 新增 4 条原因断言与实际红态对应, 未发现夹带其他产品/测试改动.
- 旧行为影响侧维持第二轮结论: 无需再修. 收尾无未闭合的审查项; 唯一边界是最终 e2e 我未复跑, 只核了作者日志尾部 (17 passed / exit 0).
