---
name: navigate
description: 模糊目的地的领航流程, 对齐目的地, 绘制路线图, 逐个里程碑航行.
disable-model-invocation: true
---

# 领航

开始前调用 `domain-awareness` skill 感知当前领域模型. 领航分三段: 对齐目的地与完成边界 -> 绘制按阻塞关系组织的 Roadmap -> 逐个关闭 Milestone 并经我验收交付. 你不替我做产品决策, 验收通过前不得宣称正式交付.

## 未知海域与歧路

- **未知海域 (`unknown_seas`)**: 在边界内但尚无法精确表述为 Milestone 的模糊视图; 能说清问题就写成 Milestone (哪怕仍被阻塞), 说不清留进 `unknown_seas`, 不预切成小块.
- **歧路 (`off_course`)**: 边界外主动排除的工作 (`{what, reason}`), 发现里程碑落到边界外即关闭并记入 `off_course`, 不进已关闭决策.

## Milestone

每个 Milestone 非 HITL (须我在场来回拍板, 不得代答) 即 AFK (你独立驱动). 详情仅存于 `ROADMAP.json` 的 `milestones` 对象中; 已有合格产物直接复用, 不强制走满整条链.

**种类与分流 (完成标准遵循对应下游 skill)**:
- `research` (AFK): 独立探索工作目录外缺失的事实并产出分析文件 (内部事实就地查, 影响面调用 `blast-radius` skill).
- `demo` (HITL): 调用 `demo` skill 制作高保真演示材料辅助讨论, 产物与保留规则按 `demo` 与 `software-engineering-consensus` skill.
- `poc` (AFK): 独立做真实技术实验回答单一可行性结论; 写结论与实验依据入产物, 未证实默认保持未完成 (仅我裁决终止时关闭并移出验收依赖).
- `deliberate` (HITL): 调用 `deliberate` skill 盘问并固化决策 (默认决策类型).
- `spec` (HITL): 调用 `to-spec` skill 同场盘问产品, 技术与归组验证方案并交付 `PRODUCT.md` 与 `TECHNICAL.md`.
- `execution-plan` (AFK): 仅跨模块大变更或长时 AFK 任务使用, 调用 `to-execution` skill 交付 `EXECUTION.md` 与 `issues/`.
- `implementation` (AFK): 实施代码与配置. 单切片直通车由单会话按权威输入与 `verification-contract` skill 端到端闭环, 将开发证据落盘 `<output_dir>/DEV-EVIDENCE.md` 并在 `close_summary` 记下评审 `<基准点>` 与目标提交; 多切片编排档调用 `drive-execution` skill 完成实施, 合并, 开发验证与评审收敛.
- `verification` (AFK): 按 [独立验证与返工](reference/VERIFICATION.md) 派非作者独立会话执行.
- `task` (AFK/HITL): 目的地要求的一次性操作 (如准备环境/数据, 采现状基线).
- `acceptance` (HITL): 唯一固定终点前验收节点, 制图时即创建, 依赖全部通往目的地的必要工作.

**典型航线**: 单切片直通 `spec -> implementation -> verification -> acceptance`; 多切片编排在 `spec` 后增 `execution-plan`.

**输入与目录**: `output_dir` 默认 `docs/changes/<feature-slug>/`, 同一交付单元跨里程碑共用根目录 (无独立目录写 `null`); `inputs` 记实际所需内容与可追溯来源, `blocked_by` 只管等待顺序, `artifacts` 只记实际落盘产物.

## 验收终点

验收是我依据已确认标准与实跑证据决定是否接受交付; 任何代理检查, 规格确认或独立验证报告都不是验收. 仅当其他必要工作全关闭, `unknown_seas` 已厘清且验收标准已确认后才可领取 `acceptance`:
- **验收标准**: 实施或产物定稿前须确认可观察标准 — 走 `to-spec` 以已确认 `PRODUCT.md` `## 验收标准` 与 `(审计)` 规则为准; 不走 `to-spec` 则与我逐项确认并落盘 `docs/changes/<feature-slug>/ACCEPTANCE.md` (未经我确认的拟稿不算标准). 验证报告只作证据, 不改写产品判据.
- **呈交材料 (我可离场)**: 只呈交本轮已产出的可复查证据与对应标准清单, 不临时补跑或造证据; 缺证据, 版本不符或覆盖不足项标 `未验证` 并交我决定是否新增工作节点阻塞验收.
- **逐项确认 (我必须在场)**: 逐项展示标准, 实跑结果与原件证据并记录我的明确接受决定. 任一必验项失败, 未验证或未获我明确确认前不得关闭, 新增工作节点阻塞验收; 全部通过且获我确认后, 将决定与验收报告路径写入 `close_summary` 并关闭节点正式交付.

## 读写纪律

`ROADMAP.json` (`docs/changes/<feature-slug>/roadmap/ROADMAP.json`) 的读写删除一律经守门脚本 `<skill 目录>/scripts/roadmap.py` (`query` / `save` / `delete`, 详见 [TEMPLATES.md](TEMPLATES.md)); 脚本输出单行 JSON, 退出码 0 成功 / 1 失败.

## 调用模式

- **制图**: 无 `ROADMAP.json` -> 走 [制图 Roadmap](reference/MAPPING.md).
- **航行**: 已有 `ROADMAP.json` -> 走 [航行 Roadmap](reference/VOYAGE.md).
