---
name: use-sandbox-worktree
description: 管理宿主母体与 sandbox 容器的绑定, 生命周期和接入.
disable-model-invocation: true
---

# 沙盒工作树

一个**沙盒工作树**是一个母体和它绑定的容器组成的整体, 也是本 skill 的管理单位. 副本从母体克隆, 只推回母体. 记录在 `<records-root>` 下, 生命周期由 `birth/resume/terminate` 管理.

- **宿主**: 运行 Podman 的 Linux 机器, 容器, 母体和 Git 桥都在上面.
- **主仓**: 宿主上带 `.git` 目录的仓库, 即 `--repo` 的值. 母体是它的 linked worktree, 共用对象库和分支, 母体上的提交在主仓即时可见. 一个主仓可挂多个母体.
- **母体**: 主仓的一个 linked worktree, 与一个容器一对一绑定. 容器只能 push 到这里. 子模块各有自己的母体.
- **副本**: 容器内从母体克隆的仓库, `origin` 指向 Git 桥而不是远端. 容器内 pi 在这里改代码, 只能快进推到母体分支.
- **远端**: 主仓 `origin` 指向的真正远端服务. 容器和 Git 桥都不接触它, 推远端由我在主仓另行操作.

容器内 headed 退出 `86` 或设备收到拉窗信, 直接读 [窗口直飞](reference/pull-window.md). 以下流程用于宿主.

你在宿主管理容器, 开发交给容器内 pi. 一份母体只能绑定一个未终结容器, 停止也占用. 母体只用于审阅, diff 和不改跟踪文件的试跑, 否则容器 push 可能被拒.
容器经本对 Git 桥读取登记仓的全部引用和对象, 只向母体分支快进推送, 不接触远端. 落地有延迟, 以母体实际提交为准, 不当作验收.

## 调用与审批

在 Linux 宿主使用 rootless Podman/pasta, nftables, Git 和 Herdr. 用 `uv run python <skill目录>/scripts/swt.py <子命令>`. `<skill目录>` 取本文件所在目录. 仓库操作显式传 `--repo <主仓>`, 分支用原文. 参数查对应 `--help`. `<records-root>` 取本次指定的记录根, 默认 `~/.agents/sandbox-worktree`. 记录含凭据, 只提取所需字段.

你执行命令, 我决定是否批准. 同次待决事项合并用大白话问: 目标, 改动, 影响和风险, 每项可选结果及暂缓保留现场的选择. 可附建议和理由. 我用自然语言答复, 你映射到脚本参数, 不让我翻译 `DECIDE`, 收据或命令. 有效答复直接沿用; 只追问不明确, 新增, 范围变化或收据失效的部分, 说明原因.

对 `birth/resume/status/terminate` 核对退出码, stderr 和 `STATE` 行, 后面可能还有入口. `network` 看 `NETWORK`. 其他命令按各自协议, 诊断失败不是审批请求.

| 退出码 | 下一步 |
|---|---|
| 0 | 核对实际变化和检查范围, 可能无需改动 |
| 1 | 逐条读 `DECIDE`, 等我明确答复再重跑. `resume --confirm` 是开关, 网络命令的 `--confirm` 要带收据 ID |
| 2 / 4 | 分别报告输入或前置缺口 / 环境缺少的能力, 给出下一步 |
| 3 | 按 `PARTIAL` 说明已做和残留, 保留现场按指示恢复. 不另建资源绕过检查 |

## 操作流程

1. **定位目标.** 只查跨仓清单用 `list`, 核对 `LIST.warnings` 和每项 `collection-errors` 后结束. 操作具体仓先跑 `status --repo <主仓>`. 按分支和路径找 `STATE.mothers[]`, 用其 `containers[].name` 关联 `STATE.containers[]` 实测状态. 顶层兼容字段可能属于另一对. 涉及子模块先读 [子模块绑定](reference/submodules.md).
   对已有绑定, 在 `<records-root>/runtime/<identity>.json` 只读检查是否存在 `network-change` 键, 即使值为空也算存在. 目标不明确先问我; 记录不可读, 有容器无记录或身份冲突时保留现场并报告.
   完成标准: 唯一确定主仓, 母体, 对应容器和阶段, 或确认目标尚无绑定.
2. **按请求选操作.** 只查状态就报告实测结果. 明确终结走终结分支, 不为拆除先启动容器. 其余从上往下匹配, 先排除未清事务再重试受阻操作.

   | 条件 | 操作 |
   |---|---|
   | `network-change` 存在 | 先按 [网络维护](reference/network.md) 核实事务, 暂停 `birth/resume/network update` |
   | `retired` | 只允许终结 |
   | 查改网络 | 按 [网络维护](reference/network.md) 执行 |
   | 已有待决项或 `PARTIAL` | 按原命令处理, 项目钩子失败先读 [项目接入](reference/project-access.md) |
   | 无绑定, `idle`, 创建中断或 `agent-template-failed` | 读 [创建流程](reference/birth.md). 补完重跑同一 `birth`, 不换模板或容器 |
   | `resume-*`, 已建容器停止, Git 桥或规则异常 | `resume --repo <主仓> --name <容器名>`. `config.swt-form=false` 先读 [操作排查](reference/ops.md). 核实模板配置, 网关, Herdr 和显示结果, 显示失败可降级到终端 |
   | 健康运行 | 直接复用. `status` 不执行项目钩子; 要核验恢复结果时用 `resume` |

   **终结**: `terminate --repo <主仓> --name <容器名>`. 任一登记仓未提交, 未推回或无法检查都按脏处理. 说明将丢失或无法核实的成果, 我确认 agent 已停手且同意丢弃后才加 `--force`. 只清目标资源, 最后一个容器终结才收回该对 daemon. 母体保留, 另行处置调用 `use-worktree` skill.
   完成标准: 命令结果证实目标操作成功. `stage=born` 可能早于交付检查, 不能抵消待决事项或失败. 钩子失败先核对残留, 修复后重试原操作.
3. **交付.** 提供运行中入口前读 [接入与交付](reference/delivery.md). 已有容器接新任务或条件变化时读 [任务条件](reference/task-conditions.md). 终结只报告目标清理结果, 残留, 保留的母体路径及其他绑定是否受影响.
   完成标准: 入口与目标实值一致, 阻塞, 降级和未检查范围分别说明. 可登录不等于能执行任务.

## 按需参考

- 委派或操作 Web/显示: [存续期使用](reference/living.md).
- 解释报错: [错误译解](reference/errors.md). 底层诊断或另获授权的手工修复: [操作排查](reference/ops.md).
- 配置或排查环境注入与钩子: [项目接入](reference/project-access.md). 修改提示词或同步部署: [维护与分发](reference/maintenance.md).
