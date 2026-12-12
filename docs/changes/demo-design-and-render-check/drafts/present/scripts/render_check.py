"""用无头浏览器真实渲染页面, 核对每张 mermaid 图是否画出来.

用法 (通常由 check_page.py 自动调用, 页面含 mermaid 图时不必手动运行):
  render_check.py <html-file>

背景 (2026-12-10 事故): check_page.py 的静态检查全部通过, 但图里写了渲染库不认的键标记,
浏览器把整图画成 "Syntax error in text"; 直到有人打开页面才发现.

检查项 (error 阻断交付, warning 只提示):
  diagram_render_error  图渲染失败, 页面上显示的是错误图
  diagram_not_rendered  图停在源码文本, 没有变成 svg
  render_unverified     找不到无头浏览器或渲染未完成, 本次未能验证

stdout: 单行 JSON. Exit 0 = 无 error, 1 = 有 error 或文件不可读.
"""

from __future__ import annotations

import glob
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

COMMAND = "render_check"
VIRTUAL_TIME_MS = "8000"
TIMEOUT_SECONDS = 60

_SCRIPT = re.compile(r"<script\b.*?</script>", re.IGNORECASE | re.DOTALL)
_BLOCK = re.compile(r'<pre\b[^>]*\bclass="[^"]*\bmermaid\b[^"]*"[^>]*>(.*?)</pre>', re.IGNORECASE | re.DOTALL)
_ERROR_TEXT = re.compile(r'Syntax error in text[^<]*', re.IGNORECASE)


def _finding(severity: str, code: str, line: int, message: str, hint: str) -> dict:
    return {"severity": severity, "code": code, "line": line, "message": message, "hint": hint}


def find_browser() -> str | None:
    """返回无头浏览器可执行文件路径; 找不到返回 None."""
    override = os.environ.get("PRESENT_CHROME")
    if override:
        return override if Path(override).is_file() else None
    candidates = sorted(
        glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell")),
        reverse=True,
    )
    for name in ("chrome-headless-shell", "chromium", "chromium-browser", "google-chrome"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    return next((path for path in candidates if Path(path).is_file()), None)


def analyse_dom(html: str) -> list[dict]:
    """按渲染后的 DOM 判定每张图的状态; 脚本内容清空但保留行数, 行号与原文件一致."""
    visible = _SCRIPT.sub(lambda m: "\n" * m.group(0).count("\n"), html)
    findings: list[dict] = []
    for match in _BLOCK.finditer(visible):
        line = visible.count("\n", 0, match.start()) + 1
        inner = match.group(1)
        if "class=\"error-icon\"" in inner or "class=\"error-text\"" in inner:
            text = _ERROR_TEXT.search(inner)
            reason = text.group(0).strip() if text else "渲染库报错"
            findings.append(
                _finding(
                    "error",
                    "diagram_render_error",
                    line,
                    f"第 {line} 行的图渲染失败: {reason}",
                    "核对这段 mermaid 源码的语法; 改完重跑本检查",
                )
            )
        elif "<svg" not in inner:
            findings.append(
                _finding(
                    "error",
                    "diagram_not_rendered",
                    line,
                    f"第 {line} 行的图停在源码文本, 没有渲染成图",
                    "确认已运行 embed_mermaid.py 内联渲染库, 且页面脚本没有报错",
                )
            )
    return findings


def check_render(html_file: str) -> list[dict]:
    path = Path(html_file)
    browser = find_browser()
    if not browser:
        return [
            _finding(
                "warning",
                "render_unverified",
                0,
                "找不到无头浏览器, 未能验证图是否真的渲染成功",
                "安装 Playwright 的 Chromium, 或用环境变量 PRESENT_CHROME 指向浏览器可执行文件",
            )
        ]
    try:
        completed = subprocess.run(
            [
                browser,
                "--headless",
                "--disable-gpu",
                "--no-sandbox",
                f"--virtual-time-budget={VIRTUAL_TIME_MS}",
                "--dump-dom",
                path.resolve().as_uri(),
            ],
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [_finding("warning", "render_unverified", 0, f"浏览器渲染未完成: {exc}", "手动打开页面确认图已渲染")]
    dom = completed.stdout.decode("utf-8", errors="replace")
    if completed.returncode != 0 or not dom.strip():
        return [_finding("warning", "render_unverified", 0, "浏览器没有返回渲染后的页面", "手动打开页面确认图已渲染")]
    return analyse_dom(dom)


def main(argv=None) -> int:
    argv = list(sys.argv[1:]) if argv is None else list(argv)
    try:
        if len(argv) != 1 or not Path(argv[0]).is_file():
            payload = {
                "success": False,
                "command": COMMAND,
                "error": {"code": "usage", "message": "Usage: render_check.py <html-file>"},
                "findings": [],
            }
        else:
            findings = check_render(argv[0])
            payload = {
                "success": not any(f["severity"] == "error" for f in findings),
                "command": COMMAND,
                "html_file": str(Path(argv[0])),
                "findings": findings,
            }
    except Exception as exc:  # noqa: BLE001 - CLI 边界统一转 JSON
        payload = {
            "success": False,
            "command": COMMAND,
            "error": {"code": "internal_error", "message": str(exc)},
            "findings": [],
        }
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()
    return 0 if payload["success"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
