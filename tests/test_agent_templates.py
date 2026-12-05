"""agent 模板快层和安全接缝测试.

不创建容器, 不读取真实 Key, 不改 host agent 配置. 容器/网关验收另用一次性隔离夹具.
"""
from __future__ import annotations

import importlib.util
import hashlib
import json
import os
import shutil
import stat
import subprocess
import re
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SWT_ROOT = ROOT / "workflow/use-sandbox-worktree"
SCRIPTS = SWT_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class TemplateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from agent_config import common, template
        cls.templates = template
        cls.common = common
        cls.image = load("swt_image_prep", SCRIPTS / "image-prep.py")

    def test_generated_base_shell_and_manifest_extraction(self):
        text = self.image.generate_base_containerfile()
        self.assertNotIn("\x01", text)
        self.assertNotIn("{{", text)
        self.assertNotIn("}}", text)
        runs = []
        pending = None
        for line in text.splitlines():
            if pending is not None:
                pending += "\n" + line
            elif line.startswith("RUN "):
                pending = line[4:]
            elif line and not line.startswith("#"):
                self.assertRegex(line, r"^(FROM|COPY|ARG|LABEL|EXPOSE|ENTRYPOINT) ")
            if pending is not None and not line.endswith("\\"):
                runs.append(pending)
                pending = None
        self.assertIsNone(pending, "RUN 续行未结束")
        self.assertGreater(len(runs), 10)
        for script in runs:
            result = subprocess.run(["sh", "-n"], input=script, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
        script = next(script for script in runs if "AGY-PIN-MISMATCH" in script)
        assignments = re.findall(r"^\s*(version|url|sha512)=(.*?); \\$", script, re.M)
        self.assertEqual([key for key, _ in assignments], ["version", "url", "sha512"])
        manifest = '{"version":"1.5.24","url":"https://example.invalid/payload","sha512":"abc123"}'
        extract = "manifest='" + manifest + "'\n" + "\n".join(key + "=" + value for key, value in assignments)
        result = subprocess.run(["sh"], input=extract + '\nprintf "%s\\n" "$version" "$url" "$sha512"',
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["1.5.24", "https://example.invalid/payload", "abc123"])
        self.assertIn(f"@anthropic-ai/claude-code@{self.image.CLAUDE_CODE_VERSION}", text)
        self.assertIn("/home/bolo/.claude", text)
        self.assertIn("/home/bolo/.gemini", text)
        self.assertIn("ln -s /home/bolo/.agents/skills /home/bolo/.claude/skills", text)
        entries = self.image.parse_requirements(self.image.DEFAULT_BASE_REQUIREMENTS)
        link_entry = next(entry for entry in entries if entry.name == "claude-skills-link")
        self.assertEqual((link_entry.op, link_entry.version), ("==", "1"))
        self.assertIn("/home/bolo/.claude/skills", link_entry.probe)
        self.assertIn("/home/bolo/.agents/skills", link_entry.probe)

    def test_generated_agy_install_pin_checksum_and_marker(self):
        text = self.image.generate_base_containerfile()
        script = text.split("RUN set -eux;", 1)[1].split("\nLABEL ", 1)[0]
        with tempfile.TemporaryDirectory(prefix="agy-install-") as directory:
            root = Path(directory)
            for name in ("bin", "real-bin", "wrappers", "etc", "tmp"):
                (root / name).mkdir()
            payload = root / "payload"
            payload.write_bytes(b"fake executable fixture, not a real credential\n")
            manifest = root / "manifest.json"
            curl = root / "bin/curl"
            curl.write_text('#!/bin/sh\nif [ "$2" = "-o" ]; then cp "$PAYLOAD" "$3"; else cat "$MANIFEST"; fi\n')
            curl.chmod(0o755)
            script = script.replace("/tmp/agy-payload", str(root / "tmp/agy-payload"))
            script = script.replace("/tmp/antigravity", str(root / "tmp/antigravity"))
            script = script.replace("/opt/swt-agent-bin", str(root / "real-bin"))
            script = script.replace("/usr/local/bin", str(root / "wrappers"))
            script = script.replace("/etc/swt-agy-support", str(root / "etc/support"))
            env = dict(os.environ, PATH=str(root / "bin") + os.pathsep + os.environ["PATH"],
                       PAYLOAD=str(payload), MANIFEST=str(manifest), AGY_CLI_VERSION="1.5.24")
            checksum = hashlib.sha512(payload.read_bytes()).hexdigest()
            for version, digest, success in (("9.9.9", checksum, False),
                                               ("1.5.24", "0" * 128, False),
                                               ("1.5.24", checksum, True)):
                with self.subTest(version=version, checksum_ok=digest == checksum):
                    manifest.write_text(json.dumps({"version": version, "url": "https://example.invalid/agy", "sha512": digest}))
                    result = subprocess.run(["sh", "-e"], input=script, text=True,
                                            capture_output=True, env=env)
                    self.assertEqual(result.returncode == 0, success, result.stderr)
                    self.assertEqual((root / "etc/support").exists(), success)
                    if success:
                        self.assertEqual((root / "real-bin/agy").read_bytes(), payload.read_bytes())
                        self.assertEqual((root / "etc/support").read_text(), "1\n")

    def test_static_template_renders_four_clients_without_secrets(self):
        bundle = self.templates.load("cliproxyapi")
        files = self.templates.render(bundle)
        self.assertEqual(set(files), {
            ".pi/agent/models.json", ".pi/agent/settings.overlay.json",
            ".codex/config.toml", ".codex/models.json", ".kimi-code/config.toml",
            ".claude/settings.json",
        })
        combined = "\n".join(files.values())
        for forbidden in (
            "management_key", "ai-work", "CHANG_ZHI_AI_WORK", "auth.json",
            "client_api_key", "!jq", "127.0.0.1:8317", "ANTHROPIC_AUTH_TOKEN",
        ):
            self.assertNotIn(forbidden, combined)
        pi_models = json.loads(files[".pi/agent/models.json"])
        self.assertEqual(pi_models["providers"]["cli"]["apiKey"], "$" + self.common.KEY_ENV)
        codex = tomllib.loads(files[".codex/config.toml"])
        codex_provider = codex["model_providers"][codex["model_provider"]]
        self.assertEqual(codex_provider["env_key"], self.common.KEY_ENV)
        self.assertNotIn("experimental_bearer_token", codex_provider)
        kimi = tomllib.loads(files[".kimi-code/config.toml"])
        for provider in kimi["providers"].values():
            self.assertEqual(provider["api_key_env"], self.common.KEY_ENV)
            self.assertNotIn("api_key", provider)
        claude = json.loads(files[".claude/settings.json"])
        self.assertEqual(claude["env"]["ANTHROPIC_BASE_URL"], "http://host.containers.internal:8317")
        self.assertEqual(claude["env"]["CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY"], "1")
        self.assertEqual(claude["env"]["ANTHROPIC_DEFAULT_OPUS_MODEL"], "claude-opus-5")
        self.assertEqual(claude["env"]["ANTHROPIC_DEFAULT_SONNET_MODEL"], "claude-sonnet-4-6")
        self.assertEqual(claude["env"]["ANTHROPIC_DEFAULT_HAIKU_MODEL"], "claude-haiku-4-5")
        self.assertEqual(claude["model"], "claude-opus-5")
        self.assertEqual(claude["permissions"]["defaultMode"], "bypassPermissions")
        self.assertTrue(claude["skipDangerousModePermissionPrompt"])
        models = pi_models["providers"]["cli"]["models"]
        self.assertEqual({m["api"] for m in models}, {"openai-responses", "openai-completions"})
        self.assertIn("defaultModel", json.loads(files[".pi/agent/settings.overlay.json"]))

    def test_legacy_template_without_claude_defaults_still_renders_cleanly(self):
        bundle = self.templates.load("cliproxyapi")
        legacy_template = json.loads(json.dumps(bundle["template"]))
        legacy_template["defaults"].pop("claude")
        files = self.templates.render({"template": legacy_template, "catalog": bundle["catalog"]})
        self.assertNotIn(".claude/settings.json", files)

    def test_invalid_claude_defaults_rejected(self):
        bundle = self.templates.load("cliproxyapi")
        bad_model = json.loads(json.dumps(bundle["template"]))
        bad_model["defaults"]["claude"]["model"] = "bad model!"
        with self.assertRaises(self.common.TemplateError):
            self.templates.validate(bad_model, bundle["catalog"])
        bad_key = json.loads(json.dumps(bundle["template"]))
        bad_key["defaults"]["claude"]["extra"] = "nope"
        with self.assertRaises(self.common.TemplateError):
            self.templates.validate(bad_key, bundle["catalog"])

    def test_snapshot_is_immutable_and_tamper_detected(self):
        bundle = self.templates.load("cliproxyapi")
        root = Path(tempfile.mkdtemp(prefix="swt-agent-template-test-"))
        self.addCleanup(shutil.rmtree, root, True)
        snapshot = self.templates.freeze(root / "snapshot.json", bundle)
        self.assertEqual(snapshot, self.templates.read_snapshot(root / "snapshot.json"))
        changed = json.loads((root / "snapshot.json").read_text())
        changed["files"][".codex/config.toml"] += "\nmodel = \"other\"\n"
        (root / "snapshot.json").write_text(json.dumps(changed), encoding="utf-8")
        with self.assertRaises(self.common.TemplateError):
            self.templates.read_snapshot(root / "snapshot.json")
        with self.assertRaises(self.common.TemplateError):
            self.templates.freeze(root / "snapshot.json", bundle)

    def test_filtered_env_is_explicit_and_does_not_leak_values(self):
        env, removed = self.common.filtered_env({
            "CHANG_ZHI_AI_WORK": "secret-a",
            "OPENAI_API_KEY": "secret-b",
            "MY_BUSINESS_KEY": "business-value",
            "PATH": "/bin",
        })
        self.assertEqual(removed, ["CHANG_ZHI_AI_WORK", "OPENAI_API_KEY"])
        self.assertEqual(env["MY_BUSINESS_KEY"], "business-value")
        self.assertNotIn("secret", json.dumps(env))

    def test_image_contract_does_not_copy_host_model_or_oauth(self):
        text = self.image.generate_base_containerfile()
        self.assertIn(f'run.sandbox-worktree.agent-template-contract="{self.common.CONTRACT}"', text)
        self.assertIn("/home/bolo/.codex/config.toml", text)
        self.assertNotIn("ai-work", text)
        self.assertNotIn("CHANG_ZHI_AI_WORK", text)
        self.assertNotIn("COPY pi-agent/models.json", text)
        self.assertIn("COPY agent-tools/ /opt/swt-agent-config/", text)

    def test_staged_tools_carry_action_capability_marker(self):
        """镜像构建上下文带 agent-tool-actions 标记, 与容器内工具支持的动作一致.

        真实镜像里 /opt/swt-agent-config/runtime.py 只是 import wrapper (95 字节),
        动作列表在内层 agent_config/runtime.py, 宿主预检不能只读 wrapper.
        """
        from agent_config.common import TOOL_ACTIONS
        with tempfile.TemporaryDirectory(prefix="swt-stage-") as temporary:
            root = Path(temporary)
            (root / "skills").mkdir()
            (root / "skills" / "SKILL.md").write_text("stage\n", encoding="utf-8")
            (root / "pi-agent").mkdir()
            self.image.stage_context(root / "ctx", root / "skills", root / "pi-agent")
            ctx = root / "ctx" / "agent-tools"
            marker = ctx / "agent-tool-actions"
            self.assertTrue(marker.is_file(), "构建上下文缺能力标记")
            self.assertEqual(marker.read_text(encoding="utf-8").split(), list(TOOL_ACTIONS))
            self.assertIn("validate", marker.read_text(encoding="utf-8").split())
            self.assertTrue((ctx / "runtime.py").is_file())
            self.assertTrue((ctx / "agent_config" / "runtime.py").is_file())
            self.assertLess((ctx / "runtime.py").stat().st_size, 200, "根 runtime.py 应是 wrapper")

    def test_swt_source_has_template_guard_and_old_auth_only_in_legacy_branch(self):
        source = (SCRIPTS / "swt.py").read_text(encoding="utf-8")
        birth = source[source.index("def birth("):source.index("def default_branch(")]
        resume = source[source.index("def resume("):source.index("def network_state(")]
        self.assertIn("--agent-template", source)
        self.assertIn("initialize_agent_template(runtime, runtime_file", birth)
        self.assertNotIn("inject_auth_json(container[\"name\"])", birth)
        self.assertIn("if template_meta:", resume)
        self.assertIn("agent_templates.operate", resume)
        self.assertIn("inject_auth_json(target_name)", resume)


class RuntimeTest(unittest.TestCase):
    def test_stdin_key_install_writes_only_fixed_files_and_permissions(self):
        from agent_config import common, runtime, template as templates
        bundle = templates.load("cliproxyapi")
        value = templates.snapshot(bundle)
        root = Path(tempfile.mkdtemp(prefix="swt-agent-runtime-test-"))
        self.addCleanup(shutil.rmtree, root, True)
        owner = (os.getuid(), os.getgid())
        old_home = runtime.HOME
        runtime.HOME = root
        try:
            runtime.install_payload({"snapshot": value, "client_api_key": "k" * 32}, root, owner)
            self.assertEqual(
                {p for p in root.rglob("*") if p.is_file()},
                {root / ".pi/agent/models.json", root / ".pi/agent/settings.json",
                 root / ".codex/config.toml", root / ".codex/models.json",
                 root / ".kimi-code/config.toml", root / ".claude/settings.json",
                 root / ".config/swt-agent/client-key.json",
                 root / ".config/swt-agent/snapshot.json"},
            )
            self.assertEqual(0o600, stat.S_IMODE((root / ".config/swt-agent/client-key.json").stat().st_mode))
            self.assertEqual("k" * 32, json.loads((root / ".config/swt-agent/client-key.json").read_text())["client_api_key"])
            for path in root.rglob("*"):
                if path.is_file() and path != root / common.KEY_PATH:
                    self.assertNotIn("k" * 32, path.read_text(), "Key 只能落在共享凭据文件")
            with mock.patch.object(runtime, "check_clients", lambda key, owner: None), \
                 mock.patch.object(runtime, "check_gateway", lambda value, key: None):
                report = runtime.check_payload({"snapshot": value}, root, owner,
                                               clients=lambda key, owner: None)
            self.assertEqual(report["ok"], True)
            self.assertNotIn("k" * 32, json.dumps(report))
        finally:
            runtime.HOME = old_home


if __name__ == "__main__":
    unittest.main()
