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
- `verification` (AFK): 按 [独立验证与返工](reference/VERIFICATION.md) 派非作者独立会话执行 `verify-change` skill (单切片直通车可由同一非作者会话合并跑 `code-review` + `verify-change`).
- `task` (AFK/HITL): 目的地要求的一次性操作 (如准备环境/数据, 采现状基线).
- `acceptance` (HITL): 唯一固定终点前验收节点, 制图时即创建, 依赖全部通往目的地的必要工作.

**典型航线 (按规模二选一)**:
- **单切片直通航线**: `spec -> implementation (单会话按契约闭环) -> verification (非作者合并跑 code-review + verify-change 实跑) -> acceptance`
- **多切片编排航线**: `spec -> execution-plan -> implementation (drive-execution) -> verification (verify-change) -> acceptance`

**输入与目录**: 每个节点记录 `inputs` (实际所需内容与可追溯来源) 与 `output_dir` (产物根目录; 同一交付单元跨里程碑共用根目录, 无独立目录写 `null`). `blocked_by` 只管等待顺序, `artifacts` 只记实际落盘产物. 领取时核实输入真实存在且有效.

## 验收终点

验收是我依据已确认标准与实跑证据决定是否接受交付; 任何代理检查, 规格确认或独立验证报告都不是验收. 仅当其他必要工作全关闭, `unknown_seas` 已厘清且验收标准已确认后才可领取 `acceptance`. 领取时按 [ACCEPTANCE-GUIDE.md](ACCEPTANCE-GUIDE.md) 逐项展示标准与证据并记录我的明确接受决定; 有必验项失败或证据缺失时不得关闭, 新增工作节点阻塞验收.

## 读写纪律

`ROADMAP.json` (`docs/changes/<feature-slug>/roadmap/ROADMAP.json`) 的读写删除一律经守门脚本 `<skill 目录>/scripts/roadmap.py` (`query` / `save` / `delete`, 详见 [TEMPLATES.md](TEMPLATES.md)); 脚本输出单行 JSON, 退出码 0 成功 / 1 失败.

## 展示服务

展示页常驻实例的运行时目录与端口由 `scripts/display_serve.sh` 固定管理 (`ensure` 拉起/复原, `status` 查看, `start`/`stop` 供演练):
- 展示目录与端口归展示实例专属: 其他会话不在该目录运行 `web_server.py start/stop`, 不占用展示端口.
- **收工不 stop 展示服务** (浏览器长期轮询依赖它); 实验与测试用独立 `NAVIGATE_WEB_RUNTIME_DIR` 与一次性端口.

## 调用模式

- **制图**: 无 `ROADMAP.json` -> 走 [制图 Roadmap](reference/MAPPING.md).
- **航行**: 已有 `ROADMAP.json` -> 走 [航行 Roadmap](reference/VOYAGE.md).

制图和航行永不同会话进行.
