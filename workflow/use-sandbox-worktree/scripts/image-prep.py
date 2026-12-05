#!/usr/bin/env -S uv run python
"""M07 image preparation (ISSUE-03), M10 三层化 (D039).

Three-layer image flow per D014/D015/D017/D024/D039:
  build-base    : generate base Containerfile -> build -> measure -> label -> record
  build-display : display layer FROM base@digest (VNC 栈 + chromium + swt-vnc)
                  -> build -> measure -> label -> record
  match         : candidate match per D017 (contents predicates + parent-digest
                  hard rule: display 基于 current base, 项目层基于 current display)
  build         : project layer FROM display@digest -> verify -> label -> record

Records: <records-root>/<slug>/builds/<build-id>/
  Containerfile, requirements.md, contents.md, build.json, context/
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)
from agent_config.common import CONTRACT, CONTRACT_LABEL, TOOL_ACTIONS

ROOT = Path(__file__).resolve().parents[2]
SLUG_SCRIPT = ROOT / "use-worktree/scripts/slug.py"

LABEL_PREFIX = "run.sandbox-worktree"
SCHEMA_VERSION = "1"
# agy 固定版本 (R2): 唯一实测版本, 不随宿主漂移. 来源查证 (2026-12-03, 已批网络):
# 官方 Quickstart 安装入口 https://antigravity.google/cli/install.sh (原文存档
# /tmp/agy-evidence-rework/g9-install-sh/) 经官方 manifest 提供版本/下载地址/sha512,
# 安装器本身无版本钉扎参数. 因此镜像构建时取官方 manifest 并校验版本与钉扎一致
# (不一致即失败, 不安装其他版本), 摘要用 manifest 的 sha512 原样校验, 不猜 URL/包格式.
# 清单与二进制域名 (antigravity-cli-auto-updater-...run.app) 与 antigravity.google 不同,
# 构建需单独批准网络; 本阶段不执行构建/下载.
AGY_CLI_VERSION = "1.5.24"
AGY_MANIFEST_BASE_URL = "https://antigravity-cli-auto-updater-974169037036.us-central1.run.app"
AGY_MANIFEST_PLATFORM = "linux_amd64"
AGY_SUPPORT_LABEL = "run.sandbox-worktree.agy-support"
AGY_SUPPORT_FILE = "/etc/swt-agy-support"
CLAUDE_CODE_VERSION = "2.1.332"
BASE_SLUG = "base"
DISPLAY_SLUG = "display"
# 门禁类扩展留 host 名单 (D043 白名单心智): extensions/ 下新扩展默认随
# ~/.pi/agent 进容器, 只有此处显式点名的留 host (D014 精神: 容器内硬
# 约束已由 daemon/config 拓扑承担; repetition-guard/herdr-agent-state
# 属行为辅助, 随行进容器).
HOST_ONLY_EXTENSIONS = (
    "filesystem-operation-gate",
    "git-operation-gate",
    "python-operation-hook",
)
HEADER_KEYS = {"build-id", "project-id", "image-ref", "measured-at"}
IGNORE_SKILLS = shutil.ignore_patterns("__pycache__", ".venv", ".pytest_cache", "*.pyc", "agent-templates", "tests")
IGNORE_PI_AGENT = shutil.ignore_patterns("auth.json", "sessions", "*.bak", "AGENTS.md", "models.json", "trust.json", "models*.json", "model-cache*", "models-cache*")
# 只把公共交互/资源设置进镜像, 不复制主机模型路由或信任答案.
PUBLIC_PI_SETTINGS = frozenset("""
theme quietStartup tuiMode hideThinkingBlock steeringMode followUpMode
fullscreenExitOutput fullscreenScrollbar fullscreenCopyOnSelect fullscreenWheelScrollLines
editorPaddingX outputPad autocompleteMaxVisible showHardwareCursor terminal images markdown
extensions skills prompts themes enableSkillCommands defaultTools codemode collapseChangelog
""".split())
IGNORE_HOST_ONLY_EXT = shutil.ignore_patterns(
    *(f"{name}*" for name in HOST_ONLY_EXTENSIONS)
)

DEFAULT_PREFIX = "localhost/sandbox-worktree"
DEFAULT_SKILLS_DIR = Path.home() / ".agents" / "skills"
DEFAULT_PI_AGENT_DIR = Path.home() / ".pi" / "agent"
# display 层缺省需求清单 (仓库内, D039)
DEFAULT_DISPLAY_REQUIREMENTS = (
    Path(__file__).resolve().parents[1] / "image" / "requirements-browser.md"
)

# base 层实测清单 (D014: OS + pi CLI + skill 库全量 + fd/rg; uv 供容器内 uv sync)
# socat: git 通道双端桥 (P0-1); iproute2: 容器内排障 (P2-7)
DEFAULT_BASE_REQUIREMENTS = """\
# base 层需求清单 (D014)
git>=2.30
node>=20
pi==1.2.0
uv>=0.5
fd>=1.0 probe="fd --version"
rg>=13.0
jq>=1.6 probe="jq --version"
sshd>=8.0 probe="/usr/sbin/sshd -V"
herdr>=0.9.3 probe="herdr --version"
socat>=1.7 probe="dpkg-query -W -f='${Version}' socat | cut -d: -f2-"
iproute2>=6.0 probe="dpkg-query -W -f='${Version}' iproute2 | cut -d: -f2-"
codex==0.162.1 probe="codex --version"
kimi-code==2.1.1 probe="kimi --version"
claude==2.1.332 probe="claude --version"
claude-skills-link==1 probe='test -L /home/bolo/.claude/skills && [ "$(readlink /home/bolo/.claude/skills)" = /home/bolo/.agents/skills ] && echo 1'
agy==1.5.24 probe="agy --version"
swt-agent-contract==2 probe="cat /etc/swt-agent-template-contract"
"""


class EnvError(Exception):
    """环境/参数错误 (退出码 2)."""


@dataclass
class RequirementEntry:
    name: str
    op: str | None
    version: str | None
    install: str | None = None
    probe: str | None = None


# ---------------------------------------------------------------- 清单解析

_PRED_TOKEN = re.compile(
    r"^(?P<name>[A-Za-z0-9._+-]+?)(?P<op>>=|<=|==|>|<)(?P<version>\d+(?:\.\d+)*)$"
)
_PLAIN_TOKEN = re.compile(r"^[A-Za-z0-9._+-]+$")


def parse_requirement_line(line: str) -> RequirementEntry:
    """条目 = 名称[谓词] [install="cmd"] [probe="cmd"] (D015 + 最小接缝补钉)."""
    parts = shlex.split(line.strip())
    if not parts:
        raise ValueError(f"empty requirement line: {line!r}")
    token = parts[0]
    name = op = version = None
    pred = _PRED_TOKEN.match(token)
    if pred:
        name, op, version = pred.group("name"), pred.group("op"), pred.group("version")
    elif _PLAIN_TOKEN.match(token):
        name = token
    else:
        raise ValueError(f"bad requirement token: {token!r}")
    entry = RequirementEntry(name=name, op=op, version=version)
    for part in parts[1:]:
        key, sep, value = part.partition("=")
        if not sep or key not in ("install", "probe") or not value:
            raise ValueError(f"bad directive in requirement line: {part!r}")
        setattr(entry, key, value)
    return entry


def parse_requirements(text: str) -> list[RequirementEntry]:
    entries = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        entries.append(parse_requirement_line(stripped))
    return entries


# ---------------------------------------------------------------- 版本语义

_VERSION_TOKEN = re.compile(r"(?<![A-Za-z0-9])[vV]?(\d+(?:\.\d+)*)")


def extract_version(output: str) -> str | None:
    match = _VERSION_TOKEN.search(output)
    return match.group(1) if match else None


def _version_tuple(value: str) -> tuple[int, ...] | None:
    stripped = value.strip()
    if stripped[:1] in ("v", "V"):
        stripped = stripped[1:]
    components = stripped.split(".")
    if not all(component.isdigit() for component in components):
        return None
    return tuple(int(component) for component in components)


def predicate_satisfied(measured: str | None, op: str | None, required: str | None) -> bool:
    if op is None:
        return measured is not None
    if measured is None:
        return False
    measured_tuple = _version_tuple(measured)
    required_tuple = _version_tuple(required or "")
    if measured_tuple is None or required_tuple is None:
        return False
    width = max(len(measured_tuple), len(required_tuple))
    measured_tuple = measured_tuple + (0,) * (width - len(measured_tuple))
    required_tuple = required_tuple + (0,) * (width - len(required_tuple))
    if op == ">=":
        return measured_tuple >= required_tuple
    if op == "<=":
        return measured_tuple <= required_tuple
    if op == ">":
        return measured_tuple > required_tuple
    if op == "<":
        return measured_tuple < required_tuple
    if op == "==":
        return measured_tuple == required_tuple
    raise ValueError(f"unknown operator: {op!r}")


# ---------------------------------------------------------------- build-id / slug

_BUILD_ID = re.compile(r"^(\d{4})\.(\d{2})\.(\d{2})-(\d+)$")


def allocate_build_id(builds_root: Path) -> str:
    """date-seq 分配, 锁内查重即建目录占位 (D015/D024)."""
    builds_root.mkdir(parents=True, exist_ok=True)
    today = time.strftime("%Y.%m.%d")
    with open(builds_root / ".build-id.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        seq = 0
        for child in builds_root.glob(f"{today}-*"):
            match = _BUILD_ID.match(child.name)
            if match:
                seq = max(seq, int(match.group(4)))
        while True:
            seq += 1
            build_id = f"{today}-{seq}"
            target = builds_root / build_id
            if not target.exists():
                target.mkdir(parents=True)
                return build_id


def _short_hash(project_id: str) -> str:
    return hashlib.sha1(project_id.encode()).hexdigest()[:8]


def resolve_slug(records_root: Path, repo_path: Path) -> tuple[str, str]:
    """slug 复用 use-worktree slug.py; 冲突加短 hash; base/display 保留 (D024/D039)."""
    repo = repo_path.resolve()
    if not repo.is_dir():
        raise EnvError(f"NO-REPO {repo}")
    project_id = str(repo)
    result = subprocess.run(
        [sys.executable, str(SLUG_SCRIPT), repo.name],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise EnvError(f"SLUG-FAIL {result.stderr.strip()}")
    match = re.search(r"^slug=(.+)$", result.stdout, re.MULTILINE)
    if not match:
        raise EnvError(f"SLUG-FAIL no slug= line in output: {result.stdout!r}")
    slug = match.group(1).strip()
    if slug in (BASE_SLUG, DISPLAY_SLUG):
        return f"{slug}-{_short_hash(project_id)}", project_id
    slug_root = records_root / slug
    if slug_root.is_dir():
        known = set()
        for manifest in sorted(slug_root.glob("builds/*/build.json")):
            try:
                known.add(json.loads(manifest.read_text()).get("project-id"))
            except (json.JSONDecodeError, OSError):
                continue
        if known and known != {project_id}:
            slug = f"{slug}-{_short_hash(project_id)}"
    return slug, project_id


# ---------------------------------------------------------------- Containerfile 生成

BASE_CONTAINERFILE = """\
# base 层: OS + pi CLI + skill 库全量 + fd/rg 等 bin (D014)
# 门禁类扩展留 host 不进容器 (D014); ~/AGENTS.md 与 ~/docs 为 host 环境文档不注入 (D023)
FROM docker.io/library/node:24-bookworm-slim

