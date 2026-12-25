"""Split out of test_agent_sandbox_contracts.py: test_agent_sandbox_contracts_09_macos_support_stages."""
import argparse  # noqa: F401
import io  # noqa: F401
import ipaddress  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import re  # noqa: F401
import shutil  # noqa: F401
import socket  # noqa: F401
import stat  # noqa: F401
import subprocess  # noqa: F401
import tempfile  # noqa: F401
import threading  # noqa: F401
import time  # noqa: F401
import types  # noqa: F401
from pathlib import Path  # noqa: F401
from types import SimpleNamespace  # noqa: F401
from unittest.mock import Mock  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    ROOT, isolated_host, one_claude_account, rt, s, scenario,
)


# --- macOS support, stages 3 and 4 (more in test_macos_integration.py) --------------------------------------------

def test_browser_forward(scenario, tmp_path):
    left, right = socket.socketpair()
    line = {"happy": b'{"url": "https://example.org"}\n', "sad": b"x" * 9000 + b"\n", "edge": b'{"url": 1}'}[scenario]
    right.sendall(line)
    if scenario == "edge":
        right.shutdown(socket.SHUT_WR)  # cut off: no end of line

    def host():
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            for request in tmp_path.glob("*.request"):
                request.unlink()
                (tmp_path / request.name.replace(".request", ".reply")).write_text('{"ok": true, "message": "m"}\n')
                return
            time.sleep(0.02)
    thread = threading.Thread(target=host, daemon=True)
    thread.start()
    rt.browser_forward(left, tmp_path, 1, wait=3)
    answer = json.loads(right.makefile().readline())
    assert answer["ok"] is (scenario == "happy")
    thread.join(6)


def test_browser_relay(scenario, tmp_path):
    sock = Path(tempfile.mkdtemp(prefix="br-", dir="/tmp")) / "open.sock"
    stop = threading.Event()
    if scenario == "edge":
        stop.set()  # stopped before it took anything: it ends at once
    thread = threading.Thread(target=rt.browser_relay, args=(str(sock), tmp_path / "requests", stop),
                              kwargs={"wait": 0.3}, daemon=True)
    thread.start()
    try:
        if scenario == "edge":
            thread.join(5)
            assert not thread.is_alive()
            return
        deadline = time.monotonic() + 5
        while not sock.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        out = io.StringIO()
        url = "https://example.org" if scenario == "happy" else "ftp://example.org"
        assert rt.open_request([url], socket_path=str(sock), out=out) == 1
        # nobody on the host answers here: said, not hanging (an ftp URL never leaves the sandbox at all)
        assert ("did not take the request" in out.getvalue()) is (scenario == "happy")
    finally:
        stop.set()
        thread.join(5)
        shutil.rmtree(sock.parent, ignore_errors=True)


def test_folded(scenario, monkeypatch):
    monkeypatch.setattr(s.sys, "platform", "linux" if scenario == "edge" else "darwin")
    path = {"happy": "/Users/Ada/Library", "sad": "/", "edge": "/home/Ada"}[scenario]
    assert s.folded(path) == Path(path.casefold() if scenario != "edge" else path)


def test_claude_keychain_login(scenario, monkeypatch):
    monkeypatch.setattr(s.sys, "platform", "linux" if scenario == "edge" else "darwin")
    def runner(argv, **kwargs):
        assert "-w" not in argv  # the value is never asked for
        if scenario == "sad":
            raise OSError("no security")
        return SimpleNamespace(returncode=0)
    assert s.claude_keychain_login(runner) is (scenario == "happy")


def test_mcp_volume(scenario, tmp_path):
    directory = {"happy": tmp_path / "mcp" / "files" / "sock", "sad": tmp_path / "mcp" / "a b;c" / "sock",
                 "edge": Path("/sock")}[scenario]
    volume = s.mcp_volume(directory)
    assert re.fullmatch(r"sandbox-ai-mcp-[A-Za-z0-9_.-]+-[0-9a-f]{12}", volume)
    assert volume.startswith({"happy": "sandbox-ai-mcp-files-", "sad": "sandbox-ai-mcp-a_b_c-",
                              "edge": "sandbox-ai-mcp-server-"}[scenario])


def test_added_api_keys(scenario, tmp_path):
    path = tmp_path / rt.ADDED_API_KEYS
    entry = {"host": "Dev.To", "port": 443, "name": "DEVTO", "placeholder": "sandbox-ai-api-key-placeholder-DEVTO",
             "key": "k-123"}
    if scenario == "happy":
        path.write_text(json.dumps({"version": 1, "api_keys": [entry]}))
        first = rt.added_api_keys(path)
        assert first == [{**entry, "host": "dev.to"}]
        assert rt.added_api_keys(path) is first, "read again only when the file changes"
    elif scenario == "sad":
        path.write_text(json.dumps({"api_keys": [{**entry, "key": "a b"}, {**entry, "placeholder": "x"}, 7]}))
        assert rt.added_api_keys(path) == []
        path.write_text("{")
        assert rt.added_api_keys(path) == []
    else:
        assert rt.added_api_keys(tmp_path / "none.json") == []
        path.write_text(json.dumps([entry]))  # not an object
        assert rt.added_api_keys(path) == []


def test_no_delay(scenario):
    import socket as socket_module
    if scenario == "happy":
        with socket_module.socket() as sock:
            rt.no_delay(sock)
            assert sock.getsockopt(socket_module.IPPROTO_TCP, socket_module.TCP_NODELAY) != 0
    elif scenario == "sad":
        with socket_module.socket(socket_module.AF_UNIX, socket_module.SOCK_STREAM) as sock:
            rt.no_delay(sock)  # no TCP: nothing to set, nothing raised
    else:
        rt.no_delay(None)  # not a socket at all


def test_peer_done(scenario):
    import select as select_module
    import socket as socket_module
    left, right = socket_module.socketpair()
    with left, right:
        if scenario == "happy":
            right.sendall(b"\x16\x03")
            right.close()  # gone, its bytes still unread
            assert rt.peer_done(left) is bool(getattr(select_module, "POLLRDHUP", 0))
        elif scenario == "sad":
            right.sendall(b"\x16\x03")  # still there: it may send the rest
            assert rt.peer_done(left) is False
        else:
            left.close()
            assert rt.peer_done(left) is bool(getattr(select_module, "POLLRDHUP", 0))  # (no descriptor: done)


def test_wait_ready(scenario):
    import socket as socket_module
    left, right = socket_module.socketpair()
    with left, right:
        if scenario == "happy":
            right.sendall(b"x")
            assert rt.wait_ready([left, right], [right], 1) == ([left], [right])
        elif scenario == "sad":
            assert rt.wait_ready([left], (), 0.05) == ([], [])  # nothing within the time
            closed = socket_module.socket()
            closed.close()
            with pytest.raises(ValueError):
                rt.wait_ready([closed], (), 0)  # as select(): a closed socket is refused
        else:
            right.close()
            assert rt.wait_ready([left.fileno()], (), 1) == ([left.fileno()], [])  # the peer's end reads as readable


def test_option_actions(scenario):
    actions = s.option_actions()
    if scenario == "happy":
        assert actions["--allow-host"].dest == "allow_host" and actions["-w"] is actions["--workspace"]
    elif scenario == "sad":
        assert "--no-such-option" not in actions
    else:
        assert s.option_actions() is actions, "built once"


def test_checked_api_keys(scenario):
    entry = {"host": "API.x.org", "port": 443, "name": "K", "placeholder": "sandbox-ai-api-key-placeholder-K",
             "key": "abc"}
    if scenario == "happy":
        assert rt.checked_api_keys([entry]) == [{**entry, "host": "api.x.org"}]
    elif scenario == "sad":
        assert rt.checked_api_keys([{**entry, "placeholder": "sandbox-ai-api-key-placeholder-OTHER"},
                                    {**entry, "port": True}, {**entry, "key": "a\nb"}, "x"]) == []
    else:
        assert rt.checked_api_keys(None) == [] and len(rt.checked_api_keys([entry] * 100)) == rt.API_KEYS_LIMIT


def test_give_api_keys(scenario, tmp_path):
    import os as os_module
    entry = {"host": "api.x.org", "port": 443, "name": "K", "placeholder": "sandbox-ai-api-key-placeholder-K",
             "key": "abc"}
    path = tmp_path / rt.ADDED_API_KEYS
    if scenario == "happy":
        owner = (os_module.getuid(), os_module.getgid())
        assert rt.give_api_keys([entry], path, owner=owner) == ["K"]
        assert path.stat().st_mode & 0o777 == 0o600 and rt.added_api_keys(path) == [entry]
        rt.give_api_keys([entry], path)  # by default the directory's owner (the proxy's user in a sandbox)
        assert path.stat().st_uid == tmp_path.stat().st_uid
    elif scenario == "sad":
        with pytest.raises(ValueError, match="every key has"):
            rt.give_api_keys([{**entry, "key": "a b"}], path)
        with pytest.raises(ValueError, match="without the connection proxy"):
            rt.give_api_keys([entry], tmp_path / "missing" / "keys.json")
        assert not path.exists()
    else:
        assert rt.give_api_keys([], path, owner=(os_module.getuid(), os_module.getgid())) == []
        assert rt.added_api_keys(path) == []



def test_own_host_names(scenario):
    """git, sudo and hostname -f look the sandbox's own name up: in /etc/hosts it never reaches the DNS stub (it was
    refused there and logged as a name outside the allowed hosts: "lookup of agent-claude-…")."""
    if scenario == "happy":
        a = types.SimpleNamespace(run_id="claude-f46e2339", vpn_pod=None, pod_name=None, agent="claude")
        own = s.own_host_names(a)
        assert own == ["agent-sandbox", "agent-claude-f46e2339"]
        text = s.hosts_file({"example.org": ["203.0.113.1"]}, own)
        assert text.splitlines()[:2] == ["127.0.0.1 localhost agent-sandbox agent-claude-f46e2339",
                                         "::1 localhost agent-sandbox agent-claude-f46e2339"]
    elif scenario == "sad":  # nothing known of the run yet: only Bubblewrap's name, never a made-up pod name
        assert s.own_host_names(types.SimpleNamespace(run_id=None, vpn_pod=None, pod_name=None, agent="claude")) == \
            ["agent-sandbox"]
        assert s.hosts_file({}, ["localhost"]).startswith("127.0.0.1 localhost\n")
    else:  # a VPN's pod names the sandbox
        assert s.own_host_names(types.SimpleNamespace(run_id=None, vpn_pod="vpn-work", pod_name=None,
                                                      agent="claude")) == ["agent-sandbox", "vpn-work"]


# --- --nested-containers and --tmp-size (tests/test_nested_containers.py has the whole story) -------------------

NESTED_SUBUIDS = [(0, 1000, 1), (1, 100000, 65536)]


@pytest.fixture
def nested_devices_present(monkeypatch):
    present = set(s.NESTED_DEVICES)
    real = os.path.exists
    monkeypatch.setattr(s.os.path, "exists", lambda p: str(p) in present if str(p) in s.NESTED_DEVICES else real(p))
    return present


def test_nested(scenario):
    if scenario == "happy":
        assert s.nested(s.parse_args(["claude", "--nested-containers"])) is True
    elif scenario == "sad":
        assert s.nested(s.parse_args(["claude"])) is False
    else:  # a namespace of another command (an MCP server's) has no such attribute
        assert s.nested(SimpleNamespace()) is False


def test_nested_reserved_ids(scenario):
    ids = s.nested_reserved_ids()
    if scenario == "happy":
        assert ids == [1, 2, 950, 951, 952, 953]  # (952: the HTTP/3 gateway's own user, 0.2.84; 953: the browser's)
    elif scenario == "sad":
        assert 0 not in ids  # the agent's own ID is never reserved: it stays the owner of what it writes
    else:
        assert ids == sorted(set(ids)) and s.RUNTIME.PROXY_UID in ids


def test_nested_devices(scenario, nested_devices_present, monkeypatch):
    a = s.parse_args(["claude", "--nested-containers"])
    if scenario == "happy":
        assert s.nested_devices(a) == ["/dev/fuse", "/dev/net/tun"]
    elif scenario == "sad":
        nested_devices_present.clear()
        assert s.nested_devices(a) == []
    else:  # an engine elsewhere (macOS' VM): its own devices, not this host's
        nested_devices_present.clear()
        monkeypatch.setattr(s, "local_engine", lambda a: False)
        assert s.nested_devices(a) == ["/dev/fuse", "/dev/net/tun"]


def test_nested_storage(scenario, nested_devices_present):
    a = s.parse_args(["claude", "--nested-containers"])
    if scenario == "happy":
        assert s.nested_storage(a) == "overlay"
    elif scenario == "sad":
        nested_devices_present.discard("/dev/fuse")
        assert s.nested_storage(a) == "vfs"
    else:
        nested_devices_present.discard("/dev/net/tun")
        assert s.nested_storage(a) == "overlay"


def test_check_nested(scenario, nested_devices_present, monkeypatch):
    if scenario == "happy":
        s.check_nested(s.parse_args(["claude", "--nested-containers"]))
        s.check_nested(s.parse_args(["claude", "--backend", "bwrap"]))  # not asked for: nothing checked
    elif scenario == "sad":
        with pytest.raises(ValueError, match="Podman backend"):
            s.check_nested(s.parse_args(["claude", "--nested-containers", "--backend", "bwrap"]))
        a = s.parse_args(["claude", "--nested-containers"])
        a.vpn, a.vpn_profile = "anon", {"type": "tor"}
        with pytest.raises(ValueError, match="refused behind Tor"):
            s.check_nested(a)
    else:
        nested_devices_present.discard("/dev/net/tun")
        with pytest.raises(ValueError, match="/dev/net/tun"):
            s.check_nested(s.parse_args(["claude", "--nested-containers"]))
        with pytest.raises(ValueError, match="--podman-url"):
            s.check_nested(s.parse_args(["claude", "--nested-containers", "--podman-url", "unix:///tmp/p.sock"]))


def test_nested_files(scenario, nested_devices_present):
    a = s.parse_args(["claude", "--nested-containers"])
    if scenario == "sad":
        nested_devices_present.discard("/dev/fuse")
    files = s.nested_files(a)
    assert set(files) == {"containers/containers.conf", "containers/storage.conf"}
    storage = files["containers/storage.conf"]
    if scenario == "happy":
        assert 'netns = "host"' in files["containers/containers.conf"] and "fuse-overlayfs" in storage
    elif scenario == "sad":
        assert 'driver = "vfs"' in storage and "mount_program" not in storage
    else:  # nothing of the host in it: the same text on every host
        assert str(Path.home()) not in "".join(files.values())


