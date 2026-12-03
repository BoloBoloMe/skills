"""agy 新沙盒默认支持的功能与安全回归 (快层, unittest 入口).

真实文件层 (宿主源凭据/容器内副本/runtime 记录/DECIDE 收据) 全部用隔离临时目录;
只替换真正外部边界: Podman 进程/inspect (FakeContainerAgent 把 token/check 请求
路由进真实 runtime 处理器), execve, 宿主 HOME 环境, 容器 root/契约文件常量.
不 mock 本模块内部协作者 (inject/guard/checked_path), 不断言内部调用次数/顺序;
断言外部可观察结果: 文件内容/权限/记录 JSON/退出码/命令形态/输出文本.
网络, 真实容器, 真实 agy 二进制, 真实 Google 凭据未覆盖 (见 VALIDATION.md).
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import stat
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

TOKEN = b"fake-agy-token-content-not-real-0123456789abcdef"
TOKEN2 = b"fake-agy-token-replacement-0123456789abcdef"
KEY = "fake-client-key-not-real-12345678"
CID = "b" * 64
BARE_IMAGE = "c" * 64
IMAGE_ID = "sha256:" + BARE_IMAGE
AGY_TOOL = "/opt/swt-agent-config/runtime.py"


def load_swt():
    spec = importlib.util.spec_from_file_location("swt_agy_test", SCRIPTS / "swt.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["swt_agy_test"] = module
    spec.loader.exec_module(module)
    return module


def temporary_directory(prefix: str) -> Path:
    # mkdtemp 不自动回收; 各用例的 _cleanup 负责删除, 避免句柄被 GC 提前清理.
    return Path(tempfile.mkdtemp(prefix=prefix))


def write_private(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb", closefd=True) as stream:
        stream.write(data)
    return path


def completed(command, code=0, out="", err=""):
    return subprocess.CompletedProcess(command, code, out, err)


def bytes_completed(command, code=0, out="", err=""):
    """run_bytes 真实契约: stdout/stderr 是 bytes (未开 text 模式)."""
    return subprocess.CompletedProcess(command, code, out.encode(), err.encode())


class _FakeStdin:
    def __init__(self, data: bytes):
        self.buffer = io.BytesIO(data)


class FakeContainerAgent:
    """假 Podman 边界: token/check 请求路由进真实 runtime.main 处理器
    (真实临时 HOME + 真实支持标记文件), 只替换 Podman 进程与镜像 inspect;
    记录全部命令供外部断言 (命令形态/完整 ID/不按名执行)."""

    def __init__(self):
        self.commands = []
        self.containers = {}
        self.agy_label = "1\n"
        self.running = False
        self.inspect_detail = None
        self.podman_broken = False
        self.exec_timeout = False

    def add(self, cid, home, support):
        self.containers[cid] = (home, support)

    def copy_path(self, cid) -> Path:
        return self.containers[cid][0] / ".gemini/antigravity-cli/antigravity-oauth-token"

    def _runtime_main(self, cid, args, data):
        home, support = self.containers[cid]
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(runtime, "HOME", home), \
                mock.patch.object(runtime, "AGY_SUPPORT_FILE", support), \
                mock.patch.object(runtime, "tool_ready", return_value=True), \
                mock.patch.object(sys, "stdin", _FakeStdin(data)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = runtime.main(args)
        return code, out.getvalue(), err.getvalue()

    def run_bytes(self, command, *, input, timeout=120):
        self.commands.append(command)
        if self.podman_broken:
            raise OSError("podman: 可执行文件不存在 (模拟)")
        if self.exec_timeout:
            raise subprocess.TimeoutExpired(" ".join(command), timeout)
        if command[:2] != ["podman", "exec"] or "-i" not in command:
            raise AssertionError("run_bytes 只承接 podman exec -i: " + " ".join(command))
        cid = next(arg for arg in command[2:] if re.fullmatch(r"[0-9a-f]{64}", arg))
        if cid not in self.containers:
            raise AssertionError("exec 未用已登记完整容器 ID: " + " ".join(command))
        tool_index = command.index(AGY_TOOL)
        code, out, err = self._runtime_main(cid, command[tool_index + 1:], input)
        return bytes_completed(command, code, out, err)

    def _inspect(self, command):
        if self.inspect_detail is not None:
            return completed(command, 0, json.dumps([self.inspect_detail]), "")
        return completed(command, 1, "", "no such container")

    def run(self, command, **kwargs):
        self.commands.append(command)
        if command[:2] == ["podman", "inspect"]:
            return self._inspect(command)
        if command[:2] == ["podman", "exec"]:
            # 容器 ID 是命令里唯一的 64 位十六进制段 (有/无 -i 两种 exec 形态通用).
            cid = next(arg for arg in command[2:] if re.fullmatch(r"[0-9a-f]{64}", arg))
            if cid not in self.containers:
                raise AssertionError("exec 未用已登记完整容器 ID: " + " ".join(command))
            if AGY_TOOL in command:
                # token/check 请求无论文本还是字节通道都路由进真实处理器 (T9).
                tool_index = command.index(AGY_TOOL)
                code, out, err = self._runtime_main(cid, command[tool_index + 1:], b"")
                return completed(command, code, out, err)
            # pgrep 探测: 0 = agy 在运行, 1 = 已退出
            return completed(command, 0 if self.running else 1, "", "")
        raise AssertionError("未预期的命令: " + " ".join(command))

    def captured(self, command, **kwargs):
        self.commands.append(command)
        if self.podman_broken:
            raise common.TemplateError("初始化命令不可执行或超时, 原始输出已隐藏")
        if command[:3] == ["podman", "image", "inspect"]:
            return completed(command, 0, self.agy_label, "")
        if command[:2] == ["podman", "inspect"]:
            return self._inspect(command)
        raise AssertionError("未预期的命令: " + " ".join(command))

    def exec_commands(self):
        return [command for command in self.commands if command[:2] == ["podman", "exec"]]

    def token_writes(self):
        """真正的凭据写入 exec (token 注入/更新, 不含只读 check 探测与 pgrep)."""
        return [command for command in self.commands
                if AGY_TOOL in command and not command[-1].endswith("check")]


class HostSourceTests(unittest.TestCase):
    """inject_agy_token 宿主源侧 (Q7=A): 真实文件校验, Podman 边界替换."""

    def setUp(self):
        self.root = temporary_directory("swt-agy-host-")
        self.addCleanup(self._cleanup)
        self.swt = load_swt()
        self.source = self.root / "home/.gemini/antigravity-cli/antigravity-oauth-token"
        self.agent = FakeContainerAgent()
        container_home = self.root / "container-home"
        container_home.mkdir(parents=True, mode=0o700)
        support = self.root / "etc/swt-agy-support"
        support.parent.mkdir(parents=True, mode=0o700)
        support.write_text("1\n")
        self.agent.add(CID, container_home, support)
        self.stderr = io.StringIO()

    def _cleanup(self):
        import shutil
        shutil.rmtree(self.root, ignore_errors=True)

    def inject(self, target, *args, **kwargs):
        with mock.patch.object(self.swt, "run_bytes", self.agent.run_bytes), \
                contextlib.redirect_stderr(self.stderr):
            return self.swt.inject_agy_token(target, *args, **kwargs)

    def test_missing_source_reports_absent_without_touching_podman(self):
        self.assertEqual(self.inject(CID, source=self.source), "absent")
        self.assertEqual(self.agent.commands, [])
        self.assertIn("宿主凭据不可用", self.stderr.getvalue())
        self.assertIn("agy 未登录", self.stderr.getvalue())

    def test_unusable_source_skips_copy_but_continues_birth(self):
        # Q7=A: 缺失/空/644/属主不符/软链/目录 都记 absent 继续, 不吞成别的状态.
        cases = {}
        with self.subTest(case="empty"):
            write_private(self.source, b"")
            self.assertEqual(self.inject(CID, source=self.source), "absent")
            cases["empty"] = self.stderr.getvalue()
            self.source.unlink()
        with self.subTest(case="mode-644"):
            write_private(self.source, TOKEN).chmod(0o644)
            self.assertEqual(self.inject(CID, source=self.source), "absent")
            cases["644"] = self.stderr.getvalue()
            self.source.unlink()
        with self.subTest(case="directory"):
            self.source.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            self.source.mkdir(mode=0o700)
            self.assertEqual(self.inject(CID, source=self.source), "absent")
            cases["dir"] = self.stderr.getvalue()
            self.source.rmdir()
        with self.subTest(case="owner"):
            write_private(self.source, TOKEN)
            with mock.patch.object(self.swt.os, "getuid", return_value=os.getuid() + 1):
                self.assertEqual(self.inject(CID, source=self.source), "absent")
            cases["owner"] = self.stderr.getvalue()
            self.source.unlink()
        with self.subTest(case="symlink"):
            real = write_private(self.root / "real-token", TOKEN)
            self.source.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            self.source.symlink_to(real)
            self.assertEqual(self.inject(CID, source=self.source), "absent")
            cases["symlink"] = self.stderr.getvalue()
        for text in cases.values():
            self.assertIn("宿主凭据不可用", text)
            self.assertIn("agy 未登录", text)
        self.assertNotIn("fake-agy-token", self.stderr.getvalue())
        self.assertEqual(self.agent.commands, [], "宿主源不可用不得触发容器写入")

    def test_update_mode_refuses_unusable_source_instead_of_absent(self):
        write_private(self.source, TOKEN).chmod(0o644)
        with self.assertRaises(self.swt.AgySourceUnavailable):
            self.inject(CID, source=self.source, overwrite=True)
        self.assertEqual(self.agent.commands, [])

    def test_valid_source_streams_content_via_stdin_only(self):
        write_private(self.source, TOKEN)
        status = self.inject(CID, source=self.source)
        self.assertEqual(status, "injected")
        execs = [c for c in self.agent.commands if AGY_TOOL in c]
        self.assertEqual(len(execs), 1)
        command = execs[0]
        self.assertEqual(command[:6], ["podman", "exec", "-i", "--user", "root", CID])
        self.assertEqual(command[-3:], ["python", AGY_TOOL, "token"])
        self.assertEqual(self.agent.copy_path(CID).read_bytes(), TOKEN)
        self.assertNotIn("fake-agy-token", " ".join(command))
        self.assertNotIn("testbox", " ".join(command), "注入只按完整 ID, 不按名字")

    def test_update_mode_targets_full_id_and_reports_status(self):
        write_private(self.source, TOKEN)
        status = self.inject(CID, source=self.source, overwrite=True)
        self.assertEqual(status, "injected")
        self.assertEqual(self.agent.exec_commands()[0][-2:], ["token", "update"])
        self.assertEqual(self.agent.copy_path(CID).read_bytes(), TOKEN)

    def test_container_id_must_be_full_hex(self):
        for bad in ("testbox", CID[:12], "zz" * 32):
            with self.subTest(target=bad):
                with self.assertRaises(common.TemplateError):
                    self.inject(bad, source=self.source)
        self.assertEqual(self.agent.commands, [])


class ContainerTokenTests(unittest.TestCase):
    """容器内 token/check 动作: 真实文件层 (临时 HOME + 真实支持文件), 无 Podman."""

    def setUp(self):
        self.root = temporary_directory("swt-agy-container-")
        self.addCleanup(self._cleanup)
        self.home = self.root / "home"
        self.home.mkdir(mode=0o700)
        self.support = self.root / "etc/swt-agy-support"
        self.support.parent.mkdir(parents=True)
        self.support.write_text("1\n")
        self.patches = [mock.patch.object(runtime, "HOME", self.home),
                        mock.patch.object(runtime, "AGY_SUPPORT_FILE", self.support),
                        mock.patch.object(runtime, "tool_ready", return_value=True)]
        for patch in self.patches:
            patch.start()
            self.addCleanup(patch.stop)

    def _cleanup(self):
        import shutil
        shutil.rmtree(self.root, ignore_errors=True)

    @property
    def target(self) -> Path:
        return self.home / common.AGY_TOKEN_REL

    def call_token(self, data: bytes, *args):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "stdin", _FakeStdin(data)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = runtime.main(["token", *args])
        return code, out.getvalue(), err.getvalue()

    def test_fresh_inject_creates_private_file_and_reentry_never_overwrites(self):
        code, out, _ = self.call_token(TOKEN)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"status": "injected"})
        info = self.target.lstat()
        self.assertEqual(stat.S_IMODE(info.st_mode), 0o600)
        self.assertEqual(info.st_uid, os.getuid())
        self.assertEqual(self.target.read_bytes(), TOKEN)
        self.assertEqual(stat.S_IMODE(self.target.parent.stat().st_mode), 0o700)
        before = (self.target.read_bytes(), self.target.lstat().st_mtime_ns)
        code, out, _ = self.call_token(b"other-content-should-not-land")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"status": "exists"})
        self.assertEqual((self.target.read_bytes(), self.target.lstat().st_mtime_ns), before)

    def test_update_overwrites_legal_copy_and_reports_injected_when_missing(self):
        # item2: 无副本目标首次注入回 injected (首次复制), 有副本覆盖回 updated.
        code, out, _ = self.call_token(TOKEN, "update")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"status": "injected"}, "首次补入不得虚报 updated")
        self.assertEqual(self.target.read_bytes(), TOKEN)
        code, out, _ = self.call_token(TOKEN2, "update")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"status": "updated"})
        self.assertEqual(self.target.read_bytes(), TOKEN2)
        self.assertEqual(stat.S_IMODE(self.target.lstat().st_mode), 0o600)
        self.assertEqual([p.name for p in self.target.parent.iterdir()], [self.target.name],
                         "更新不得残留临时文件")

    def test_illegal_target_refused_in_both_modes_with_original_preserved(self):
        self.call_token(TOKEN)
        with self.subTest(case="mode-644-no-overwrite"):
            self.target.chmod(0o644)
            code, out, err = self.call_token(b"should-not-land")
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(err)["error"], common.AGY_ERR_TARGET_PERMS)
            self.assertEqual(self.target.read_bytes(), TOKEN)
            self.target.chmod(0o600)
        with self.subTest(case="mode-644-update"):
            self.target.chmod(0o644)
            code, out, err = self.call_token(b"should-not-land", "update")
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(err)["error"], common.AGY_ERR_TARGET_PERMS)
            self.assertEqual(self.target.read_bytes(), TOKEN)
            self.target.chmod(0o600)
        with self.subTest(case="directory"):
            self.target.unlink()
            self.target.mkdir(mode=0o700)
            code, out, err = self.call_token(b"should-not-land")
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(err)["error"], common.AGY_ERR_TARGET_NOT_REGULAR)
            self.assertTrue(self.target.is_dir())
            self.target.rmdir()
        with self.subTest(case="symlink"):
            self.target.unlink(missing_ok=True)
            outside = write_private(self.root / "outside-token", b"outside")
            self.target.symlink_to(outside)
            code, out, err = self.call_token(b"should-not-land", "update")
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(err)["error"], common.AGY_ERR_SYMLINK)
            self.assertTrue(self.target.is_symlink())
            self.assertEqual(outside.read_bytes(), b"outside")

    def test_read_only_check_action_reports_copy_state(self):
        code, out, _ = self.call_token(TOKEN, "check")
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out), {"status": "missing"}, "check 不写不建")
        self.assertFalse(self.target.exists())
        self.call_token(TOKEN)
        code, out, _ = self.call_token(b"x", "check")
        self.assertEqual(json.loads(out), {"status": "legal"})
        self.target.chmod(0o644)
        code, out, _ = self.call_token(b"x", "check")
        self.assertEqual(json.loads(out), {"status": "illegal", "reason": common.AGY_ERR_TARGET_PERMS})
        self.target.chmod(0o600)

    def test_check_and_update_agree_on_intermediate_directory_permissions(self):
        code, out, err = self.call_token(TOKEN)
        self.assertEqual(code, 0, err)
        intermediate = self.home / ".gemini"
        for mode in (0o775, 0o755, 0o700):
            with self.subTest(mode=oct(mode)):
                intermediate.chmod(mode)
                before = (self.target.read_bytes(), self.target.stat().st_mtime_ns,
                          intermediate.stat().st_mode, self.target.parent.stat().st_mode)
                probe = self.call_token(b"", "check")
                self.assertEqual(before, (self.target.read_bytes(), self.target.stat().st_mtime_ns,
                                          intermediate.stat().st_mode, self.target.parent.stat().st_mode),
                                 "check 不得改副本或目录权限")
                update = self.call_token(TOKEN2, "update")
                self.assertEqual(probe[0], 0, probe)
                if mode == 0o775:
                    self.assertEqual(update[0], 2, update)
                    self.assertEqual(json.loads(update[2])["error"], common.AGY_ERR_DIR_OPEN)
                    self.assertEqual(self.target.read_bytes(), before[0])
                    self.assertEqual(json.loads(probe[1]),
                                     {"status": "illegal", "reason": common.AGY_ERR_DIR_OPEN},
                                     f"probe={probe}, update={update}")
                else:
                    self.assertEqual(json.loads(probe[1]), {"status": "legal"})
                    self.assertEqual(update[0], 0, update)
                    self.assertEqual(json.loads(update[1]), {"status": "updated"})
                    self.assertEqual(self.target.read_bytes(), TOKEN2)
                self.assertEqual(stat.S_IMODE(self.target.parent.stat().st_mode), 0o700)

    def test_symlink_directory_chain_refused_for_fresh_inject(self):
        (self.home / ".gemini").mkdir(mode=0o700)
        (self.home / ".gemini/antigravity-cli").symlink_to(self.root / "elsewhere",
                                                           target_is_directory=True)
        with self.assertRaises(common.TemplateError):
            runtime.agy_token(TOKEN, overwrite=False)
        self.assertFalse((self.root / "elsewhere").exists())

    def test_support_marker_and_empty_content_required(self):
        self.support.unlink()
        with self.assertRaises(common.TemplateError) as error:
            runtime.agy_token(TOKEN, overwrite=False)
        self.assertEqual(str(error.exception), common.AGY_ERR_UNSUPPORTED_IMAGE)
        self.support.write_text("1\n")
        with self.assertRaises(common.TemplateError):
            runtime.agy_token(b"", overwrite=False)
        self.assertFalse(self.target.exists())

    def test_leaf_dir_swap_is_refused_and_evil_stays_empty(self):
        # X3a/G10 静态回归: 叶目录被换成软链后两种模式都拒绝, 攻击目录零落盘.
        self.call_token(TOKEN)
        real_dir = self.target.parent
        moved = self.root / "moved-real-dir"
        real_dir.rename(moved)
        real_dir.symlink_to(self.root / "evil", target_is_directory=True)
        (self.root / "evil").mkdir(mode=0o700)
        for mode in (False, True):
            with self.subTest(overwrite=mode):
                code, out, err = self.call_token(b"evil-payload", *( ["update"] if mode else [] ))
                self.assertEqual(code, 2)
                self.assertEqual(json.loads(err)["error"], common.AGY_ERR_SYMLINK)
        self.assertEqual(list((self.root / "evil").iterdir()), [], "攻击目录不得收到写入")
        self.assertEqual((moved / "antigravity-oauth-token").read_bytes(), TOKEN,
                         "原目录合法副本保持不变")

    def test_home_and_ancestor_unsafe_modes_refused(self):
        self.call_token(TOKEN)
        for directory in (self.home, self.home / ".gemini", self.target.parent):
            old_mode = stat.S_IMODE(directory.stat().st_mode)
            try:
                directory.chmod(0o777)
                for args in ((), ("update",)):
                    code, out, err = self.call_token(TOKEN2, *args)
                    self.assertEqual(code, 2, (directory, args, out, err))
                    self.assertEqual(self.target.read_bytes(), TOKEN)
            finally:
                directory.chmod(old_mode)

    def test_failed_update_cleans_temporary_and_preserves_copy(self):
        self.call_token(TOKEN)
        # 真实内核文件大小限制令临时文件写入失败, 不替换文件 API/内部协作者.
        script = """
