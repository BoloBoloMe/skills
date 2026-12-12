"""用无头浏览器真实渲染页面, 核对每张 mermaid 图是否画出来.

用法 (通常由 check_page.py 自动调用, 页面含已内联 mermaid 图时不必手动运行):
  render_check.py <html-file>

背景 (2026-12-10 事故): check_page.py 的静态检查全部通过, 但图里写了渲染库不认的键标记,
浏览器把整图画成 "Syntax error in text"; 直到有人打开页面才发现.

检查项 (error 阻断交付, warning 只提示):
  diagram_render_error  图渲染失败, 页面上显示的是错误图
  diagram_not_rendered  图停在源码文本, 没有变成 svg
  render_unverified     找不到无头浏览器或渲染未完成, 本次未能验证

环境变量:
  PRESENT_CHROME             覆盖无头浏览器可执行文件路径
  PRESENT_RENDER_BUDGET_MS   覆盖 --virtual-time-budget 毫秒数 (默认 8000)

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
from html.parser import HTMLParser
from pathlib import Path

COMMAND = "render_check"
DEFAULT_VIRTUAL_TIME_MS = 8000
TIMEOUT_SECONDS = 60

_ERROR_TEXT = re.compile(r"Syntax error in text[^<\n]*", re.IGNORECASE)
_VOID = frozenset(
    "area base br col embed hr img input link meta param source track wbr".split()
)


def _finding(severity: str, code: str, line: int, message: str, hint: str) -> dict:
    return {"severity": severity, "code": code, "line": line, "message": message, "hint": hint}


def _attrs(attrs) -> dict[str, str]:
    return {name.lower(): (value or "") for name, value in attrs}


def _is_error_attrs(mapping: dict[str, str]) -> bool:
    classes = set(mapping.get("class", "").split())
    if "error-icon" in classes or "error-text" in classes:
        return True
    return mapping.get("aria-roledescription", "").lower() == "error"


def _virtual_time_budget_ms() -> int:
    raw = os.environ.get("PRESENT_RENDER_BUDGET_MS", "").strip()
    if not raw:
        return DEFAULT_VIRTUAL_TIME_MS
    try:
        value = int(raw)
        return value if value > 0 else DEFAULT_VIRTUAL_TIME_MS
    except ValueError:
        return DEFAULT_VIRTUAL_TIME_MS


class _SourceLineScanner(HTMLParser):
    """从原始 HTML 收集所有 <pre class="...mermaid..."> 的起始行号."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[int] = []

    def _check(self, tag: str, attrs) -> None:
        if tag.lower() == "pre" and "mermaid" in _attrs(attrs).get("class", "").split():
            self.lines.append(self.getpos()[0])

    def handle_starttag(self, tag, attrs):
        self._check(tag, attrs)

    def handle_startendtag(self, tag, attrs):
        self._check(tag, attrs)