def test_nested_plan(scenario, nested_devices_present):
    if scenario == "happy":
        plan = s.nested_plan(s.parse_args(["claude", "--nested-containers"]))
        assert plan["reserved_ids"] == [1, 2, 950, 951, 952, 953] and plan["capabilities_added"] == ["SETFCAP"]
    elif scenario == "sad":
        assert s.nested_plan(s.parse_args(["claude"])) is None
    else:
        nested_devices_present.discard("/dev/fuse")
        assert s.nested_plan(s.parse_args(["claude", "--nested-containers"]))["storage"]["driver"] == "vfs"


def test_nested_notes(scenario, tmp_path, monkeypatch):
    monkeypatch.setattr(s, "USERNS_RESTRICTION", tmp_path / "restrict")
    if scenario == "happy":
        assert len(s.nested_notes(s.parse_args(["claude", "--nested-containers"]))) == 2
    elif scenario == "sad":
        assert s.nested_notes(s.parse_args(["claude"])) == []
    else:
        (tmp_path / "restrict").write_text("1\n")
        monkeypatch.setattr(s, "local_engine", lambda a: True)
        assert "apparmor_restrict_unprivileged_userns=0" in s.nested_notes(
            s.parse_args(["claude", "--nested-containers"]))[-1]


def test_size_bytes(scenario):
    if scenario == "happy":
        assert s.size_bytes("4g") == 4 << 30 and s.size_bytes("512m") == 512 << 20 and s.size_bytes("8K") == 8 << 10
    elif scenario == "sad":
        with pytest.raises(ValueError):
            s.size_bytes("lots")
    else:
        assert s.size_bytes("1048576") == 1 << 20


def test_check_tmp_size(scenario):
    if scenario == "happy":
        s.check_tmp_size(s.parse_args(["claude", "--tmp-size", "3g"]))
        s.check_tmp_size(s.parse_args(["claude"]))
    elif scenario == "sad":
        for argv, message in ((["--tmp-size", "9g"], "memory limit"), (["--tmp-size", "x"], "expects a size"),
                              (["--tmp-size", "1g", "--backend", "bwrap"], "Podman backend")):
            with pytest.raises(ValueError, match=message):
                s.check_tmp_size(s.parse_args(["claude", *argv]))
    else:
        s.check_tmp_size(s.parse_args(["claude", "--tmp-size", "4g"]))  # exactly half the memory limit
        s.check_tmp_size(s.parse_args(["claude", "--tmp-size", str(4 << 30)]))  # the same in bytes
        with pytest.raises(ValueError, match="half the memory limit"):
            s.check_tmp_size(s.parse_args(["claude", "--tmp-size", "8g"]))
        with pytest.raises(ValueError, match="at least 16m"):
            s.check_tmp_size(s.parse_args(["claude", "--tmp-size", "15m"]))


def test_tmp_mount_size(scenario, monkeypatch):
    monkeypatch.setattr(s, "enforced_limits", lambda a: ({"memory": "8g"}, []))
    if scenario == "happy":
        assert s.tmp_mount_size(s.parse_args(["claude", "--tmp-size", "6g"])) == f",size={6 << 30}"
    elif scenario == "sad":
        assert s.tmp_mount_size(s.parse_args(["claude"])) == f",size={4 << 30}"
    else:
        monkeypatch.setattr(s, "enforced_limits", lambda a: ({}, []))
        assert s.tmp_mount_size(s.parse_args(["claude"])) == ""  # a limit asked for but not enforced here
        assert s.tmp_mount_size(s.parse_args(["claude", "--tmp-size", "1g"])) == f",size={1 << 30}"
        monkeypatch.setattr(s, "host_memory", lambda path=None: 8 << 30)
        monkeypatch.setattr(s, "local_engine", lambda a: True)
        assert s.tmp_mount_size(s.parse_args(["claude", "--memory", "none"])) == f",size={2 << 30}"


def test_parse_id_map(scenario):
    if scenario == "happy":
        assert rt.parse_id_map("0 1000 1\n1 100000 65536\n") == NESTED_SUBUIDS
    elif scenario == "sad":
        with pytest.raises(ValueError):
            rt.parse_id_map("0 1000\n")
    else:
        assert rt.parse_id_map("\n  \n") == []


def test_nested_id_map(scenario):
    if scenario == "happy":
        assert rt.nested_id_map(NESTED_SUBUIDS, [1, 2, 950]) == [(0, 0, 1), (1, 65535, 2), (3, 3, 947),
                                                                  (951, 951, 64584)]
    elif scenario == "sad":
        with pytest.raises(RuntimeError, match="maps no root"):
            rt.nested_id_map([(1, 100000, 10)], [1])
    else:  # only the agent's own ID: nothing else to map, nothing to stand in for the reserved ones
        assert rt.nested_id_map([(0, 1000, 1)], [1, 2, 950]) == [(0, 0, 1)]


def test_id_map_text(scenario):
    if scenario == "happy":
        assert rt.id_map_text([(0, 0, 1), (3, 3, 947)]) == "0 0 1\n3 3 947\n"
    elif scenario == "sad":
        assert rt.id_map_text([]) == ""
    else:
        assert rt.parse_id_map(rt.id_map_text(NESTED_SUBUIDS)) == NESTED_SUBUIDS


def test_mapped_outside(scenario):
    extents = [(0, 0, 1), (3, 3, 947)]
    if scenario == "happy":
        assert rt.mapped_outside(extents, 0) and rt.mapped_outside(extents, 949)
    elif scenario == "sad":
        assert not rt.mapped_outside(extents, 1) and not rt.mapped_outside(extents, 950)
    else:
        assert not rt.mapped_outside([], 0)


def test_libc_mount(scenario, tmp_path):
    calls = []

    class Libc:
        def mount(self, *args):
            calls.append(args)
            return -1 if scenario == "sad" else 0
    if scenario == "sad":
        with pytest.raises(OSError, match="mount proc on"):
            rt.libc_mount(Libc(), "proc", tmp_path, "proc", rt.MS_NOSUID)
    else:
        rt.libc_mount(Libc(), "/a", tmp_path, None if scenario == "edge" else "tmpfs", rt.MS_BIND, "mode=0")
        source, target, fstype, flags, data = calls[0]
        assert source == b"/a" and target == os.fsencode(str(tmp_path)) and flags.value == rt.MS_BIND
        assert fstype == (None if scenario == "edge" else b"tmpfs") and data == b"mode=0"


def test_nested_setup(scenario, tmp_path, monkeypatch):
    proc = tmp_path / "proc"
    (proc / "self").mkdir(parents=True)
    for name in ("uid_map", "gid_map"):
        (proc / "self" / name).write_text("0 1000 1\n1 100000 65536\n" if scenario != "edge" else "1 100000 5\n")
    monkeypatch.setattr(rt, "NESTED_DIR", tmp_path / "nested")
    monkeypatch.setattr(rt, "NESTED_USERNS", tmp_path / "nested" / "userns")
    monkeypatch.setattr(rt, "NESTED_HIDDEN", tmp_path / "nested" / "hidden")
    mounts = []

    class Libc:
        def unshare(self, kind):
            return -1 if scenario == "sad" else 0

        def mount(self, *args):
            mounts.append(os.fsdecode(args[1]))
            return 0
    real_fork = os.fork

    def fork():
        pid = real_fork()
        if pid:
            (proc / str(pid) / "ns").mkdir(parents=True)
        return pid
    monkeypatch.setattr(rt.os, "fork", fork)
    if scenario == "happy":
        rt.nested_setup([1, 2, 950], Libc(), proc)
        assert mounts[0] == str(tmp_path / "nested" / "userns") and mounts[-1] == str(tmp_path / "nested" / "hidden")
    elif scenario == "sad":
        with pytest.raises(RuntimeError, match="could not be made"):
            rt.nested_setup([1, 2, 950], Libc(), proc)
    else:  # a sandbox namespace without root: refused before anything is made
        with pytest.raises(RuntimeError, match="maps no root"):
            rt.nested_setup([1, 2, 950], Libc(), proc)
        assert mounts == [] and not (tmp_path / "nested").exists()


def test_nested_ipc(scenario, tmp_path, capsys):
    rt = s.RUNTIME
    calls = []
    mqueue = tmp_path / "mqueue"
    if scenario != "edge":
        mqueue.mkdir()

    class Libc:
        def unshare(self, kind):
            calls.append(("unshare", kind))
            return -1 if scenario == "sad" else 0

        def mount(self, source, target, fstype, flags, data):
            calls.append(("mount", fstype))
            return 0
    if scenario == "happy":  # its own IPC namespace and a fresh mqueue there
        assert rt.nested_ipc(Libc(), mqueue) is True
        assert calls == [("unshare", rt.CLONE_NEWIPC), ("mount", b"mqueue")]
    elif scenario == "sad":  # none to be had: said, nothing mounted, the run goes on
        assert rt.nested_ipc(Libc(), mqueue) is False and calls == [("unshare", rt.CLONE_NEWIPC)]
        assert "no IPC namespace of its own" in capsys.readouterr().err
    else:  # no /dev/mqueue to mount on: the namespace alone
        assert rt.nested_ipc(Libc(), mqueue) is True and calls == [("unshare", rt.CLONE_NEWIPC)]


def test_enter_nested_userns(scenario, tmp_path):
    userns = tmp_path / "userns"
    userns.write_text("")
    proc = tmp_path / "proc"
    (proc / "self").mkdir(parents=True)
    text = "0 0 1\n3 3 947\n" if scenario != "edge" else "0 0 1\n1 1 2\n"
    for name in ("uid_map", "gid_map"):
        (proc / "self" / name).write_text(text)

    class Libc:
        def setns(self, fd, kind):
            assert kind == rt.CLONE_NEWUSER
            return -1 if scenario == "sad" else 0

        def unshare(self, kind):
            assert kind in (rt.CLONE_NEWNS, rt.CLONE_NEWIPC)
            return 0
    if scenario == "happy":
        (tmp_path / "sys" / "fs" / "cgroup").mkdir(parents=True)
        rt.enter_nested_userns([1, 2, 950], userns, Libc(), proc, run_dirs=(str(tmp_path / "run" / "libpod"),),
                               sys_root=tmp_path / "sys", mqueue=tmp_path / "none")
    elif scenario == "sad":
        with pytest.raises(OSError, match="cannot enter"):
            rt.enter_nested_userns([1, 2, 950], userns, Libc(), proc)
    else:
        with pytest.raises(RuntimeError, match=r"reserved IDs \[1, 2\]"):
            rt.enter_nested_userns([1, 2, 950], userns, Libc(), proc)


# --- the kill switch (sandbox-ai net cut; its own tests: tests/test_killswitch.py, test_killswitch_live.py) ---------

CUT_SETTINGS = {"host_ports": [8080], "api": {"https": ["192.0.2.10"], "tcp": [["10.0.0.5", 11434]], "loopback": [],
                                              "names": ["api.example.org"]}}


def cut_view(mode, **changes):
    return {**rt.cut_settings({**CUT_SETTINGS, **changes}), "mode": mode}


def test_cut_settings(scenario):
    if scenario == "happy":
        settings = rt.cut_settings(CUT_SETTINGS)
        assert settings["api"]["https"] == ["192.0.2.10"] and settings["api"]["tcp"] == [["10.0.0.5", 11434]]
        assert settings["tor"] is False and settings["machine_host"] is None
    elif scenario == "sad":  # a value the supervisor cannot trust: refused
        with pytest.raises(ValueError):
            rt.cut_settings({"api": {"tcp": [["10.0.0.5", 0]]}})
    else:  # nothing known: a cut keeps no model API
        assert rt.cut_settings(None) == rt.cut_settings({}) and rt.cut_settings(None)["api"]["https"] == []


def test_cut_local(scenario):
    ip = ipaddress.ip_address
    if scenario == "happy":
        assert rt.cut_local({}, ip("192.168.1.20")) and rt.cut_local({}, ip("fd00::1"))
    elif scenario == "sad":
        assert not rt.cut_local({}, ip("198.51.100.7"))
    else:  # behind Tor only the bypass target, TCP
        tor = {"tor": True, "bypass": [["192.168.1.20", 1234]]}
        assert rt.cut_local(tor, ip("192.168.1.20"), 1234) and not rt.cut_local(tor, ip("192.168.1.20"), 22)
        assert not rt.cut_local(tor, ip("192.168.1.20"), 1234, "udp")


def test_cut_class(scenario):
    cut = cut_view("all")
    if scenario == "happy":
        assert [rt.cut_class(cut, *where) for where in (("127.0.0.1", 8080), ("192.168.1.2", 22), ("1.1.1.1", 443))] \
            == ["host", "local", "remote"]
    elif scenario == "sad":
        with pytest.raises(ValueError):
            rt.cut_class(cut, "not an address", 1)
    else:  # lookups: the stub is the sandbox's own, any other nameserver a way to the internet
        assert rt.cut_class(cut, "127.0.0.1", 53, "udp") == "own" and rt.cut_class(cut, "127.0.53.1", 53, "udp") == "dns"
        assert rt.cut_class(cut, "192.168.1.1", 53, "udp") == "dns"
        assert rt.cut_class(cut, "127.0.0.1", 8080, "udp") == "own"


def test_cut_allows(scenario):
    if scenario == "happy":
        assert rt.cut_allows(cut_view("api"), "192.0.2.10", 443) and rt.cut_allows(cut_view("remote"), "10.0.0.5", 22)
    elif scenario == "sad":
        assert not rt.cut_allows(cut_view("api"), "198.51.100.7", 443)
        assert not rt.cut_allows(cut_view("local"), "127.0.0.1", 8080)
        assert not rt.cut_allows(cut_view("all"), "1.1.1.1", 53, "udp")
    else:  # no cut takes nothing; an unknown mode refuses everything, even the sandbox's own
        assert rt.cut_allows(None, "198.51.100.7", 443) and not rt.cut_allows({"mode": "x"}, "127.0.0.1", 3000)


def test_cut_name_allows(scenario):
    if scenario == "happy":
        assert rt.cut_name_allows(cut_view("api"), "192.0.2.10", 443, "api.example.org")
    elif scenario == "sad":  # another name behind the provider's CDN address
        assert not rt.cut_name_allows(cut_view("api"), "192.0.2.10", 443, "other.example")
    else:  # the --llm server by address and port, and every other mode, ask for no name
        assert rt.cut_name_allows(cut_view("api"), "10.0.0.5", 11434, None)
        assert rt.cut_name_allows(cut_view("remote"), "192.0.2.10", 443, None)


