# Skill Stack 全局激进瘦身与工作流提速执行计划

本计划面向全新的执行会话编写, 自包含全部已确认的设计裁决, 目标规格, 防误伤守卫清单与分批执行步骤. 执行会话无需回看前序聊天记录即可直接按本文件落地.

---

## 0. 执行红线与环境须知 (开工前必读)

1. **仓库隔离铁律 (`AGENTS.md`)**:
   - 一切修改**仅限本仓库目录内**的对应文件.
   - **严禁**修改真实环境已安装的 `~/.agents/skills/` 或 `~/.pi/` 目录, **严禁**擅自运行 `sync-to-pi.py`.
2. **文档写作与格式铁律 (`general/writing-for-llm/SKILL.md` + `agent-prompts/PUBLIC.md`)**:
   - **半角标点**: 中文正文一律使用半角 ASCII 标点 (`,`, `.`, `:`, `;`, `?`, `!`, `(`, `)`, `"`), 严禁出现任何全角中文标点 (如 `U+FF0C`, `U+3002`, `U+3001`, `U+300C`/`U+300D` 及破折号 `U+2014`).
   - **第一视角**: 读文档的 agent 是 `你`, 指挥与验收的人类是 `我` (禁止把用户写成第三人称"用户", 固定机制术语"用户调用"除外).
   - **调用语法 (`SKILL-MECHANICS.md`)**: 执行调用另一个 skill 时, 统一写成 `` 调用 `<skill-name>` skill ``; Markdown 链接只用于引用同 skill 内部附属材料或明确的文件路径, 禁止跨"用户调用 skill"绑定脆弱的内部标题锚点.
   - **Python 运行约定**: 所有文档示例与脚本调用一律写 `uv run python ...`, 禁止裸写 `python`, `python3` 或 `pip`.
   - **只留真金**: 彻底删除 LLM 默认就会做的空操作废话, 基础语法/命令教科书示例, 对脚本内部逻辑与错误码的自然语言背诵, 以及面向已废止旧流程的"不再要求.../不恢复..."反向激活句.
3. **本仓库测试运行陷阱 (防假红与误操作)**:
   - 仓库根 `tests/conftest.py` 在收集期强检 `podman`; 若执行环境无 `podman` (如沙箱容器内), 跑根 `tests/` 下的单文件测试必须加 `--noconftest`, 例如: `uv run pytest --noconftest tests/test_skills_codex_metadata.py`.
   - 默认 `pytest.ini` 仅收集 `workflow/navigate/tests`, `general/present/tests`, `workflow/codebase-map/tests`, `tests` 四棵树; `workflow/to-spec/tests`, `general/writing-for-llm/tests`, `general/access-web/scrape/tests` 及 `tests/pi/*.test.mjs` 必须按第 5 节命令显式单独运行.
   - 当前分支基线已知有 1 处现存失败: `general/present/tests/test_skill_contract.py:77` (前序提交 `652bd75` 已从 `present/SKILL.md` 删掉 `window.__PRESENTATION_STATE__` 否定句但未同步更新测试), 在批次 5 中一并修复清零.

---

## 1. 已确认的 10 项核心架构裁决 (不得擅改)

以下裁决均已由"我"明确拍板确认, 执行时严格兑现:

- **裁决 1 - 废止独立的 `VERIFICATION-PLAN.md` 与 `verification-plan` 里程碑**:
  - 彻底取消在 `spec` 之后单开一场 `verification-plan` 里程碑的做法.
  - "每类需求用什么方式验, 要什么隔离环境与真实依赖, 留什么证据" (通常 2~5 个归组问题) 并入 `to-spec` 的同一场盘问收尾时敲定, 直接写入 `TECHNICAL.md` 新增必备节 `## 验证方案` (只写归组验证方式与环境前提, **严禁把 `PRODUCT.md` 的验收条目重抄成第二张覆盖大表**).
  - `workflow/verify-change` 彻底删除"设计验证方案"和"方案修订"分支, 回归纯粹的**成品实施后非作者独立实跑取证**.
  - `workflow/navigate` 的 `scripts/roadmap.py`, `web/index.html`, `TEMPLATES.md`, `SKILL.md` 及测试中彻底移除 `"verification-plan"` 里程碑类型枚举.
- **裁决 2 - `PRODUCT.md` 去 Gherkin 化, 改用纯中文结构化列表 + 纯标准库机检**:
  - 废止 Gherkin 代码块, 删除 `workflow/to-spec/GHERKIN.md` 与 `workflow/to-spec/ac-draft.py`, 彻底移除第三方依赖 `gherkin-official`.
  - `PRODUCT.md` 的 `## 验收标准` 改用一行一条的纯中文结构化条目 (格式规范见第 2.1 节), 重写 `workflow/to-spec/check-ac.py` 为百行内纯 Python 标准库校验脚本, 保留连续编号, 分类合法性, 引用存在性, 禁引 `(审计)` 规则及目标/非审计规则 100% 反向覆盖校验.
- **裁决 3 - `to-spec` 去草稿拼装仪式 + 审查子代理二合一**:
  - 废止产品暂存稿/独立验收草稿/技术草稿三文件拆分, `ac-draft.py promote`, `<!-- confirmed-flow: v1 -->` 标记, `cp --` + `cmp --` 字节比对, 二次重复机检, 以及默认生成 HTML 预览的步骤.
  - 合并原"写前反方子代理 + 写后对账子代理"为 **写后 1 次独立审查子会话**: 盘问闭环并写入 `DECISIONS.md` 后, 主会话直接落笔正式 `PRODUCT.md` 与 `TECHNICAL.md`, 跑通 `check-ac.py` 与 `check-tech.py` 各 1 次, 然后派 1 名未参与盘问和写稿的独立子会话一次性完成 **(a) 忠实对账与反向查漏** + **(b) 致命前提与旧行为破坏挑刺**, 分流收敛后即交付. (独立的 `deliberate` skill 仍保留供纯方向性决策单独使用.)
- **裁决 4 - 工作流按规模双轨分流 (增设单切片直通车) + `to-execution` 免子代理极简化**:
  - **单切片直通车 (Fast Track)**: 当变更可在单会话内干净完成且无跨模块并发需求时, 跳过 `to-execution` 拆文件与 `drive-execution` 多工作树编排, 直接走: `1 个实现会话按权威输入与 verification-contract 端到端闭环留证 -> 1 个非作者独立会话合并执行 code-review + verify-change 实跑取证 -> 我最终验收`.
  - **多切片编排档 (Full Track)**: 跨模块大变更或长时 AFK 任务才走 `to-execution -> drive-execution -> verify-change -> 验收`. 其中 `to-execution` 取消"派起草子代理写临时目录再搬运", 由当前会话直接写出 6 节精简版 `EXECUTION.md` 与 5 节极简 `issues/ISSUE-NN-<slug>.md`, 并运行新增纯标准库脚本 `check-exec.py` 校验全覆盖与阻塞边无环.
- **裁决 5 - `drive-execution` 与 `code-review` 减负 + 取消终点强制"测试代码人工选样抽查"**:
  - `drive-execution`: 恢复总指挥直接运行 `git worktree add/remove/prune` 与 `git branch -d` 等单行确定性机械命令, 砍掉无事故依据的"专职管理工作树的执行者"; **保留**每切片执行者, 合并+全套测试执行者 (隔离长测试日志防 `compaction` 清空总指挥记忆) 与独立审核者.
  - `code-review`: 将 `Standards` 与 `Spec` 合并为 **1 名独立代码审核者** (同场核对仓库规范, Fowler 坏味道启发式判断, spec 覆盖及测试代码四条硬红线); 仅在触碰共享接口, 数据格式或跨模块路径时按门槛另派第 2 名独立审核者做 `旧行为影响`.
  - **取消** `verification-contract/reference/tests.md` 末尾每次交付必做的 5 步"测试代码人工选样抽查验收"流程及各工作流中的挂钩条款; 测试代码质量红线 (持久层禁替身, 断言预期独立禁同义反复, 沿用项目测试栈, 手动验证隔离) 交由 `code-review` 独立审核者作为硬阻断项必查 ("我"随时可按需抽看, 不再设强制流程门禁).
