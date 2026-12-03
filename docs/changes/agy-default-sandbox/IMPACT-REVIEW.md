# 旧行为影响独立审核 (agy 新沙盒默认支持, 未提交工作区)

记录时间: 2026-12-02T17:22Z. 审核者: 独立审核会话 (未参与实现), 独立信箱 pi/mailbox session `01a237c0-bb6e-7016-9140-f2e63c4aea82`.

## 0. 审核基线 (不是提交审查)

- HEAD 基准: `37a6bf8ce851439372b18cff88987fc3394e9725`, 本轮全程未改动 HEAD, 未 commit/stash/reset/clean, 未改作者任何文件.
- 被审对象 = **未提交工作区**: `git diff HEAD --` 的 13 个 tracked 文件 + 未跟踪 `docs/changes/agy-default-sandbox/` 与 `tests/test_swt_agy.py`. 正式提交差异为空, 本轮不是 code-review 的提交审查, 也不为跑流程造提交.
- 工作区快照 (审核开始时): ` M tests/README.md`, ` M tests/test_agent_templates_safety.py`, ` M workflow/use-sandbox-worktree/{SKILL.md,agent-prompts/ENV.md,reference/{agent-templates,delivery,maintenance,risks}.md,scripts/agent_config/{common,launch,runtime,template}.py,scripts/swt.py}`, `?? docs/changes/agy-default-sandbox/`, `?? tests/test_swt_agy.py`. `image-prep.py` 零改动 (与作者声明一致).
- 权威输入: `REQUIREMENTS.md` (用户已确认规则); 作者报告 `README.md`/`VALIDATION.md` 只作待核实证据.

### 本轮边界 (未越权)

只读源码; 只写本报告与 `/tmp/agyrev/` 证据. 未构建/拉取镜像, 未创建容器/netns/nft, 未调真实 Podman, 未读真实 Google 凭据, 未发 Google/模型请求, 未装软件, 未同步部署, 未用宿主绕过沙盒. 容器内 pytest/gherkin 未装, 只用 `uv run --no-project --offline python -m unittest` 与仓库外临时证明脚本.

不作为产品验收或部署结论; 不重复另一会话的 token 内部/测试红线专审.

## 1. 做了什么 (读/跑/未覆盖)

读: `AGENTS.md`, `README.md`, `docs/changes/agy-default-sandbox/{REQUIREMENTS,README,VALIDATION}.md`, `workflow/blast-radius/{SKILL.md,reference/multimodel.md}`, `workflow/verification-contract/SAFETY.md`, `docs/adr/0009..0019`, `docs/language/UBIQUITOUS_LANGUAGE.md`, 以及 `swt.py` 全量新旧路径 (`birth`/`resume`/`status`/`list`/`terminate`/`guard`/`target`/`operate`/`image_reference`/`resolve_image_pin`/`podman_container_state`/`upsert_container_record`/`decision_pending`/`receipt_files`/`expire_receipts`/`create_receipt`/`main`), `agent_config/{common,launch,runtime,template}.py`, `image-prep.py` 的镜像 label/tool marker 生成段, `tests/test_swt_agy.py` 覆盖面, `tests/test_agent_templates_safety.py` 的 Lifecycle/Resume 夹具.

跑 (全部只读, 无外部副作用):

| 命令 | 基线 (`git archive HEAD` 到 `/tmp/agyrev-baseline`) | 当前工作区 |
| --- | --- | --- |
| `python -m unittest tests.test_agent_templates{,_fixture,_codex_validation,_safety}` | Ran 97, 3 失败, 1 跳过 | Ran 97, 3 失败, 1 跳过; 失败清单与基线 **逐条相同** |
| 上面 4 个之外的 10 个快层文件 (list/birth_env/stage_env/env_docs/llm_select_mount/old_mechanism_retired/m08_delivery/m08_headed/web_access/novnc_access) | Ran 142, 1 错误 (我复制目录非 git 仓导致 `git ls-files` 失败) | Ran 142, OK |
| `tests.test_swt_m04.{ArgumentGuard,NetworkMode,FirewallExtension}` + `test_swt_m09.TestWsFrameDecode` + `test_swt_m07` 6 个非 E2E 类 | Ran 35, 1 失败 + 2 setUpClass 错误 | 完全相同 (nft/netns 权限环境原因, 与本改动无关) |
| `tests.test_swt_agy` | 不存在 | Ran 34, OK |

三个基线失败名 (`test_verified_birth_reentry_uses_frozen_snapshot_not_latest_template` 与 `test_new_and_old_ready_resume_are_separate` 两条) 两棵树逐条一致, 不是本改动引入; 但见发现 F13.

另跑 4 个仓库外一次性证明脚本 (`/tmp/agyrev/proof_*.py`, 非正式 TC, 见各部分原始输出), 均只替换 Podman/进程外部边界, 其余为真实代码 + 临时目录真实文件.