def test_cut_reason(scenario):
    if scenario == "happy":
        assert rt.cut_reason({"mode": "api"}).startswith("cut by the kill switch (api: only its model API")
    elif scenario == "sad":
        assert "unknown mode" in rt.cut_reason({"mode": "x"})
    else:
        assert "sandbox-ai net cut RUN off" in rt.cut_reason(None)


def test_nft_set(scenario):
    if scenario == "happy":
        assert rt.nft_set([80, 443]) == "{ 80, 443 }"
    elif scenario == "sad":
        assert rt.nft_set([]) == "{  }"  # never used empty: cut_rules leaves such a rule out
    else:
        assert rt.nft_set(["10.0.0.0/8"]) == "{ 10.0.0.0/8 }"


def test_cut_rules(scenario):
    if scenario == "happy":
        rules = rt.cut_rules(cut_view("api"))
        assert rules.startswith("flush chain inet agent_sandbox cut\n")
        chains = [line for line in rules.splitlines() if not line.startswith(("flush set", "add element"))]
        assert chains[-1].endswith(f"cut_api {rt.CUT_REJECT}")  # (then the sets are emptied and filled)
        assert "add rule inet agent_sandbox cut jump cut_api" in rules
        # the model API's addresses are in sets (0.2.83): one rule for each, however long the list
        assert "ct original ip daddr @cut_api_https4 meta l4proto tcp ct original proto-dst 443 return" in rules
        assert "add element inet agent_sandbox cut_api_https4 { 192.0.2.10 }" in rules
    elif scenario == "sad":
        with pytest.raises(ValueError):
            rt.cut_rules({"mode": "everything"})
    else:  # lifted: the cut chain and every mode's chain empty
        lines = rt.cut_rules(None).splitlines()
        assert lines[:1 + 2 * len(rt.CUT_MODES)] == ["flush chain inet agent_sandbox cut"] + [
            line for mode in rt.CUT_MODES for line in (f"add chain inet agent_sandbox cut_{mode}",
                                                       f"flush chain inet agent_sandbox cut_{mode}")]
        # (and its sets emptied: nothing is added)
        assert all(line.startswith("flush set inet agent_sandbox cut_") for line in lines[1 + 2 * len(rt.CUT_MODES):])
        assert not any(line.startswith("add element") for line in lines)


def test_killswitch_config(scenario, tmp_path):
    a = s.parse_args(["claude", "--workspace", str(tmp_path)])
    hosts = {"api.anthropic.com": ["192.0.2.10"], "pypi.org": ["192.0.2.20"]}
    if scenario == "happy":
        config = s.killswitch_config(a, hosts)
        assert config["api"] == {"https": ["192.0.2.10"], "tcp": [], "loopback": [], "names": ["api.anthropic.com"]}
        assert config["tor"] is False and config["host_ports"] == [] and rt.cut_settings(config)
    elif scenario == "sad":  # an MCP server's sandbox has no model API of its own
        a.mcp_socket_dir = tmp_path / "mcp" / "files" / "sockets"
        assert s.killswitch_config(a, hosts)["api"]["https"] == []
    else:  # the host's ports forwarded at the start are told apart
        a.allow_host_port = ["3080"]
        assert s.killswitch_config(a, {})["host_ports"] == [3080]


def test_cut_modes(scenario):
    if scenario == "happy":
        assert rt.cut_modes({"modes": ["remote", "api"]}) == ["remote", "api"] and rt.cut_modes({"mode": "api"}) == ["api"]
    elif scenario == "sad":
        assert rt.cut_modes(None) == [] and rt.cut_modes({"mode": None}) == []
    else:  # "all" takes everything, the others with it
        assert rt.cut_modes({"modes": ["api", "all", "remote"]}) == ["all"]


def test_cut_label(scenario):
    if scenario == "happy":
        assert rt.cut_label(["api"]) == "api" and rt.cut_label(["api", "remote"]) == "remote+api"
    elif scenario == "sad":
        assert rt.cut_label([]) is None
    else:
        assert rt.cut_label(["local", "all"]) == "all"


def test_cut_allows_one(scenario):
    if scenario == "happy":
        assert rt.cut_allows_one(cut_view("api"), "api", "192.0.2.10", 443)
    elif scenario == "sad":
        assert not rt.cut_allows_one(cut_view("api"), "nonsense", "127.0.0.1", 3000)
    else:  # one mode of several: each judged alone
        assert rt.cut_allows_one(cut_view("api"), "remote", "10.0.0.5", 22)
        assert not rt.cut_allows_one(cut_view("api"), "api", "10.0.0.5", 22)


def test_cut_mode_rules(scenario):
    if scenario == "happy":
        assert rt.cut_mode_rules(cut_view("all"), "all")[-1] == rt.CUT_REJECT  # rejected, never only dropped
    elif scenario == "sad":  # "local" refuses the local network only: the rest goes on to the next chain
        assert rt.cut_mode_rules(cut_view("local"), "local")[-1].endswith("} " + rt.CUT_REJECT)
    else:
        assert "meta nfproto ipv4 meta l4proto tcp ct original ip daddr . meta l4proto . ct original proto-dst " \
            "@cut_api_tcp4 return" in rt.cut_mode_rules(cut_view("api"), "api")  # (the targets are in a set: 0.2.83)
        assert rt.cut_sets(cut_view("api"))["cut_api_tcp4"] == ["10.0.0.5 . 6 . 11434"]


def test_cut_lend_mark(scenario):
    """The mark of a start's lent connections (its tunnel, lent to its own MCP servers), as the supervisor takes it
    from its config: the kill switch holds those connections too, and ends their TCP with a reset."""
    if scenario == "happy":
        assert rt.cut_lend_mark({"lend_mark": 0xca6e}) == 0xca6e
        assert s.killswitch_config(s.parse_args(["claude"]), {})["lend_mark"] is None  # a start that lends nothing
    elif scenario == "sad":  # it becomes part of a firewall rule: only a number
        for bad in ("0xca6e", "51822 accept", 0, -1, 1 << 32, True, 1.0, [1]):
            with pytest.raises(ValueError, match="bad mark"):
                rt.cut_lend_mark({"lend_mark": bad})
    else:  # none given, no config at all: a run that lends nothing
        assert rt.cut_lend_mark({}) is None and rt.cut_lend_mark(None) is None and rt.cut_lend_mark({"x": 1}) is None
        assert rt.cut_lend_mark({"lend_mark": 0xffffffff}) == 0xffffffff


def test_lent_reject(scenario):
    """Before each rule of a kill switch mode that rejects: the same match for a lent TCP packet, answered with a
    reset (a lent connection open before the cut ends; the agent's are closed by its proxy)."""
    reset = "meta mark 0xca6e meta l4proto tcp reject with tcp reset"
    if scenario == "happy":
        rules = rt.lent_reject(rt.cut_mode_rules(cut_view("all"), "all"), 0xca6e)
        assert rules[-2:] == [reset, rt.CUT_REJECT]
        assert [rule for rule in rules if "tcp reset" not in rule] == rt.cut_mode_rules(cut_view("all"), "all")
        assert f"add rule inet agent_sandbox cut_all {reset}" in rt.cut_rules(cut_view("all"), None, 0xca6e)
    elif scenario == "sad":  # a run that lends nothing: the rules as they are, and none with a reset
        plain = rt.cut_mode_rules(cut_view("api"), "api")
        assert rt.lent_reject(plain, None) == plain and "tcp reset" not in rt.cut_rules(cut_view("api"))
    else:  # a rule that only passes on gets no twin; one that rejects a match keeps the match
        assert rt.lent_reject(["ct original ip daddr 127.0.0.0/8 return"], 0xca6e) == [
            "ct original ip daddr 127.0.0.0/8 return"]
        assert rt.lent_reject([f"ct original ip daddr {{ 10.0.0.0/8 }} {rt.CUT_REJECT}"], 0xca6e) == [
            f"ct original ip daddr {{ 10.0.0.0/8 }} {reset}", f"ct original ip daddr {{ 10.0.0.0/8 }} {rt.CUT_REJECT}"]


def test_start_cuts(scenario):
    network = rt.RuntimeNetwork({"loopback": []}, None, lambda script: None)
    network.cut_settings = rt.cut_settings(CUT_SETTINGS)
    if scenario == "happy":  # an MCP server that starts while the run it serves is cut: cut before its agent runs
        assert rt.start_cuts(network, {"lead-1": "all"})["cut"] == "all"
    elif scenario == "sad":  # it cannot be cut: it does not start
        with pytest.raises(RuntimeError):
            rt.start_cuts(rt.RuntimeNetwork({}, None, lambda script: None), {"lead-1": "all"})
    else:
        assert rt.start_cuts(network, None) is None and network.cut_mode is None


def test_host_memory(scenario, tmp_path):
    meminfo = tmp_path / "meminfo"
    if scenario == "happy":
        meminfo.write_text("MemTotal:       16318024 kB\nMemFree:  1 kB\n")
        assert s.host_memory(meminfo) == 16318024 * 1024
    elif scenario == "sad":
        assert s.host_memory(tmp_path / "missing") is None
    else:
        meminfo.write_text("MemTotal: lots kB\n")
        assert s.host_memory(meminfo) is None


def test_tmp_ceiling(scenario, monkeypatch):
    monkeypatch.setattr(s, "host_memory", lambda path=None: 16 << 30)
    monkeypatch.setattr(s, "local_engine", lambda a: True)
    if scenario == "happy":
        assert s.tmp_ceiling(s.parse_args(["claude", "--memory", "12g"])) == (6 << 30, "half the memory limit 12g")
    elif scenario == "sad":  # another engine's machine with no limit: nothing here to bound it by
        monkeypatch.setattr(s, "local_engine", lambda a: False)
        assert s.tmp_ceiling(s.parse_args(["claude", "--memory", "none"])) == (None, None)
    else:
        assert s.tmp_ceiling(s.parse_args(["claude", "--memory", "none"]))[0] == 4 << 30


def test_nested_writable(scenario, tmp_path):
    if scenario == "happy":
        assert s.nested_writable(s.parse_args(["claude", "--nested-containers"])) == ["/work", "/root"]
    elif scenario == "sad":
        assert s.nested_writable(s.parse_args(["claude", "--workspace-ro"])) == ["/root"]
    else:
        (tmp_path / "d").mkdir()
        a = s.parse_args(["claude", "--mount", f"{tmp_path / 'd'}:/opt/d:rw", "--mount", f"{tmp_path / 'd'}:/opt/e:ro"])
        assert s.nested_writable(a) == ["/work", "/opt/d", "/root"]


def test_give_back(scenario, tmp_path):
    (tmp_path / "f").write_text("")
    calls = []
    if scenario == "happy":  # the real lstat: everything here is the test runner's, standing for the sandbox's root
        found = rt.give_back([str(tmp_path)], 0, lchown=lambda *a: calls.append(a), chmod=lambda *a: None,
                             owner=(os.getuid(), os.getgid()))
        assert found == {"count": 0, "paths": [], "failed": 0, "complete": True} and calls == []
    elif scenario == "sad":
        assert rt.give_back([str(tmp_path / "missing")], 0)["count"] == 0
    else:
        assert rt.give_back([str(tmp_path)], 0, limit=1)["complete"] is False


def test_report_given_back(scenario, tmp_path, capsys):
    found = {"count": 2, "paths": ["/work/a", "/work/b"], "failed": 0, "complete": True}
    if scenario == "happy":
        rt.report_given_back(found, tmp_path)
        assert "2 files and folders" in capsys.readouterr().err and (tmp_path / "nested-owners.json").exists()
    elif scenario == "sad":
        rt.report_given_back({"count": 0, "paths": [], "failed": 0, "complete": True}, tmp_path)
        assert capsys.readouterr().err == "" and not (tmp_path / "nested-owners.json").exists()
    else:  # no log directory: only said
        rt.report_given_back(found, tmp_path / "missing")
        assert "/work/a, /work/b" in capsys.readouterr().err


def test_approval_record(scenario):
    """What a log keeps of an approval: decision, scope, reason and the question it came from (the Blocked list)."""
    if scenario == "happy":
        assert rt.approval_record({"decision": "deny", "scope": "once", "reason": "no answer within 60 s",
                                   "question": "1-2-3", "why": "..."}) == {
            "decision": "deny", "scope": "once", "reason": "no answer within 60 s", "question": "1-2-3"}
    elif scenario == "sad":
        assert rt.approval_record({}) == {"decision": None, "scope": None, "reason": None}
    else:  # a question that is no text is not kept
        assert "question" not in rt.approval_record({"decision": "allow", "question": 7})


def test_not_approved(scenario):
    """A refusal says the answer's reason, the rule's and, where the broker said it, why and what to do."""
    if scenario == "happy":
        text = rt.not_approved({"reason": "no answer within 60 s", "why": "then asked again"}, "POST / is asked")
        assert text == "not approved (no answer within 60 s): POST / is asked. then asked again"
    elif scenario == "sad":
        assert rt.not_approved({}) == "not approved (refused)"
    else:
        assert rt.not_approved({"reason": "answered", "why": ""}, None) == "not approved (answered)"


def test_nested_sys(scenario, tmp_path):
    calls = []

    class Libc:
        def mount(self, *args):
            calls.append(os.fsdecode(args[1]))
            return 0

        def unshare(self, kind):
            return 0 if scenario == "happy" else -1
    root = tmp_path / "sys"
    root.mkdir()
    if scenario == "happy":
        assert rt.nested_sys(Libc(), root) == "cgroup2" and calls == [str(root), str(root / "fs" / "cgroup"), str(root)]
    elif scenario == "sad":  # no cgroup namespace: the folder only
        assert rt.nested_sys(Libc(), root) == "empty" and (root / "fs" / "cgroup").is_dir()
    else:  # one there already
        (root / "fs" / "cgroup").mkdir(parents=True)
        assert rt.nested_sys(Libc(), root) == "present" and calls == []


