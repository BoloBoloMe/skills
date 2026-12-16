"""宿主项目配置隔离, 用临时 HOME 和真实子进程验证, 不动在用容器."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "workflow/use-sandbox-worktree/scripts/swt.py"


@pytest.fixture
def project(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("swt_access_test", SCRIPT)
    swt = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, swt)
    spec.loader.exec_module(swt)
    monkeypatch.setenv("HOME", str(tmp_path))
    repo = tmp_path / "workspace" / "demo"
    repo.mkdir(parents=True)
    root = tmp_path / ".agents/sandbox-worktree"
    root.mkdir(parents=True, mode=0o700)
    config = root / "demo"
    config.mkdir(mode=0o700)
    (config / "repo.path").write_text(str(repo) + "\n")
    (config / "repo.path").chmod(0o600)
    runtime = root / "runtime/demo-12345678.json"
    runtime.parent.mkdir()
    runtime.write_text(json.dumps({"repo": str(repo), "mother": {"branch": "topic", "dir": str(repo)},
                                   "containers": [{"name": "box", "podman-id": "a" * 64}]}))
    return swt, repo, config, runtime


def test_bound_private_env(project):
    swt, repo, config, runtime = project
    root = config.parent
    assert swt.load_project_env(repo, root, {}) == {}
    env = config / "sandbox.env"
    env.write_text("# literal\nEXAMPLE=a=b\nOPENAI_API_KEY=not-for-container\n")
    env.chmod(0o600)
    assert swt.load_project_env(repo, root, {}) == {"EXAMPLE": "a=b"}
    with pytest.raises(swt.PreconditionError):
        swt.load_project_env(repo, root, {"EXAMPLE": "other"})
    other = repo.parent / "other/demo"
    other.mkdir(parents=True)
    with pytest.raises(swt.PreconditionError):
        swt.load_project_env(other, root, {})
    for bad in ["X=one\nX=two", "X", "SWT_SESSION_ID=shadow", "X=one\x00two", "AWS_PROFILE=test"]:
        env.write_text(bad)
        with pytest.raises(swt.PreconditionError):
            swt.load_project_env(repo, root, {})
    env.write_text("X=one")
    env.chmod(0o644)
    with pytest.raises(swt.PreconditionError):
        swt.load_project_env(repo, root, {})
    env.unlink()
    env.symlink_to(config / "repo.path")
    with pytest.raises(swt.PreconditionError):
        swt.load_project_env(repo, root, {})


def test_hooks_real_process(project, monkeypatch, capsys):
    swt, repo, config, runtime = project
    monkeypatch.setenv("PRIVATE_PARENT_VALUE", "not-for-hook")
    hooks = config / "hooks"
    hooks.mkdir(mode=0o700)
    log = config / "events"
    for phase in ("post-birth", "post-resume", "pre-terminate"):
        hook = hooks / phase
        hook.write_text('''#!/bin/sh
set -eu
test "${PRIVATE_PARENT_VALUE-unset}" = unset
test "$SWT_MOTHER" = "$SWT_REPO"
test "$SWT_BRANCH" = topic
test "$SWT_CONTAINER" = box
test "${#SWT_CONTAINER_ID}" = 64
test "$SWT_IDENTITY" = demo-12345678
test -f "$SWT_RUNTIME_FILE"
echo "${0##*/}" >> events
''')
        hook.chmod(0o700)
        swt.run_project_hook(phase, repo, runtime, "box")
    swt.run_project_hook("post-resume", repo, runtime, "box")
    with pytest.raises(swt.SwtError):
        swt.run_project_hook("post-resume", repo, runtime, "wrong-box")
    assert log.read_text().splitlines() == ["post-birth", "post-resume", "pre-terminate", "post-resume"]
    hook.write_text("#!/bin/sh\necho secret-output >&2\nexit 7\n")
    with pytest.raises(swt.SwtError) as exc:
        swt.run_project_hook(phase, repo, runtime, "box")
    assert exc.value.code == 3 and "secret-output" not in str(exc.value) + capsys.readouterr().err
    hook.write_text("#!/bin/sh\nsleep 10\n")
    with pytest.raises(swt.SwtError, match="超时"):
        swt.run_project_hook(phase, repo, runtime, "box", timeout=0.1)
    hook.chmod(0o777)
    with pytest.raises(swt.SwtError):
        swt.run_project_hook(phase, repo, runtime, "box")
    hook.unlink()
    hook.symlink_to(hooks / "post-birth")
    with pytest.raises(swt.SwtError):
        swt.run_project_hook(phase, repo, runtime, "box")


def test_no_untrusted_hook_discovery(project):
    swt, repo, config, runtime = project
    (config / "repo.path").unlink()
    for root in (repo, repo.parent / "records"):
        hooks = root / "demo/hooks"
        hooks.mkdir(parents=True)
        path = hooks / "post-birth"
        path.write_text("#!/bin/sh\nexit 1\n")
        path.chmod(0o700)
        swt.run_project_hook("post-birth", repo, root / "runtime/demo-12345678.json", "box")
    swt.run_project_hook("post-birth", repo, runtime, "box")
    (config / "repo.path").write_text(str(repo) + "\n")
    (config / "repo.path").chmod(0o600)
    (config / "hooks").symlink_to(repo / "demo/hooks")
    with pytest.raises(swt.SwtError):
        swt.run_project_hook("post-birth", repo, runtime, "box")