- **裁决 6 - `fix-bugs` 分档松绑与疑难手法下沉**:
  - 保留模型自动调用身份, 砍掉 `description` 冗余枚举; 主 `SKILL.md` 压至 ~45 行, 锁死五步结果链 (`复现变红 -> 定根因 -> 定方案(守六条人工审批红线) -> 修复复验 -> 影响面核查`), **废除"写出变红命令前禁止读代码"**与**"微小 bug 也禁止主会话动手/必开多子代理"**的死规矩: 根因明确的局部小 bug 允许先读代码快速构造精准变红检查并在单会话闭环修复 (辅以轻量独立复核或并入直通车评审); 仅偶发/疑难 bug 按需读取下沉的 `reference/hard-bugs.md` 并拆多角色子代理.
- **裁决 7 - 全部 38 个 skill 目录名与调用方式保持稳定, 修正职责倒挂**:
  - 38 个 skill 一个不删, 原有 6 个模型自动调用 (`access-web`, `grilling`, `mailbox`, `use-herdr`, `fix-bugs`, `software-engineering-consensus`) 与 32 个用户调用 (`disable-model-invocation: true` + `agents/openai.yaml`) 的划分保持不变.
  - 将倒挂在只读 `domain-awareness` 目录下的写入格式参考 `ADR-FORMAT.md` 与 `UBIQUITOUS_LANGUAGE_FORMAT.md` 迁回负责写入的 `workflow/domain-modeling/` 并精简; `REPO-LAYOUT.md` 核心判定内联进 `domain-awareness/SKILL.md` 后删除原文件.
- **裁决 8 - `grilling` 精细修整与 `software-engineering-consensus` 深度去水**:
  - `grilling` (33L -> ~28L): 核心机制不动, 仅去 `description` 空操作词, 修第 6 行破折号与第 18 行语病, 合并末尾重复勾选框为单句完成标准, 并补入 2 行`跨会话续问`规则作为全仓唯一权威位置.
  - `software-engineering-consensus` (60L -> ~26L): `description` 去掉 9 项冗余枚举; 正文删掉通用名词教科书解释与 4 次重复的"X 不叫下一次迭代", 保留核心交付/验证/验收红线, 并标明 `权威输入/交付单元/产物根目录` 仅在多阶段产物工作流中适用.
- **裁决 9 - HTML 页面展示出口全仓统一对齐 `present`**:
  - `workflow/demo` (`LOGIC.md`, `UI.md`) 与 `general/teach` (`SKILL.md`) 展示 HTML 页面时一律调用 `present` skill 经同 uid 单例常驻 web 服务交付已确认局域网 URL; 彻底删除本地双击 `file://`, 按 SSH 变量切换分支, 以及 `python -m webbrowser` 本地开页; 同步修复 `teach` 内部"自包含单文件 vs 必须外链 `./assets/`"的自相矛盾 (统一为工作区共享 `./assets/`, 挂载整个课程工作区目录展示).
- **裁决 10 - 文档字面测试大幅精简 + 旧路线图封存与 `ADR-0028` 收口**:
  - 同步大幅精简 `general/present/tests/test_skill_contract.py` 与 `workflow/codebase-map/tests/test_skill_docs.py` 中逐句锁死散文措辞的断言 (只锁 frontmatter, 核心命令入口与硬安全/防退化契约), 修复 `test_skill_contract.py:77` 现存红灯.
  - 静态编辑 `docs/changes/to-spec-grilling-and-chinese-ids/roadmap/ROADMAP.json`, 将未执行的 `milestone-08/09/13` 标记为已由本次全局精简方案覆盖封存 (其余 `docs/changes/` 历史快照文件一字不动).
  - 新建 `docs/adr/0028-lean-workflow-and-skill-stack-slimming.md` 记录本次架构精简及对 ADR 0020/0022/0023/0025 局部条款的更新替代关系, 同步更新 `docs/language/UBIQUITOUS_LANGUAGE.md` 与根 `README.md`.

---

## 2. 新工作流产物模板与纯标准库机检精确规格

### 2.1 `PRODUCT.md` 新模板与 `workflow/to-spec/check-ac.py` 规格

`PRODUCT.md` 二级标题固定顺序 (全部必备):
1. `## 背景`: 一段白话交代问题, 提出方与受益者.
2. `## 目标`: `- 目标1: <可观察结果>` (从 1 连续递增, 无前导零).
3. `## 非目标`: 无则写 `无`; 有则 `- 非目标1: <排除事项与理由>` (从 1 连续递增).
4. `## 业务规则`: 无则写 `无`; 有则 `- 规则1: <规则内容>` (从 1 连续递增; 写不成刺激-响应的静态/结构约束在行末标 `(审计)`).
5. `## 验收标准`: 纯中文结构化列表, 每行一条 (允许长条自然不换行, 不跨多行缩进), 严格语法:
   ```markdown
   - 验收1 [目标1, 规则1 | 正常]: 假定订单已支付, 当客服提交补券且面额不超实付金额, 则补发成功并写入操作记录.
   - 验收2 [规则1 | 失败]: 当客服提交的补券面额超过原订单实付金额, 则拒绝补发并提示超出实付上限.
   - 验收3 [规则2 | 边界]: 假定同一订单已补发 3 次, 当客服再次提交补券, 则拒绝补发并提示已达次数上限.
   ```
   字段规则:
   - 编号 `验收1..N` 从 1 连续递增, 无前导零, 无重复.
   - 方括号内以 `|` 分隔两段: 左段为逗号分隔的引用列表 (`目标K` 或 `规则K`, 至少 1 项), 右段为场景类别封闭集 `正常` / `失败` / `边界`.
   - 冒号后正文必须同时包含子串 `当 ` 与 `则 ` (确保写清触发刺激与可观察结果; `假定 ` 前提可选).
6. `## 决策引用`: `- <账本路径>: 决策1, 决策2` 或 `无`.

重写 `workflow/to-spec/check-ac.py` (纯 Python 标准库, `requires-python = ">=3.10"`, 零第三方依赖, 用法 `uv run python <skill 目录>/check-ac.py <PRODUCT.md 路径>`):
- 退出码: `0` 通过, `1` 规则违规 (逐条向 stderr 输出带行号的清晰中文原因), `2` 参数或文件读取错误.
- 机械校验 6 项:
  1. 剥离围栏代码块后, 二级标题集合与顺序严格等于 `["背景", "目标", "非目标", "业务规则", "验收标准", "决策引用"]`, 无重复节.
  2. `## 目标` 至少 1 条 `- 目标N:`; `目标N`, `非目标N`, `规则N`, `验收N` 在各自节内均从 1 连续递增且无前导零 (`目标01` 判违规).
  3. `## 验收标准` 至少 1 条 `- 验收N [...]`, 且节内无其他杂散非空正文行; 每条匹配 `^- 验收([1-9]\d*) \[([^|\]]+)\|\s*(正常|失败|边界)\s*\]:\s*(.+)$`, 且冒号后正文含 `当 ` 与 `则 ` (且 `当 ` 出现在 `则 ` 之前).
  4. 方括号左段每个 token 匹配 `^(目标|规则)([1-9]\d*)$`, 所指条目在 `## 目标` 或 `## 业务规则` 中真实存在.
  5. **审计隔离**: 任何标有 `(审计)` 的 `规则K` 不得被 `验收N` 引用 (静态审计项由执行矩阵与独立验证直接核对, 不伪装成刺激-响应场景).
  6. **全量反向覆盖**: `## 目标` 中的每一个 `目标K`, 以及 `## 业务规则` 中每一个**未标 `(审计)`** 的 `规则K`, 都必须至少被 1 条 `验收N` 引用; 漏引立即报出具体未覆盖编号!

### 2.2 `TECHNICAL.md` 新模板与 `workflow/to-spec/check-tech.py` 规格

更新 `check-tech.py` 的 `SECTIONS` 定义为 8 节 (5 必备 + 3 条件保留):
```python
SECTIONS: tuple[tuple[str, bool], ...] = (
    ("模块划分", True),
    ("模块接口", True),
    ("接缝与依赖", True),
    ("安全策略", False),
    ("非功能要求", False),
    ("关键流程", False),
    ("验证方案", True),
    ("决策引用", True),
)
```
`TEMPLATES.md` 中 `## 验证方案` 模板说明:
- 按验证方式归组 (通常 2~5 组), 每组指明覆盖哪些 `验收N` / `(审计)` `规则N` / 非功能要求, 写清: (1) 外部触发入口; (2) 隔离环境与真实依赖要求 (持久层必用真实实现与隔离存储, 仅系统边界真正外部服务允许替身并注明未覆盖边界); (3) 观察结果与留存证据形式. 环境暂未就绪但方法已确认时, 写明前置条件 (执行时缺条件记`未验证`, 不降级标准). **禁止逐条重抄 `PRODUCT.md` 的验收标准描述.**

