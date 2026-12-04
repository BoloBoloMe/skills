# Skills

本仓库用于维护我个人日常使用中沉淀下来的公共 skills.

**调用模式**: `模型` = agent 能据 description 自动触发; `用户` = 不进 agent 上下文, 须点名调用 (`disable-model-invocation: true`).

### 通用技能

| Skill | 调用模式 | 说明 |
| --- | --- | --- |
| [`access-web`](general/access-web/SKILL.md) | 模型 | 网页搜索, 正文提取, 文件下载, 截图, 登录和 JS 交互. |
| [`grilling`](general/grilling/SKILL.md) | 模型 | 通过决策树分轮盘问, 逐步敲定设计决策. |
| [`handoff`](general/handoff/SKILL.md) | 用户 | 将当前会话压缩成脱敏交接文档, 供后续 agent 接手. |
| [`llm-select`](general/llm-select/SKILL.md) | 用户 | 根据仓库维护的评分卡/价格表和任务画像, 为子代理选择模型与 thinking 档位. |
| [`mailbox`](general/mailbox/SKILL.md) | 模型 | 会话间收发信与信箱维护. |
| [`opposing-viewpoint`](general/opposing-viewpoint/SKILL.md) | 用户 | 从反方分析既有观点, 找出薄弱前提并提出替代主张. |
| [`present`](general/present/SKILL.md) | 用户 | 把内容生成自包含 HTML 页面, 经常驻 web 服务交付已确认的局域网地址. |
| [`receive-handoff`](general/receive-handoff/SKILL.md) | 用户 | 读取交接文档, 汇报理解和建议, 不擅自开始后续任务. |
| [`retro`](general/retro/SKILL.md) | 用户 | 在独立会话中复盘一场或多场其他会话, 提出 agent 环境改进候选. |
| [`teach`](general/teach/SKILL.md) | 用户 | 建立长期学习工作区, 按记录状态持续教授技能或概念. |
| [`translate-a-skill`](general/translate-a-skill/SKILL.md) | 用户 | 汉化或适配英文 skill, 保持行为语义和较低上下文负载. |
| [`use-herdr`](general/use-herdr/SKILL.md) | 模型 | 操作 Herdr 的工作空间, 标签页, 窗格和 agent 会话. |
| [`writing-for-llm`](general/writing-for-llm/SKILL.md) | 用户 | 编写供 LLM 消费的 skill, AGENTS.md 和指针文档. |
| [`wtf`](general/wtf/SKILL.md) | 用户 | 把难懂的回答改写成说明背景, 问题, 行动和建议的大白话. |

### 工作流技能

