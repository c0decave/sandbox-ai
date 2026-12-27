"""sandbox-ai mcp change: an attached MCP server's limits and folders for a running start (mcp_change.py), the
supervisor's relay switch (control op mcp-switch, runtime.McpRelay.switch)."""
import gc
import importlib.util
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("agent_sandbox_mcp_change_test", "agent_sandbox.py")
m = load("sandbox_mcp_for_change_test", "mcp.py")
c = m.change_module()
c._modules["mcp"] = m  # (the same module the tests patch)
rt = s.RUNTIME
DIGEST = "sha256:" + "a" * 64


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()


def fake_server(directory, answer=True, seen=None):
    """A running MCP server's socket in DIRECTORY: a request is answered with the directory's instance name (tools/list:
    one tool), or never (ANSWER False: a call that stays open). SEEN: a list the methods it received are added to.
    (stop event, thread)."""
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    listener = rt.listen_unix(str(directory / "server.sock"))
    listener.settimeout(0.2)
    stop = threading.Event()

    def serve():
        while not stop.is_set():
            try:
                connection, _ = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                return

            def reply(connection=connection):
                with connection:
                    for line in connection.makefile("rb"):
                        request = json.loads(line)
                        if seen is not None:
                            seen.append(request.get("method"))
                        if "id" in request and answer:
                            result = ({"tools": [{"name": "echo", "inputSchema": {"type": "object"}}],
                                       "instance": directory.parent.name})
                            connection.sendall((json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result})
                                                + "\n").encode())
            threading.Thread(target=reply, daemon=True).start()
        listener.close()
    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    return stop, thread


def ask(path, method="tools/list", ident=5):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(10)
        client.connect(str(path))
        client.sendall((json.dumps({"jsonrpc": "2.0", "id": ident, "method": method, "params": {}}) + "\n").encode())
        line = client.makefile("rb").readline()
        return json.loads(line) if line else None


# --- the supervisor: the relay switched to another instance ----------------------------------------------------------

def test_a_switched_relay_keeps_its_socket_ends_the_open_call_with_why_and_reaches_the_new_instance(tmp_path):
    short = Path(tempfile.mkdtemp(prefix="sw-", dir="/tmp"))
    stops = []
    try:
        old, new = short / "demo" / "sock", short / "demo.1a2b3c4d" / "sock"
        seen = []
        stops += [fake_server(old, answer=False, seen=seen), fake_server(new)]
        relays = rt.McpRelays(run_dir=short / "relays", upstream_dir=short / "up", log=short / "calls.jsonl",
                              live=True)
        relays.open("demo", {"server": "demo", "rules": []}, os.open(old, os.O_PATH | os.O_DIRECTORY))
        relay_socket = relays.run_dir / "demo" / "server.sock"
        answers = []
        waiting = threading.Thread(target=lambda: answers.append(ask(relay_socket, "ping", 9)), daemon=True)
        waiting.start()
        # Open on the old instance once that has the call - not once the relay is connected to it (GitHub CI of
        # 0.2.84: a switch before the relay passed the line on; such a call now reaches the new instance, see below).
        deadline = time.monotonic() + 5
        while "ping" not in seen and time.monotonic() < deadline:
            time.sleep(0.02)
        assert "ping" in seen, "the old instance has the call"
        assert relays.switch("demo", os.open(new, os.O_PATH | os.O_DIRECTORY)) is True
        waiting.join(10)
        error = answers[0]["error"]["message"]
        assert answers[0]["id"] == 9 and "sandbox-ai mcp change" in error and "call it again" in error
        assert relay_socket.exists(), "the agent's bridge connects where it did"
        assert ask(relay_socket)["result"]["instance"] == "demo.1a2b3c4d", "the new instance from now on"
        events = [json.loads(line).get("event") for line in (short / "calls.jsonl").read_text().splitlines()]
        assert "switched" in events
        assert relays.switch("nope", os.open(new, os.O_PATH | os.O_DIRECTORY)) is False
        relays.detach("demo")
    finally:
        for stop, thread in stops:
            stop.set()
            thread.join(5)
        import shutil
        shutil.rmtree(short, ignore_errors=True)


def test_a_connection_that_carried_nothing_yet_when_switched_reaches_the_new_instance():
    """GitHub CI of 0.2.84 (3.11): the relay connects to the server when the agent's connection is accepted, before
    the agent's first line; a switch in between ended that connection with nothing open on it - the request then sent
    was dropped without a word (the agent's bridge, whose first connection had no initialize yet, ended for good). A
    connection that has carried nothing of the agent's is made again for the new instance instead."""
    short = Path(tempfile.mkdtemp(prefix="sw-", dir="/tmp"))
    stops = []
    try:
        old, new = short / "demo" / "sock", short / "demo.1a2b3c4d" / "sock"
        stops += [fake_server(old), fake_server(new)]
        relays = rt.McpRelays(run_dir=short / "relays", upstream_dir=short / "up", log=short / "calls.jsonl",
                              live=True)
        relays.open("demo", {"server": "demo", "rules": []}, os.open(old, os.O_PATH | os.O_DIRECTORY))
        relay_socket = relays.run_dir / "demo" / "server.sock"
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(10)
            client.connect(str(relay_socket))
            deadline = time.monotonic() + 5
            while not relays.relays["demo"].upstreams and time.monotonic() < deadline:
                time.sleep(0.02)
            assert relays.relays["demo"].upstreams, "the relay connected to the old instance"
            assert relays.switch("demo", os.open(new, os.O_PATH | os.O_DIRECTORY)) is True
            time.sleep(0.2)  # (the switch has ended what it ends)
            lines = client.makefile("rb")
            for ident in (9, 10):
                client.sendall((json.dumps({"jsonrpc": "2.0", "id": ident, "method": "tools/list", "params": {}})
                                + "\n").encode())
                answer = json.loads(lines.readline() or b"null")
                assert answer and answer["id"] == ident and answer["result"]["instance"] == "demo.1a2b3c4d", answer
        relays.detach("demo")
    finally:
        for stop, thread in stops:
            stop.set()
            thread.join(5)
        import shutil
        shutil.rmtree(short, ignore_errors=True)


