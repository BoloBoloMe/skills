# 交互浏览

基于 Playwright 驱动独立脱离式 Chromium 进程, 按 `cwd` 派生 `session-key` (`sha256(canonicalize(cwd))[:16]`): 同 cwd 共享同一浏览器, profile 与登录态, 不同 cwd 完全隔离; 工具进程退出后浏览器继续存活, 被外部杀掉后下次自动以同 profile 重启自愈. 默认单一窗口单标签页 (`navigate` 就地跳转), 默认 `headless`; 设 `BROWSER_HEADED=true` 启有界面窗口 (始终最大化, 供人类完成登录/MFA).

## 运行方式与产物路径

命令在 `<access-web>/browse/` 目录 (独立 uv 项目, Python >= 3.9) 执行; 需要绑定其他 cwd 时切到目标目录后运行 `PYTHONPATH=<browse 绝对路径> uv run --project <browse 绝对路径> python ...`.

```bash
uv run python -c "
from browser_agent import navigate, click_element, extract_text, screenshot
r = navigate('https://example.com')
print(r.success, r.url, r.error)
"
```

产物全部落在 `tempfile.gettempdir()/access-web/<session-key>/` (`browser.json`, `profile/`, `cookies.json`, `artifacts/{screenshots,downloads,logs}/`), 不写入 cwd; 系统清理临时目录会丢失登录态.

## 三层操作 API

所有公开操作均不抛异常, 失败或参数非法返回 `success=False` 与 `error`; 带 `timeout` 参数默认 30 秒.

### L1 语义化操作 (首选)

```python
from browser_agent import (
    navigate, click_element, type_text, extract_text,
    screenshot, scroll, wait_for_element, get_page_structure,
)
```

| 函数 | 签名 | 返回 |
| --- | --- | --- |
| `navigate` | `navigate(url, timeout=30.0)` | `NavigateResult(success, error, url)` |
| `click_element` | `click_element(description, timeout=30.0)` | `OperationResult(success, error)` |
| `type_text` | `type_text(description, text, timeout=30.0)` | `OperationResult(success, error)` |
| `extract_text` | `extract_text(description, timeout=30.0)` | `ExtractResult(success, error, text)` |
| `screenshot` | `screenshot(path=None, full_page=True, timeout=30.0)` | `ScreenshotResult(success, error, image/path)` (`path=None` 存 `artifacts/screenshots/`) |
| `scroll` | `scroll(direction, amount)` (`up`/`down`) | `OperationResult(success, error)` |
| `wait_for_element` | `wait_for_element(description, state="visible", timeout=30.0)` | `OperationResult(success, error)` (`attached`/`visible`/`hidden`) |
| `get_page_structure` | `get_page_structure(max_elements=500)` | `StructureResult(success, error, data)` |

### L2 Escape Hatch 与 L3 裸 CDP

- `evaluate_js(script: str) -> EvalResult(result, error)`: 在当前页面执行任意 JS.
- `network_json(url, method="GET", body=None, headers=None) -> NetworkResult(status, body, headers, error)`: 携带当前 context cookie 发请求 (可绕 CORS; `dict` body 自动 JSON 序列化并补 `application/json`).
- `cdp_send(method: str, params: dict | None=None) -> CdpResult(result, error, warning)`: 发送原始 CDP 命令, 用完即 detach.

## 会话管理, Cookie 与只读附加

```python
from browser_agent import (
    reset_session, stop_browser_session, cleanup_browser_session,
    status, cookies, probe, attached_context, get_session,
)
```

- `status()` -> `StatusResult(success, alive, url, title, pid, headed, cdp_port, profile_dir, pages)`: pid + CDP 双检存活, 不启动浏览器.
- `cookies()` -> `CookiesResult`: 读取当前 context 全部 cookie.
- `reset_session()`: 仅释放当前进程句柄, 不杀浏览器不丢登录态.
- `stop_browser_session()`: 持久化 cookie 并关闭浏览器进程, **保留 profile 与登录态** (下次调用自动恢复).
- `cleanup_browser_session()`: 停止浏览器并彻底删除 session 目录 (完全重置登录态与产物).
- **跨目录绑定**: 只读观察非当前 cwd 会话用 `probe(cwd=...)` 与 `attached_context(cwd=...)` (无副作用, 不启浏览器); 需操作其他目录会话用 `get_session(cwd=...)` (进程内切换前先 `reset_session()`).
