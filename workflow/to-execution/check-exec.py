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
FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")
ROW_RE = re.compile(
    r"^-\s+(ISSUE-\d+):\s*`?([^`|]+?)`?\s*\|\s*阻塞于:\s*([^|]+?)\s*\|\s*承接:\s*(.+)$"
)
ISSUE_ID_RE = re.compile(r"^ISSUE-\d+$")
COV_ITEM_RE = re.compile(r"^(验收|规则)([1-9]\d*)$")
PAREN_TAIL_RE = re.compile(r"\s*\([^()]*\)\s*$")
AC_DEF_RE = re.compile(r"^- 验收([1-9]\d*)\s*\[")
RULE_DEF_RE = re.compile(r"^- 规则([1-9]\d*):\s*(.*)$")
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


def extract_sections(
    markdown: str,
) -> tuple[dict[str, list[tuple[int, str]]], list[tuple[int, str]]]:
    raw_lines = strip_fences(markdown)
    headings = [
        (i, m.group(1))
        for i, ln in enumerate(raw_lines, 1)
        if (m := HEADING_RE.match(ln))
    ]
    out: dict[str, list[tuple[int, str]]] = {}
    duplicates: list[tuple[int, str]] = []
    for idx, (start, name) in enumerate(headings):
        end = headings[idx + 1][0] - 1 if idx + 1 < len(headings) else len(raw_lines)
        if name in out:
            duplicates.append((start, name))
            continue
        out[name] = [(ln, raw_lines[ln - 1]) for ln in range(start + 1, end + 1)]
    return out, duplicates


def strip_paren_note(text: str) -> str:
    return PAREN_TAIL_RE.sub("", text.strip()).strip()


def parse_product_items(product_md: str) -> tuple[set[str], set[str], set[str]]:
    sections, _ = extract_sections(product_md)
    ac_items: set[str] = set()
    audit_rules: set[str] = set()
    all_rules: set[str] = set()
    for _, line in sections.get("验收标准", []):
        if m := AC_DEF_RE.match(line.strip()):
            ac_items.add(f"验收{m.group(1)}")
    for _, line in sections.get("业务规则", []):
        if m := RULE_DEF_RE.match(line.strip()):
            rid = f"规则{m.group(1)}"
            all_rules.add(rid)
            if AUDIT_END_RE.search(m.group(2).strip()):
                audit_rules.add(rid)
    return ac_items, audit_rules, ac_items | all_rules


def check_execution(exec_path: Path, product_path: Path) -> list[str]:
    exec_md = exec_path.read_text(encoding="utf-8")
    product_md = product_path.read_text(encoding="utf-8")
    sections, exec_dups = extract_sections(exec_md)
    violations: list[str] = []

    for lineno, name in exec_dups:
        violations.append(f"[重复节] EXECUTION.md 行 {lineno}: `## {name}` 重复出现")

    ac_items, audit_rules, valid_refs = parse_product_items(product_md)
    if not ac_items:
        violations.append(
            "[PRODUCT 输入] PRODUCT.md 未找到任何 `- 验收N [...]` 条目 (请确认第 2 参数为合法 PRODUCT.md)"
        )

    for h in EXEC_REQUIRED:
        if h not in sections:
            violations.append(f"[EXECUTION 必备节] 缺少 `## {h}`")
    if "任务图与覆盖矩阵" not in sections:
        return violations

    deps: dict[str, list[tuple[int, str]]] = {}
    covered: set[str] = set()
    base_dir = exec_path.parent
    issues_root = (base_dir / "issues").resolve()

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

        path_re = re.compile(rf"^issues/{re.escape(issue_id)}-[a-z0-9][a-z0-9-]*\.md$")
        if not path_re.match(rel_path):
            violations.append(
                f"[路径越界] 行 {lineno}: `{rel_path}` 必须为 `issues/{issue_id}-<slug>.md` 相对路径"
            )
        else:
            issue_file = (base_dir / rel_path).resolve()
            if issue_file.parent != issues_root or not issue_file.is_file():
                violations.append(f"[缺失文件] 行 {lineno}: `{rel_path}` 不存在")
            else:
                issue_secs, issue_dups = extract_sections(issue_file.read_text(encoding="utf-8"))
                for dline, dname in issue_dups:
                    violations.append(f"[重复节] `{rel_path}` 行 {dline}: `## {dname}` 重复出现")
                missing_h = [h for h in ISSUE_REQUIRED if h not in issue_secs]
                if missing_h:
                    violations.append(
                        f"[ISSUE 必备节] `{rel_path}` 缺少: {', '.join(f'## {h}' for h in missing_h)}"
                    )

        blockers: list[tuple[int, str]] = []
        if strip_paren_note(dep_part) != "无":
            dep_tokens = [t.strip() for t in dep_part.split(",")]
            if not dep_tokens or any(not t for t in dep_tokens):
                violations.append(f"[依赖格式] 行 {lineno}: `{issue_id}` 阻塞列表含空项")
            else:
                for raw_tok in dep_tokens:
                    tok = strip_paren_note(raw_tok)
                    if not ISSUE_ID_RE.match(tok):
                        violations.append(
                            f"[依赖格式] 行 {lineno}: `{issue_id}` 非法阻塞项 `{raw_tok}`"
                        )
                    else:
                        blockers.append((lineno, tok))
        deps[issue_id] = blockers

        if strip_paren_note(cov_part) != "无":
            cov_tokens = [t.strip() for t in cov_part.split(",")]
            if not cov_tokens or any(not t for t in cov_tokens):
                violations.append(f"[承接格式] 行 {lineno}: `{issue_id}` 承接列表含空项")
            else:
                for raw_tok in cov_tokens:
                    tok = strip_paren_note(raw_tok)
                    if not COV_ITEM_RE.match(tok):
                        violations.append(
                            f"[承接格式] 行 {lineno}: `{issue_id}` 非法承接项 `{raw_tok}`"
                        )
                    elif valid_refs and tok not in valid_refs:
                        violations.append(
                            f"[悬空承接] 行 {lineno}: `{issue_id}` 承接了 PRODUCT.md 中不存在的 `{tok}`"
                        )
                    else:
                        covered.add(tok)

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

    missing_cov = sorted((ac_items | audit_rules) - covered)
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
