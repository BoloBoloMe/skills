"""present skill 核心契约测试."""

import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent


def read_skill() -> str:
    return (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")


class TestSkillContract(unittest.TestCase):
    def test_user_invocation_frontmatter(self):
        skill = read_skill()
        self.assertIn("name: present", skill)
        self.assertIn("disable-model-invocation: true", skill)
        description = next(line for line in skill.splitlines() if line.startswith("description:"))
        self.assertIn("展示", description)
        self.assertIn("局域网地址", description)

    def test_single_delivery_path_and_retired_artifacts(self):
        skill = read_skill()
        self.assertFalse((SKILL_DIR / "REMOTE.md").exists())
        self.assertFalse((SKILL_DIR / "scripts" / "browser_session.py").exists())
        for forbidden in ("REMOTE.md", "browser_session.py", "ssh -L"):
            self.assertNotIn(forbidden, skill)
        for required in ("只有一条交付路径", "scripts/embed_mermaid.py", "scripts/check_page.py", "scripts/web_server.py"):
            self.assertIn(required, skill)

    def test_diagram_and_self_check_guardrails(self):
        skill = read_skill()
        self.assertIn('<pre class="mermaid">', skill)
        self.assertIn("默认隐藏容器", skill)
        self.assertIn("display:none", skill)
        self.assertIn("只渲染一次", skill)
        self.assertIn("自检失败", skill)
        self.assertIn("真实渲染", skill)
        self.assertIn("render_unverified", skill)

    def test_host_container_lan_url_and_stop_guardrails(self):
        skill = read_skill()
        for token in (
            "--bind 0.0.0.0",
            "49152-65534",
            "--lan-host",
            "~/.agents/sandbox-worktree/lan-address",
            "--fixed-port",
            "8800",
            "SWT_HOST_LAN_IP",
            "SWT_HOST_WEB_PORT",
            "stop",
        ):
            self.assertIn(token, skill)


if __name__ == "__main__":
    unittest.main()