未覆盖: 真实镜像/容器/Podman/netns/nft/SSH/网关/真实凭据/多容器并发/自动续期/镜像层安装 agy; pytest 风格快层 (`test_swt_herdr.py`, `test_swt_network_update.py`) 与全部 E2E (`test_swt_m12`, m04/m07/m09 的 E2E 类, `test_swt_network_e2e`, `test_swt_clone_verify`); 未做多模型交叉 (本轮明确不派子代理, 记录该能力缺口).

## 2. 关键安全事实与证据级别

级别: 1 口头, 2 真实 file:line, 3 逐步走查不可达/可达, 4 跑真实代码的可失败证明, 5 运行中应用复现.

| # | 事实 | 级别 | 停步原因 |
| --- | --- | --- | --- |
| S1 | 已 born 记录的 birth 重入在触碰新 agy 门禁前就 return, 旧镜像容器不受影响 | 4 | 已证明, 见 E1 原始输出 |
| S2 | 宿主侧改 `TOOL_ACTIONS` 不影响旧容器 (旧容器用自己镜像内的 runtime.py 与 marker) | 3 | 无 Podman 不能实跑容器内工具; 走查 `TOOL_ACTIONS` 只有 `image-prep.py:407` 写 marker 与镜像内 `runtime.py` 读 |
| S3 | 注入先于模板安装, 不会触发 "目标存在 OAuth 数据" 拒绝 (`OAUTH_PATHS` 不含 agy 路径) | 3 | 走查 `runtime.py:31` 与 `install_payload` |
| S4 | `agy-auth-update` 对 "容器内还没有副本" 的目标必然失败 | 4 | 双侧真实实现对接证明, 见 F1 |
| S5 | 当前仓库任何构建产物都不带 agy 支持标记, 新 birth 门禁不可满足 | 3 | 需真实构建才能到 4, 本轮禁止; 走查全仓无写入者 |

## 3. 发现 (风险), 按严重度

### F1 (原判高, 见 §7 更正为中高) `agy-auth-update` 无法完成它被文档承诺的主要用途: 给缺副本的容器补注入

> **本条已由 §7 更正**: 走公开入口实跑后确认不是永久死路, 而是"容器侧已写入却报失败"的假失败 + 记录漂移, 重试一次可收敛 (rc 3 → 再 DECIDE → rc 0). 原始判据保留在下方供核对, 结论以 §7 为准.

- 位置: `swt.py:1886-1887` (宿主 `overwrite` 只接受 `updated`) 对 `runtime.py:198-232` (容器侧首次创建返回 `injected`), 对照 `runtime.py:233-256` (更新分支才回 `updated`).
- 证据级别 4. 用两侧真实实现对接 (容器侧真实 `runtime.agy_token`, 只把 `run_bytes`/Podman 边界换成把真实 report 交回宿主), 原始输出:

```
容器侧真实 report: overwrite=True 首次(无副本) -> {'status': 'injected'}
容器侧真实 report: overwrite=False 首次(无副本) -> {'status': 'injected'}
[birth 注入 (overwrite=False)] 宿主返回 status=injected
[agy-auth-update (overwrite=True), 容器内原本没有副本] 宿主拒绝: agy 凭据更新未生效 (容器报告副本未变), 不交付
```

- 后果: 出生时宿主无凭据文件 (记录 `agy.auth=absent`, 受 R4 允许) 或有副本被用户删除/换登录之前, 走 `agy-auth-update` 一律 PARTIAL(3) 且副本与记录都不改. 而 `birth` 重入对已 born 记录直接 return (S1), `resume` 按 R5 不注入 — 于是**已 born 容器没有任何 swt 入口能补上凭据**, 只能进容器手工登录 (文档未提).
- 同一条错误指引散在 5 处, 会直接把用户/宿主 agent 带进死路:
  `swt.py:1916` ("可用 agy-auth-update 补注入"), `reference/delivery.md:18` ("absent … 补注入用 swt.py agy-auth-update"), `agent-prompts/ENV.md:11` ("缺失…可请宿主用 swt.py agy-auth-update 补"), `reference/agent-templates.md:22`, `SKILL.md:29`.
- 概率: 高 (缺宿主文件就是 R4 明确许可的常态路径). 代价: 该容器永久 agy 未登录, 且每次尝试得到误导性 PARTIAL.
- 便宜复跑: 见第 5 节脚本; 也可最小改法验证: 让宿主在 `overwrite` 时接受 `{"injected","updated"}` 或让容器 `overwrite=True` 新建后回 `updated`.

### F2 (中高) 新 birth 门禁把 "旧记录 PARTIAL 重入" 从可补完变为硬拒绝

- 位置: `swt.py:3945-3946`. 条件 `not fixed_meta or not container_exists(args.name)` 在 **有 fixed_meta 但容器还没创建** 时也为真, 而 `stage ∈ {mother, config, daemon}` 的 PARTIAL 记录恰好永远没有容器 (`swt.py:3975` 接受这些 stage 重入, 容器在更后面才建).
- 证据级别 4. 用真实 `swt.birth` 驱动一条 `stage=daemon`、旧镜像 (无 label)、容器不存在的 PARTIAL 记录, 原始输出:

```
--- A 旧镜像 + PARTIAL(stage=daemon) + 容器不存在 (agy label='', container_exists=False) ---
outcome: ('FAIL', 2, '镜像缺 agy 支持标记, 新沙盒默认要求 agy 1.5.22; 须经审批构建含 agy 的新 base/display/项目镜像后用 --image <ref> 重跑, 不重贴旧镜像标签冒充支持')
resource mutations: []
runtime record changed: False
--- B 新镜像(带标记) + PARTIAL(stage=daemon) + 容器不存在 (agy label='1\n') ---
outcome: ('FAIL', 2, '镜像内模板解析器不接受本次模板快照…原因: 预检报告结构不符, 不转发原始输出')   # 已越过 agy 门禁, 卡在我替换的 Podman 边界
resource mutations: []
--- C 旧镜像 + PARTIAL(stage=daemon) + 容器已存在 (container_exists=True) ---
outcome: ('FAIL', 2, '同一次创建的主机名/网络选择已固定, 不允许重入换参数')   # 根本没探测 agy label
```

- 后果: 升级 skills 源码后, 改动前留下来的 "尚未建容器" 的 PARTIAL 对新 birth 记录会被新门禁永久挡住, 只能等新镜像才能补完; 而 README 只写了 "已完成创建的旧记录重入 (容器已在) 不受影响", 没提这一类. 记录本身没被破坏 (runtime 未改, 资源未动), 所以只是卡住, 不是数据风险.
- 概率: 低-中 (需要改动前留下的半成品对). 代价: 该对停摆到镜像批次落地.
- 需要裁决: R1/R2 要的是 "新沙盒带 agy", 半成品对不算新沙盒; 若认同, 门禁可收窄为 `fixed_meta is None` (或额外允许已存在 fixed_meta 的 PARTIAL), 并在 README/交付文档写明这一类.

### F3 (中高, 交付缺口而非旧行为回归) 门禁目前不可满足: 没有任何镜像会带 agy 标记

- 位置: 门禁 `template.py:446-459`; 全仓 grep `agy-support|swt-agy-support` 只有 `common.py:14,21,38`, `template.py:21` 的**读取方**, 无写入方: `image-prep.py` 只写 `run.sandbox-worktree.agent-template-contract` (`image-prep.py:290,635-638`) 与 `agent-tool-actions` (`image-prep.py:407`), 没有 agy label, 也没有 `/etc/swt-agy-support`.
- 证据级别 3 (需真实构建才到 4, 本轮禁止构建).
- 后果: 源码合入后, 用本仓库 `image-prep.py` 按既有流程构建出来的镜像仍然会被新 birth 拒绝 ("镜像缺 agy 支持标记"); 用户按文档 "构建镜像→重跑 birth" 会形成死循环. `swt birth` 在镜像批次落地前对所有人不可用, 且没有临时旁路开关. 这不是回归 (R1/R2 有意 fail-closed), 但属必须让用户知道的运行影响.
- 另: `SKILL.md` birth 段与 `reference/image-prep.md` 没有写这个新前置, 只有错误消息自带指引.

### F4 (中) 宿主凭据 "文件在但不可用" 会让 birth 直接 PARTIAL, 与 R4 "照常 birth 交付未登录" 字面不一致

- 位置: `swt.py:1858-1871` (只有 `FileNotFoundError` 映射 `absent`; 软链/目录/644/属主不符/空文件/超大 一律抛) → `swt.py:1912` `partial=True` → PARTIAL(3).
- 证据级别 3+4: 走查确认只有缺失被当作 absent; 作者测试 `HostSourceTests.test_bad_mode_owner_or_shape_refused` 也断言拒绝 (即作者有意如此).
- 冲突点: R4 说 "宿主无可用文件时照常 birth"; 一个 644 或空文件的 agy 凭据正属 "无可用文件". R3 说 "拒软链和不安全路径" 更像拒**注入**, 不一定要拒整个 birth. ADR 0018 也有先例: 可选增强缺失时 "不得硬拦 birth, 软跳过加 stderr 告警".
- 后果: 一个与容器无关的宿主文件权限 (agy 自己写文件时的 umask) 能把整条 birth 打成 PARTIAL; 用户需 chmod 后重入 (可恢复), 但成本与心智负担落在最常用的路径上. 概率: 中 (宿主 umask/备份恢复很常见).
- 需裁决: 是否改为 "不可用即按 absent 处理 + stderr 明示", 或保留硬拒但在 SKILL/交付/风险文档里显式写明 "宿主凭据权限不符会阻断 birth".

### F5 (中) "容器内 agy 已退出" 的双探测可能整体探不到, 方向是 fail-open

