# /// script
# requires-python = ">=3.10"
# ///
"""EXECUTION.md 与 issues/ 覆盖及无环依赖机检脚本 (纯标准库).

用法: uv run python check-exec.py <EXECUTION.md 路径> <PRODUCT.md 路径>
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

EXEC_REQUIRED = ["权威输入", "评审起点", "全局边界与完成定义", "任务图与覆盖矩阵", "执行记录"]
ISSUE_REQUIRED = ["状态与依赖", "交付目标与依据", "代码定位与边界增量", "验证契约与入口", "交付证据"]
FENCE_RE = re.compile(r"^```[^\n]*\n.*?^```", re.S | re.M)
HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")
ROW_RE = re.compile(
    r"^-\s+(ISSUE-\d+):\s*`?([^`|]+?)`?\s*\|\s*阻塞于:\s*([^|]+?)\s*\|\s*承接:\s*(.+)$"
)
ISSUE_ID_RE = re.compile(r"ISSUE-\d+")
AC_DEF_RE = re.compile(r"^- 验收([1-9]\d*)\s*\[")
RULE_DEF_RE = re.compile(r"^-\s+规则([1-9]\d*)\s*:\s*(.*)$")
COV_TOKEN_RE = re.compile(r"(验收[1-9]\d*|规则[1-9]\d*)")


def fail_input(detail: str) -> None:
    print(f"[输入] {detail}", file=sys.stderr)
    sys.exit(2)


def extract_sections(markdown: str) -> dict[str, list[tuple[int, str]]]:
    stripped = FENCE_RE.sub(lambda m: "\n" * m.group(0).count("\n"), markdown)
    raw_lines = stripped.splitlines()
    headings = [(i, m.group(1)) for i, ln in enumerate(raw_lines, 1) if (m := HEADING_RE.match(ln))]
    out: dict[str, list[tuple[int, str]]] = {}
    for idx, (start, name) in enumerate(headings):
        end = headings[idx + 1][0] - 1 if idx + 1 < len(headings) else len(raw_lines)
        out[name] = [(ln, raw_lines[ln - 1]) for ln in range(start + 1, end + 1)]
    return out


def required_product_items(product_md: str) -> set[str]:
    sections = extract_sections(product_md)
    needed: set[str] = set()
    for _, line in sections.get("验收标准", []):
        if m := AC_DEF_RE.match(line.strip()):
            needed.add(f"验收{m.group(1)}")
    for _, line in sections.get("业务规则", []):
        if m := RULE_DEF_RE.match(line.strip()):
            if "(审计)" in m.group(2):
                needed.add(f"规则{m.group(1)}")
    return needed


def check_execution(exec_path: Path, product_path: Path) -> list[str]:
    exec_md = exec_path.read_text(encoding="utf-8")
    product_md = product_path.read_text(encoding="utf-8")
    sections = extract_sections(exec_md)
    violations: list[str] = []

    for h in EXEC_REQUIRED:
        if h not in sections:
            violations.append(f"[EXECUTION 必备节] 缺少 `## {h}`")
    if "任务图与覆盖矩阵" not in sections:
        return violations

    deps: dict[str, list[tuple[int, str]]] = {}
    covered: set[str] = set()
    base_dir = exec_path.parent

    for lineno, raw in sections["任务图与覆盖矩阵"]:
        s = raw.strip()
        if not s:
            continue
        m = ROW_RE.match(s)
        if not m:
            violations.append(
                f"[矩阵格式] 行 {lineno}: 应为 `- ISSUE-NN: issues/ISSUE-NN-<slug>.md | 阻塞于: ... | 承接: ...`"
            )
            continue
        issue_id, rel_path, dep_part, cov_part = (g.strip() for g in m.groups())
        if issue_id in deps:
            violations.append(f"[重复 ISSUE] 行 {lineno}: `{issue_id}` 重复出现")
            continue

        issue_file = (base_dir / rel_path).resolve()
        if not issue_file.is_file():
            violations.append(f"[缺失文件] 行 {lineno}: `{rel_path}` 不存在")
        else:
            issue_secs = extract_sections(issue_file.read_text(encoding="utf-8"))
            missing_h = [h for h in ISSUE_REQUIRED if h not in issue_secs]
            if missing_h:
                violations.append(
                    f"[ISSUE 必备节] `{rel_path}` 缺少: {', '.join(f'## {h}' for h in missing_h)}"
                )

        blockers = [] if dep_part == "无" else ISSUE_ID_RE.findall(dep_part)
        if dep_part != "无" and not blockers:
            violations.append(f"[依赖格式] 行 {lineno}: `{issue_id}` 阻塞于写 `{dep_part}` 但未解析出 ISSUE-NN")
        deps[issue_id] = [(lineno, b) for b in blockers]
        covered.update(COV_TOKEN_RE.findall(cov_part))

    if not deps:
        violations.append("[空任务图] `## 任务图与覆盖矩阵` 至少需要 1 个 ISSUE")

    for issue_id, blist in deps.items():
        for lineno, target in blist:
            if target not in deps:
                violations.append(f"[悬空依赖] 行 {lineno}: `{issue_id}` 阻塞于不存在的 `{target}`")

    state: dict[str, int] = {}

    def dfs(node: str, stack: list[str]) -> None:
        state[node] = 1
        stack.append(node)
        for _, nxt in deps.get(node, []):
            if nxt not in deps:
                continue
            if state.get(nxt, 0) == 1:
                cycle = " -> ".join(stack[stack.index(nxt) :] + [nxt])
                violations.append(f"[依赖环] 检测到阻塞环: {cycle}")
            elif state.get(nxt, 0) == 0:
                dfs(nxt, stack)
        stack.pop()
        state[node] = 2

    for node in deps:
        if state.get(node, 0) == 0:
            dfs(node, [])

    missing_cov = sorted(required_product_items(product_md) - covered)
    if missing_cov:
        violations.append(f"[漏覆盖] PRODUCT.md 以下条目未被任何 ISSUE 承接: {', '.join(missing_cov)}")

    return violations


def main() -> int:
    if len(sys.argv) != 3:
        fail_input("用法: uv run python check-exec.py <EXECUTION.md 路径> <PRODUCT.md 路径>")
    exec_path, product_path = Path(sys.argv[1]), Path(sys.argv[2])
    for p in (exec_path, product_path):
        if not p.is_file():
            fail_input(f"文件不存在: {p}")
    violations = check_execution(exec_path, product_path)
    if violations:
        for item in violations:
            print(item, file=sys.stderr)
        return 1
    print("check-exec: 通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