def test_added_writable(scenario, tmp_path):
    """--nested-containers: the writable workspaces added during the run, from the run's registry, each only while
    it is a mount point of its own (another device than /workspaces) and writable."""
    base = tmp_path / "workspaces"
    base.mkdir()
    registry = tmp_path / "workspaces.json"
    devices = {str(base): 1, str(base / "added"): 2, str(base / "made"): 1}

    def lstat(path):
        return Mock(st_dev=devices[str(path)], st_mode=stat.S_IFDIR | 0o755)
    statvfs = lambda path: Mock(f_flag=0)  # noqa: E731
    entry = {"sandbox": str(base / "added"), "since": 100.0, "state": "attached", "mode": "rw"}
    if scenario == "happy":
        registry.write_text(json.dumps({"workspaces": [entry, {**entry, "sandbox": str(base / "made")}]}))
        assert s.RUNTIME.added_writable(registry, base, lstat=lstat, statvfs=statvfs) == [(str(base / "added"), 98.0)]
    elif scenario == "sad":
        registry.write_text("not json")
        assert s.RUNTIME.added_writable(registry, base, lstat=lstat, statvfs=statvfs) == []
        assert s.RUNTIME.added_writable(tmp_path / "missing.json", base, lstat=lstat, statvfs=statvfs) == []
    else:  # read-only, a path outside /workspaces, a since that is no number: none of them
        registry.write_text(json.dumps({"workspaces": [{**entry, "mode": "ro"}, {**entry, "sandbox": "/etc"},
                                                       {**entry, "since": True}]}))
        assert s.RUNTIME.added_writable(registry, base, lstat=lstat, statvfs=statvfs) == []


def test_model_api_endpoint(scenario):
    """The --llm endpoint of a request only when its Host header names that endpoint."""
    entry = {"name": "gw", "scheme": "https", "host": "llm.example.org", "port": 8443, "addresses": ["192.0.2.30"],
             "prefix": "/v1"}
    path = "/v1/chat/completions"
    if scenario == "happy":
        assert s.RUNTIME.model_api_endpoint([entry], "https", "llm.example.org", 8443, path,
                                            [("Host", "llm.example.org:8443")]) is entry
    elif scenario == "sad":  # another server named at the endpoint
        assert s.RUNTIME.model_api_endpoint([entry], "https", "llm.example.org", 8443, path,
                                            [("Host", "other.example")]) is None
    else:  # outside its path prefix, or no endpoints at all
        assert s.RUNTIME.model_api_endpoint([entry], "https", "llm.example.org", 8443, "/admin",
                                            [("Host", "llm.example.org:8443")]) is None
        assert s.RUNTIME.model_api_endpoint([], "https", "llm.example.org", 8443, path, []) is None


def test_starting_cuts(scenario, tmp_path):
    """At the supervisor's start: CUT_READY written, then the cuts kept while it started set in their order."""
    network = Mock(cut_settings={"modes": "fixture"})
    network.shown.return_value = {"cut": "all", "cuts": {"lead-1": "all"}}
    starting = tmp_path / s.RUNTIME.CUT_STARTING
    if scenario == "happy":
        starting.write_text(json.dumps([{"op": "cut", "mode": "api", "by": "lead-1"},
                                        {"op": "cut", "mode": "all", "by": "lead-1"}]))
        assert s.RUNTIME.starting_cuts(network, tmp_path)["cuts"] == {"lead-1": "all"}
        assert [call.args for call in network.set_cut.call_args_list] == [("api", "lead-1"), ("all", "lead-1")]
        assert (tmp_path / s.RUNTIME.CUT_READY).exists()
    elif scenario == "sad":  # what waits cannot be read, or not set: the run does not start
        starting.write_text("{not json")
        with pytest.raises(RuntimeError, match="does not start"):
            s.RUNTIME.starting_cuts(network, tmp_path)
        starting.write_text(json.dumps([{"mode": "all", "by": "lead-1"}]))
        network.set_cut.side_effect = OSError("nft: no")
        with pytest.raises(RuntimeError, match="could not be set"):
            s.RUNTIME.starting_cuts(network, tmp_path)
    else:  # nothing waits: ready, nothing set
        assert s.RUNTIME.starting_cuts(network, tmp_path) is None
        network.set_cut.assert_not_called()
        assert (tmp_path / s.RUNTIME.CUT_READY).exists()


# --- services (--service) and variants on a base image of yours ---------------------------------------------------

def services_registry(tmp_path, monkeypatch, **extra):
    """One recorded image of yours (redis, unchecked) in a temporary configuration directory."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    path = tmp_path / "config" / "sandbox-ai" / "user-images.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "images": {"redis": {
        "kind": "pulled", "ref": "redis:7-alpine", "image": "docker.io/library/redis@sha256:" + "a" * 64,
        "digest": "sha256:" + "a" * 64, "id": "b" * 64, "user": "999:1000", "ports": [6379], "os": {"ID": "alpine"},
        "reviewed": False, **extra}}}))


def test_load_services_module(scenario):
    services = s.load_services_module()
    if scenario == "happy":
        assert services.parse_spec("db:port=5432")["ports"] == [5432]
    elif scenario == "sad":
        with pytest.raises(ValueError):
            services.parse_spec("db:port=nope")
    else:  # a fresh module each time, as the other loaders
        assert s.load_services_module() is not services


def test_check_services(scenario, tmp_path, monkeypatch):
    services_registry(tmp_path, monkeypatch)
    if scenario == "happy":
        a = s.parse_args(["claude", "--service", "cache:image=redis,port=6379"])
        a.vpn_profile = None
        assert [service["name"] for service in s.check_services(a)] == ["cache"]
        assert a.services[0]["user"] == "999:1000"
    elif scenario == "sad":
        a = s.parse_args(["claude", "--backend", "bwrap", "--service", "cache:image=redis"])
        with pytest.raises(ValueError, match="Podman backend"):
            s.check_services(a)
        a = s.parse_args(["claude", "--service", "cache:image=redis"])
        a.vpn_profile, a.vpn = {"type": "tor"}, "tor1"
        with pytest.raises(ValueError, match="behind Tor"):
            s.check_services(a)
    else:  # none: nothing read; the proxy's own user is never a service's
        a = s.parse_args(["claude"])
        assert s.check_services(a) == [] and a.services == []
        a = s.parse_args(["claude", "--service", f"cache:image=redis,user={int(s.RUNTIME.PROXY_UID)}"])
        a.vpn_profile = None
        with pytest.raises(ValueError, match="connection proxy's"):
            s.check_services(a)


def test_check_mcp_services(scenario, tmp_path, capsys):
    a = s.parse_args(["claude", "--mcp", "frida", "--mcp-service", "frida:FRIDA_ADB_SERVER=android-emulator:5039"])
    emulator = {"name": "android-emulator", "ports": [5555, 5554, 5550, 5039]}
    if scenario == "happy":  # the service and its port are the start's: the link said, a.mcp_links set
        a.services = [emulator]
        assert s.check_mcp_services(a)["frida"]["port"] == 5039 and a.mcp_links
        assert "reaches android-emulator:5039 of this start" in capsys.readouterr().err
    elif scenario == "sad":  # no such service, or a port it does not name
        a.services = []
        with pytest.raises(ValueError, match="is not a service of this start"):
            s.check_mcp_services(a)
        a.services = [{**emulator, "ports": [5555]}]
        with pytest.raises(ValueError, match="none of its ports"):
            s.check_mcp_services(a)
    else:  # none given: nothing; a probe has none; two links for one server refused
        assert s.check_mcp_services(s.parse_args(["claude"])) == {}
        a.services, a.probe = [emulator], True
        with pytest.raises(ValueError, match="for an agent's start"):
            s.check_mcp_services(a)
        a.probe, a.mcp_service = False, [*a.mcp_service, "frida:OTHER=android-emulator:5555"]
        with pytest.raises(ValueError, match="one link per server"):
            s.check_mcp_services(a)


def test_variant_base(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    variant = tmp_path / "sandbox-ai" / "images" / "py"
    variant.mkdir(parents=True)
    if scenario == "happy":
        (variant / "image.json").write_text(json.dumps({"version": 1, "agent": "claude", "base": "pyimg"}))
        assert s.variant_base(s.parse_args(["claude", "--image-variant", "py"])) == "pyimg"
    elif scenario == "sad":  # a damaged file, a name that is none: no base (the start's own checks refuse them)
        (variant / "image.json").write_text("{")
        assert s.variant_base(s.parse_args(["claude", "--image-variant", "py"])) is None
        assert s.variant_base(s.parse_args(["claude", "--image-variant", "../x"])) is None
    else:  # no variant, or one on the agent's own base
        (variant / "image.json").write_text(json.dumps({"version": 1, "agent": "claude"}))
        assert s.variant_base(s.parse_args(["claude", "--image-variant", "py"])) is None
        assert s.variant_base(s.parse_args(["claude"])) is None


# --- the sandbox's own browser (--browser) ----------------------------------------------------------------------

def test_load_browser_module(scenario):
    browser = s.load_browser_module()
    if scenario == "happy":
        assert browser.parse_profile("session") == ("session", None) and browser.CDP_PORT == 9222
    elif scenario == "sad":
        with pytest.raises(ValueError, match="absolute folder"):
            browser.parse_profile("relative")
    else:  # a fresh module each time, as the other loaders
        assert s.load_browser_module() is not browser


def test_check_browser(scenario, monkeypatch):
    monkeypatch.setattr(s, "on_machine", lambda a: False)
    if scenario == "happy":
        a = s.parse_args(["claude", "--browser", "--browser-control", "agent"])
        a.services, a.vpn_profile = [], None
        found = s.check_browser(a)
        assert found is a.browser_container and found["ports"] == [9222] and found["kind"] == "chromium"
    elif scenario == "sad":
        a = s.parse_args(["claude", "--backend", "bwrap", "--browser"])
        a.services = []
        with pytest.raises(ValueError, match="Podman backend"):
            s.check_browser(a)
        a = s.parse_args(["claude", "--browser", "chromium", "--browser-tor-security", "safer"])
        a.services = []
        with pytest.raises(ValueError, match="has none"):
            s.check_browser(a)
    else:  # none: nothing loaded; an option of the browser without it is refused
        a = s.parse_args(["claude"])
        assert s.check_browser(a) is None and a.browser_container is None
        a = s.parse_args(["claude", "--browser-profile", "session"])
        with pytest.raises(ValueError, match="add --browser"):
            s.check_browser(a)


def test_browser_session_files(scenario):
    """browser_mcp.py goes into the session folder only when the harness gets sandbox-browser (Firefox or Tor Browser
    that the agent drives); Chromium's agent control is the Playwright server's, and no browser has no file."""
    if scenario == "happy":
        a = argparse.Namespace(browser="firefox", browser_control="agent", browser_container={"name": "browser"})
        assert s.browser_session_files(a) == {"browser_mcp.py": (ROOT / "sandbox/browser_mcp.py").read_text()}
    elif scenario == "sad":
        a = argparse.Namespace(browser="chromium", browser_control="agent", browser_container={"name": "browser"})
        assert s.browser_session_files(a) == {}
    else:  # Firefox the human alone drives, or no browser container at all
        assert s.browser_session_files(argparse.Namespace(browser="firefox", browser_control="human",
                                                          browser_container={"name": "browser"})) == {}
        assert s.browser_session_files(argparse.Namespace(browser="firefox", browser_control="agent",
                                                          browser_container=None)) == {}


def test_load_cairn_module(scenario):
    cairn = s.load_cairn_module()
    if scenario == "happy":
        assert cairn.IMAGE == s.CAIRN_IMAGE and cairn.PORT == 8000 and set(cairn.DRIVERS) == s.AGENT_PROGRAMS
        assert set(cairn.DRIVERS.values()) == {"claudecode", "codex"}, "never Cairn's pi driver (a shell line)"
    elif scenario == "sad":
        with pytest.raises(ValueError, match="none of the launcher's harnesses"):
            cairn.parse_workers("bash")
    else:  # a fresh module each time, as the other loaders
        assert s.load_cairn_module() is not cairn


def test_load_artex_module(scenario):
    artex = s.load_artex_module()
    if scenario == "happy":
        assert artex.IMAGE == s.ARTEX_IMAGE and (artex.PORT, artex.PROXY_PORT) == (8787, 8788) and artex.NAME == "artex"
    elif scenario == "sad":
        a = s.parse_args(["claude", "--artex-data", "session"])
        with pytest.raises(ValueError, match="add --artex"):
            artex.check(a, s.launcher_namespace())
    else:  # a fresh module each time, as the other loaders
        assert s.load_artex_module() is not artex


def test_mcp_newer(scenario, monkeypatch):
    """The --mcp servers whose catalog pins a newer image than they run (mcp.newer_pin), from your mcp.json only."""
    class Fake:
        @staticmethod
        def read_config():
            if scenario == "sad":
                raise OSError("unreadable mcp.json")
            return None, {"radare2": {"image": "ghcr.io/x/radare2@sha256:" + "1" * 64},
                          "fetch": {"image": "ghcr.io/x/fetch@sha256:" + "2" * 64}}

        @staticmethod
        def validated(servers, source):
            return servers

        @staticmethod
        def config_file():
            return "mcp.json"

        @staticmethod
        def newer_pin(definition):
            return "sha256:" + "9" * 64 if "radare2" in definition["image"] else None
    monkeypatch.setattr(s, "load_mcp_module", lambda: Fake)
    if scenario == "happy":
        a = s.parse_args(["claude", "--mcp", "radare2", "--mcp", "fetch"])
        assert s.mcp_newer(a) == [("radare2", "sha256:" + "9" * 64)]
    elif scenario == "sad":  # an unreadable mcp.json: nothing said (the start says its own problem elsewhere)
        a = s.parse_args(["claude", "--mcp", "radare2"])
        assert s.mcp_newer(a) == []
    else:  # no --mcp: nothing read at all
        assert s.mcp_newer(s.parse_args(["claude"])) == []


def test_mcp_update_fixes(scenario, monkeypatch):
    """A newer image of a start's MCP server: an optional fix `mcp update NAME --yes` (--unsigned and marked unsigned
    for an unsigned catalog's); none when nothing is newer."""
    newer = {"image": ("ghcr.io/x/radare2@sha256:" + "9" * 64, "ghcr.io/x/radare2@sha256:" + "1" * 64),
             "signed": scenario != "sad"}
    monkeypatch.setattr(s, "mcp_newer", lambda a: [] if scenario == "edge" else [("radare2", newer)])
    found = s.mcp_update_fixes(s.parse_args(["claude", "--mcp", "radare2"]))
    if scenario == "edge":
        assert found == []
        return
    [fix] = found
    command = fix["commands"][0] if "commands" in fix else fix["command"]
    assert command[:5] == ["sandbox-ai", "mcp", "update", "radare2", "--yes"] and "999999999999" in fix["missing"]
    assert fix["needed"] is False
    if scenario == "happy":
        assert "--unsigned" not in command and not fix["unsigned"] and "signed catalog" in fix["missing"]
    else:
        assert command[-1] == "--unsigned" and fix["unsigned"] and "unsigned catalog" in fix["missing"]


