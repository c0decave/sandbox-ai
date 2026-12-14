"""Review 0.2.80 (F): the exchange folders reach the agent's sandbox as mount points of their own.

The folders of the MCP servers' exchange (the agent's /mcp/NAME, the server's /work) were mounted through ONE bind of
their parent at /mcp, writable: the agent could rename /mcp/NAME and put a link to / in its place between sandbox-ai's
check and the engine's own resolution of the path when a server's container started - the server would have had the
host's / as its /work. Now /mcp is a read-only folder of mount points (an empty one per server, made by sandbox-ai) and
each server's folder is bound onto its mount point: a mount point can neither be renamed nor removed (EBUSY), the folder
above it is read-only (no new entry, no rename), and the host's folder of the exchange is not in the sandbox at all.
A server attached to a running start gets its mount point mounted live (the same open_tree/move_mount a live workspace
uses, checked by identity). The server's side checks the identity of the folder before its container starts and again
after, and ends the connection (the server not served) where it changed.

What cannot be tested without a kernel's mount namespaces (no user namespaces here): the live checks are named in the
report of the fix (Podman and Bubblewrap).
"""
import errno
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


x = load("mcp_exchange_mounts_test", "mcp_exchange.py")
s = load("agent_sandbox_exchange_mounts_test", "agent_sandbox.py")
m = load("mcp_exchange_mounts_mcp_test", "mcp.py")
rt = s.RUNTIME


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    for variable, folder in (("XDG_STATE_HOME", "state"), ("XDG_CONFIG_HOME", "cfg"), ("XDG_DATA_HOME", "data"),
                             ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(variable, str(tmp_path / folder))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    monkeypatch.setattr(s, "load_mcp_module", lambda: m)


def start(tmp_path, run="claude-xr1", key=None):
    folder = tmp_path / "project"
    folder.mkdir(exist_ok=True)
    a = s.parse_args(["claude", "--mcp", "r2", "--workspace", str(folder)])
    a.workspaces = [str(folder.resolve())]
    a.run_id = run
    if key:
        a.start_id = key
    return a


def base_of(tmp_path, run="claude-xr1"):
    return tmp_path / "state" / "sandbox-ai" / "exchange" / run


# --- the agent's sandbox at its start: a read-only /mcp, a mount point per server ----------------------------------

def test_the_agent_has_mcp_read_only_and_each_servers_folder_bound_onto_its_own_mount_point(tmp_path):
    a = start(tmp_path)
    base = base_of(tmp_path)
    (base / "exchange" / "r2").mkdir(parents=True)
    (base / "exchange" / "gitleaks").mkdir()
    session = tmp_path / "session"
    session.mkdir()
    found = s.exchange_mounts(a, session)
    assert found[0] == (base / x.POINTS, "/mcp", "ro")
    assert sorted(found[1:]) == [(base / "exchange" / "gitleaks", "/mcp/gitleaks", "rw"),
                                 (base / "exchange" / "r2", "/mcp/r2", "rw")]
    # the mount points the folders are bound onto exist (made by sandbox-ai: in a read-only /mcp nothing could make them)
    assert sorted(path.name for path in (base / x.POINTS).iterdir()) == ["gitleaks", "r2"]
    assert all(path.is_dir() and not path.is_symlink() and not list(path.iterdir()) for path in (base / x.POINTS).iterdir())
    # the host's folder of the exchange itself (where the folders are renamed) is nowhere in the agent's sandbox
    assert all(source != base / "exchange" for source, _, _ in found)


def test_the_parent_of_every_server_folder_is_read_only_so_nothing_there_is_renamed_or_added(tmp_path):
    """The agent's rename of /mcp/NAME (the finding) needs a writable /mcp or a NAME that is no mount point: both are
    gone - the only writable thing is the folder of a server, below its own mount."""
    a = start(tmp_path)
    base = base_of(tmp_path)
    (base / "exchange" / "r2").mkdir(parents=True)
    session = tmp_path / "session"
    session.mkdir()
    found = s.exchange_mounts(a, session)
    by_target = {target: mode for _, target, mode in found}
    for target, mode in by_target.items():
        parent = str(Path(target).parent)
        if target != "/mcp":
            assert target in by_target and parent in by_target and by_target[parent] == "ro", target  # own mount point
    assert by_target["/mcp"] == "ro"
    # a mount is made before one below it (Podman and Bubblewrap mount in this order)
    targets = [target for _, target, _ in found]
    assert targets.index("/mcp") < targets.index("/mcp/r2")


def test_only_a_real_folder_with_a_server_s_name_gets_a_mount_point(tmp_path):
    a = start(tmp_path)
    base = base_of(tmp_path)
    exchange = base / "exchange"
    (exchange / "good").mkdir(parents=True)
    (tmp_path / "victim").mkdir()
    (exchange / "evil").symlink_to(tmp_path / "victim")  # (a link where a folder was made: never followed)
    (exchange / "afile").write_text("x")
    (exchange / "a b").mkdir()
    (exchange / ("x" * 40)).mkdir()
    session = tmp_path / "session"
    session.mkdir()
    found = s.exchange_mounts(a, session)
    assert [target for _, target, _ in found] == ["/mcp", "/mcp/good"]
    assert sorted(path.name for path in (base / x.POINTS).iterdir()) == ["good"]


def test_a_link_where_the_mount_points_go_is_refused_not_followed(tmp_path):
    a = start(tmp_path)
    base = base_of(tmp_path)
    (base / "exchange" / "r2").mkdir(parents=True)
    (tmp_path / "victim").mkdir()
    (base / x.POINTS).symlink_to(tmp_path / "victim")
    session = tmp_path / "session"
    session.mkdir()
    assert s.exchange_mounts(a, session) == []  # (said in the launcher's log: the agent has no /mcp then)
    assert list((tmp_path / "victim").iterdir()) == []


def test_a_dry_run_names_the_read_only_folder_and_makes_none(tmp_path):
    a = start(tmp_path)
    a.dry_run = True
    session = tmp_path / "session"
    session.mkdir()
    base = base_of(tmp_path)
    assert s.exchange_mounts(a, session) == [(base / x.POINTS, "/mcp", "ro")] and not base.exists()


def test_both_sandboxes_mount_the_parent_read_only_and_each_folder_after_it(tmp_path):
    a = start(tmp_path)
    base = base_of(tmp_path)
    (base / "exchange" / "r2").mkdir(parents=True)
    session, home = tmp_path / "session", tmp_path / "home2"
    session.mkdir()
    home.mkdir()
    _, run = s.pod_commands(a, "pod", session, home)
    text = " ".join(run)
    parent = f"type=bind,src={base / x.POINTS},dst=/mcp,ro,nodev,nosuid"
    own = f"type=bind,src={base / 'exchange' / 'r2'},dst=/mcp/r2,rw,nodev,nosuid"
    assert parent in text and own in text and text.index(parent) < text.index(own)
    assert "dst=/mcp,rw" not in text
    a.backend = "bwrap"
    command = s.bwrap_command(a, session, home)
    at = command.index("/mcp")
    assert command[at - 2:at + 1] == ["--ro-bind", str(base / x.POINTS), "/mcp"]
    below = command.index("/mcp/r2")
    assert at < below and command[below - 2:below + 1] == ["--bind", str(base / "exchange" / "r2"), "/mcp/r2"]


# --- a server attached to the running start: its mount point is mounted live ------------------------------------------

class FakeLibc:
    """setns, unshare and the mount calls, recorded (as tests/test_workspaces.py fakes them: no kernel needed)."""

    def __init__(self, fail=None):
        self.calls, self.fail = [], fail or {}

    def setns(self, fd, kind):
        self.calls.append(("setns", kind))
        return 0

    def unshare(self, kind):
        self.calls.append(("unshare", kind))
        return 0

    def syscall(self, number, *args):
        self.calls.append(("syscall", number))
        if number in self.fail:
            import ctypes
            ctypes.set_errno(self.fail[number])
            return -1
        if number == 428:  # open_tree
            return os.open("/dev/null", os.O_RDONLY)
        return 0

    def umount2(self, path, flags):
        self.calls.append(("umount2", path, flags))
        return 0


def fake_proc(tmp_path, pids):
    proc = tmp_path / "fakeproc"
    for pid in pids:
        (proc / str(pid) / "ns").mkdir(parents=True)
        for kind in ("user", "mnt"):
            (proc / str(pid) / "ns" / kind).write_text("")
        (proc / str(pid) / "stat").write_text(f"{pid} (x) S " + " ".join(["0"] * 18) + f" {pid}00 0\n")
    return proc


@pytest.fixture
def own_namespaces(monkeypatch):
    """(a fake /proc has no namespace links to compare: every namespace found is the sandbox's own)"""
    monkeypatch.setattr(x.module("workspaces"), "own_namespaces", lambda found, proc=None: list(found["mntns"].values()))


@pytest.fixture
def live(tmp_path, monkeypatch, own_namespaces):
    """A host base with its folder of server r2 and its mount point, a fake /proc with two processes of the sandbox,
    and the sandbox's /mcp (the read-only folder of mount points, as the start mounts it)."""
    base = base_of(tmp_path)
    (base / "exchange" / "r2").mkdir(parents=True)
    points = base / x.POINTS
    (points / "r2").mkdir(parents=True)
    monkeypatch.setattr(x, "AGENT_ROOT", str(points))
    proc = fake_proc(tmp_path, [100, 101])
    request = {"op": "add", "user": 100, "name": "r2", "targets": [100, 101], "source": str(base / "exchange" / "r2"),
               "identity": x.identity(base / "exchange" / "r2"), "base": x.identity(points),
               "placeholder": x.identity(points / "r2"), "starts": {"100": 10000, "101": 10100}}
    return types.SimpleNamespace(base=base, points=points, proc=proc, request=request)


def test_the_helper_clones_the_checked_folder_once_per_namespace_and_mounts_it_on_its_own_mount_point(live):
    c = FakeLibc()
    assert x.helper(live.request, proc=live.proc, c=c) == 0
    kinds = [call[1] for call in c.calls if call[0] in ("setns", "unshare")]
    assert kinds == [x.CLONE_NEWUSER, x.CLONE_NEWNS, x.CLONE_NEWNS, x.CLONE_NEWNS]
    assert [call[1] for call in c.calls if call[0] == "syscall"] == [428, 442, 428, 442, 429, 429]


def test_a_live_attach_mounts_its_own_point_and_asks_nothing_of_the_human(tmp_path, live):
    seen = []

    def runner(command, **options):
        seen.append(json.loads(command[-1]))
        return types.SimpleNamespace(returncode=0, stderr="", stdout="")
    found = {"user": 100, "mntns": {"a": 100, "b": 101}}
    record = {"run": "claude-xr1", "backend": "podman"}
    answer = x.attach_live(record, live.base, "r2", finder=lambda r: found, runner=runner, proc=live.proc)
    assert answer == "mounted"
    (request,) = seen
    assert request["op"] == "add" and request["name"] == "r2" and request["targets"] == [100, 101]
    assert request["source"] == str(live.base / "exchange" / "r2")
    assert request["identity"] == x.identity(live.base / "exchange" / "r2")
    assert request["base"] == x.identity(live.points) and request["placeholder"] == x.identity(live.points / "r2")
    assert request["starts"] == {"100": 10000, "101": 10100}


def test_a_live_attach_makes_the_mount_point_the_start_had_no_use_for(tmp_path, live):
    (live.base / "exchange" / "gitleaks").mkdir()
    seen = []
    runner = lambda command, **options: (seen.append(json.loads(command[-1])),  # noqa: E731
                                         types.SimpleNamespace(returncode=0, stderr="", stdout=""))[1]
    found = {"user": 100, "mntns": {"a": 100}}
    assert x.attach_live({"run": "r"}, live.base, "gitleaks", finder=lambda r: found, runner=runner,
                         proc=live.proc) == "mounted"
    assert (live.points / "gitleaks").is_dir() and not (live.points / "gitleaks").is_symlink()
    assert seen[0]["placeholder"] == x.identity(live.points / "gitleaks")


def test_a_live_attach_of_a_server_without_an_exchange_folder_mounts_nothing(tmp_path, live):
    called = []
    assert x.attach_live({"run": "r"}, live.base, "other", finder=lambda r: {"user": 1, "mntns": {}},
                         runner=lambda *a, **k: called.append(a)) is None
    assert called == [] and not (live.points / "other").exists()


def test_a_live_attach_refuses_a_folder_that_became_a_link_before_it_is_mounted(tmp_path, live):
    (tmp_path / "victim").mkdir()
    (live.base / "exchange" / "r2").rmdir()
    (live.base / "exchange" / "r2").symlink_to(tmp_path / "victim")
    with pytest.raises(ValueError, match="link"):
        x.attach_live({"run": "r"}, live.base, "r2", finder=lambda r: {"user": 1, "mntns": {}},
                      runner=lambda *a, **k: pytest.fail("the helper must not run"))


def test_the_helper_refuses_a_folder_swapped_after_the_check(tmp_path, live):
    folder = live.base / "exchange" / "r2"
    folder.rename(tmp_path / "moved")
    folder.mkdir()  # another folder under the checked name
    c = FakeLibc()
    with pytest.raises(OSError, match="changed after it was checked"):
        x.helper(live.request, proc=live.proc, c=c)
    assert 429 not in [call[1] for call in c.calls if call[0] == "syscall"]
    folder.rmdir()
    folder.symlink_to(tmp_path / "moved")  # a link is never followed
    with pytest.raises(OSError):
        x.helper(live.request, proc=live.proc, c=FakeLibc())


def test_the_helper_mounts_only_on_the_start_s_own_read_only_folder_of_mount_points(tmp_path, live):
    with pytest.raises(OSError, match="not the folder of mount points"):
        x.helper({**live.request, "base": [1, 2]}, proc=live.proc, c=FakeLibc())  # an /mcp that is not the start's
    (live.points / "r2").rmdir()
    (live.points / "r2").symlink_to(tmp_path)  # a mount point the agent made a link: never followed
    c = FakeLibc()
    with pytest.raises(OSError):
        x.helper(live.request, proc=live.proc, c=c)
    assert 429 not in [call[1] for call in c.calls if call[0] == "syscall"]
    with pytest.raises(OSError, match="not a mount point"):
        x.helper({**live.request, "name": "../x"}, proc=live.proc, c=FakeLibc())
    with pytest.raises(OSError, match="not a mount point"):
        x.helper({**live.request, "name": "a b"}, proc=live.proc, c=FakeLibc())


def test_a_namespace_that_has_the_folder_mounted_since_the_start_is_left_as_it_is(tmp_path, live):
    """A server whose folder existed at the start is mounted there already: its mount point shows another folder than
    the placeholder, and nothing is mounted over it (no second mount stacked on the first)."""
    (live.points / "r2").rmdir()  # (what the sandbox's /mcp/r2 is when something is mounted: another folder)
    other = live.points / "r2"
    other.mkdir()
    request = {**live.request, "placeholder": [1, 2]}
    c = FakeLibc()
    assert x.helper(request, proc=live.proc, c=c) == 0
    assert 429 not in [call[1] for call in c.calls if call[0] == "syscall"]


def test_a_process_that_names_another_one_now_is_refused_before_anything_is_entered(live):
    with pytest.raises(OSError, match="process 101 of the sandbox is gone"):
        x.helper({**live.request, "starts": {"100": 10000, "101": 5}}, proc=live.proc, c=FakeLibc())


def test_an_add_that_fails_in_the_second_namespace_is_taken_out_of_the_first(live):
    c = FakeLibc()
    calls = {"n": 0}
    real = c.syscall

    def failing(number, *args):
        if number == 429:
            c.calls.append(("syscall", number))
            calls["n"] += 1
            if calls["n"] == 2:
                import ctypes
                ctypes.set_errno(errno.EPERM)
                return -1
        return real(number, *args)
    c.syscall = failing
    with pytest.raises(OSError, match="Operation not permitted"):
        x.helper(live.request, proc=live.proc, c=c)
    # (back into the first namespace, to take the mount out again: nothing is really mounted by the fake)
    assert c.calls[-1][0] == "setns" and [call[1] for call in c.calls if call[0] == "setns"].count(x.CLONE_NEWNS) == 3


def test_run_helper_names_only_the_sandboxes_own_namespaces_and_their_start_times(tmp_path):
    proc = fake_proc(tmp_path, [100, 101, 102])
    for pid, user in ((100, "user:[1]"), (101, "user:[1]"), (102, "user:[9]")):  # 102: a namespace the agent made
        (proc / str(pid) / "ns" / "user").unlink()
        (proc / str(pid) / "ns" / "user").symlink_to(user)
    seen = []

    def runner(command, **options):
        seen.append(json.loads(command[-1]))
        return types.SimpleNamespace(returncode=0, stderr="", stdout="")
    found = {"user": 100, "mntns": {"a": 100, "b": 101, "c": 102}}
    assert x.run_helper("r2", found, "/h/r2", [1, 2], [3, 4], [5, 6], proc=proc, runner=runner) == (0, "")
    assert seen[0]["targets"] == [100, 101] and seen[0]["starts"] == {"100": 10000, "101": 10100}
    assert x.run_helper("r2", {"user": 100, "mntns": {}}, "/h/r2", [1, 2], [3, 4], [5, 6], proc=proc,
                        runner=runner)[0] == 1


def test_the_helper_runs_as_a_process_of_its_own_with_the_request_as_its_argument():
    out = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox" / "mcp_exchange.py"), "--internal-helper",
                          json.dumps({"op": "add", "name": "../x", "user": 1, "targets": []})],
                         capture_output=True, text=True, timeout=30)
    assert out.returncode == 1 and "not a mount point" in out.stderr


