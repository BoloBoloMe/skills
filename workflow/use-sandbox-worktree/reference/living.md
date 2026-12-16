# 使用运行中的容器

- **委派**: 操作远端 Herdr 前调用 `use-herdr` skill. 先核对目标 machine, 再在该 machine 上查窗格和 agent, 宿主 ID 不能代用. 确认远端 agent 空闲再派活. 批处理可用 `pi -p "<任务>"`.
- **回信**: 调用 `mailbox` skill, 按容器 `~/docs/identity.md` 的创建者 sessionId 定向投递. 未登记或离线时报告, 不猜替代会话.
- **Web**: 容器 8800 供 `present`, 8801 供 `navigate`. 其他服务先核实空闲映射. 给我入口前按容器 `~/docs/web-ports.md` 核实宿主映射. 端口可从局域网访问, 只展示可公开内容.
- **显示**: headed 浏览器优先宿主 Wayland. 入口退出 `86` 读 [窗口直飞](pull-window.md); 需诊断或手动控制显示栈读 [操作排查](ops.md). 交付桌面入口按 [接入与交付](delivery.md).
- **Kimi 登录**: 固定模板用客户端 Key. 需要独立登录的旧容器在容器内 `/login`, 复制宿主 OAuth 会导致令牌轮换冲突.
