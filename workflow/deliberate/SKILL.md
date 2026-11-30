---
name: deliberate
description: 盘问我以敲定决策, 然后将决策落盘.
disable-model-invocation: true
---

# 决策盘问

开始前, 调用 `domain-awareness` skill 感知当前工作目录的领域模型. 只穷尽本轮外部行为, 边界与必须固定的决策, 不沿可调整的内部做法无限外推; 我明确要求进一步设计时按指定范围展开, 可自行核实的事实先调查而非让我猜. 列出本轮必裁议题及边界后, 调用 `grilling` skill 盘问我.

1. **盘问.** 逐条敲定本轮决策, 每问聚焦一个决定. 完成标准: 必要决定均有我明确答复, 无遗留待裁项.
2. **落盘.** 我确认结束盘问后, 需要维护术语或 ADR 时调用 `domain-modeling` skill; 调用 `decision-ledger` skill 完整记录本轮事实与决策及理由 (不写摘要) 并完成自检.
