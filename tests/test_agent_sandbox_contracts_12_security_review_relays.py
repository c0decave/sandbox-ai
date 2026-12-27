"""Split out of test_agent_sandbox_contracts.py: test_agent_sandbox_contracts_12_security_review_relays."""
import argparse  # noqa: F401
import contextlib  # noqa: F401
import ctypes  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pytest  # noqa: F401
import socket  # noqa: F401
import stat  # noqa: F401
import struct  # noqa: F401
import threading  # noqa: F401
import types  # noqa: F401
from pathlib import Path  # noqa: F401
from types import SimpleNamespace  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    ROOT, isolated_host, one_claude_account, rt, s, scenario,
)


# --- security review A (0.1.127): the relays' sockets, the terminal filter, "once", the login's listener, untrusted -
# (the journeys are in tests/test_security_review_*.py; here each function's three scenarios)

def test_relay_listener(scenario, tmp_path):
    if scenario == "happy":  # a path: bound here
        server = rt.relay_listener(str(tmp_path / "r.sock"))
        assert stat.S_ISSOCK((tmp_path / "r.sock").stat().st_mode)
        server.close()
    elif scenario == "sad":  # a descriptor that is no socket
        read_end, write_end = os.pipe()
        try:
            with pytest.raises(OSError, match="is no socket"):
                rt.relay_listener(f"fd:{read_end}")
        finally:
            os.close(read_end)
            os.close(write_end)
    else:  # fd:N: the listener the guard inherited, never a command's
        made = socket.socket(socket.AF_UNIX)
        made.bind(str(tmp_path / "h.sock"))
        made.listen(1)
        fd = os.dup(made.fileno())
        os.set_inheritable(fd, True)
        made.close()
        server = rt.relay_listener(f"fd:{fd}")
        assert server.fileno() == fd and not os.get_inheritable(fd)
        server.close()


def test_take_relays(scenario, tmp_path):
    # The targets: numbers this test holds itself (os.devnull, replaced by the listeners), never fixed ones. 230-233
    # were free in a short run; in one process after other files (sockets and threads of earlier tests still open)
    # such a number could be another object's descriptor, which dup2 closed under it, or one a thread of theirs was
    # just being given (dup2's EBUSY: the flake of 2026-11-22). The guard itself takes 3 and 4 before anything runs.
    (tmp_path / "tmux").mkdir()
    held = [os.open(os.devnull, os.O_RDONLY) for _ in range(2)]
    if scenario == "sad":  # nobody hands them over
        try:
            with pytest.raises(OSError):
                rt.take_relays(tmp_path / "tmux" / "relay" / "guard.sock", timeout=1, targets=tuple(held))
        finally:
            for fd in held:
                os.close(fd)
        return
    relays = rt.SealedRelays(tmp_path / "tmux" / "relay", sandboxed=False)
    thread = threading.Thread(target=relays.serve, kwargs={"timeout": 10}, daemon=True)
    thread.start()
    targets = tuple(held) if scenario == "happy" else tuple(reversed(held))  # (edge: in another order)
    try:
        fds = rt.take_relays(tmp_path / "tmux" / "relay" / "guard.sock", timeout=10, targets=targets)
        thread.join(10)
        assert fds == targets and all(stat.S_ISSOCK(os.fstat(fd).st_mode) and os.get_inheritable(fd) for fd in fds)
        assert sorted(p.name for p in (tmp_path / "tmux" / "relay").iterdir()) == ["attach.sock", "shell.sock"]
    finally:
        for fd in held:
            with contextlib.suppress(OSError):
                os.close(fd)


def test_take_relays_leaves_the_descriptors_of_earlier_tests_alone(tmp_path):
    """In one long process the descriptors of earlier tests (their sockets, still open) sit at any number: the
    contract above must never put a listener over one of them (it took 230-233 whatever held them)."""
    theirs = {}
    for number in (230, 231, 232, 233):
        with contextlib.suppress(OSError):
            os.fstat(number)
            continue  # (held already: not ours to test with)
        with open(os.devnull, "rb") as stream:
            os.dup2(stream.fileno(), number)
        theirs[number] = os.fstat(number)
    try:
        for scenario in ("happy", "sad", "edge"):
            path = tmp_path / scenario
            path.mkdir()
            test_take_relays(scenario, path)
        for number, before in theirs.items():
            after = os.fstat(number)  # (OSError: closed under its owner)
            assert stat.S_ISCHR(after.st_mode) and (after.st_dev, after.st_ino) == (before.st_dev, before.st_ino)
    finally:
        for number in theirs:
            with contextlib.suppress(OSError):
                os.close(number)


def test_terminal_filter(scenario):
    master, slave = os.openpty()
    try:
        if scenario == "happy":
            assert rt.terminal_filter(slave, {}).strict is False
        elif scenario == "sad":  # no terminal, or switched off: the bytes as they are
            assert rt.terminal_filter(-1, {}) is None and rt.terminal_filter(slave, {rt.TERMINAL_FILTER_ENV: "off"}) is None
        else:  # strict, and a mistyped choice counts as strict
            assert rt.terminal_filter(slave, {rt.TERMINAL_FILTER_ENV: "strict"}).strict is True
            assert rt.terminal_filter(slave, {rt.TERMINAL_FILTER_ENV: "onn"}).strict is True
    finally:
        os.close(master)
        os.close(slave)


def test_filter_note(scenario):
    screen = rt.TerminalFilter()
    if scenario == "happy":
        screen.feed(b"\x1b]52;c;?\x07")
        assert "clipboard's text 1 time (OSC 52)" in rt.filter_note([screen])
    elif scenario == "sad":  # other things dropped: no note
        screen.feed(b"\x1b]0;title\x07")
        assert rt.filter_note([screen]) is None
    else:  # no filter at all (a pipe), several filters
        other = rt.TerminalFilter()
        other.feed(b"\x1b]52;c;?\x07" * 2)
        screen.feed(b"\x1b]52;p;?\x07")
        assert rt.filter_note([None]) is None and "3 times" in rt.filter_note([None, screen, other])


def test_once_allowed(scenario):
    allow, once = {"once": [["198.51.100.9", 443]]}, {"decision": "allow", "scope": "once"}
    if scenario == "happy":
        assert rt.once_allowed(once, allow, "198.51.100.9", 443)
    elif scenario == "sad":  # not this connection's answer, not this target
        assert not rt.once_allowed({"decision": "allow", "scope": "run"}, allow, "198.51.100.9", 443)
        assert not rt.once_allowed(once, allow, "198.51.100.9", 80) and not rt.once_allowed(None, allow, "x", 1)
    else:  # the kill switch holds
        assert not rt.once_allowed(once, {**allow, "cut": {"modes": ["all"]}}, "198.51.100.9", 443)


class ListenerWho:
    """An Attribution with made-up sockets and their holders."""

    def __init__(self, sockets, owners):
        self._sockets, self._owners = sockets, owners

    def sockets(self):
        return self._sockets

    def scan(self):
        return self._owners

    def process(self, pid):
        return {"pid": pid, "start": 7, "comm": "codex", "exe": "/usr/local/bin/codex"} if pid != 404 else None


def test_oauth_listeners(scenario):
    listening = {"protocol": "tcp", "state": "LISTEN", "local": ("127.0.0.1", 1455), "inode": 11}
    if scenario == "happy":
        found = rt.oauth_listeners(1455, ListenerWho([listening], {11: (12, "5")}))
        assert found == [{"address": "127.0.0.1", "inode": 11, "pid": 12, "start": 7, "comm": "codex",
                          "exe": "/usr/local/bin/codex"}]
    elif scenario == "sad":  # nothing listens there: another port, a connection, another address, UDP
        others = [{**listening, "local": ("127.0.0.1", 1456)}, {**listening, "state": "ESTABLISHED"},
                  {**listening, "local": ("192.0.2.1", 1455)}, {**listening, "protocol": "udp", "state": None}]
        assert rt.oauth_listeners(1455, ListenerWho(others, {})) == []
    else:  # a holder that does not show here (another container of the pod), or that ended
        found = rt.oauth_listeners(1455, ListenerWho([listening, {**listening, "local": ("::", 1455), "inode": 12}],
                                                     {12: (404, "3")}))
        assert [(entry["address"], entry["pid"]) for entry in found] == [("127.0.0.1", None), ("::", None)]


def test_oauth_listener_refusal(scenario):
    one = {"address": "127.0.0.1", "inode": 11, "pid": 5, "start": 100, "comm": "codex"}
    if scenario == "happy":
        assert rt.oauth_listener_refusal([one]) is None and rt.oauth_listener_refusal([one], {"inode": 11}) is None
    elif scenario == "sad":
        two = rt.oauth_listener_refusal([one, {**one, "address": "::1", "inode": 12, "pid": 6, "comm": "python3"}])
        assert "more than one process listens" in two and "python3 (pid 6)" in two
        assert "another socket listens" in rt.oauth_listener_refusal([one], {"inode": 99, "comm": "codex"})
    else:  # nobody listens; one process on both addresses; a pin of no shape
        assert rt.oauth_listener_refusal([]) is None and rt.oauth_listener_refusal([], {"inode": 1}) is None
        assert rt.oauth_listener_refusal([one, {**one, "address": "::1", "inode": 12}]) is None
        assert rt.oauth_listener_refusal([one], {"inode": "11"}) is None


class FakeLandlock:
    """A libc whose Landlock answers as a kernel of ABI (0: none), with or without the Unix-socket right."""

    def __init__(self, abi, unix=False):
        self.abi, self.unix, self.calls = abi, unix, []

    def syscall(self, number, *arguments):
        self.calls.append((number, arguments))
        if number == rt.LANDLOCK_CREATE_RULESET and arguments[-1] == 1:
            if not self.abi:
                ctypes.set_errno(38)
                return -1
            return self.abi
        if number == rt.LANDLOCK_CREATE_RULESET:
            handled = struct.unpack("QQQ", arguments[0].value.ljust(24, b"\0")[:24])[0]
            if handled & rt.LL_FS_RESOLVE_UNIX and not self.unix:
                ctypes.set_errno(22)
                return -1
            return os.open(os.devnull, os.O_RDONLY)
        return 0

    def prctl(self, *arguments):
        self.calls.append(("prctl", arguments))
        return 0


def test_landlock_supported(scenario):
    if scenario == "happy":
        found = rt.landlock_supported(FakeLandlock(10, unix=True))
        assert found["abi"] == 10 and found["unix"] and found["fs"] & rt.LL_FS_RESOLVE_UNIX and found["scope"] == 3
    elif scenario == "sad":
        with pytest.raises(OSError, match="no Landlock"):
            rt.landlock_supported(FakeLandlock(0))
    else:  # an older kernel: the first rights only, no scope, no Unix-socket right (never asked before ABI 6)
        old = rt.landlock_supported(FakeLandlock(1))
        assert old == {"abi": 1, "fs": rt.LL_FS_V1, "unix": False, "scope": 0}
        six = rt.landlock_supported(FakeLandlock(6))
        assert six["scope"] == 3 and not six["unix"] and six["fs"] & rt.LL_FS_IOCTL_DEV


def test_untrusted_protected(scenario):
    if scenario == "happy":
        assert {"/root/.codex", "/root/.claude", "/root/.ssh", "/sandbox"} <= rt.untrusted_protected("/root")
    elif scenario == "sad":  # no HOME given: the sandbox's
        assert "/root/.codex" in rt.untrusted_protected("") and "/root/.codex" in rt.untrusted_protected(None)
    else:
        assert "/home/dev/.config/gh" in rt.untrusted_protected("/home/dev/")


def test_untrusted_paths(scenario, tmp_path):
    tmp_path = tmp_path / "root"  # (the fixtures put folders of their own beside it)
    for folder in ("home/.codex", "home/.cache", "usr"):
        (tmp_path / folder).mkdir(parents=True)
    protected = {str(tmp_path / "home" / ".codex")}
    if scenario == "happy":
        assert rt.untrusted_paths(protected, str(tmp_path)) == ([str(tmp_path / "home" / ".cache"),
                                                                  str(tmp_path / "usr")], {})
    elif scenario == "sad":  # a crowded folder on the way: bounded, the rest left out (no access), the way still taken
        (tmp_path / "home" / "zz").touch()
        named, cut = rt.untrusted_paths(protected | {str(tmp_path / "usr" / "x")}, str(tmp_path), limit=1)
        assert named == [str(tmp_path / "home" / ".cache")] and cut == {str(tmp_path / "home"): 1}
    else:  # a link is never named, wherever it points
        (tmp_path / "home" / "link").symlink_to(tmp_path / "home" / ".codex")
        assert str(tmp_path / "home" / "link") not in rt.untrusted_paths(protected, str(tmp_path))[0]


