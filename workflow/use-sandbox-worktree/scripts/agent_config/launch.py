"""固定 agent 入口, 不需要 shell source, 不把秘密放进 argv."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from .common import (CONTRACT, HOME, KEY_PATH, READY_PATH, TemplateError,
                     agy_env, claude_env, client_env, private_json, valid_key)
from .runtime import REAL_BIN_DIR, checked_path


def launch_env(home: Path, env: dict[str, str], *, client: str = "") -> dict[str, str]:
    ready = json.loads(checked_path(home, READY_PATH).read_text())
    if ready.get("contract") != CONTRACT or not ready.get("snapshot-digest"):
        raise TemplateError("新容器 agent 模板尚未验收完成")
    key = valid_key(private_json(checked_path(home, KEY_PATH))["client_api_key"])
    if client == "claude":
        return claude_env(env, key, home=home)
    return client_env(env, key, home=home)


# 入口名 -> (真实客户端, 固定默认参数). codex-d 是免审批/免沙箱的固定快捷入口,
# 仍走同一模板凭据与检查, 不另存 Key, 也不经 shell 拼接参数.
# claude 走同一模板共享网关 Key (经 ANTHROPIC_AUTH_TOKEN 注入子进程), 免审批与
# 模型配置由 birth 渲染进 ~/.claude/settings.json.
# agy-d 精确等于 agy --dangerously-skip-permissions (R1): 只改 agy 客户端权限确认,
# 固定参数在用户参数前; agy 系入口走独立凭据 (Google 订阅), 不读网关 Key.
ENTRIES = {
    "pi": ("pi", ()),
    "codex": ("codex", ()),
    "kimi": ("kimi", ()),
    "claude": ("claude", ()),
    "codex-d": ("codex", ("--dangerously-bypass-approvals-and-sandbox",)),
    "agy": ("agy", ()),
    "agy-d": ("agy", ("--dangerously-skip-permissions",)),
}
AGY_ENTRIES = frozenset({"agy", "agy-d"})


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        entry = args[0] if args else ""
        if entry not in ENTRIES:
            raise TemplateError("未知 agent 入口")
        cli, defaults = ENTRIES[entry]
        user = args[1:]
        rest = [*defaults, *user]
        binary = str(REAL_BIN_DIR / cli)
        if entry in AGY_ENTRIES:
            env = agy_env(dict(os.environ), home=HOME)
        elif user in (["--version"], ["--help"]):
            # 纯元数据入口用于无凭据的镜像版本探测, 不允许夹带任务.
            from .common import filtered_env
            env, _ = filtered_env(dict(os.environ))
        else:
            env = launch_env(HOME, dict(os.environ), client=cli)
        os.execve(binary, [binary, *rest], env)
    except Exception:
        if entry in AGY_ENTRIES:
            print("FAIL agy 启动前置不满足, 不启动、不回退", file=sys.stderr)
        else:
            print("FAIL agent 模板未就绪/凭据不可读, 不启动、不回退", file=sys.stderr)
        return 2
