# 信箱配置与排障

首次配置非 pi 端点, 管理服务/邻居或排查通信失败时读本文件. 日常收发见 [SKILL.md](../SKILL.md); pi 会话身份见 [pi.md](pi.md); 展示页见 [web.md](web.md); 拉窗见 [pull-window.md](pull-window.md). `<脚本>` 同主文件.

## 服务, 凭据与非 pi 收信

单文件标准库脚本, 参数见 `--help`, 不另写签名或取信实现. 默认数据在 `~/.agents/mailbox/` (凭据 0600, 目录 0700, 禁公开粘贴 token/密钥). 显式 `MAILBOX_CONFIG` 优先且失败不回退容器身份.
- **本机服务**: `uv run python <脚本> serve` 前台运行; 首次注册 `<hostname>-host` 机器端点 (非 pi 会话).
- **设备端点**: 服务端 `register-session <id>` 注册后安全交付凭据, 设备用 `config set server/session/signing_key/response_key` 从 stdin 写入并用 `status` 核实.
- **容器接线**: 调用 `use-sandbox-worktree` skill 管理 birth/terminate 接线 (`SWT_MAILBOX_URL`/`SWT_SESSION_*` 仅供容器内 pi 注册各自独立 id, terminate 级联注销).
- **非 pi 手动收信**: `uv run python <脚本>` 缺省长轮询, 一次取走服务端当前队列全部来信; 下次调用自动 ack 上一批 (`--timeout`/`--count` 见帮助). pi 用守护分支, 不搬阻塞循环.

## 排障顺序与回执边界

按顺序排查: 核对 session/配置 -> `status` 查可达 -> `presence` 查在线 -> 查邻居/滞留与 stderr 日志 (`forward-failed`, `address-updated`, `address-update-rejected`, `letter-expired`). 保留信件 id 追踪, 遇接口不匹配先核对脚本/serve/pi 扩展版本一致 (重启 serve 会丢内存中的信, 先说明影响).

| 观测 | 能证明什么 |
| --- | --- |
| `send` 返回入队/转发/暂存 | 该跳已受理, 不保证最终送达 |
| 送达回执 / 已读回执 / 失败回执 | 入队 / 取信端已 ack (非验收) / TTL 到期丢弃 |

回执边界为 **收到 = 确定发生, 缺席 = 未知**. 信件/租约/滞留全在内存, serve 重启即丢且**失败回执发不出**; 任务完成仍以业务反馈与查验为准.

## 跨机连通与邻居

跨机由信箱服务按共享密钥互认转发 (admin 口仅听 loopback). **单机取远端信**可用 SSH 本地转发; **信箱互建邻居**: 每个投信方向都需可达的邻居地址 (单向通不等于双向通). 无直达路由时由能连对端 SSH 的一方建反向转发, 把对端空闲端口接回本端信箱并将邻居指向隧道落点:

```text
ssh -N -R <对端隧道端口>:127.0.0.1:<本端实际信箱端口> <对端 SSH 目标>
```

在落点端配置目录 `tunnels/` 留标记文件 (记发起 session, 端口, 时间, 撤除时删除); `<对端隧道端口>` 须取合法空闲值并避开本机信箱扫描段 (`38417-38426`); 长期隧道核对 SSH `ClientAliveInterval`/`ClientAliveCountMax` 回收残余监听. 邻居持久存于 DB (`neighbors.json` 仅启动导入, 永久删除需同步删文件); 换址同步核对防火墙许可与邻居地址再补投滞留信. 同网段用 `join-fleet <SSH目标>` 同步 fleet key. 拉窗设备前提与兼容见 [pull-window.md](pull-window.md).

## 管理接口与协议边界

优先用 CLI (`discover`/`register-session`/`ensure-session`/`revoke-session`); 无 CLI 覆盖时持 `X-Admin-Token` 调 `/admin/neighbors`, `/admin/pending` (`retry`/`drop`), `/admin/sessions`, `/admin/presence`, `/admin/whitelist`. 容器注册 pi 走信箱口 `POST /mailbox/sessions/ensure` (接线密钥验签, 不开 admin 口, 父注销级联注销子). `exec` 仅指令集内直批, 集外降级标记 `downgraded` 按 `request` 核实; `swt.pull-window` 规则单源于 [pull-window.md](pull-window.md).
