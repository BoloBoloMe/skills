# 风险明示

以下风险项均已知情接受. 交付包齐发时连同声明给我.

- **旧记录 auth.json 启动后经 stdin 注入**进容器: 是拷贝不是挂载, 物理上不可能写回 host, 不防读; 容器内恶意依赖可读 token 并经白名单内 LLM 域名外传, 已接受. 不烤镜像层, 换 key 后下次 birth/resume 自动带新值 (ro 挂载形态已实测证伪: rootless uid_map 下 host bolo 文件在容器内呈现为 root 属主, ro+0600 挂载 = 容器 bolo 永不可读).
- **Maven settings 快照**: host `~/.m2/settings.xml` 若存在, birth 把内容复制到记录目录内权限 0700 的私有目录, 文件本身 0644 (rootless 映射后供容器 bolo 读取), 只读挂进容器. 其中的仓库凭据会被容器内进程读取, 记录根也须保密; host 文件不改权限, 后续改动不会同步到现有容器.
- **新模板客户端 Key**: 仅 client_api_key 经 stdin 写入新容器, 不复制管理/上游 Key 或主机 OAuth. 容器内 bolo/恶意依赖仍可读这份 Key, 600 不防同用户进程; 这是客户端凭据, 不是真正零凭据沙盒. 固定快照/启动入口控制初始配置, 不阻止用户后来自行改配置. resume 不自动换 Key/复制 OAuth. HTTP 网关未加密, 只用已确认的本机/可信内网入口.
- **agy 登录凭据副本 (唯一例外)**: 新沙盒 birth 只把宿主 `~/.gemini/antigravity-cli/antigravity-oauth-token` 复制进容器同路径 (600/普通文件/拒软链, 经 stdin, 不烤镜像层), 官方 agy/agy-d 用它走 Google 订阅; 与网关 Key 互不相干, 启动 agy 不读不携带网关 Key. 容器内 bolo/恶意依赖同样可读并带走这份副本, 用户已接受, 不因此改成宿主运行; 副本归容器维护不回写宿主, resume 不注入不更新; 指定更新用 `swt.py agy-auth-update` (DECIDE 确认, 要求容器内 agy 已退出), 内容/摘要不进日志/报告/记录.
- **noVNC 局域网直连无认证**: x11vnc `-nopw`, 新容器的 6080 发布到宿主 `0.0.0.0` (宿主端口优先 6080, 被占时动态分配, 入口见 [delivery.md](delivery.md)). 无需 SSH 凭据, 同网段任何设备均可查看/控制桌面及已登录浏览器, HTTP/WebSocket 不加密. 仅用于可信内网, 不暴露公网, 屏幕上避开密钥与敏感内容. 旧回环发布容器不自动迁移.
- **本机直通信任面**: 挂 wayland socket 后容器内任意进程可在宿主机桌面开窗口/读剪贴板 (distrobox 同级信任), 已拍板接受; 网络白名单语义零变化 (socket 非网络通道).
- **git 守护进程无认证/审计**: 写面靠每对 `receive.hideRefs` 只放行母体分支 (其他分支/标签/remote 引用拒写); 读面不隐藏, 容器可读主仓全部分支/标签/remote 引用及对象, 已接受. daemon 只听宿主回环, 局域网够不着, 暴露面收窄为宿主本机账户 (本机任何进程可连回环端口快进推母体分支).
- **whitelist 自动放行面**: 网关地址 (DNS 依赖, 全端口) + 容器 resolv.conf 解析器 (仅 udp/tcp 53). 网关全端口 = 容器可经网关地址访问 host 全部对外监听 (非仅本机回环) 的端口, 按 IP 放行无法收窄到单端口; 解析器放行会把 host 侧 DNS (含公司内网解析器) 的 53 端口开放给容器. 两者都是容器可主动外连的面; 出访互联网方向仍收敛.
- **agy 镜像的默认网络放行**: 仅新创建且镜像带 `run.sandbox-worktree.agy-support=1` 标签时, whitelist 默认追加 `142.250.0.0/15`, `172.217.0.0/16`, `74.125.0.0/16`, allow-reasons 记 `agy 官方服务 (Google 前端网段)`, 用户重合条目的原理由不覆盖. 这是 Google 公开前端网段, 用于覆盖 googleapis/OAuth 的解析结果, 不是仅限 agy 或单域名/单端口的精确放行; 容器可访问这些网段的全部端口及其他 Google 服务. Google 网段会变, 需更新默认常量, 不保证永久可用; 已固定创建保持原网络选择, 不自动迁移旧规则. blacklist 不加任何默认 allow/deny, 无标记旧镜像不追加.
- **netns 身份绑定**: nft 规则只允许写入目标容器当前 `podman inspect` 的 `NetworkSettings.SandboxKey`. stop/start 后旧路径可能失效, runtime 记录不用于猜测; 全局 `pgrep -af 'pasta --config-net'` 只在唯一实例时可作兼容兜底, 发现多个实例直接失败, 防止规则误写到别的容器.
- 容器可读主仓分支/标签/remote 引用与对象 (`git ls-remote` 看得到, 不再用 `uploadpack.hideRefs` 假装隐藏), 已接受; 写面仍只限本对母体分支.
- 容器 sshd 同时开密码登录且**密码固定为 sandbox**; 容器 ssh 端口经宿主机映射对局域网开放, 同网段任何人可进沙盒容器, 我已知情接受.
- 主仓 config 常驻: 不影响主仓 push 真远端, 但**手动 push 进主仓会被拒**.