# 稳定层: 系统 bin 与 sshd (M03 镜像契约)
RUN apt-get update \\
    && apt-get install --no-install-recommends -y git openssh-server fd-find ripgrep jq python3 ca-certificates curl socat iproute2 \\
    && rm -rf /var/lib/apt/lists/* \\
    && ln -s /usr/bin/fdfind /usr/local/bin/fd

# 稳定层: uv (容器内 uv sync 重建依赖, host .venv 不可复用)
RUN curl -LsSf https://astral.sh/uv/install.sh | UV_INSTALL_DIR=/usr/local/bin sh

# 稳定层: pi CLI
RUN npm i -g @earendil-works/pi-coding-agent@1.2.0

# 稳定层: 客户端版本固定; 模板契约与解析器一起验收, 不临时追 latest.
RUN npm i -g @openai/codex@0.162.1 @moonshot-ai/kimi-code@2.1.1 @anthropic-ai/claude-code@2.1.332

# 稳定层: herdr (官方发布静态二进制, 不依赖 host 现状)
RUN curl -LsSf -o /usr/local/bin/herdr https://github.com/herdrdev/herdr/releases/download/v0.9.3/herdr-linux-x86_64 \
    && chmod 755 /usr/local/bin/herdr

# bolo 用户 + sshd host keys (home 与 host 字面相同, D018 字面复刻)
RUN useradd --create-home --shell /bin/bash bolo \\
    && ssh-keygen -A \\
    && mkdir -p /run/sshd \\
    && chmod 755 /run/sshd \\
    && sed -i 's/^#\\?PermitUserEnvironment.*/PermitUserEnvironment yes/' /etc/ssh/sshd_config