### 2.3 `EXECUTION.md`, 5 节极简 `ISSUE` 与 `workflow/to-execution/check-exec.py` 规格

`workflow/to-execution/TEMPLATES.md` 压缩为两份紧凑模板:
1. **`EXECUTION.md` (5 个固定二级标题)**:
   - `## 权威输入`: `PRODUCT.md`, `TECHNICAL.md`, `DECISIONS.md` (或 `无`) 路径.
   - `## 评审起点`: 首次派工前由 `drive-execution` 填入完整 commit SHA 与依据 (此前写 `待填`).
   - `## 全局边界与完成定义`: 允许修改范围, 禁止修改范围/非目标, 每轮合并受影响检查与全量集成测试命令, 全局停止条件.
   - `## 任务图与覆盖矩阵` (合一! 不再分两节重复抄):
     - 每行一个切片: `- ISSUE-01: issues/ISSUE-01-<slug>.md | 阻塞于: 无 | 承接: 验收1, 验收2, 规则3(审计)`
   - `## 执行记录`: 按轮追加合并, 验证与评审门槛记录.
2. **`issues/ISSUE-NN-<slug>.md` (5 个固定二级标题 + 1 个可选条件标题, 实施与纯验证通用)**:
   - `## 状态与依赖`: `- [ ] 已完成` 与 `- 阻塞于: 无` (或 `ISSUE-XX (<所需前置结果>)`).
   - `## 交付目标与依据`: 一两句话写清交付结果, 并列出承接的 `验收N` / `规则N`, `TECHNICAL.md` 对应节与相关 `决策N`.
   - `## 代码定位与边界增量`: 关键入口文件/模块线索; 范围与停止条件同 `EXECUTION.md` 时写 `同全局`, 有特有增量才写.
   - `## 验证契约与入口`: 变更类型 (`行为变更` / `结构变更` / `缺陷修复` / `性能改进` / `非行为改动`, 纯验证任务写 `纯验证`), 可复跑的外部入口操作, 输入, 通过标准与所需证据.
   - `## 交付证据`: 执行后如实填写实际运行命令, 脱敏结果, 原始材料位置与未验证缺口.
   - `## Integration 特例` (仅宽重构共享分支序列保留, 否则整节省略).

新增 `workflow/to-execution/check-exec.py` (纯标准库, <100 行, 用法 `uv run python <skill 目录>/check-exec.py <EXECUTION.md 路径> <PRODUCT.md 路径>`):
- 校验: (1) `EXECUTION.md` 5 个必备二级标题齐全; (2) `## 任务图与覆盖矩阵` 列出的每个 `issues/ISSUE-NN-*.md` 文件存在且含 5 个必备二级标题; (3) `PRODUCT.md` 中全部 `验收N` 和标 `(审计)` 的 `规则N` 均在 `任务图与覆盖矩阵` 中被至少一个 ISSUE 承接; (4) `阻塞于` 构成的依赖图无引用缺失且无环 (DAG).

---

## 3. 防误伤硬约束清单 (修改前逐条核对)

下列测试和运行时代码对特定文件结构或字符串有硬编码依赖, 执行各批次时**严禁误伤**:

1. **Codex 元数据守卫 (`tests/test_skills_codex_metadata.py`)**:
   - 32 个带 `disable-model-invocation: true` 的用户调用 skill 目录必须保留 `agents/openai.yaml` (内容逐字节为 `policy:\n  allow_implicit_invocation: false\n`).
   - 6 个模型调用 skill (`access-web`, `grilling`, `mailbox`, `use-herdr`, `fix-bugs`, `software-engineering-consensus`) 不得设 `disable-model-invocation`, 不建 `agents/openai.yaml`, 且其 `description` **绝对不能含半角冒号 `:`** (`check_skill.py:82`).
2. **Skill frontmatter 守卫 (`general/writing-for-llm/check_skill.py`)**:
   - 所有 38 个 `SKILL.md` 的 `name` 必须等于父目录名; 无引号普通标量 `description` 不得含 `": "` 或以 `":"` 结尾.
3. **`navigate` 跨目录环境变量测试守卫 (`tests/test_env_docs.py:152-162`)**:
   - `workflow/navigate/SKILL.md` 正文**禁止包含** `"容器内展示配方"`, **必须保留子串** `"reference/MAPPING.md"` 与 `"web_server.py start"` (在第 98 行展示服务专属端口纪律中保留该短语!).
   - `workflow/navigate/reference/MAPPING.md` **必须保留子串** `"# 制图 Roadmap"`, `"4. **绘制地图."`, `"display_serve.sh ensure"`.
4. **`mailbox` 与拉窗测试守卫 (`tests/test_mailbox_pullwindow.py:275-331` & `tests/test_mailbox_receipts.py:366-375`)**:
   - `general/mailbox/reference/pull-window.md` 必保: `"--user-data-dir"`, `"-R"`, `"省去该段"`, `"--disable-gpu --disable-gpu-compositing"`, `"0.8.4"`, `"0.11.0"`, `"minimal"`.
   - `general/mailbox/reference/mailbox.md` 必保: `"每个投信方向"`, `"反向转发"`, `"标记文件"`, `"ClientAliveInterval"`, `"防火墙许可"`, `"[pull-window.md](pull-window.md)"`, 以 `"ssh -N -R "` 开头且含 `"<对端隧道端口>:127.0.0.1:<本端实际信箱端口>"` 的行, 以及回执口径 `"收到 = 确定发生, 缺席 = 未知"`, `"失败回执发不出"`.
   - `workflow/use-sandbox-worktree/reference/pull-window.md` 必保: `` "调用 `mailbox` skill" ``, `` "`reference/pull-window.md`" ``, `"三态"`, `"容器侧编排"`, `"代换"`, `"残尸"`; **禁含** `"--user-data-dir"`, `"nohup waypipe ssh"`.
5. **容器镜像与提示词拼装守卫 (`sync-to-pi.py`, `test_swt_stage_env.py`, `test_swt_m07.py`, `test_swt_m08_headed.py`)**:
   - 宿主 `agent-prompts/{PUBLIC,PI}.md` 与容器 `workflow/use-sandbox-worktree/agent-prompts/{PUBLIC,ENV,PI,CODEX,KIMI}.md` (含两个空文件) 必须全部保留.
   - 含 `pi-extension/` 的两个 skill (`general/mailbox`, `workflow/use-sandbox-worktree`) 必须保留 `pi-extension/index.ts`.
   - `workflow/use-sandbox-worktree/image/requirements-browser.md` 被 `image-prep.py` 当作构建清单解析 (`waypipe`, `libpulse0`, `chromium` 顺序与 `waypipe --version` 探针), **不改动该文件**.
   - `workflow/use-sandbox-worktree/scripts/env_docs.py` 与 `headed-browser/swt-headed-browser.sh` 不在文档瘦身范围内, **不改动**.
6. **根 `README.md` 中的 `codebase-map` 表格行 (`workflow/codebase-map/tests/test_skill_docs.py:254-259`)**:
   - 指向 `workflow/codebase-map/SKILL.md` 的表格行保留 `"[`codebase-map`]"`, `"代码库结构与依赖可视化"`, `"常驻服务"`, `"手动"` 四个短语.

---

## 4. 分批执行切片 (按 P1 -> P7 顺序推进, 每批可独立验证)

目标总规模: 将全仓 112 个技能 `.md` 文件从 **5,839 行压缩至 ~2,800 行以内 (削减约 50%)**, 同时消灭全部已知跨文件矛盾与测试红灯.

### 批次 P1: 孤儿沉积清理与常驻顶层双核修整 (`grilling`, `software-engineering-consensus`)
- **删除孤儿文件**:
  - `git rm` 或删除 `workflow/blast-radius/reference/PROVENANCE.md` (102L) 与 `workflow/benchmark-checklist/reference/PROVENANCE.md` (106L); 同目录 `LICENSE` 文件完整保留.
