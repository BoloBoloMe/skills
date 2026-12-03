# 接入信息与交付

birth/resume 成功或交付健康容器入口前必读. 只用本次目标容器实际 STATE 与脚本输出, 缺项紧跟原因, 不自动开页, 不整段粘贴 STATE JSON.

## 1. 宿主会话持续取信

交付前调用 `mailbox` skill 用 `mailbox_listen(action="start")` 开启/复用当前宿主会话取信, 核对 `mailboxSessionId` 等于当前会话且 `running=true` (交付后保留守护, 不停其他会话; 不可用则如实报未监听). 将其与容器记录/提示词/`identity.md` 中的原回信目标 (`birth` 创建者 `PI_SESSION_ID`, resume 不改投) 对照汇报, 不同则说明仍回原会话.

## 2. 分区交付格式 (命令独立代码块, URL 独立成行)

1. **概况**: 容器名, 分支, 母体路径, 基础通道状态; 最前单列需我处理的阻塞/降级.
2. **SSH 登录**: 本机 `ssh -p <ssh-port> bolo@127.0.0.1` 与局域网 `ssh -p <ssh-port> bolo@<已确认 host-LAN-IP>` (端口取 STATE/`podman port`, 局域网地址未确认标未附发, 换网用 `--lan-ip` 重确认).
3. **Herdr 工作区**: 核对 `herdr-machine.status/id/label`, 宿主 Herdr 直接选侧栏容器名 (不在 Herdr 内嵌套启动); 备选普通终端命令 `herdr --remote ssh://bolo@<127.0.0.1|host-LAN-IP>:<ssh-port>`. `~/.ssh/config` 仅追加独立 Include, 异常时停报不强覆.
4. **Web 展示页**: 有 `web-port` 时列本机 `http://127.0.0.1:<web-port>` 与局域网 `http://<已确认 host-LAN-IP>:<web-port>`.
5. **桌面与浏览器**:
   - **noVNC**: 本机 `http://127.0.0.1:<vnc-port>/vnc.html?resize=scale` 与局域网 `http://<已确认 host-LAN-IP>:<vnc-lan-port>/vnc.html?resize=scale` (按 STATE 实值交付, 旧回环容器 `vnc-lan-port` 为空仅交本机并说明需确认后重建; 开放网段无认证风险见 [risks.md](risks.md)).
   - **本机直通与窗口直飞**: 按 `host-display` (`ok`/`degraded`/`absent`) 汇报; 有 headed 启动脚本时调用 `mailbox` skill 按其 `reference/pull-window.md` 代入实值列出命令与设备前提.
6. **凭据与路径**: SSH 密码 `sandbox`, 私钥与密码文件路径取目标记录 (`ssh_private_key`/`password_file`, 禁回显私钥正文); 容器账户 `bolo`, 代码路径取 `clone_dir`, 小抄在 `~/docs/{identity,network,web-ports,agents}.md`, 宿主 `~/.agents/skills/` 只读同路径挂载; agy 登录状态按容器记录 `agy.auth` 分行报告, 状态全集: `absent` (宿主源不可用/未注入, agy 未登录, 补注入用 agy-auth-update 且需宿主源合规存在) / `injected` (已首次注入副本) / `exists` (容器已有合法副本, 未覆盖) / `updated` (指定更新已覆盖) / 无该字段 (旧镜像容器无 agy); `swt status` 与 `swt list` 已透出同一状态 (仅副本状态, 不代表 Google 登录或续期已验证), 不报告凭据内容/摘要; 汇报收信状态与可选 Maven 快照挂载状态.
7. **检查与风险**: 按 [task-conditions.md](task-conditions.md) 分项报告任务条件 (无任务标未检查); 按 [risks.md](risks.md) 同区声明已接受风险 (无认证 Web/noVNC, 凭据暴露) 与母体只读纪律.

注: pi 的 `/list-sandbox` 可按同分区查阅详情且不注入 LLM 上下文.
