---
name: to-execution
description: 将多切片或长时任务的 Product/Technical Spec 拆成 Execution Spec 与垂直切片 issues.
disable-model-invocation: true
---

# 拆分可执行 issue

本 skill 只交付执行拆分, 不启动编码.

## 1. 核对权威输入与领域上下文

调用 `domain` skill (只读感知; 上游已透传同交付单元权威文件路径与摘要且无冲突时免重探) 与 `verification-contract` skill. 按产物根目录 (`software-engineering-consensus` skill 约定; `navigate` 用里程碑 `output_dir` 与 `inputs`) 读取已确认的 `PRODUCT.md` 与 `TECHNICAL.md` (含 `## 验证方案`). 缺任一份先交回 `to-spec` skill; 必须遵守的约束冲突或需新增/改变决策时交回 `deliberate` skill. 标 `可调整` 的内部做法只作参考, 不升级为执行硬要求.

## 2. 编写实施方案

在系统临时目录新建 `<system-temp-directory>/<project-name>/plans/<feature-slug>/PLAN-<YYYYMMDD-HHMMSS>.md`, 不入仓库: 方案只服务本次拆分出的 issue, 执行完毕即无用. 项目名与 feature-slug 隔离并行的需求, 时间戳隔离同一需求的多次拆分; 每次拆分都新建文件, 目标已存在则另取时间戳, 不覆写已有方案. 首行注明: 本方案仅供执行者参考, 不是权威输入或验收依据, 与 `PRODUCT.md`, `TECHNICAL.md`, `EXECUTION.md` 及 issue 冲突时以后者为准.

执行者通常推理较弱, 需要推理才能得出而你能查清或推演的问题在这里解决; 读一眼代码就清楚的不写, 不重抄规格. 按需展开, 不强制模板:

- **整体思路**: 从现状到目标的演进路径, 关键取舍与理由 (可引用 `意图N`).
- **具体做法**: 非显而易见的文件, 类, 方法, 修改步骤与可复用实现, 必要时给伪代码.
- **协作关系**: 实施顺序, 跨切片配合与中间状态.
- **注意事项**: 边界情况, 潜在影响, 容易走错的路及原因.
- **验证指导**: 推荐用例, 可参考的既有测试与具体验证做法.

issue 写交付什么, 边界与验证契约, 方案只写怎么做.

## 3. 按垂直切片拆分产物

由当前会话直接在产物根目录写出 `EXECUTION.md` 与 `issues/ISSUE-NN-<slug>.md` (按 [TEMPLATES.md](TEMPLATES.md), 从 `ISSUE-01` 连续编号, 只引用 `目标N`/`非目标N`/`规则N`/`验收N`/`决策N` 与固定节名, 不重抄规格正文):

- **tracer bullet 垂直切片**: 每个实施切片端到端走通, 能在全新上下文窗口独立交付, 并从真实入口独立验证与演示; 只有当前切片无法在保持边界和验证下推进时才拆预重构 issue. 宽重构例外见 [refactor-expand-contract.md](refactor-expand-contract.md).
- **阻塞边纪律**: 只写产品或接口前置结果依赖, 绝不把文件重叠写成阻塞边 (文件重叠写进`代码定位与边界增量`, 调度合并时协调).
- **验证承接**: 每个 `验收N`, `(审计)` `规则N` 与 `TECHNICAL.md` 的 `## 验证方案`/非功能要求/固定接口不变量均须落到具体 issue 的 `验证契约与入口`; 只验证不改成品的任务类型写 `纯验证`.

拆分完成后在方案各部分标注对应 `ISSUE-NN`, 并把方案绝对路径写入 `EXECUTION.md` 的 `实施方案` 行, 使每版拆分只指向自己的方案.

## 4. 机检与自检交付

运行纯标准库机检脚本 (`<skill 目录>` 指本 SKILL.md 所在目录):

```bash
uv run python <skill 目录>/check-exec.py <产物根目录>/EXECUTION.md <产物根目录>/PRODUCT.md
```

确认退出 0, 并逐项自检: (a) 全部必须遵守约束与验证要求完整承接, 无擅自加戏; (b) 每个切片在全新上下文有足够定位线索与可复跑验证入口; (c) 依赖图无环且路径可解析; (d) 实施方案不与必须遵守的约束及 issue 冲突. 修正影响下游执行的阻塞项后, 向我汇报产物路径 (含实施方案) 与检查结论 (不复述全文).

完成标准: `check-exec.py` 退出 0, 全部 `验收N` 与 `(审计)` `规则N` 均有承接, 依赖无环, 实施方案已标注 Issue 编号且路径已写入 `EXECUTION.md`, 路径与结论已交付.