# 兼容审计标记: /home/bolo/.codex/config.toml 只允许 birth 固定快照生成,
# 主机同名文件绝不 COPY/烘入镜像.
# 通用 agent 初始化工具与版本契约. 镜像不含模板/路由/凭据.
COPY agent-tools/ /opt/swt-agent-config/
LABEL run.sandbox-worktree.agent-template-contract="2"
RUN printf '2\\n' > /etc/swt-agent-template-contract \\
    && mkdir -p /opt/swt-agent-bin /home/bolo/.codex /home/bolo/.kimi-code /home/bolo/.claude /home/bolo/.gemini \\
    && ln -s /home/bolo/.agents/skills /home/bolo/.claude/skills \\
    && for cli in pi codex kimi claude; do \\
        ln -s "$(readlink -f /usr/local/bin/$cli)" "/opt/swt-agent-bin/$cli"; \\
        rm "/usr/local/bin/$cli"; \\
        printf '#!/bin/sh\\nexec /usr/local/bin/uv run --no-project --offline python /opt/swt-agent-config/launch.py %s "$@"\\n' "$cli" > "/usr/local/bin/$cli"; \\
        chmod 755 "/usr/local/bin/$cli"; \\
    done \\
    && printf '#!/bin/sh\\nexec /usr/local/bin/uv run --no-project --offline python /opt/swt-agent-config/launch.py codex-d "$@"\\n' > /usr/local/bin/codex-d \\
    && chmod 755 /usr/local/bin/codex-d \\
    && chown -R bolo:bolo /home/bolo/.codex /home/bolo/.kimi-code /home/bolo/.claude /home/bolo/.gemini

# 官方 Antigravity CLI (agy): 版本钉扎 + 官方 manifest sha512 校验, 禁自动更新由
# 启动环境 AGY_CLI_DISABLE_AUTO_UPDATE 强制 (R2). 清单 URL/解析方式与校验逻辑
# 与官方 install.sh 一致 (只读存档其文本, 不执行安装脚本); manifest 版本与钉扎
# 不符或清单/二进制域名不可达时构建失败, 不安装其他版本. 支持标记仅在安装与
# 校验全部成功后写入, 不给无 agy 的镜像贴标记冒充支持.
ARG AGY_CLI_VERSION="1.5.24"
RUN set -eux; \\
    manifest=$(curl -fsSL "https://antigravity-cli-auto-updater-974169037036.us-central1.run.app/manifests/linux_amd64.json") || { echo "AGY-MANIFEST-UNREACHABLE 清单域名需单独批准网络, 构建中止"; exit 1; }; \\
    version=$(printf '%s' "$manifest" | sed -n 's/.*"version"[[:space:]]*:[[:space:]]*"\\([^"]*\\)".*/\\1/p'); \\
    url=$(printf '%s' "$manifest" | sed -n 's/.*"url"[[:space:]]*:[[:space:]]*"\\([^"]*\\)".*/\\1/p'); \\
    sha512=$(printf '%s' "$manifest" | sed -n 's/.*"sha512"[[:space:]]*:[[:space:]]*"\\([^"]*\\)".*/\\1/p'); \\
    [ -n "$url" ] && [ -n "$sha512" ] || { echo "AGY-MANIFEST-BAD"; exit 1; }; \\
    [ "$version" = "$AGY_CLI_VERSION" ] || { echo "AGY-PIN-MISMATCH manifest=$version pinned=$AGY_CLI_VERSION"; exit 1; }; \\
    curl -fsSL -o /tmp/agy-payload "$url" || { echo "AGY-DOWNLOAD-FAILED"; exit 1; }; \\
    echo "$sha512  /tmp/agy-payload" | sha512sum -c -; \\
    case "$url" in \\
      *.tar.gz*) tar -xzf /tmp/agy-payload -C /tmp antigravity; agy_binary=/tmp/antigravity ;; \\
      *) agy_binary=/tmp/agy-payload ;; \\
    esac; \\
    install -m 755 "$agy_binary" /opt/swt-agent-bin/agy; \\
    rm -rf /tmp/agy-payload /tmp/antigravity; \\
    printf '#!/bin/sh\\nexec /usr/local/bin/uv run --no-project --offline python /opt/swt-agent-config/launch.py agy "$@"\\n' > /usr/local/bin/agy; \\
    printf '#!/bin/sh\\nexec /usr/local/bin/uv run --no-project --offline python /opt/swt-agent-config/launch.py agy-d "$@"\\n' > /usr/local/bin/agy-d; \\
    chmod 755 /usr/local/bin/agy /usr/local/bin/agy-d; \\
    printf '1\\n' > /etc/swt-agy-support
