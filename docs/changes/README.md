# 变更历史归档

本目录已按 delete-docs 清理. 长期事实与已确认决定见各任务的 `DECISIONS.md`; 架构取舍与领域词汇分别见 [ADR](../adr/) 和 [领域语言](../language/UBIQUITOUS_LANGUAGE.md).

## 归档规则

- 既有账本保留历史编号, 原决策内容与替代链, 不因清理改成新决策或自动废弃. 新补记只记录来源可核对的确认/观察, 未确认提案和代理自主取舍不升级为确认决定.
- 代码或账本/ADR/领域语言引用的原件, 以及复查该原件必要的输入/输出/日志/截图/脚本/许可, 留在对应任务的原目录. 原路径就是归档地址, 不额外搬目录或改写原件, 避免历史引用/运行记录/摘要失效.
- 原件里的日期, 已实现勾选, 旧入口, 待办, 本机端口/PID 与模型配置都是记录时的状态, 不作当前执行指令, 不代表今日验证或部署. 需要继续原任务时先核对当前权威输入和实际环境, 不能照旧过程文件自动开工.
- 无引用的重复报告, 交接进行状态, 未确认提案, 废弃待办及不承担证据/代码用途的临时材料删除. 删除前版本可从 Git 提交 `8744a7a13fb5fcdc8eea8b67bc6efb0485e799cf` 追溯 (2026 年清理轮: 删除 `agy-default-sandbox/` 下五份已被后续轮次替代且无引用的复核报告 REWORK-*/ROUND3-REVIEW/ROUND4-*; 删除 `verification-skills/evidence/` 的会话转录, 原始日志, 输出样本与夹具快照, 保留各 issue 结论/索引/复跑脚本, 理由见该变更 `DECISIONS.md` F026 与 `evidence/README.md`; 删除 `to-spec-grilling-and-chinese-ids/evidence/` 整目录及其指向段落的原件指针); 更早轮次见 `66c76acebcd03e727d68b266ce65a17fa41b229d`. 本次没有提交或同步真实 agent 目录.

## 补记位置

| 内容 | 长期记录 |
| --- | --- |
| Codex 本地检查, 新容器模板与发布边界 | [Codex 检查](agent-templates-codex-validation/DECISIONS.md), [模板验证](agent-templates-e2e/DECISIONS.md) |
| 模型目录入库, 网关数据更新与未评分/价格边界 | [目录入库](model-catalog-update/DECISIONS.md), [网关更新](gateway-model-refresh/DECISIONS.md) |
| 沙盒交付/会话回信, 隔离检查与未部署范围 | [交付调整](sandbox-delivery-rework/DECISIONS.md) |
| 信箱旧配置迁移, 当轮实跑与守护限制 | [旧配置](swt-mailbox-stale-config/DECISIONS.md), [独立信箱](mailbox-standalone/DECISIONS.md) F008/F009 |
| 真实容器测试夹具与镜像更新检查入口 | [测试修复](swt-e2e-revival/DECISIONS.md) |
| M12 追认, netns 实跑, 提速与共享资源清理事故 | [沙盒账本](use-sandbox-worktree/DECISIONS.md) F023-F025 |
| 产品验收格式/验证方案/执行与审核精简 | [栈精简](skill-stack-slim/DECISIONS.md), [ADR 0028](../adr/0028-lean-workflow-and-skill-stack-slimming.md) |
| 配方工具退役, 测试代码规范与历史人工抽查 | [工具退役](remove-verification-skill-tools/DECISIONS.md), [测试规范](test-code-acceptance/DECISIONS.md) |
| 写作清理, codebase-map 主文去过程编号 | [写作清理](workflow-skills-writing-review/DECISIONS.md) |
| 有限流程对照, 实际 token 数据与未证实研究 | [流程对照](verification-first-workflow/DECISIONS.md), [Token 账本](pi-token-stats/DECISIONS.md) F001/F002 |
| 另一 Java 仓库的个人风格观察, 不升级为本仓库规范 | [风格调查](个人代码风格指南/DECISIONS.md) |
| 验证 skills 后续实施/返工的证据限制 | [验证账本](verification-skills/DECISIONS.md) F025 |

其他既有账本及被引用原件同样按上方规则归档. [ADR 0030](../adr/0030-llm-selection-data-owned-and-distributed-by-skill.md) 补录选型数据自有/随 skill 分发的架构取舍, 更新 ADR 0018 的旧每设备评分目录先例; 该 skill 已由 [ADR 0031](../adr/0031-retire-llm-select-fixed-pairings.md) 撤下, 选型改为固定搭配. ADR 0020-0025 的旧流程按后续 ADR 0027/0028 理解, 不据历史文案覆盖当前范围. 本轮无已消歧的新领域术语, 不改词汇表; 易逆转的型号更新/测试入口调整不另建 ADR, 已有架构取舍不重复记录.
