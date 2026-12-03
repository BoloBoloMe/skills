"""仅在带契约的新容器内运行. stdin 是唯一凭据入口, 错误不含原文.

动作: install (写固定客户端配置/凭据) / check (只验收已装配置) / state (只报告
是否已安装) / validate (只读模板预检, 不落任何文件) /
token [update|check] (agy 登录凭据副本注入/指定更新/只读探测, 仅 agy 支持镜像内可用).
"""
from __future__ import annotations

import json
import errno
import os
import pwd
import re
import secrets
import stat
import subprocess
import sys
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

from . import pi
from .common import (AGY_ERR_BAD_ARGS, AGY_ERR_DIR_OPEN, AGY_ERR_EMPTY,
                     AGY_ERR_INPUT_TOO_LARGE, AGY_ERR_SYMLINK, AGY_ERR_TARGET_EXISTS,
                     AGY_ERR_TARGET_NOT_REGULAR, AGY_ERR_TARGET_OWNER,
                     AGY_ERR_TARGET_PERMS, AGY_ERR_UNSUPPORTED_ACTION,
                     AGY_ERR_UNSUPPORTED_IMAGE, AGY_SUPPORT_FILE, AGY_TOKEN_MAX,
                     AGY_TOKEN_REL, CONTRACT, HOME, KEY_PATH, READY_PATH, SNAPSHOT_PATH,
                     TOOL_ACTIONS, TemplateError, client_env, pretty, private_json,
                     safe_write, valid_key)
from .template import read_json, validate_snapshot

REAL_BIN_DIR = Path("/opt/swt-agent-bin")
OVERLAY = ".pi/agent/settings.overlay.json"
# 本工具只写固定客户端路径; templates 不能自带目的路径/安装命令.
OAUTH_PATHS = (".pi/agent/auth.json", ".codex/auth.json", ".kimi-code/credentials.json",
               ".kimi-code/credentials", ".kimi-code/oauth", ".kimi/credentials.json")


def checked_path(home: Path, relative: str, *, create: bool = False, owner=None) -> Path:
    if Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise TemplateError("拒绝非固定相对路径")
    path = home / relative
    for parent in (*reversed(path.parents), path):
        if parent != home and home not in parent.parents:
            continue
        if parent.is_symlink():
            raise TemplateError(AGY_ERR_SYMLINK)
    if create:
        parent = path.parent
        parents = []
        current = parent
        while current != home:
            if home not in current.parents:
                raise TemplateError("拒绝在 home 外创建客户端目录")
            parents.append(current)
            current = current.parent
        parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if owner:
            # 既存的 root 上级目录也必须交给 bolo, 不只是本次新建的叶目录.
            for directory in reversed(parents):
                os.chown(directory, *owner)
        os.chmod(parent, 0o700)
    return path


def install_payload(payload: dict, home: Path, owner: tuple[int, int]) -> None:
    value = validate_snapshot(payload["snapshot"])
    # 完整安装已留档时只验收, 不重新写配置/读取主机最新 Key.
    snapshot_path = checked_path(home, SNAPSHOT_PATH)
    if snapshot_path.exists():
        if validate_snapshot(read_json(snapshot_path)) != value:
            raise TemplateError("容器已有不同快照, 拒绝重新安装")
        check_files(value, home, owner)
        return
    key_path = checked_path(home, KEY_PATH)
    if key_path.exists():
        existing = private_json(key_path, uid=owner[0])
        if set(existing) != {"client_api_key"}:
            raise TemplateError("容器凭据含模板外字段")
        key = valid_key(existing["client_api_key"])
    else:
        key = valid_key(payload.get("client_api_key"))
    # 如果镜像/目标不是干净的新模型环境, 拒绝而不是擦掉已有 OAuth.
    for relative in OAUTH_PATHS:
        path = checked_path(home, relative)
        if path.exists() and (not path.is_file() or path.read_text().strip() not in ("", "{}")):
            raise TemplateError("目标存在 OAuth/其他认证数据, 不覆盖")
    if checked_path(home, READY_PATH).exists():
        raise TemplateError("已验收容器不允许重装")
    for relative, content in value["files"].items():
        if relative == OVERLAY:
            continue
        path = checked_path(home, relative, create=True, owner=owner)
        safe_write(path, content, owner=owner)
    settings_path = checked_path(home, ".pi/agent/settings.json", create=True, owner=owner)
    public = read_json(settings_path) if settings_path.exists() else {}
    if not isinstance(public, dict):
        raise TemplateError("Pi 公共设置不可解析")
    settings = pi.merge_settings(public, json.loads(value["files"][OVERLAY]))
    safe_write(settings_path, pretty(settings), owner=owner)
    safe_write(checked_path(home, KEY_PATH, create=True, owner=owner), pretty({"client_api_key": key}), owner=owner)
    safe_write(checked_path(home, SNAPSHOT_PATH, create=True, owner=owner), pretty(value), owner=owner)
    # install 从来不生成 ready. 真实配置解析/凭据/网关检查全过才可启动 agent.