def test_mcp_mounts_the_folder_live_for_a_server_attached_to_a_running_start(tmp_path, monkeypatch):
    """mcp.mount_exchange_live: the start's folder of the server (exchange_base) mounted at /mcp/NAME of the running
    sandbox - after the server's own start made the folder - and said in one line."""
    a = start(tmp_path, key=None)
    a.started_for = {"start": None, "run": "claude-xr1"}
    base = m.exchange_base(a)
    (base / "exchange" / "r2").mkdir(parents=True)
    calls = []
    monkeypatch.setattr(m.exchange_module(), "attach_live",
                        lambda record, where, server, **kw: calls.append((record["run"], where, server)) or "mounted")
    lines = []
    m.mount_exchange_live({"run": "claude-xr1", "backend": "podman"}, a, "r2", out=lines.append)
    assert calls == [("claude-xr1", base, "r2")] and lines == []
    # an instance of the server (NAME.HASH) has its server's folder
    calls.clear()
    m.mount_exchange_live({"run": "claude-xr1", "backend": "podman"}, a, "r2.0a1b2c3d", out=lines.append)
    assert calls == [("claude-xr1", base, "r2")]


def test_a_mount_that_cannot_be_made_is_said_and_never_stops_the_attach(tmp_path, monkeypatch):
    a = start(tmp_path)
    a.started_for = {"start": None, "run": "claude-xr1"}
    (m.exchange_base(a) / "exchange" / "r2").mkdir(parents=True)

    def broken(record, where, server, **kw):
        raise ValueError("no mount namespace of the sandbox found")
    monkeypatch.setattr(m.exchange_module(), "attach_live", broken)
    lines = []
    m.mount_exchange_live({"run": "claude-xr1", "backend": "podman"}, a, "r2", out=lines.append)
    assert len(lines) == 1 and "/mcp/r2" in lines[0] and "no mount namespace of the sandbox found" in lines[0]
    assert "restart" in lines[0]
    # a sandbox of podman machine or of another Podman service cannot have it live: said, not tried
    lines.clear()
    monkeypatch.setattr(m.exchange_module(), "attach_live", lambda *a, **k: pytest.fail("must not run"))
    m.mount_exchange_live({"run": "r", "backend": "podman", "podman_url": "ssh://x"}, a, "r2", out=lines.append)
    assert len(lines) == 1 and "/mcp/r2" in lines[0]


