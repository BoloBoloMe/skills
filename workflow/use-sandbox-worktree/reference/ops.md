# 容器操作与救场

排查 Podman, Git 桥, 防火墙, 本机直通或 `swt` 之外手工收敛时读本文件; 实际编排以 `scripts/swt.py` 为准.

## 底层机制速查

- **容器与端口**: `podman create` 映射 22 与 6080 (无认证风险见 [risks.md](risks.md)), 挂 `git-bridge`, 拼装的只读 `AGENTS.md`/`docs` 及可选 Maven 快照 (旧记录 `auth.json` 经 stdin 注入). 查端口 `podman port <容器>`, 查实例 `podman ps -a --filter label=sandbox-worktree.repo=<主仓>`.
- **Git 桥与守护**: 每个容器复用一个 `git daemon --enable=receive-pack --listen=127.0.0.1` + `socat` Unix socket 桥 (容器 9418 <-> 宿主 `git.sock`). 母体 `config.worktree` 配 `receive.hideRefs` 仅放行 `!refs/heads/<本对分支>` 且拒 `refs/replace`, 不配 `uploadpack.hideRefs` (读面开放). 单仓沿用母体目录服务路径. 指定子模块时, daemon 使用共同 base-path + `--strict-paths`, 只显式导出主仓与登记子模块母体的真实私有 gitdir, 不开 `--export-all`; Git 原生 updateInstead 仍更新对应母体. 不能把共同 base-path 当授权范围, 也不能用非严格的工作树目录前缀代替精确导出, 否则工作树内其他 Git 仓库可能被读写. 进程识别核对记录 PID/全部精确 export 路径, 不按 base-path 批量杀进程. 子模块清单保存在 runtime/STATE 的可选 `submodules` 中, 容器逐仓状态见 `containers[].submodules[].dirty`; 原单仓字段保留. 发现桥进程可用 `pgrep -f 'socat.*git-bridge/git.sock'`.
- **本机 Wayland 直通**: 挂宿主 Wayland socket (`/run/swt-wayland/wayland-0`, 不挂 X11, 禁 socat 中继防丢 SCM_RIGHTS). rootless 映射需宿主 socket 权限 `0777` (新 birth 权限不足先问我, 会话重启重置); 不通回退 `DISPLAY=:99` noVNC.
- **防火墙 (`net-firewall.py`)**: 规则注入目标容器 netns (`podman inspect` 的 `SandboxKey`) 自有表 `inet swt` (覆盖 forward/input/output, 容器停即失故每次 start 重注入). 另行授权手救场: `uv run python scripts/net-firewall.py show|remove|clear --netns <SandboxKey>` (手工 whitelist apply 须带 `--dns <容器 resolv.conf IP>`).

## 低开销取证与常见救场

- 找凭据沿配置定向查到即停 (扩至整个家目录先问), 禁回显密钥; 比较同分支待推提交先对两端完整 commit SHA; 截断命令输出时保留原命令退出码, 不因管道截断成功误判原命令成功.
- `exit 3` (`PARTIAL`) 按 stderr 唯一恢复路径重入.
- **残留 `uploadpack.hideRefs`**: 勿手改, 跑一次 `resume` 自愈收敛 (主仓级旧形态残留先报我处理).
- **母体 `config.worktree` 错误值**: 仅修正 `!refs/heads/<本对分支>` 或 `git -C <母体> config --worktree --unset-all <key>` 后重跑 `birth`; 禁向母体 `config.worktree` 手写其他配置.
- **孤儿 daemon**: 按母体目录精准清理 `pkill -f 'git daemon.*<母体目录路径>'`, 勿按 `base-path` 误杀他对.
- **显示栈失联**: `podman exec <容器> swt-vnc start`, 深度诊断 `uv run python scripts/swt.py display-check --name <容器>`.
