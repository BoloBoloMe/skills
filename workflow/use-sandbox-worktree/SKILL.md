---
name: use-sandbox-worktree
description: 管理宿主 worktree 与 sandbox 容器绑定对的生命周期与接入.
disable-model-invocation: true
---

# 宿主机与 sandbox 容器对管理

管理宿主 Git worktree (母体) 与其克隆的 sandbox 容器绑定对. 容器只经本对 Git 桥快进推送母体分支 (读面开放主仓全部分支/标签, 不接触真远端, 落地有秒级延迟). 每母体至多一个未终结容器 (已停止也占额), 不同母体可并存. 你在宿主管生命周期与接入, 开发交容器内 pi; 母体仅作只读审阅/diff/不改跟踪文件的试跑 (跟踪文件变脏会拒容器 push).

可在 birth 重复指定 `--submodule <仓内路径> <已准备的宿主母体目录>`, 把主仓直接登记的子模块接入同一个容器/daemon/Git 桥. 不递归发现, 不接入并排独立仓库; 每个子模块使用其母体当前分支的最新提交, 不要求与主仓同名. 父仓 gitlink 不同时由开发者确认提交, 创建时不改宿主父仓记录. 所有登记母体均独占, status/resume/terminate 逐仓核对; 任一仓未提交/未推回/无法检查都阻止直接终结. 详见 [birth.md](reference/birth.md).

## 调用与返回码

面向 Linux 宿主 (rootless Podman/pasta, nftables, Git, Herdr). 脚本相对本 skill 目录解析, 用 `uv run python` 调用 (带 `--repo <主仓>` 防误指 skill 仓; 参数见 `--help`). `--branch` 填分支原文, 母体目录按 `use-worktree` skill 规则确定. 记录根默认 `~/.agents/sandbox-worktree/` (含凭据, 保持私有, 禁回显密钥). 与现场冲突时保留现场并报告, 不绕过脚本检查.

`birth`/`resume`/`status`/`terminate` 非交互统一返回码 (`STATE {...}` 行取 JSON, stderr 看 `FAIL`/`PARTIAL`/`ENV`):
- `0`: 按实际输出核对结果 (含幂等无变化).
- `1`: 逐字转述 `DECIDE <id> <kind> <问题> 选项: <flag>`, 暂停等我答复再带所选 flag 重跑 (收据绑定当时状态, 不代答).
- `2`: 报告输入或前置缺口; `3`: 按 stderr 的 `PARTIAL` 指引重入救场; `4`: 报告环境不支持.

## 盘点与操作分流

先只读盘点: `uv run python scripts/swt.py status --repo <主仓>`, 从 `STATE.mothers[]` 定位目标母体/容器 (多对不明先问), 按实际状态分流:
- 未完成 `network-change` -> 先按 [network.md](reference/network.md) 恢复 (明确终结原目标仍走 `terminate`); `retired` -> 仅能 `terminate`; `birth` 初始化未完成 -> 重跑同一 `birth`; 健康运行 -> 直接复用; 运行中 `config.swt-form=false` -> 按 [ops.md](reference/ops.md) 排查 (残留 `uploadpack.hideRefs` 经 `resume` 自愈); 容器停止或桥/规则异常 -> `resume`; 无记录/idle -> `birth` (有容器无记录先报告).

- **新建/补完 birth**: 必读 [birth.md](reference/birth.md), 完成母体, 网络, 镜像与模板确认后创建, 随后交付. 全新 birth (无固定创建记录) 要求镜像带 agy 支持标记, 否则拒绝 (Q8 例外: 改造前已固定快照的未完成 birth 按原镜像/配置补完, 不强制 agy); agy 凭据副本注入规则见 [agent-templates.md](reference/agent-templates.md).
- **恢复 resume**: `uv run python scripts/swt.py resume --repo <主仓> --name <容器名>` (先转述 DECIDE 再 `--confirm`). 按固定快照核对配置/网关/Herdr/显示 (不重装或换 Key; 显示失败降级终端), 随后交付.
- **网络维护 network**: 必读 [network.md](reference/network.md); 项目复用清单 `<records-root>/<slug>/network-allow.conf` 仅作手工展开参考.
- **终结 terminate**: `uv run python scripts/swt.py terminate --repo <主仓> --name <容器名>`. 未提交改动/未落母体提交/无法检查均按脏处理 (转述 DECIDE 确认 agent 已停手且同意强拆才 `--force`); 只清目标容器及其规则/Herdr/SSH/凭据/快照 (最后容器终结才收 daemon), 母体留存交 `use-worktree` skill 决定.
- **agy 凭据更新**: `uv run python scripts/swt.py agy-auth-update --repo <主仓> --name <容器名>` (先转述 DECIDE 再 `--confirm`). 只更新指定且已支持 agy (镜像带 agy 支持标记) 的容器登录凭据副本; 目标须完整 ID/仓库/母体/记录/能力绑定吻合, 容器运行且 agy 已退出; 不批量, 不给旧容器补装, 不自动启动停止中的容器, 失败保留原副本.

## 交付与按需参考

- 交付任何运行中容器入口前**必读** [delivery.md](reference/delivery.md); 已知任务开工或条件变化前**必读** [task-conditions.md](reference/task-conditions.md).
- 登录/委派/排查 Web 与显示: [living.md](reference/living.md); headed 退 86 或收到拉窗信: [pull-window.md](reference/pull-window.md).
- 底层机制与手工救场: [ops.md](reference/ops.md); 错误码查阅: [errors.md](reference/errors.md); 修改提示词/配置与同步边界: [maintenance.md](reference/maintenance.md).
