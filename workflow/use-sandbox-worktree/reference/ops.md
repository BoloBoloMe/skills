# 容器操作与救场

排查 Podman/Git 桥/防火墙/显示, 或另行授权手工修复时读本文件. 正常生命周期仍走 `scripts/swt.py`, 命令中的 `<skill目录>` 以 [主文件](../SKILL.md) 为准; 现场冲突先说明影响并问我, 不拿手工操作绕过脚本保护.

## 底层机制

- **容器与端口**: `podman port <容器名>` 查实际映射, `podman ps -a --filter label=sandbox-worktree.repo=<主仓>` 查实例. 挂载包含 Git 桥, 只读指令/小抄, 宿主 skill 库与可选 Maven 快照; 镜像内 `.venv` 为可写卷种子, 与只读源码的更新边界不同, 见 [维护](maintenance.md).
- **Git 桥**: daemon 只听宿主回环, 经 `socat` Unix socket 桥供容器本地 9418 使用. 单仓导出母体目录; 有子模块时用共同 base-path 与 `--strict-paths`, 只精确导出全部登记母体的私有 gitdir, 不开 `--export-all`. 共同 base-path 不是授权范围, 工作树目录前缀也不能替代精确 gitdir, 否则可能导出嵌套仓库. 实验依据见仓库 `docs/changes/use-sandbox-worktree/DECISIONS.md` 的子模块精确导出决策.
- **Git 配置**: receive 保护与工作树更新行为由脚本核对. 对级写入限制在母体 `config.worktree`, 主仓共享配置另存; 读面不隐藏引用. 实际期望值查 `swt.py` 的 `expected_repo_config/expected_pair_config`, 不手写另一套配置.
- **Wayland 直通**: 直挂宿主 socket, 不挂 X11; socket 权限不足先问我. 不用 socat 中继, 它会丢 Wayland 所需的文件描述符, 真实失败见上述决策账本 F019. 不通退 noVNC.
- **防火墙**: 自有表 `inet swt` 写入目标当前 `SandboxKey`, stop/start 后需重注入. 普通网络维护走 [network](network.md); 另行授权手救场才用 `uv run python <skill目录>/scripts/net-firewall.py ...`, 参数查 `--help`, whitelist 必须取实际容器解析器.

## 取证与安全恢复

- 凭据沿配置定向查到即停, 扩至整个家目录先问, 报告只含位置/状态. 比较待推提交用两端同分支完整 SHA; 截断输出时保留原命令退出码, 不用过滤命令成功冒充原命令成功.
- `PARTIAL` 按 stderr 的恢复路径重入; 先用大白话说明剩余问题与下一步, 无需让我读命令原文.
- **遗留读隐藏**: 主仓或主母体的工具遗留 `uploadpack.hideRefs` 可经 resume 收敛; 新模板与主仓旧形态冲突时脚本可能拒绝, 先报告. 子模块已有该键始终先拒绝, 见 [子模块绑定](submodules.md), 不套用主仓自愈规则.
- **配置异值**: 先确认配置来源与作用范围, 展示拟修改内容及受影响母体, 获我批准后才人工修复并重跑; 不直接 unset 全部键或覆盖未知设置.
- **孤儿 daemon/桥**: 用记录的 PID, 当前命令行与全部精确导出路径核对归属; 不用目录子串/base-path 的 `pkill -f` 批量杀进程. 无法唯一归属就保留并报告.
- **显示失联**: 正常恢复用 resume; 深度诊断 `uv run python <skill目录>/scripts/swt.py display-check --repo <主仓> --name <容器名>`, 返回码 `0` 全过/`1` 有检查未过/`2` 传输失败, 不是 DECIDE. 需要手动启动时用 `podman exec <容器名> swt-vnc start`.

完成标准: 取证与修复只触及已核实目标, 原始退出码保留, 结果有实际复查; 未唯一归属或仍有残留时明确报未完成.