def test_a_call_the_relay_had_not_passed_on_yet_when_switched_reaches_the_new_instance(monkeypatch):
    """The window of GitHub CI of 0.2.84 (3.11) held open: the agent's line is at the relay, which has connected to the
    old instance but not yet passed the line on, when the switch comes. It ended the connection without an answer (the
    agent's read found its end, no line); the call reaches the new instance now."""
    short = Path(tempfile.mkdtemp(prefix="sw-", dir="/tmp"))
    stops, held, release = [], threading.Event(), threading.Event()
    line_of = rt.McpConnection.client_line

    def slow(self, line):
        held.set()
        release.wait(10)
        return line_of(self, line)
    monkeypatch.setattr(rt.McpConnection, "client_line", slow)
    try:
        old, new = short / "demo" / "sock", short / "demo.1a2b3c4d" / "sock"
        stops += [fake_server(old), fake_server(new)]
        relays = rt.McpRelays(run_dir=short / "relays", upstream_dir=short / "up", log=short / "calls.jsonl",
                              live=True)
        relays.open("demo", {"server": "demo", "rules": []}, os.open(old, os.O_PATH | os.O_DIRECTORY))
        relay_socket = relays.run_dir / "demo" / "server.sock"
        answers = []
        waiting = threading.Thread(target=lambda: answers.append(ask(relay_socket, "tools/list", 9)), daemon=True)
        waiting.start()
        assert held.wait(5), "the relay has the agent's line"
        assert relays.relays["demo"].upstreams, "and its connection to the old instance"
        assert relays.switch("demo", os.open(new, os.O_PATH | os.O_DIRECTORY)) is True
        time.sleep(0.2)  # (the relay's read of the old instance ends: the switch reached it)
        release.set()
        waiting.join(10)
        assert answers and answers[0] and answers[0]["id"] == 9, answers
        assert answers[0]["result"]["instance"] == "demo.1a2b3c4d", answers
        relays.detach("demo")
    finally:
        release.set()
        for stop, thread in stops:
            stop.set()
            thread.join(5)
        import shutil
        shutil.rmtree(short, ignore_errors=True)


def test_an_unused_connection_whose_new_instance_cannot_be_reached_answers_the_call_with_why():
    """The connection a switch found unused cannot be made again (the new instance is gone already): the agent's
    request is answered with the switch and the reason, never with a closed connection."""
    short = Path(tempfile.mkdtemp(prefix="sw-", dir="/tmp"))
    stops = []
    try:
        old, gone = short / "demo" / "sock", short / "demo.1a2b3c4d" / "sock"
        stops += [fake_server(old)]
        gone.mkdir(parents=True)
        relays = rt.McpRelays(run_dir=short / "relays", upstream_dir=short / "up", log=short / "calls.jsonl",
                              live=True)
        relays.open("demo", {"server": "demo", "rules": []}, os.open(old, os.O_PATH | os.O_DIRECTORY))
        relay_socket = relays.run_dir / "demo" / "server.sock"
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(10)
            client.connect(str(relay_socket))
            deadline = time.monotonic() + 5
            while not relays.relays["demo"].upstreams and time.monotonic() < deadline:
                time.sleep(0.02)
            assert relays.switch("demo", os.open(gone, os.O_PATH | os.O_DIRECTORY)) is True
            time.sleep(0.2)  # (the relay found the new instance unreachable)
            client.sendall(b'{"jsonrpc": "2.0", "id": 9, "method": "tools/list", "params": {}}\n')
            answer = json.loads(client.makefile("rb").readline() or b"null")
        assert answer and answer["id"] == 9, answer
        error = answer["error"]["message"]
        assert "sandbox-ai mcp change" in error and "its new instance cannot be reached" in error, error
        relays.detach("demo")
    finally:
        for stop, thread in stops:
            stop.set()
            thread.join(5)
        import shutil
        shutil.rmtree(short, ignore_errors=True)


def relay_with(short, *instances):
    """Fake servers for INSTANCES (directory names under SHORT) and a live relay "demo" reaching the first:
    (relays, relay socket, {name: socket directory}, stops)."""
    dirs = {name: short / name / "sock" for name in instances}
    stops = [fake_server(directory) for directory in dirs.values()]
    relays = rt.McpRelays(run_dir=short / "relays", upstream_dir=short / "up", log=short / "calls.jsonl", live=True)
    relays.open("demo", {"server": "demo", "rules": []}, os.open(dirs[instances[0]], os.O_PATH | os.O_DIRECTORY))
    return relays, relays.run_dir / "demo" / "server.sock", dirs, stops


def connected(client, relays, relay_socket):
    """CLIENT connected to the relay, and the relay to its server (nothing of the client's carried yet)."""
    client.settimeout(10)
    client.connect(str(relay_socket))
    deadline = time.monotonic() + 5
    while not relays.relays["demo"].upstreams and time.monotonic() < deadline:
        time.sleep(0.02)
    assert relays.relays["demo"].upstreams, "the relay connected to the old instance"


def stopped(stops, short):
    for stop, thread in stops:
        stop.set()
        thread.join(5)
    import shutil
    shutil.rmtree(short, ignore_errors=True)


def test_a_second_switch_while_an_unused_connection_is_made_again_reaches_the_newest_instance(monkeypatch):
    """Review of 3dcdbeec0: an unused connection is being made again for the instance of a first switch (its connect
    held open here) when a second switch comes; the connection made for the first instance was kept and the switch
    forgotten - the agent's calls reached the instance the human had just replaced (its limits, its folders), or a
    stopped one. It is made again for the newest instance."""
    module = rt.McpRelay.renewal.__globals__
    real = module["connect_socket_file"]
    entered, release = threading.Event(), threading.Event()

    def slow(sock, name, dir_fd=None, timeout=5):
        real(sock, name, dir_fd, timeout)
        entered.set()
        release.wait(10)  # connected to the first switch's instance, not yet in the place of the old connection
    short = Path(tempfile.mkdtemp(prefix="sw-", dir="/tmp"))
    stops = []
    try:
        relays, relay_socket, dirs, stops = relay_with(short, "demo", "demo.mid", "demo.new")
        with socket.socket(socket.AF_UNIX) as client:
            connected(client, relays, relay_socket)
            monkeypatch.setitem(module, "connect_socket_file", slow)
            assert relays.switch("demo", os.open(dirs["demo.mid"], os.O_PATH | os.O_DIRECTORY)) is True
            assert entered.wait(5), "the connection is being made again for demo.mid"
            monkeypatch.setitem(module, "connect_socket_file", real)
            assert relays.switch("demo", os.open(dirs["demo.new"], os.O_PATH | os.O_DIRECTORY)) is True
            release.set()
            client.sendall(b'{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}\n')
            answer = json.loads(client.makefile("rb").readline() or b"null")
        assert answer and answer["id"] == 1 and answer["result"]["instance"] == "demo.new", answer
        relays.detach("demo")
    finally:
        release.set()
        stopped(stops, short)


