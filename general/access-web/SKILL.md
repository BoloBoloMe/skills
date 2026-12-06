---
name: access-web
description: 获取网页内容, 下载文件, 或需要真实浏览器交互时调用.
---

# access-web

按任务分派两种模式 (不确定时优先更轻量的只读抓取):

- **只读抓取 (scrape)**: 提取正文, 搜索, 下载文件; 无 JS/登录态, 纯标准库零依赖 -> 读 [scrape/scrape.md](scrape/scrape.md).
- **交互浏览 (browse)**: 点击, 输入, 截图, 登录, JS 渲染页面; 全浏览器带持久化 session. 可写环境首次使用前在 `<access-web>/browse` 执行 `uv sync && uv run playwright install chromium` (只读或已预装环境直接运行, 缺依赖报错再交宿主处理) -> 读 [browse/browse.md](browse/browse.md).