- 位置: `swt.py:1891-1901`: `pgrep -x agy || pgrep -f '[/]opt/swt-agent-bin/agy'`.
- 证据级别 3 (agy 的分发形态/进程名未查证, VALIDATION 也承认 URL/格式未查证).
- 分析: 入口链是 `/usr/local/bin/agy` → `launch.py` → `execve("/opt/swt-agent-bin/agy")`, 而 `/opt/swt-agent-bin/agy` 在现有镜像里是**指向真实二进制的软链** (`image-prep.py:292-296`). 若真实 agy 是 `#!` 脚本 (node/python), 内核执行时 comm 变成解释器名, `pgrep -x agy` 落空; 而 `-f` 模式要求命令行为字面 `/opt/swt-agent-bin/agy` — 脚本形态下内核把脚本路径放进 argv 还能命中, 但如果 agy 是原生启动器再 `exec` 子进程, 或包装脚本自己再 exec 别的路径, 两个探针都可能落空.
- 后果: 探不到时 `agy_running()` 返回 False, `agy-auth-update` 会在 agy 仍在运行时覆盖凭据副本, 直接违背 R6 的 "要求目标 agy 已退出" 前提; 失败方向不安全. 概率: 取决于镜像批次怎么装 agy (未查证).
- 建议: 镜像批次落地时以真实 agy 形态复核探测 (或改成扫 `/proc/*/exe` 是否指向 `/opt/swt-agent-bin/agy`/真实二进制, 探不到时 fail-closed).

### F6 (中) 容器记录 `agy.auth` 有 4 种取值, 交付文档只列 2 种

- 代码: `injected`/`absent` (`swt.py:1913`), `exists` (重入不覆盖, 同处), `updated` (`swt.py:1990`).
- 文档: `reference/delivery.md:18` 只列 `injected`/`absent`/无字段.
- 后果: 宿主 agent 按文档汇报会漏 `exists`/`updated` 两种真实状态 (例如更新成功后记录变 `updated`, 文档没说); 交付口径不稳. 概率: 高 (更新一次就发生). 代价: 交付信息不准确, 不涉密.

### F7 (中低) `status`/`list` 不暴露 agy 状态, 但交付文档要求按记录分行报告

- 位置: `podman_container_state` (`swt.py:4444-4466`) 用固定键集重建容器条目, 没有 `agy`; `build_state` (`swt.py:5557`) 也不透出容器记录的 `agy`; `print_delivery_lines` 未改.
- 证据级别 4 (读代码 + 快层套件全绿, 说明输出结构未变).
- 后果: 交付/查询时必须绕过脚本直接读 `<records-root>/runtime/<identity>.json` 才能拿到 `agy.auth`; `birth`/`birth 重入` 只在 stderr 打一行, `status`、`/list-sandbox` 完全看不到. 与 delivery.md 的 "按容器记录 agy.auth 分行报告" 的意图有落差 (可行但脆).

### F8 (低-中) label、`/etc/swt-agy-support`、容器内 `token` 动作是三件独立构建事实, 无交叉校验

- 位置: `template.py:446` 只认 label; `runtime.py:203` 只认 `/etc/swt-agy-support`; `common.py:15` 的 `token` 动作靠镜像内 `runtime.py` 版本.
- 后果: 一旦镜像批次写 label 却沿用旧 `agent_config` (或忘写 support 文件), birth 会 PARTIAL, 原因是白名单外文案 ("初始化工具仅用于契约匹配的新容器"), 宿主只显示 "原始输出已隐藏", 排障困难. 属镜像批次风险提示, 非本轮源码缺陷.

### F9 (低) 更新被拒时的退出码落在 PARTIAL(3), 与 "拒绝" 语义和协议 3="中途可重入" 不符

- 位置: `swt.py:1989` (`partial=True`) 使容器侧拒绝 (如既有副本 644/软链/非普通文件) 变成 3; 而宿主侧同类拒绝 (无源文件/软链/agy 运行中) 是 2 (`swt.py:1956-1964`).
- 后果: 同一 "拒绝且保留原副本" 的结局有两种退出码; 对 3 重跑同样失败, 调用方按协议会误当可重入. 作者测试 `test_injection_failure_is_partial_and_keeps_record` 已把 3 固化, 属有意选择, 但语义建议统一.

### F10 (判断性, 规范/坏味道) 重复的宿主源校验与冗余字段

- `Duplicated Code`: 宿主源 "普通文件/拒软链/600/属主" 校验写了两遍半 — `swt.py:1859-1872` (非覆盖分支 lstat)、`swt.py:1959-1964` (更新分支 lstat)、`swt.py:1830-1851` (读取时 O_NOFOLLOW+fstat 再验). 三处口径未来易漂 (例如只给其中一处加 "大小上限").
- `Primitive Obsession`/冗余: `record["agy"] = {"supported": True, "auth": …}` 的 `supported` 恒为 True, 与 "字段存在" 等价; 更新门禁又判 `supported is True` (`swt.py:1943`) — 判据重叠, 将来若写 `supported: False` 语义未定义.
- `Dead code`/重复: `parse_args` 已 `--name required=True`, `swt.py:1928` 又 `if not args.name` 抛错.
- `Middle Man` 近似: `fixed_stderr_reason` 与 `stderr_reason` (template.py) 并存, 两套白名单解析逻辑 (前者按行 JSON, 后者按固定集合), 增加下一次改错误文案的同步面.

