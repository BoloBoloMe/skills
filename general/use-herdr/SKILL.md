---
name: use-herdr
description: 查看或控制 Herdr 终端布局, 窗格与 agent 会话时使用.
---

# Herdr

操作当前会话及处理交互失败走下方入口; 仅需讲解或安装指导时读 https://herdr.dev/agent-guide.md (不授权执行会话控制).

## 公共约束

- 查看或控制前确认 `HERDR_ENV=1`, 否则报告不在 Herdr 窗格内并停止. 已装 CLI 的 `--help` 是语法权威; 裸 `herdr` 会启动或附着 TUI, 探索只用帮助命令.
- 目标用 `--current`, 显式 ID 或唯一存活 agent 名, 不依赖 UI 焦点; ID 与状态从 JSON 响应读取; 后台操作加 `--no-focus`.
- 用 `agent start` / `pane run` 前确认目标窗格空闲停在 shell 提示符; 依赖新特性前查 `herdr status`.
- server 错误在 stderr 返回 JSON (退出码 1), CLI 语法错退出码 2.

## 操作入口

| 触发条件 | 先读 |
| --- | --- |
| 定位/调整终端布局, 解释 ID 或管理 server 会话 | [layout.md](layout.md) |
| 创建 agent 会话 | [launch.md](launch.md) |
| 查看/驱动已有 agent 或处理交互失败 | [agent.md](agent.md) |
| 操作原始终端进程或输入输出 | [pane.md](pane.md) |
| 向 pi 提交任务或 pi 会话间通信 | [PI.md](PI.md) |
| 发现/操作远端目标或管理 SSH machine | [machine.md](machine.md) |
| Herdr 窗格内 Chromium 启动失败 | [browser.md](browser.md) |
