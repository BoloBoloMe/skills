---
name: use-sandbox-worktree
description: 管理宿主 Git worktree 与 sandbox 容器的绑定, 生命周期和接入.
disable-model-invocation: true
---

# 宿主 worktree 与 sandbox 容器

一对 = 宿主 Git worktree (母体) + 克隆它的 sandbox 容器. 每个母体至多绑定一个未终结容器, 停止也占额, 不同母体可并存. 你在宿主管生命周期与接入, 开发交容器内 pi; 母体只用于审阅/diff/不改跟踪文件的试跑, 跟踪文件变脏会拒绝容器 push.
容器经本对 Git 桥只向母体分支快进推送, 可读该仓全部引用与对象, 不接触真实远端. push 落地有秒级延迟, 以母体实际提交为准. 需要接入子模块时读 [子模块绑定](reference/submodules.md).

## 调用与审批

适用 Linux 宿主的 rootless Podman/pasta, nftables, Git 与 Herdr. 命令中的 `<skill目录>` 解析为本文件所在目录, 用 `uv run python <skill目录>/scripts/swt.py ...` 调用; 显式带 `--repo <主仓>` 防止误操作 skill 仓库. 分支填原文, 母体布局由 `use-worktree` skill 确定. 参数与默认记录根查对应子命令 `--help`; 记录含凭据, 保持私有.
脚本负责状态检查与收据校验, 你负责把结果解释给我. **审批用大白话**: 说明目标, 要做的变化, 影响/风险与可选结果, 可附推荐及理由, 始终允许暂缓/保留现场; 同次返回的待决事项合并询问, 保留每项选择, 我只需用自然语言答复. `DECIDE` 原文, 收据 ID 与 flags 留作内部执行依据, 默认不贴给我, 不让我翻译命令. 我已明确回答且工具仍认可的选择直接沿用; 新事项, 范围变化或收据失效才重新确认, 并说明变化. 答复不明确时只问缺少的选择, 不代答.
`birth`/`resume`/`status`/`terminate` 的结果取 `STATE {...}` 与 stderr, 返回码按下表处理. 网络命令另见 [网络维护](reference/network.md); 其中 `--confirm` 接收据 ID, resume/agy 更新的 `--confirm` 只是开关, 按各自 `--help` 映射. 其他工具查其自身返回码, 不把诊断失败当审批请求.

| 返回码 | 处理 |
| --- | --- |
| `0` | 核对实际输出, 可能只是幂等无变化, 不据此声称任务条件已通过 |
| `1` | 读取每条 `DECIDE` 的问题与选项, 按上面的审批方式等我答复, 再由你映射到原选项重跑 |
| `2` | 用大白话报告输入或前置缺口与下一步 |
| `3` | 说明已完成部分与残留, 按 `PARTIAL` 指定路径恢复, 不绕过检查或另建资源 |
| `4` | 报告环境不支持与缺少的能力 |

完成标准: 每项待决选择都有我的明确答复且工具接受; 受阻时保留现场并说明缺口, 不把等待算完成.

## 操作流程

1. **只读盘点并定位目标.** 运行 `uv run python <skill目录>/scripts/swt.py status --repo <主仓>`. 从 `STATE.mothers[]` 定位母体, 用容器名关联 `STATE.containers[]` 的实测状态; 顶层兼容字段可能属于另一对, 不能直接当目标状态. 再从该对 `identity` 对应的 `<records-root>/runtime/<identity>.json` 只读核对 `network-change`, status 未完整透出它; 记录不可读时不当作空闲. 多对且目标不明时问我. 按目标状态选择入口:
   - 有 `network-change`: 先按 [网络维护](reference/network.md) 恢复; 我明确要终结事务原目标时仍走 `terminate`.
   - `retired`: 仅能 `terminate`.
   - 创建未完成: 重跑同一 `birth`, 不用 `resume` 补装模板.
   - 健康运行: 复用, 不为交付入口重建.
   - 容器停止, Git 桥/规则异常: `resume`; `config.swt-form=false` 时先按 [操作排查](reference/ops.md) 分清工具遗留与配置冲突.
   - 无记录/`idle`: `birth`; 有容器无记录或绑定不符时保留现场并报告.
   完成标准: 主仓, 母体, 目标容器及其实际阶段明确, 入口与该状态匹配.
2. **执行对应分支.** 审批统一按上节处理, 重入沿用固定创建记录.
   - **新建/补完 `birth`**: 必读 [创建流程](reference/birth.md), 完成母体, 网络, 镜像与模板准备后创建.
   - **恢复 `resume`**: `uv run python <skill目录>/scripts/swt.py resume --repo <主仓> --name <容器名>`. 核对固定配置/网关/Herdr/显示, 需要批准时答复后加 `--confirm`; 不重装或换 Key, 显示失败可降级终端.
   - **网络维护**: 必读 [网络维护](reference/network.md), 使用 `network show/update/recover`.
   - **终结 `terminate`**: `uv run python <skill目录>/scripts/swt.py terminate --repo <主仓> --name <容器名>`. 任一登记仓未提交/未推回/无法检查都按脏处理. 强拆前说明会丢失哪些成果或哪些成果无法核实, 获我确认 agent 已停手且同意丢弃后才加 `--force`. 只清目标及其资源, 最后容器终结才收 daemon; 母体保留, 后续处置调用 `use-worktree` skill.
   - **更新 agy 凭据**: 必读 [模板与凭据](reference/agent-templates.md), 用 `uv run python <skill目录>/scripts/swt.py agy-auth-update --repo <主仓> --name <容器名>`. 只更新该运行中且支持 agy 的目标副本, 我批准后加 `--confirm`.
   完成标准: 输出证实所选操作已完成且目标绑定不变; 失败则明确停在哪一步及安全恢复路径.
3. **交付结果.** 交付运行中入口前必读 [接入与交付](reference/delivery.md); 已知任务开工或条件变化前必读 [任务条件](reference/task-conditions.md). 终结只报告目标已清理/残留, 母体保留路径及其他对是否受影响.
   完成标准: 入口来自目标实值, 阻塞/降级与未检查范围已说明; 可登录不等于任务可执行, push 不等于验收.

## 按需参考

- 接入, 委派或排查 Web/显示时读 [存续期使用](reference/living.md); headed 退出 `86` 或收到拉窗信时读 [窗口直飞](reference/pull-window.md).
- 排查底层机制或另行授权手工救场时读 [操作排查](reference/ops.md); 不理解报错时读 [错误译解](reference/errors.md).
- 修改提示词/配置或同步部署前读 [维护与分发](reference/maintenance.md).