### F11 (低, 记录/文档) 新子命令与新领域概念没有进 ADR/领域语言, birth 段也没有新前置说明

- `docs/adr/0009-swt-five-subcommands-decision-receipt.md` 末段明确登记了命令面 (birth/resume/status/terminate + display-check + enroll-device-key + list), 本改动新增 `agy-auth-update` 未补记; `docs/language/UBIQUITOUS_LANGUAGE.md` 无 "agy 登录凭据副本" 术语 (全仓 grep 仅代码与 skill 文档).
- `SKILL.md` 主流程 birth 行未写 "必须带 agy 标记镜像, 否则拒绝" (只有 `agy-auth-update` 行与 `reference/agent-templates.md` 提及).
- 后果: 后续会话读 ADR/领域语言会得到过期命令面; 运维读 SKILL 不知道 birth 新前置.

### F13 (交叉发现, 交测试红线专审, 不在本轮结论内) 旧 "已 born 重入" 回归自基线起就是红的

- `LifecycleTests.test_verified_birth_reentry_uses_frozen_snapshot_not_latest_template` 在 HEAD 与本工作区**同时**失败, 原因相同: 夹具把 `configure_repo` 当成 "门禁前的资源改动" 禁止, 而 born 重入路径 `swt.py:3788` 会调它. 说明 "旧记录重入不受影响" 在仓库里**没有绿色自动化覆盖**; 我用 E1 的临时证明补了观察, 但不改测试 (不属本轮授权, 也不该由审核者改).

## 4. 已排除项

| # | 结论 | 证据级别 | 依据 |
| --- | --- | --- | --- |
| E1 | 已 born 记录的 birth 重入不触碰新门禁; 旧记录输出不变, 新记录只多一行 stderr | 4 | `/tmp/agyrev/proof_born_reentry.py`: 两种记录都 `return 0`, agy label 探测次数 **0**; 旧记录 stderr 为空, 新记录 stderr = `[SWT] agy: 登录凭据副本状态=injected (重入未重装未覆盖)` |
| E2 | `TOOL_ACTIONS` 加 `token` 不破坏旧容器 install/check/state/validate | 3 | `grep -rn TOOL_ACTIONS` 命中仅 `common.py:15` (定义), `image-prep.py:407` (构建期写 marker), 镜像内 `runtime.py:288`; 宿主侧没有任何代码按 `TOOL_ACTIONS` 校验容器能力; 旧容器用自己的旧 `runtime.py` |
| E3 | 注入先于模板安装不会触发 "目标存在 OAuth/认证数据" 拒绝 | 3 | `runtime.py:31` `OAUTH_PATHS` 只有 `.pi/agent/auth.json`/`.codex/auth.json`/`.kimi*`, 不含 `.gemini/antigravity-cli/*`; `install_payload`/`check_files` 只按快照文件清单校验 |
| E4 | 容器记录多一个 `agy` 键不破坏 guard/terminate/status/list/upsert | 4 | `guard`/`runtime_container`/`podman_container_state` 全按名字取值, 无键白名单; 142 条快层与 34 条新套件全绿; 基线/工作区失败清单逐条相同 |
| E5 | resume 未被改动, 不注入/不更新凭据, 旧 CONTRACT2 容器仍可恢复 | 3+4 | `git diff HEAD -- swt.py` 无 resume 改动; `CONTRACT` 仍为 2 (`common.py:11`); `test_new_and_old_ready_resume_are_separate` 两棵树同样失败 (非本改动); m08/m09 快层全绿 |
| E6 | 凭据不进 argv/env/镜像层/日志/收据 | 3+4 | 注入走 `podman exec -i` 的 stdin (`swt.py:1874-1876`), 容器侧 `sys.stdin.buffer.read` (`runtime.py:283`); 拒绝原因白名单 (`swt.py:1793-1801`), 非白名单一律 "原始输出已隐藏"; 收据指纹只含 size/mtime-ns (`swt.py:1966-1968`); 作者 HostSource/ContainerToken 用例另证内容不进命令 |
| E7 | 宿主源**末级文件**有 O_NOFOLLOW/fstat 防线 (父目录与检查后替换的竞态未排除) | 3 | `read_host_agy_token` 用 `O_NOFOLLOW`+`fstat`+上限读取 (`swt.py:1830-1851`); 容器侧 `O_EXCL|O_NOFOLLOW` 与临时文件换名 (`runtime.py:216-256`). 本条**只**证明末级路径: `checked_path` 的父链软链检查与随后的 `open`/`mkdir` 之间仍存在 "父目录被换成软链" 的窗口, `os.replace` 目标父目录被替换/挂载替换也未测; 因此不能据此排除全部竞态, 记未验证. |
| E8 | 副本不进镜像层, 随容器销毁 | 3 | 只写容器可写层; `terminate` 用 `podman rm -f -v` (`swt.py:4793`); 宿主源文件从不被写 |
| E9 | 新代码没有改到旧路径语义 (只新增函数 + 3 个调用点) | 3+4 | `git diff HEAD --` 全部是新增/文档行; 4 组快层结果与基线逐条一致 |
| E10 | `--image` 路径下门禁使用的 ref 是不可变本地 ID | 3 | `image_reference` 只接受 `sha256:` pin (`swt.py:2356-2362`), 门禁 `template.py:446-449` 用它 `podman image inspect`, 不会因 tag 重指误判 |
| E11 | 更新命令的目标绑定与收据失配处理与既有模式一致 | 3+4 | `guard` (`template.py:461`)、`--name` 必填、DECIDE 指纹含 repo/identity/podman-id/source 元数据、`expire_receipts` 只过期同 kind (`swt.py:2435-2478`); 作者 UpdateCommandTests 覆盖拒绝项 |

