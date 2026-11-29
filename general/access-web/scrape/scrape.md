# 只读抓取

轻量级无 JS/无登录态网页抓取, 搜索与下载, stdout 返回 JSON (完整参数, 抽取策略, 限制, 错误码与 JSON 字段见 [REFERENCE.md](REFERENCE.md)).

## 常用命令 (在 `access-web/` 目录执行)

```bash
# 提取正文 (调试结构用 --mode raw, 整页转换用 --mode full)
uv run python scrape/scripts/scrape.py browse https://example.com --mode extract --max-chars 12000

# 网页搜索 (两引擎无果返回 {"results": [], "warnings": [...]} 而非 list, 消费前判类型)
uv run python scrape/scripts/scrape.py search "python urllib" -n 5

# 流式下载 (status>=400 不写盘, path 恒为绝对路径)
uv run python scrape/scripts/scrape.py download https://example.com/logo.png ./downloads/logo.png
```

## 结果质量判断

- 信任 `extraction.ok == true` 且 `confidence` 为 `high`/`medium` 的结果.
- `method == full_html_fallback` 表示整页回退转换, 可能含导航/页脚/广告噪声.
- `confidence == low` 时不作为可靠事实, 改走交互浏览或交叉验证.

完成标准: 汇报来源 URL, 抽取模式, 置信度与 warnings; 低置信不作可靠事实.
