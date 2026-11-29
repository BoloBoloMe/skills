"""workflow/to-spec/check-ac.py 与 check-tech.py 的纯标准库单元测试."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
CHECK_AC = SKILL_DIR / "check-ac.py"
CHECK_TECH = SKILL_DIR / "check-tech.py"

VALID_PRODUCT = """# 补发优惠券 Product Spec

## 背景

客服需要直接为已支付订单补发优惠券.

## 目标

- 目标1: 客服可在后台直接补发优惠券.

## 非目标

- 非目标1: 不做批量补券.

## 业务规则

- 规则1: 补券面额不得超过原订单实付金额.
- 规则2: 同一订单累计补发不超过 3 次.
- 规则3: 本变更不新增第三方依赖. (审计)

## 验收标准

- 验收1 [目标1, 规则1 | 正常]: 假定订单已支付, 当客服提交补券且面额不超实付金额, 则补发成功并写入操作记录.
- 验收2 [规则1 | 失败]: 当客服提交的补券面额超过原订单实付金额, 则拒绝补发并提示超出实付上限.
- 验收3 [规则2 | 边界]: 假定同一订单已补发 3 次, 当客服再次提交补券, 则拒绝补发并提示已达次数上限.

## 决策引用

- DECISIONS.md: 决策1, 决策2
"""

VALID_TECH = """# 补发优惠券 Technical Spec

## 模块划分

- coupon-service: 负责补券额度与次数校验及落库.

## 模块接口

- POST /api/coupons/reissue

## 接缝与依赖

- 订单库: 本地可替换 (真实数据库实例).

## 验证方案

- 组1 (接口行为, 覆盖 验收1~验收3): 从 HTTP 入口调用, 使用隔离真实库, 留存请求与数据库记录.
- 组2 (依赖审计, 覆盖 规则3): 静态核对依赖清单与锁文件 diff.

## 决策引用

- DECISIONS.md: 决策1
"""


def run_checker(script: Path, content: str) -> subprocess.CompletedProcess[str]:
    with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8", delete=False) as tf:
        tf.write(content)
        path = Path(tf.name)
    try:
        return subprocess.run(
            [sys.executable, str(script), str(path)],
            capture_output=True,
            text=True,
        )
    finally:
        path.unlink(missing_ok=True)


class TestCheckAc(unittest.TestCase):
    def test_valid_product_passes(self) -> None:
        res = run_checker(CHECK_AC, VALID_PRODUCT)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("通过", res.stdout)

    def test_valid_without_rules_or_non_goals(self) -> None:
        doc = """# Minimal Product Spec

## 背景

背景说明.

## 目标

- 目标1: 达成目标.

## 非目标

无

## 业务规则

无

## 验收标准

- 验收1 [目标1 | 正常]: 当提交请求, 则返回成功.

## 决策引用

