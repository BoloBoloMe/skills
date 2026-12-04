---
name: drive-execution
description: 编排多切片实施, 合并, 开发验证与代码评审返工, 不组织成品独立验证.
disable-model-invocation: true
---

# 多切片分派与执行

你的上下文窗口有限: 体量超出单会话的多切片变更, 由你担任 *总指挥* 分工推进, 避免记忆过载.
- **总指挥 (你)**: 维护调度进度, 亲自运行单行确定性 Git worktree/分支命令 (`git worktree add/remove/prune`, `git branch -d`), 派发子代理并汇总; 不亲自写业务代码或亲自做实现评审.
- **切片执行者**: 在各自独立工作树内按 issue 实施, 跑本切片验证并提交.
- **合并执行者**: 每轮前沿完成后在主仓库合并分支并运行受影响/全量测试套件 (隔离长测试日志, 避免撑爆总指挥上下文).
- **独立审核者**: 合并验证通过后按 `code-review` skill 独立评审.

工作树, 分支, 合并, 派工单, 汇报与 AFK 协议见 [reference/orchestration.md](reference/orchestration.md). 本 skill 到开发验证通过且评审收敛为止, 交出集成提交与开发证据; 成品独立验证由调用方另行安排, 不代我验收. 产物根目录按 `software-engineering-consensus` skill 确定 (`navigate` 用里程碑 `output_dir` 与 `inputs`).

## 准备步骤

先确认已获明确实施授权.
1. **核对权威输入与缺口**: 读取 `EXECUTION.md` 及其指向的 `PRODUCT.md`, `TECHNICAL.md` (含 `## 验证方案`), 按需调用 `domain-awareness` skill (上游已透传同交付单元权威文件路径与摘要且无冲突时免重探) 与 `verification-contract` skill. 缺 `EXECUTION.md` 则需先在独立会话调用 `to-execution` skill; 每个 issue 须具备明确 `验证契约与入口`.
2. **锁定评审起点**: 首次派工前确认本次评审起点 commit (我指定则解析为完整 SHA, 否则据提交历史核实, 核实不了停下报缺口), 写入 `EXECUTION.md` 的 `## 评审起点` 并由你直接提交, 返工评审沿用该起点.

完成标准: 权威输入与全部 issue 契约齐备, 评审起点已解析并提交; 有缺口即停下汇报.

## 执行循环

节点顺序不可跳过, 评审未收敛不收尾:
1. **建树并派发前沿**: 取当前依赖全部满足的前沿 issues, 由你直接按 [reference/orchestration.md](reference/orchestration.md) 创建工作树, 给每个切片派 1 名 *执行者* (`Integration 特例` 序列共用分支串行派工).
2. **实施与提交**: 执行者按 `验证契约与入口` 实施并实跑本切片验证, 将证据写入 `交付证据`, 在各自 `issue/<NN>` 分支提交 `feat: ISSUE-<NN>: <描述>`. 遇全局停止条件停下报缺口, 等价内部实现做法自行决定并记录依据.
3. **合并与验证**: 本轮前沿全完成后, 派 1 名 *合并执行者* 在主仓库逐个 `git merge --no-ff issue/<NN>` 并运行受影响检查 (全部集成后跑完整测试套件). 通过后勾选 `- [x] 已完成`, 由你直接执行安全清理 (`git worktree remove`, `git branch -d`, `git worktree prune`), 再取下一前沿.
4. **独立评审**: 全部切片合并且整体验证通过后, 按 `code-review` skill 门槛判定是否需加跑旧行为影响方向并在 `EXECUTION.md` `## 执行记录` 留痕, 显式传入评审起点, 产物根目录与判定结果调用 `code-review` skill.
5. **返工或收口**: 采纳评审明确缺陷拆为新 issues 回到第 1 步 (待裁决缺口停下交我拍板); 无阻塞后按 [reference/orchestration.md](reference/orchestration.md) 停止并汇报, 交出集成提交与开发证据.
