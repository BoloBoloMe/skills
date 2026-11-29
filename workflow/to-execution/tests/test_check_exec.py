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

- ISSUE-01: issues/ISSUE-01-api.md | 阻塞于: 无 (与 ISSUE-02 文件重叠) | 承接: 验收1, 验收2
- ISSUE-02: issues/ISSUE-02-audit.md | 阻塞于: ISSUE-01 (等待接口完成) | 承接: 规则2(审计)

## 执行记录

无
"""


def run_with_files(
    exec_md: str,
    issues: dict[str, str],
    product_md: str = PRODUCT_MD,
    extra_files: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "PRODUCT.md").write_text(product_md, encoding="utf-8")
        (root / "EXECUTION.md").write_text(exec_md, encoding="utf-8")
        issues_dir = root / "issues"
        issues_dir.mkdir()
        for name, content in issues.items():
            (issues_dir / name).write_text(content, encoding="utf-8")
        for rel, content in (extra_files or {}).items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(CHECK_EXEC), str(root / "EXECUTION.md"), str(root / "PRODUCT.md")],
            capture_output=True,
            text=True,
        )


class TestCheckExec(unittest.TestCase):
    def test_valid_passes_including_paren_notes_and_nested_fence(self) -> None:
        exec_with_fence = VALID_EXEC + "\n````markdown\n```\n## 假标题\n```\n````\n"
        res = run_with_files(
            exec_with_fence,
            {"ISSUE-01-api.md": VALID_ISSUE, "ISSUE-02-audit.md": VALID_ISSUE},
        )
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_wrong_product_file_without_ac_fails(self) -> None:
        tech_like = "# Technical Spec\n\n## 模块划分\n\n无\n"
        res = run_with_files(
            VALID_EXEC,
            {"ISSUE-01-api.md": VALID_ISSUE, "ISSUE-02-audit.md": VALID_ISSUE},
            product_md=tech_like,
        )
        self.assertEqual(res.returncode, 1)
        self.assertIn("PRODUCT 输入", res.stderr)

    def test_missing_exec_section_and_duplicate_heading_fail(self) -> None:
        bad = VALID_EXEC.replace("## 评审起点\n\n待填\n\n", "")
        res = run_with_files(
            bad,
            {"ISSUE-01-api.md": VALID_ISSUE, "ISSUE-02-audit.md": VALID_ISSUE},
        )
        self.assertEqual(res.returncode, 1)
        self.assertIn("评审起点", res.stderr)

        dup = VALID_EXEC + "\n## 执行记录\n\n重复节\n"
        res2 = run_with_files(
            dup,
            {"ISSUE-01-api.md": VALID_ISSUE, "ISSUE-02-audit.md": VALID_ISSUE},
        )
        self.assertEqual(res2.returncode, 1)
        self.assertIn("重复节", res2.stderr)

    def test_path_traversal_and_id_mismatch_fail(self) -> None:
        traversal = VALID_EXEC.replace("issues/ISSUE-01-api.md", "../outside.md")
        res = run_with_files(
            traversal,
            {"ISSUE-02-audit.md": VALID_ISSUE},
            extra_files={"../outside.md": VALID_ISSUE} if False else {"outside.md": VALID_ISSUE},
        )
        self.assertEqual(res.returncode, 1)
        self.assertIn("路径越界", res.stderr)

        mismatch = VALID_EXEC.replace("issues/ISSUE-01-api.md", "issues/ISSUE-02-audit.md")
        res2 = run_with_files(
            mismatch,
            {"ISSUE-02-audit.md": VALID_ISSUE},
        )
        self.assertEqual(res2.returncode, 1)
        self.assertIn("路径越界", res2.stderr)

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

    def test_paren_excluded_ac_and_dangling_cov_fail(self) -> None:
        # "验收1 (不含 验收2)" must NOT falsely count 验收2 as covered
        fake_cov = VALID_EXEC.replace("承接: 验收1, 验收2", "承接: 验收1 (不含 验收2)")
        res = run_with_files(
            fake_cov,
            {"ISSUE-01-api.md": VALID_ISSUE, "ISSUE-02-audit.md": VALID_ISSUE},
        )
        self.assertEqual(res.returncode, 1)
        self.assertIn("漏覆盖", res.stderr)
        self.assertIn("验收2", res.stderr)

        dangling_cov = VALID_EXEC.replace("承接: 验收1, 验收2", "承接: 验收1, 验收2, 验收99")
        res2 = run_with_files(
            dangling_cov,
            {"ISSUE-01-api.md": VALID_ISSUE, "ISSUE-02-audit.md": VALID_ISSUE},
        )
        self.assertEqual(res2.returncode, 1)
        self.assertIn("悬空承接", res2.stderr)

    def test_typo_dep_dangling_dep_and_cycle_fail(self) -> None:
        typo = VALID_EXEC.replace(
            "阻塞于: ISSUE-01 (等待接口完成)",
            "阻塞于: ISSUE-01, ISUSE-99",
        )
        res = run_with_files(
            typo,
            {"ISSUE-01-api.md": VALID_ISSUE, "ISSUE-02-audit.md": VALID_ISSUE},
        )
        self.assertEqual(res.returncode, 1)
        self.assertIn("依赖格式", res.stderr)

        dangling = VALID_EXEC.replace("阻塞于: ISSUE-01 (等待接口完成)", "阻塞于: ISSUE-99")
        res2 = run_with_files(
            dangling,
            {"ISSUE-01-api.md": VALID_ISSUE, "ISSUE-02-audit.md": VALID_ISSUE},
        )
        self.assertEqual(res2.returncode, 1)
        self.assertIn("悬空依赖", res2.stderr)

        cyclic = VALID_EXEC.replace("阻塞于: 无 (与 ISSUE-02 文件重叠)", "阻塞于: ISSUE-02")
        res3 = run_with_files(
            cyclic,
            {"ISSUE-01-api.md": VALID_ISSUE, "ISSUE-02-audit.md": VALID_ISSUE},
        )
        self.assertEqual(res3.returncode, 1)
        self.assertIn("依赖环", res3.stderr)


if __name__ == "__main__":
    unittest.main()