LABEL run.sandbox-worktree.agy-support="1"

# F012: ssh 非交互 shell 的 PATH 须含 ~/.local/bin (herdr remote 把 binary
# 装到 ~/.local/bin 后, 远端 shell 要能解析). sshd 对每个会话重设 PATH 为
# 编译缺省, 镜像 ENV PATH 不生效, 必须烘进 sshd_config SetEnv.
# M08 D004/UD-03: 同一 SetEnv 行合并 XDG_RUNTIME_DIR (固定常量 1001, 与
# entrypoint 同源, UD-04 不走 ~/.ssh/environment); StreamLocalBindUnlink
# 治理残留 socket (如 pulse-b.sock), 不加 waypipe 残尸清理 (UD-12).
RUN printf 'SetEnv PATH=/home/bolo/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin XDG_RUNTIME_DIR=/tmp/xdg-1001\\n' >> /etc/ssh/sshd_config \
    && printf 'StreamLocalBindUnlink yes\\n' >> /etc/ssh/sshd_config

# 常变层: skill 公共资源 COPY; Pi 只复制交互/键位/扩展等公共设置;
# auth.json/sessions 不进镜像 (D018); AGENTS.md 不进镜像 (P1-6 母本制, birth 只读挂载);
# 门禁类扩展留 host (D043 stage 过滤)
COPY --chown=bolo:bolo skills/ /home/bolo/.agents/skills/
COPY --chown=bolo:bolo pi-agent/ /home/bolo/.pi/agent/

# skill 库内 pyproject 的依赖在容器内重建 (无锁文件先试 frozen 再回落)
RUN for p in $(find /home/bolo/.agents/skills -name pyproject.toml 2>/dev/null); do \\
        uv sync --project "$(dirname "$p")" --frozen || uv sync --project "$(dirname "$p")"; \\
    done \\
    && chown -R bolo:bolo /home/bolo/.agents /home/bolo/.pi

# 容器内端口固定 (22 ssh / 8800-8805 web 段 (8800 present, 8801 navigate) / 6080 noVNC);
# 宿主端口不钉, 诞生时 -p <容器端口> 动态分配 (D003)
EXPOSE 22 8800 8801 8802 8803 8804 8805 6080

# M08 D004: entrypoint 先以 bolo 属主 0700 建 XDG 运行时目录与 swt 信箱
# 目录 (UD-03 固定常量 1001), 再 exec sshd; CMD 由 entrypoint 取代.
RUN printf '#!/bin/sh\\ninstall -d -o bolo -g bolo -m 0700 /tmp/xdg-1001 /tmp/swt\\nif [ "$#" -gt 0 ]; then exec "$@"; fi\\nexec /usr/sbin/sshd -D -e\\n' > /usr/local/bin/swt-entrypoint \
    && chmod 755 /usr/local/bin/swt-entrypoint
