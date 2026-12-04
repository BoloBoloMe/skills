---
name: navigate
description: 按规模分流的领航流程, 对齐目的地后走单会话捷径或 Roadmap 多会话航行.
disable-model-invocation: true
---

# 领航

入口调用 `domain-awareness` skill 感知领域语言与 ADR, 并向下游透传已定位的权威文件路径与结论摘要 (同交付单元且无新增领域文档或冲突时免重探; 现行代码与摘要冲突时下游须重查原件). 先对齐目的地与边界, 再按规模分流: 小需求走单会话捷径; 复杂需求绘 `ROADMAP.json` 作跨会话外部记忆, 薄调度连跑至下一 HITL 边界. 产品取舍与交付决定权归我: 遇方向或取舍分歧即交我拍板, 获我明确确认前不宣称交付.

## 未知海域与歧路

- **未知海域 (`unknown_seas`)**: 边界内尚无法精确表述的模糊视图; 能说清就列明确工作, 说不清留进 `unknown_seas`, 避免过早预切小块.
- **歧路 (`off_course`)**: 边界外主动排除的工作 (`{what, reason}`), 确认越界即记录排除 (已有里程碑同时关闭), 不进已关闭决策.

## Milestone

非 HITL (须我在场拍板) 即 AFK (你独立驱动). 详情仅存 `ROADMAP.json` 的 `milestones`; 已有合格产物直接复用, 不强求走满整条链.

**种类与分流 (完成标准遵循下游 skill)**:
- `research` (AFK): 探索工作目录外缺失事实并产出分析 (内部就地查, 影响面调用 `blast-radius` skill).
- `demo` (HITL): 调用 `demo` skill 制作演示材料辅助讨论.
- `poc` (AFK): 按 `software-engineering-consensus` skill 的 PoC 规则做技术可行性实验并写结论与依据入产物; 未证实项仅在我裁决终止时关闭并移出验收依赖.
- `deliberate` (HITL): 仅方向未定或存在重大分歧时调用 `deliberate` skill 盘问固化决策; 方向已定直接进 `spec`.
- `spec` (HITL): 调用 `to-spec` skill 同场盘问产品, 技术与验证方案并交付 `PRODUCT.md` 与 `TECHNICAL.md`.
- `execution-plan` (AFK): 跨模块大变更或长时 AFK 任务使用, 调用 `to-execution` skill 交付 `EXECUTION.md` 与 `issues/`.
- `implementation` (AFK): 单切片按权威输入与 `verification-contract` skill 端到端闭环, 证据落盘 `<output_dir>/DEV-EVIDENCE.md` 并记评审 `<基准点>` 与目标提交; 多切片调用 `drive-execution` skill.
- `verification` (AFK): 按 [独立验证与返工](reference/VERIFICATION.md) 派干净上下文非作者独立执行.
- `task` (AFK/HITL): 目的地要求的一次性准备或基线采集操作, 不归属其他节点类型时使用.
- `acceptance` (HITL): 唯一终点前验收节点, 制图时创建, 依赖全部必要工作.

**典型航线**: 单切片 `spec -> implementation -> verification -> acceptance`; 多切片在 `spec` 后增 `execution-plan`.

**临时施工区与输入**: 单次变更过程产物统一隔离在 `output_dir` (默认 `docs/changes/<feature-slug>/`, 跨节点共用, 无则 `null`), 避免污染长期资产; `inputs` 记所需内容与来源, `blocked_by` 管等待顺序, `artifacts` 记实际落盘产物.

## 验收终点

多会话须待其他必要工作全关闭, `unknown_seas` 已厘清且标准已确认后方可进入 `acceptance` (验证与验收边界遵守 `software-engineering-consensus` skill):
- **验收标准**: 实施或定稿前确认可观察标准, 走 `to-spec` 以 `PRODUCT.md` `## 验收标准` 与 `(审计)` 规则为准; 其余与我敲定标准及验证方式并落盘 `docs/changes/<feature-slug>/ACCEPTANCE.md` (未确认拟稿不算标准). 验证报告只作证据, 不改写判据.
- **呈交与确认 (HITL)**: 只呈交本轮已有实跑原件以保证结论绑定冻结版本, 缺证据, 版本不符或覆盖不足项标 `未验证`, 不临时补跑或补造. 以"验收标准 × 实跑结果 × 证据路径"摘要表呈交, 全绿支持一句话整包确认; 仅对 `失败`, `未验证` 或有风险项逐条裁决. 任一必验项未过或未获我确认前不交付 (多会话新增节点阻塞 `acceptance`).
- **交付与清理**: 获我确认后交付 (多会话记入 `close_summary` 并关闭 `acceptance`), 随后调用 `delete-docs` skill 清理 `docs/changes/<feature-slug>/` 临时产物并蒸馏长期资产, 长期只保留代码, 长期测试, 领域语言, ADR 与决策账本.

## 读写纪律

`ROADMAP.json` (`docs/changes/<feature-slug>/roadmap/ROADMAP.json`) 读写删一律经守门脚本 `<skill 目录>/scripts/roadmap.py` (`query` / `save` / `delete`, 见 [TEMPLATES.md](TEMPLATES.md)); 输出单行 JSON, 退出码 0/1.

## 调用模式

- **起航/制图**: 无 `ROADMAP.json` -> 走 [制图 Roadmap](reference/MAPPING.md) 完成前段对齐并在"描绘边界"后按规模分流.
- **多会话航行**: 已有 `ROADMAP.json` -> 走 [航行 Roadmap](reference/VOYAGE.md).