def test_mcp_switch_fixes(scenario, monkeypatch):
    """An egress-all server of the start whose target is yours: the fixes mcp.switch_fixes gives for the start's
    servers (a linked one left out: targets for its start already); none without --mcp, or from an answer that is
    not a list."""
    asked = []

    class Fake:
        @staticmethod
        def definitions(project=None):
            return {"frida": {"image": "x"}}

        @staticmethod
        def switch_fixes(servers, names):
            asked.append(names)
            return "nonsense" if scenario == "sad" else [{"id": "mcp-network:frida", "verdict": "offered"}]

        @staticmethod
        def start_links(a):
            return {"frida": {}}
    monkeypatch.setattr(s, "load_mcp_module", lambda: Fake)
    if scenario == "happy":
        assert s.mcp_switch_fixes(s.parse_args(["claude", "--mcp", "frida"])) == [
            {"id": "mcp-network:frida", "verdict": "offered"}]
        assert asked == [["frida"]]
    elif scenario == "sad":
        assert s.mcp_switch_fixes(s.parse_args(["claude", "--mcp", "frida"])) == []
    else:  # linked to a service of the start, or no --mcp: nothing asked
        assert s.mcp_switch_fixes(s.parse_args(["claude", "--mcp", "frida", "--mcp-service",
                                                "frida:V=svc:1"])) == []
        assert s.mcp_switch_fixes(s.parse_args(["claude"])) == [] and asked == []


def test_offer_network_switch(scenario, monkeypatch, capsys):
    """The start's offer of the switch: taken on a yes (the command run, True), said with its command on a no, never
    in a dry run."""
    item = {"id": "mcp-network:frida", "name": "frida", "verdict": "offered", "missing": "MCP server frida reaches "
            "the whole internet but needs only 10.0.0.5:27042", "commands": [["sandbox-ai", "mcp", "set", "frida"]]}
    monkeypatch.setattr(s, "mcp_switch_fixes", lambda a, mcp=None: [item])
    ran = []
    a = s.parse_args(["claude", "--mcp", "frida", *(["--dry-run"] if scenario == "edge" else [])])
    changed = s.offer_network_switch(a, None, ["frida"], {}, terminal=True, read=lambda q: "n" if scenario == "sad"
                                     else "", run=lambda command: ran.append(command) or (0, []))
    if scenario == "happy":
        assert changed is True and ran == [item["commands"][0]]
    elif scenario == "sad":
        assert changed is False and ran == [] and "sandbox-ai mcp set frida keeps it to that" in capsys.readouterr().err
    else:
        assert changed is False and ran == []


def test_mcp_update_notes(scenario, monkeypatch):
    """A start's note for each of its MCP servers whose catalog pins a newer image: the command that takes it."""
    newer = {"image": ("ghcr.io/x/radare2@sha256:" + "9" * 64, "ghcr.io/x/radare2@sha256:" + "1" * 64), "signed": True}
    monkeypatch.setattr(s, "mcp_newer", lambda a: [] if scenario != "happy" else [("radare2", newer)])
    notes = s.mcp_update_notes(s.parse_args(["claude", "--mcp", "radare2"]))
    if scenario == "happy":
        assert len(notes) == 1 and "radare2" in notes[0] and "sandbox-ai mcp update radare2" in notes[0]
    else:  # nothing newer (sad: an unreadable mcp.json gives mcp_newer nothing either): no note
        assert notes == []


def test_mcp_auto_update_on(scenario):
    """Whether a start updates its catalog MCP servers itself: yes; no by the policy, your defaults, a dry run."""
    a = s.parse_args(["claude", "--mcp", "radare2"])
    if scenario == "happy":
        assert s.mcp_auto_update_on(a) is True
    elif scenario == "sad":  # the policy wins over your defaults' true
        a.mcp_auto_update_default, a.policy_mcp_auto_update = True, False
        assert s.mcp_auto_update_on(a) is False
    else:  # edge: your defaults' false, and a dry run, keep it off
        a.mcp_auto_update_default = False
        assert s.mcp_auto_update_on(a) is False
        a.mcp_auto_update_default, a.dry_run = None, True
        assert s.mcp_auto_update_on(a) is False


def test_mcp_auto_update(scenario, monkeypatch, capsys):
    """The start's update of its mcp.json servers: each said on stderr; never a project file's or a helper's server;
    a failure of the update never stops the start."""
    seen = []

    class Mcp:
        def auto_update(self, names, out, say, mode=None):
            seen.append(list(names))
            if scenario == "sad":
                raise RuntimeError("boom")
            say("MCP server radare2: updated at the start")
            return list(names)
    monkeypatch.setattr(s, "load_mcp_module", lambda: Mcp())
    a = s.parse_args(["claude", "--mcp", "radare2"])
    if scenario == "edge":
        a.project_document = {"mcp_servers": {"radare2": {}}}
    found = s.mcp_auto_update(a, ["radare2"])
    if scenario == "happy":
        assert found == ["radare2"] and seen == [["radare2"]]
        assert "agent-sandbox: MCP server radare2: updated at the start" in capsys.readouterr().err
    elif scenario == "sad":
        assert found == [] and seen == [["radare2"]]
    else:
        assert found == [] and seen == []


def test_check_artex(scenario, monkeypatch):
    """--artex: ARTEX's console a container beside the agent in the pod (Podman only), its two loopback ports."""
    monkeypatch.setattr(s, "on_machine", lambda a: False)
    if scenario == "happy":
        a = s.parse_args(["claude", "--artex"])
        a.services, a.vpn_profile = [], None
        found = s.check_artex(a)
        assert found is a.artex_container and found["artex"] and found["ports"] == [8787, 8788]
    elif scenario == "sad":
        a = s.parse_args(["claude", "--backend", "bwrap", "--artex"])
        a.services = []
        with pytest.raises(ValueError, match="Podman backend"):
            s.check_artex(a)
    else:  # none: nothing made; an option of ARTEX's without it is refused
        a = s.parse_args(["claude"])
        assert s.check_artex(a) is None and a.artex_container is None
        a = s.parse_args(["claude", "--artex-port", "9000"])
        with pytest.raises(ValueError, match="add --artex"):
            s.check_artex(a)


def test_load_ssh_proxy_module(scenario):
    """ssh_proxy.py, the SSH proxy's host side: a module of its own each time, with the paths its image has."""
    proxy = s.load_ssh_proxy_module()
    if scenario == "happy":
        assert proxy.MODE == "proxy" and proxy.PORT_BASE == 22101 and proxy.SERVER_PATH == "/opt/sandbox-ai/ssh_proxy_server.py"
    elif scenario == "sad":  # a key it has no record of is named, not made up
        with pytest.raises(ValueError, match="--ssh-key nobody"):
            proxy.proxy_records(argparse.Namespace(ssh_key=["nobody"]), lambda name: (_ for _ in ()).throw(ValueError("no key")))
    else:
        assert s.load_ssh_proxy_module() is not proxy


def test_check_ssh_proxy(scenario, monkeypatch, tmp_path):
    """The keys of mode proxy of --ssh-key: containers beside the agent in the pod (Podman only), a port each on the loopback."""
    keys = s.load_ssh_keys_module()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    keys.save([keys.checked_record({"name": "web", "secret": "WEB_KEY", "targets": ["www.example.org"]}),
               keys.checked_record({"name": "old", "secret": "OLD_KEY", "targets": ["192.0.2.9"], "mode": "mcp"})])
    if scenario == "happy":
        a = s.parse_args(["claude", "--ssh-key", "web"])
        a.services, a.vpn_profile = [], None
        found = s.check_ssh_proxy(a)
        assert found is a.ssh_proxy_members and [m["name"] for m in found] == ["sp-web"] and found[0]["ports"] == [22101]
    elif scenario == "sad":
        a = s.parse_args(["claude", "--backend", "bwrap", "--ssh-key", "web"])
        a.services = []
        with pytest.raises(ValueError, match="Bubblewrap has no pod"):
            s.check_ssh_proxy(a)
    else:  # no key, or one of another mode: nothing made
        a = s.parse_args(["claude"])
        assert s.check_ssh_proxy(a) == [] and a.ssh_proxy_members == []
        a = s.parse_args(["claude", "--ssh-key", "old"])
        a.services = []
        assert s.check_ssh_proxy(a) == []


def test_check_cairn(scenario, monkeypatch):
    """--cairn: Cairn's board a member beside the agent, its workers the session's agents; it brings the browser."""
    monkeypatch.setattr(s, "on_machine", lambda a: False)
    if scenario == "happy":
        a = s.parse_args(["claude", "--with", "codex", "--cairn"])
        a.services, a.vpn_profile = [], None
        found = s.check_cairn(a)
        assert found is a.cairn_container and found["ports"] == [8000] and found["cairn"]
        assert [w["agent"] for w in a.cairn_workers] == ["claude", "codex"] and a.browser == "chromium"
    elif scenario == "sad":
        a = s.parse_args(["claude", "--backend", "bwrap", "--cairn"])
        a.services = []
        with pytest.raises(ValueError, match="Podman backend"):
            s.check_cairn(a)
        a = s.parse_args(["openhands", "--cairn"])
        a.services = []
        with pytest.raises(ValueError, match="Agent Canvas"):
            s.check_cairn(a)
    else:  # none: nothing made; an option of Cairn's without it is refused
        a = s.parse_args(["claude"])
        assert s.check_cairn(a) is None and a.cairn_container is None and a.browser is None
        a = s.parse_args(["claude", "--cairn-workers", "claude"])
        with pytest.raises(ValueError, match="add --cairn"):
            s.check_cairn(a)


def test_remove_volume(scenario, monkeypatch):
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        if scenario == "sad":
            raise OSError("no podman")
        return subprocess.CompletedProcess(argv, 0 if scenario == "happy" else 1, b"", b"no such volume")
    monkeypatch.setattr(s.subprocess, "run", run)
    a = s.parse_args(["claude"])
    assert s.remove_volume(a, "sandbox-ai-cairn-claude-1") is None  # never raises: the run ends anyway
    assert calls[0][-4:] == ["volume", "rm", "--force", "sandbox-ai-cairn-claude-1"]


def test_start_cairn_relay(scenario):
    started = []

    def popen(argv, **kwargs):
        if scenario == "sad":
            raise OSError("no python3")
        started.append((argv, kwargs))
        return "child"
    config = {"socket": "/sandbox/cairn/relay.sock", "workspace": "/work/cairn/runs",
              "workers": {"claude": [] if scenario != "edge" else ["--model", "a b"]}}
    if scenario == "sad":
        with pytest.raises(OSError):
            rt.start_cairn_relay(config, {}, popen=popen)
        return
    assert rt.start_cairn_relay(config, {"HOME": "/root"}, popen=popen) == "child"
    [(argv, kwargs)] = started
    assert argv[:5] == [*rt.SUPERVISOR_PYTHON, rt.CAIRN_RELAY, "supervise"] and json.loads(argv[5]) == config
    assert kwargs["env"] == {"HOME": "/root"} and kwargs["cwd"] == "/work" and kwargs["start_new_session"]
    assert kwargs["stdout"] is subprocess.DEVNULL and kwargs["stderr"] is subprocess.DEVNULL


def test_bare_optional(scenario):
    action = s.option_actions()["--browser"]
    if scenario == "happy":
        assert s.bare_optional(action, ["--browser"], 1) and s.bare_optional(action, ["--browser", "--gui"], 1)
    elif scenario == "sad":  # a value given, or an option that takes one always
        assert not s.bare_optional(action, ["--browser", "firefox"], 1)
        assert not s.bare_optional(s.option_actions()["--workspace"], ["--workspace"], 1)
    else:  # "--" ends the options: no value
        assert s.bare_optional(action, ["--browser", "--", "-p"], 1)


def test_log_tor_browser(scenario):
    """With Tor Browser (proxy.json "tor_browser") the connection log says once that it passes the proxy by."""
    logged = []
    server = types.SimpleNamespace(log=logged.append)
    if scenario == "happy":
        assert s.RUNTIME.log_tor_browser(server, {"tor_browser": {"socks_port": 9150}}) is True
        assert logged[0]["event"] == "tor-browser" and logged[0]["inspected"] is False
        assert logged[0]["socks"] == "127.0.0.1:9150" and "not inspected" in logged[0]["note"]
    elif scenario == "sad":  # no Tor Browser: nothing said
        assert s.RUNTIME.log_tor_browser(server, {}) is False and not logged
    else:  # a damaged port: said without it
        assert s.RUNTIME.log_tor_browser(server, {"tor_browser": {"socks_port": True}}) is True
        assert logged[0]["socks"] is None


def test_share_browser_ca(scenario, tmp_path):
    ca_dir, run = tmp_path / "ca", tmp_path / "run"
    ca_dir.mkdir()
    run.mkdir()
    certificate = b"-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n"
    if scenario == "happy":
        (ca_dir / "ca.pem").write_bytes(certificate)
        assert s.RUNTIME.share_browser_ca(run, ca_dir) is True
        assert (run / s.RUNTIME.BROWSER_CA).read_bytes() == certificate
        assert stat.S_IMODE((run / s.RUNTIME.BROWSER_CA).stat().st_mode) == 0o644
    elif scenario == "sad":  # no proxy (no CA), or anything with a key in it: nothing shared
        assert s.RUNTIME.share_browser_ca(run, ca_dir) is False
        (ca_dir / "ca.pem").write_bytes(certificate + b"-----BEGIN " + b"PRIVATE KEY-----\n")
        assert s.RUNTIME.share_browser_ca(run, ca_dir) is False and not (run / s.RUNTIME.BROWSER_CA).exists()
    else:  # a directory that cannot be written: False, nothing left behind
        (ca_dir / "ca.pem").write_bytes(certificate)
        assert s.RUNTIME.share_browser_ca(tmp_path / "missing", ca_dir) is False


def test_port_open(scenario):
    if scenario == "happy":
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            assert s.RUNTIME.port_open(server.getsockname()[1])
    elif scenario == "sad":
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]  # bound, never listening
        assert not s.RUNTIME.port_open(port, timeout=0.2)
    else:  # IPv6 loopback only (where the host has it)
        try:
            server = socket.socket(socket.AF_INET6)
            server.bind(("::1", 0))
        except OSError:
            pytest.skip("no IPv6 loopback here")
        with server:
            server.listen()
            assert s.RUNTIME.port_open(server.getsockname()[1])


