"""The host-side code runs on macOS too (macOS support is mandatory): nothing there names a constant or a function
only Linux has without a guard, and nothing reads /proc unguarded (live audit r3, R1: `sandbox-ai workspace add` on a
macOS host ended in `AttributeError: module 'os' has no attribute 'O_PATH'`, and the same pattern sat in seven more
places). A descriptor that names a path comes from procinfo.open_path, its real path from procinfo.fd_path.

The scan reads every module of sandbox/ that runs on the host (IN_SANDBOX: the ones that only ever run in the
container or in an MCP server's sandbox, Linux by nature). A use counts as guarded when its function asks first
(hasattr/getattr of the module, sys.platform, the launcher's machine_record/on_machine, procinfo) - or, for a /proc
read, when the function catches the OSError a missing /proc gives or takes the path as a parameter. What is left
must be in REVIEWED with its reason."""
import ast
import importlib.util
import os
from pathlib import Path
import re
import socket
import stat
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

# Only ever run in the sandbox (the container's runtime and its parts, the VPN's and the browser's runtime, PID 1,
# the QUIC gateway, an MCP server's egress helper, the MCP servers sandbox-ai brings).
IN_SANDBOX = re.compile(r"^(runtime(_\d\d_\w+)?|pid1|quic_gateway|browser_runtime|artex_runtime|cairn_runtime|"
                        r"vpn_runtime(_\d\d_\w+)?|mcp_egress|ssh_mcp|mcp_demo)\.py$")
LINUX_ONLY = {
    "os": {"O_PATH", "O_TMPFILE", "O_NOATIME", "O_DIRECT", "O_LARGEFILE", "O_RSYNC", "pidfd_open", "setns", "unshare",
           "memfd_create", "copy_file_range", "splice", "getxattr", "setxattr", "listxattr", "removexattr",
           "sched_getaffinity", "sched_setaffinity", "sched_setscheduler", "eventfd", "posix_fadvise",
           "posix_fallocate", "pipe2", "getresuid", "getresgid", "setresuid", "setresgid", "P_PIDFD", "fdatasync",
           "getrandom", "timerfd_create", "waitid"},
    "signal": {"pidfd_send_signal", "SIGRTMIN", "SIGRTMAX", "SIGPOLL", "SIGPWR", "SIGSTKFLT", "SIGCLD",
               "sigtimedwait", "sigwaitinfo"},
    "select": {"epoll"},
    "socket": {"SO_PEERCRED", "SO_BINDTODEVICE", "AF_NETLINK", "AF_PACKET", "SOCK_CLOEXEC", "SOCK_NONBLOCK",
               "SO_MARK", "TCP_USER_TIMEOUT", "SO_PASSCRED", "SCM_CREDENTIALS", "MSG_CMSG_CLOEXEC", "SO_DOMAIN",
               "SO_PROTOCOL", "TCP_KEEPIDLE", "IP_TRANSPARENT", "accept4", "AF_VSOCK", "TCP_QUICKACK"},
}
LINUX_ONLY_PREFIX = re.compile(r"^(CLONE_|EFD_|MFD_|SCHED_|XATTR_|RWF_|GRND_|TFD_)")
ASKS_FIRST = re.compile(r"hasattr\((os|signal|select|socket), |getattr\((os|signal|select|socket), |sys\.platform|"
                        r"platform\.system|machine_record|on_machine|\.darwin\(|HAS_O_PATH")
PROC_READ_SAFE = re.compile(r"except \(?[\w., ]*(OSError|Exception|FileNotFoundError)|"
                            r"suppress\([\w., ]*(OSError|Exception)|proc=|PROC\b|mountinfo=|=\s*\"/proc|"
                            r"\.exists\(\)|is_dir\(\)")
# (file, function): why this use needs no guard. Keep it short: a new entry is a decision, not a way past the test.
REVIEWED = {
    ("agents_live.py", "run_inside"): "an argument of the script that runs in the container",
    ("launcher_08_pods_processes_bwrap.py", "configure_user_maps"): "Bubblewrap's user maps: the Linux backend only",
    ("services.py", "check_userns"): "this host's engine only: podman machine's is asked through Podman before",
    ("services.py", "folder_value"): "a path in the container, compared as text",
    ("ssh_key_agent.py", "bwrap_argv"): "an argument of bwrap (the Linux backend)",
}


