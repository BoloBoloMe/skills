---
Status: accepted
---

# 精简工作流与全仓 Skill 瘦身

随着工作流 skill 持续演进, 产物仪式, 重复审查轮次与跨文件冗余说明造成显著上下文负载与交付耗时. 我们决定在不削减 38 个 skill 目录与核心工程护栏的前提下, 对工作流链路与全仓文档执行架构级精简:

1. **验证方案并入规格**: 废止后期引入的独立 `VERIFICATION-PLAN.md` 与 `navigate` 的 `verification-plan` 里程碑; 归组验证方式与环境前提在 `to-spec` 同场盘问收尾时敲定并写入 `TECHNICAL.md` 的 `## 验证方案` (禁止重抄产品验收大表). `verify-change` 回归纯粹的成品实施后非作者独立实跑取证.
2. **产品验收去 Gherkin 化**: 废止 Gherkin 代码块, 删除 `GHERKIN.md`, `ac-draft.py` 及第三方依赖 `gherkin-official`; `PRODUCT.md` `## 验收标准` 改用纯中文结构化列表, 由纯标准库 `check-ac.py` 执行节序, 连续编号, 刺激结果, 审计隔离与 100% 反向覆盖机检.
3. **审查与质量门禁收敛**: `to-spec` 取消草稿转正与写前/写后双审查, 改为落笔正式稿并过机检后派 1 次独立子会话合并完成忠实对账, 反向查漏与反方挑刺; `code-review` 将 `Standards` 与 `Spec` 合并为 1 名 `Code & Spec Reviewer` 并接管测试代码四条硬红线 (持久层禁替身, 断言预期独立禁同义反复, 沿用项目测试栈, 手动验证隔离), 取消后期引入的终点强制"测试代码人工选样抽查"门禁.
4. **按规模双轨执行**: 增设单切片直通车 (单会话按契约端到端闭环并写 `DEV-EVIDENCE.md` -> 非作者独立会话直接顺序执行 `code-review` 不改提交 + `verify-change` 实跑取证 -> 我最终验收); 多切片大变更走 `to-execution` (免起草子代理, 直接落盘 5 节极简 issue 并过纯标准库 `check-exec.py`) 与 `drive-execution` (总指挥直接执行确定性 `git worktree`/`branch` 命令, 保留切片执行者, 合并+全量测试执行者与独立审核者).
5. **排障分档与展示出口统一**: `fix-bugs` 按规模分档, 局部简单 bug 允许先读代码构造变红检查并单会话闭环, 疑难排障手法与四角色拆分下沉至 `reference/hard-bugs.md`; `demo` 与 `teach` 统一调用 `present` skill 经同 uid 常驻服务交付已确认局域网 URL (`teach` 仅挂 `./public/<topic-slug>/` 隔离私人状态).

## 对既有 ADR 的局部替代关系

历史 ADR 原文保持不变, 本决策更新替代以下局部条款:
- [ADR 0020](0020-independent-product-acceptance.md): 保留非作者独立实跑验证与用户终点验收底线; 放宽"验收指挥者不亲自验收"的绝对限制, 当调用会话本身已是未参与实现的非作者独立会话 (如单切片直通车) 时允许其直接实跑取证免再套娃.
- [ADR 0022](0022-per-issue-verification-contract.md): 保留单 issue 验证契约与真实依赖要求; 简化 issue 模板为 5 节, 合并 `code-review` 的 `Spec` 与 `Standards` 轴为单名审核者, 并在单切片直通车中允许免拆 issue.
- [ADR 0023](0023-verification-only-workflow.md): 保留"只约束验证不约束做法"与外部可复跑入口; 澄清 `SAFETY.md` 默认只读仅约束验证/调查/实验场景 (不与正常编码冲突), 将测试代码四条硬红线收归 `code-review` 硬阻断核查.
- [ADR 0025](0025-shortest-delivery-path-end-to-end-loop.md): 保留尽早端到端闭环与 `fix-bugs` 统一五步链; 取代 `fix-bugs` 无论大小强制按"调度方+诊断者/修复者/复核者"拆分的条款, 改为按规模分档并下沉疑难手法, 同时增设单切片直通车省去多切片编排开销.
