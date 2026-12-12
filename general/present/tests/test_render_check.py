"""render_check.py 与 check_page.py 真实渲染联动单元测试.

Run: uv run python -m pytest general/present/tests/test_render_check.py -q
"""

import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS_DIR / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rc = _load("render_check")
cp = _load("check_page")


class TestAnalyseDom(unittest.TestCase):
    def test_rendered_svg_passes(self):
        dom = '<!DOCTYPE html><html><body><pre class="mermaid"><svg viewBox="0 0 10 10"></svg></pre></body></html>'
        self.assertEqual(rc.analyse_dom(dom, source_lines=[12]), [])

    def test_single_quoted_class_attribute_supported(self):
        dom = "<!DOCTYPE html><html><body><pre class='mermaid'>flowchart TD\nA-->B</pre></body></html>"
        findings = rc.analyse_dom(dom, source_lines=[7])
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["code"], "diagram_not_rendered")
        self.assertEqual(findings[0]["line"], 7)

    def test_error_icon_reports_syntax_error_with_source_line(self):
        dom = (
            '<!DOCTYPE html><html><body>'
            '<pre class="mermaid"><svg><g class="error-icon"></g>'
            '<text class="error-text">Syntax error in text</text></svg></pre>'
            '</body></html>'
        )
        findings = rc.analyse_dom(dom, source_lines=[109])
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["severity"], "error")
        self.assertEqual(findings[0]["code"], "diagram_render_error")
        self.assertEqual(findings[0]["line"], 109)
        self.assertIn("Syntax error in text", findings[0]["message"])

    def test_aria_roledescription_error_detected(self):
        dom = (
            '<!DOCTYPE html><html><body>'
            '<pre class="mermaid"><svg aria-roledescription="error"><text>Parse failed</text></svg></pre>'
            '</body></html>'
        )
        findings = rc.analyse_dom(dom, source_lines=[42])
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["code"], "diagram_render_error")
        self.assertEqual(findings[0]["line"], 42)

    def test_detached_error_svg_maps_to_unrendered_block(self):
        dom = (
            '<!DOCTYPE html><html><body>'
            '<pre class="mermaid">erDiagram\nA { int id PK_FK }</pre>'
            '<svg aria-roledescription="error"><text class="error-text">Syntax error in text</text></svg>'
            '</body></html>'
        )
        findings = rc.analyse_dom(dom, source_lines=[55])
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["code"], "diagram_render_error")
        self.assertEqual(findings[0]["line"], 55)
        self.assertIn("Syntax error in text", findings[0]["message"])

    def test_multiple_blocks_keep_original_source_lines_despite_multiline_svg(self):
        multiline_svg = "<svg>\n" + "<g></g>\n" * 50 + "</svg>"
        dom = (
            "<!DOCTYPE html><html><body>\n"
            f'<pre class="mermaid">{multiline_svg}</pre>\n'
            '<pre class="mermaid">graph TD\nA-->B</pre>\n'
            "</body></html>"
        )
        findings = rc.analyse_dom(dom, source_lines=[10, 20])
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["code"], "diagram_not_rendered")
        self.assertEqual(findings[0]["line"], 20)

    def test_unrendered_block_with_angle_brackets_closes_on_pre_endtag(self):
        dom = (
            "<!DOCTYPE html><html><body>\n"
            '<pre class="mermaid">classDiagram\nList<String> --> Map<K, V></pre>\n'
            '<pre class="mermaid">graph TD\nA-->B</pre>\n'
            "</body></html>"
        )
        findings = rc.analyse_dom(dom, source_lines=[10, 25])
        self.assertEqual(len(findings), 2)
        self.assertEqual([(f["code"], f["line"]) for f in findings], [
            ("diagram_not_rendered", 10),
            ("diagram_not_rendered", 25),
        ])

    def test_unconsumed_detached_error_svg_reported_as_fallback(self):
        dom = (
            "<!DOCTYPE html><html><body>\n"
            '<pre class="mermaid"><svg viewBox="0 0 10 10"></svg></pre>\n'
            '<svg aria-roledescription="error"><text class="error-text">Syntax error in text</text></svg>\n'
            "</body></html>"
        )
        findings = rc.analyse_dom(dom, source_lines=[12])
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["severity"], "error")
        self.assertEqual(findings[0]["code"], "diagram_render_error")
        self.assertEqual(findings[0]["line"], 0)
        self.assertIn("Syntax error in text", findings[0]["message"])


class TestBrowserDiscoveryAndFallback(unittest.TestCase):
    def test_missing_override_browser_returns_none_and_warns(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "p.html"
            page.write_text("<html><body></body></html>", encoding="utf-8")
            with mock.patch.dict(os.environ, {"PRESENT_CHROME": "/nonexistent/chrome"}):
                self.assertIsNone(rc.find_browser())
                findings = rc.check_render(str(page))
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["severity"], "warning")
        self.assertEqual(findings[0]["code"], "render_unverified")

    def test_nonzero_browser_exit_includes_stderr_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "p.html"
            page.write_text("<html><body></body></html>", encoding="utf-8")
            fake_completed = mock.Mock(returncode=1, stdout=b"", stderr=b"FATAL: sandbox failed\nmore")
            with mock.patch.object(rc, "find_browser", return_value="/usr/bin/fake-chrome"):
                with mock.patch.object(rc.subprocess, "run", return_value=fake_completed):
                    findings = rc.check_render(str(page))
        self.assertEqual(findings[0]["code"], "render_unverified")
        self.assertIn("FATAL: sandbox failed", findings[0]["message"])


class TestCliAndCheckPageIntegration(unittest.TestCase):
    def _run_rc(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = rc.main(argv)
        return code, json.loads(buf.getvalue())

    def test_cli_usage_and_missing_file_distinguished(self):
        code, payload = self._run_rc([])
        self.assertEqual(code, 1)
        self.assertEqual(payload["error"]["code"], "usage")

        code, payload = self._run_rc(["/nonexistent/page.html"])
        self.assertEqual(code, 1)
        self.assertEqual(payload["error"]["code"], "html_not_found")

    def test_check_page_skips_render_when_library_not_inlined(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "no_lib.html"
            page.write_text('<!DOCTYPE html><html><body><pre class="mermaid">A-->B</pre></body></html>', encoding="utf-8")
            with mock.patch.object(cp, "_load_sibling") as load_mock:
                result = cp.run_check(str(page))
        load_mock.assert_not_called()
        self.assertFalse(result["success"])
        self.assertEqual([f["code"] for f in result["findings"]], ["mermaid_not_inlined"])

    def test_check_page_invokes_render_with_original_source_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "inlined.html"
            page.write_text(
                '<!DOCTYPE html>\n<html>\n<body>\n'
                '<pre class="mermaid">A-->B</pre>\n'
                '<script>/* pi-present-mermaid-inline */</script>\n'
                '</body></html>\n',
                encoding="utf-8",
            )
            fake_mod = mock.Mock()
            fake_mod.check_render.return_value = [
                {"severity": "error", "code": "diagram_render_error", "line": 4, "message": "err", "hint": "fix"}
            ]
            with mock.patch.object(cp, "_load_sibling", return_value=fake_mod):
                result = cp.run_check(str(page))
        fake_mod.check_render.assert_called_once_with(str(page), source_lines=[4])
        self.assertFalse(result["success"])
        self.assertEqual([f["code"] for f in result["findings"]], ["diagram_render_error"])


if __name__ == "__main__":
    unittest.main()