检索零命中记录: `grep -rn "agy" --include=*.py/--include=*.md` 全仓 (排除本 change 目录与本轮报告) 在 `pi/`、`general/`、`workflow/` 其余 skill、`docs/adr/`、`docs/language/` 均零命中 → agy 未进 pi 扩展/信箱/herdr/网络模块, 也未进领域语言与 ADR. `grep -rn "swt-agy-support|agy-support"` 只命中读取方 (见 F3).

## 5. 合并前最便宜的复现 (F1)

```bash
# 在仓库根, 无需 Podman/网络/凭据; 只替换 Podman 进程边界
uv run --no-project --offline python - <<'PY'
import importlib.util, json, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, "workflow/use-sandbox-worktree/scripts")
from agent_config import runtime
spec = importlib.util.spec_from_file_location("swt_p", "workflow/use-sandbox-worktree/scripts/swt.py")
swt = importlib.util.module_from_spec(spec); sys.modules["swt_p"] = swt; spec.loader.exec_module(swt)
root = Path(tempfile.mkdtemp()); (root / "support").write_text("1\n")
home = root / "chome"; home.mkdir()
src = root / "tok"; src.write_bytes(b"fake\n"); src.chmod(0o600)
runtime.AGY_SUPPORT_FILE = root / "support"
runtime.HOME = home
real = runtime.agy_token(b"fake\n", overwrite=True)           # 容器侧真实实现, 首次创建
print("容器侧 report:", real)                                 # {'status': 'injected'}
swt.run_bytes = lambda command, *, input, timeout=120: subprocess.CompletedProcess(
    command, 0, json.dumps(real).encode(), b"")
try:
    print("宿主:", swt.inject_agy_token("x", source=src, overwrite=True))
except swt.TemplateError as exc:
    print("宿主拒绝:", exc)                                    # agy 凭据更新未生效 …
PY
```

原始输出与其余三个证明脚本: `/tmp/agyrev/proof_update_absent.py`, `/tmp/agyrev/proof_partial_reentry.py`, `/tmp/agyrev/proof_born_reentry.py` (临时目录, 会随容器 rm 消失; 本报告已内联关键原始输出).

## 6. 未证实范围 (明写缺口)

- 镜像层: agy 1.5.22 安装/摘要校验/wrapper/`/etc/swt-agy-support`/label 全部未实现 (F3), 因此新 birth 门禁、F5 的进程探测、F8 的构建一致性都无法端到端验证.
- 真实运行: 未创建容器, 未跑真实 `podman exec`, 未验证 token 注入对真实 agy 登录/续期的作用, 未验证多容器并发与 Herdr/信箱接线.
- 未跑 pytest 风格快层与 E2E (依赖未装/授权不含建容器).
- 未做多模型交叉核对 (本轮明确不派子代理), 单路审核, 记录为能力缺口.
- F4 的裁决属用户规则解释 (R3 vs R4), 本报告只列冲突与先例, 不代用户定案.
## 7. 追加 (第二轮, 2026-12-02T17:26Z): 更正 F1, 另立 F14/F15

按宿主回信只做原范围内追查, 未扩大授权面: 仍无镜像构建/容器/真实凭据/网络.

### 7.1 更正 F1: 不是永久死路, 是"容器侧已写入却报失败"的假失败 + 记录漂移

走**公开入口** `swt.py agy-auth-update` 实跑 (夹具比照 `tests/test_swt_agy.py::UpdateCommandTests`, 唯一差别是 `run_bytes` 的回复取自容器侧**真实** `runtime.agy_token` 而不是夹具写死的 `{"status":"updated"}`; 仍只替换 Podman/进程与 `Path.home`). 目标记录 `agy.auth=absent` (出生时宿主无凭据) 且容器内没有副本. 原始输出:

```
第一次 (不带 --confirm): DECIDE d-...-001 agy-auth-update 将覆盖容器 testbox 的 agy 登录凭据副本 (...) 选项: --confirm
rc = 1
第二次 (带 --confirm): 异常 PARTIAL 3 agy 凭据更新未生效 (容器报告副本未变), 不交付
容器内副本是否已存在: True
记录 agy: {'supported': True, 'auth': 'absent'}

=== 第三次起: 重试路径 (容器内副本已由首次失败留下) ===
DECIDE d-...-001 agy-auth-update 将覆盖容器 testbox 的 agy 登录凭据副本 (...) 选项: --confirm
不带 --confirm rc = 1
[SWT] agy: 容器 testbox 登录凭据副本已更新 (status=updated)
带 --confirm rc = 0
记录 agy: {'supported': True, 'auth': 'updated'}
```

准确结论 (取代 §3 F1 的"永久死路"表述):

- 回归点仍在 `swt.py:1886-1887`: 宿主把容器侧首次创建的 `injected` 当成"未生效". 但容器侧此时**已经写入成功**, 所以:
  - 报错文案 "容器报告副本未变" 与事实相反, 且退出码 PARTIAL(3) 暗示可重入 — 这一点恰好蒙对, 重试一次就成功;
  - 记录被留成 `absent` 而副本已在容器内 → 交付/查询会报 "agy 未登录", 与实况分叉 (直到第二轮成功才改成 `updated`);
  - 用户要多走一轮 DECIDE + `--confirm` (README/SKILL/ENV/delivery 都把它描述成一次成功).
- 之前"已 born 容器没有任何 swt 入口能补凭据"的说法**收回**: 宿主源文件存在时, 第二轮即可补上. 仍然成立的窄结论只有一条: 宿主源文件**不存在**时 `agy-auth-update` 会以 "宿主无 agy 凭据文件, 无从更新" (rc 2) 拒绝, 而 `ENV.md:11` 的 "缺失即未登录, 可请宿主用 agy-auth-update 补" 读起来像随时可补, 未说明这个前提.
- 严重度修正: 高 → 中高 (可自愈, 但失败文案错误 + 记录/实况分叉 + 文档承诺一次成功). 修复仍很便宜: 宿主在 `overwrite` 时接受 `{"injected","updated"}` (或容器侧 `overwrite=True` 新建后回 `updated`), 顺带修正文案.

### 7.2 F14 (中, 覆盖缺口) 新套件夹具写死容器侧回复, 正好绕过 F1 这条唯一真实分支

- 位置: `tests/test_swt_agy.py:525` (`fake_run_bytes` 恒回 `{"status":"updated"}`); `UpdateCommandTests` 里 `agy.auth` 初始就写 `absent` (第 490 行), 于是"记录说没有副本但容器没有副本"这个最需要测的组合从未真正跑到容器侧状态词.
- 证据级别 2/4: 上面 §7.1 用同一夹具形态、只把回复换成真实状态词就立刻露出缺陷.
- 后果: F1 在 34 条新回归下全绿. 建议补一条: 容器侧无副本 + `--confirm` → 期望一次成功且记录 `updated` (或明确断言两次收敛), 断言容器内副本与记录一致.

### 7.3 F15 (中, 覆盖缺口) 新出生门禁的**调用点与顺序**没有任何自动化断言

- 位置: `tests/test_agent_templates_safety.py:782` 只 `mock.patch.object(template, "image_agy_required")`, 全套件无一处 `self.agy_gate.assert_*` (grep `agy_gate` 只命中这一行); `tests/test_swt_agy.py::BirthGateTests` 只单测函数本身.
- 证据级别 2/3: 删掉或后移 `swt.py:3945-3946` 时, 现有快层不会变红 (夹具已把它替换成 no-op), 也就是说 R1/R2 的 fail-closed 只靠代码走查与我这轮的仓库外证明, 没有可失败的自动化守卫.
- 建议 (按测试规范重写, 只过公开接缝, 不 mock 内部协作者, 不测调用次数/顺序): 从公开 `birth` 入口跑一条用例 — 用旧镜像 (无 label) 时断言得到前置失败 (`FAIL` rc 2), 并断言**外部可观察的资源写入没有发生** (records 目录/`runtime/*.json`/母体目录无新增, 或把这些路径设为不可写再观察未被动过); Podman 这类真外部边界可替换. 另加一条同入口的 PARTIAL(容器未创建) 旧记录场景 (对应 §3 F2), 让"门禁与旧记录相处"有可失败用例. 需要 mock 掉内部函数才能观察的断言方式不采纳.

### 7.4 第二轮收尾与不变项