def test_attach_live_and_change_both_mount_the_folder(tmp_path):
    import inspect
    assert "mount_exchange_live(" in inspect.getsource(m.attach_live)
    change = m.change_module()
    assert "mount_exchange_live(" in inspect.getsource(change.change)


# --- the server's side: the folder it is given is the folder that was checked, before its start and after -------------

def serve(tmp_path, command, env, monkeypatch):
    base = Path(rt.tempfile.mkdtemp(prefix="xr-", dir="/tmp"))
    path = base / "s.sock"
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    thread = threading.Thread(target=rt.mcp_serve, args=(str(path), command), daemon=True,
                              kwargs={"cwd": str(tmp_path)})
    thread.start()
    deadline = time.monotonic() + 5
    while not path.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    return path


def ask(path):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(15)
        client.connect(str(path))
        client.sendall(b'{"jsonrpc":"2.0","id":9,"method":"initialize","params":{}}\n')
        return json.loads(client.makefile("rb").readline())


ECHO = ("import sys, json, pathlib\n"
        "pathlib.Path(sys.argv[1]).write_text('started')\n"
        "for line in sys.stdin:\n"
        "    m = json.loads(line)\n"
        "    print(json.dumps({'jsonrpc': '2.0', 'id': m['id'], 'result': {'ok': True}}), flush=True)\n")


