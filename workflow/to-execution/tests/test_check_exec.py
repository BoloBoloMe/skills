"""workflow/to-execution/check-exec.py 的纯标准库单元测试."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK_EXEC = Path(__file__).resolve().parents[1] / "check-exec.py"

PRODUCT_MD = """# Demo Product Spec

## 背景

背景.

## 目标

- 目标1: 完成功能.

## 非目标

无

## 业务规则

- 规则1: 面额不超上限.
- 规则2: 不新增第三方依赖. (审计)

## 验收标准

- 验收1 [目标1, 规则1 | 正常]: 当提交合法请求, 则返回成功.
- 验收2 [规则1 | 失败]: 当提交超额请求, 则拒绝请求.

## 决策引用

无
"""

VALID_ISSUE = """# ISSUE

## 状态与依赖

- [ ] 已完成
- 阻塞于: 无

## 交付目标与依据

实现接口, 承接 验收1, 验收2.

## 代码定位与边界增量

src/app.py; 边界与停止条件同全局.

## 验证契约与入口

行为变更; 运行真实接口检查.

## 交付证据

待填.
"""

VALID_EXEC = """# Demo Execution Spec

## 权威输入

- Product Spec: PRODUCT.md
- Technical Spec: TECHNICAL.md
- 决策引用: 无

## 评审起点

待填

## 全局边界与完成定义

允许修改 src/; 合并后跑全量测试.

## 任务图与覆盖矩阵

- ISSUE-01: issues/ISSUE-01-api.md | 阻塞于: 无 | 承接: 验收1, 验收2
- ISSUE-02: issues/ISSUE-02-audit.md | 阻塞于: ISSUE-01 | 承接: 规则2(审计)

## 执行记录

无
"""


def run_with_files(exec_md: str, issues: dict[str, str], product_md: str = PRODUCT_MD) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "PRODUCT.md").write_text(product_md, encoding="utf-8")
        (root / "EXECUTION.md").write_text(exec_md, encoding="utf-8")
        issues_dir = root / "issues"
        issues_dir.mkdir()
        for name, content in issues.items():
            (issues_dir / name).write_text(content, encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(CHECK_EXEC), str(root / "EXECUTION.md"), str(root / "PRODUCT.md")],
            capture_output=True,
            text=True,
        )


class TestCheckExec(unittest.TestCase):
    def test_valid_passes(self) -> None:
        res = run_with_files(
            VALID_EXEC,
            {"ISSUE-01-api.md": VALID_ISSUE, "ISSUE-02-audit.md": VALID_ISSUE},
        )
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_missing_exec_section_fails(self) -> None:
        bad = VALID_EXEC.replace("## 评审起点\n\n待填\n\n", "")
        res = run_with_files(
            bad,
            {"ISSUE-01-api.md": VALID_ISSUE, "ISSUE-02-audit.md": VALID_ISSUE},
        )
        self.assertEqual(res.returncode, 1)
        self.assertIn("评审起点", res.stderr)

    def test_missing_issue_file_or_heading_fails(self) -> None:
        res = run_with_files(VALID_EXEC, {"ISSUE-01-api.md": VALID_ISSUE})
        self.assertEqual(res.returncode, 1)
        self.assertIn("缺失文件", res.stderr)

        bad_issue = VALID_ISSUE.replace("## 交付证据\n\n待填.\n", "")
        res2 = run_with_files(
            VALID_EXEC,
            {"ISSUE-01-api.md": bad_issue, "ISSUE-02-audit.md": VALID_ISSUE},
        )
        self.assertEqual(res2.returncode, 1)
        self.assertIn("交付证据", res2.stderr)

    def test_missing_coverage_fails(self) -> None:
        bad = VALID_EXEC.replace("承接: 规则2(审计)", "承接: 无")
        res = run_with_files(
            bad,
            {"ISSUE-01-api.md": VALID_ISSUE, "ISSUE-02-audit.md": VALID_ISSUE},
        )
        self.assertEqual(res.returncode, 1)
        self.assertIn("规则2", res.stderr)

    def test_dangling_dep_and_cycle_fail(self) -> None:
        dangling = VALID_EXEC.replace("阻塞于: ISSUE-01", "阻塞于: ISSUE-99")
        res = run_with_files(
            dangling,
            {"ISSUE-01-api.md": VALID_ISSUE, "ISSUE-02-audit.md": VALID_ISSUE},
        )
        self.assertEqual(res.returncode, 1)
        self.assertIn("悬空依赖", res.stderr)

        cyclic = VALID_EXEC.replace("阻塞于: 无", "阻塞于: ISSUE-02")
        res2 = run_with_files(
            cyclic,
            {"ISSUE-01-api.md": VALID_ISSUE, "ISSUE-02-audit.md": VALID_ISSUE},
        )
        self.assertEqual(res2.returncode, 1)
        self.assertIn("依赖环", res2.stderr)


if __name__ == "__main__":
    unittest.main()
