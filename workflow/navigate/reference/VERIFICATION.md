# 独立验证与返工

navigate 的 `verification` 节点派工与分流规则; 实跑与复验细则见 `verify-change` skill.

1. **核实交接.** 从 `inputs` 核实目标项目, 目标提交与已确认权威输入 (默认 `PRODUCT.md` + `TECHNICAL.md` `## 验证方案`, 或已确认 `ACCEPTANCE.md`), 以 `output_dir` 为产物根目录; 单切片另核**评审 `<基准点>`**与 `<output_dir>/DEV-EVIDENCE.md`. 实施节点收口后若产生了仅改路线图/证据的 `doc:` 提交, 验证以收口后的当前 `HEAD` 作为目标提交 (确认其距代码提交无额外产品改动且工作区无未提交产品改动), 使下游版本一致性检查机械成立; 缺材料或工作区有未提交产品改动即停报缺口.
2. **派干净非作者会话.** 派未参与实现与修复的独立子会话执行以防自证 (复验绑定新提交并替换参与修复的会话, 见 [REVERIFY.md](../../verify-change/REVERIFY.md)); 无可用非作者即报受阻, 不自验. 完成后仅回传报告/证据路径与简短结论防主会话膨胀:
   - **多切片编排档**: 只给目标提交, 权威输入与产物根目录, 调用 `verify-change` skill, 不传实现对话或作者自证材料.
   - **单切片直通车**: 传入评审 `<基准点>`, 目标提交, 权威输入, 产物根目录与 `DEV-EVIDENCE.md`, 顺序调用 `code-review` skill (触碰共享接口, 数据格式或跨模块路径必跑旧行为影响评估; 报告与 `IMPACT-REVIEW.md` 仅落盘证据/产物目录, 不提交以保持 `HEAD` 不变) 与 `verify-change` skill 实跑取证 (免再套娃).
3. **分流发现.** 实现缺陷建 `implementation` 节点修复; 环境, 权限或标准缺口按需建 `task`, `deliberate` 或 `spec` 节点 (不明朗交我裁决). 新增节点阻塞 `acceptance`.
4. **复验与收口.** 有修复或补缺口时建新 `verification` 节点依赖原验证与新工作并阻塞 `acceptance` (不反向成环). 原报告与原件入 `artifacts`, `close_summary` 如实记结论与后续节点后关闭原节点 (含失败或未验证仍阻塞验收); 全绿且 `acceptance` 无余依赖时直转 `acceptance` 呈交态.