def test_await_services(scenario, tmp_path):
    rt_ = s.RUNTIME
    services = [{"name": "db", "ready": 5432, "timeout": 5}, {"name": "x", "ready": None}]
    if scenario == "happy":  # started by the launcher, ready after two looks
        (tmp_path / rt_.SERVICES_STARTED).write_text(json.dumps({"ok": True}))
        opened = iter([False, False, True])
        assert rt_.await_services(services, tmp_path, opened=lambda port: next(opened), sleep=lambda _: None) is None
        assert (tmp_path / rt_.SERVICES_GO).exists()
        # (the launcher names a console only once its service accepts: SERVICES_READY, each one as it got ready)
        assert json.loads((tmp_path / rt_.SERVICES_READY).read_text()) == {"ready": ["db", "x"]}
    elif scenario == "sad":  # one did not start, one never got ready, or nobody answered: the start stops
        (tmp_path / rt_.SERVICES_STARTED).write_text(json.dumps({"ok": False, "error": "the service db did not "
                                                                                         "start: x"}))
        assert rt_.await_services(services, tmp_path) == "the service db did not start: x"
        (tmp_path / rt_.SERVICES_STARTED).write_text(json.dumps({"ok": True}))
        clock = iter(range(0, 100_000, 10))
        assert "did not accept connections on port 5432" in rt_.await_services(
            services, tmp_path, opened=lambda port: False, clock=lambda: next(clock), sleep=lambda _: None)
        (tmp_path / rt_.SERVICES_STARTED).unlink()
        clock = iter(range(0, 100_000, 100))
        assert "not started within" in rt_.await_services(services, tmp_path, clock=lambda: next(clock),
                                                          sleep=lambda _: None)
        (tmp_path / rt_.SERVICES_STARTED).write_text("{")
        assert "cannot be read" in rt_.await_services(services, tmp_path)
        assert "cannot be started" in rt_.await_services(services, tmp_path / "missing")
    else:  # no services: nothing written, nothing waited for
        assert rt_.await_services([], tmp_path) is None and not (tmp_path / rt_.SERVICES_GO).exists()
        (tmp_path / rt_.SERVICES_STARTED).write_text(json.dumps({"ok": True}))
        assert rt_.await_services([{"name": "x", "ready": True}], tmp_path) is None  # no port: not waited for


# --- the --llm server's requests: parameters and the loop guard (runtime.llm_*; more in tests/test_llm_loops.py) ---

LOOP = {"enabled": True, "warn": 3, "block": 6, "text": 10}
LLM_PARAMS_ENTRY = {"name": "gpu", "kind": "llamacpp", "params": {"*": {"temperature": 0.5, "max_tokens": 1000}},
                    "forced": {}, "override": {}, "presets": {},
                    "sent": {"chat": ["temperature", "top_k", "max_tokens"], "responses": ["temperature", "max_tokens"],
                             "messages": ["temperature", "max_tokens"]}, "loop": LOOP}


def llm_chat(count, result="same", name="bash", human=True):
    messages = [{"role": "user", "content": "go"}] if human else []
    for i in range(count):
        messages += [{"role": "assistant", "tool_calls": [{"id": f"c{i}", "function": {
            "name": name, "arguments": '{"command": "ls"}'}}]}, {"role": "tool", "tool_call_id": f"c{i}",
                                                                   "content": result}]
    return {"model": "m", "messages": messages, "tools": [{"type": "function"}]}


def test_llm_api(scenario):
    if scenario == "happy":
        assert rt.llm_api("/v1/chat/completions") == "chat" and rt.llm_api("/v1/messages") == "messages"
    elif scenario == "sad":
        assert rt.llm_api("/v1/models") is None and rt.llm_api("") is None and rt.llm_api(None) is None
    else:
        assert rt.llm_api("/gw/v1/responses/?x=1") == "responses"


def test_llm_family(scenario):
    if scenario == "happy":
        assert rt.llm_family(r"qwen-?3").search("Qwen3-Coder")
    elif scenario == "sad":
        assert rt.llm_family("(") is None and rt.llm_family(None) is None
    else:  # compiled once
        assert rt.llm_family("gpt-oss") is rt.llm_family("gpt-oss")


def test_llm_preset(scenario):
    families = [["qwen-?3", {"top_k": 20}]]
    if scenario == "happy":  # a model the start listed: its own preset first
        assert rt.llm_preset({"presets": {"m": {"top_k": 5}}, "families": families}, "m") == {"top_k": 5}
    elif scenario == "sad":
        assert rt.llm_preset({}, "m") == {} and rt.llm_preset({"families": [[1, {}], ["(", {}]]}, "m") == {}
    else:  # a model of the server not listed at the start: its family's preset
        assert rt.llm_preset({"presets": {}, "families": families}, "qwen3-8b") == {"top_k": 20}


def test_llm_model_refusal(scenario):
    entry = {"name": "s", "models": ["a", "b"]}
    if scenario == "happy":
        assert rt.llm_model_refusal(entry, {"model": "a"}) is None
        assert rt.llm_model_refusal({"name": "s", "models": None}, {"model": "z"}) is None  # any model of it
    elif scenario == "sad":
        assert "not among the models" in rt.llm_model_refusal(entry, {"model": "z"})
    else:  # a request without a model goes as it came; one given as anything but a name, or Ollama's "name": refused
        assert rt.llm_model_refusal(entry, {"messages": []}) is None
        assert "given as int" in rt.llm_model_refusal(entry, {"model": 5})
        assert "not among" in rt.llm_model_refusal(entry, {"name": "z"}) and \
            rt.llm_model_refusal(entry, {"name": "b"}) is None


def test_llm_instance_model(scenario):
    allowed = ["a", "org/b"]
    if scenario == "happy":  # LM Studio's first instance is the model's key, a further one KEY:N
        assert rt.llm_instance_model("a", allowed) == "a" and rt.llm_instance_model("org/b:2", allowed) == "org/b"
    elif scenario == "sad":  # another model's, an identifier of its own, no string: none (refused)
        assert rt.llm_instance_model("c", allowed) is None and rt.llm_instance_model("mine", allowed) is None
        assert rt.llm_instance_model(3, allowed) is None and rt.llm_instance_model("a", None) is None
    else:
        assert rt.llm_instance_model("a:1", allowed) is None and rt.llm_instance_model("a:\u0662", allowed) is None
        assert rt.llm_instance_model("a:9999", allowed) == "a" and rt.llm_instance_model("a:10000", allowed) is None


def test_llm_offered_text(scenario):
    if scenario == "happy":
        assert rt.llm_offered_text(["a", "b"]) == "a, b"
    elif scenario == "sad":
        assert rt.llm_offered_text([]) == ""
    else:  # ten named, the rest counted
        assert rt.llm_offered_text([str(n) for n in range(12)]).endswith("9 and 2 more")


def test_llm_unread_refusal(scenario):
    if scenario == "happy":  # with a list of models: an unread body is refused
        assert "cannot read (gzip" in rt.llm_unread_refusal({"name": "s", "models": ["a"]}, "gzip, application/json")
    elif scenario == "sad":  # any model of the server: nothing to refuse
        assert rt.llm_unread_refusal({"name": "s", "models": None}, "gzip") is None
    else:
        assert rt.llm_unread_refusal({"name": "s"}, "x") is None


def test_llm_limited_body(scenario):
    head = b"POST /api/generate HTTP/1.1\r\n\r\n"
    entry = {"name": "s", "models": ["a"]}
    plain = [("Content-Type", "application/json")]
    if scenario == "happy":
        body = b'{"model":"a","prompt":"x"}'
        new, parts, done = rt.llm_limited_body(head, [(body, body)], plain, entry)
        assert new == head and b"".join(raw for raw, _ in parts) == body and done == {}
    elif scenario == "sad":  # another model, an unread body
        body = b'{"model":"z"}'
        assert "not among" in rt.llm_limited_body(head, [(body, body)], plain, entry)[2]["refused"]
        assert "cannot read" in rt.llm_limited_body(head, [(b"\x1f\x8b", b"\x1f\x8b")],
                                                    [("Content-Encoding", "gzip")], entry)[2]["refused"]
    else:  # without a list nothing is read; an empty body passes
        parts = iter([(b"{", b"{")])
        assert rt.llm_limited_body(head, parts, plain, {"name": "s", "models": None})[1] is parts
        assert rt.llm_limited_body(head, [], plain, entry)[2] == {}


def test_llm_values(scenario):
    if scenario == "happy":
        values, forced = rt.llm_values({**LLM_PARAMS_ENTRY, "forced": {"*": ["temperature"]}}, "m")
        assert values == {"temperature": 0.5, "max_tokens": 1000} and forced == {"temperature"}
    elif scenario == "sad":
        assert rt.llm_values({}, "m") == ({}, set())
    else:  # the family's preset lowest, the start's override highest and forced
        entry = {**LLM_PARAMS_ENTRY, "presets": {"m": {"temperature": 0.6, "top_k": 20}}, "override": {"top_k": 5}}
        assert rt.llm_values(entry, "m") == ({"temperature": 0.5, "top_k": 5, "max_tokens": 1000}, {"top_k"})


def test_llm_apply_params(scenario):
    if scenario == "happy":
        document = {"model": "m"}
        assert rt.llm_apply_params(document, LLM_PARAMS_ENTRY, "chat") == {"temperature": 0.5, "max_tokens": 1000}
    elif scenario == "sad":  # an API the kind takes nothing on, and the agent's own values: unchanged
        document = {"model": "m", "temperature": 0.1, "max_tokens": 10}
        assert rt.llm_apply_params(document, LLM_PARAMS_ENTRY, "chat") == {} and document["max_tokens"] == 10
        assert rt.llm_apply_params({"model": "m"}, LLM_PARAMS_ENTRY, "completions") == {}
    else:  # the ceiling under its Responses name
        document = {"model": "m", "max_output_tokens": 5000}
        rt.llm_apply_params(document, LLM_PARAMS_ENTRY, "responses")
        assert document["max_output_tokens"] == 1000 and "max_tokens" not in document


