---
name: deliberate
description: 盘问我以敲定决策, 然后将决策落盘.
disable-model-invocation: true
---

# 决策盘问

开始前, 调用 `domain` skill 只读感知当前工作目录的领域模型. 只穷尽本轮外部行为, 边界与必须固定的决策, 不沿可调整的内部做法无限外推; 我明确要求进一步设计时按指定范围展开. 列出本轮必裁议题及边界后, 调用 `grilling` skill 盘问我.

1. **盘问.** 闭环前调用 `decision-ledger` skill 按其意图规则展示并裁决意图缺口, 再请我确认结束盘问. 完成标准: 意图缺口已逐项裁决, 我已明确结束盘问.
2. **落盘.** 我确认结束盘问后, 需要维护术语或 ADR 时调用 `domain` skill 维护; 调用 `decision-ledger` skill 完整记录本轮事实与决策及理由 (不写摘要) 并完成自检.
