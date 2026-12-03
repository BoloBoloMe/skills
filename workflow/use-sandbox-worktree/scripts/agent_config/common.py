"""共享契约. 不访问主机配置, 不执行模板字符串."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path

CONTRACT = 2
# 容器内工具支持的动作; 镜构建时写入 /opt/swt-agent-config/agent-tool-actions 供只读能力探针.
# token 是 agy 登录凭据副本动作, 只在带 agy 支持标记的新镜像内可用 (运行时另查 /etc/swt-agy-support).
TOOL_ACTIONS = ("install", "check", "state", "validate", "token")
IMAGE_ID_RE = r"sha256:[0-9a-f]{64}"


def normalize_image_id(value) -> str:
    """统一镜像 ID 形态: podman 容器 .Image 与部分 inspect 输出给 64 位裸 ID."""
    if not isinstance(value, str) or not value:
        return ""
    if re.fullmatch(IMAGE_ID_RE, value):
        return value
    return "sha256:" + value if re.fullmatch(r"[0-9a-f]{64}", value) else ""
CONTRACT_LABEL = "run.sandbox-worktree.agent-template-contract"
CONTAINER_LABEL = "sandbox-worktree.agent-template-contract"
TOKEN_LABEL = "sandbox-worktree.creation-token"
DIGEST_LABEL = "sandbox-worktree.agent-template-digest"
TOOL_DIR = "/opt/swt-agent-config"
HOME = Path("/home/bolo")
KEY_ENV = "SWT_AGENT_CLIENT_KEY"
KEY_PATH = ".config/swt-agent/client-key.json"
READY_PATH = ".config/swt-agent/ready.json"
SNAPSHOT_PATH = ".config/swt-agent/snapshot.json"
# agy 登录凭据副本 (R2/R3): 容器内与宿主同路径, 只由容器维护, 不回写宿主.
AGY_TOKEN_REL = ".gemini/antigravity-cli/antigravity-oauth-token"
AGY_SUPPORT_FILE = Path("/etc/swt-agy-support")
# 登录凭据是整文件复制, 上限远小于初始化 JSON 输入上限.
AGY_TOKEN_MAX = 1024 * 1024
# 容器内 token/check 动作的固定拒绝文案: 宿主白名单与容器实现同源引用, 改字只改这里.
AGY_ERR_UNSUPPORTED_IMAGE = "容器镜像无 agy 支持, 不接受凭据注入"
AGY_ERR_EMPTY = "凭据内容为空, 不注入"
AGY_ERR_INPUT_TOO_LARGE = "agy 凭据输入过大"
AGY_ERR_BAD_ARGS = "agy 凭据动作参数非法"
AGY_ERR_UNSUPPORTED_ACTION = "初始化工具仅用于契约匹配的新容器"
AGY_ERR_SYMLINK = "客户端目录/文件不得是符号链接"
AGY_ERR_TARGET_NOT_REGULAR = "容器 agy 凭据路径不是普通文件, 拒绝注入"
AGY_ERR_TARGET_PERMS = "容器 agy 凭据权限不安全, 拒绝注入"
AGY_ERR_TARGET_OWNER = "容器 agy 凭据属主不安全, 拒绝注入"
AGY_ERR_TARGET_EXISTS = "容器 agy 凭据路径已存在, 不覆盖"
AGY_ERR_DIR_OPEN = "容器 agy 凭据目录不能安全打开, 未写入"
# 宿主记录的副本状态 (agy.auth, item6 状态定义一处闭合) 与容器只读探测状态.
AGY_AUTH_STATUSES = ("absent", "injected", "exists", "updated")
AGY_COPY_STATES = ("missing", "legal", "illegal")

# 点名模型凭据/模型路由/配置路径, 不用 *_KEY 泛匹配误删业务变量.
MODEL_ENV = frozenset("""
SWT_AGENT_CLIENT_KEY CLIPROXYAPI_KEY CHANG_ZHI_AI_WORK
ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN ANTHROPIC_OAUTH_TOKEN ANTHROPIC_BASE_URL
ANTHROPIC_FEDERATION_RULE_ID ANTHROPIC_ORGANIZATION_ID ANTHROPIC_IDENTITY_TOKEN_FILE
OPENAI_API_KEY OPENAI_BASE_URL OPENAI_ORG_ID OPENAI_PROJECT_ID CODEX_API_KEY CODEX_HOME
DEEPSEEK_API_KEY NVIDIA_API_KEY GEMINI_API_KEY GOOGLE_API_KEY MISTRAL_API_KEY
GROQ_API_KEY CEREBRAS_API_KEY XAI_API_KEY OPENROUTER_API_KEY AI_GATEWAY_API_KEY
ZAI_API_KEY ZAI_CODING_CN_API_KEY OPENCODE_API_KEY RADIUS_API_KEY TYPESAFE_API_KEY
HF_TOKEN FIREWORKS_API_KEY TOGETHER_API_KEY BASETEN_API_KEY KIMI_API_KEY KIMI_BASE_URL
KIMI_CODE_HOME KIMI_CONFIG_FILE META_API_KEY MINIMAX_API_KEY MINIMAX_CN_API_KEY
MOONSHOT_API_KEY QWEN_TOKEN_PLAN_API_KEY QWEN_TOKEN_PLAN_CN_API_KEY XIAOMI_API_KEY
XIAOMI_TOKEN_PLAN_CN_API_KEY XIAOMI_TOKEN_PLAN_AMS_API_KEY XIAOMI_TOKEN_PLAN_SGP_API_KEY
AZURE_OPENAI_API_KEY AZURE_OPENAI_BASE_URL AZURE_OPENAI_RESOURCE_NAME
AZURE_OPENAI_DEPLOYMENT_NAME_MAP AZURE_OPENAI_API_VERSION
CLOUDFLARE_API_KEY CLOUDFLARE_ACCOUNT_ID CLOUDFLARE_GATEWAY_ID
COPILOT_GITHUB_TOKEN GH_TOKEN GITHUB_TOKEN
AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_PROFILE
AWS_BEARER_TOKEN_BEDROCK AWS_WEB_IDENTITY_TOKEN_FILE AWS_SHARED_CREDENTIALS_FILE
GOOGLE_APPLICATION_CREDENTIALS GOOGLE_CLOUD_API_KEY GOOGLE_CLOUD_PROJECT
GCLOUD_PROJECT GOOGLE_CLOUD_LOCATION
PI_CODING_AGENT_DIR PI_PROVIDER PI_MODEL PI_THINKING PI_OFFLINE
""".split())
MODEL_ENV_PREFIXES = ("KIMI_MODEL_", "KIMI_WEB_SEARCH_", "KIMI_WEB_FETCH_",
                      "AWS_CONTAINER_CREDENTIALS_", "ANTHROPIC_SERVICE_ACCOUNT_",
                      "ANTHROPIC_WORKSPACE_", "GOOGLE_GEMINI_", "GOOGLE_VERTEX_")
# 这些名字也常用于业务, 不代替用户决定丢弃. 必须在创建前报告冲突.
SHARED_ENV = frozenset("""
GH_TOKEN GITHUB_TOKEN AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
AWS_PROFILE AWS_WEB_IDENTITY_TOKEN_FILE AWS_SHARED_CREDENTIALS_FILE
GOOGLE_APPLICATION_CREDENTIALS GOOGLE_CLOUD_API_KEY GOOGLE_CLOUD_PROJECT
GCLOUD_PROJECT GOOGLE_CLOUD_LOCATION HF_TOKEN
""".split())


class TemplateError(Exception):
    """只允许脱敏的人话, 不携带原始子进程/网关应答或凭据值."""


def canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def pretty(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"


def digest(value) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def q(value: str) -> str:
    # JSON 字符串也是所用 ASCII 字符范围内的 TOML basic string.
    return json.dumps(value, ensure_ascii=True)


def filtered_env(env: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    if any(not isinstance(k, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) or not isinstance(v, str) or "\n" in v or "\r" in v or "\0" in v for k, v in env.items()):
        raise TemplateError("继承环境含非法名称/多行值, 须用户处理, 不写入 SSH environment")
    shared = sorted(k for k in env if k.upper() in SHARED_ENV or k.upper().startswith("AWS_CONTAINER_CREDENTIALS_"))
    if shared:
        raise TemplateError("模型/业务共用环境变量需用户决定, 不自动丢弃或继承: " + ", ".join(shared))
    removed = sorted(k for k in env if k.upper() in MODEL_ENV or
                     k.upper().startswith(MODEL_ENV_PREFIXES))
    return {k: v for k, v in env.items() if k not in removed}, removed


def client_env(env: dict[str, str], key: str, *, home: Path = HOME) -> dict[str, str]:
    result, _ = filtered_env(env)
    # 客户端直连模板入口; 业务 shell 的代理配置不作为模型路由来源.
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "all_proxy", "no_proxy"):
        result.pop(name, None)
    result.update({"HOME": str(home), KEY_ENV: key,
                   "PI_CODING_AGENT_DIR": str(home / ".pi/agent"),
                   "CODEX_HOME": str(home / ".codex"),
                   "KIMI_CODE_HOME": str(home / ".kimi-code"), "PI_OFFLINE": "1"})
    return result


def agy_env(env: dict[str, str], *, home: Path = HOME) -> dict[str, str]:
    """agy 独立启动环境 (R4): Google 订阅凭据与 CLIProxyAPI 客户端 Key 互不相干,
    不读/不携带网关 Key, 也不被其缺失阻断. 只按明确名单处理: filtered_env 的
    模型凭据/路由过滤与共用凭据冲突规则不变; 业务环境 (含代理) 原样继承, 不做
    无差别删除; 文件凭据与禁自动更新由固定 AGY_ 变量强制, 继承同名值被覆盖."""
    result, _ = filtered_env(env)
    result.update({"HOME": str(home),
                   "AGY_CLI_FORCE_FILE_TOKEN_STORAGE": "true",
                   "AGY_CLI_DISABLE_AUTO_UPDATE": "true"})
    return result


def valid_key(value) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[!-~]{16,4096}", value):
        raise TemplateError("客户端 Key 缺失或格式非法")
    return value


def private_json(path: Path, *, uid: int | None = None) -> dict:
    try:
        # O_NOFOLLOW + fstat 防符号链接和检查/读取之间的替换.
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            st = os.fstat(stream.fileno())
            if not stat.S_ISREG(st.st_mode) or stat.S_IMODE(st.st_mode) != 0o600 or st.st_uid != (os.getuid() if uid is None else uid):
                raise TemplateError("凭据文件须为当前用户所有的普通文件, 权限 600")
            value = json.loads(stream.read(65537))
    except (OSError, ValueError):
        raise TemplateError("凭据文件缺失/不可读/JSON 非法") from None
    if not isinstance(value, dict):
        raise TemplateError("凭据文件须为 JSON 对象")
    return value


def safe_write(path: Path, text: str, mode: int = 0o600, owner: tuple[int, int] | None = None) -> None:
    # 所有临时文件从创建起就是 600, 不先写后 chmod.
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise TemplateError("拒绝写入符号链接")
    fd, temporary = tempfile.mkstemp(prefix=".swt-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), mode)
            if owner is not None:
                os.fchown(stream.fileno(), *owner)
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