def test_a_closed_mcp_socket_leaves_no_descriptor_open_without_the_garbage_collector():
    """Review of 3dcdbeec0: its two directions refer to it (a cycle), and close() closed only the socket - the
    reader made of it kept the descriptor until a run of the cycle collector: one descriptor per connection."""
    short = Path(tempfile.mkdtemp(prefix="fd-", dir="/tmp"))
    listener = rt.listen_unix(str(short / "server.sock"))
    gc.disable()
    try:
        before = len(os.listdir("/proc/self/fd"))
        for _ in range(50):
            made = rt.McpSocket(short / "server.sock")
            peer, _ = listener.accept()
            peer.close()
            made.stdin.close()
            made.wait()
            made.close()
            del made
        left = len(os.listdir("/proc/self/fd")) - before
    finally:
        gc.enable()
        listener.close()
        import shutil
        shutil.rmtree(short, ignore_errors=True)
    assert left <= 2, f"{left} descriptors left open by 50 closed connections"


def waiting_in(function):
    """A thread of this process waits on a condition inside FUNCTION."""
    for frame in sys._current_frames().values():
        names = []
        while frame is not None:
            names.append(frame.f_code.co_name)
            frame = frame.f_back
        if function in names and names[0] in ("wait", "wait_for"):
            return True
    return False


def test_an_unused_connection_is_made_again_once_when_both_sides_find_it_switched(monkeypatch):
    """Review of 3dcdbeec0: the side reading the server's answers finds the switch at once, the side writing the
    agent's request when it comes - both made the connection again, and the loser's connection was closed after the
    new instance had taken it (one more server process per connection). One side makes it, the other waits for it."""
    renewal, calls = rt.McpRelay.renewal, []

    def counted(self):
        calls.append(threading.current_thread().name)
        if len(calls) == 1:  # the first is held until the other side asked as well, or waits for this one
            deadline = time.monotonic() + 10
            while len(calls) < 2 and not waiting_in("carrying") and time.monotonic() < deadline:
                time.sleep(0.01)
        return renewal(self)
    monkeypatch.setattr(rt.McpRelay, "renewal", counted)
    short = Path(tempfile.mkdtemp(prefix="sw-", dir="/tmp"))
    stops = []
    try:
        relays, relay_socket, dirs, stops = relay_with(short, "demo", "demo.new")
        with socket.socket(socket.AF_UNIX) as client:
            connected(client, relays, relay_socket)
            assert relays.switch("demo", os.open(dirs["demo.new"], os.O_PATH | os.O_DIRECTORY)) is True
            deadline = time.monotonic() + 5
            while not calls and time.monotonic() < deadline:
                time.sleep(0.01)
            assert calls, "the reading side makes the connection again"
            client.sendall(b'{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}\n')
            answer = json.loads(client.makefile("rb").readline() or b"null")
        assert answer and answer["id"] == 1 and answer["result"]["instance"] == "demo.new", answer
        assert len(calls) == 1, calls
        relays.detach("demo")
    finally:
        stopped(stops, short)


def test_an_unreachable_new_instance_answers_the_call_once_and_logs_why_not_a_broken_pipe():
    """Review of 3dcdbeec0: the agent's request was written into the old, shut connection - the relay logged its end
    as BrokenPipeError, and only the reading side's end answered the call. The write ends it with why: one answer,
    naming the change and the reason, and the log says the same."""
    short = Path(tempfile.mkdtemp(prefix="sw-", dir="/tmp"))
    stops = []
    try:
        relays, relay_socket, dirs, stops = relay_with(short, "demo")
        gone = short / "demo.1a2b3c4d" / "sock"
        gone.mkdir(parents=True)
        with socket.socket(socket.AF_UNIX) as client:
            connected(client, relays, relay_socket)
            upstream = next(iter(relays.relays["demo"].upstreams))
            assert relays.switch("demo", os.open(gone, os.O_PATH | os.O_DIRECTORY)) is True
            deadline = time.monotonic() + 5
            while not upstream.unreachable and time.monotonic() < deadline:
                time.sleep(0.01)
            assert upstream.unreachable, "the reading side found the new instance unreachable"
            client.sendall(b'{"jsonrpc": "2.0", "id": 9, "method": "tools/list", "params": {}}\n')
            lines = client.makefile("rb")
            answer = json.loads(lines.readline() or b"null")
            rest = lines.read()
        assert answer and answer["id"] == 9, answer
        error = answer["error"]["message"]
        assert "sandbox-ai mcp change" in error and "its new instance cannot be reached" in error, error
        assert rest == b"", rest
        relays.detach("demo")
        records = [json.loads(line) for line in (short / "calls.jsonl").read_text().splitlines() if line.strip()]
        ended = [record for record in records if record.get("event") == "connection-ended"]
        assert not any("BrokenPipe" in str(record.get("why")) for record in ended), ended
        assert ended and all("its new instance cannot be reached" in str(record.get("why")) for record in ended), ended
    finally:
        stopped(stops, short)



def test_a_closed_connection_a_switch_found_unused_ends_the_write_instead_of_spinning(tmp_path):
    """close() without the agent's end passed on first (no caller does that today): carrying() ends the write with
    why rather than looping on a connection that will never be made again."""
    path = str(tmp_path / "s.sock")
    listening = rt.listen_unix(path)
    try:
        connection = rt.McpSocket(path)
        listening.accept()[0].close()
        connection.renew = lambda: pytest.fail("a closed connection is not made again")
        connection.stale = "switched"
        connection.close()
        outcome = []

        def write():
            try:
                outcome.append(connection.carrying())
            except ConnectionAbortedError as exc:
                outcome.append(exc)
        thread = threading.Thread(target=write, daemon=True)
        thread.start()
        thread.join(5)
        assert not thread.is_alive(), "carrying() spins on a closed connection"
        assert isinstance(outcome[0], ConnectionAbortedError), outcome
    finally:
        listening.close()


