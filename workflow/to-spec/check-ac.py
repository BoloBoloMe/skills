# /// script
# requires-python = ">=3.10"
# ///
"""PRODUCT.md 结构化验收标准机检脚本 (纯标准库).

用法: uv run python check-ac.py <PRODUCT.md 路径>
"""

from __future__ import annotations

import re
import sys

EXPECTED_SECTIONS = ["背景", "目标", "非目标", "业务规则", "验收标准", "决策引用"]
FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")
AC_RE = re.compile(r"^- 验收([1-9]\d*) \[([^|\]]+)\|\s*(正常|失败|边界)\s*\]:\s*(.+)$")
REF_RE = re.compile(r"^(目标|规则)([1-9]\d*)$")
WHEN_RE = re.compile(r"(?:^|[\s,;:])当(?!前|日|然|中)\s*\S")
THEN_RE = re.compile(r"(?:[\s,;:])则\s*[^\s.,;:!?]")
AUDIT_END_RE = re.compile(r"\(审计\)\s*\.?$")


def fail_input(detail: str) -> None:
    print(f"[输入] {detail}", file=sys.stderr)
    sys.exit(2)


def strip_fences(markdown: str) -> list[str]:
    out: list[str] = []
    fence_char, fence_len = "", 0
    for line in markdown.splitlines():
        if not fence_char:
            m = FENCE_OPEN_RE.match(line)
            if m and (m.group(1)[0] == "~" or "`" not in line[m.end() :]):
                fence_char, fence_len = m.group(1)[0], len(m.group(1))
                out.append("")
                continue
            out.append(line)
        else:
            s = line.lstrip(" ")
            if (
                len(line) - len(s) <= 3
                and s.startswith(fence_char * fence_len)
                and set(s.rstrip()) == {fence_char}
            ):
                fence_char, fence_len = "", 0
            out.append("")
    return out


def parse_numbered(
    lines: list[tuple[int, str]],
    section_name: str,
    prefix: str,
    required: bool,
    violations: list[str],
) -> tuple[set[int], set[int]]:
    non_empty = [(ln, raw.strip()) for ln, raw in lines if raw.strip()]
    if not non_empty:
        hint = f"至少需要 1 条 `- {prefix}1: <内容>`" if required else "无条目时须显式写 `无`"
        violations.append(f"[空节] `## {section_name}` 不得留空 ({hint})")
        return set(), set()

    if not required and len(non_empty) == 1 and non_empty[0][1] == "无":
        return set(), set()

    item_re = re.compile(rf"^- {prefix}(\d+):\s*(.*)$")
    nums: list[tuple[int, int]] = []
    audit: set[int] = set()
    for lineno, s in non_empty:
        m = item_re.match(s)
        if not m:
            violations.append(
                f"[条目格式] 行 {lineno}: `## {section_name}` 内须严格匹配 `- {prefix}N: <非空正文>`"
            )
            continue
        num_str, body = m.group(1), m.group(2).strip()
        if num_str.startswith("0"):
            violations.append(f"[前导零] 行 {lineno}: `{prefix}{num_str}` 不得含前导零")
            continue
        if not body:
            violations.append(f"[空内容] 行 {lineno}: `{prefix}{num_str}` 缺少正文")
            continue
        n = int(num_str)
        nums.append((lineno, n))
        if prefix == "规则" and AUDIT_END_RE.search(body):
            audit.add(n)

    if required and not nums:
        violations.append(f"[缺失条目] `## {section_name}` 至少需要 1 条 `- {prefix}1: <内容>`")

    expected = 1
    seen: set[int] = set()
    for lineno, n in nums:
        if n in seen:
            violations.append(f"[重复编号] 行 {lineno}: `{prefix}{n}` 重复")
        elif n != expected:
            violations.append(f"[连续编号] 行 {lineno}: 期望 `{prefix}{expected}`, 实际 `{prefix}{n}`")
            expected = n + 1
        else:
            expected += 1
        seen.add(n)
    return seen, audit