无
"""
        res = run_checker(CHECK_AC, doc)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_four_backtick_nested_fence_passes(self) -> None:
        nested = VALID_PRODUCT.replace(
            "客服需要直接为已支付订单补发优惠券.",
            "客服需要直接为已支付订单补发优惠券.\n\n````markdown\n```text\n## 假标题\n```\n````",
        )
        res = run_checker(CHECK_AC, nested)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_missing_or_reordered_section_fails(self) -> None:
        bad = VALID_PRODUCT.replace("## 非目标\n\n- 非目标1: 不做批量补券.\n\n", "")
        res = run_checker(CHECK_AC, bad)
        self.assertEqual(res.returncode, 1)
        self.assertIn("节结构", res.stderr)

        swapped = (
            VALID_PRODUCT.replace("## 目标", "## TMP")
            .replace("## 非目标", "## 目标")
            .replace("## TMP", "## 非目标")
        )
        res2 = run_checker(CHECK_AC, swapped)
        self.assertEqual(res2.returncode, 1)
        self.assertIn("节结构", res2.stderr)

    def test_empty_sections_fail(self) -> None:
        for old, repl in (
            ("客服需要直接为已支付订单补发优惠券.", ""),
            ("- 非目标1: 不做批量补券.", ""),
            ("- DECISIONS.md: 决策1, 决策2", ""),
        ):
            res = run_checker(CHECK_AC, VALID_PRODUCT.replace(old, repl))
            self.assertEqual(res.returncode, 1, f"expected fail for empty section replacing {old!r}")
            self.assertIn("空节", res.stderr)

    def test_malformed_item_not_silently_skipped(self) -> None:
        bad_rule_prefix = VALID_PRODUCT.replace(
            "- 规则3: 本变更不新增第三方依赖. (审计)",
            "- 规则3: 本变更不新增第三方依赖. (审计)\n- 业务规则4: 误写前缀.",
        )
        res = run_checker(CHECK_AC, bad_rule_prefix)
        self.assertEqual(res.returncode, 1)
        self.assertIn("条目格式", res.stderr)

        unnumbered_goal = VALID_PRODUCT.replace(
            "- 目标1: 客服可在后台直接补发优惠券.",
            "- 目标1: 客服可在后台直接补发优惠券.\n- 支持导出",
        )
        res2 = run_checker(CHECK_AC, unnumbered_goal)
        self.assertEqual(res2.returncode, 1)
        self.assertIn("条目格式", res2.stderr)

    def test_gap_and_leading_zero_fail(self) -> None:
        gap = VALID_PRODUCT.replace("- 验收2 ", "- 验收4 ")
        res = run_checker(CHECK_AC, gap)
        self.assertEqual(res.returncode, 1)
        self.assertIn("连续编号", res.stderr)

        leading = VALID_PRODUCT.replace("- 目标1:", "- 目标01:")
        res2 = run_checker(CHECK_AC, leading)
        self.assertEqual(res2.returncode, 1)
        self.assertIn("前导零", res2.stderr)

        leading_ac = VALID_PRODUCT.replace("- 验收1 ", "- 验收01 ")
        res3 = run_checker(CHECK_AC, leading_ac)
        self.assertEqual(res3.returncode, 1)

    def test_missing_or_fake_when_or_empty_then_fails(self) -> None:
        no_then = VALID_PRODUCT.replace("则补发成功并写入操作记录.", "补发成功并遵守规则1.")
        res = run_checker(CHECK_AC, no_then)
        self.assertEqual(res.returncode, 1)
        self.assertIn("刺激结果", res.stderr)

        static_when = VALID_PRODUCT.replace(
            "当客服提交的补券面额超过原订单实付金额, 则拒绝补发并提示超出实付上限.",
            "当前系统面额超限, 则拒绝补发.",
        )
        res2 = run_checker(CHECK_AC, static_when)
        self.assertEqual(res2.returncode, 1)
        self.assertIn("刺激结果", res2.stderr)

        empty_then = VALID_PRODUCT.replace(
            "则拒绝补发并提示超出实付上限.",
            "则.",
        )
        res3 = run_checker(CHECK_AC, empty_then)
        self.assertEqual(res3.returncode, 1)
        self.assertIn("刺激结果", res3.stderr)

        reversed_wt = VALID_PRODUCT.replace(
            "当客服提交的补券面额超过原订单实付金额, 则拒绝补发并提示超出实付上限.",
            "则拒绝补发, 当客服提交超额补券.",
        )
        res4 = run_checker(CHECK_AC, reversed_wt)
        self.assertEqual(res4.returncode, 1)
        self.assertIn("刺激结果", res4.stderr)

    def test_dangling_reference_fails(self) -> None:
        bad = VALID_PRODUCT.replace("[目标1, 规则1 | 正常]", "[目标1, 规则99 | 正常]")
        res = run_checker(CHECK_AC, bad)
        self.assertEqual(res.returncode, 1)
        self.assertIn("悬空引用", res.stderr)

    def test_audit_rule_only_end_of_line_and_isolated(self) -> None:
        bad = VALID_PRODUCT.replace("[目标1, 规则1 | 正常]", "[目标1, 规则1, 规则3 | 正常]")
        res = run_checker(CHECK_AC, bad)
        self.assertEqual(res.returncode, 1)
        self.assertIn("审计隔离", res.stderr)

        # Mid-line (审计) is NOT treated as an audit rule, so omitting it from AC must trigger uncovered error
        mid_line = VALID_PRODUCT.replace(
            "- 规则3: 本变更不新增第三方依赖. (审计)",
            "- 规则3: (审计) 词写在中间的普通规则.",
        )
        res2 = run_checker(CHECK_AC, mid_line)
        self.assertEqual(res2.returncode, 1)
        self.assertIn("规则3", res2.stderr)

    def test_uncovered_goal_or_rule_fails(self) -> None:
        uncovered_goal = VALID_PRODUCT.replace(
            "- 目标1: 客服可在后台直接补发优惠券.",
            "- 目标1: 客服可在后台直接补发优惠券.\n- 目标2: 财务可导出补券流水.",
        )
        res = run_checker(CHECK_AC, uncovered_goal)
        self.assertEqual(res.returncode, 1)
        self.assertIn("目标2", res.stderr)

        uncovered_rule = VALID_PRODUCT.replace(
            "- 规则2: 同一订单累计补发不超过 3 次.",
            "- 规则2: 同一订单累计补发不超过 3 次.\n- 规则4: 未实名账号禁止补券.",
        )
        res2 = run_checker(CHECK_AC, uncovered_rule)
        self.assertEqual(res2.returncode, 1)
        self.assertIn("规则4", res2.stderr)

    def test_stray_line_in_ac_section_fails(self) -> None:
        stray = VALID_PRODUCT.replace("## 验收标准\n", "## 验收标准\n\n一些散文说明.\n")
        res = run_checker(CHECK_AC, stray)
        self.assertEqual(res.returncode, 1)
        self.assertIn("验收格式", res.stderr)


class TestCheckTech(unittest.TestCase):
    def test_valid_tech_passes(self) -> None:
        res = run_checker(CHECK_TECH, VALID_TECH)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_four_backtick_nested_fence_passes(self) -> None:
        nested = VALID_TECH + "\n````markdown\n```\n## 非法示例节\n```\n````\n"
        res = run_checker(CHECK_TECH, nested)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_missing_verification_plan_section_fails(self) -> None:
        bad = VALID_TECH.replace(
            "## 验证方案\n\n- 组1 (接口行为, 覆盖 验收1~验收3): 从 HTTP 入口调用, 使用隔离真实库, 留存请求与数据库记录.\n- 组2 (依赖审计, 覆盖 规则3): 静态核对依赖清单与锁文件 diff.\n\n",
            "",
        )
        res = run_checker(CHECK_TECH, bad)
        self.assertEqual(res.returncode, 1)
        self.assertIn("验证方案", res.stderr)

    def test_wrong_section_order_fails(self) -> None:
        bad = (
            VALID_TECH.replace("## 验证方案", "## TMP")
            .replace("## 决策引用", "## 验证方案")
            .replace("## TMP", "## 决策引用")
        )
        res = run_checker(CHECK_TECH, bad)
        self.assertEqual(res.returncode, 1)
        self.assertIn("节序", res.stderr)


if __name__ == "__main__":
    unittest.main()