def test_untrusted_environment(scenario):
    environ = {"PLAIN": "1", "GH_TOKEN": "t", "TMUX": "x", "DATABASE_URL": "d"}
    if scenario == "happy":
        assert rt.untrusted_environment(environ) == {"PLAIN": "1", "DATABASE_URL": "d"}
    elif scenario == "sad":  # the launcher's secret names, whatever they are called
        assert rt.untrusted_environment(environ, secret_names=("DATABASE_URL",)) == {"PLAIN": "1"}
    else:
        assert rt.untrusted_environment(environ, keep=("GH_TOKEN",)) == {"PLAIN": "1", "GH_TOKEN": "t",
                                                                        "DATABASE_URL": "d"}


def test_landlock_restrict(scenario, tmp_path):
    support = {"abi": 10, "fs": rt.LL_FS_V1 | rt.LL_FS_REFER | rt.LL_FS_TRUNCATE, "unix": False, "scope": 3}
    (tmp_path / "file").write_text("x")
    libc = FakeLandlock(10)
    if scenario == "sad":  # the kernel refuses the last step: an error, nothing may run as if confined
        libc.syscall = lambda number, *a: -1 if number == rt.LANDLOCK_RESTRICT_SELF else FakeLandlock.syscall(
            libc, number, *a)
        with pytest.raises(OSError, match="Landlock"):
            rt.landlock_restrict([str(tmp_path)], [], support, libc)
        return
    rt.landlock_restrict([str(tmp_path), str(tmp_path / "file"), str(tmp_path / "gone")], [str(tmp_path)], support,
                         libc)
    rules = [struct.unpack("=Qi", a[2].value.ljust(12, b"\0")[:12])[0] for number, a in libc.calls
             if number == rt.LANDLOCK_ADD_RULE]
    if scenario == "happy":  # no_new_privs, then restricted
        assert ("prctl", (38, 1, 0, 0, 0)) in libc.calls and libc.calls[-1][0] == rt.LANDLOCK_RESTRICT_SELF
        assert len(rules) == 3  # (a path that is gone gets no rule)
    else:  # a folder to read, a file to read (a file's rights only), a folder to write
        reading = rt.LL_FS_EXECUTE | rt.LL_FS_READ_FILE | rt.LL_FS_READ_DIR
        assert rules == [reading, rt.LL_FS_EXECUTE | rt.LL_FS_READ_FILE, support["fs"]]


def test_untrusted_plan(scenario, untrusted_place):
    home = untrusted_place / "home"  # (outside /tmp, as /root is: a HOME below /tmp is refused, conftest.py)
    (home / ".codex").mkdir(parents=True)
    if scenario == "happy":
        read, write, cut = rt.untrusted_plan(str(home))
        assert "/tmp" in write and "/usr" in read and str(home / ".codex") not in read and isinstance(cut, dict)
    elif scenario == "sad":
        for path in (str(home / ".codex"), str(home), "/"):
            with pytest.raises(ValueError, match="gets no access to"):
                rt.untrusted_plan(str(home), [path])
    else:
        (untrusted_place / "out").mkdir()
        assert str(untrusted_place / "out") in rt.untrusted_plan(str(home), [str(untrusted_place / "out")])[1]


def test_untrusted_cut_note(scenario):
    if scenario == "happy":
        said = rt.untrusted_cut_note({"/root": 12})
        assert "12 in /root" in said and "not readable for the command" in said
    elif scenario == "sad":  # nothing left out: nothing to say
        assert rt.untrusted_cut_note({}) is None
    else:  # more than was read; many folders, a name with control characters
        said = rt.untrusted_cut_note({f"/d{index}": -1 for index in range(7)} | {"/x\x1b[2J": 3})
        assert "more than" in said and said.endswith(" ...") and "\x1b" not in said


def test_untrusted_note(scenario):
    if scenario == "happy":
        assert rt.untrusted_note({"abi": 10, "unix": True, "scope": 3}) is None
    elif scenario == "sad":
        said = rt.untrusted_note({"abi": 2, "unix": False, "scope": 0})
        assert "ABI 2" in said and "tmux" in said and "signals" in said
    else:
        assert "signals" not in rt.untrusted_note({"abi": 7, "unix": False, "scope": 3})


def test_oauth_listeners_changed(scenario):
    """R5: the listening sockets looked at again once connected must be those looked at before."""
    one = {"address": "127.0.0.1", "inode": 11, "pid": 5, "start": 100, "comm": "codex"}
    if scenario == "happy":
        assert rt.oauth_listeners_changed([one], [dict(one)]) is None
    elif scenario == "sad":  # another socket took the port: said, and why
        said = rt.oauth_listeners_changed([one], [{**one, "inode": 12, "pid": 6}])
        assert "changed while the supervisor connected" in said and "Start the login again" in said
        assert "changed" in rt.oauth_listeners_changed([one], [])  # (none listens any more)
    else:  # the same socket, but not the one the host kept: the pinned rule still holds
        assert "another socket listens" in rt.oauth_listeners_changed([one], [dict(one)], {"inode": 99, "comm": "x"})
        assert rt.oauth_listeners_changed([], []) is None


def test_peer_process(scenario):
    """The process id of the peer of a Unix socket (SO_PEERCRED): the proxy's pre-check limits each process."""
    import socket as sockets
    if scenario == "happy":
        a, b = sockets.socketpair()
        assert rt.peer_process(a) == os.getpid() and rt.peer_process(b) == os.getpid()
    elif scenario == "sad":  # a socket that cannot say (closed, or no such option): None, never an error
        a, b = sockets.socketpair()
        a.close()
        assert rt.peer_process(a) is None
        assert rt.peer_process(object()) is None
    else:  # a process of another PID namespace shows as 0: unknown
        class Other:
            def getsockopt(self, *args):
                import struct
                return struct.pack("3i", 0, 0, 0)
        assert rt.peer_process(Other()) is None


def test_untrusted_process_isolation(scenario, tmp_path):
    """After the restriction: which of the processes outside it (the parent, the sandbox's first) the command can still
    read the environment of - what Landlock's ptrace scope must keep it from (security check 2026-12-13, X1)."""
    def refuse(path, flags):
        raise PermissionError(13, "Permission denied", path)
    if scenario == "happy":  # every one is refused: nothing readable
        assert rt.untrusted_process_isolation(pids=(5, 1), opener=refuse) == []
    elif scenario == "sad":  # one opens: named, and closed again
        closed = []
        opened = lambda path, flags: 7 if "/5/" in path else refuse(path, flags)  # noqa: E731
        assert rt.untrusted_process_isolation(pids=(5, 1), opener=opened, closer=closed.append) == [5]
        assert closed == [7]
    else:  # a process that is gone or not there: no finding; the parent and pid 1 are asked by default
        gone = lambda path, flags: (_ for _ in ()).throw(FileNotFoundError(2, "gone"))  # noqa: E731
        assert rt.untrusted_process_isolation(pids=(5,), opener=gone) == []
        asked = []
        rt.untrusted_process_isolation(opener=lambda path, flags: asked.append(path) or refuse(path, flags))
        assert asked == [f"/proc/{os.getppid()}/environ", "/proc/1/environ"] or asked == ["/proc/1/environ"]


def test_untrusted(scenario, tmp_path, untrusted_place, monkeypatch, capsys):
    home = untrusted_place / "home"
    (home / ".codex").mkdir(parents=True)
    executed = []
    monkeypatch.setattr(rt, "landlock_supported", lambda libc=None: {"abi": 10, "fs": 0, "unix": True, "scope": 3})
    monkeypatch.setattr(rt, "landlock_restrict", lambda read, write, support=None: executed.append("confined"))
    monkeypatch.setattr(rt, "untrusted_process_isolation", lambda *a, **k: [])  # (nothing is confined in this test)
    environ = {"HOME": str(home), "GH_TOKEN": "t", "PLAIN": "1"}
    if scenario == "happy":  # confined first, then the command, without the secrets
        status = rt.untrusted(["--", "make", "check"], environ=environ, config=tmp_path / "none",
                              execute=lambda program, argv, env: executed.append((program, argv, env)))
        assert status == 0 and executed == ["confined", ("make", ["make", "check"], {"HOME": str(home), "PLAIN": "1"})]
    elif scenario == "sad":  # cannot be confined: not run
        monkeypatch.setattr(rt, "landlock_restrict", lambda *a, **k: (_ for _ in ()).throw(OSError(1, "refused")))
        assert rt.untrusted(["true"], environ=environ, execute=lambda *a: executed.append(a)) == 126
        assert executed == [] and "not run - the command cannot be confined" in capsys.readouterr().err
        assert rt.untrusted([], environ=environ) == 2 and rt.untrusted(["--nope", "x"], environ=environ) == 2
    else:  # --check, --env, the launcher's secret names, a command that is not there
        (tmp_path / "config.json").write_text(json.dumps({"secret_names": ["PLAIN"]}))
        assert rt.untrusted(["--check"], environ=environ, config=tmp_path / "config.json") == 0
        said = json.loads(capsys.readouterr().out)
        assert said["environment_dropped"] == ["GH_TOKEN", "PLAIN"] and str(home / ".codex") in said["protected"]

        def missing(program, argv, env):
            executed.append(env)
            raise FileNotFoundError(2, "No such file or directory")
        assert rt.untrusted(["--env", "GH_TOKEN", "no-such"], environ=environ, execute=missing,
                            config=tmp_path / "config.json") == 127
        assert executed[-1] == {"HOME": str(home), "GH_TOKEN": "t"}


def test_untrusted_is_not_run_where_the_kernel_leaves_the_agents_processes_readable(tmp_path, untrusted_place,
                                                                                    monkeypatch, capsys):
    """X1: the confinement of other processes rests on the kernel's Landlock ptrace scope; where the command could read
    the environment of the parent after the restriction, it is refused (126, never run unconfined) and the line says so."""
    home = untrusted_place / "home"
    home.mkdir(parents=True)
    executed = []
    monkeypatch.setattr(rt, "landlock_supported", lambda libc=None: {"abi": 10, "fs": 0, "unix": True, "scope": 3})
    monkeypatch.setattr(rt, "landlock_restrict", lambda read, write, support=None: executed.append("confined"))
    monkeypatch.setattr(rt, "untrusted_process_isolation", lambda *a, **k: [4242])
    status = rt.untrusted(["true"], environ={"HOME": str(home)}, config=tmp_path / "none",
                          execute=lambda *a: executed.append(a))
    said = capsys.readouterr().err
    assert status == 126 and executed == ["confined"]
    assert "not run - the command cannot be confined" in said and "4242" in said and "environment" in said


def test_oauth_who(scenario, monkeypatch):
    monkeypatch.setattr(rt, "_oauth_who", None)
    first = rt.oauth_who()
    if scenario == "happy":
        assert isinstance(first, rt.Attribution)
    elif scenario == "sad":  # made once: a second call registers nothing more with the memory guard
        assert rt.oauth_who() is first
    else:  # and it is what a lookup without one uses
        assert rt.oauth_listeners(1) == [] and rt.oauth_who() is first


def test_load_lint_module(scenario):
    module = s.load_lint_module()
    if scenario == "happy":
        assert module.check_text("x\u200by")[0]["rule"] == "invisible"
    elif scenario == "sad":
        assert module.check_text("plain text, nothing hidden") == []
    else:
        assert module is s.load_lint_module()  # loaded once