- **精修 `general/grilling/SKILL.md` (33L -> ~28L)**:
  - `description` 改为: `需求或方案存在未决分支, 需与我逐轮敲定决策时调用.` (注意: 模型调用 skill, 禁含冒号!).
  - 第 6 行全角破折号 (`U+2014`) 改为半角 `:`; 第 18 行语病 `已经有了答案也, 必须交给我确认` 改为 `已有明显答案, 也必须交给我确认`.
  - 第 28~33 行重复的 4 个 `- [ ]` 合并为单句完成标准: `完成标准: 决策树前沿为空且无未言明假设, 影响决定的隐性知识已显化, 盲区扫描发现均已逐项决定; 询问并获我确认"结束盘问"前禁止执行后续动作.`
  - 补充 2 行 `## 跨会话续问`: `盘问中途需换会话时, 调用 \`handoff\` skill 记录当前前沿问题, 已否决分支及理由, 覆盖与盲区进度及我明确提出的节奏要求; 已入账内容只写引用.`
- **大瘦身 `workflow/software-engineering-consensus/SKILL.md` (60L -> ~26L)**:
  - `description` 改为: `进入软件工程任务, 需明确验证验收边界, 交付形态或产物约定时调用.` (禁含冒号!).
  - 正文压为三个紧凑小节:
    1. `## 验证与验收`: 验证是在明确版本, 隔离环境, 真实入口下实跑并留可复查证据 (结论仅限 `通过`/`失败`/`未验证`); 验收是我依据标准与证据决定是否接受交付, 你的报告不等于验收. 动手改成品前先调用 `verification-contract` skill 明确验证方式与证据.
    2. `## 交付形态与迭代`: MVP 每版须从真实入口满足当前全部已确认要求才算交付, 测试全绿不等于可交付, 同标准修错或补齐不叫下一迭代; PoC 用真实实验回答技术可行性, 环境/权限受阻记`未证实`并保持未完成, 不报不可行, 换方案是新 PoC; demo 仅供看清样子或行为辅助决策, 可用假数据并标明模拟部分, 演示成功不构成交付承诺或可行性证明. 垂直切片 (tracer bullet) 指端到端走通, 可从真实入口独立验证并演示的交付切片, 不限穿过哪些代码层.
    3. `## 多阶段工作流约定` (注明: 仅在使用规格/路线图产物链的任务中适用): 保留 `权威输入` (`PRODUCT.md`/`TECHNICAL.md` 优先于 `DECISIONS.md`, 冲突停下问我, 口头未落盘不算), `交付单元` (共用同一组要求与证据的工作, 保留该标题供 `UBIQUITOUS_LANGUAGE.md:137` 锚点解析!), `产物根目录` (默认 `docs/changes/<feature-slug>/`, 同一交付单元跨里程碑共用根目录).
- **批次验证**: 跑 `check_skill.py` 与 `test_skills_codex_metadata.py`.

### 批次 P2: 规格与独立验证链路重构 (`to-spec`, `verify-change`, `deliberate`, `decision-ledger`)
- **`workflow/to-spec/` (总行数从 300L + 753L 脚本 -> ~95L 文档 + ~200L 纯标准库脚本)**:
  - 删除 `GHERKIN.md`, `ac-draft.py`, `tests/test_ac_draft.py`, `tests/test_ac_reading.py`.
  - 按第 2.1 / 2.2 节规格重写纯标准库 `check-ac.py` 与更新 `check-tech.py`, 新建纯标准库单测 `workflow/to-spec/tests/test_check_spec.py` (覆盖正常通过, 缺节/乱序, 编号断号/前导零, 缺`当`/`则`, 引用不存在条目, 误引`(审计)`规则, 漏覆盖目标或非审计规则).
  - 重写 `TEMPLATES.md` (~55L): 按第 2.1/2.2 节给出干净的 `PRODUCT.md` 与 `TECHNICAL.md` (含 `## 验证方案`) 模板, 删除与 `SKILL.md` 重复的流程说教.
  - 重写 `SKILL.md` (100L -> ~48L), 统一补齐所有 `` 调用 `<name>` skill `` 的 `skill` 后缀, 流程精简为 3 步:
    1. **调查与同场盘问**: 调用 `domain-awareness` skill 与 `codebase-design` skill, 先查清代码事实与关键前提. 按两份模板全部适用节展开范围树 (含产品行为正常/失败/边界覆盖 + 固定技术接口/接缝 + 按验证方式归组的 2~5 个验证方案问题), 调用 `grilling` skill 自然流动盘问. 事实随所涉决策一并交我拍板确认; 刺激与结果能从已确认目标/规则直接推出的验收情况免问直写, 拿不准必问. 换会话按 `grilling` 的跨会话续问交接. 闭环前展示两份模板各节已问/未碰状态与跳过理由, 获我明确回复结束盘问后调用 `decision-ledger` skill 入账 (需要维护领域词汇/ADR 时调用 `domain-modeling` skill).
    2. **主会话直写正式稿与机检**: 主会话直接在产物根目录写入 `PRODUCT.md` 与 `TECHNICAL.md` (必须遵守的外部契约与固定选择写实, 内部实现做法标 `可调整` 留给实施者; 静态断言标 `(审计)` 放业务规则节). 运行 `uv run python <skill 目录>/check-ac.py <PRODUCT.md>` 与 `uv run python <skill 目录>/check-tech.py <TECHNICAL.md>`, 均退出 0 后进入下一步.
    3. **单次独立审查与交付**: 启动 1 名未参与盘问和写稿的独立子会话 (只读不改, 原始材料按 `SAFETY.md` 脱敏), 对照 `DECISIONS.md` 与我的答复一次性执行: (a) **忠实对账** (严禁拿规格自身文字自证, 核查全部目标/非目标/规则/验收条目/固定接口/验证方案均有据且无擅自加戏); (b) **反向查漏** (从账本与答复重推应覆盖情况抓漏项); (c) **承重前提与旧行为挑刺** (调用 `opposing-viewpoint` skill 的主战场思维, 只报会推翻方案, 破坏旧行为或让下游无法验证执行的硬伤, 不挑等价内部写法). 主会话复核分流: 误报记理由驳回; 转述错漏直接修正式稿并重跑机检与受影响范围复查; 缺决策只补问受影响分支并入账修文. 无阻塞后汇报两份规格路径与检查结论 (不复述全文, 不扩大为编码授权).
- **`workflow/verify-change/` (142L -> ~65L 含附属)**:
  - `description` 改为: `成品实施后, 依据已确认的权威输入组织非作者独立实跑验证并整理证据.`
  - 重写 `SKILL.md` (79L -> ~38L): 彻底删除"设计验证方案"和"方案修订". 你的角色是验证组织者与材料复核者 (不亲自跑成品命令, 不修产品, 不改判据, 不代我验收):
    1. **核对权威输入与目标提交**: 确认目标提交存在且工作区干净一致; 读取已确认权威输入 (默认 `PRODUCT.md` + `TECHNICAL.md` 的 `## 验证方案`, 也支持其他含明确判据与验证方式的已确认文档) 并调用 `verification-contract` skill 核对方法与证据要求合规; 缺判据或验证方式不明时停下报缺口.
    2. **准备隔离证据目录与分组**: 在不污染构建/测试发现的位置建立带提交标识的本轮证据目录; 核对 `SAFETY.md` 写入授权与环境前置条件 (条件未就绪项记`未验证`, 不降标准); 按资源隔离性合理分组并行.
    3. **派发非作者独立验证者**: 派未参与本次实现与修复的独立子会话 (复验按 `REVERIFY.md`; 会话工具默认按 `use-herdr` skill 的 `launch.md`, 模型按 `llm-select` skill), 只给目标提交, 权威输入路径, 证据目录及 `reference/SCENARIO-CHECK.md`, `reference/EVIDENCE.md` (不给实现对话与作者自证材料; 涉性能点名调用 `benchmark-checklist` skill, 涉深层安全事实点名调用 `blast-radius` skill).
    4. **复核原件与出具报告**: 对照两份参考文件核实每项必验条目与审计项均有绑定本轮提交的原件证据, 区分`通过` / `失败` (实现缺陷) / `未验证` (环境, 权限或标准缺口), 写出独立验证报告并声明除证据输出外产品与权威输入未变.
  - 精简 `REVERIFY.md` (9L -> ~7L), `reference/SCENARIO-CHECK.md` (30L -> ~16L), `reference/EVIDENCE.md` (24L -> ~16L): 删除重复 13 次的"不改判据"与旧 `VERIFICATION-PLAN.md` 版本号字样, 保留逐项比对纪律与四类材料分级 (`当前观察`/`引用的旧观察`/`推断`/`未运行`).