- 新增脚本: `/tmp/agyrev/proof_update_entry_absent.py` (公开入口, 全部原始输出见 §7.1).
- HEAD 仍 `37a6bf8ce851439372b18cff88987fc3394e9725`, 无提交/stash, 作者文件未改; 本报告为唯一写入.
- §3 其余发现 (F2/F3/F4/F5/F6/F7/F8/F9/F10/F11/F13) 与 §4 已排除项、§6 未证实范围均未变.
- 按宿主回信: 不再自行 `--force` 投递; 离线时保留报告路径待宿主经 Herdr 取.

### 7.5 追加 (第三轮只读核查, 2026-12-02T17:35Z): 非 born 的 PARTIAL 重入如何对待已有 `agy` 记录

问题: 当 runtime 停在 PARTIAL (非 born, 容器已建) 且 record 已有 `agy.auth=injected|absent` 时, `inject_agy_for_birth` 是否仍读宿主源/重跑容器侧 `token`/改写记录? 只读核查, 未改代码. 直接调用真实 `inject_agy_for_birth`, 只替换 Podman/进程 (`run_bytes`) 与 `Path.home`; 容器侧用真实 `runtime.agy_token` 与固定临时 HOME (模拟同一容器). 原始输出:

```
--- A record=injected, 容器有副本, 宿主源在(600) ---
  outcome: 成功
  记录 agy: {'supported': True, 'auth': 'exists'}
  容器内副本存在: True 大小: 16
--- B record=injected, 容器有副本, 宿主源已删除 ---
  outcome: 成功
  记录 agy: {'supported': True, 'auth': 'absent'}
  容器内副本存在: True 大小: 16
--- C record=injected, 容器有副本, 宿主源变 644 ---
  outcome: PARTIAL 3 宿主 agy 凭据须为当前用户所有的 600 普通文件
  记录 agy: {'supported': True, 'auth': 'injected'}
  容器内副本存在: True 大小: 16
--- D record=absent, 容器无副本, 宿主源在 ---
  outcome: 成功
  记录 agy: {'supported': True, 'auth': 'injected'}
  容器内副本存在: True 大小: 16
```

#### F16 (中) 重入会无条件重写 `agy` 记录, 可与容器实况分叉

- 位置: `swt.py:1912-1914` (`inject_agy_for_birth` 每次重入都 `record["agy"] = {...}` 再 upsert, 不看已有值).
- 证据 §7.5 B: 容器副本仍在 (16 字节未变), 宿主源被删后记录从 `injected` 变成 `absent`, stderr 还说 "容器内 agy 未登录". 交付/查询会照 `absent` 汇报 (见 F6/F7), 与实况相反; 反之 A 会把 `injected` 改写成 `exists` (语义尚可, 但 "出生注入" 的来历信息丢失).
- 触发条件: 非 born 的 PARTIAL 重入 (容器已建) + 宿主源在两次重入之间被删/移动. 概率: 低-中; 代价: 交付信息错, 且这个假 `absent` 会让后续按 §7.1 走两轮才能修正. 建议: 已有 `agy.auth == "injected"` 且容器侧回报 `exists` 时保留原值, 或按容器侧回报做唯一真相源.

#### F17 (中) 重入即使不会注入也重读并重验宿主源, 权限变化能把记账重入打成 PARTIAL

- 证据 §7.5 C: 记录 `injected`、容器已有副本 (本来只会回 `exists`), 只因宿主源变成 644 就得到 `PARTIAL 3 宿主 agy 凭据须为当前用户所有的 600 普通文件`.
- 位置: `swt.py:1858-1871` 的宿主源 lstat 校验在 "是否需要注入" 判断之前, 而是否已有副本只有进容器后才知道.
- 后果: 这是 §3 F4 的放大面 — 一个与容器无关的宿主文件权限, 能把"只为补完出生流程"的重入也打断. 概率: 中 (chmod/备份恢复/换 umask 常见); 代价: 一次 FAIL + 人工 chmod 后重跑.

#### 观察 D (并入 §7.1 的旁证): PARTIAL 重入是现状里唯一"一次确认即可完成补注入"的路径

- record `absent` + 容器无副本 + 宿主源在 → 重入直接注入并把记录改为 `injected` (无需 DECIDE, 走 birth 的既有收据). 而专用命令 `agy-auth-update` 首轮必失败 (§7.1). 两者行为不对称, 文档只写了专用命令, 没写这条; 若 F1 修好, 这条差异自然消失.

### 7.6 本轮边界与不变项

- 仍无镜像构建/真实容器/netns/真实凭据/网络; 新脚本 `/tmp/agyrev/proof_reentry_agy_state.py` (临时目录, 关键输出已内联 §7.5).
- HEAD 仍 `37a6bf8ce851439372b18cff88987fc3394e9725`, 无提交/stash, 作者文件未改; 本报告仍是唯一写入.
- 按宿主回信: 不再自行 `--force`; 离线不强投. Q7 (源异常是否跳过) 与 Q8 (旧 PARTIAL 未建容器是否沿固定快照补完) 均留给用户裁决, 本报告不代答; §3 F2/F4 只升级为可供裁决的证据.
