#!/usr/bin/env -S uv run python
"""sandbox-worktree lifecycle command.

用法:
  swt birth|resume|status|terminate [--repo PATH] [--records-root PATH] ...

退出码:
  0 成功, 1 等待用户决定, 2 前置条件失败, 3 中途失败可重入, 4 环境错误.

status 只读盘点全部母体对 (config/daemon/容器/镜像/网络), 永不创建或修改 runtime 状态.

并行母体 (2026-09-13 改造): 管理单元 = (主仓, 母体分支) 对, 多对并存互不干扰.
写面限制 receive.hideRefs 按对下沉到各母体 config.worktree (主仓 config 只留跨母体
共享的 deny 三键 + extensions.worktreeConfig); 读面不隐藏 refs (容器可读母体仓
全部分支/标签/remote 引用); 每对一个 git daemon (服务母体目录); identity 按对派生.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import ipaddress
import importlib.util
import json
import os
import re
import secrets
import shutil
import shlex
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NamedTuple

# 支持脚本入口和既有 importlib 测试入口, 不依赖真实部署目录.
_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)
from agent_config import template as agent_templates
from agent_config.common import (TemplateError, filtered_env, CONTAINER_LABEL,
                                 TOKEN_LABEL, DIGEST_LABEL, CONTRACT, IMAGE_ID_RE,
                                 AGY_TOKEN_REL, AGY_TOKEN_MAX, TOOL_DIR,
                                 AGY_ERR_BAD_ARGS, AGY_ERR_DIR_OPEN, AGY_ERR_EMPTY,
                                 AGY_ERR_INPUT_TOO_LARGE, AGY_ERR_SYMLINK,
                                 AGY_ERR_TARGET_EXISTS, AGY_ERR_TARGET_NOT_REGULAR,
                                 AGY_ERR_TARGET_OWNER, AGY_ERR_TARGET_PERMS,
                                 AGY_ERR_UNSUPPORTED_ACTION, AGY_ERR_UNSUPPORTED_IMAGE,
                                 AGY_AUTH_STATUSES, normalize_image_id)
from env_docs import BIRTH_MARKER, DOC_FILES, render_docs, render_generation_section
import network_update as network_maintenance
import herdr_machine


SCHEMA = 2
# 配置两层 (并行母体改造): 仓级 (主仓 config, 跨母体共享) + 对级 (母体 config.worktree, 每对一份).
REPO_CONFIG_KEYS = (
    "receive.denyCurrentBranch",
    "receive.denyNonFastForwards",
    "receive.denyDeletes",
    "extensions.worktreeConfig",
)
PAIR_CONFIG_KEYS = ("receive.hideRefs",)
# 旧形态 (并行母体改造前) 留在主仓 config 的 hideRefs 键: 迁移时 receive 值搬入母体
# config.worktree, uploadpack 值直接丢弃 (新形态读面不隐藏 refs).
LEGACY_MAIN_HIDE_KEYS = ("receive.hideRefs", "uploadpack.hideRefs")
SLUG_SCRIPT = Path(__file__).resolve().parents[2] / "use-worktree" / "scripts" / "slug.py"
_SLUG_CACHE: dict[Path, str] = {}
MUTATING_COMMANDS = ("podman", "nft", "ssh", "uv", "pgrep")
_UNSET = object()

# P0-1 git 通道: 容器不再经 pasta 映射访问 host daemon (宿主换网络后映射失效).
# 改为: host 侧 socat 把 unix socket (落容器挂载目录) 桥到 daemon 回环端口;
# 容器内 socat 监听固定回环端口转发到该 socket, remote 恒定, 永不失配.
GIT_CONTAINER_PORT = 9418
GIT_BRIDGE_CONTAINER_DIR = "/run/swt-git"
GIT_BRIDGE_SOCK = "git.sock"

# D005: 新容器全局 git 身份在 birth 键级注入 (合并进既有 ~/.gitconfig, 不覆盖整份);
# 值取容器用户名与仓库既有作者, 消除每个新容器首次提交必失败.
GIT_IDENTITY_NAME = "bolo"
GIT_IDENTITY_EMAIL = "921402781@qq.com"

# D003: 每个容器预留 6 个 web 端口 8800-8805 (8800 present / 8801 navigate / 8802-8805 预留),
# 宿主一律 0.0.0.0 动态发布 (禁回环); STATE 逐口登记, 交付包仍只列 8800.
WEB_CONTAINER_PORTS = (8800, 8801, 8802, 8803, 8804, 8805)

# Google 公开前端网段, 覆盖 agy 的 googleapis/OAuth 解析结果, 不是精确地址钉扎.
# Google 调整网段后需更新常量; 已固定创建继续使用其记录中的默认项.
AGY_DEFAULT_ALLOW = ("142.250.0.0/15", "172.217.0.0/16", "74.125.0.0/16")
AGY_DEFAULT_ALLOW_REASON = "agy 官方服务 (Google 前端网段)"


def web_port_record_key(index: int) -> str:
    """D003: 容器端口 8800+index 的 STATE 记录键; index 0 沿用既有 `web-port`."""
    return "web-port" if index == 0 else f"web-port-{index + 1}"

# P1-6/ISSUE-03 agent 系统提示词母本制: 五份母本在 <skill>/agent-prompts/,
# birth 拼装成三份提示词留档 runtime/<identity>/agent-prompts/<容器>/ 后只读单文件
# 挂载进容器; env_docs 生成节与四份小抄落同目录 docs/, 只读挂载到 ~/docs/.
AGENT_PROMPT_SOURCE_DIR = Path(__file__).resolve().parents[1] / "agent-prompts"
AGENT_PROMPT_MASTERS = ("PUBLIC.md", "ENV.md", "PI.md", "CODEX.md", "KIMI.md")
AGENT_PROMPT_MOUNTS = (
    ("pi_AGENTS.md", "/home/bolo/.pi/agent/AGENTS.md"),
    ("codex_AGENTS.md", "/home/bolo/.codex/AGENTS.md"),
    ("kimi-code_AGENTS.md", "/home/bolo/.kimi-code/AGENTS.md"),
)
# D013: 容器内不再设 ~/AGENTS.md; 本容器事实小抄挂 ~/docs/.
AGENT_DOCS_DIR_NAME = "docs"
AGENT_DOCS_TARGET = "/home/bolo/docs"
# ISSUE-03 D018 birth 验收: 3 份提示词 + 4 份小抄的容器内路径. 顺序与挂载表一致.
AGENT_ENV_CONTAINER_FILES = tuple(
    target for _staged, target in AGENT_PROMPT_MOUNTS
) + tuple(f"{AGENT_DOCS_TARGET}/{name}" for name in DOC_FILES)

# M08 D003 启动脚本母本制: 母本在 <skill>/headed-browser/, birth 解析 chromium
# 精确路径 (F006) 生成实例留档 runtime/<identity>/ 后只读单文件挂载进容器固定路径.
HEADED_BROWSER_MASTER = Path(__file__).resolve().parents[1] / "headed-browser" / "swt-headed-browser.sh"
HEADED_BROWSER_CONTAINER_PATH = "/home/bolo/.local/bin/swt-headed-browser.sh"
CHROMIUM_PATH_PLACEHOLDER = "__CHROMIUM__"
# UD-06: 多 rev 并存取最高 (sort -V | tail -1), throwaway 一次性成本约 1s.
CHROMIUM_RESOLVE_PIPELINE = (
    "ls -d /home/bolo/.cache/ms-playwright/chromium-*/chrome-linux*/chrome | sort -V | tail -1"
)

# skill 库运行期挂载: host ~/.agents/skills 只读挂进容器同路径, 遮蔽镜像烤入
# 副本 (实时跟随 host 版本); 每个带 pyproject 的项目另挂 .venv 匿名卷 — 从镜像
# 播种可写, 源码树保持 ro. 依赖锁定靠已部署的 uv.lock, venv 种子与 lock 不匹配
# 时容器内无法联网重装, 需重建 base.
SKILLS_HOST_DIR = Path.home() / ".agents" / "skills"
SKILLS_CONTAINER_DIR = "/home/bolo/.agents/skills"

# 兼容旧版 llm-select 的独立数据目录只读挂载. 新版数据随 skill 分发并由上方
# skills 挂载提供, 默认不再读此目录; 保留挂载供旧版或显式 --scores/--catalog 使用.
# 缺失/权限不足时软跳过并告警, 不影响新版 skill, 不阻断 birth.
LLM_SELECT_HOST_DIR = Path.home() / ".agents" / "llm-select"
LLM_SELECT_CONTAINER_DIR = "/home/bolo/.agents/llm-select"

# Maven 配置是可选挂载. host 常见权限为 ~/.m2 0700 / settings.xml 0600,
# rootless bind 后容器 bolo 无法读取, 故 birth 只在源文件存在且可读时把副本
# 放进受保护的 runtime 目录, 再将副本只读挂到 Maven 默认路径.
MAVEN_SETTINGS_HOST = Path.home() / ".m2" / "settings.xml"
MAVEN_SETTINGS_CONTAINER = "/home/bolo/.m2/settings.xml"


class SwtError(Exception):
    def __init__(self, code: int, tag: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.tag = tag
        self.message = message


class SwtEnvError(SwtError):
    def __init__(self, message: str) -> None:
        super().__init__(4, "ENV", message)


class PreconditionError(SwtError):
    def __init__(self, message: str) -> None:
        super().__init__(2, "FAIL", message)


def run(
    command: list[str],
    *,
    cwd: Path | None = None,
    timeout: float | None = None,
    input: str | None = None,
) -> subprocess.CompletedProcess[str]:
    try:
        # input 仅在需要 stdin 的调用点传入 (M08 ISSUE-06 enroll-device-key),
        # 不污染既有 fake run 边界签名
        options: dict[str, Any] = {"cwd": cwd, "timeout": timeout}
        if input is not None:
            options["input"] = input
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            **options,
        )
    except FileNotFoundError as exc:
        raise SwtEnvError(f"缺少环境命令: {command[0]}") from exc


def validate_git_hide_refs_syntax() -> None:
    """重验写面限制依赖的 git 能力: worktree 级多值配置 + receive.hideRefs 否定模式.

    读面不再隐藏 refs, 写面只靠 receive.hideRefs 挡下非本对分支/标签, 所以行为重验
    必须真的尝试推送, 不看 upload 广告."""
    with tempfile.TemporaryDirectory(prefix="swt-git-probe-") as temporary:
        root = Path(temporary)
        probe = root / "probe"
        initialized = run(["git", "init", "-q", "-b", "main", str(probe)])
        if initialized.returncode != 0:
            raise SwtEnvError(f"git hideRefs 语法重验初始化失败: {initialized.stderr.strip()}")
        for key, value in (("user.name", "swt-probe"), ("user.email", "swt-probe@example.invalid")):
            configured = run(["git", "-C", str(probe), "config", key, value])
            if configured.returncode != 0:
                raise SwtEnvError(f"git hideRefs 语法重验配置失败: {configured.stderr.strip()}")
        (probe / "probe.txt").write_text("probe\n", encoding="utf-8")
        for command in (
            ["git", "-C", str(probe), "add", "probe.txt"],
            ["git", "-C", str(probe), "commit", "-qm", "probe"],
            # 并行母体 (2026-09-13) 依赖 worktree 级配置: 探测扩展开关 + --worktree 多值读写
            ["git", "-C", str(probe), "config", "extensions.worktreeConfig", "true"],
            ["git", "-C", str(probe), "config", "--worktree", "--add", "receive.hideRefs", "refs/heads"],
            ["git", "-C", str(probe), "config", "--worktree", "--add", "receive.hideRefs", "!refs/heads/main"],
            # 探测要往非 bare 仓的当前分支推, 仅在探测仓放行 (不改生产配置)
            ["git", "-C", str(probe), "config", "receive.denyCurrentBranch", "ignore"],
        ):
            result = run(command)
            if result.returncode != 0:
                raise SwtEnvError(f"git hideRefs 语法重验失败: {result.stderr.strip()}")
        readback = run(["git", "-C", str(probe), "config", "--worktree", "--get-all", "receive.hideRefs"])
        if readback.returncode != 0 or readback.stdout.splitlines() != ["refs/heads", "!refs/heads/main"]:
            raise SwtEnvError(
                "git config --worktree 多值读写重验失败 (需支持 extensions.worktreeConfig): "
                f"{readback.stderr.strip() or readback.stdout.strip()}"
            )
        peer = root / "peer"
        cloned = run(["git", "clone", "-q", str(probe), str(peer)])
        if cloned.returncode != 0:
            raise SwtEnvError(f"git hideRefs 行为重验克隆失败: {cloned.stderr.strip()}")
        for key, value in (("user.name", "swt-probe"), ("user.email", "swt-probe@example.invalid")):
            run(["git", "-C", str(peer), "config", key, value])
        (peer / "peer.txt").write_text("peer\n", encoding="utf-8")
        for command in (
            ["git", "-C", str(peer), "add", "peer.txt"],
            ["git", "-C", str(peer), "commit", "-qm", "peer"],
        ):
            result = run(command)
            if result.returncode != 0:
                raise SwtEnvError(f"git hideRefs 行为重验提交失败: {result.stderr.strip()}")
        allowed = run(["git", "-C", str(peer), "push", "-q", "origin", "HEAD:refs/heads/main"])
        if allowed.returncode != 0:
            raise SwtEnvError(
                "git receive.hideRefs 放行分支重验失败 (本对分支应可写): "
                f"{allowed.stderr.strip() or allowed.stdout.strip()}"
            )
        hidden = run(["git", "-C", str(peer), "push", "-q", "origin", "HEAD:refs/heads/swt-hidden"])
        refs = run(["git", "-C", str(probe), "for-each-ref", "--format=%(refname)"])
        if hidden.returncode == 0 or "refs/heads/swt-hidden" in refs.stdout.splitlines():
            raise SwtEnvError(
                "git receive.hideRefs 否定模式行为重验失败 (隐藏分支仍可写): "
                f"{hidden.stderr.strip() or hidden.stdout.strip()}"
            )


def require_command(name: str) -> None:
    if shutil.which(name) is None:
        raise SwtEnvError(f"PATH 中缺少 {name}")


def resolve_repo(raw_repo: str | None) -> Path:
    base = Path(raw_repo).expanduser() if raw_repo else Path.cwd()
    base = base.resolve()
    result = run(["git", "-C", str(base), "rev-parse", "--git-common-dir"])
    if result.returncode != 0:
        raise PreconditionError("不是 git 仓库, 无法解析主仓")
    common = Path(result.stdout.strip())
    if not common.is_absolute():
        common = (base / common).resolve()
    else:
        common = common.resolve()
    if common.name == ".git":
        return common.parent
    raise PreconditionError("git common dir 不是预期的 .git 目录")


def resolve_project_slug(repo: Path) -> str:
    key = repo.resolve()
    cached = _SLUG_CACHE.get(key)
    if cached is not None:
        return cached
    result = run(["uv", "run", "python", str(SLUG_SCRIPT), repo.name])
    if result.returncode != 0:
        raise SwtEnvError(f"slug.py 失败: {result.stderr.strip()}")
    for line in result.stdout.splitlines():
        if line.startswith("slug="):
            value = line.removeprefix("slug=")
            _SLUG_CACHE[key] = value
            return value
    raise SwtEnvError(f"slug.py 未返回 slug: {result.stdout!r}")


def repo_scope_identity(repo: Path) -> str:
    """仓级作用域名 (锁文件): slug + sha1(主仓路径)[:8], 与旧版 runtime identity 同构造."""
    project_id = str(repo.resolve())
    digest = hashlib.sha1(project_id.encode("utf-8")).hexdigest()[:8]
    return f"{resolve_project_slug(repo)}-{digest}"


def pair_identity(repo: Path, mother: Path) -> str:
    """对级 identity (并行母体): slug + sha1(母体目录路径)[:8]."""
    digest = hashlib.sha1(str(mother.resolve()).encode("utf-8")).hexdigest()[:8]
    return f"{resolve_project_slug(repo)}-{digest}"


def load_runtime_tolerant(path: Path) -> dict[str, Any] | None:
    """扫描用宽松读取: 缺席/畸形一律 None, 不抛错."""
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def runtime_json_files(records_root: Path) -> list[Path]:
    """records-root/runtime 下全部 json 文件 (存在性检查 + 排序枚举).

    按仓过滤 (repo_runtime_files) 与跨仓扫描 (scan_all_runtime_records) 共用
    的文件枚举 helper (评审 standards-1)."""
    directory = records_root / "runtime"
    if not directory.is_dir():
        return []
    return sorted(directory.glob("*.json"))


def repo_runtime_files(records_root: Path, repo: Path) -> list[Path]:
    """本主仓的全部 runtime 文件 (并行母体 = 一对一份; 含旧 scheme 仓级 identity)."""
    repo_str = str(repo.resolve())
    found: list[Path] = []
    for path in runtime_json_files(records_root):
        data = load_runtime_tolerant(path)
        if data is not None and data.get("repo") == repo_str:
            found.append(path)
    return found


def resolve_pair_identity(repo: Path, records_root: Path, mother: Path) -> str:
    """对 identity 解析. 兼容铁律: 旧 scheme (仓路径哈希) runtime 已绑定本母体时原样沿用 —
    桥 socket 路径焊死在运行中容器的 bind mount 里, 不可改名不可搬."""
    new = pair_identity(repo, mother)
    if (records_root / "runtime" / f"{new}.json").is_file():
        return new
    for path in repo_runtime_files(records_root, repo):
        if path.stem == new:
            continue
        data = load_runtime_tolerant(path)
        if data is None:
            continue
        _, directory = runtime_mother(data)
        if directory is not None and directory == mother.resolve():
            return path.stem
    return new


def pair_runtime_path(records_root: Path, repo: Path, mother: Path) -> Path:
    return records_root / "runtime" / f"{resolve_pair_identity(repo, records_root, mother)}.json"


def load_repo_runtimes(records_root: Path, repo: Path) -> list[tuple[Path, dict[str, Any]]]:
    """读入本主仓全部 runtime (跳过不可读文件并告警, 不阻断盘点)."""
    runtimes: list[tuple[Path, dict[str, Any]]] = []
    for path in repo_runtime_files(records_root, repo):
        data = load_runtime_tolerant(path)
        if data is None:
            print(f"[SWT] 跳过不可读 runtime: {path}", file=sys.stderr)
            continue
        runtimes.append((path, data))
    return runtimes


def no_mother_state(*, runtime_stale: bool = False) -> dict[str, Any]:
    state: dict[str, Any] = {
        "branch": None,
        "dir": None,
        "exists": False,
        "worktree-dirty": False,
    }
    if runtime_stale:
        state["runtime-stale"] = True
    return state


def empty_state(repo: Path) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "repo": str(repo.resolve()),
        "mother": no_mother_state(),
        "config": {"swt-form": False},
        "daemon": None,
        "containers": [],
        "image": None,
        "network": None,
        "mothers": [],
    }


def git_values(repo: Path, key: str) -> list[str]:
    result = run(["git", "-C", str(repo), "config", "--get-all", key])
    if result.returncode != 0:
        return []
    return result.stdout.splitlines()


def worktree_entries(repo: Path) -> list[dict[str, str]]:
    result = run(["git", "-C", str(repo), "worktree", "list", "--porcelain"])
    if result.returncode != 0:
        return []
    entries: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for line in result.stdout.splitlines() + [""]:
        if not line:
            if current:
                entries.append(current)
                current = {}
            continue
        key, _, value = line.partition(" ")
        if key == "worktree":
            current["dir"] = value
        elif key == "branch":
            current["branch"] = value.removeprefix("refs/heads/")
    return entries


def runtime_mother(runtime: dict[str, Any] | None) -> tuple[str | None, Path | None]:
    if not runtime:
        return None, None
    mother = runtime.get("mother")
    if isinstance(mother, dict):
        branch = mother.get("branch")
        directory = mother.get("dir")
        return (
            branch if isinstance(branch, str) else None,
            Path(directory).resolve() if isinstance(directory, str) else None,
        )
    branch = runtime.get("mother_branch")
    directory = runtime.get("mother_dir")
    return (
        branch if isinstance(branch, str) else None,
        Path(directory).resolve() if isinstance(directory, str) else None,
    )


def mother_state_from_runtime(repo: Path, runtime: dict[str, Any] | None) -> dict[str, Any]:
    """runtime 记录的母体对齐 worktree 现实: 记录缺失 = 无母体;
    分支无对应 worktree 或目录与记录不符 = runtime-stale."""
    runtime_branch, runtime_dir = runtime_mother(runtime)
    if runtime_branch is None and runtime_dir is None:
        return no_mother_state()
    selected: dict[str, str] | None = None
    for entry in worktree_entries(repo):
        if entry.get("branch") != runtime_branch:
            continue
        if runtime_dir is not None and Path(entry["dir"]).resolve() != runtime_dir:
            continue
        selected = entry
        break
    if selected is None:
        return no_mother_state(runtime_stale=True)
    directory = Path(selected["dir"]).resolve()
    dirty = False
    if directory.is_dir():
        result = run(["git", "-C", str(directory), "status", "--porcelain", "--untracked-files=all"])
        dirty = result.returncode == 0 and bool(result.stdout)
    return {
        "branch": runtime_branch,
        "dir": str(directory),
        "exists": directory.is_dir(),
        "worktree-dirty": dirty,
    }


def expected_repo_config() -> dict[str, list[str]]:
    """仓级 (主仓 config, 跨母体共享): deny 三键 + worktreeConfig 扩展开关."""
    return {
        "receive.denyCurrentBranch": ["updateInstead"],
        "receive.denyNonFastForwards": ["true"],
        "receive.denyDeletes": ["true"],
        "extensions.worktreeConfig": ["true"],
    }


def expected_pair_config(branch: str) -> dict[str, list[str]]:
    """对级 (母体 config.worktree, 每对一份): 只限制写面, 只放行本对母体分支, 写入恒 --add.

    读面不设限 (不配 uploadpack.hideRefs): 容器能看到母体仓全部分支/标签/remote 引用."""
    return {
        "receive.hideRefs": ["refs/heads", f"!refs/heads/{branch}", "refs/tags", "refs/remotes", "refs/replace"],
    }


def worktree_config_values(mother: Path | None, key: str) -> list[str]:
    """母体 config.worktree 的值; 扩展未开/键不存在 → [] (--worktree 读写都要求扩展开启)."""
    if mother is None:
        return []
    result = run(["git", "-C", str(mother), "config", "--worktree", "--get-all", key])
    if result.returncode != 0:
        return []
    return result.stdout.splitlines()


def config_layer_values(repo: Path, mother: Path | None, key: str) -> list[str]:
    """按键所属层读值: 对级键读母体 config.worktree, 其余读主仓 config."""
    if key in PAIR_CONFIG_KEYS:
        return worktree_config_values(mother, key)
    return git_values(repo, key)


def clear_read_hiding(repo: Path, mother: Path | None) -> None:
    """读面不再隐藏 refs: 清掉主仓级与母体 worktree 遗留的 uploadpack.hideRefs.

    旧形态和旧迁移会把该键写在这两层; 只删读面隐藏, 不碰写面 receive.hideRefs.
    缺键不算失败 (git config --unset-all 退出码 5)."""
    commands: list[list[str]] = []
    if git_values(repo, "uploadpack.hideRefs"):
        commands.append(["git", "-C", str(repo), "config", "--unset-all", "uploadpack.hideRefs"])
    if mother is not None and worktree_config_values(mother, "uploadpack.hideRefs"):
        commands.append(["git", "-C", str(mother), "config", "--worktree", "--unset-all", "uploadpack.hideRefs"])
    for command in commands:
        result = run(command)
        if result.returncode != 0:
            raise SwtError(3, "PARTIAL", f"清理遗留 uploadpack.hideRefs 失败: {result.stderr.strip()}")


def config_fingerprint(repo: Path, mother: Path | None) -> str:
    payload = {
        "repo": {key: git_values(repo, key) for key in REPO_CONFIG_KEYS},
        "pair-dir": str(mother) if mother else None,
        "pair": {key: worktree_config_values(mother, key) for key in PAIR_CONFIG_KEYS} if mother else {},
    }
    return hashlib.sha256(canonical_json(payload).encode()).hexdigest()


def values_match(actual: list[str], wanted: list[str]) -> bool:
    return Counter(actual) == Counter(wanted) if len(wanted) > 1 else actual == wanted


def config_matches_multiset(repo: Path, mother: Path | None, expected: dict[str, list[str]]) -> bool:
    return all(values_match(config_layer_values(repo, mother, key), wanted) for key, wanted in expected.items())


def pair_config_matches(repo: Path, mother: Path | None, branch: str | None) -> bool:
    """swt-form 对级判定: 仓级四键 + 本对 config.worktree 写面限制全部就位,
    且两层都没有遗留的读面隐藏."""
    if branch is None:
        return False
    if not config_matches_multiset(repo, None, expected_repo_config()):
        return False
    if mother is None:
        return False
    if git_values(repo, "uploadpack.hideRefs") or worktree_config_values(mother, "uploadpack.hideRefs"):
        return False
    return config_matches_multiset(repo, mother, expected_pair_config(branch))


def validate_config_before_resources(repo: Path, mother: Path | None, expected: dict[str, list[str]]) -> None:
    for key, wanted in expected.items():
        actual = config_layer_values(repo, mother, key)
        if not actual or values_match(actual, wanted):
            continue
        # 旧版对级配置只缺 refs/replace. 仅接受完整旧集合, 由 configure_repo
        # 在本对内补上这一项; 其他缺项/额外值仍拒绝覆盖.
        legacy = [value for value in wanted if value != "refs/replace"]
        if key in PAIR_CONFIG_KEYS and "refs/replace" in wanted and values_match(actual, legacy):
            continue
        raise PreconditionError(
            f"git config {key} 已有错误值, 不覆盖: 现有={actual!r}, 期望={wanted!r}"
        )


def config_unset_all(repo: Path, mother: Path | None, key: str) -> None:
    command = ["git", "-C", str(mother if key in PAIR_CONFIG_KEYS else repo), "config"]
    if key in PAIR_CONFIG_KEYS:
        if mother is None:
            return
        command.append("--worktree")
    command.extend(["--unset-all", key])
    run(command)


def config_add_value(repo: Path, mother: Path | None, key: str, value: str) -> subprocess.CompletedProcess[str]:
    # 对级键必须 -C 母体目录 (--worktree 写当前工作树的 config.worktree;
    # -C 主仓会写进主工作树的 config.worktree, 张冠李戴)
    command = ["git", "-C", str(mother if key in PAIR_CONFIG_KEYS else repo), "config"]
    if key in PAIR_CONFIG_KEYS:
        if mother is None:
            raise SwtError(3, "PARTIAL", f"对级配置 {key} 缺母体目录, 无法写入")
        command.append("--worktree")
    command.extend(["--add", key, value])
    return run(command)


def restore_config(repo: Path, mother: Path | None, snapshot: dict[str, list[str]]) -> None:
    for key, values in snapshot.items():
        config_unset_all(repo, mother, key)
        for value in values:
            config_add_value(repo, mother, key, value)


def configure_repo(repo: Path, mother: Path, branch: str) -> None:
    """两层一次写齐: 先仓级 (含 worktreeConfig 开关), 后对级 (--worktree --add);
    失败回滚快照. 对级多值恒 --add (裸赋值会覆盖前值, 实验踩坑)."""
    expected = {**expected_repo_config(), **expected_pair_config(branch)}
    snapshot = {key: config_layer_values(repo, mother, key) for key in expected}
    validate_config_before_resources(repo, mother, expected)
    try:
        clear_read_hiding(repo, mother)
        for key, values in expected.items():
            missing = Counter(values) - Counter(snapshot.get(key, []))
            for value in values:
                if missing[value] <= 0:
                    continue
                result = config_add_value(repo, mother, key, value)
                if result.returncode != 0:
                    raise PreconditionError(f"写入 git config {key} 失败: {result.stderr.strip()}")
                missing[value] -= 1
        if not config_matches_multiset(repo, mother, expected):
            restore_config(repo, mother, snapshot)
            raise PreconditionError("git config 写入后校验失败, 已回滚快照")
    except SwtError:
        restore_config(repo, mother, snapshot)
        raise


def print_state(state: dict[str, Any], progress: str) -> None:
    print(progress)
    print("STATE " + json.dumps(state, ensure_ascii=False, separators=(",", ":")))


def load_runtime(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PreconditionError(f"runtime 状态不可读取: {path}") from exc
    if not isinstance(data, dict):
        raise PreconditionError(f"runtime 状态不是对象: {path}")
    return data


def atomic_write_text(path: Path, content: str) -> None:
    """原子写文本: 同目录临时文件 + replace, 杜绝半截文件."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(content, encoding="utf-8")
    os.replace(temporary, path)


def atomic_write_json(path: Path, value: dict[str, Any]) -> None:
    # runtime/收据共用私有持久写入, resume 不得把网络事务文件换回 0644.
    network_maintenance.FileStore().write(path, value)


def resolve_mother_branch(_repo: Path, raw_branch: str) -> str:
    """母体分支名 = use-worktree 第零步产出的目标分支名原文 (不二次前缀化)."""
    value = raw_branch.strip()
    if not value:
        raise SwtEnvError("母体分支名为空")
    return value


def mother_dir_name(repo: Path, branch: str) -> str:
    """母体目录名 = use-worktree slug 规则 (<项目>-<真实来源分支>-<目标分支>)."""
    result = run(["uv", "run", "python", str(SLUG_SCRIPT), repo.name, default_branch(repo), branch])
    if result.returncode != 0:
        raise SwtEnvError(f"slug.py 失败: {result.stderr.strip()}")
    for line in result.stdout.splitlines():
        if line.startswith("dir="):
            value = line.removeprefix("dir=").strip()
            if value:
                return value
    raise SwtEnvError(f"slug.py 未返回 dir=: {result.stdout!r}")


def mother_path(repo: Path, branch: str) -> Path:
    # 母体 = 主仓同级兄弟目录 (用户拍板: 与 host 路径字面一致)
    return (repo.parent / mother_dir_name(repo, branch)).resolve()


def ref_tip(repo: Path, branch: str) -> str | None:
    result = run(["git", "-C", str(repo), "rev-parse", f"refs/heads/{branch}"])
    return result.stdout.strip() if result.returncode == 0 else None


def load_inherited_env(records_root: Path, slug: str) -> dict[str, str]:
    """环境变量继承清单: <records-root>/env.conf (全局) + <records-root>/<slug>/env.conf (项目, 同名覆盖).
    每行 NAME (值取 host 当前环境, 文件不存秘密) 或 NAME=value (固定值)."""
    inherited: dict[str, str] = {}
    for path in (records_root / "env.conf", records_root / slug / "env.conf"):
        if not path.is_file():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, value = line.split("=", 1)
                inherited[key.strip()] = value.strip()
            elif line in os.environ:
                inherited[line] = os.environ[line]
            else:
                print(f"[SWT] env 继承跳过: {line} (host 未设置)", file=sys.stderr)
    return inherited


# 隧道/虚拟接口前缀: 这些接口上的全局地址局域网够不着, 不得作局域网入口交付
# (VPN 在场时默认路由指向隧道, 跟默认路由必取错 — M14 发现 4)
TUNNEL_INTERFACE_PREFIXES = (
    "tun", "tap", "wg", "ppp", "utun", "ts", "tailscale",
    "docker", "veth", "br-", "virbr", "zt", "podman",
)


def lan_ip() -> str | None:
    """局域网入口 IP: 优先非隧道接口的全局 IPv4; 全是隧道/虚拟接口时退回默认路由口径."""
    addr = run(["ip", "-o", "-4", "addr", "show", "scope", "global"])
    for line in addr.stdout.splitlines():
        match = re.match(r"\d+: (\S+)\s+inet (\d+\.\d+\.\d+\.\d+)/", line)
        if match and not match.group(1).startswith(TUNNEL_INTERFACE_PREFIXES):
            return match.group(2)
    result = run(["ip", "-o", "-4", "route", "get", "1.1.1.1"])
    match = re.search(r"src (\d+\.\d+\.\d+\.\d+)", result.stdout)
    return match.group(1) if match else None


def confirmed_lan_address_path(records_root: Path) -> Path:
    """已确认局域网地址持久文件 (D010/UD-03): host 级, 放 records_root 根级."""
    return records_root / "lan-address"


def read_confirmed_lan_address(records_root: Path) -> str | None:
    """读取已确认局域网地址; 无持久文件或内容为空返回 None (无值, 不猜测)."""
    path = confirmed_lan_address_path(records_root)
    if not path.is_file():
        return None
    value = path.read_text(encoding="utf-8").strip()
    return value or None


def write_confirmed_lan_address(records_root: Path, address: str) -> None:
    """写入已确认局域网地址 (纯文本一行), 原子写 (与 atomic_write_json 共用骨架)."""
    atomic_write_text(confirmed_lan_address_path(records_root), address + "\n")


def list_lan_groups(records_root: Path) -> tuple[list[dict[str, Any]], str | None]:
    """list 的局域网地址组 (D007, 勿改 lan_ip 原函数): lan-address 已确认值
    排最前 kind=confirmed, 其余非隧道网卡全局 IPv4 逐网卡 kind=candidate
    (枚举序即 ip 输出序), 同地址去重, 已确认值不再重复出现在候选组.
    已确认值也须过 BR-006 过滤: 资格 = 出现在当前枚举的某个非隧道全局网卡上;
    不满足 (值在隧道/虚拟接口上, 或当前枚举中不存在) 则不产 confirmed 组,
    返回 (groups, 被跳过的已确认值) 由调用方打 reason 行 (BR-004)."""
    confirmed = read_confirmed_lan_address(records_root)
    candidates: list[dict[str, Any]] = []
    iface_by_addr: dict[str, str] = {}
    for line in run(["ip", "-o", "-4", "addr", "show", "scope", "global"]).stdout.splitlines():
        match = re.match(r"\d+: (\S+)\s+inet (\d+\.\d+\.\d+\.\d+)/", line)
        if not match or match.group(1).startswith(TUNNEL_INTERFACE_PREFIXES):
            continue
        iface, addr = match.group(1), match.group(2)
        if addr in iface_by_addr:
            continue
        iface_by_addr[addr] = iface
        if addr != confirmed:
            candidates.append({"addr": addr, "iface": iface, "kind": "candidate"})
    if not confirmed:
        return candidates, None
    iface = iface_by_addr.get(confirmed)
    if iface is None:
        return candidates, confirmed
    return [{"addr": confirmed, "iface": iface, "kind": "confirmed"}] + candidates, None


def require_valid_lan_ip(address: str) -> str:
    """--lan-ip 格式门禁 (仿 --hostname RFC1123 校验先例): 非法 IPv4 → PreconditionError."""
    try:
        ipaddress.IPv4Address(address)
    except ipaddress.AddressValueError:
        raise PreconditionError(f"--lan-ip 非法 (须为 IPv4 地址): {address}")
    return address


def lan_address_decision(
    records_root: Path,
    identity: str,
    fingerprint: dict[str, Any],
    lan_ip_arg: str | None,
    stale: bool,
) -> tuple[str, str, list[str]] | None:
    """D010/UD-03: 无已确认地址且未给 --lan-ip → lan-address 待决 (DECIDE + exit 1).
    走 decision_pending 收据闭环 (与其他 kind 同款): 指纹失配废票重问, 匹配即消费.
    已确认值优先 (持久文件或本次 flag 均视为已答); lan_ip() 现算值仅作候选提示
    (明确标注未确认, F006: 猜测不冒充可达), 不落确认值, 不作交付用址."""
    answered = bool(lan_ip_arg) or read_confirmed_lan_address(records_root) is not None
    if answered:
        return decision_pending(
            records_root, identity, "lan-address", fingerprint, True,
            "", "网络/配置状态已变化, 请重新确认宿主局域网地址",
            ["--lan-ip <addr>"], stale)
    candidate = lan_ip()
    hint = f"; 候选: {candidate} (候选, 未确认)" if candidate else ""
    return decision_pending(
        records_root, identity, "lan-address", fingerprint, False,
        f"请确认宿主局域网地址 (交付局域网 URL 用址){hint}",
        "网络/配置状态已变化, 请重新确认宿主局域网地址",
        ["--lan-ip <addr>"], stale)


def create_mother_worktree(repo: Path, branch: str, base: str | None = None) -> Path:
    directory = mother_path(repo, branch)
    directory.parent.mkdir(parents=True, exist_ok=True)
    if ref_tip(repo, branch):
        # 分支 ref 已存在 (上次终结后留存): 直接检出, 不再 -b 新建
        command = ["git", "-C", str(repo), "worktree", "add", str(directory), branch]
    else:
        command = ["git", "-C", str(repo), "worktree", "add", "-b", branch,
                   str(directory), base or default_branch(repo)]
    result = run(command)
    if result.returncode != 0:
        raise PreconditionError(f"创建母体失败: {result.stderr.strip()}")
    return directory




def live_repo_containers(repo: Path) -> list[dict[str, Any]]:
    try:
        return podman_json([
            "podman", "ps", "--filter", f"label=sandbox-worktree.repo={repo}",
            "--format", "json",
        ])
    except SwtEnvError:
        return []


def podman_row_name(row: dict[str, Any]) -> str:
    """podman ps 行的容器名: Names 列表取首项, 单名字符串剥前导 '/'; 无名返回 ''."""
    names = row.get("Names") or row.get("Name") or []
    if isinstance(names, list):
        return names[0] if names else ""
    return str(names).lstrip("/")


def birth_active_container_conflict(
    runtime: dict[str, Any] | None,
    live_rows: list[dict[str, Any]],
    branch: str,
    new_name: str,
) -> str | None:
    """D003: 同母体已有活跃容器 → 返回拒绝原因 (含旧容器名与 terminate 指引), 否则 None.
    活跃语义 = is_active_container (记录未 retired); 同名重入 (失败重试) 不算冲突;
    别的母体容器不影响本检查. 不追溯处置既有容器 (D009), 只拒绝本次新建.
    覆盖范围 (UD-12): live 兜底只认运行中容器 (live_repo_containers 走 `podman ps`,
    无 -a), 同为仓级 label 过滤; "停止但未终结仍算活跃" 的拒绝
    由 runtime 记录保证 (记录不看运行态, 未 retired 即活跃), 不依赖 live 行."""
    records = runtime.get("containers", []) if isinstance(runtime, dict) else []
    if not isinstance(records, list):
        records = []
    retired_names = {
        str(record.get("name")) for record in records
        if isinstance(record, dict) and record.get("retired") and record.get("name")
    }
    active: set[str] = set()
    for record in records:
        if is_active_container(record) and record.get("name"):
            active.add(str(record["name"]))
    for row in live_rows:
        if not isinstance(row, dict):
            continue
        labels = row.get("Labels") if isinstance(row.get("Labels"), dict) else {}
        row_branch = labels.get("sandbox-worktree.mother") or labels.get("sandbox-worktree.branch")
        if row_branch != branch:
            continue
        name = podman_row_name(row)
        if name and str(name) not in retired_names:
            active.add(str(name))
    active.discard(new_name)
    if not active:
        return None
    old = sorted(active)[0]
    return (
        f"母体 {branch} 已有活跃容器 {old} (一母体同一时刻只允许一个活跃容器); "
        f"请先 terminate --name {old} 再重新 birth"
    )


def find_mother(repo: Path, branch: str) -> tuple[Path | None, bool]:
    target = mother_path(repo, branch)
    for entry in worktree_entries(repo):
        if entry.get("branch") == branch:
            directory = Path(entry["dir"]).resolve()
            dirty = False
            if directory.is_dir():
                status_result = run([
                    "git", "-C", str(directory), "status", "--porcelain", "--untracked-files=all",
                ])
                dirty = status_result.returncode == 0 and bool(status_result.stdout)
            return directory, dirty
    return (target if target.exists() else None), False