- **`workflow/deliberate/SKILL.md` (18L -> ~16L)** & **`workflow/decision-ledger/SKILL.md` (66L -> ~52L)**:
  - `deliberate`: 补齐第 13 行两处漏掉的 `skill` 后缀 (`调用 \`domain-modeling\` skill`, `调用 \`decision-ledger\` skill`); 删掉对 `../to-spec/SKILL.md#规格约束与停止条件` 的跨文件锚点耦合, 直接用一句话写明"只穷尽本轮外部行为, 边界与必须固定的决策, 不沿可调整的内部做法无限外推".
  - `decision-ledger`: 压紧重复自检句, 保持 `决策1`/`事实1` 模板与替代追溯规则不变.
- **批次验证**: 跑 `uv run python -m unittest discover -s workflow/to-spec/tests -v` 与 `check_skill.py`.

### 批次 P3: 执行拆分, 编排, 评审, 验证契约与领航重构 (`to-execution`, `drive-execution`, `code-review`, `verification-contract`, `navigate`)
- **`workflow/to-execution/` (204L -> ~100L + `check-exec.py`)**:
  - 按第 2.3 节规格重写 `TEMPLATES.md` (~48L), 新建 `check-exec.py` 与 `workflow/to-execution/tests/test_check_exec.py`.
  - 重写 `SKILL.md` (80L -> ~42L):
    - 开篇写明分流门槛: **单会话可干净完成的单切片变更无需调用本 skill, 直接走单切片直通车**; 多切片或长时 AFK 变更才调用本 skill.
    - 移除所有对 `VERIFICATION-PLAN.md` 的检查, 改为读取 `PRODUCT.md` 与 `TECHNICAL.md` (含 `## 验证方案`).
    - 取消"派起草子代理写临时草稿再搬运": 当前会话调用 `domain-awareness` skill 与 `verification-contract` skill 后, 按 tracer bullet 垂直切片原则 (宽重构读 `refactor-expand-contract.md`) 直接在产物根目录生成 `EXECUTION.md` 与 `issues/ISSUE-NN-<slug>.md`, 运行 `uv run python <skill 目录>/check-exec.py <EXECUTION.md> <PRODUCT.md>` 通过并自检达标后直接交付路径与结论.
    - 清理旧英文编号残留 (`AC/BR/G/NG` -> 统一用 `验收N/规则N/目标N/非目标N` 与 `决策N`).
- **`workflow/drive-execution/` (128L -> ~90L)**:
  - `SKILL.md` (~36L): 移除 `VERIFICATION-PLAN.md` 检查; 适配新版 `EXECUTION.md` 与 `code-review` 合并审核者流程.
  - `reference/orchestration.md` (~54L):
    - **砍掉专职 worktree 执行者**: 评审起点记录提交, `git worktree add`, `git worktree remove`, `git branch -d`, `git worktree prune` 等单行确定性机械命令由**总指挥亲自直接运行**; 实现工作交给各切片*执行者*, `git merge --no-ff` 解冲突及运行完整测试套件交给每轮*合并执行者* (防长日志撑爆总指挥上下文), 代码审查交给独立*审核者*.
    - 补一句与 `use-worktree` 的分工边界: `<仓库名>.worktrees/ISSUE-<NN>` 是本编排内部生命周期自管理的临时并发工作树, 合并收尾即自动清除, 不走 `use-worktree` 的人工分支命名与逐次确认流程.
    - 子代理 timeout 口径对齐: 后台长任务不设短超时截断; 若底层 CLI (如 `herdr wait`) 要求超时参数, 传上限值或用 `mailbox` 推送唤醒替代轮询超时.
- **`workflow/code-review/` (149L -> ~90L)**:
  - 目录 `workflow/code-review/references/` **改名为** `workflow/code-review/reference/` (与全仓统一).
  - 重写 `SKILL.md` (~60L) 与 `reference/reviewer-briefs.md` (~15L), 保留 `reference/fowler-baseline.md` (18L):
    - 将原 `Standards` 与 `Spec` 合并为 **1 名独立代码审核者 (`Code & Spec Reviewer`)**: 在独立上下文读取 `git diff <基准点>...HEAD`, 规范文档, `fowler-baseline.md`, 权威规格 (`PRODUCT.md`/`TECHNICAL.md`/`EXECUTION.md`/issues) 及 `verification-contract` (含 `reference/tests.md`), 一次性输出分节报告 (`## Spec 与验证证据`, `## 代码规范与设计坏味道`, `## 测试代码红线核查`: 硬阻断持久层 mock/Fake, 同义反复断言, 违背项目既有测试栈, 手动验证代码混入默认测试集).
    - 按原有门槛判断是否另启第 2 名独立审核者跑 `## 旧行为影响` (`IMPACT-REVIEW.md`).
    - 删掉文末与前文重复的 `## 为何分开评审` 小节.
- **`workflow/verification-contract/` (212L -> ~105L)**:
  - `SKILL.md` (~46L): 第 17 行 `**共用底线.**:` 改为正式二级标题 `## 共用底线` (修复 `codebase-design/DEEPENING.md:7` 的 `#共用底线` 断链!), 五类变更标题相应归整; **删除末尾 `## 测试代码验收` 节** (人工抽样门禁已按裁决 5 取消, 测试规范检查已收归 `code-review`).
  - `reference/tests.md` (107L -> ~32L): **删除**第 17~93 行的 TypeScript 购物车/求和入门代码教学块, 以及第 95~107 行的 `## 测试代码人工抽查验收` 整节; 精炼保留四条硬核规则: (1) 功能测试 vs 手动验证代码隔离; (2) 沿用项目既有语言与测试框架; (3) **持久层绝对禁止用 mock/stub/内存 Map 假实现替身** (含 H2 不等同生产方言/重启持久性边界); (4) 测试只过公开接缝看行为, 预期值取独立字面量禁同义反复重算, 严禁吞异常或删断言凑绿灯.
  - `SAFETY.md` (43L -> ~27L): 首句改为 `验证, 取证与一次性实验运行共用的安全底线, 只在此处维护.` (明确第 19 行"默认只读, 写文件/占端口先获批"约束的是验证/调查/实验场景, 不与正常编码实施冲突); 删掉与 `use-worktree` 重复的 Git worktree 删除细则 (留一句遵守 `use-worktree` 禁 `--force`/`-D` 即可).
- **`workflow/navigate/` (329L -> ~195L + 脚本/前端同步)**:
  - **代码与测试移除 `verification-plan` 枚举**:
    - `scripts/roadmap.py`: 从 `TYPE_VALUES` 移除 `"verification-plan"`.
    - `web/index.html`: 移除 `verification-plan` 的图例, 标签与配色映射 (4 处).
    - `tests/test_roadmap_validation.py` 与 `tests/visual/render_checks.py`: 同步移除 `"verification-plan"` 枚举断言.
  - **文档瘦身与直通车接入**:
    - `SKILL.md` (107L -> ~65L): 移除 `verification-plan` 里程碑; 各里程碑完成标准改为简洁指向对应下游 skill 完成标准 (不再重抄下游内部细节); **明确两条典型航线**:
      - 单切片直通航线: `spec -> implementation (单会话按契约闭环) -> verification (非作者合并跑 code-review + verify-change 实跑) -> acceptance`
      - 多切片编排航线: `spec -> execution-plan -> implementation (drive-execution) -> verification (verify-change) -> acceptance`
      - 删除所有旧版 `ROADMAP.md` / `MILESTONE-NN.md` / "未决迷雾" / "范围外" 历史迁移沉积与"测试代码人工抽查验收"挂钩.
      - **防误伤必检**: 保留 `"reference/MAPPING.md"` 与第 98 行 `"web_server.py start"` 字面子串 (`tests/test_env_docs.py` 硬断言)!
    - `TEMPLATES.md` (91L -> ~48L): 移除 `verification-plan`, 删除复述 `roadmap.py` 内部校验逻辑的冗余段落与旧图补字段沉积.
    - `ACCEPTANCE-GUIDE.md` (27L -> ~14L): 删除验证方案确认复述与测试人工抽查挂钩, 只保留终点逐项展示已确认标准与实跑证据由"我"拍板的精要规则.
    - `reference/MAPPING.md` (20L -> ~18L, **必保** `# 制图 Roadmap`, `4. **绘制地图.`, `display_serve.sh ensure`), `reference/VOYAGE.md` (22L -> ~16L, 删旧 `task` 改造成 `acceptance` 的历史兼容话术与测试抽查挂钩), `reference/VERIFICATION.md` (12L -> ~10L, 去掉 `VERIFICATION-PLAN.md` 与 `verification-plan`, 改为绑定权威输入与目标提交; 单切片直通车下允许同一非作者独立会话一并交付 `code-review` + `verify-change` 报告).