class _RenderedDomScanner(HTMLParser):
    """解析无头浏览器 --dump-dom 输出, 提取每个 mermaid 块的渲染状态及脱离块的全局错误 SVG."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[dict] = []
        self.detached_errors: list[str] = []
        self._block_depth = 0
        self._current_block: dict | None = None
        self._detached_svg_depth = 0
        self._detached_has_error = False
        self._detached_text: list[str] = []

    def _enter_block(self, line: int) -> None:
        self._current_block = {
            "line": line,
            "has_svg": False,
            "has_error": False,
            "text_parts": [],
        }
        self.blocks.append(self._current_block)
        self._block_depth = 1

    def _record_inside_block(self, tag: str, mapping: dict[str, str]) -> None:
        assert self._current_block is not None
        if tag == "svg":
            self._current_block["has_svg"] = True
        if _is_error_attrs(mapping):
            self._current_block["has_error"] = True

    def _finalize_detached_svg(self) -> None:
        text = "".join(self._detached_text)
        match = _ERROR_TEXT.search(text)
        if self._detached_has_error or match:
            reason = match.group(0).strip() if match else "渲染库报错"
            self.detached_errors.append(reason)
        self._detached_svg_depth = 0
        self._detached_has_error = False
        self._detached_text = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        mapping = _attrs(attrs)
        if self._current_block is not None:
            self._record_inside_block(tag, mapping)
            if tag not in _VOID:
                self._block_depth += 1
            return

        if tag == "pre" and "mermaid" in mapping.get("class", "").split():
            self._enter_block(self.getpos()[0])
            return

        if self._detached_svg_depth > 0:
            if _is_error_attrs(mapping):
                self._detached_has_error = True
            if tag not in _VOID:
                self._detached_svg_depth += 1
        elif tag == "svg":
            self._detached_svg_depth = 1
            self._detached_has_error = _is_error_attrs(mapping)
            self._detached_text = []

    def handle_startendtag(self, tag, attrs):
        tag = tag.lower()
        mapping = _attrs(attrs)
        if self._current_block is not None:
            self._record_inside_block(tag, mapping)
        elif tag == "pre" and "mermaid" in mapping.get("class", "").split():
            self.blocks.append(
                {"line": self.getpos()[0], "has_svg": False, "has_error": False, "text_parts": []}
            )
        elif self._detached_svg_depth > 0 and _is_error_attrs(mapping):
            self._detached_has_error = True
        elif tag == "svg" and _is_error_attrs(mapping):
            self.detached_errors.append("渲染库报错")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in _VOID:
            return
        if self._current_block is not None:
            if tag == "pre":
                self._current_block = None
                self._block_depth = 0
                return
            self._block_depth -= 1
            if self._block_depth <= 0:
                self._current_block = None
                self._block_depth = 0
            return
        if self._detached_svg_depth > 0:
            self._detached_svg_depth -= 1
            if self._detached_svg_depth <= 0:
                self._finalize_detached_svg()

    def handle_data(self, data):
        if self._current_block is not None:
            self._current_block["text_parts"].append(data)
        elif self._detached_svg_depth > 0:
            self._detached_text.append(data)


def extract_source_lines(raw_html: str) -> list[int]:
    """按文档顺序返回原始 HTML 中每个 <pre class="mermaid"> 的行号."""
    scanner = _SourceLineScanner()
    scanner.feed(raw_html)
    return scanner.lines


def find_browser() -> str | None:
    """返回无头浏览器可执行文件路径; 找不到返回 None."""
    override = os.environ.get("PRESENT_CHROME")
    if override:
        return override if Path(override).is_file() else None
    candidates = sorted(
        glob.glob(
            os.path.expanduser(
                "~/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-*/chrome-headless-shell"
            )
        ),
        reverse=True,
    )
    for name in ("chrome-headless-shell", "chromium", "chromium-browser", "google-chrome"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    return next((path for path in candidates if Path(path).is_file()), None)


def analyse_dom(html: str, source_lines: list[int] | None = None) -> list[dict]:
    """按渲染后的 DOM 判定每张图的状态; 优先使用原文件行号列表对齐报错位置."""
    scanner = _RenderedDomScanner()
    scanner.feed(html)
    findings: list[dict] = []
    detached_queue = list(scanner.detached_errors)

    for idx, block in enumerate(scanner.blocks):
        line = source_lines[idx] if (source_lines and idx < len(source_lines)) else block["line"]
        text = "".join(block["text_parts"])
        error_match = _ERROR_TEXT.search(text)
        if block["has_error"] or error_match:
            reason = error_match.group(0).strip() if error_match else "渲染库报错"
            findings.append(
                _finding(
                    "error",
                    "diagram_render_error",
                    line,
                    f"第 {line} 行的图渲染失败: {reason}",
                    "核对这段 mermaid 源码的语法; 改完重跑本检查",
                )
            )
        elif not block["has_svg"]:
            if detached_queue:
                reason = detached_queue.pop(0)
                findings.append(
                    _finding(
                        "error",
                        "diagram_render_error",
                        line,
                        f"第 {line} 行的图渲染失败: {reason}",
                        "核对这段 mermaid 源码的语法; 改完重跑本检查",
                    )
                )
            else:
                findings.append(
                    _finding(
                        "error",
                        "diagram_not_rendered",
                        line,
                        f"第 {line} 行的图停在源码文本, 没有渲染成图",
                        "确认已运行 embed_mermaid.py 内联渲染库, 且页面脚本没有报错",
                    )
                )
    for reason in detached_queue:
        findings.append(
            _finding(
                "error",
                "diagram_render_error",
                0,
                f"页面出现图渲染失败: {reason}",
                "核对页面中 mermaid 源码的语法; 改完重跑本检查",
            )
        )
    return findings


def _stderr_summary(stderr: bytes) -> str:
    text = stderr.decode("utf-8", errors="replace")
    for line in text.splitlines():
        cleaned = line.strip()
        if cleaned:
            return cleaned[:160]
    return ""


def check_render(html_file: str, source_lines: list[int] | None = None) -> list[dict]:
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
    budget_ms = _virtual_time_budget_ms()
    try:
        completed = subprocess.run(
            [
                browser,
                "--headless",
                "--disable-gpu",
                "--no-sandbox",
                f"--virtual-time-budget={budget_ms}",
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
        detail = _stderr_summary(completed.stderr)
        msg = "浏览器没有返回渲染后的页面"
        if detail:
            msg = f"{msg} ({detail})"
        return [_finding("warning", "render_unverified", 0, msg, "手动打开页面确认图已渲染")]
    return analyse_dom(dom, source_lines=source_lines)


def main(argv=None) -> int:
    argv = list(sys.argv[1:]) if argv is None else list(argv)
    try:
        if len(argv) != 1:
            payload = {
                "success": False,
                "command": COMMAND,
                "error": {"code": "usage", "message": "Usage: render_check.py <html-file>"},
                "findings": [],
            }
        elif not Path(argv[0]).is_file():
            payload = {
                "success": False,
                "command": COMMAND,
                "error": {"code": "html_not_found", "message": f"html file not found: {argv[0]}"},
                "findings": [],
            }
        else:
            raw_html = Path(argv[0]).read_text(encoding="utf-8")
            source_lines = extract_source_lines(raw_html)
            findings = check_render(argv[0], source_lines=source_lines)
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