def daemon_export_paths(pid: int, command: str) -> set[str]:
    """pgrep 的文本会丢失空格边界, 优先读真实 argv; 只比较精确 export 路径."""
    try:
        argv = Path(f"/proc/{pid}/cmdline").read_bytes().decode().rstrip("\0").split("\0")
    except (OSError, UnicodeError):
        try:
            argv = shlex.split(command)
        except ValueError:
            return set()
    start = 2 if len(argv) > 1 and argv[1] == "daemon" else 1
    paths = {Path(arg).resolve() for arg in argv[start:] if arg.startswith("/")}
    mothers = set()
    for path in paths:
        if (path / "gitdir").is_file():
            try:
                path = Path((path / "gitdir").read_text().strip()).parent
            except (OSError, UnicodeError) as exc:
                print(f"[SWT] 无法反解 daemon 母体: {path}: {type(exc).__name__}", file=sys.stderr)
                continue
        elif path.name == ".git":
            path = path.parent
        mothers.add(str(path))
    return mothers


def daemon_pids_for_serve_path(serve_path: Path) -> list[int]:
    """逐个核对 daemon 的精确 export 路径, 不按共同 base-path 杀进程.
    多子模块 daemon 也能按任一登记母体识别, 不误伤同父目录的其他 daemon."""
    result = run(["pgrep", "-af", "git[ -]daemon"])
    if result.returncode not in (0, 1):
        return []
    pids: list[int] = []
    target = str(serve_path.resolve())
    for line in result.stdout.splitlines():
        fields = line.strip().split(None, 1)
        if not fields or not fields[0].isdigit():
            continue
        pid = int(fields[0])
        command = fields[1] if len(fields) > 1 else ""
        if pid == os.getpid() or "pgrep" in command:
            continue
        if target in daemon_export_paths(pid, command):
            pids.append(pid)
    return pids


def process_alive(pid: object) -> bool:
    if not isinstance(pid, int):
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class DaemonHandle(NamedTuple):
    process: subprocess.Popen[str]
    address: str
    port: int
    base_path: Path


class NetworkPlan(NamedTuple):
    mode: str
    allow: tuple[str, ...]
    deny: tuple[str, ...]
    gateway: str
    container_ip: str
    netns: str | None = None
    route_gateway: str | None = None
    container: str | None = None  # 容器名, whitelist 用它读 resolv.conf 推导真实解析器


def reserve_port(address: str) -> tuple[socket.socket, int]:
    reservation = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    reservation.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    reservation.bind((address, 0))
    return reservation, reservation.getsockname()[1]


def start_daemon(mother: Path, submodules: list[dict[str, Any]] | None = None) -> DaemonHandle:
    """单仓保持原服务路径; 子模块模式精确导出各母体私有 gitdir.
    对级写面限制随 config.worktree 生效, 只听宿主回环."""
    submodules = submodules or []
    base_path = daemon_base_path(mother, submodules)
    exports = [str(mother.resolve()), *[item["mother_dir"] for item in submodules]]
    if submodules:
        # --strict-paths 只认真实 gitdir, 不认 linked worktree 的 .git 文件.
        # 直接导出各私有 gitdir, 原生 updateInstead 仍更新其母体, 且拒绝一切后代仓库.
        exports = [str(mother_git_dir(Path(path))) for path in exports]
    last_error = ""
    for _ in range(5):
        try:
            reservation, port = reserve_port("127.0.0.1")
        except OSError as exc:
            last_error = str(exc)
            continue
        # 允许目录只给母体工作树本身: 兄弟仓库由 daemon 原生拒绝 (行为已实测),
        # export-ok 标记 (无 --export-all) 是第二道闸, 落母体私有 git 目录.
        command = [
            "git", "daemon", "--enable=receive-pack", f"--base-path={base_path}",
            "--listen=127.0.0.1", f"--port={port}", "--reuseaddr",
            "--log-destination=none", *(["--strict-paths"] if submodules else []), *exports,
        ]
        try:
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        except OSError as exc:
            reservation.close()
            last_error = str(exc)
            continue
        reservation.close()
        time.sleep(0.15)
        if process.poll() is not None:
            last_error = process.stderr.read().strip() if process.stderr else "daemon exited"
            continue
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return DaemonHandle(process, "127.0.0.1", port, base_path)
        except OSError as exc:
            last_error = str(exc)
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)
    raise SwtError(3, "PARTIAL", f"daemon 启动失败: {last_error}; 请释放端口后重跑 birth")


def git_bridge_dir(records_root: Path, identity: str) -> Path:
    return records_root / "runtime" / identity / "git-bridge"


def git_bridge_socket_path(records_root: Path, identity: str) -> Path:
    return git_bridge_dir(records_root, identity) / GIT_BRIDGE_SOCK


def git_bridge_pids(socket_path: Path) -> list[int]:
    """按 socket 路径找 host 侧桥进程 (含 runtime 未记录的孤儿)."""
    result = run(["pgrep", "-af", rf"socat.*UNIX-LISTEN:{re.escape(str(socket_path))}"])
    if result.returncode not in (0, 1):
        return []
    pids: list[int] = []
    for line in result.stdout.splitlines():
        fields = line.strip().split(None, 1)
        if fields and fields[0].isdigit() and int(fields[0]) != os.getpid():
            pids.append(int(fields[0]))
    return pids