def check_product(markdown: str) -> tuple[list[str], int]:
    raw_lines = strip_fences(markdown)
    headings = [
        (idx, m.group(1))
        for idx, line in enumerate(raw_lines, start=1)
        if (m := HEADING_RE.match(line))
    ]

    violations: list[str] = []
    names = [name for _, name in headings]
    if names != EXPECTED_SECTIONS:
        violations.append(
            f"[节结构] 二级标题与顺序必须严格等于 {EXPECTED_SECTIONS}, 实际为 {names}"
        )
        return violations, 0

    sections: dict[str, list[tuple[int, str]]] = {}
    for i, (start_line, name) in enumerate(headings):
        end_line = headings[i + 1][0] - 1 if i + 1 < len(headings) else len(raw_lines)
        sections[name] = [
            (ln, raw_lines[ln - 1]) for ln in range(start_line + 1, end_line + 1)
        ]

    for non_empty_sec in ("背景", "决策引用"):
        if not any(raw.strip() for _, raw in sections[non_empty_sec]):
            violations.append(f"[空节] `## {non_empty_sec}` 不得留空")

    goals, _ = parse_numbered(sections["目标"], "目标", "目标", required=True, violations=violations)
    parse_numbered(sections["非目标"], "非目标", "非目标", required=False, violations=violations)
    rules, audit_rules = parse_numbered(
        sections["业务规则"], "业务规则", "规则", required=False, violations=violations
    )

    covered_goals: set[int] = set()
    covered_rules: set[int] = set()
    ac_nums: list[tuple[int, int]] = []

    for lineno, raw in sections["验收标准"]:
        s = raw.strip()
        if not s:
            continue
        m = AC_RE.match(s)
        if not m:
            violations.append(
                f"[验收格式] 行 {lineno}: 必须匹配 `- 验收N [引用 | 正常/失败/边界]: ...` 且无前导零"
            )
            continue
        n = int(m.group(1))
        refs_raw, _, body = m.group(2), m.group(3), m.group(4).strip()
        ac_nums.append((lineno, n))

        m_when = WHEN_RE.search(body)
        if not m_when or not THEN_RE.search(body[m_when.end() :]):
            violations.append(
                f"[刺激结果] 行 {lineno}: `验收{n}` 正文须依次包含 `当...` (非当前/当日/当然/当中) 与有实词的 `则...`"
            )

        tokens = [t.strip() for t in refs_raw.split(",")]
        if not tokens or any(not t for t in tokens):
            violations.append(f"[引用格式] 行 {lineno}: `验收{n}` 引用列表不得为空或含空项")
            continue
        for tok in tokens:
            rm = REF_RE.match(tok)
            if not rm:
                violations.append(f"[引用格式] 行 {lineno}: `验收{n}` 非法引用 `{tok}`")
                continue
            kind, ref_n = rm.group(1), int(rm.group(2))
            if kind == "目标":
                if ref_n not in goals:
                    violations.append(f"[悬空引用] 行 {lineno}: `验收{n}` 引用了不存在的 `{tok}`")
                else:
                    covered_goals.add(ref_n)
            else:
                if ref_n not in rules:
                    violations.append(f"[悬空引用] 行 {lineno}: `验收{n}` 引用了不存在的 `{tok}`")
                elif ref_n in audit_rules:
                    violations.append(
                        f"[审计隔离] 行 {lineno}: `验收{n}` 禁止引用 `(审计)` 规则 `{tok}`"
                    )
                else:
                    covered_rules.add(ref_n)

    if not ac_nums:
        violations.append("[缺失条目] `## 验收标准` 至少需要 1 条 `- 验收1 [...]`")
    else:
        expected = 1
        seen_ac: set[int] = set()
        for lineno, n in ac_nums:
            if n in seen_ac:
                violations.append(f"[重复编号] 行 {lineno}: `验收{n}` 重复")
            elif n != expected:
                violations.append(f"[连续编号] 行 {lineno}: 期望 `验收{expected}`, 实际 `验收{n}`")
                expected = n + 1
            else:
                expected += 1
            seen_ac.add(n)

    missing_goals = [f"目标{g}" for g in sorted(goals - covered_goals)]
    if missing_goals:
        violations.append(f"[漏覆盖] 以下目标未被任何验收标准引用: {', '.join(missing_goals)}")

    missing_rules = [f"规则{r}" for r in sorted((rules - audit_rules) - covered_rules)]
    if missing_rules:
        violations.append(f"[漏覆盖] 以下非审计规则未被任何验收标准引用: {', '.join(missing_rules)}")

    return violations, len(ac_nums)


def main() -> int:
    if len(sys.argv) != 2:
        fail_input("用法: uv run python check-ac.py <PRODUCT.md 路径>")
    try:
        with open(sys.argv[1], encoding="utf-8") as f:
            markdown = f.read()
    except OSError as e:
        fail_input(f"无法读取 {sys.argv[1]}: {e}")

    violations, count = check_product(markdown)
    if violations:
        for item in violations:
            print(item, file=sys.stderr)
        return 1
    print(f"check-ac: 通过 - {count} 条验收标准")
    return 0


if __name__ == "__main__":
    sys.exit(main())