def test_llm_text(scenario):
    if scenario == "happy":
        assert rt.llm_text([{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]) == "a\nb"
    elif scenario == "sad":
        assert rt.llm_text(None) == "" and rt.llm_text(42) == ""
    else:
        assert rt.llm_text("x" * 100, 10) == "x" * 10 and rt.llm_text({"output": "o"}) == "o"


def test_llm_signature(scenario):
    if scenario == "happy":
        assert rt.llm_signature("bash", '{"b": 1, "a": 2}') == rt.llm_signature("bash", {"a": 2, "b": 1})
    elif scenario == "sad":
        assert rt.llm_signature("bash", "{not json") == "bash" + chr(0) + json.dumps("{not json")
    else:
        assert rt.llm_signature("a", {"x": 1}) != rt.llm_signature("b", {"x": 1})


def test_llm_tool_schemas(scenario):
    if scenario == "happy":  # every API's shape of a tool
        document = {"tools": [{"type": "function", "function": {"name": "bash", "parameters": {"required": ["c"]}}},
                              {"type": "function", "name": "exec_command", "parameters": {"required": ["cmd"]}},
                              {"name": "Bash", "input_schema": {"type": "object", "required": ["command"]}}]}
        assert rt.llm_tool_schemas(document) == {"bash": {"c"}, "exec_command": {"cmd"}, "Bash": {"command"}}
    elif scenario == "sad":
        assert rt.llm_tool_schemas(None) == {} and rt.llm_tool_schemas({"tools": "x"}) == {}
    else:  # no schema, or odd required lists: nothing required
        document = {"tools": [{"name": "a"}, {"name": "b", "parameters": {"required": [1, "x"]}}, {"x": 1}, 5]}
        assert rt.llm_tool_schemas(document) == {"a": frozenset(), "b": {"x"}}


def test_llm_meaningful_arguments(scenario):
    if scenario == "happy":  # Claude Code's Bash: its description is no part of the call
        assert rt.llm_meaningful_arguments("Bash", '{"command": "ls", "description": "List"}') == {"command": "ls"}
        assert rt.llm_meaningful_arguments("mcp__x__y", {"q": 1, "reason": "r"}, {"mcp__x__y": frozenset()}) == \
            {"q": 1}
    elif scenario == "sad":  # not an object: as it came; required by the request's schema: content
        assert rt.llm_meaningful_arguments("Bash", "{not json") == "{not json"
        assert rt.llm_meaningful_arguments("t", {"title": "a", "body": "b"}, {"t": frozenset({"title"})}) == \
            {"title": "a", "body": "b"}
    else:  # the only argument, or not text: content
        assert rt.llm_meaningful_arguments("Bash", {"description": "x"}) == {"description": "x"}
        assert rt.llm_meaningful_arguments("Bash", {"command": "ls", "description": 3}) == \
            {"command": "ls", "description": 3}


def test_llm_result_key(scenario):
    if scenario == "happy":
        assert rt.llm_result_key("done in 0.53s at 12:00:01") == rt.llm_result_key("done in 1.2s at 13:14:15")
    elif scenario == "sad":
        assert rt.llm_result_key("1 failed") != rt.llm_result_key("2 failed")
    else:
        assert rt.llm_result_key("") == rt.llm_result_key("   ")


def test_llm_human_turns(scenario):
    if scenario == "happy":  # a harness's note right after a tool result is not the human's (DSH)
        messages = llm_chat(2)["messages"] + [{"role": "user", "content": "Repeated tool call detected: bash"}]
        assert rt.llm_human_turns(messages, "chat") == [0]
    elif scenario == "sad":
        assert rt.llm_human_turns("x", "chat") == [] and rt.llm_human_turns([None, 3], "responses") == []
    else:  # any other text after a tool result is the human's (typed while the agent worked)
        messages = llm_chat(2)["messages"] + [{"role": "user", "content": "use the other file"}]
        assert rt.llm_human_turns(messages, "chat") == [0, len(messages) - 1]


def test_llm_tool_history(scenario):
    if scenario == "happy":
        history = rt.llm_tool_history(llm_chat(3), "chat")
        assert len(history) == 3 and len({(sig, key) for sig, key, *_ in history}) == 1
    elif scenario == "sad":
        assert rt.llm_tool_history({"messages": "x"}, "chat") == [] and rt.llm_tool_history({}, "messages") == []
    else:  # only since the human's last message
        document = llm_chat(3)
        document["messages"].append({"role": "user", "content": "again"})
        assert rt.llm_tool_history(document, "chat") == []


def test_llm_loop_check(scenario):
    if scenario == "happy":
        assert rt.llm_loop_check(rt.llm_tool_history(llm_chat(6), "chat"), LOOP)[0] == "block"
    elif scenario == "sad":
        assert rt.llm_loop_check([], LOOP)[0] is None
        assert rt.llm_loop_check(rt.llm_tool_history(llm_chat(6), "chat"), {"warn": 0, "block": 0})[0] is None
    else:  # different results: no loop
        document = llm_chat(0)
        for i in range(6):
            document["messages"] += llm_chat(1, result=f"r{i}", human=False)["messages"]
        assert rt.llm_loop_check(rt.llm_tool_history(document, "chat"), LOOP)[0] is None


def test_llm_turns(scenario):
    if scenario == "happy":  # what came before the human's first message, then one range per message of theirs
        document = llm_chat(2)
        document["messages"] += [{"role": "user", "content": "again"}] + llm_chat(1, human=False)["messages"]
        assert rt.llm_turns(document, "chat") == [(0, 0), (1, 5), (6, 8)]
        assert len(rt.llm_tool_history(document, "chat", (1, 5))) == 2
    elif scenario == "sad":
        assert rt.llm_turns({"messages": "x"}, "chat") == [] and rt.llm_turns(None, "responses") == []
    else:  # no message of the human's: one turn, everything
        assert rt.llm_turns({"input": [{"type": "function_call"}]}, "responses") == [(0, 1)]
        assert rt.llm_turns({"messages": []}, "messages") == [(0, 0)]


def test_llm_note_places(scenario):
    history = rt.llm_tool_history(llm_chat(7), "chat")
    if scenario == "happy":  # the third to the sixth identical call, each in its own result; the sixth says stop
        places = rt.llm_note_places(history, LOOP)
        assert [(count, name, stop) for count, name, stop, _ in places] == [
            (3, "bash", False), (4, "bash", False), (5, "bash", False), (6, "bash", True)]
        assert [holder[0]["tool_call_id"] for *_, holder in places] == ["c2", "c3", "c4", "c5"]
        # The same places while the conversation grows: what was found for 7 calls begins with what 4 calls gave.
        assert [p[:3] for p in rt.llm_note_places(rt.llm_tool_history(llm_chat(4), "chat"), LOOP)] == \
            [p[:3] for p in places[:2]]
    elif scenario == "sad":
        assert rt.llm_note_places([], LOOP) == [] and rt.llm_note_places(history, {"warn": 0, "block": 0}) == []
    else:  # no warning: the stop only; no stop: a note at every call from the warning on
        assert [p[0] for p in rt.llm_note_places(history, {"warn": 0, "block": 6})] == [6]
        assert [p[0] for p in rt.llm_note_places(history, {"warn": 5, "block": 0})] == [5, 6, 7]


def test_llm_note_text(scenario):
    if scenario == "happy":
        text = rt.llm_note_text("bash", 3)
        assert text.startswith(rt.LLM_NOTE) and "bash" in text and "3 times" in text and "Do not call it again" in text
    elif scenario == "sad":  # the stop: no tools any more
        text = rt.llm_note_text("bash", 6, True)
        assert "6 times" in text and "Stop calling tools now" in text and "Do not call it again" not in text
    else:  # the same place, the same text: nothing of the request or the time in it
        assert rt.llm_note_text("a", 4) == rt.llm_note_text("a", 4) != rt.llm_note_text("a", 5)


def test_llm_tool_failed(scenario):
    if scenario == "happy":
        assert rt.llm_tool_failed("Error: Unknown resource: file:///a") and rt.llm_tool_failed("ok", True)
        assert rt.llm_tool_failed('{"error": {"message": "no tool"}}')
        assert rt.llm_tool_failed("Chunk ID: ab12cd\nProcess exited with code 2\nOutput:\n")
    elif scenario == "sad":
        assert not rt.llm_tool_failed(None) and not rt.llm_tool_failed("") and not rt.llm_tool_failed("{not json")
        assert not rt.llm_tool_failed('{"output": "x", "exit_code": 0, "error": null}')
    else:  # an error further down is content; a list of parts is read; Hermes' note after its JSON is left out
        assert not rt.llm_tool_failed("line 1\nError: in the log")
        assert rt.llm_tool_failed([{"type": "input_text", "text": "Failed to read MCP resource: x"}])
        assert rt.llm_tool_failed('{"exit_code": 1, "error": null}\n\n[hermes note: this is the 3rd ...]')
        # Codex's header before an MCP answer is skipped; a command's output with JSON in it is no MCP answer
        assert rt.llm_tool_failed("Wall time: 0.0057 seconds\nOutput:\n{\"error\": \"path: a does not exist\"}")
        assert not rt.llm_tool_failed("Chunk ID: ab\nWall time: 0.1 seconds\nProcess exited with code 0\nOutput:\n"
                                      "{\"error\": \"x\"}")


def test_llm_failure_places(scenario):
    def chat(results):
        document = llm_chat(0)
        for i, result in enumerate(results):
            document["messages"] += llm_chat(1, result=result, human=False)["messages"]
            document["messages"][-2]["tool_calls"][0]["id"] = f"c{i}"
            document["messages"][-1]["tool_call_id"] = f"c{i}"
        return rt.llm_tool_history(document, "chat")
    failed = [f"Error: Unknown resource: r{i}" for i in range(13)]
    if scenario == "happy":  # the 6th and the 12th failure in a row; the streak the turn ends with
        places, current = rt.llm_failure_places(chat(failed), {"failures": 6})
        assert [(count, name) for count, name, _ in places] == [(6, "bash"), (12, "bash")] and current == ("bash", 13)
        assert places[0][2][0]["tool_call_id"] == "c5"
    elif scenario == "sad":  # off, or nothing failed
        assert rt.llm_failure_places(chat(failed), {"failures": 0})[0] == []
        assert rt.llm_failure_places(chat([f"r{i}" for i in range(8)]), {"failures": 6}) == ([], (None, 0))
        assert rt.llm_failure_places([], {"failures": 6}) == ([], (None, 0))
    else:  # a result that worked ends the streak
        places, current = rt.llm_failure_places(chat(failed[:5] + ["ok"] + failed[:5]), {"failures": 6})
        assert places == [] and current == ("bash", 5)


def test_llm_failure_hint(scenario):
    request = {"tools": [{"type": "function", "function": {"name": "read_mcp_resource"}},
                         {"type": "function", "function": {"name": "mcp__files__read_file"}}]}
    if scenario == "happy":  # a resource tool: its name and the sentence naming the server's function
        hint = rt.llm_failure_hint(request, "read_mcp_resource")
        assert hint.startswith("read_mcp_resource (Only for resources an MCP server publishes")
        assert "for example mcp__files__read_file. Call that function directly.)" in hint
    elif scenario == "sad":  # another tool, an odd name or document: no hint
        assert rt.llm_failure_hint(request, "fetch_page") == ""
        assert rt.llm_failure_hint(request, None) == ""
        assert rt.llm_failure_hint(None, "read_mcp_resource").endswith("named after the server and the tool. "
                                                                        "Call that function directly.)")
    else:  # the start's servers name the function; the same text every time
        hint = rt.llm_failure_hint({"tools": [{"name": "files_read_file"}]}, "list_mcp_resources", ["files"])
        assert "the function files_T - for example files_read_file" in hint
        assert hint == rt.llm_failure_hint({"tools": [{"name": "files_read_file"}]}, "list_mcp_resources", ["files"])


def test_llm_failure_note_text(scenario):
    if scenario == "happy":
        text = rt.llm_failure_note_text("read_mcp_resource", 6)
        assert text.startswith(rt.LLM_NOTE) and "read_mcp_resource has failed 6 times in a row" in text
    elif scenario == "sad":  # a note, no stop: the model goes on
        assert "Stop calling tools" not in rt.llm_failure_note_text("x", 6)
    else:  # the same place, the same text
        assert rt.llm_failure_note_text("a", 6) == rt.llm_failure_note_text("a", 6) != rt.llm_failure_note_text("a", 12)
        assert rt.llm_failure_note_text("a", 6, "b (c.)") == rt.llm_failure_note_text("a", 6) + " b (c.)"


def test_llm_add_note(scenario):
    if scenario == "happy":
        holder = {"content": "out"}
        rt.llm_add_note((holder, "content"), "note")
        assert holder["content"] == "out\n\nnote"
    elif scenario == "sad":
        holder = {}
        rt.llm_add_note((holder, "content"), "note")
        assert holder["content"] == "\n\nnote"
    else:
        holder = {"content": [{"type": "text", "text": "a"}]}
        rt.llm_add_note((holder, "content"), "note")
        assert holder["content"][-1] == {"type": "text", "text": "note"}
        # A part of the list's own kind: the Responses API's function_call_output parts are input_text.
        holder = {"output": [{"type": "input_text", "text": "a"}]}
        rt.llm_add_note((holder, "output"), "note")
        assert holder["output"][-1] == {"type": "input_text", "text": "note"}


def llm_namespace_request():
    """A Responses API request as Codex sends it: an MCP server as one namespace tool, a call of it in the input."""
    return {"tools": [{"type": "function", "name": "exec_command"},
                      {"type": "namespace", "name": "mcp__files", "tools": [
                          {"type": "function", "name": "read_file", "parameters": {"type": "object"}},
                          {"type": "function", "name": "write_file"}]}],
            "input": [{"type": "function_call", "name": "read_file", "namespace": "mcp__files", "call_id": "c1",
                       "arguments": "{}"}, {"type": "function_call_output", "call_id": "c1", "output": "x"}]}


def test_llm_flat_tools(scenario):
    if scenario == "happy":  # the namespace's tools as plain functions where it stood; the call named the same way
        document = llm_namespace_request()
        assert rt.llm_flat_tools(document) == {"names": {"mcp__files__read_file": ["mcp__files", "read_file"],
                                                         "mcp__files__write_file": ["mcp__files", "write_file"]},
                                               "namespaces": 1, "calls": 1}
        assert [(tool["type"], tool["name"]) for tool in document["tools"]] == [
            ("function", "exec_command"), ("function", "mcp__files__read_file"), ("function", "mcp__files__write_file")]
        assert document["tools"][1]["parameters"] == {"type": "object"}
        assert document["input"][0]["name"] == "mcp__files__read_file" and "namespace" not in document["input"][0]
    elif scenario == "sad":  # nothing to change; no request at all
        document = {"tools": [{"type": "function", "name": "exec_command"}], "input": "hello"}
        assert rt.llm_flat_tools(document) == {} and document["tools"] == [{"type": "function", "name": "exec_command"}]
        assert rt.llm_flat_tools({}) == {} and rt.llm_flat_tools(None) == {} and rt.llm_flat_tools({"tools": 3}) == {}
    else:  # a name that would stand twice: the tools stay as they came
        document = llm_namespace_request()
        document["tools"].append({"type": "function", "name": "mcp__files__read_file"})
        before = json.dumps(document)
        assert rt.llm_flat_tools(document) == {} and json.dumps(document) == before


def test_llm_plain_tools(scenario):
    def shell(name="exec_command"):
        return {"type": "function", "name": name, "parameters": {"type": "object", "properties": {
            "cmd": {"type": "string"}, "justification": {"type": "string"}, "prefix_rule": {"type": "array"},
            "sandbox_permissions": {"type": "string"}}, "required": ["cmd"]}}
    if scenario == "happy":  # Codex's approval parameters are not offered
        document = {"tools": [shell(), {"type": "function", "name": "view_image"}]}
        assert rt.llm_plain_tools(document) == ["exec_command"]
        assert document["tools"][0]["parameters"] == {"type": "object", "properties": {"cmd": {"type": "string"}},
                                                      "required": ["cmd"]}
    elif scenario == "sad":  # a tool with a justification of its own keeps it; no tools
        own = {"type": "function", "name": "ask", "parameters": {"properties": {"justification": {"type": "string"}}}}
        document = {"tools": [json.loads(json.dumps(own))]}
        assert rt.llm_plain_tools(document) == [] and document["tools"] == [own]
        assert rt.llm_plain_tools({}) == [] and rt.llm_plain_tools(None) == [] and rt.llm_plain_tools({"tools": "x"}) == []
    else:  # inside a namespace too, and out of "required"
        inner = shell("shell")
        inner["parameters"]["required"] = ["cmd", "justification"]
        document = {"tools": [{"type": "namespace", "name": "ns", "tools": [inner]}, None, 3]}
        assert rt.llm_plain_tools(document) == ["shell"]
        assert inner["parameters"]["required"] == ["cmd"] and list(inner["parameters"]["properties"]) == ["cmd"]


def test_llm_resource_sentence(scenario):
    if scenario == "happy":  # the start's servers, as the agent names their tools
        hint = rt.llm_resource_sentence(["bash", "files_read_file", "exec_run"], ["files", "exec"])
        assert hint.startswith(" (Only for resources an MCP server publishes")
        assert "tool T of the MCP server files is the function files_T, of exec exec_T - for example " \
               "files_read_file. Call that function directly.)" in hint
    elif scenario == "sad":  # nothing to name: the sentence without an example
        assert rt.llm_resource_sentence([], ["files"]).endswith(
            "named after the server and the tool. Call that function directly.)")
        assert "for example" not in rt.llm_resource_sentence([], None, "x")
    else:  # Codex's namespaces win over the servers; mcp__S__T names without the start's servers
        names = {"mcp__files__read_file": ["mcp__files", "read_file"]}
        assert "for example mcp__files__read_file" in rt.llm_resource_sentence(["files_x"], ["files"], names)
        assert "is the function mcp__web__T - for example mcp__web__get" in \
            rt.llm_resource_sentence(["mcp__web__get"], None)


def test_llm_resource_tools_out(scenario):
    def codex(*servers):
        return {"tools": [{"type": "function", "name": name} for name in
                          ("exec_command", "list_mcp_resources", "list_mcp_resource_templates", "read_mcp_resource")]
                + [{"type": "function", "name": f"mcp__{server}__read_file"} for server in servers]}
    trio = ["list_mcp_resources", "list_mcp_resource_templates", "read_mcp_resource"]
    if scenario == "happy":  # every server of the request publishes none: the three go, the rest stays
        document = codex("files", "exec")
        assert rt.llm_resource_tools_out(document, {"files": False, "exec": False}) == trio
        assert [t["name"] for t in document["tools"]] == ["exec_command", "mcp__files__read_file", "mcp__exec__read_file"]
    elif scenario == "sad":  # odd documents and records: nothing concluded
        for document, published in ((None, {}), ({}, {"files": False}), ({"tools": "x"}, {"files": False}),
                                    (codex("files"), None), (codex("files"), "x"), (codex("files"), {"files": "no"})):
            assert rt.llm_resource_tools_out(document, published) == []
    else:  # one server unknown, publishing or not answered; a request without servers: they stay
        for published in ({"files": False}, {"files": False, "exec": True}, {"files": False, "exec": None}):
            document = codex("files", "exec")
            assert rt.llm_resource_tools_out(document, published) == [] and len(document["tools"]) == 6
        assert rt.llm_resource_tools_out(codex(), {"files": False}) == []


def test_llm_lift_system(scenario):
    env = "# Environment\nworking directory /w"
    if scenario == "happy":  # Claude Code's environment after the first user message: into the system prompt
        document = {"system": [{"type": "text", "text": "s"}], "messages": [
            {"role": "user", "content": "fix it"}, {"role": "system", "content": [{"type": "text", "text": env}]}]}
        assert rt.llm_lift_system(document, "messages") == 1
        assert document["system"][-1]["text"] == env and [m["role"] for m in document["messages"]] == ["user"]
    elif scenario == "sad":  # odd documents and other APIs: nothing
        for document, api in ((None, "chat"), ({}, "messages"), ({"messages": "x"}, "chat"),
                              ({"messages": [{"role": "user", "content": "a"}, {"role": "system", "content": env}]},
                               "responses")):
            assert rt.llm_lift_system(document, api) == 0
    else:  # after the first answer, with an image, already first: as it came; chat joins the first system message
        later = {"messages": [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"},
                              {"role": "system", "content": env}]}
        assert rt.llm_lift_system(later, "chat") == 0 and len(later["messages"]) == 3
        image = {"messages": [{"role": "user", "content": "a"}, {"role": "system", "content": [
            {"type": "text", "text": env}, {"type": "image", "source": {}}]}]}
        assert rt.llm_lift_system(image, "messages") == 0
        chat = {"messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "a"},
                             {"role": "system", "content": env}]}
        assert rt.llm_lift_system(chat, "chat") == 1 and chat["messages"][0]["content"] == "s\n\n" + env