ENTRYPOINT ["/usr/local/bin/swt-entrypoint"]
"""


def generate_base_containerfile() -> str:
    # 固定版本/manifest/支持标记与生成器常量漂移时立即失败, 不生成可漂移的镜像定义.
    if AGY_CLI_VERSION not in BASE_CONTAINERFILE or AGY_MANIFEST_BASE_URL not in BASE_CONTAINERFILE \
            or f"{AGY_SUPPORT_LABEL}=\"1\"" not in BASE_CONTAINERFILE \
            or f"@anthropic-ai/claude-code@{CLAUDE_CODE_VERSION}" not in BASE_CONTAINERFILE \
            or "ln -s /home/bolo/.agents/skills /home/bolo/.claude/skills" not in BASE_CONTAINERFILE:
        raise EnvError("AGY-PIN-DRIFT base Containerfile 与固定 agy/claude 版本或支持标记不一致")
    return BASE_CONTAINERFILE


def generate_project_containerfile(
    base_ref: str, base_digest: str, requirements: list[RequirementEntry]
) -> str:
    """项目层: FROM base@digest + install 指令按序 (fat 分层由清单作者保证, 生成器保序)."""
    lines = [f"FROM {base_ref}@{base_digest}"]
    for entry in requirements:
        if entry.install:
            lines.append(f"RUN {entry.install}")
    # F013 兜底: install 步骤多以 root 跑且 HOME 可能指 bolo, 收尾统一归还
    # home 属主, 把 "home 内全归 bolo" 固化为镜像级不变量, 不靠逐目录打地鼠
    lines.append("RUN chown -R bolo:bolo /home/bolo")
    return "\n".join(lines) + "\n"


def stage_context(context_dir: Path, skills_dir: Path, pi_agent_dir: Path) -> None:
    """通用构建上下文: 不含模型模板/路由/凭据/会话/信任答案.
    公共 Pi 资源延续既有门禁扩展过滤, 递归拒绝符号链接."""
    if not skills_dir.is_dir():
        raise EnvError(f"NO-SKILLS-DIR {skills_dir}")
    if not pi_agent_dir.is_dir():
        raise EnvError(f"NO-PI-AGENT-DIR {pi_agent_dir}")
    context_dir.mkdir(parents=True, exist_ok=True)
    staged_skills = context_dir / "skills"
    if staged_skills.exists():
        shutil.rmtree(staged_skills)
    shutil.copytree(skills_dir, staged_skills, ignore=IGNORE_SKILLS)

    def ignore_pi_agent(directory: str, names: list[str]) -> list[str]:
        hits = list(IGNORE_PI_AGENT(directory, names))
        hits.extend(IGNORE_HOST_ONLY_EXT(directory, names))
        return hits

    # copytree dirs_exist_ok 会留下上轮模型/凭据, 不复用 Pi staging.
    staged_pi = context_dir / "pi-agent"
    if staged_pi.exists():
        shutil.rmtree(staged_pi)
    staged_pi.mkdir()
    for name in ("keybindings.json", "extensions", "themes", "prompts"):
        source = pi_agent_dir / name
        if source.is_symlink():
            raise EnvError("PI-RESOURCE-SYMLINK 公共资源须先审查, 不跟随主机符号链接")
        if source.is_dir():
            if any(p.is_symlink() for p in source.rglob("*")):
                raise EnvError("PI-RESOURCE-SYMLINK 公共资源内有符号链接, 须用户审查")
            shutil.copytree(source, staged_pi / name, ignore=ignore_pi_agent)
        elif source.is_file():
            shutil.copy2(source, staged_pi / name)
    settings_path = pi_agent_dir / "settings.json"
    if settings_path.is_symlink():
        raise EnvError("PI-RESOURCE-SYMLINK 公共设置是符号链接, 须用户审查")
    try:
        settings = json.loads(settings_path.read_text()) if settings_path.is_file() else {}
        if not isinstance(settings, dict):
            raise ValueError()
    except (OSError, ValueError):
        raise EnvError("BAD-PI-SETTINGS 主机公共设置不可解析") from None
    public = {k: v for k, v in settings.items() if k in PUBLIC_PI_SETTINGS}
    (staged_pi / "settings.json").write_text(json.dumps(public, indent=2) + "\n")
    tools_dir = context_dir / "agent-tools"
    if tools_dir.exists():
        shutil.rmtree(tools_dir)
    tools_dir.mkdir()
    scripts = Path(__file__).resolve().parent
    shutil.copytree(scripts / "agent_config", tools_dir / "agent_config", ignore=IGNORE_SKILLS)
    shutil.copy2(scripts / "agent-runtime.py", tools_dir / "runtime.py")
    shutil.copy2(scripts / "agent-launch.py", tools_dir / "launch.py")
    # 只读能力标记: 宿主预检按它判断镜像内工具支持哪些动作, 不必猜源码布局.
    (tools_dir / "agent-tool-actions").write_text("\n".join(TOOL_ACTIONS) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- podman 接缝

def run_podman(args: list[str], check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(["podman", *args], capture_output=True, text=True, check=False)
    if check and result.returncode != 0:
        raise RuntimeError(f"podman {' '.join(args)} failed: {result.stderr.strip()}")
    return result


def podman_build(context: Path, containerfile: Path, tags: list[str],
                 labels: dict[str, str]) -> str:
    cmd = ["build", "-q", "-f", str(containerfile), str(context)]
    for tag in tags:
        cmd += ["-t", tag]
    for key, value in labels.items():
        cmd += ["--label", f"{key}={value}"]
    result = run_podman(cmd)
    return result.stdout.strip().splitlines()[-1].strip()


def image_inspect(ref: str, template: str) -> str:
    return run_podman(["inspect", ref, "--format", template]).stdout.strip()


def resolve_base(base_ref: str) -> tuple[str, str, str]:
    """当前 base = 该 reference 下 build-id 最新的镜像 → (digest, build-id, image_id)."""
    listing = run_podman(
        ["images", "--no-trunc", "--format", "{{.ID}} {{.Repository}} {{.Tag}}"]
    ).stdout
    seen: dict[str, list[str]] = {}
    for line in listing.splitlines():
        image_id, repository, _tag = (line.split(None, 2) + ["", ""])[:3]
        if repository == base_ref:
            seen.setdefault(image_id, []).append(line)
    best: tuple[tuple[int, ...], str, str] | None = None
    for image_id in seen:
        build_id = image_inspect(
            image_id, '{{index .Labels "%s.build-id"}}' % LABEL_PREFIX
        )
        # images --no-trunc 给 sha256: 前缀, build -q 给裸 hex; 归一化后再比
        normalized = image_id.removeprefix("sha256:")
        match = _BUILD_ID.match(build_id)
        if not match:
            continue
        key = tuple(int(part) for part in match.groups())
        if best is None or key > best[0]:
            best = (key, normalized, build_id)
    if best is None:
        raise EnvError(f"NO-BASE {base_ref}")
    digest = image_inspect(best[1], "{{.Digest}}")
    return digest, best[2], best[1]


def resolve_display(base_ref: str, display_ref: str) -> tuple[str, str, str]:
    """当前 display = base-digest == 当前 base 的镜像中 build-id 最新者
    → (digest, build-id, image_id). D039 匹配谓词: display 层自身必须
    基于当前 base; base 更新后旧 display 自然淘汰 (报 DISPLAY-STALE)."""
    base_digest, _base_build_id, _base_image_id = resolve_base(base_ref)
    listing = run_podman(
        ["images", "--no-trunc", "--format", "{{.ID}} {{.Repository}}"]
    ).stdout
    seen: dict[str, str] = {}
    for line in listing.splitlines():
        fields = line.split(None, 1)
        if len(fields) == 2 and fields[1] == display_ref:
            seen[fields[0].removeprefix("sha256:")] = fields[1]
    best: tuple[tuple[int, ...], str, str] | None = None
    for image_id in seen:
        info = image_inspect(
            image_id,
            '{{index .Labels "%s.build-id"}}|{{index .Labels "%s.base-digest"}}'
            % (LABEL_PREFIX, LABEL_PREFIX),
        )
        build_id, _, base_label = info.partition("|")
        match = _BUILD_ID.match(build_id)
        if not match or base_label != base_digest:
            continue
        key = tuple(int(part) for part in match.groups())
        if best is None or key > best[0]:
            best = (key, image_id, build_id)
    if best is None:
        stale = [
            image_id for image_id in seen
            if _BUILD_ID.match(image_inspect(
                image_id, '{{index .Labels "%s.build-id"}}' % LABEL_PREFIX))
        ]
        if stale:
            raise EnvError(
                f"DISPLAY-STALE {display_ref}: 现有 display 层基于旧 base, "
                "请先 build-display 重建 (D039)"
            )
        raise EnvError(f"NO-DISPLAY {display_ref}: 请先 build-display (D039)")
    digest = image_inspect(best[1], "{{.Digest}}")
    return digest, best[2], best[1]


def build_id_sort_key(build_id: str) -> tuple[int, ...]:
    match = _BUILD_ID.match(build_id)
    if not match:
        return (0,)
    return tuple(int(part) for part in match.groups())


def probe_image(image: str, entry: RequirementEntry) -> str | None:
    """镜像内实测版本: probe 缺省 <name> --version, 取输出首个版本 token."""
    command = entry.probe or f"{entry.name} --version"
    result = subprocess.run(
        ["podman", "run", "--rm", image, "sh", "-c", command],
        capture_output=True, text=True, check=False, timeout=300,
    )
    return extract_version(result.stdout + result.stderr)


def measure(image: str, entries: list[RequirementEntry]) -> dict[str, str | None]:
    return {entry.name: probe_image(image, entry) for entry in entries}


def parse_contents(text: str) -> dict[str, str]:
    contents: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        name, sep, value = stripped.partition(":")
        if not sep:
            continue
        name = name.strip()
        if name in HEADER_KEYS:
            continue
        contents[name] = value.strip()
    return contents


def contents_text(build_id: str, project_id: str, image_ref: str,
                  measured: dict[str, str | None]) -> str:
    lines = [
        "# contents.md — 构建后实测版本清单 (D015)",
        f"build-id: {build_id}",
        f"project-id: {project_id}",
        f"image-ref: {image_ref}",
        f"measured-at: {time.strftime('%Y-%m-%dT%H:%M:%S')}",
    ]
    for name, version in measured.items():
        lines.append(f"{name}: {version if version is not None else 'MISSING'}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- 流程

def verify_entries(entries: list[RequirementEntry],
                   measured: dict[str, str | None]) -> list[str]:
    failures = []
    for entry in entries:
        version = measured.get(entry.name)
        if not predicate_satisfied(version, entry.op, entry.version):
            failures.append(
                f"VERIFY-FAIL {entry.name}: measured={version!r} "
                f"required={entry.op or 'present'}{entry.version or ''}"
            )
    return failures


def write_build_manifest(record_dir: Path, *, kind: str, project_id: str, slug: str,
                         build_id: str, image_ref: str, digest: str,
                         contents_digest: str, base_ref: str, base_digest: str | None,
                         label_keys: list[str]) -> None:
    manifest = {
        "version": 1,
        "kind": kind,
        "project-id": project_id,
        "slug": slug,
        "build-id": build_id,
        "image-ref": image_ref,
        "digest": digest,
        "contents-digest": contents_digest,
        "base-ref": base_ref,
        "base-digest": base_digest,
        "label-keys": label_keys,
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    (record_dir / "build.json").write_text(json.dumps(manifest, indent=2) + "\n")


def cmd_build_base(args: argparse.Namespace) -> int:
    prefix: str = args.prefix
    base_ref = args.base_ref or f"{prefix}/base"
    skills_dir = Path(args.skills_dir).expanduser()
    pi_agent_dir = Path(args.pi_agent_dir).expanduser()
    records_root = Path(args.records_root).expanduser()
    requirements_text = (
        Path(args.requirements).read_text()
        if args.requirements else DEFAULT_BASE_REQUIREMENTS
    )
    entries = parse_requirements(requirements_text)
    project_id, slug = BASE_SLUG, BASE_SLUG

    builds_root = records_root / slug / "builds"
    build_id = allocate_build_id(builds_root)
    record_dir = builds_root / build_id
    context_dir = record_dir / "context"
    stage_context(context_dir, skills_dir, pi_agent_dir)
    (record_dir / "requirements.md").write_text(requirements_text)
    containerfile = record_dir / "Containerfile"
    containerfile.write_text(generate_base_containerfile())

    print(f"[BUILD] phase-1 build {base_ref} (unstable id)")
    image_id = podman_build(context_dir, containerfile, [], {})

    measured = measure(image_id, entries)
    failures = verify_entries(entries, measured)
    if failures:
        (record_dir / "probe-report.txt").write_text(
            "\n".join(failures) + "\n" + json.dumps(measured, indent=2) + "\n"
        )
        # 不删除镜像 ID: 缓存可能与既有 tag/容器共用.
        for failure in failures:
            print(failure, file=sys.stderr)
        return 1

    image_ref = f"{base_ref}:{build_id}"
    contents = contents_text(build_id, project_id, image_ref, measured)
    (record_dir / "contents.md").write_text(contents)
    contents_digest = hashlib.sha256(contents.encode()).hexdigest()
    label_keys = ["schema-version", "contents-digest", "build-id", "agent-template-contract"]
    podman_build(context_dir, containerfile, [image_ref], {
        f"{LABEL_PREFIX}.schema-version": SCHEMA_VERSION,
        f"{LABEL_PREFIX}.contents-digest": contents_digest,
        f"{LABEL_PREFIX}.build-id": build_id,
        CONTRACT_LABEL: str(CONTRACT),
    })
    # phase-1 保留为缓存, 不删可能被现有 tag/容器引用的 ID.
    digest = image_inspect(image_ref, "{{.Digest}}")
    write_build_manifest(
        record_dir, kind="base", project_id=project_id, slug=slug, build_id=build_id,
        image_ref=image_ref, digest=digest, contents_digest=contents_digest,
        base_ref=base_ref, base_digest=None, label_keys=label_keys,
    )
    print(f"kind=base")
    print(f"build-id={build_id}")
    print(f"image={image_ref}")
    print(f"digest={digest}")
    print(f"record={record_dir}")
    return 0


def _build_child_layer(
    *, kind: str, slug: str, project_id: str,
    parent_ref: str, parent_digest: str, parent_build_id: str,
    parent_image_id: str,
    requirements_text: str, entries: list[RequirementEntry],
    records_root: Path, image_ref_prefix: str,
) -> int:
    """display/项目层共用构建 (D039): FROM parent@digest + install 指令按序,
    实测验证, 贴标签 (base-digest = 直接父层 digest, 匹配谓词对象).
    display 层 slug=display 落 records/display/; 项目层 slug 随项目."""
    # 不给旧父镜像重新贴新契约标签, 也不执行旧模型配置 install 条目.
    marker = image_inspect(parent_image_id, '{{index .Labels "' + CONTRACT_LABEL + '"}}')
    if marker != str(CONTRACT):
        raise EnvError(f"AGENT-CONTRACT 需要契约 {CONTRACT} 的新父镜像, 不复用旧 base/display")
    if any(entry.name in {"codex-config", "pi-config", "kimi-config", "kimi-code-config", "claude-config", "claude-code-config"} for entry in entries):
        raise EnvError("MODEL-CONFIG-IN-IMAGE 模型配置只走 birth 模板, 不执行镜像静态模型配置条目")
    builds_root = records_root / slug / "builds"
    build_id = allocate_build_id(builds_root)
    record_dir = builds_root / build_id
    context_dir = record_dir / "context"
    context_dir.mkdir(parents=True, exist_ok=True)
    (record_dir / "requirements.md").write_text(requirements_text)
    containerfile = record_dir / "Containerfile"
    containerfile.write_text(
        generate_project_containerfile(parent_ref, parent_digest, entries)
    )
    image_ref = f"{image_ref_prefix}:{build_id}"

    print(f"[BUILD] phase-1 build from {parent_ref}@{parent_digest} (parent {parent_build_id})")
    image_id = podman_build(context_dir, containerfile, [], {})

    measured = measure(image_id, entries)
    failures = verify_entries(entries, measured)
    if failures:
        (record_dir / "probe-report.txt").write_text(
            "\n".join(failures) + "\n" + json.dumps(measured, indent=2) + "\n"
        )
        # 不删除失败构建的共享缓存 ID.
        for failure in failures:
            print(failure, file=sys.stderr)
        return 1

    contents = contents_text(build_id, project_id, image_ref, measured)
    (record_dir / "contents.md").write_text(contents)
    contents_digest = hashlib.sha256(contents.encode()).hexdigest()
    label_keys = ["schema-version", "contents-digest", "build-id", "base-digest", "agent-template-contract"]
    labels = {
        f"{LABEL_PREFIX}.schema-version": SCHEMA_VERSION,
        f"{LABEL_PREFIX}.contents-digest": contents_digest,
        f"{LABEL_PREFIX}.build-id": build_id,
        f"{LABEL_PREFIX}.base-digest": parent_digest,
        CONTRACT_LABEL: str(CONTRACT),
    }
    if kind == "project":
        labels[f"{LABEL_PREFIX}.project-id"] = project_id
        label_keys.insert(0, "project-id")
    podman_build(context_dir, containerfile, [image_ref], labels)
    # 不删除共享缓存 ID, 旧镜像/现有容器完全不动.
    digest = image_inspect(image_ref, "{{.Digest}}")
    write_build_manifest(
        record_dir, kind=kind, project_id=project_id, slug=slug, build_id=build_id,
        image_ref=image_ref, digest=digest, contents_digest=contents_digest,
        base_ref=parent_ref, base_digest=parent_digest, label_keys=label_keys,
    )
    print(f"kind={kind}")
    if kind == "project":
        print(f"slug={slug}")
        print(f"project-id={project_id}")
    print(f"build-id={build_id}")
    print(f"image={image_ref}")
    print(f"digest={digest}")
    print(f"record={record_dir}")
    return 0


def cmd_build_display(args: argparse.Namespace) -> int:
    """display 层构建 (D039): FROM 当前 base, 内容缺省 requirements-browser.md.
    记录落 <records-root>/display/builds/<build-id>/; 只在用户明说时运行."""
    prefix: str = args.prefix
    base_ref = args.base_ref or f"{prefix}/base"
    display_ref = args.display_ref or f"{prefix}/display"
    records_root = Path(args.records_root).expanduser()
    requirements_path = (
        Path(args.requirements).expanduser() if args.requirements
        else DEFAULT_DISPLAY_REQUIREMENTS
    )
    try:
        requirements_text = requirements_path.read_text()
    except OSError as error:
        raise EnvError(f"BAD-REQUIREMENTS {error}")
    try:
        entries = parse_requirements(requirements_text)
    except ValueError as error:
        raise EnvError(f"BAD-REQUIREMENTS {error}")

    base_digest, base_build_id, base_image_id = resolve_base(base_ref)
    return _build_child_layer(
        kind="display", slug=DISPLAY_SLUG, project_id=DISPLAY_SLUG,
        parent_ref=base_ref, parent_digest=base_digest,
        parent_build_id=base_build_id, parent_image_id=base_image_id,
        requirements_text=requirements_text, entries=entries,
        records_root=records_root, image_ref_prefix=display_ref,
    )


def cmd_build(args: argparse.Namespace) -> int:
    prefix: str = args.prefix
    base_ref = args.base_ref or f"{prefix}/base"
    display_ref = args.display_ref or f"{prefix}/display"
    records_root = Path(args.records_root).expanduser()
    repo_path = Path(args.repo).expanduser()
    if not args.requirements:
        raise EnvError("REQUIREMENTS-REQUIRED --requirements <file>")
    requirements_path = Path(args.requirements).expanduser()
    try:
        requirements_text = requirements_path.read_text()
    except OSError as error:
        raise EnvError(f"BAD-REQUIREMENTS {error}")
    try:
        entries = parse_requirements(requirements_text)
    except ValueError as error:
        raise EnvError(f"BAD-REQUIREMENTS {error}")

    display_digest, display_build_id, display_image_id = resolve_display(base_ref, display_ref)
    slug, project_id = resolve_slug(records_root, repo_path)
    return _build_child_layer(
        kind="project", slug=slug, project_id=project_id,
        parent_ref=display_ref, parent_digest=display_digest,
        parent_build_id=display_build_id, parent_image_id=display_image_id,
        requirements_text=requirements_text, entries=entries,
        records_root=records_root, image_ref_prefix=f"{prefix}/{slug}",
    )


def cmd_match(args: argparse.Namespace) -> int:
    prefix: str = args.prefix
    base_ref = args.base_ref or f"{prefix}/base"
    display_ref = args.display_ref or f"{prefix}/display"
    records_root = Path(args.records_root).expanduser()
    repo_path = Path(args.repo).expanduser()
    if not args.requirements:
        raise EnvError("REQUIREMENTS-REQUIRED --requirements <file>")
    try:
        entries = parse_requirements(Path(args.requirements).expanduser().read_text())
    except (OSError, ValueError) as error:
        raise EnvError(f"BAD-REQUIREMENTS {error}")

    base_digest, _base_build_id, _base_image_id = resolve_base(base_ref)
    slug, project_id = resolve_slug(records_root, repo_path)
    # D039 匹配谓词: 项目层候选的 base-digest 必须 == 当前 display 层 digest
    # (display 缺失/过期 → 无候选, 报 BUILD-NEW + reason, 由 build 前置挡住)
    try:
        display_digest, _display_build_id, _display_image_id = resolve_display(base_ref, display_ref)
    except EnvError as error:
        print("verdict=BUILD-NEW")
        print(f"reason=no-display:{error}")
        print(f"slug={slug}")
        print(f"project-id={project_id}")
        return 0

    listing = run_podman(
        ["images", "--filter", f"label={LABEL_PREFIX}.project-id={project_id}",
         "--format", "{{.ID}}"]
    ).stdout
    digest_map: dict[str, dict] = {}
    for image_id in listing.split():
        info = image_inspect(
            image_id,
            "{{.Digest}}|{{index .Labels \"%s.build-id\"}}|"
            "{{index .Labels \"%s.contents-digest\"}}|{{.RepoTags}}"
            % (LABEL_PREFIX, LABEL_PREFIX),
        )
        digest, build_id, contents_digest, tags = info.split("|", 3)
        if not build_id:
            continue
        candidate = digest_map.setdefault(
            digest,
            {"build-id": build_id, "contents-digest": contents_digest,
             "tags": [], "id": image_id},
        )
        candidate["tags"] += tags.strip("[]").split()

    order = sorted(digest_map.items(),
                   key=lambda item: build_id_sort_key(item[1]["build-id"]),
                   reverse=True)
    for digest, candidate in order:
        build_id = candidate["build-id"]
        if image_inspect(candidate["id"], '{{index .Labels "' + CONTRACT_LABEL + '"}}') != str(CONTRACT):
            print(f"reason=agent-contract:{build_id}")
            continue
        # agy 支持标记与 birth 门禁同源: 新沙盒默认要求 agy, 不产生 match REUSE
        # 而 birth 又拒绝的矛盾 (标签随 FROM 继承, 旧 base 链的子层也没有该标记).
        if image_inspect(candidate["id"], '{{index .Labels "' + AGY_SUPPORT_LABEL + '"}}') != "1":
            print(f"reason=agy-support:{build_id}")
            continue
        contents_path = records_root / slug / "builds" / build_id / "contents.md"
        if not contents_path.is_file():
            print(f"reason=record-missing:{build_id}")
            continue
        contents_bytes = contents_path.read_bytes()
        actual_digest = hashlib.sha256(contents_bytes).hexdigest()
        if candidate["contents-digest"] != actual_digest:
            print(f"reason=digest-mismatch:{build_id}")
            continue
        contents = parse_contents(contents_bytes.decode())
        ok = True
        for entry in entries:
            version = contents.get(entry.name)
            if version is None:
                print(f"reason=missing:{entry.name}")
                ok = False
            elif not predicate_satisfied(version, entry.op, entry.version):
                print(f"reason=version:{entry.name}")
                ok = False
        if not ok:
            continue
        base_label = candidate.get("base-digest")
        if base_label is None:
            info = image_inspect(
                candidate["id"],
                '{{index .Labels "%s.base-digest"}}' % LABEL_PREFIX,
            )
            candidate["base-digest"] = base_label = info.strip()
        if base_label != display_digest:
            print(f"reason=parent-digest:{build_id}")
            continue
        wanted = f"{prefix}/{slug}:{build_id}"
        image = wanted if wanted in candidate["tags"] else (
            candidate["tags"][0] if candidate["tags"] else digest
        )
        print(f"verdict=REUSE")
        print(f"digest={digest}")
        print(f"image={image}")
        print(f"build-id={build_id}")
        print(f"slug={slug}")
        print(f"project-id={project_id}")
        return 0
    print(f"verdict=BUILD-NEW")
    print(f"slug={slug}")
    print(f"project-id={project_id}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    for name in ("build-base", "build-display", "match", "build"):
        sub = subparsers.add_parser(name)
        sub.add_argument("--records-root",
                         default=str(Path.home() / ".agents" / "sandbox-worktree"))
        sub.add_argument("--prefix", default=DEFAULT_PREFIX)
        sub.add_argument("--base-ref", default=None)
        if name in ("build-display", "match", "build"):
            sub.add_argument("--display-ref", default=None)
        if name == "build-base":
            sub.add_argument("--skills-dir", default=str(DEFAULT_SKILLS_DIR))
            sub.add_argument("--pi-agent-dir", default=str(DEFAULT_PI_AGENT_DIR))
            sub.add_argument("--requirements", default=None)
        if name == "build-display":
            sub.add_argument("--requirements", default=None)
        if name in ("match", "build"):
            sub.add_argument("--repo")
            sub.add_argument("--requirements")
        sub.set_defaults(handler={
            "build-base": cmd_build_base,
            "build-display": cmd_build_display,
            "match": cmd_match,
            "build": cmd_build,
        }[name])

    args = parser.parse_args(argv)
    try:
        return args.handler(args)
    except EnvError as error:
        print(str(error), file=sys.stderr)
        return 2
    except RuntimeError as error:
        print(f"PODMAN-FAIL {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