def test_a_folder_swapped_while_the_server_starts_stops_the_server_and_its_answer_never_reaches_the_agent(tmp_path,
                                                                                                         monkeypatch):
    """The check before the container starts passes; by the time the server is up (its first line) the folder is
    another one (a link to the host's / put in its place): the server is stopped at once, what it said is dropped and
    the agent is told why - fail closed."""
    folder = tmp_path / "work"
    folder.mkdir()
    info = os.stat(folder)
    mounts = json.dumps([{"path": str(folder), "dev": info.st_dev, "ino": info.st_ino}])
    answers = iter([None, "the folder was swapped for a link while the server started"])
    seen = []

    def swapped(records):
        seen.append(records)
        return next(answers, "late")
    monkeypatch.setattr(rt, "mounts_changed", swapped)
    path = serve(tmp_path, [sys.executable, "-c", ECHO, str(tmp_path / "ran")],
                 {"SANDBOX_AI_MCP_MOUNTS": mounts, "SANDBOX_AI_MCP_NAME": "r2", "SANDBOX_AI_MCP_INSTANCE": "r2"},
                 monkeypatch)
    answer = ask(path)
    assert "result" not in answer and "swapped for a link while the server started" in answer["error"]["message"], answer
    assert len(seen) == 2 and seen[0] == seen[1]  # (before the start and at its first line: the same records)