def check_files(value: dict, home: Path, owner: tuple[int, int]) -> str:
    paths = [p for p in value["files"] if p != OVERLAY]
    paths += [".pi/agent/settings.json", KEY_PATH, SNAPSHOT_PATH]
    for relative in paths:
        path = checked_path(home, relative)
        st = path.stat()
        if not stat.S_ISREG(st.st_mode) or st.st_uid != owner[0] or stat.S_IMODE(st.st_mode) != 0o600:
            raise TemplateError("客户端配置/凭据权限或属主错误")
    for relative, text in value["files"].items():
        if relative == OVERLAY:
            settings = read_json(home / ".pi/agent/settings.json")
            if any(settings.get(k) != v for k, v in json.loads(text).items()) or any(k in settings for k in ("modelThinkingLevels", "thinkingBudgets", "httpProxy")):
                raise TemplateError("Pi 模型设置与固定快照不同")
            continue
        content = (home / relative).read_text()
        if content != text:
            raise TemplateError("客户端模型配置与固定快照不同, 不自动覆盖")
        if relative.endswith(".toml"):
            tomllib.loads(content)
        elif relative.endswith(".json"):
            json.loads(content)
    if validate_snapshot(read_json(home / SNAPSHOT_PATH)) != value:
        raise TemplateError("容器内固定快照与创建记录不同")
    for relative in OAUTH_PATHS:
        path = checked_path(home, relative)
        if path.exists() and (not path.is_file() or path.read_text().strip() not in ("", "{}")):
            raise TemplateError("目标含模板外 OAuth/认证数据")
    credentials = private_json(home / KEY_PATH, uid=owner[0])
    if set(credentials) != {"client_api_key"}:
        raise TemplateError("容器凭据文件包含客户端 Key 以外的字段")
    return valid_key(credentials["client_api_key"])


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        fp.close()
        raise TemplateError("网关发生重定向, 不转发客户端 Key")


def check_gateway(value: dict, key: str) -> None:
    request = urllib.request.Request(value["template"]["base_url"] + "/models",
                                     headers={"Authorization": "Bearer " + key})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(request, timeout=10) as response:
            if response.status != 200:
                raise TemplateError("网关模型清单检查失败")
            content = response.read(1024 * 1024 + 1)
        if len(content) > 1024 * 1024:
            raise TemplateError("网关模型清单过大")
        data = json.loads(content)
        found = {m["id"] for m in data["data"]}
        if not {m["id"] for m in value["catalog"]["models"]} <= found:
            raise TemplateError("网关没有模板声明的完整模型清单")
    except TemplateError:
        raise
    except urllib.error.HTTPError as exc:
        exc.close()
        raise TemplateError("网关不可达/认证失败/模型清单非法, 不回退供应商") from None
    except Exception:
        raise TemplateError("网关不可达/认证失败/模型清单非法, 不回退供应商") from None


