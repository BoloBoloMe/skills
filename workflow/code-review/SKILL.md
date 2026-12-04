---
name: code-review
description: 派独立审核者核对规格实现, 编码规范, 测试红线及按门槛纳入的旧行为影响.
disable-model-invocation: true
---

# 代码评审

开始前调用 `domain-awareness` skill 感知当前领域模型 (上游已透传同交付单元权威文件路径与摘要且无新增领域文档时免重探; 若现行代码或 diff 与摘要冲突, 必须重查原件). 本 skill 对 `<基准点>...HEAD` 的变更执行独立上下文评审:
- **Code & Spec Reviewer (必跑 1 名)**: 同场分节审查规格与验证证据, 编码规范与 Fowler 坏味道, 以及测试代码红线.
- **旧行为影响 Reviewer (按门槛加跑第 2 名)**: 当变更触碰共享接口, 数据格式或跨模块路径, 或含行为/结构改动时独立追查既有入口与旧行为破坏.

## 1. 确定基准点与来源

1. **基准点**: 使用我指定或调用方传入的 Git 引用 (缺失则问我), 解析并验证 `git rev-parse <基准点>`, 记录 `git diff <基准点>...HEAD` 与 `git log <基准点>..HEAD --oneline`; diff 为空即报错停止.
2. **权威规格与开发证据**: 依次查找传入路径, commit 引用或 `docs/changes/<feature-slug>/` 下的 `PRODUCT.md`, `TECHNICAL.md`, `DECISIONS.md`, 以及多切片的 `EXECUTION.md`/`issues/` 或单切片直通车的 `DEV-EVIDENCE.md` (无规格则问我, 确认无规格时注明 `no spec available`).
3. **编码规范与基线**: 收集仓库规范文档 (`AGENTS.md`, `CODING_STANDARDS.md`, `CONTRIBUTING.md` 及 lint/test 配置), 始终携带 [Fowler 坏味道基线](reference/fowler-baseline.md) (仓库规范优先; 坏味道只作启发式判断, 跳过工具链已强检项). 涉及测试或 PoC 代码时附 [测试编写规范](../verification-contract/reference/tests.md).
4. **旧行为影响门槛**: 仅当全部改动均为非行为改动或纯验证, 且 diff 不触碰共享接口, 数据格式或跨模块路径时可免做; 其余情况必跑并明确产物根目录或本轮证据目录 (产 `IMPACT-REVIEW.md`, 只作调查报告, 不新增产品判据).
   - **落盘与不改提交纪律**: 多切片编排档可将免做理由记入 `EXECUTION.md` `## 执行记录` 并提交; **单切片直通车或与 `verify-change` 同场评审时, 免做理由, 评审报告与 `IMPACT-REVIEW.md` 一律只写入产物根目录或本轮隔离证据目录, 严禁做 `git commit`**, 确保目标代码 `HEAD` 保持固定不变.

## 2. 执行独立评审

按 [reviewer 任务简述](reference/reviewer-briefs.md) 下发指令并附对应输入 (diff 命令, commit 列表, 规格与开发证据路径, 仓库规范列表, `reference/fowler-baseline.md` 全文, 及涉及测试或 PoC 代码时的 `../verification-contract/reference/tests.md`; 触发旧行为影响时另附评审起点, 当前提交与已有 `IMPACT-REVIEW.md`):

- 常规由总指挥/作者会话派发未参与实现与修复的独立审核者子会话 (旧行为影响严禁由作者补位, 无人可派即报缺口).
- **非作者会话直跑免套娃**: 若当前调用会话本身已是未参与本次实现与修复的非作者独立会话 (例如单切片直通车合并执行 `code-review` + `verify-change`), 可按同一契约直接执行上述分节评审与旧行为影响核查, 无需再套娃派子代理.

## 3. 汇总与分流

按独立小节原样展示 `## Spec 与验证证据`, `## 代码规范与设计坏味道`, `## 测试代码红线核查`, `## 旧行为影响` (跳过或免做注明原因), 不跨节合并或重排发现; 末尾逐节列出发现总数与最严重问题或 `无`.

- **硬阻断项**: 规格缺失/实现错误, 违反仓库硬规范, 持久层或受控基础设施使用 mock/stub, 引入内存 Fake 但未同时具备对应持久层的真实 DB/存储 `*IntegrationTest` 覆盖 (或拿 Fake 声称持久化已验证), Mock 内部协作者或测私有方法/调用次数, 同义反复断言, 违背项目既有测试栈, PoC 代码混入默认测试集, 明显归类错位或不命中长期测试准入门槛的低价值用例, 以及旧行为破坏.
- **分流**: 明确实现或测试缺陷交调用方拆返工 (修复后重跑评审并重判旧行为影响门槛); 需产品取舍的停下交我裁决. 报告须标明实际阅读的文件与 hunk, 未读不算已查; 评审不代替产品验收.

完成标准: 全部应跑方向已出独立结论与发现清单, 硬阻断项与待裁缺口已分流, 直通车评审期间未移动目标提交 `HEAD`.
