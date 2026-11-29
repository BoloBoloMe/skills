"""codebase-map SKILL.md 与元数据核心契约测试."""
from __future__ import annotations

import re
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
SKILL_MD = SKILL_DIR / "SKILL.md"
OPENAI_YAML = SKILL_DIR / "agents" / "openai.yaml"
README_MD = SKILL_DIR.parents[1] / "README.md"

CALL_FORM = "uv run python <skill 目录>/scripts/codebase-map.py"


def skill_text() -> str:
    return SKILL_MD.read_text(encoding="utf-8")


def frontmatter_fields(text: str) -> dict[str, str]:
    lines = text.splitlines()
    assert lines[0] == "---", "SKILL.md 缺 frontmatter 开头"
    end = lines.index("---", 1)
    fields: dict[str, str] = {}
    for line in lines[1:end]:
        match = re.match(r"^([a-z-]+):\s*(.*)$", line)
        if match:
            fields[match.group(1)] = match.group(2).strip()
    return fields


def readme_codebase_map_line() -> str:
    for line in README_MD.read_text(encoding="utf-8").splitlines():
        if "workflow/codebase-map/SKILL.md" in line and line.lstrip().startswith("|"):
            return line
    raise AssertionError("README.md 技能表没有指向 workflow/codebase-map/SKILL.md 的行")


def test_frontmatter_and_openai_yaml():
    fields = frontmatter_fields(skill_text())
    assert fields.get("name") == SKILL_DIR.name
    assert fields.get("disable-model-invocation") == "true"
    assert fields.get("description")
    assert OPENAI_YAML.read_text(encoding="utf-8") == (
        "policy:\n  allow_implicit_invocation: false\n"
    )


def test_readme_row_contract():
    line = readme_codebase_map_line()
    assert "[`codebase-map`]" in line
    assert "代码库结构与依赖可视化" in line
    assert "常驻服务" in line and "手动" in line


def test_three_subcommand_roles_and_no_internal_daemon():
    text = skill_text()
    assert CALL_FORM in text
    assert "_serve-daemon" not in text
    for command in ("build", "serve", "stop"):
        assert re.search(rf"`{command}[ `(|]", text), f"缺子命令 {command}"
    assert "不起服务" in text
    assert "停整个" in text
    assert "delivery_notes" in text and "unparsed_note" in text
    assert "state_mismatch" in text
    assert "tools/stage.py frontend" in text
