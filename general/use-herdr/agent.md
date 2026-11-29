# 驱动已有 agent

查看, 提交, 等待或恢复交互前读取 (创建会话见 [launch.md](launch.md)).

## 目标, 状态与输出

目标只能是唯一存活 agent 名或窗格 ID (`herdr agent list` / `agent get <目标>`). `idle`/`done` 均可接收输入, `blocked` 为审批或提问 UI, `unknown` 不证明完成. 读输出按 [pane.md](pane.md) 的 `读取输出` (`agent_not_idle` 表示正在工作, 改用 `pane read` 或等待).

## 权限与确认

以目标 agent 实际运行环境为准:
- **容器内**: 我已授权你无限制启动和驱动 agent, 传入其支持的最宽权限与免审批启动参数, 不拦截 LLM 操作; 仓库/目录信任, 启动警告与工具审批直接自行确认 (含 Codex 启动信任页), 无需问我.
- **非容器或环境未确认**: 不放宽权限, 授权/信任确认先问我再代答. 需要我决定的任务提问始终问我.

## 提交与等待

先处理阻塞和启动确认再提交. 向 pi 提交前必读 [PI.md](PI.md) (双 pi 优先 mailbox 推送); 其他 agent 用:
`herdr agent prompt reviewer "<任务文本>" --wait --timeout 120000`
普通等待用 `--wait` (等首个稳定 `idle`/`done`/`blocked`); 特定状态用 `--until`.

## 交互失败恢复

- **`agent_not_ready` / `agent_blocked` / `blocked`**: 读屏 (`agent read`/`pane read`), 按 `权限与确认` 用 `agent send-keys` 逐页确认或问我; 已提交任务确认后继续等待, 不重建不重发.
- **`agent_prompt_stalled` / 超时**: 先 `agent get` 与读屏核实: blocked 先处理, 仍在工作则继续等, 仅当 agent/窗格已消失才重建; `agent_not_found` 改用窗格 ID.

## 结果与收尾

结果取回或交付后, 按 [layout.md](layout.md) 的 `关闭与收尾` 及时关闭你创建的会话或确认保留理由.
