"""Claude Code: 经由 CLIProxyAPI 网关接入, 密钥由启动入口只注入子进程环境."""
from __future__ import annotations

from .common import pretty


def gateway_root(base_url: str) -> str:
    """CLIProxyAPI 对 Claude Code 使用根地址 (不含尾部 /v1), Anthropic SDK 自拼 /v1/messages."""
    return base_url[:-3] if base_url.endswith("/v1") else base_url


def render(template, catalog):
    del catalog
    defaults = template["defaults"]["claude"]
    model = defaults["model"]
    opus = defaults.get("opus", model)
    sonnet = defaults.get("sonnet", model)
    haiku = defaults.get("haiku", model)
    settings = {
        "$schema": "https://json.schemastore.org/claude-code-settings.json",
        "env": {
            "ANTHROPIC_BASE_URL": gateway_root(template["base_url"]),
            "CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY": "1",
            "ANTHROPIC_DEFAULT_OPUS_MODEL": opus,
            "ANTHROPIC_DEFAULT_SONNET_MODEL": sonnet,
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": haiku,
            "API_TIMEOUT_MS": "600000",
            "BASH_DEFAULT_TIMEOUT_MS": "600000",
            "BASH_MAX_TIMEOUT_MS": "600000",
            "CLAUDE_API_TIMEOUT": "600000",
            "CLAUDE_CODE_MAX_CONTEXT_TOKENS": "200000",
            "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE": "95",
            "DISABLE_TELEMETRY": "1",
            "MCP_TIMEOUT": "30000",
            "MCP_TOOL_TIMEOUT": "600000",
        },
        "permissions": {
            "allow": [],
            "deny": [],
            "defaultMode": "bypassPermissions",
        },
        "model": model,
        "hooks": {},
        "worktree": {
            "baseRef": "fresh",
        },
        "effortLevel": "high",
        "skipDangerousModePermissionPrompt": True,
        "skipWorkflowUsageWarning": True,
        "verbose": True,
        "autoCompactEnabled": True,
    }
    return {".claude/settings.json": pretty(settings)}
