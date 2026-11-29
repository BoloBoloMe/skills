# 终端布局与 server 会话

定位, 创建, 移动, 关闭布局及管理 server 会话前读取. 公开 ID 为不透明稳定句柄 (`w1`, `w1:t1`, `w1:p1`, 已关闭不复用; `pane move` 后取 `.result.move_result.pane.pane_id`).

## 上下文与创建

本机当前会话由 Herdr 注入 `$HERDR_WORKSPACE_ID` / `$HERDR_TAB_ID` / `$HERDR_PANE_ID` (远端先按 [machine.md](machine.md) 发现, 不沿用本机值). 用 `herdr workspace list` / `tab list` / `pane current --current` / `pane list` 查询; `workspace create`, `tab create`, `pane split` 响应直接返回后续 ID. `--trust-repository` 仅授权单次 Git 信任 (容器内可自授, 非容器须我已验证仓库).

**兄弟窗格**: 未指定拆分方向时先跑 `herdr pane layout --pane "$HERDR_PANE_ID"`, 宽窗格向右 (`right`), 窄/高窗格向下 (`down`), 显式保 cwd:
`herdr pane split --current --direction right --cwd "$PWD" --no-focus`

## 关闭与收尾

- 只关闭你创建的 workspace/tab/pane (`workspace close --group` 须整组均在授权内).
- 你创建的会话在任务完成且结果已取回/交付后**尽早关闭** (`herdr tab close <id>` / `herdr pane close <id>`), 避免空闲 tab 埋没活跃会话; 仅当我还需查阅或明确后续复用时保留 (拿不准先问我).
- 仅在我明确要求停 server 时运行 `herdr server stop`, 不 kill Herdr 主进程; 隔离实验用命名测试会话.
