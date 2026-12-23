# pi 会话收发信

pi 中启用收信或准备本会话投信身份时读本文件; 公共规则见 [SKILL.md](../SKILL.md).

## 收信与地址

1. **核对守护**: 新建/恢复/重载 pi 自动启取信守护; 委派/请求/交付前调 `mailbox_listen(action="status")` 核对 (`running=true` 且 `mailboxSessionId == piSessionId`), 未跑则 `mailbox_listen(action="start")` 重试, 禁用 bash 长轮询替代.
2. **交出独立地址**: 宿主与容器内每个 pi 会话均独立注册自身 `mailboxSessionId`, 对端 `send --to` 只用此 id (不从 Herdr 名/窗格/目录推算). 无他事时结束回复由来信唤醒; 队列多封时守护一次注入全部; pi 忙时来信排队, 处理完由守护自动续取下一批. 同一 pi id 开多窗口可能竞争取信, 仅不同 id 相互隔离.

## CLI 投信身份与容器注册

1. 调工具 `status` 取 `piSessionId`, 运行 `uv run python <脚本> ensure-session <piSessionId>` (幂等, 返回 JSON 中 `config` 路径).
2. 跑 `presence`/`send` 时设置 `MAILBOX_CONFIG=<该路径>` (优先于容器环境变量, 缺失/损坏即拒跑不退回共用身份). pi 内置 `/mail-send` 自动选本会话凭据, `/mail` 看总览, `/mail-listen` 管守护.
3. **容器注册**: birth 注入的 `SWT_MAILBOX_URL`/`SWT_SESSION_*` 仅作接线凭据, `ensure-session` 用它向宿主 `/mailbox/sessions/ensure` 注册独立 pi id (0600 凭据, terminate 级联注销). 脚本/serve/扩展须版本一致; 仅改显示逻辑时 `/mail-listen stop` + `start` 即生效. 排障见 [mailbox.md](mailbox.md), Herdr 协作见 `use-herdr` skill 的 `PI.md`.
