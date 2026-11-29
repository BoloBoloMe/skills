---
name: code-review
description: 派独立审核者核对规格实现, 编码规范, 测试红线及按门槛纳入的旧行为影响.
disable-model-invocation: true
---

# 代码评审

开始前调用 `domain-awareness` skill 感知当前领域模型. 本 skill 对 `<基准点>...HEAD` 的变更派出独立上下文审核者:
- **Code & Spec Reviewer (必跑 1 名)**: 同场分节审查规格与验证证据, 编码规范与 Fowler 坏味道, 以及测试代码四条硬红线.
- **旧行为影响 Reviewer (按门槛加跑第 2 名)**: 当变更触碰共享接口, 数据格式或跨模块路径, 或含行为/结构改动时独立追查既有入口与旧行为破坏.

## 1. 确定基准点与来源

1. **基准点**: 使用我指定或调用方传入的 Git 引用 (缺失则问我), 解析并验证 `git rev-parse <基准点>`, 记录 `git diff <基准点>...HEAD` 与 `git log <基准点>..HEAD --oneline`; diff 为空即报错停止.
2. **权威规格**: 依次查找传入路径, commit 引用或 `docs/changes/<feature-slug>/` 下的 `PRODUCT.md`, `TECHNICAL.md`, `DECISIONS.md`, `EXECUTION.md` 与 `issues/` (无规格则问我, 确认无规格时注明 `no spec available`).
3. **编码规范与基线**: 收集仓库规范文档 (`AGENTS.md`, `CODING_STANDARDS.md`, `CONTRIBUTING.md` 及 lint/test 配置), 始终携带 [Fowler 坏味道基线](reference/fowler-baseline.md) (仓库规范优先; 坏味道只作启发式判断, 跳过工具链已强检项). 涉及测试或手动验证代码时附 [测试编写规范](../verification-contract/reference/tests.md).
4. **旧行为影响门槛**: 仅当全部改动均为非行为改动或纯验证, 且 diff 不触碰共享接口, 数据格式或跨模块路径时可免做 (免做理由记入 `EXECUTION.md` `## 执行记录` 并提交); 其余情况必跑并明确产物根目录 (产 `IMPACT-REVIEW.md`, 只作调查报告, 不新增产品判据).

## 2. 派发独立审核者

按 [reviewer 任务简述](reference/reviewer-briefs.md) 原样下发指令并附对应输入:

- **Code & Spec Reviewer 输入**: diff 命令与 commit 列表, 权威规格与 issue 验证契约/证据路径 (核对契约时读 `verification-contract` skill), 仓库规范列表, `reference/fowler-baseline.md` 全文, 及 `../verification-contract/reference/tests.md` (若涉及测试/验证代码). 若运行时无子代理可用, 可由父会话按同一契约执行.
- **旧行为影响 Reviewer 输入 (门槛触发时)**: diff 命令, commit 列表, 评审起点与当前提交, 产物根目录及已有 `IMPACT-REVIEW.md` (首轮注明无). 须由未参与实现与修复的独立审核者运行, 无人可派即报缺口, 不由作者补位.

## 3. 汇总与分流

按独立小节原样展示 `## Spec 与验证证据`, `## 代码规范与设计坏味道`, `## 测试代码红线核查`, `## 旧行为影响` (跳过或免做注明原因), 不跨节合并或重排发现; 末尾逐节列出发现总数与最严重问题或 `无`.

- **硬阻断项**: 规格缺失/实现错误, 违反仓库硬规范, 持久层使用 mock/stub/内存假实现替身, 同义反复断言, 违背项目既有测试栈, 手动验证代码混入默认测试集, 以及旧行为破坏.
- **分流**: 明确实现或测试缺陷交调用方拆返工 (修复后重跑评审并重判旧行为影响门槛); 需产品取舍的停下交我裁决. 报告须标明实际阅读的文件与 hunk, 未读不算已查; 评审不代替产品验收.

完成标准: 全部应跑方向已出独立结论与发现清单, 硬阻断项与待裁缺口已分流.