import sys, resource, signal
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from agent_config import runtime
runtime.HOME = Path(sys.argv[2])
runtime.AGY_SUPPORT_FILE = Path(sys.argv[3])
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
resource.setrlimit(resource.RLIMIT_FSIZE, (1, 1))
try:
    runtime.agy_token(b'replacement-too-large', overwrite=True)
except OSError:
    sys.exit(2)
sys.exit(0)
"""
        result = subprocess.run(["uv", "run", "--no-project", "--offline", "python", "-c", script,
                                 str(SCRIPTS), str(self.home), str(self.support)], capture_output=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(self.target.read_bytes(), TOKEN)
        self.assertEqual([item.name for item in self.target.parent.iterdir()], [self.target.name])

    def test_token_main_action_contract(self):
        code, out, err = self.call_token(TOKEN)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"status": "injected"})
        code, out, err = self.call_token(TOKEN, "bogus")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(json.loads(err)["error"], common.AGY_ERR_BAD_ARGS)
        # 非 token 动作的白名单原因不受影响.
        out2, err2 = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "stdin", _FakeStdin(b"{}")), \
                contextlib.redirect_stdout(out2), contextlib.redirect_stderr(err2):
            code = runtime.main(["bogus"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err2.getvalue())["error"], common.AGY_ERR_UNSUPPORTED_ACTION)


class LaunchEntryTests(unittest.TestCase):
    """agy/agy-d 启动入口: execve 边界替换, env/argv 独立性."""

    def setUp(self):
        self.root = temporary_directory("swt-agy-launch-")
        self.addCleanup(self._cleanup)
        self.home = self.root / "home"
        self.home.mkdir(mode=0o700)
        self.observed = {}

    def _cleanup(self):
        import shutil
        shutil.rmtree(self.root, ignore_errors=True)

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
        # C4: 探测不能执行时明确未知, 不静默当不支持 (调用方按未知收口).
        with self.fake_captured(broken=True):
            with self.assertRaises(common.TemplateError):
                template.image_agy_supported(IMAGE_ID)

    def test_required_gate_refuses_old_images_with_actionable_message(self):
        with self.fake_captured("\n"):
            with self.assertRaises(common.TemplateError) as error:
                template.image_agy_required("localhost/old:1")
        message = str(error.exception)
        self.assertIn("agy 支持标记", message)
        self.assertIn("新沙盒默认要求 agy", message)
        self.assertIn("不重贴旧镜像标签", message)
        with self.fake_captured("1\n"):
            template.image_agy_required(IMAGE_ID)


class BirthInjectionTests(unittest.TestCase):
    """birth 注入装配 (item3 + Q7/Q8): 真实 inject_agy_for_birth + 真实文件层 +
    FakeContainerAgent (token/check 路由真实 runtime 处理器)."""

    def setUp(self):
        self.root = temporary_directory("swt-agy-wiring-")
        self.addCleanup(self._cleanup)
        self.swt = load_swt()
        self.agent = FakeContainerAgent()
        self.runtime_file = self.root / "records/runtime/unit.json"
        self.record = {"name": "testbox", "branch": "topic", "podman-id": CID, "retired": False}
        self.runtime = {"stage": "ssh-ready", "containers": [self.record]}
        self.swt.atomic_write_json(self.runtime_file, self.runtime)
        self.container = {"name": "testbox", "record": self.record}
        self.container_home = self.root / "container-home"
        self.container_home.mkdir(mode=0o700)
        self.support = self.root / "etc/swt-agy-support"
        self.support.parent.mkdir(parents=True)
        self.support.write_text("1\n")
        self.agent.add(CID, self.container_home, self.support)
        self.source = self.root / "host-home/.gemini/antigravity-cli/antigravity-oauth-token"

    def _cleanup(self):
        import shutil
        shutil.rmtree(self.root, ignore_errors=True)

    def run_injection(self, *, seed=None):
        """seed: None = 不建宿主源; 'fresh' = 写 600 源文件; 'broken' = 写后 chmod 644."""
        patches = [mock.patch.object(self.swt, "run_bytes", self.agent.run_bytes),
                   mock.patch.object(self.swt, "run", self.agent.run),
                   mock.patch.object(template, "captured", self.agent.captured),
                   mock.patch.object(self.swt.Path, "home",
                                     return_value=self.source.parent.parent.parent)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        if seed == "fresh":
            write_private(self.source, TOKEN)
        elif seed == "broken":
            write_private(self.source, TOKEN).chmod(0o644)
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            self.swt.inject_agy_for_birth(self.runtime, self.runtime_file,
                                          self.container, IMAGE_ID)
        return errors.getvalue()

    def stored_record(self):
        return json.loads(self.runtime_file.read_text(encoding="utf-8"))["containers"][0]

    def test_fresh_injection_persists_record_and_uses_full_id(self):
        stderr = self.run_injection(seed="fresh")
        self.assertEqual(self.stored_record()["agy"], {"auth": "injected"})
        self.assertEqual(self.agent.copy_path(CID).read_bytes(), TOKEN)
        self.assertIn("已注入", stderr)
        execs = self.agent.exec_commands()
        self.assertTrue(execs)
        for command in execs:
            self.assertIn(CID, command)
            self.assertNotIn("testbox", command, "凭据操作只按完整 ID, 不按名字")

    def test_missing_host_source_records_absent_and_continues(self):
        stderr = self.run_injection(seed=None)
        self.assertEqual(self.stored_record().get("agy"), {"auth": "absent"})
        self.assertFalse(self.agent.copy_path(CID).exists())
        self.assertIn("未登录", stderr)
        self.assertEqual(self.agent.token_writes(), [], "源缺失不得触发容器写入")

    def test_unusable_host_source_records_absent_and_continues(self):
        # Q7=A: 644 也属宿主源不可用 -> 记 absent 继续, 只拒绝复制该文件.
        stderr = self.run_injection(seed="broken")
        self.assertEqual(self.stored_record().get("agy"), {"auth": "absent"})
        self.assertFalse(self.agent.copy_path(CID).exists())
        self.assertIn("宿主凭据不可用", stderr)
        self.assertIn("未登录", stderr)
        self.assertNotIn("fake-agy-token", stderr)
        self.assertEqual(self.agent.token_writes(), [])

    def test_completed_decision_is_kept_without_rereading_host_source(self):
        # item3: injected 保留; 宿主源后来删除也不改写记录/不重注入.
        self.record["agy"] = {"auth": "injected"}
        self.swt.atomic_write_json(self.runtime_file, self.runtime)
        stderr = self.run_injection(seed=None)
        self.assertEqual(self.stored_record()["agy"], {"auth": "injected"})
        self.assertEqual(self.agent.exec_commands(), [])
        self.assertIn("保留已有凭据副本", stderr)

    def test_previous_absent_is_not_silently_refilled(self):
        # item3: 原 absent 不静默补注入, 后续只能专门 update.
        self.record["agy"] = {"auth": "absent"}
        self.swt.atomic_write_json(self.runtime_file, self.runtime)
        stderr = self.run_injection(seed="fresh")
        self.assertEqual(self.stored_record()["agy"], {"auth": "absent"})
        self.assertFalse(self.agent.copy_path(CID).exists())
        self.assertEqual(self.agent.exec_commands(), [])
        self.assertIn("不补注入", stderr)

    def test_missing_record_converges_from_container_state(self):
        # item3: 注入成功但记录落盘前失败 -> 从容器实际合法副本收敛, 不依赖宿主源.
        _agy_leaf = self.agent.copy_path(CID).parent
        _agy_leaf.mkdir(parents=True, exist_ok=True)
        _agy_leaf.parent.chmod(0o700)
        _agy_leaf.chmod(0o700)
        write_private(self.agent.copy_path(CID), TOKEN)
        stderr = self.run_injection(seed=None)
        self.assertEqual(self.stored_record()["agy"], {"auth": "exists"})
        self.assertEqual(self.agent.copy_path(CID).read_bytes(), TOKEN, "已有副本不覆盖")
        self.assertIn("收敛为 exists", stderr)

    def test_missing_record_with_illegal_container_copy_is_partial(self):
        _agy_leaf = self.agent.copy_path(CID).parent
        _agy_leaf.mkdir(parents=True, exist_ok=True)
        _agy_leaf.parent.chmod(0o700)
        _agy_leaf.chmod(0o700)
        write_private(self.agent.copy_path(CID), TOKEN).chmod(0o644)
        with self.assertRaises(self.swt.SwtError) as error:
            self.run_injection(seed=None)
        self.assertEqual(error.exception.code, 3)
        self.assertIn(common.AGY_ERR_TARGET_PERMS, str(error.exception))
        self.assertEqual(self.agent.copy_path(CID).read_bytes(), TOKEN, "失败保留原副本")
        self.assertNotIn("agy", self.stored_record())

    def test_unsupported_image_skips_injection_and_record(self):
        self.agent.agy_label = "\n"
        stderr = self.run_injection(seed="fresh")
        self.assertNotIn("agy", self.stored_record())
        self.assertIn("保持原流程", stderr)
        self.assertEqual([c for c in self.agent.commands if c[:2] == ["podman", "exec"]], [])

    def test_probe_failure_reports_unknown_as_partial(self):
        self.agent.podman_broken = True
        with self.assertRaises(self.swt.SwtError) as error:
            self.run_injection()
        self.assertEqual(error.exception.code, 3)
        self.assertIn("结果未知", str(error.exception))

    def test_record_without_full_container_id_is_partial(self):
        self.record["podman-id"] = "testbox"
        self.swt.atomic_write_json(self.runtime_file, self.runtime)
        with self.assertRaises(self.swt.SwtError) as error:
            self.run_injection()
        self.assertIn("完整容器 ID", str(error.exception))


class BirthNetworkDefaultsTests(unittest.TestCase):
    """真实 birth/计划/记录/重入, 仅替换外部进程, 不建容器或启动 daemon."""

    GOOGLE_ALLOW = ("142.250.0.0/15", "172.217.0.0/16", "74.125.0.0/16")
    REASON = "agy 官方服务 (Google 前端网段)"

    def setUp(self):
        import shutil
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
                    # 假 Podman 边界仍用真实解析器验证 stdin, 不预设预检结论.
                    report = runtime.validate_only(json.loads(kwargs["input"]))
                    return completed(command, out=json.dumps(report))
                if "-c" in command:
                    return completed(command)  # 镜像能力标记: 支持 validate.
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
        # 真实 apply_network 组装执行计划, 仅在 net-firewall 外部进程处截断.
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


class UpdateCommandTests(unittest.TestCase):
    """agy-auth-update 公开入口 (item1/item2/item5): 真实 runtime/收据持久层 +
    FakeContainerAgent (token/check 路由真实 runtime 处理器, T9)."""

    def setUp(self):
        self.root = temporary_directory("swt-agy-update-")
        self.addCleanup(self._cleanup)
        self.swt = load_swt()
        self.agent = FakeContainerAgent()
        self.repo = self.root / "repo"
        self.repo.mkdir(mode=0o700)
        self.host_home = self.root / "host-home"
        self.records = self.root / "records"
        self.runtime_file = self.records / "runtime/pair.json"
        self.token_hex32 = "0123456789abcdef0123456789abcdef"
        self.meta = {"name": "cliproxyapi", "version": "test.1",
                     "digest": "sha256:" + "d" * 64, "contract": common.CONTRACT,
                     "models-version": "test.1", "snapshot": str(self.root / "snapshot.json"),
                     "snapshot-digest": "e" * 64, "creation-token": self.token_hex32,
                     "container": "testbox", "image-digest": "sha256:fake", "status": "verified"}
        self.record = {"name": "testbox", "branch": "topic", "podman-id": CID,
                       "image-digest": "sha256:fake", "retired": False,
                       "agy": {"auth": "absent"},
                       "agent-template": dict(self.meta)}
        self.runtime = {"schema": 2, "repo": str(self.repo), "stage": "born",
                        "mother": {"branch": "topic", "dir": str(self.root / "mother")},
                        "containers": [self.record], "agent-template": dict(self.meta)}
        self.swt.atomic_write_json(self.runtime_file, self.runtime)
        self.source = self.host_home / ".gemini/antigravity-cli/antigravity-oauth-token"
        write_private(self.source, TOKEN)
        self.container_home = self.root / "container-home"
        self.container_home.mkdir(mode=0o700)
        self.support = self.root / "etc/swt-agy-support"
        self.support.parent.mkdir(parents=True)
        self.support.write_text("1\n")
        self.agent.add(CID, self.container_home, self.support)
        self.detail = {"Id": CID, "Image": BARE_IMAGE, "Name": "/testbox",
                       "State": {"Status": "running"},
                       "Config": {"Labels": {
                           common.CONTAINER_LABEL: str(common.CONTRACT),
                           common.TOKEN_LABEL: self.token_hex32,
                           common.DIGEST_LABEL: "e" * 64,
                           "sandbox-worktree.repo": str(self.repo),
                           "sandbox-worktree.mother": "topic",
                           "sandbox-worktree.name": "testbox"}}}
        self.agent.inspect_detail = self.detail
        self.stdout = io.StringIO()
        self.stderr = io.StringIO()

    def _cleanup(self):
        import shutil
        shutil.rmtree(self.root, ignore_errors=True)

    def patch_boundaries(self):
        patches = [mock.patch.object(self.swt, "run", self.agent.run),
                   mock.patch.object(self.swt, "run_bytes", self.agent.run_bytes),
                   mock.patch.object(template, "captured", self.agent.captured),
                   mock.patch.object(self.swt.Path, "home", return_value=self.host_home)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def call(self, extra=None):
        values = ["agy-auth-update", "--repo", str(self.repo),
                  "--records-root", str(self.records), "--name", "testbox"]
        values += list(extra or [])
        self.stdout, self.stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(self.stdout), contextlib.redirect_stderr(self.stderr):
            return self.swt.agy_auth_update(self.swt.parse_args(values), self.repo)

    def stored_record(self):
        return json.loads(self.runtime_file.read_text(encoding="utf-8"))["containers"][0]

    def receipts(self):
        directory = self.records / "runtime/pair/decisions"
        if not directory.is_dir():
            return []
        return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(directory.glob("d-*.json"))]

    def token_writes(self):
        return self.agent.token_writes()

    def test_decide_first_without_confirm_and_no_injection(self):
        self.patch_boundaries()
        self.assertEqual(self.call(), 1)
        self.assertIn("DECIDE", self.stdout.getvalue())
        self.assertEqual(len(self.receipts()), 1)
        self.assertEqual(self.token_writes(), [])
        self.assertEqual(self.stored_record()["agy"]["auth"], "absent")
        self.assertFalse(self.agent.copy_path(CID).exists())

    def test_first_confirm_fills_missing_copy_and_record(self):
        # X1/item2: absent 目标首次确认即真正补入, 文件/记录/退出码一致.
        self.patch_boundaries()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.call(), 1)
        code = self.call(["--confirm"])
        self.assertEqual(code, 0, self.stderr.getvalue())
        copy = self.agent.copy_path(CID)
        self.assertTrue(copy.is_file())
        self.assertEqual(copy.read_bytes(), TOKEN)
        self.assertEqual(stat.S_IMODE(copy.stat().st_mode), 0o600)
        self.assertEqual(self.stored_record()["agy"]["auth"], "injected")
        self.assertIn("首次注入", self.stdout.getvalue())
        self.assertNotIn("已覆盖更新", self.stdout.getvalue(), "首次复制不得虚报覆盖")
        self.assertEqual([r for r in self.receipts() if r["kind"] == "agy-auth-update"], [],
                         "确认后收据须消费")
        self.assertNotIn("fake-agy-token", self.stdout.getvalue() + self.stderr.getvalue())
        self.assertNotIn("fake-agy-token", json.dumps(self.stored_record()))
        for command in self.agent.exec_commands():
            self.assertIn(CID, command)
            self.assertNotIn("testbox", command)

    def test_overwrite_updates_legal_copy_and_record(self):
        self.patch_boundaries()
        _agy_leaf = self.agent.copy_path(CID).parent
        _agy_leaf.mkdir(parents=True, exist_ok=True)
        _agy_leaf.parent.chmod(0o700)
        _agy_leaf.chmod(0o700)
        write_private(self.agent.copy_path(CID), b"old-copy-content")
        self.record["agy"]["auth"] = "exists"
        self.swt.atomic_write_json(self.runtime_file, self.runtime)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.call(), 1)
        self.assertEqual(self.call(["--confirm"]), 0)
        self.assertEqual(self.agent.copy_path(CID).read_bytes(), TOKEN)
        self.assertEqual(self.stored_record()["agy"]["auth"], "updated")
        self.assertIn("已覆盖更新", self.stdout.getvalue())
        self.assertNotIn("首次注入", self.stdout.getvalue())

    def test_illegal_container_copy_refused_with_original_preserved(self):
        self.patch_boundaries()
        _agy_leaf = self.agent.copy_path(CID).parent
        _agy_leaf.mkdir(parents=True, exist_ok=True)
        _agy_leaf.parent.chmod(0o700)
        _agy_leaf.chmod(0o700)
        write_private(self.agent.copy_path(CID), b"original").chmod(0o644)
        self.record["agy"]["auth"] = "injected"
        self.swt.atomic_write_json(self.runtime_file, self.runtime)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.call(), 1)
        with self.assertRaises(self.swt.PreconditionError) as error:
            self.call(["--confirm"])
        self.assertIn(common.AGY_ERR_TARGET_PERMS, str(error.exception))
        self.assertEqual(self.agent.copy_path(CID).read_bytes(), b"original")
        self.assertEqual(self.stored_record()["agy"]["auth"], "injected")

    def test_timeout_reports_unknown_and_never_retries(self):
        real_run_bytes = self.swt.run_bytes
        self.patch_boundaries()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.call(), 1)
        # 恢复真实 run_bytes, 只在其 subprocess 边界注入超时: 真实转换层负责把
        # 超时转成结果未知; 不打内部函数, 不吞调用.
        attempts = []

        def patched_run(command, **kwargs):
            if AGY_TOOL in command:
                attempts.append(command)
                raise subprocess.TimeoutExpired(" ".join(command), 120)
            return self.agent.run(command, **kwargs)

        with mock.patch.object(self.swt.subprocess, "run", patched_run), \
                mock.patch.object(self.swt, "run_bytes", real_run_bytes):
            with self.assertRaises(self.swt.PreconditionError) as error:
                self.call(["--confirm"])
        self.assertIn("结果未知", str(error.exception))
        self.assertNotIn("未改动", str(error.exception))
        self.assertEqual(len(attempts), 1, "超时不自动重试覆盖")

    def test_podman_broken_reports_untouched(self):
        real_run_bytes = self.swt.run_bytes
        self.patch_boundaries()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.call(), 1)

        def patched_run(command, **kwargs):
            if AGY_TOOL in command:
                raise OSError("podman: 可执行文件不存在 (模拟)")
            return self.agent.run(command, **kwargs)

        with mock.patch.object(self.swt.subprocess, "run", patched_run), \
                mock.patch.object(self.swt, "run_bytes", real_run_bytes):
            with self.assertRaises(self.swt.PreconditionError) as error:
                self.call(["--confirm"])
        self.assertIn("未改动", str(error.exception))

    def test_changed_source_reopens_decision(self):
        self.patch_boundaries()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.call(), 1)
        os.utime(self.source, ns=(1_000_000_000, 1_000_000_000))
        code = self.call(["--confirm"])
        # 源状态已变化: 旧收据过期, 需重新确认, 不带旧确认直接注入.
        self.assertEqual(code, 1)
        self.assertIn("DECIDE", self.stdout.getvalue())
        self.assertEqual(self.agent.token_writes(), [])

    def test_foreign_container_id_refused_before_decision(self):
        self.patch_boundaries()
        self.detail["Id"] = "f" * 64
        with self.assertRaises(self.swt.PreconditionError) as error:
            self.call()
        self.assertNotIn(TOKEN.decode(), str(error.exception))
        self.assertEqual(self.receipts(), [])
        self.assertEqual(self.agent.token_writes(), [])

    def test_old_record_without_agy_capability_refused_before_podman(self):
        del self.record["agy"]
        self.swt.atomic_write_json(self.runtime_file, self.runtime)
        with self.assertRaises(self.swt.PreconditionError) as error:
            self.call()
        self.assertIn("无 agy 能力绑定", str(error.exception))
        self.assertEqual(self.agent.commands, [], "旧容器不得触发 Podman")
        self.assertEqual(self.receipts(), [])

    def test_refusals_before_decision_or_injection(self):
        self.patch_boundaries()
        with self.subTest(case="retired"):
            self.record["retired"] = True
            self.swt.atomic_write_json(self.runtime_file, self.runtime)
            with self.assertRaises(self.swt.PreconditionError):
                self.call()
            self.record["retired"] = False
            self.swt.atomic_write_json(self.runtime_file, self.runtime)
        with self.subTest(case="stopped"):
            self.detail["State"]["Status"] = "exited"
            with self.assertRaises(self.swt.PreconditionError) as error:
                self.call()
            self.assertIn("不自动启动", str(error.exception))
            self.detail["State"]["Status"] = "running"
        with self.subTest(case="running-agy"):
            self.agent.running = True
            with self.assertRaises(self.swt.PreconditionError) as error:
                self.call()
            self.assertIn("agy 仍在运行", str(error.exception))
            self.agent.running = False
        with self.subTest(case="missing-source"):
            self.source.unlink()
            with self.assertRaises(self.swt.PreconditionError) as error:
                self.call()
            self.assertIn("无从更新", str(error.exception))
        with self.subTest(case="unmarked-image"):
            self.agent.agy_label = "\n"
            with self.assertRaises(self.swt.PreconditionError) as error:
                self.call()
            self.assertIn("缺 agy 支持标记", str(error.exception))
        with self.subTest(case="probe-unknown"):
            self.agent.podman_broken = True
            with self.assertRaises(self.swt.PreconditionError) as error:
                self.call()
            self.assertIn("结果未知", str(error.exception))
            self.agent.podman_broken = False
        self.assertEqual([c for c in self.agent.commands if AGY_TOOL in c], [],
                         "拒绝路径不得有容器凭据写入")

    def test_main_without_podman_exits_two(self):
        import shutil
        subprocess.run(["git", "init", str(self.repo)], check=True, capture_output=True)
        real_which = shutil.which
        with mock.patch("shutil.which", side_effect=lambda name: None if name == "podman" else real_which(name)), \
                contextlib.redirect_stdout(self.stdout), contextlib.redirect_stderr(self.stderr):
            code = self.swt.main(["agy-auth-update", "--repo", str(self.repo),
                                  "--records-root", str(self.records), "--name", "testbox"])
        self.assertEqual(code, 2)
        self.assertIn("podman", self.stdout.getvalue() + self.stderr.getvalue())
        self.assertFalse((self.container_home / common.AGY_TOKEN_REL).exists())

    def test_nonzero_image_probe_is_unknown_not_unsupported(self):
        self.patch_boundaries()
        original = self.agent.captured
        def captured(command, **kwargs):
            if command[:3] == ["podman", "image", "inspect"]:
                return completed(command, 125, "", "private diagnostic")
            return original(command, **kwargs)
        with mock.patch.object(template, "captured", captured):
            with self.assertRaises(self.swt.PreconditionError) as error:
                self.call()
        self.assertIn("结果未知", str(error.exception))
        self.assertNotIn("缺 agy 支持标记", str(error.exception))
        self.assertNotIn("private diagnostic", str(error.exception))
        self.assertFalse((self.container_home / common.AGY_TOKEN_REL).exists())

    def test_explicit_name_required(self):
        with self.assertRaises(SystemExit):
            self.swt.parse_args(["agy-auth-update", "--repo", str(self.repo)])


if __name__ == "__main__":
    unittest.main()
