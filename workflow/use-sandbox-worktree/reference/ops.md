# 操作排查

正常操作走 `scripts/swt.py`. 人工修复先查明对象和影响, 经我另行授权再动手. 凭据只查配置指向的位置, 报告位置和状态即可, 扩搜家目录先问我. 截断输出时保留原命令退出码.

## 绑定与 Git

- 用 `podman ps -a --filter label=sandbox-worktree.repo=<主仓>` 和 `podman port <容器名>` 核对实例与实际入口. 挂载和镜像更新范围见 [分发边界](maintenance.md#分发边界).
- 比较宿主与容器同分支完整 SHA. daemon 只听宿主回环, 经 socat 和 Unix socket 向容器提供本地 Git 桥. 单仓导出母体目录. 有子模块时以 `--strict-paths` 精确导出登记母体的私有 gitdir. 共同 base-path 不是授权范围, 目录前缀或 `--export-all` 可能暴露嵌套仓库.
- 孤儿 daemon 或桥进程须用记录 PID, 当前命令行和全部精确导出路径确认归属. 不能凭目录子串批量杀进程.
- `config.swt-form=false` 时按 `swt.py` 的 `expected_repo_config/expected_pair_config` 分别核对仓级与母体配置. 主仓或主母体由工具遗留的 `uploadpack.hideRefs` 可经旧流程 resume 修复. 固定模板遇旧形态冲突时先报告. [子模块](submodules.md) 已有该键时始终拒绝自动修改. 来源不明或已有异值时向我说明拟改内容及受影响母体, 不批量 unset.

## 网络与显示

- 日常放行或恢复读 [网络维护](network.md). 只有另获授权手工修复时才用 `uv run python <skill目录>/scripts/net-firewall.py`. 参数查 `--help`. 表 `inet swt` 必须属于当前目标, 白名单取容器实际解析器.
- 显示诊断用 `uv run python <skill目录>/scripts/swt.py display-check --repo <主仓> --name <容器名>`. 退出 0 表示全过, 1 表示有检查未过, 2 表示传输失败. 先按 resume 恢复, 手工控制用 `podman exec <容器名> swt-vnc start|stop|status`.
- Wayland 直挂宿主 socket, 不挂 X11. 权限不足先问我, 不用 socat 中继: 它会丢失 Wayland 文件描述符, 见仓库 `docs/changes/use-sandbox-worktree/DECISIONS.md` 的 F019. 不通时按 [窗口直飞](pull-window.md) 选退路.

完成标准: 证据和修复只涉及目标, 用原失败检查复查. 归属不明或仍有残留时报告未完成及下一步.