| Skill | 调用模式 | 所在环节 | 说明 |
| --- | --- | --- | --- |
| [`software-engineering-consensus`](workflow/software-engineering-consensus/SKILL.md) | 模型 | 全流程工程约束 | 共享工程概念, 交付与验证边界, 以及本仓库工作流术语. |
| [`navigate`](workflow/navigate/SKILL.md) | 用户 | 全流程领航 | 对齐目的地与边界后按规模分流: 小需求走单会话捷径直达合验交付, 复杂需求绘 Roadmap 经薄调度与连跑推进至验收. |
| [`use-worktree`](workflow/use-worktree/SKILL.md) | 用户 | 准备工作环境 | 识别, 创建, 删除和迁移 Git worktree, 并执行安全检查. |
| [`use-sandbox-worktree`](workflow/use-sandbox-worktree/SKILL.md) | 用户 | 准备工作环境 | 管理 host worktree 与 sandbox 容器绑定对的生命周期. |
| [`domain-awareness`](workflow/domain-awareness/SKILL.md) | 用户 | 领域信息准备 | 只读发现当前仓库的领域语言, 边界和相关 ADR. |
| [`deliberate`](workflow/deliberate/SKILL.md) | 用户 | 需求与决策澄清 | 通过盘问关闭产品与技术决策, 并维护相关记录文件. |
| [`demo`](workflow/demo/SKILL.md) | 用户 | 需求与方案讨论 | 制作演示材料, 让人看清指定样子, 行为或过程. |
| [`domain-modeling`](workflow/domain-modeling/SKILL.md) | 用户 | 领域模型维护 | 维护领域语言和 ADR, 持续澄清模糊的领域概念. |
| [`decision-ledger`](workflow/decision-ledger/SKILL.md) | 用户 | 决策记录 | 记录和维护 DECISIONS.md 中已确认的决策与事实. |
| [`codebase-design`](workflow/codebase-design/SKILL.md) | 用户 | 方案设计 | 用模块, 接口和接缝原则指导代码库设计与可测试性. |
| [`to-spec`](workflow/to-spec/SKILL.md) | 用户 | 规格盘问与交付 | 同场盘问产品, 技术与归组验证方案, 直接落盘 PRODUCT.md 与 TECHNICAL.md, 经纯标准库机检与单次独立审查后交付. |
| [`verify-change`](workflow/verify-change/SKILL.md) | 用户 | 成品独立验证 | 成品实施后, 依据已确认权威输入组织非作者独立实跑验证并整理可复查证据. |
| [`lazy-dev`](workflow/lazy-dev/SKILL.md) | 用户 | 设计与实施方法 | 用决策阶梯和实现阶梯收敛到最小且无未来负担的方案, 可用于设计和实施. |
| [`to-execution`](workflow/to-execution/SKILL.md) | 用户 | 多切片执行拆分 | 跨模块大变更或长时任务时, 直接生成 EXECUTION.md 与极简垂直切片 issues 并跑覆盖/无环机检. |
| [`verification-contract`](workflow/verification-contract/SKILL.md) | 用户 | 实施验证契约 | 按改动类型说明如何验证, 什么结果算通过, 以及要留下哪些可复查证据. |
| [`run-regression`](workflow/run-regression/SKILL.md) | 用户 | 分级回归 | 按开发阶段与 git diff 影响面分层选跑存量测试回归. |
| [`drive-execution`](workflow/drive-execution/SKILL.md) | 用户 | 多切片编排实施 | 总指挥调度多切片实施, 合并, 全量验证与代码评审返工, 不组织成品独立验证或正式验收. |
| [`code-review`](workflow/code-review/SKILL.md) | 用户 | 实施后评审 | 派独立审核者同场核查规格实现, 编码规范与测试代码红线, 按门槛加跑旧行为影响审核. |
| [`delete-comment`](workflow/delete-comment/SKILL.md) | 用户 | 代码维护 | 清理代码注释. |
| [`delete-test`](workflow/delete-test/SKILL.md) | 用户 | 测试维护 | 清理低价值, 实现耦合, 归类错位及无需长期留存的测试代码并产出补测提案. |
| [`delete-docs`](workflow/delete-docs/SKILL.md) | 用户 | 文档维护 | 清理过程文档并蒸馏长期资产. |
| [`blast-radius`](workflow/blast-radius/SKILL.md) | 用户 | 影响面风险核查 | 调查变更在 diff 之外的影响, 用真实代码证明关键安全事实并交接风险. |
| [`follow-the-money`](workflow/follow-the-money/SKILL.md) | 用户 | 资损风险核查 | 沿价值流审查变更, 检查授权, 数量和执行造成的资损风险. |
| [`benchmark-checklist`](workflow/benchmark-checklist/SKILL.md) | 用户 | 性能测量 | 报告或采信性能数字前的测量核查, 覆盖公平调优, 重复与统计, 错误计数, 收益上限, 结论边界与 PR 主数字. |
| [`fix-bugs`](workflow/fix-bugs/SKILL.md) | 模型 | 问题修复回路 | 分档修 bug: 复现变红, 定根因, 定方案守红线, 修复复验与影响面核查 (疑难手法按需加载). |
| [`explain-diff`](workflow/explain-diff/SKILL.md) | 用户 | 交付讲解 | 生成包含背景, 主旨, 证据, 合并风险和测验的交互式 diff 讲解页. |
| [`improve-codebase-architecture`](workflow/improve-codebase-architecture/SKILL.md) | 用户 | 架构改进探索 | 发现架构摩擦, 并提出把浅模块深化的重构机会. |
| [`codebase-map`](workflow/codebase-map/SKILL.md) | 用户 | 按需代码库可视化 | 代码库结构与依赖可视化: 分析+常驻服务 (build/serve/stop 三子命令), 只由用户手动调用. |