def test_a_folder_that_stays_what_it_was_serves_as_before(tmp_path, monkeypatch):
    folder = tmp_path / "work"
    folder.mkdir()
    info = os.stat(folder)
    mounts = json.dumps([{"path": str(folder), "dev": info.st_dev, "ino": info.st_ino}])
    path = serve(tmp_path, [sys.executable, "-c", ECHO, str(tmp_path / "ran")], {"SANDBOX_AI_MCP_MOUNTS": mounts},
                 monkeypatch)
    assert ask(path) == {"jsonrpc": "2.0", "id": 9, "result": {"ok": True}}


def test_a_rootfs_server_is_never_bound_to_a_folder_that_is_not_the_one_checked(tmp_path):
    """bwrap resolves the folder it is given by its path: the bridge's record of the folder (device, inode) is checked
    in the same call that builds bwrap's arguments (no link followed), so a folder swapped since is refused there."""
    rootfs = load("mcp_rootfs_exchange_mounts_test", "mcp_rootfs.py")
    folder, other = tmp_path / "work", tmp_path / "other"
    folder.mkdir()
    other.mkdir()
    info = os.stat(folder)
    records = json.dumps([{"path": str(folder), "dev": info.st_dev, "ino": info.st_ino}])
    definition = {"rootfs": {"path": str(tmp_path / "rootfs"), "entrypoint": ["/x"]}, "network": "none",
                  "mounts": [{"target": "/work", "host": str(folder), "mode": "rw"}]}
    environ = {"SANDBOX_AI_MCP_MOUNTS": records}
    args = rootfs.bwrap_args(definition, environ)
    at = args.index("/work")
    assert args[at - 2:at + 1] == ["--bind", str(folder), "/work"]
    folder.rmdir()
    folder.symlink_to(other)  # the agent's swap: a link to another folder in the folder's place
    with pytest.raises(ValueError, match="changed since the server started"):
        rootfs.bwrap_args(definition, environ)
    folder.unlink()
    folder.mkdir()
    (tmp_path / "keep").mkdir()
    if os.stat(folder).st_ino != info.st_ino:
        with pytest.raises(ValueError, match="changed since the server started"):
            rootfs.bwrap_args(definition, environ)