def test_a_starts_own_relay_reached_by_its_mount_is_switched_too(tmp_path):
    """A server of the start's options: its relay reaches the socket mounted at UPSTREAM_DIR/NAME until a switch."""
    short = Path(tempfile.mkdtemp(prefix="sw-", dir="/tmp"))
    stops = []
    try:
        mounted, new = short / "up" / "demo", short / "demo.1a2b3c4d" / "sock"
        stops += [fake_server(mounted), fake_server(new)]
        relays = rt.McpRelays(run_dir=short / "relays", upstream_dir=short / "up", log=short / "calls.jsonl",
                              live=True)
        relays.open("demo", {"server": "demo", "rules": []})
        relay_socket = relays.run_dir / "demo" / "server.sock"
        assert ask(relay_socket)["result"]["instance"] == "up"
        assert relays.switch("demo", os.open(new, os.O_PATH | os.O_DIRECTORY))
        assert ask(relay_socket)["result"]["instance"] == "demo.1a2b3c4d"
        relays.detach("demo")
        # A run without the place for live relays (an older start) switches nothing.
        older = rt.McpRelays(run_dir=short / "relays2", upstream_dir=short / "up", log=short / "c2.jsonl")
        with pytest.raises(ValueError, match="restart it"):
            older.switch("demo", os.open(new, os.O_PATH | os.O_DIRECTORY))
    finally:
        for stop, thread in stops:
            stop.set()
            thread.join(5)
        import shutil
        shutil.rmtree(short, ignore_errors=True)


def test_the_control_op_holds_the_policy_and_the_mode_and_takes_only_a_detached_folder(tmp_path, monkeypatch):
    relays = rt.McpRelays(run_dir=tmp_path / "relays", log=tmp_path / "calls.jsonl", live=True)
    folder = tmp_path / "sock"
    folder.mkdir()
    request = {"op": "mcp-switch", "name": "demo", "options": ["--mcp-limits"]}
    with pytest.raises(ValueError, match="--mcp-limits is not allowed by the administrator's policy"):
        rt.mcp_control(request, relays, [os.open(folder, os.O_PATH | os.O_DIRECTORY)], forbid=["--mcp-limits"])
    with pytest.raises(ValueError, match="--mcp-mount widens the security mode paranoid"):
        rt.mcp_control({**request, "options": ["--mcp-mount"]}, relays, [os.open(folder, os.O_PATH | os.O_DIRECTORY)],
                       mode={"name": "paranoid", "refuses": ["--mcp-mount"]})
    with pytest.raises(ValueError, match="mcp-switch takes the server's socket directory as one descriptor"):
        rt.mcp_control(request, relays, [])
    with pytest.raises(ValueError, match="no detached copy"):
        rt.mcp_control(request, relays, [os.open(folder, os.O_PATH | os.O_DIRECTORY)])
    monkeypatch.setattr(rt, "detached_root", lambda fd: True)
    assert rt.mcp_control(request, relays, [os.open(folder, os.O_PATH | os.O_DIRECTORY)])["switched"] is False


# --- the host's command ------------------------------------------------------------------------------------------------

def brain(tmp_path):
    """An image server with one folder (/data, writable) besides the built-in demo (a command server)."""
    default = tmp_path / "brains" / "default"
    default.mkdir(parents=True, exist_ok=True)
    (tmp_path / "cfg/sandbox-ai").mkdir(parents=True, exist_ok=True)
    (tmp_path / "cfg/sandbox-ai/mcp.json").write_text(json.dumps({
        "brain": {"image": f"ghcr.io/a/engram@{DIGEST}", "network": "none",
                  "mounts": [{"target": "/data", "host": str(default), "mode": "rw"}]},
        "ro": {"image": f"ghcr.io/a/ro@{DIGEST}", "network": "none",
               "mounts": [{"target": "/data", "host": str(default), "mode": "ro"}]}}))