def test_llm_lift_developer(scenario):
    def message(role, text):
        return {"type": "message", "role": role, "content": [{"type": "input_text", "text": text}]}
    if scenario == "happy":  # Codex's two developer messages: the second joins the first
        document = {"input": [message("developer", "a"), message("developer", "b"), message("user", "go")]}
        assert rt.llm_lift_developer(document) == 1
        assert [p["text"] for p in document["input"][0]["content"]] == ["a", "b"] and len(document["input"]) == 2
    elif scenario == "sad":  # odd documents: nothing
        for document in (None, {}, {"input": "x"}, {"input": []}, {"input": [None, 3]}):
            assert rt.llm_lift_developer(document) == 0
    else:  # instructions take them; after the model's first output nothing moves; non-text parts stay
        document = {"instructions": "i", "input": [message("developer", "a"), message("user", "go")]}
        assert rt.llm_lift_developer(document) == 1 and document["instructions"] == "i\n\na"
        later = {"input": [message("user", "go"), {"type": "function_call", "name": "x"}, message("developer", "b")]}
        assert rt.llm_lift_developer(later) == 0
        image = {"input": [message("user", "go"), {"type": "message", "role": "developer",
                                                    "content": [{"type": "input_image", "image_url": "x"}]}]}
        assert rt.llm_lift_developer(image) == 0


def test_llm_schema_keys(scenario):
    def chat(parameters):
        return {"tools": [{"type": "function", "function": {"name": "t", "parameters": parameters}}]}
    if scenario == "happy":  # an object schema without required/properties gets empty ones
        document = chat({"type": "object"})
        assert rt.llm_schema_keys(document) == ["t"]
        assert document["tools"][0]["function"]["parameters"] == {"type": "object", "properties": {}, "required": []}
    elif scenario == "sad":  # odd documents, other schemas: nothing
        for document in (None, {}, {"tools": "x"}, chat(None), chat({"type": "string"}), chat({"anyOf": []})):
            assert rt.llm_schema_keys(document) == []
    else:  # a complete schema stays; the Messages API's input_schema; a second pass changes nothing
        full = chat({"type": "object", "properties": {"a": {}}, "required": ["a"]})
        assert rt.llm_schema_keys(full) == []
        messages = {"tools": [{"name": "Glob", "input_schema": {"type": "object", "properties": {}}}]}
        assert rt.llm_schema_keys(messages) == ["Glob"] and rt.llm_schema_keys(messages) == []


def test_llm_mcp_notice_text(scenario):
    notice = ('<system-update>\n&lt;mcp_instructions&gt;\n  &lt;server name="files"&gt;\n    Reads files.\n'
              '  &lt;/server&gt;\n&lt;/mcp_instructions&gt;\n</system-update>')
    if scenario == "happy":  # a line under the server's entry naming its functions
        text, told = rt.llm_mcp_notice_text(notice, ["read", "files_read_file"])
        assert told == ["files"]
        assert ('&lt;server name="files"&gt;\n    Its tools are functions of this request: tool T of the MCP server '
                'files is the function files_T - for example files_read_file. Call them directly, not inside '
                'execute.\n    Reads files.') in text
    elif scenario == "sad":  # no notice, no function of the server, not a text: as it came
        assert rt.llm_mcp_notice_text("You are opencode.", ["files_x"]) == ("You are opencode.", [])
        assert rt.llm_mcp_notice_text(notice, ["read"]) == (notice, [])
        assert rt.llm_mcp_notice_text(None, ["files_x"]) == (None, [])
    else:  # said once; a server's mcp__S__T names; the notice unescaped
        text = rt.llm_mcp_notice_text(notice, ["files_x"])[0]
        assert rt.llm_mcp_notice_text(text, ["files_x"]) == (text, [])
        plain = notice.replace("&lt;", "<").replace("&gt;", ">")
        assert "function mcp__files__T - for example mcp__files__get" in \
            rt.llm_mcp_notice_text(plain, ["mcp__files__get"])[0]


def test_llm_mcp_notice(scenario):
    def request(content):
        return {"tools": [{"type": "function", "function": {"name": "files_read_file"}}],
                "messages": [{"role": "user", "content": content}]}
    notice = '<system-update>\n<mcp_instructions>\n  <server name="files">\n    Reads.\n</mcp_instructions>'
    if scenario == "happy":  # a string and text parts
        document = request(notice)
        assert rt.llm_mcp_notice(document) == ["files"]
        assert "for example files_read_file" in document["messages"][0]["content"]
        parts = request([{"type": "text", "text": notice}])
        assert rt.llm_mcp_notice(parts) == ["files"] and "files_T" in parts["messages"][0]["content"][0]["text"]
    elif scenario == "sad":  # odd documents, no tools, an assistant's or system message: nothing
        for document in (None, {}, {"messages": "x", "tools": []}, {"messages": [{"role": "user", "content": notice}]}):
            assert rt.llm_mcp_notice(document) == []
        system = request(notice)
        system["messages"][0]["role"] = "system"
        assert rt.llm_mcp_notice(system) == [] and system["messages"][0]["content"] == notice
    else:  # the same text in every request: a second pass changes nothing
        document = request(notice)
        rt.llm_mcp_notice(document)
        again = document["messages"][0]["content"]
        assert rt.llm_mcp_notice(document) == [] and document["messages"][0]["content"] == again


def test_llm_title_request(scenario):
    def opencode1(**more):
        return {"model": "m", "stream": True, **more, "messages": [
            {"role": "system", "content": "You are a title generator. You output ONLY a thread title. Nothing else."},
            {"role": "user", "content": "Generate a title for this conversation:\n"},
            {"role": "user", "content": "fix the bug"}]}
    if scenario == "happy":  # OpenCode 1's and 2's own title requests
        assert rt.llm_title_request(opencode1()) is True
        assert rt.llm_title_request({"messages": [
            {"role": "system", "content": "You name conversations so the user can find them later in a list of past "
                                          "sessions.\n\nMore."},
            {"role": "user", "content": "Here is the first message of the conversation:\n\n<message>\nhi\n"
                                        "</message>\n\nReply with only the title."}]}) is True
    elif scenario == "sad":  # tools, odd documents, a prompt of your own: no
        assert rt.llm_title_request(opencode1(tools=[{"type": "function"}])) is False
        for document in (None, {}, {"messages": "x"}, {"messages": [3]}):
            assert rt.llm_title_request(document) is False
        own = opencode1()
        own["messages"][0]["content"] = "Name this chat."
        assert rt.llm_title_request(own) is False
    else:  # the prompt quoted in a user message, without OpenCode's own frame: no
        quoted = opencode1()
        quoted["messages"][1]["content"] = "Generate a title for this conversation: and then fix the bug"
        assert rt.llm_title_request(quoted) is False
        assert rt.llm_title_request({"messages": [{"role": "user", "content": opencode1()["messages"][0]["content"]},
                                                  opencode1()["messages"][1]]}) is False


def test_llm_hidden_text(scenario):
    if scenario == "happy":  # which tool, why, and how to offer it
        text = rt.llm_hidden_text("Workflow")
        assert text.startswith("[sandbox-ai] Workflow is not offered to this model")
        assert "--llm-tools all" in text and "--llm-tools core,Workflow" in text
    elif scenario == "sad":  # an odd name is said as it is
        assert "x is not offered" in rt.llm_hidden_text("x")
    else:  # the same text every time (the prompt cache)
        assert rt.llm_hidden_text("Monitor") == rt.llm_hidden_text("Monitor")


def test_llm_hide_tools(scenario):
    def request(*names, **more):
        return {"tools": [{"name": name, "input_schema": {"type": "object"}} for name in names], **more}
    if scenario == "happy":  # the core and the MCP tools stay
        document = request("Bash", "Workflow", "mcp__files__read_file", "Monitor")
        assert rt.llm_hide_tools(document, ["Bash"]) == ["Monitor", "Workflow"]
        assert [tool["name"] for tool in document["tools"]] == ["Bash", "mcp__files__read_file"]
    elif scenario == "sad":  # odd documents and keep lists: nothing
        for document, keep in ((None, ["Bash"]), ({}, ["Bash"]), ({"tools": "x"}, ["Bash"]),
                               (request("Workflow"), None)):
            assert rt.llm_hide_tools(document, keep) == []
    else:  # the tool tool_choice names stays; a tool without a name stays
        document = request("Workflow", tool_choice={"type": "tool", "name": "Workflow"})
        document["tools"].append({"type": "web_search_20250305"})
        assert rt.llm_hide_tools(document, []) == [] and len(document["tools"]) == 2


def test_llm_hidden_results(scenario):
    marked = "Workflow" + rt.LLM_HIDDEN_MARK
    def request(name=marked):
        return {"messages": [
            {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": name, "input": {}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "No such tool"}]}]}
    if scenario == "happy":  # its name back, sandbox-ai's error in its result
        document = request()
        assert rt.llm_hidden_results(document) == ["Workflow"]
        assert document["messages"][0]["content"][0]["name"] == "Workflow"
        assert document["messages"][1]["content"][0]["content"] == rt.llm_hidden_text("Workflow")
        assert document["messages"][1]["content"][0]["is_error"] is True
    elif scenario == "sad":  # odd documents, other calls: as they came
        for document in (None, {}, {"messages": "x"}, {"messages": [None, {"content": [None]}]}):
            assert rt.llm_hidden_results(document) == []
        plain = request("Bash")
        assert rt.llm_hidden_results(plain) == [] and plain == request("Bash")
    else:  # the mark alone is no name; a second pass changes nothing
        assert rt.llm_hidden_results(request(rt.LLM_HIDDEN_MARK)) == []
        document = request()
        rt.llm_hidden_results(document)
        again = json.loads(json.dumps(document))
        assert rt.llm_hidden_results(document) == [] and document == again


def test_llm_client_gone(scenario):
    ours, theirs = socket.socketpair()
    try:
        if scenario == "happy":  # the agent closed its side
            theirs.close()
            assert rt.llm_client_gone(ours) is True
        elif scenario == "sad":  # open, or with its next request waiting: not gone
            assert rt.llm_client_gone(ours) is False
            theirs.sendall(b"POST / HTTP/1.1\r\n")
            assert rt.llm_client_gone(ours) is False
        else:  # a socket that is closed itself
            ours.close()
            assert rt.llm_client_gone(ours) is True
    finally:
        for sock in (ours, theirs):
            sock.close()


def test_llm_rejected_reply(scenario):
    if scenario == "happy":  # the server's status, an error both APIs' clients read
        reply, text = rt.llm_rejected_reply(3, 400)
        head, _, body = reply.partition(b"\r\n\r\n")
        assert head.startswith(b"HTTP/1.1 400 Bad Request") and json.loads(body)["error"]["message"] == text
        assert "3 times (HTTP 400)" in text
    elif scenario == "sad":  # a status without a name of its own
        reply, _ = rt.llm_rejected_reply(4, 499)
        assert reply.startswith(b"HTTP/1.1 499 ")
    else:  # the length is the body's, and the connection ends
        reply, _ = rt.llm_rejected_reply(100, 413)
        head, _, body = reply.partition(b"\r\n\r\n")
        assert b"Content-Length: %d" % len(body) in head and b"Connection: close" in head


def test_llm_codemode_text(scenario):
    catalog = ("## Code Mode tools\n\n- opencode (8 tools) // ...\n  - tools.opencode.read_mcp_resource({\n  uri: string,"
               "\n}): Promise<{}> // Read one MCP resource.\n  - tools.opencode.models({}): Promise<{}>\n\nmore")
    if scenario == "happy":  # a comment line under the entry, before the next one
        text, entries = rt.llm_codemode_text(catalog, "(Only for resources.)")
        assert entries == ["tools.opencode.read_mcp_resource"]
        assert "// Read one MCP resource.\n    // (Only for resources.)\n  - tools.opencode.models" in text
        assert text.replace("\n    // (Only for resources.)", "") == catalog
    elif scenario == "sad":  # no such entry: as it came
        assert rt.llm_codemode_text("You are opencode.", "x") == ("You are opencode.", [])
        assert rt.llm_codemode_text(catalog.replace("opencode.read", "other.read"), "x")[1] == []
    else:  # the last entry of the prompt; a text that has the line already stays as it is
        last = "  - tools.opencode.list_mcp_resources({}): Promise<{}>"
        text, entries = rt.llm_codemode_text(last, "(x)")
        assert text == last + "\n    // (x)" and entries == ["tools.opencode.list_mcp_resources"]
        assert rt.llm_codemode_text(text, "(x)") == (text, [])