def check_clients(key: str, owner: tuple[int, int]) -> None:
    env = client_env(dict(os.environ), key, home=HOME)
    providers = read_json(HOME / ".pi/agent/models.json")["providers"]
    if len(providers) != 1:
        raise TemplateError("Pi 配置不是单 provider")
    provider = next(iter(providers))
    # 固定 Codex 0.162.1 的 features list 会加载配置和原生模型目录, 不启动会话.
    # doctor 还会探测更新/网络/沙盒, 不属于仅 GET /models 的模板验收边界.
    commands = (("pi", ["--list-models"]), ("pi", ["auth", "check", "--provider", provider, "--json"]),
                ("codex", ["features", "list"]), ("kimi", ["doctor", "config"]))
    for cli, args in commands:
        try:
            result = subprocess.run([str(REAL_BIN_DIR / cli), *args], env=env,
                                    cwd=str(HOME), user=owner[0], group=owner[1],
                                    capture_output=True, text=True, check=False, timeout=45)
        except (OSError, subprocess.TimeoutExpired):
            raise TemplateError("客户端解析/凭据检查不能执行或超时") from None
        # 客户端诊断可能反射凭据. 不记录、不透传任何原始 stdout/stderr.
        if result.returncode != 0:
            raise TemplateError(f"{cli} 真实配置解析/凭据检查未通过")


def check_payload(payload: dict, home: Path, owner: tuple[int, int], *, clients=None) -> dict:
    value = validate_snapshot(payload["snapshot"])
    key = check_files(value, home, owner)
    (clients or check_clients)(key, owner)
    if check_files(value, home, owner) != key:
        raise TemplateError("客户端验收期间凭据发生变化, 不交付")
    check_gateway(value, key)
    return {"ok": True, "contract": CONTRACT, "snapshot-digest": value["snapshot-digest"],
            "checks": ["permissions", "config", "credentials", "clients", "gateway-models"]}


def _agy_directory_safe(info: os.stat_result, uid: int, *, in_home: bool) -> bool:
    """探测与写入共用目录规则: HOME 起须属主 bolo 且组/他人不可写."""
    return (stat.S_ISDIR(info.st_mode)
            and (not in_home or (info.st_uid == uid and not stat.S_IMODE(info.st_mode) & 0o022)))


def agy_copy_state(home: Path | None = None) -> dict:
    """只读探测容器内 agy 副本状态 (item3/item6): 不写不改不建目录.
    missing = 无副本; legal = 600 普通文件且属主 bolo; illegal = 软链/非常规/权限
    或属主不安全 (带固定拒绝原因). 目录链只读逐段打开, 与写入共用属主/权限规则.
    镜像无 agy 支持时拒绝.
    home 缺省 None = 调用时解析 runtime.HOME (环境接缝: HOME 会被测试/诊断环境
    重定向, 不能在函数定义时绑定, 否则探测与写入落到不同 HOME)."""
    if home is None:
        home = HOME
    if not AGY_SUPPORT_FILE.is_file():
        raise TemplateError(AGY_ERR_UNSUPPORTED_IMAGE)
    uid = pwd.getpwnam("bolo").pw_uid
    parent_fd = None
    try:
        parent_fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        home_parts = home.absolute().parts[1:]
        parts = (*home_parts, *Path(AGY_TOKEN_REL).parts[:-1])
        for index, part in enumerate(parts):
            next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                              dir_fd=parent_fd)
            os.close(parent_fd)
            parent_fd = next_fd
            if not _agy_directory_safe(os.fstat(parent_fd), uid,
                                       in_home=index >= len(home_parts) - 1):
                return {"status": "illegal", "reason": AGY_ERR_DIR_OPEN}
        info = os.stat(Path(AGY_TOKEN_REL).name, dir_fd=parent_fd, follow_symlinks=False)
    except OSError as exc:
        if exc.errno == errno.ENOENT:
            return {"status": "missing"}
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
            return {"status": "illegal", "reason": AGY_ERR_SYMLINK}
        raise
    finally:
        if parent_fd is not None:
            os.close(parent_fd)
    if stat.S_ISLNK(info.st_mode):
        return {"status": "illegal", "reason": AGY_ERR_SYMLINK}
    if not stat.S_ISREG(info.st_mode):
        return {"status": "illegal", "reason": AGY_ERR_TARGET_NOT_REGULAR}
    if stat.S_IMODE(info.st_mode) != 0o600:
        return {"status": "illegal", "reason": AGY_ERR_TARGET_PERMS}
    if info.st_uid != uid:
        return {"status": "illegal", "reason": AGY_ERR_TARGET_OWNER}
    return {"status": "legal"}