@pytest.fixture
def live(tmp_path, monkeypatch):
    """A kept start "web" (claude) whose run is registered and running with a real supervisor on its control socket,
    the server SERVER relayed to it; servers that "start" by listening on their instance's socket folder."""
    short = Path(tempfile.mkdtemp(prefix="chg-", dir="/tmp"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(short))
    monkeypatch.setenv("XDG_STATE_HOME", str(short / "state"))
    starts = m.starts_module()
    sessions, net = starts.module("sessions"), m.net_module()
    monkeypatch.setattr(sessions, "PROC", tmp_path / "proc")
    monkeypatch.setattr(net, "USER_RUNTIME", tmp_path / "run-user")
    monkeypatch.setattr(starts.module("net"), "USER_RUNTIME", tmp_path / "run-user")
    monkeypatch.setattr(m.launcher(), "load_policy", lambda path=None: {})
    brain(tmp_path)
    folder = tmp_path / "projects" / "web"
    folder.mkdir(parents=True)
    stops, started, stopped, supervisors = [], [], [], []

    def ensure_running(name, a, vpn=None):
        instance, _definition, digest, _note = m.start_instance(name, a)
        m.remember_instance(a, name, instance)
        sock = s.mcp_socket_dir(instance)
        if (sock / "server.sock").exists():
            return "running"
        m.save_state(instance, {"definition": digest})
        stops.append(fake_server(sock))
        started.append(instance)
        return "started"
    monkeypatch.setattr(m, "ensure_running", ensure_running)
    monkeypatch.setattr(m, "status", lambda name: "running" if (s.mcp_socket_dir(name) / "server.sock").exists()
                        else "stopped")
    monkeypatch.setattr(m, "stop_locked", lambda name, timeout=30, quiet=False: stopped.append(name))
    monkeypatch.setattr(m, "socket_dir_handle", lambda record, directory, identity: os.open(
        directory, os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC))
    monkeypatch.setattr(rt, "detached_root", lambda fd: True)

    def make(key="web", server="demo", options=(), record=None, forbid=(), mode=None, attach=True):
        directory = sessions.session_dir(key)
        for path in (directory, directory / "home", directory / "tmux"):
            path.mkdir(parents=True, exist_ok=True)
        pid = 4100 + len(supervisors)
        entry = tmp_path / "proc" / str(pid)
        entry.mkdir(parents=True)
        (entry / "cmdline").write_bytes(b"\0".join(os.fsencode(str(part)) for part in [
            "python3", "agent_sandbox.py", "--tmux-socket-dir", directory / "tmux"]) + b"\0")
        (entry / "stat").write_text(f"{pid} (python3) S 1 1 1 0 -1\n")
        sessions.save(key, {"agent": "claude", "options": ["--backend", "podman", "--mcp", server, *options],
                            "agent_args": [], "backend": "podman", "workspace": str(folder), "cwd": str(folder),
                            "created": "2026-11-01T10:00:00Z", "pod": f"agent-session-{key}", "pid": pid,
                            "started": "2026-11-02T09:30:00Z"})
        run = s.runs_dir() / f"session-{key}"
        run.mkdir(parents=True)
        log_dir = tmp_path / f"logs-{key}"
        log_dir.mkdir()
        relays = rt.McpRelays(run_dir=short / f"relays-{key}", log=short / f"calls-{key}.jsonl", live=True)
        a = m.start_arguments(sessions.load(key))
        linked = "--mcp-service" in options  # (its instance is the run's: here just a socket of the server's name)
        instance = (server if linked else m.start_instance(server, a)[0]) if attach else None
        if attach and linked:
            stops.append(fake_server(s.mcp_socket_dir(server)))
        elif attach:
            ensure_running(server, a)
        if attach:
            relays.open(server, {"server": server, "rules": []},
                        os.open(s.mcp_socket_dir(instance), os.O_PATH | os.O_DIRECTORY))
        (run / "run.json").write_text(json.dumps({
            "run": f"session-{key}", "agent": "claude", "kind": "agent", "backend": "podman", "workspace": str(folder),
            "pid": os.getpid(), "start": key, "session": f"agent-session-{key}", "log_dir": str(log_dir),
            "mcp_servers": [server] if attach else [], "mcp_live": True, "mcp_switch": True,
            **({"mcp_instances": {server: instance}} if attach and instance != server else {}),
            "mode": {"name": "medium", "refuses": []}, **(record or {})}))
        stop = threading.Event()
        network = rt.RuntimeNetwork({}, None, lambda script: None)
        thread = threading.Thread(target=rt.control_server, args=(run / "control.sock", network, stop, list(forbid),
                                                                  mode, None, relays), daemon=True)
        thread.start()
        deadline = time.monotonic() + 5
        while not (run / "control.sock").exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        supervisors.append((stop, thread, relays))
        return run, relays
    said = []
    yield SimpleNamespace(make=make, said=said, out=said.append, started=started, stopped=stopped, sessions=sessions,
                          folder=folder, short=short)
    for stop, thread, relays in supervisors:
        for name in relays.names():
            relays.detach(name)
        stop.set()
        thread.join(5)
    for stop, thread in stops:
        stop.set()
        thread.join(5)
    import shutil
    shutil.rmtree(short, ignore_errors=True)


def start_plan(live, name, *option):
    """The instance and definition a start of "web" with OPTION on its command line reaches (the launcher's parse,
    as a start parses it)."""
    a = s.parse_args(["claude", "--backend", "podman", "--mcp", name, "--workspace", str(live.folder), *option])
    a.mcp_workspace = m.start_workspace(a)
    instance, definition, _digest = m.start_definition(name, a)
    return instance, definition


def test_new_limits_restart_only_this_starts_instance_as_a_start_with_them_reaches_it(live):
    run, relays = live.make()
    assert ask(relays.run_dir / "demo" / "server.sock")["result"]["instance"] == "demo"
    result = c.change("demo", "web", limits="memory=2g,pids=256", out=live.out)
    instance, _ = start_plan(live, "demo", "--mcp-limits", "demo:memory=2g,pids=256")
    assert instance.startswith("demo.") and result["instance"] == instance and result["changed"]
    assert live.started[-1] == instance
    assert ask(relays.run_dir / "demo" / "server.sock")["result"]["instance"] == instance, "the relay reaches it"
    record = json.loads((run / "run.json").read_text())
    assert record["mcp_instances"] == {"demo": instance} and record["mcp_servers"] == ["demo"]
    assert record["components_added"][-1]["option"] == ["--mcp-limits", "demo:memory=2g,pids=256"]
    assert live.stopped == [], "demo itself is every other start's: never stopped"
    assert "--mcp-limits" not in live.sessions.load("web")["options"], "not kept without --keep"
    assert "sandbox-ai keep web" in live.said[-1]
    history = m.starts_module().history("web")
    assert history[-1]["event"] == "component-change" and "memory=2g" in history[-1]["note"]
    activity = (Path(record["log_dir"]) / "activity.jsonl").read_text()
    assert "changed by the human while it runs" in activity
    # The same again: nothing restarts.
    again = c.change("demo", "web", limits="memory=2g", out=live.out)
    assert not again["changed"] and again["instance"] == instance
    # Other limits: another instance, and the one before (its own, no other start's) stopped.
    third = c.change("demo", "web", limits="memory=4g", keep=True, out=live.out)
    assert third["stopped_before"] and live.stopped == [instance]
    assert third["option"] == ["--mcp-limits", "demo:memory=4g,pids=256"], "the later value over the earlier one"
    options = live.sessions.load("web")["options"]
    assert options[-2:] == ["--mcp-limits", "demo:memory=4g,pids=256"] and options.count("--mcp-limits") == 1


def test_the_instance_before_serves_another_start_that_reaches_it(live):
    live.make("one", options=("--mcp-limits", "demo:memory=2g"))
    live.make("two", options=("--mcp-limits", "demo:memory=2g"))
    shared = json.loads((s.runs_dir() / "session-one" / "run.json").read_text())["mcp_instances"]["demo"]
    result = c.change("demo", "one", limits="memory=3g", out=live.out)
    assert result["changed"] and not result["stopped_before"] and live.stopped == []
    assert f"{shared}, serves its other starts on" in result["message"]


def test_a_folder_of_its_own_as_a_start_with_mcp_mount_and_what_a_start_refuses(live, tmp_path):
    run, relays = live.make(server="brain")
    mine = tmp_path / "brains" / "web"
    result = c.change("brain", "web", mounts=[f"/data={mine}"], out=live.out)
    instance, definition = start_plan(live, "brain", "--mcp-mount", f"brain:/data={mine}")
    assert result["instance"] == instance and mine.is_dir(), "a writable folder made, as at a start"
    assert definition["mounts"][0]["host"] == str(mine)
    assert ask(relays.run_dir / "brain" / "server.sock")["result"]["instance"] == instance
    with pytest.raises(c.Refused, match="the server mounts /data, not /etc"):
        c.change("brain", "web", mounts=[f"/etc={mine}"], out=live.out)
    live.make("rox", server="ro")
    with pytest.raises(c.Refused, match="mounts it read-only; a start does not make it writable"):
        c.change("ro", "rox", mounts=[f"/data={mine}:rw"], out=live.out)
    live.make("cmd")
    with pytest.raises(c.Refused, match="defined with a command"):
        c.change("demo", "cmd", mounts=[f"/data={mine}"], out=live.out)


def test_every_refusal_says_why_and_changes_nothing(live, monkeypatch):
    run, relays = live.make()
    with pytest.raises(c.Refused, match="give what changes"):
        c.change("demo", "web", out=live.out)
    with pytest.raises(c.Refused, match="does not reach the MCP server web-search now: attach it first"):
        c.change("web-search", "web", limits="memory=1g", out=live.out)
    with pytest.raises(c.Refused, match="--mcp-limits demo"):
        c.change("demo", "web", limits="memory=lots", out=live.out)
    # An older run: the exact restart.
    live.make("old", record={"mcp_switch": False})
    with pytest.raises(c.Refused) as caught:
        c.change("demo", "old", limits="memory=1g", out=live.out)
    assert caught.value.code == "restart"
    assert caught.value.restart == ["resume", "old", "--restart", "--mcp-limits", "demo:memory=1g"]
    assert "sandbox-ai resume old --restart --mcp-limits demo:memory=1g" in str(caught.value)
    # The administrator's policy, as at a start, and the supervisor's own.
    monkeypatch.setattr(m.launcher(), "load_policy", lambda path=None: {"forbid": ["--mcp-limits"]})
    with pytest.raises(c.Refused, match="--mcp-limits.*policy"):
        c.change("demo", "web", limits="memory=1g", out=live.out)
    monkeypatch.setattr(m.launcher(), "load_policy", lambda path=None: {})
    live.make("guarded", forbid=["--mcp-limits"])
    with pytest.raises(c.Refused, match="its supervisor: .*--mcp-limits is not allowed"):
        c.change("demo", "guarded", limits="memory=1g", out=live.out)
    record = json.loads((s.runs_dir() / "session-guarded" / "run.json").read_text())
    assert "mcp_instances" not in record and "components_added" not in record
    # A helper's server and a linked one.
    with pytest.raises(c.Refused, match="a helper's: it takes no limits or folders"):
        c.plan(SimpleNamespace(project_document=None, helper_definitions={"helper-x": {"helper": "codex"}}),
               "helper-x")
    live.make("linked", options=("--service", "redis", "--mcp-service", "demo:URL=redis:6379"))
    with pytest.raises(c.Refused) as caught:
        c.change("demo", "linked", limits="memory=1g", out=live.out)
    assert caught.value.code == "restart" and "--mcp-service" in str(caught.value), str(caught.value)
    assert json.loads((run / "run.json").read_text()).get("components_added") is None


def test_the_command_and_its_json(live, capsys, monkeypatch):
    # (cpus=2 is a change only where the default - half the host's CPUs - is not 2: a 4-CPU CI runner's is, 2026-12-02)
    monkeypatch.setattr(m, "host_cpus_default", lambda: "1")
    live.make()
    said = []
    assert c.main(["demo", "web", "--limits", "cpus=2", "--json"], out=said.append) == 0
    data = json.loads(said[-1])
    assert data["ok"] and data["changed"] and data["option"] == ["--mcp-limits", "demo:cpus=2"]
    assert c.main(["demo", "nowhere", "--limits", "cpus=2", "--json"], out=said.append) == 1
    assert json.loads(said[-1])["ok"] is False
    assert m.cli(["change", "demo", "web", "--limits", "cpus=2"]) == 0
    assert "already" in capsys.readouterr().out


def test_keep_offers_the_change_for_the_project_file(live):
    run, _ = live.make()
    c.change("demo", "web", limits="memory=2g", out=live.out)
    keep = m.starts_module().module("keep")
    record = {**json.loads((run / "run.json").read_text()), "directory": str(run)}
    items = [item for item in keep.extra_items({"name": "web"}, record) if item["kind"] == "mcp"]
    assert any(item["option"] == ["--mcp-limits", "demo:memory=2g"] for item in items)


def test_review24_an_instance_started_for_a_change_the_supervisor_refuses_is_stopped_again(live):
    """Review 24h: the instance a change starts (ensure_running) before the supervisor's switch refuses it (its policy,
    its mode, it does not answer) served nobody and ran on - it is stopped again (never one another start reaches)."""
    live.make("guarded", forbid=["--mcp-limits"])
    with pytest.raises(c.Refused, match="its supervisor: .*--mcp-limits is not allowed"):
        c.change("demo", "guarded", limits="memory=1g", out=live.out)
    started = live.started[-1]
    assert started.startswith("demo.") and live.stopped == [started]
    # One that another start reaches stays.
    live.make("other", options=("--mcp-limits", "demo:memory=3g"))
    shared = json.loads((s.runs_dir() / "session-other" / "run.json").read_text())["mcp_instances"]["demo"]
    with pytest.raises(c.Refused, match="its supervisor"):
        c.change("demo", "guarded", limits="memory=3g", out=live.out)
    assert shared not in live.stopped


def test_a_folder_given_back_to_its_default_leaves_no_option():
    """Live 0.2.55: `mcp change radare2 RUN --mount /work=default` was refused; default takes the start's own folder
    back, so the options kept for the server (effective_words, what --keep writes) name none for that target."""
    a = s.parse_args(["codex", "--mcp", "radare2", "--mcp-mount", "radare2:/work=/srv/bins:ro",
                      "--mcp-mount", "radare2:/work=default"])
    assert c.effective_words(a, "radare2") == []
    assert c.words("radare2", None, ["/work=default"]) == ["--mcp-mount", "radare2:/work=default"]


def test_the_agents_bridge_reaches_the_new_instance_without_a_restart_of_the_agent(tmp_path):
    """Live 0.2.60 (Codex, radare2): after `mcp change` every call answered "Transport closed": the switch ended the
    bridge's connection, the bridge ended with it, and an agent never starts an MCP server's stdio command again. The
    bridge connects again, replays the agent's initialize (its answer stays with the bridge) and initialized, says the
    tools may have changed (notifications/tools/list_changed), and the agent's next call reaches the new instance."""
    import queue
    import subprocess
    import sys
    short = Path(tempfile.mkdtemp(prefix="sw-", dir="/tmp"))
    stops, bridge = [], None
    try:
        old, new = short / "demo" / "sock", short / "demo.1a2b3c4d" / "sock"
        stops += [fake_server(old), fake_server(new)]
        relays = rt.McpRelays(run_dir=short / "relays", upstream_dir=short / "up", log=short / "calls.jsonl",
                              live=True)
        relays.open("demo", {"server": "demo", "rules": []}, os.open(old, os.O_PATH | os.O_DIRECTORY))
        relay_socket = relays.run_dir / "demo" / "server.sock"
        bridge = subprocess.Popen([sys.executable, "-I", str(ROOT / "sandbox" / "runtime.py"), "--internal-mcp-bridge",
                                   str(relay_socket)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        lines = queue.Queue()
        threading.Thread(target=lambda: [lines.put(json.loads(line)) for line in bridge.stdout], daemon=True).start()

        def send(message):
            bridge.stdin.write((json.dumps({"jsonrpc": "2.0", **message}) + "\n").encode())
            bridge.stdin.flush()

        send({"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                                          "clientInfo": {"name": "codex", "version": "1"}}})
        assert lines.get(timeout=10)["result"]["instance"] == "demo"
        send({"method": "notifications/initialized"})
        send({"id": 2, "method": "tools/list", "params": {}})
        assert lines.get(timeout=10)["result"]["instance"] == "demo"
        assert relays.switch("demo", os.open(new, os.O_PATH | os.O_DIRECTORY)) is True
        changed = lines.get(timeout=10)
        assert changed == {"jsonrpc": "2.0", "method": "notifications/tools/list_changed"}, changed
        send({"id": 3, "method": "tools/list", "params": {}})
        answer = lines.get(timeout=10)
        assert answer["id"] == 3 and answer["result"]["instance"] == "demo.1a2b3c4d", answer
        assert bridge.poll() is None, "the bridge goes on"
        assert lines.empty(), "the replayed initialize's answer is the bridge's"
        bridge.stdin.close()
        assert bridge.wait(10) == 0, "the agent's end of its input still ends the bridge"
        relays.detach("demo")
    finally:
        if bridge and bridge.poll() is None:
            bridge.kill()
        for stop, thread in stops:
            stop.set()
            thread.join(5)
        import shutil
        shutil.rmtree(short, ignore_errors=True)


def test_a_connection_made_while_the_relay_is_switched_reaches_the_new_instance():
    """review 2026-12-03 r1: McpRelay.connect makes its connection (it may wait for the server) without the lock; a switch in
    that time ended only the connections already made, and this one served the agent from the old instance."""
    from types import SimpleNamespace
    gateway = SimpleNamespace(lock=threading.Lock(), era="modern")
    old_fd, new_fd = os.open("/tmp", os.O_PATH | os.O_DIRECTORY), os.open("/tmp", os.O_PATH | os.O_DIRECTORY)
    relay = rt.McpRelay(gateway, old_fd)
    made = []

    class Stub:
        def close(self):
            self.closed = True

        def __init__(self, name, fd=None):
            made.append(self)
            self.sock, self.peer = socket.socketpair()
            self.closed = False
            if len(made) == 1:  # the switch comes while the first connection is being made
                relay.switch(new_fd, "switched")

    real = rt.McpSocket
    rt.McpSocket = Stub
    try:
        connection = relay.connect()
    finally:
        rt.McpSocket = real
    assert len(made) == 2 and connection is made[1], "made again for the new instance"
    assert getattr(connection, "ended_why", None) is None
    assert made[0].closed, "the first one was given up"
    relay.close()


def test_review64_a_value_given_back_to_the_default_stays_back_at_the_next_change(live):
    """A start's own --mcp-limits memory=3g given back with memory=default: the next change (pids) must not bring the
    start's 3g back (the run's record of the change names the default again, as the change's own words)."""
    run, relays = live.make(options=("--mcp-limits", "demo:memory=3g"))
    first = c.change("demo", "web", limits="memory=default", out=live.out)
    assert first["changed"] and first["instance"] == "demo"
    second = c.change("demo", "web", limits="pids=256", out=live.out)
    instance, _ = start_plan(live, "demo", "--mcp-limits", "demo:pids=256")
    assert second["instance"] == instance, "pids=256 alone, not with the start's memory=3g again"


def test_review64_a_folder_given_back_to_the_default_stays_back_at_the_next_change(live, tmp_path):
    """0.2.64 (580c945a5), the folder half of "--mount TARGET=default stays at the definition's value at the run's
    next change": a start's own --mcp-mount brain:/data=FOLDER given back with /data=default - the next change (pids)
    must not bring the start's FOLDER back (the run's record of the change names the default again)."""
    mine = tmp_path / "brains" / "web"
    run, relays = live.make(server="brain", options=("--mcp-mount", f"brain:/data={mine}"))
    first = c.change("brain", "web", mounts=["/data=default"], out=live.out)
    assert first["changed"]
    second = c.change("brain", "web", limits="pids=256", out=live.out)
    instance, definition = start_plan(live, "brain", "--mcp-limits", "brain:pids=256")
    assert second["instance"] == instance, "pids=256 alone, not with the start's own /data folder again"
    assert definition["mounts"][0]["host"] != str(mine)


def test_on_macos_a_change_while_it_runs_is_the_exact_restart_and_starts_nothing(live, monkeypatch):
    """macOS (podman machine): a socket folder cannot be handed to a sandbox in the VM (a descriptor does not cross
    it), so the relay of a running start cannot be switched to another instance - live check on a Mac, 2026-12-20:
    `mcp change` died with AttributeError (os.O_PATH, Linux only) after starting an instance nobody reached. The
    change is the exact restart, said before anything starts."""
    run, _ = live.make()
    record = json.loads((run / "run.json").read_text())
    (run / "run.json").write_text(json.dumps({**record, "backend": "podman", "podman_url": None}))
    started = list(live.started)
    real = m.launcher().machine_record
    monkeypatch.setattr(m.launcher(), "machine_record", lambda found: real(found) or (
        found.get("backend") == "podman" and not found.get("podman_url")))  # (as on a Mac)
    with pytest.raises(c.Refused) as caught:
        c.change("demo", "web", limits="memory=1g", out=live.out)
    assert caught.value.code == "restart" and "macOS" in str(caught.value)
    assert caught.value.restart == ["resume", "web", "--restart", "--mcp-limits", "demo:memory=1g"]
    assert live.started == started and json.loads((run / "run.json").read_text()).get("components_added") is None


def starting(live, run, key="web"):
    """The start KEY as it is while its launcher prepares (sessions.begin -> launcher.register_run): session.json
    names its run and its launcher runs, run.json is not written yet. The run.json put aside; a function that writes it
    (the registration)."""
    data = live.sessions.load(key)
    live.sessions.save(key, {**data, "run": run.name})
    text = (run / "run.json").read_text()
    (run / "run.json").unlink()
    return lambda: (run / "run.json").write_text(text)


def test_ci_a_change_asked_while_the_start_still_starts_waits_for_its_run(live):
    """GitHub CI (browser job, 2026-12-20 and 2026-12-26, tests/test_browser_live.py mcp-change-live): a kept start is
    "running" from the moment its launcher begins (sessions.begin: session.json with its PID and run), but its run is
    registered only once it has prepared (its MCP servers started, kits, checkpoint: launcher.register_run). A change
    asked in between was refused "its run is not found (has it ended?)" - of a start that had not ended but was still
    starting. It waits for the run's registration and goes through."""
    run, relays = live.make()
    register = starting(live, run)
    timer = threading.Timer(1.0, register)
    timer.start()
    try:
        result = c.change("demo", "web", limits="memory=2g", out=live.out)
    finally:
        timer.cancel()
    assert result["changed"] and result["instance"].startswith("demo."), result
    assert ask(relays.run_dir / "demo" / "server.sock")["result"]["instance"] == result["instance"]


def test_ci_a_start_that_stays_starting_is_refused_as_still_starting_and_nothing_starts(live, monkeypatch):
    """Not registered within the wait (an MCP server's image still built at the start): refused with code "starting"
    - try again - never "has it ended?"; no instance was started for it."""
    monkeypatch.setattr(m.starts_module(), "STARTING_SECONDS", 1)
    run, _ = live.make()
    starting(live, run)
    started = list(live.started)
    began = time.monotonic()
    with pytest.raises(c.Refused) as caught:
        c.change("demo", "web", limits="memory=1g", out=live.out)
    assert caught.value.code == "starting", (caught.value.code, str(caught.value))
    assert "is still starting" in str(caught.value) and "has it ended" not in str(caught.value)
    assert 0.9 <= time.monotonic() - began < 10
    assert live.started == started
    said = []
    assert c.main(["demo", "web", "--limits", "memory=1g", "--json"], out=said.append) == 1
    assert json.loads(said[-1])["code"] == "starting", said[-1]


def test_ci_a_start_that_ends_while_it_starts_ends_the_wait_at_once(live, monkeypatch):
    """Its launcher ends while the change waits for its run: the wait ends with it (no minute of waiting for a run that
    will never come), refused as a start that does not run."""
    monkeypatch.setattr(m.starts_module(), "STARTING_SECONDS", 60)
    run, _ = live.make()
    starting(live, run)
    pid = live.sessions.load("web")["pid"]
    import shutil
    timer = threading.Timer(0.5, lambda: shutil.rmtree(m.starts_module().module("sessions").PROC / str(pid)))
    timer.start()
    began = time.monotonic()
    try:
        with pytest.raises(c.Refused) as caught:
            c.change("demo", "web", limits="memory=1g", out=live.out)
    finally:
        timer.cancel()
    assert time.monotonic() - began < 15, "the wait ended with the start"
    assert caught.value.code == "not-running", (caught.value.code, str(caught.value))




@pytest.mark.parametrize("site", ["browser_live", "tor_live", "kits_live"])
def test_ci_every_command_for_a_running_start_waits_for_its_run_while_it_starts(live, monkeypatch, site):
    """The same window for the other commands that act on a running start (sandbox-ai browser start, tor, kits
    attach): each waits for the run's registration (starts.registered_run) and then goes on with it - never "its run is
    not found (has it ended?)" of a start still starting -, and says "is still starting" once the wait is over."""
    module = load(f"sandbox_{site}_for_change_test", f"{site}.py")
    module._modules["mcp"] = m
    target = {"browser_live": lambda: module.target("web", ["--browser"]), "tor_live": lambda: module.target("web"),
              "kits_live": lambda: module.target("web")}[site]
    run, _ = live.make()
    register = starting(live, run)
    timer = threading.Timer(1.0, register)
    timer.start()
    try:
        try:
            target()
            said = ""
        except ValueError as exc:  # (what it refuses past the run: not behind Tor, ...)
            said = str(exc)
    finally:
        timer.cancel()
    assert "has it ended" not in said and "still starting" not in said, said
    monkeypatch.setattr(m.starts_module(), "STARTING_SECONDS", 1)
    starting(live, run)
    with pytest.raises(ValueError, match="is still starting") as caught:
        target()
    assert getattr(caught.value, "code", "starting") == "starting"


def test_r9_a_change_not_kept_is_offered_for_its_later_starts_on_a_terminal(live, monkeypatch):
    """"its later starts get it with --keep or at its stop (sandbox-ai keep web)" - asked and kept right there
    (dead-end round 9; the command on a terminal: change(ask=True))."""
    live.make()
    fixes = c.module("fixes")
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    asked = []
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: asked.append(question) or "y")
    result = c.change("demo", "web", limits="memory=2g", out=live.out, ask=True)
    assert result["kept"] and "keep it for its later starts" in asked[0], asked
    assert "--mcp-limits" in live.sessions.load("web")["options"] and "kept for its later starts" in live.said[-1]
    assert not any("sandbox-ai keep" in line for line in live.said), live.said


def test_r9_a_server_not_attached_says_how_main_attaches_it(live):
    live.make()
    with pytest.raises(c.Refused) as caught:
        c.change("web-search", "web", limits="memory=1g", out=live.out)
    assert caught.value.code == "not-attached" and caught.value.attach == ["mcp", "attach", "web-search", "web",
                                                                           "--live"]