- **批次验证**: 跑 `uv run pytest workflow/navigate/tests`, `uv run python -m unittest discover -s workflow/to-execution/tests -v`, `uv run pytest --noconftest tests/test_env_docs.py`, 以及受改 skill 的 `check_skill.py`.

### 批次 P4: 工程方法与领域技能去水纠偏 (`fix-bugs`, `lazy-dev`, `domain-*`, `codebase-design`, `blast-radius`, `benchmark-checklist`, `use-worktree`)
- **`workflow/fix-bugs/` (158L 单文件 -> 主文件 ~45L + `reference/hard-bugs.md` ~48L)**:
  - `description` 改为: `修复软件缺陷或排查异常行为时调用.` (模型调用, 禁含冒号!).
  - 主 `SKILL.md` (~45L):
    - 统一五步链: `复现变红 -> 定位根因 -> 制定修复方案 -> 修复与复验 -> 验证没改坏`.
    - **允许先读代码辅助快速构建精准变红检查**; 硬红线是 **"未亲眼跑出针对原症状的可复跑红态前, 严禁修改产品代码宣称修好"** (确因环境/权限无法复现时停下报缺口).
    - **按规模分档**: 根因清晰, 改动局部的简单 bug, 由当前会话直接完成复现, 修复与回归验证, 再派 1 名未参与修复的轻量复核者核查影响面 (若处于单切片直通车实施中, 可由后续独立评审验证会话一并复核); 偶发, 跨模块或首轮定位失败的疑难 bug, **必须读取** `[疑难排障手法](reference/hard-bugs.md)`, 并按调度方 + 诊断者 + 修复者 + 独立复核者拆分上下文.
    - 完整保留阶段 5 的**六条人工审批红线** ("只有纯修错, 不动对外行为, 不超边界, 不碰安全才由你自行修") 及清理 `[DEBUG-...]` 插桩要求.
  - 新建 `reference/hard-bugs.md` (~48L): 紧凑收纳 10 种紧凑反馈循环构建思路 (含 `scripts/hitl-loop.template.py`), 非确定性 bug 提复现率, 逐元素砍刀最小化 (load-bearing), 3~5 个可证伪假设排序, 单变量断点/带唯一前缀日志插桩与性能回归先测后二分.
- **`workflow/lazy-dev/SKILL.md` (101L -> ~48L)**:
  - 删除首屏重复的 `调用 domain-awareness skill` (它作为方法 skill 被调用时上下文已有领域信息, 或按需读).
  - 保留精华的**决策阶梯 (8 级)**, **实现阶梯 (6 级)**, **单点即内联**, **`lazy-code:` 标价注释**与**不能偷懒的 6 条红线**; 删掉正文中与阶梯重复四遍的同义车轱辘话.
  - **修复两处跨文件冲突**:
    1. 第 52 行改为: `实现阶段对非契约的内部细节给出合理默认值继续推进; 处于盘问或规格确认阶段时, 产品与外部契约取舍仍交我裁决, 不代拍板.`
    2. 第 54 行改为: `仓库已有测试设施时按 verification-contract 沿用既有框架做最小行为验证; 仅在无测试框架的独立单脚本或微任务中, 留一个能独立运行的最小自检而不必新搭测试框架.`
- **`workflow/domain-awareness/` & `workflow/domain-modeling/` (职责归位, 214L -> ~105L)**:
  - 将 `ADR-FORMAT.md` 与 `UBIQUITOUS_LANGUAGE_FORMAT.md` 从 `workflow/domain-awareness/` `git mv` 移入 `workflow/domain-modeling/`, 并各自压缩冗余说明与多余示例 (保留核心格式骨架与 `UBIQUITOUS_LANGUAGE_FORMAT.md` 的示意路径说明).
  - 将 `REPO-LAYOUT.md` 的单/多上下文目录约定浓缩为 5 行直接内联进 `workflow/domain-awareness/SKILL.md` (~22L 纯只读感知), 删除 `REPO-LAYOUT.md` 及 `domain-awareness` 末尾指向写格式文件的反向指针.
  - 更新 `workflow/domain-modeling/SKILL.md` (~30L) 直接用 Markdown 链接指向本目录迁入的 `[UBIQUITOUS_LANGUAGE_FORMAT.md](UBIQUITOUS_LANGUAGE_FORMAT.md)` 与 `[ADR-FORMAT.md](ADR-FORMAT.md)` (并保留 `[SETUP.md](SETUP.md)` 精简至 ~22L).
- **`workflow/codebase-design/` (189L -> ~105L)**:
  - `SKILL.md` (109L -> ~52L): 删首屏重复 `domain-awareness` 启动句, 删第 35~55 行深浅模块 ASCII 大框图与第 74~96 行 TypeScript 入门示例, 用高密度文字保留模块/接口/实现/适配器/深度/接缝/杠杆/局部性词汇表, 删除测试, 双适配器判据与可测试性三原则.
  - `DEEPENING.md` (~25L) & `DESIGN-IT-TWICE.md` (~28L): 适度去水, 核实 `DEEPENING.md:7` 的 `../verification-contract/SKILL.md#共用底线` 锚点已随 P3 修复生效.
- **`workflow/blast-radius/` (285L -> ~105L, 加上 P1 已删 102L `PROVENANCE.md`)**:
  - `SKILL.md` (124L -> ~72L): 删第 21~27 行基础 `git log/show/blame` 教学代码块, 压缩重复的 SAFETY 叮嘱 (留指针), 完整保留**关键安全事实**, **1~5 级证据阶梯**, **可失败证明脚本**, **风险与已排除项分列**及五部分交接结构; 第 121 行改为直接遵守全局 `PUBLIC.md` 白话紧凑文风, **删除**与 `PUBLIC.md` 重复的 `reference/report-style-zh.md`.
  - `reference/multimodel.md` (31L -> ~24L): 修复第 11 行硬编码 `--kind pi`, 改为按 `use-herdr` skill 的 `launch.md` 依所选模型匹配对应客户端类型.
- **`workflow/benchmark-checklist/` (254L -> ~100L, 加上 P1 已删 106L `PROVENANCE.md`)**:
  - `SKILL.md` (116L -> ~74L) & `reference/measurement-branches.md` (32L -> ~24L): 压紧段落赘语, 完整保留生产等价调优, A/B 交替至少 5 次报中位数与极差, 第 4 问错误计数, 第 7 问计时区真实工作, 占比收益上限算式与三组物理上限, 四判定词及 PR 单主数字纪律.
- **`workflow/use-worktree/SKILL.md` (81L -> ~55L)**:
  - 压紧重复的询问步骤措辞, 在硬规则补一行: `drive-execution 编排在仓库旁自建的 <仓库名>.worktrees/ 属临时并发切片目录, 由该流程自管清理, 不适用本 skill 的标准布局迁移.`
- **批次验证**: 跑受改 skill 的 `check_skill.py` 与全仓断链检查.

### 批次 P5: 通用技能重构, HTML 出口统一与字面契约测试瘦身 (`translate-a-skill`, `teach`, `demo`, `present`, `codebase-map`)
- **`general/translate-a-skill/SKILL.md` (170L -> ~58L)**:
  - 修正第 9 行为 `` 调用 `writing-for-llm` skill ``, 删掉大段复述 `writing-for-llm` 的层级/剪枝概念.
  - **彻底删除**第 79~80 行的 `"中文单句强制不超 25 字, 超长必断"`, `"全文禁用 '被' 字"`, 以及第 114/154/165 行的 `"大声朗读译文不卡顿"`.
  - 精炼保留: (1) 破译与分离三层内容 (运行时 frontmatter / 触发语义 / 执行语义); (2) 翻译前先显式列行为差异表; (3) 强度词与数量词守恒 (`must/never/only/at most` 及 `除非` 边界条件绝不弱化或漏译); (4) 保留英文的五类合法白名单; (5) 半角 ASCII 标点 `rg` 扫描, 残留英文审视与 `check_skill.py` 校验; (6) 精简交付摘要格式.