def agy_token(data: bytes, *, overwrite: bool) -> dict:
    """agy 登录凭据副本 (R3/R5/R6): 容器内同路径单文件, 属主 bolo, 600.

    无副本时两种模式都新建并回 injected (宿主据此区分首次注入与覆盖, item2);
    已有合法副本: 非更新模式回 exists 不覆盖, 指定更新经临时文件原子换名回
    updated; 目标软链/非常规/权限或属主不安全时两种模式都拒绝, 保留原副本
    (item4), 不提前当 exists 报成功.

    目录链防护: 从根目录逐段以 O_DIRECTORY|O_NOFOLLOW 打开 HOME 与其下
    两级目录, 新建目录也只经 dir_fd. 对实际句柄校验属主/权限/目录类型,
    目标状态也在同一叶句柄下重新检查. 写入/换名/清理只用该句柄.
    不保证目录被搬走后仍在原路径, 不覆盖 install_payload 或其他写入路径.
    未映射的 OSError (如 EFBIG/EACCES) 仍原样抛给调用方泛化处理;
    runtime.main 统一脱敏为 exit 2, 不保证所有异常都有固定原因.
    """
    if not AGY_SUPPORT_FILE.is_file():
        raise TemplateError(AGY_ERR_UNSUPPORTED_IMAGE)
    if not data:
        raise TemplateError(AGY_ERR_EMPTY)
    user = pwd.getpwnam("bolo")
    owner = (user.pw_uid, user.pw_gid)
    filename = AGY_TOKEN_REL.rsplit("/", 1)[-1]
    temporary = f".agy-token-{os.getpid()}-{secrets.token_hex(8)}"
    parent_fd = None
    fd = -1
    temp_created = False
    renamed = False
    try:
        # 从 / 逐段打开, HOME 之前不创建/改权限; HOME 起逐段检查实际句柄.
        parent_fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        home_parts = HOME.absolute().parts[1:]
        parts = (*home_parts, *Path(AGY_TOKEN_REL).parts[:-1])
        for index, part in enumerate(parts):
            in_home = index >= len(home_parts) - 1
            try:
                next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                  dir_fd=parent_fd)
            except FileNotFoundError:
                if index < len(home_parts):
                    raise TemplateError(AGY_ERR_DIR_OPEN) from None
                try:
                    os.mkdir(part, 0o700, dir_fd=parent_fd)
                except FileExistsError:
                    pass
                next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                  dir_fd=parent_fd)
                os.fchown(next_fd, *owner)
            os.close(parent_fd)
            parent_fd = next_fd
            info = os.fstat(parent_fd)
            if not _agy_directory_safe(info, owner[0], in_home=in_home):
                raise TemplateError(AGY_ERR_DIR_OPEN)
        os.fchmod(parent_fd, 0o700)
        try:
            info = os.stat(filename, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            state = {"status": "missing"}
        else:
            if stat.S_ISLNK(info.st_mode):
                raise TemplateError(AGY_ERR_SYMLINK)
            if not stat.S_ISREG(info.st_mode):
                raise TemplateError(AGY_ERR_TARGET_NOT_REGULAR)
            if stat.S_IMODE(info.st_mode) != 0o600:
                raise TemplateError(AGY_ERR_TARGET_PERMS)
            if info.st_uid != owner[0]:
                raise TemplateError(AGY_ERR_TARGET_OWNER)
            state = {"status": "legal"}
        if state["status"] == "legal" and not overwrite:
            return {"status": "exists"}
        if state["status"] == "legal":
            # 指定更新: 在被钉住的目录内建临时文件 -> fsync -> 目录内原子换名.
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=parent_fd)
            temp_created = True
            os.fchmod(fd, 0o600)
            os.fchown(fd, *owner)
            with os.fdopen(fd, "wb", closefd=True) as stream:
                fd = -1
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.rename(temporary, filename, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
            renamed = True
            return {"status": "updated"}
        # 无副本: 全新注入, 相对名 O_EXCL|O_NOFOLLOW, 不覆盖任何既有文件.
        fd = os.open(filename, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=parent_fd)
        os.fchmod(fd, 0o600)
        os.fchown(fd, *owner)
        with os.fdopen(fd, "wb", closefd=True) as stream:
            fd = -1
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        return {"status": "injected"}
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
            raise TemplateError(AGY_ERR_SYMLINK) from None
        if exc.errno == errno.ENOENT:
            raise TemplateError(AGY_ERR_DIR_OPEN) from None
        if exc.errno == errno.EEXIST:
            raise TemplateError(AGY_ERR_TARGET_EXISTS) from None
        raise
    finally:
        # 任何失败先清临时文件 (经 dir_fd), 原/新副本语义不变, 不残留半截文件.
        if fd != -1:
            os.close(fd)
        if parent_fd is not None:
            if temp_created and not renamed:
                try:
                    os.unlink(temporary, dir_fd=parent_fd)
                except OSError:
                    pass
            os.close(parent_fd)


def tool_ready() -> bool:
    """容器内工具自检: 只在契约匹配的新容器内以 root 身份运行."""
    try:
        return os.geteuid() == 0 and Path("/etc/swt-agent-template-contract").read_text().strip() == str(CONTRACT)
    except OSError:
        return False


def validate_only(payload) -> dict:
    """只读预检: 只用镜像内解析器校验本次快照, 不读绑定/不写文件/不取凭据."""
    raw = payload.get("snapshot") if isinstance(payload, dict) else None
    value = validate_snapshot(raw if isinstance(raw, dict) else {})
    return {"ok": True, "contract": CONTRACT, "snapshot-digest": value["snapshot-digest"]}


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    try:
        if args and args[0] == "token":
            # agy 登录凭据副本: token 注入时 stdin 是凭据原文 (非 JSON), 不经 argv/env/日志.
            if not tool_ready():
                raise TemplateError(AGY_ERR_UNSUPPORTED_ACTION)
            mode = args[1] if len(args) == 2 else None
            if len(args) > 2 or mode not in (None, "update", "check"):
                raise TemplateError(AGY_ERR_BAD_ARGS)
            if mode == "check":
                # 只读探测, 不读不写凭据内容.
                print(json.dumps(agy_copy_state(), separators=(",", ":")))
                return 0
            raw = sys.stdin.buffer.read(AGY_TOKEN_MAX + 1)
            if len(raw) > AGY_TOKEN_MAX:
                raise TemplateError(AGY_ERR_INPUT_TOO_LARGE)
            print(json.dumps(agy_token(raw, overwrite=mode == "update"), separators=(",", ":")))
            return 0
        if len(args) != 1 or args[0] not in TOOL_ACTIONS or not tool_ready():
            raise TemplateError("初始化工具仅用于契约匹配的新容器")
        raw = sys.stdin.read(16 * 1024 * 1024 + 1)
        if len(raw) > 16 * 1024 * 1024:
            raise TemplateError("初始化输入过大")
        payload = json.loads(raw)
        if args == ["validate"]:
            print(json.dumps(validate_only(payload), separators=(",", ":")))
            return 0
        user = pwd.getpwnam("bolo")
        owner = (user.pw_uid, user.pw_gid)
        binding = payload["binding"]
        if not isinstance(binding, dict) or set(binding) != {"creation-token", "container-id"} or not re.fullmatch(r"[0-9a-f]{32}", binding.get("creation-token", "")) or not re.fullmatch(r"[0-9a-f]{64}", binding.get("container-id", "")):
            raise TemplateError("初始化输入缺少合法创建绑定")
        value = validate_snapshot(payload["snapshot"])
        ready_path = checked_path(HOME, READY_PATH)
        ready = {**binding, "snapshot-digest": value["snapshot-digest"], "contract": CONTRACT}
        if args == ["state"]:
            installed = checked_path(HOME, SNAPSHOT_PATH).exists()
            if installed:
                check_files(value, HOME, owner)
            print(json.dumps({"installed": installed}, separators=(",", ":")))
            return 0
        if ready_path.exists():
            if read_json(ready_path) != ready:
                raise TemplateError("已验收容器创建绑定不符, 拒绝重装")
        elif args == ["install"]:
            install_payload(payload, HOME, owner)
        else:
            raise TemplateError("新容器初始化未完成, 请用同一 birth 重入")
        report = check_payload(payload, HOME, owner)
        if args == ["install"] and not ready_path.exists():
            # ready 属主 root, bolo 可读; 不作为阻止容器用户自行改配置的安全边界.
            safe_write(ready_path, pretty(ready), mode=0o644, owner=(0, 0))
        print(json.dumps(report, separators=(",", ":")))
        return 0
    except TemplateError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    except Exception:
        print("FAIL 模板安装/验收失败, 原始诊断已隐藏, 未交付", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
