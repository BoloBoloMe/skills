# 容器存续时的使用说明

接入运行中容器, 审阅母体或排查展示/登录窗口时读本文件 (编码由容器内 pi 完成, 母体只读纪律见 [SKILL.md](../SKILL.md)). 接入实值与取信核对统一见 [交付](delivery.md).

- **SSH 与 Herdr 委派**: 宿主 Herdr 直接选侧栏容器名; CLI 控制前调用 `use-herdr` skill 并读其 `machine.md`, 统一带 `--machine <id>` 并在远端重新发现 pane/agent ID. 委派先确认远端 agent idle; 需确定性批处理可用 `pi -p "<任务>"`.
- **向 host 发信**: 容器内 `~/docs/identity.md` 记有创建者 host `sessionId`, 经 `mailbox` skill 定向投信; 宿主交付前开启持续取信并核对双方 `sessionId` 一致性.
- **Web 展示**: 容器 8800-8805 映射到宿主 `0.0.0.0` 动态端口 (8800 专供 `present` skill 容器分支, 8801+ 供 `navigate` 等按需服务; 容器内读 `SWT_HOST_LAN_IP` 与 `SWT_HOST_WEB_PORT`..`_6`, 缺值先自查再经信箱问宿主, 禁猜).
- **显示栈与登录窗口**: display 镜像提供 noVNC (6080 开放局域网无认证, 风险见 [risks.md](risks.md)); 手动控制 `podman exec <容器名> swt-vnc start|stop|status`, 深度诊断 `uv run python <skill目录>/scripts/swt.py display-check --repo <主仓> --name <容器>`. headed 浏览器优先宿主 Wayland 直通, 失败退 noVNC (`DISPLAY=:99`), 远程设备拉窗见 [pull-window.md](pull-window.md).
- **旧容器 Kimi 登录**: 新模板用固定 Key 无需 `/login`; 旧容器须独立 `/login` 禁复制宿主 OAuth (防 refresh token 轮换互踢). 多容器历史同推同母体遇分叉时在容器内 fetch/解冲突/重推.
