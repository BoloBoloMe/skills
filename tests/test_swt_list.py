"""swt-list-sandbox ISSUE-01: `swt list` 只读清单子命令单元测试 (快层).

接缝 B (podman 执行器 fake-run, 仿 test_swt_m08_headed.py 注入形状):
ps 聚合枚举 / inspect / port / ip 网卡枚举全部由 FakePodman 伪造, 按真实语义建模:
- `podman ps -a --filter label=<key>` 键存在匹配 (任意值命中, 不限仓);
- `podman inspect <名...>` 可多名: 找得到的进 stdout, 缺名报 stderr 且退出码非 0;
- `podman port <名>` 活取端口映射 (输出行 "容器端口/tcp -> 宿主绑定");
- `ip -o -4 addr show scope global` 返回配置的网卡地址行 (缺省空 = 无候选).
records-root 用 tmp 目录, 不依赖 podman 本体.

TDD 切片见 docs/changes/swt-list-sandbox/issues/ISSUE-01-list-skeleton.md (TS-001..TS-005)
与 ISSUE-02-running-entries.md (TS-021..TS-023).
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from shutil import rmtree, which
from tempfile import mkdtemp
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "workflow/use-sandbox-worktree/scripts/swt.py"


def _load_swt():
    spec = importlib.util.spec_from_file_location("swt", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["swt"] = module
    spec.loader.exec_module(module)
    return module


def ps_row(name: str, repo: str, mother: str, state: str = "running") -> dict:
    """podman ps --format json 行 (Names/State/Labels 对齐真实输出形状)."""
    return {
        "Id": f"ps-{name}",
        "Names": [name],
        "State": state,
        "Labels": {"sandbox-worktree.repo": repo, "sandbox-worktree.mother": mother},
    }


def inspect_detail(name: str, state: str, podman_id: str | None = None) -> dict:
    """podman inspect 条目 (Name 带前导斜杠, State.Status 为状态字符串)."""
    return {
        "Name": "/" + name,
        "Id": podman_id or f"id-{name}".ljust(64, "0"),
        "State": {"Status": state},
    }


def runtime_record(name: str, podman_id: str | None = None, *,
                   headed_script: str | None = "/records/runtime/alpha/swt-headed-browser.sh",
                   display: str = "ok", host_display: str = "ok",
                   retired: bool = False, ssh_private_key: str | None = None) -> dict:
    """runtime 容器记录 (ISSUE-02 用例共用的满字段母本, 差异经具名参数声明;
    字段名对齐 swt 落盘形状: 连字符字段由参数名转译, 不裸传 dict 键)."""
    return {
        "name": name,
        "branch": "feat-a",
        "podman-id": podman_id or f"id-{name}".ljust(64, "0"),
        "display": display,
        "host-display": host_display,
        "headed-script": headed_script,
        "retired": retired,
        "ssh_private_key": ssh_private_key,
    }


def write_runtime_file(records: Path, containers: list[dict], stem: str = "alpha") -> None:
    """落一份可解析的 runtime 记录文件 (默认单仓 alpha)."""
    (records / "runtime").mkdir(parents=True, exist_ok=True)
    (records / "runtime" / f"{stem}.json").write_text(json.dumps({
        "schema": 2, "repo": "/repos/alpha", "containers": containers,
    }), encoding="utf-8")


def port_output(ssh: int | None, vnc: int | None, web: int | None) -> str:
    """podman port 输出块 (None = 该端口无映射行)."""
    lines = []
    for container_port, host_port in (("22", ssh), ("6080", vnc), ("8800", web)):
        if host_port is not None:
            lines.append(f"{container_port}/tcp -> 0.0.0.0:{host_port}")
    return "".join(line + "\n" for line in lines)


def ip_lines(*iface_addr: tuple[str, str]) -> str:
    """ip -o -4 addr 输出块 (顺序即枚举序)."""
    return "".join(
        f"{index + 2}: {iface}    inet {addr}/24 scope global {iface}\n"
        for index, (iface, addr) in enumerate(iface_addr))


def running_fake(name: str, podman_id: str, ports: str, ip_output: str) -> FakePodman:
    """单 running+matched 容器的最小 FakePodman (差异集中在 ports/ip_output)."""
    return FakePodman(
        ps_rows=[ps_row(name, "/repos/alpha", "feat-a")],
        inspect_details={name: inspect_detail(name, "running", podman_id=podman_id)},
        ports={name: ports},
        ip_output=ip_output,
    )


class FakePodman:
    """scripted podman 边界: 记录全部调用, 未预期命令 AssertionError."""

    def __init__(self, ps_rows, inspect_details=None, ports=None, ip_output=""):
        self.ps_rows = list(ps_rows)
        self.inspect_details = dict(inspect_details or {})
        self.ports = dict(ports or {})
        self.ip_output = ip_output
        self.calls: list[list[str]] = []

    def __call__(self, command, *, cwd=None, timeout=None, input=None):
        parts = [str(part) for part in command]
        self.calls.append(parts)
        if parts[:2] == ["podman", "ps"]:
            return subprocess.CompletedProcess(command, 0, json.dumps(self.ps_rows), "")
        if parts[:2] == ["podman", "inspect"]:
            names = parts[2:]
            found = [self.inspect_details[name] for name in names if name in self.inspect_details]
            missing = [name for name in names if name not in self.inspect_details]
            stderr = "".join(f"Error: no such container or container is stopped: {name}\n"
                             for name in missing)
            return subprocess.CompletedProcess(
                command, 1 if missing else 0, json.dumps(found) if found else "", stderr)
        if parts[:2] == ["podman", "port"]:
            name = parts[2]
            if name in self.ports:
                # 在 ports 表 = 查询成功 (值可为空串 = 无映射); 缺席 = 非零退出失败
                return subprocess.CompletedProcess(command, 0, self.ports[name], "")
            return subprocess.CompletedProcess(command, 1, "", "no port mappings")
        if parts[:4] == ["ip", "-o", "-4", "addr"]:
            return subprocess.CompletedProcess(command, 0, self.ip_output, "")
        if parts[0] == "nft":
            return subprocess.CompletedProcess(command, 0, "", "")
        raise AssertionError(f"fake run 未预期命令: {command}")

    def podman_calls(self) -> list[list[str]]:
        return [call for call in self.calls if call[0] == "podman"]

    def nft_calls(self) -> list[list[str]]:
        return [call for call in self.calls if call[0] == "nft"]


class ListCase(unittest.TestCase):
    def setUp(self):
        self.m = _load_swt()
        self.root = Path(mkdtemp(prefix="swt-list-"))
        self.addCleanup(rmtree, self.root, True)
        self.records = self.root / "records"
        # 测试自含 (评审 G): 快层全 fake, 不依赖环境 PATH 里有 podman —
        # require_command("podman") 由本进程内的 which 假值放行; 缺失行为专项
        # (TC-005 末段) 用自己的 which 补丁覆盖此层, 断言的正是缺失行为本身
        real_which = which

        def fake_which(name, path=None):
            if name == "podman":
                return "/nonexistent-test-bin/podman"
            return real_which(name)

        which_patcher = mock.patch("shutil.which", side_effect=fake_which)
        which_patcher.start()
        self.addCleanup(which_patcher.stop)

    def run_list(self, fake):
        stdout, stderr = io.StringIO(), io.StringIO()
        original = self.m.run
        self.m.run = fake
        try:
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = self.m.main(["list", "--records-root", str(self.records)])
        finally:
            self.m.run = original
        return code, stdout.getvalue(), stderr.getvalue()

    def parse_list(self, stdout) -> dict:
        lines = [line for line in stdout.splitlines() if line.strip()]
        self.assertTrue(lines, "stdout 无输出")
        last = lines[-1]
        self.assertTrue(last.startswith("LIST "), f"末行不是 LIST 行: {last!r}")
        # 输出协议: 人话行禁含 LIST 前缀, 仅末行为数据行 (D005)
        self.assertEqual([line for line in lines if line.startswith("LIST ")], [last])
        payload = json.loads(last.removeprefix("LIST "))
        self.assertNotIn("\n", last)
        return payload


class TestListThreeContainers(ListCase):
    """TS-001 / TC-001: 跨仓三容器枚举 + LIST 末行核心字段."""

    def test_list_three_containers_two_repos(self):
        self.records.mkdir()
        fake = FakePodman(
            ps_rows=[
                ps_row("swt-feature-a", "/repos/alpha", "feat-x", state="running"),
                ps_row("swt-hotfix-b", "/repos/alpha", "hotfix", state="exited"),
                ps_row("swt-legacy-c", "/repos/beta", "legacy", state="exited"),
            ],
            inspect_details={
                "swt-feature-a": inspect_detail("swt-feature-a", "running"),
                "swt-hotfix-b": inspect_detail("swt-hotfix-b", "exited"),
                "swt-legacy-c": inspect_detail("swt-legacy-c", "exited"),
            },
            ports={
                "swt-feature-a": (
                    "22/tcp -> 0.0.0.0:49153\n"
                    "6080/tcp -> 0.0.0.0:49154\n"
                    "8800/tcp -> 0.0.0.0:49155\n"
                ),
            },
        )
        code, out, err = self.run_list(fake)
        self.assertEqual(code, 0, err)
        payload = self.parse_list(out)
        self.assertEqual(payload["schema"], 1)
        self.assertEqual(payload["scope"]["records-root"], str(self.records.resolve()))
        self.assertEqual(payload["scope"]["completeness"], "podman-all,records-root-one")
        containers = payload["containers"]
        self.assertEqual(len(containers), 3)
        by_name = {entry["name"]: entry for entry in containers}
        self.assertEqual(set(by_name), {"swt-feature-a", "swt-hotfix-b", "swt-legacy-c"})
        feature = by_name["swt-feature-a"]
        hotfix = by_name["swt-hotfix-b"]
        legacy = by_name["swt-legacy-c"]
        self.assertEqual(feature["repo"], "/repos/alpha")
        self.assertEqual(feature["branch"], "feat-x")
        self.assertEqual(feature["podman-state"], "running")
        self.assertEqual(hotfix["repo"], "/repos/alpha")
        self.assertEqual(hotfix["branch"], "hotfix")
        self.assertEqual(hotfix["podman-state"], "exited")
        self.assertEqual(legacy["repo"], "/repos/beta")
        self.assertEqual(legacy["branch"], "legacy")
        self.assertEqual(legacy["podman-state"], "exited")


class TestListRunningEntries(ListCase):
    """TS-021 / TC-021: running+matched 容器访问入口全集 (AC-002 组装面)."""

    def test_agy_new_record_and_legacy_unknown(self):
        self.records.mkdir()
        name = "swt-entry-a"
        cid = "id-swt-entry-a".ljust(64, "0")
        record = runtime_record(name, podman_id=cid)
        fake = running_fake(name, cid, port_output(None, None, None), "")
        for auth in ("injected", "absent", None):
            with self.subTest(auth=auth):
                if auth is None:
                    record.pop("agy", None)
                else:
                    record["agy"] = {"auth": auth}
                write_runtime_file(self.records, [record])
                code, out, err = self.run_list(fake)
                self.assertEqual(code, 0, err)
                lines = self.parse_list(out)["containers"][0]["access-entries"]
                agy_lines = [line for line in lines if line.startswith("agy 凭据")]
                if auth is None:
                    self.assertEqual(agy_lines, ["agy 凭据副本: 未知 (旧记录无状态, 不代表未登录)"])
                elif auth == "absent":
                    self.assertTrue(any("先准备合规宿主源" in line for line in agy_lines), lines)
                else:
                    self.assertTrue(any("injected" in line for line in agy_lines), lines)
                original_run = self.m.run
                def boundary(command, **kwargs):
                    return original_run(command, **kwargs) if command[0] == "git" else fake(command, **kwargs)
                with mock.patch.object(self.m, "run", boundary):
                    observed = self.m.podman_container_state(Path("/repos/alpha"), {"containers": [record]})
                self.assertEqual(observed[0]["agy"], None if auth is None else {"auth": auth})

    def test_running_container_full_entries(self):
        self.records.mkdir()
        key_path = self.records / "runtime" / "alpha" / "ssh" / "swt-entry-a.ed25519"
        key_path.parent.mkdir(parents=True)
        key_path.write_text("fake-key-material", encoding="utf-8")
        write_runtime_file(self.records, [
            runtime_record("swt-entry-a", podman_id="id-swt-entry-a".ljust(64, "0"),
                           ssh_private_key=str(key_path)),
        ])
        (self.records / "lan-address").write_text("192.168.1.10\n", encoding="utf-8")
        fake = running_fake("swt-entry-a", "id-swt-entry-a".ljust(64, "0"),
                            port_output(49153, 49154, 49155),
                            ip_lines(("wlan0", "192.168.1.10")))
        code, out, err = self.run_list(fake)
        self.assertEqual(code, 0, err)
        entry = self.parse_list(out)["containers"][0]
        entries = entry["access-entries"]
        # ssh 双入口: 本机 + 局域网 (已确认值), 都带密码与私钥路径字样
        self.assertTrue(any("ssh -p 49153 bolo@127.0.0.1" in line
                            and "密码 sandbox" in line for line in entries), entries)
        self.assertTrue(any("ssh -p 49153 bolo@192.168.1.10" in line
                            and "密码 sandbox" in line for line in entries), entries)
        self.assertTrue(any(str(key_path) in line for line in entries), entries)
        # noVNC 双 URL, 不再依赖 SSH 转发
        self.assertTrue(any("http://127.0.0.1:49154/vnc.html?resize=scale" in line
                            for line in entries), entries)
        self.assertTrue(any("http://192.168.1.10:49154/vnc.html?resize=scale" in line
                            for line in entries), entries)
        self.assertFalse(any("-L 6080" in line or "隧道" in line for line in entries), entries)
        # web 双 URL
        self.assertTrue(any("http://127.0.0.1:49155" in line for line in entries), entries)
        self.assertTrue(any("http://192.168.1.10:49155" in line for line in entries), entries)
        # herdr remote 双命令
        self.assertTrue(any("herdr --remote ssh://bolo@127.0.0.1:49153" in line
                            for line in entries), entries)
        self.assertTrue(any("herdr --remote ssh://bolo@192.168.1.10:49153" in line
                            for line in entries), entries)
        # 窗口直飞模板: 局域网地址代换, $(id -u) 设备侧展开段逐字保留 (UD-09)
        self.assertTrue(any("waypipe ssh -p 49153" in line and "bolo@192.168.1.10" in line
                            and "$(id -u)" in line for line in entries), entries)
        # host-display 三态行 (ok)
        self.assertTrue(any("本机直通" in line and "wayland" in line
                            for line in entries), entries)


class TestListNoVncDirectAccess(ListCase):
    def _entries(self, ports: str):
        self.records.mkdir()
        # 故意留一个过期 LAN 端口, 必须以 podman 实查的发布范围为准.
        record = runtime_record("swt-direct-a", podman_id="id-swt-direct-a".ljust(64, "0"))
        record["vnc-lan-port"] = 49999
        write_runtime_file(self.records, [record])
        (self.records / "lan-address").write_text("192.168.1.10\n", encoding="utf-8")
        fake = running_fake("swt-direct-a", "id-swt-direct-a".ljust(64, "0"), ports,
                            ip_lines(("wlan0", "192.168.1.10")))
        code, out, err = self.run_list(fake)
        self.assertEqual(code, 0, err)
        return self.parse_list(out)["containers"][0]["access-entries"]

    def test_novnc_lan_url_does_not_require_ssh_mapping(self):
        entries = self._entries(port_output(None, 49254, None))
        self.assertTrue(any("http://192.168.1.10:49254/vnc.html?resize=scale" in line
                            for line in entries), entries)
        self.assertFalse(any("-L " in line or "隧道" in line for line in entries), entries)

    def test_legacy_loopback_has_local_url_and_no_false_lan_url(self):
        entries = self._entries("22/tcp -> 0.0.0.0:49153\n"
                                "6080/tcp -> 127.0.0.1:49254\n")
        self.assertTrue(any("http://127.0.0.1:49254/vnc.html?resize=scale" in line
                            for line in entries), entries)
        self.assertFalse(any("http://192.168.1.10:49254" in line or "49999" in line
                             for line in entries), entries)
        self.assertTrue(any("旧容器需经确认后重建" in line for line in entries), entries)
        self.assertFalse(any("-L " in line for line in entries), entries)


class TestListLans(ListCase):
    """TS-022 / TC-022: 多网卡候选/已确认排序与 VPN 排除 (AC-003)."""

    NAME = "swt-lan-a"
    PODMAN_ID = "id-swt-lan-a".ljust(64, "0")

    def _make_record(self):
        self.records.mkdir()
        write_runtime_file(self.records, [runtime_record(self.NAME, podman_id=self.PODMAN_ID)])

    def _run_entry(self, fake) -> dict:
        code, out, err = self.run_list(fake)
        self.assertEqual(code, 0, err)
        return self.parse_list(out)["containers"][0]

    def _fake(self) -> FakePodman:
        return running_fake(self.NAME, self.PODMAN_ID,
                            port_output(49210, 49211, 49212),
                            ip_lines(("eth0", "192.168.2.20"),
                                     ("wlan0", "192.168.1.10"),
                                     ("tailscale0", "100.64.0.5")))

    def test_lans_confirmed_first_candidates_per_nic(self):
        self._make_record()
        (self.records / "lan-address").write_text("192.168.1.10\n", encoding="utf-8")
        fake = self._fake()
        entry = self._run_entry(fake)
        # 已确认组排最前 (ip 输出里 eth0 在前也不改变), VPN 接口排除 (BR-006)
        self.assertEqual(entry["lans"], [
            {"addr": "192.168.1.10", "iface": "wlan0", "kind": "confirmed"},
            {"addr": "192.168.2.20", "iface": "eth0", "kind": "candidate"},
        ])
        self.assertNotIn("100.64.0.5", json.dumps(entry, ensure_ascii=False))
        entries = entry["access-entries"]
        candidate_lines = [line for line in entries if "192.168.2.20" in line]
        # eth0 候选组全套 (D007): ssh/noVNC/web/herdr/直飞 五行逐网卡代换
        self.assertEqual(len(candidate_lines), 5, candidate_lines)
        self.assertTrue(any("ssh -p 49210 bolo@192.168.2.20" in line
                            for line in candidate_lines), candidate_lines)
        self.assertTrue(any("http://192.168.2.20:49211/vnc.html?resize=scale" in line
                            for line in candidate_lines), candidate_lines)
        self.assertTrue(any("http://192.168.2.20:49212" in line
                            for line in candidate_lines), candidate_lines)
        self.assertTrue(any("herdr --remote ssh://bolo@192.168.2.20:49210" in line
                            for line in candidate_lines), candidate_lines)
        self.assertTrue(any("waypipe ssh -p 49210" in line and "bolo@192.168.2.20" in line
                            for line in candidate_lines), candidate_lines)
        # 候选组整块标 候选 (未确认可达), 已确认组标 已确认 (BR-005)
        self.assertTrue(all("候选 (未确认可达)" in line for line in candidate_lines),
                        candidate_lines)
        self.assertTrue(any("192.168.1.10" in line and "已确认" in line
                            for line in entries), entries)
        # lan-address 缺席: 全 candidate, 无 confirmed
        (self.records / "lan-address").unlink()
        entry2 = self._run_entry(fake)
        self.assertEqual(entry2["lans"], [
            {"addr": "192.168.2.20", "iface": "eth0", "kind": "candidate"},
            {"addr": "192.168.1.10", "iface": "wlan0", "kind": "candidate"},
        ])

    def test_confirmed_on_tunnel_interface_excluded_with_reason(self):
        # AC-003 VPN 排除的 confirmed 变体: lan-address 值落在隧道接口上 →
        # 不进任何组 (BR-006), 缺席打显式 reason 行 (BR-004)
        self._make_record()
        (self.records / "lan-address").write_text("100.64.0.5\n", encoding="utf-8")
        fake = running_fake("swt-lan-a", "id-swt-lan-a".ljust(64, "0"),
                            port_output(49210, 49211, 49212),
                            ip_lines(("tailscale0", "100.64.0.5")))
        entry = self._run_entry(fake)
        self.assertEqual(entry["lans"], [])
        self.assertNotIn("100.64.0.5", json.dumps(entry, ensure_ascii=False))
        self.assertTrue(any("已确认" in line and "未附发" in line
                            for line in entry["access-entries"]), entry["access-entries"])
        # 防回归: 已确认值在非隧道网卡上 → confirmed 组照旧
        (self.records / "lan-address").write_text("192.168.1.10\n", encoding="utf-8")
        fake_wlan = running_fake("swt-lan-a", "id-swt-lan-a".ljust(64, "0"),
                                 port_output(49210, 49211, 49212),
                                 ip_lines(("wlan0", "192.168.1.10")))
        entry_wlan = self._run_entry(fake_wlan)
        self.assertEqual(entry_wlan["lans"], [
            {"addr": "192.168.1.10", "iface": "wlan0", "kind": "confirmed"},
        ])


class TestListEntryReasons(ListCase):
    """TS-023 / TC-023: 缺项 reason 行 + LIST 无秘密值 (AC-002 缺项分支, 安全策略)."""

    def test_entries_reason_lines_and_no_secrets(self):
        self.records.mkdir()
        secret_material = ("-----BEGIN OPENSSH PRIVATE KEY-----"
                           "TEST-SECRET-MATERIAL-x7q9-z2"
                           "-----END OPENSSH PRIVATE KEY-----")
        key_path = self.records / "runtime" / "alpha" / "ssh" / "swt-reason-a.ed25519"
        key_path.parent.mkdir(parents=True)
        key_path.write_text(secret_material, encoding="utf-8")
        write_runtime_file(self.records, [
            runtime_record("swt-reason-a", podman_id="id-swt-reason-a".ljust(64, "0"),
                           headed_script=None, ssh_private_key=str(key_path)),
        ])
        (self.records / "lan-address").write_text("192.168.1.10\n", encoding="utf-8")
        fake = running_fake("swt-reason-a", "id-swt-reason-a".ljust(64, "0"),
                            port_output(49310, 49311, 49312),
                            ip_lines(("wlan0", "192.168.1.10")))
        code, out, err = self.run_list(fake)
        self.assertEqual(code, 0, err)
        entry = self.parse_list(out)["containers"][0]
        entries = entry["access-entries"]
        # 缺项显式 reason 行 (F3/BR-004): 无 headed-script → 直飞 reason
        self.assertTrue(any("窗口直飞未附发" in line for line in entries), entries)
        # 其余入口照发
        self.assertTrue(any("ssh -p 49310 bolo@127.0.0.1" in line
                            for line in entries), entries)
        self.assertTrue(any("http://127.0.0.1:49311/vnc.html?resize=scale" in line
                            for line in entries), entries)
        self.assertTrue(any("http://192.168.1.10:49312" in line
                            for line in entries), entries)
        # 安全策略: 私钥路径可展示, 内容不进 LIST 任何字段
        self.assertTrue(any(str(key_path) in line for line in entries), entries)
        self.assertNotIn(secret_material, out)
        self.assertNotIn(secret_material, json.dumps(entry, ensure_ascii=False))


    def test_missing_port_reason_lines(self):
        # BR-004 全覆盖: 端口缺项不静默, 每类缺失一条 reason, 已在场入口照发
        self.records.mkdir()
        write_runtime_file(self.records, [
            runtime_record("swt-noport-a", ssh_private_key="<unused-key-path>"),
        ])
        (self.records / "lan-address").write_text("192.168.1.10\n", encoding="utf-8")
        fake = running_fake("swt-noport-a", "id-swt-noport-a".ljust(64, "0"),
                            port_output(None, None, None),
                            ip_lines(("wlan0", "192.168.1.10")))
        code, out, err = self.run_list(fake)
        self.assertEqual(code, 0, err)
        entries = self.parse_list(out)["containers"][0]["access-entries"]
        # ssh 类缺项 (22 无映射): reason 在场, 无任何可达 ssh 面
        self.assertTrue(any("ssh 入口" in line and "未附发" in line
                            for line in entries), entries)
        self.assertFalse(any("ssh -p " in line for line in entries), entries)
        self.assertFalse(any("herdr --remote" in line for line in entries), entries)
        self.assertFalse(any("waypipe ssh" in line for line in entries), entries)
        # web 类缺项 (8800 无映射): reason 在场, 无 URL
        self.assertTrue(any("web 入口" in line and "未附发" in line
                            for line in entries), entries)
        self.assertFalse(any("http://" in line for line in entries), entries)
        # 已在场入口照发: 显示栈异常行 (6080 无映射) 与 host-display 行不受影响
        self.assertTrue(any("显示栈 ok 但容器无 6080 映射" in line for line in entries), entries)
        self.assertTrue(any("本机直通" in line for line in entries), entries)


    def test_unknown_display_state_reason_line(self):
        # BR-004 遗留补全: display 状态未知 (记录缺字段/值未识别) 不静默省略 noVNC
        self.records.mkdir()
        write_runtime_file(self.records, [
            runtime_record("swt-undisp-a", podman_id="id-swt-undisp-a".ljust(64, "0"),
                           display=None, headed_script=None),
        ])
        fake = running_fake("swt-undisp-a", "id-swt-undisp-a".ljust(64, "0"),
                            port_output(49410, 49411, 49412),
                            ip_lines(("wlan0", "192.168.1.10")))
        code, out, err = self.run_list(fake)
        self.assertEqual(code, 0, err)
        entries = self.parse_list(out)["containers"][0]["access-entries"]
        # noVNC 缺项 reason 在场 (状态未知不给可达入口); 行首锚定避免误中
        # 窗口直飞 reason 里的 “终端与 noVNC 不受影响” 字样
        self.assertTrue(any(line.startswith("noVNC") and "未附发" in line
                            for line in entries), entries)
        self.assertFalse(any("vnc.html" in line for line in entries), entries)
        # 其他入口行为不变: ssh/web 照发
        self.assertTrue(any("ssh -p 49410 bolo@127.0.0.1" in line
                            for line in entries), entries)
        self.assertTrue(any("http://127.0.0.1:49412" in line
                            for line in entries), entries)


class TestListEmpty(ListCase):
    """TS-002 / TC-002: 空清单分支 (exit 0 + 空清单 + 人话提示)."""

    def test_list_empty_no_containers(self):
        self.records.mkdir()
        fake = FakePodman(ps_rows=[])
        code, out, err = self.run_list(fake)
        self.assertEqual(code, 0, err)
        payload = self.parse_list(out)
        self.assertEqual(payload["containers"], [])
        human_lines = [line for line in out.splitlines() if not line.startswith("LIST ")]
        self.assertTrue(any("无在用沙盒容器" in line for line in human_lines), out)


class TestListRecordState(ListCase):
    """TS-003 / TC-003: 跨仓 runtime 记录合并 — record-state 与 lifecycle 双轴 (D003/D006)."""

    def test_list_record_state_and_lifecycle(self):
        self.records.mkdir()
        (self.records / "runtime").mkdir()
        match_id = "id-swt-match-a".ljust(64, "0")
        retired_id = "id-swt-retired-d".ljust(64, "0")
        (self.records / "runtime" / "alpha.json").write_text(json.dumps({
            "schema": 2,
            "repo": "/repos/alpha",
            "containers": [
                {"name": "swt-match-a", "branch": "feat-a", "podman-id": match_id,
                 "host-display": "ok", "retired": False},
                {"name": "swt-retired-d", "branch": "old-d", "podman-id": retired_id,
                 "retired": True},
            ],
        }), encoding="utf-8")
        # 截断的 runtime 文件 (不可解析): swt-broken-c 的记录在位但读不出
        (self.records / "runtime" / "beta-broken.json").write_text(
            '{"schema": 2, "repo": "/repos/beta", "containers": '
            '[{"name": "swt-broken-c", "branch": "feat-c"', encoding="utf-8")
        # 引号 JSON 串匹配防误配 (评审 C): 本文件提到 swt-prefix-p-old,
        # 不得把 swt-prefix-p 归属为 corrupt; 且它不属任何在场容器 → warnings
        (self.records / "runtime" / "gamma-prefix.json").write_text(
            '{"schema": 2, "repo": "/repos/beta", "containers": '
            '[{"name": "swt-prefix-p-old", ', encoding="utf-8")
        # 无法归属任何容器的损坏文件 → 顶层 warnings (评审 C)
        (self.records / "runtime" / "orphan-corrupt.json").write_text(
            '{"schema": 2, "containers": [{"name": "swt-nobody', encoding="utf-8")
        fake = FakePodman(
            ps_rows=[
                ps_row("swt-match-a", "/repos/alpha", "mother-label-a", state="running"),
                ps_row("swt-retired-d", "/repos/alpha", "old-d", state="exited"),
                ps_row("swt-miss-b", "/repos/beta", "mother-label-b", state="exited"),
                ps_row("swt-broken-c", "/repos/beta", "mother-label-c", state="running"),
                ps_row("swt-prefix-p", "/repos/beta", "mother-label-p", state="exited"),
            ],
            inspect_details={
                "swt-match-a": inspect_detail("swt-match-a", "running", podman_id=match_id),
                "swt-retired-d": inspect_detail("swt-retired-d", "exited", podman_id=retired_id),
                "swt-miss-b": inspect_detail("swt-miss-b", "exited"),
                "swt-broken-c": inspect_detail("swt-broken-c", "running"),
                "swt-prefix-p": inspect_detail("swt-prefix-p", "exited"),
            },
        )
        code, out, err = self.run_list(fake)
        self.assertEqual(code, 0, err)
        by_name = {entry["name"]: entry for entry in self.parse_list(out)["containers"]}
        self.assertEqual(by_name["swt-match-a"]["record-state"], "matched")
        self.assertEqual(by_name["swt-match-a"]["lifecycle"], "active")
        # 匹配后记录优先于 label (branch 取自 runtime 记录)
        self.assertEqual(by_name["swt-match-a"]["branch"], "feat-a")
        self.assertEqual(by_name["swt-retired-d"]["record-state"], "matched")
        self.assertEqual(by_name["swt-retired-d"]["lifecycle"], "retired")
        self.assertEqual(by_name["swt-miss-b"]["record-state"], "missing")
        self.assertEqual(by_name["swt-miss-b"]["lifecycle"], "unknown")
        self.assertEqual(by_name["swt-broken-c"]["record-state"], "corrupt")
        self.assertEqual(by_name["swt-broken-c"]["lifecycle"], "unknown")
        # 裸子串会误配 (swt-prefix-p 是 swt-prefix-p-old 的前缀): 必须按引号内
        # JSON 字符串匹配, 未命中 = missing
        self.assertEqual(by_name["swt-prefix-p"]["record-state"], "missing")
        # 无法归属任何容器的损坏文件 → 顶层 warnings 提及文件名
        payload = self.parse_list(out)
        warnings = payload["warnings"]
        self.assertTrue(any("orphan-corrupt.json" in warning for warning in warnings), warnings)
        self.assertTrue(any("gamma-prefix.json" in warning for warning in warnings), warnings)


class TestListSubprocessBudget(ListCase):
    """TS-004 / TC-004: 非功能 — N 容器时 podman 子进程 ≤ 2+N, 不做多余轮询."""

    def test_list_subprocess_budget(self):
        self.records.mkdir()
        rows, details, ports = [], {}, {}
        for index in range(3):
            name = f"swt-budget-{index}"
            state = "running" if index == 0 else "exited"
            rows.append(ps_row(name, "/repos/alpha", f"b-{index}", state=state))
            details[name] = inspect_detail(name, state)
            if state == "running":
                ports[name] = "22/tcp -> 0.0.0.0:49200\n"
        fake = FakePodman(ps_rows=rows, inspect_details=details, ports=ports)
        code, out, err = self.run_list(fake)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(self.parse_list(out)["containers"]), 3)
        self.assertLessEqual(
            len(fake.podman_calls()), 2 + 3,
            f"podman 子进程超预算: {fake.podman_calls()}")


class TestListReadonlyAndErrors(ListCase):
    """TS-005 / TC-005: 只读纪律 / 单容器采集失败容错 / podman 缺失 ENV 出口 (AC-007b/c/d)."""

    def test_list_readonly_and_collection_errors_and_env(self):
        self.records.mkdir()
        (self.records / "runtime").mkdir()
        runtime_file = self.records / "runtime" / "alpha.json"
        runtime_bytes = json.dumps({
            "schema": 2,
            "repo": "/repos/alpha",
            "containers": [{"name": "swt-keep-a", "branch": "feat-a",
                            "podman-id": "id-swt-keep-a".ljust(64, "0"), "retired": False}],
        }).encode("utf-8")
        runtime_file.write_bytes(runtime_bytes)
        fake = FakePodman(
            ps_rows=[
                ps_row("swt-keep-a", "/repos/alpha", "feat-a", state="running"),
                ps_row("swt-gone-y", "/repos/alpha", "gone-y", state="running"),
                ps_row("swt-idle-z", "/repos/alpha", "idle-z", state="exited"),
                ps_row("swt-quiet-w", "/repos/alpha", "quiet-w", state="running"),
            ],
            # swt-gone-y 不在 inspect 结果中: 枚举后消失 → 单容器采集失败
            inspect_details={
                "swt-keep-a": inspect_detail("swt-keep-a", "running"),
                "swt-idle-z": inspect_detail("swt-idle-z", "exited"),
                "swt-quiet-w": inspect_detail("swt-quiet-w", "running"),
            },
            ports={
                "swt-keep-a": "22/tcp -> 0.0.0.0:49300\n",
                # 退出 0 且输出为空 = 无映射, 不算错误 (swt-quiet-w)
                "swt-quiet-w": "",
                # swt-idle-z 缺席: port 非零退出, 非 running 也要记采集错误
            },
        )
        code, out, err = self.run_list(fake)
        # 只读 (AC-007b): runtime 记录文件内容执行前后不变, 无任何 nft 调用
        self.assertEqual(runtime_file.read_bytes(), runtime_bytes)
        self.assertEqual(fake.nft_calls(), [])
        # 单容器采集失败 (AC-007c): 该条目含 collection-errors 且整体 exit 0
        self.assertEqual(code, 0, err)
        by_name = {entry["name"]: entry for entry in self.parse_list(out)["containers"]}
        gone_errors = by_name["swt-gone-y"]["collection-errors"]
        self.assertTrue(gone_errors)
        # 归属需附 stderr 摘要 (评审 A): 批量 inspect 的缺名错误要可追溯
        self.assertTrue(any("no such container" in error for error in gone_errors), gone_errors)
        self.assertEqual(by_name["swt-keep-a"]["collection-errors"], [])
        # port 错误归属 (评审 B): 非零退出无论 running 与否都记错; 空输出不算错
        idle_errors = by_name["swt-idle-z"]["collection-errors"]
        self.assertTrue(any("podman port" in error for error in idle_errors), idle_errors)
        self.assertEqual(by_name["swt-quiet-w"]["collection-errors"], [])
        # podman 缺失 (AC-007d): exit 4 且 stderr 首行为 ENV 标签行
        real_which = which

        def missing_podman(name, path=None):
            return None if name == "podman" else real_which(name)

        with mock.patch("shutil.which", side_effect=missing_podman):
            stdout, stderr = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                env_code = self.m.main(["list", "--records-root", str(self.records)])
        self.assertEqual(env_code, 4)
        first_line = stderr.getvalue().splitlines()[0]
        self.assertTrue(first_line.startswith("ENV"), stderr.getvalue())
        # OSError 出口 (评审 D): records-root 扫描不可读 → ENV + exit 4, 不出现 2
        runtime_dir = self.records / "runtime"
        runtime_dir.chmod(0o000)
        self.addCleanup(runtime_dir.chmod, 0o755)
        blocked_code, _blocked_out, blocked_err = self.run_list(fake)
        self.assertEqual(blocked_code, 4)
        self.assertTrue(blocked_err.splitlines()[0].startswith("ENV"), blocked_err)


class TestListStoppedEntries(ListCase):
    """TS-031 / TC-031: 非 running 分支 — 无可达入口 + 状态/resume 提示行 + retired 标注 (AC-004)."""

    def test_stopped_no_reachable_entries_with_resume_hint(self):
        self.records.mkdir()
        (self.records / "runtime").mkdir()
        hotfix_id = "id-swt-hotfix-b".ljust(64, "0")
        retired_id = "id-swt-legacy-c".ljust(64, "0")
        (self.records / "runtime" / "alpha.json").write_text(json.dumps({
            "schema": 2,
            "repo": "/repos/alpha",
            "containers": [
                {"name": "swt-hotfix-b", "branch": "hotfix", "podman-id": hotfix_id,
                 "retired": False},
                {"name": "swt-legacy-c", "branch": "legacy", "podman-id": retired_id,
                 "retired": True},
            ],
        }), encoding="utf-8")
        fake = FakePodman(
            ps_rows=[
                ps_row("swt-hotfix-b", "/repos/alpha", "hotfix", state="exited"),
                ps_row("swt-legacy-c", "/repos/alpha", "legacy", state="exited"),
            ],
            inspect_details={
                "swt-hotfix-b": inspect_detail("swt-hotfix-b", "exited", podman_id=hotfix_id),
                "swt-legacy-c": inspect_detail("swt-legacy-c", "exited", podman_id=retired_id),
            },
            ports={
                # 端口映射在场也不得催生可达入口: 非 running 门禁按状态不按端口
                "swt-hotfix-b": (
                    "22/tcp -> 0.0.0.0:49210\n"
                    "6080/tcp -> 0.0.0.0:49211\n"
                    "8800/tcp -> 0.0.0.0:49212\n"
                ),
            },
        )
        code, out, err = self.run_list(fake)
        self.assertEqual(code, 0, err)
        by_name = {entry["name"]: entry for entry in self.parse_list(out)["containers"]}
        hotfix = by_name["swt-hotfix-b"]
        self.assertEqual(hotfix["record-state"], "matched")
        entries = hotfix["access-entries"]
        self.assertTrue(entries, "非 running 容器 access-entries 不应为空")
        joined = "\n".join(entries)
        # 状态行在场 (podman 状态字符串透传) + resume 提示行 (AC-004 命令形态)
        self.assertIn("exited", joined)
        self.assertIn("resume --name swt-hotfix-b", joined)
        # 无可达入口: ssh / 三种 URL / herdr / 直飞 全类型缺席 (漏一类即假绿),
        # 端口号也不得以任何 URL 形态外漏
        for forbidden in ("ssh", "http://", "https://", "vnc", "herdr", "直飞",
                          "49210", "49211", "49212"):
            self.assertNotIn(forbidden, joined,
                             f"非 running 条目出现可达入口字样 {forbidden!r}: {entries}")
        # retired 标注 (AC-004): lifecycle=retired 条目附 仅可终结
        legacy = by_name["swt-legacy-c"]
        self.assertEqual(legacy["lifecycle"], "retired")
        self.assertIn("仅可终结", "\n".join(legacy["access-entries"]))


class TestListUnmatchedEntries(ListCase):
    """TS-032 / TC-032: record-state 分支 — missing/corrupt 标注 + 可组装入口照发/
    逐项 reason 行 + podman rm 指引 (AC-005, D011; spec-P1 合并后修复)."""

    def test_unmatched_running_assembles_live_entries(self):
        # spec-P1 修复 (D011): 记录缺失/损坏但容器在跑 — podman 现查事实能组装的
        # 入口照发 (复用 running+matched 同一条组装路径), 记录派生缺项逐项 reason
        self.records.mkdir()
        (self.records / "runtime").mkdir()
        # swt-broken-q 的记录文件在但不可解析 (corrupt), 引号内名字供归属
        (self.records / "runtime" / "beta-broken.json").write_text(
            '{"schema": 2, "repo": "/repos/beta", "containers": '
            '[{"name": "swt-broken-q", "branch": "feat-q"', encoding="utf-8")
        (self.records / "lan-address").write_text("192.168.1.10\n", encoding="utf-8")
        fake = FakePodman(
            ps_rows=[
                # swt-orphan-x: label 在而本记录根无其 runtime 记录 (missing), running
                ps_row("swt-orphan-x", "/repos/beta", "orphan-x", state="running"),
                ps_row("swt-broken-q", "/repos/beta", "broken-q", state="running"),
            ],
            inspect_details={
                "swt-orphan-x": inspect_detail("swt-orphan-x", "running"),
                "swt-broken-q": inspect_detail("swt-broken-q", "running"),
            },
            ports={
                "swt-orphan-x": port_output(49510, 49511, 49512),
                "swt-broken-q": port_output(49520, 49521, 49522),
            },
            ip_output=ip_lines(("eth0", "192.168.2.20"), ("wlan0", "192.168.1.10")),
        )
        code, out, err = self.run_list(fake)
        self.assertEqual(code, 0, err)
        by_name = {entry["name"]: entry for entry in self.parse_list(out)["containers"]}
        orphan = by_name["swt-orphan-x"]
        self.assertEqual(orphan["record-state"], "missing")
        entries = orphan["access-entries"]
        # 可组装入口在场 (端口/网卡都是 podman/host 现查事实, 与记录无关):
        # ssh 双入口 (含公开密码约定), web 双 URL, herdr remote, lan 已确认/候选组
        self.assertTrue(any("ssh -p 49510 bolo@127.0.0.1" in line
                            and "密码 sandbox" in line for line in entries), entries)
        self.assertTrue(any("ssh -p 49510 bolo@192.168.1.10" in line
                            for line in entries), entries)
        self.assertTrue(any("http://127.0.0.1:49512" in line for line in entries), entries)
        self.assertTrue(any("http://192.168.1.10:49512" in line for line in entries), entries)
        self.assertTrue(any("herdr --remote ssh://bolo@127.0.0.1:49510" in line
                            for line in entries), entries)
        self.assertTrue(any("192.168.1.10" in line and "已确认" in line
                            for line in entries), entries)
        self.assertTrue(any("192.168.2.20" in line and "候选 (未确认可达)" in line
                            for line in entries), entries)
        # lan 组是 host 级事实: 已确认组排最前, 候选组照列
        self.assertEqual(orphan["lans"][0],
                         {"addr": "192.168.1.10", "iface": "wlan0", "kind": "confirmed"})
        # 记录派生缺项各有一条显式 reason (BR-004): 显示状态未知 (noVNC 不给
        # 可达 URL)/私钥路径/直飞脚本/host-display — 全部不静默
        self.assertTrue(any(line.startswith("noVNC") and "未附发" in line
                            for line in entries), entries)
        self.assertFalse(any("vnc.html" in line for line in entries), entries)
        self.assertTrue(any("私钥" in line and "未附发" in line
                            for line in entries), entries)
        # 诚实 reason (D011/BR-004): 记录缺失/不可解析时启动脚本有无不可知,
        # 不得断言 无实例启动脚本 (那是 matched+真无脚本场景的文案)
        self.assertTrue(any("窗口直飞未附发" in line and "记录不可用" in line
                            for line in entries), entries)
        self.assertFalse(any("无实例启动脚本" in line for line in entries), entries)
        self.assertTrue(any("本机直通状态未附发" in line for line in entries), entries)
        # 状态行 + podman rm 指引保留, 标注用记录轴标签 (D006)
        orphan_text = "\n".join(entries)
        self.assertIn("本记录根无记录", orphan_text)
        self.assertIn("podman rm swt-orphan-x", orphan_text)
        # 全条目无 terminate 字样 (D011)
        self.assertNotIn("terminate", json.dumps(orphan, ensure_ascii=False))
        # corrupt + running 同一条组装路径, 标注换 记录不可解析
        broken = by_name["swt-broken-q"]
        self.assertEqual(broken["record-state"], "corrupt")
        broken_entries = broken["access-entries"]
        self.assertTrue(any("ssh -p 49520 bolo@127.0.0.1" in line
                            for line in broken_entries), broken_entries)
        self.assertTrue(any("http://127.0.0.1:49522" in line
                            for line in broken_entries), broken_entries)
        broken_text = "\n".join(broken_entries)
        self.assertIn("记录不可解析", broken_text)
        self.assertIn("podman rm swt-broken-q", broken_text)
        self.assertNotIn("terminate", json.dumps(broken, ensure_ascii=False))

    def test_unmatched_stopped_no_reachable_entries(self):
        # BR-003: 非 running 的 missing/corrupt 行为与现状一致 — 无可达入口
        # (端口在场也不催生), 状态行 + 笼统 reason 行 + podman rm 指引
        self.records.mkdir()
        (self.records / "runtime").mkdir()
        (self.records / "runtime" / "beta-broken.json").write_text(
            '{"schema": 2, "repo": "/repos/beta", "containers": '
            '[{"name": "swt-broke-f", "branch": "feat-f"', encoding="utf-8")
        fake = FakePodman(
            ps_rows=[
                ps_row("swt-miss-e", "/repos/beta", "miss-e", state="exited"),
                ps_row("swt-broke-f", "/repos/beta", "broke-f", state="exited"),
            ],
            inspect_details={
                "swt-miss-e": inspect_detail("swt-miss-e", "exited"),
                "swt-broke-f": inspect_detail("swt-broke-f", "exited"),
            },
            # 端口映射在场也不得催生可达入口: 非 running 门禁按状态不按端口
            ports={
                "swt-miss-e": port_output(49610, 49611, 49612),
                "swt-broke-f": port_output(49620, 49621, 49622),
            },
        )
        code, out, err = self.run_list(fake)
        self.assertEqual(code, 0, err)
        by_name = {entry["name"]: entry for entry in self.parse_list(out)["containers"]}
        self.assertEqual(by_name["swt-miss-e"]["record-state"], "missing")
        self.assertEqual(by_name["swt-broke-f"]["record-state"], "corrupt")
        for name, label in (("swt-miss-e", "本记录根无记录"),
                            ("swt-broke-f", "记录不可解析")):
            entry = by_name[name]
            joined = "\n".join(entry["access-entries"])
            # 状态行 + 笼统 reason 行 + podman rm 指引, 不给 resume (无记录可恢复)
            self.assertIn("exited", joined)
            self.assertIn(label, joined)
            self.assertIn("reason", joined)
            self.assertIn(f"podman rm {name}", joined)
            self.assertNotIn("resume", joined)
            # 无可达入口: 全入口类型缺席, 端口号也不得外漏
            for forbidden in ("ssh", "http://", "https://", "vnc", "herdr", "直飞",
                              "49610", "49611", "49612", "49620", "49621", "49622"):
                self.assertNotIn(forbidden, joined,
                                 f"非 running 条目出现可达入口字样 {forbidden!r}: {joined}")
            self.assertNotIn("terminate", json.dumps(entry, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
