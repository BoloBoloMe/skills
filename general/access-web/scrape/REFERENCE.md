# 抓取参数与行为参考

## `browse` 参数

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--mode` | `extract` | `extract` 抽正文, `full` 整页转 Markdown, `raw` 返回原始 HTML/文本 |
| `--format` | `markdown` | 当前仅支持 `markdown` |
| `--include-links` / `--no-include-links` | `true` | 是否保留正文链接 |
| `--include-images` / `--no-include-images` | `true` | 是否保留图片与资源 |
| `--include-tables` / `--no-include-tables` | `true` | 是否保留表格 |
| `--no-fallback` | `false` | 抽取失败时禁止整页回退 |
| `--max-chars` | 无 | 限制返回 Markdown 最大字符数 |

## 输出结构与抽取策略

- **`browse`**: 返回 `url`, `title`, `author`, `date`, `content_type`, `markdown`, `resources`, `metadata`, `extraction` (`ok`/`method`/`mode`/`confidence`/`warnings`), `status`. 非 HTML 文本原样放 `markdown`, 二进制返回结构化描述.
- **抽取顺序**: `trafilatura` -> `readability-lxml` + `markdownify` -> 标准库启发式 -> `full_html_fallback`. 可临时注入增强依赖:
  `uv run --with trafilatura --with readability-lxml --with markdownify python scrape/scripts/scrape.py browse <url>`
- **`search`**: 成功返回 `[{"title", "url", "snippet"}, ...]`; DuckDuckGo 与 Brave 均无果时返回 `{"results": [], "warnings": [...]}`.
- **`download`**: 成功返回 `{"path", "url", "size", "content_type", "status"}`; `status >= 400` 不写盘返回 `{"status", "error", "url", "content_type"}`.

## 限制, 安全与退出码

- **限制**: 不执行 JS/SPA, 无 Cookie/Session/登录态, 不解析 PDF/OCR, 仅 HTTP(S); 强反爬或复杂列表/商品页可能低置信.
- **体积与重定向**: `browse`/`search` 响应上限 20MiB (超限截断记 warning); `download` 流式上限 200MiB (写临时 `.part` 原子替换, 失败只删 `.part` 保既有文件); 压缩解压失败不写盘; 重定向最多 10 跳, 跨域自动剥离 `authorization`/`cookie`/`proxy-authorization`/`x-api-key`.
- **SSRF 防护**: 默认拦截私网/环回/链路本地地址 (走 `http_proxy`/`https_proxy` 时跳对端检查, `no_proxy` 直连仍检); 可信内网/测试可设 `SCRAPE_ALLOW_PRIVATE_HOSTS=1`.
- **退出码**: 正常与运行错误均 exit 0 (错误以 stdout JSON `{"status": 0, "error": "..."}` 表达); Python < 3.9 退 1, argparse 语法错退 2.
