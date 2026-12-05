"""agy 与 Claude Code 新沙盒启动入口、镜像门禁与白名单默认项回归 (快层, unittest 入口).

真实文件层 (runtime 记录/模板快照/客户端凭据) 全部用隔离临时目录;
只替换真正外部边界: Podman 进程/inspect, execve, 宿主 HOME 环境.
不 mock 本模块内部协作者, 不断言内部调用次数/顺序;
断言外部可观察结果: 文件内容/记录 JSON/退出码/命令形态/环境变量/输出文本.
网络, 真实容器, 真实 agy/claude 二进制未覆盖.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "workflow/use-sandbox-worktree/scripts"
sys.path.insert(0, str(SCRIPTS))

from agent_config import common, launch, runtime, template

KEY = "fake-client-key-not-real-12345678"
BARE_IMAGE = "c" * 64
IMAGE_ID = "sha256:" + BARE_IMAGE


def load_swt():
    spec = importlib.util.spec_from_file_location("swt_agy_test", SCRIPTS / "swt.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["swt_agy_test"] = module
    spec.loader.exec_module(module)
    return module


def temporary_directory(prefix: str) -> Path:
    return Path(tempfile.mkdtemp(prefix=prefix))


def write_private(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb", closefd=True) as stream:
        stream.write(data)
    return path


def completed(command, code=0, out="", err=""):
    return subprocess.CompletedProcess(command, code, out, err)


class LaunchEntryTests(unittest.TestCase):
    """agy/agy-d 与 claude 启动入口: execve 边界替换, env/argv 独立性."""

    def setUp(self):
        self.root = temporary_directory("swt-agy-launch-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.home = self.root / "home"
        self.home.mkdir(mode=0o700)
        self.observed = {}

    def run_entry(self, argv, env_extra=None):
        env = {"PATH": "/usr/bin:/bin", "HOME": "/elsewhere"}
        env.update(env_extra or {})
        self.observed.clear()
        errors = io.StringIO()
        with mock.patch.object(launch, "HOME", self.home), \
                mock.patch.object(launch.os, "execve", self._fake_exec), \
                mock.patch.dict(os.environ, env, clear=True), \
                contextlib.redirect_stderr(errors):
            code = launch.main(list(argv))
        # execve 被替换后 main 不再返回 (真实行为是永不返回); None 即已到达 exec.
        return code, errors.getvalue()

    def _fake_exec(self, binary, argv, env):
        self.observed.update(binary=binary, argv=argv, env=env)

    def _prepare_gateway_ready(self):
        common.safe_write(
            self.home / common.KEY_PATH,
            common.pretty({"client_api_key": KEY}),
            mode=0o600,
        )
        common.safe_write(
            self.home / common.READY_PATH,
            common.pretty({"contract": common.CONTRACT, "snapshot-digest": "a" * 64}),
            mode=0o644,
        )

    def test_agy_d_fixed_args_precede_user_args_without_shell(self):
        code, err = self.run_entry(["agy-d", "-p", "x"])
        self.assertIsNone(code, err)
        self.assertTrue(self.observed["binary"].endswith("/opt/swt-agent-bin/agy"))
        self.assertEqual(self.observed["argv"][1:],
                         ["--dangerously-skip-permissions", "-p", "x"])

    def test_agy_entry_has_no_fixed_args(self):
        code, err = self.run_entry(["agy", "--version"])
        self.assertIsNone(code, err)
        self.assertEqual(self.observed["argv"][1:], ["--version"])

    def test_agy_env_independent_of_gateway_key_and_ready_state(self):
        # 空临时 HOME: 无 ready.json / client-key.json, agy 仍可启动 (R4).
        code, err = self.run_entry(["agy"], {"SWT_AGENT_CLIENT_KEY": KEY, "OPENAI_API_KEY": KEY})
        self.assertIsNone(code, err)
        env = self.observed["env"]
        self.assertEqual(env["HOME"], str(self.home))
        self.assertEqual(env["AGY_CLI_FORCE_FILE_TOKEN_STORAGE"], "true")
        self.assertEqual(env["AGY_CLI_DISABLE_AUTO_UPDATE"], "true")
        self.assertNotIn(common.KEY_ENV, env)
        self.assertNotIn("ANTHROPIC_AUTH_TOKEN", env)
        self.assertNotIn(KEY, json.dumps(env))
        self.assertNotIn("OPENAI_API_KEY", env)

    def test_inherited_agy_flags_and_business_env(self):
        with self.subTest(case="fixed-flags-win"):
            code, err = self.run_entry(["agy"], {"AGY_CLI_DISABLE_AUTO_UPDATE": "false",
                                                 "AGY_CLI_FORCE_FILE_TOKEN_STORAGE": "false"})
            self.assertIsNone(code, err)
            self.assertEqual(self.observed["env"]["AGY_CLI_DISABLE_AUTO_UPDATE"], "true")
            self.assertEqual(self.observed["env"]["AGY_CLI_FORCE_FILE_TOKEN_STORAGE"], "true")
        with self.subTest(case="business-env-passthrough"):
            code, err = self.run_entry(["agy"], {"MY_BUSINESS_VAR": "keep-me",
                                                 "HTTPS_PROXY": "http://business-proxy:1"})
            self.assertIsNone(code, err)
            self.assertEqual(self.observed["env"]["MY_BUSINESS_VAR"], "keep-me")
            self.assertEqual(self.observed["env"]["HTTPS_PROXY"], "http://business-proxy:1")

    def test_claude_entry_injects_anthropic_auth_token_only_when_ready(self):
        # 未验收/缺 Key 时拒绝启动; --version 无需凭据即可探测.
        code, err = self.run_entry(["claude", "-p", "hello"])
        self.assertEqual(code, 2)
        self.assertEqual(self.observed, {})
        self.assertIn("FAIL agent", err)

        code, err = self.run_entry(["claude", "--version"])
        self.assertIsNone(code, err)
        self.assertTrue(self.observed["binary"].endswith("/opt/swt-agent-bin/claude"))
        self.assertEqual(self.observed["argv"][1:], ["--version"])
        self.assertNotIn("ANTHROPIC_AUTH_TOKEN", self.observed["env"])

        self._prepare_gateway_ready()
        code, err = self.run_entry(
            ["claude", "-p", "hello"],
            {"ANTHROPIC_API_KEY": "old-key", "HTTPS_PROXY": "http://proxy:1",
             "ANTHROPIC_MODEL": "override", "MY_BUSINESS_VAR": "keep-me"},
        )
        self.assertIsNone(code, err)
        env = self.observed["env"]
        self.assertEqual(env["ANTHROPIC_AUTH_TOKEN"], KEY)
        self.assertEqual(env["CLAUDE_CONFIG_DIR"], str(self.home / ".claude"))
        self.assertEqual(env["MY_BUSINESS_VAR"], "keep-me")
        self.assertNotIn(common.KEY_ENV, env)
        self.assertNotIn("ANTHROPIC_API_KEY", env)
        self.assertNotIn("ANTHROPIC_MODEL", env)
        self.assertNotIn("HTTPS_PROXY", env)
        self.assertNotIn(KEY, " ".join(self.observed["argv"]))

    def test_shared_credential_conflict_refuses_start(self):
        code, err = self.run_entry(["agy"], {"GITHUB_TOKEN": KEY})
        self.assertEqual(code, 2)
        self.assertEqual(self.observed, {})
        self.assertIn("FAIL agy", err)
        self.assertNotIn(KEY, err)

    def test_unknown_entry_still_rejected(self):
        code, err = self.run_entry(["agy-x"])
        self.assertEqual(code, 2)
        self.assertEqual(self.observed, {})


class AgyHostCredentialCopyRemovedTests(unittest.TestCase):
    """需求 2 回归: 宿主 agy 凭据不再复制到容器, agy-auth-update 与 token 动作已移除."""

    def test_runtime_token_action_removed(self):
        self.assertNotIn("token", common.TOOL_ACTIONS)
        for argv in (["token"], ["token", "check"], ["token", "update"]):
            with self.subTest(argv=argv):
                err = io.StringIO()
                with mock.patch.object(runtime, "tool_ready", return_value=True), \
                        contextlib.redirect_stderr(err):
                    code = runtime.main(argv)
                self.assertEqual(code, 2)
                self.assertIn("初始化工具仅用于契约匹配的新容器", err.getvalue())

    def test_swt_agy_auth_update_subcommand_and_birth_injection_removed(self):
        swt = load_swt()
        self.assertFalse(hasattr(swt, "inject_agy_for_birth"))
        self.assertFalse(hasattr(swt, "agy_auth_update"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as caught:
                swt.parse_args(["agy-auth-update", "--name", "box"])
        self.assertEqual(caught.exception.code, 2)


class BirthGateTests(unittest.TestCase):
    """镜像 agy 支持标记探测与新 birth 门禁 (函数级): captured 边界替换."""

    def setUp(self):
        self.calls = []

    def fake_captured(self, stdout="1\n", code=0, broken=False):
        def captured(command, **kwargs):
            self.calls.append(command)
            if broken:
                raise common.TemplateError("初始化命令不可执行或超时, 原始输出已隐藏")
            return completed(command, code, stdout, "")
        return mock.patch.object(template, "captured", captured)

    def test_support_marker_probe_reads_label_only(self):
        with self.fake_captured("1\n"):
            self.assertTrue(template.image_agy_supported(IMAGE_ID))
        self.assertEqual(self.calls[0][:3], ["podman", "image", "inspect"])
        self.assertIn(IMAGE_ID, self.calls[0])
        with self.fake_captured("\n"):
            self.assertFalse(template.image_agy_supported(IMAGE_ID))
        with self.fake_captured("", code=1):
            with self.assertRaises(common.TemplateError):
                template.image_agy_supported(IMAGE_ID)

    def test_probe_failure_raises_instead_of_pretending_unsupported(self):
        with self.fake_captured(broken=True):
            with self.assertRaises(common.TemplateError):
                template.image_agy_supported(IMAGE_ID)

    def test_required_gate_refuses_old_images_with_actionable_message(self):
        with self.fake_captured("\n"):
            with self.assertRaises(common.TemplateError) as error:
                template.image_agy_required("localhost/old:1")
        message = str(error.exception)
        self.assertIn("agy 支持标记", message)
        self.assertIn("新沙盒默认要求 agy 1.5.24", message)
        self.assertIn("不重贴旧镜像标签", message)
        with self.fake_captured("1\n"):
            template.image_agy_required(IMAGE_ID)


class BirthNetworkDefaultsTests(unittest.TestCase):
    """真实 birth/计划/记录/重入, 仅替换外部进程, 不建容器或启动 daemon."""

    GOOGLE_ALLOW = ("142.250.0.0/15", "172.217.0.0/16", "74.125.0.0/16")
    REASON = "agy 官方服务 (Google 前端网段)"

    def setUp(self):
        self.root = temporary_directory("swt-agy-network-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.swt = load_swt()
        self.repo = self.root / "repo"
        self.records = self.root / "records"
        self.env = mock.patch.dict(os.environ, {
            "HOME": str(self.root / "home"), "XDG_RUNTIME_DIR": str(self.root / "xdg"),
            "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
            template.TEMPLATES_ENV: str(self.root / "templates"),
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.process_run = subprocess.run
        self.process_popen = subprocess.Popen
        self.git("init", "-b", "main", str(self.repo))
        self.git("-C", str(self.repo), "-c", "user.name=test", "-c", "user.email=test@example.invalid",
                 "commit", "--allow-empty", "-m", "fixture")
        self.mother = self.swt.mother_path(self.repo, "topic")
        self.git("-C", str(self.repo), "worktree", "add", "-b", "topic", str(self.mother))
        self.bundle = template.load("cliproxyapi", template.TEMPLATES)
        source = write_private(self.root / "client-key.json", json.dumps({"client_api_key": KEY}).encode())
        shutil.copytree(template.TEMPLATES / "cliproxyapi", self.root / "templates/cliproxyapi")
        self.bundle["template"]["credential"]["path"] = str(source)
        (self.root / "templates/cliproxyapi/template.json").write_text(
            json.dumps(self.bundle["template"]), encoding="utf-8")
        self.identity = self.swt.resolve_pair_identity(self.repo, self.records, self.mother)
        self.runtime_file = self.records / "runtime" / f"{self.identity}.json"
        self.agy_label = "1\n"
        self.network_commands = []
        for patch in (mock.patch.object(subprocess, "run", self.external_run),
                      mock.patch.object(subprocess, "Popen", self.external_popen)):
            patch.start()
            self.addCleanup(patch.stop)

    def git(self, *args):
        return self.process_run(["git", *args], check=True, capture_output=True, text=True)

    def external_popen(self, command, **kwargs):
        if list(command[:2]) == ["git", "daemon"]:
            raise OSError("isolated test: daemon disabled")
        return self.process_popen(command, **kwargs)

    def external_run(self, command, **kwargs):
        if command[0] == "pgrep":
            return completed(command, 1)
        if command[0] == "podman":
            if command[1] == "ps":
                return completed(command, out="[]")
            if command[1:3] == ["container", "exists"]:
                return completed(command, 1)
            if command[1] == "inspect" and "--format" in command:
                return completed(command, out=IMAGE_ID + "@@" + IMAGE_ID)
            if command[1] == "inspect":
                return completed(command, 1, err="no such container")
            if command[1:3] == ["image", "inspect"]:
                value = self.agy_label if common.CONTRACT_LABEL not in command[-1] else "2\n"
                return completed(command, out=value)
            if command[1] == "run" and "--rm" in command:
                if command[-1] == "validate":
                    report = runtime.validate_only(json.loads(kwargs["input"]))
                    return completed(command, out=json.dumps(report))
                if "-c" in command:
                    return completed(command)
            raise AssertionError("禁止真实容器操作或未覆盖命令: " + " ".join(command))
        if any(str(part).endswith("/net-firewall.py") for part in command):
            self.network_commands.append(command)
            return completed(command)
        return self.process_run(command, **kwargs)

    def call_birth(self, *, mode="whitelist", selected=False, extra=()):
        argv = ["birth", "--repo", str(self.repo), "--records-root", str(self.records),
                "--branch", "topic", "--name", "testbox", "--image", "fake:image",
                "--mode", mode, "--hostname", "testbox", "--lan-ip", "192.0.2.10", *extra]
        if selected:
            argv += ["--agent-template", "cliproxyapi"]
        self.out, self.err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.err):
            return self.swt.birth(self.swt.parse_args(argv), self.repo)

    def plan(self):
        line = next(line for line in self.out.getvalue().splitlines() if line.startswith("STATE "))
        return json.loads(line[6:])

    def test_marked_whitelist_plan_defaults_and_user_values_reach_network_execution(self):
        extra = ["--allow-entry", "203.0.113.9", " 用户 API "]
        self.assertEqual(self.call_birth(extra=extra), 1)
        plan = self.plan()["network"]
        self.assertEqual(plan["allow"], ["203.0.113.9/32", *self.GOOGLE_ALLOW])
        self.assertEqual(plan["allow-reasons"],
                         {"203.0.113.9/32": " 用户 API ", **dict.fromkeys(self.GOOGLE_ALLOW, self.REASON)})
        result = self.swt.apply_network(
            self.swt.NetworkPlan("whitelist", tuple(plan["allow"]), (), "192.0.2.1", "192.0.2.2"),
            dns_servers=[], allow_reasons=plan["allow-reasons"])
        self.assertEqual(result["allow"], plan["allow"])
        self.assertEqual(result["allow-reasons"], plan["allow-reasons"])
        command = self.network_commands[-1]
        passed = [command[i + 1] for i, value in enumerate(command) if value == "--allow"]
        for cidr in self.GOOGLE_ALLOW:
            self.assertIn(cidr, passed)

    def test_unmarked_whitelist_plan_unchanged(self):
        self.agy_label = "\n"
        self.assertEqual(self.call_birth(extra=["--allow-entry", "203.0.113.9", "用户 API"]), 1)
        plan = self.plan()["network"]
        self.assertEqual(plan["allow"], ["203.0.113.9/32"])
        self.assertEqual(plan["allow-reasons"], {"203.0.113.9/32": "用户 API"})

    def test_blacklist_does_not_append_google_allow_or_deny(self):
        self.assertEqual(self.call_birth(mode="blacklist", extra=["--deny", "198.51.100.0/24"]), 1)
        plan = self.plan()["network"]
        self.assertEqual(plan["allow"], [])
        self.assertEqual(plan["deny"], ["198.51.100.0/24"])
        self.assertEqual(plan.get("allow-reasons", {}), {})

    def test_partial_creation_reentry_keeps_defaults_once_and_user_reason(self):
        extra = ["--allow-entry", "142.250.0.0/15", "用户的原用途"]
        for _ in range(2):
            with self.assertRaises(self.swt.SwtError) as error:
                self.call_birth(selected=True, extra=extra)
            self.assertEqual(error.exception.code, 3)
            self.assertIn("daemon 启动失败", str(error.exception))
            self.assertNotIn("已固定", str(error.exception))
            stored = json.loads(self.runtime_file.read_text())
            plan = stored["network"]
            self.assertEqual(plan["allow"], list(self.GOOGLE_ALLOW))
            self.assertEqual(plan["allow-reasons"], {
                "142.250.0.0/15": "用户的原用途",
                "172.217.0.0/16": self.REASON, "74.125.0.0/16": self.REASON})
        with self.assertRaises(self.swt.PreconditionError) as error:
            self.call_birth(selected=True, extra=["--allow-entry", "142.250.0.0/15", "改了用途"])
        self.assertIn("已固定", str(error.exception), "真正改用户参数仍须拒绝")

    def test_old_fixed_creation_and_legacy_raw_allow_unchanged(self):
        self.agy_label = "\n"
        meta = template.creation(self.root / "snapshot.json", self.bundle, "testbox", IMAGE_ID)
        meta["hostname"] = "testbox"
        network = {"mode": "whitelist", "allow": ["203.0.113.9"], "deny": []}
        self.swt.atomic_write_json(self.runtime_file, {
            "schema": 2, "repo": str(self.repo), "stage": "config",
            "mother": {"branch": "topic", "dir": str(self.mother)}, "mother_dir": str(self.mother),
            "containers": [], "agent-template": meta,
            "image": {"ref": "fake:image", "digest": IMAGE_ID, "pin": IMAGE_ID}, "network": network})
        for label in ("\n", "1\n"):
            self.agy_label = label
            with self.subTest(agy_label=label):
                with self.assertRaises(self.swt.SwtError) as error:
                    self.call_birth(selected=True, extra=["--allow", "203.0.113.9"])
                self.assertEqual(error.exception.code, 3)
                self.assertIn("daemon 启动失败", str(error.exception))
                self.assertEqual(json.loads(self.runtime_file.read_text())["network"], network)

    def test_new_raw_allow_still_requires_reason(self):
        with self.assertRaises(self.swt.PreconditionError) as error:
            self.call_birth(extra=["--allow", "203.0.113.9"])
        self.assertIn("--allow 缺少理由", str(error.exception))
        self.assertFalse(self.runtime_file.exists())


if __name__ == "__main__":
    unittest.main()
