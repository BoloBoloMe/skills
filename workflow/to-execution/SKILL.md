---
name: to-execution
description: 将多切片或长时任务的 Product/Technical Spec 拆成 Execution Spec 与垂直切片 issues.
disable-model-invocation: true
---

# 拆分可执行 issue

**规模分流门槛**: 当变更可在单会话内干净完成且无跨模块并发需求时, **无需调用本 skill**, 直接走单切片直通车 (单会话按权威输入与 `verification-contract` skill 端到端闭环留证 -> 非作者独立会话合并执行 `code-review` + `verify-change` 实跑取证 -> 我验收). 仅跨模块大变更或长时 AFK 任务才调用本 skill. 本 skill 只交付执行拆分, 不启动编码.

## 1. 核对权威输入与领域上下文

调用 `domain-awareness` skill (上游已透传同交付单元权威文件路径与摘要且无冲突时免重探) 与 `verification-contract` skill. 按产物根目录 (`software-engineering-consensus` skill 约定; `navigate` 用里程碑 `output_dir` 与 `inputs`) 读取已确认的 `PRODUCT.md` 与 `TECHNICAL.md` (含 `## 验证方案`). 缺任一份先交回 `to-spec` skill; 必须遵守的约束冲突或需新增/改变决策时交回 `deliberate` skill. 标 `可调整` 的内部做法只作参考, 不升级为执行硬要求.

## 2. 按垂直切片直接起草产物

由当前会话直接在产物根目录写出 `EXECUTION.md` 与 `issues/ISSUE-NN-<slug>.md` (按 [TEMPLATES.md](TEMPLATES.md), 从 `ISSUE-01` 连续编号, 只引用 `目标N`/`非目标N`/`规则N`/`验收N`/`决策N` 与固定节名, 不重抄规格正文):

- **tracer bullet 垂直切片**: 每个实施切片端到端走通, 能在全新上下文窗口独立交付, 并从真实入口独立验证与演示; 只有当前切片无法在保持边界和验证下推进时才拆预重构 issue. 宽重构例外见 [refactor-expand-contract.md](refactor-expand-contract.md).
- **阻塞边纪律**: 只写产品或接口前置结果依赖, 绝不把文件重叠写成阻塞边 (文件重叠写进`代码定位与边界增量`, 调度合并时协调).
- **验证承接**: 每个 `验收N`, `(审计)` `规则N` 与 `TECHNICAL.md` 的 `## 验证方案`/非功能要求/固定接口不变量均须落到具体 issue 的 `验证契约与入口`; 只验证不改成品的任务类型写 `纯验证`.

## 3. 机检与自检交付

运行纯标准库机检脚本 (`<skill 目录>` 指本 SKILL.md 所在目录):

```bash
uv run python <skill 目录>/check-exec.py <产物根目录>/EXECUTION.md <产物根目录>/PRODUCT.md
```

确认退出 0, 并逐项自检: (a) 全部必须遵守约束与验证要求完整承接, 无擅自加戏; (b) 每个切片在全新上下文有足够定位线索与可复跑验证入口; (c) 依赖图无环且路径可解析. 修正影响下游执行的阻塞项后, 向我汇报产物路径与检查结论 (不复述全文).

完成标准: `check-exec.py` 退出 0, 全部 `验收N` 与 `(审计)` `规则N` 均有承接, 依赖无环, 路径与结论已交付.
