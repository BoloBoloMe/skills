# 独立验证与返工

navigate 的 `verification` 节点派工与分流规则; 实跑与复验细则见 `verify-change` skill.

1. **核实交接.** 从 `inputs` 核实目标项目, 完整目标提交 (实施收敛后的固定提交, 工作区干净) 与当前已确认权威输入 (默认 `PRODUCT.md` + `TECHNICAL.md` `## 验证方案`), 以 `output_dir` 为产物根目录; 单切片直通车另须核实**评审 `<基准点>`**与作者开发证据 (`<output_dir>/DEV-EVIDENCE.md`). 材料不全或工作区脏即停下报缺口.
2. **派发非作者独立会话.** 启动未参与实现与修复的独立会话调用 `verify-change` skill (复验按 [REVERIFY.md](../../verify-change/REVERIFY.md)).
   - **多切片编排档**: 只给目标提交, 权威输入路径与产物根目录, 不传实现对话或作者自证材料.
   - **单切片直通车**: 将 `<评审基准点>`, 目标提交, 权威输入, 产物根目录与 `DEV-EVIDENCE.md` 传给该非作者独立会话, 由其直接顺序执行 `code-review` skill (评审报告与 `IMPACT-REVIEW.md` 仅落盘本轮证据/产物目录, **不提交**, 保持 `HEAD` 不变) 与 `verify-change` skill 实跑取证 (无需再套娃派子会话).
   无可用非作者即报受阻, 不回退自验.
3. **分流发现.** 实现缺陷新建 `implementation` 节点交开发流程修复; 环境, 权限或标准缺口按需建 `task`, `deliberate` 或 `spec` 节点 (尚不明朗交我裁决). 新增节点共用同交付单元 `output_dir` 并阻塞 `acceptance`.
4. **安排复验与收口.** 有修复或补缺口时新建 `verification` 节点依赖原验证与新工作并阻塞 `acceptance` (不反向成环). 原验证报告与原件入 `artifacts`, `close_summary` 如实记结论与后续节点后关闭原节点 (报告含失败或未验证不代表达标, 仍由后续节点阻塞验收).
