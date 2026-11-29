---
name: domain-modeling
description: 初始化仓库领域文档约定, 并维护领域语言和 ADR.
disable-model-invocation: true
---

# 领域建模

开始前调用 `domain-awareness` skill 感知当前领域模型. 仓库尚无领域文档约定 (根 `AGENTS.md` 无 `## 领域文档` 区块) 且我要求初始化时, 先按 [SETUP.md](SETUP.md) 设置. 仅在需要修改领域模型或新增 ADR 时调用本 skill (只读查词汇直接读文件即可). 惰性创建: 仅在首个术语或首篇 ADR 需要写入时建文件或目录.

- **挑战与澄清模型**: 对照已有词汇表挑战冲突, 模糊过载术语及口头与代码行为的不一致, 用边界场景追问消歧, 直至拿到我的明确答复.
- **更新领域语言**: 术语解析清楚后立即写入 `docs/language/UBIQUITOUS_LANGUAGE.md` 或对应上下文文件, 格式见 [UBIQUITOUS_LANGUAGE_FORMAT.md](UBIQUITOUS_LANGUAGE_FORMAT.md) (只存领域词汇表, 不混入实现细节或规格).
- **记录 ADR**: 仅当三项同时成立时新建 ADR: (1) 难以逆转 (如架构形态, 上下文集成模式, 锁定性技术选择, 范围边界或合规合同); (2) 缺上下文会令未来读者意外; (3) 存在真实替代方案权衡. 格式与编号见 [ADR-FORMAT.md](ADR-FORMAT.md), 不满足则跳过并说明理由.

完成标准: 待解析术语已消歧并落盘, 符合三项条件的决策已按格式记为 ADR, 不符项已说明跳过理由.
