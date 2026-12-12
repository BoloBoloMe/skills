---
name: present
description: 把内容做成自包含 HTML 页面展示, 经常驻 web 服务交付已确认的局域网地址.
disable-model-invocation: true
---

# 页面展示与局域网交付

展示只是输出形式, 不另起审批阶段. **只有一条交付路径**: 生成页面 -> `check_page.py` 自检 -> 起或复用常驻展示服务 -> 交付已确认局域网 URL. 宿主与容器均走此路径, 不按 SSH 环境变量选分支, 不在本机开浏览器, 绝不把文件路径或 loopback 地址当交付结果.

## 输出目录与脚本

优先用调用方指定目录 (留存不清理), 否则用 `tempfile.mkdtemp(prefix="pi-present-")` 建唯一目录 (`output_dir`), 同话题复用. 相对本 skill 目录解析三个零依赖标准库脚本为绝对路径: `<embed>` (`scripts/embed_mermaid.py`), `<check>` (`scripts/check_page.py`), `<web-server>` (`scripts/web_server.py`).

## 页面内容, 美学与图表约束

- **表达与美学**: 先定清晰讲述顺序, 以 Martin Kleppmann 的清晰度与流畅感写作, 用具体例子解释抽象. 视觉采用 Saul Steinberg 式极简手绘概念插画, 低饱和自然色, 充分留白与出版物气质; 中文思源宋体, 英文 Spectral; 避免赛博朋克, 霓虹渐变与卡片堆砌 (风格参考 [examples/less-is-more.html](examples/less-is-more.html)).
- **页面格式**: 文件名以 `YYYY-MM-DD-` 开头且语义明确, 新版不覆盖旧文件, 不入版本控制. 完整 HTML5/UTF-8, CSS 与脚本内联无外部 CDN 依赖; 连续长页面配目录, 顶层不用 tab; 支持键盘交互, 状态不只靠颜色表达; 代码用 `<pre>` 且保留换行 (`white-space: pre`/`pre-wrap`).
- **Mermaid 与图表禁令**: 流程图/关系图用 `<pre class="mermaid">`, 生成后运行 `uv run python <embed> <html-file>` 内联渲染库 (不输出裸源码; 也可转 `<div class="mermaid-rendered">` 静态 SVG). **图表严禁放进默认隐藏容器** (`<details>` 无 `open`, `hidden`, `display:none`), 以免量不到宽度卡死在源码; **图表只渲染一次**, 严禁擦回源码再重画.
- **安全与边界**: 不写入密钥/token/Cookie/无关仓库内容; 外部输入用 `textContent` 或安全 JSON 编码防 XSS. 交互仅辅助理解, 反馈与最终确认一律在 chat 完成.

## 常驻展示服务与交付

同 uid 单例常驻服务无认证与 TLS, 开放期间同网段可访问全部挂载目录: 首次在某环境使用前告知我一次风险; 只挂公开展示目录, 绝不挂仓库根, 家目录或敏感目录.

- **宿主**: `uv run python <web-server> start <port> <目录绝对路径> --bind 0.0.0.0 [--lan-host <已确认地址>]` (`--bind` 必填; 端口在 `49152-65534` 自选, 遇 `port_in_use` 最多重试 10 次). 确认地址取 `--lan-host` 或 `~/.agents/sandbox-worktree/lan-address`; 若报 `address_missing.code=no_confirmed_address`, 将 `candidates` 列给我确认后以 `--lan-host` 重跑, **我确认前不交付 URL**.
- **容器** (`/run/.containerenv` 存在): 固定 8800 锁端口, `uv run python <web-server> start 8800 <目录绝对路径> --bind 0.0.0.0 --fixed-port` (8800 被占即中止; 增挂目录用 `add-dir <dir>`). 交付地址取 `SWT_HOST_LAN_IP:SWT_HOST_WEB_PORT`; 若报 `container_env_missing`, 先自查 `env | grep SWT_HOST` 等本机环境, 仍缺则调用 `mailbox` skill 向创建容器的宿主会话索取, 信箱不可用才问我, 拿到前不猜也不交付 URL.
- **生命周期与失败出口**: 会话收工**绝不调 `stop`** (`stop` 会关闭该用户全部共用页面, 执行前须说明影响); 服务意外退出用 `status` 重建并以新 `url` 重新交付.

## 自检, 交付与返工

1. 生成页面 (含 Mermaid 先跑 `<embed>`) -> 运行 `uv run python <check> <html-file>` (含已内联 Mermaid 的页面会自动调用无头浏览器核对真实渲染结果), `success` 为 false 时按 `findings` 修正重跑, 自检失败不挂载也不交付.
2. 挂载服务并核对返回 JSON `success: true`, 用返回 `url` 拼接实际文件名在 chat 给出可点击局域网 URL, 一句话说明展示内容与待反馈问题; 若自检返回 `render_unverified` 警告, 交付语必须明示本次未完成真实渲染验证.
3. **返工纪律**: 我说页面不对劲时先按描述复现并定位根因 (必要时问清查看通道), 再对症修改并重跑自检, 在 chat 说明原因, 不先换实现盖掉现象.