def uses(path):
    """[(function, what, line, guarded)] of the Linux-only names and /proc paths the module PATH uses."""
    text = path.read_text()
    tree, lines = ast.parse(text), text.splitlines()
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    found = []

    def report(node, what):
        chain, at = [], node
        while at in parents:
            at = parents[at]
            if isinstance(at, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                chain.append(at)
        function = next((item for item in chain if not isinstance(item, ast.ClassDef)), None)
        source = "\n".join(lines[function.lineno - 1:function.end_lineno]) if function else ""
        guarded = bool(ASKS_FIRST.search(source))
        if what == "/proc":  # (a module's constant is a default handed on; a read fails with an OSError)
            guarded = guarded or function is None or bool(PROC_READ_SAFE.search(source))
        found.append((".".join(item.name for item in reversed(chain)) or "<module>", what, node.lineno, guarded))

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            module, name = node.value.id, node.attr
            if name in LINUX_ONLY.get(module, ()) or (module == "os" and LINUX_ONLY_PREFIX.match(name)):
                report(node, f"{module}.{name}")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and re.match(r"/proc(/|$)", node.value):
            if not isinstance(parents.get(node), ast.Expr):  # (not a docstring)
                report(node, "/proc")
        elif isinstance(node, ast.JoinedStr) and node.values and isinstance(node.values[0], ast.Constant) \
                and str(node.values[0].value).startswith("/proc/"):
            report(node, "/proc")
    return found


def host_modules():
    return [path for path in sorted(SANDBOX.glob("*.py")) if not IN_SANDBOX.match(path.name)]


def test_host_side_code_names_nothing_only_linux_has_without_a_guard():
    problems = []
    for path in host_modules():
        for function, what, line, guarded in uses(path):
            if not guarded and (path.name, function) not in REVIEWED:
                problems.append(f"sandbox/{path.name}:{line} {function}: {what} without a guard (macOS has none: "
                                "procinfo.open_path / procinfo.fd_path, hasattr, sys.platform - or REVIEWED with "
                                "the reason)")
    assert not problems, "\n".join(problems)


def test_the_reviewed_list_names_what_is_there():
    present = {(path.name, function) for path in host_modules() for function, _what, _line, guarded in uses(path)
               if not guarded}
    assert not set(REVIEWED) - present, sorted(set(REVIEWED) - present)


def test_the_scan_finds_what_it_is_for(tmp_path):
    bad = tmp_path / "bad.py"
    bad.write_text("import os, signal\n\n\ndef crash(path):\n    return os.open(path, os.O_PATH | os.O_CLOEXEC)\n\n\n"
                   "def reads(pid):\n    return open(f'/proc/{pid}/stat').read()\n\n\n"
                   "def asked(pid):\n    if hasattr(os, 'pidfd_open'):\n        return os.pidfd_open(pid)\n\n\n"
                   "def soft():\n    try:\n        return open('/proc/uptime').read()\n    except OSError:\n"
                   "        return None\n\n\ndef kill(fd):\n    signal.pidfd_send_signal(fd, 15)\n")
    found = {(function, what): guarded for function, what, _line, guarded in uses(bad)}
    assert found == {("crash", "os.O_PATH"): False, ("reads", "/proc"): False, ("asked", "os.pidfd_open"): True,
                     ("soft", "/proc"): True, ("kill", "signal.pidfd_send_signal"): False}


def load(name):
    spec = importlib.util.spec_from_file_location(f"{name}_for_portability", SANDBOX / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def no_o_path(monkeypatch):
    """os as macOS has it: no O_PATH (the modules loaded after this see none)."""
    monkeypatch.delattr(os, "O_PATH")


def test_open_path_without_o_path(no_o_path, tmp_path):
    procinfo = load("procinfo")
    assert procinfo.HAS_O_PATH is False
    (tmp_path / "file").write_text("x")
    for name, kind in (("file", stat.S_ISREG), (".", stat.S_ISDIR)):
        fd = procinfo.open_path(tmp_path / name)
        try:
            assert kind(os.fstat(fd).st_mode)
            assert os.get_inheritable(fd) is False
        finally:
            os.close(fd)
    fd = procinfo.open_path("file", os.O_NOFOLLOW, dir_fd=os.open(tmp_path, os.O_RDONLY))
    os.close(fd)
    os.mkfifo(tmp_path / "fifo")  # (never waited on: non-blocking)
    os.close(procinfo.open_path(tmp_path / "fifo"))
    with pytest.raises(OSError):
        procinfo.open_path(tmp_path / "file", os.O_DIRECTORY)


def test_workspace_opened_without_o_path_and_proc(no_o_path, tmp_path, monkeypatch):
    """R1: what `workspace add` does first, as on a Mac - no O_PATH, the real path from procinfo.fd_path."""
    w = load("workspaces")
    launcher = w.module("agent_sandbox")
    monkeypatch.setattr(launcher, "check_planted", lambda *a, **k: None)
    asked = []
    monkeypatch.setattr(launcher.procinfo(), "fd_path", lambda fd: asked.append(fd) or os.readlink(f"/proc/self/fd/{fd}"))
    folder = tmp_path / "proj"
    folder.mkdir()
    fd, real, identity, kind = w.opened(str(folder))
    os.close(fd)
    assert (real, kind, asked) == (folder.resolve(), "dir", [fd]) and identity == [folder.stat().st_dev, folder.stat().st_ino]
    (tmp_path / "f.txt").write_text("x")
    fd, real, _identity, kind = w.opened(str(tmp_path / "f.txt"))
    os.close(fd)
    assert kind == "file"
    os.mkfifo(tmp_path / "fifo")
    with pytest.raises(ValueError, match="a FIFO"):
        w.opened(str(tmp_path / "fifo"))
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(str(tmp_path / "s.sock"))
    try:
        # macOS refuses to open a socket at all (EOPNOTSUPP): said as the same refusal
        real_open = os.open
        monkeypatch.setattr(os, "open", lambda path, *a, **k: (_ for _ in ()).throw(OSError(102, "Operation not "
                            "supported on socket")) if str(path).endswith("s.sock") else real_open(path, *a, **k))
        with pytest.raises(ValueError, match="a socket"):
            w.opened(str(tmp_path / "s.sock"))
    finally:
        listener.close()
    with pytest.raises(ValueError, match="no such directory or file"):
        w.opened(str(tmp_path / "missing"))


def test_workspace_add_on_a_mac_answers_with_the_restart(tmp_path, monkeypatch, capsys):
    """R1: a running sandbox in podman machine's VM takes no folder live - the answer is the restart, structured
    (code restart with the words of `resume NAME --restart --workspace DIR`), as a toolchain's is."""
    import json
    w = load("workspaces")
    launcher, net = w.module("agent_sandbox"), w.module("net")
    folder = tmp_path / "proj2"
    folder.mkdir()
    record = {"run": "aud3", "backend": "podman", "session": "aud3", "directory": str(tmp_path / "run"),
              "workspace_checks": {"workspaces": [], "trees": [], "held": []}}
    monkeypatch.setattr(launcher, "machine_record", lambda r: True)
    monkeypatch.setattr(launcher, "check_planted", lambda *a, **k: None)
    monkeypatch.setattr(net, "running", lambda: [record])
    monkeypatch.setattr(net, "choose", lambda runs, run, command=None: record)
    monkeypatch.setattr(w, "session_of", lambda r: "aud3")
    lines = []
    assert w.main(["add", "aud3", str(folder), "--json"], out=lines.append) == 1
    answer = json.loads(lines[-1])
    assert answer["code"] == "restart"
    assert answer["restart"] == ["resume", "aud3", "--restart", "--workspace", str(folder.resolve())]
    assert "podman machine" in capsys.readouterr().err
    # on a terminal: asked once, the restart run right here
    ran = []
    fixes = w.module("fixes")
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: "y")
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal: ran.append(command) or (0, ""))
    assert w.main(["add", "aud3", str(folder)], out=lines.append) == 0
    assert ran == [["sandbox-ai", "resume", "aud3", "--restart", "--workspace", str(folder.resolve())]]


def test_relay_listening_without_o_path(no_o_path, tmp_path):
    sessions = load("sessions")
    path = tmp_path / "relay.sock"
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(str(path))
    listener.listen(1)
    try:
        assert sessions.relay_listening(str(path)) is True
    finally:
        listener.close()
    assert sessions.relay_listening(str(path)) is False
    assert sessions.relay_listening(str(tmp_path / "none")) is False