- **`general/teach/` (308L -> ~105L)**:
  - 将 `MISSION-FORMAT.md`, `RESOURCES-FORMAT.md`, `GLOSSARY-FORMAT.md`, `LEARNING-RECORD-FORMAT.md` (共 150L) 合并去水为单文件 `FORMATS.md` (~45L), 删除原 4 个文件.
  - 重写 `SKILL.md` (158L -> ~60L): 标题全部中文化; 删掉反复重述的"知识/技能/智慧/流畅度/保持度"散文说教 (压成 8 行合意困难与紧反馈练习准则, 保留防泄露答案的 quiz 等长选项规则); **修复两处冲突**:
    1. 明确课程页面链接本工作区 `./assets/` 共享样式与组件 (不再写自相矛盾的"自包含 HTML 文件"), 但禁引外部 CDN 以保证离线/局域网稳定打开.
    2. 删除 `uv run python -m webbrowser ...`, 改为调用 `present` skill 将当前教学工作区目录挂载到常驻展示服务, 向我交付新 lesson 的已确认局域网 URL.
- **`workflow/demo/` (199L -> ~130L)**:
  - `SKILL.md` (~30L), `LOGIC.md` (69L -> ~44L), `UI.md` (95L -> ~56L):
    - **统一交付出口**: 删除 `LOGIC.md` 第 5/46/50~51 行的"`file://` 双击打开 / 远程 ssh 才挂 web_server", 统一改为调用 `present` skill 挂载演示目录并交付已确认局域网 URL (`UI.md` 第 31 行同步修为标准句式 `` 调用 `present` skill ``).
- **`general/present/` (`SKILL.md` 82L -> ~52L + 同步重写 `tests/test_skill_contract.py`)**:
  - `SKILL.md`: **完整保留** (a) 单一交付路径 (生成 -> `check_page.py` 自检 -> 常驻服务 -> 已确认局域网 URL, 禁本机开浏览器/禁按 SSH 选分支/禁交文件路径或 loopback); (b) Martin Kleppmann 文风 + Saul Steinberg 插画 + 思源宋体/Spectral + 禁赛博朋克与卡片堆砌; (c) Mermaid `<pre class="mermaid">` 经 `embed_mermaid.py` 内联, 禁放进默认隐藏容器 (`<details>` 无 `open`, `hidden`, `display:none`), 禁二次擦除重画; (d) 宿主 (`--bind 0.0.0.0`, `49152-65534`, `--lan-host` / `lan-address` 确认规则) 与容器 (`/run/.containerenv` 锁 8800 `--fixed-port`, `SWT_HOST_LAN_IP:SWT_HOST_WEB_PORT`, 缺失先自查再经 `mailbox` 向宿主会话索取) 的调用命令与风险告知 (`stop` 关全用户页面, 收工不调 `stop`); (e) 返工先复现定位纪律. **删减**对 `web_server.py` 内部 `server.json`, 多目录扁平遮蔽细节及 `status` 重建内部机制的冗长复述 (脚本自身已处理并返回清晰 JSON).
  - **同步精简 `general/present/tests/test_skill_contract.py`**: 删除已失效的第 77 行 `window.__PRESENTATION_STATE__` 断言及琐碎散文措辞断言, 保留约 45 行干净契约测试: 锁 frontmatter, 禁 `REMOTE.md`/`browser_session.py`/`ssh -L`, 必含 `embed_mermaid.py`, `check_page.py`, `web_server.py`, 单一局域网 URL 路径与隐藏容器图表禁令.
- **`workflow/codebase-map/` (`SKILL.md` 117L -> ~54L, `README.md` 97L -> ~55L + 同步精简 `tests/test_skill_docs.py`)**:
  - `SKILL.md`: 调用式统一改为 `uv run python <skill 目录>/scripts/codebase-map.py <build|serve|stop> ...` (遵守 `PUBLIC.md` 禁裸 `python3` 规则); 删除与脚本输出完全重复的 6 行占位命令块, 7 个默认排除目录背诵, `## 地址来源与缺值出口` 重复节, 失败出口表中非核心的细碎行 (或精简为只提示按脚本 JSON `error.code`/`hint` 处置, 仅保留 `state_mismatch` 交我裁决等真约束), 以及末尾与同目录 `README.md` 重复的 `## 汉化构建链` 展开介绍 (保留版本口径中 `tools/stage.py frontend` 一句指针). 保留纯手动不进工作流定位, 三子命令边界, `build` 持锁窗口避让提示, `serve` 四类 `delivery_notes` 原样转述纪律, 清理/复原方法与宿主机无认证安全纪律.
  - 同目录 `README.md`: 同步把裸 `python3` 改为 `uv run python`, 压紧重复说明.
  - **同步精简 `workflow/codebase-map/tests/test_skill_docs.py` (259L -> ~85L)**: 将 `CALL_FORM` 更新为 `"uv run python <skill 目录>/scripts/codebase-map.py"`, 删除对错误码 Markdown 表格和散文字面短语的过度锁死断言, 保留 frontmatter, `agents/openai.yaml`, 根 `README.md` 表格行, 三子命令职责及禁暴露内部 `_serve-daemon` 的核心契约测试.
- **批次验证**: 跑 `uv run pytest general/present/tests workflow/codebase-map/tests` (确认 `present` 现存红灯已变绿, 全部通过!) 与受改 skill 的 `check_skill.py`.

### 批次 P6: 基础设施与通信技能去重排冲 (`use-sandbox-worktree`, `access-web`, `use-herdr`, `mailbox` 及全仓调用语法清扫)
- **`workflow/use-sandbox-worktree/` (543L -> ~320L)**:
  - 遵循第 3 节防误伤清单: **不动** `agent-prompts/*`, `scripts/env_docs.py`, `image/requirements-browser.md`, `headed-browser/swt-headed-browser.sh`, 并保留 `reference/pull-window.md` 受测短语.
  - 消除 `reference/` 下跨文件 4~7 次散落重复:
    - noVNC 6080 开放网段风险只在 `reference/risks.md` 详述, `living.md`/`delivery.md`/`ops.md` 改为一句话指针;
    - 母体只读与 `receive.hideRefs` 机制只在 `SKILL.md` 与 `reference/ops.md` 保留, 删其余重复解释;
    - `client_api_key` 注入与 `resume` 只检不重装只在 `reference/agent-templates.md` 详述;
    - 删除 `reference/agent-templates.md:19-30` 的模型新增日期流水账与 `:60-72` 同步后失效的仓库单测指引;
    - 删除 `reference/ops.md:32-49` 教写 `mktemp` 保存退出码的 18 行基础 shell 教学;
    - `reference/task-conditions.md:12-16` 写入探测改指 `verification-contract/SAFETY.md`.
- **`general/access-web/` (446L -> ~265L)**:
  - `SKILL.md`: 删第 26 行与 `browse/browse.md:5` 重复的窗口最大化句.
  - `scrape/`: 消除 `scrape.md` (77L) 与 `REFERENCE.md` (96L) 50% 的重复: `scrape.md` 压为 ~38L 极简命令速查与分流入口, 退出码/限制/JSON 字段细节只留 `REFERENCE.md` (~70L) 一处.
  - `browse/browse.md` (243L -> ~130L): 删除部署后失效的 `仓库 general/access-web/browse/` 路径表述与第 235 行 `pytest tests/` 指引, 删除底层 `taskkill`/`SIGTERM`/`.lock` 实现原理解释, 只保留面向调用方的 CLI/API 用法与登录态约束.
- **`general/use-herdr/` (256L -> ~185L) & `general/mailbox/` (190L -> ~155L)**:
  - `use-herdr/SKILL.md`: `description` 精简为 `查看或控制 Herdr 终端布局, 窗格与 agent 会话时使用.` (去掉与常驻 `PI.md` 重复的"委派子代理"及低频"学习/安装", 禁含冒号!).
  - **修复 `use-herdr/PI.md` 硬冲突**: 删除第 26~35 行"同一容器内多个 pi 可能共用 birth 注入的地址... 确认信箱地址独立"的过期旧机制假设, 对齐 `mailbox` 现行的每 pi 会话独立注册机制, 并删掉与 `mailbox` 重复的投信细节.
  - `mailbox`: 遵循第 3.4 节防误伤清单保留全部受测短语, 仅删减 `reference/mailbox.md:70` 失效的 `tests/` 命令指引及跨文件重复句子.