def start_git_bridge(records_root: Path, identity: str, daemon_port: int) -> dict[str, Any]:
    """host 侧桥 (P0-1): socat 把 unix socket (容器挂载目录内) 桥到 daemon 回环端口.
    重入幂等: 同路径旧桥 (含孤儿) 先收, socket 文件重建."""
    require_command("socat")
    directory = git_bridge_dir(records_root, identity)
    directory.mkdir(parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    socket_path = git_bridge_socket_path(records_root, identity)
    for pid in git_bridge_pids(socket_path):
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            continue
    socket_path.unlink(missing_ok=True)
    process = subprocess.Popen(
        [
            "socat",
            f"UNIX-LISTEN:{socket_path},fork,mode=600",
            f"TCP:127.0.0.1:{daemon_port}",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if process.poll() is not None:
            detail = process.stderr.read().strip() if process.stderr else "socat exited"
            raise SwtError(3, "PARTIAL", f"git 桥 socat 启动失败: {detail}")
        if socket_path.exists():
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
                    probe.connect(str(socket_path))
                return {"pid": process.pid, "socket": str(socket_path), "daemon-port": daemon_port}
            except OSError:
                pass
        time.sleep(0.05)
    process.terminate()
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=2)
    raise SwtError(3, "PARTIAL", "git 桥 socat 启动超时 (socket 未就绪)")


def stop_git_bridge(runtime: dict[str, Any] | None, records_root: Path, identity: str) -> list[int]:
    """收 host 侧桥: 记录 pid + 同路径孤儿一并收, socket 文件删除. 幂等."""
    pids: set[int] = set()
    daemon = runtime.get("daemon") if isinstance(runtime, dict) else None
    bridge = daemon.get("bridge") if isinstance(daemon, dict) else None
    if isinstance(bridge, dict) and isinstance(bridge.get("pid"), int):
        pids.add(bridge["pid"])
    socket_path = git_bridge_socket_path(records_root, identity)
    pids.update(git_bridge_pids(socket_path))
    killed: list[int] = []
    for pid in sorted(pids):
        if pid == os.getpid() or not process_alive(pid):
            continue
        killed.append(pid)
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            continue
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline and any(process_alive(pid) for pid in pids):
        time.sleep(0.05)
    for pid in sorted(pids):
        if process_alive(pid):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    socket_path.unlink(missing_ok=True)
    return killed


def ensure_git_bridge(records_root: Path, identity: str, runtime: dict[str, Any]) -> dict[str, Any]:
    """daemon 记录在位时保证桥存活 (birth 各重入分支共用); 死了就地重建."""
    daemon_record = runtime.get("daemon")
    if not isinstance(daemon_record, dict) or not isinstance(daemon_record.get("port"), int):
        raise SwtError(3, "PARTIAL", "daemon runtime 记录缺失, 无法建 git 桥")
    bridge = daemon_record.get("bridge")
    socket_value = bridge.get("socket") if isinstance(bridge, dict) else None
    if (
        isinstance(bridge, dict)
        and process_alive(bridge.get("pid"))
        and isinstance(socket_value, str)
        and Path(socket_value).exists()
    ):
        return bridge
    bridge = start_git_bridge(records_root, identity, int(daemon_record["port"]))
    daemon_record["bridge"] = bridge
    return bridge


def stop_daemon_pids(pids: set[int]) -> None:
    """收指定 daemon 进程: SIGTERM → 2s 宽限 → SIGKILL. 幂等."""
    for pid in sorted(pids):
        if pid == os.getpid() or not process_alive(pid):
            continue
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            continue
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline and any(process_alive(pid) for pid in pids):
        time.sleep(0.05)
    for pid in sorted(pids):
        if process_alive(pid):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def place_daemon_export_ok(mother: Path) -> None:
    """git-daemon-export-ok 落工作树私有 git 目录 (rev-parse 推导, 禁拼
    <主仓>/.git/worktrees/<名>: worktree gitdir 名与目录名不保证一致).
    放工作树目录本身无效 (实测报 access denied or repository not exported)."""
    result = run(["git", "-C", str(mother), "rev-parse", "--git-dir"])
    if result.returncode != 0:
        raise SwtError(3, "PARTIAL", f"解析母体私有 git 目录失败: {result.stderr.strip()}")
    gitdir = Path(result.stdout.strip())
    if not gitdir.is_absolute():
        gitdir = (mother / gitdir).resolve()
    (gitdir / "git-daemon-export-ok").touch()


def legacy_pair_branches(repo: Path) -> list[str]:
    """旧形态放行分支: 主仓 config 旧 hideRefs 键里的 !refs/heads/<分支> 例外."""
    branches: list[str] = []
    for key in LEGACY_MAIN_HIDE_KEYS:
        for value in git_values(repo, key):
            if value.startswith("!refs/heads/"):
                branch = value.removeprefix("!refs/heads/")
                if branch not in branches:
                    branches.append(branch)
    return branches


def pair_is_legacy_form(repo: Path, mother: Path | None, branch: str | None) -> bool:
    """旧形态判定: 主仓 config 旧 hideRefs 有本对分支例外, 而本对 config.worktree 为空."""
    if branch is None:
        return False
    if branch not in legacy_pair_branches(repo):
        return False
    if mother is not None and any(worktree_config_values(mother, key) for key in PAIR_CONFIG_KEYS):
        return False
    return True


def enable_worktree_config(repo: Path) -> None:
    result = run(["git", "-C", str(repo), "config", "extensions.worktreeConfig", "true"])
    if result.returncode != 0:
        raise SwtError(3, "PARTIAL", f"开启 extensions.worktreeConfig 失败: {result.stderr.strip()}")


def mother_git_dir(mother: Path) -> Path:
    result = run(["git", "-C", str(mother), "rev-parse", "--absolute-git-dir"])
    if result.returncode != 0:
        raise PreconditionError(f"母体 Git 目录不可读: {mother}")
    return Path(result.stdout.strip()).resolve()


def daemon_base_path(mother: Path, submodules: list[dict[str, Any]], repo: Path | None = None) -> Path:
    if not submodules:
        return mother.parent
    return Path(os.path.commonpath([str(repo or resolve_repo(str(mother))), *[
        item["repo"] for item in submodules
    ]]))


def fixed_git_remote(mother: Path, base_path: Path | None = None, *, git_dir: bool = False) -> str:
    """恒定 socket 桥地址; 多母体只开放精确 gitdir, 单仓保持原路径."""
    relative = (mother_git_dir(mother) if git_dir else mother).relative_to(base_path or mother.parent).as_posix()
    return f"git://127.0.0.1:{GIT_CONTAINER_PORT}/{relative}"


def submodule_mother_matches(item: dict[str, Any]) -> bool:
    mother = Path(item["mother_dir"])
    top = run(["git", "-C", str(mother), "rev-parse", "--show-toplevel"])
    branch = run(["git", "-C", str(mother), "symbolic-ref", "--quiet", "--short", "HEAD"])
    try:
        return (top.returncode == 0 and Path(top.stdout.strip()).resolve() == mother
                and branch.returncode == 0 and branch.stdout.strip() == item["branch"]
                and resolve_repo(str(mother)) == Path(item["repo"]))
    except SwtError:
        return False


def resolve_submodules(repo: Path, source: str, mappings: list[list[str]]) -> list[dict[str, Any]]:
    """只认父仓版本中直接登记的 gitlink; 母体由用户提供, 不猜 URL 或创建分支."""
    if not mappings:
        return []
    declared = run(["git", "-C", str(repo), "config", "--null", "--blob", f"{source}:.gitmodules",
                    "--get-regexp", r"^submodule\..*\.path$"])
    if declared.returncode != 0:
        raise PreconditionError("目标主仓版本没有可读取的 .gitmodules 子模块登记")
    names = {}
    for entry in declared.stdout.split("\0"):
        if "\n" in entry:
            key, path = entry.split("\n", 1)
            if path in names:
                raise PreconditionError(f".gitmodules 重复子模块路径: {path}")
            names[path] = key[len("submodule."):-len(".path")]
    result: list[dict[str, Any]] = []
    for path, raw_mother in mappings:
        if (not path or path.startswith("/") or Path(path).as_posix() != path
                or ".." in Path(path).parts or any(ord(c) < 32 or ord(c) == 127 for c in path)):
            raise PreconditionError(f"子模块路径非法: {path!r}")
        tree = run(["git", "-C", str(repo), "ls-tree", "-z", source, "--", path])
        rows = [row for row in tree.stdout.split("\0") if row]
        if (path not in names or tree.returncode != 0 or len(rows) != 1
                or not rows[0].startswith("160000 commit ") or rows[0].partition("\t")[2] != path):
            raise PreconditionError(f"不是主仓直接登记的 Git 子模块: {path}")
        mother = Path(raw_mother).expanduser().resolve()
        branch = run(["git", "-C", str(mother), "symbolic-ref", "--quiet", "--short", "HEAD"])
        if branch.returncode != 0 or not branch.stdout.strip():
            raise PreconditionError(f"子模块母体不存在或未检出分支: {mother}")
        item = {"path": path, "name": names[path], "repo": str(resolve_repo(str(mother))),
                "mother_dir": str(mother), "branch": branch.stdout.strip()}
        if not submodule_mother_matches(item):
            raise PreconditionError(f"子模块母体不是所指定的工作树根目录: {mother}")
        status = run(["git", "-C", str(mother), "status", "--porcelain", "--untracked-files=all"])
        if status.returncode != 0 or status.stdout:
            raise PreconditionError(f"子模块母体不干净或无法检查: {mother}")
        if any(old["path"] == path or old["mother_dir"] == str(mother) for old in result):
            raise PreconditionError(f"重复的子模块路径或母体: {path}, {mother}")
        validate_submodule_config(item)
        result.append(item)
    return sorted(result, key=lambda item: item["path"])


def submodule_fingerprint(submodules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**item, "ref-tip": host_branch_head(Path(item["mother_dir"]), item["branch"]),
             "config": config_fingerprint(Path(item["repo"]), Path(item["mother_dir"]))}
            for item in submodules]


def validate_submodule_config(item: dict[str, Any]) -> None:
    repo, mother = Path(item["repo"]), Path(item["mother_dir"])
    if legacy_pair_branches(repo):
        raise PreconditionError(f"子模块仓仍有旧形态配置, 不自动迁移: {mother}")
    if git_values(repo, "uploadpack.hideRefs") or worktree_config_values(mother, "uploadpack.hideRefs"):
        raise PreconditionError(f"子模块母体已有 uploadpack.hideRefs, 不自动删除, 请人工确认配置: {mother}")
    validate_config_before_resources(repo, mother,
                                     {**expected_repo_config(), **expected_pair_config(item["branch"])})


def configure_submodules(submodules: list[dict[str, Any]]) -> None:
    # 先核对全部附加母体, 不因后一个冲突而改动前一个的配置.
    for item in submodules:
        if not submodule_mother_matches(item):
            raise PreconditionError(f"子模块母体/分支与创建记录不同: {item['mother_dir']}")
        validate_submodule_config(item)
    for item in submodules:
        configure_repo(Path(item["repo"]), Path(item["mother_dir"]), item["branch"])
        place_daemon_export_ok(Path(item["mother_dir"]))


def assert_mothers_available(repo: Path, branch: str, records_root: Path, runtime_file: Path,
                             mother: Path, submodules: list[dict[str, Any]], name: str) -> None:
    """跨主仓/子模块角色查独占; 损坏记录不当作空闲. CLI birth 全局锁保护检查到登记."""
    wanted = {str(mother), *[item["mother_dir"] for item in submodules]}
    if len(wanted) != len(submodules) + 1:
        raise PreconditionError("同一母体不能重复登记为主仓或子模块")
    own = load_runtime(runtime_file) or {}
    retired_names: set[str] = set()
    active_names: set[str] = set()
    for path in runtime_json_files(records_root):
        data = load_runtime(path)
        records = data.get("containers", [])
        if not isinstance(records, list) or any(not isinstance(item, dict) for item in records):
            raise PreconditionError(f"runtime 容器清单不可读, 无法检查母体占用: {path}")
        retired_names.update(item["name"] for item in records if item.get("retired") and item.get("name"))
        active_names.update(item["name"] for item in records if not item.get("retired") and item.get("name"))
        if (path == runtime_file or data.get("stage") == "idle"
                or (records and all(item.get("retired") for item in records))):
            continue
        _, directory = runtime_mother(data)
        claimed = {str(directory), *[item["mother_dir"] for item in data.get("submodules", [])]}
        overlap = wanted & claimed
        if overlap:
            raise PreconditionError(f"母体已被未终结容器占用: {sorted(overlap)[0]}; 请先 terminate 原容器")
    # 无 runtime 的现存主仓容器也不能被附加母体抢占, 包括已停止的容器.
    identities = {(str(repo), branch): str(mother)}
    identities.update({(item["repo"], item["branch"]): item["mother_dir"] for item in submodules})
    for row in podman_json(["podman", "ps", "-a", "--filter", "label=sandbox-worktree.repo", "--format", "json"]):
        if podman_row_name(row) in retired_names - active_names:
            continue
        labels = row.get("Labels") or {}
        key = (labels.get("sandbox-worktree.repo"), labels.get("sandbox-worktree.mother") or labels.get("sandbox-worktree.branch"))
        try:
            claimed = set(json.loads(labels.get("sandbox-worktree.mothers", "[]")))
        except (ValueError, TypeError):
            raise PreconditionError(f"容器母体登记不可读: {podman_row_name(row)}") from None
        if (key in identities or wanted & claimed) and not (podman_row_name(row) == name and own.get("containers")):
            raise PreconditionError(f"母体已有容器 {podman_row_name(row)}")


def container_git_forward_up(name: str) -> bool:
    """容器内转发器是否在监听: 直接读 /proc/net/tcp{,6} (与 swt-vnc 同法, 无额外依赖)."""
    hex_port = f"{GIT_CONTAINER_PORT:04X}"
    result = run([
        "podman", "exec", name, "sh", "-c",
        f"grep -qiE ':{hex_port}[[:space:]]+[0-9A-F]+:[0-9A-F]+[[:space:]]+0A[[:space:]]'"
        " /proc/net/tcp /proc/net/tcp6 2>/dev/null",
    ])
    return result.returncode == 0


def ensure_container_git_forward(name: str) -> None:
    """容器内 socat 转发器 (P0-1): 127.0.0.1:9418 -> 桥 socket. 幂等;
    容器 stop/start 后进程消失, birth/resume 都必须重保. 以 root 跑:
    rootless 下桥 socket (host bolo 属主) 在容器内呈现为 root 属主."""
    if container_git_forward_up(name):
        return
    result = run([
        "podman", "exec", "-d", name, "socat",
        f"TCP-LISTEN:{GIT_CONTAINER_PORT},bind=127.0.0.1,fork,reuseaddr",
        f"UNIX-CONNECT:{GIT_BRIDGE_CONTAINER_DIR}/{GIT_BRIDGE_SOCK}",
    ])
    if result.returncode != 0:
        raise SwtError(3, "PARTIAL", f"容器 git 转发器启动失败: {result.stderr.strip()}")
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if container_git_forward_up(name):
            return
        time.sleep(0.1)
    raise SwtError(3, "PARTIAL", "容器 git 转发器未进入监听 (socat 缺失? 镜像须含 socat)")


def _normalize_prompt_block(blob: bytes) -> bytes:
    """拼装块归一: 非空块尾随换行归一为单个, 空专属段消失 (D006 不写占位)."""
    if not blob.strip():
        return b""
    return blob.rstrip(b"\n") + b"\n"


def _write_if_changed(path: Path, blob: bytes) -> None:
    """幂等落盘: 内容未变不动文件 (留档可比对, 重跑同字节)."""
    if path.is_file() and path.read_bytes() == blob:
        return
    path.write_bytes(blob)


def stage_agent_prompts(records_root: Path, identity: str, container_name: str, *, net_facts: dict) -> Path:
    """ISSUE-03 D013/D019: 读五份母本, 按 BR-001 拼装三份提示词 (PUBLIC + ENV +
    生成节 + 专属段, 空段跳过), env_docs 生成节与四份小抄一并落留档, 返回挂载源
    目录. 每容器一份: 母本更新只对新 birth 的容器生效, 不动运行中容器. 幂等:
    同输入同字节, 仅内容变化时重写; 须在 create 前调用 (产物作挂载源)."""
    if not AGENT_PROMPT_SOURCE_DIR.is_dir():
        raise SwtEnvError(
            f"agent 提示词母本目录缺失: {AGENT_PROMPT_SOURCE_DIR}; "
            "请运行 sync-to-pi.py 同步母本后重试")
    masters: dict[str, bytes] = {}
    for name in AGENT_PROMPT_MASTERS:
        source = AGENT_PROMPT_SOURCE_DIR / name
        if not source.is_file():
            raise SwtEnvError(
                f"agent 提示词母本缺失: {source}; 请运行 sync-to-pi.py 同步母本后重试")
        masters[name] = source.read_bytes()
    facts = {"container": container_name, **net_facts}
    prefix = (_normalize_prompt_block(masters["PUBLIC.md"])
              + _normalize_prompt_block(masters["ENV.md"])
              + render_generation_section(facts).encode())
    composed = {
        "pi_AGENTS.md": prefix + _normalize_prompt_block(masters["PI.md"]),
        "codex_AGENTS.md": prefix + _normalize_prompt_block(masters["CODEX.md"]),
        "kimi-code_AGENTS.md": prefix + _normalize_prompt_block(masters["KIMI.md"]),
    }
    target_dir = records_root / "runtime" / identity / "agent-prompts" / container_name
    docs_dir = target_dir / AGENT_DOCS_DIR_NAME
    docs_dir.mkdir(parents=True, exist_ok=True)
    for name, blob in composed.items():
        _write_if_changed(target_dir / name, blob)
    for name, text in render_docs(facts).items():
        _write_if_changed(docs_dir / name, text.encode())
    return target_dir


def verify_env_mounts(container: str) -> None:
    """ISSUE-03 D018: birth 收尾进容器读 3 份提示词与 4 份小抄, 全部非空且含
    生成标记才返回. 缺/空/无标记 → SwtError(3, PARTIAL) 文案列缺件清单;
    调用时点 = 标 born 前."""
    missing = []
    for path in AGENT_ENV_CONTAINER_FILES:
        result = run(["podman", "exec", container, "cat", path])
        blob = result.stdout if result.returncode == 0 else ""
        if not blob.strip() or BIRTH_MARKER not in blob:
            missing.append(path)
    if missing:
        raise SwtError(3, "PARTIAL", "env 挂载就位检查缺件: " + ", ".join(missing))


def agent_env_facts(args, repo: Path, branch: str, runtime: dict[str, Any], records_root: Path) -> dict[str, Any]:
    """ISSUE-03 F004: create 前可知事实 → env_docs facts. create 后才知的事实
    (宿主端口映射/直通态/resolv 解析器) 不入; 缺失键以缺席文案字段交 env_docs."""
    meta = runtime.get("agent-template")
    if not isinstance(meta, dict):
        meta = {}
    defaults: dict[str, Any] = {}
    snapshot_path = meta.get("snapshot")
    if snapshot_path:
        try:
            value = agent_templates.read_snapshot(Path(snapshot_path), meta.get("snapshot-digest"))
        except (TemplateError, OSError, ValueError, KeyError, TypeError):
            value = None
        if isinstance(value, dict):
            defaults = value.get("template", {}).get("defaults", {}) or {}
    models = {agent: (defaults.get(agent) or {}).get("model", "")
              for agent in ("pi", "codex", "kimi")}
    mother_dir = runtime.get("mother_dir") or ""
    return {
        "repo_path": str(repo.resolve()),
        "host_session_id": runtime.get("host-session-id", ""),
        "mother_dir": Path(mother_dir).name if mother_dir else "",
        "branch": branch,
        "code_path": f"/home/bolo/Workspace/{branch}",
        "mode": getattr(args, "mode", None),
        "deny": list(getattr(args, "deny", []) or []),
        "lan_ip": read_confirmed_lan_address(records_root),
        "template_name": meta.get("name", ""),
        "template_version": meta.get("version", ""),
        "snapshot_digest": meta.get("snapshot-digest", ""),
        "default_models": models,
    }


def resolve_container_chromium_path(image_ref: str) -> str | None:
    """M08 F006/UD-06: throwaway 容器解析 playwright chromium 精确字面路径.
    解析失败 (非零退出/空输出) → stderr 告警 + None, birth 不因此失败
    (该容器仍可终端工作 + noVNC, 仅无直飞)."""
    result = run([
        "podman", "run", "--rm", "--entrypoint", "/bin/sh", image_ref,
        "-c", CHROMIUM_RESOLVE_PIPELINE,
    ])
    path = result.stdout.strip()
    if result.returncode != 0 or not path:
        print(
            f"[SWT] chromium 路径解析失败, 跳过窗口直飞脚本与挂载: {result.stderr.strip() or '空输出'}",
            file=sys.stderr,
        )
        return None
    return path


def stage_headed_browser_script(records_root: Path, identity: str, chromium_path: str) -> Path:
    """M08 D003: 母本 + chromium 精确路径 → 实例脚本落 runtime/<identity>/
    留档 (0755), 返回实例路径. 每容器一份: 母本更新只对新 birth 的容器生效."""
    if not HEADED_BROWSER_MASTER.is_file():
        raise SwtEnvError(f"headed 浏览器启动脚本母本缺失: {HEADED_BROWSER_MASTER}")
    master = HEADED_BROWSER_MASTER.read_text(encoding="utf-8")
    if CHROMIUM_PATH_PLACEHOLDER not in master:
        raise SwtEnvError(f"母本缺占位符 {CHROMIUM_PATH_PLACEHOLDER}: {HEADED_BROWSER_MASTER}")
    target_dir = records_root / "runtime" / identity
    target_dir.mkdir(parents=True, exist_ok=True)
    instance = target_dir / HEADED_BROWSER_MASTER.name
    instance.write_text(master.replace(CHROMIUM_PATH_PLACEHOLDER, chromium_path), encoding="utf-8")
    instance.chmod(0o755)
    return instance


def inspect_container(name: str) -> dict[str, Any]:
    rows = podman_json(["podman", "inspect", name])
    if not rows:
        raise SwtError(3, "PARTIAL", f"容器 {name} 创建后无法 inspect")
    return rows[0]


def container_ip(detail: dict[str, Any]) -> str:
    networks = detail.get("NetworkSettings", {}).get("Networks", {})
    if isinstance(networks, dict):
        for network in networks.values():
            if isinstance(network, dict) and network.get("IPAddress"):
                return str(network["IPAddress"])
    sandbox = detail.get("NetworkSettings", {}).get("SandboxKey")
    if isinstance(sandbox, str) and sandbox:
        result = run(["podman", "unshare", "nsenter", f"--net={sandbox}", "ip", "-o", "-4", "addr", "show"])
        if result.returncode == 0:
            for line in result.stdout.splitlines():
                fields = line.split()
                if len(fields) >= 4 and fields[1] != "lo":
                    return fields[3].split("/", 1)[0]
    value = detail.get("NetworkSettings", {}).get("IPAddress")
    if value:
        return str(value)
    raise SwtError(3, "PARTIAL", "容器已启动但没有可用 IP, 请人工检查后重跑")


def container_netns(detail: dict[str, Any]) -> str | None:
    value = detail.get("NetworkSettings", {}).get("SandboxKey")
    return value if isinstance(value, str) and value else None


def container_gateway(name: str) -> str:
    """容器视角的宿主网关 (pasta 映射地址, DNS 走它); 与 daemon 无关 (P0-1 后 daemon 只听回环)."""
    result = run(["podman", "exec", name, "getent", "hosts", "host.containers.internal"])
    if result.returncode == 0:
        match = re.search(r"(?m)^([0-9.]+)\s+", result.stdout)
        if match:
            return match.group(1)
    return "169.254.1.2"


def parse_resolv_conf_nameservers(text: str) -> list[str]:
    """从 resolv.conf 正文提取 nameserver (仅 IPv4, 去重保序)."""
    servers: list[str] = []
    for line in text.splitlines():
        fields = line.split()
        if len(fields) != 2 or fields[0] != "nameserver":
            continue
        try:
            address = ipaddress.ip_address(fields[1])
        except ValueError:
            continue
        if address.version == 4 and str(address) not in servers:
            servers.append(str(address))
    return servers


def container_dns_servers(name: str) -> list[str]:
    """容器实际解析器: 读容器内 /etc/resolv.conf 的 nameserver (仅 IPv4).

    whitelist 的 DNS 放行必须与真实解析器对齐: pasta 容器 resolv.conf 含 pasta
    DNS 代理与宿主侧 DNS, 不止网关一个地址 (2026-09-14
    swt-firewall-outbound-bypass 修复项 2).
    所有失败形态 (exec 非 0 / podman 缺失 / 超时) 都返回空列表并 stderr 告警,
    不阻断 birth/resume — 调用方退回网关单地址放行.
    """
    try:
        result = run(["podman", "exec", name, "cat", "/etc/resolv.conf"], timeout=10)
    except (SwtEnvError, subprocess.TimeoutExpired) as exc:
        print(f"[SWT] 告警: 读取容器 {name} /etc/resolv.conf 失败 ({exc})", file=sys.stderr)
        return []
    if result.returncode != 0:
        return []
    return parse_resolv_conf_nameservers(result.stdout)


def pasta_network_mismatch(detail: dict[str, Any]) -> str | None:
    """P1-2: pasta --config-net 复制的是容器创建时的宿主接口名/地址; 宿主换网络后
    两者失配 (例: 容器 tun0 192.168.216.x, 宿主现 wlp1s0 192.168.31.x).
    返回人话描述; 无法判定或不失配返回 None."""
    sandbox = container_netns(detail)
    if not sandbox:
        return None
    inside = run(["podman", "unshare", "nsenter", f"--net={sandbox}", "ip", "-o", "-4", "addr", "show"])
    if inside.returncode != 0:
        return None
    container_ifaces: list[tuple[str, str]] = []
    for line in inside.stdout.splitlines():
        fields = line.split()
        if len(fields) >= 4 and fields[1] != "lo":
            container_ifaces.append((fields[1], fields[3].split("/", 1)[0]))
    if not container_ifaces:
        return None
    host = run(["ip", "-o", "-4", "route", "get", "1.1.1.1"])
    match = re.search(r"dev (\S+).*?src (\d+\.\d+\.\d+\.\d+)", host.stdout)
    if not match:
        return None
    host_dev, host_src = match.groups()
    for name, address in container_ifaces:
        if name == host_dev and address == host_src:
            return None
    inner = ", ".join(f"{iface} {address}" for iface, address in container_ifaces)
    return f"容器网卡仍为 {inner}, 宿主当前为 {host_dev} {host_src}"


def pasta_netns(detail: dict[str, Any] | None = None) -> str | None:
    """返回目标容器的 SandboxKey, 仅保留安全的单实例兼容兜底.

    生产调用必须传入 podman inspect 结果. 未传目标时, 只有全机唯一 pasta
    实例才允许使用其 netns, 多实例时宁可失败也不猜别的容器.
    """
    if detail is not None:
        return container_netns(detail)
    try:
        result = run(["pgrep", "-af", "pasta --config-net"])
    except SwtEnvError:
        return None
    if result.returncode != 0:
        return None
    paths = [
        match.group(1)
        for line in result.stdout.splitlines()
        if (match := re.search(r"--netns\s+(\S+)", line))
    ]
    if len(paths) <= 1:
        return paths[0] if paths else None
    unique_paths = sorted(set(paths))
    raise SwtError(
        3,
        "PARTIAL",
        f"发现多个 pasta 实例, 无法安全猜测目标: {', '.join(unique_paths)}; 请改用 podman inspect 的 SandboxKey",
    )


def live_container_netns(name: str) -> str | None:
    """只从指定存活容器的 inspect 结果取得当前 SandboxKey."""
    result = run(["podman", "inspect", name])
    if result.returncode != 0:
        return None
    try:
        rows = json.loads(result.stdout)
    except json.JSONDecodeError:
        return None
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return None
    detail = rows[0]
    state = detail.get("State") if isinstance(detail.get("State"), dict) else {}
    if state.get("Status") != "running":
        return None
    return pasta_netns(detail)


def container_route_gateway(detail: dict[str, Any]) -> str | None:
    sandbox = container_netns(detail)
    if not sandbox:
        return None
    result = run(["podman", "unshare", "nsenter", f"--net={sandbox}", "ip", "route"])
    if result.returncode != 0:
        return None
    match = re.search(r"(?m)^default via ([0-9.]+)", result.stdout)
    return match.group(1) if match else None


def _directed_port_query(name: str, container_port: str) -> tuple[subprocess.CompletedProcess, int | None]:
    """定向 `podman port <名> <容器端口>` 查询 + 行尾端口解析.

    定向查询输出无 '->' (形如 0.0.0.0:49155, 注意不能套全量输出的箭头解析),
    逐行取行尾端口号, 首个可解析行即结果; 查询失败或全无可解析行时端口为 None."""
    result = run(["podman", "port", name, container_port])
    if result.returncode != 0:
        return result, None
    for line in result.stdout.splitlines():
        _host_ip, _, host_port = line.strip().rpartition(":")
        if host_port.isdigit():
            return result, int(host_port)
    return result, None


def container_ssh_port(name: str) -> int:
    result, port = _directed_port_query(name, "22")
    if result.returncode != 0:
        raise SwtError(3, "PARTIAL", f"podman port 失败: {result.stderr.strip()}")
    if port is None:
        raise SwtError(3, "PARTIAL", f"podman port 没有返回 22 端口: {result.stdout.strip()!r}")
    return port


def parse_podman_ports(stdout: str, *, lan_only: bool = False) -> dict[str, int]:
    """podman port 全量输出 -> {容器端口: 宿主端口}.

    同一容器端口多表项时优先 0.0.0.0/[::]; 回环发布 (127.0.0.1) 落
    fallback. 多映射容器 (22 + 6080) 不能再用 '取末行' 旧法.
    lan_only 只取宿主 0.0.0.0 发布, 用于 IPv4 局域网 URL, 避免给旧回环容器假入口.
    """
    preferred: dict[str, int] = {}
    fallback: dict[str, int] = {}
    for line in stdout.splitlines():
        if "->" not in line:
            continue
        container_side, _, host_side = (part.strip() for part in line.partition("->"))
        container_port = container_side.split("/")[0]
        _host_ip, _, host_port = host_side.rpartition(":")
        if not host_port.isdigit() or (lan_only and _host_ip != "0.0.0.0"):
            continue
        if _host_ip in ("0.0.0.0", "[::]"):
            preferred.setdefault(container_port, int(host_port))
        else:
            fallback.setdefault(container_port, int(host_port))
    return {**fallback, **preferred}


def container_vnc_ports(name: str) -> tuple[int | None, int | None]:
    """容器 noVNC 的本机/局域网宿主端口; 不把旧回环映射当局域网入口."""
    result = run(["podman", "port", name])
    output = result.stdout if result.returncode == 0 else ""
    return (parse_podman_ports(output).get("6080"),
            parse_podman_ports(output, lan_only=True).get("6080"))


def container_web_ports(name: str) -> dict[str, int | None]:
    """容器 8800-8805 (web 段, D003) 的宿主映射端口; 一次全量 `podman port` 读取,
    无映射的键为 None (D009 前旧容器无 web 发布)."""
    result = run(["podman", "port", name])
    mapped = parse_podman_ports(result.stdout) if result.returncode == 0 else {}
    return {web_port_record_key(index): mapped.get(str(port))
            for index, port in enumerate(WEB_CONTAINER_PORTS)}


DISPLAY_SCRIPT = Path(__file__).with_name("swt-display.py")
SWT_VNC_PATH = "/usr/local/bin/swt-vnc"


def container_has_swt_vnc(name: str) -> bool:
    """容器镜像是否内置显示栈 (swt-vnc 可执行). 未内置 = 显示栈缺席, 跳过不判失败."""
    return run(["podman", "exec", name, "sh", "-c", f"test -x {SWT_VNC_PATH}"]).returncode == 0


def start_display_stack(name: str, geom: str | None = None) -> tuple[bool, str]:
    """podman exec swt-vnc start (幂等); 返回 (成功, 输出摘要)."""
    command = ["podman", "exec"]
    if geom:
        command.extend(["-e", f"GEOM={geom}"])
    command.extend([name, "swt-vnc", "start"])
    result = run(command, timeout=120)
    return result.returncode == 0, (result.stdout + result.stderr).strip()


def display_stack_status(name: str) -> tuple[bool, str]:
    """swt-vnc status 级秒级检查 (三进程 + 5900/6080 端口)."""
    result = run(["podman", "exec", name, "swt-vnc", "status"], timeout=60)
    return result.returncode == 0, (result.stdout + result.stderr).strip()


WAYLAND_CONTAINER_DIR = "/run/swt-wayland"  # 宿主机 wayland socket 直挂目录 (D051)


def host_wayland_socket() -> Path | None:
    """宿主机 wayland socket 路径 (D051 本机直通); 缺席返回 None."""
    xdg = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    display = os.environ.get("WAYLAND_DISPLAY") or "wayland-0"
    candidate = Path(xdg) / display
    try:
        return candidate if candidate.is_socket() else None
    except OSError:
        return None


def relax_host_wayland_perms(socket_path: Path) -> None:
    """chmod 0777 宿主机 wayland socket (D051 权限解法): rootless uid_map 下直挂
    socket 在容器内属主映射为 root, 0755 属主权下 bolo 连不上; 777 后 bolo 可连.
    宿主暴露面 ≈ 零: 父目录 /run/user/<uid> 是 0700, 其他用户够不着路径; 本机
    同账户进程本来就以 bolo 身份可连. 登录会话重启会重置权限, 故 birth/resume
    都重保. 失败只警不阻 (回退 noVNC 由后续 probe 判定)."""
    try:
        os.chmod(socket_path, 0o777)
    except OSError as exc:
        print(f"[SWT] chmod 0777 {socket_path} 失败: {exc}; 本机直通可能降级", file=sys.stderr)


def host_display_probe(name: str) -> tuple[bool, str]:
    """wayland 直通实测 (D051): 以 bolo 身份 unix connect 直挂 socket, 验证整条
    权限链; python3 缺席 (极简镜像) 时回退 test -S 存在性检查."""
    script = (
        "import socket; s = socket.socket(socket.AF_UNIX); s.settimeout(3); "
        f"s.connect('{WAYLAND_CONTAINER_DIR}/wayland-0'); print('connect-ok')"
    )
    result = run(["podman", "exec", "--user", "bolo", name, "python3", "-c", script], timeout=30)
    if result.returncode == 0:
        return True, result.stdout.strip()
    fallback = run([
        "podman", "exec", "--user", "bolo", name, "test", "-S",
        f"{WAYLAND_CONTAINER_DIR}/wayland-0",
    ], timeout=30)
    if fallback.returncode == 0:
        return True, "socket 存在 (python3 缺席, 未做 connect 实测)"
    return False, (result.stderr or result.stdout).strip()[-160:]


def ensure_host_display(runtime: dict[str, Any], runtime_file: Path, record: dict[str, Any]) -> str:
    """birth/resume 共用的本机直通重保 + 实测 (D051). 失败降级回退 noVNC, 不阻断
    终端工作. 返回 ok / degraded / absent."""
    if record.get("host-display") not in {"mounted", "ok", "degraded"}:
        return "absent"
    name = str(record.get("name"))
    socket_path = host_wayland_socket()
    if socket_path is not None and not record.get("agent-template"):
        relax_host_wayland_perms(socket_path)
    ok, detail = host_display_probe(name)
    record["host-display"] = "ok" if ok else "degraded"
    upsert_container_record(runtime, record, runtime_file)
    if not ok:
        print(f"[SWT] 本机直通降级 (wayland 实测未过: {detail}); 回退 noVNC, 终端工作不受影响", file=sys.stderr)
    return str(record["host-display"])


def run_display_verify(name: str, evidence_dir: Path) -> tuple[bool, str]:
    """全量通道检查 (HTTP/ws/RFB/空白基线/渲染基线 0.2/headless 回切), 独立模块."""
    result = run(
        ["uv", "run", "python", str(DISPLAY_SCRIPT), "verify",
         "--name", name, "--evidence-dir", str(evidence_dir)],
        timeout=900,
    )
    return result.returncode == 0, ((result.stdout or "") + (result.stderr or "")).strip()


def host_port_free(port: int) -> bool:
    """宿主全接口端口是否可绑 (pasta 发布端口占用检测, 多容器回落动态用)."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        probe.bind(("0.0.0.0", port))
        return True
    except OSError:
        return False
    finally:
        probe.close()


def ensure_agent_prompt_parents(container_name: str) -> None:
    """M14 发现 2: 母本单文件挂载的目标父目录若镜像内不存在, podman 会为挂载
    自动建成 root 属主 755, 容器 bolo 在其中无写权限 (kimi ~/.kimi-code 起步即
    EACCES, Maven ~/.m2 本地仓库也无法写入). 启动后逐个保证父目录存在且
    bolo 属主 — 与 D046 注入同模式,
    install -d 对已存在目录也会应用属主, 幂等."""
    parents = sorted({target.rsplit("/", 1)[0] for target in
                      [t for _m, t in AGENT_PROMPT_MOUNTS]
                      + [AGENT_DOCS_TARGET, MAVEN_SETTINGS_CONTAINER]})
    script = " && ".join(f"install -d -o bolo -g bolo {shlex.quote(parent)}" for parent in parents)
    result = subprocess.run(
        ["podman", "exec", container_name, "sh", "-c", script],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise SwtError(3, "PARTIAL", f"母本挂载父目录属主修正失败: {result.stderr.strip()}")


def inject_auth_json(container_name: str) -> None:
    """auth.json 启动后注入 (D046, 替代 D044 只读挂载): rootless uid_map 下 host bolo
    (uid 1000) 的文件在容器内呈现为 root 属主, ro 挂载 + 0600 = 容器 bolo 永不可读
    (F014). 改经 stdin 注入 + chown bolo: 不烤镜像层, 物理上不可能写回 host,
    resume 重注顺带支持换 key; host 缺失时跳过并 stderr 警告 (语义不变)."""
    source = Path.home() / ".pi" / "agent" / "auth.json"
    if not source.is_file():
        print(f"[SWT] auth.json 不存在 ({source}), 跳过注入; 容器内 LLM 凭据需另行注入", file=sys.stderr)
        return
    result = subprocess.run([
        "podman", "exec", "-i", container_name, "sh", "-c",
        "install -d -m 755 -o bolo -g bolo /home/bolo/.pi/agent && "
        "cat > /home/bolo/.pi/agent/auth.json && "
        "chown bolo:bolo /home/bolo/.pi/agent/auth.json && "
        "chmod 600 /home/bolo/.pi/agent/auth.json",
    ], input=source.read_text(encoding="utf-8"), capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise SwtError(3, "PARTIAL", f"auth.json 注入失败: {result.stderr.strip()}")


# M08 ISSUE-06 (N4): 设备→容器当前是密码登录, 取信会话自动化代执行不能每次输密码.
# 单次 podman exec -i: 公钥经 stdin 进容器, 容器内 sh 完成目录保障 + 精确行去重合并.
DEVICE_PUBKEY_CONTAINER_SCRIPT = (
    "key=$(cat); "
    "install -d -m 700 -o bolo -g bolo /home/bolo/.ssh || exit 1; "
    "touch /home/bolo/.ssh/authorized_keys || exit 1; "
    "chown bolo:bolo /home/bolo/.ssh/authorized_keys || exit 1; "
    "chmod 600 /home/bolo/.ssh/authorized_keys || exit 1; "
    'grep -qxF "$key" /home/bolo/.ssh/authorized_keys || '
    "printf '%s\\n' \"$key\" >> /home/bolo/.ssh/authorized_keys"
)


def validate_device_pubkey(pubkey_text: str) -> str:
    """设备公钥校验: 单行、非注释、至少 2 字段 (openssh 公钥 type base64 [comment])."""
    key = pubkey_text.strip()
    if not key or "\n" in key or "\r" in key or key.startswith("#") or len(key.split()) < 2:
        raise PreconditionError(
            "设备公钥非法: 须单行、非注释、至少 2 字段 (openssh 公钥格式 type base64 [comment])")
    return key


def enroll_device_pubkey(container_name: str, pubkey_text: str) -> None:
    """公钥合并进容器 bolo 的 authorized_keys (grep -qxF 逐行去重, 幂等可重跑).
    容器不在 / 容器内命令失败 → 既有错误通道明报 (操作类错误, 非 DECIDE 协议)."""
    key = validate_device_pubkey(pubkey_text)
    result = run(
        ["podman", "exec", "-i", container_name, "sh", "-c", DEVICE_PUBKEY_CONTAINER_SCRIPT],
        input=key + "\n",
    )
    if result.returncode != 0:
        raise PreconditionError(
            f"设备公钥 enroll 失败 (容器 {container_name} 不在或容器内命令出错): {result.stderr.strip()}")


def cmd_enroll_device_key(args: argparse.Namespace) -> int:
    """enroll-device-key 子命令: 读公钥 (--pubkey-file 路径 / - 或缺省 stdin),
    校验后单次 exec 合并, 打印确认与设备侧测试提示."""
    if args.pubkey_file in (None, "-"):
        pubkey_text = sys.stdin.read()
    else:
        path = Path(args.pubkey_file)
        if not path.is_file():
            raise PreconditionError(f"公钥文件不存在: {path}")
        pubkey_text = path.read_text(encoding="utf-8")
    enroll_device_pubkey(args.container, pubkey_text)
    print(f"[SWT] 设备公钥已 enroll: 容器 {args.container} 的 authorized_keys 已合并"
          " (grep -qxF 逐行去重, 幂等可重跑)")
    try:
        port = container_ssh_port(args.container)
    except SwtError:
        port = None
    if port is not None:
        print(f"[SWT] 设备侧验证: ssh -p {port} bolo@127.0.0.1 'echo ok'"
              "  (通过后设备→容器免密, 取信会话可自动化代执行, 不再每次输密码)")
    else:
        print("[SWT] 设备侧验证: ssh bolo@<容器入口> 'echo ok'  (端口见 swt status)")
    return 0


# ---- agy 登录凭据副本 (R3/R4/R5/R6): 官方 agy 在容器内用文件凭据, 只共享
# 单文件副本, 与 CLIProxyAPI 客户端 Key 完全独立; 副本归容器维护, 不回写宿主.

AGY_TOKEN_TOOL = TOOL_DIR + "/runtime.py"
AGY_TOKEN_UPDATE_KIND = "agy-auth-update"
# 容器内 token/check 动作的固定脱敏原因: 与容器实现同源引用 common 常量 (C2), 不再手写文案.
AGY_TOKEN_REFUSALS = frozenset({
    AGY_ERR_UNSUPPORTED_IMAGE, AGY_ERR_EMPTY, AGY_ERR_INPUT_TOO_LARGE, AGY_ERR_BAD_ARGS,
    AGY_ERR_SYMLINK, AGY_ERR_TARGET_NOT_REGULAR, AGY_ERR_TARGET_PERMS, AGY_ERR_TARGET_OWNER,
    AGY_ERR_TARGET_EXISTS, AGY_ERR_DIR_OPEN, AGY_ERR_UNSUPPORTED_ACTION,
})


class AgySourceUnavailable(TemplateError):
    """宿主源凭据不可用 (Q7=A): 缺失/空/不可读/权限或属主不安全/软链.
    birth 非更新模式把它记 absent 继续交付; 专门 update 不合规前置拒绝."""


def fixed_stderr_reason(result: subprocess.CompletedProcess, allowed: frozenset[str]) -> str:
    """只取白名单固定脱敏原因, 不透传子进程原始输出 (字节与文本边界通用)."""
    stderr = result.stderr or ""
    if isinstance(stderr, bytes):
        stderr = stderr.decode("utf-8", "replace")
    for line in stderr.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            payload = json.loads(line)
        except ValueError:
            continue
        reason = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(reason, str) and reason in allowed:
            return reason
    return ""


def run_bytes(command: list[str], *, input: bytes, timeout: float = 120) -> subprocess.CompletedProcess:
    """字节 stdin 边界 (agy 凭据原文, 与 template.operate 的 JSON 通道分工不同):
    OSError = Podman 未启动/不可执行, 容器侧未收到请求, 未改动容器凭据;
    超时 = 只杀死了 podman 客户端, 容器内进程可能已写入, 结果未知 (X2),
    调用方不得把两种失败混同, 也不得自动重试覆盖."""
    try:
        return subprocess.run(command, input=input, capture_output=True, check=False, timeout=timeout)
    except OSError:
        raise TemplateError("agy 凭据注入不能执行 (Podman 未启动或不可执行), 未改动容器凭据") from None
    except subprocess.TimeoutExpired:
        raise TemplateError("agy 凭据注入超时, 结果未知, 须复核容器副本后再试") from None


def read_host_agy_token(source: Path) -> bytes:
    """宿主源凭据只读 (R3): 当前用户所有的 600 普通文件, O_NOFOLLOW 防软链与
    检查/读取之间的替换; 任何不可用都拋 AgySourceUnavailable (固定脱敏原因),
    内容不进日志/异常文本/报告."""
    try:
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        raise AgySourceUnavailable("宿主 agy 凭据缺失/不可读/是符号链接") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600 or info.st_uid != os.getuid():
            raise AgySourceUnavailable("宿主 agy 凭据须为当前用户所有的 600 普通文件")
        with os.fdopen(fd, "rb", closefd=True) as stream:
            fd = -1
            data = stream.read(AGY_TOKEN_MAX + 1)
    finally:
        if fd != -1:
            os.close(fd)
    if not data:
        raise AgySourceUnavailable("宿主 agy 凭据为空, 不可注入")
    if len(data) > AGY_TOKEN_MAX:
        raise AgySourceUnavailable("宿主 agy 凭据过大, 不注入")
    return data


def inject_agy_token(container_id: str, *, source: Path | None = None,
                     overwrite: bool = False) -> str:
    """agy 登录凭据单文件副本注入 (item1): 只经 guard/记录绑定的完整容器 ID exec,
    不按容器名, 不扩大 Podman 权限. 宿主源校验后经 stdin 进容器同路径, 不进
    argv/env/普通日志.

    非更新模式: 宿主源不可用 (Q7=A) 记 absent 继续, 只拒绝复制该文件, 不吞
    Podman/容器侧失败; 缺失与其他不可用原因统一报告. 更新模式: 宿主源不合规照抛
    (agy-auth-update 前置拒绝), 容器侧首次创建回 injected, 覆盖合法副本回
    updated. 返回 injected/exists/updated."""
    if not isinstance(container_id, str) or not re.fullmatch(r"[0-9a-f]{64}", container_id):
        raise TemplateError("容器 ID 须为 64 位十六进制完整 ID, 不按名字注入")
    path = source if source is not None else Path.home() / AGY_TOKEN_REL
    try:
        data = read_host_agy_token(path)
    except AgySourceUnavailable as exc:
        if not overwrite:
            # Q7=A: 宿主源不可用只拒绝复制该文件, birth 继续, 交付 agy 未登录.
            print(f"[SWT] agy: 宿主凭据不可用 ({exc}), 不复制, 交付 agy 未登录", file=sys.stderr)
            return "absent"
        raise
    command = ["podman", "exec", "-i", "--user", "root", container_id,
               "uv", "run", "--no-project", "--offline", "python", AGY_TOKEN_TOOL, "token"]
    if overwrite:
        command.append("update")
    result = run_bytes(command, input=data)
    if result.returncode != 0:
        reason = fixed_stderr_reason(result, AGY_TOKEN_REFUSALS)
        if reason:
            # 白名单拒绝都发生在容器侧写入之前, 未改动容器凭据这一保证成立.
            raise TemplateError(f"agy 凭据注入被容器拒绝: {reason} (未改动容器凭据)")
        raise TemplateError("agy 凭据注入被容器拒绝, 原因未知, 结果未知, 须复核容器副本")
    try:
        report = json.loads(result.stdout.decode("utf-8", "replace"))
    except ValueError:
        raise TemplateError("agy 凭据注入返回不可解析, 结果未知, 须复核容器副本") from None
    if not isinstance(report, dict) or set(report) != {"status"} or report["status"] not in ("injected", "exists", "updated"):
        raise TemplateError("agy 凭据注入报告结构不符, 结果未知, 须复核容器副本")
    if overwrite and report["status"] == "exists":
        raise TemplateError("agy 凭据更新未生效 (容器报告已有副本未变), 须复核容器副本")
    return report["status"]


def probe_agy_copy(container_id: str) -> str:
    """只读探测容器内 agy 副本状态 (item3): 只回 missing/legal; 非法目标与
    探测失败拋带固定脱敏原因的 TemplateError, 不写不改容器."""
    if not isinstance(container_id, str) or not re.fullmatch(r"[0-9a-f]{64}", container_id):
        raise TemplateError("容器 ID 须为 64 位十六进制完整 ID, 不按名字探测")
    result = run(["podman", "exec", "--user", "root", container_id,
                  "uv", "run", "--no-project", "--offline", "python", AGY_TOKEN_TOOL, "token", "check"])
    if result.returncode != 0:
        reason = fixed_stderr_reason(result, AGY_TOKEN_REFUSALS)
        if reason:
            raise TemplateError(f"agy 副本探测被容器拒绝: {reason}")
        raise TemplateError("agy 副本探测失败, 原因未知, 结果未知")
    try:
        report = json.loads(result.stdout)
    except ValueError:
        raise TemplateError("agy 副本探测返回不可解析, 结果未知") from None
    if not isinstance(report, dict) or "status" not in report or report["status"] not in ("missing", "legal", "illegal"):
        raise TemplateError("agy 副本探测报告结构不符, 结果未知")
    if report["status"] == "illegal":
        reason = report.get("reason") if report.get("reason") in AGY_TOKEN_REFUSALS else None
        raise TemplateError(f"容器 agy 凭据路径非法: {reason or '原因未知'}")
    return report["status"]


def agy_running(container_id: str) -> bool:
    """容器内 agy 是否仍在运行 (R6/item1): 按完整容器 ID 探测, comm 名 +
    真实二进制路径双探测; 探测失败不当作已退出."""
    probe = run(["podman", "exec", container_id, "sh", "-c",
                 "pgrep -x agy >/dev/null 2>&1 || pgrep -f '[/]opt/swt-agent-bin/agy' >/dev/null 2>&1"])
    if probe.returncode == 0:
        return True
    if probe.returncode == 1:
        return False
    raise PreconditionError("无法确认容器内 agy 已退出, 拒绝更新凭据")


def inject_agy_for_birth(runtime: dict[str, Any], runtime_file: Path,
                         container: dict[str, Any], image_ref: str) -> None:
    """birth 阶段处理 agy 凭据副本 (R3/R5 + item3 + Q7/Q8): 只在 agy 支持镜像上
    执行; 已有注入决定 (injected/exists/updated) 保留不重写不重探; 原先 absent
    不静默补注入 (后续只能专门 update); 记录缺失时经容器只读探测从实际副本状态
    收敛, 不依赖宿主源仍在; 宿主源不可用记 absent 继续 birth. 既有旧镜像容器
    不注入也不写记录, resume 流程不变."""
    record = container["record"]
    try:
        supported = agent_templates.image_agy_supported(image_ref)
    except TemplateError as exc:
        raise SwtError(3, "PARTIAL", f"agy 支持标记探测不能执行, 结果未知 ({exc}), 请复核后重入") from None
    if not supported:
        print("[SWT] agy: 容器镜像无 agy 支持, 不注入凭据 (既有旧容器, 保持原流程)", file=sys.stderr)
        return
    agy_meta = record.get("agy") if isinstance(record.get("agy"), dict) else None
    if agy_meta and agy_meta.get("auth") in AGY_AUTH_STATUSES:
        auth = agy_meta["auth"]
        if auth == "absent":
            print("[SWT] agy: 此前未注入 (absent), 重入不补注入; 须先准备合规宿主源, 再用 agy-auth-update 补", file=sys.stderr)
        else:
            print(f"[SWT] agy: 保留已有凭据副本状态={auth} (重入不改凭据)", file=sys.stderr)
        return
    container_id = record.get("podman-id")
    if not isinstance(container_id, str) or not re.fullmatch(r"[0-9a-f]{64}", container_id):
        raise SwtError(3, "PARTIAL", "容器记录缺完整容器 ID, 不按名字注入凭据")
    try:
        copy_state = probe_agy_copy(container_id)
    except TemplateError as exc:
        raise SwtError(3, "PARTIAL", str(exc)) from None
    if copy_state == "legal":
        # 注入成功但记录落盘前失败的重入: 从容器实际合法副本收敛, 不覆盖不重读宿主源.
        record["agy"] = {"auth": "exists"}
        upsert_container_record(runtime, record, runtime_file)
        print("[SWT] agy: 容器已有合法凭据副本, 记录收敛为 exists (不覆盖)", file=sys.stderr)
        return
    status = template_call(inject_agy_token, container_id, partial=True)
    record["agy"] = {"auth": status}
    upsert_container_record(runtime, record, runtime_file)
    if status == "absent":
        print("[SWT] agy: 宿主无可用凭据文件, 容器内 agy 未登录 (须先准备合规宿主源, 再用 agy-auth-update 补注入)", file=sys.stderr)
    elif status == "injected":
        print("[SWT] agy: 登录凭据副本已注入 (容器内 600, 归容器维护, 不回写宿主)", file=sys.stderr)
    elif status == "exists":
        print("[SWT] agy: 容器已有登录凭据副本, 重入未覆盖", file=sys.stderr)


def agy_auth_update(args: argparse.Namespace, repo: Path) -> int:
    """agy-auth-update (R6/item1/item2/item5): 只更新指定且已支持 agy 的容器,
    目标须完整 ID/仓库/母体/记录/能力绑定吻合, DECIDE 收据确认后按 guard 返回的
    完整容器 ID 经 stdin 写入; 不批量, 不给旧容器补装, 不自动启动停止中的容器,
    要求容器内 agy 已退出. 宿主源/容器目标不合规前置拒绝 (exit 2), 保留容器原
    副本; 首次补入与覆盖结果分开表述 (injected/updated), 不虚报未生效; 超时/
    不可解析按结果未知措辞, 不自动重试覆盖."""
    records_root = args.records_root.expanduser().resolve()
    if not args.name:
        raise PreconditionError("agy-auth-update 须显式 --name 指定唯一容器, 不批量")
    located = locate_pair_runtime(records_root, repo, branch=args.branch, container=args.name)
    if located is None:
        raise PreconditionError("没有 runtime 记录, 请先 birth")
    runtime_file, runtime = located
    identity = runtime_file.stem
    template_meta = runtime.get("agent-template")
    if template_meta and template_meta.get("status") != "verified":
        raise PreconditionError("目标容器模板初始化未完成, 不更新 agy 凭据")
    record = next((item for item in runtime.get("containers", [])
                   if isinstance(item, dict) and item.get("name") == args.name), None)
    if record is None or record.get("retired"):
        raise PreconditionError("目标不在本对有效容器记录中, 不操作旧容器/不批量")
    agy_meta = record.get("agy")
    if not isinstance(agy_meta, dict) or not agy_meta.get("auth"):
        raise PreconditionError("容器记录无 agy 能力绑定, agy-auth-update 不给旧容器补装")
    try:
        detail = inspect_container(args.name)
    except SwtError as exc:
        raise PreconditionError("目标容器不存在或不可 inspect") from exc
    container_id = template_call(agent_templates.guard, detail, runtime, record)
    image_id = normalize_image_id(detail.get("Image"))
    try:
        supported = agent_templates.image_agy_supported(image_id) if image_id else False
    except TemplateError as exc:
        raise PreconditionError(f"无法确认容器镜像 agy 支持 (探测不能执行, 结果未知: {exc}), 拒绝更新") from None
    if not supported:
        raise PreconditionError("容器实际镜像缺 agy 支持标记, 拒绝更新")
    state_info = detail.get("State") if isinstance(detail.get("State"), dict) else {}
    if state_info.get("Status") != "running":
        raise PreconditionError("目标容器未运行, agy-auth-update 不自动启动; 请先 resume")
    if agy_running(container_id):
        raise PreconditionError("容器内 agy 仍在运行, 请先退出 agy 再更新凭据")
    source = Path.home() / AGY_TOKEN_REL
    try:
        source_info = os.lstat(source)
    except OSError:
        raise PreconditionError("宿主无 agy 凭据文件, 无从更新") from None
    if not stat.S_ISREG(source_info.st_mode):
        raise PreconditionError("宿主 agy 凭据须为普通文件, 拒绝软链/其他形态")
    # 指纹只用大小/修改时间等元数据, 不含 Token 内容或摘要 (R6 脱敏边界).
    fingerprint = {"repo": str(repo.resolve()), "identity": identity, "container": args.name,
                   "podman-id": record.get("podman-id"),
                   "source": {"size": source_info.st_size, "mtime-ns": source_info.st_mtime_ns}}
    stale = bool(receipt_files(records_root, identity, AGY_TOKEN_UPDATE_KIND)
                 and matching_receipt(records_root, identity, AGY_TOKEN_UPDATE_KIND, fingerprint) is None)
    if stale:
        # 旧收据绑定的是已变化的源/目标状态, 过期后重新出 DECIDE.
        expire_receipts(records_root, identity, AGY_TOKEN_UPDATE_KIND, fingerprint)
    pending = decision_pending(
        records_root, identity, AGY_TOKEN_UPDATE_KIND, fingerprint,
        bool(args.confirm) and matching_receipt(records_root, identity, AGY_TOKEN_UPDATE_KIND, fingerprint) is not None,
        f"将写入容器 {args.name} 的 agy 登录凭据副本 (已有副本则覆盖; 宿主源单文件, 容器内 600; 前提: agy 已退出)",
        "目标/凭据源状态已变化, 请重新确认",
        ["--confirm"], stale,
    )
    if pending:
        kind, question, options = pending
        receipt = matching_receipt(records_root, identity, kind, fingerprint)
        if receipt is None:
            receipt = create_receipt(records_root, identity, kind, fingerprint, options)
        print(decision_line(receipt, kind, question, options))
        print("[SWT] agy-auth-update: 等待确认, 带 --confirm 重跑", file=sys.stderr)
        return 1
    try:
        status = inject_agy_token(container_id, overwrite=True)
    except AgySourceUnavailable as exc:
        raise PreconditionError(f"宿主 agy 凭据不合规, 拒绝更新, 保留容器原副本: {exc}") from None
    except TemplateError as exc:
        # 统一拒绝语义 (exit 2): 容器侧拒绝保留原副本; 超时/不可解析按结果未知措辞.
        raise PreconditionError(str(exc)) from None
    agy_meta["auth"] = status
    upsert_container_record(runtime, record, runtime_file)
    if status == "injected":
        print(f"[SWT] agy: 容器 {args.name} 原无副本, 已首次注入 (容器内 600)")
    else:
        print(f"[SWT] agy: 容器 {args.name} 已有副本, 已覆盖更新 (容器内 600)")
    return 0


# ---- 访问入口行内容构造器 (打印与 list 两用, standards-1) ----
# 只含行内容 (命令/URL/说明文本), 不含 [SWT] 前缀/标签/对齐空格/组标注 —
# 那些由各调用方自带, 保证 birth/resume/status 既有输出逐字节不变.

def ssh_entry_payload(ssh_port: int, lan: str | None = None) -> str:
    """ssh 入口命令 (本机/局域网同构: lan 缺省即本机)."""
    host = lan if lan is not None else "127.0.0.1"
    return f"ssh -p {ssh_port} bolo@{host}  (用户 bolo, 密码 sandbox)"


def novnc_url(vnc_port: int, lan: str | None = None) -> str:
    """noVNC 直连 URL, lan 缺省即宿主本机, 不依赖 SSH."""
    host = lan if lan is not None else "127.0.0.1"
    return f"http://{host}:{vnc_port}/vnc.html?resize=scale"


def web_local_url(web_port: int) -> str:
    return f"http://127.0.0.1:{web_port}"


def web_lan_url(lan: str, web_port: int) -> str:
    return f"http://{lan}:{web_port}"


def herdr_remote_payload(ssh_port: int, lan: str | None = None) -> str:
    """herdr remote 命令 (本机/局域网同构: lan 缺省即本机)."""
    host = lan if lan is not None else "127.0.0.1"
    return f"herdr --remote ssh://bolo@{host}:{ssh_port}"


def ssh_key_path_line(key_path: Any) -> str:
    return f"ssh 私钥: {key_path}"


DISPLAY_STACK_ABSENT_TEXT = "显示栈: 该容器镜像未内置 swt-vnc, 无 noVNC 入口"
DISPLAY_STACK_DEGRADED_TEXT = (
    "显示栈: 降级 (检查未过, 可用 swt display-check 诊断); 终端工作不受影响,"
    " noVNC URL 待显示栈恢复后随下次交付附发"
)
DISPLAY_STACK_OK_NO_VNC_TEXT = "显示栈 ok 但容器无 6080 映射, noVNC URL 未附发 (异常形态, 可跑 swt display-check 诊断)"
NOVNC_LAN_UNPUBLISHED_TEXT = (
    "noVNC (局域网) 未附发: 6080 未发布到宿主 0.0.0.0;"
    " 旧容器需经确认后重建, stop/start 不改变端口映射"
)
HOST_DISPLAY_OK_TEXT = (
    "本机直通: wayland 已接通 — 容器内 headed 窗口 (登录墙等) 将直接弹在宿主机桌面,"
    " 本机场景可不开 noVNC; 远程可用 noVNC 局域网 URL"
)
HOST_DISPLAY_DEGRADED_TEXT = "本机直通: 降级 (wayland 实测未过, 已回退 noVNC; 可用 swt display-check 诊断)"
HOST_DISPLAY_ABSENT_TEXT = "本机直通: absent (无宿主机桌面会话/纯服务器宿主常态, 显示走 noVNC)"


def web_delivery_lines(web_port: int | None, lan: str | None, label: str | None = None) -> list[str]:
    """web 双 URL 交付行 (D003/D007/UD-04): birth/resume/status 同源组装.
    仅当容器有 web-port 才产行; 本机 URL 照打, 局域网只用已确认值 (D010/UD-03),
    无已确认值不拼猜测地址, 显式打未附发原因 (F3, 不静默丢失)."""
    if web_port is None:
        return []
    tag = f" ({label})" if label else ""
    lines = [f"[SWT] web 入口{tag} (本机):   {web_local_url(web_port)}"]
    if lan:
        lines.append(f"[SWT] web 入口{tag} (局域网): {web_lan_url(lan, web_port)}")
    else:
        lines.append(f"[SWT] web 入口{tag} (局域网) 未附发: host 局域网地址无已确认值,"
                     " 确认 (--lan-ip) 后随下次交付附发")
    return lines


# D004: web 端口 env 注入失败保持软失败, 交付包显式打此行 (不静默丢失, 走信箱兜底)
WEB_ENV_MISSING_TEXT = "web 端口未注入, 页面需走信箱协商"


HEADED_WAYPIPE_PREMISE = (
    "窗口直飞前提: 设备须 Linux Wayland 桌面 + waypipe 客户端"
    " (waypipe --version 检查, 缺则安装, Atomic 系走 distrobox);"
    " 设备→容器免密先跑: swt enroll-device-key <容器名>;"
    " 软件渲染参数必带 (M09 实测: GPU 路径经 waypipe 只出隐形窗口),"
    " 页面 URL 只用容器内 127.0.0.1 地址"
)

HEADED_NO_SCRIPT_REASON = (
    "窗口直飞未附发: 容器无实例启动脚本 (chromium 路径解析失败或旧容器),"
    " 终端与 noVNC 不受影响"
)


def headed_waypipe_template(ssh_port: int) -> str:
    """窗口直飞底层命令模板 (M08 D001(a), 打印与 list 两用): 局域网段为
    {lan} 占位由调用方代换 (D007 逐网卡代换), $(id -u) 留给设备 shell 展开
    (UD-09), 其余逐字保留."""
    return (
        f"waypipe ssh -p {ssh_port} -R /tmp/swt/pulse-b.sock:/run/user/$(id -u)/pulse/native"
        f" bolo@{{lan}} {HEADED_BROWSER_CONTAINER_PATH}"
        " --disable-gpu --disable-gpu-compositing"
        " --no-first-run --no-default-browser-check --start-maximized <页面URL>"
    )


def headed_delivery_lines(ssh_port: int | None, lan: str | None, headed_script: str | None) -> list[str]:
    """窗口直飞交付行 (M08 ISSUE-07, D001(a) 底层零件命令模板, UD-09 -R 远端路径
    用 $(id -u) 由设备 shell 展开): 有实例脚本 → 前提行 + waypipe 模板行;
    lan 无已确认值 → 模板行改未附发 reason (F3, 附组装模板, 不静默丢失);
    无实例脚本 (chromium 解析失败/旧容器) → 一行 reason; 无 ssh 面 → 无行."""
    if ssh_port is None:
        return []
    if headed_script:
        template = headed_waypipe_template(ssh_port)
        if lan:
            return [
                f"[SWT] 窗口直飞 (设备侧执行): {template.format(lan=lan)}",
                f"[SWT] {HEADED_WAYPIPE_PREMISE}",
            ]
        return [
            f"[SWT] 窗口直飞命令未附发: host 局域网地址不可知,"
            f" 请人工确认 host-LAN-IP 后组装: {template.format(lan='<host-LAN-IP>')}",
        ]
    return [f"[SWT] {HEADED_NO_SCRIPT_REASON}"]


def print_status_headed_lines(containers: list[dict[str, Any]], lan: str | None) -> None:
    """status 的窗口直飞交付 (ISSUE-07): running 且有 ssh-port 的容器逐个产行
    (有实例脚本 → 模板+前提, 无 → reason, 不静默丢失); 停止容器不附 (UD-11 同语义:
    不交付不可达链接)."""
    for entry in containers:
        if entry.get("state") != "running":
            continue
        for line in headed_delivery_lines(
                entry.get("ssh-port"), lan, entry.get("headed-script")):
            print(line)


def print_status_web_lines(containers: list[dict[str, Any]], lan: str | None) -> None:
    """status 的 web 交付 (UD-04/D003): 每个带 web-port 的容器在 STATE 之外附
    双 URL 行 (与 birth/resume 同源组装, 带容器名标识); 无 web-port 的旧容器不附.
    只对 running 容器附行 (UD-11): 停止容器点击即失败, 不交付不可达链接."""
    for entry in containers:
        if entry.get("state") != "running":
            continue
        name = entry.get("name")
        for line in web_delivery_lines(entry.get("web-port"), lan,
                                       label=str(name) if name else None):
            print(line)


def print_delivery_lines(
    heading: str,
    ssh_port: int | None,
    vnc_port: int | None,
    display_status: str | None,
    key_path: Path | None,
    lan: str | None,
    host_display: str | None = None,
    web_port: int | None = None,
    headed_script: str | None = None,
    web_env_injected: bool = True,
    vnc_lan_port: int | None = None,
) -> None:
    """固定交付项 (每次 birth/resume 交付齐发, 禁止遗漏, D039/决策 8):
    ssh 双入口 (本机/局域网, 都带端口) + noVNC 本机/局域网双 URL
    + herdr remote 双命令 + web 双 URL (仅 web-port 容器, D003/D007)
    + 窗口直飞行 (仅实例脚本在场的容器, ISSUE-07).
    无法附发的项显式打一行原因, 不静默丢失 (F3)."""
    print(f"[SWT] {heading}")

    def section(title: str) -> None:
        print(f"\n[SWT] --- {title} ---")

    section("SSH 登录")
    if ssh_port is not None:
        print(f"[SWT] ssh 入口 (本机):   {ssh_entry_payload(ssh_port)}")
        if lan:
            print(f"[SWT] ssh 入口 (局域网): {ssh_entry_payload(ssh_port, lan)}")
    else:
        print("[SWT] ssh 入口未附发: 无 22 端口映射")
    if lan is None:
        print("[SWT] 局域网 ssh/herdr 入口未附发: host 局域网地址不可知,"
              " 请人工确认 host-LAN-IP 后组装对应命令")

    section("Herdr 工作区")
    if ssh_port is not None:
        print(f"[SWT] herdr remote (host):    {herdr_remote_payload(ssh_port)}")
        if lan:
            print(f"[SWT] herdr remote (局域网): {herdr_remote_payload(ssh_port, lan)}")
        print("[SWT] 已在宿主 Herdr 中时直接选择容器 machine, 不嵌套启动 Herdr")
    else:
        print("[SWT] herdr remote 未附发: 无 SSH 端口")

    section("Web 展示页")
    for line in web_delivery_lines(web_port, lan):
        print(line)
    if web_port is None:
        print("[SWT] web 入口未附发: 无 web 端口映射 (旧容器或镜像未配置)")
    if not web_env_injected:
        print(f"[SWT] {WEB_ENV_MISSING_TEXT}")

    section("桌面 / noVNC / 窗口直飞")
    if display_status == "ok" and vnc_port:
        print(f"[SWT] noVNC (本机):   {novnc_url(vnc_port)}")
        if vnc_lan_port is None:
            print(f"[SWT] {NOVNC_LAN_UNPUBLISHED_TEXT}")
        elif lan:
            print(f"[SWT] noVNC (局域网): {novnc_url(vnc_lan_port, lan)}")
        else:
            print("[SWT] noVNC (局域网) 未附发: host 局域网地址无已确认值,"
                  " 确认 (--lan-ip) 后随下次交付附发")
    elif display_status == "absent":
        print(f"[SWT] {DISPLAY_STACK_ABSENT_TEXT}")
    elif display_status in ("degraded", "fail"):
        print(f"[SWT] {DISPLAY_STACK_DEGRADED_TEXT}")
    elif display_status == "ok":
        print(f"[SWT] {DISPLAY_STACK_OK_NO_VNC_TEXT}")
    else:
        print("[SWT] noVNC 入口未附发: 显示状态未知")
    if host_display == "ok":
        print(f"[SWT] {HOST_DISPLAY_OK_TEXT}")
    elif host_display == "degraded":
        print(f"[SWT] {HOST_DISPLAY_DEGRADED_TEXT}")
    elif host_display == "absent":
        print(f"[SWT] {HOST_DISPLAY_ABSENT_TEXT}")
    else:
        print("[SWT] 本机直通: 未检查")
    for line in headed_delivery_lines(ssh_port, lan, headed_script):
        print(line)

    section("登录凭据")
    print("[SWT] 登录密码: sandbox (仅 SSH 登录; noVNC 局域网直连无认证, 同网段可查看/控制桌面)")
    if key_path:
        print(f"[SWT] {ssh_key_path_line(key_path)}")
    else:
        print("[SWT] ssh 私钥未附发: 记录中无可用路径")
    print()


def image_repo(ref: str) -> str:
    """ref 的仓库部分 (去 tag/digest); 不把 host:port 里的冒号当 tag."""
    if "@" in ref:
        return ref.split("@", 1)[0]
    head, sep, tail = ref.rpartition(":")
    return head if sep and "/" not in tail else ref


def image_identity(ref: str) -> dict[str, str]:
    """一次 inspect 同时取 .Digest 与 .Id: 两次读取之间 tag 被重指会对到不同镜像."""
    result = run(["podman", "inspect", ref, "--format", "{{.Digest}}@@{{.Id}}"])
    if result.returncode != 0:
        raise PreconditionError(f"镜像不存在或不可 inspect: {ref}: {result.stderr.strip()}")
    digest_value, _, raw_id = result.stdout.strip().partition("@@")
    digest_value, image_id = digest_value.strip(), normalize_image_id(raw_id.strip())
    if not image_id:
        raise PreconditionError(f"镜像没有可用本地 ID: {ref}")
    return {"digest": digest_value if digest_value and digest_value != "<no value>" else image_id,
            "pin": image_id}


def image_digest(ref: str) -> str:
    return image_identity(ref)["digest"]


def verified_container_image(
    runtime: dict[str, Any] | None, record: dict[str, Any] | None, name: str
) -> tuple[str, str] | None:
    """已核对属于本创建记录的容器实际 (Image ID, ImageDigest).

    guard 核对容器 ID/标签/创建令牌/快照摘要后才取 Image, 同名但不同源的容器不用;
    读不到或不合法返回 None. ImageDigest 可能为空, 由调用方再交叉核对.
    """
    if isinstance(record, dict) and record.get("name") == name and isinstance(runtime, dict):
        result = run(["podman", "inspect", name])
        if result.returncode == 0:
            try:
                detail = json.loads(result.stdout)[0]
                agent_templates.guard(detail, runtime, record)
                image_id = normalize_image_id(detail.get("Image"))
                if image_id:
                    recorded = detail.get("ImageDigest")
                    return image_id, recorded if isinstance(recorded, str) else ""
            except (TemplateError, ValueError, IndexError, TypeError, AttributeError):
                return None
    return None


def image_matches_record(recorded: Any, identity: dict[str, str]) -> bool:
    """记录里的 image-digest 可能是 manifest digest, 也可能是旧版 .Digest 缺失时回退的裸 .Id.

    两边归一化后, 与当前镜像的 manifest digest 或本地 ID 任一相同就算同一镜像;
    不修改记录里的原始值.
    """
    value = normalize_image_id(recorded if isinstance(recorded, str) else "")
    return bool(value) and value in {identity["digest"], identity["pin"]}


def image_matches_digest(image_id: str, digest: str, image: dict[str, Any]) -> bool:
    """核对本地镜像 ID 就是记录的 digest: 按 ID 单次读, 或 repo@digest 解析到同一 ID.

    ImageDigest 缺失时不许只凭同一个容器名持久化 pin.
    """
    try:
        if image_identity(image_id)["digest"] == digest:
            return True
    except PreconditionError:
        return False
    ref = image.get("ref") if isinstance(image.get("ref"), str) else ""
    if ref:
        result = run(["podman", "image", "inspect", f"{image_repo(ref)}@{digest}", "--format", "{{.Id}}"])
        if result.returncode == 0 and normalize_image_id(result.stdout.strip()) == image_id:
            return True
    return False


def resolve_image_pin(
    image: dict[str, Any], *, binding: tuple[str, str] | None = None
) -> str:
    """返回不可变本地镜像 ID.

    顺序: 记录里的 pin → 已核对绑定的容器实际 Image (用 ImageDigest 核对记录, 缺失则
    交叉核对) → repo@digest → 记录 digest 本身是本地 ID → 原 tag 单次读 (仅当 digest
    完全吻合). 都不完全匹配就停, 不回退到可能已被重指的 tag.
    """
    pin = image.get("pin")
    if isinstance(pin, str) and re.fullmatch(IMAGE_ID_RE, pin):
        return pin
    recorded = image.get("digest")
    # 旧版 image_digest 在 .Digest 缺失时回退保存裸 .Id; 只在本处归一化比较, 不改记录原值.
    digest = normalize_image_id(recorded if isinstance(recorded, str) else "")
    if not digest:
        raise PreconditionError("创建记录没有固定镜像 ID/digest, 不能用可变 tag 创建或启动; 请人工核对镜像后重新 birth")
    if binding is not None:
        image_id, container_digest = binding
        if container_digest == digest:
            return image_id
        if container_digest:
            # 记录值是裸历史 ID 时, 容器 Image ID 等于它就是同一镜像 (manifest digest 与 ID 不同命名空间).
            if image_id == digest:
                return image_id
            raise PreconditionError(
                f"记录镜像 digest {digest} 与容器实际 ImageDigest {container_digest} 不符, 不接管该容器")
        # ImageDigest 缺失: 只凭同名容器名不落 pin, 必须另证该 Image 就是记录 digest.
        if image_matches_digest(image_id, digest, image):
            return image_id
    ref = image.get("ref") if isinstance(image.get("ref"), str) else ""
    candidates = [f"{image_repo(ref)}@{digest}"] if ref else []
    candidates.append(digest)
    for candidate in candidates:
        result = run(["podman", "image", "inspect", candidate, "--format", "{{.Id}}"])
        resolved = normalize_image_id(result.stdout.strip())
        if result.returncode == 0 and resolved:
            return resolved
    if ref:
        # 最后才碰 tag, 且只在单次读取的 digest 与记录完全吻合时采用.
        try:
            identity = image_identity(ref)
        except PreconditionError:
            identity = None
        if identity is not None and identity["digest"] == digest:
            return identity["pin"]
    raise PreconditionError(
        f"记录的镜像 digest {digest} 在本地不可解析, 不用可变 tag 代替; "
        "重新准备镜像后重跑 birth, 或按 terminate 保护流程处理该记录")


def image_reference(image: dict[str, Any]) -> str:
    """预检/创建用的镜像引用: 只接受固定本地 ID, 没有就停 (birth 先补 pin)."""
    pin = image.get("pin")
    if isinstance(pin, str) and re.fullmatch(IMAGE_ID_RE, pin):
        return pin
    raise PreconditionError("创建前缺固定镜像 ID, 拒绝用可变 tag 预检或建容器")


def prepare_image(args: argparse.Namespace, repo: Path, records_root: Path) -> dict[str, Any]:
    if args.image:
        return {"ref": args.image, **image_identity(args.image),
                "verdict": "EXPLICIT", "newer-available": False}
    requirements = Path(args.requirements).expanduser() if args.requirements else (
        records_root / resolve_project_slug(repo) / "requirements.md"
    )
    if not requirements.is_file():
        raise PreconditionError(f"requirements 不存在: {requirements}, 请先提供 --requirements 或 --image")
    image_prep = Path(__file__).with_name("image-prep.py")
    result = run(["uv", "run", "python", str(image_prep), "match", "--repo", str(repo),
        "--requirements", str(requirements), "--records-root", str(records_root),
    ])
    if result.returncode != 0:
        raise PreconditionError(f"image-prep match 失败: {result.stderr.strip()}")
    fields: dict[str, str] = {}
    for line in result.stdout.splitlines():
        key, sep, value = line.partition("=")
        if sep:
            fields[key] = value
    verdict = fields.get("verdict")
    if verdict == "REUSE" and fields.get("image") and fields.get("digest"):
        identity = image_identity(fields["image"])
        if identity["digest"] != fields["digest"]:
            raise PreconditionError("匹配结果与当前镜像 digest 不一致 (tag 可能刚被重指), 重跑 image-prep match 后再 birth")
        return {"ref": fields["image"], **identity, "verdict": verdict, "newer-available": False}
    if verdict == "BUILD-NEW":
        return {"ref": None, "digest": None, "verdict": verdict, "newer-available": False, "reason": fields.get("reason", "requirements 不匹配")}
    raise PreconditionError(f"image-prep match 输出无法识别: {result.stdout.strip()!r}")


def mark_newer_available(image: dict[str, Any], runtime: dict[str, Any] | None) -> dict[str, Any]:
    result = dict(image)
    result["newer-available"] = False
    digest = result.get("digest")
    if not digest or not runtime:
        return result
    for record in runtime.get("containers", []):
        if not isinstance(record, dict) or record.get("state") != "running":
            continue
        running_digest = record.get("image-digest")
        # 旧记录可能是裸历史 ID: 两边归一化后再比, 不把同一镜像误报成更新候选.
        if (isinstance(running_digest, str) and running_digest
                and normalize_image_id(running_digest) != normalize_image_id(digest)):
            result["newer-available"] = True
            break
    return result


def decision_fingerprint_base(
    repo: Path,
    branch: str | None,
    mother: Path | None,
) -> dict[str, Any]:
    return {
        "repo": str(repo.resolve()),
        "mother": {
            "branch": branch,
            "dir": str(mother) if mother else None,
            "ref-tip": ref_tip(repo, branch or "") if branch else None,
        },
        "config": config_fingerprint(repo, mother),
    }


def decision_fingerprint(repo: Path, branch: str, mother: Path | None, image: dict[str, Any]) -> dict[str, Any]:
    fingerprint = decision_fingerprint_base(repo, branch, mother)
    fingerprint["image-digest"] = image.get("digest")
    return fingerprint


def receipt_files(records_root: Path, identity: str, kind: str) -> list[Path]:
    directory = records_root / "runtime" / identity / "decisions"
    if not directory.is_dir():
        return []
    found: list[Path] = []
    for path in sorted(directory.glob("d-*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if payload.get("kind") == kind:
            found.append(path)
    return found


def matching_receipt(records_root: Path, identity: str, kind: str, fingerprint: dict[str, Any]) -> Path | None:
    for path in receipt_files(records_root, identity, kind):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if canonical_json(payload.get("fingerprint")) == canonical_json(fingerprint):
            return path
    return None


def expire_receipts(
    records_root: Path,
    identity: str,
    kind: str,
    fingerprint: dict[str, Any],
) -> bool:
    expired = False
    for path in receipt_files(records_root, identity, kind):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if canonical_json(payload.get("fingerprint")) != canonical_json(fingerprint):
            path.unlink(missing_ok=True)
            expired = True
    return expired


def decision_pending(
    records_root: Path,
    identity: str,
    kind: str,
    fingerprint: dict[str, Any],
    answered: bool,
    question: str,
    drift_question: str,
    options: list[str],
    stale: bool,
) -> tuple[str, str, list[str]] | None:
    if not answered:
        return kind, question, options
    if stale or (
        receipt_files(records_root, identity, kind)
        and matching_receipt(records_root, identity, kind, fingerprint) is None
    ):
        return kind, drift_question, options
    receipt = matching_receipt(records_root, identity, kind, fingerprint)
    if receipt is not None:
        consume_receipt(records_root, identity, kind, fingerprint)
    return None


def decision_line(path: Path, kind: str, question: str, options: list[str]) -> str:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return f"DECIDE {payload['id']} {kind} {question} 选项: {' '.join(options)}"


def handle_dirty_decision(
    records_root: Path,
    identity: str,
    kind: str,
    fingerprint: dict[str, Any],
    dirty: bool,
    force: bool,
    question: str,
    options: list[str],
) -> tuple[bool, str | None]:
    expire_receipts(records_root, identity, kind, fingerprint)
    receipt = matching_receipt(records_root, identity, kind, fingerprint)
    if dirty and (not force or receipt is None):
        if receipt is None:
            receipt = create_receipt(records_root, identity, kind, fingerprint, options)
        print(decision_line(receipt, kind, question, options))
        return True, None
    if not dirty:
        return False, None
    payload = json.loads(receipt.read_text(encoding="utf-8")) if receipt else {}
    decision_id = payload.get("id")
    if not isinstance(decision_id, str) or not consume_receipt(records_root, identity, kind, fingerprint):
        raise SwtError(3, "PARTIAL", f"{kind} 决策收据消费失败, 请重新执行并确认")
    return False, decision_id




def print_birth_state(
    repo: Path,
    records_root: Path,
    runtime_file: Path | None,
    runtime: dict[str, Any] | None,
    mother: dict[str, Any],
    image: dict[str, Any] | None,
    network: dict[str, Any] | None,
    progress: str,
) -> None:
    containers = runtime.get("containers", []) if runtime else []
    daemon = runtime.get("daemon") if runtime else None
    print_state(
        build_state(
            repo,
            records_root,
            runtime_file,
            runtime,
            mother=mother,
            containers=containers,
            daemon=daemon,
            image=image,
            network=network,
        ),
        progress,
    )


def container_ssh_base(key: Path, port: int) -> list[str]:
    return [
        "ssh", "-i", str(key), "-o", "BatchMode=yes", "-o", "ConnectTimeout=2",
        "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
        "-p", str(port), "bolo@127.0.0.1",
    ]


def wait_for_ssh(key: Path, port: int) -> None:
    base = [*container_ssh_base(key, port), "true"]
    last = ""
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        result = run(base, timeout=3)
        if result.returncode == 0:
            return
        last = result.stderr.strip()
        time.sleep(0.2)
    raise SwtError(3, "PARTIAL", f"SSH BatchMode 连通失败: {last}")


def ssh_command(key: Path, port: int, command: str, timeout: float = 10) -> subprocess.CompletedProcess[str]:
    return run([*container_ssh_base(key, port), command], timeout=timeout)


def update_legacy_container_remote(repo: Path, records_root: Path, branch: str, mother: Path) -> None:
    """迁移收尾: 本分支全部未退役容器的 remote 改指母体目录路径 (daemon 服务目录变了).
    容器不可达/缺凭证时只告警不阻断, 由该对的 resume 自愈收敛."""
    remote = fixed_git_remote(mother)
    for path in repo_runtime_files(records_root, repo):
        data = load_runtime_tolerant(path)
        if not data:
            continue
        changed = False
        for record in data.get("containers", []):
            if not isinstance(record, dict) or record.get("branch") != branch or record.get("retired"):
                continue
            record["remote"] = remote
            changed = True
            key_value = record.get("ssh_private_key") or record.get("ssh-private-key")
            port = record.get("ssh-port")
            clone_dir = record.get("clone_dir") or record.get("clone-dir")
            if (
                isinstance(key_value, str)
                and isinstance(port, int)
                and isinstance(clone_dir, str)
                and Path(key_value).is_file()
            ):
                result = ssh_command(
                    Path(key_value), port,
                    f"git -C {shlex.quote(clone_dir)} remote set-url origin {shlex.quote(remote)}",
                    timeout=10,
                )
                if result.returncode != 0:
                    print(
                        f"[SWT] 迁移警告: 容器 {record.get('name')} remote 更新失败 ({result.stderr.strip()});"
                        " 由该对的 resume 自愈收敛",
                        file=sys.stderr,
                    )
        if changed:
            atomic_write_json(path, data)


def migrate_legacy_pairs(repo: Path, records_root: Path, *, skip_daemon_for: Path | None = None) -> None:
    """一次性迁移 (并行母体改造, 幂等): 主仓 config 的旧形态 hideRefs 收敛到 per-mother
    形态, 并把服务主仓路径的旧形态 daemon 重摆为 per-mother 形态
    (停旧 → 移配置 → 落 export-ok → 起新 → 重建桥 → 容器 remote set-url).
    写面 receive.hideRefs 值移入各对应母体的 config.worktree; 读面 uploadpack.hideRefs
    直接丢弃 (新形态不隐藏 refs). 主仓级无旧键时无事发生. skip_daemon_for: 该母体的
    daemon 由调用方 (resume 标准恢复流程) 统一重拉, 迁移只做配置搬家与 export-ok,
    不动其 runtime. 步序保证授权域不空窗: 先停旧 daemon (配置搬走后继续跑会全分支
    裸露), 再动配置."""
    branches = legacy_pair_branches(repo)
    if not branches:
        return
    enable_worktree_config(repo)
    # 1. 停掉服务主仓路径的旧形态 daemon (其他对的 per-mother daemon 不在匹配面, 不误伤)
    stop_daemon_pids(set(daemon_pids_for_serve_path(repo.resolve())))
    # 2. receive.hideRefs 移入各对应母体 config.worktree; 主仓级旧键随后全部清掉
    legacy = {key: git_values(repo, key) for key in LEGACY_MAIN_HIDE_KEYS}
    warned: set[str] = set()
    for branch in branches:
        mother, _dirty = find_mother(repo, branch)
        if mother is None or not mother.is_dir():
            if branch not in warned:
                warned.add(branch)
                print(
                    f"[SWT] 迁移警告: 分支 {branch} 无母体工作树, 其主仓级放行值随迁移丢弃",
                    file=sys.stderr,
                )
            continue
        # 半迁移态可能只剩 uploadpack 旧值; 缺 receive 时按当前规则补写, 不留写面空窗
        values = legacy["receive.hideRefs"] or expected_pair_config(branch)["receive.hideRefs"]
        if "refs/replace" not in values:
            values = [*values, "refs/replace"]
        # 先清本对 config.worktree 该键的中断残留再写: 上次迁移若死在
        # "已写 worktree, 主仓未清" 之间, 重跑会原值再写一遍导致翻倍;
        # 以主仓现值 (或当前规则) 为唯一事实源, 清后重写即真幂等
        config_unset_all(repo, mother, "receive.hideRefs")
        for value in values:
            result = config_add_value(repo, mother, "receive.hideRefs", value)
            if result.returncode != 0:
                raise SwtError(3, "PARTIAL", f"迁移写入 {mother.name} config.worktree receive.hideRefs 失败: {result.stderr.strip()}")
        # 旧迁移曾把 uploadpack.hideRefs 也写进 worktree; 读面不再隐藏, 一并清掉
        if worktree_config_values(mother, "uploadpack.hideRefs"):
            result = run(["git", "-C", str(mother), "config", "--worktree", "--unset-all", "uploadpack.hideRefs"])
            if result.returncode != 0:
                raise SwtError(3, "PARTIAL", f"迁移清理 {mother.name} config.worktree uploadpack.hideRefs 失败: {result.stderr.strip()}")
    for key in LEGACY_MAIN_HIDE_KEYS:
        if not legacy[key]:
            continue
        result = run(["git", "-C", str(repo), "config", "--unset-all", key])
        if result.returncode != 0:
            raise SwtError(3, "PARTIAL", f"清理主仓 config {key} 失败: {result.stderr.strip()}")
    # 3. 各迁走的母体: export-ok + per-mother daemon + 桥 + 容器 remote (无 daemon 残留形态)
    for branch in branches:
        mother, _dirty = find_mother(repo, branch)
        if mother is None or not mother.is_dir():
            continue
        place_daemon_export_ok(mother)
        if skip_daemon_for is not None and mother.resolve() == skip_daemon_for.resolve():
            update_legacy_container_remote(repo, records_root, branch, mother)
            continue
        daemon = start_daemon(mother)
        identity = resolve_pair_identity(repo, records_root, mother)
        runtime_file = records_root / "runtime" / f"{identity}.json"
        runtime = load_runtime_tolerant(runtime_file)
        bridge = start_git_bridge(records_root, identity, daemon.port)
        if runtime is not None:
            runtime["daemon"] = {
                "pid": daemon.process.pid, "addr": daemon.address, "port": daemon.port,
                "base-path": str(daemon.base_path), "orphan": False, "bridge": bridge,
            }
            runtime["config"] = {"swt-form": pair_config_matches(repo, mother, branch)}
            atomic_write_json(runtime_file, runtime)
        update_legacy_container_remote(repo, records_root, branch, mother)


def apply_network(
    plan: NetworkPlan, *, dns_servers: list[str] | None = None, runner=None,
    expected_snapshot: str | None = None, netns_identity: dict | None = None,
    allow_reasons: dict | None = None, frozen_auto_allow: list[str] | None = None,
) -> dict[str, Any]:
    script = Path(__file__).with_name("net-firewall.py")
    command = [
        "uv", "run", "python", str(script), "apply", "--mode", plan.mode,
        "--container-ip", plan.container_ip, "--gateway", plan.gateway, "--merge",
    ]
    if plan.netns:
        command.extend(["--netns", plan.netns])
    if expected_snapshot:
        command.extend(["--expect-snapshot", expected_snapshot])
    if netns_identity:
        command.extend(["--expect-netns", f"{netns_identity['device']}:{netns_identity['inode']}"])
    auto_allow: list[str] = []
    auto_dns: list[str] = []
    if plan.mode == "whitelist":
        entries = list(plan.allow)
        normalized = {str(ipaddress.ip_network(entry, strict=False)) for entry in entries}
        for entry in (plan.gateway, plan.route_gateway, plan.container_ip):
            if entry and f"{entry}/32" not in normalized:
                entries.append(f"{entry}/32")
                normalized.add(f"{entry}/32")
                auto_allow.append(entry)
        if frozen_auto_allow is not None:
            auto_allow = list(frozen_auto_allow)
            entries = list(plan.allow) + [f"{a}/32" for a in auto_allow]
        for entry in entries:
            command.extend(["--allow", entry])
        # DNS 放行与容器真实解析器对齐 (2026-09-14 swt-firewall-outbound-bypass):
        # 网关单地址在 pasta 拓扑不成立, 必须放行 resolv.conf 里的解析器 (仅 53 端口)
        if not plan.container and dns_servers is None:
            print(
                "[SWT] 告警: 网络计划缺容器名, 无法读取 resolv.conf, "
                "whitelist DNS 放行退回网关单地址",
                file=sys.stderr,
            )
        if dns_servers is None:
            dns_servers = container_dns_servers(plan.container) if plan.container else []
        if plan.container and not dns_servers:
            print(
                f"[SWT] 告警: 读不到容器 {plan.container} 的 /etc/resolv.conf, "
                "whitelist DNS 放行退回网关单地址 (容器内解析可能不可用)",
                file=sys.stderr,
            )
        for entry in dns_servers:
            if entry != plan.gateway and entry not in auto_dns:
                auto_dns.append(entry)
                command.extend(["--dns", entry])
    else:
        for entry in plan.deny:
            command.extend(["--deny", entry])
    result = (runner or run)(command, timeout=30)
    if result.returncode != 0:
        raise SwtError(3, "PARTIAL", f"nft apply 失败, 容器已登记但网络未就绪: {result.stderr.strip()}")
    metadata = {"allow-reasons": dict(allow_reasons)} if allow_reasons is not None else {}
    return {
        **metadata,
        "mode": plan.mode,
        "table-present": True,
        "auto-allow": auto_allow,
        "auto-dns": auto_dns,
        "allow": list(plan.allow),
        "deny": list(plan.deny),
        "gateway": plan.gateway,
        "route-gateway": plan.route_gateway,
    }


def network_plan_from_record(
    network: dict[str, Any],
    record: dict[str, Any],
    netns: str,
) -> NetworkPlan | None:
    mode = network.get("mode")
    gateway = network.get("gateway")
    container_ip = record.get("network-ip")
    if mode not in {"whitelist", "blacklist"} or not isinstance(gateway, str) or not isinstance(container_ip, str):
        return None
    allow = network.get("allow")
    deny = network.get("deny")
    route_gateway = network.get("route-gateway")
    name = record.get("name")
    return NetworkPlan(
        mode,
        tuple(allow) if isinstance(allow, list) else (),
        tuple(deny) if isinstance(deny, list) else (),
        gateway,
        container_ip,
        netns,
        route_gateway if isinstance(route_gateway, str) else None,
        name if isinstance(name, str) else None,
    )


def apply_sibling_networks(
    network: dict[str, Any],
    records: list[dict[str, Any]],
    netnses: set[str],
) -> None:
    for netns in sorted(netnses):
        for record in records:
            plan = network_plan_from_record(network, record, netns)
            if plan is None:
                continue
            try:
                apply_network(plan)
            except SwtError as exc:
                if "NETNS-UNREACHABLE" in exc.message:
                    continue
                raise


def upsert_container_record(runtime: dict[str, Any], record: dict[str, Any], runtime_file: Path) -> None:
    records = [
        item for item in runtime.get("containers", [])
        if not isinstance(item, dict) or item.get("name") != record.get("name")
    ]
    records.append(record)
    runtime["containers"] = records
    atomic_write_json(runtime_file, runtime)


def refresh_container(
    name: str,
    record: dict[str, Any],
    runtime: dict[str, Any],
    runtime_file: Path,
) -> dict[str, Any]:
    detail = inspect_container(name)
    status = detail.get("State", {}).get("Status") if isinstance(detail.get("State"), dict) else None
    if status != "running":
        started = run(["podman", "start", name])
        if started.returncode != 0:
            raise SwtError(3, "PARTIAL", f"PARTIAL container-start {name}; 请释放占用端口后重跑 birth: {started.stderr.strip()}")
    port = container_ssh_port(name)
    vnc_port, vnc_lan_port = container_vnc_ports(name)
    web_ports = container_web_ports(name)
    detail = inspect_container(name)
    record.update({"podman-id": detail.get("Id"), "state": "running", "ssh-port": port,
                   "vnc-port": vnc_port, "vnc-lan-port": vnc_lan_port, **web_ports})
    runtime["stage"] = "container-started"
    upsert_container_record(runtime, record, runtime_file)
    return {"name": name, "port": port, "record": record, "detail": detail}


def container_default_name(branch: str) -> str:
    """容器缺省名 swt-<分支净化>; 分支含 / 等字符时经 slug 规则净化 (podman 名不允许)."""
    result = run(["uv", "run", "python", str(SLUG_SCRIPT), branch])
    if result.returncode == 0:
        for line in result.stdout.splitlines():
            if line.startswith("slug="):
                value = line.removeprefix("slug=").strip()
                if value:
                    return f"swt-{value}"
    clean = re.sub(r"[^a-zA-Z0-9_.-]+", "-", branch).strip(".-") or "branch"
    return f"swt-{clean}"


# birth 信箱接线 (D005/D013): 探测本机信箱 → 注册容器 session (<容器名>-<8hex>,
# D005) → 新 env 变量烘入 → runtime 登记. terminate 时注销 session (AC-008).
# mailbox-standalone ISSUE-02 (D002): 接线改经 mailbox skill 机器子命令
# (discover / register-session / revoke-session, stdout JSON / exit 3),
# swt 不再自带信箱客户端. 仓库中信箱位于 general/mailbox, 部署后为平铺的兄弟 skill.
# 信箱是增强不是命脉: 任一步失败只告警跳过, 不阻断 birth.
def _mailbox_script_path() -> Path:
    skill_parent = Path(__file__).resolve().parents[2]
    repository_script = skill_parent.parent / "general" / "mailbox" / "scripts" / "mailbox.py"
    if repository_script.is_file():
        return repository_script
    return skill_parent / "mailbox" / "scripts" / "mailbox.py"


MAILBOX_SCRIPT = _mailbox_script_path()
MAILBOX_SUBPROCESS_TIMEOUT = 30.0  # 子命令内部探测+admin 上限 (扫描 5s + HTTP 5s) 余量
MAILBOX_ENV_URL = "SWT_MAILBOX_URL"           # 容器契约 env 名不可改 (BR-005)
MAILBOX_ENV_SESSION = "SWT_SESSION_ID"
MAILBOX_ENV_SIGNING_KEY = "SWT_SESSION_SIGNING_KEY"
MAILBOX_ENV_RESPONSE_KEY = "SWT_SESSION_RESPONSE_KEY"


class MailboxWireError(Exception):
    """机器子命令异常退出/应答畸形; wire/revoke 捕获后降级为告警, 不阻断 birth/terminate."""


def _mailbox_machine(script: Path, *args: str) -> tuple[dict[str, Any] | None, str]:
    """调 mailbox 机器子命令 (D002 契约): exit 0 → (stdout JSON dict, '');
    exit 3 (契约失败: 未发现/已存在/未知 session) → (None, stderr 人话);
    其他退出码/超时/应答畸形 → MailboxWireError. 子进程继承本进程 env
    (MAILBOX_* 测试隔离 env 因此可穿透, 生产零配置)."""
    try:
        proc = subprocess.run(
            [sys.executable, str(script), *args],
            capture_output=True, text=True,
            timeout=MAILBOX_SUBPROCESS_TIMEOUT)
    except subprocess.TimeoutExpired as exc:
        raise MailboxWireError(f"mailbox {args[0]} 子命令超时") from exc
    if proc.returncode == 3:
        return None, proc.stderr.strip()
    if proc.returncode != 0:
        raise MailboxWireError(
            f"mailbox {args[0]} 异常退出 (exit {proc.returncode}):"
            f" {proc.stderr.strip()}")
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise MailboxWireError(
            f"mailbox {args[0]} 应答非 JSON: {proc.stdout!r}") from exc
    if not isinstance(payload, dict):
        raise MailboxWireError(f"mailbox {args[0]} 应答畸形: {payload!r}")
    return payload, ""


def wire_container_mailbox(
    env: dict[str, str],
    container_name: str,
    *,
    script: Path = MAILBOX_SCRIPT,
) -> dict[str, Any]:
    """ISSUE-02 (D002): birth 信箱接线经机器子命令: discover →
    register-session → 注入 env, 返回待登记的 mailbox 段.
    任何一步失败: stderr 告警 + status skipped, 不阻断 birth (信箱是增强不是命脉).
    完整密钥只进 env (podman -e + ssh 面 ~/.ssh/environment 双通道既有机制),
    登记只留 session id 与前 8 位签名密钥前缀, 不落 runtime 明文."""
    try:
        found, discover_err = _mailbox_machine(script, "discover")
    except MailboxWireError as exc:
        found, discover_err = None, str(exc)
    if found is None:
        record: dict[str, Any] = {
            "status": "skipped", "container": container_name,
            "reason": f"本机信箱未发现 ({discover_err or 'mailbox discover exit 3'})",
        }
    elif not found.get("admin_port") or not found.get("admin_token"):
        record = {
            "status": "skipped", "container": container_name,
            "reason": f"本机信箱在线 (:{found['port']}) 但 admin 凭证不可得, 无法注册 session",
        }
    else:
        # D005: 容器 session id = <容器名>-<8hex随机> (一次性, 防同名容器错投)
        session_id = f"{container_name}-{secrets.token_hex(4)}"
        try:
            creds, register_err = _mailbox_machine(
                script, "register-session", session_id)
            if creds is None:
                raise MailboxWireError(
                    f"register-session 失败: {register_err or 'exit 3'}")
            missing = [field for field in ("id", "signing_key", "response_key")
                       if not isinstance(creds.get(field), str) or not creds[field]]
            if missing:
                raise MailboxWireError(f"register-session 应答缺字段: {missing}")
        except MailboxWireError as exc:
            record = {"status": "skipped", "container": container_name,
                      "reason": f"注册容器 session 失败: {exc}"}
        else:
            # D013: 容器内地址恒 host.containers.internal + 探测端口
            base_url = f"http://host.containers.internal:{found['port']}"
            env[MAILBOX_ENV_URL] = base_url
            env[MAILBOX_ENV_SESSION] = creds["id"]
            env[MAILBOX_ENV_SIGNING_KEY] = creds["signing_key"]
            env[MAILBOX_ENV_RESPONSE_KEY] = creds["response_key"]
            record = {
                "status": "connected", "container": container_name,
                "base_url": base_url, "session": creds["id"],
                "key_prefix": creds["signing_key"][:8],
            }
    if record["status"] == "skipped":
        print(f"[SWT] 信箱接线跳过: {record['reason']} (不影响 birth)", file=sys.stderr)
    else:
        print(f"[SWT] 信箱接线完成: {record['base_url']} (session {record['session']})",
              file=sys.stderr)
    return record


def revoke_container_session(
    mailbox_record: Any,
    *,
    script: Path = MAILBOX_SCRIPT,
) -> None:
    """AC-008: 容器终结时经 revoke-session 子命令注销其信箱 session, 防同名
    新容器错投旧信. 无 session 登记 (skipped/老记录) 静默返回; 信箱缺席/
    注销失败只告警, 不阻断 terminate (与 birth 同口径: 信箱是增强不是命脉)."""
    if not isinstance(mailbox_record, dict):
        return
    session_id = mailbox_record.get("session")
    if mailbox_record.get("status") != "connected" \
            or not isinstance(session_id, str) or not session_id:
        return
    try:
        payload, err = _mailbox_machine(script, "revoke-session", session_id)
    except MailboxWireError as exc:
        print(f"[SWT] 信箱 session 注销失败: {exc} (不阻断 terminate)",
              file=sys.stderr)
        return
    if payload is None:
        print(f"[SWT] 信箱 session 注销跳过: {err or 'revoke-session exit 3'} "
              f"(session {session_id} 随服务端消亡, 不阻断 terminate)",
              file=sys.stderr)
        return
    print(f"[SWT] 信箱 session 已注销: {session_id}", file=sys.stderr)


# ISSUE-08 (D011 G1/G2): 宿主信息烘容器 env — 容器内不再发信问 host.
# env 名只新增不改名 (BR-005): 端口条目沿用容器契约 SWT_ 前缀;
# HOST_DISPLAY 按 issue 原名, 值 = record["host-display"] 三态.
HOST_INFO_ENV_SSH_PORT = "SWT_HOST_SSH_PORT"
HOST_INFO_ENV_WEB_PORT = "SWT_HOST_WEB_PORT"
HOST_INFO_ENV_VNC_PORT = "SWT_HOST_VNC_PORT"
HOST_INFO_ENV_DISPLAY = "HOST_DISPLAY"
HOST_INFO_ENV_LAN_IP = "SWT_HOST_LAN_IP"


def web_port_env_name(index: int) -> str:
    """D003: 容器端口 8800+index 的宿主信息 env 名; index 0 沿用 SWT_HOST_WEB_PORT."""
    if index == 0:
        return HOST_INFO_ENV_WEB_PORT
    return f"{HOST_INFO_ENV_WEB_PORT}_{index + 1}"


def bake_host_info_env(
    env: dict[str, str],
    ssh_port: int | None,
    vnc_port: int | None,
    web_ports: list[int | None],
    host_display: str | None,
    lan_ip: str | None = None,
) -> None:
    """ISSUE-08 (AC-027): 宿主端口映射 (ssh/web/vnc) 与显示直通状态烘进
    birth env 字典. 端口缺席 (无该映射/查询失败) 省略条目; HOST_DISPLAY
    恒写入 (absent 也是信息, 容器据此直判无直通); 非三态值不烘
    (宁可缺省不可错值). 纯组装, 落盘通道见 _rewrite_ssh_environment.
    D010: lan_ip = 已确认局域网地址 (容器拼页面 URL 用), 缺席不烘, 容器改走信箱. """
    if ssh_port:
        env[HOST_INFO_ENV_SSH_PORT] = str(ssh_port)
    for index, port in enumerate(web_ports):
        if port:
            env[web_port_env_name(index)] = str(port)
    if vnc_port:
        env[HOST_INFO_ENV_VNC_PORT] = str(vnc_port)
    if host_display in ("ok", "degraded", "absent"):
        env[HOST_INFO_ENV_DISPLAY] = host_display
    elif host_display:
        print(f"[SWT] 未知显示直通状态 {host_display!r}, HOST_DISPLAY 不烘",
              file=sys.stderr)
    if lan_ip:
        env[HOST_INFO_ENV_LAN_IP] = lan_ip


def write_ssh_environment(name: str, env: dict[str, str]) -> subprocess.CompletedProcess:
    """容器 ~/.ssh/environment 全量重写 (ssh 面 env 通道: sshd 不给登录会话传
    容器 env, PermitUserEnvironment + 此文件才是通道; 全量覆盖天然幂等,
    重入安全). 只执行写动作, 失败策略留调用方 (inject 路径 PARTIAL /
    birth 宿主信息路径只告警). 返回子进程结果供调用方判成败."""
    env_text = "".join(f"{k}={v}\n" for k, v in env.items())
    return subprocess.run([
        "podman", "exec", "-i", name, "sh", "-c",
        "cat > /home/bolo/.ssh/environment && "
        "chown bolo:bolo /home/bolo/.ssh/environment && "
        "chmod 600 /home/bolo/.ssh/environment",
    ], input=env_text, capture_output=True, text=True, check=False)


def _rewrite_ssh_environment(name: str, env: dict[str, str]) -> bool:
    """ISSUE-08: 宿主端口/直通状态 create 后才知, 经共享写入函数在此补写
    (inject_ssh_key 首写后全量重写). 失败只告警不阻断 (增强不是命脉).
    返回是否写入成功, 供调用方判 web 端口 env 是否真进容器 (D004 降级行)."""
    result = write_ssh_environment(name, env)
    if result.returncode != 0:
        print(f"[SWT] 宿主信息 env 烘入失败 (不影响 birth): "
              f"{result.stderr.strip()}", file=sys.stderr)
        return False
    return True


def assert_skills_mountable(skills_dir: Path) -> list[str]:
    """前置检查 host skill 库并返回 pyproject 项目相对路径列表 (供 .venv 匿名卷挂载).

    rootless uid 映射下容器 bolo 只能靠 other 权限位读 host 树, 任何非全局可读
    路径都会在容器内变成不可读, 提前拦下并点名.
    """
    if not skills_dir.is_dir():
        raise PreconditionError(f"host skill 库不存在: {skills_dir}")
    projects: list[str] = []
    offenders: list[str] = []
    for root, dirs, files in os.walk(skills_dir):
        rel_root = Path(root).relative_to(skills_dir)
        if (os.stat(root).st_mode & 0o005) != 0o005:
            offenders.append(f"{rel_root}/ (目录需 o+rx)")
        if "pyproject.toml" in files:
            projects.append(str(rel_root))
        for name in files:
            try:
                st = os.stat(Path(root) / name)
            except OSError:
                offenders.append(f"{rel_root / name} (无法 stat, 按不可读计)")
                continue
            if not (st.st_mode & 0o004):
                offenders.append(f"{rel_root / name} (文件需 o+r)")
        dirs[:] = [d for d in dirs if d not in (".venv", "venv", "__pycache__", ".git")]
    if offenders:
        shown = ", ".join(offenders[:5])
        more = f" ...等共 {len(offenders)} 项" if len(offenders) > 5 else ""
        raise PreconditionError(
            f"host skill 库存在非全局可读路径: {shown}{more}; chmod o+rX 后重跑"
        )
    return projects


def assert_llm_select_mountable(llm_select_dir: Path) -> bool:
    """前置检查 host llm-select 数据目录, 可挂返回 True (调用方加只读挂载).

    与 assert_skills_mountable 同权限判据 (rootless uid 映射下容器 bolo 只能靠
    other 权限位读 host 树: 目录需 o+rx, 文件需 o+r), 但语义不同: llm-select 是
    旧版可选数据, 缺失或权限不足只告警并返回 False. 新版默认使用 skills
    挂载中的随附数据, 不依赖此目录, 不阻断 birth.
    """
    if not llm_select_dir.is_dir():
        print(f"[SWT] host 无 llm-select 数据目录 ({llm_select_dir}), "
              f"旧数据不挂载; 新版使用 skill 随附数据", file=sys.stderr)
        return False
    offenders: list[str] = []
    for root, dirs, files in os.walk(llm_select_dir):
        rel_root = Path(root).relative_to(llm_select_dir)
        # 目录需同时可搜 (o+x) 与可列 (o+r), 缺一都算非全局可读; 单靠 o+R 但无
        # o+x 时容器连路径都进不去 (旧写作 `if not st_mode & 0o005` 是二者任一,
        # 与 "目录需 o+rx" 的文案不符, 会让坏挂载静默通过).
        if (os.stat(root).st_mode & 0o005) != 0o005:
            offenders.append(f"{rel_root}/ (目录需 o+rx)")
        for name in files:
            try:
                st = os.stat(Path(root) / name)
            except OSError:
                # 坏软链/竞态删除: 不得因此抛异常拖垮 birth, 按不可读点名
                offenders.append(f"{rel_root / name} (无法 stat, 按不可读计)")
                continue
            if not (st.st_mode & 0o004):
                offenders.append(f"{rel_root / name} (文件需 o+r)")
        dirs[:] = [d for d in dirs if d not in (".venv", "venv", "__pycache__", ".git")]
    if offenders:
        shown = ", ".join(offenders[:5])
        more = f" ...等共 {len(offenders)} 项" if len(offenders) > 5 else ""
        print(f"[SWT] host llm-select 数据目录存在非全局可读路径: {shown}{more}; "
              f"跳过旧数据挂载; 新版使用 skill 随附数据 (旧数据 chmod o+rX 后可挂载)",
              file=sys.stderr)
        return False
    return True


def stage_maven_settings(source: Path, records_root: Path, identity: str, name: str) -> Path | None:
    """可选 Maven 配置: 容器可读的快照放在 host 私有目录, 不改 host 原文件权限.

    缺失/不可读/不是普通文件时跳过, 不把 podman 的 -v 指向不存在的源文件
    (否则 podman 会造目录, 甚至导致 create 失败). 重入时若容器已存在则不调用.
    """
    try:
        if not source.is_file():
            return None
        contents = source.read_bytes()
        target_dir = records_root / "runtime" / identity / "maven" / name
        target_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(target_dir, 0o700)
        target = target_dir / "settings.xml"
        # 先写临时文件再替换: 不能在重入时截断已挂进容器的旧副本.
        with tempfile.NamedTemporaryFile(dir=target_dir, delete=False) as tmp:
            tmp_path = Path(tmp.name)
            try:
                tmp.write(contents)
                os.chmod(tmp_path, 0o644)  # rootless 映射后容器 bolo 靠 other 位读取
                os.replace(tmp_path, target)
            finally:
                tmp_path.unlink(missing_ok=True)
        return target
    except OSError as exc:
        print(f"[SWT] Maven 配置无法读取/暂存 ({source}): {exc}; 跳过挂载, 不阻断 birth",
              file=sys.stderr)
        return None


def container_exists(name: str) -> bool:
    """podman 是否已有同名容器 (birth 重入判定, 与 create_and_start_container 同口径)."""
    return run(["podman", "inspect", name]).returncode == 0


def create_and_start_container(args: argparse.Namespace, repo: Path, image: dict[str, Any], branch: str, runtime: dict[str, Any], runtime_file: Path, env: dict[str, str], records_root: Path, identity: str, headed_script: Path | None = None) -> dict[str, Any]:
    name = args.name or container_default_name(branch)
    existing = run(["podman", "inspect", name])
    # 固定镜像 ID: 创建与既有容器核对都用它, 不按 tag 判定, 也不允许退回可变 tag.
    # 同名容器只有在 guard 核对确属本创建记录后才用它的 Image 参与解析.
    existing_record = None
    if existing.returncode == 0 and isinstance(runtime.get("containers"), list):
        existing_record = next((item for item in runtime["containers"]
                                if isinstance(item, dict) and item.get("name") == name), None)
    image_ref = resolve_image_pin(image, binding=verified_container_image(runtime, existing_record, name))
    if existing.returncode == 0:
        records = runtime.get("containers", [])
        record = next((item for item in records if isinstance(item, dict) and item.get("name") == name), None)
        if record is None and runtime.get("agent-template"):
            # create 成功但记录落盘前中断: 只接回带本次随机令牌的同一个新容器.
            # 令牌已先写 runtime, 与旧容器无交集; 先校验, 后登记, 再启动.
            try:
                detail = json.loads(existing.stdout)[0]
                record = {"name": name, "branch": branch, "podman-id": detail.get("Id"),
                          "image-digest": runtime["agent-template"]["image-digest"], "state": "created",
                          "retired": False, "display": "pending", "host-display": "absent",
                          "agent-template": dict(runtime["agent-template"]), "headed-script": None,
                          "dirty": {"uncommitted": None, "unpushed": None, "relation": None, "reachable": False}}
                agent_templates.guard(detail, runtime, record)
                for mount in detail.get("Mounts", []):
                    if mount.get("Destination") == f"{WAYLAND_CONTAINER_DIR}/wayland-0":
                        record["host-display"] = "mounted"
                    elif mount.get("Destination") == HEADED_BROWSER_CONTAINER_PATH:
                        record["headed-script"] = mount.get("Source")
            except (TemplateError, ValueError, IndexError, TypeError, AttributeError):
                raise PreconditionError("同名容器不是本次创建, 不接管/不启动") from None
            runtime["stage"] = "container-created"
            upsert_container_record(runtime, record, runtime_file)
        if record is None:
            raise PreconditionError(f"容器名已存在: {name}, 但不属于当前 runtime")
        if runtime.get("agent-template"):
            try:
                detail = json.loads(existing.stdout)[0]
                agent_templates.guard(detail, runtime, record)
            except (TemplateError, ValueError, IndexError, TypeError, AttributeError) as exc:
                raise PreconditionError("模板创建绑定不符, 不启动/改写已有容器") from exc
            # 真实镜像绑定: 比容器的 Image ID (容器侧给裸 ID), 不依赖 tag 仍存在.
            if normalize_image_id(detail.get("Image")) != image_ref:
                raise PreconditionError("同名容器实际镜像与本次创建记录不同, 不启动/不改写")
        refreshed = refresh_container(name, record, runtime, runtime_file)
        refreshed["headed-script"] = record.get("headed-script")
        return refreshed
    labels = [
        f"sandbox-worktree.repo={repo.resolve()}", f"sandbox-worktree.mother={branch}",
        f"sandbox-worktree.name={name}", f"sandbox-worktree.branch={branch}",
    ]
    if runtime.get("submodules"):
        labels.append("sandbox-worktree.mothers=" + canonical_json([
            runtime["mother_dir"], *[item["mother_dir"] for item in runtime["submodules"]],
        ]))
    template_meta = runtime.get("agent-template")
    if isinstance(template_meta, dict):
        labels.extend([f"{CONTAINER_LABEL}={CONTRACT}",
                       f"{TOKEN_LABEL}={template_meta['creation-token']}",
                       f"{DIGEST_LABEL}={template_meta['snapshot-digest']}"])
    command = ["podman", "create", "--name", name]
    for label in labels:
        command.extend(["--label", label])
    # 主机名 (D047): birth 经 DECIDE 确认后必带; 不设则 podman 拿容器 ID 充数
    command.extend(["--hostname", args.hostname])
    # 环境变量继承 (创建时烘入镜像 env, ssh 面由 inject_ssh_key 写 ~/.ssh/environment)
    for env_name, env_value in env.items():
        command.extend(["-e", f"{env_name}={env_value}"])
    # noVNC 发布到宿主 0.0.0.0, 局域网直连; chromium 必需 --shm-size=1g.
    # 宿主 6080 被占 (多容器并存) 时回落动态端口, 双 URL 按实际映射交付.
    if host_port_free(6080):
        command.extend(["-p", "0.0.0.0:6080:6080"])
    else:
        command.extend(["-p", "0.0.0.0::6080"])
    command.extend(["--shm-size", "1g"])
    # git 桥 socket 目录 (P0-1): host 侧 socat 在此建 git.sock, 容器转发器连它
    bridge_dir = git_bridge_dir(records_root, identity)
    bridge_dir.mkdir(parents=True, exist_ok=True)
    command.extend(["-v", f"{bridge_dir}:{GIT_BRIDGE_CONTAINER_DIR}"])
    # 本机 wayland 直通 (D051): 宿主机 socket 存在即恒挂 + 放宽属主权 (容器 bolo
    # 可连), 网络白名单语义不受影响 (socket 非网络通道). env 写入 env map, ssh 面
    # 经 ~/.ssh/environment 同步.
    wayland_socket = host_wayland_socket()
    if wayland_socket is not None:
        if template_meta and (wayland_socket.stat().st_mode & 0o777) != 0o777:
            raise PreconditionError("本机 wayland socket 需放宽主机权限, 新模板 birth 不擅自 chmod; 请用户决定后再建")
        if not template_meta:
            relax_host_wayland_perms(wayland_socket)
        command.extend(["-v", f"{wayland_socket}:{WAYLAND_CONTAINER_DIR}/wayland-0"])
        command.extend(["-e", f"XDG_RUNTIME_DIR={WAYLAND_CONTAINER_DIR}", "-e", "WAYLAND_DISPLAY=wayland-0"])
        env["XDG_RUNTIME_DIR"] = WAYLAND_CONTAINER_DIR
        env["WAYLAND_DISPLAY"] = "wayland-0"
        if Path("/dev/dri").is_dir():
            command.extend(["--device", "/dev/dri"])
    # agent 提示词与小抄挂载 (ISSUE-03 D013): 三份拼装提示词只读单文件挂载 (每容器
    # 留档副本, rootless 下呈现为 root 属主 0644, 容器 bolo 可读不可写), 四份本容器
    # 事实小抄只读目录挂载到 ~/docs/. 产物作挂载源, 必须 create 前生成.
    prompts_dir = stage_agent_prompts(
        records_root, identity, name,
        net_facts=agent_env_facts(args, repo, branch, runtime, records_root))
    for staged_name, target in AGENT_PROMPT_MOUNTS:
        command.extend(["-v", f"{prompts_dir / staged_name}:{target}:ro"])
    command.extend(["-v", f"{prompts_dir / AGENT_DOCS_DIR_NAME}:{AGENT_DOCS_TARGET}:ro"])
    # 启动脚本母本只读单文件挂载 (M08 D003): 实例由 birth 流程解析 chromium
    # 精确路径后落 runtime/<identity>/ 留档, 此处只负责挂载 (UD-06: 解析失败时
    # birth 传 None, 容器仍可终端工作 + noVNC, 仅无直飞).
    if headed_script is not None:
        command.extend(["-v", f"{headed_script}:{HEADED_BROWSER_CONTAINER_PATH}:ro"])
    # skill 库只读挂载 (遮蔽镜像烤入副本, 实时跟随 host) + 项目 .venv 匿名卷
    # (从镜像播种, 可写): 外层 ro 先挂, 内层卷后挂, 嵌套遮蔽出可写的 .venv
    skill_projects = assert_skills_mountable(SKILLS_HOST_DIR)
    command.extend(["-v", f"{SKILLS_HOST_DIR}:{SKILLS_CONTAINER_DIR}:ro"])
    for rel_project in skill_projects:
        command.extend(["-v", f"{SKILLS_CONTAINER_DIR}/{rel_project}/.venv"])
    # llm-select 数据目录只读挂载 (见 assert_llm_select_mountable): 缺失/权限不足
    # 时软跳过, 不动 birth.
    if assert_llm_select_mountable(LLM_SELECT_HOST_DIR):
        command.extend(["-v", f"{LLM_SELECT_HOST_DIR}:{LLM_SELECT_CONTAINER_DIR}:ro"])
    # Maven 配置可选: 源缺席/不可读就跳过, 不让 podman 为缺失的单文件造目录.
    maven_settings = stage_maven_settings(MAVEN_SETTINGS_HOST, records_root, identity, name)
    if maven_settings is not None:
        command.extend(["-v", f"{maven_settings}:{MAVEN_SETTINGS_CONTAINER}:ro"])
    # web 服务端口段 (D001/D003): 与 22 同款宿主 0.0.0.0 动态分配, 直达局域网,
    # 禁止绑回环; 预留 8800-8805 六个口, 交付包仍只列 8800.
    command.extend(["-p", "22"])
    for web_port in WEB_CONTAINER_PORTS:
        command.extend(["-p", str(web_port)])
    command.append(image_ref)
    created = run(command)
    if created.returncode != 0:
        raise SwtError(3, "PARTIAL", f"容器 create 失败: {created.stderr.strip()}")
    detail = inspect_container(name)
    record = {
        "name": name, "branch": branch, "podman-id": detail.get("Id"), "state": "created",
        "ssh-port": None, "vnc-port": None, "image-digest": image.get("digest"), "retired": False,
        **{web_port_record_key(index): None for index in range(len(WEB_CONTAINER_PORTS))},
        "display": "pending", "dirty": {"uncommitted": None, "unpushed": None, "relation": None, "reachable": False},
        "host-display": "mounted" if wayland_socket is not None else "absent",
        "headed-script": str(headed_script) if headed_script is not None else None,
    }
    if isinstance(template_meta, dict):
        record["agent-template"] = dict(template_meta)
    runtime["stage"] = "container-created"
    upsert_container_record(runtime, record, runtime_file)
    refreshed = refresh_container(name, record, runtime, runtime_file)
    # M08 ISSUE-07 消费: 脚本有无经返回值与 runtime 容器记录双通道传递
    # (None = 无直飞, 交付打 reason 行)
    refreshed["headed-script"] = record.get("headed-script")
    return refreshed


def inject_ssh_key(container: dict[str, Any], records_root: Path, identity: str, runtime: dict[str, Any], runtime_file: Path, env: dict[str, str]) -> Path:
    require_command("ssh-keygen")
    key_dir = records_root / "runtime" / identity / "ssh"
    key_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(key_dir, 0o700)
    key = key_dir / f"{container['name']}.ed25519"
    # 重入: 上次 PARTIAL 已生成过就直接复用 (ssh-keygen 见已存在文件会交互询问, 非交互下必死).
    if not (key.is_file() and Path(str(key) + ".pub").is_file()):
        generated = run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)])
        if generated.returncode != 0:
            raise SwtError(3, "PARTIAL", f"SSH key 生成失败: {generated.stderr.strip()}")
    os.chmod(key, 0o600)
    public = key.with_suffix(key.suffix + ".pub").read_text(encoding="utf-8")
    result = subprocess.run([
        "podman", "exec", "-i", container["name"], "sh", "-c",
        "install -d -m 700 -o bolo -g bolo /home/bolo/.ssh && "
        "install -d -m 755 -o bolo -g bolo /home/bolo/Workspace && "
        "cat > /home/bolo/.ssh/authorized_keys && "
        "chown bolo:bolo /home/bolo/.ssh/authorized_keys && "
        "chmod 600 /home/bolo/.ssh/authorized_keys",
    ], input=public, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise SwtError(3, "PARTIAL", f"authorized_keys 注入失败: {result.stderr.strip()}")
    if env:
        # sshd 不给登录会话传容器 env; PermitUserEnvironment + ~/.ssh/environment 才是 ssh 面通道
        env_result = write_ssh_environment(container["name"], env)
        if env_result.returncode != 0:
            raise SwtError(3, "PARTIAL", f"environment 注入失败: {env_result.stderr.strip()}")
    # 密码登录 (用户拍板): 固定密码 sandbox, 与 key 同目录 0600 留档, 随 terminate 清除
    password = "sandbox"
    pw_result = subprocess.run([
        "podman", "exec", "-i", container["name"], "sh", "-c",
        f"echo 'bolo:{password}' | chpasswd",
    ], capture_output=True, text=True, check=False)
    if pw_result.returncode != 0:
        raise SwtError(3, "PARTIAL", f"容器密码设置失败: {pw_result.stderr.strip()}")
    password_file = key_dir / f"{container['name']}.password"
    password_file.write_text(password + "\n", encoding="utf-8")
    os.chmod(password_file, 0o600)
    container["record"].update({"ssh_private_key": str(key), "password_file": str(password_file), "clone_dir": f"/home/bolo/Workspace/{container['record']['branch']}"})
    upsert_container_record(runtime, container["record"], runtime_file)
    runtime["stage"] = "ssh-ready"
    atomic_write_json(runtime_file, runtime)
    return key


def inject_git_identity(key: Path, port: int) -> None:
    """D005: 容器内键级写入全局 git 身份 (合并进既有 ~/.gitconfig, 不整份覆盖),
    写完读回验证. 经 ssh 面以 bolo 身份写入 (HOME=/home/bolo); 失败只告警,
    不阻断 birth (身份是增强不是命脉, 与宿主信息 env 同口径)."""
    for config_key, value in (("user.name", GIT_IDENTITY_NAME), ("user.email", GIT_IDENTITY_EMAIL)):
        result = ssh_command(key, port, f"git config --global {config_key} {shlex.quote(value)}")
        if result.returncode != 0:
            print(f"[SWT] git 身份注入失败 ({config_key}, 不影响 birth): {result.stderr.strip()}",
                  file=sys.stderr)
            return
    readback = ssh_command(
        key, port, "git config --global --get user.name; git config --global --get user.email")
    expected = f"{GIT_IDENTITY_NAME}\n{GIT_IDENTITY_EMAIL}"
    if readback.returncode != 0 or readback.stdout.strip() != expected:
        print(f"[SWT] git 身份读回校验失败 (不影响 birth): {readback.stdout.strip()!r}",
              file=sys.stderr)


CLONE_DIR_ROOT = "/home/bolo/Workspace"


def host_branch_head(mother: Path, branch: str) -> str:
    """宿主母体分支提交. show-ref 只读 ref 文件, 不经 refs/replace 解析对象."""
    result = run(["git", "-C", str(mother), "show-ref", "--verify", "--hash", f"refs/heads/{branch}"])
    head = result.stdout.strip()
    if result.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40,64}", head):
        raise SwtError(3, "PARTIAL", f"读取宿主分支 refs/heads/{branch} 提交失败: {result.stderr.strip()}")
    return head


def clone_probe_command(clone_dir: str, branch: str) -> str:
    """一次 ssh 取齐检出事实, 每项同时报退出码.

    输出格式: `@@<tag>-rc <code>` 与 `@@<tag> <值>`. 退出码与输出分开取,
    不经管道掩盖 (坏 index/桥不可达时 git status/ls-remote 会非零).
    """
    directory = shlex.quote(clone_dir)
    ref = shlex.quote(f"refs/heads/{branch}")
    steps = (
        ("inside", f"git -C {directory} rev-parse --is-inside-work-tree"),
        ("toplevel", f"git -C {directory} rev-parse --show-toplevel"),
        ("remote", f"git -C {directory} remote get-url origin"),
        ("branch", f"git -C {directory} branch --show-current"),
        ("head", f"git -C {directory} rev-parse --verify HEAD"),
        ("local", f"git -C {directory} rev-parse --verify {ref}"),
        ("remote-ref", f"git -C {directory} ls-remote origin {ref}"),
        ("status", f"git -C {directory} status --porcelain --untracked-files=all"),
    )
    lines = [
        "probe() { tag=$1; shift; out=$(\"$@\" 2>/dev/null); rc=$?;"
        " printf '@@%s-rc %s\\n@@%s %s\\n' \"$tag\" \"$rc\" \"$tag\""
        " \"$(printf '%s' \"$out\" | tr '\\n' '|')\"; }"
    ]
    lines.extend(f"probe {tag} {command}" for tag, command in steps)
    return "; ".join(lines)


def parse_clone_probe(output: str) -> tuple[dict[str, str], dict[str, str]]:
    """返回 (值, 退出码). 同名记录取首个, 缺记视为不可读."""
    probe: dict[str, str] = {}
    codes: dict[str, str] = {}
    for line in output.splitlines():
        if not line.startswith("@@") or " " not in line:
            continue
        tag, _, value = line[2:].partition(" ")
        if tag.endswith("-rc"):
            codes.setdefault(tag[:-3], value.strip())
        else:
            probe.setdefault(tag, value.strip())
    return probe, codes


def clone_commit_relation(key: Path, port: int, clone_dir: str, host_head: str, local_head: str) -> str:
    """容器分支与宿主分支的关系说明. --no-replace-objects 排除容器内可配替换引用."""
    if not re.fullmatch(r"[0-9a-f]{40,64}", local_head):
        return "容器检出提交不可读"
    directory = shlex.quote(clone_dir)
    ahead = ssh_command(
        key, port,
        f"git --no-replace-objects -C {directory} merge-base --is-ancestor {host_head} {local_head}",
    )
    if ahead.returncode == 0:
        return "容器分支有未推送到宿主分支的提交"
    behind = ssh_command(
        key, port,
        f"git --no-replace-objects -C {directory} merge-base --is-ancestor {local_head} {host_head}",
    )
    if behind.returncode == 0:
        return "容器检出落后于宿主分支"
    return "容器检出提交与宿主分支不同"


def verify_container_clone(key: Path, port: int, branch: str, remote: str, head: str,
                           clone_dir: str | None = None) -> None:
    """精确核对目标 ref 与检出事实. 不合格只报告, 不删除/不重克隆既有检出."""
    clone_dir = clone_dir or f"{CLONE_DIR_ROOT}/{branch}"
    result = ssh_command(key, port, clone_probe_command(clone_dir, branch), timeout=30)
    if result.returncode != 0:
        raise SwtError(3, "PARTIAL", f"容器检出核对失败, 原样保留: {result.stderr.strip()}")
    probe, codes = parse_clone_probe(result.stdout)

    def mismatch(reason: str) -> SwtError:
        return SwtError(
            3, "PARTIAL",
            f"容器检出不符 ({reason}), 已原样保留未删除/未重克隆: {clone_dir}; "
            "人工确认该检出后可删, 或按现有 runtime/容器状态恢复后重跑同一 birth",
        )

    def unreadable(tag: str, what: str) -> SwtError:
        return mismatch(f"{what}不可读 (探针 {tag} 退出码 {codes.get(tag, '缺失')})")

    if codes.get("inside") != "0" or probe.get("inside") != "true":
        raise mismatch(f"不是预期路径的 Git 工作树 (探针 inside 退出码 {codes.get('inside', '缺失')})")
    if codes.get("toplevel") != "0" or probe.get("toplevel") != clone_dir:
        raise mismatch("不是预期路径的 Git 工作树")
    if codes.get("remote") != "0":
        raise unreadable("remote", "origin 配置")
    if probe.get("remote") != remote:
        raise mismatch("origin 不是本对固定 Git 桥")
    if codes.get("branch") != "0":
        raise unreadable("branch", "检出分支")
    if probe.get("branch") != branch:
        raise mismatch(f"检出分支不是 {branch}")
    if codes.get("head") != "0" or codes.get("local") != "0":
        raise unreadable("head" if codes.get("head") != "0" else "local", "检出提交")
    if codes.get("remote-ref") != "0":
        raise mismatch(f"桥不可达或拒绝查询 refs/heads/{branch} (探针退出码 {codes.get('remote-ref')})")
    advertised = [item for item in probe.get("remote-ref", "").split("|") if item.strip()]
    if len(advertised) != 1 or advertised[0].split()[1:] != [f"refs/heads/{branch}"]:
        raise mismatch(f"桥未唯一公布 refs/heads/{branch}")
    if advertised[0].split()[0] != head:
        raise mismatch(f"桥公布的 refs/heads/{branch} 提交与宿主分支不同")
    if codes.get("status") != "0":
        raise unreadable("status", "工作区状态")
    if probe.get("status"):
        raise mismatch("工作树有未提交改动")
    if probe.get("head") != head or probe.get("local") != head:
        raise mismatch(clone_commit_relation(key, port, clone_dir, head, probe.get("local", "")))


def assert_container_clone(container: dict[str, Any], key: Path, branch: str, remote: str, mother: Path,
                           clone_dir: str | None = None) -> None:
    """首个 clone 或中断后重入. 子模块允许父仓 clone 生成的空目录, 不删除已有数据."""
    port = int(container["port"])
    empty = (f" && ! {{ [ ! -L {shlex.quote(clone_dir)} ] && [ -d {shlex.quote(clone_dir)} ] && "
             f"[ -z \"$(ls -A {shlex.quote(clone_dir)})\" ]; }}") if clone_dir else ""
    clone_dir = clone_dir or f"{CLONE_DIR_ROOT}/{branch}"
    head = host_branch_head(mother, branch)
    presence = ssh_command(
        key, port,
        f"if [ -e {shlex.quote(clone_dir)} ]{empty}; then echo present; else echo absent; fi",
    )
    state = presence.stdout.strip()
    if presence.returncode != 0:
        raise SwtError(3, "PARTIAL", f"容器检出路径检查失败: {presence.stderr.strip()}")
    if state == "absent":
        cloned = ssh_command(
            key, port,
            f"git clone -b {shlex.quote(branch)} {shlex.quote(remote)} {shlex.quote(clone_dir)}",
            timeout=30,
        )
        if cloned.returncode != 0:
            raise SwtError(3, "PARTIAL", f"容器 clone 失败: {cloned.stderr.strip()}")
    elif state != "present":
        raise SwtError(3, "PARTIAL", f"容器检出路径状态不可读: {state!r}")
    verify_container_clone(key, port, branch, remote, head, clone_dir)


def birth_display_gate_reentry(
    args: argparse.Namespace,
    repo: Path,
    records_root: Path,
    runtime: dict[str, Any] | None,
    runtime_file: Path,
) -> int | None:
    """处理显示栈门禁的 DECIDE 重入; 非重入场景返回 None."""
    if not runtime or runtime.get("stage") != "born":
        return None
    display = runtime.get("display") if isinstance(runtime.get("display"), dict) else None
    if not display or display.get("status") != "fail":
        return None
    identity = runtime_file.stem
    image = runtime.get("image") if isinstance(runtime.get("image"), dict) else {}
    fingerprint = birth_display_fingerprint(repo, runtime, image, display.get("container"))
    receipt = matching_receipt(records_root, identity, "display-verify", fingerprint)
    answered = args.display_continue or args.display_recheck
    if not answered:
        # 未带答案重跑同一命令: 重问 (沿用已开票据, 无票据则新开)
        if receipt is None:
            receipt = create_receipt(
                records_root, identity, "display-verify", fingerprint,
                DISPLAY_VERIFY_OPTIONS,
            )
        print(decision_line(receipt, "display-verify", str(display.get("question", "显示栈验证未通过")), DISPLAY_VERIFY_OPTIONS))
        print_birth_state(repo, records_root, runtime_file, runtime, runtime.get("mother") or {}, image, runtime.get("network"), "[SWT] birth: 等待用户决定 (显示栈)")
        return 1
    if receipt is None:
        raise PreconditionError("没有匹配的 display-verify 决策收据, 状态已变化, 请重跑 birth 重新判定")
    consume_receipt(records_root, identity, "display-verify", fingerprint)
    name = display.get("container")
    if not isinstance(name, str):
        raise PreconditionError("display 门禁记录缺容器名, 请人工检查后重跑")
    record = next((item for item in runtime.get("containers", [])
                   if isinstance(item, dict) and item.get("name") == name), None)
    if record is None:
        raise PreconditionError(f"容器 {name} 缺少 runtime 记录")
    ensure_herdr_machine(records_root, identity, runtime, runtime_file, record)
    if args.display_continue:
        display["status"] = "degraded"
        record["display"] = "degraded"
        upsert_container_record(runtime, record, runtime_file)
        print_delivery_lines(
            "birth: 完成 (显示栈降级, 终端工作不受影响)",
            record.get("ssh-port"), record.get("vnc-port"), "degraded",
            Path(record["ssh_private_key"]) if record.get("ssh_private_key") else None,
            read_confirmed_lan_address(records_root), record.get("host-display"),
            record.get("web-port"),
            headed_script=record.get("headed-script"),
            vnc_lan_port=record.get("vnc-lan-port"),
        )
        print_birth_state(repo, records_root, runtime_file, runtime, runtime.get("mother") or {}, image, runtime.get("network"), "[SWT] birth: 已完成 (显示栈降级)")
        return 0
    # --display-recheck: 重验一次
    started, start_output = start_display_stack(name)
    ok = started
    detail = start_output
    if ok:
        ok, detail = run_display_verify(name, records_root / "runtime" / identity / "display")
    if ok:
        display["status"] = "ok"
        record["display"] = "ok"
        upsert_container_record(runtime, record, runtime_file)
        print_delivery_lines(
            "birth: 完成 (显示栈重验通过)",
            record.get("ssh-port"), record.get("vnc-port"), "ok",
            Path(record["ssh_private_key"]) if record.get("ssh_private_key") else None,
            read_confirmed_lan_address(records_root), record.get("host-display"),
            record.get("web-port"),
            headed_script=record.get("headed-script"),
            vnc_lan_port=record.get("vnc-lan-port"),
        )
        print_birth_state(repo, records_root, runtime_file, runtime, runtime.get("mother") or {}, image, runtime.get("network"), "[SWT] birth: 已完成 (显示栈重验通过)")
        return 0
    # 重验仍失败: 开新票据重新 DECIDE
    display["status"] = "fail"
    display["question"] = f"显示栈重验仍未通过: {detail[-200:]}"
    atomic_write_json(runtime_file, runtime)
    receipt = create_receipt(records_root, identity, "display-verify", fingerprint, DISPLAY_VERIFY_OPTIONS)
    print(decision_line(receipt, "display-verify", str(display.get("question")), DISPLAY_VERIFY_OPTIONS))
    print_birth_state(repo, records_root, runtime_file, runtime, runtime.get("mother") or {}, image, runtime.get("network"), "[SWT] birth: 等待用户决定 (显示栈重验未过)")
    return 1


DISPLAY_VERIFY_OPTIONS = [
    "--display-continue (继续, 只开终端)",
    "--display-recheck (重验一次)",
    "terminate --name <容器> (终结)",
]


def birth_display_fingerprint(
    repo: Path,
    runtime: dict[str, Any],
    image: dict[str, Any],
    container_name: object,
) -> dict[str, Any]:
    branch, mother_dir = runtime_mother(runtime)
    fingerprint = decision_fingerprint(repo, branch or "", mother_dir, image)
    record = next((item for item in runtime.get("containers", [])
                   if isinstance(item, dict) and item.get("name") == container_name), {})
    fingerprint["container"] = container_name
    fingerprint["podman-id"] = record.get("podman-id")
    return fingerprint


def birth_display_gate(
    args: argparse.Namespace,
    repo: Path,
    records_root: Path,
    identity: str,
    runtime: dict[str, Any],
    runtime_file: Path,
    container: dict[str, Any],
) -> str:
    """birth 尾部显示栈门禁 (D040/D041): 未内置 swt-vnc → absent 跳过;
    自动 swt-vnc start 后跑全量 verify. 失败开 DECIDE 票据并返回 "fail"
    (由调用方 exit 1). 返回: ok / degraded / absent / fail."""
    name = container["record"]["name"]
    record = container["record"]
    if not container_has_swt_vnc(name):
        record["display"] = "absent"
        upsert_container_record(runtime, record, runtime_file)
        print("[SWT] 显示栈: 容器镜像未内置 swt-vnc, 跳过 (absent)")
        return "absent"
    started, start_output = start_display_stack(name)
    ok = started
    detail = start_output
    if ok:
        ok, detail = run_display_verify(name, records_root / "runtime" / identity / "display")
    if ok:
        record["display"] = "ok"
        upsert_container_record(runtime, record, runtime_file)
        return "ok"
    # 失败 → DECIDE (决策 3; 执行完成后的追加 DECIDE, D026 一次列全的例外)
    question = (
        f"显示栈验证未通过 ({detail[-200:] or 'start 失败'}); "
        "可继续只开终端, 重验一次, 或终结容器"
    )
    runtime["display"] = {"status": "fail", "container": name, "question": question}
    record["display"] = "fail"
    upsert_container_record(runtime, record, runtime_file)
    image = runtime.get("image") if isinstance(runtime.get("image"), dict) else {}
    fingerprint = birth_display_fingerprint(repo, runtime, image, name)
    receipt = create_receipt(records_root, identity, "display-verify", fingerprint, DISPLAY_VERIFY_OPTIONS)
    print(decision_line(receipt, "display-verify", question, DISPLAY_VERIFY_OPTIONS))
    print_birth_state(repo, records_root, runtime_file, runtime, runtime.get("mother") or {}, image, runtime.get("network"), "[SWT] birth: 等待用户决定 (显示栈)")
    return "fail"


def template_call(function, *args, partial: bool = False, **kwargs):
    """保持 swt 退出协议, 仅接收固定工具的脱敏错误."""
    try:
        return function(*args, **kwargs)
    except TemplateError as exc:
        if partial:
            raise SwtError(3, "PARTIAL", str(exc)) from None
        raise PreconditionError(str(exc)) from None


def initialize_agent_template(runtime: dict, runtime_file: Path, name: str) -> None:
    meta = runtime["agent-template"]
    record = next(r for r in runtime["containers"] if r.get("name") == name)
    try:
        report = template_call(agent_templates.operate, runtime, name, install=True, partial=True)
    except SwtError:
        meta["status"] = "failed"
        record["agent-template"] = dict(meta)
        runtime["stage"] = "agent-template-failed"
        atomic_write_json(runtime_file, runtime)
        raise
    meta.update({"status": "verified", "result": report})
    record["agent-template"] = dict(meta)
    atomic_write_json(runtime_file, runtime)


def birth(args: argparse.Namespace, repo: Path) -> int:
    records_root = args.records_root.expanduser().resolve()
    if args.lan_ip:
        # D010/UD-03: 用户确认的局域网地址即持久化 (host 级), 之后读取优先用已确认值;
        # 格式校验先于写入 (仿 --hostname 先例), 非法值不落盘
        write_confirmed_lan_address(records_root, require_valid_lan_ip(args.lan_ip))
    if args.base and not any((args.mode, args.image, args.requirements, args.new_mother, args.reuse_mother)):
        raise PreconditionError("NOT-IMPLEMENTED birth")
    branch = resolve_mother_branch(repo, args.branch)
    # 先认 use-worktree 已建的实际母体, 对级身份不按猜测目录名派生.
    mother_dir, dirty = find_mother(repo, branch)
    identity_mother = mother_dir or mother_path(repo, branch)
    identity = resolve_pair_identity(repo, records_root, identity_mother)
    runtime_file = records_root / "runtime" / f"{identity}.json"
    runtime_existing = load_runtime(runtime_file)
    if runtime_existing is not None:
        try:
            network_maintenance.require_no_pending(runtime_existing)
        except network_maintenance.NetworkError as exc:
            raise PreconditionError(str(exc)) from exc
    if runtime_existing is not None and runtime_existing.get("stage") == "idle":
        # 上次已彻底终结 (容器空/daemon 灭): 视为全新 birth, runtime 由后续流程重建覆盖.
        runtime_existing = None
    mappings = getattr(args, "submodule", [])
    frozen_submodules = (runtime_existing or {}).get("submodules", [])
    if runtime_existing and not mappings:
        mappings = [[item["path"], item["mother_dir"]] for item in frozen_submodules]
    source = f"refs/heads/{branch}" if ref_tip(repo, branch) else (args.base or default_branch(repo))
    submodules = resolve_submodules(repo, source, mappings)
    base_path = daemon_base_path(identity_mother, submodules, repo)
    for item in submodules:
        item["remote"] = fixed_git_remote(Path(item["mother_dir"]), base_path, git_dir=True)
        item["clone_dir"] = f"{CLONE_DIR_ROOT}/{branch}/{item['path']}"
    if runtime_existing and submodules != frozen_submodules:
        raise PreconditionError("同一次创建的子模块映射/母体分支已固定, 不允许重入更换")
    assert_mothers_available(repo, branch, records_root, runtime_file, identity_mother,
                             submodules, args.name or container_default_name(branch))
    try:
        allow_reasons = network_maintenance.normalize_entries(getattr(args, "allow_entry", []))
    except network_maintenance.NetworkError as exc:
        raise PreconditionError(str(exc)) from exc
    if args.mode == "blacklist" and allow_reasons:
        raise PreconditionError("blacklist 不接受 --allow-entry")
    if runtime_existing is None and args.allow:
        raise PreconditionError("新 birth 的 --allow 缺少理由, 请改用 --allow-entry CIDR REASON")
    if allow_reasons:
        if args.allow:
            raise PreconditionError("不能混用 --allow 与 --allow-entry")
        args.allow = list(allow_reasons)
    elif runtime_existing:
        allow_reasons = runtime_existing.get("network", {}).get("allow-reasons")
    if runtime_existing is None:
        for item in submodules:
            if daemon_pids_for_serve_path(Path(item["mother_dir"])):
                raise PreconditionError(f"子模块母体已有 daemon: {item['mother_dir']}")
        # 本对残留检查 (并行母体: 只看本对母体目录, 其他对的 daemon 是并存常态);
        # 旧形态主仓路径 daemon 不在此拦 — 由下方迁移统一重摆.
        active_daemons = daemon_pids_for_serve_path(identity_mother)
        if active_daemons:
            raise PreconditionError(
                f"母体 {identity_mother.name} 已有存活 daemon(pid={active_daemons[0]}), 请先清理 daemon 后再 birth"
            )
    if dirty:
        raise PreconditionError(f"母体工作树脏, 请先人工处理: {mother_dir}")
    # 容器名单源 (评审修复): 推导一次写回 args, 后续冲突检查/hostname 候选/
    # wire/create 复用同一值, 不再各自 fork slug 子进程. name_explicit 在写回前
    # 捕获目标名后, 同一次创建的重入只处理该目标.
    args.name = args.name or container_default_name(branch)
    if not agent_templates.identifier(args.name):
        raise PreconditionError("容器名非法, 须为安全的单段名称")
    selected = getattr(args, "agent_template", None)
    fixed_meta = (runtime_existing or {}).get("agent-template")
    if runtime_existing and not fixed_meta:
        raise PreconditionError("已有容器没有模板创建记录, birth 不迁移/改写旧容器; 原容器只走旧 resume")
    if fixed_meta:
        if (selected and selected != fixed_meta.get("name")) or args.name != fixed_meta.get("container"):
            raise PreconditionError("同一次创建的模板/目标已固定, 不允许重入换模板/容器")
        fixed = template_call(agent_templates.read_snapshot, Path(fixed_meta["snapshot"]), fixed_meta["snapshot-digest"])
        bundle = {"template": fixed["template"], "catalog": fixed["catalog"]}
        template_options = [agent_templates.summary(bundle)]
        selected = fixed_meta["name"]
        if runtime_existing.get("containers"):
            template_call(agent_templates.target, runtime_existing, args.name)
        if runtime_existing.get("stage") == "born":
            configure_submodules(submodules)
            configure_repo(repo, Path(runtime_existing["mother_dir"]).resolve(), branch)
            runtime_existing["config"] = {"swt-form": True}
            atomic_write_json(runtime_file, runtime_existing)
            template_call(agent_templates.operate, runtime_existing, args.name, install=False, partial=True)
            reentry = birth_display_gate_reentry(args, repo, records_root, runtime_existing, runtime_file)
            if reentry is not None:
                return reentry
            record = next(r for r in runtime_existing["containers"] if r.get("name") == args.name)
            agy_meta = record.get("agy") if isinstance(record.get("agy"), dict) else None
            if agy_meta:
                print(f"[SWT] agy: 登录凭据副本状态={agy_meta.get('auth')} (重入未重装未覆盖)", file=sys.stderr)
            ensure_herdr_machine(records_root, runtime_file.stem, runtime_existing, runtime_file, record)
            print_delivery_lines("birth: 已就绪 (固定模板未重装)", record.get("ssh-port"), record.get("vnc-port"),
                                 record.get("display"), Path(record["ssh_private_key"]) if record.get("ssh_private_key") else None,
                                 read_confirmed_lan_address(records_root), record.get("host-display"), record.get("web-port"),
                                 headed_script=record.get("headed-script"),
                                 vnc_lan_port=record.get("vnc-lan-port"))
            print_birth_state(repo, records_root, runtime_file, runtime_existing, runtime_existing.get("mother") or {},
                              runtime_existing.get("image"), runtime_existing.get("network"), "[SWT] birth: 已完成, 模板未重装")
            return 0
    else:
        if container_exists(args.name):
            raise PreconditionError("同名容器已存在, 不属于本次模板创建, 不触碰")
        template_options = template_call(agent_templates.choices)
        if not template_options:
            raise PreconditionError("没有可选择的 agent 模板")
        bundle = template_call(agent_templates.load, selected) if selected else None
    # 新模板 birth 不自动迁移其他母体/容器. 旧形态需用户另开任务决定.
    if legacy_pair_branches(repo):
        raise PreconditionError("主仓仍有旧形态配置, 新模板 birth 不迁移任何已有容器; 请另行决定处理方式")
    socket_path = host_wayland_socket()
    if socket_path is not None and (socket_path.stat().st_mode & 0o777) != 0o777:
        raise PreconditionError("wayland 直通需要 chmod 主机 socket, 本任务不擅自放宽; 请用户决定, 或在无桌面直通环境创建")
    # D003: 一母体同一时刻只有一个活跃容器 — 同母体已有活跃容器 (异名) 时拒绝
    # 新建 (含 born 重入加新 --name 路径); 同名重入 (失败重试) 与 retired 容器
    # 不算冲突; 只拒绝本次新建, 不追溯处置既有容器 (D009). 放在显示门禁重入之后,
    # 不重伤 display 重入流.
    conflict = birth_active_container_conflict(
        runtime_existing, live_repo_containers(repo), branch, args.name)
    if conflict:
        raise PreconditionError(conflict)
    if fixed_meta:
        image = runtime_existing["image"]
        if args.image and not image_matches_record(fixed_meta["image-digest"], image_identity(args.image)):
            raise PreconditionError("同一次创建的镜像已固定, 不允许重入换镜像")
    else:
        image = mark_newer_available(prepare_image(args, repo, records_root), runtime_existing)
    if args.mode == "whitelist":
        # 仅新创建按已解析的不可变镜像 ID 识别 agy 标签. 默认项随本次镜像记录固定,
        # 重入不用当前常量重算, 也不给旧创建/旧镜像追补网络权限.
        if not fixed_meta and image.get("pin") and template_call(
                agent_templates.image_agy_supported, image_reference(image)):
            image["agy-default-allow"] = list(AGY_DEFAULT_ALLOW)
        defaults = image.get("agy-default-allow", [])
        if defaults:
            allow_reasons = dict(allow_reasons or {})
            for entry in defaults:
                if entry not in args.allow:
                    args.allow.append(entry)
                # 用户显式用途原样保留, 不被默认文案覆盖.
                allow_reasons.setdefault(entry, AGY_DEFAULT_ALLOW_REASON)
    network_input = {"mode": args.mode, "allow": list(args.allow), "deny": list(args.deny)}
    if allow_reasons is not None:
        network_input["allow-reasons"] = allow_reasons
    identity = runtime_file.stem
    # 收据绑定当前外部状态; 用户本次填写的网络答案本身不应使上一张票据失效.
    fingerprint = decision_fingerprint(repo, branch, mother_dir, image)
    if submodules:
        fingerprint["submodules"] = submodule_fingerprint(submodules)
        fingerprint["submodule-gitlinks"] = run([
            "git", "-C", str(repo), "ls-tree", source, "--", *[item["path"] for item in submodules],
        ]).stdout
    # 整个候选清单摘要参与收据: 首次选择不造成票据漂移, 任一模板变更会废票.
    fingerprint["agent-template-options"] = template_options
    pending: list[tuple[str, str, list[str]]] = []

    stale_receipts: dict[str, bool] = {}
    # 母体选择决策废除 (并行母体): --branch 定对, 母体存在与否是机械事实, 不再问人;
    # 存在即复用, 不存在即按 --base/缺省分支新建. PARTIAL runtime (未 born) 重入时
    # 允许 --new-mother (首跑可能已建母体, 重跑须收敛而不是拒绝).
    partial_runtime = bool(runtime_existing and runtime_existing.get("stage") != "born")
    for decision_kind in ("network-mode", "image-build", "hostname", "lan-address", "agent-template"):
        stale_receipts[decision_kind] = expire_receipts(records_root, identity, decision_kind, fingerprint)
    template_decision_id = None
    template_receipt = matching_receipt(records_root, identity, "agent-template", fingerprint)
    if selected and template_receipt is not None and not stale_receipts["agent-template"]:
        # 消费一次性票据前留存用户本次选择和摘要, 不能只记录候选集合.
        payload = json.loads(template_receipt.read_text(encoding="utf-8"))
        payload["answer"] = agent_templates.summary(bundle)
        atomic_write_json(template_receipt, payload)
        template_decision_id = payload["id"]
        append_audit_entry(records_root, identity, {"action": "decision-answered", "kind": "agent-template",
                                                   "decision-id": template_decision_id, "answer": payload["answer"]})
    template_decision = decision_pending(
        records_root, identity, "agent-template", fingerprint, selected is not None,
        "请选择新容器 agent 配置模板 (名称/版本/摘要已绑定收据)",
        "模板内容/创建前提已变化, 请重新确认模板",
        ["--agent-template " + item["name"] for item in template_options],
        stale_receipts["agent-template"])
    if template_decision:
        pending.append(template_decision)

    network_decision = decision_pending(
        records_root, identity, "network-mode", fingerprint, args.mode is not None,
        "请选择网络模式; whitelist 会自动放行网关地址与容器 resolv.conf 解析器 (DNS, 仅 53 端口); git 走 unix socket 桥, 不占网络白名单",
        "网络/配置状态已变化, 请重新确认",
        ["--mode whitelist --allow-entry CIDR REASON ...", "--mode blacklist [--deny ...]"],
        stale_receipts["network-mode"],
    )
    if network_decision:
        pending.append(network_decision)

    if mother_dir and args.new_mother and not partial_runtime:
        raise PreconditionError("母体已存在, 不能使用 --new-mother")
    if not mother_dir and args.reuse_mother:
        raise PreconditionError("母体不存在, 不能使用 --reuse-mother")

    # 主机名确认 (D047): 候选 = 容器名, host-llm 转述时可附推荐, 用户拍板后
    # 带 --hostname <名> 重跑; 缺省不答 (不放行默认), 保证每个容器名都经人确认
    hostname_candidate = args.name
    if args.hostname is not None and not re.fullmatch(r"[a-zA-Z0-9]([a-zA-Z0-9.-]{0,61}[a-zA-Z0-9])?", args.hostname):
        raise PreconditionError(f"--hostname 非法 (须为 RFC1123 主机名): {args.hostname}")
    hostname_decision = decision_pending(
        records_root, identity, "hostname", fingerprint, args.hostname is not None,
        f"容器主机名确认 (候选: {hostname_candidate})", "状态已变化, 请重新确认主机名",
        [f"--hostname {hostname_candidate}"],
        stale_receipts["hostname"],
    )
    if hostname_decision:
        pending.append(hostname_decision)

    # 局域网地址确认 (D010/UD-03): 顶部已把 --lan-ip 写入持久文件, 带 flag 重跑
    # 先持久化再判定; 无已确认值才问; 收据闭环同其他 kind (失配重问/匹配消费)
    lan_address = lan_address_decision(records_root, identity, fingerprint, args.lan_ip,
                                       stale_receipts["lan-address"])
    if lan_address:
        pending.append(lan_address)

    if not args.image and image.get("verdict") == "BUILD-NEW":
        pending.append(("image-build", "没有满足需求的镜像, 请按 reason 构建后重跑并指定 --image", ["--image <ref>"]))
    if pending:
        lines: list[str] = []
        for kind, question, options in pending:
            receipt = matching_receipt(records_root, identity, kind, fingerprint)
            if receipt is None:
                receipt = create_receipt(records_root, identity, kind, fingerprint, options)
            lines.append(decision_line(receipt, kind, question, options))
        mother_state = {"branch": branch, "dir": str(mother_dir) if mother_dir else None, "exists": bool(mother_dir), "worktree-dirty": dirty}
        for line in lines:
            print(line)
        print_birth_state(repo, records_root, runtime_file, runtime_existing, mother_state, image, network_input, "[SWT] birth: 等待用户决定")
        return 1

    # 全部 DECIDE 已答后做固定前置检查. 不迁移旧配置, 不启动已有业务对象.
    env_map, removed_env = template_call(filtered_env, load_inherited_env(records_root, resolve_project_slug(repo)))
    if removed_env:
        print("[SWT] 模板过滤模型/配置变量 (不显示值): " + ", ".join(removed_env), file=sys.stderr)
    # 旧 runtime 记录只有 digest 没有 pin 时, 只用固定 digest 在本地解析不可变 ID;
    # 解析不出就停, 不拿可能已被重指的 tag 去预检或创建. 放在全部 DECIDE 之后:
    # 无镜像的 BUILD-NEW 必须先出 image-build 决策, 不能先解析不存在的 ref/digest.
    if image.get("ref") and not (isinstance(image.get("pin"), str) and re.fullmatch(IMAGE_ID_RE, image["pin"])):
        record = None
        if isinstance(runtime_existing, dict):
            record = next((item for item in runtime_existing.get("containers", [])
                           if isinstance(item, dict) and item.get("name") == args.name), None)
        binding = verified_container_image(runtime_existing, record, args.name)
        image["pin"] = resolve_image_pin(image, binding=binding)
        if runtime_existing is not None:
            runtime_existing["image"] = image
            atomic_write_json(runtime_file, runtime_existing)
    # 凭据/镜像兼容性失败时, 尚未创建母体/daemon/容器.
    # 预检与正式创建共用同一本地不可变镜像 ID.
    image_ref = image_reference(image)
    template_call(agent_templates.image_compatible, image_ref)
    # R1/R2 + Q8=A: 全新创建 (无 fixed_meta) 必须用带 agy 支持标记的镜像, 缺标记
    # 即拒绝; 改造前已固定快照的未完成 birth 按原镜像/配置补完 (即使容器还没建),
    # 已有容器重入也不受影响, 旧流程例外已写入文档, 不是新沙盒可选开关.
    if not fixed_meta:
        template_call(agent_templates.image_agy_required, image_ref)
    if fixed_meta and not container_exists(args.name):
        # 固定快照重入且正式容器还没建: 先用固定快照补一次镜像内预检.
        # 已有容器的重入不再跑, 不影响旧容器 resume/重入.
        template_call(agent_templates.preflight, image_ref, fixed)
    if not fixed_meta:
        # 镜像内真实解析器的只读预检: 在读取主机凭据/建母体/建容器前拦住不兼容镜像.
        # 固定快照重入和旧容器 resume 不走这里.
        candidates = template_call(agent_templates.snapshot, bundle)
        template_call(agent_templates.preflight, image_ref, candidates)
        template_call(agent_templates.credential, candidates)
        snapshot_path = records_root / "runtime" / identity / "agent-templates" / args.name / "snapshot.json"
        fixed_meta = template_call(agent_templates.creation, snapshot_path, bundle, args.name, str(image["digest"]))
        fixed_meta["hostname"] = args.hostname
        # 与本次创建一起固定, 重入/恢复不改投到另一个 host 会话.
        host_session_id = os.environ.get("PI_SESSION_ID", "").strip()
        if host_session_id and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", host_session_id):
            raise PreconditionError("PI_SESSION_ID 格式非法, 不写入容器提示词")
        fixed_meta["host-session-id"] = host_session_id
        fixed_meta["decision-id"] = template_decision_id
        append_audit_entry(records_root, identity, {"action": "agent-template-selected", **agent_templates.summary(bundle),
                                                   "decision-id": template_decision_id, "container": args.name})
    elif args.hostname != fixed_meta.get("hostname") or network_input != {k: runtime_existing["network"].get(k) for k in network_input}:
        raise PreconditionError("同一次创建的主机名/网络选择已固定, 不允许重入换参数")
    runtime_existing = load_runtime(runtime_file)
    if runtime_existing is not None and runtime_existing.get("stage") == "idle":
        runtime_existing = None

    if runtime_existing:
        if runtime_existing.get("stage") not in {"mother", "config", "daemon", "container-created", "container-started", "network", "ssh-ready", "agent-template-failed"}:
            raise PreconditionError("已有未完成 birth runtime, 请按 PARTIAL 指引处理")
        runtime = runtime_existing
        mother_dir = Path(runtime["mother_dir"]).resolve()
        daemon_record = runtime.get("daemon")
        if runtime.get("stage") in {"mother", "config"}:
            place_daemon_export_ok(mother_dir)
            configure_submodules(submodules)
            configure_repo(repo, mother_dir, branch)
            runtime["config"] = {"swt-form": True}
            daemon = start_daemon(mother_dir, submodules) if submodules else start_daemon(mother_dir)
            daemon_record = {"pid": daemon.process.pid, "addr": daemon.address, "port": daemon.port,
                             "base-path": str(daemon.base_path), "orphan": False}
            runtime["daemon"] = daemon_record
            runtime["stage"] = "daemon"
            atomic_write_json(runtime_file, runtime)
        else:
            configure_submodules(submodules)
            configure_repo(repo, mother_dir, branch)
            runtime["config"] = {"swt-form": True}
            atomic_write_json(runtime_file, runtime)
        if not isinstance(daemon_record, dict) or not process_alive(daemon_record.get("pid")):
            raise PreconditionError("已有 PARTIAL runtime 但 daemon 不存活, 请人工恢复该新建对的 daemon")
    else:
        # lazy-code: 创建低频, 只串行检查占用到登记母体, 镜像/容器/初始化不持全局锁.
        with acquire_lock(repo, records_root, all_mothers=True):
            assert_mothers_available(repo, branch, records_root, runtime_file, identity_mother, submodules, args.name)
            expected = {**expected_repo_config(), **expected_pair_config(branch)}
            validate_config_before_resources(repo, mother_dir, expected)
            for item in submodules:
                validate_submodule_config(item)
            if mother_dir is None:
                mother_dir = create_mother_worktree(repo, branch, args.base)
            elif not mother_dir.is_dir():
                raise PreconditionError(f"母体目录不存在: {mother_dir}")
            runtime = {
                "schema": SCHEMA, "repo": str(repo.resolve()), "mother": {"branch": branch, "dir": str(mother_dir)},
                "mother_branch": branch, "mother_dir": str(mother_dir), "stage": "mother",
                "config": {"swt-form": False}, "daemon": None, "containers": [], "image": image,
                "network": network_input, "agent-template": fixed_meta,
                "host-session-id": fixed_meta.get("host-session-id", ""),
            }
            if submodules:
                runtime["submodules"] = submodules
            atomic_write_json(runtime_file, runtime)
        try:
            place_daemon_export_ok(mother_dir)
            try:
                configure_submodules(submodules)
                configure_repo(repo, mother_dir, branch)
            except SwtError as exc:
                raise SwtError(3, "PARTIAL", f"config 写入/校验失败, 母体和 runtime 已建立: {exc.message}") from exc
            runtime["config"] = {"swt-form": True}
            runtime["stage"] = "config"
            atomic_write_json(runtime_file, runtime)
            # 本流程不迁移旧对. 前置已拒绝已有 daemon, 此处只起本次新 daemon.
            daemon = start_daemon(mother_dir, submodules) if submodules else start_daemon(mother_dir)
            daemon_record = {"pid": daemon.process.pid, "addr": daemon.address, "port": daemon.port, "base-path": str(daemon.base_path), "orphan": False}
            runtime["daemon"] = daemon_record
            runtime["stage"] = "daemon"
            atomic_write_json(runtime_file, runtime)
        except SwtError:
            raise
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise SwtError(3, "PARTIAL", f"birth 在 {runtime.get('stage')} 阶段失败, 请按现有 runtime/容器状态恢复: {exc}") from exc

    if not isinstance(daemon_record, dict):
        raise SwtError(3, "PARTIAL", "daemon runtime 记录缺失")
    runtime["daemon"] = daemon_record
    runtime["image"] = image
    atomic_write_json(runtime_file, runtime)
    try:
        ensure_git_bridge(records_root, identity, runtime)
        atomic_write_json(runtime_file, runtime)
        runtime["agent-template"]["filtered-env"] = removed_env
        # 两份元数据保持一致, guard 每次核对精确创建记录.
        for item in runtime.get("containers", []):
            if item.get("name") == args.name:
                item["agent-template"] = dict(runtime["agent-template"])
        atomic_write_json(runtime_file, runtime)
        # ISSUE-08 信箱接线: 须在 create 之前 (podman -e 只在创建时烘入);
        # 失败只告警跳过, 不阻断 birth. 登记落容器记录 (多容器并存各自一段).
        # 容器名已于上方单源写回 args.name, wire 与 create 共用同一值.
        # 重入 (评审修复): 容器已存在时 create 走 refresh 早退, env 不重烘;
        # 此时注册新 session 只会在服务端累积有效 session 且 connected 登记与实况不符 —
        # 跳过 wire, 不动既有 mailbox 登记; 仅给无登记的老记录补一条 skipped 说明.
        container_existed = container_exists(args.name)
        mailbox_record = None if container_existed else wire_container_mailbox(env_map, args.name)
        # M08 D003: 解析 chromium 精确路径 (UD-06, 失败跳过不阻断) → 实例落档;
        # 重入 (容器已在) 不重生成, 挂载维持旧容器既有状态.
        headed_script = None
        if not container_existed:
            chromium_path = resolve_container_chromium_path(image_ref)
            if chromium_path is not None:
                headed_script = stage_headed_browser_script(records_root, identity, chromium_path)
        container = create_and_start_container(args, repo, image, branch, runtime, runtime_file, env_map, records_root, identity, headed_script=headed_script)
        if mailbox_record is not None:
            container["record"]["mailbox"] = mailbox_record
            upsert_container_record(runtime, container["record"], runtime_file)
        elif "mailbox" not in container["record"]:
            container["record"]["mailbox"] = {
                "status": "skipped", "container": args.name,
                "reason": "container-exists: 重入不重复注册 session (env 不重烘)",
            }
            upsert_container_record(runtime, container["record"], runtime_file)
        gateway_address = container_gateway(container["name"])
        route_gateway = container_route_gateway(container["detail"])
        ip_value = container_ip(container["detail"])
        target_netns = pasta_netns(container["detail"])
        if not target_netns:
            raise SwtError(3, "PARTIAL", f"容器 {container['name']} 的 inspect 没有 SandboxKey")
        shared_netns = target_netns
        container["record"]["network-ip"] = ip_value
        runtime["network"] = apply_network(
            NetworkPlan(
                args.mode,
                tuple(args.allow),
                tuple(args.deny),
                gateway_address,
                ip_value,
                shared_netns,
                route_gateway,
                container["name"],
            ), allow_reasons=allow_reasons,
        )
        own_netns = container_netns(container["detail"])
        if own_netns and own_netns != shared_netns:
            apply_sibling_networks(
                runtime["network"],
                [
                    item for item in runtime.get("containers", [])
                    if is_active_container(item)
                ],
                {own_netns},
            )
        runtime["stage"] = "network"
        atomic_write_json(runtime_file, runtime)
        key = inject_ssh_key(container, records_root, identity, runtime, runtime_file, env_map)
        # 新模板容器不复制任何主机 OAuth, 只使用已绑定快照的客户端 Key.
        ensure_agent_prompt_parents(container["name"])
        ensure_container_git_forward(container["name"])
        remote = fixed_git_remote(mother_dir, base_path, git_dir=bool(submodules))
        container["record"]["remote"] = remote
        if submodules:
            container["record"]["submodules"] = submodules
        atomic_write_json(runtime_file, runtime)
        wait_for_ssh(key, container["port"])
        # SSH 首次可用就加入宿主 Herdr, 不等 clone/客户端初始化或最终交付.
        ensure_herdr_machine(records_root, identity, runtime, runtime_file, container["record"])
        inject_git_identity(key, container["port"])
        if not container["record"].get("clone-ready"):
            assert_container_clone(container, key, branch, remote, mother_dir)
            container["record"]["clone-ready"] = True
            upsert_container_record(runtime, container["record"], runtime_file)
        for item in submodules:
            ready = container["record"].setdefault("submodules-ready", [])
            if item["path"] in ready:
                continue
            assert_container_clone(container, key, item["branch"], item["remote"],
                                   Path(item["mother_dir"]), item["clone_dir"])
            parent = shlex.quote(f"{CLONE_DIR_ROOT}/{branch}")
            for command in (
                f"git -C {parent} config {shlex.quote('submodule.' + item['name'] + '.url')} {shlex.quote(item['remote'])}",
                f"git -C {parent} config {shlex.quote('submodule.' + item['name'] + '.active')} true",
                f"git -C {parent} submodule absorbgitdirs -- {shlex.quote(item['path'])}",
            ):
                result = ssh_command(key, container["port"], command, timeout=30)
                if result.returncode != 0:
                    raise SwtError(3, "PARTIAL", f"子模块登记失败, 保留检出后重跑 birth: {result.stderr.strip()}")
            ready.append(item["path"])
            upsert_container_record(runtime, container["record"], runtime_file)
        # agy 凭据副本与模板初始化相互独立 (R4): 先注入, 失败即 PARTIAL 可重入.
        inject_agy_for_birth(runtime, runtime_file, container, image_ref)
        initialize_agent_template(runtime, runtime_file, container["name"])
        # ISSUE-03 D018 (BR-009): 标 born 前校验三份提示词与四份小抄确实挂进容器.
        verify_env_mounts(container["name"])
        runtime["stage"] = "born"
        runtime["network"] = {**runtime["network"], "gateway": gateway_address, "container-ip": ip_value, "netns": shared_netns}
        atomic_write_json(runtime_file, runtime)
        host_display_status = ensure_host_display(runtime, runtime_file, container["record"])
        # ISSUE-08 (D011 G1/G2, AC-027): 宿主端口与显示直通状态烘进容器 env,
        # 容器内不再发信问 host. 端口/直通状态 create 后才知 (podman 动态分配
        # + exec 实测), podman -e 已过, 走 ssh 面通道全量重写 (幂等, 重入安全).
        # 失败只告警不阻断 (与信箱接线同口径: 增强不是命脉).
        bake_host_info_env(env_map, container["record"].get("ssh-port"),
                           container["record"].get("vnc-port"),
                           [container["record"].get(web_port_record_key(index))
                            for index in range(len(WEB_CONTAINER_PORTS))],
                           host_display_status,
                           read_confirmed_lan_address(records_root))
        host_env_written = _rewrite_ssh_environment(container["name"], env_map)
        # D004: web 端口 env 真进容器才算注入成功; 否则交付包显式打降级行
        web_env_injected = host_env_written and HOST_INFO_ENV_WEB_PORT in env_map
        display_status = birth_display_gate(args, repo, records_root, identity, runtime, runtime_file, container)
        if display_status == "fail":
            return 1
    except SwtError:
        raise
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SwtError(3, "PARTIAL", f"birth 在 {runtime.get('stage')} 阶段失败, 请按现有 runtime/容器状态恢复: {exc}") from exc
    port = container["record"].get("ssh-port") or container.get("port")
    print_delivery_lines(
        "birth: 已完成",
        port,
        container["record"].get("vnc-port"),
        display_status,
        key,
        read_confirmed_lan_address(records_root),
        host_display_status,
        container["record"].get("web-port"),
        headed_script=container.get("headed-script"),
        web_env_injected=web_env_injected,
        vnc_lan_port=container["record"].get("vnc-lan-port"),
    )
    observed_daemon = daemon_state(mother_dir, repo, runtime)
    state = build_state(
        repo, records_root, runtime_file, runtime,
        mother={"branch": branch, "dir": str(mother_dir), "exists": True, "worktree-dirty": False},
        containers=runtime["containers"],
        daemon=observed_daemon or {**runtime["daemon"], "orphan": True},
        image=runtime["image"], network=runtime["network"],
    )
    print_state(state, "[SWT] birth: 已完成")
    return 0


def default_branch(repo: Path) -> str:
    result = run(["git", "-C", str(repo), "symbolic-ref", "--short", "HEAD"])
    if result.returncode == 0 and result.stdout.strip():
        return result.stdout.strip()
    return "HEAD"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="swt")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in ("birth", "resume", "status", "terminate"):
        command = subparsers.add_parser(name)
        command.add_argument("--repo")
        command.add_argument("--records-root", type=Path, default=Path.home() / ".agents" / "sandbox-worktree")
    subparsers.choices["birth"].add_argument("--branch")
    subparsers.choices["birth"].add_argument("--base")
    subparsers.choices["birth"].add_argument("--submodule", action="append", nargs=2, default=[],
                                            metavar=("PATH", "MOTHER"), help="显式接入已登记子模块及其宿主母体, 可重复")
    subparsers.choices["birth"].add_argument("--name")
    subparsers.choices["birth"].add_argument("--mode", choices=("whitelist", "blacklist"))
    subparsers.choices["birth"].add_argument("--allow", action="append", default=[])
    subparsers.choices["birth"].add_argument("--allow-entry", action="append", nargs=2, default=[], metavar=("CIDR", "REASON"))
    subparsers.choices["birth"].add_argument("--deny", action="append", default=[])
    subparsers.choices["birth"].add_argument("--image")
    subparsers.choices["birth"].add_argument("--agent-template", help="新容器的配置模板; 缺省出 DECIDE, 不自动选择")
    subparsers.choices["birth"].add_argument("--requirements")
    subparsers.choices["birth"].add_argument("--new-mother", action="store_true")
    subparsers.choices["birth"].add_argument("--reuse-mother", action="store_true")
    subparsers.choices["birth"].add_argument("--hostname")
    subparsers.choices["birth"].add_argument("--lan-ip", dest="lan_ip", metavar="IPV4",
                                             help="确认宿主局域网地址 (D010), 持久化后交付优先用已确认值")
    subparsers.choices["resume"].add_argument("--branch")
    subparsers.choices["resume"].add_argument("--name")
    subparsers.choices["resume"].add_argument("--confirm", action="store_true")
    subparsers.choices["terminate"].add_argument("--branch")
    subparsers.choices["terminate"].add_argument("--name")
    subparsers.choices["terminate"].add_argument("--force", action="store_true")
    agy_update = subparsers.add_parser(
        "agy-auth-update",
        help="更新指定且已支持 agy 的容器登录凭据副本 (单容器, 需 --confirm 确认)")
    agy_update.add_argument("--repo")
    agy_update.add_argument("--records-root", type=Path,
                            default=Path.home() / ".agents" / "sandbox-worktree")
    agy_update.add_argument("--branch")
    agy_update.add_argument("--name", required=True,
                            help="目标容器名 (必填, 不批量)")
    agy_update.add_argument("--confirm", action="store_true")
    subparsers.choices["birth"].add_argument("--display-continue", action="store_true",
                                             help="显示栈验证失败后选择继续 (显示栈降级)")
    subparsers.choices["birth"].add_argument("--display-recheck", action="store_true",
                                             help="显示栈验证失败后选择重验一次")
    display_check_parser = subparsers.add_parser(
        "display-check", help="显示栈全量通道检查 (诊断, 非 DECIDE)")
    display_check_parser.add_argument("--repo")
    display_check_parser.add_argument("--records-root", type=Path,
                                      default=Path.home() / ".agents" / "sandbox-worktree")
    display_check_parser.add_argument("--name")
    display_check_parser.add_argument("--evidence-dir")
    enroll_parser = subparsers.add_parser(
        "enroll-device-key", help="设备侧公钥并入容器 authorized_keys (设备→容器免密, N4)")
    enroll_parser.add_argument("container", metavar="容器名")
    enroll_parser.add_argument("--pubkey-file", dest="pubkey_file", metavar="路径|-", default=None,
                               help="公钥文件路径; - 或缺省读 stdin")
    list_parser = subparsers.add_parser(
        "list", help="跨仓列出本 host 全部沙盒容器 (只读清单, 末行 LIST 单行 json)")
    list_parser.add_argument("--records-root", type=Path,
                             default=Path.home() / ".agents" / "sandbox-worktree")
    network = subparsers.add_parser("network", help="查询/审批修改白名单/恢复本工具未完成事务")
    actions = network.add_subparsers(dest="network_action", required=True)
    for action in ("show", "update", "recover"):
        entry = actions.add_parser(action)
        entry.add_argument("--repo")
        entry.add_argument("--records-root", type=Path, default=Path.home() / ".agents" / "sandbox-worktree")
        entry.add_argument("--name", required=True)
        if action != "show":
            entry.add_argument("--confirm", metavar="RECEIPT_ID")
        if action == "update":
            entry.add_argument("--add", action="append", nargs=2, default=[], metavar=("CIDR", "REASON"))
            entry.add_argument("--remove", action="append", default=[], metavar="CIDR")
            entry.add_argument("--reason", action="append", nargs=2, default=[], metavar=("CIDR", "REASON"))
    return parser.parse_args(argv)


def runtime_container(runtime: dict[str, Any] | None, name: str, podman_id: str) -> dict[str, Any]:
    if not runtime:
        return {}
    records = runtime.get("containers", [])
    if not isinstance(records, list):
        return {}
    for record in records:
        if not isinstance(record, dict):
            continue
        if record.get("name") == name or record.get("podman-id") in {podman_id, podman_id[:12]}:
            return record
    return {}


def podman_json(command: list[str]) -> list[dict[str, Any]]:
    result = run(command)
    if result.returncode != 0:
        raise SwtEnvError(result.stderr.strip() or "podman 查询失败")
    if not result.stdout.strip():
        return []
    try:
        value = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise SwtEnvError("podman 输出不是 JSON") from exc
    if isinstance(value, dict):
        return [value]
    return [item for item in value if isinstance(item, dict)]


def submodule_clone_guard(record: dict[str, Any], clone_dir: str) -> str:
    if not record.get("path"):
        return ""
    directory = shlex.quote(clone_dir)
    return (f'test "$(git -C {directory} rev-parse --show-toplevel)" = {directory} && '
            f'test "$(git -C {directory} symbolic-ref --quiet --short HEAD)" = '
            f'{shlex.quote(record["branch"])} && ')


def ssh_container_git_status(
    runtime_record: dict[str, Any],
    ssh_port: int,
    branch: str | None,
    mother_tip: str | None,
) -> dict[str, Any] | None:
    private_key = runtime_record.get("ssh_private_key") or runtime_record.get("ssh-private-key")
    if not isinstance(private_key, str) or not Path(private_key).is_file():
        return None
    clone_dir = runtime_record.get("clone_dir") or runtime_record.get("clone-dir") or "/workspace"
    if not isinstance(clone_dir, str):
        return None
    base = container_ssh_base(Path(private_key), ssh_port)
    comparison = shlex.quote(mother_tip) if mother_tip else shlex.quote(f"origin/{branch or 'main'}")
    try:
        status_result = run(
            [*base, submodule_clone_guard(runtime_record, clone_dir)
             + f"git -C {shlex.quote(clone_dir)} status --porcelain=v1"],
            timeout=3,
        )
        if status_result.returncode != 0:
            return None
        has_mother_object = None
        if mother_tip:
            has_mother_object = run(
                [
                    *base,
                    f"git -C {shlex.quote(clone_dir)} cat-file -e "
                    f"{shlex.quote(mother_tip + '^{commit}')}",
                ],
                timeout=3,
            )
        if has_mother_object is not None and has_mother_object.returncode != 0:
            probe_refspec = f"+refs/heads/{branch or 'main'}:refs/swt-probe/mother"
            fetched = run(
                [
                    *base,
                    f"git -C {shlex.quote(clone_dir)} fetch --quiet --no-write-fetch-head --refmap= origin "
                    f"{shlex.quote(probe_refspec)}",
                ],
                timeout=5,
            )
            if fetched.returncode != 0:
                return None
            comparison = "refs/swt-probe/mother"
        relation_result = run(
            [
                *base,
                f"git -C {shlex.quote(clone_dir)} rev-list --count --left-right "
                f"{comparison}...HEAD",
            ],
            timeout=3,
        )
        fields = relation_result.stdout.strip().split() if relation_result.returncode == 0 else []
        relation: str | None = None
        behind: int | None = None
        if len(fields) == 2 and all(field.isdigit() for field in fields):
            behind, ahead = (int(field) for field in fields)
            if ahead == 0 and behind == 0:
                relation = "same"
            elif ahead == 0:
                relation = "behind"
            elif behind == 0:
                relation = "ahead"
            else:
                relation = "diverged"
        elif len(fields) == 1 and fields[0].isdigit():
            # 兼容旧探针只返回一个总数的退回语义, 正常路径始终走双计数.
            ahead = int(fields[0])
        else:
            return None
    except (SwtEnvError, subprocess.TimeoutExpired):
        return None
    result: dict[str, Any] = {
        "uncommitted": len([line for line in status_result.stdout.splitlines() if line]),
        "unpushed": ahead,
        "relation": relation,
        "reachable": True,
    }
    if behind is not None:
        result["behind"] = behind
    return result


def podman_container_state(
    repo: Path,
    runtimes: list[dict[str, Any]] | dict[str, Any] | None,
    *, only_name: str | None = None,
) -> list[dict[str, Any]]:
    """盘点主仓 label 下全部容器 (并行母体: 跨对聚合). 每容器的脏检查用
    它自己所属对的分支 (记录/label 反推), 不再假设全仓一个母体分支."""
    if isinstance(runtimes, dict) or runtimes is None:  # 兼容旧单 runtime 调用形态
        runtimes = [runtimes]
    records: list[dict[str, Any]] = []
    for runtime in runtimes:
        for record in (runtime or {}).get("containers", []):
            if isinstance(record, dict):
                records.append({**record, **({"submodules": runtime["submodules"]}
                                            if runtime.get("submodules") else {})})

    def lookup(name: str, podman_id: str) -> dict[str, Any]:
        for record in records:
            if record.get("name") == name or record.get("podman-id") in {podman_id, podman_id[:12]}:
                return record
        return {}

    rows = podman_json(
        [
            "podman",
            "ps",
            "-a",
            "--filter",
            f"label=sandbox-worktree.repo={repo}",
            *(["--filter", f"name=^{re.escape(only_name)}$"] if only_name else []),
            "--format",
            "json",
        ]
    )
    containers: list[dict[str, Any]] = []
    for row in rows:
        name = podman_row_name(row)
        if not name:
            continue
        inspected = podman_json(["podman", "inspect", name])
        detail = inspected[0] if inspected else row
        state = detail.get("State") if isinstance(detail.get("State"), dict) else {}
        podman_id = str(detail.get("Id") or detail.get("ID") or row.get("Id") or row.get("ID") or "")
        image_digest = (
            detail.get("ImageDigest")
            or detail.get("Image")
            or row.get("ImageDigest")
            or row.get("Image")
        )
        port_result = run(["podman", "port", name])
        mapped_ports: dict[str, int] = {}
        if port_result.returncode == 0:
            mapped_ports = parse_podman_ports(port_result.stdout)
        ssh_port = mapped_ports.get("22")
        vnc_port = mapped_ports.get("6080")
        retired_record = lookup(name, podman_id)
        web_ports = {
            web_port_record_key(index): (
                mapped_ports.get(str(port)) or retired_record.get(web_port_record_key(index)))
            for index, port in enumerate(WEB_CONTAINER_PORTS)
        }
        labels = row.get("Labels") if isinstance(row.get("Labels"), dict) else {}
        branch = (
            retired_record.get("branch")
            or retired_record.get("mother")
            or (labels.get("sandbox-worktree.mother") if isinstance(labels.get("sandbox-worktree.mother"), str) else None)
        )
        mother_tip = ref_tip(repo, branch) if branch else None
        dirty: dict[str, Any] = {
            "uncommitted": None,
            "unpushed": None,
            "relation": None,
            "reachable": False,
        }
        if ssh_port is not None:
            ssh_dirty = ssh_container_git_status(retired_record, ssh_port, branch, mother_tip)
            if ssh_dirty is not None:
                dirty = ssh_dirty
        submodule_states = []
        for item in retired_record.get("submodules", []):
            checked = None
            if ssh_port is not None and submodule_mother_matches(item):
                tip = ref_tip(Path(item["repo"]), item["branch"])
                if tip:
                    checked = ssh_container_git_status({**retired_record, **item}, ssh_port, item["branch"], tip)
            submodule_states.append({**item, "dirty": checked or {
                "uncommitted": None, "unpushed": None, "relation": None, "reachable": False,
            }})
        if submodule_states:
            dirty["submodules"] = submodule_states
        network_ip = retired_record.get("network-ip")
        if not isinstance(network_ip, str):
            try:
                network_ip = container_ip(detail)
            except SwtError:
                network_ip = None
        containers.append(
            {
                "name": name,
                "branch": branch,
                "podman-id": podman_id or None,
                "state": state.get("Status") or row.get("State") or row.get("Status"),
                "ssh-port": ssh_port,
                "vnc-port": vnc_port or retired_record.get("vnc-port"),
                "vnc-lan-port": (parse_podman_ports(port_result.stdout, lan_only=True).get("6080")
                                 if port_result.returncode == 0 else None),
                **web_ports,
                "display": retired_record.get("display"),
                "agent-template": retired_record.get("agent-template"),
                "agy": retired_record.get("agy"),
                "herdr-machine": retired_record.get("herdr-machine"),
                "headed-script": retired_record.get("headed-script"),
                "network-ip": network_ip,
                "image-digest": image_digest,
                "retired": bool(retired_record.get("retired", False)),
                "dirty": dirty,
                **({"submodules": submodule_states} if submodule_states else {}),
            }
        )
    return containers


def terminate_container_candidates(
    repo: Path,
    runtimes: list[tuple[Path, dict[str, Any]]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """终结候选跨对聚合 (并行母体); 每个候选带 _runtime-file 指回所属对的 runtime."""
    observed = podman_container_state(repo, [data for _, data in runtimes])
    by_name = {item["name"]: item for item in observed if item.get("name")}
    # 容器名 -> 所属 runtime 文件: active 记录优先, retired 残留 (旧版 switch 遗留,
    # 容器可能还在) 也指回所属对, 否则这类残留永远 terminate 不了
    file_by_name: dict[str, Path] = {}
    for path, data in runtimes:
        for record in data.get("containers", []):
            if isinstance(record, dict) and is_active_container(record) and record.get("name"):
                file_by_name.setdefault(str(record["name"]), path)
    for path, data in runtimes:
        for record in data.get("containers", []):
            # 仅限 podman 里仍存在的 retired 残留 (旧版 switch 遗留的 stopped 容器);
            # 已被删除的 retired 记录保持旧语义, 不凭空成为终结候选
            if (
                isinstance(record, dict)
                and not is_active_container(record)
                and record.get("name")
                and str(record["name"]) in by_name
            ):
                file_by_name.setdefault(str(record["name"]), path)
    candidates: list[dict[str, Any]] = []
    names = set(by_name) | set(file_by_name)
    for name in sorted(names):
        runtime_file = file_by_name.get(name)
        record: dict[str, Any] = {}
        if runtime_file is not None:
            data = next(data for path, data in runtimes if path == runtime_file)
            record = next(
                (item for item in data.get("containers", []) if isinstance(item, dict) and item.get("name") == name),
                {},
            )
        target = dict(record)
        target.update(by_name.get(name, {}))
        target["name"] = name
        target["_runtime-file"] = runtime_file
        if name not in by_name:
            target.setdefault("state", "missing")
            target["dirty"] = {
                "uncommitted": None,
                "unpushed": None,
                "relation": None,
                "reachable": False,
            }
        candidates.append(target)
    return candidates, observed


def is_active_container(item: Any) -> bool:
    return isinstance(item, dict) and not item.get("retired")


def terminate_dirty(dirty: dict[str, Any]) -> bool:
    if not dirty.get("reachable"):
        return True
    if dirty.get("uncommitted") is None or dirty.get("unpushed") is None:
        return True
    return bool(
        dirty.get("uncommitted", 0)
        or dirty.get("unpushed", 0)
        or dirty.get("relation") in {"ahead", "diverged"}
        or any(terminate_dirty(item.get("dirty", {})) for item in dirty.get("submodules", []))
    )


def dirty_explanation(dirty: dict[str, Any]) -> str:
    if not dirty.get("reachable"):
        return "unknown(SSH 不可达或容器已停, 视同脏)"
    return (
        f"uncommitted={dirty.get('uncommitted', 0)} "
        f"ahead={dirty.get('unpushed', 0)} "
        f"behind={dirty.get('behind', 0)} "
        f"relation={dirty.get('relation') or 'unknown'}"
        + "".join(f"; {item['path']}: {dirty_explanation(item['dirty'])}"
                  for item in dirty.get("submodules", []))
    )


def terminate_decision_fingerprint(
    repo: Path,
    runtime: dict[str, Any] | None,
    target: dict[str, Any],
) -> dict[str, Any]:
    branch, mother = runtime_mother(runtime)
    containers = runtime.get("containers", []) if isinstance(runtime, dict) else []
    if not isinstance(containers, list):
        containers = []
    fingerprint = decision_fingerprint_base(
        repo, branch or target.get("branch"), mother,
    )
    fingerprint.update({
        "containers": [
            {"name": item.get("name"), "podman-id": item.get("podman-id")}
            for item in containers
            if is_active_container(item)
        ],
        "image-digest": (runtime.get("image") or {}).get("digest") if isinstance(runtime, dict) and isinstance(runtime.get("image"), dict) else target.get("image-digest"),
        "network": runtime.get("network") if isinstance(runtime, dict) else None,
        "dirty": target.get("dirty", {}),
        "target-branch": branch or target.get("branch"),
    })
    return fingerprint


def terminate_state(
    repo: Path,
    records_root: Path,
    runtime_file: Path | None,
    runtime: dict[str, Any] | None,
    progress: str,
) -> None:
    containers = podman_container_state(repo, [data for _, data in load_repo_runtimes(records_root, repo)])
    print_state(
        build_state(
            repo,
            records_root,
            runtime_file,
            runtime,
            mother=_UNSET,
            containers=containers,
            daemon=_UNSET,
            image=_UNSET,
            network=_UNSET,
        ),
        progress,
    )


def append_audit_entry(records_root: Path, identity: str, entry: dict[str, Any]) -> Path:
    path = records_root / "runtime" / identity / "audit.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "a", encoding="utf-8") as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(canonical_json(entry) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    return path


def append_audit(
    records_root: Path,
    identity: str,
    target: dict[str, Any],
    decision_id: str,
) -> Path:
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "container": target.get("name"),
        "podman-id": target.get("podman-id"),
        "dirty": target.get("dirty"),
        "decision-id": decision_id,
    }
    return append_audit_entry(records_root, identity, entry)


def stop_pair_daemons(
    repo: Path,
    mother: Path | None,
    branch: str | None,
    runtime: dict[str, Any] | None,
) -> None:
    """收本对 daemon: per-mother 形态按母体目录匹配; 旧形态残留按主仓路径兑底
    (仅本对还处于旧形态时); 外加 runtime 记录的 pid. 不碰其他对的 daemon."""
    pids: set[int] = set()
    if mother is not None:
        pids.update(daemon_pids_for_serve_path(mother))
    if pair_is_legacy_form(repo, mother, branch):
        pids.update(daemon_pids_for_serve_path(repo.resolve()))
    recorded = runtime.get("daemon") if isinstance(runtime, dict) else None
    if isinstance(recorded, dict) and isinstance(recorded.get("pid"), int):
        pids.add(recorded["pid"])
    stop_daemon_pids(pids)
    remaining: set[int] = set(pids)
    if mother is not None:
        remaining.update(daemon_pids_for_serve_path(mother))
    if pair_is_legacy_form(repo, mother, branch):
        remaining.update(daemon_pids_for_serve_path(repo.resolve()))
    remaining = {pid for pid in remaining if process_alive(pid)}
    if remaining:
        raise SwtError(3, "PARTIAL", f"daemon 仍存活(pid={sorted(remaining)[0]}), 请先人工终止后重跑 terminate")


def remove_container_firewall(
    runtime: dict[str, Any] | None,
    target: dict[str, Any],
    has_siblings: bool,
    netns: str | None = None,
) -> None:
    container_ip = target.get("network-ip")
    if not isinstance(container_ip, str) or not container_ip:
        return
    script = Path(__file__).with_name("net-firewall.py")
    command = ["uv", "run", "python", str(script), "remove", "--container-ip", container_ip]
    if isinstance(netns, str) and netns:
        command.extend(["--netns", netns])
    else:
        # 没有目标容器的当前 SandboxKey 时, 不得退回 runtime 或全局 pasta 猜测.
        return
    result = run(command, timeout=30)
    if result.returncode == 0:
        return
    # 最后一个容器 rm 后 netns 可能随 pasta 一并消失, 此时规则也已随 netns 消失.
    if not has_siblings and "NETNS-UNREACHABLE" in result.stderr:
        return
    raise SwtError(3, "PARTIAL", f"nft remove 失败: {result.stderr.strip()}")


def ensure_herdr_machine(records_root: Path, identity: str, runtime: dict[str, Any],
                         runtime_file: Path, record: dict[str, Any]) -> None:
    """生命周期写入口. 先保存接线意图, CLI 失败保留容器和记录以便幂等重试."""
    machine = record.get("herdr-machine")
    if not isinstance(machine, dict):
        machine = herdr_machine.reservation(records_root, identity, record)
    record["herdr-machine"] = machine
    upsert_container_record(runtime, record, runtime_file)
    try:
        record["herdr-machine"] = herdr_machine.connect(machine, record)
    except (herdr_machine.MachineError, OSError) as exc:
        machine.update({"status": "failed", "reason": str(exc)})
        upsert_container_record(runtime, record, runtime_file)
        raise SwtError(3, "PARTIAL", f"容器保留, 添加宿主 Herdr machine 未完成: {exc}; "
                       "重跑同一 birth/resume, 不要另建容器") from exc
    upsert_container_record(runtime, record, runtime_file)
    print(f"[SWT] Herdr machine: {machine['label']} (宿主侧栏, {record['herdr-machine']['id']})")


def remove_container_credentials(target: dict[str, Any]) -> None:
    paths: set[Path] = set()
    private_key = target.get("ssh_private_key") or target.get("ssh-private-key")
    if isinstance(private_key, str) and private_key:
        key_path = Path(private_key)
        paths.update((key_path, Path(str(key_path) + ".pub")))
    password_file = target.get("password_file") or target.get("password-file")
    if isinstance(password_file, str) and password_file:
        paths.add(Path(password_file))
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            raise SwtError(3, "PARTIAL", f"凭证清理失败: {path}: {exc}") from exc


def terminate(args: argparse.Namespace, repo: Path) -> int:
    records_root = args.records_root.expanduser().resolve()
    runtimes = load_repo_runtimes(records_root, repo)
    candidates, observed = terminate_container_candidates(repo, runtimes)
    if args.branch:
        candidates = [item for item in candidates if item.get("branch") == args.branch]
        if not candidates:
            raise PreconditionError(f"母体 {args.branch} 没有可终结容器")
    if args.name:
        target = next((item for item in candidates if item.get("name") == args.name), None)
        if target is None:
            raise PreconditionError(f"容器不存在或不属于当前主仓的任何母体对: {args.name}")
    elif len(candidates) == 1:
        target = candidates[0]
    elif not candidates:
        raise PreconditionError("没有可终结容器")
    else:
        names = ", ".join(f"{item.get('name')}({item.get('branch')})" for item in candidates)
        raise PreconditionError(f"多个候选容器, 请使用 --name 指定; 候选: {names}")

    runtime_file = target.get("_runtime-file")
    runtime = load_runtime(runtime_file) if runtime_file is not None else None
    if runtime is None:
        raise PreconditionError("容器存在但 runtime 记录缺失, 不自动拆除未登记资源")
    target_name = str(target["name"])
    observed_names = {item.get("name") for item in observed}
    fingerprint = terminate_decision_fingerprint(repo, runtime, target)
    identity = runtime_file.stem
    dirty = terminate_dirty(target.get("dirty", {})) if target_name in {item.get("name") for item in observed} else False
    question = (
        f"容器 {target_name} 脏检查为 {dirty_explanation(target['dirty'])}; "
        "请确认容器内 agent 已停手后再强拆"
    )
    blocked, decision_id = handle_dirty_decision(
        records_root, identity, "terminate-dirty", fingerprint, dirty,
        args.force, question, ["--force"],
    )
    if blocked:
        terminate_state(repo, records_root, runtime_file, runtime, "[SWT] terminate: 等待用户决定")
        return 1

    if dirty and args.force:
        append_audit(records_root, identity, target, decision_id)

    runtime_records = [
        item for item in runtime.get("containers", [])
        if isinstance(item, dict) and item.get("name") != target_name
    ]
    has_siblings = bool(runtime_records)
    network = runtime.get("network") if isinstance(runtime.get("network"), dict) else {}
    sibling_netnses: set[str] = set()
    for sibling in runtime_records:
        sibling_name = sibling.get("name") if isinstance(sibling, dict) else None
        if not isinstance(sibling_name, str):
            continue
        sibling_netns = live_container_netns(sibling_name)
        if sibling_netns:
            sibling_netnses.add(sibling_netns)
    netns_candidates: set[str] = set(sibling_netnses)
    target_netns = live_container_netns(target_name) if target_name in observed_names else None
    if target_netns:
        netns_candidates.add(target_netns)
    remove_errors: list[str] = []
    for netns in sorted(netns_candidates):
        try:
            remove_container_firewall(runtime, target, has_siblings, netns)
        except SwtError as exc:
            if "NETNS-UNREACHABLE" not in exc.message:
                remove_errors.append(exc.message)
    if remove_errors:
        raise SwtError(3, "PARTIAL", f"nft remove 失败: {'; '.join(remove_errors)}")
    if target_name in observed_names:
        removed = run(["podman", "rm", "-f", "-v", target_name], timeout=30)
        if removed.returncode != 0:
            still_there = run(["podman", "inspect", target_name])
            if still_there.returncode == 0:
                raise SwtError(3, "PARTIAL", f"容器 {target_name} 删除失败: {removed.stderr.strip()}")
    if has_siblings:
        apply_sibling_networks(network, runtime_records, sibling_netnses)
    if not has_siblings:
        pair_branch, pair_mother = runtime_mother(runtime)
        stop_pair_daemons(repo, pair_mother, pair_branch, runtime)
        stop_git_bridge(runtime, records_root, identity)
        if isinstance(runtime.get("daemon"), dict):
            runtime["daemon"].pop("bridge", None)

    # ISSUE-08 (AC-008): 容器终结即注销其信箱 session, 防同名新容器错投旧信;
    # 信箱缺席/注销失败只告警, 不阻断 terminate.
    revoke_container_session(target.get("mailbox"))
    try:
        herdr_machine.disconnect(target.get("herdr-machine"))
    except (herdr_machine.MachineError, OSError) as exc:
        raise SwtError(3, "PARTIAL", f"容器已清理, Herdr machine 尚未移除: {exc}; 重跑同一 terminate") from exc
    remove_container_credentials(target)
    # 配置可能带仓库凭据, 终结时移除本容器的挂载快照 (保留其他容器的副本).
    maven_snapshot = records_root / "runtime" / identity / "maven" / target_name
    try:
        if maven_snapshot.exists():
            shutil.rmtree(maven_snapshot)
    except OSError as exc:
        raise SwtError(3, "PARTIAL", f"Maven 配置快照清理失败: {maven_snapshot}: {exc}") from exc
    runtime["containers"] = runtime_records
    change = runtime.get("network-change")
    if isinstance(change, dict) and change.get("container") == {"name": target_name, "id": target.get("podman-id")}:
        # 用户显式终结已删掉原目标, 该事务不应阻塞之后的新 birth 或绑定同名新 ID.
        # 保留审计, 不把终结说成网络恢复成功, 更不由网络模块自行调用 terminate.
        append_audit_entry(records_root, identity, {"timestamp": datetime.now(timezone.utc).isoformat(),
                                                   "action": "network-change-terminated", "change": change})
        runtime.pop("network-change")
    if has_siblings:
        runtime["stage"] = "born"
        if isinstance(runtime.get("network"), dict):
            runtime["network"]["table-present"] = True
    else:
        runtime["stage"] = "idle"
        runtime["daemon"] = None
        if isinstance(runtime.get("network"), dict):
            runtime["network"]["table-present"] = False
    atomic_write_json(runtime_file, runtime)
    mother = runtime.get("mother") if isinstance(runtime.get("mother"), dict) else {}
    mother_dir = mother.get("dir")
    progress = "[SWT] terminate: 已完成"
    if isinstance(mother_dir, str):
        progress += f"; 母体保留路径: {mother_dir}"
    terminate_state(repo, records_root, runtime_file, runtime, progress)
    return 0


def daemon_state(mother: Path | None, repo: Path, runtime: dict[str, Any] | None) -> dict[str, Any] | None:
    """单对 daemon 观测: 记录在先 (pid 存活即认); 无记录时按服务目录扫孤儿 —
    母体目录 (per-mother 形态) + 旧形态残留 (服务主仓路径, 仅本对处于旧形态时)."""
    recorded = runtime.get("daemon") if isinstance(runtime, dict) else None
    if not isinstance(recorded, dict):
        recorded = None
    branch, _ = runtime_mother(runtime)
    serve_candidates: set[str] = set()
    if mother is not None:
        serve_candidates.add(str(mother.resolve()))
    if runtime:
        serve_candidates.update(item["mother_dir"] for item in runtime.get("submodules", []))
    if pair_is_legacy_form(repo, mother, branch):
        serve_candidates.add(str(repo.resolve()))
    processes: list[tuple[int, str]] = []
    try:
        result = run(["pgrep", "-af", "git[ -]daemon"])
    except SwtEnvError:
        result = run(["ps", "-eo", "pid=,args="])
    if result.returncode == 0:
        for line in result.stdout.splitlines():
            fields = line.strip().split(None, 1)
            if not fields or not fields[0].isdigit():
                continue
            pid_value = int(fields[0])
            command = fields[1] if len(fields) > 1 else ""
            if pid_value == os.getpid() or "pgrep" in command:
                continue
            if daemon_export_paths(pid_value, command) & serve_candidates:
                processes.append((pid_value, command))
    pid = recorded.get("pid") if recorded else None
    alive = False
    if isinstance(pid, int):
        try:
            os.kill(pid, 0)
            alive = True
        except (OSError, ProcessLookupError):
            alive = False
    if recorded is None and processes:
        pid, command = processes[0]
        alive = True
    if recorded is None and not processes:
        return None
    addr = recorded.get("addr") if recorded else None
    port = recorded.get("port") if recorded else None
    base_path = recorded.get("base-path") if recorded else None
    if recorded is None and processes:
        command = processes[0][1]
        if addr is None:
            match = re.search(r"(?:--listen(?:=|\s+))([^\s]+)", command)
            addr = match.group(1) if match else "0.0.0.0"
        if port is None:
            match = re.search(r"(?:--port(?:=|\s+))(\d+)", command)
            port = int(match.group(1)) if match else None
        match = re.search(r"(?:--base-path(?:=|\s+))([^\s]+)", command)
        base_path = match.group(1).strip("'\"") if match else str(repo.parent.resolve())
    result = {"addr": addr, "port": port, "orphan": not alive or recorded is None}
    if recorded is not None:
        result.update({"pid": pid, "base-path": base_path})
        bridge = recorded.get("bridge")
        if isinstance(bridge, dict):
            result["bridge"] = {
                "pid": bridge.get("pid"),
                "socket": bridge.get("socket"),
                "alive": process_alive(bridge.get("pid")),
            }
    return result


def resume_decision_fingerprint(
    repo: Path,
    runtime: dict[str, Any],
    observed: list[dict[str, Any]],
    target: dict[str, Any],
    network_ready: bool,
) -> dict[str, Any]:
    branch, mother = runtime_mother(runtime)
    fingerprint = decision_fingerprint_base(repo, branch, mother)
    if runtime.get("submodules"):
        fingerprint["submodules"] = submodule_fingerprint(runtime["submodules"])
    fingerprint.update({
        "config-swt-form": pair_config_matches(repo, mother, branch),
        "containers": [
            {
                "name": item.get("name"),
                "podman-id": item.get("podman-id"),
                "state": item.get("state"),
                "retired": bool(item.get("retired")),
            }
            for item in observed
            if not item.get("retired")
        ],
        "target": {
            "name": target.get("name"),
            "podman-id": target.get("podman-id"),
            "state": target.get("state"),
        },
        "network-ready": network_ready,
        "network": runtime.get("network"),
    })
    return fingerprint


def resume_container_candidates(
    runtime: dict[str, Any],
    observed: list[dict[str, Any]],
    name: str | None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    records = runtime.get("containers", [])
    if not isinstance(records, list):
        records = []
    observed_by_name = {item.get("name"): item for item in observed if item.get("name")}
    candidates: list[dict[str, Any]] = []
    for record in records:
        if not isinstance(record, dict) or not record.get("name"):
            continue
        item = dict(record)
        item.update(observed_by_name.get(record["name"], {}))
        item["name"] = record["name"]
        candidates.append(item)
    if name:
        target = next((item for item in candidates if item.get("name") == name), None)
        if target is None:
            raise PreconditionError(f"容器不存在或不属于当前 runtime: {name}")
        return target, candidates
    active = [item for item in candidates if not item.get("retired")]
    if len(active) == 1:
        return active[0], candidates
    if len(active) > 1:
        names = ", ".join(str(item.get("name")) for item in active)
        raise PreconditionError(f"当前母体有多个可恢复容器, 请使用 --name; 候选: {names}")
    if len(candidates) == 1:
        return candidates[0], candidates
    raise PreconditionError("当前母体没有可恢复容器")


def ensure_display_after_resume(
    runtime: dict[str, Any],
    runtime_file: Path,
    record: dict[str, Any],
) -> str:
    """resume 显示栈重拉 (D040, 与防火墙重注入同位置) + status 级秒级检查
    (D041). 失败降级: 更新 STATE 显示栈状态并汇报注明, 不阻断终端工作.
    返回: ok / degraded / absent."""
    name = str(record.get("name"))
    record["vnc-port"], record["vnc-lan-port"] = container_vnc_ports(name)
    if not container_has_swt_vnc(name):
        record["display"] = "absent"
        upsert_container_record(runtime, record, runtime_file)
        print("[SWT] 显示栈: 容器镜像未内置 swt-vnc, 跳过 (absent)")
        return "absent"
    started, start_output = start_display_stack(name)
    ok = started
    detail = start_output
    if ok:
        ok, detail = display_stack_status(name)
    if ok:
        record["display"] = "ok"
        upsert_container_record(runtime, record, runtime_file)
        return "ok"
    record["display"] = "degraded"
    upsert_container_record(runtime, record, runtime_file)
    print(f"[SWT] 显示栈降级 (重拉/状态检查未过: {detail[-160:]}); 终端工作不受影响", file=sys.stderr)
    return "degraded"


def resume_daemon_stale(daemon: dict[str, Any] | None, runtime: dict[str, Any]) -> bool:
    recorded = runtime.get("daemon")
    if not isinstance(recorded, dict) or not process_alive(recorded.get("pid")):
        return True
    return daemon is None or bool(daemon.get("orphan"))


def git_bridge_ready(runtime: dict[str, Any]) -> bool:
    daemon = runtime.get("daemon")
    bridge = daemon.get("bridge") if isinstance(daemon, dict) else None
    if not isinstance(bridge, dict) or not process_alive(bridge.get("pid")):
        return False
    socket_value = bridge.get("socket")
    return isinstance(socket_value, str) and Path(socket_value).exists()


def resume_git_ready(record: dict[str, Any], remote: str) -> bool:
    """git 通道就绪 (P0-1/P1-4): 记录 remote 已是固定桥地址, 容器内 origin 实际指向它,
    且经桥 ls-remote 通. 旧形态 remote (host.containers.internal:端口) 一律判未就绪,
    由恢复路径收敛."""
    if record.get("remote") != remote:
        return False
    key_value = record.get("ssh_private_key") or record.get("ssh-private-key")
    port = record.get("ssh-port")
    if not isinstance(key_value, str) or not isinstance(port, int) or not Path(key_value).is_file():
        return False
    clone_dir = record.get("clone_dir") or record.get("clone-dir") or f"/home/bolo/Workspace/{record.get('branch')}"
    probe = ssh_command(
        Path(key_value), port,
        submodule_clone_guard(record, str(clone_dir))
        + f"git -C {shlex.quote(str(clone_dir))} remote get-url origin && git ls-remote {shlex.quote(remote)}",
        timeout=8,
    )
    if probe.returncode != 0:
        return False
    first_line = probe.stdout.splitlines()[0].strip() if probe.stdout.splitlines() else ""
    return first_line == remote


def resume_network_status(runtime: dict[str, Any], target: dict[str, Any]) -> tuple[bool, str]:
    network = runtime.get("network")
    container_name = target.get("name")
    container_ip_value = target.get("network-ip")
    if (
        not isinstance(network, dict)
        or not isinstance(container_name, str)
        or not isinstance(container_ip_value, str)
    ):
        return False, ""
    inspected = run(["podman", "inspect", container_name])
    if inspected.returncode != 0:
        return False, ""
    try:
        rows = json.loads(inspected.stdout)
    except json.JSONDecodeError:
        return False, ""
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return False, ""
    detail = rows[0]
    state = detail.get("State") if isinstance(detail.get("State"), dict) else {}
    if state.get("Status") != "running":
        return False, ""
    netns = pasta_netns(detail)
    if not netns:
        return False, ""
    script = Path(__file__).with_name("net-firewall.py")
    result = run(["uv", "run", "python", str(script), "show", "--netns", netns], timeout=10)
    return result.returncode == 0 and f"ip saddr {container_ip_value} " in result.stdout, result.stdout


def resume_ready(target: dict[str, Any], daemon_ready: bool, network_ready: bool, git_ready: bool) -> bool:
    return target.get("state") == "running" and daemon_ready and network_ready and git_ready


def locate_pair_runtime(
    records_root: Path,
    repo: Path,
    *,
    branch: str | None = None,
    container: str | None = None,
) -> tuple[Path, dict[str, Any]] | None:
    """按 --branch/--name 定位对 runtime; 都缺省时要求唯一记录对, 多对时点名消歧."""
    runtimes = load_repo_runtimes(records_root, repo)
    if branch:
        for path, data in runtimes:
            pair_branch, _ = runtime_mother(data)
            if pair_branch == branch:
                return path, data
        return None
    if container:
        for path, data in runtimes:
            for record in data.get("containers", []):
                if isinstance(record, dict) and record.get("name") == container:
                    return path, data
        return None
    if len(runtimes) == 1:
        return runtimes[0]
    if len(runtimes) > 1:
        names = ", ".join(str(runtime_mother(data)[0]) for _, data in runtimes)
        raise PreconditionError(f"本主仓有多对记录, 请用 --branch/--name 定位; 已知母体分支: {names}")
    return None


def collect_resume_daemons(
    repo: Path,
    mother: Path | None,
    branch: str | None,
    runtime: dict[str, Any],
) -> list[int]:
    """resume 收本对残留 daemon: 母体目录匹配 + 旧形态主仓路径兑底 + 记录 pid."""
    pids: set[int] = set()
    if mother is not None:
        pids.update(daemon_pids_for_serve_path(mother))
    if pair_is_legacy_form(repo, mother, branch):
        pids.update(daemon_pids_for_serve_path(repo.resolve()))
    recorded = runtime.get("daemon")
    if isinstance(recorded, dict) and isinstance(recorded.get("pid"), int):
        pids.add(recorded["pid"])
    killed: list[int] = []
    for pid in sorted(pids):
        if pid == os.getpid() or not process_alive(pid):
            continue
        killed.append(pid)
    stop_daemon_pids(pids)
    remaining: set[int] = set()
    if mother is not None:
        remaining.update(daemon_pids_for_serve_path(mother))
    if pair_is_legacy_form(repo, mother, branch):
        remaining.update(daemon_pids_for_serve_path(repo.resolve()))
    remaining = {pid for pid in remaining if process_alive(pid)}
    if remaining:
        raise SwtError(3, "PARTIAL", f"resume 收 daemon 失败(pid={sorted(remaining)[0]}), 请人工终止后重跑")
    return killed


def resume_probe(record: dict[str, Any], remote: str) -> None:
    """resume 的 git 校验 (P0-1): 固定 remote 经容器转发器 + host 桥到 daemon, 全程实测."""
    key_value = record.get("ssh_private_key") or record.get("ssh-private-key")
    port = record.get("ssh-port")
    if not isinstance(key_value, str) or not isinstance(port, int):
        raise SwtError(3, "PARTIAL", "resume 缺少 SSH runtime 记录, 无法校验就绪")
    key = Path(key_value)
    if not key.is_file():
        raise SwtError(3, "PARTIAL", f"resume SSH 私钥不存在: {key}")
    wait_for_ssh(key, port)
    probe = ssh_command(key, port, f"git ls-remote {shlex.quote(remote)}", timeout=10)
    if probe.returncode != 0:
        raise SwtError(3, "PARTIAL", f"git 桥 probe 失败: {probe.stderr.strip()}")
    clone_dir = record.get("clone_dir") or record.get("clone-dir") or f"/home/bolo/Workspace/{record.get('branch')}"
    set_remote = ssh_command(
        key, port,
        submodule_clone_guard(record, str(clone_dir))
        + f"git -C {shlex.quote(str(clone_dir))} remote set-url origin {shlex.quote(remote)}",
        timeout=10,
    )
    if set_remote.returncode != 0:
        raise SwtError(3, "PARTIAL", f"容器 remote 更新失败 ({clone_dir}), 检出/分支与记录不符或无法修改, 已保留现场: {set_remote.stderr.strip()}")
    fetched = ssh_command(
        key, port,
        f"git -C {shlex.quote(str(clone_dir))} fetch --quiet origin",
        timeout=20,
    )
    if fetched.returncode != 0:
        raise SwtError(3, "PARTIAL", f"容器 git fetch probe 失败: {fetched.stderr.strip()}")
    record["remote"] = remote


def resume(args: argparse.Namespace, repo: Path) -> int:
    records_root = args.records_root.expanduser().resolve()
    located = locate_pair_runtime(records_root, repo, branch=args.branch, container=args.name)
    if located is None:
        raise PreconditionError("没有 runtime 记录, 请先使用 birth")
    runtime_file, runtime = located
    try:
        network_maintenance.require_no_pending(runtime)
    except network_maintenance.NetworkError as exc:
        raise PreconditionError(str(exc)) from exc
    branch, mother_dir = runtime_mother(runtime)
    submodules = runtime.get("submodules", [])
    for item in submodules:
        if not submodule_mother_matches(item):
            raise PreconditionError(f"子模块母体/分支与创建记录不同: {item['mother_dir']}")
        validate_submodule_config(item)
    if not branch:
        raise PreconditionError("runtime 缺少授权母体分支, 请先人工恢复或 terminate")
    if mother_dir is None:
        raise PreconditionError("runtime 缺少母体目录, 请先人工恢复或 terminate")
    identity = runtime_file.stem
    template_meta = runtime.get("agent-template")
    if template_meta and template_meta.get("status") != "verified":
        raise PreconditionError("新模板初始化未完成, resume 不重装; 请用同一 birth 补完")
    if template_meta:
        if legacy_pair_branches(repo):
            raise PreconditionError("新模板 resume 不迁移主仓旧形态, 请用户另行决定")
        template_call(agent_templates.target, runtime, args.name or template_meta["container"])

    observed = podman_container_state(repo, [data for _, data in load_repo_runtimes(records_root, repo)],
                                      only_name=template_meta["container"] if template_meta else None)
    target, candidates = resume_container_candidates(runtime, observed, args.name)
    if target.get("retired"):
        raise PreconditionError(
            f"容器 {target.get('name')} 已 retired, resume 被拒绝; 唯一出路是 terminate"
        )
    # P1-2: pasta --config-net 复制宿主换网络前的接口名/地址, 失配时告警提示重建 (不强制)
    if target.get("name"):
        inspected = run(["podman", "inspect", str(target["name"])])
        try:
            rows = json.loads(inspected.stdout) if inspected.returncode == 0 else []
        except json.JSONDecodeError:
            rows = []
        if rows and isinstance(rows[0], dict):
            mismatch = pasta_network_mismatch(rows[0])
            if mismatch:
                print(
                    f"[SWT] 告警: pasta 网络配置与宿主失配 ({mismatch}); "
                    "建议 terminate 后重新 birth (当前不强制)",
                    file=sys.stderr,
                )
    daemon_observed = daemon_state(mother_dir, repo, runtime)
    daemon_ready = (
        not resume_daemon_stale(daemon_observed, runtime)
        and git_bridge_ready(runtime)
        and pair_config_matches(repo, mother_dir, branch)
        and all(pair_config_matches(Path(item["repo"]), Path(item["mother_dir"]), item["branch"])
                for item in submodules)
    )
    network_ready, _network_output = resume_network_status(runtime, target)
    pair_remote = fixed_git_remote(mother_dir, daemon_base_path(mother_dir, submodules), git_dir=bool(submodules))
    git_ready = (resume_git_ready(target, pair_remote)
                 and all(resume_git_ready({**target, **item}, item["remote"]) for item in submodules)) if (
        target.get("state") == "running" and daemon_ready and network_ready
    ) else False
    active_observed = [item for item in candidates if not item.get("retired")]
    fingerprint = resume_decision_fingerprint(
        repo, runtime, active_observed, target, network_ready,
    )
    identity = runtime_file.stem
    recoverable = not resume_ready(target, daemon_ready, network_ready, git_ready)
    if not recoverable:
        if template_meta:
            template_call(agent_templates.operate, runtime, str(target["name"]), install=False, partial=True)
        runtime.pop("resume", None)
        runtime["stage"] = "born"
        atomic_write_json(runtime_file, runtime)
        display_status = ensure_display_after_resume(runtime, runtime_file, target)
        host_display_status = ensure_host_display(runtime, runtime_file, target)
        ensure_herdr_machine(records_root, identity, runtime, runtime_file, target)
        print_delivery_lines(
            "resume: 已就绪, 什么都没有需要恢复",
            target.get("ssh-port"), target.get("vnc-port"), display_status,
            Path(target["ssh_private_key"]) if target.get("ssh_private_key") else None,
            read_confirmed_lan_address(records_root),
            host_display_status,
            target.get("web-port"),
            headed_script=target.get("headed-script"),
            vnc_lan_port=target.get("vnc-lan-port"),
        )
        # STATE 用刚写盘的 runtime 容器记录 (含本分支刚更新的 display),
        # 不用函数头取的 observed 快照 — 那是显示栈检查前的旧值, 会与交付行自相矛盾
        print_state(
            build_state(repo, records_root, runtime_file, runtime, mother=_UNSET, containers=runtime["containers"],
                        daemon=daemon_observed, image=_UNSET, network=_UNSET),
            "[SWT] resume: 已就绪, 什么都没有需要恢复",
        )
        return 0

    resume_record = runtime.get("resume")
    answered = (
        isinstance(resume_record, dict)
        and resume_record.get("answered") is True
        and canonical_json(resume_record.get("fingerprint")) == canonical_json(fingerprint)
    )
    receipt = matching_receipt(records_root, identity, "resume", fingerprint)
    receipt_payload = json.loads(receipt.read_text(encoding="utf-8")) if receipt is not None else None
    stale = bool(receipt_files(records_root, identity, "resume") and receipt is None)
    if stale:
        expire_receipts(records_root, identity, "resume", fingerprint)
        receipt = None
        answered = False
    pending = decision_pending(
        records_root,
        identity,
        "resume",
        fingerprint,
        answered or (args.confirm and receipt is not None),
        "检测到可恢复对象, 将收 stale daemon/迁移旧形态配置/start 容器/重拉 daemon/nft --merge/SSH 与 git fetch 校验",
        "恢复前提已变化, 请重新确认",
        ["--confirm"],
        stale,
    )
    if pending:
        pending_kind, pending_question, pending_options = pending
        receipt = matching_receipt(records_root, identity, pending_kind, fingerprint)
        if receipt is None:
            receipt = create_receipt(
                records_root, identity, pending_kind, fingerprint, pending_options,
            )
        print(decision_line(receipt, pending_kind, pending_question, pending_options))
        print_state(
            build_state(repo, records_root, runtime_file, runtime, mother=_UNSET, containers=observed,
                        daemon=daemon_observed, image=_UNSET, network=_UNSET),
            "[SWT] resume: 等待用户决定",
        )
        return 1
    if receipt is not None:
        runtime["resume"] = {
            "answered": True,
            "decision-id": receipt_payload["id"] if receipt_payload else None,
            "fingerprint": fingerprint,
        }
        atomic_write_json(runtime_file, runtime)

    target_name = str(target.get("name"))
    record = next(
        (item for item in runtime.get("containers", [])
         if isinstance(item, dict) and item.get("name") == target_name),
        None,
    )
    if record is None:
        raise PreconditionError(f"容器 {target_name} 缺少 runtime 记录")
    runtime["stage"] = "resume-start"
    atomic_write_json(runtime_file, runtime)
    killed: list[int] = []
    stale_daemon_pid = (
        runtime.get("daemon", {}).get("pid")
        if isinstance(runtime.get("daemon"), dict) and resume_daemon_stale(daemon_observed, runtime)
        else None
    )
    try:
        killed = collect_resume_daemons(repo, mother_dir, branch, runtime)
        # 并行母体迁移自愈 (幂等): 主仓级 hideRefs 残留 → receive 迁入母体 config.worktree,
        # uploadpack 丢弃; 并重摆 per-mother daemon; 本对 daemon 由下方标准恢复流程重拉.
        if not template_meta:
            migrate_legacy_pairs(repo, records_root, skip_daemon_for=mother_dir)
        elif legacy_pair_branches(repo):
            raise PreconditionError("新模板 resume 不迁移主仓旧形态, 请另行决定")
        # 补齐所有登记仓的写面保护, 同时清掉遗留的读面隐藏.
        configure_submodules(submodules)
        configure_repo(repo, mother_dir, branch)
        runtime["config"] = {"swt-form": True}
        atomic_write_json(runtime_file, runtime)
        stop_git_bridge(runtime, records_root, identity)
        detail = inspect_container(target_name)
        state = detail.get("State") if isinstance(detail.get("State"), dict) else {}
        if state.get("Status") != "running":
            started = run(["podman", "start", target_name], timeout=30)
            if started.returncode != 0:
                raise SwtError(3, "PARTIAL", f"resume container-start {target_name}: {started.stderr.strip()}")
        detail = inspect_container(target_name)
        record.update({
            "podman-id": detail.get("Id"), "state": "running",
            "network-ip": container_ip(detail), "retired": False,
        })
        runtime["stage"] = "resume-container-started"
        upsert_container_record(runtime, record, runtime_file)

        daemon = start_daemon(mother_dir, submodules) if submodules else start_daemon(mother_dir)
        daemon_record = {
            "pid": daemon.process.pid, "addr": daemon.address, "port": daemon.port,
            "base-path": str(daemon.base_path), "orphan": False,
        }
        daemon_record["bridge"] = start_git_bridge(records_root, identity, daemon.port)
        runtime["daemon"] = daemon_record
        runtime["stage"] = "resume-daemon"
        atomic_write_json(runtime_file, runtime)

        netns = pasta_netns(detail)
        if not netns:
            raise SwtError(3, "PARTIAL", "resume 的 inspect 没有 SandboxKey")
        network = runtime.get("network") if isinstance(runtime.get("network"), dict) else {}
        gateway = container_gateway(target_name)
        route_gateway = container_route_gateway(detail)
        network.update({"gateway": gateway, "route-gateway": route_gateway, "netns": netns})
        plan = network_plan_from_record(network, record, netns)
        if plan is None:
            raise SwtError(3, "PARTIAL", "resume 缺少网络参数, 无法 fail-closed 注入")
        runtime["network"] = apply_network(plan, allow_reasons=network.get("allow-reasons"))
        runtime["network"].update({"container-ip": record["network-ip"], "netns": netns})
        active_records = [
            item for item in runtime.get("containers", [])
            if isinstance(item, dict) and not item.get("retired") and item.get("name") != target_name
        ]
        if not template_meta:
            apply_sibling_networks(runtime["network"], active_records, {netns})
        runtime["stage"] = "resume-network"
        atomic_write_json(runtime_file, runtime)

        ensure_display_after_resume(runtime, runtime_file, record)
        ensure_host_display(runtime, runtime_file, record)
        # auth.json 重注入 (D046): 幂等, 顺带让换 key 在 resume 后生效
        if template_meta:
            template_call(agent_templates.operate, runtime, target_name, install=False, partial=True)
        else:
            inject_auth_json(target_name)
        ensure_container_git_forward(target_name)

        record["remote"] = pair_remote
        record["ssh-port"] = container_ssh_port(target_name)
        resume_probe(record, record["remote"])
        for item in submodules:
            resume_probe({**record, **item}, item["remote"])
        ensure_herdr_machine(records_root, identity, runtime, runtime_file, record)
        runtime["stage"] = "born"
        runtime.pop("resume", None)
        runtime["network"]["table-present"] = True
        atomic_write_json(runtime_file, runtime)
        if killed or isinstance(stale_daemon_pid, int):
            append_audit_entry(records_root, identity, {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "action": "resume", "killed-daemons": killed,
                "stale-daemon": stale_daemon_pid,
            })
    except SwtError:
        runtime["partial-error"] = "resume 执行失败"
        atomic_write_json(runtime_file, runtime)
        raise
    except (OSError, subprocess.TimeoutExpired) as exc:
        runtime["partial-error"] = str(exc)
        atomic_write_json(runtime_file, runtime)
        raise SwtError(3, "PARTIAL", f"resume 中途失败: {exc}") from exc

    observed = podman_container_state(repo, [data for _, data in load_repo_runtimes(records_root, repo)],
                                      only_name=template_meta["container"] if template_meta else None)
    print_delivery_lines(
        "resume: 已完成 fail-closed 恢复",
        record.get("ssh-port"), record.get("vnc-port"), record.get("display"),
        Path(record["ssh_private_key"]) if record.get("ssh_private_key") else None,
        read_confirmed_lan_address(records_root),
        record.get("host-display"),
        record.get("web-port"),
        headed_script=record.get("headed-script"),
        vnc_lan_port=record.get("vnc-lan-port"),
    )
    print_state(
        build_state(repo, records_root, runtime_file, runtime, mother=_UNSET, containers=observed,
                    daemon=daemon_record, image=_UNSET, network=_UNSET),
        "[SWT] resume: 已完成 fail-closed 恢复",
    )
    return 0


def network_state(runtime: dict[str, Any] | None) -> dict[str, Any] | None:
    network = runtime.get("network") if isinstance(runtime, dict) else None
    if not isinstance(network, dict):
        return None
    script = Path(__file__).with_name("net-firewall.py")
    command = ["uv", "run", "python", str(script), "show"]
    meta = runtime.get("agent-template") if isinstance(runtime, dict) else None
    table_present = False
    if isinstance(meta, dict):
        # 新模板只查询绑定目标的当前命名空间, 不用全机默认位置误报.
        try:
            _record, detail, _cid = agent_templates.target(runtime, str(meta["container"]))
            netns = container_netns(detail)
            if detail.get("State", {}).get("Status") == "running" and netns:
                table_present = run([*command, "--netns", netns]).returncode == 0
        except (TemplateError, KeyError):
            pass
    else:
        table_present = run(command).returncode == 0
    return {
        "mode": network.get("mode"),
        "table-present": table_present,
        "auto-allow": network.get("auto-allow"),
        "auto-dns": network.get("auto-dns"),
    }


def latest_build_digest(records_root: Path, repo: Path) -> str | None:
    builds = records_root / resolve_project_slug(repo) / "builds"
    if not builds.is_dir():
        return None
    for build in sorted((path for path in builds.iterdir() if path.is_dir()), key=lambda path: path.name, reverse=True):
        manifest = build / "build.json"
        try:
            value = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        digest = value.get("digest") if isinstance(value, dict) else None
        if isinstance(digest, str) and digest:
            return digest
    return None


def image_state(records_root: Path, repo: Path, runtime: dict[str, Any] | None, containers: list[dict[str, Any]]) -> dict[str, Any] | None:
    image = runtime.get("image") if isinstance(runtime, dict) else None
    if not isinstance(image, dict):
        image = {}
    digest = image.get("digest") or next(
        (item.get("image-digest") for item in containers if item.get("image-digest")),
        None,
    )
    ref = image.get("ref")
    latest = latest_build_digest(records_root, repo)
    if digest is None and ref is None and latest is None:
        return None
    return {
        "ref": ref,
        "digest": digest,
        "verdict": image.get("verdict"),
        "newer-available": bool(latest and digest and latest != digest),
    }


def mothers_states(
    repo: Path,
    records_root: Path,
    primary: str | None = None,
) -> list[dict[str, Any]]:
    """mothers[] 数组: 每对一枚 (branch/dir/daemon/containers/...), 遵守只加不改名."""
    entries: list[dict[str, Any]] = []
    for path in repo_runtime_files(records_root, repo):
        data = load_runtime_tolerant(path) or {}
        branch, mother_dir = runtime_mother(data)
        mother_state = mother_state_from_runtime(repo, data)
        worktree_dirty = bool(mother_state["exists"] and mother_state.get("worktree-dirty"))
        pair_containers = [
            {"name": item.get("name"), "state": item.get("state"), "retired": bool(item.get("retired")),
             "herdr-machine": item.get("herdr-machine")}
            for item in data.get("containers", [])
            if isinstance(item, dict)
        ]
        entries.append({
            "identity": path.stem,
            "branch": branch,
            "dir": str(mother_dir) if mother_dir else None,
            "exists": mother_state["exists"],
            "worktree-dirty": worktree_dirty,
            "runtime-stale": mother_state.get("runtime-stale", False),
            "stage": data.get("stage"),
            "host-session-id": data.get("host-session-id"),
            "config": {"swt-form": pair_config_matches(repo, mother_dir, branch)},
            "daemon": daemon_state(mother_dir, repo, data),
            "containers": pair_containers,
            "primary": path.stem == primary,
            **({"submodules": [{**item,
                **mother_state_from_runtime(Path(item["repo"]), {"mother": {
                    "branch": item["branch"], "dir": item["mother_dir"],
                }}),
                "config": {"swt-form": pair_config_matches(Path(item["repo"]), Path(item["mother_dir"]), item["branch"])},
            } for item in data["submodules"]]} if data.get("submodules") else {}),
        })
    return entries


def pick_primary_runtime(
    runtimes: list[tuple[Path, dict[str, Any]]],
    containers: list[dict[str, Any]],
) -> tuple[Path, dict[str, Any]] | None:
    """顶层兼容字段的选取: 有运行中容器的对优先, 否则最近改动的 runtime."""
    running_names = {item.get("name") for item in containers if item.get("state") == "running"}
    for path, data in runtimes:
        for record in data.get("containers", []):
            if isinstance(record, dict) and not record.get("retired") and record.get("name") in running_names:
                return path, data
    if runtimes:
        return max(runtimes, key=lambda item: item[0].stat().st_mtime)
    return None


def build_state(
    repo: Path,
    records_root: Path,
    runtime_file: Path | None,
    runtime: dict[str, Any] | None,
    *,
    mother: dict[str, Any] | object,
    containers: list[dict[str, Any]] | object,
    daemon: dict[str, Any] | None | object,
    image: dict[str, Any] | None | object,
    network: dict[str, Any] | None | object,
) -> dict[str, Any]:
    """STATE (schema 2): 顶层字段 = 主对 (兼容旧消费方, 只加不改名);
    mothers[] = 全部对切片."""
    primary_branch, primary_mother = runtime_mother(runtime)
    observed_mother = mother_state_from_runtime(repo, runtime) if mother is _UNSET else mother
    observed_containers = (
        podman_container_state(repo, [data for _, data in load_repo_runtimes(records_root, repo)])
        if containers is _UNSET else containers
    )
    observed_daemon = daemon_state(primary_mother, repo, runtime) if daemon is _UNSET else daemon
    observed_image = image_state(records_root, repo, runtime, observed_containers) if image is _UNSET else image
    observed_network = network_state(runtime) if network is _UNSET else network
    state = empty_state(repo)
    state["mother"] = observed_mother
    state["config"]["swt-form"] = pair_config_matches(repo, primary_mother, primary_branch)
    state["containers"] = observed_containers
    state["daemon"] = observed_daemon
    state["image"] = observed_image
    state["network"] = observed_network
    runtime_display = (runtime or {}).get("display") if runtime else None
    state["display"] = runtime_display if isinstance(runtime_display, dict) else None
    if runtime:
        state["stage"] = runtime.get("stage")
        state["agent-template"] = runtime.get("agent-template")
        state["host-session-id"] = runtime.get("host-session-id")
        if runtime.get("submodules"):
            state["submodules"] = runtime["submodules"]
    state["mothers"] = mothers_states(
        repo, records_root, primary=runtime_file.stem if runtime_file else None,
    )
    return state


def status(args: argparse.Namespace, repo: Path) -> int:
    require_command("podman")
    records_root = args.records_root.expanduser().resolve()
    runtimes = load_repo_runtimes(records_root, repo)
    containers = podman_container_state(repo, [data for _, data in runtimes])
    primary = pick_primary_runtime(runtimes, containers)
    if primary is not None:
        primary_file, primary_runtime = primary
        state = build_state(
            repo,
            records_root,
            primary_file,
            primary_runtime,
            mother=_UNSET,
            containers=containers,
            daemon=_UNSET,
            image=_UNSET,
            network=_UNSET,
        )
    else:
        state = build_state(
            repo,
            records_root,
            None,
            None,
            mother=_UNSET,
            containers=containers,
            daemon=None,
            image=None,
            network=None,
        )
    if not state["mother"]["exists"] and not runtimes and not state["containers"]:
        print_state(state, "[SWT] status: 什么都没有")
    else:
        print_state(state, "[SWT] status: 已完成只读盘点")
    print_status_web_lines(containers, read_confirmed_lan_address(records_root))
    print_status_headed_lines(containers, read_confirmed_lan_address(records_root))
    return 0


def display_check(args: argparse.Namespace, repo: Path | None) -> int:
    """诊断子命令 (D041): 对容器跑显示栈全量通道检查 (独立模块).
    退出码: 0 全过 / 1 有检查未过 / 2 传输层失败 — 诊断语义, 非 DECIDE.
    不改 runtime 状态, 不持锁."""
    name = args.name
    if not name:
        if repo is None:
            raise PreconditionError("display-check 需要 --name 或可推导主仓的 --repo/cwd")
        records_root = args.records_root.expanduser().resolve()
        active: list[dict[str, Any]] = []
        for _path, data in load_repo_runtimes(records_root, repo):
            active.extend(
                item for item in data.get("containers", [])
                if isinstance(item, dict) and item.get("name") and not item.get("retired")
            )
        if not active:
            raise PreconditionError("没有活动容器, 请用 --name 指定容器或先 birth")
        if len(active) > 1:
            names = ", ".join(str(item["name"]) for item in active)
            raise PreconditionError(f"有多个容器, 请使用 --name; 候选: {names}")
        name = str(active[0]["name"])
    if not container_has_swt_vnc(name):
        print("[SWT] display-check: 容器镜像未内置 swt-vnc (absent), 无通道可检查")
        return 1
    evidence = args.evidence_dir
    if evidence:
        evidence_arg = ["--evidence-dir", str(evidence)]
    else:
        evidence_arg = []
    result = run(
        ["uv", "run", "python", str(DISPLAY_SCRIPT), "verify", "--name", name, *evidence_arg],
        timeout=900,
    )
    if result.stdout:
        sys.stdout.write(result.stdout)
    if result.stderr:
        sys.stderr.write(result.stderr)
    return result.returncode


def scan_all_runtime_records(records_root: Path) -> tuple[list[dict[str, Any]], list[tuple[Path, str]]]:
    """跨仓读入全部 runtime (list 用): 返回 (可解析列表, 不可解析文件 (路径, 原文) 列表).

    损坏文件不抛错 (D006): record-state 需区分 corrupt (文件在但不可解析)
    与 missing (无文件); 原文仅供按容器名归属 corrupt 判断 (引号 JSON 串匹配,
    评审 C — 裸子串会把 swt-a 误配给提到 swt-a-old 的文件)."""
    runtimes: list[dict[str, Any]] = []
    corrupt_files: list[tuple[Path, str]] = []
    directory = records_root / "runtime"
    if directory.is_dir() and not os.access(directory, os.R_OK | os.X_OK):
        # 评审 D: pathlib.glob 会吞 PermissionError (不可读被静默当空清单),
        # 不可读必须显式报 ENV (0/4 契约, 不落全局 FAIL=2)
        raise SwtEnvError(f"records-root 的 runtime 目录不可读: {directory}")
    for path in runtime_json_files(records_root):
        data = load_runtime_tolerant(path)
        if data is not None:
            runtimes.append(data)
            continue
        try:
            corrupt_files.append((path, path.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            corrupt_files.append((path, ""))
    return runtimes, corrupt_files


def inspect_containers_bulk(names: list[str]) -> tuple[dict[str, dict[str, Any]], str]:
    """批量 inspect 一次调用 (子进程预算: N 容器 ≤ 2+N 次, 与 ps 聚合同理).

    以 stdout 返回数组为准做逐容器归属 (评审 A): 找得到的 detail 按名索引,
    请求枚举中未出现的名字不出现在结果 (调用方记 collection-errors 并附
    本调用的 stderr 摘要, D005)."""
    if not names:
        return {}, ""
    result = run(["podman", "inspect", *names])
    stdout = result.stdout.strip()
    if not stdout:
        return {}, result.stderr
    try:
        value = json.loads(stdout)
    except json.JSONDecodeError:
        return {}, result.stderr
    details: dict[str, dict[str, Any]] = {}
    for item in value if isinstance(value, list) else [value]:
        if not isinstance(item, dict):
            continue
        name = str(item.get("Name") or "").lstrip("/")
        if name:
            details[name] = item
    return details, result.stderr


def list_sandbox(args: argparse.Namespace) -> int:
    """list 只读子命令 (swt-list-sandbox M1): 跨仓枚举本 host 全部带
    sandbox-worktree.repo label 的容器 (键存在匹配, 不限仓, D003/D013),
    端口经 `podman port` 现查 (F001), 输出人话进度行 + 末行 `LIST {...}`
    单行 json (schema v1, D005). 退出码仅 0/4. 只读纪律 (BR-009):
    不改 runtime 记录, 不动 nftables, 不持生命周期锁.
    生命周期/记录轴 (lifecycle/record-state) 由 runtime 记录合并得出 (D006),
    记录扫描缺失时 lifecycle=unknown / record-state=missing.
    running 容器另附 lans[] 网卡组与 access-entries[] 访问入口行 (D007/D008):
    matched 与 missing/corrupt 走同一条组装路径, 后者记录派生字段缺席自动降级
    为逐项 reason 行 (D011); 非 running 只给状态行与恢复/清理提示 (BR-003)."""
    require_command("podman")
    records_root = args.records_root.expanduser().resolve()
    print(f"[SWT] list: 枚举本 host 沙盒容器 (records-root: {records_root})")
    rows = podman_json([
        "podman", "ps", "-a",
        "--filter", "label=sandbox-worktree.repo",
        "--format", "json",
    ])
    try:
        # 评审 D: 扫描/枚举期的 OSError 就地转 ENV (0/4 契约), 不落全局 FAIL=2
        runtimes, corrupt_files = scan_all_runtime_records(records_root)
        row_names = [podman_row_name(row) for row in rows]
        details_by_name, inspect_stderr = inspect_containers_bulk(
            [name for name in row_names if name])
    except OSError as exc:
        raise SwtEnvError(f"扫描或枚举失败: {exc}") from exc
    containers: list[dict[str, Any]] = []
    attributed_corrupt_files: set[Path] = set()
    lan_groups: list[dict[str, Any]] | None = None
    lan_skipped_confirmed: str | None = None
    for row in sorted(rows, key=podman_row_name):
        name = podman_row_name(row)
        if not name:
            continue
        collection_errors: list[str] = []
        detail = details_by_name.get(name, row)
        if name not in details_by_name:
            # D005 错误模式 + 评审 A: 枚举后消失只记条目错误不拖垮全表,
            # 归属附批量 inspect 的 stderr 摘要 (截尾防爆行)
            summary = inspect_stderr.strip()[-300:]
            suffix = f": {summary}" if summary else ""
            collection_errors.append(f"inspect 未返回该容器 (可能已消失){suffix}")
        state = detail.get("State") if isinstance(detail.get("State"), dict) else {}
        podman_state = state.get("Status") or row.get("State") or row.get("Status")
        port_result = run(["podman", "port", name])
        mapped_ports: dict[str, int] = {}
        if port_result.returncode == 0:
            mapped_ports = parse_podman_ports(port_result.stdout)
        else:
            # 评审 B: port 非零退出无论 running 与否都记采集错误 (真实命令/权限/
            # 异常不再被 "非 running 无映射" 吞掉); 退出 0 且输出为空 = 无映射
            collection_errors.append(f"podman port 失败: {port_result.stderr.strip()}")
        labels = row.get("Labels") if isinstance(row.get("Labels"), dict) else {}
        repo_label = labels.get("sandbox-worktree.repo")
        mother_label = labels.get("sandbox-worktree.mother")
        mother_branch = mother_label if isinstance(mother_label, str) else None
        podman_id = str(detail.get("Id") or detail.get("ID") or row.get("Id") or row.get("ID") or "")
        record: dict[str, Any] = {}
        for runtime in runtimes:
            found = runtime_container(runtime, name, podman_id)
            if found:
                record = found
                break
        host_display = record.get("host-display")
        host_display = host_display if host_display in ("ok", "degraded", "absent") else None
        if record:
            record_state = "matched"
            lifecycle = "retired" if record.get("retired") else "active"
            branch = record.get("branch") or record.get("mother") or mother_branch
        else:
            # 评审 C: 按引号包裹的 JSON 字符串匹配 ("名字"), 防前缀误配;
            # 命中即把损坏文件归属给该容器, 无任何容器可归属的文件进 warnings
            corrupt_hit = next(
                ((file_path, text) for file_path, text in corrupt_files if f'"{name}"' in text),
                None,
            )
            if corrupt_hit is not None:
                record_state = "corrupt"
                attributed_corrupt_files.add(corrupt_hit[0])
            else:
                record_state = "missing"
            lifecycle = "unknown"
            branch = mother_branch
        record_label = {"matched": "记录匹配", "missing": "本记录根无记录", "corrupt": "记录不可解析"}[record_state]
        lifecycle_label = {"active": "在用", "retired": "仅可终结", "unknown": "未知"}[lifecycle]
        # 入口组装来自 ISSUE-02; 状态行多分支共用一份构造 (standards 评审收口).
        lans: list[dict[str, Any]] = []
        access_entries: list[str] = []
        status_entry = (
            f"状态: podman={podman_state}, 生命周期={lifecycle_label}, 记录={record_label}")
        if podman_state == "running" and record_state == "matched":
            # 网卡枚举是 host 级事实, 首个需要时查一次, 后续条目复用
            if lan_groups is None:
                lan_groups, lan_skipped_confirmed = list_lan_groups(records_root)
            lans = [dict(group) for group in lan_groups]
            access_entries = list_access_entries(
                mapped_ports.get("22"), mapped_ports.get("6080"), mapped_ports.get("8800"),
                record.get("display"), host_display, record.get("headed-script"),
                record.get("ssh_private_key"), lan_groups, lan_skipped_confirmed,
                vnc_lan_port=parse_podman_ports(port_result.stdout, lan_only=True).get("6080"),
            )
        elif record_state != "matched":
            # 记录缺失/损坏 (D011/AC-005): 照列不隐藏, 指引只有手工 podman rm,
            # 不出现 terminate 字样 (terminate 不受理无记录容器); 标注用记录轴
            # 标签 (D006: 只写 本记录根无记录)
            access_entries.append(status_entry)
            if podman_state == "running":
                # spec-P1 修复 (D011): 容器在跑时, 能从 podman 现查事实组装的入口
                # 照发 — 复用 running+matched 同一条组装路径 (端口/网卡都是现查
                # 或 host 级事实, 与记录无关); record 为空 dict, 记录派生字段全
                # None, 由 list_access_entries 逐项打显式 reason 行 (BR-004,
                # record_unusable=True: 缺项归因 记录不可用, 不诬 无脚本),
                # 笼统 记录派生入口缺席 行不再重复
                if lan_groups is None:
                    lan_groups, lan_skipped_confirmed = list_lan_groups(records_root)
                lans = [dict(group) for group in lan_groups]
                access_entries.extend(list_access_entries(
                    mapped_ports.get("22"), mapped_ports.get("6080"), mapped_ports.get("8800"),
                    record.get("display"), host_display, record.get("headed-script"),
                    record.get("ssh_private_key"), lan_groups, lan_skipped_confirmed,
                    record_unusable=True,
                    vnc_lan_port=parse_podman_ports(port_result.stdout, lan_only=True).get("6080"),
                ))
            else:
                # 非 running (BR-003): 无可达入口, 入口不组装, 记录派生入口缺席
                # 由笼统 reason 行承担 (BR-004)
                access_entries.append(
                    f"入口缺项 reason: {record_label}, 记录派生入口缺席")
            access_entries.append(f"清理指引: 手工清理自行判断: podman rm {name}")
        elif podman_state != "running":
            # 非 running 不交付可达入口, 只给状态行与 resume 提示行.
            access_entries.append(status_entry)
            access_entries.append(f"恢复: uv run python scripts/swt.py resume --name {name}")
        if record_state == "matched":
            machine = record.get("herdr-machine")
            machine = machine if isinstance(machine, dict) else {}
            if machine.get("status") == "registered":
                access_entries.append(f"Herdr machine: {machine.get('label', name)} "
                                      f"(宿主登记记录, id={machine.get('id')}, enabled={machine.get('enabled', True)})")
            else:
                action = "仅可 terminate" if lifecycle == "retired" else "重跑 birth/resume"
                access_entries.append(f"Herdr machine: 未接线/失败, {action}; "
                                      + str(machine.get("reason") or "旧记录尚未登记"))
            access_entries.append("登录密码: sandbox (SSH 登录, noVNC 本身无密码)")
            agy_meta = record.get("agy")
            if isinstance(agy_meta, dict) and agy_meta.get("auth") in AGY_AUTH_STATUSES:
                if agy_meta["auth"] == "absent":
                    access_entries.append("agy 凭据副本: 未注入 (宿主源不可用或未注入, agy 未登录; 先准备合规宿主源, 再用 agy-auth-update 补注入)")
                else:
                    access_entries.append(f"agy 凭据副本状态: {agy_meta['auth']} (仅副本状态, 不代表 Google 登录或续期已验证)")
            else:
                access_entries.append("agy 凭据副本: 未知 (旧记录无状态, 不代表未登录)")
            if record.get("clone_dir"):
                access_entries.append(f"容器代码路径: {record['clone_dir']}")
            for item in record.get("submodules", []):
                access_entries.append(f"子模块 {item['path']}: {item['clone_dir']} -> 母体 {item['mother_dir']} ({item['branch']})")
            mother_meta = runtime.get("mother")
            mother_meta = mother_meta if isinstance(mother_meta, dict) else {}
            if mother_dir := (runtime.get("mother_dir") or mother_meta.get("dir")):
                access_entries.append(f"母体路径: {mother_dir} (只读审阅, 不改跟踪文件)")
            access_entries.append(f"host 会话 sessionId: {runtime.get('host-session-id') or '未登记'}")
        entry = {
            "name": name,
            "repo": repo_label if isinstance(repo_label, str) else None,
            "branch": branch if isinstance(branch, str) else None,
            "podman-state": podman_state,
            "lifecycle": lifecycle,
            "record-state": record_state,
            "ports": {
                "ssh": mapped_ports.get("22"),
                "vnc": mapped_ports.get("6080"),
                "web": mapped_ports.get("8800"),
            },
            "host-display": host_display,
            "lans": lans,
            "access-entries": access_entries,
            "collection-errors": collection_errors,
        }
        containers.append(entry)
        print(f"[SWT] list: {name}: podman {podman_state}, {lifecycle_label}, {record_label}")
    if containers:
        print(f"[SWT] list: 共 {len(containers)} 个沙盒容器")
    else:
        print("[SWT] list: 无在用沙盒容器")
    payload = {
        "schema": 1,
        "scope": {
            "records-root": str(records_root),
            "completeness": "podman-all,records-root-one",
        },
        "containers": containers,
        "warnings": [
            f"runtime 记录不可解析且无法归属任何容器: {file_path.name}"
            for file_path, _text in corrupt_files
            if file_path not in attributed_corrupt_files
        ],
    }
    print("LIST " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    return 0


def list_access_entries(
    ssh_port: int | None,
    vnc_port: int | None,
    web_port: int | None,
    display_status: Any,
    host_display: str | None,
    headed_script: Any,
    key_path_text: Any,
    lan_groups: list[dict[str, Any]],
    skipped_confirmed: str | None = None,
    record_unusable: bool = False,
    vnc_lan_port: int | None = None,
) -> list[str]:
    """running 容器的访问入口行组装 (matched 与 missing/corrupt 记录共用,
    D008 入口子集, AC-002/AC-003): 记录派生字段缺席时自动降级为 reason 行.
    本机入口不受网卡影响; 局域网行逐组代换地址, 已确认组排最前标 已确认,
    候选组整块标 候选 (未确认可达) (D007/BR-005). 命令文本与
    print_delivery_lines 同源 (去掉 [SWT] 前缀, 加组标注); 缺项打显式
    reason 行, 不静默丢失 (F3/BR-004), 归因诚实: record_unusable=True
    (记录缺失/不可解析) 时记录派生缺项归因 记录不可用, 不断言脚本/字段
    有无. 只展示私钥路径, 不读内容."""
    display = display_status if display_status in ("ok", "absent", "degraded", "fail") else None
    headed = headed_script if isinstance(headed_script, str) and headed_script else None
    entries: list[str] = []
    if ssh_port is not None:
        entries.append(f"ssh 入口 (本机): {ssh_entry_payload(ssh_port)}")
    else:
        # BR-004: ssh 面整体缺席不静默; noVNC 直连不依赖 22 端口.
        entries.append("ssh 入口未附发: 容器无 22 端口映射; ssh 双入口/"
                       "herdr remote/窗口直飞均依赖 22 端口 (异常形态, 可 podman port 复查)")
    if display == "ok" and vnc_port:
        entries.append(f"noVNC (本机): {novnc_url(vnc_port)}")
        if vnc_lan_port is None:
            entries.append(NOVNC_LAN_UNPUBLISHED_TEXT)
    elif display == "absent":
        entries.append(DISPLAY_STACK_ABSENT_TEXT)
    elif display in ("degraded", "fail"):
        entries.append(DISPLAY_STACK_DEGRADED_TEXT)
    elif display == "ok":
        entries.append(DISPLAY_STACK_OK_NO_VNC_TEXT)
    else:
        # BR-004 遗留补全: 显示状态未知 (记录缺 display 字段或值未识别) 不静默
        entries.append("noVNC 入口未附发: 容器显示状态未知"
                       " (runtime 记录缺 display 字段或值未识别),"
                       " 可跑 swt display-check 诊断")
    if web_port is not None:
        entries.append(f"web 入口 (本机): {web_local_url(web_port)}")
    else:
        # BR-004: web 入口缺席不静默 (镜像未带 web 服务或旧容器, D003)
        entries.append("web 入口未附发: 容器无 8800 端口映射 (镜像未带 web 服务或旧容器)")
    if ssh_port is not None:
        entries.append(f"herdr remote (host): {herdr_remote_payload(ssh_port)}")
    for group in lan_groups:
        lan = group["addr"]
        tag = "已确认" if group["kind"] == "confirmed" else f"{group['iface']} 候选 (未确认可达)"
        if ssh_port is not None:
            entries.append(f"ssh 入口 (局域网) [{tag}]: {ssh_entry_payload(ssh_port, lan)}")
        if display == "ok" and vnc_port and vnc_lan_port is not None:
            entries.append(f"noVNC (局域网) [{tag}]: {novnc_url(vnc_lan_port, lan)}")
        if web_port is not None:
            entries.append(f"web 入口 (局域网) [{tag}]: {web_lan_url(lan, web_port)}")
        if ssh_port is not None:
            entries.append(f"herdr remote (局域网) [{tag}]: {herdr_remote_payload(ssh_port, lan)}")
        if headed and ssh_port is not None:
            entries.append(f"窗口直飞 (设备侧执行) [{tag}]:"
                           f" {headed_waypipe_template(ssh_port).format(lan=lan)}")
    if headed and ssh_port is not None:
        if lan_groups:
            entries.append(HEADED_WAYPIPE_PREMISE)
        else:
            entries.append("窗口直飞命令未附发: host 局域网地址不可知,"
                           " 请人工确认 host-LAN-IP 后组装: "
                           + headed_waypipe_template(ssh_port).format(lan="<host-LAN-IP>"))
    elif ssh_port is not None:
        if record_unusable:
            # D011/BR-004 诚实 reason: runtime 记录缺失/不可解析时启动脚本
            # 有无不可知, 不得断言 无实例启动脚本 (matched+真无脚本文案)
            entries.append("窗口直飞未附发: 记录不可用 (缺失或不可解析),"
                           " 启动脚本未知")
        else:
            entries.append(HEADED_NO_SCRIPT_REASON)
    if skipped_confirmed:
        # 不回显地址字面量: AC-003 要求该地址不出现在任何组/字段中 (含 reason 行)
        entries.append("局域网入口 (已确认) 未附发: 已确认值当前不在任何非隧道网卡的"
                       "全局地址中 (落在隧道/虚拟接口或已下线), 候选组照常展示,"
                       " 可重新确认 (--lan-ip)")
    if not lan_groups:
        entries.append("局域网入口未附发: host 无非隧道网卡全局地址可用, 请人工确认 host-LAN-IP 后组装")
    if host_display == "ok":
        entries.append(HOST_DISPLAY_OK_TEXT)
    elif host_display == "degraded":
        entries.append(HOST_DISPLAY_DEGRADED_TEXT)
    elif host_display == "absent":
        entries.append(HOST_DISPLAY_ABSENT_TEXT)
    else:
        # BR-004: host-display 状态未知 (记录缺字段/值未识别, 或记录缺失/损坏)
        # 不静默省略直通状态
        entries.append("本机直通状态未附发: runtime 记录缺 host-display 字段或值未识别"
                       " (display-check 未跑过或记录缺失/损坏), 可跑 swt display-check 诊断")
    if isinstance(key_path_text, str) and key_path_text:
        entries.append(ssh_key_path_line(key_path_text))
    else:
        # BR-004: 私钥路径是记录派生字段, 缺席不静默 (密码入口不受影响)
        entries.append("ssh 私钥路径未附发: runtime 记录无 ssh_private_key 字段"
                       " (记录缺失/损坏或未落盘); ssh 密码入口不受影响")
    return entries


class NetworkHost:
    """只适配当前目标事实/既有应用/只读通道检查, 事务顺序由 network_update 管理."""
    def __init__(self, request):
        self.request = request
        self.runner = network_maintenance.BoundedRunner()
        spec = importlib.util.spec_from_file_location("swt_firewall", Path(__file__).with_name("net-firewall.py"))
        self.firewall = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.firewall)

    def command(self, argv, *, input=None, timeout=10):
        try:
            return self.runner.checked(argv, input=input, timeout=timeout)
        except network_maintenance.NetworkError as exc:
            # 观察失败是前置不足; 规则写入另用 runner.checked 保留收尾事实.
            if exc.code == 3:
                raise network_maintenance.NetworkError(str(exc), 2) from exc
            raise

    def output(self, argv, timeout=10):
        result = self.command(argv, timeout=timeout)
        if result.returncode != 0:
            # 外部输出可能包含认证信息, 只报告工具/退出码, 不回显原文.
            raise network_maintenance.NetworkError(f"{argv[0]} 操作失败, 退出码 {result.returncode}")
        return result.stdout

    def netns_identity(self, path):
        if not isinstance(path, str) or not path:
            raise network_maintenance.NetworkError("inspect 缺少 SandboxKey, 不猜其他 pasta 实例")
        stat = os.stat(path)
        return {"path": path, "device": stat.st_dev, "inode": stat.st_ino}

    def locate(self, request):
        matches = []
        for path, runtime in load_repo_runtimes(request.records_root, request.repo):
            for record in runtime.get("containers", []):
                if isinstance(record, dict) and record.get("name") == request.name:
                    matches.append((path, runtime, record))
        if len(matches) != 1:
            raise network_maintenance.NetworkError("目标必须唯一对应主仓/母体记录, 请核对 --name")
        path, runtime, record = matches[0]
        branch, mother = runtime_mother(runtime)
        if not branch or mother is None:
            raise network_maintenance.NetworkError("目标缺少母体身份")
        rows = json.loads(self.output(["podman", "inspect", request.name]))
        if not isinstance(rows, list) or len(rows) != 1:
            raise network_maintenance.NetworkError("目标 inspect 不唯一")
        detail = rows[0]
        if not isinstance(detail, dict):
            raise network_maintenance.NetworkError("目标 inspect 不是对象")
        full_id = detail.get("Id")
        if not isinstance(full_id, str) or not re.fullmatch(r"[0-9a-f]{64}", full_id) or record.get("podman-id") != full_id:
            raise network_maintenance.NetworkError("记录绑定的完整容器 ID 与同名容器不一致")
        labels = detail.get("Config", {}).get("Labels") or {}
        if labels.get("sandbox-worktree.repo") != str(request.repo) or labels.get("sandbox-worktree.mother") != branch:
            raise network_maintenance.NetworkError("容器仓库/母体 label 与运行记录不一致")
        running = detail.get("State", {}).get("Status") == "running"
        netns = context = None
        if running:
            netns = self.netns_identity(container_netns(detail))
            prefix = ["podman", "unshare", "nsenter", f"--net={netns['path']}"]
            networks = detail.get("NetworkSettings", {}).get("Networks") or {}
            addresses = {n["IPAddress"] for n in networks.values() if isinstance(n, dict) and n.get("IPAddress")}
            if not addresses:
                addr = self.output([*prefix, "ip", "-o", "-4", "addr", "show"])
                addresses = {line.split()[3].split("/")[0] for line in addr.splitlines()
                             if len(line.split()) >= 4 and line.split()[1] != "lo"}
            if len(addresses) != 1:
                raise network_maintenance.NetworkError("目标没有唯一 IPv4 源地址")
            address = str(ipaddress.IPv4Address(next(iter(addresses))))
            if address != record.get("network-ip"):
                raise network_maintenance.NetworkError("实际容器源地址与运行记录不一致")
            gateway_text = self.output(["podman", "exec", full_id, "getent", "hosts", "host.containers.internal"])
            gateway_match = re.search(r"(?m)^([0-9.]+)\s+", gateway_text)
            if not gateway_match:
                raise network_maintenance.NetworkError("无法核对目标网关, 不使用猜测地址")
            gateway = str(ipaddress.IPv4Address(gateway_match.group(1)))
            routes = self.output([*prefix, "ip", "-4", "route"])
            route = re.search(r"(?m)^default via ([0-9.]+)", routes)
            dns = parse_resolv_conf_nameservers(self.output(["podman", "exec", full_id, "cat", "/etc/resolv.conf"]))
            if not dns:
                raise network_maintenance.NetworkError("无法核对目标实际 IPv4 解析器")
            context = {"container-ip": address, "gateway": gateway,
                       "route-gateway": route.group(1) if route else None, "dns": sorted(dns)}
        return network_maintenance.Target(path, runtime, record, full_id, running, netns, context,
                                          {"identity": path.stem, "mother": {"branch": branch, "dir": str(mother)}})

    def revalidate(self, target):
        current = self.locate(self.request)
        if (current.id, current.running, current.netns, current.context, current.pair) != (target.id, target.running, target.netns, target.context, target.pair):
            raise network_maintenance.NetworkError("目标/网络事实已变化, 请重新核对并审批", 3)

    def observe(self, target):
        self.revalidate(target)
        path = target.netns["path"]
        output = self.output([*self.firewall.nft_command(path), "-j", "list", "table", "inet", "swt"])
        try:
            return self.firewall.snapshot_json(json.loads(output), target.context["container-ip"])
        except (ValueError, KeyError, TypeError) as exc:
            raise network_maintenance.NetworkError(f"无法解释的受管规则结构: {exc}") from exc

    def expected(self, network, context):
        return self.firewall.expected_snapshot(network, context)

    def apply(self, target, network, context, actual):
        self.revalidate(target)
        plan = NetworkPlan(network["mode"], tuple(network.get("allow", [])), tuple(network.get("deny", [])),
                           context["gateway"], context["container-ip"], target.netns["path"],
                           context.get("route-gateway"), target.record["name"])
        try:
            apply_network(plan, dns_servers=context["dns"], runner=self.runner.checked,
                          expected_snapshot=self.firewall.snapshot_digest(actual), netns_identity=target.netns,
                          allow_reasons=network.get("allow-reasons"), frozen_auto_allow=network.get("auto-allow", []))
        except SwtError as exc:
            raise network_maintenance.NetworkError("规则应用失败, 请核对 NETWORK 恢复状态", 3) from exc

    def checks(self, target):
        self.revalidate(target)
        key = target.record.get("ssh_private_key")
        if not key or not Path(key).is_file():
            raise network_maintenance.NetworkError("缺少目标 SSH 私钥文件", 3)
        port_text = self.output(["podman", "port", target.id, "22/tcp"])
        ports = {int(line.rsplit(":", 1)[1]) for line in port_text.splitlines() if ":" in line}
        if len(ports) != 1:
            raise network_maintenance.NetworkError("无法核对唯一 SSH 端口", 3)
        base = container_ssh_base(Path(key), next(iter(ports)))
        base[1:1] = ["-o", "IdentitiesOnly=yes"]
        ssh = self.command([*base, "true"])
        yield "ssh", {"status": "通过" if ssh.returncode == 0 else "失败", "returncode": ssh.returncode}
        mother = Path(target.pair["mother"]["dir"])
        submodules = target.runtime.get("submodules", [])
        remote = fixed_git_remote(mother, daemon_base_path(mother, submodules), git_dir=bool(submodules))
        if target.record.get("remote") != remote:
            raise network_maintenance.NetworkError("记录不是本对固定 Git 桥, 不访问真远端", 3)
        git = self.command([*base, "git ls-remote " + shlex.quote(remote)])
        for item in submodules:
            if not submodule_mother_matches(item):
                raise network_maintenance.NetworkError(f"子模块母体/分支与记录不符: {item['path']}", 3)
            expected = fixed_git_remote(Path(item["mother_dir"]), daemon_base_path(mother, submodules), git_dir=True)
            if item["remote"] != expected:
                raise network_maintenance.NetworkError(f"子模块记录不是本对固定 Git 桥: {item['path']}", 3)
            checked = self.command([*base, submodule_clone_guard(item, item["clone_dir"])
                                    + "git ls-remote " + shlex.quote(expected)])
            if checked.returncode != 0:
                git = checked
        yield "git", {"status": "通过" if git.returncode == 0 else "失败", "returncode": git.returncode,
                      "detail": "仅查询本对全部登记仓本地桥, 未 fetch/改 remote/访问真远端"}

    def stopped_rules_absent(self, target, change):
        self.revalidate(target)
        netns = change.get("netns") or {}
        try:
            current = self.netns_identity(netns.get("path"))
        except FileNotFoundError:
            return True
        if current != netns:
            return False
        # 共享空间可能还存在: 只有明确原目标规则不在时才允许仅恢复记录.
        result = self.command([*self.firewall.nft_command(netns["path"]), "-j", "list", "tables"])
        if result.returncode != 0:
            return False
        tables = json.loads(result.stdout).get("nftables", [])
        if not any(i.get("table", {}).get("family") == "inet" and i.get("table", {}).get("name") == "swt" for i in tables):
            return True
        result = self.command([*self.firewall.nft_command(netns["path"]), "-j", "list", "table", "inet", "swt"])
        if result.returncode != 0:
            return False
        snapshot = self.firewall.snapshot_json(json.loads(result.stdout), change["before"]["context"]["container-ip"])
        return not any(r.startswith("ip saddr ") for c in snapshot.values() for r in c["rules"])


def network_command(args):
    request = network_maintenance.Request(args.network_action, Path(args.repo or "."),
                                           args.records_root.expanduser().resolve(), args.name,
                                           getattr(args, "add", []), getattr(args, "remove", []),
                                           getattr(args, "reason", []), getattr(args, "confirm", None))
    result = network_maintenance.blank_result(request)
    lock = None
    try:
        for command in ("git", "podman", "nft", "ssh", "uv", "nsenter", "ip"):
            require_command(command)
        request.repo = resolve_repo(args.repo)
        # show 不创建记录/锁文件, 写命令沿用仓级锁在先.
        if request.action != "show":
            lock = acquire_lock(request.repo, request.records_root)
        code, result = network_maintenance.Maintenance(NetworkHost(request)).execute(request)
    except (SwtError, OSError, network_maintenance.NetworkError, ValueError) as exc:
        code = exc.code if isinstance(exc, (SwtError, network_maintenance.NetworkError)) else 2
        result.update(stage="unsupported" if code == 4 else "rejected",
                      error={"name": type(exc).__name__, "message": str(exc)})
    finally:
        if lock is not None:
            lock.close()
    network_maintenance.print_result(result)
    return code


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def create_receipt(
    records_root: Path,
    identity: str,
    kind: str,
    fingerprint: dict[str, Any],
    options: list[str],
) -> Path:
    decisions = records_root.expanduser().resolve() / "runtime" / identity / "decisions"
    decisions.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    existing = sorted(decisions.glob(f"d-{stamp}-*.json"))
    decision_id = f"d-{stamp}-{len(existing) + 1:03d}"
    path = decisions / f"{decision_id}.json"
    payload = {
        "id": decision_id,
        "kind": kind,
        "fingerprint": fingerprint,
        "options": options,
        "created-at": datetime.now(timezone.utc).isoformat(),
    }
    atomic_write_json(path, payload)
    return path


def consume_receipt(
    records_root: Path,
    identity: str,
    kind: str,
    fingerprint: dict[str, Any],
) -> bool:
    decisions = records_root.expanduser().resolve() / "runtime" / identity / "decisions"
    if not decisions.is_dir():
        return False
    for path in sorted(decisions.glob("d-*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if payload.get("kind") != kind:
            continue
        if canonical_json(payload.get("fingerprint")) != canonical_json(fingerprint):
            continue
        try:
            path.unlink()
        except FileNotFoundError:
            return False
        return True
    return False


def acquire_lock(repo: Path, records_root: Path, *, all_mothers: bool = False) -> Any:
    # 仓级锁: 跨对资源 (主仓 config 迁移等) 共享一把, 文件名与旧 scheme identity 同构造
    path = (Path(tempfile.gettempdir()) / f"swt-birth-mothers-{os.getuid()}.lock" if all_mothers
            else records_root.expanduser().resolve() / "runtime" / f"{repo_scope_identity(repo)}.lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    handle = os.fdopen(fd, "r+", encoding="utf-8")
    deadline = time.monotonic() + 10 if all_mothers else 0
    announced = False
    while True:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError as exc:
            if all_mothers and time.monotonic() < deadline:
                if not announced:
                    print("[SWT] 本机正在登记母体, 等待短段占用锁 (最多 10 秒)", file=sys.stderr)
                    announced = True
                time.sleep(0.1)
                continue
            handle.seek(0)
            holder = handle.read().strip()
            handle.close()
            scope = "本机母体登记等待超时, 请重试 birth" if all_mothers else "当前主仓已有变更操作"
            raise PreconditionError(f"LOCKED {scope}{f' (pid={holder})' if holder else ''}") from exc
        except BaseException:
            handle.close()
            raise
    handle.seek(0)
    handle.truncate()
    handle.write(str(os.getpid()))
    handle.flush()
    return handle


def main(argv: list[str]) -> int:
    try:
        args = parse_args(argv)
        if args.command == "network":
            return network_command(args)
        require_command("git")
        if args.command == "birth":
            for command in ("podman", "nft", "ssh", "ssh-keygen", "uv", "herdr"):
                require_command(command)
            validate_git_hide_refs_syntax()
        if args.command == "status":
            return status(args, resolve_repo(args.repo))
        if args.command == "display-check":
            repo = None if args.name else resolve_repo(args.repo)
            return display_check(args, repo)
        if args.command == "enroll-device-key":
            require_command("podman")
            return cmd_enroll_device_key(args)
        if args.command == "list":
            return list_sandbox(args)
        repo = resolve_repo(args.repo)
        lock = acquire_lock(repo, args.records_root)
        try:
            if args.command == "birth":
                return birth(args, repo)
            if args.command == "resume":
                require_command("herdr")
                for command in MUTATING_COMMANDS:
                    require_command(command)
                return resume(args, repo)
            if args.command == "terminate":
                for command in MUTATING_COMMANDS:
                    require_command(command)
                return terminate(args, repo)
            if args.command == "agy-auth-update":
                for command in ("podman", "uv"):
                    try:
                        require_command(command)
                    except SwtEnvError as exc:
                        raise PreconditionError(exc.message) from None
                return agy_auth_update(args, repo)
            raise PreconditionError(f"NOT-IMPLEMENTED {args.command}")
        finally:
            lock.close()
    except SystemExit as exc:
        if argv and argv[0] == "network" and exc.code:
            request = network_maintenance.Request(argv[1] if len(argv) > 1 else "show", Path("."), Path("."), "")
            result = network_maintenance.blank_result(request)
            result["error"] = {"name": "ArgumentError", "message": "CLI 参数错误, 未执行"}
            network_maintenance.print_result(result)
            return 2
        raise
    except SwtError as exc:
        print(f"{exc.tag} {exc.message}", file=sys.stderr)
        return exc.code
    except OSError as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