def test_check_instruction_files(scenario, tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    a = s.parse_args(["claude", "--workspace", str(ws)])
    said, reported = [], []
    report = lambda *args, **kwargs: reported.append((args, kwargs))  # noqa: E731
    if scenario == "happy":  # a zero-width space in AGENTS.md: said and recorded, nothing changed
        (ws / "AGENTS.md").write_text("Use tabs.\u200b\n")
        found = s.check_instruction_files(a, report, said.append)
        assert [item["rule"] for _, item in found] == ["invisible"]
        assert "AGENTS.md:1 [invisible]" in "\n".join(said) and reported[0][0][0] == "hidden-text"
        assert (ws / "AGENTS.md").read_text() == "Use tabs.\u200b\n"
    elif scenario == "sad":  # nothing to find: nothing said
        (ws / "AGENTS.md").write_text("Use tabs.\n")
        assert s.check_instruction_files(a, report, said.append) == [] and said == [] and reported == []
    else:  # a probe reads no instruction files
        (ws / "AGENTS.md").write_text("Use tabs.\u200b\n")
        a.probe = True
        assert s.check_instruction_files(a, report, said.append) == [] and said == []


def test_load_mcp_pins_module(scenario):
    module = s.load_mcp_pins_module()
    if scenario == "happy":
        assert module.project_key("/home/me/app").startswith("app-")
    elif scenario == "sad":
        with pytest.raises(ValueError):
            module.check_server("../x")
    else:
        assert module is s.load_mcp_pins_module()  # loaded once


def test_mcp_tools_pin(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    ws = tmp_path / "ws"
    ws.mkdir()
    a = s.parse_args(["claude", "--workspace", str(ws)])
    if scenario == "happy":  # a pin of the project: its digests and definitions, the checker's path in the sandbox
        s.load_mcp_pins_module().save(ws, "files", {"read": {"digest": "b" * 64, "definition": "{}"}}, "first use")
        pin = s.mcp_tools_pin(a, "files")
        assert pin == {"pins": {"read": "b" * 64}, "definitions": {"read": "{}"},
                       "lint": s.load_lint_module().pattern_data()}
    elif scenario == "sad":  # none yet: None (the run's first list is pinned after it)
        assert s.mcp_tools_pin(a, "files")["pins"] is None
    else:  # a name no pin can have: none, never a failed start
        assert s.mcp_tools_pin(a, "../files")["pins"] is None


def test_load_mcp_budget_module(scenario):
    module = s.load_mcp_budget_module()
    if scenario == "happy":
        assert hasattr(module, "start_report") and hasattr(module, "warning_lines")
    elif scenario == "sad":
        assert module.start_report("gemma-4-12b-it", [], None, {}, None) is None  # no profiles: nothing counted
    else:
        assert module is s.load_mcp_budget_module()  # loaded once


def test_mcp_tool_budget(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    ws = tmp_path / "ws"
    ws.mkdir()
    a = s.parse_args(["claude", "--workspace", str(ws)])
    a.workspaces = [str(ws)]
    if scenario == "happy":  # an --llm start of a small model with two catalog servers: counted from the catalog
        a.llm, a.mcp = "studio:gemma-4-12b-it", ["memory", "tasks"]
        fake = SimpleNamespace(selection=lambda args: ({"name": "studio"}, "gemma-4-12b-it"),
                               profile_table=lambda: json.loads((ROOT / "sandbox/model_profiles.json").read_text()))
        monkeypatch.setattr(s, "load_llm_module", lambda: fake)
        image = "ghcr.io/x/y@sha256:" + "a" * 64
        (tmp_path / "config/sandbox-ai").mkdir(parents=True)
        (tmp_path / "config/sandbox-ai/mcp.json").write_text(json.dumps({
            "memory": {"image": image, "network": "none", "source": "mcp:memory"},
            "tasks": {"image": image, "network": "none", "source": "mcp:tasks"}}))
        found = s.mcp_tool_budget(a)
        assert (found["endpoint"], found["tools"], found["budget"], found["over"]) == ("studio", 19, 10, True)
        assert found["drop"] == ["tasks"]
    elif scenario == "sad":  # no --llm: the agent's own provider, nothing counted
        assert s.mcp_tool_budget(a) is None
    else:  # the endpoint cannot be read: no count, never a failed start
        a.llm, a.mcp = "gone:model", ["memory"]
        monkeypatch.setattr(s, "load_llm_module", lambda: SimpleNamespace(
            selection=lambda args: (_ for _ in ()).throw(ValueError("no such LLM endpoint"))))
        assert s.mcp_tool_budget(a) is None


def test_pin_mcp_tools_after_run(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    ws, control = tmp_path / "ws", tmp_path / "control"
    ws.mkdir()
    control.mkdir()
    a = s.parse_args(["claude", "--workspace", str(ws)])
    a.control_dir = control
    said = []
    if scenario == "happy":  # the relay's first list: pinned, and said
        (control / "mcp-tools.jsonl").write_text(json.dumps({"server": "files", "state": "first", "tools": {
            "read": {"digest": "c" * 64, "definition": "{}"}}}) + "\n")
        assert s.pin_mcp_tools_after_run(a, said.append) and "pinned" in said[0]
        assert s.load_mcp_pins_module().load(ws, "files")["tools"]["read"]["digest"] == "c" * 64
    elif scenario == "sad":  # the relay saw nothing: nothing pinned
        assert s.pin_mcp_tools_after_run(a, said.append) == [] and said == []
    else:  # a probe pins nothing
        a.probe = True
        (control / "mcp-tools.jsonl").write_text(json.dumps({"server": "files", "state": "first", "tools": {
            "read": {"digest": "c" * 64, "definition": "{}"}}}) + "\n")
        assert s.pin_mcp_tools_after_run(a, said.append) == []
        assert s.load_mcp_pins_module().load(ws, "files") is None


def test_pin_mcp_tools_after_run_says_what_was_pinned_while_the_run_went_on(tmp_path, monkeypatch):
    """(report V7: mcp_pins.watch pins the first list as it comes; the end of the run says it, once)"""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    ws, control = tmp_path / "ws", tmp_path / "control"
    ws.mkdir()
    control.mkdir()
    a = s.parse_args(["claude", "--workspace", str(ws)])
    a.control_dir = control
    a.live_pin_notes = ["MCP server files: its 1 tool definition(s) pinned for this project"]
    said = []
    assert s.pin_mcp_tools_after_run(a, said.append) == a.live_pin_notes and said == a.live_pin_notes


def test_builtin_ruleset_names(scenario, monkeypatch, tmp_path):
    if scenario == "happy":
        assert {"destructive", "github-persistence", "mcp-no-credentials", "secret-files"} <= \
            set(s.builtin_ruleset_names())
    elif scenario == "sad":  # an installation without the folder: none
        monkeypatch.setattr(s, "BUILTIN_RULESETS", tmp_path / "missing")
        assert s.builtin_ruleset_names() == []
    else:  # only JSON files count
        (tmp_path / "notes.txt").write_text("x")
        (tmp_path / "one.json").write_text("{}")
        monkeypatch.setattr(s, "BUILTIN_RULESETS", tmp_path)
        assert s.builtin_ruleset_names() == ["one"]


def test_rules_file(scenario, tmp_path):
    if scenario == "happy":
        assert s.rules_file("builtin:destructive") == s.BUILTIN_RULESETS / "destructive.json"
    elif scenario == "sad":
        with pytest.raises(argparse.ArgumentTypeError, match="no built-in ruleset"):
            s.rules_file("builtin:nope")
    else:  # anything else is the path given, also one that merely contains the word
        assert s.rules_file(str(tmp_path / "builtin:x.json")) == tmp_path / "builtin:x.json"


def test_ruleset_label(scenario, tmp_path):
    if scenario == "happy":
        assert s.ruleset_label(s.BUILTIN_RULESETS / "secret-files.json") == "builtin:secret-files"
    elif scenario == "sad":
        assert s.ruleset_label(tmp_path / "mine.json") == "--rules mine.json"
    else:  # a copy of a built-in elsewhere is yours
        assert s.ruleset_label(tmp_path / "secret-files.json") == "--rules secret-files.json"


def test_audit_mode(scenario):
    if scenario == "happy":
        assert s.audit_mode({"mode": "audit"}) == {"mode": "audit"}
    elif scenario == "sad":
        assert s.audit_mode({"mode": "enforce"}) == {}
    else:
        assert s.audit_mode({}) == {}


def test_load_workspace_review_module(scenario):
    module = s.load_workspace_review_module()
    if scenario == "happy":
        assert ".git/hooks" in module.WATCHED_TREES and "package.json" in module.WATCHED
    elif scenario == "sad":
        assert module.compare({}) == []
    else:
        assert module is s.load_workspace_review_module()  # loaded once


def test_record_workspace_review(scenario, tmp_path):
    ws = tmp_path / "ws"
    (ws / ".git/hooks").mkdir(parents=True)
    (ws / ".git/hooks/pre-push").write_text("#!/bin/sh\n")
    a = s.parse_args(["claude", "--workspace", str(ws)])
    if scenario == "happy":
        a.run_id = "claude-5e6f7a8b"
        manifest = s.record_workspace_review(a)
        assert ".git/hooks/pre-push" in manifest[str(ws.resolve())]
        # kept for a restart of the agent while it runs (security review 2026-12-21, G-02)
        kept = s.load_workspace_review_module().start_path("claude-5e6f7a8b")
        assert json.loads(kept.read_text()) == manifest and kept.stat().st_mode & 0o777 == 0o600
    elif scenario == "sad":  # a probe: nothing recorded
        a.probe = True
        assert s.record_workspace_review(a) is None
    else:  # an ordinary file is not recorded
        (ws / "main.py").write_text("x\n")
        assert "main.py" not in s.record_workspace_review(a)[str(ws.resolve())]


def test_review_workspaces_after_run(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "package.json").write_text('{"scripts": {}}\n')
    a = s.parse_args(["claude", "--workspace", str(ws)])
    a.log_dir, a.run_id = tmp_path / "logs", "claude-1a2b3c4d"
    a.log_dir.mkdir()
    manifest = s.record_workspace_review(a)
    said, reported = [], []
    report = lambda *args, **kwargs: reported.append((args, kwargs))  # noqa: E731
    if scenario == "happy":  # a script added: said with its diff, recorded, saved for workspace review
        (ws / "package.json").write_text('{"scripts": {"postinstall": "node x.js"}}\n')
        changes = s.review_workspaces_after_run(a, manifest, report, said.append)
        assert [c["path"] for c in changes] == ["package.json"] and reported[0][0][0] == "workspace-review"
        assert any("postinstall" in line for line in said)
        assert (a.log_dir / "workspace-review.jsonl").is_file()
        # the before-state for Restore: in sandbox-ai's state folder, outside the log folder the sandbox writes
        stored = s.load_workspace_review_module().store_path(a.log_dir, "claude-1a2b3c4d")
        assert stored.is_file() and str(stored).startswith(str(tmp_path / "state"))
        assert '"scripts": {}' in json.loads(stored.read_text())["reviews"][0]["changes"][0]["before"]["text"]
    elif scenario == "sad":  # nothing changed: nothing said; the start's record for a restart's check is dropped
        start = s.load_workspace_review_module().start_path("claude-1a2b3c4d")
        assert start.is_file()  # (kept by record_workspace_review for kits_live.restart_agent: G-02)
        assert s.review_workspaces_after_run(a, manifest, report, said.append) == [] and said == [] and not reported
        assert not start.exists()
    else:  # no manifest (a probe): nothing to compare
        assert s.review_workspaces_after_run(a, None, report, said.append) == []


def test_load_hide_module(scenario):
    module = s.load_hide_module()
    if scenario == "happy":
        assert ".env" in module.SUGGESTED
    elif scenario == "sad":
        with pytest.raises(ValueError):
            module.check_glob("../x")
    else:
        assert module is s.load_hide_module()  # loaded once


def test_hide_glob(scenario):
    if scenario == "happy":
        assert s.hide_glob(".env.*") == ".env.*"
    elif scenario == "sad":
        with pytest.raises(argparse.ArgumentTypeError, match="relative to a workspace"):
            s.hide_glob("/etc/shadow")
    else:  # everything at once is refused: name the files
        with pytest.raises(argparse.ArgumentTypeError, match="everything"):
            s.hide_glob("**")


def test_plan_hidden(scenario, tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / ".env").write_text("x\n")
    session = tmp_path / "session"
    session.mkdir()
    said = []
    if scenario == "happy":  # a match: said, and the empty file made in the session folder
        a = s.parse_args(["claude", "--workspace", str(ws), "--hide", ".env"])
        assert [item["sandbox"] for item in s.plan_hidden(a, session, said.append)["hidden"]] == ["/work/.env"]
        assert (session / s.HIDDEN_DIR / "file").read_bytes() == b"" and "/work/.env" in said[0]
    elif scenario == "sad":  # no --hide: nothing
        a = s.parse_args(["claude", "--workspace", str(ws)])
        assert s.plan_hidden(a, session, said.append) == {"hidden": [], "notes": []} and said == []
    else:  # nothing matches: said so
        a = s.parse_args(["claude", "--workspace", str(ws), "--hide", "*.pem"])
        assert s.plan_hidden(a, session, said.append)["hidden"] == [] and "nothing matches" in said[0]


def test_hidden_mounts(scenario, tmp_path):
    a = s.parse_args(["claude"])
    if scenario == "happy":
        a.hide_plan = {"hidden": [{"sandbox": "/work/.env", "kind": "file"}, {"sandbox": "/work/keys", "kind": "dir"}],
                       "notes": []}
        assert s.hidden_mounts(a, tmp_path) == [(tmp_path / "hidden/file", "/work/.env", "ro"),
                                                (tmp_path / "hidden/dir", "/work/keys", "ro")]
    elif scenario == "sad":  # no plan: no mounts
        assert s.hidden_mounts(a, tmp_path) == []
    else:
        a.hide_plan = {"hidden": [], "notes": ["x"]}
        assert s.hidden_mounts(a, tmp_path) == []


GIT_LOGIN_ENTRY = {"host": "Git.Example.org", "port": 443, "user": "alice", "loopback": False,
                   "token": "ghp_" + "a" * 36}


def test_checked_git_logins(scenario):
    """The Git logins the supervisor hands the proxy during a run (`sandbox-ai git-logins give`): the form of
    proxy.json's "git_tokens", nothing that could break out of a Basic login's header."""
    entry = GIT_LOGIN_ENTRY
    if scenario == "happy":
        assert rt.checked_git_logins([entry, {**entry, "host": "localhost", "port": 3080, "loopback": True}]) == [
            {**entry, "host": "git.example.org"}, {**entry, "host": "localhost", "port": 3080, "loopback": True}]
        assert rt.GIT_LOGIN_TOKEN.pattern == s.GIT_TOKEN and rt.GIT_LOGIN_USER.pattern == s.GIT_TOKEN_USER, \
            "the launcher's forms of a token and a user"
    elif scenario == "sad":
        assert rt.checked_git_logins([{**entry, "token": "a\nb" * 8}, {**entry, "user": "a:b"}, {**entry, "port": True},
                                      {**entry, "host": "evil host"}, {**entry, "loopback": "yes"}, "x"]) == []
    else:
        assert rt.checked_git_logins(None) == []
        assert len(rt.checked_git_logins([entry] * 100)) == rt.GIT_LOGINS_LIMIT
        assert "url" not in rt.checked_git_logins([{**entry, "url": "https://git.example.org"}])[0]


def test_give_git_logins(scenario, tmp_path):
    import os as os_module
    entry = {**GIT_LOGIN_ENTRY, "host": "git.example.org"}
    path = tmp_path / rt.ADDED_GIT_LOGINS
    if scenario == "happy":
        owner = (os_module.getuid(), os_module.getgid())
        assert rt.give_git_logins([entry], path, owner=owner) == [{"host": "git.example.org", "port": 443,
                                                                    "user": "alice"}]
        assert path.stat().st_mode & 0o777 == 0o600 and rt.added_git_logins(path) == [entry]
        rt.give_git_logins([entry], path)  # by default the directory's owner (the proxy's user in a sandbox)
        assert path.stat().st_uid == tmp_path.stat().st_uid
    elif scenario == "sad":
        with pytest.raises(ValueError, match="every login has"):
            rt.give_git_logins([{**entry, "token": "two words"}], path)
        with pytest.raises(ValueError, match="without the connection proxy"):
            rt.give_git_logins([entry], tmp_path / "missing" / "logins.json")
        assert not path.exists()
    else:
        assert rt.give_git_logins([], path, owner=(os_module.getuid(), os_module.getgid())) == []
        assert rt.added_git_logins(path) == []
        with pytest.raises(ValueError, match="at most"):
            rt.give_git_logins([entry] * (rt.GIT_LOGINS_LIMIT + 1), path)


def test_added_git_logins(scenario, tmp_path):
    path = tmp_path / rt.ADDED_GIT_LOGINS
    entry = GIT_LOGIN_ENTRY
    if scenario == "happy":
        path.write_text(json.dumps({"version": 1, "git_logins": [entry]}))
        first = rt.added_git_logins(path)
        assert first == [{**entry, "host": "git.example.org"}]
        assert rt.added_git_logins(path) is first, "read again only when the file changes"
    elif scenario == "sad":
        path.write_text(json.dumps({"git_logins": [{**entry, "token": "a b"}, {**entry, "user": ""}, 7]}))
        assert rt.added_git_logins(path) == []
        path.write_text("{")
        assert rt.added_git_logins(path) == []
    else:
        assert rt.added_git_logins(tmp_path / "none.json") == []
        path.write_text(json.dumps([entry]))  # not an object
        assert rt.added_git_logins(path) == []


# --- the package guard (runtime.PackageGuard, packages.py) ------------------------------------------------------

def test_package_name(scenario):
    if scenario == "happy":
        assert rt.package_name("npm", "Left-Pad") == "left-pad" and rt.package_name("npm", "@Scope/Pkg") == "@scope/pkg"
        assert rt.package_name("pypi", "Zope.Interface__x") == "zope-interface-x"
        assert rt.package_name("crates", "Serde_JSON") == "serde-json"
        assert rt.package_name("go", "github.com/!azure/x") == "github.com/Azure/x"
    elif scenario == "sad":
        for ecosystem, name in (("npm", "a b"), ("npm", ""), ("npm", "a\tb"), ("maven", "x"), ("npm", None),
                                ("npm", "x@1.0"), ("pypi", "@scope/x"), ("npm", "@scope"), ("npm", "a,b"),
                                ("npm", "-x"), ("npm", "../x"), ("npm", "x" * 215)):
            assert rt.package_name(ecosystem, name) is None, (ecosystem, name)
    else:
        assert rt.package_name("npm", "  left-pad ") == "left-pad"  # as typed on a command line
        assert rt.package_name("go", "github.com/x/y") == "github.com/x/y"  # a Go path keeps its case


def test_package_version(scenario):
    if scenario == "happy":
        assert rt.package_version("npm", "1.2.3-beta.1") == "1.2.3-beta.1"
        assert rt.package_version("go", "v1.2.3") == "1.2.3" and rt.package_version("pypi", "1.0RC1") == "1.0rc1"
    elif scenario == "sad":
        for version in ("", "1,2", "1 2", None, 5, "1\n2", "x" * 129):
            assert rt.package_version("npm", version) is None
    else:
        assert rt.package_version("go", "v2.0.0+incompatible") == "2.0.0"
        assert rt.package_version("npm", "v1.0.0") == "v1.0.0"  # only Go writes versions with a v


def test_package_spec(scenario):
    if scenario == "happy":
        assert rt.package_spec("npm:left-pad@1.3.0") == ("npm", "left-pad", "1.3.0")
        assert rt.package_spec("crates:serde") == ("crates", "serde", None)
    elif scenario == "sad":
        for text in ("left-pad", "npm:", "gem:rails", "npm:a b", "npm:x@", None):
            with pytest.raises(ValueError, match="ECOSYSTEM:NAME"):
                rt.package_spec(text)
    else:
        assert rt.package_spec(" npm:@scope/name@1.0.0 ") == ("npm", "@scope/name", "1.0.0")
        with pytest.raises(ValueError) as caught:
            rt.package_spec("npm:\x1b[31mx y")
        assert "\x1b" not in str(caught.value)  # what was typed is shown escaped


def test_package_file_version(scenario):
    if scenario == "happy":
        assert rt.package_file_version("requests", "requests-2.31.0-py3-none-any.whl") == "2.31.0"
        assert rt.package_file_version("zope-interface", "zope.interface-6.0.tar.gz") == "6.0"
    elif scenario == "sad":
        assert rt.package_file_version("requests", "other-2.31.0.tar.gz") is None
        assert rt.package_file_version("requests", "requests-2.31.0.exe") is None
        assert rt.package_file_version("requests", "requests.tar.gz") is None
    else:
        assert rt.package_file_version("my-long-name", "my-long-name-1.0.tar.gz") == "1.0"
        assert rt.package_file_version("my-long-name", "my_long_name-1.0-1-py3-none-any.whl") == "1.0"


def test_package_request(scenario):
    if scenario == "happy":
        assert rt.package_request("npm", "/left-pad/-/left-pad-1.3.0.tgz") == {
            "ecosystem": "npm", "kind": "download", "name": "left-pad", "version": "1.3.0", "form": "tarball"}
        assert rt.package_request("pypi", "/simple/requests")["kind"] == "metadata"
        assert rt.package_request("go", "/github.com/x/y/@v/v1.0.0.zip")["version"] == "1.0.0"
    elif scenario == "sad":
        for ecosystem, path in (("npm", "/-/v1/search"), ("pypi", "/"), ("crates", "/config.json"),
                                ("go", "/sumdb/x"), ("gem", "/x"), ("npm", "/a b")):
            assert rt.package_request(ecosystem, path) is None
    else:
        assert rt.package_request("npm", "/@scope/pkg/-/pkg-1.0.0.tgz")["name"] == "@scope/pkg"
        assert rt.package_request("npm", "/pkg/-/other-1.0.0.tgz")["version"] is None  # not this package's file name
        assert rt.package_request("crates", "/se/rd/serde_json")["name"] == "serde-json"


def test_package_time(scenario):
    if scenario == "happy":
        assert rt.package_time("2026-11-18T12:26:40.000Z") == 1795004800
        assert rt.package_time("1970-01-01T00:00:00Z") == 0
    elif scenario == "sad":
        for value in ("", "soon", "2026-13-01T00:00:00Z", "2026-11-18", None, 1795004800):
            assert rt.package_time(value) is None
    else:
        assert rt.package_time("2026-11-18T14:26:40+02:00") == 1795004800
        assert rt.package_time("2026-11-18T07:26:40-0500") == 1795004800
        assert rt.package_time("2024-02-29T00:00:00Z") == 1709164800


def test_package_times(scenario):
    found = rt.package_request("npm", "/left-pad")
    if scenario == "happy":
        told = rt.package_times(found, 200, json.dumps({"time": {"created": "2020-01-01T00:00:00Z",
                                                                 "1.0.0": "2020-01-02T00:00:00Z"}}).encode())
        assert told == {"versions": {"1.0.0": 1577923200}, "created": 1577836800, "missing": False}
    elif scenario == "sad":
        for data in (b"", b"<html>", b"[]", b"\xff"):
            assert rt.package_times(found, 200, data) is None
        assert rt.package_times(found, 500, b"{}") is None
    else:
        assert rt.package_times(found, 404, b"") == {"versions": {}, "created": None, "missing": True}
        info = rt.package_request("go", "/github.com/x/y/@v/list")
        assert rt.package_times(info, 404, b"") is None  # Go probes every prefix of an import path


def test_package_settings(scenario):
    if scenario == "happy":
        assert rt.package_settings({"min_age": "deny", "min_age_days": 30}) == {"min_age": "deny", "min_age_days": 30}
        assert rt.package_settings({"malicious": "block", "new_names": "ask"})["malicious"] == "block"
    elif scenario == "sad":
        for value in (None, {}, [], {"min_age": "allow"}, {"malicious": "ask"}, {"min_age_days": 1.5}, {"x": 1},
                      {"min_age_days": 4000}):
            with pytest.raises(ValueError, match='"packages" takes'):
                rt.package_settings(value)
    else:
        assert rt.package_settings({"min_age_days": 0}) == {"min_age_days": 0}  # 0: no age check
        given = {"new_names": "report"}
        assert rt.package_settings(given) is not given  # a copy: the ruleset's own is never changed


def test_package_decisions(scenario):
    if scenario == "happy":
        merged = rt.package_decisions([("a", {"min_age_days": 30}), ("b", {"new_names": "ask"})])
        assert merged == {"malicious": "deny", "min_age": "ask", "min_age_days": 30, "new_names": "ask",
                          "by": {"min_age_days": "a", "new_names": "b"}}
    elif scenario == "sad":
        # nothing widens: a laxer decision, a shorter age, an unknown value or key change nothing
        merged = rt.package_decisions([("a", {"min_age": "report", "min_age_days": 1, "new_names": "never", "x": 1}),
                                       ("b", None), ("c", {"min_age_days": True})])
        assert merged == {**rt.PACKAGE_DEFAULTS, "by": {}}
    else:
        base = {**rt.PACKAGE_DEFAULTS, "min_age_days": 0}  # your defaults: no age check
        assert rt.package_decisions([], base)["min_age_days"] == 0
        assert rt.package_decisions([("mode high", {"min_age_days": 14})], base)["min_age_days"] == 14
        assert rt.package_decisions([]) == {**rt.PACKAGE_DEFAULTS, "by": {}}


def test_open_package_lists(scenario, tmp_path):
    if scenario == "happy":
        (tmp_path / "npm.list").write_bytes(b"evil\tMAL-1\t*\nother\tMAL-2\t1.0.0,1.0.1\n")
        lists = rt.open_package_lists(tmp_path)
        assert set(lists) == set(rt.PACKAGE_ECOSYSTEMS)
        assert lists["npm"].find("evil") == [("MAL-1", None)] and lists["npm"].find("other") == [("MAL-2", {"1.0.0", "1.0.1"})]
        assert lists["pypi"].find("evil") == []
    elif scenario == "sad":
        lists = rt.open_package_lists(tmp_path / "missing")
        assert all(len(found) == 0 and found.find("evil") == [] for found in lists.values())
    else:
        (tmp_path / "npm.list").write_bytes(b"")  # an empty file cannot be mapped: an empty list
        (tmp_path / "go.list").mkdir()
        lists = rt.open_package_lists(tmp_path)
        assert lists["npm"].find("x") == [] and lists["go"].find("x") == []


def test_load_packages_module(scenario):
    packages = s.load_packages_module()
    if scenario == "happy":
        assert packages.MANIFEST == "osv-malicious.json" and callable(packages.proxy_settings)
    elif scenario == "sad":
        assert packages.runtime().PACKAGES_DIR == s.PACKAGES_DIR  # one runtime, one mount point
    else:
        assert s.load_packages_module() is packages  # loaded once


def test_package_guard(scenario):
    if scenario == "happy":
        assert s.package_guard(s.parse_args(["claude"])) is True
    elif scenario == "sad":
        assert s.package_guard(s.parse_args(["claude", "--no-package-guard"])) is False
    else:  # where there is no proxy, nothing is judged
        assert s.package_guard(s.parse_args(["claude", "--no-proxy"])) is False
        assert s.package_guard(s.parse_args(["claude", "--offline"])) is False


def test_package_allowed(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    project = tmp_path / "project"
    project.mkdir()
    if scenario == "happy":
        s.load_packages_module().allow(project, ["crates:serde"])
        a = s.parse_args(["claude", "--allow-package", "npm:Left-Pad@1.3.2", "--allow-package", "pypi:requests"])
        a.workspaces = [str(project)]
        assert s.package_allowed(a) == ["npm:left-pad@1.3.2", "pypi:requests", "crates:serde"]
    elif scenario == "sad":
        a = s.parse_args(["claude", "--allow-package", "leftpad"])
        with pytest.raises(ValueError, match="--allow-package .*ECOSYSTEM:NAME"):
            s.package_allowed(a)
    else:
        a = s.parse_args(["claude", "--allow-package", "npm:a", "--allow-package", "npm:a"])
        a.workspaces = [str(project)]
        assert s.package_allowed(a) == ["npm:a"]  # once; a project without a list adds nothing


def test_package_guard_config(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    if scenario == "happy":
        config = s.package_guard_config(s.parse_args(["claude", "--allow-package", "npm:a"]))
        assert {key: config[key] for key in rt.PACKAGE_DEFAULTS} == rt.PACKAGE_DEFAULTS
        assert config["allow"] == ["npm:a"] and config["by"] == {} and "audit" not in config
    elif scenario == "sad":
        rules = tmp_path / "rules.json"
        rules.write_text(json.dumps({"version": 1, "packages": {"min_age": "never"}}))
        with pytest.raises(ValueError, match='"packages" takes'):
            s.package_guard_config(s.parse_args(["claude", "--rules", str(rules)]))
    else:
        strict, trial = tmp_path / "strict.json", tmp_path / "trial.json"
        strict.write_text(json.dumps({"version": 1, "packages": {"min_age_days": 30, "min_age": "deny"}}))
        trial.write_text(json.dumps({"version": 1, "mode": "audit", "packages": {"new_names": "deny"}}))
        a = s.parse_args(["claude", "--rules", str(strict), "--rules", str(trial)])
        a.mode, a.mode_packages, a.package_min_age_default = "high", {"new_names": "ask", "min_age_days": 14}, 0
        config = s.package_guard_config(a)
        assert (config["min_age_days"], config["min_age"], config["new_names"]) == (30, "deny", "ask")
        assert config["by"] == {"min_age_days": "--rules strict.json", "min_age": "--rules strict.json",
                                "new_names": "mode high"}
        assert config["audit"] == [{"name": "--rules trial.json", "new_names": "deny"}]


def test_package_guard_mount(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    copy = tmp_path / "data/sandbox-ai/osv-malicious"
    if scenario == "happy":
        copy.mkdir(parents=True)
        (copy / "osv-malicious.json").write_text("{}")
        assert s.package_guard_mount(s.parse_args(["claude"])) == copy
    elif scenario == "sad":
        assert s.package_guard_mount(s.parse_args(["claude"])) is None  # no copy on this machine
    else:
        copy.mkdir(parents=True)
        (copy / "osv-malicious.json").write_text("{}")
        assert s.package_guard_mount(s.parse_args(["claude", "--no-package-guard"])) is None


def test_package_guard_notes(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    if scenario == "happy":  # no registry is open to this run: nothing to say
        assert s.package_guard_notes(s.parse_args(["claude"])) == []
        assert s.package_guard_notes(s.parse_args(["claude", "--allow-npm", "--no-package-guard"])) == []
    elif scenario == "sad":
        notes = s.package_guard_notes(s.parse_args(["claude", "--allow-npm"]))
        assert len(notes) == 1 and "no copy of the known malicious packages" in notes[0]
        assert "sandbox-ai packages update" in notes[0] and "the daily update builds it" in notes[0]
    else:
        notes = s.package_guard_notes(s.parse_args(["claude", "--allow-pypi", "--no-inspect", "*.pythonhosted.org"]))
        assert any("does not see downloads from files.pythonhosted.org" in note for note in notes)
        assert s.package_guard_notes(s.parse_args(["claude", "--egress-all-allow"]))  # every registry is open


def test_package_registries(scenario):
    if scenario == "happy":
        assert rt.package_registries(["Nexus.Example.org/repository/npm-all/=npm", "https://pkgs.example.org=PyPI"]) == {
            "nexus.example.org/repository/npm-all": "npm", "pkgs.example.org": "pypi"}
        assert rt.package_registries({"gems.example.org": "rubygems"}) == {"gems.example.org": "rubygems"}
    elif scenario == "sad":
        for value in (["pkgs.example.org"], ["pkgs.example.org=hex"], ["localhost=npm"], ["pkgs.example.org/a b=npm"],
                      {"pkgs.example.org": 1}, "pkgs.example.org=npm", [7]):
            with pytest.raises(ValueError, match="HOST\\[/PREFIX\\]=ECOSYSTEM"):
                rt.package_registries(value)
    else:
        assert rt.package_registries([]) == {} and rt.package_registries({}) == {}
        with pytest.raises(ValueError, match="at most 64 package registries"):
            rt.package_registries([f"h{n}.example.org=npm" for n in range(65)])
        # the later of one place wins
        assert rt.package_registries(["a.example.org=npm", "a.example.org=pypi"]) == {"a.example.org": "pypi"}


def test_package_registry_known(scenario):
    if scenario == "happy":
        assert rt.package_registry_known("registry.npmjs.org") == ("registry.npmjs.org", "npm")
        assert rt.package_registry_known("registry.npmjs.org/evil-pkg") == ("registry.npmjs.org", "npm")
        assert rt.package_registry_known("repo1.maven.org/maven2/com") == ("repo1.maven.org/maven2", "maven")
    elif scenario == "sad":
        assert rt.package_registry_known("nexus.example.org/repository/npm-all") is None
        assert rt.package_registry_known("repo1.maven.org/other") is None
    else:  # a place above a known one covers it; a mirror is known too
        assert rt.package_registry_known("repo1.maven.org") == ("repo1.maven.org/maven2", "maven")
        assert rt.package_registry_known("goproxy.cn") == ("goproxy.cn", "go")


def test_package_registries_given(scenario):
    if scenario == "happy":
        a = s.parse_args(["claude", "--package-registry", "nexus.example.org/repository/npm-all=npm", "-pg",
                          "pkgs.example.org=pypi"])
        a.package_registries_default = {"pkgs.example.org": "npm", "gems.example.org": "rubygems"}
        assert s.package_registries_given(a) == {"pkgs.example.org": "pypi", "gems.example.org": "rubygems",
                                                 "nexus.example.org/repository/npm-all": "npm"}
        assert s.package_guard_config(a)["registries"] == s.package_registries_given(a)
    elif scenario == "sad":
        with pytest.raises(ValueError, match=r"--package-registry pkgs.example.org=hex is no package registry"):
            s.package_registries_given(s.parse_args(["claude", "--package-registry", "pkgs.example.org=hex"]))
        a = s.parse_args(["claude"])
        a.package_registries_default = ["pkgs.example.org"]
        with pytest.raises(ValueError, match="package_registries of your defaults"):
            s.package_registries_given(a)
        with pytest.raises(ValueError, match="registry.npmjs.org is a registry the package guard knows as npm's"):
            s.package_registries_given(s.parse_args(["claude", "-pg", "registry.npmjs.org/evil=pypi"]))
    else:
        assert s.package_registries_given(s.parse_args(["claude"])) == {}
        assert "registries" not in s.package_guard_config(s.parse_args(["claude"]))
        # a known registry named as what it is: taken
        assert s.package_registries_given(s.parse_args(["claude", "-pg", "goproxy.cn=go"])) == {"goproxy.cn": "go"}


def test_package_guard_hosts(scenario):
    if scenario == "happy":
        hosts = s.package_guard_hosts(s.parse_args(["claude"]))
        assert hosts["registry.npmjs.org"] == "npm" and hosts["repo1.maven.org"] == "maven"
        assert hosts["api.nuget.org"] == "nuget" and hosts["rubygems.org"] == "rubygems"
        assert hosts["repo.packagist.org"] == "packagist" and hosts["goproxy.cn"] == "go"
        assert all("/" not in host for host in hosts)
    elif scenario == "sad":
        with pytest.raises(ValueError, match="--package-registry"):
            s.package_guard_hosts(s.parse_args(["claude", "--package-registry", "nope"]))
    else:
        hosts = s.package_guard_hosts(s.parse_args(["claude", "-pg", "nexus.example.org/repository/npm-all=npm"]))
        assert hosts["nexus.example.org"] == "npm"


def test_package_guard_copy(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("SANDBOX_AI_NO_PACKAGES_FETCH", raising=False)
    packages = s.load_packages_module()
    empty = tmp_path / "nothing-published"
    empty.mkdir()
    monkeypatch.setattr(packages, "default_source", lambda base=None: empty)
    said = []
    if scenario == "happy":  # nothing to fetch for a run no registry is open to, without the guard, in a dry run
        assert s.package_guard_copy(s.parse_args(["claude"]), said.append) is None
        assert s.package_guard_copy(s.parse_args(["claude", "--allow-npm", "--no-package-guard"]), said.append) is None
        assert s.package_guard_copy(s.parse_args(["claude", "--allow-npm", "--dry-run"]), said.append) is None
        assert said == []
    elif scenario == "sad":  # none on this machine and none to be had: tried, said, and the start goes on
        info = s.package_guard_copy(s.parse_args(["claude", "--allow-npm"]), said.append)
        assert info["present"] is False
        assert said[0].startswith("fetching the signed copy of the known malicious packages (none on this machine)")
        assert "not fetched (" in said[1] and "not looked up" in said[1]
    else:  # packages_sync off: yours to say, asked once; a no fetches nothing
        (tmp_path / "config/sandbox-ai").mkdir(parents=True)
        (tmp_path / "config/sandbox-ai/defaults.json").write_text('{"packages_sync": "off"}')
        asked = []
        monkeypatch.setattr(s, "PACKAGE_COPY_QUESTION", lambda text: asked.append(text) or False)
        assert s.package_guard_copy(s.parse_args(["claude", "--allow-npm"]), said.append)["present"] is False
        assert len(asked) == 1 and "Fetch the signed copy now?" in asked[0] and said == []


# --- the secret guard (egress DLP): the proxy's side and the launcher's ---------------------------------------------

SECRET_TAIL = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789" * 2
SECRET_VALUE = "tok" + "-" + SECRET_TAIL[5:41]          # assembled here: no scanner takes these for real keys
SECRET_GITHUB = "gh" + "o_" + SECRET_TAIL[20:56]


def secret_settings_for(**changes):
    """proxy.json's "secrets" of a run that was given SECRET_VALUE with --secret-env."""
    guard = s.load_secret_guard_module()
    values = [guard.value_entry("env:API_TOKEN", "the value of API_TOKEN (--secret-env)", SECRET_VALUE)]
    return guard.proxy_settings(values, [], allow=changes.pop("allow", ()), providers=["api.provider.test"],
                                mode=changes or None, mode_name="test")


def secret_server(asker=None, **changes):
    """A stand-in for the proxy with the secret guard: what it logs and asks is kept."""
    server = SimpleNamespace(secret_guard=rt.SecretGuard(secret_settings_for(**changes)), logged=[], asked=[],
                             everything=lambda *hosts: None)  # (no pentest profile "all": the guard decides)
    server.log = server.logged.append
    server.asked_by = lambda record: {}

    def http_ask(verdict, method, url, host, path, body, asked_by=None, exact=None, more=None):
        server.asked.append({**verdict, "method": method, "url": url, "host": host, "path": path, "body": body,
                             **(more or {})})
        return (asker or (lambda: {"decision": "deny", "scope": "once", "reason": "answered"}))()
    server.http_ask = http_ask
    return server


def test_secret_settings(scenario):
    if scenario == "happy":
        assert rt.secret_settings({"on_send": "block", "on_shape": "ask"}) == {"on_send": "block", "on_shape": "ask"}
        assert rt.secret_settings({"on_shape": "report"}) == {"on_shape": "report"}  # only the keys it sets
    elif scenario == "sad":
        for junk in ({}, {"on_send": "stop"}, {"on_read": "report"}, "block", None, {"on_send": True}, {"on_shape": []}):
            with pytest.raises(ValueError, match=r'"secrets" takes "on_send" and "on_shape" \(report, ask, block\)'):
                rt.secret_settings(junk)
    else:
        given = {"on_send": "ask"}
        assert rt.secret_settings(given) is not given  # a copy: the ruleset's document stays as it was


def test_secret_decisions(scenario):
    if scenario == "happy":
        decided = rt.secret_decisions([("mode high", {"on_send": "block", "on_shape": "ask"}),
                                       ("--rules a.json", {"on_shape": "block"})])
        assert decided == {"on_send": "block", "on_shape": "block",
                           "by": {"on_send": "mode high", "on_shape": "--rules a.json"}}
    elif scenario == "sad":  # nothing loosens: a laxer section, a value that is none, a section that is none
        decided = rt.secret_decisions([("strict", {"on_send": "block"}), ("lax", {"on_send": "report"}),
                                       ("odd", {"on_send": "stop", "other": "ask"}), ("junk", "block"), ("none", None)])
        assert decided == {"on_send": "block", "on_shape": "report", "by": {"on_send": "strict"}}
    else:
        assert rt.secret_decisions([]) == {**rt.SECRET_DEFAULTS, "by": {}}
        assert rt.secret_decisions([], {"on_send": "ask", "on_shape": "ask"})["on_send"] == "ask"


def test_secret_host(scenario):
    if scenario == "happy":
        assert rt.secret_host("API.GitHub.com.") == "api.github.com"
    elif scenario == "sad":
        assert rt.secret_host("") == "" and rt.secret_host(None) == ""
    else:  # an address in one form, without its port
        assert rt.secret_host("203.0.113.10:8443") == "203.0.113.10" and rt.secret_host("203.0.113.10") == "203.0.113.10"
        assert rt.secret_host("[2001:DB8::1]:443") == "2001:db8::1"


def test_secret_host_matches(scenario):
    if scenario == "happy":
        assert rt.secret_host_matches("api.github.com", "api.github.com")
        assert rt.secret_host_matches("api.github.com", "*.github.com") and rt.secret_host_matches("x.test", "*")
    elif scenario == "sad":
        assert not rt.secret_host_matches("github.com.evil.example", "*.github.com")
        assert not rt.secret_host_matches("evilgithub.com", "*.github.com")
        assert not rt.secret_host_matches("api.github.com", "github.com")
    else:  # the bare domain is not below itself: it is named beside *.DOMAIN
        assert not rt.secret_host_matches("github.com", "*.github.com")


def test_secret_spec(scenario):
    if scenario == "happy":
        assert rt.secret_spec("github-token@paste.example") == ("github-token", "paste.example")
        assert rt.secret_spec("env:API_TOKEN@*.example.com") == ("env:API_TOKEN", "*.example.com")
    elif scenario == "sad":
        for junk in ("github-token", "@host", "x@", "a b@host", "x@ho st", "x@host/path", 5, None, "x@HOST"):
            assert rt.secret_spec(junk) is None
    else:
        assert rt.secret_spec("*@*") == ("*", "*") and rt.secret_spec("mcp:server:VAR@*") == ("mcp:server:VAR", "*")
        assert rt.secret_spec("user@name@host.example") is None  # an @ in WHAT is none of a value's id


def test_secret_phrase(scenario):
    if scenario == "happy":
        assert rt.secret_phrase({"kind": "value", "label": "the value of API_TOKEN (--secret-env)"}) == \
            "the value of API_TOKEN (--secret-env)"
        assert rt.secret_phrase({"kind": "shape", "label": "GitHub token"}) == "what looks like a GitHub token"
    elif scenario == "sad":
        assert rt.secret_phrase({}) == "what looks like a a secret" or "secret" in rt.secret_phrase({})
        assert rt.secret_phrase({"kind": "value", "id": "env:X"}) == "env:X"
    else:  # the article follows the label; "material" takes none
        assert rt.secret_phrase({"kind": "shape", "label": "AWS access key id"}) == "what looks like an AWS access key id"
        assert rt.secret_phrase({"kind": "shape", "label": "npm token"}) == "what looks like an npm token"
        assert rt.secret_phrase({"kind": "shape", "label": "private key material"}) == \
            "what looks like private key material"


def test_secret_reason(scenario):
    value = {"id": "env:API_TOKEN", "kind": "value", "label": "the value of API_TOKEN (--secret-env)", "where": "body",
             "encoding": "base64"}
    shape = {"id": "github-token", "kind": "shape", "label": "GitHub token", "where": "url"}
    if scenario == "happy":
        assert rt.secret_reason([value], "paste.example") == (
            "secret guard: this request carries in its body (base64) the value of API_TOKEN (--secret-env), which "
            "was not given for paste.example")
    elif scenario == "sad":
        text = rt.secret_reason([value, shape, {**shape, "where": "header", "encoding": "plain+gzip"}], "x.example")
        assert text == ("secret guard: this request carries in its body (base64) the value of API_TOKEN "
                        "(--secret-env), in its URL what looks like a GitHub token and in its headers (gzip) what "
                        "looks like a GitHub token, on its way to x.example")
    else:  # the same finding twice is said once; plain text names no encoding
        assert rt.secret_reason([{**shape, "encoding": "plain"}, shape], "h") == (
            "secret guard: this request carries in its URL what looks like a GitHub token, on its way to h")


def test_secret_specs(scenario):
    findings = [{"id": "github-token"}, {"id": "env:API_TOKEN"}, {"id": "github-token"}]
    if scenario == "happy":
        assert rt.secret_specs(findings, "paste.example") == ["github-token@paste.example",
                                                              "env:API_TOKEN@paste.example"]
    elif scenario == "sad":
        assert rt.secret_specs([], "paste.example") == []
    else:
        assert len(rt.secret_specs([{"id": f"env:V{index}"} for index in range(50)], "h")) == rt.SECRET_FOUND


def test_secret_allow_hint(scenario):
    if scenario == "happy":
        assert rt.secret_allow_hint([{"id": "github-token"}], "paste.example") == (
            "to allow it: --allow-send github-token@paste.example (one start) or sandbox-ai secret-guard allow "
            "github-token@paste.example (every run of the project)")
    elif scenario == "sad":  # the logs' redaction leaves the hint whole (no option named like a secret before a value)
        hint = rt.secret_allow_hint([{"id": "env:API_TOKEN"}], "paste.example")
        assert rt.redact_text(hint) == hint
    else:
        hint = rt.secret_allow_hint([{"id": "a"}, {"id": "b"}], "h")
        assert "--allow-send a@h --allow-send b@h (one start)" in hint and "secret-guard allow a@h b@h" in hint


def test_secret_pivot(scenario):
    if scenario == "happy":  # the rarest character of ordinary traffic: "_", then "-"
        assert rt.secret_pivot("ghp_", set()) == 3 and rt.secret_pivot("sk-ant-", set()) == 6
        assert rt.secret_pivot("pypi-AgE", set()) == 4 and rt.secret_pivot("github_pat_", set()) == 10
    elif scenario == "sad":  # nothing rare in it: a capital, the last - or one that is a pivot already
        assert rt.secret_pivot("AKIA", set()) == 3 and rt.secret_pivot("AIza", {"A"}) == 0
        assert rt.secret_pivot("AIza", set()) == 1
    else:
        assert rt.secret_pivot("-----BEGIN ", set()) == 4  # a blank is the last choice
        assert rt.secret_pivot("abc", set()) == 2


def test_secret_request(scenario):
    entry, current = {"event": "http", "url": "https://paste.example/raw", "method": "POST"}, {}
    body = [(b"x", b"x"), (SECRET_VALUE.encode(), SECRET_VALUE.encode())]

    def through(server, origin="paste.example", target="/raw", headers=(), parts=body, **more):
        return list(rt.secret_request(server, current, target, [["Host", origin], *headers], iter(parts), entry,
                                      {"connection": 1}, origin, "POST", origin, target, **more))
    if scenario == "happy":  # reported: the parts pass as they came, the record says what they carried
        assert through(secret_server()) == body
        assert entry["secret"] == {"host": "paste.example", "decision": "report", "found": [
            {"id": "env:API_TOKEN", "kind": "value", "label": "the value of API_TOKEN (--secret-env)",
             "where": "body", "encoding": "plain"}]}
        assert "secret" in current
    elif scenario == "sad":  # blocked before anything goes on; asked and not allowed; never the value in a question
        with pytest.raises(rt.SecretRefused, match="in its body the value of API_TOKEN .*not given for paste.example"):
            through(secret_server(on_send="block"))
        assert entry["ruleset"] == rt.SECRET_RULESET and entry["decision"] == "deny"
        server = secret_server(on_shape="ask")
        with pytest.raises(rt.SecretRefused, match=r"not approved \(answered\).*what looks like a GitHub token"):
            through(server, target=f"/raw?t={SECRET_GITHUB}", parts=[])
        assert server.asked[0]["rule"] == "github-token" and SECRET_GITHUB not in json.dumps(server.asked)
        assert server.asked[0]["secret"]["allow"] == "sandbox-ai secret-guard allow github-token@paste.example"
        assert server.asked[0]["body"] is None
    else:
        # to the provider: the body is the model's context (recorded, never held), the headers its login
        server = secret_server(on_send="block", on_shape="block")
        assert through(server, "api.provider.test", headers=[["x-api-key", SECRET_VALUE]]) == body
        assert entry["secret"]["context"] is True and entry["secret"]["decision"] == "report"
        # a push is the privacy check's; a run without a guard, or with nothing to look for, passes the parts on
        pushed = iter(body)
        assert rt.secret_request(server, {}, "/x", [], pushed, {"push": {"ok": True}}, {}, "h", "POST", "h", "/x") \
            is pushed
        bare = SimpleNamespace(secret_guard=rt.SecretGuard({}), everything=lambda *hosts: None)
        assert rt.secret_request(bare, {}, "/x", [], pushed, {}, {}, "h", "POST", "h", "/x") is pushed
        # allowed by the human: it passes, and the answer is kept with the record
        allowed = secret_server(lambda: {"decision": "allow", "scope": "run", "reason": "answered"}, on_send="ask")
        entry.clear()
        assert through(allowed) == body and entry["approval"]["decision"] == "allow"


def test_secret_flush(scenario):
    guard = rt.SecretGuard(secret_settings_for())
    entry = {}
    check = rt.SecretCheck(guard, entry, "paste.example", False, None)
    parts = check.body(iter([(b"a", b"a"), (SECRET_VALUE.encode(), SECRET_VALUE.encode()), (b"z", b"z")]), [], False)
    if scenario == "happy":  # the request broke off after two parts went out: they are searched all the same
        assert next(parts) and next(parts) and "secret" not in entry
        rt.secret_flush({"secret": check})
        assert entry["secret"]["found"][0]["id"] == "env:API_TOKEN"
    elif scenario == "sad":
        rt.secret_flush({})  # no guard looked at this request
        rt.secret_flush({"secret": None})
        assert entry == {}
    else:  # a search that fails never fails the record
        next(parts)
        check.scan = None
        rt.secret_flush({"secret": check})
        assert entry == {}


def test_secret_refusal(scenario):
    server = secret_server()
    client, agent = socket.socketpair()
    if scenario == "sad":
        client.close()  # the agent went away: the refusal is still logged
    entry = {"url": "https://paste.example/raw", "method": "POST", "token_added": True, "llm": "x", "api_keys": ["K"],
             "secret": {"host": "paste.example", "decision": "block", "found": []}}
    refused = rt.SecretRefused("secret guard: this request carries in its body what looks like a GitHub token")
    rt.secret_refusal(server, client, refused, entry,
                      None if scenario == "edge" else [["Authorization", "Bearer abc"], ["Host", "paste.example"]])
    record = server.logged[-1]
    assert record["event"] == "denied" and record["reason"] == refused.reason and record["secret"]["decision"] == "block"
    assert not {"token_added", "llm", "api_keys"} & set(record)  # nothing more went to the server
    if scenario == "edge":
        assert "request" not in record
    else:
        assert record["request"] == {"headers": [["Authorization", "Bearer abc"], ["Host", "paste.example"]]}
    if scenario != "sad":
        answer = agent.recv(4096)
        assert answer.startswith(b"HTTP/1.1 403 Forbidden") and b"sandbox-ai: secret guard: this request" in answer
    client.close()
    agent.close()


def test_checked_secret_values(scenario):
    good = {"id": "git-login:git.example.com", "label": "the Git login for git.example.com (given into the sandbox)",
            "hosts": ["git.example.com", "*.git.example.com"], "forms": [[SECRET_VALUE, "plain"]]}
    if scenario == "happy":
        assert rt.checked_secret_values([good]) == [good]
    elif scenario == "sad":
        for bad in ({**good, "id": "two words"}, {**good, "forms": []}, {**good, "forms": [["short", "plain"]]},
                    {**good, "forms": [[SECRET_VALUE]]}, {**good, "forms": "all"}, "nothing", None):
            assert rt.checked_secret_values([bad]) == []
        assert rt.checked_secret_values("all") == [] and rt.checked_secret_values(None) == []
    else:  # a host that is none is left out, a label that is none is the id, the list is bounded
        odd = rt.checked_secret_values([{**good, "hosts": ["ok.example", "not a host", 5], "label": 7}])
        assert odd[0]["hosts"] == ["ok.example"] and odd[0]["label"] == good["id"]
        assert len(rt.checked_secret_values([good] * 200)) == rt.SECRET_ADDED_LIMIT


def test_give_secret_values(scenario, tmp_path):
    path = tmp_path / "run" / rt.SECRET_ADDED
    good = {"id": "git-login:git.example.com", "label": "x", "hosts": [], "forms": [[SECRET_VALUE, "plain"]]}
    owner = (os.getuid(), os.getgid())
    if scenario == "happy":
        path.parent.mkdir()
        assert rt.give_secret_values([good], path, owner) == ["git-login:git.example.com"]
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert json.loads(path.read_text())["values"][0]["forms"] == [[SECRET_VALUE, "plain"]]
        assert rt.give_secret_values([], path, owner) == [] and json.loads(path.read_text())["values"] == []
    elif scenario == "sad":
        with pytest.raises(ValueError, match="runs without the connection proxy: it has no secret guard"):
            rt.give_secret_values([good], path, owner)
        path.parent.mkdir()
        with pytest.raises(ValueError, match="every value has an id and its forms"):
            rt.give_secret_values([good, {"id": "x", "forms": []}], path, owner)
        assert not path.exists()
    else:
        path.parent.mkdir()
        for junk in ("all", None, [good] * (rt.SECRET_ADDED_LIMIT + 1)):
            with pytest.raises(ValueError, match=f"at most {rt.SECRET_ADDED_LIMIT} values"):
                rt.give_secret_values(junk, path, owner)


def test_added_secret_values(scenario, tmp_path):
    path = tmp_path / rt.SECRET_ADDED
    good = {"id": "git-login:git.example.com", "label": "x", "hosts": [], "forms": [[SECRET_VALUE, "plain"]]}
    if scenario == "happy":
        path.write_text(json.dumps({"version": 1, "values": [good]}))
        first = rt.added_secret_values(path)
        assert first == [good] and rt.added_secret_values(path) is first  # the same list until the file changes
        guard = rt.SecretGuard(secret_settings_for(), added=str(path))
        assert guard.matcher.every(b"x " + SECRET_VALUE.encode()) == {"env:API_TOKEN": "plain"}
        assert guard.active and "git-login:git.example.com" in guard.values
    elif scenario == "sad":
        assert rt.added_secret_values(path) == []  # no file: none
        path.write_text("{not json")
        assert rt.added_secret_values(path) == []
        path.write_text(json.dumps([1, 2]))
        assert rt.added_secret_values(path) == []
    else:  # read again when the file changes; gone again: none
        path.write_text(json.dumps({"version": 1, "values": [good]}))
        assert len(rt.added_secret_values(path)) == 1
        path.write_text(json.dumps({"version": 1, "values": [good, {**good, "id": "git-login:other.example"}]}))
        assert len(rt.added_secret_values(path)) == 2
        path.unlink()
        assert rt.added_secret_values(path) == []


def test_load_secret_guard_module(scenario):
    guard = s.load_secret_guard_module()
    if scenario == "happy":
        assert callable(guard.proxy_settings) and guard.allow_file().name == "secret-guard.json"
    elif scenario == "sad":
        assert guard.runtime() is s.RUNTIME  # one runtime: never loaded a second time
    else:
        assert s.load_secret_guard_module() is guard  # loaded once


def test_secret_guard(scenario):
    if scenario == "happy":
        assert s.secret_guard(s.parse_args(["claude"])) is True
    elif scenario == "sad":  # where there is no proxy, nothing is searched
        assert s.secret_guard(s.parse_args(["claude", "--no-proxy"])) is False
    else:
        assert s.secret_guard(s.parse_args(["claude", "--offline"])) is False


def test_secret_guard_values(scenario, monkeypatch):
    store = {"api": SECRET_VALUE, "pin": "1234"}
    monkeypatch.setattr(s, "load_secret_store_module", lambda: SimpleNamespace(get=store.get))
    if scenario == "happy":
        monkeypatch.setenv("GH_PAT", SECRET_GITHUB)
        monkeypatch.setenv("DB_PASSWORD", "correct horse battery")
        monkeypatch.setenv("EDITOR_NAME", "an editor of mine")
        a = s.parse_args(["claude", "--secret-env", "API_TOKEN=api", "--env", "DB_PASSWORD", "--env", "EDITOR_NAME",
                          "--git-token-env", "https://github.com=GH_PAT"])
        values, notes = s.secret_guard_values(a)
        assert [(value["id"], value["label"], value["hosts"]) for value in values] == [
            ("env:API_TOKEN", "the value of API_TOKEN (--secret-env)", []),
            ("env:DB_PASSWORD", "the value of DB_PASSWORD (--env)", []),
            ("git-token:github.com", "the Git token for github.com (--git-token-env)", ["github.com", "*.github.com"])]
        assert values[0]["value"] == SECRET_VALUE and notes == [] and s.secret_guard_values(a)[0] is values
        # by name alone (the dry run): the same entries without a value, and nothing is read for them
        monkeypatch.setattr(s, "load_secret_store_module", lambda: SimpleNamespace(get=lambda name: 1 / 0))
        b = s.parse_args(["claude", "--secret-env", "API_TOKEN=api", "--env", "DB_PASSWORD", "--git-token-env",
                          "https://github.com=GH_PAT"])
        named, notes = s.secret_guard_values(b, read=False)
        assert named == [{key: value[key] for key in ("id", "label", "hosts")} for value in values] and notes == []
    elif scenario == "sad":  # too short to tell from traffic: said without the value; with --token-proxy: not in the sandbox
        monkeypatch.setenv("GH_PAT", SECRET_GITHUB)
        a = s.parse_args(["claude", "--secret-env", "PIN=pin", "--git-token-env", "https://github.com=GH_PAT",
                          "--token-proxy"])
        values, notes = s.secret_guard_values(a)
        assert values == [] and len(notes) == 1 and "1234" not in notes[0]
        assert "does not look for the value of PIN (--secret-env): a value of fewer than 8 characters" in notes[0]
    else:  # an MCP image server's secret variables: what it may hand the agent is the agent's then
        definition = {"image": "x@sha256:" + "a" * 64, "env": ["TELEGRAM_BOT_TOKEN", "CHAT_IDS"],
                      "env_secrets": {"API_KEY": "api"}, "env_values": {"FLAG": "1"}}
        fake = SimpleNamespace(
            start_servers=lambda a: {"telegram": definition, "cmd": {"command": ["x"]}},
            start_definition=lambda name, a, servers: (name, servers[name], "digest"),
            run_variables=lambda name, definition: ({"TELEGRAM_BOT_TOKEN": "bot-token-0123456789", "CHAT_IDS": "1,2,3",
                                                     "API_KEY": SECRET_VALUE, "FLAG": "1"}, []))
        monkeypatch.setattr(s, "load_mcp_module", lambda: fake)
        monkeypatch.setenv("CHAT_IDS", "1,2,3")
        a = s.parse_args(["claude", "--mcp", "telegram", "--mcp", "cmd"])
        values, notes = s.secret_guard_values(a)
        assert [(value["id"], value["label"]) for value in values] == [
            ("mcp:telegram:API_KEY", "the value of API_KEY (MCP server telegram)"),
            ("mcp:telegram:TELEGRAM_BOT_TOKEN", "the value of TELEGRAM_BOT_TOKEN (MCP server telegram)")]
        # by name alone: no variable's value is asked for
        fake.run_variables = lambda name, definition: 1 / 0
        c = s.parse_args(["claude", "--mcp", "telegram"])
        assert [value["id"] for value in s.secret_guard_values(c, read=False)[0]] == [
            "mcp:telegram:API_KEY", "mcp:telegram:TELEGRAM_BOT_TOKEN"]
        # a server whose definition cannot be read, whatever goes wrong with it: said, the start goes on
        for problem in (ValueError("Unknown MCP server: telegram"), TypeError("'Mock' object is not subscriptable")):
            fake.start_servers = lambda a, problem=problem: (_ for _ in ()).throw(problem)
            b = s.parse_args(["claude", "--mcp", "telegram"])
            assert s.secret_guard_values(b)[0] == [] and "does not know the variables" in s.secret_guard_values(b)[1][0]


def test_secret_guard_allowed(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    guard = s.load_secret_guard_module()
    if scenario == "happy":
        a = s.parse_args(["claude", "--allow-send", "GitHub-Token@Paste.Example", "--allow-send",
                          "github-token@paste.example", "-sd", "*@intra.test"])
        assert s.secret_guard_allowed(a) == ["github-token@paste.example", "*@intra.test"]
    elif scenario == "sad":
        a = s.parse_args(["claude", "--allow-send", "github-token"])
        with pytest.raises(ValueError, match=r"--allow-send 'github-token': WHAT@HOST"):
            s.secret_guard_allowed(a)
    else:  # the project's own list (the first workspace) is added; another project's is not
        guard.allow(tmp_path / "work", ["npm-token@registry.example"])
        guard.allow(tmp_path / "other", ["pypi-token@only.there"])
        a = s.parse_args(["claude", "--workspace", str(tmp_path / "work"), "--allow-send", "*@intra.test"])
        a.workspaces = [str(tmp_path / "work")]
        assert s.secret_guard_allowed(a) == ["*@intra.test", "npm-token@registry.example"]


def test_secret_guard_config(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    store = {"api": SECRET_VALUE}
    monkeypatch.setattr(s, "load_secret_store_module", lambda: SimpleNamespace(get=store.get))
    if scenario == "happy":
        config = s.secret_guard_config(s.parse_args(["claude", "--secret-env", "API_TOKEN=api"]))
        assert (config["on_send"], config["on_shape"], config["by"]) == ("report", "report", {})
        assert [SECRET_VALUE, "env:API_TOKEN", "plain"] in config["forms"] and config["providers"]
        assert rt.SecretGuard(config).matcher.every(SECRET_VALUE.encode()) == {"env:API_TOKEN": "plain"}
    elif scenario == "sad":
        a = s.parse_args(["claude"])
        a.mode, a.mode_secrets = "high", {"on_send": "block", "on_shape": "ask"}
        config = s.secret_guard_config(a)
        assert (config["on_send"], config["on_shape"]) == ("block", "ask")
        assert config["by"] == {"on_send": "mode high", "on_shape": "mode high"} and config["values"] == []
    else:
        strict = tmp_path / "strict.json"
        strict.write_text(json.dumps({"version": 1, "secrets": {"on_shape": "block"}}))
        strict.chmod(0o600)
        config = s.secret_guard_config(s.parse_args(["claude", "--rules", str(strict), "--allow-send", "*@h.test"]))
        assert config["on_shape"] == "block" and config["by"] == {"on_shape": "--rules strict.json"}
        assert config["allow"] == ["*@h.test"]


def test_secret_guard_plan(scenario, monkeypatch):
    store = {"api": SECRET_VALUE}
    monkeypatch.setattr(s, "load_secret_store_module", lambda: SimpleNamespace(get=store.get))
    if scenario == "happy":
        monkeypatch.setattr(s, "load_secret_store_module", lambda: SimpleNamespace(get=lambda name: 1 / 0))
        plan = s.secret_guard_plan(s.parse_args(["claude", "--secret-env", "API_TOKEN=api"]))  # (reads no secret)
        assert plan["values"] == [{"id": "env:API_TOKEN", "label": "the value of API_TOKEN (--secret-env)", "hosts": []}]
        assert plan["shapes"] == len(s.load_secret_guard_module().builtin_shapes()) and plan["on_send"] == "report"
        assert SECRET_VALUE not in json.dumps(plan) and "forms" not in plan  # never a value, in any form
    elif scenario == "sad":
        assert s.secret_guard_plan(s.parse_args(["claude", "--no-proxy"])) is None
    else:
        plan = s.secret_guard_plan(s.parse_args(["claude", "--allow-send", "github-token@h.test"]))
        assert plan["allow"] == ["github-token@h.test"] and plan["values"] == []


def test_secret_guard_notes(scenario, monkeypatch):
    store = {"api": SECRET_VALUE, "pin": "1234"}
    monkeypatch.setattr(s, "load_secret_store_module", lambda: SimpleNamespace(get=store.get))
    if scenario == "happy":  # nothing to say
        assert s.secret_guard_notes(s.parse_args(["claude"])) == []
        assert s.secret_guard_notes(s.parse_args(["claude", "--secret-env", "API_TOKEN=api"])) == []
        assert s.secret_guard_notes(s.parse_args(["claude", "--no-proxy", "--secret-env", "PIN=pin"])) == []
    elif scenario == "sad":
        notes = s.secret_guard_notes(s.parse_args(["claude", "--secret-env", "PIN=pin"]))
        assert len(notes) == 1 and "fewer than 8 characters" in notes[0] and "1234" not in notes[0]
    else:
        notes = s.secret_guard_notes(s.parse_args(["claude", "--secret-env", "API_TOKEN=api", "--no-inspect",
                                                   "api.example.org"]))
        assert notes == ["note: the secret guard does not see requests to api.example.org: their TLS passes unopened "
                         "(--no-inspect)"]
        # without a secret handed out there is nothing the guard would miss there by value: no note
        assert s.secret_guard_notes(s.parse_args(["claude", "--no-inspect", "api.example.org"])) == []


def test_full_text(scenario, tmp_path):
    """A start that ended on a full file system names what could not be written, which file system and the fix."""
    import errno
    if scenario == "happy":
        text = s.full_text(OSError(errno.ENOSPC, "No space left on device", str(tmp_path / "runs" / "claude-1")))
        assert text.startswith(f"{tmp_path / 'runs' / 'claude-1'} could not be written (No space left on device): "
                               "a file system sandbox-ai writes is full - ")
        assert f"{tmp_path} (" in text and "free" in text and text.endswith("then try again")
    elif scenario == "sad":
        assert s.full_text(OSError(errno.EACCES, "Permission denied", str(tmp_path))) == ""
        assert s.full_text(ValueError("no")) == ""
    else:
        # Without a file name (nothing to name) as before; a quota (EDQUOT) is a full file system too.
        assert s.full_text(OSError(errno.ENOSPC, "No space left on device")) == ""
        assert "is full" in s.full_text(OSError(errno.EDQUOT, "Disk quota exceeded", str(tmp_path)))


# --- --toolchain: build toolchains mounted read-only (toolchains.py; tests/test_toolchains_start.py has the rest) ---


def _toolchain_store(tmp_path, monkeypatch):
    """A store with the toolchain go (added from an unsigned catalog of this test)."""
    import test_toolchains as tt
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    source = tt.catalog(tmp_path, [tt.entry(tmp_path, env={"GOFLAGS": "-mod=mod"})])
    tt.t.add("go", source, unsigned=True, out=lambda line: None)
    return tt.t.installed()["go"]["1.25.4"]


def _toolchain_cleanup(tmp_path):
    for directory, dirs, _ in os.walk(tmp_path):  # the store's trees are read-only: pytest removes tmp_path
        for name in dirs:
            if not os.path.islink(os.path.join(directory, name)):
                os.chmod(os.path.join(directory, name), 0o700)


def test_load_toolchains_module(scenario):
    toolchains = s.load_toolchains_module()
    if scenario == "happy":
        assert toolchains.MOUNT == "/opt/toolchains" and toolchains.BIN == s.RUNTIME.TOOLCHAINS_BIN
    elif scenario == "sad":
        with pytest.raises(ValueError, match="a toolchain's name"):
            toolchains.spec("../go")
    else:  # one module for the launcher: the plan and the mounts read the same store
        assert s.load_toolchains_module() is toolchains


def test_own_image(scenario, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    if scenario == "happy":
        assert s.own_image(s.parse_args(["claude"])) and s.own_image(s.parse_args(["codex", "--with", "claude"]))
    elif scenario == "sad":
        assert not s.own_image(s.parse_args(["claude", "--image", "docker.io/library/debian:trixie"]))
    else:  # a variant on sandbox-ai's own base is still sandbox-ai's own Debian; nothing set is no image of ours
        a = s.parse_args(["claude"])
        a.image = "localhost/claude-sandbox-go:latest"
        assert s.own_image(a) and not s.own_image(types.SimpleNamespace(image=None))


def test_plan_toolchains(scenario, tmp_path, monkeypatch):
    _toolchain_store(tmp_path, monkeypatch)
    try:
        if scenario == "happy":
            a = s.parse_args(["claude", "--toolchain", "go"])
            a.mode = "medium"
            notes = s.plan_toolchains(a)
            assert a.allow_host == ["proxy.golang.org", "sum.golang.org"] and any("are opened" in n for n in notes)
        elif scenario == "sad":
            a = s.parse_args(["claude", "--toolchain", "rust"])
            a.mode = "medium"
            toolchains = s.load_toolchains_module()
            monkeypatch.setattr(toolchains, "read_catalog", lambda *x, **k: (
                [{"name": "rust", "version": "1.99.1", "arch": toolchains.machine()}], {}, []))
            with pytest.raises(ValueError, match="rust is not in the store: sandbox-ai toolchain add rust") as refused:
                s.plan_toolchains(a)
            assert refused.value.fixes[0]["verdict"] == "offered"
            # one the catalog has not for this machine, or not at all: no add offered (audit 3 G17, audit 5 F3)
            monkeypatch.setattr(toolchains, "read_catalog", lambda *x, **k: (
                [{"name": "rust", "version": "1.99.1", "arch": "elsewhere"}], {}, []))
            with pytest.raises(ValueError) as refused:
                s.plan_toolchains(a)
            assert refused.value.fixes[0]["verdict"] == "refused" and not refused.value.fixes[0]["commands"]
            assert "not for this machine" in refused.value.fixes[0]["why"]
            a = s.parse_args(["claude", "--toolchain", "rustt"])
            a.mode = "medium"
            with pytest.raises(ValueError) as refused:
                s.plan_toolchains(a)
            assert "closest: rust" in refused.value.fixes[0]["why"]
        else:  # a strict mode mounts it and keeps its registries closed; no --toolchain plans nothing
            a = s.parse_args(["claude", "--toolchain", "go"])
            a.mode = "paranoid"
            assert any("stay closed" in note for note in s.plan_toolchains(a)) and a.allow_host == []
            plain = s.parse_args(["claude"])
            assert s.plan_toolchains(plain) == [] and plain.toolchain_plan is None
    finally:
        _toolchain_cleanup(tmp_path)


def test_toolchain_entries(scenario, tmp_path, monkeypatch):
    if scenario == "happy":
        _toolchain_store(tmp_path, monkeypatch)
        a = s.parse_args(["claude", "--toolchain", "go"])
        a.mode = "medium"
        s.plan_toolchains(a)
        assert [entry["name"] for entry in s.toolchain_entries(a)] == ["go"]
        _toolchain_cleanup(tmp_path)
    elif scenario == "sad":
        assert s.toolchain_entries(types.SimpleNamespace(toolchain_plan=None)) == []
    else:  # a namespace that was never planned (a helper's view)
        assert s.toolchain_entries(types.SimpleNamespace()) == []


def test_toolchain_mounts(scenario, tmp_path, monkeypatch):
    entry = _toolchain_store(tmp_path, monkeypatch)
    try:
        a = s.parse_args(["claude", "--toolchain", "go"])
        a.mode = "medium"
        s.plan_toolchains(a)
        session = tmp_path / "session"
        session.mkdir()
        if scenario == "happy":
            s.prepare_toolchains(a, session)
            assert s.toolchain_mounts(a, session) == [
                (session / "toolchains", "/opt/toolchains", "ro"),
                (Path(entry["path"]), "/opt/toolchains/go", "ro"),
                (session / "toolchains" / "profile.sh", "/etc/profile.d/sandbox-ai-toolchains.sh", "ro")]
        elif scenario == "sad":  # no folder was prepared: nothing is mounted
            assert s.toolchain_mounts(a, session) == []
        else:  # Bubblewrap: the host's /etc is not the sandbox's, no profile file
            s.prepare_toolchains(a, session)
            a.backend = "bwrap"
            assert [target for _, target, _ in s.toolchain_mounts(a, session)] == ["/opt/toolchains",
                                                                                 "/opt/toolchains/go"]
    finally:
        _toolchain_cleanup(tmp_path)


def test_exchange_mounts(scenario, tmp_path, monkeypatch):
    """The session's exchange folders of the MCP servers (/mcp/SERVER in the sandbox, their /work): /mcp a read-only folder
    of mount points, each server's folder mounted on its own point (review 0.2.80 F)."""
    session = tmp_path / "session"
    session.mkdir()
    a = s.parse_args(["claude", "--mcp", "r2"])
    a.run_id = "claude-abc"
    base = tmp_path / "host" / ".local" / "state" / "sandbox-ai" / "exchange" / "claude-abc"
    if scenario == "happy":
        (base / "exchange" / "r2").mkdir(parents=True)
        found = s.exchange_mounts(a, session)
        assert found == [(base / "points", "/mcp", "ro"), (base / "exchange" / "r2", "/mcp/r2", "rw")]
        assert (base / "exchange").stat().st_mode & 0o777 == 0o755 and (base / "points" / "r2").is_dir()
        assert s.exchange_mounts(a, session) == found  # (again: the same, nothing new made)
    elif scenario == "sad":  # a probe, an MCP server's own start: no folder
        a.probe = True
        assert s.exchange_mounts(a, session) == [] and not base.exists()
        a.probe, a.mcp_socket_dir = False, tmp_path / "sock"
        assert s.exchange_mounts(a, session) == []
    else:  # a dry run names the folder and makes none; a start with no id has no base
        a.dry_run = True
        assert s.exchange_mounts(a, session) == [(base / "points", "/mcp", "ro")] and not base.exists()
        a.run_id = None
        assert s.exchange_mounts(a, session) == []


def test_prepare_toolchains(scenario, tmp_path, monkeypatch):
    _toolchain_store(tmp_path, monkeypatch)
    try:
        session = tmp_path / "session"
        session.mkdir()
        if scenario == "happy":
            a = s.parse_args(["claude", "--toolchain", "go"])
            a.mode = "medium"
            s.plan_toolchains(a)
            assert s.prepare_toolchains(a, session) == []
            assert (session / "toolchains/bin/go").read_text().endswith('exec /opt/toolchains/go/bin/go "$@"\n')
            assert "GOFLAGS=-mod=mod" in (session / "toolchains/env.sh").read_text()
        elif scenario == "sad":  # a session directory that is not there
            with pytest.raises(OSError):
                s.prepare_toolchains(s.parse_args(["claude"]), tmp_path / "none" / "session")
        else:  # a start without toolchains still gets the folder: one can be attached while it runs
            s.prepare_toolchains(s.parse_args(["claude"]), session)
            assert (session / "toolchains/bin").is_dir() and not list((session / "toolchains/bin").iterdir())
    finally:
        _toolchain_cleanup(tmp_path)


def test_toolchain_env(scenario):
    runtime = s.RUNTIME
    base = runtime.base_env()
    if scenario == "happy":
        env = runtime.toolchain_env(dict(base), there=lambda path: True)
        assert env["PATH"].startswith("/opt/toolchains/bin:") and env["BASH_ENV"] == "/opt/toolchains/env.sh"
    elif scenario == "sad":  # a sandbox without the folder: unchanged
        assert runtime.toolchain_env(dict(base), there=lambda path: False) == base
    else:  # your own BASH_ENV stays; the folder is never on PATH twice
        env = runtime.toolchain_env({**base, "BASH_ENV": "/root/x", "PATH": "/opt/toolchains/bin:/usr/bin"},
                                    there=lambda path: True)
        assert env["BASH_ENV"] == "/root/x" and env["PATH"] == "/opt/toolchains/bin:/usr/bin"