- **全仓 `` 调用 `<skill-name>` skill `` 语法与小瑕疵统一清扫**:
  - `agent-prompts/PI.md:1`: `使用 \`use-herdr\`` 规范化为 `调用 \`use-herdr\` skill`.
  - `general/llm-select/bootstrap.md`: 删第 9~16 行旧目录迁表历史沉积句.
  - 扫描 `general/` 与 `workflow/` 全部 `.md`, 确保所有执行调用均严格写成 `` 调用 `<skill-name>` skill ``, 其余 11 个精悍 A 级 skill (`wtf`, `handoff`, `receive-handoff`, `retro`, `opposing-viewpoint`, `explain-diff`, `follow-the-money`, `improve-codebase-architecture`, `writing-for-llm`, `llm-select`, `decision-ledger`) 正文核心保持不动.
- **批次验证**: 跑 `uv run pytest --noconftest tests/test_mailbox_pullwindow.py tests/test_mailbox_receipts.py tests/test_swt_stage_env.py tests/test_swt_m07.py tests/test_swt_m08_headed.py` 与 `uv run python -m unittest discover -s general/access-web/scrape/tests -v`.

### 批次 P7: 真相源收口 (`ADR-0028`, `UBIQUITOUS_LANGUAGE.md`, 旧路线图封存, 根 `README.md`) 与全量终检
1. **新建 `docs/adr/0028-lean-workflow-and-skill-stack-slimming.md` (~30L)**:
   - 简明记录本次架构演进: (a) 废止独立 `VERIFICATION-PLAN.md` 与 `verification-plan` 里程碑, 验证方式归组并入 `to-spec` 的 `TECHNICAL.md#验证方案`, `verify-change` 专注实施后非作者独立实跑; (b) `PRODUCT.md` 验收标准去 Gherkin 化, 改用纯中文结构化列表与纯标准库 `check-ac.py`, 移除 `ac-draft.py` 与 `gherkin-official`; (c) `to-spec` 审查合并为写后单次独立审查, `code-review` 合并 `Standards+Spec` 为单名审核者并接管测试代码硬红线, 取消终点强制测试人工选样抽查; (d) 增设单切片直通车, `to-execution` 免起草子代理并采用 5 节极简 issue 模板, `drive-execution` 总指挥直跑机械 worktree 命令; (e) `fix-bugs` 分档松绑并将疑难手法下沉至 `reference/hard-bugs.md`.
   - 明确声明对 [ADR 0020](../../adr/0020-independent-product-acceptance.md), [ADR 0022](../../adr/0022-per-issue-verification-contract.md), [ADR 0023](../../adr/0023-verification-only-workflow.md), [ADR 0025](../../adr/0025-shortest-delivery-path-end-to-end-loop.md) 中被改变局部条款的替代关系, 历史 ADR 原文按惯例不改.
2. **更新 `docs/language/UBIQUITOUS_LANGUAGE.md`**:
   - 更新受影响术语的当前说明 (如 `可观察点`, `安全底线` 适用范围澄清等), 历史条目保留原意不抹除历史上下文.
3. **静态封存未完结旧路线图 `docs/changes/to-spec-grilling-and-chinese-ids/roadmap/ROADMAP.json`**:
   - 直接以合法 JSON 格式在 `notes` 末尾追加一条封存记录: 说明剩余未执行节点 (`milestone-08`, `milestone-09`, `milestone-13`) 已由 `skill-stack-slim` 全局精简方案覆盖替代, 就地封存不再继续; 将该三个节点 `status` 改为 `"已关闭"` 并填入一行 `close_summary: "已由 skill-stack-slim 全局精简方案覆盖替代, 封存关闭."`. (注: 因该历史文件含已退役的 `verification-plan` 类型, 直接用 Python `json` 读写校验合法性即可, 不走新版 `roadmap.py`; 其余 `docs/changes/` 下所有文件一概不碰.)
4. **更新仓库根 `README.md`**:
   - 删除第 15 行无实体的"调用图只画执行调用"幽灵规则, 保留维护时核对技能表与实际说明一致的简洁要求.
   - 同步更新工作流技能表中 `to-spec`, `verify-change`, `to-execution`, `drive-execution`, `code-review` 的一行摘要 (**注意保留 `codebase-map` 行的受测短语!**), 并将表下方第 65~67 行旧流程说明替换为新流程简介 (同场盘问产出两份规格含验证方案 + 单切片直通车/多切片编排双轨 + 非作者独立实跑验证 + 用户本人最终验收).

---

## 5. 完成定义与全量交接验证清单 (全部通过方可收工)

全部批次完成后, 依次执行以下 7 项检查并保留输出摘要汇报给"我":

1. **Skill 静态契约全检 (38/38 必过)**:
   ```bash
   for f in general/*/SKILL.md workflow/*/SKILL.md; do
     uv run python general/writing-for-llm/check_skill.py "$f" || exit 1
   done
   ```
2. **全角标点与破折号清零检查 (活跃技能与本次新增文档 0 命中)**:
   ```bash
   rg -n "[\x{ff0c}\x{3002}\x{ff1b}\x{ff1a}\x{ff01}\x{ff1f}\x{3001}\x{ff08}\x{ff09}\x{3010}\x{3011}\x{2014}\x{300c}\x{300d}]" \
     general workflow agent-prompts README.md docs/adr/0028-* docs/language/UBIQUITOUS_LANGUAGE.md
   ```
   *(若 `workflow/navigate/tests/visual/README.md` 的 6 个句号顺手改为半角后不影响任何测试, 则上述命令应严格 0 命中.)*
3. **Markdown 相对链接, `#锚点` 与 `` 调用 `xxx` skill `` 完整性脚本核查**:
   - 用一段一次性 Python 标准库单行/临时脚本扫描 `general/`, `workflow/`, `README.md`, `agent-prompts/`, `docs/adr/0028-*`, `docs/language/UBIQUITOUS_LANGUAGE.md`:
     - 所有相对文件链接目标存在 (排除 `UBIQUITOUS_LANGUAGE_FORMAT.md` 中已明确声明为示意的 `./contexts/*.md`);
     - 所有 `#标题锚点` 在目标文件标题中真实存在;
     - 所有 `` 调用 `<name>` skill `` 中的 `<name>` 均对应 `general/<name>` 或 `workflow/<name>` 真实目录;
     - 确认无残留死引用: `rg -n "VERIFICATION-PLAN|verification-plan|ac-draft|GHERKIN\.md|gherkin-official|测试代码人工抽查" general workflow README.md agent-prompts` 应为 **0 命中**!
4. **子项目与标准库单元测试全绿**:
   ```bash
   uv run pytest workflow/navigate/tests general/present/tests workflow/codebase-map/tests
   uv run python -m unittest discover -s workflow/to-spec/tests -v
   uv run python -m unittest discover -s workflow/to-execution/tests -v
   uv run python -m unittest discover -s general/writing-for-llm/tests -v
   uv run python -m unittest discover -s general/access-web/scrape/tests -v
   ```
5. **仓库根契约与回归测试全绿**:
   - 若宿主机具备 `podman`: 直接运行 `bash tests/run` (或 `uv run pytest`).
   - 若在无 `podman` 的沙箱环境中: 运行所有不依赖容器守护进程的契约单测:
     ```bash
     uv run pytest --noconftest \
       tests/test_skills_codex_metadata.py \
       tests/test_old_mechanism_retired.py \
       tests/test_env_docs.py \
       tests/test_mailbox_pullwindow.py \
       tests/test_mailbox_receipts.py \
       tests/test_mailbox_prompts.py \
       tests/test_llm_select.py \
       tests/test_pi_models_config.py \
       tests/test_sync_to_pi_compose.py \
       tests/test_swt_stage_env.py \
       tests/test_swt_m07.py \
       tests/test_swt_m08_headed.py
     ```
   - 若环境装有 `node`: 另跑 `node --test tests/pi/*.test.mjs`.
6. **瘦身前后体积对照统计**:
   - 运行 `find general workflow -name "*.md" -exec wc -l {} + | tail -n 1` 核查总行数变化 (基线 5,839 行, 目标 <= 2,900 行).
7. **非作者独立审查收口**:
   - 派 1 名未参与上述修改的独立子会话, 对照本 `PLAN.md` 的 10 项裁决与防误伤清单审阅 `git diff`, 确认没有误删承重护栏 (如持久层禁替身, `present` 美学与图表禁令, `grilling` 决策树机制, `mailbox`/`swt` 物理拓扑契约), 无阻塞后向"我"汇报待验收.
