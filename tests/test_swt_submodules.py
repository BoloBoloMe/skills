"""显式子模块的真实 CLI/Git/容器回归, 下列隔离跑法不加载全机清理钩子.

uv run python -m pytest --confcutdir=/tmp tests/test_swt_submodules.py -q
只回收本夹具容器 ID/进程, 不清共享卷/防火墙. 原始仓库与日志保留在临时目录.
"""
from __future__ import annotations

import fcntl
import json
import os
import shlex
import signal
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "workflow/use-sandbox-worktree/scripts/swt.py"
sys.path.insert(0, str(ROOT / "tests/fixtures"))
from agent_template_harness import FakeAgentTemplate

IMAGE = "localhost/sandbox-worktree/base:2026.12.03-1"


def command(args, *, env=None, check=True, timeout=90):
    result = subprocess.run([str(a) for a in args], env=env, capture_output=True, text=True, timeout=timeout)
    if check:
        assert result.returncode == 0, (args, result.stdout, result.stderr)
    return result


def git(repo, *args, check=True):
    return command(["git", "-C", repo, *args], check=check).stdout.strip()


def new_repo(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    command(["git", "init", "-b", "main", path])
    git(path, "config", "user.name", "swt-fixture")
    git(path, "config", "user.email", "swt@example.invalid")
    (path / "README.md").write_text("isolated fixture\n")
    git(path, "add", ".")
    git(path, "commit", "-m", "initial")
    return git(path, "rev-parse", "HEAD")


class Fixture:
    def __init__(self):
        self.root = Path(tempfile.mkdtemp(prefix="swt-submodules-"))
        self.home = self.root / "home"
        self.home.mkdir()
        (self.home / ".agents/skills").mkdir(parents=True)
        (self.home / ".agents/skills/fixture").mkdir()
        (self.home / ".agents/skills/fixture/SKILL.md").write_text("# 隔离夹具\n")
        self.records = self.root / "records"
        self.name = "swt-submodules-" + uuid.uuid4().hex[:10]
        self.env = {key: os.environ[key] for key in ("PATH", "USER", "LOGNAME", "LANG", "XDG_RUNTIME_DIR") if key in os.environ}
        self.env.update({
            "HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home / ".config"),
            "XDG_STATE_HOME": str(self.root / "state"),
            # 只复用本地 Podman 镜像存储, SSH/Herdr/模型配置全部隔离.
            "XDG_DATA_HOME": os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share")),
            "UV_PYTHON": sys.executable, "UV_OFFLINE": "1",
            "UV_CACHE_DIR": os.environ.get("UV_CACHE_DIR", str(Path.home() / ".cache/uv")),
            "PYTHONPYCACHEPREFIX": str(self.root / "pycache"),
            "WAYLAND_DISPLAY": "wayland-absent", "MAILBOX_STATE": str(self.root / "no-mailbox"),
            "MAILBOX_CONFIG": str(self.root / "no-mailbox-config"),
            "MAILBOX_FLEET_KEY": str(self.root / "no-fleet-key"),
        })
        self.repo = self.root / "repos/project"
        self.child_repo = self.root / "repos/library"
        self.extra_repo = self.root / "elsewhere/extra"
        old = new_repo(self.child_repo)
        old_extra = new_repo(self.extra_repo)
        (self.child_repo / "README.md").write_text("mother newer than parent gitlink\n")
        (self.child_repo / ".gitmodules").write_text(
            '[submodule "nested"]\n path = deep/nested\n url = https://example.invalid/nested.git\n')
        git(self.child_repo, "update-index", "--add", "--cacheinfo", f"160000,{old},deep/nested")
        git(self.child_repo, "add", "README.md", ".gitmodules")
        git(self.child_repo, "commit", "-m", "newer with unselected nested submodule")
        self.sdk = self.root / "sdk mothers/library"
        self.extra = self.root / "aux/extra"
        self.sdk.parent.mkdir()
        self.extra.parent.mkdir()
        git(self.child_repo, "worktree", "add", "-b", "sdk/independent", str(self.sdk))
        git(self.extra_repo, "worktree", "add", "-b", "aux/other", str(self.extra))
        new_repo(self.repo)
        (self.repo / ".gitmodules").write_text(
            '[submodule "sdk-layer"]\n path = payment-channel/cz_sdk\n url = https://example.invalid/sdk.git\n'
            '[submodule "other"]\n path = extensions/extra\n url = https://example.invalid/extra.git\n'
            '[submodule "ignored"]\n path = ignored\n url = https://example.invalid/ignored.git\n')
        for path, tip in (("payment-channel/cz_sdk", old), ("extensions/extra", old_extra), ("ignored", old)):
            git(self.repo, "update-index", "--add", "--cacheinfo", f"160000,{tip},{path}")
        git(self.repo, "add", ".gitmodules")
        git(self.repo, "commit", "-m", "submodule declarations")
        self.branch = "feature/parent"
        self.mother = self.root / "parents/project"
        self.mother.parent.mkdir()
        git(self.repo, "worktree", "add", "-b", self.branch, str(self.mother))
        self.mappings = ["--submodule", "payment-channel/cz_sdk", str(self.sdk),
                         "--submodule", "extensions/extra", str(self.extra)]
        self.calls = 0
        self.ids = set()
        self.template = None
        self.state = None

    def cli(self, action, *args, expected=None, message=None, repo=None, name=None):
        prefix = [action, args[0]] if action == "network" else [action]
        argv = ["uv", "run", "--no-project", "python", SCRIPT, *prefix,
                "--repo", repo or self.repo, "--records-root", self.records,
                *(args[1:] if action == "network" else args)]
        if action != "status":
            argv.extend(["--name", name or self.name])
        result = command(argv, env=self.env, check=False, timeout=300)
        self.calls += 1
        log = self.root / f"cli-{self.calls:02d}-{action}.log"
        log.write_text(result.stdout + "\nSTDERR\n" + result.stderr)
        if expected is not None:
            assert result.returncode == expected, (result.returncode, str(log), result.stdout, result.stderr)
        if message is not None:
            assert message in result.stderr, (message, str(log), result.stderr)
        for line in result.stdout.splitlines():
            if line.startswith("STATE "):
                self.state = json.loads(line[6:])
            elif line.startswith("NETWORK "):
                self.network = json.loads(line[8:])
        return result

    def birth(self, mappings=None, **kwargs):
        return self.cli("birth", "--branch", self.branch, "--image", IMAGE,
                        "--agent-template", "fixture-gateway", "--mode", "whitelist",
                        "--hostname", "fixture-submodules", "--lan-ip", "192.0.2.10",
                        *(self.mappings if mappings is None else mappings), **kwargs)

    def ssh(self, text, check=True):
        record = self.runtime()["containers"][0]
        result = command(["ssh", "-F", "/dev/null", "-i", record["ssh_private_key"],
                          "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none", "-o", "BatchMode=yes",
                          "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
                          "-p", record["ssh-port"], "bolo@127.0.0.1", text], env=self.env, check=False)
        with (self.root / "ssh.log").open("a") as stream:
            stream.write(f"COMMAND {text}\nEXIT {result.returncode}\n{result.stdout}\nSTDERR\n{result.stderr}\n")
        if check:
            assert result.returncode == 0, (text, result.stdout, result.stderr)
        return result

    def runtime(self):
        rows = [json.loads(path.read_text()) for path in (self.records / "runtime").glob("*.json")]
        return next(row for row in rows if row["repo"] == str(self.repo))

    def close(self):
        # 即使 birth 在记录 ID 前失败, 也只认本夹具随机名称与精确 repo label.
        row = command(["podman", "inspect", self.name], check=False)
        if row.returncode == 0:
            detail = json.loads(row.stdout)[0]
            if detail.get("Config", {}).get("Labels", {}).get("sandbox-worktree.repo") == str(self.repo):
                self.ids.add(detail["Id"])
        for cid in self.ids:
            command(["podman", "rm", "-f", "-v", cid], check=False)
        for path in (self.records / "runtime").glob("*.json"):
            value = json.loads(path.read_text())
            daemon = value.get("daemon") or {}
            for pid in (daemon.get("pid"), (daemon.get("bridge") or {}).get("pid")):
                if isinstance(pid, int):
                    try:
                        # 只清命令行引用本临时目录的进程, 不因 PID 重用误杀.
                        argv = Path(f"/proc/{pid}/cmdline").read_bytes()
                        if str(self.root).encode() in argv:
                            os.kill(pid, signal.SIGTERM)
                    except (ProcessLookupError, FileNotFoundError):
                        pass
        if self.template:
            self.template.stop()
        print(f"原始夹具/日志保留: {self.root}")


@pytest.fixture
def fixture():
    value = Fixture()
    try:
        yield value
    finally:
        value.close()


@pytest.mark.parametrize("kind", ["ordinary", "traversal", "absolute", "duplicate-path", "duplicate-mother", "dirty", "detached", "subdir", "same-mother"])
def test_invalid_mapping_fails_before_resources(fixture, kind):
    f = fixture
    mapping = f.mappings[:3]
    if kind == "ordinary":
        mapping[1] = "README.md"
    elif kind == "traversal":
        mapping[1] = "../payment-channel/cz_sdk"
    elif kind == "absolute":
        mapping[1] = "/payment-channel/cz_sdk"
    elif kind == "duplicate-path":
        mapping += mapping
    elif kind == "duplicate-mother":
        mapping += ["--submodule", "extensions/extra", str(f.sdk)]
    elif kind == "dirty":
        (f.sdk / "untracked").write_text("keep\n")
    elif kind == "detached":
        git(f.sdk, "checkout", "--detach")
    elif kind == "subdir":
        (f.sdk / "inside").mkdir()
        mapping[2] = str(f.sdk / "inside")
    elif kind == "same-mother":
        mapping[2] = str(f.mother)
    before = git(f.mother, "rev-parse", "HEAD")
    reasons = {
        "ordinary": "不是主仓直接登记的 Git 子模块", "traversal": "子模块路径非法", "absolute": "子模块路径非法",
        "duplicate-path": "重复的子模块路径或母体", "duplicate-mother": "重复的子模块路径或母体",
        "dirty": "子模块母体不干净或无法检查", "detached": "子模块母体不存在或未检出分支",
        "subdir": "子模块母体不是所指定的工作树根目录", "same-mother": "同一母体不能重复登记",
    }
    f.birth(mapping, expected=2, message=reasons[kind])
    assert not list((f.records / "runtime").glob("*.json"))
    assert git(f.mother, "rev-parse", "HEAD") == before
    assert command(["podman", "inspect", f.name], check=False).returncode != 0


@pytest.mark.parametrize("records", [None, {}, "bad", ["bad"]])
def test_malformed_occupancy_record_is_rejected_without_traceback(fixture, records):
    f = fixture
    (f.records / "runtime").mkdir(parents=True)
    (f.records / "runtime/unrelated.json").write_text(json.dumps({"containers": records}))
    result = f.birth(expected=2, message="runtime 容器清单不可读")
    assert "Traceback" not in result.stderr
    assert sorted(path.name for path in (f.records / "runtime").glob("*.json")) == ["unrelated.json"]


@pytest.mark.parametrize("layer", ["repo", "worktree"])
def test_birth_preserves_existing_submodule_read_policy(fixture, layer):
    f = fixture
    options = ["--worktree"] if layer == "worktree" else ["--local"]
    if layer == "worktree":
        git(f.child_repo, "config", "extensions.worktreeConfig", "true")
    git(f.sdk, "config", *options, "uploadpack.hideRefs", "refs/heads/secret")
    before = (f.child_repo / ".git/config").read_bytes()
    f.birth(expected=2, message="不自动删除")
    assert git(f.sdk, "config", *options, "--get-all", "uploadpack.hideRefs") == "refs/heads/secret"
    assert (f.child_repo / ".git/config").read_bytes() == before
    assert not list((f.records / "runtime").glob("*.json"))


def test_precondition_is_not_blocked_by_other_repository_registration(fixture):
    f = fixture
    with (Path(tempfile.gettempdir()) / f"swt-birth-mothers-{os.getuid()}.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        f.cli("birth", "--branch", f.branch, "--base", "origin/main",
              expected=2, message="NOT-IMPLEMENTED birth")


@pytest.mark.e2e
def test_real_submodule_lifecycle_and_push_boundaries(fixture):
    f = fixture
    command(["podman", "image", "exists", IMAGE], env=f.env)
    f.template = FakeAgentTemplate().start()
    f.env["SWT_AGENT_TEMPLATES_DIR"] = str(f.template.root)
    # 独立进程在看到母体登记后尝试拿锁, 应在容器初始化结束前成功, 不锁住整次 birth.
    witness = f.root / "lock-witness.py"
    marker = f.root / "registration-lock-released"
    witness.write_text('''import fcntl,time
from pathlib import Path
records=Path(''' + repr(str(f.records / "runtime")) + ''')
lock=Path(''' + repr(str(Path(tempfile.gettempdir()) / f"swt-birth-mothers-{os.getuid()}.lock")) + ''')
end=time.monotonic()+30
while not list(records.glob("*.json")):
    assert time.monotonic()<end,"no registration"
    time.sleep(.02)
with lock.open("r+") as stream:
    while True:
        try:
            fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
            break
        except BlockingIOError:
            assert time.monotonic()<end,"birth kept registration lock"
            time.sleep(.02)
    Path(''' + repr(str(marker)) + ''').write_text("released")
''')
    watcher = subprocess.Popen([sys.executable, str(witness)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        f.birth(expected=0)
        assert marker.read_text() == "released"
        _, stderr = watcher.communicate(timeout=5)
        assert watcher.returncode == 0, stderr
    finally:
        if watcher.poll() is None:
            watcher.terminate()
            watcher.wait(timeout=5)
    runtime = f.runtime()
    cid = runtime["containers"][0]["podman-id"]
    f.ids.add(cid)
    child_dirs = {item["path"]: item["clone_dir"] for item in runtime["submodules"]}
    parent = runtime["containers"][0]["clone_dir"]
    sdk = child_dirs["payment-channel/cz_sdk"]
    extra = child_dirs["extensions/extra"]
    slots = [(parent, f.mother, f.branch), (sdk, f.sdk, "sdk/independent"), (extra, f.extra, "aux/other")]
    for directory, mother, branch in slots:
        assert f.ssh(f"git -C {shlex.quote(directory)} branch --show-current").stdout.strip() == branch
        assert f.ssh(f"git -C {shlex.quote(directory)} rev-parse HEAD").stdout.strip() == git(mother, "rev-parse", "HEAD")
        assert "git://127.0.0.1:9418/" in f.ssh(f"git -C {shlex.quote(directory)} remote -v").stdout
        assert git(mother, "status", "--porcelain") == ""
    assert f.ssh(f"test -f {shlex.quote(sdk + '/.git')} && test ! -e {parent}/ignored/.git && test ! -e {sdk}/deep/nested/.git").returncode == 0
    assert "payment-channel/cz_sdk" in f.ssh(f"git -C {parent} status --porcelain").stdout
    assert len(json.loads(command(["podman", "ps", "-a", "--filter", f"label=sandbox-worktree.repo={f.repo}", "--format", "json"]).stdout)) == 1
    daemon = runtime["daemon"]
    argv = Path(f"/proc/{daemon['pid']}/cmdline").read_bytes().decode().split("\0")
    assert "--export-all" not in argv and "--strict-paths" in argv
    assert {git(path, "rev-parse", "--absolute-git-dir") for path in (f.mother, f.sdk, f.extra)} <= set(argv)
    hidden = f.root / "unregistered"
    new_repo(hidden)
    (hidden / ".git/git-daemon-export-ok").touch()
    relative = hidden.relative_to(Path(daemon["base-path"]))
    denied = command(["git", "ls-remote", f"git://127.0.0.1:{daemon['port']}/{relative}"], check=False)
    assert denied.returncode != 0
    nested = f.sdk / "unregistered-nested"
    new_repo(nested)
    (nested / ".git/git-daemon-export-ok").touch()
    relative = nested.relative_to(Path(daemon["base-path"]))
    assert command(["git", "ls-remote", f"git://127.0.0.1:{daemon['port']}/{relative}"], check=False).returncode != 0
    nested.rename(f.root / "preserved-nested")
    # 网络维护也必须识别同一个 Git 桥与全部登记子仓, 不把 gitdir remote 当真远端.
    f.cli("network", "update", "--add", "198.51.100.20", "隔离验证", expected=1)
    f.cli("network", "update", "--add", "198.51.100.20", "隔离验证",
          "--confirm", f.network["decision-id"], expected=0)
    assert "network-change" not in f.runtime()
    assert f.runtime()["network"]["allow-reasons"]["198.51.100.20/32"] == "隔离验证"
    # recover 同样使用固定多仓桥. 只在隔离记录中构造已提交事实的待恢复事务.
    runtime_path = next(path for path in (f.records / "runtime").glob("*.json")
                        if json.loads(path.read_text())["repo"] == str(f.repo))
    saved = json.loads(runtime_path.read_text())
    sys.path.insert(0, str(SCRIPT.parent))
    import swt
    import network_update as net
    request = net.Request("show", f.repo, f.records, f.name)
    host = swt.NetworkHost(request)
    target = host.locate(request)
    saved["network-change"] = {"schema": 1, "id": uuid.uuid4().hex, "phase": "applied",
        "container": {"name": f.name, "id": cid}, "netns": target.netns,
        "before": {"network": saved["network"], "context": target.context, "rules": host.observe(target)},
        "after": {"network": saved["network"], "context": target.context}}
    runtime_path.write_text(json.dumps(saved))
    f.cli("network", "recover", expected=1)
    f.cli("network", "recover", "--confirm", f.network["decision-id"], expected=0)
    assert "network-change" not in f.runtime()

    # 同母体在子模块/主仓两种角色间都不可被另一容器抢占.
    f.cli("birth", "--branch", "sdk/independent", repo=f.child_repo, name=f.name + "-other",
          expected=2, message="母体已被未终结容器占用")
    f.birth(name=f.name + "-other", expected=2, message="母体已有容器")
    # 同次创建不能换附加母体, 省略参数则沿用已固定映射.
    another = f.root / "sdk-other"
    git(f.child_repo, "worktree", "add", "-b", "sdk/another", str(another))
    f.birth(["--submodule", "payment-channel/cz_sdk", str(another)], expected=2, message="子模块映射/母体分支已固定")

    # 子模块未提交和空目录不能被父仓的 Git 状态误当成安全.
    f.ssh(f"printf keep > {shlex.quote(sdk + '/untracked')}")
    f.birth([], expected=0)
    assert f.ssh(f"cat {shlex.quote(sdk + '/untracked')}").stdout == "keep"
    f.cli("terminate", expected=1)
    f.ssh(f"rm {shlex.quote(sdk + '/untracked')}")
    f.ssh(f"mv {shlex.quote(extra)} {shlex.quote(extra + '.saved')} && mkdir {shlex.quote(extra)}")
    f.cli("status", expected=0)
    states = f.state["containers"][0]["submodules"]
    assert not next(item for item in states if item["path"] == "extensions/extra")["dirty"]["reachable"]
    f.cli("terminate", expected=1)
    f.cli("resume", expected=1)
    f.cli("resume", "--confirm", expected=3, message=extra)
    f.ssh(f"rmdir {shlex.quote(extra)} && mv {shlex.quote(extra + '.saved')} {shlex.quote(extra)}")
    f.cli("resume", expected=0)

    # 父仓先保存并推送 gitlink, 使父仓干净而子模块仍有未回流提交.
    f.ssh(f"git -C {shlex.quote(sdk)} commit --allow-empty -m sdk-work")
    f.ssh(f"git -C {shlex.quote(extra)} commit --allow-empty -m extra-work")
    f.ssh(f"git -C {parent} add payment-channel/cz_sdk extensions/extra && git -C {parent} commit -m update-gitlinks && git -C {parent} push origin HEAD")
    f.cli("status", expected=0)
    dirty = f.state["containers"][0]["dirty"]
    assert dirty["uncommitted"] == 0 and dirty["unpushed"] == 0
    assert all(item["dirty"]["unpushed"] == 1 for item in dirty["submodules"])
    f.cli("terminate", expected=1)
    for directory in (sdk, extra):
        f.ssh(f"git -C {shlex.quote(directory)} push origin HEAD")
    for directory, mother, branch in slots:
        assert f.ssh(f"git -C {shlex.quote(directory)} rev-parse HEAD").stdout.strip() == git(mother, "rev-parse", "HEAD")
        assert git(mother, "status", "--porcelain") == ""
        # 每仓的新分支/tag/non-ff/删分支都要由真实 receive-pack 拒绝.
        for refspec in ("HEAD:refs/heads/forbidden", "HEAD:refs/tags/forbidden",
                        f"+HEAD~1:refs/heads/{branch}", f":refs/heads/{branch}"):
            rejected = f.ssh(f"git -C {shlex.quote(directory)} push origin {shlex.quote(refspec)}", check=False)
            assert rejected.returncode != 0, rejected.stdout + rejected.stderr

    # resume 修复所有仓的 Git 桥/remote/配置, 不覆盖容器提交.
    heads = [git(mother, "rev-parse", "HEAD") for _, mother, _ in slots]
    f.ssh(f"git -C {shlex.quote(sdk)} remote set-url origin git://127.0.0.1:9/stale")
    git(f.extra, "config", "--worktree", "uploadpack.hideRefs", "refs/tags/private")
    f.cli("resume", expected=2, message="不自动删除")
    assert git(f.extra, "config", "--worktree", "--get-all", "uploadpack.hideRefs") == "refs/tags/private"
    git(f.extra, "config", "--worktree", "--unset-all", "uploadpack.hideRefs")
    command(["podman", "stop", cid])
    f.cli("birth", "--branch", "sdk/independent", repo=f.child_repo, name=f.name + "-other",
          expected=2, message="母体已被未终结容器占用")
    f.cli("terminate", expected=1)
    f.cli("resume", expected=1)
    f.cli("resume", "--confirm", expected=0)
    for (directory, mother, _), head in zip(slots, heads):
        assert f.ssh(f"git -C {shlex.quote(directory)} rev-parse HEAD").stdout.strip() == head
        f.ssh(f"git -C {shlex.quote(directory)} ls-remote origin")
    assert git(f.extra, "config", "--worktree", "--get-all", "uploadpack.hideRefs", check=False) == ""
    f.cli("status", expected=0)
    assert all(item["dirty"]["reachable"] for item in f.state["containers"][0]["submodules"])
    f.cli("terminate", expected=0)
    assert command(["podman", "inspect", cid], check=False).returncode != 0
    assert f.runtime()["stage"] == "idle"
    assert all(mother.exists() for _, mother, _ in slots)
    # 单仓旧流程仍可用. 已作为单仓主母体占用的 SDK 也不能被另一父仓接入.
    f.cli("birth", "--branch", "sdk/independent", "--image", IMAGE,
          "--agent-template", "fixture-gateway", "--mode", "whitelist",
          "--hostname", "fixture-single", "--lan-ip", "192.0.2.10",
          repo=f.child_repo, expected=0)
    child_runtime = next(json.loads(path.read_text()) for path in (f.records / "runtime").glob("*.json")
                         if json.loads(path.read_text())["repo"] == str(f.child_repo))
    f.ids.add(child_runtime["containers"][0]["podman-id"])
    assert "submodules" not in child_runtime
    f.birth(expected=2, message="母体已被未终结容器占用")
    f.cli("status", repo=f.child_repo, expected=0)
    assert f.state["containers"][0]["dirty"]["reachable"]
    f.cli("terminate", repo=f.child_repo, expected=0)