def test_the_guard_inside_firejail_checks_the_flags_of_mcp_and_each_server_folder(tmp_path):
    """host_folders is what runtime.check_mounts judges (nosuid, nodev) after Podman's and Firejail's mounts: /mcp and each
    folder mounted at /mcp/NAME are in it."""
    a = start(tmp_path)
    (base_of(tmp_path) / "exchange" / "r2").mkdir(parents=True)
    folders = s.host_folders(a)
    assert folders["/mcp"] == list(rt.MOUNT_FLAGS) and folders["/mcp/r2"] == list(rt.MOUNT_FLAGS)
    table = ("1 0 0:1 / /mcp rw,nosuid,nodev - tmpfs x rw\n2 0 0:1 / /mcp/r2 rw,nosuid - tmpfs x rw\n")
    assert rt.mounts_lacking(folders, table) == [("/mcp/r2", ["nodev"])]


# --- Bubblewrap: the server is held back on --block-fd until its folders are seen to be the checked ones --------------

FAKE_BWRAP = """#!%(python)s
import json, os, sys
args = sys.argv[1:]
info, block = int(args[args.index("--info-fd") + 1]), int(args[args.index("--block-fd") + 1])
os.write(info, json.dumps({"child-pid": 4242}).encode())
os.close(info)
released = os.read(block, 1)  # b"" where the launcher closed it without releasing
open(%(marker)r, "w").write("released" if released == b"1" else "held")
sys.exit(0 if released == b"1" else 9)
"""


def rootfs_run(tmp_path, monkeypatch, seen_inside):
    """rootfs.run of a server with one folder, against a fake bwrap that waits on --block-fd; SEEN_INSIDE: the folder the
    server's /proc/PID/root/work is (the fake /proc's). (exit status, what the fake bwrap saw: "released" or "held")."""
    rootfs = load("mcp_rootfs_exchange_run_test", "mcp_rootfs.py")
    folder = tmp_path / "work"
    folder.mkdir(exist_ok=True)
    info = os.stat(folder)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    marker = tmp_path / "marker"
    (bin_dir / "bwrap").write_text(FAKE_BWRAP % {"python": sys.executable, "marker": str(marker)})
    (bin_dir / "bwrap").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    fake = tmp_path / "fakeproc" / "4242" / "root"
    fake.mkdir(parents=True, exist_ok=True)
    (fake / "work").symlink_to(seen_inside(folder))
    original = rootfs.started_folders
    monkeypatch.setattr(rootfs, "started_folders",
                        lambda pid, definition, records: original(pid, definition, records, proc=str(tmp_path / "fakeproc")))
    definition = {"rootfs": {"path": str(tmp_path / "rootfs"), "entrypoint": ["/x"]}, "network": "none",
                  "mounts": [{"target": "/work", "host": str(folder), "mode": "rw"}]}
    records = json.dumps([{"path": str(folder), "dev": info.st_dev, "ino": info.st_ino}])
    status = rootfs.run(definition, {"SANDBOX_AI_MCP_MOUNTS": records, "PATH": os.environ["PATH"]})
    return status, marker.read_text() if marker.exists() else None


def test_bubblewrap_releases_the_server_when_its_work_is_the_folder_that_was_checked(tmp_path, monkeypatch):
    assert rootfs_run(tmp_path, monkeypatch, lambda folder: folder) == (0, "released")


def test_bubblewrap_never_releases_a_server_whose_work_is_another_folder(tmp_path, monkeypatch, capsys):
    """bwrap resolved the folder's path by itself; it is not the folder that was checked (the agent put a link there): the
    server is killed on --block-fd, not one instruction of it runs."""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    status, saw = rootfs_run(tmp_path, monkeypatch, lambda folder: elsewhere)
    assert status == 125 and saw in (None, "held")
    assert "not the folder that was checked" in capsys.readouterr().err


def test_a_folder_that_cannot_be_looked_at_in_the_servers_sandbox_is_not_started(tmp_path):
    rootfs = load("mcp_rootfs_exchange_started_test", "mcp_rootfs.py")
    definition = {"mounts": [{"target": "/work", "host": "/x"}]}
    with pytest.raises(ValueError, match="cannot be looked at"):
        rootfs.started_folders(1, definition, [{"path": "/x", "dev": 1, "ino": 2}], proc=str(tmp_path))
