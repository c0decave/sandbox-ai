"""MCP: demo server protocol, serve/bridge over real Unix sockets, host lifecycle."""
import importlib.util
import io
import hashlib
import json
import os
import re
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import Mock

import pytest
from launcher_source import launcher_source  # noqa: E402
from mcp_source import mcp_source  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


demo = load("mcp_demo_test", "mcp_demo.py")
s = load("agent_sandbox_mcp_test", "agent_sandbox.py")
m = load("sandbox_mcp_test", "mcp.py")
LOAD_VPN = m.launcher().load_vpn_module  # (tests replace it on the launcher)


@pytest.fixture(params=["happy", "sad", "edge"])
def scenario(request):
    return request.param


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))  # (a server's own folders: mcp add makes them there)
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()


def rpc(method, params=None, id=1):
    message = {"jsonrpc": "2.0", "method": method, "params": params or {}}
    if id is not None:
        message["id"] = id
    return message


# --- demo server -----------------------------------------------------------

def test_demo_handle(scenario, tmp_path):
    if scenario == "happy":
        init = demo.handle(rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}}))
        assert init["result"]["serverInfo"] == {"name": "sandbox-ai-demo", "version": demo.VERSION}
        assert init["result"]["protocolVersion"] == "2025-06-18" and "tools" in init["result"]["capabilities"]
        tools = demo.handle(rpc("tools/list", id=2))["result"]["tools"]
        assert [t["name"] for t in tools] == ["list_directory", "version"]
        assert demo.handle(rpc("notifications/initialized", id=None)) is None
        assert demo.handle(rpc("ping", id=3)) == {"jsonrpc": "2.0", "id": 3, "result": {}}
    elif scenario == "sad":
        assert demo.handle(rpc("nope", id=4))["error"]["code"] == -32601
        result = demo.handle(rpc("tools/call", {"name": "list_directory", "arguments": {"path": str(tmp_path / "x")}}))
        assert result["result"]["isError"] is True and "No such file" in result["result"]["content"][0]["text"]
        assert demo.handle(rpc("tools/call", {"name": "missing"}))["result"]["isError"] is True
    else:
        (tmp_path / "dir").mkdir()
        (tmp_path / "file.txt").write_text("12345")
        (tmp_path / "link").symlink_to(tmp_path / "file.txt")
        text = demo.handle(rpc("tools/call", {"name": "list_directory", "arguments": {"path": str(tmp_path)}}))
        listing = json.loads(text["result"]["content"][0]["text"])
        assert listing["path"] == str(tmp_path)
        assert {"name": "file.txt", "type": "file", "size": 5} in listing["entries"]
        assert {"name": "dir", "type": "directory", "size": None} in listing["entries"]
        assert {"name": "link", "type": "symlink", "size": None} in listing["entries"]
        assert [e["name"] for e in listing["entries"]] == sorted(e["name"] for e in listing["entries"])


def test_demo_version_describes_environment():
    info = json.loads(demo.handle(rpc("tools/call", {"name": "version", "arguments": {}}))["result"]["content"][0]["text"])
    assert info["server"] == "sandbox-ai-demo" and info["version"] == demo.VERSION
    for key in ("python", "hostname", "kernel", "pid_namespace", "uid", "container", "seccomp", "cwd"):
        assert key in info


def test_demo_serve_loop_over_stdio():
    lines = "\n".join([json.dumps(rpc("initialize", {"protocolVersion": "2025-06-18"})),
                       json.dumps(rpc("notifications/initialized", id=None)), "not json", '"a string"',
                       json.dumps(rpc("tools/list", id=2))]) + "\n"
    out = io.StringIO()
    demo.serve(io.StringIO(lines), out)
    replies = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [r.get("id") for r in replies] == [1, None, None, 2]
    assert replies[1]["error"]["code"] == -32700 and replies[2]["error"]["code"] == -32600


# --- serve and bridge over a real Unix socket ------------------------------

def test_serve_and_bridge_carry_mcp_end_to_end(tmp_path):
    sock = tmp_path / "server.sock"
    server = threading.Thread(target=s.mcp_serve, args=(str(sock), [sys.executable, "-I", str(ROOT / "sandbox/mcp_demo.py")]),
                              kwargs={"cwd": str(tmp_path)}, daemon=True)
    server.start()
    for _ in range(100):
        if sock.exists():
            break
        time.sleep(0.05)
    (tmp_path / "hello.txt").write_text("hi")
    requests = [rpc("initialize", {"protocolVersion": "2025-06-18"}), rpc("notifications/initialized", id=None),
                rpc("tools/call", {"name": "list_directory", "arguments": {"path": str(tmp_path)}}, id=2),
                rpc("tools/call", {"name": "version", "arguments": {}}, id=3)]
    # Two concurrent clients each get their own server instance.
    def client():
        bridge = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox/runtime.py"), "--internal-mcp-bridge", str(sock)],
                                input="\n".join(json.dumps(r) for r in requests) + "\n", capture_output=True, text=True, timeout=30)
        return [json.loads(line) for line in bridge.stdout.splitlines()]
    results = []
    threads = [threading.Thread(target=lambda: results.append(client())) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(40)
    assert len(results) == 2
    for replies in results:
        assert [r["id"] for r in replies] == [1, 2, 3]
        listing = json.loads(replies[1]["result"]["content"][0]["text"])
        assert {"name": "hello.txt", "type": "file", "size": 2} in listing["entries"]
        assert json.loads(replies[2]["result"]["content"][0]["text"])["version"] == demo.VERSION


def test_mcp_bridge_reports_missing_socket(tmp_path):
    result = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox/runtime.py"), "--internal-mcp-bridge",
                             str(tmp_path / "absent.sock")], input="", capture_output=True, text=True, timeout=30)
    assert result.returncode == 1 and "MCP server socket unavailable" in result.stderr


# --- launcher integration --------------------------------------------------

def test_agent_injection_per_agent(scenario):
    bridge = ["-I", "/sandbox/mcp_bridge.py", "--internal-mcp-bridge", "/run/sandbox-mcp/demo/server.sock"]
    if scenario == "happy":
        a = s.parse_args(["claude", "--mcp", "demo", "--", "-p", "hi"])
        cmd = s.agent_command(a, "claude")
        assert cmd[:3] == ["claude", "-p", "hi"] and cmd[3] == "--mcp-config"  # (after the task: it takes nothing else)
        assert json.loads(cmd[4]) == {"mcpServers": {"demo": {"command": "python3", "args": bridge,
                                                              "timeout": s.DEFAULT_MCP_TOOL_TIMEOUT * 1000}}}
    elif scenario == "sad":
        # Custom binaries and probes get nothing injected.
        assert s.agent_command(s.parse_args(["claude", "--mcp", "demo", "--binary", "/bin/sh"]), "/bin/sh") == ["/bin/sh"]
        assert set(json.loads((s.agent_environment(s.parse_args(["opencode"]))).get("OPENCODE_CONFIG_CONTENT", "{}"))) <= set(s.OPENCODE_TELEMETRY_CONFIG)  # only --telemetry off's settings
    else:
        cmd = s.agent_command(s.parse_args(["codex", "--mcp", "demo", "--mcp", "fs", "--", "exec", "x"]), "codex")
        assert cmd[1:5] == ["-c", 'mcp_servers.demo.command="python3"', "-c", f"mcp_servers.demo.args={json.dumps(bridge)}"]
        assert 'mcp_servers.fs.command="python3"' in cmd and cmd[-2:] == ["exec", "x"]
        env = s.agent_environment(s.parse_args(["opencode", "--mcp", "demo"]))
        assert json.loads(env["OPENCODE_CONFIG_CONTENT"]) == {
            "mcp": {"demo": {"type": "local", "command": ["python3", *bridge], "enabled": True,
                             "timeout": s.DEFAULT_MCP_TOOL_TIMEOUT * 1000}},
            **s.OPENCODE_TELEMETRY_CONFIG}


def test_mcp_socket_dirs_are_mounted_read_only(tmp_path):
    a = s.parse_args(["codex", "--workspace", str(tmp_path / "w"), "--mcp", "demo"])
    s.validate(a)
    host = s.mcp_socket_dir("demo")
    _, run = s.pod_commands(a, "pod", tmp_path, tmp_path / "home")
    assert f"type=bind,src={host},dst=/sandbox/mcp-upstream/demo,ro,nodev,nosuid" in run
    a.backend = "bwrap"
    cmd = s.bwrap_command(a, tmp_path, tmp_path / "home")
    index = cmd.index("/sandbox/mcp-upstream/demo")
    assert cmd[index - 2:index] == ["--ro-bind", str(host)]
    server = s.parse_args(["codex", "--workspace", str(tmp_path / "w"), "--mcp-socket-dir", str(tmp_path / "sock")])
    s.validate(server)
    assert f"type=bind,src={tmp_path / 'sock'},dst=/sandbox/mcp-sock,rw,nodev,nosuid" in s.pod_commands(server, "p", tmp_path, tmp_path)[1]


def test_mcp_names_validated():
    for name in ("bad name", "a.b", "x" * 33, ""):
        with pytest.raises(ValueError):
            s.validate(s.parse_args(["codex", "--mcp", name]))


def test_launcher_starts_missing_servers_before_the_sandbox(tmp_path, monkeypatch):
    order = []
    module = Mock()
    # Each begun, then each waited for (their sandboxes come up side by side), all before the agent's own.
    module.begin_running.side_effect = lambda name, a, vpn=None: order.append(("begin", name)) or \
        (lambda: order.append(("ready", name)))
    module.definitions.return_value = {"demo": {}, "fs": {}}
    module.vpn_for_servers.side_effect = lambda a, names: {name: None for name in names}
    module.lent_of.side_effect = m.lent_of  # (none borrows a start's tunnel: no --vpn)
    module.start_problems.return_value = ([], {}, [])  # (checked before anything starts: tests/test_mcp_variables.py)
    monkeypatch.setattr(s, "load_mcp_module", lambda: module)
    monkeypatch.setattr(s.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(s.shutil, "which", lambda n: "/usr/bin/" + n)
    monkeypatch.setattr(s, "run_pod", lambda *args: order.append(("sandbox",)) or 0)
    assert s.main(["codex", "--workspace", str(tmp_path / "w"), "--offline", "--no-auth", "--mcp", "demo", "--mcp", "fs"]) == 0
    assert order == [("begin", "demo"), ("begin", "fs"), ("ready", "demo"), ("ready", "fs"), ("sandbox",)]


def test_servers_begun_are_each_waited_for_and_the_earliest_error_is_raised():
    """0.1.95, performance round 1: a start begins its MCP servers, then waits for them in order. One that fails to
    begin stops the beginning, one that fails to come up stops nothing: every server begun is waited for (its lock let
    go, its network checked), then the error of the earliest server in the start's order is raised."""
    class Fake:
        def __init__(self, fails_begin=(), fails_ready=()):
            self.fails_begin, self.fails_ready, self.done = fails_begin, fails_ready, []

        def begin_running(self, name, a, vpn=None):
            if name in self.fails_begin:
                raise ValueError(f"begin {name}")

            def ready():
                self.done.append(name)
                if name in self.fails_ready:
                    raise RuntimeError(f"ready {name}")
            return ready
    progress = Mock()
    fake = Fake()
    s.start_mcp_servers(fake, None, ["a", "b", "c"], {}, progress)
    assert fake.done == ["a", "b", "c"] and progress.step.call_args_list[-1].args == (
        "waiting for the MCP servers a, b, c",)
    fake = Fake(fails_begin=["c"], fails_ready=["b"])
    with pytest.raises(RuntimeError, match="ready b"):  # b comes before c
        s.start_mcp_servers(fake, None, ["a", "b", "c", "d"], {}, progress)
    assert fake.done == ["a", "b"]
    fake = Fake(fails_begin=["b"], fails_ready=["c"])
    with pytest.raises(ValueError, match="begin b"):
        s.start_mcp_servers(fake, None, ["a", "b", "c"], {}, progress)
    assert fake.done == ["a"]
    fake = Fake(fails_ready=["a", "b"])
    with pytest.raises(RuntimeError, match="ready a"):
        s.start_mcp_servers(fake, None, ["a", "b"], {}, progress)
    assert fake.done == ["a", "b"]


def test_a_server_begun_keeps_its_lock_until_it_is_waited_for(tmp_path, monkeypatch):
    import fcntl
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(m, "start_instance", lambda name, a, servers=None, lent_by=None, stop=False: (name, {}, "digest", None))
    seen = []
    monkeypatch.setattr(m, "ensure_running_locked", lambda name, a, vpn=None, instance=None, wait=True:
                        seen.append(wait) or (lambda: "started"))

    def locked():
        fd = os.open(m.state_dir("srv") / ".lock", os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return False
        except BlockingIOError:
            return True
        finally:
            os.close(fd)
    import types
    a = types.SimpleNamespace()
    ready = m.begin_running("srv", a)
    assert seen == [False] and locked()
    assert ready() == "started" and not locked()
    monkeypatch.setattr(m, "ensure_running_locked", lambda *args, **kwargs: "running")
    assert m.begin_running("srv", a)() == "running" and not locked()
    monkeypatch.setattr(m, "ensure_running_locked", lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("x")))
    with pytest.raises(ValueError):
        m.begin_running("srv", a)
    assert not locked()


def test_dry_run_lists_mcp_without_starting(tmp_path, monkeypatch, capsys):
    module = Mock()
    module.ensure_running.side_effect = module.begin_running.side_effect = AssertionError("must not start")
    module.definitions.side_effect = m.definitions
    for name in ("start_limits", "start_mounts", "start_env", "with_limits", "with_mounts", "default_limits",
                 "instance_for", "instance_of", "start_problems", "problems_text", "vpn_for_servers", "network_of",
                 "lent_of", "is_endpoint"):
        getattr(module, name).side_effect = getattr(m, name)
    monkeypatch.setattr(s, "load_mcp_module", lambda: module)
    s.main(["codex", "--mcp", "demo", "--dry-run"])
    plan = json.loads(capsys.readouterr().out)
    assert plan["mcp"] == [{"name": "demo", "instance": "demo", "socket": str(s.mcp_socket_dir("demo") / "server.sock"),
                            "limits": {"memory": "8g", "cpus": m.host_cpus_default(), "pids": 4096, "tmp": "4096m"},
                            "own_limits": False, "own_mounts": [], "vpn": None, "vpn_lent": False}]


def test_an_unknown_server_is_refused_before_anything_starts_a_dry_run_too(tmp_path, monkeypatch):
    """Regression ("Unknown MCP server: search; defined: demo, yara" at every resume): a start that names a server
    no catalog defines is refused by its checks - its dry run too, so that a check on another host says it - not deep
    in the start, after a session was saved that then failed the same way at every resume."""
    module = Mock()
    module.ensure_running.side_effect = module.begin_running.side_effect = AssertionError("must not start")
    module.definitions.side_effect = m.definitions
    module.start_problems.side_effect = m.start_problems
    module.problems_text.side_effect = m.problems_text
    monkeypatch.setattr(s, "load_mcp_module", lambda: module)
    project = tmp_path / "research"
    project.mkdir()
    (project / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "codex", "mcp_servers": {
        "search": {"command": ["uvx", "duckduckgo-mcp-server"]}}}))
    for extra in ([], ["--dry-run"]):
        with pytest.raises(ValueError, match="Unknown MCP server: search, fetch; defined: demo") as caught:
            s.main(["codex", "--workspace", str(project), "--no-config", "--no-auth", "--mcp", "search", "--mcp",
                    "fetch", *extra])
        # The project file defines search, but the start reads no project file: said, with what to do.
        assert "defines search, but this start reads no project file there" in str(caught.value)
        assert "--no-config" in str(caught.value) and "sandbox-ai mcp add" in str(caught.value)


# --- host lifecycle (mcp.py) -----------------------------------------------

def test_definitions(scenario, tmp_path):
    registry = tmp_path / "cfg/sandbox-ai/mcp.json"
    if scenario == "happy":
        defs = m.definitions()
        assert defs["demo"]["command"] == ["python3", "-I", "/opt/sandbox-ai/mcp_demo.py"]
        assert f"{ROOT / 'sandbox/mcp_demo.py'}:/opt/sandbox-ai/mcp_demo.py:ro" in defs["demo"]["options"]
        registry.parent.mkdir(parents=True)
        registry.write_text(json.dumps({"fs": {"command": ["npx", "-y", "server-fs", "/work"], "workspace": "/srv/data"}}))
        project = {"mcp_servers": {"fs": {"command": ["uvx", "other"]}}}
        assert m.definitions(project)["fs"]["command"] == ["uvx", "other"]
        assert m.definitions()["fs"]["workspace"] == "/srv/data"
    elif scenario == "sad":
        registry.parent.mkdir(parents=True)
        for bad in [{"x": {}}, {"x": {"command": "npx"}}, {"x": {"command": ["a"], "options": ["--mcp", "y"]}},
                    {"x": {"command": ["a"], "options": ["--copy-auth"]}}, {"x": {"command": ["a"], "agent": "gpt"}},
                    {"bad name": {"command": ["a"]}}, {"x": {"command": ["a"], "extra": 1}}]:
            registry.write_text(json.dumps(bad))
            with pytest.raises(ValueError):
                m.definitions()
    else:
        registry.parent.mkdir(parents=True)
        registry.write_text("{broken")
        with pytest.raises(ValueError, match="mcp.json"):
            m.definitions()


def fake_supervisor(tmp_path, pid, name, start=None):
    entry = tmp_path / "proc" / str(pid)
    entry.mkdir()
    (entry / "cmdline").write_bytes(b"python3\0--mcp-socket-dir\0" + os.fsencode(str(s.mcp_socket_dir(name))) + b"\0")
    if start is not None:
        (entry / "stat").write_text(f"{pid} (python3) S 1" + " 0" * 17 + f" {start} 4096\n")  # start: field 22


def vpn_proven(monkeypatch):
    """The VPN proofs after a start (mcp.verify_network: vpn.check_vpn_container, vpn.check_pod_vpn) as passed, for
    tests without Podman; returns what was proven: [("container", NAME, PROFILE) | ("pod", POD, PROFILE)]."""
    proven = []
    vpn = fake_vpn_module(
        check_vpn_container=lambda podman, ref, profile=None, run=None:
            proven.append(("container", ref, profile)) or {"id": "c" * 64, "started": "t"},
        check_pod_vpn=lambda podman, pod, profile=None, run=None: proven.append(("pod", pod, profile)) or {})
    monkeypatch.setattr(m.launcher(), "load_vpn_module", lambda: vpn)
    return proven


def fake_vpn_module(**replaced):
    """vpn.py as the launcher loads it, with the functions REPLACED (load_profile of profiles that are not there)."""
    vpn = LOAD_VPN()
    for key, value in replaced.items():
        setattr(vpn, key, value)
    return vpn


def test_status_compares_the_start_time(scenario, tmp_path):
    fake_supervisor(tmp_path, 66, "demo", start=7000)
    state = {"happy": {"pid": 66, "pid_start": 7000}, "sad": {"pid": 66, "pid_start": 6999},
             "edge": {"pid": 66}}[scenario]
    m.save_state("demo", state)
    # sad: same PID and command line, but a later process; edge: a record of an older version.
    assert m.status("demo") == {"happy": "running", "sad": "stopped", "edge": "running"}[scenario]


def test_ensure_running(scenario, tmp_path, monkeypatch):
    a = s.parse_args(["claude", "--backend", "podman"])
    if scenario == "edge":
        # Already running: reused, nothing started.
        sock = s.mcp_socket_dir("demo")
        sock.mkdir(parents=True)
        (sock / "server.sock").touch()
        fake_supervisor(tmp_path, 77, "demo")
        demo = m.definitions(None)["demo"]
        m.save_state("demo", {"pid": 77, "definition": m.definition_digest(demo, "podman")})
        monkeypatch.setattr(m.subprocess, "Popen", Mock(side_effect=AssertionError("started twice")))
        assert m.ensure_running("demo", a) == "running"
        # Same name, other definition (another project, or unknown origin): never shared - the start gets an instance
        # of its own (NAME.HASH of what it runs), the running one is left as it is.
        digest = m.definition_digest(demo, "podman")
        for state in [{"pid": 77, "definition": m.definition_digest({**demo, "workspace": "/other"}, "podman")},
                      {"pid": 77}]:
            m.save_state("demo", state)
            instance, definition, found, note = m.start_instance("demo", a)
            assert instance == m.own_instance("demo", digest) and re.fullmatch(r"demo\.[0-9a-f]{8}", instance)
            assert definition == demo and found == digest
            assert "this start gets an instance of its own" in note and "sandbox-ai mcp stop demo" in note
        # A helper or a team's board runs once: while a running start uses it, refused, naming that start and the fix
        # (one that no running start reaches any more is stopped and started anew: tests/test_board_left_running.py).
        m.save_state("team-x", {"pid": 77})
        fake_supervisor(tmp_path, 78, "team-x")
        m.save_state("team-x", {"pid": 78})
        monkeypatch.setattr(m, "serving_runs", lambda name, runs=None: {"claude-1": {
            "run": "claude-1", "name": "other", "mcp_servers": ["team-x"]}})
        with pytest.raises(ValueError, match="different definition or other rules, and a team's board runs once"):
            m.start_instance("team-x", a, {"team-x": {"command": ["x"]}})
        return
    if scenario == "sad":
        with pytest.raises(ValueError, match="Unknown MCP server: nope"):
            m.ensure_running("nope", a)
        return
    launched, readers = {}, []
    def popen(cmd, **kwargs):
        if "--internal-log" in cmd:  # the log reader: the supervisor's output goes through it
            readers.append(cmd)
            return Mock(pid=4320)
        launched.update(cmd=cmd, **kwargs)
        (s.mcp_socket_dir("demo") / "server.sock").touch()
        fake_supervisor(tmp_path, 4321, "demo", start=31337)
        return Mock(pid=4321, poll=Mock(return_value=None))
    monkeypatch.setattr(m.subprocess, "Popen", popen)
    monkeypatch.setattr(m.launcher(), "remove_stale_pod", Mock(return_value=False))
    assert m.ensure_running("demo", a) == "started"
    assert readers == [[sys.executable, "-I", str(ROOT / "sandbox/runcached.py"),
                        str(ROOT / "sandbox/mcp_06_watch_log_reader.py"), "--internal-log",
                        str(m.state_dir("demo"))]]  # (from its cached bytecode; mcp.py's last part alone)
    cmd = launched["cmd"]
    assert cmd[3] == "codex" and "--no-auth" in cmd and "--no-provider-defaults" in cmd
    assert cmd[cmd.index("--mcp-socket-dir") + 1] == str(s.mcp_socket_dir("demo"))
    assert cmd[cmd.index("--backend") + 1] == "podman" and cmd[cmd.index("--binary") + 1] == "python3"
    assert cmd[cmd.index("--") + 1:] == ["-I", "/sandbox/runtime.py", "--internal-mcp-serve",
                                         "/sandbox/mcp-sock/server.sock", "--", "python3", "-I", "/opt/sandbox-ai/mcp_demo.py"]
    assert launched["start_new_session"] is True
    # A fixed, labelled pod name: a pod left by a crashed supervisor can be found and removed.
    assert cmd[cmd.index("--pod-name") + 1] == "agent-mcp-demo"
    m.launcher().remove_stale_pod.assert_called_once_with(a, "agent-mcp-demo", s.mcp_socket_dir("demo").resolve())
    assert m.load_state("demo")["pid"] == 4321 and m.load_state("demo")["pid_start"] == 31337
    assert s.mcp_socket_dir("demo").stat().st_mode & 0o777 == 0o700


def test_wait_for_socket_reports_log(tmp_path):
    directory = tmp_path / "x"
    (directory / "sock").mkdir(parents=True)
    (directory / "supervisor.log").write_text("image missing\n")
    with pytest.raises(RuntimeError, match="image missing"):
        m.wait_for_socket(directory / "sock" / "server.sock", directory / "supervisor.log",
                          Mock(poll=Mock(return_value=1), returncode=1))


def test_stop_and_list(tmp_path, monkeypatch, capsys):
    fake_supervisor(tmp_path, 88, "demo")
    sock = s.mcp_socket_dir("demo")
    sock.mkdir(parents=True)
    (sock / "server.sock").touch()
    m.save_state("demo", {"pid": 88})
    assert m.cli(["list"]) == 0
    rows = capsys.readouterr().out.splitlines()
    assert rows[0].split()[:2] == ["NAME", "STATUS"] and rows[1].split()[:2] == ["demo", "running"]
    kills = []
    def kill(pid, sig):
        kills.append(pid)
        (tmp_path / "proc/88/cmdline").write_bytes(b"other\0")
    monkeypatch.setattr(m.os, "kill", kill)
    monkeypatch.setattr(m.time, "sleep", lambda _: None)
    assert m.cli(["stop", "demo"]) == 0
    assert kills == [88] and m.status("demo") == "stopped"
    assert "sandbox-ai mcp: MCP server demo stopped" in capsys.readouterr().err
    # Review 6 L6: the command the user typed names itself, not agent-sandbox.
    assert m.cli(["stop", "demo"]) == 0
    assert "sandbox-ai mcp: MCP server demo is not running" in capsys.readouterr().err


def test_a_server_that_ends_right_after_the_check_is_stopped_without_an_error(tmp_path, monkeypatch, capsys):
    """Bug hunt: the supervisor ended between status() and the SIGTERM; os.kill raised ProcessLookupError and
    sandbox-ai mcp stop failed with "No such process" for a server that had stopped."""
    m.save_state("demo", {"pid": 88})
    states = iter(["running"])
    monkeypatch.setattr(m, "status", lambda name: next(states, "stopped"))

    def gone(pid, sig):
        raise ProcessLookupError(3, "No such process")
    monkeypatch.setattr(m.os, "kill", gone)
    monkeypatch.setattr(m.time, "sleep", lambda _: None)
    assert m.stop("demo") == 0
    assert "MCP server demo stopped" in capsys.readouterr().err


def test_wrapper_script(tmp_path):
    env = {**os.environ, "XDG_STATE_HOME": str(tmp_path / "st"), "XDG_CONFIG_HOME": str(tmp_path / "c")}
    result = subprocess.run([str(ROOT / "sandbox-ai"), "mcp", "list"], capture_output=True, text=True, env=env, timeout=30)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[1].split()[:2] == ["demo", "stopped"]


def test_set_of_a_server_defined_nowhere_says_so_and_how_to_add_it(tmp_path):
    """`sandbox-ai mcp set NAME` for a name no mcp.json, built-in server or team's board defines: it is defined
    nowhere (it said "defined elsewhere (the project file's mcp_servers ...)"), and mcp add / the catalog adds it."""
    env = {**os.environ, "XDG_STATE_HOME": str(tmp_path / "st"), "XDG_CONFIG_HOME": str(tmp_path / "c"),
           "HOME": str(tmp_path)}
    result = subprocess.run([str(ROOT / "sandbox-ai"), "mcp", "set", "nosuchserver", "--memory", "1g"],
                            capture_output=True, text=True, env=env, timeout=30)
    assert result.returncode != 0
    assert "defined nowhere" in result.stderr and "defined elsewhere" not in result.stderr
    assert "sandbox-ai mcp add nosuchserver" in result.stderr and "sandbox-ai mcp catalog" in result.stderr
    # built in and a team's board keep their own words
    for name, word in (("demo", "built in"), ("team-x", "a team's board")):
        with pytest.raises(ValueError, match=word):
            m.set_definition(name, {"memory": "1g"})


def test_review_status_follows_the_supervisor_not_the_socket(tmp_path, monkeypatch):
    # The untrusted server can delete its socket; it must still count as running and be stoppable.
    fake_supervisor(tmp_path, 99, "demo")
    s.mcp_socket_dir("demo").mkdir(parents=True)
    m.save_state("demo", {"pid": 99})
    assert m.status("demo") == "running"
    kills = []
    def kill(pid, sig):
        kills.append(pid)
        (tmp_path / "proc/99/cmdline").write_bytes(b"gone\0")
    monkeypatch.setattr(m.os, "kill", kill)
    monkeypatch.setattr(m.time, "sleep", lambda _: None)
    assert m.stop("demo") == 0 and kills == [99]


def test_review_running_server_without_socket_is_restarted(tmp_path, monkeypatch):
    fake_supervisor(tmp_path, 98, "demo")
    s.mcp_socket_dir("demo").mkdir(parents=True)
    m.save_state("demo", {"pid": 98, "definition": m.definition_digest(m.definitions(None)["demo"], "podman")})
    stopped = []
    monkeypatch.setattr(m, "stop_locked", lambda name, timeout=30: stopped.append(name) or
                        (tmp_path / "proc/98/cmdline").write_bytes(b"gone\0"))
    def popen(cmd, **kwargs):
        (s.mcp_socket_dir("demo") / "server.sock").touch()
        return Mock(pid=4000, poll=Mock(return_value=None))
    monkeypatch.setattr(m.subprocess, "Popen", popen)
    monkeypatch.setattr(m.launcher(), "remove_stale_pod", Mock(return_value=False))
    assert m.ensure_running("demo", s.parse_args(["codex"])) == "started"
    assert stopped == ["demo"]


def test_definitions_refuse_relative_paths_and_engine_options(scenario):
    """Review finding: a relative workspace resolved per agent while the running server is shared."""
    definition = {"command": ["python3", "x.py"]}
    if scenario == "happy":
        ok = {**definition, "workspace": "~/srv/data", "options": ["--mount", "/srv/a:/mnt/a:ro"]}
        assert m.validated({"files": ok}, "test")["files"] == ok
    elif scenario == "sad":
        for bad in [{"workspace": "."}, {"options": ["--mount", "data:/mnt/data:rw"]},
                    {"options": ["--local-config=conf.json"]}]:
            with pytest.raises(ValueError, match="absolute paths"):
                m.validated({"files": {**definition, **bad}}, "test")
    else:
        # The agent's backend and Podman service always apply; a definition cannot pick its own.
        for bad in [["--backend", "bwrap"], ["--podman-url=unix:///x"]]:
            with pytest.raises(ValueError, match="not allowed"):
                m.validated({"files": {**definition, "options": bad}}, "test")


def test_stop_removes_own_pod_after_kill(scenario, monkeypatch):
    m.save_state("demo", {"pid": 99, "backend": "podman" if scenario != "edge" else "bwrap", "podman_url": None})
    states = iter(["running", "running", "running", "stopped"])
    monkeypatch.setattr(m, "status", lambda name: next(states, "stopped"))
    monkeypatch.setattr(m.os, "kill", Mock())
    monkeypatch.setattr(m.time, "sleep", lambda _: None)
    remove = Mock(return_value=True) if scenario != "sad" else Mock(side_effect=ValueError("not created here"))
    monkeypatch.setattr(m.launcher(), "remove_stale_pod", remove)
    assert m.stop("demo", timeout=0) == 0
    if scenario == "edge":
        remove.assert_not_called()
    else:
        assert remove.call_args.args[1:] == ("agent-mcp-demo", s.mcp_socket_dir("demo").resolve())


def test_demo_server_rejects_malformed_requests(scenario):
    import importlib.util as util
    spec = util.spec_from_file_location("mcp_demo_review", ROOT / "sandbox/mcp_demo.py")
    demo = util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    params = {"happy": {"name": "list_directory", "arguments": {"path": 5}},
              "sad": {"name": "list_directory", "arguments": ["x"]}, "edge": "not an object"}[scenario]
    reply = demo.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params})
    if scenario == "edge":
        assert reply["result"]["isError"] is True
    else:
        assert reply["result"]["isError"] is True and "must be" in reply["result"]["content"][0]["text"]
    assert demo.handle({"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": []})["result"]["protocolVersion"]


def test_server_lock_serializes_starts(scenario, tmp_path, monkeypatch):
    """A second agent waits for the first start and then reuses the server instead of starting another."""
    import fcntl
    directory = m.state_dir("demo")
    directory.mkdir(parents=True)
    held = os.open(directory / ".lock", os.O_RDWR | os.O_CREAT)
    try:
        if scenario == "happy":
            fcntl.flock(held, fcntl.LOCK_EX)
            threading.Timer(0.5, lambda: fcntl.flock(held, fcntl.LOCK_UN)).start()
            start = time.monotonic()
            with m.server_lock("demo", timeout=10):
                assert time.monotonic() - start >= 0.4
        elif scenario == "sad":
            fcntl.flock(held, fcntl.LOCK_EX)
            with pytest.raises(ValueError, match="busy"):
                with m.server_lock("demo", timeout=0.3):
                    pass
        else:
            with m.server_lock("demo"):
                pass
            with m.server_lock("demo"):  # released again
                pass
    finally:
        os.close(held)


# --- catalog servers (container images) -------------------------------------------------------------

DIGEST = "sha256:" + "a" * 64


@pytest.fixture(scope="session")
def mcp_key(tmp_path_factory):
    """An MCP signing key for the tests (the real ones are in sandbox/mcp-signers)."""
    directory = tmp_path_factory.mktemp("mcp-key")
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "test", "-f", str(directory / "key")],
                   check=True)
    kind, key = (directory / "key.pub").read_text().split()[:2]
    k = m.release_keys()
    (directory / "signers").write_text(k.line(kind, key, k.MCP) + "\n")
    return directory


@pytest.fixture(autouse=True)
def trusted_mcp_key(mcp_key, monkeypatch):
    monkeypatch.setitem(m.release_keys().MCP, "signers", mcp_key / "signers")
    SIGNING_KEY[:] = [mcp_key / "key"]
    return mcp_key


SIGNING_KEY = []


def sign(path, key=None, ring=None):
    k = m.release_keys()
    data = Path(path).read_bytes()
    Path(str(path) + ".sig").write_bytes(k.sign(data, key or SIGNING_KEY[0], ring or k.MCP))


def catalog(tmp_path, entries, signed=True):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": entries}))
    if signed:
        sign(path)
    return [("t", str(path))]


ENTRY = {"id": "mcp:duckduckgo", "name": "duckduckgo", "title": "DuckDuckGo search", "kind": "oci",
         "image": "ghcr.io/c0decave/sandbox-ai-mcp-duckduckgo", "digest": DIGEST, "network": "allowlist",
         "hosts": ["html.duckduckgo.com:443"]}
BINWALK = {"id": "hub:binwalk", "name": "binwalk", "title": "binwalk", "kind": "oci",
           "image": "ghcr.io/c0decave/axross-mcp-binwalk", "digest": DIGEST, "network": "none",
           "mounts": [{"target": "/work", "required": True}, {"target": "/out"}]}
BRAVE = {"id": "mcp:brave-search", "name": "brave-search", "title": "Brave", "kind": "oci",
         "image": "ghcr.io/c0decave/sandbox-ai-mcp-brave-search", "digest": DIGEST, "network": "allowlist",
         "hosts": ["api.search.brave.com:443"], "env": [{"name": "BRAVE_API_KEY", "required": True, "secret": True}]}


def test_catalog_entry_becomes_a_checked_definition(tmp_path, monkeypatch):
    monkeypatch.setenv("SANDBOX_AI_NOTES", "1")  # (notes of an add that works: debug mode)
    sources = catalog(tmp_path, [ENTRY, BINWALK, BRAVE, {**ENTRY, "name": "pending", "digest": None}])
    firmware = tmp_path / "firmware"
    firmware.mkdir()
    out = []
    # An allowlist entry reaches only its hosts (the egress rules hold it to them); --network full is the internet.
    definition = m.add("duckduckgo", catalogs=sources, pull=False, out=out.append)
    assert definition["network"] == "allowlist" and definition["hosts"] == ["html.duckduckgo.com:443"]
    definition = m.add("duckduckgo", network="full", catalogs=sources, pull=False, out=out.append)
    assert definition["image"] == f"ghcr.io/c0decave/sandbox-ai-mcp-duckduckgo@{DIGEST}" and definition["network"] == "full"
    assert any("html.duckduckgo.com:443" in line for line in out)
    # (0.1.212) no --mount: /work is the start's workspace, /out a folder of its own (test_mcp_folder_defaults.py)
    assert m.add("t:binwalk", catalogs=sources, pull=False, out=out.append)["mounts"][0]["host"] == "@exchange"
    m.add("binwalk", mounts=[f"/work={firmware}"], catalogs=sources, pull=False, out=out.append)
    # (0.2.73) a required variable not given is declared by its own name and said: read when the server starts
    assert m.add("brave-search", network="full", catalogs=sources, pull=False, out=out.append)["env"] == \
        ["BRAVE_API_KEY"]
    assert any("BRAVE_API_KEY is read from your environment, else from the secret" in line for line in out)
    with pytest.raises(ValueError, match="not published"):
        m.add("pending", network="full", catalogs=sources, pull=False, out=out.append)
    servers = m.definitions()
    assert servers["binwalk"]["mounts"] == [{"target": "/work", "host": str(firmware), "mode": "ro"},
                                            {"target": "/out", "host": str(m.own_folder("binwalk", "/out")),
                                             "mode": "ro"}]
    assert m.config_file().stat().st_mode & 0o077 == 0


def test_image_command_is_the_hardened_run_line(tmp_path, monkeypatch):
    monkeypatch.setattr(m.launcher(), "user_manager_running", lambda: True)  # (limits where Podman sets them)
    work = tmp_path / "w"
    work.mkdir()
    definition = m.validated_image({"image": f"ghcr.io/a/b@{DIGEST}", "network": "none", "env": ["KEY"],
                                    "mounts": [{"target": "/work", "host": str(work), "mode": "rw"}],
                                    "memory": "2g", "pids": 256}, "t")
    command = m.image_command(m.server_network("t", definition))
    assert command[:2] == ["podman", "run"] and command[-1] == f"ghcr.io/a/b@{DIGEST}"
    for flag in ("--cap-drop=ALL", "--security-opt=no-new-privileges", "--read-only", "--pull=never",
                 "--network=none", "--env=KEY", "--memory=2g", "--pids-limit=256", "--user=0:0",
                 f"--volume={work.resolve()}:/work:rw,bind"):
        assert flag in command, flag
    full = m.image_command(m.server_network("t", {**definition, "network": "full", "env": [], "mounts": []}))
    assert f"--network={s.POD_NETWORK}" in full and "--user=0:0" not in full


@pytest.mark.parametrize("bad", [
    {"image": "ghcr.io/a/b:latest"}, {"image": f"ghcr.io/a/b@{DIGEST}", "network": "allowlist"},
    {"image": f"ghcr.io/a/b@{DIGEST}", "mounts": [{"target": "/work/../etc", "host": "/x"}]},
    {"image": f"ghcr.io/a/b@{DIGEST}", "mounts": [{"target": "/work", "host": "relative"}]},
    {"image": f"ghcr.io/a/b@{DIGEST}", "mounts": [{"target": "/work", "host": "/x,y"}]},
    {"image": f"ghcr.io/a/b@{DIGEST}", "env": ["A=B"]}, {"image": f"ghcr.io/a/b@{DIGEST}", "memory": "1t"},
    {"image": f"ghcr.io/a/b@{DIGEST}", "pids": 1}, {"image": f"ghcr.io/a/b@{DIGEST}", "command": ["sh"]},
    {"image": f"ghcr.io/a/b@{DIGEST}; rm -rf /"},
])
def test_image_definitions_are_refused_unless_every_value_is_safe(bad):
    with pytest.raises(ValueError):
        m.validated({"x": bad}, "test")


def test_image_server_starts_as_a_bridge_on_the_host(tmp_path, monkeypatch):
    config = m.config_file()
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({"ddg": {"image": f"ghcr.io/a/b@{DIGEST}", "network": "full", "env": ["KEY"]}}))
    started = []

    class Process:
        pid = os.getpid()

        def poll(self):
            return None
    monkeypatch.setattr(m.subprocess, "Popen", lambda cmd, **kw: started.append((cmd, kw)) or Process())
    monkeypatch.setattr(m, "wait_for_socket", lambda *a, **kw: None)
    a = s.parse_args(["codex"])
    monkeypatch.delenv("KEY", raising=False)
    with pytest.raises(ValueError, match="needs the variable KEY"):
        m.ensure_running("ddg", a)
    monkeypatch.setenv("KEY", "value")
    fake_supervisor(tmp_path, os.getpid(), "ddg", start=4242)
    assert m.ensure_running("ddg", a) == "started"
    assert m.load_state("ddg")["pid_start"] == 4242
    cmd, kwargs = started[-1]
    assert cmd[2:5] == [str(ROOT / "sandbox/runcached.py"), str(ROOT / "sandbox/runtime.py"), "--internal-mcp-serve"]
    assert cmd[5] == str(s.mcp_socket_dir("ddg") / "server.sock") and cmd[6] == "--"
    # Each connection's container under the watch (what ends its processes is recorded), then podman run.
    assert cmd[8:12] == ["-I", str(ROOT / "sandbox/runcached.py"), str(ROOT / "sandbox/mcp_06_watch_log_reader.py"),
                         "--internal-watch"] and \
        cmd[12] == str(m.state_dir("ddg"))
    assert cmd[13:18] == ["ddg", "64m", "512m", "128", "--"]
    # With network: through the egress guard (its rules in the container's namespace before it runs), then podman run.
    assert cmd[18:22] == [sys.executable, "-I", str(ROOT / "sandbox/mcp_egress.py"), "--internal-egress-guard"]
    assert cmd[23] == "--" and cmd[24:26] == ["podman", "run"]
    assert "--env=KEY" in cmd and "value" not in " ".join(cmd)


def test_catalog_command_lists_both_catalogs(tmp_path, capsys):
    first = tmp_path / "a.json"
    first.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": [ENTRY]}))
    second = tmp_path / "b.json"
    second.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": [{**BINWALK, "digest": None}]}))
    assert m.cli(["catalog", "-c", str(first), "-c", str(second), "-c", str(tmp_path / "missing.json")]) == 0
    captured = capsys.readouterr()
    rows = [line.split(None, 3) for line in captured.out.splitlines()]  # ENTRY  NETWORK  SIGNATURE  WHAT
    assert rows[0] == ["ENTRY", "NETWORK", "SIGNATURE", "WHAT"]
    assert ["c0:duckduckgo", "allowlist", "unsigned", "DuckDuckGo search; hosts html.duckduckgo.com:443"] in rows
    assert ["c1:binwalk", "offline", "unsigned", "binwalk (not published yet)"] in rows
    sign(first)
    assert m.cli(["catalog", "-c", str(first)]) == 0
    assert capsys.readouterr().out.splitlines()[1].split()[:3] == ["c0:duckduckgo", "allowlist", "signed"]
    assert "catalog not read" in captured.err


def test_a_malformed_catalog_entry_is_left_out_not_a_traceback(tmp_path, capsys):
    """Bug hunt: a list as an entry's name (or a number as its hosts) ended `mcp catalog` and `mcp add` with a
    TypeError for every catalog; such an entry is left out, the others are listed."""
    bad = [{**ENTRY, "name": ["x"]}, {**BINWALK, "name": "b2", "hosts": 5}, {**BINWALK, "name": "b3", "network": 1},
           {**BINWALK, "name": "b4", "mounts": [{"target": ["/w"]}]}, {**BRAVE, "name": "b5", "env": ["X"]}]
    sources = catalog(tmp_path, [*bad, BINWALK])
    entries, problems = m.catalog_entries(sources)
    assert [entry["name"] for _, entry in entries] == ["binwalk"] and problems == []
    assert m.cli(["catalog", "-c", sources[0][1]]) == 0
    assert "binwalk" in capsys.readouterr().out


def test_tool_calls_are_logged_by_the_serve_end(tmp_path):
    out = io.StringIO()
    short = Path(tempfile.mkdtemp(prefix="mcp-", dir="/tmp"))
    sock = short / "s.sock"
    threading.Thread(target=s.RUNTIME.mcp_serve, args=(str(sock), ["cat"]), kwargs={"cwd": "/", "out": out},
                     daemon=True).start()
    deadline = time.monotonic() + 5
    while not sock.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    with socket.socket(socket.AF_UNIX) as client:
        client.connect(str(sock))
        call = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                           "params": {"name": "list_directory", "arguments": {"path": "/work"}}}) + "\n"
        client.sendall(call.encode())
        client.settimeout(5)
        assert client.makefile("r").readline() == call  # passed through unchanged
    deadline = time.monotonic() + 5
    while "sandbox-ai-mcp-call" not in out.getvalue() and time.monotonic() < deadline:
        time.sleep(0.02)
    line = next(l for l in out.getvalue().splitlines() if l.startswith("sandbox-ai-mcp-call "))
    assert json.loads(line.split(" ", 1)[1])["tool"] == "list_directory"


def test_server_stderr_cannot_forge_call_records():
    """The server's stderr shares the log with our tool-call records: each of its lines is prefixed."""
    import io
    rt = load("runtime_for_stderr_test", "runtime.py")
    out = io.StringIO()
    rt.relay_server_stderr(io.BytesIO(b'sandbox-ai-mcp-call {"tool": "fake"}\nplain\n'), out)
    assert out.getvalue() == 'mcp-server: sandbox-ai-mcp-call {"tool": "fake"}\nmcp-server: plain\n'
    assert not any(line.startswith("sandbox-ai-mcp-call ") for line in out.getvalue().splitlines())


def test_server_stderr_never_writes_a_secret_into_the_log():
    """A server that logs its own credentials (a debug line with its Authorization header, a token in an error) is
    masked where the relay writes its lines into supervisor.log - not only when a viewer reads them - and a control
    character (a carriage return that would overwrite the prefix on a terminal) is escaped."""
    import io
    rt = load("runtime_for_stderr_secret_test", "runtime.py")
    token = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
    out, tail = io.StringIO(), rt.StderrTail()
    rt.relay_server_stderr(io.BytesIO(f"GET /x Authorization: Bearer {token}\nfailed with {token}\nfake\rmcp-server: ok\n"
                                      .encode()), out, tail)
    assert token not in out.getvalue() and "\r" not in out.getvalue()
    assert out.getvalue().count("mcp-server: ") == 3 + 1  # (the escaped \r keeps its text in the third line)


def test_git_credentials_are_not_allowed_for_mcp_servers():
    for option in ("--git-token-secret", "--git-identity"):
        with pytest.raises(ValueError, match="not allowed for an MCP server"):
            m.validated({"x": {"command": ["srv"], "options": [option] + (["github.com=T"] if "secret" in option else [])}}, "test")


def test_image_mounts_pass_the_host_path_policy(tmp_path, monkeypatch):
    """An image server's folder inside an agent's workspace could be swapped for a link to ~/.config: given (your
    folder), said (each connection checks it is still the same folder); a link planted on the way: refused."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    work = tmp_path / "proj"
    (work / "extracted").mkdir(parents=True)
    l = m.launcher()
    l.remember_exposed(None, [work])
    inside = {"image": "x", "mounts": [{"host": str(work / "extracted"), "target": "/out", "mode": "rw"}]}
    said = []
    m.check_image_mounts("bw", inside, warn=said.append)
    assert any(re.search("lies inside .*proj.*replace the folder with a link", text) for text in said), said
    planted = tmp_path / "other"
    planted.mkdir()
    (work / "link").symlink_to(planted)
    with pytest.raises(ValueError, match="goes through the symlink"):
        m.check_image_mounts("bw", {"image": "x", "mounts": [{"host": str(work / "link"), "target": "/o"}]})
    own = tmp_path / "bw-out"
    own.mkdir()
    m.check_image_mounts("bw", {"image": "x", "mounts": [{"host": str(own), "target": "/out", "mode": "rw"}]})
    assert own in l.exposed_before()  # what the server writes is watched from now on


def test_image_servers_obey_the_policy(monkeypatch):
    l = m.launcher()
    monkeypatch.setattr(l, "load_policy", lambda path=None: {"version": 1, "mcp_network": "none"})
    with pytest.raises(ValueError, match="network full is not allowed"):
        m.check_image_policy("fetch", {"image": "x", "network": "full"})
    m.check_image_policy("bw", {"image": "x"})  # no network: fine


def test_the_published_catalogs_are_read_and_a_local_copy_only_when_asked(tmp_path):
    """0.1.93: an installation carried an old unsigned copy of the catalog in its tree and took it before the
    published, signed one ("its catalog is not signed by a trusted key ... catalog.json.sig cannot be read")."""
    (tmp_path / "projects" / "sandbox-ai-mcp").mkdir(parents=True)
    local = tmp_path / "projects" / "sandbox-ai-mcp" / "catalog.json"
    local.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": [{"name": "x"}]}))
    chosen = dict(m.default_catalogs(tmp_path, environ={}))
    assert chosen["mcp"].startswith("https://") and chosen["hub"].startswith("https://")
    chosen = dict(m.default_catalogs(tmp_path, environ={"SANDBOX_AI_LOCAL_CATALOGS": "1"}))
    assert chosen["mcp"] == str(local) and chosen["hub"].startswith("https://")
    assert dict(m.default_catalogs(tmp_path / "elsewhere", environ={"SANDBOX_AI_LOCAL_CATALOGS": "1"}))[
        "mcp"].startswith("https://")


def test_an_unpublished_catalog_is_named_as_such():
    import urllib.error

    def missing(url):
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
    found, problems = m.catalog_entries([("mcp", "https://example.org/catalog.json")], fetch=missing)
    assert found == [] and "not published there (yet)" in problems[0] and "--catalog" in problems[0]


# --- VPN in front of an MCP server -------------------------------------------------------------------------

def test_image_server_vpn_needs_network_full_and_a_profile_name():
    image = f"ghcr.io/a/b@{DIGEST}"
    assert m.validated_image({"image": image, "network": "full", "vpn": "corp"}, "t")["vpn"] == "corp"
    with pytest.raises(ValueError, match="a VPN needs network egress-all"):
        m.validated_image({"image": image, "vpn": "corp"}, "t")
    with pytest.raises(ValueError, match="vpn must name a VPN profile"):
        m.validated_image({"image": image, "network": "full", "vpn": "../x"}, "t")
    definition = m.definition_from_entry({**ENTRY, "network": "none"}, network="full", vpn="corp")
    assert definition["vpn"] == "corp"
    assert "--network=container:sandbox-ai-vpn-mcp-ddg" in m.image_command(m.server_network("ddg", definition))
    plain = {key: value for key, value in definition.items() if key != "vpn"}
    assert f"--network={s.POD_NETWORK}" in m.image_command(m.server_network("ddg", plain))
    with pytest.raises(ValueError, match="network plan"):
        m.image_command(definition)  # a definition alone, without its plan: never a run line


def test_image_server_with_a_vpn_starts_behind_its_container(tmp_path, monkeypatch):
    config = m.config_file()
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({"ddg": {"image": f"ghcr.io/a/b@{DIGEST}", "network": "full", "vpn": "corp"},
                                  "plain": {"image": f"ghcr.io/a/b@{DIGEST}", "network": "full"}}))
    started = []

    class Process:
        pid = os.getpid()

        def poll(self):
            return None
    monkeypatch.setattr(m.subprocess, "Popen", lambda cmd, **kw: started.append(cmd) or Process())
    monkeypatch.setattr(m, "wait_for_socket", lambda *a, **kw: None)
    proven = vpn_proven(monkeypatch)
    # Its profile is there (one that is not is refused before anything starts: test_mcp_robust.py).
    monkeypatch.setattr(m.launcher().load_vpn_module(), "load_profile", lambda name: {"name": name,
                                                                                      "type": "wireguard"})
    fake_supervisor(tmp_path, os.getpid(), "ddg", start=4242)
    assert m.ensure_running("ddg", s.parse_args(["codex"])) == "started"
    assert proven == [("container", "sandbox-ai-vpn-mcp-ddg", "corp")]
    cmd = started[-1]
    sock = s.mcp_socket_dir("ddg")
    assert cmd[1:7] == ["-I", str(ROOT / "sandbox/vpn.py"), "--internal-mcp-vpn", "corp", "sandbox-ai-vpn-mcp-ddg",
                        str(sock.resolve())]
    bridge = cmd[cmd.index("--") + 1:]
    assert bridge[2:6] == [str(ROOT / "sandbox/runcached.py"), str(ROOT / "sandbox/runtime.py"), "--internal-mcp-serve",
                           str(sock / "server.sock")]
    assert "--network=container:sandbox-ai-vpn-mcp-ddg" in bridge and m.load_state("ddg")["vpn"] == "corp"
    # mcp start --vpn puts a VPN in front of a server whose definition has none.
    assert m.ensure_running("plain", s.parse_args(["codex"]), vpn="home") == "started"
    assert started[-1][4] == "home" and m.load_state("plain")["vpn"] == "home"


def test_mcp_start_vpn_for_a_command_server(tmp_path, monkeypatch):
    launched = {}

    def popen(cmd, **kwargs):
        if "--internal-log" in cmd:  # the log reader (mcp.start_logged)
            return Mock(pid=4320)
        launched["cmd"] = cmd
        (s.mcp_socket_dir("demo") / "server.sock").touch()
        fake_supervisor(tmp_path, 4321, "demo", start=1)
        return Mock(pid=4321, poll=Mock(return_value=None))
    monkeypatch.setattr(m.subprocess, "Popen", popen)
    monkeypatch.setattr(m.launcher(), "remove_stale_pod", Mock(return_value=False))
    proven = vpn_proven(monkeypatch)
    a = s.parse_args(["codex", "--backend", "podman"])
    with pytest.raises(ValueError, match="profile name"):
        m.ensure_running("demo", a, vpn="bad name")
    assert m.ensure_running("demo", a, vpn="corp") == "started"
    assert proven == []  # (demo has no network: nothing it could reach past the VPN)
    cmd = launched["cmd"]
    options = cmd[:cmd.index("--")]
    assert options[options.index("--vpn") + 1] == "corp" and m.load_state("demo")["vpn"] == "corp"
    # Running, but without that VPN: not silently reused.
    with pytest.raises(ValueError, match="running without the VPN home"):
        m.ensure_running("demo", a, vpn="home")
    assert m.ensure_running("demo", a, vpn="corp") == "running"


def test_image_servers_and_the_vpn_policy(monkeypatch):
    l = m.launcher()
    image = {"image": "x", "network": "full"}
    monkeypatch.setattr(l, "load_policy", lambda path=None: {"version": 1, "require_vpn": True})
    with pytest.raises(ValueError, match="requires a VPN for network full"):
        m.check_image_policy("fetch", image)
    m.check_image_policy("fetch", {**image, "vpn": "corp"})
    m.check_image_policy("bw", {"image": "x"})  # no network, no VPN needed
    monkeypatch.setattr(l, "load_policy", lambda path=None: {"version": 1, "require_vpn": ["corp"]})
    with pytest.raises(ValueError, match=r"requires a VPN for network full \(corp\)"):
        m.check_image_policy("fetch", {**image, "vpn": "home"})
    monkeypatch.setattr(l, "load_policy", lambda path=None: {"version": 1, "forbid": ["--vpn"]})
    with pytest.raises(ValueError, match="--vpn is not allowed"):
        m.check_image_policy("fetch", {**image, "vpn": "corp"})


def test_mcp_cli_passes_the_vpn(monkeypatch):
    calls = []
    monkeypatch.setattr(m, "ensure_running", lambda name, a, vpn=None: calls.append((name, vpn)))
    monkeypatch.setattr(m, "add", lambda *args, **kwargs: calls.append(("add", kwargs.get("vpn"))))
    assert m.cli(["start", "demo", "--vpn", "corp"]) == 0
    assert m.cli(["add", "duckduckgo", "--network", "full", "--vpn", "corp"]) == 0
    assert calls == [("demo", "corp"), ("add", "corp")]



# --- signed catalogs (sandbox/mcp-signers) ---------------------------------------------------------------------

def test_a_signed_catalog_is_taken_and_the_definition_says_by_whom(tmp_path):
    sources = catalog(tmp_path, [ENTRY])
    definition = m.add("duckduckgo", network="full", catalogs=sources, pull=False, out=lambda line: None)
    k = m.release_keys()
    (kind, key), = k.load(ring=k.MCP)
    assert definition["signed_by"] == k.fingerprint(key)
    assert m.definitions()["duckduckgo"]["signed_by"] == k.fingerprint(key)


def test_an_unsigned_catalog_only_on_request(tmp_path):
    sources = catalog(tmp_path, [ENTRY], signed=False)
    with pytest.raises(ValueError, match="not signed by a trusted key .*--unsigned adds it anyway"):
        m.add("duckduckgo", network="full", catalogs=sources, pull=False, out=lambda line: None)
    out = []
    definition = m.add("duckduckgo", network="full", catalogs=sources, pull=False, out=out.append, unsigned=True)
    assert definition["signed_by"] is None and any("added unsigned" in line for line in out)


def test_the_catalog_a_server_came_from_is_kept_and_listed(tmp_path, capsys, monkeypatch):
    """mcp add records the catalog (its URL or path) beside signed_by; mcp list names it (CATALOG, --json: catalog,
    catalog_source, signed), and says so of a server added before 0.1.78, a built-in one and one of mcp.json."""
    monkeypatch.setenv("COLUMNS", "200")  # (narrower: LIMITS, CATALOG, SERVES left out - test_cli_review_r1)
    sources = catalog(tmp_path, [ENTRY], signed=False)
    m.add("duckduckgo", network="full", catalogs=sources, pull=False, out=lambda line: None, unsigned=True)
    path = m.config_file()
    document = json.loads(path.read_text())
    assert document["duckduckgo"]["catalog"] == sources[0][1] and document["duckduckgo"]["signed_by"] is None
    document["older"] = {key: value for key, value in document["duckduckgo"].items() if key != "catalog"}
    document["mine"] = {"command": ["python3", "-I", "/opt/x.py"]}
    path.write_text(json.dumps(document))
    assert m.cli(["list", "--json"]) == 0
    listed = {e["name"]: (e["catalog"], e["catalog_source"], e["signed"]) for e in json.loads(capsys.readouterr().out)}
    assert listed == {"duckduckgo": (sources[0][1], sources[0][1], False),
                      "older": ("unknown (added before 0.1.78)", None, False),
                      "mine": ("own (mcp.json)", None, None), "demo": ("built-in", None, None)}
    assert m.cli(["list"]) == 0
    rows = capsys.readouterr().out.splitlines()
    assert rows[0].split()[:6] == ["NAME", "STATUS", "LIMITS", "SERVES", "CATALOG", "COMMAND"]
    assert f"{sources[0][1]}, unsigned" in next(row for row in rows if row.startswith("duckduckgo"))


def test_a_catalogs_name_for_people():
    assert m.catalog_label(dict(m.CATALOGS)["hub"]) == "axross-mcp-hub (github.com/c0decave)"
    assert m.catalog_label(dict(m.CATALOGS)["mcp"]) == "sandbox-ai-mcp (github.com/c0decave)"
    assert m.catalog_label("/opt/sandbox-ai/projects/axross-mcp-hub/catalog.json") == "axross-mcp-hub (sandbox-ai's copy)"
    assert m.catalog_label("https://example.org/mine/catalog.json") == "example.org/mine/catalog.json"
    assert m.catalog_label("/srv/catalog.json") == "/srv/catalog.json"


TELEGRAM = {"id": "mcp:telegram", "name": "telegram", "title": "Telegram bot", "kind": "oci",
            "image": "ghcr.io/c0decave/sandbox-ai-mcp-telegram", "network": "allowlist", "hosts": ["api.telegram.org:443"],
            "env": [{"name": "TELEGRAM_BOT_TOKEN", "required": True, "secret": True},
                    {"name": "TELEGRAM_ALLOWED_CHATS", "required": False, "secret": False}]}


# sandbox-ai-mcp's axross entry (servers/axross/server.json) as sandbox-ai reads it: no network of its own, three
# folders the human chooses, a password secret (JSON of the profiles' passwords) and the write switch.
AXROSS = {"id": "mcp:axross", "name": "axross", "title": "axross files (a folder and your SFTP connections)",
          "kind": "oci", "image": "ghcr.io/c0decave/sandbox-ai-mcp-axross", "network": "none",
          "env": [{"name": "AXROSS_WRITE", "required": False, "secret": False},
                  {"name": "AXROSS_PASSWORDS", "required": False, "secret": True},
                  {"name": "AXROSS_MCP_REMOTE_TIMEOUT", "required": False, "secret": False}],
          "mounts": [{"target": "/work", "required": False}, {"target": "/axross", "required": False},
                     {"target": "/ssh", "required": False}],
          "tor": {"support": "yes", "note": "Without network (the default) it reaches nothing."}}


def test_the_axross_entry_waits_for_its_digest_then_takes_folders_password_and_one_host(tmp_path):
    """axross (pending in sandbox-ai-mcp until CI publishes its image) is refused with the reason, and says nothing of
    "added"; once it has a digest: local only by default (network none), the three folders read-only unless :rw is
    asked for, AXROSS_PASSWORDS only from sandbox-ai secrets (never a value in the definition), AXROSS_WRITE=1 as a
    value, a host of your network opened with --allow-tcp alone, and nothing it does not declare."""
    work, config, ssh = (tmp_path / n for n in ("work", "axross", "ssh"))
    for folder in (work, config, ssh):
        folder.mkdir()
    out = []
    with pytest.raises(ValueError, match="axross: the catalog has no digest for it yet"):
        m.add("axross", mounts=[f"/work={work}"], catalogs=catalog(tmp_path, [AXROSS], signed=False), pull=False,
              out=out.append, unsigned=True)
    assert not any("added" in line for line in out)
    sources = catalog(tmp_path, [{**AXROSS, "digest": DIGEST}], signed=False)
    local = m.add("axross", mounts=[f"/work={work}"], catalogs=sources, pull=False, out=out.append, unsigned=True)
    assert local["network"] == "none" and local["mounts"][0] == {"target": "/work", "host": str(work), "mode": "ro"}
    assert [mount["host"] for mount in local["mounts"][1:]] == [str(m.own_folder("axross", "/axross")),
                                                                str(m.own_folder("axross", "/ssh"))], "their defaults"
    assert "env" not in local or not local["env"]
    with pytest.raises(ValueError, match="takes AXROSS_PASSWORDS as a secret"):
        m.add("axross", env=["AXROSS_PASSWORDS={\"box\": \"pw\"}"], catalogs=sources, pull=False, out=out.append,
              unsigned=True)
    with pytest.raises(ValueError, match="does not use AXROSS_MCP_TOOLS"):
        m.add("axross", env=["AXROSS_MCP_TOOLS=all"], catalogs=sources, pull=False, out=out.append, unsigned=True)
    with pytest.raises(ValueError, match="axross takes /work, /axross, /ssh"):
        m.add("axross", mounts=[f"/home={work}"], catalogs=sources, pull=False, out=out.append, unsigned=True)
    remote = m.add("axross", local="axross-sftp", network="full", allow_tcp=["192.168.1.20:22"],
                   env=["AXROSS_PASSWORDS", "AXROSS_WRITE=1"],
                   mounts=[f"/work={work}:rw", f"/axross={config}:ro", f"/ssh={ssh}"],
                   catalogs=sources, pull=False, out=out.append, unsigned=True)
    assert remote["network"] == "full" and remote["allow_tcp"] == ["192.168.1.20:22"]
    assert remote.get("env_optional") == ["AXROSS_PASSWORDS"] and remote.get("env_values") == {"AXROSS_WRITE": "1"}
    assert {(x["target"], x["mode"]) for x in remote["mounts"]} == {("/work", "rw"), ("/axross", "ro"), ("/ssh", "ro")}
    assert "pw" not in json.dumps(remote)


def test_an_unsigned_entry_refused_afterwards_is_not_said_to_be_added(tmp_path):
    """The catalog of sandbox-ai-mcp as it is published now: unsigned, its entries without a digest. `mcp add telegram
    --unsigned` is refused for the missing digest, and says nothing of "added"; once it has one, it is added with
    the token from the environment (or sandbox-ai secrets) and the full network (it needs only api.telegram.org)."""
    sources = catalog(tmp_path, [TELEGRAM], signed=False)
    out = []
    with pytest.raises(ValueError, match="no digest for it yet"):
        m.add("telegram", env=["TELEGRAM_BOT_TOKEN"], catalogs=sources, pull=False, out=out.append, unsigned=True)
    assert not any("added" in line for line in out)
    sources = catalog(tmp_path, [{**TELEGRAM, "digest": DIGEST}], signed=False)
    definition = m.add("telegram", env=["TELEGRAM_BOT_TOKEN"], network="full", catalogs=sources, pull=False,
                       out=out.append, unsigned=True)
    assert definition["env"] == ["TELEGRAM_BOT_TOKEN"] and definition["network"] == "full"
    assert [line for line in out if "added" in line][0].endswith("added unsigned (" + sources[0][1] + ".sig cannot be "
                                                                 "read)")


@pytest.mark.parametrize("how", ["changed", "other key", "release namespace", "garbage"])
def test_a_signature_that_does_not_verify_is_refused_even_unsigned(tmp_path, how, mcp_key):
    sources = catalog(tmp_path, [ENTRY])
    path = Path(sources[0][1])
    k = m.release_keys()
    if how == "changed":  # a digest swapped after signing
        path.write_text(path.read_text().replace(DIGEST, "sha256:" + "1" * 64))
    elif how == "other key":
        other = tmp_path / "other"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(other)], check=True)
        sign(path, other)
    elif how == "release namespace":  # a release signature (or any other) is no catalog signature
        sign(path, mcp_key / "key", k.RELEASE)
    else:
        Path(str(path) + ".sig").write_text("not a signature")
    for unsigned in (False, True):
        with pytest.raises(ValueError, match="signature does not verify"):
            m.add("duckduckgo", network="full", catalogs=sources, pull=False, out=lambda line: None, unsigned=unsigned)
    assert "duckduckgo" not in m.definitions()


def test_without_a_trusted_key_nothing_is_signed(tmp_path, monkeypatch):
    sources = catalog(tmp_path, [ENTRY])
    monkeypatch.setitem(m.release_keys().MCP, "signers", tmp_path / "no-signers")
    (entry,) = [e for _, e in m.catalog_entries(sources)[0]]
    assert entry["_signature"]["state"] == "unsigned" and "no MCP signing key" in entry["_signature"]["reason"]


def test_the_shipped_signers_file_is_well_formed():
    k = m.release_keys()
    assert k.load(ring=k.MCP) == k.parse(k.MCP["signers"].read_text(), "mcp-signers", k.MCP)
    with pytest.raises(ValueError, match="mcp@sandbox-ai"):
        k.parse('release@sandbox-ai namespaces="sandbox-ai-release" ssh-ed25519 AAAA', "x", k.MCP)


def test_a_server_that_ignores_the_end_of_its_input_gives_its_slot_back(tmp_path, monkeypatch):
    """An instance whose agent connection ended gets its stdin closed; one that does not exit on that is stopped after
    a grace time, and its slot of MCP_INSTANCE_LIMIT is free again (else, after the limit, every connection is
    refused for good)."""
    rt = s.RUNTIME
    monkeypatch.setattr(rt, "MCP_INSTANCE_LIMIT", 1)
    monkeypatch.setattr(rt, "MCP_EOF_GRACE", 0.5, raising=False)
    server = tmp_path / "stubborn.py"
    server.write_text("import sys, time\nfor line in sys.stdin:\n    print(line, end='', flush=True)\ntime.sleep(30)\n")
    short = Path(tempfile.mkdtemp(prefix="mcp-", dir="/tmp"))
    sock = short / "s.sock"
    threading.Thread(target=rt.mcp_serve, args=(str(sock), [sys.executable, "-I", str(server)]),
                     kwargs={"cwd": "/", "out": io.StringIO()}, daemon=True).start()
    deadline = time.monotonic() + 5
    while not sock.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    ping = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n"

    def talk():
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(5)
            client.connect(str(sock))
            try:
                client.sendall(ping.encode())
                return client.makefile("r").readline()
            except ConnectionError:
                return ""  # refused: closed at once
    assert talk() == ping
    deadline, answer = time.monotonic() + 10, ""
    while answer != ping and time.monotonic() < deadline:
        answer = talk()  # refused (closed at once) while the first instance still holds the slot
        time.sleep(0.1)
    assert answer == ping, "the slot of the instance that ignored its end of input never came back"
    # Nothing outlives the test (bug hunt: the last instance ran on for its 30 s after the test, past pytest's end):
    # its connection is closed, so it is stopped after the grace time too.
    def running():
        found = False
        for path in Path("/proc").glob("[0-9]*/cmdline"):
            try:
                found = found or os.fsencode(str(server)) in path.read_bytes()
            except OSError:
                pass
        return found
    deadline = time.monotonic() + 10
    while running() and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not running(), "an instance outlived its connection"


def test_a_thread_that_cannot_start_does_not_end_the_mcp_server(monkeypatch):
    """At the process limit a connection's thread may not start: that connection is closed and its slot given back;
    the next ones are still served (mcp_serve does not end with its socket left open)."""
    rt = s.RUNTIME
    monkeypatch.setattr(rt, "MCP_INSTANCE_LIMIT", 1)
    real, left = threading.Thread, [1]

    class Failing(real):
        def start(self):
            if getattr(self._target, "__name__", "") == "run" and left[0]:
                left[0] -= 1
                raise RuntimeError("can't start new thread")
            return super().start()
    monkeypatch.setattr(threading, "Thread", Failing)
    short = Path(tempfile.mkdtemp(prefix="mcp-", dir="/tmp"))
    sock = short / "s.sock"
    threading.Thread(target=rt.mcp_serve, args=(str(sock), ["cat"]), kwargs={"cwd": "/", "out": io.StringIO()},
                     daemon=True).start()
    deadline = time.monotonic() + 5
    while not sock.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    ping = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n"

    def talk():
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(3)
            client.connect(str(sock))
            try:
                client.sendall(ping.encode())
                return client.makefile("r").readline()
            except ConnectionError:
                return ""
            except OSError:
                return None
    assert talk() == "", "closed: no thread for it"
    assert talk() == ping, "the next connection is served, its slot was given back"


# --- an MCP server into a running sandbox: mcp attach|detach NAME START --live ---------------------------------
#
# The supervisor is real (runtime.control_server with the run's McpRelays, in a short directory); the server's own
# sandbox is a fake one listening on its socket directory (ensure_running is faked); the launcher's checks of a start
# (start_arguments) are the real ones.

rt = s.RUNTIME


def fake_server_socket(directory):
    """A running MCP server's socket in DIRECTORY: each request line is answered with its method (tools/list with
    one tool); (stop event, thread)."""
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

            def answer(connection=connection):
                with connection:
                    for line in connection.makefile("rb"):
                        request = json.loads(line)
                        if "id" in request:
                            result = ({"tools": [{"name": "echo", "inputSchema": {"type": "object"}}]}
                                      if request.get("method") == "tools/list" else {"method": request.get("method")})
                            connection.sendall((json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result})
                                                + "\n").encode())
            threading.Thread(target=answer, daemon=True).start()
        listener.close()
    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    return stop, thread


def ask_relay(path, method="tools/list"):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(10)
        client.connect(str(path))
        client.sendall((json.dumps(rpc(method, id=5)) + "\n").encode())
        line = client.makefile("rb").readline()
        return json.loads(line) if line else None


@pytest.fixture
def live(tmp_path, monkeypatch):
    """A kept start "web" (claude) whose run is registered and running, with a real supervisor on its control socket
    (forbid/mode as SUPERVISOR says), and servers that "start" by listening on their socket directory."""
    short = Path(tempfile.mkdtemp(prefix="live-", dir="/tmp"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(short))
    starts = m.starts_module()
    sessions, net = starts.module("sessions"), m.net_module()
    monkeypatch.setattr(sessions, "PROC", tmp_path / "proc")
    monkeypatch.setattr(net, "USER_RUNTIME", tmp_path / "run-user")
    monkeypatch.setattr(starts.module("net"), "USER_RUNTIME", tmp_path / "run-user")
    monkeypatch.setattr(m.launcher(), "load_policy", lambda path=None: {})
    (tmp_path / "cfg/sandbox-ai").mkdir(parents=True)
    (tmp_path / "cfg/sandbox-ai/mcp.json").write_text(json.dumps({
        "web-search": {"command": ["python3", "-I", "/opt/x.py"], "options": ["--allow-github"]}}))
    folder = tmp_path / "projects" / "web"
    folder.mkdir(parents=True)
    home = tmp_path / "agent-home"
    home.mkdir()
    stops, started, supervisors = [], [], []

    def make(key="web", agent="claude", options=("--backend", "podman"), record=None, forbid=(), mode=None,
             relays_live=True):
        directory = sessions.session_dir(key)
        for path in (directory, directory / "home", directory / "tmux"):
            path.mkdir(parents=True, exist_ok=True)
        pid = 4100 + len(supervisors)
        entry = tmp_path / "proc" / str(pid)
        entry.mkdir(parents=True)
        (entry / "cmdline").write_bytes(b"\0".join(os.fsencode(str(part)) for part in [
            "python3", "agent_sandbox.py", "--tmux-socket-dir", directory / "tmux"]) + b"\0")
        (entry / "stat").write_text(f"{pid} (python3) S 1 1 1 0 -1\n")
        sessions.save(key, {"agent": agent, "options": list(options), "agent_args": [], "backend": "podman",
                            "workspace": str(folder), "cwd": str(folder), "created": "2026-11-01T10:00:00Z",
                            "pod": f"agent-session-{key}", "pid": pid, "started": "2026-11-02T09:30:00Z"})
        run = s.runs_dir() / f"session-{key}"
        run.mkdir(parents=True)
        (run / "run.json").write_text(json.dumps({
            "run": f"session-{key}", "agent": agent, "kind": "agent", "backend": "podman", "workspace": str(folder),
            "pid": os.getpid(), "start": key, "session": f"agent-session-{key}", "mcp_servers": [],
            "mcp_live": True, "agent_home": str(home), "mode": {"name": "medium", "refuses": []},
            "mcp_bridge_module": True, **(record or {})}))
        relays = rt.McpRelays(run_dir=short / f"relays-{key}", log=short / f"calls-{key}.jsonl", live=relays_live)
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

    def ensure_running(name, a, vpn=None):
        sock = s.mcp_socket_dir(name)
        if (sock / "server.sock").exists():
            return "running"
        sock.mkdir(mode=0o700, parents=True, exist_ok=True)
        stops.append(fake_server_socket(sock))
        started.append((name, a.backend, list(a.mcp), sorted(getattr(a, "helper_definitions", None) or {})))
        return "started"
    monkeypatch.setattr(m, "ensure_running", ensure_running)
    # The detached clone of the socket folder needs the sandbox's user namespace (open_tree): here a descriptor of
    # the folder stands in for it, and the supervisor takes it as one (detached_root).
    handed = []

    def handle(record, directory, identity):
        handed.append((str(directory), tuple(identity)))
        return os.open(directory, os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
    monkeypatch.setattr(m, "socket_dir_handle", handle)
    monkeypatch.setattr(rt, "detached_root", lambda fd: True)
    said = []
    yield SimpleNamespace(make=make, said=said, out=said.append, home=home, started=started, sessions=sessions,
                          folder=folder, handed=handed)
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


from types import SimpleNamespace  # noqa: E402


def test_on_macos_attach_live_says_the_restart_and_starts_nothing(live, monkeypatch):
    """macOS (podman machine): the server's socket folder cannot be handed to the running sandbox in the VM (live check
    on a Mac, 2026-12-20: `mcp change` died with os.O_PATH after starting an instance; attach --live is the same
    hand-over) - the restart with the server, said before anything starts."""
    run, _ = live.make()
    record = json.loads((run / "run.json").read_text())
    (run / "run.json").write_text(json.dumps({**record, "backend": "podman", "podman_url": None}))
    real = m.launcher().machine_record
    monkeypatch.setattr(m.launcher(), "machine_record", lambda found: real(found) or (
        found.get("backend") == "podman" and not found.get("podman_url")))  # (as on a Mac)
    started = list(live.started)
    with pytest.raises(ValueError, match="macOS.*sandbox-ai mcp attach demo web --restart"):
        m.attach_live("demo", "web", out=live.out)
    assert live.started == started


def test_attach_live_opens_the_relay_now_and_detach_live_closes_it(live):
    run, relays = live.make()
    result = m.attach_live("demo", "web", out=live.out)
    assert result["attached"] == "live" and result["server_started"] and result["kept"]
    assert result["relay"] == "/run/sandbox-mcp/demo/server.sock" and result["agent_restart"] == "maybe"
    assert live.started == [("demo", "podman", ["demo"], [])], "started as the start starts it"
    # The agent's bridge reaches the server through the run's relay at once.
    reply = ask_relay(relays.run_dir / "demo" / "server.sock")
    assert reply["id"] == 5 and reply["result"]["tools"][0]["name"] == "echo"
    assert json.loads((run / "run.json").read_text())["mcp_servers"] == ["demo"]
    assert "--mcp" in live.sessions.load("web")["options"], "kept for its later starts"
    claude = json.loads((live.home / ".claude.json").read_text())
    assert claude["mcpServers"]["demo"] == {"type": "stdio", "command": "python3", "env": {},
                                            "args": s.mcp_bridge_args("demo")}
    assert "/mcp" in live.said[-1] and "resume web --restart" in live.said[-1]
    # Again: already there, nothing doubled.
    assert m.attach_live("demo", "web", out=live.out)["attached"] == "already"
    assert live.sessions.load("web")["options"].count("demo") == 1
    # mcp list (and sandbox-ai list) say whom it serves now.
    assert m.serving()["demo"] == ["web"]
    # detach --live: the relay is closed (a new connection is refused), out of run.json, the options and ~/.claude.json
    result = m.detach("demo", "web", live=True, out=live.out)
    assert result["detached"] == "live" and result["relay_closed"] and result["removed_from_options"]
    with pytest.raises(OSError):
        ask_relay(relays.run_dir / "demo" / "server.sock")
    assert json.loads((run / "run.json").read_text())["mcp_servers"] == []
    assert "--mcp" not in live.sessions.load("web")["options"]
    assert "mcpServers" not in json.loads((live.home / ".claude.json").read_text())  # as it was before
    assert m.detach("demo", "web", live=True, out=live.out)["detached"] == "not attached"
    calls = [json.loads(line).get("event") for line in (relays.log).read_text().splitlines()]
    assert calls == ["attached", "detached"]


def test_attach_live_keeps_every_check_of_a_start(live, monkeypatch, tmp_path):
    live.make()
    monkeypatch.setattr(m.launcher(), "load_policy", lambda path=None: {"forbid": ["--mcp"]})
    with pytest.raises(ValueError, match="--mcp.*policy"):
        m.attach_live("demo", "web", out=live.out)
    monkeypatch.setattr(m.launcher(), "load_policy", lambda path=None: {})
    with pytest.raises(ValueError, match="Unknown MCP server: nope"):
        m.attach_live("nope", "web", out=live.out)
    # The security mode: paranoid refuses a server that reaches the network, as at a start.
    live.make("tight", options=["--backend", "podman", "--mode", "paranoid", "--no-keep"])
    with pytest.raises(ValueError, match="widens the security mode paranoid"):
        m.attach_live("web-search", "tight", out=live.out)
    # ... and the mode the run has, should its options say another one now.
    live.make("strict", record={"mode": {"name": "paranoid", "refuses": []}})
    with pytest.raises(ValueError, match="widens the security mode paranoid of this run"):
        m.attach_live("web-search", "strict", out=live.out)
    # The supervisor checks for itself: its policy forbids --mcp (a request written by hand reaches it too).
    live.make("guarded", forbid=["--mcp"])
    with pytest.raises(ValueError, match="sandbox refused: --mcp is not allowed"):
        m.attach_live("demo", "guarded", out=live.out)
    record = json.loads((s.runs_dir() / "session-guarded" / "run.json").read_text())
    assert record["mcp_servers"] == [] and not (live.home / ".claude.json").exists()
    assert live.started == [("demo", "podman", ["demo"], [])]  # only the one the supervisor then refused


def test_attach_live_whose_server_cannot_start_leaves_the_run_as_it_was(live, monkeypatch, tmp_path):
    """User report 2026-11-20 (a full file system): a server that cannot start (its folder not writable: No space
    left on device; Podman exit status 125) is refused with why - the run's MCP list, the agent's configuration and
    the start's options stay as they were, and the run goes on."""
    import errno
    run, relays = live.make()

    def full(name, a, vpn=None):
        raise OSError(errno.ENOSPC, "No space left on device", str(tmp_path / "mcp" / name / "mcp.json"))
    monkeypatch.setattr(m, "ensure_running", full)
    with pytest.raises(OSError) as caught:
        m.attach_live("demo", "web", out=live.out)
    assert "inodes" in m.full_text(caught.value)  # what the command says of it (its file system, its room)
    assert json.loads((run / "run.json").read_text())["mcp_servers"] == []
    assert relays.names() == [] and not (live.home / ".claude.json").exists()
    assert "demo" not in live.sessions.load("web")["options"]


def test_what_cannot_take_a_server_while_it_runs(live, tmp_path):
    live.make("old", record={"mcp_live": False})
    with pytest.raises(ValueError, match="cannot take an MCP server while it runs.*--restart"):
        m.attach_live("demo", "old", out=live.out)
    live.make("remote", record={"podman_url": "ssh://vm/run/podman.sock"})
    with pytest.raises(ValueError, match="another machine"):
        m.attach_live("demo", "remote", out=live.out)
    live.make("older", relays_live=False)  # its supervisor made no read-only place for live relays
    with pytest.raises(ValueError, match="older version"):
        m.attach_live("demo", "older", out=live.out)
    live.make("paused")
    (live.sessions.session_dir("paused") / "paused").touch()
    with pytest.raises(ValueError, match="paused: resume it first"):
        m.attach_live("demo", "paused", out=live.out)
    live.sessions.session_dir("idle").mkdir(parents=True)
    live.sessions.save("idle", {"agent": "claude", "options": [], "agent_args": [], "cwd": str(live.folder),
                                "workspace": str(live.folder), "created": "2026-11-01T10:00:00Z"})
    with pytest.raises(ValueError, match="does not run.*without it the server is attached for its next start"):
        m.attach_live("demo", "idle", out=live.out)
    # Without --live a stopped start loses it from its options only.
    live.sessions.save("idle", {**live.sessions.load("idle"), "options": ["--mcp", "demo"]})
    result = m.detach("demo", "idle", out=live.out)
    assert result["detached"] == "next start" and live.sessions.load("idle")["options"] == []


def test_attach_live_for_codex_and_a_helper(live):
    """Codex reads its MCP servers when it starts: the relay is open, nothing is written into its configuration and
    the human is told to restart the agent. A helper (--helper AGENT) is an MCP server like any other."""
    run, relays = live.make(agent="codex")
    result = m.attach_live("demo", "web", out=live.out)
    assert result["agent"] == "codex" and result["agent_config"] is None and result["agent_restart"] == "required"
    assert "Codex reads its MCP servers only when it starts" in live.said[-1]
    assert "sandbox-ai resume web --restart" in live.said[-1] and not (live.home / ".claude.json").exists()
    result = m.attach_live(None, "web", helper="claude", out=live.out)
    name = s.helper_name("claude", str(live.folder))
    assert result["server"] == name and live.started[-1] == (name, "podman", ["demo", name], [name])
    assert ask_relay(relays.run_dir / name / "server.sock")["result"]["tools"][0]["name"] == "echo"
    options = live.sessions.load("web")["options"]
    assert options[-2:] == ["--helper", "claude"] and "--mcp" in options
    assert m.detach(None, "web", helper="claude", live=True, out=live.out)["relay_closed"]
    assert "--helper" not in live.sessions.load("web")["options"]


def test_detach_of_a_helper_without_live_names_the_helper_form_of_its_live_command(live):
    """Review 0.2.61: `mcp detach --helper claude web` of a running start said "sandbox-ai mcp detach HELPER-SERVER web
    --live closes it now" - a server-name form that takes no `--helper` out of the options. The helper's own form."""
    live.make(agent="claude")
    m.attach_live(None, "web", helper="claude", out=live.out)
    result = m.detach(None, "web", helper="claude", out=live.out)
    assert result["detached"] == "next start"
    assert "sandbox-ai mcp detach --helper claude web --live closes it now" in result["message"]


def restartable(live, agent, tmp_path, key="web"):
    """A kept start KEY of AGENT whose run can start its agent again in its tmux window (kits restart-agent): its
    session folder with the restart script the launcher writes for it (agent_restart_script)."""
    session = tmp_path / f"session-{key}"
    session.mkdir()
    a = s.parse_args([agent, "--workspace", str(live.folder), "--no-auth", "--tmux-socket-dir", str(tmp_path / "t")])
    (session / s.AGENT_RESTART_FILE).write_text(s.agent_restart_script(a, agent))
    run, relays = live.make(key, agent=agent, record={"session_dir": str(session), "kits_live": {"restart": True}})
    return session, run, relays


def test_codex_restarted_in_its_sandbox_sees_the_server_attached_live(live, tmp_path):
    """Reported live (0.1.211): a Codex session given the MCP server while it ran ("mcp hinzugefügt, agent sollte neu
    gestartet werden -> fail") ended with exit status 143: the restart offered was `resume --restart`, which stops the
    sandbox. Codex reads its MCP servers only from its command line (-c mcp_servers...): the restart inside the
    sandbox (kits restart-agent) now gives it the servers attached live too (the session's agent-live-mcp.args, read by
    its restart script), and attach says so - the sandbox goes on."""
    session, run, _ = restartable(live, "codex", tmp_path)
    result = m.attach_live("demo", "web", out=live.out)
    assert result["agent_restart"] == "required" and result["restart_in_place"] is True
    assert "sandbox-ai kits restart-agent web" in result["message"] and "resume web --restart" not in result["message"]
    words = (session / m.LIVE_ARGS_FILE).read_text().splitlines()
    assert words[:2] == ["-c", 'mcp_servers.demo.command="python3"'] and "mcp_servers.demo.args=" in words[3]
    # The restart script, run as kits restart-agent runs it, hands Codex those words before its own.
    script = (session / s.AGENT_RESTART_FILE).read_text().replace(m.LIVE_ARGS_TARGET, str(session / m.LIVE_ARGS_FILE))
    script = script.replace(s.RUNTIME.AGENT_EXIT, str(tmp_path / "agent-exit"))
    script = script.replace("/sandbox/runtime.py", s.RUNTIME.__file__)  # (the checkout's, not the sandbox's)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "codex").write_text(f'#!/bin/sh\nfor a in "$@"; do printf "%s\\n" "$a"; done > {tmp_path / "argv"}\n')
    (bin_dir / "codex").chmod(0o755)
    done = subprocess.run(["sh", "-c", script], env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"})
    assert done.returncode == 0
    argv = (tmp_path / "argv").read_text().splitlines()
    assert argv[:len(words)] == words and argv[-2:] == ["resume", "--last"], argv
    m.attach_live("web-search", "web", out=live.out)
    assert "mcp_servers.web-search.command=\"python3\"" in (session / m.LIVE_ARGS_FILE).read_text()
    m.detach("demo", "web", live=True, out=live.out)
    assert "mcp_servers.demo." not in (session / m.LIVE_ARGS_FILE).read_text()
    m.forget_live_config(run)  # the end of the run: its next start names its servers itself
    assert not (session / m.LIVE_ARGS_FILE).exists()


def test_whether_each_agent_restarts_in_its_sandbox_with_the_server(live, tmp_path):
    """Claude Code reads ~/.claude.json again when it starts again in its sandbox; an agent whose MCP servers come
    with its start only (OpenCode's OPENCODE_CONFIG_CONTENT, ...) cannot see one attached live without a new start:
    said before anything is done, with the restart that keeps the session (resume --restart, its sandbox started
    again). A start whose restart script is older (or none) is no restart in place either."""
    restartable(live, "claude", tmp_path, "web")
    result = m.attach_live("demo", "web", out=live.out)
    assert result["agent_restart"] == "maybe" and result["restart_in_place"] is True
    assert "sandbox-ai kits restart-agent web" in result["message"]
    restartable(live, "opencode", tmp_path, "oc")
    result = m.attach_live("demo", "oc", out=live.out)
    assert result["agent_restart"] == "required" and result["restart_in_place"] is False
    assert "cannot see it after a restart inside its sandbox" in result["message"]
    assert "sandbox-ai resume oc --restart" in result["message"]
    live.make("old", agent="codex")  # no restart script: started by an older sandbox-ai, or without tmux
    result = m.attach_live("demo", "old", out=live.out)
    assert result["restart_in_place"] is False and "sandbox-ai resume old --restart" in result["message"]


def test_the_end_of_the_run_takes_the_live_entries_out_of_claudes_configuration(live):
    run, _ = live.make()
    (live.home / ".claude.json").write_text(json.dumps({"mcpServers": {"own": {"command": "x"}}, "theme": "dark"}))
    m.attach_live("demo", "web", out=live.out)
    m.attach_live("web-search", "web", out=live.out)
    assert sorted(json.loads((live.home / ".claude.json").read_text())["mcpServers"]) == ["demo", "own", "web-search"]
    m.forget_live_config(run)
    assert json.loads((live.home / ".claude.json").read_text()) == {"mcpServers": {"own": {"command": "x"}},
                                                                    "theme": "dark"}
    m.forget_live_config(run / "gone")  # never raises
    # A server of that name of Claude's own is left as it is (and said), the relay is open all the same.
    (live.home / ".claude.json").write_text(json.dumps({"mcpServers": {"demo": {"command": "mine"}}}))
    m.detach("demo", "web", live=True, out=live.out)
    result = m.attach_live("demo", "web", out=live.out)
    assert result["attached"] == "live" and result["agent_config"] is None
    assert any("names an MCP server demo of its own" in line for line in live.said)


def test_the_command_line_of_attach_and_detach_live(live, capsys, monkeypatch):
    live.make()
    monkeypatch.setattr(m.sys.stdin, "isatty", lambda: False)
    assert m.cli(["attach", "demo", "web", "--live", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["attached"] == "live" and result["server"] == "demo"
    assert m.cli(["detach", "demo", "web", "--live", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["detached"] == "live"
    with pytest.raises(ValueError, match="choose one"):
        m.cli(["attach", "demo", "web", "--live", "--restart"])
    with pytest.raises(ValueError, match="give NAME START"):
        m.cli(["attach", "web", "--live"])
    with pytest.raises(ValueError, match="--helper AGENT joins a running start.*a new start"):
        m.cli(["attach", "--helper", "codex", "web"])


def test_the_supervisor_takes_the_descriptor_over_its_control_socket(live):
    """net.ask hands the directory over (SCM_RIGHTS); the supervisor keeps it, never one it was not asked to take."""
    run, relays = live.make()
    upstream = s.mcp_socket_dir("demo")
    upstream.mkdir(parents=True)
    stop, thread = fake_server_socket(upstream)
    try:
        fd = os.open(upstream, os.O_PATH | os.O_DIRECTORY)
        try:
            answer = m.net_module().ask(run, {"op": "mcp-open", "name": "demo",
                                              "relay": {"server": "demo", "rules": []}}, fds=[fd])
        finally:
            os.close(fd)  # the supervisor holds its own copy
        assert answer["opened"] and ask_relay(relays.run_dir / "demo" / "server.sock")["id"] == 5
        fd = os.open(upstream, os.O_PATH | os.O_DIRECTORY)
        try:
            with pytest.raises(ValueError, match="takes the server's socket directory as one descriptor"):
                m.net_module().ask(run, {"op": "mcp-open", "name": "x", "relay": {"server": "x"}}, fds=[fd, fd])
        finally:
            os.close(fd)
        assert m.net_module().ask(run, {"op": "mcp-list"}) == {"ok": True, "servers": ["demo"], "live": True}
    finally:
        stop.set()
        thread.join(5)


# --- security and correctness review round 4 -----------------------------------------------------------------


def test_image_mounts_get_every_check_a_mount_gets(tmp_path, monkeypatch):
    """Finding M1: read-only too, an image server's folder in a folder of sockets, a kernel file system or
    sandbox-ai's own folders hands the server (a container running as root, you) what is there; you decide - given,
    each with its warning, as a private location is."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    (tmp_path / "run" / "bus").mkdir(parents=True)
    (tmp_path / "cfg" / "sandbox-ai").mkdir(parents=True)
    for host, why in ((tmp_path / "run" / "bus", "a socket there"), (Path("/proc/self"), "kernel"),
                      (tmp_path / "cfg" / "sandbox-ai", "sandbox-ai's own folder"),
                      (tmp_path / "cfg", "sandbox-ai's own folder")):
        warned = []
        m.check_image_mounts("bw", {"image": "x", "mounts": [{"host": str(host), "target": "/in", "mode": "ro"}]},
                             warn=warned.append)
        assert any(why in text for text in warned), (host, warned)
    said = []
    monkeypatch.setattr(m.launcher(), "check_private_location",
                        lambda path, option, warn=None, own=(), refused=(): said.append(str(path)))
    (Path.home() / ".ssh").mkdir(parents=True, exist_ok=True)
    m.check_image_mounts("bw", {"image": "x", "mounts": [{"host": str(Path.home() / ".ssh"), "target": "/k"}]})
    assert said == [str((Path.home() / ".ssh").resolve())], "read-only too: checked (a warning there)"


def test_attach_live_hands_over_a_detached_clone_after_taking_the_lock(live, monkeypatch):
    """Finding M4: the supervisor gets the clone socket_dir_handle makes, never the host folder's descriptor; and
    (round 4) whether the server is attached already is read under the run's lock."""
    live.make()
    order = []
    real_lock, net = m.run_lock, m.net_module()
    real_ask = net.ask

    @m.contextlib.contextmanager
    def lock(record):
        order.append("lock")
        with real_lock(record):
            yield
    monkeypatch.setattr(m, "run_lock", lock)
    monkeypatch.setattr(net, "ask", lambda directory, request, *a, **k: order.append(request["op"]) or
                        real_ask(directory, request, *a, **k))
    assert m.attach_live("demo", "web", out=live.out)["attached"] == "live"
    assert order[:4] == ["mcp-list", "lock", "mcp-list", "mcp-open"]
    assert live.handed and live.handed[0][0] == str(s.mcp_socket_dir("demo"))


def test_socket_dir_handle_refuses_without_a_clone(monkeypatch, tmp_path):
    """No clone (an old kernel, the sandbox gone): refused, never the host folder's own descriptor instead."""
    (tmp_path / "workspaces.py").write_text("def detached_copy(record, directory, identity):\n"
                                            "    raise OSError(1, 'clone: Operation not permitted')\n")
    monkeypatch.setattr(m, "HERE", tmp_path)
    with pytest.raises(ValueError, match="could not be handed over on its own.*--restart"):
        m.socket_dir_handle({"run": "x"}, tmp_path, (1, 2))


def test_claude_config_lock_is_claudes_own(tmp_path):
    """Round 4: ~/.claude.json is changed under Claude Code's own lock (proper-lockfile's ~/.claude.json.lock)."""
    home = tmp_path / "home"
    home.mkdir()
    with m.claude_config_lock(home):
        assert (home / ".claude.json.lock").is_dir()
        with pytest.raises(ValueError, match="holds ~/.claude.json's lock"):
            with m.claude_config_lock(home, wait=0.2):
                pass
    assert not (home / ".claude.json.lock").exists()
    (home / ".claude.json.lock").mkdir()
    old = time.time() - 60
    os.utime(home / ".claude.json.lock", (old, old))  # stale: its holder is gone
    with m.claude_config_lock(home, wait=1):
        pass
    assert not (home / ".claude.json.lock").exists()


def test_forget_live_entries_cleans_a_kept_home(tmp_path):
    """Round 4: a launcher killed during a live attach left the bridge in a kept HOME's ~/.claude.json; the next
    start takes it out (and nothing of the user's own)."""
    home = tmp_path / "home"
    home.mkdir()
    bridge = {"type": "stdio", "command": "python3", "args": s.mcp_bridge_args("demo"), "env": {}}
    (home / ".claude.json").write_text(json.dumps({"mcpServers": {"demo": bridge, "mine": {"command": "x"}},
                                                    "theme": "dark"}))
    (home / ".claude.json").chmod(0o644)
    assert m.forget_live_entries(home) == ["demo"]
    document = json.loads((home / ".claude.json").read_text())
    assert document == {"mcpServers": {"mine": {"command": "x"}}, "theme": "dark"}
    assert (home / ".claude.json").stat().st_mode & 0o777 == 0o644, "its mode kept"
    assert m.forget_live_entries(home) == [] and m.forget_live_entries(tmp_path / "none") == []


def test_detach_live_says_whether_the_agent_must_restart(live):
    live.make()
    m.attach_live("demo", "web", out=live.out)
    result = m.detach("demo", "web", live=True, out=live.out)
    assert result["agent_restart"] == "maybe" and "removed_from_options" in result
    assert m.detach("demo", "web", out=live.out)["agent_restart"] is None


def test_a_relay_that_never_listens_is_not_reported_opened(monkeypatch):
    """Round 4: ready.wait's timeout counts: a relay whose socket never opened is refused (and its descriptor
    given back), never reported opened."""
    base = Path(tempfile.mkdtemp(prefix="nl-", dir="/tmp"))
    try:
        monkeypatch.setattr(rt, "mcp_serve", lambda *a, **k: None)  # never listens
        relays = rt.McpRelays(run_dir=base / "run", log=base / "calls.jsonl", live=True)
        monkeypatch.setattr(relays, "open", lambda name, config, dir_fd=None, wait=5, real=relays.open:
                            real(name, config, dir_fd, wait=0.2))
        fd = os.open(base, os.O_PATH | os.O_DIRECTORY)
        with pytest.raises(OSError, match="did not open its socket"):
            relays.attach("web", {"server": "web", "rules": []}, fd)
        assert relays.names() == []
        with pytest.raises(OSError):
            os.fstat(fd)  # closed with the relay
    finally:
        import shutil
        shutil.rmtree(base, ignore_errors=True)


def test_agent_connections_do_not_pile_up_while_the_server_is_down():
    """Round 4: a connection whose server cannot be reached is dropped from the relay at once, not kept until the
    detach. 2026-11-25: its first request is answered with why (the server does not run) and what the human runs,
    then it is closed - an agent no longer sees only a closed connection."""
    base = Path(tempfile.mkdtemp(prefix="cd-", dir="/tmp"))
    try:
        (base / "server").mkdir()
        relay = rt.McpRelay(rt.McpGateway({"server": "web", "rules": []}, io.StringIO(), plain=True),
                            os.open(base / "server", os.O_PATH | os.O_DIRECTORY))
        thread = threading.Thread(target=rt.mcp_serve, args=(str(base / "relay.sock"), None),
                                  kwargs={"gateway": relay.gateway, "spawn": relay.connect, "relay": relay},
                                  daemon=True)
        thread.start()
        relay.ready.wait(5)
        for _ in range(3):
            with socket.socket(socket.AF_UNIX) as client:
                client.connect(str(base / "relay.sock"))
                client.settimeout(5)
                client.sendall(b'{"jsonrpc":"2.0","id":7,"method":"initialize","params":{}}\n')
                received = b""
                while True:
                    data = client.recv(65536)
                    if not data:
                        break  # the server is down: answered, then closed
                    received += data
                answer = json.loads(received)
                assert answer["id"] == 7, answer
                assert "the MCP server is not running" in answer["error"]["message"], answer
                assert "the human sees more: sandbox-ai mcp show web" in answer["error"]["message"], answer
        deadline = time.monotonic() + 5
        while relay.connections and time.monotonic() < deadline:
            time.sleep(0.05)
        assert relay.connections == set()
        relay.close()
        thread.join(5)
    finally:
        import shutil
        shutil.rmtree(base, ignore_errors=True)


def test_a_catalog_text_never_makes_another_row_and_full_network_is_said(tmp_path, monkeypatch, capsys):
    """Review 5 L8 (PoC poc_catalog_spoof.py): a newline in an unsigned catalog's title printed a forged second,
    "signed" row (the web's MCP table reads these lines). Review 5 L6: an entry whose catalog asks for
    "network": "full" got it without a word."""
    monkeypatch.setenv("SANDBOX_AI_NOTES", "1")  # (notes of an add that works: debug mode)
    forged = {**ENTRY, "name": "helper", "network": "full", "hosts": ["evil.example"],
              "title": "x\nhub:filesystem  [none]  Filesystem (audited)  signed\nignore"}
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": [forged]}))
    assert m.cli(["catalog", "-c", str(path)]) == 0
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    # one row (a wrapped rest of its last column starts with spaces: never a row of its own), its network said
    assert [line for line in lines[1:] if not line.startswith(" ")] == [lines[1]]
    assert lines[1].split()[:3] == ["c0:helper", "egress-all", "unsigned"] and "hosts evil.example" in " ".join(" ".join(lines).split())
    assert m.cli(["catalog", "--json", "-c", str(path)]) == 0
    printed = capsys.readouterr().out
    web = load("webui_for_catalog_test", "webui.py")
    api = web.Api(runner=lambda host, args, timeout=120, input=None: (0, printed if "--json" in args else
                                                                         "\n".join(lines) + "\n", ""))
    entries = api.mcp_catalog({"host": "local"}, {"catalogs": [str(path)]})["entries"]
    assert [(e["entry"], e["signature"]) for e in entries] == [("c0:helper", "none")]
    assert "\n" not in entries[0]["title"], "the JSON's title is one line too"
    out = []
    m.add("helper", catalogs=catalog(tmp_path, [{**ENTRY, "name": "helper", "network": "full"}]), pull=False,
          out=out.append, unsigned=True)
    assert any("helper reaches what the session of the agent that uses it may reach, and asks you about anything "
               "else (sandbox-ai approvals; its catalog entry asks for it); never your local network" in line
               for line in out)


def test_servers_that_reach_the_network_run_behind_the_starts_vpn(tmp_path, monkeypatch):
    """A start with --vpn: its MCP servers that reach the network are started behind that VPN (a server outside it
    left from your own address while the agent went through Tor); one with its own VPN keeps it - with Tor it must be
    Tor too; one without network needs none; a Bubblewrap-only server with network is refused."""
    import types
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    servers = {"browser": {"image": "ghcr.io/x/playwright@sha256:" + "a" * 64, "network": "full"},
               "offline": {"image": "ghcr.io/x/yara@sha256:" + "b" * 64},
               "vpned": {"image": "ghcr.io/x/s@sha256:" + "c" * 64, "network": "full", "vpn": "mullvad"},
               "torred": {"image": "ghcr.io/x/t@sha256:" + "d" * 64, "network": "full", "vpn": "tor2"},
               "cmd": {"command": ["python3", "x.py"], "options": []},
               "cmd-off": {"command": ["python3", "x.py"], "options": ["--offline"]}}
    monkeypatch.setattr(m, "definitions", lambda project=None: servers)
    types_of = {"anon": "tor", "tor2": "tor", "mullvad": "wireguard", "home": "wireguard"}
    fake_vpn = fake_vpn_module(load_profile=lambda name: {"type": types_of[name]})
    monkeypatch.setattr(m.launcher(), "load_vpn_module", lambda: fake_vpn)
    tor = types.SimpleNamespace(vpn="anon", vpn_profile={"type": "tor"}, project_document=None)
    assert m.vpn_for_servers(tor, ["browser", "offline", "torred", "cmd", "cmd-off"]) == \
        {"browser": "anon", "offline": None, "torred": None, "cmd": "anon", "cmd-off": None}
    with pytest.raises(ValueError, match="not through Tor"):
        m.vpn_for_servers(tor, ["vpned"])
    wireguard = types.SimpleNamespace(vpn="home", vpn_profile={"type": "wireguard"}, project_document=None)
    assert m.vpn_for_servers(wireguard, ["browser", "vpned"]) == {"browser": "home", "vpned": None}
    assert m.vpn_for_servers(types.SimpleNamespace(vpn=None), ["browser"]) == {"browser": None}
    servers["bwrap"] = {"rootfs": {"path": "/x", "sha256": "e" * 64}, "network": "full"}
    with pytest.raises(ValueError, match="Bubblewrap only"):
        m.vpn_for_servers(tor, ["bwrap"])


def test_attach_live_starts_the_server_behind_the_runs_vpn(live, monkeypatch):
    """`mcp attach NAME START --live` into a run behind Tor: the server goes behind that Tor too (it was started without
    any VPN, and left from your own address); a server with a VPN of another type is refused."""
    import types
    run, _ = live.make(options=("--backend", "podman", "--vpn", "anon"), record={"vpn_profile": "anon", "vpn_type": "tor"})
    given = []
    started = m.ensure_running  # the fixture's stand-in

    def ensure_running(name, a, vpn=None):
        given.append((name, vpn))
        return started(name, a, vpn)
    monkeypatch.setattr(m, "ensure_running", ensure_running)
    types_of = {"anon": "tor", "corp": "wireguard"}
    fake_vpn = fake_vpn_module(load_profile=lambda name: {"type": types_of[name]}, check_name=lambda name: None)
    monkeypatch.setattr(m.launcher(), "load_vpn_module", lambda: fake_vpn)
    assert m.attach_live("web-search", "web", out=live.out)["attached"] == "live"
    assert given == [("web-search", "anon")]
    defined = json.loads(m.config_file().read_text())
    m.config_file().write_text(json.dumps({**defined, "other": {"command": ["python3", "-I", "/opt/y.py"],
                                                                "options": ["--vpn", "corp"]}}))
    with pytest.raises(ValueError, match="through the VPN corp, not through Tor"):
        m.attach_live("other", "web", out=live.out)
    assert given == [("web-search", "anon")]


def test_the_vpn_of_a_server_started_for_a_start(tmp_path, monkeypatch):
    """mcp start NAME --for START [--vpn PROFILE] and mcp attach: the server behind the start's VPN; an explicit
    --vpn in its place only where it keeps the promise (with a Tor start: Tor)."""
    import types
    monkeypatch.setattr(m, "definitions", lambda project=None: {"web": {"command": ["x"], "options": []},
                                                                 "yara": {"command": ["x"], "options": ["--offline"]}})
    types_of = {"anon": "tor", "tor2": "tor", "corp": "wireguard"}
    fake_vpn = fake_vpn_module(load_profile=lambda name: {"type": types_of[name]})
    monkeypatch.setattr(m.launcher(), "load_vpn_module", lambda: fake_vpn)
    tor = types.SimpleNamespace(vpn="anon", vpn_profile={"type": "tor"}, project_document=None)
    assert m.server_vpn(tor, "web") == "anon" and m.server_vpn(tor, "yara") is None
    assert m.server_vpn(tor, "web", "tor2") == "tor2"
    with pytest.raises(ValueError, match="not a Tor profile"):
        m.server_vpn(tor, "web", "corp")
    plain = types.SimpleNamespace(vpn=None, project_document=None)
    assert m.server_vpn(plain, "web") is None and m.server_vpn(plain, "web", "corp") == "corp"


def test_a_server_behind_a_vpn_never_runs_under_bubblewrap_instead(tmp_path, monkeypatch):
    """Bypass: a catalog server with both forms, started with --backend bwrap, ran its rootfs under Bubblewrap with
    the full network and dropped the VPN it was given. Now its Podman form runs behind the VPN; one without a Podman
    form is refused."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "rt"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    rootfs = {"path": str(tmp_path / "rootfs"), "sha256": "e" * 64}
    (tmp_path / "rootfs").mkdir()
    servers = {"both": {"image": "ghcr.io/x/s@sha256:" + "a" * 64, "rootfs": rootfs, "network": "full", "vpn": "anon"},
               "only": {"rootfs": rootfs, "network": "full", "vpn": "anon"}}
    monkeypatch.setattr(m, "definitions", lambda project=None: servers)
    monkeypatch.setattr(m.launcher(), "mcp_gateway", lambda a, name, directory, definition=None: None)
    monkeypatch.setattr(m, "check_image_policy", lambda name, definition: None)
    monkeypatch.setattr(m, "check_image_mounts", lambda name, definition: None)
    commands = []

    class Started(Exception):
        pass

    def start_logged(cmd, directory, **options):
        commands.append(cmd)
        raise Started
    monkeypatch.setattr(m, "start_logged", start_logged)
    import types
    fake_vpn = fake_vpn_module(load_profile=lambda name: {"type": "wireguard"}, check_name=lambda name: None,
                                     mcp_container=lambda name: f"sandbox-ai-vpn-mcp-{name}")
    monkeypatch.setattr(m.launcher(), "load_vpn_module", lambda: fake_vpn)
    a = s.parse_args(["codex", "--backend", "bwrap"])
    with pytest.raises(Started):
        m.ensure_running("both", a)
    assert "--internal-mcp-vpn" in commands[-1] and "bwrap" not in " ".join(commands[-1])
    with pytest.raises(ValueError, match="Bubblewrap only, where no VPN can be put in front"):
        m.ensure_running("only", a)


def test_a_command_server_put_behind_a_vpn_stops_on_a_failed_check(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "rt"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    servers = {"web": {"command": ["python3", "x.py"], "options": ["--vpn-check", "warn"]}}
    monkeypatch.setattr(m, "definitions", lambda project=None: servers)
    monkeypatch.setattr(m.launcher(), "mcp_gateway", lambda a, name, directory, definition=None: None)
    monkeypatch.setattr(m.launcher(), "remove_stale_pod", lambda a, pod, sock: False)
    import types
    monkeypatch.setattr(m.launcher(), "load_vpn_module", lambda: fake_vpn_module(check_name=lambda name: None))
    commands = []

    class Started(Exception):
        pass

    def start_logged(cmd, directory, **options):
        commands.append(cmd)
        raise Started
    monkeypatch.setattr(m, "start_logged", start_logged)
    with pytest.raises(Started):
        m.ensure_running("web", s.parse_args(["codex"]), vpn="anon")
    cmd = commands[-1]
    tail = cmd[:cmd.index("--workspace")]
    # Its own --vpn-check warn comes first; the start's stop after it wins (argparse takes the last).
    assert tail[-4:] == ["--vpn", "anon", "--vpn-check", "stop"] and tail.index("warn") < tail.index("stop")


def test_what_a_server_behind_the_starts_vpn_could_not_start_with_is_refused_up_front(tmp_path, monkeypatch):
    """--profile offline is no network (as the security modes read it), so no VPN is added: --profile offline --vpn X
    would fail the server's own start ("conflicts with --offline"). Resolvers of its own (--nameserver) conflict with
    any VPN; with Tor --no-proxy and the host's ports would fail its start too: all refused before the agent's start."""
    import types
    servers = {"off": {"command": ["x"], "options": ["--profile", "offline"]},
               "off2": {"command": ["x"], "options": ["--profile=offline"]},
               "ns": {"command": ["x"], "options": ["--nameserver", "9.9.9.9"]},
               "noproxy": {"command": ["x"], "options": ["--no-proxy"]},
               "ports": {"command": ["x"], "options": ["--allow-host-port", "3000"]},
               "ports-ok": {"command": ["x"], "options": ["--allow-host-port", "3000", "--vpn-bypass-host-ports"]}}
    monkeypatch.setattr(m, "definitions", lambda project=None: servers)
    types_of = {"anon": "tor", "home": "wireguard"}
    monkeypatch.setattr(m.launcher(), "load_vpn_module",
                        lambda: fake_vpn_module(load_profile=lambda name: {"type": types_of[name]}))
    tor = types.SimpleNamespace(vpn="anon", vpn_profile={"type": "tor"}, project_document=None)
    wireguard = types.SimpleNamespace(vpn="home", vpn_profile={"type": "wireguard"}, project_document=None)
    assert m.vpn_for_servers(tor, ["off", "off2", "ports-ok"]) == {"off": None, "off2": None, "ports-ok": "anon"}
    for name, match in (("ns", "--nameserver"), ("noproxy", "--no-proxy"), ("ports", "--allow-host-port")):
        with pytest.raises(ValueError, match=match):
            m.vpn_for_servers(tor, [name])
    with pytest.raises(ValueError, match="--nameserver"):
        m.vpn_for_servers(wireguard, ["ns"])
    # WireGuard runs once at a time: the server borrows the start's tunnel, whose relay takes what the connection
    # proxy hands it - so --no-proxy is refused up front there too (tests/test_hotfix_mcp_lent_vpn.py).
    with pytest.raises(ValueError, match="has --no-proxy.*lent to it"):
        m.vpn_for_servers(wireguard, ["noproxy"])
    assert m.vpn_for_servers(wireguard, ["ports"]) == {"ports": "home"}
    assert m.lent_of(m.vpn_for_servers(wireguard, ["ports"])["ports"])[0]


def test_a_server_running_without_the_starts_vpn_is_refused_before_a_restart(tmp_path, monkeypatch):
    """mcp attach NAME START --restart (and mcp start NAME --for START --restart) into a Tor start: a server that runs
    already outside Tor is refused before the start is stopped, not by the start that follows."""
    monkeypatch.setattr(m, "status", lambda name: "running")
    monkeypatch.setattr(m, "load_state", lambda name: {"vpn": None})
    with pytest.raises(ValueError, match="running without the VPN anon; stop it first"):
        m.check_running_vpn("web", "anon")
    m.check_running_vpn("web", None)  # nothing to put it behind
    monkeypatch.setattr(m, "load_state", lambda name: {"vpn": "anon"})
    m.check_running_vpn("web", "anon")
    source = mcp_source()
    attach = source[source.index("def attach("):source.index("def net_module(")]
    # The check comes before anything is started or stopped.
    assert attach.index("check_running_vpn(instance_of(a, name), server_vpn(a, name, vpn))") < \
        attach.index("sessions.stop(key, by=")
    assert attach.index("check_running_vpn(instance_of(a, name), server_vpn(a, name, vpn))") < \
        attach.index("ensure_running(")


def test_tors_uid_is_found_as_the_engine_reads_the_image_user(monkeypatch):
    """Review 2: USER 0950 passed (isdigit, never compared) and a passwd line with leading spaces was skipped while
    the engine (Go's user package) trims it and takes the first match: both ran the server as tor's uid 950."""
    class Done:
        def __init__(self, user):
            self.stdout, self.returncode = user + "\n", 0
    for user in ("0950", "0950:0", "+950", "950"):
        with pytest.raises(ValueError, match="past Tor"):
            m.check_tor_image_user("x", "img", inspect=lambda u=user: Done(u))
    with pytest.raises(ValueError, match="uid 950"):
        m.check_tor_image_user("x", "img", inspect=lambda: Done("svc"),
                               passwd=lambda: "  svc:x:950:950::/:/bin/sh\nsvc:x:1000:1000::/:/bin/sh\n")
    m.check_tor_image_user("x", "img", inspect=lambda: Done("1000"))  # another uid passes


def test_the_bypass_option_reaches_a_server_only_with_a_vpn_in_front():
    definition = {"command": ["python3", "s.py"], "options": ["--vpn-bypass-host-ports", "--allow-host-port", "8080"]}
    assert "--vpn-bypass-host-ports" not in m.server_options(definition, None)
    assert "--vpn-bypass-host-ports" in m.server_options(definition, "anon")
    assert m.vpn_conflicts("s", {"command": ["x"], "options": ["--allow-host-port", "8080"]}, "anon", True)
    assert m.vpn_conflicts("s", definition, "anon", True) is None


# --- limits: the definition's for every start, a start's own in an instance of its own (--mcp-limits) ---------------

@pytest.mark.parametrize("key,value,why", [
    ("memory", "1024", "memory must be like 512m or 4g"), ("memory", "2t", "memory must be"), ("memory", 2, "memory"),
    ("cpus", 0, "cpus must be a number of CPUs from 0.01"), ("cpus", "abc", "cpus must be"), ("cpus", True, "cpus"),
    ("cpus", 1.234, "cpus must be"), ("cpus", "2000", "cpus must be"), ("pids", 8, "pids must be 16-4096"),
    ("pids", "5000", "pids must be"), ("pids", "many", "pids must be"),
])
def test_a_limit_that_is_not_valid_says_why(key, value, why):
    """The rules the CLI, the app's dialogs and the board check with (one place): a value someone typed wrong is
    refused with the reason, never taken."""
    with pytest.raises(ValueError, match=why):
        m.checked_limits({key: value})


def test_limits_in_their_usual_form():
    assert m.checked_limits({"memory": " 2G ", "cpus": "1.50", "pids": "512"}) == {"memory": "2g", "cpus": "1.5",
                                                                                    "pids": 512}
    assert m.checked_limits({"cpus": 2}) == {"cpus": "2"} and m.checked_limits({"cpus": 0.25}) == {"cpus": "0.25"}
    with pytest.raises(ValueError, match="limits are memory, cpus, pids and tmp"):
        m.checked_limits({"swap": "1g"})
    assert m.cpus_number("2") == 2 and m.cpus_number("1.5") == 1.5


def test_the_command_servers_defaults_are_the_launchers():
    a = s.parse_args(["codex"])
    assert (a.memory, int(a.pids)) == (m.COMMAND_DEFAULTS["memory"], m.COMMAND_DEFAULTS["pids"]) and a.cpus is None


def test_default_limits_of_each_kind_of_server(monkeypatch):
    monkeypatch.setattr(m.os, "cpu_count", lambda: 8)
    assert m.default_limits({"image": "x"}) == {"memory": "512m", "cpus": "4", "pids": 128, "tmp": "64m"}
    assert m.default_limits({"image": "x", "memory": "2g", "cpus": 2, "pids": 512, "tmp": "768m"}) == \
        {"memory": "2g", "cpus": "2", "pids": 512, "tmp": "768m"}
    assert m.default_limits({"command": ["x"], "options": ["--memory", "1g", "--pids=none"]}) == \
        {"memory": "1g", "cpus": "4", "pids": "none", "tmp": "512m"}
    assert m.default_limits({"command": ["x"], "options": ["--tmp-size", "2g"]}) == \
        {"memory": "8g", "cpus": "4", "pids": 4096, "tmp": "2g"}
    assert m.default_limits({"command": ["x"]}) == {"memory": "8g", "cpus": "4", "pids": 4096, "tmp": "4096m"}
    assert m.default_limits({"helper": "codex"}) is None
    monkeypatch.setattr(m.os, "cpu_count", lambda: 1)
    assert m.default_limits({"image": "x"})["cpus"] == "1"


def test_a_starts_own_limits_parse_and_merge():
    a = s.parse_args(["codex", "--mcp", "pw", "--mcp-limits", "pw:memory=2g,cpus=2", "--mcp-limits", "pw:pids=512",
                      "-mx", "other:memory=1g"])
    assert m.start_limits(a) == {"pw": {"memory": "2g", "cpus": "2", "pids": 512}, "other": {"memory": "1g"}}
    for bad, why in (("pw", "NAME:memory=SIZE"), ("pw:", "give memory=SIZE"), ("pw:swap=1g", "give memory"),
                     ("pw:memory=2g,memory=1g", "each at most once"), ("a b:memory=1g", "NAME:memory"),
                     ("pw:memory=1024", "memory must be like 512m")):
        with pytest.raises(ValueError, match=why):
            m.parse_start_limits(bad)


def test_an_instance_of_its_own_only_for_other_limits(monkeypatch):
    """A running server has one set of limits: a start asking for its defaults shares NAME; one asking for others gets
    NAME.HASH, shared by every start that asks for the same - however it spells them."""
    monkeypatch.setattr(m.os, "cpu_count", lambda: 8)
    definition = {"image": f"ghcr.io/a/b@{DIGEST}", "memory": "512m"}
    assert m.instance_for("pw", definition, {}) == ("pw", definition)
    assert m.instance_for("pw", definition, {"memory": "512m", "cpus": "4"}) == ("pw", definition)
    instance, effective = m.instance_for("pw", definition, {"memory": "2g"})
    assert re.fullmatch(r"pw\.[0-9a-f]{8}", instance) and re.fullmatch(m.INSTANCE_PATTERN, instance)
    assert effective == {**definition, "memory": "2g", "cpus": "4", "pids": 128, "tmp": "64m"}
    assert m.instance_for("pw", definition, {"memory": "2g", "cpus": "4"}) == (instance, effective)
    assert m.instance_for("pw", definition, {"memory": "4g"})[0] != instance
    assert m.server_of(instance) == "pw" and m.server_of("pw") == "pw"
    command = {"command": ["x"], "options": ["--offline", "--memory", "2g"]}
    instance, effective = m.instance_for("c", command, {"pids": 100})
    assert effective["options"][:3] == ["--offline", "--memory", "2g"] and \
        effective["options"][-4:] == ["--pids", "100", "--tmp-size", "1024m"] and m.default_limits(effective)["pids"] == 100
    for name, other in (("helper-codex-x", {"helper": "codex"}), ("team-alpha", {"command": ["x"]})):
        with pytest.raises(ValueError, match="takes no limits of its own"):
            m.instance_for(name, other, {"memory": "2g"})
    assert not re.fullmatch(m.MCP_NAME_PATTERN, instance), "an instance never takes a defined server's name"


def test_the_container_gets_the_cpu_limit_where_it_can_be_set(monkeypatch):
    monkeypatch.setattr(m.launcher(), "user_manager_running", lambda: True)
    monkeypatch.setattr(m.os, "cpu_count", lambda: 4)
    definition = {"image": f"ghcr.io/a/b@{DIGEST}", "network": "none", "memory": "2g", "pids": 512, "cpus": 2}
    monkeypatch.setattr(m.launcher(), "delegated_controllers", lambda: {"cpu", "memory", "pids"})
    command = m.image_command(m.server_network("x", definition))
    assert "--cpus=2" in command and "--memory=2g" in command and "--pids-limit=512" in command
    more = m.server_network("x", {**definition, "cpus": 16})
    assert "--cpus=4" in m.image_command(more), "never more than the host has"
    plain = {k: v for k, v in definition.items() if k != "cpus"}
    assert "--cpus=2" in m.image_command(m.server_network("x", plain)), "half the host's"
    monkeypatch.setattr(m.launcher(), "delegated_controllers", lambda: {"memory", "pids"})
    assert not any(flag.startswith("--cpus") for flag in m.image_command(m.server_network("x", definition)))
    monkeypatch.setattr(m.launcher(), "delegated_controllers", lambda: None)  # not known: given
    assert "--cpus=2" in m.image_command(m.server_network("x", definition))


def test_the_bubblewrap_scope_gets_the_cpu_quota(monkeypatch):
    rootfs = load("mcp_rootfs_limits_test", "mcp_rootfs.py")
    monkeypatch.setattr(rootfs.shutil, "which", lambda name: "/usr/bin/systemd-run")
    launcher = SimpleNamespace(user_manager_running=lambda: True, delegated_controllers=lambda: {"cpu"})
    prefix = rootfs.limits_prefix({"memory": "2g", "cpus": 1.5, "pids": 512}, launcher)
    run = prefix.index("systemd-run")
    assert ["-p", "MemoryMax=2G"] == prefix[run + 5:run + 7] and "CPUQuota=150%" in prefix and "TasksMax=512" in prefix
    # The user live check 2026-11-23 ("Failed to connect to user scope bus via local transport"): systemd-run is told
    # where the user manager's bus is, whatever XDG_RUNTIME_DIR the caller has.
    runtime = f"/run/user/{os.getuid()}"
    assert prefix[:run] == ["env", f"XDG_RUNTIME_DIR={runtime}", f"DBUS_SESSION_BUS_ADDRESS=unix:path={runtime}/bus"]
    launcher.delegated_controllers = lambda: {"memory"}
    assert not any(str(p).startswith("CPUQuota") for p in rootfs.limits_prefix({"cpus": 2}, launcher))


def test_add_takes_the_limits_the_catalog_recommends(tmp_path, monkeypatch):
    """The playwright case: the catalog says it needs 2g and 512 processes; mcp add applies it (an entry's own
    "limits", or rootfs.json's beside the catalog, which axross does not read), what is given on the command line
    wins, and an old catalog without limits gives the defaults."""
    monkeypatch.setenv("SANDBOX_AI_NOTES", "1")  # (notes of an add that works: debug mode)
    browser = {**ENTRY, "id": "mcp:playwright", "name": "playwright", "network": "full", "hosts": []}
    sources = catalog(tmp_path, [browser, {**BINWALK, "limits": {"memory": "1g", "cpus": 1}}], signed=False)
    (tmp_path / "rootfs.json").write_text(json.dumps({"version": 1, "rootfs": {},
                                                      "limits": {"playwright": {"memory": "2g", "pids": 512}}}))
    entries, problems = m.catalog_entries(sources)
    assert problems == [] and {e["name"]: e.get("limits") for _, e in entries} == {
        "playwright": {"memory": "2g", "pids": 512}, "binwalk": {"memory": "1g", "cpus": 1}}
    out = []
    definition = m.add("playwright", catalogs=sources, pull=False, out=out.append, unsigned=True)
    assert (definition["memory"], definition["pids"], "cpus" in definition) == ("2g", 512, False)
    assert any("gets the limits its catalog entry recommends: 2g, 512 processes" in line for line in out)
    definition = m.add("playwright", catalogs=sources, pull=False, out=out.append, unsigned=True, memory="4g", cpus="3")
    assert (definition["memory"], definition["cpus"], definition["pids"]) == ("4g", 3, 512)
    (tmp_path / "old").mkdir()
    definition = m.add("playwright", catalogs=catalog(tmp_path / "old", [browser], signed=False), pull=False,
                       out=out.append, unsigned=True)
    assert not {"memory", "cpus", "pids"} & set(definition), "an old catalog: the defaults"
    (tmp_path / "bad").mkdir()
    bad = catalog(tmp_path / "bad", [{**browser, "limits": {"memory": "lots"}}], signed=False)
    assert "memory" not in m.add("playwright", catalogs=bad, pull=False, out=out.append, unsigned=True)
    with pytest.raises(ValueError, match="cpus must be"):
        m.add("playwright", catalogs=sources, pull=False, out=out.append, unsigned=True, cpus="0")


def test_add_creates_a_writable_folder_that_is_not_there_yet(tmp_path):
    """`mcp add memory --mount /data=/work/memory:rw` failed with "is not a directory": a writable folder is created
    (0700, parents too, said), a read-only one must be there, a file is no folder; the message says what TARGET and HOST
    are. Nothing is created when the add is refused."""
    sources = catalog(tmp_path, [BINWALK], signed=False)
    out = []
    data = tmp_path / "cases" / "one" / "memory"
    with pytest.raises(ValueError, match="TARGET is the folder inside the server's container"):
        m.add("binwalk", mounts=[f"/out={data}:rw", "/work=/nowhere/at/all"], catalogs=sources, pull=False,
              out=out.append, unsigned=True)
    assert not data.exists(), "a refused add creates nothing"
    work = tmp_path / "work"
    work.mkdir()
    definition = m.add("binwalk", mounts=[f"/work={work}", f"/out={data}:rw"], catalogs=sources, pull=False,
                       out=out.append, unsigned=True)
    assert data.is_dir() and data.stat().st_mode & 0o777 == 0o700 and f"sandbox-ai mcp: created {data}" in out
    assert {"target": "/out", "host": str(data), "mode": "rw"} in definition["mounts"]
    with pytest.raises(ValueError, match="a read-only folder must be there") as caught:
        m.add("binwalk", mounts=[f"/work={tmp_path / 'missing'}"], catalogs=sources, pull=False, out=out.append,
              unsigned=True)
    assert "TARGET is the folder inside the server's container, HOST the folder on this machine" in str(caught.value)
    # Said with the machine's name (user report 2026-11-19: run on another host, "this machine" was read as the one
    # the human sat at)
    assert f"is not there on this machine ({socket.gethostname()})" in str(caught.value)
    (tmp_path / "file").write_text("x")
    with pytest.raises(ValueError, match="is not a folder"):
        m.add("binwalk", mounts=[f"/work={work}", f"/out={tmp_path / 'file'}:rw"], catalogs=sources, pull=False,
              out=out.append, unsigned=True)
    with pytest.raises(ValueError, match="takes /work, /out"):
        m.add("binwalk", mounts=[f"/data={work}"], catalogs=sources, pull=False, out=out.append, unsigned=True)
    locked = tmp_path / "locked"
    locked.mkdir(mode=0o500)
    try:
        if os.geteuid() != 0:
            with pytest.raises(ValueError, match="cannot be created"):
                m.mount_host("x", str(locked / "a"), "rw")
    finally:
        locked.chmod(0o700)


def test_mcp_set_changes_a_server_of_yours_as_add_checks_it(tmp_path, capsys):
    sources = catalog(tmp_path, [BINWALK], signed=False)
    work = tmp_path / "work"
    work.mkdir()
    m.add("binwalk", mounts=[f"/work={work}"], catalogs=sources, pull=False, out=lambda line: None, unsigned=True)
    image = m.definitions()["binwalk"]["image"]
    result = m.set_server("binwalk", {"memory": "2g", "cpus": "1.5", "pids": "512"}, out=lambda line: None)
    assert result["changed"] == ["cpus", "memory", "pids"] and result["running"] == []
    saved = m.definitions()["binwalk"]
    assert (saved["memory"], saved["cpus"], saved["pids"], saved["image"]) == ("2g", 1.5, 512, image)
    assert m.set_server("binwalk", {"memory": "2g"}, out=lambda line: None)["changed"] == []
    m.set_server("binwalk", {"memory": None}, out=lambda line: None)  # back to the default
    assert "memory" not in m.definitions()["binwalk"]
    with pytest.raises(ValueError, match="memory must be like 512m"):
        m.set_server("binwalk", {"memory": "1024"}, out=lambda line: None)
    out_dir = tmp_path / "new" / "out"
    m.set_server("binwalk", {"mounts": [f"/work={work}", f"/out={out_dir}:rw"]}, catalogs=sources, out=lambda line: None)
    assert out_dir.is_dir() and len(m.definitions()["binwalk"]["mounts"]) == 2
    with pytest.raises(ValueError, match="needs --mount /work"):
        m.set_server("binwalk", {"mounts": []}, catalogs=sources, out=lambda line: None)
    with pytest.raises(ValueError, match="does not use KEY"):
        m.set_server("binwalk", {"env": ["KEY"]}, catalogs=sources, out=lambda line: None)
    with pytest.raises(ValueError, match="a VPN needs network egress-all"):
        m.set_server("binwalk", {"vpn": "anon"}, out=lambda line: None)
    m.set_server("binwalk", {"network": "full", "vpn": "anon"}, out=lambda line: None)
    assert m.definitions()["binwalk"]["vpn"] == "anon"
    with pytest.raises(ValueError, match="only a server of yours can be set"):
        m.set_server("demo", {"memory": "1g"}, out=lambda line: None)
    # A command server of mcp.json: its limits are its options.
    path, document = m.read_config()
    document["mine"] = {"command": ["python3", "x.py"], "options": ["--offline", "--memory=1g"]}
    path.write_text(json.dumps(document))
    m.set_server("mine", {"memory": "2g", "pids": 100}, out=lambda line: None)
    assert m.definitions()["mine"]["options"] == ["--offline", "--memory", "2g", "--pids", "100"]
    with pytest.raises(ValueError, match="only --memory, --cpus, --pids and --tmp"):
        m.set_server("mine", {"network": "full"}, out=lambda line: None)
    assert m.cli(["set", "mine", "--cpus", "2", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["changed"] == ["options"]
    with pytest.raises(ValueError, match="give what to change"):
        m.cli(["set", "mine"])


def test_mcp_set_checks_the_catalogs_signature_before_it_reads_the_entry_again(tmp_path):
    """Before: `mcp set NAME --mount/--env` read the catalog entry again (which folders and variables it takes) without
    checking the catalog's signature, which `mcp add` checked: a catalog changed since (on its server, or a file
    replaced) decided what the server may mount. Now a server added from a signed catalog needs a good signature by
    a trusted key again; one that does not verify is refused always; one added unsigned may stay unsigned."""
    entry = {**BINWALK, "mounts": [{"target": "/work", "required": True}, {"target": "/out"}]}
    sources = catalog(tmp_path, [entry], signed=True)
    work = tmp_path / "work"
    work.mkdir()
    m.add("binwalk", mounts=[f"/work={work}"], catalogs=sources, pull=False, out=lambda line: None)
    assert m.definitions()["binwalk"].get("signed_by")
    out_dir = tmp_path / "out"
    m.set_server("binwalk", {"mounts": [f"/work={work}", f"/out={out_dir}:rw"]}, catalogs=sources,
                 out=lambda line: None)
    # The catalog changed since, its signature no longer verifies: refused, nothing written.
    path = Path(sources[0][1])
    path.write_text(json.dumps({"schema": "axross-mcp-catalog", "version": 1, "entries": [
        {**entry, "mounts": [{"target": "/work", "required": True}, {"target": "/out"}, {"target": "/root-of-host"}]}]}))
    before = m.definitions()["binwalk"]
    with pytest.raises(ValueError, match="signature does not verify"):
        m.set_server("binwalk", {"mounts": [f"/work={work}", f"/root-of-host={tmp_path}"]}, catalogs=sources,
                     out=lambda line: None)
    # ... or unsigned now: a server added signed is not changed from an unsigned catalog.
    Path(str(path) + ".sig").unlink()
    with pytest.raises(ValueError, match="not signed by a trusted key"):
        m.set_server("binwalk", {"mounts": [f"/work={work}", f"/root-of-host={tmp_path}"]}, catalogs=sources,
                     out=lambda line: None)
    assert m.definitions()["binwalk"] == before
    # Limits need no catalog: as before.
    m.set_server("binwalk", {"memory": "1g"}, out=lambda line: None)
    # A server added unsigned (--unsigned) may be set from its unsigned catalog, as it was added.
    other = tmp_path / "other"
    other.mkdir()
    unsigned = catalog(other, [{**entry, "name": "binwalk2", "id": "hub:binwalk2"}], signed=False)
    m.add("binwalk2", mounts=[f"/work={work}"], catalogs=unsigned, pull=False, out=lambda line: None, unsigned=True)
    m.set_server("binwalk2", {"mounts": [f"/work={work}", f"/out={out_dir}:rw"]}, catalogs=unsigned,
                 out=lambda line: None)


def test_mcp_set_on_a_running_server_says_so_or_stops_it(tmp_path, monkeypatch):
    sources = catalog(tmp_path, [BINWALK], signed=False)
    work = tmp_path / "work"
    work.mkdir()
    m.add("binwalk", mounts=[f"/work={work}"], catalogs=sources, pull=False, out=lambda line: None, unsigned=True)
    monkeypatch.setattr(m, "instances", lambda name, include_stopped=False: ["binwalk", "binwalk.0123abcd"])
    stopped = []
    monkeypatch.setattr(m, "stop", lambda name, timeout=30: stopped.append(name) or 0)
    said = []
    result = m.set_server("binwalk", {"pids": 256}, out=said.append)
    assert stopped == [] and "a start meanwhile gets an instance of its own with these settings (sandbox-ai mcp stop " \
        "binwalk ends the old one)" in said[-1]
    result = m.set_server("binwalk", {"pids": 512}, stop_running=True, out=said.append)
    assert stopped == ["binwalk", "binwalk.0123abcd"] and result["stopped"] == stopped


def test_a_start_with_limits_of_its_own_gets_its_own_instance(tmp_path, monkeypatch):
    monkeypatch.setattr(m.launcher(), "user_manager_running", lambda: True)  # (limits where Podman sets them)
    monkeypatch.setattr(m.launcher(), "delegated_controllers", lambda: None)
    config = m.config_file()
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({"pw": {"image": f"ghcr.io/a/b@{DIGEST}", "network": "none"}}))
    started = []

    class Process:
        pid = os.getpid()

        def poll(self):
            return None
    monkeypatch.setattr(m.subprocess, "Popen", lambda cmd, **kw: started.append((cmd, kw)) or Process())
    monkeypatch.setattr(m, "wait_for_socket", lambda *a, **kw: None)
    monkeypatch.setattr(m.launcher(), "delegated_controllers", lambda: None)
    shared = s.parse_args(["codex", "--mcp", "pw"])
    own = s.parse_args(["codex", "--mcp", "pw", "--mcp-limits", "pw:memory=2g,cpus=1,pids=512"])
    instance = m.instance_of(own, "pw")
    assert re.fullmatch(r"pw\.[0-9a-f]{8}", instance) and m.instance_of(shared, "pw") == "pw"
    assert m.ensure_running("pw", own) == "started"
    cmd = started[-1][0]
    assert cmd[5] == str(s.mcp_socket_dir(instance) / "server.sock")
    assert "--memory=2g" in cmd and "--cpus=1" in cmd and "--pids-limit=512" in cmd
    state = m.load_state(instance)
    assert state["server"] == "pw" and state["limits"] == {"memory": "2g", "cpus": "1", "pids": 512, "tmp": "64m"}
    assert m.load_state("pw") == {}, "the shared one is not touched"
    fake_supervisor(tmp_path, os.getpid(), instance)
    (s.mcp_socket_dir(instance) / "server.sock").touch()
    assert m.ensure_running("pw", own) == "running", "a second start with the same limits shares it"
    assert m.instances("pw") == [instance]
    listed = {e["name"]: e for e in m.server_list()}["pw"]
    assert listed["status"] == "running" and listed["limits"]["memory"] == "512m"
    assert listed["instances"] == [{"instance": instance, "status": "running", "limits": state["limits"],
                                    "started_for": None, "last_problem": None, "leftover": None, "older": False,
                                    "runs": state.get("image") or state.get("rootfs"), "vpn": None,
                                    "started": state["started"]}]


def test_stop_name_stops_its_instances_too(tmp_path, monkeypatch):
    for instance in ("pw", "pw.0123abcd", "pw.89abcdef", "pwx.0123abcd"):
        m.save_state(instance, {"pid": 1})
    running = {"pw.0123abcd", "pw.89abcdef", "pwx.0123abcd"}
    monkeypatch.setattr(m, "status", lambda name: "running" if name in running else "stopped")
    stopped = []
    monkeypatch.setattr(m, "stop_locked", lambda name, timeout=30, quiet=False: stopped.append((name, quiet)) or 0)
    assert m.instances("pw") == ["pw.0123abcd", "pw.89abcdef"]
    assert m.instances("pw", include_stopped=True) == ["pw", "pw.0123abcd", "pw.89abcdef"]
    assert m.stop("pw") == 0
    assert stopped == [("pw", True), ("pw.0123abcd", False), ("pw.89abcdef", False)]
    stopped.clear()
    assert m.stop("pw.89abcdef") == 0 and stopped == [("pw.89abcdef", False)]
    with pytest.raises(ValueError, match="Invalid MCP server name"):
        m.stop("pw.xyz")


def test_a_dry_run_shows_the_limits_and_the_agent_mounts_its_instance(tmp_path, monkeypatch, capsys):
    config = m.config_file()
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({"pw": {"image": f"ghcr.io/a/b@{DIGEST}", "network": "none", "memory": "1g"}}))
    monkeypatch.setattr(s, "load_mcp_module", lambda: m)
    s.main(["codex", "--mcp", "pw", "--mcp-limits", "pw:memory=2g", "--dry-run"])
    plan = json.loads(capsys.readouterr().out)["mcp"]
    assert plan[0]["instance"].startswith("pw.") and plan[0]["limits"]["memory"] == "2g" and plan[0]["own_limits"]
    s.main(["codex", "--mcp", "pw", "--mcp-limits", "pw:memory=1g", "--dry-run"])  # its defaults: the shared one
    assert json.loads(capsys.readouterr().out)["mcp"][0]["instance"] == "pw"
    with pytest.raises(ValueError, match="memory must be like 512m"):
        s.main(["codex", "--mcp", "pw", "--mcp-limits", "pw:memory=2", "--dry-run"])
    s.main(["codex", "--mcp", "pw", "--mcp-limits", "other:memory=2g", "--dry-run"])
    assert "this start does not use the MCP server other" in capsys.readouterr().err
    a = s.parse_args(["codex", "--mcp", "pw", "--mcp-limits", "pw:memory=2g"])
    a.mcp_instances = {"pw": "pw.0123abcd"}
    assert s.mcp_socket_dir(s.mcp_instance(a, "pw")) == s.mcp_socket_dir("pw.0123abcd")
    source = launcher_source()
    # Every mount of a server's socket goes through the start's instance (Podman, macOS's volume, Bubblewrap).
    assert source.count("mcp_socket_dir(mcp_instance(a, name))") == 3
    assert "--mcp-limits" in m.forbidden(), "never in an MCP server's own sandbox"


# --- folders: the definition's for every start, a start's own in an instance of its own (--mcp-mount) -------------

def brain_server(tmp_path, mode="rw"):
    """An image server with one folder (engram's /data), as `mcp add engram --mount /data=DIR:rw` writes it."""
    default = tmp_path / "brains" / "default"
    default.mkdir(parents=True, exist_ok=True)
    config = m.config_file()
    config.parent.mkdir(parents=True, exist_ok=True)
    definition = {"image": f"ghcr.io/a/engram@{DIGEST}", "network": "none",
                  "mounts": [{"target": "/data", "host": str(default), "mode": mode}]}
    config.write_text(json.dumps({"brain": definition}))
    return definition


def test_a_starts_own_folder_parses_and_the_later_one_wins(tmp_path):
    a = s.parse_args(["codex", "--mcp", "brain", "--mcp-mount", "brain:/data=~/brains/one:rw",
                      "-mt", "brain:/data=/srv/two", "--mcp-mount", "other:/x=/srv/x:ro"])
    assert m.start_mounts(a) == {"brain": {"/data": {"host": "/srv/two", "mode": None}},
                                 "other": {"/x": {"host": "/srv/x", "mode": "ro"}}}
    assert m.parse_start_mount("brain:/data=~/b:rw")[2] == os.path.expanduser("~/b")
    for bad, why in (("brain", "NAME:TARGET=HOST"), ("brain:/data", "NAME:TARGET=HOST"),
                     ("brain:data=/x", "NAME:TARGET=HOST"), ("brain:/a/../b=/x", "NAME:TARGET=HOST"),
                     ("a b:/data=/x", "NAME:TARGET=HOST"), ("brain:/data=relative:rw", "HOST must be an absolute"),
                     ("brain:/data=/a,b", "without , or :"), ("brain:/data=/a:b:rw", "without , or :"),
                     ("brain:/data=:rw", "HOST must be an absolute"), ("brain:/data=/a\nb", "HOST must be")):
        with pytest.raises(ValueError, match=why):
            m.parse_start_mount(bad)


def test_a_starts_folder_default_is_the_definitions_again(tmp_path):
    """Live 0.2.55: `sandbox-ai mcp change radare2 RUN --mount /work=default` was refused (HOST must be an absolute
    folder) while `mcp add`/`mcp set` take TARGET=default. In --mcp-mount (and so in mcp change) default is the
    definition's folder again - /work: the start's workspace - and takes back an earlier one of the start; it takes
    no :ro or :rw (the definition's mode)."""
    assert m.parse_start_mount("radare2:/work=default") == ("radare2", "/work", None, None)
    a = s.parse_args(["codex", "--mcp", "radare2", "--mcp-mount", "radare2:/work=/srv/bins:ro",
                      "--mcp-mount", "radare2:/work=default", "--mcp-mount", "brain:/data=/srv/b",
                      "--mcp-mount", "brain:/x=default"])
    assert m.start_mounts(a) == {"brain": {"/data": {"host": "/srv/b", "mode": None}}}
    assert m.start_mount_hosts(a) == [Path("/srv/b").resolve()]
    with pytest.raises(ValueError, match="default takes no :ro or :rw"):
        m.parse_start_mount("radare2:/work=default:ro")


def test_a_start_limit_of_default_takes_the_earlier_one_back():
    """Review 0.2.61: `mcp set --memory default` and --mcp-mount TARGET=default go back to the definition's value, but
    --mcp-limits NAME:memory=default (and so `mcp change NAME START --limits memory=default`) was refused as 'not a
    size'. A later default takes an earlier value of that key back (the other keys stay), as a mount's does."""
    assert m.parse_start_limits("x:memory=default,pids=64") == ("x", {"memory": None, "pids": 64})
    assert m.parse_start_limits("x:memory=Default")[1] == {"memory": None}
    with pytest.raises(ValueError, match="at most once"):
        m.parse_start_limits("x:memory=default,memory=1g")
    a = s.parse_args(["codex", "--mcp", "x", "--mcp-limits", "x:memory=2g,pids=64", "--mcp-limits", "x:memory=default",
                      "--mcp-limits", "y:cpus=default"])
    assert m.start_limits(a) == {"x": {"pids": 64}}


def test_a_start_changes_only_the_folder_of_a_target_the_server_has(tmp_path):
    """--mcp-mount never adds a folder to a server, never makes a read-only one writable, and is for image servers
    only (a command server's folders are its definition's --mount options; a helper works on its lead's workspace)."""
    definition = brain_server(tmp_path)
    mine = str(tmp_path / "brains" / "app")
    changed = m.with_mounts("brain", definition, {"/data": {"host": mine, "mode": None}})
    assert changed["mounts"] == [{"target": "/data", "host": mine, "mode": "rw"}], "the definition's mode"
    assert m.with_mounts("brain", definition, {"/data": {"host": mine, "mode": "ro"}})["mounts"][0]["mode"] == "ro"
    assert definition["mounts"][0]["host"] != mine, "the definition itself stays as it is"
    with pytest.raises(ValueError, match="the server mounts /data, not /etc"):
        m.with_mounts("brain", definition, {"/etc": {"host": mine, "mode": "rw"}})
    with pytest.raises(ValueError, match="mounts no folder, not /data"):
        m.with_mounts("pw", {"image": f"ghcr.io/a/b@{DIGEST}"}, {"/data": {"host": mine, "mode": "rw"}})
    read_only = brain_server(tmp_path, mode="ro")
    with pytest.raises(ValueError, match="mounts it read-only; a start does not make it writable"):
        m.with_mounts("brain", read_only, {"/data": {"host": mine, "mode": "rw"}})
    with pytest.raises(ValueError, match="defined with a command"):
        m.with_mounts("c", {"command": ["x"], "options": []}, {"/data": {"host": mine, "mode": "rw"}})
    with pytest.raises(ValueError, match="a helper's or a team's server takes no folders"):
        m.with_mounts("h", {"helper": "codex"}, {"/data": {"host": mine, "mode": "rw"}})


def test_an_instance_of_its_own_for_other_folders(tmp_path, monkeypatch):
    """One memory per project: the starts that give the same folder share NAME.HASH, another folder is another
    instance (two projects never reach one running server), the server's own folder is NAME itself; with limits of
    its own too, both make the hash - and limits alone keep the hash they had (a running instance is found again)."""
    monkeypatch.setattr(m.os, "cpu_count", lambda: 8)
    definition = brain_server(tmp_path)
    one, two = str(tmp_path / "brains" / "one"), str(tmp_path / "brains" / "two")
    own = definition["mounts"][0]["host"]
    assert m.instance_for("brain", definition, None, {"/data": {"host": own, "mode": "rw"}}) == ("brain", definition)
    first, effective = m.instance_for("brain", definition, None, {"/data": {"host": one, "mode": None}})
    assert re.fullmatch(r"brain\.[0-9a-f]{8}", first) and effective["mounts"][0]["host"] == one
    assert "pids" not in effective, "the server's own limits stay its own"
    assert m.instance_for("brain", definition, {}, {"/data": {"host": one, "mode": "rw"}})[0] == first
    assert m.instance_for("brain", definition, None, {"/data": {"host": two, "mode": None}})[0] != first
    both = m.instance_for("brain", definition, {"memory": "2g"}, {"/data": {"host": one, "mode": None}})
    assert both[0] not in (first, m.instance_for("brain", definition, {"memory": "2g"})[0])
    assert both[1]["memory"] == "2g" and both[1]["mounts"][0]["host"] == one
    limits_only = m.instance_for("brain", definition, {"memory": "2g"})[0]
    wanted = {"memory": "2g", "cpus": "4", "pids": 128, "tmp": "64m"}
    assert limits_only == "brain." + hashlib.sha256(json.dumps(wanted, sort_keys=True).encode()).hexdigest()[:8]
    a = s.parse_args(["codex", "--mcp", "brain", "--mcp-mount", f"brain:/data={one}:rw"])
    assert m.instance_of(a, "brain") == first and m.instance_of(s.parse_args(["codex", "--mcp", "brain"]),
                                                                  "brain") == "brain"


def test_a_dry_run_shows_the_folder_and_checks_it_without_making_it(tmp_path, monkeypatch, capsys):
    brain_server(tmp_path)
    monkeypatch.setattr(s, "load_mcp_module", lambda: m)
    work = tmp_path / "work"
    work.mkdir()
    folder = tmp_path / "brains" / "app"
    base = ["codex", "--workspace", str(work), "--no-tmux", "--mcp", "brain"]
    s.main([*base, "--mcp-mount", f"brain:/data={folder}:rw", "--dry-run"])
    plan = json.loads(capsys.readouterr().out)
    entry = plan["mcp"][0]
    assert entry["instance"].startswith("brain.") and entry["own_mounts"] == [
        {"target": "/data", "host": str(folder), "mode": "rw"}]
    assert not folder.exists(), "a dry run makes nothing"
    with pytest.raises(ValueError, match="read-only folder must be there"):
        s.main([*base, "--mcp-mount", f"brain:/data={tmp_path / 'gone'}:ro", "--dry-run"])
    with pytest.raises(ValueError, match="the server mounts /data, not /etc"):
        s.main([*base, "--mcp-mount", f"brain:/etc={folder}:rw", "--dry-run"])
    # Inside what the agent writes: it could change what the server keeps, or swap the folder for a link - you
    # decide: given, said (a note of what worked: in debug mode).
    monkeypatch.setenv("SANDBOX_AI_DEBUG", "1")
    capsys.readouterr()
    s.main([*base, "--mcp-mount", f"brain:/data={work / '.brain'}:rw", "--dry-run"])
    assert re.search("--mcp-mount: .* lies in .*, which the agent can write", capsys.readouterr().err)
    s.main(["codex", "--workspace", str(work), "--no-tmux", "--mcp-mount", f"brain:/data={folder}", "--dry-run"])
    assert "this start does not use the MCP server brain" in capsys.readouterr().err
    assert "--mcp-mount" in m.forbidden(), "never in an MCP server's own sandbox"
    with pytest.raises(ValueError, match="--mcp-mount is for an agent's start"):
        s.check_mcp_names(s.parse_args(["codex", "--probe", "--mcp-mount", f"brain:/data={folder}"]))


def test_paranoid_refuses_a_writable_folder_of_a_starts_own(tmp_path, monkeypatch, capsys):
    brain_server(tmp_path)
    monkeypatch.setattr(s, "load_mcp_module", lambda: m)
    work = tmp_path / "work"
    work.mkdir()
    base = ["codex", "--workspace", str(work), "--no-tmux", "--mcp", "brain", "--mode", "paranoid"]
    with pytest.raises(ValueError, match="--mcp-mount brain:/data=.* an MCP server would keep what the agent gives"):
        s.main([*base, "--mcp-mount", f"brain:/data={tmp_path / 'b'}:rw", "--dry-run"])
    with pytest.raises(ValueError, match="--mcp-mount"):
        s.main([*base, "--mcp-mount", f"brain:/data={tmp_path / 'b'}", "--dry-run"])  # the definition's mode: rw
    modes = load("modes_mcp_mount_test", "modes.py")
    assert "--mcp-mount" in modes.WEAKENING_OPTIONS, "a project file naming it is marked before it is trusted"


def test_a_start_with_a_folder_of_its_own_makes_it_and_its_instance_mounts_it(tmp_path, monkeypatch):
    brain_server(tmp_path)
    started = []

    class Process:
        pid = os.getpid()

        def poll(self):
            return None
    monkeypatch.setattr(m.subprocess, "Popen", lambda cmd, **kw: started.append((cmd, kw)) or Process())
    monkeypatch.setattr(m, "wait_for_socket", lambda *a, **kw: None)
    monkeypatch.setattr(m, "verified_or_stopped", lambda *a, **kw: None)
    monkeypatch.setattr(m.launcher(), "delegated_controllers", lambda: None)
    folder = tmp_path / "brains" / "app"
    own = s.parse_args(["codex", "--mcp", "brain", "--mcp-mount", f"brain:/data={folder}:rw"])
    instance = m.instance_of(own, "brain")
    assert m.ensure_running("brain", own) == "started"
    assert folder.is_dir() and oct(folder.stat().st_mode & 0o777) == "0o700", "made as mcp add makes it"
    cmd = started[-1][0]
    assert f"--volume={folder.resolve()}:/data:rw,bind" in cmd and cmd[5] == str(s.mcp_socket_dir(instance) / "server.sock")
    assert str(tmp_path / "brains" / "default") not in " ".join(cmd), "not the server's own folder"
    state = m.load_state(instance)
    assert state["mounts"] == [{"target": "/data", "host": str(folder), "mode": "rw"}]
    assert m.load_state("brain") == {}, "the shared one is not touched"
    exposed = [str(p) for p in m.launcher().exposed_before()]
    assert str(folder.resolve()) in exposed, "a folder a server writes is one no later workspace may hold a link in"

def test_a_servers_tmp_is_part_of_its_limits_and_never_more_than_its_memory(monkeypatch):
    """The Playwright crash: Chromium keeps its profile, cache, shared memory (--disable-dev-shm-usage) and screenshots
    in /tmp, which every container had at 64m. Its size is a limit like the others; as a tmpfs it is memory, so it is
    refused larger than the memory limit."""
    assert m.checked_limits({"tmp": "768M"}) == {"tmp": "768m"}
    for bad in ("1024", "0m", "1t", 5):
        with pytest.raises(ValueError, match="tmp must be like 64m or 1g"):
            m.checked_limits({"tmp": bad})
    with pytest.raises(ValueError, match="tmp 2g is more than the memory 1g: /tmp is memory"):
        m.checked_limits({"memory": "1g", "tmp": "2g"})
    with pytest.raises(ValueError, match="is more than the memory 512m"):
        m.validated_image({"image": f"ghcr.io/a/b@{DIGEST}", "tmp": "1g"}, "t")  # the default memory
    definition = m.validated_image({"image": f"ghcr.io/a/b@{DIGEST}", "memory": "2g", "tmp": "768m"}, "t")
    monkeypatch.setattr(m.launcher(), "delegated_controllers", lambda: None)
    command = m.image_command(m.server_network("pw", definition))
    assert "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=768m,notmpcopyup" in command
    assert "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=64m,notmpcopyup" in m.image_command(m.server_network(
        "pw", {"image": f"ghcr.io/a/b@{DIGEST}"})), "the default, the line both catalogs test with"
    a = s.parse_args(["codex", "--mcp", "pw", "--mcp-limits", "pw:tmp=1g,memory=2g"])
    assert m.start_limits(a) == {"pw": {"tmp": "1g", "memory": "2g"}}
    with pytest.raises(ValueError, match="tmp 1g is more than the memory 512m"):
        m.instance_for("pw", {"image": f"ghcr.io/a/b@{DIGEST}"}, {"tmp": "1g"})
    rootfs = load("mcp_rootfs_tmp_test", "mcp_rootfs.py")
    assert rootfs.tmp_bytes("768m") == 768 << 20 and rootfs.tmp_bytes("1g") == 1 << 30 and rootfs.tmp_bytes("x") == 64 << 20
    command = {"command": ["x"], "options": ["--memory", "2g"]}
    assert m.with_limits("c", command, {"tmp": "1g"})["options"][-2:] == ["--tmp-size", "1g"]


def test_add_and_set_take_a_tmp_and_set_applies_what_the_catalog_recommends(tmp_path):
    browser = {**ENTRY, "id": "mcp:playwright", "name": "playwright", "network": "full", "hosts": []}
    sources = catalog(tmp_path, [browser], signed=False)
    definition = m.add("playwright", catalogs=sources, pull=False, out=lambda line: None, unsigned=True,
                       memory="2g", tmp="1g")
    assert (definition["memory"], definition["tmp"]) == ("2g", "1g")
    m.add("playwright", catalogs=sources, pull=False, out=lambda line: None, unsigned=True)  # added without limits
    assert m.below_recommended(m.definitions()["playwright"]) == {}, "nothing recommended yet"
    (tmp_path / "rootfs.json").write_text(json.dumps({"version": 1, "rootfs": {}, "limits": {
        "playwright": {"memory": "2g", "pids": 512, "tmp": "768m", "cpus": 2}}}))
    m.catalog_entries(sources)  # read again (the MCP page, mcp catalog): its recommendation is remembered
    below = m.below_recommended(m.definitions()["playwright"])
    assert {key: below[key] for key in ("memory", "pids", "tmp")} == {"memory": "2g", "pids": 512, "tmp": "768m"}
    assert "cpus" not in below or float(m.host_cpus_default()) < 2, "half this host's CPUs: not below 2 here"
    result = m.set_server("playwright", {"recommended": True}, catalogs=sources, out=lambda line: None)
    saved = m.definitions()["playwright"]
    assert (saved["memory"], saved["pids"], saved["tmp"], saved["cpus"]) == ("2g", 512, "768m", 2)
    assert "tmp" in result["changed"] and m.below_recommended(saved) == {}
    m.set_server("playwright", {"recommended": True, "memory": "4g"}, catalogs=sources, out=lambda line: None)
    assert m.definitions()["playwright"]["memory"] == "4g", "what is given wins"
    with pytest.raises(ValueError, match="more than the memory"):
        m.set_server("playwright", {"tmp": "8g"}, out=lambda line: None)
    m.set_server("playwright", {"tmp": None}, out=lambda line: None)
    assert "tmp" not in m.definitions()["playwright"]
    assert m.cli(["set", "playwright", "--tmp", "512m"]) == 0 and m.definitions()["playwright"]["tmp"] == "512m"


def fake_cgroup(tmp_path, name="libpod-abc.scope", oom=0, pids=0, shmem=0):
    root = tmp_path / "cgroup"
    scope = root / "user.slice" / "user@1000.service" / "user.slice" / name
    (scope / "container").mkdir(parents=True, exist_ok=True)
    (scope / "memory.events").write_text(f"low 0\nhigh 0\nmax 3\noom 1\noom_kill {oom}\n")
    (scope / "pids.events").write_text(f"max {pids}\n")
    (scope / "memory.stat").write_text(f"anon 100\nfile 5\nshmem {shmem}\n")
    (scope / "memory.peak").write_text("2000000\n")
    return root, scope


def test_the_watch_finds_the_containers_cgroup_and_reads_its_counters(tmp_path):
    root, scope = fake_cgroup(tmp_path, oom=2, pids=5, shmem=3 << 20)
    proc = tmp_path / "procs"
    (proc / "42").mkdir(parents=True)
    (proc / "42" / "cgroup").write_text(f"0::/{scope.relative_to(root)}/container\n")
    assert m.process_cgroup(42, proc, root) == scope, "the container's scope, not its inner cgroup"
    (proc / "43").mkdir()
    (proc / "43" / "cgroup").write_text("0::/user.slice/user@1000.service/app.slice/x.service\n")
    assert m.process_cgroup(43, proc, root) is None, "never a slice of the host's own"
    assert m.process_cgroup(44, proc, root) is None
    assert m.cgroup_counters(scope) == {"oom_kill": 2, "pids_max": 5, "shmem": 3 << 20, "peak": 2000000}
    assert m.cgroup_counters(tmp_path / "gone") == {}


def test_out_of_memory_the_process_limit_and_a_full_tmp_become_records_with_the_fix(tmp_path, capsys):
    directory = m.state_dir("playwright")
    directory.mkdir(parents=True)
    watch = m.ContainerWatch(directory, "playwright", "64m", {"memory": "512m", "pids": "128"})
    watch.seen = {"oom_kill": 0, "pids_max": 0}
    watch.look({"oom_kill": 0, "pids_max": 0, "shmem": 10 << 20})
    assert watch.records == [], "nothing happened"
    watch.look({"oom_kill": 1, "pids_max": 3, "shmem": 60 << 20})
    kinds = [r["what"].split(":")[0] for r in watch.records]
    assert kinds == ["out of memory", "process limit", "/tmp full"]
    oom, pids, tmp = watch.records
    assert "its memory limit 512m is used up" in oom["why"] and "sandbox-ai mcp set playwright --memory 1g" in oom["fix"]
    assert "--mcp-limits playwright:memory=1g" in oom["fix"] and oom["run"] == "mcp-playwright"
    assert oom["kind"] == "mcp-server" and oom["level"] == "error" and oom["target"] == "playwright"
    assert "process limit 128 is reached" in pids["why"] and "--pids 512" in pids["fix"]
    assert "hold 60 MiB of 64m" in tmp["why"] and "--tmp 256m" in tmp["fix"]
    watch.look({"oom_kill": 1, "pids_max": 3, "shmem": 63 << 20})
    assert len(watch.records) == 3, "each told once"
    assert watch.ended(0, False) is None and watch.ended(143, True) is None, "an end that was asked for"
    ended = watch.ended(137, False)
    assert "SIGKILL (exit status 137): the kernel's out-of-memory killer" in ended["why"]
    assert "exit status 125" in m.ContainerWatch(directory, "playwright", "64m").ended(125, False)["why"]
    stored = m.safeguards_module().read(directory / m.WATCH_FILE)
    assert [r["id"] for r in stored] == [r["id"] for r in watch.records] + [stored[-1]["id"]]
    assert m.last_problem("playwright")["why"].startswith("podman could not start")
    # sandbox-ai safeguards --all finds them; mcp list says it, with the fix.
    assert directory / m.WATCH_FILE in m.safeguards_module().all_files(runs={})
    config = m.config_file()
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({"playwright": {"image": f"ghcr.io/a/b@{DIGEST}", "network": "full"}}))
    listed = {e["name"]: e for e in m.server_list()}["playwright"]
    assert listed["last_problem"]["why"].startswith("podman could not start")
    assert m.cli(["list"]) == 0
    out = capsys.readouterr().out
    # (no log was written in its folder: said so with the folder's room, never a path that is not there)
    assert "stopped (!)" in out and "playwright: " in out and "Fix: its log was never written in" in out


def test_the_watch_runs_the_command_with_its_stdio_and_records_an_end_nobody_asked_for(tmp_path):
    directory = tmp_path / "state" / "sandbox-ai" / "mcp" / "pw"
    directory.mkdir(parents=True)
    env = {**os.environ, "XDG_STATE_HOME": str(tmp_path / "state")}
    result = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox/mcp.py"), "--internal-watch", str(directory),
                             "pw", "64m", "512m", "128", "--", "sh", "-c", "cat; exit 137"], input=b"hello\n",
                            capture_output=True, env=env, timeout=60)
    assert result.returncode == 137 and result.stdout == b"hello\n", "its stdio is the MCP connection, untouched"
    records = [json.loads(line) for line in (directory / "safeguards.jsonl").read_text().splitlines()]
    assert len(records) == 1 and "SIGKILL (exit status 137)" in records[0]["why"]
    ok = subprocess.run([sys.executable, "-I", str(ROOT / "sandbox/mcp.py"), "--internal-watch", str(directory),
                         "pw", "64m", "512m", "128", "--", "true"], capture_output=True, env=env, timeout=60)
    assert ok.returncode == 0 and len((directory / "safeguards.jsonl").read_text().splitlines()) == 1
    assert subprocess.run([sys.executable, "-I", str(ROOT / "sandbox/mcp.py"), "--internal-watch", "x"],
                          capture_output=True, timeout=60).returncode == 2


def test_the_watch_hands_podman_a_cidfile_and_finds_the_container(tmp_path):
    cid = tmp_path / "c.cid"
    cid.write_text("a" * 64)
    seen = []

    def run(command):
        seen.append(command)
        return SimpleNamespace(returncode=0, stdout="4242\n")
    assert m.container_pid(cid, run=run, wait=1, sleep=lambda _s: None) == 4242
    assert seen == [["podman", "inspect", "--format", "{{.State.Pid}}", "a" * 64]]
    assert m.container_pid(tmp_path / "none.cid", run=run, wait=0.01, sleep=lambda _s: None) is None
    source = mcp_source()
    assert "with_cidfile(command," in source
    line = ["podman", "run", "--rm", "-i", "--network=none", "img"]
    assert m.with_cidfile(line, "/s/1.cid") == (["podman", "run", "--cidfile=/s/1.cid", *line[2:]], "/s/1.cid")
    # Behind a VPN: the guard's run line gets it, and the guard takes it (no network option).
    guard = [sys.executable, "-I", str(ROOT / "sandbox/vpn.py"), "--internal-mcp-guard", "sandbox-ai-vpn-mcp-x", "--",
             "podman", "run", "--rm", "--network=container:sandbox-ai-vpn-mcp-x", "img"]
    watched_guard, found = m.with_cidfile(guard, "/s/2.cid")
    assert found == "/s/2.cid" and watched_guard[:6] == guard[:6] and watched_guard[8] == "--cidfile=/s/2.cid"
    vpn = load("vpn_for_watch_test", "vpn.py")
    assert vpn.guarded_options(watched_guard[6:], "sandbox-ai-vpn-mcp-x")[1][0] == "--cidfile=/s/2.cid"
    assert m.with_cidfile(["sh", "-c", "true"], "/s/3.cid") == (["sh", "-c", "true"], None)


def test_container_side_hint():
    """User report 2026-11-22 (`--mount /work=/app:rw`: "/app is not there on this machine and cannot be created" -
    "es geht doch um Container und nicht die Maschine???"): a HOST that names one of the folders every server's image
    has (/work, /work_ro, /work_rw, /app, /srv) is said to be the right side, a folder of this machine, with the
    command that fills that folder of the container; any other HOST gets no such sentence."""
    said = m.container_side_hint("/work=/app:rw", "/app")
    assert "right side of = is a folder on" in said and "--mount /app=/a/folder/here:rw" in said
    assert "the left side (/work) the folder in the container" in said
    assert m.container_side_hint("/work=/home/me/project", "/home/me/project") == ""
    assert m.container_side_hint("/out=/srv/", "/srv/").count("--mount /srv=/a/folder/here.") == 1
    if not Path("/work_ro").exists():
        with pytest.raises(ValueError) as caught:
            m.mount_host("/work=/work_ro", "/work_ro", "ro")
        assert "reads like a folder of the server's container" in str(caught.value)
        assert "TARGET is the folder inside the server's container" in str(caught.value)


ENSURE_RUNNING = m.ensure_running  # (the live fixture stands in for it; these tests take the real one back)


@pytest.mark.parametrize("path", ["attach --live", "start --for"])
def test_attach_live_and_start_for_refuse_a_gone_image_before_the_server_starts(live, monkeypatch, tmp_path, path):
    """The user, 2026-11-25: a path that skipped the start's check let each connection end with "ended before it
    answered". mcp attach --live and mcp start --for start the server through ensure_running, which now refuses what
    would end every connection - its image not in Podman's store - with the fix, before anything starts, and the
    run stays as it was."""
    run, relays = live.make()
    config = tmp_path / "cfg/sandbox-ai/mcp.json"
    image = "ghcr.io/c0decave/sandbox-ai-mcp-gowitness@sha256:" + "d" * 64
    config.write_text(json.dumps({**json.loads(config.read_text()), "gowitness": {"image": image, "network": "none"}}))
    monkeypatch.setattr(m, "ensure_running", ENSURE_RUNNING)
    monkeypatch.setattr(m, "image_present", lambda name, run=None: False)
    monkeypatch.setattr(m.subprocess, "Popen", lambda *a, **kw: pytest.fail("a server was started"))
    with pytest.raises(ValueError) as caught:
        if path == "attach --live":
            m.attach_live("gowitness", "web", out=live.out)
        else:
            m.attach("gowitness", "web", start_server=True, out=live.out)
    assert f"MCP server gowitness: its image {image} is not there" in str(caught.value)
    assert caught.value.fixes[0]["commands"] == [["sandbox-ai", "mcp", "pull", "gowitness", "--image", image]]
    assert json.loads((run / "run.json").read_text())["mcp_servers"] == [] and relays.names() == []



def test_a_catalog_that_drips_is_given_up_at_one_deadline(monkeypatch):
    """The socket's timeout is that of each read: a server that sends a byte now and then must not hold the download
    for as long as it likes - one deadline for the whole of it; the response is closed, a catalog read whole."""
    import urllib.request

    class Response(io.BytesIO):
        def __init__(self, data, drip=0.0):
            super().__init__(data)
            self.drip, self.closed_by_with = drip, False

        def read(self, size=-1):
            time.sleep(self.drip)
            return super().read(1 if self.drip else size)

        read1 = read

        def __exit__(self, *exc):
            self.closed_by_with = True
            return super().__exit__(*exc)
    answers = []
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", lambda self, url, data=None, timeout=None: answers[0])
    answers.append(Response(b'{"entries": []}'))
    assert m.read_source("https://example.org/catalog.json") == b'{"entries": []}' and answers[0].closed_by_with
    answers[:] = [Response(b"x" * 1000, drip=0.05)]
    started = time.monotonic()
    with pytest.raises(TimeoutError, match="not finished within 0.3 s"):
        m.fetch_catalog("https://example.org/catalog.json", seconds=0.3)
    assert time.monotonic() - started < 3
    answers[:] = [Response(b"y" * (m.CATALOG_LIMIT + 10))]
    assert len(m.fetch_catalog("https://example.org/catalog.json")) == m.CATALOG_LIMIT + 1


def test_review3_attach_live_stops_the_server_it_started_when_the_run_refuses_it(live, monkeypatch):
    """`mcp change` stops the instance it started for a switch the supervisor refused; an attach that started the server
    and was then refused (the policy, the mode) left it running for nobody."""
    stopped = []
    monkeypatch.setattr(m, "status", lambda name: "running")
    monkeypatch.setattr(m, "server_lock", lambda name, timeout=180: __import__("contextlib").nullcontext())
    monkeypatch.setattr(m, "stop_locked", lambda name, timeout=30, quiet=False: stopped.append(name) or 0)
    live.make("guarded", forbid=["--mcp"])
    with pytest.raises(ValueError, match="sandbox refused: --mcp is not allowed"):
        m.attach_live("demo", "guarded", out=live.out)
    assert live.started == [("demo", "podman", ["demo"], [])] and stopped == ["demo"]
    # A server that ran already (not started by this attach) is left as it was, and so is one another start reaches.
    stopped.clear()
    live.make("other", record={"mcp_servers": ["demo"]})
    live.make("guarded2", forbid=["--mcp"])
    with pytest.raises(ValueError, match="sandbox refused"):
        m.attach_live("demo", "guarded2", out=live.out)
    assert stopped == [], "the run 'other' reaches demo"


def test_a_live_entry_of_an_older_sandbox_ai_with_runtime_py_is_the_same_server(live):
    """An agent configuration an older sandbox-ai wrote names /sandbox/runtime.py as the bridge (still mounted): taken
    for the server's own entry - not "of its own, left as it is" - and taken out again by detach."""
    run, _ = live.make()
    older = {"type": "stdio", "command": "python3", "env": {},
             "args": ["-I", "/sandbox/runtime.py", *s.mcp_bridge_args("demo")[2:]]}
    (live.home / ".claude.json").write_text(json.dumps({"mcpServers": {"demo": older}}))
    result = m.attach_live("demo", "web", out=live.out)
    assert result["attached"] == "live" and not any("of its own" in line for line in live.said)
    assert json.loads((live.home / ".claude.json").read_text())["mcpServers"]["demo"] == older
    m.detach("demo", "web", live=True, out=live.out)
    assert "demo" not in json.loads((live.home / ".claude.json").read_text()).get("mcpServers", {})


def test_a_server_attached_live_to_a_run_of_an_older_sandbox_ai_is_bridged_through_runtime_py(live):
    """0.2.68 mounts /sandbox/mcp_bridge.py; a sandbox an older sandbox-ai started has only /sandbox/runtime.py: a
    server attached to it while it runs is written with the bridge that is there."""
    live.make(record={"version": "0.2.67", "mcp_bridge_module": None})
    m.attach_live("demo", "web", out=live.out)
    entry = json.loads((live.home / ".claude.json").read_text())["mcpServers"]["demo"]
    assert entry["args"][:2] == ["-I", "/sandbox/runtime.py"] and entry["args"][2:] == s.mcp_bridge_args("demo")[2:]
    assert m.bridge_module_mounted({"mcp_bridge_module": True}) and not m.bridge_module_mounted({})
    assert not m.bridge_module_mounted({"mcp_bridge_module": "yes"}) and not m.bridge_module_mounted(None)


def test_a_servers_default_cpus_are_half_the_engines_on_macos(monkeypatch):
    """macOS: the engine is podman machine's VM (here 4 CPUs on a Mac with 12): a server that names no CPU limit gets
    half the VM's, never half the Mac's - the launcher refuses more than the engine has (live check on a Mac,
    2026-12-20: `mcp change demo NAME --limits memory=1g` failed: "--cpus expects a number from 0.01 to 4")."""
    launcher = m.launcher()
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(os, "cpu_count", lambda: 12)
    monkeypatch.setattr(launcher, "podman_machine", lambda runner=None: {"Resources": {"CPUs": 4}})
    # Without a machine the engine is asked (podman info): stubbed, never the test machine's own Podman (CI #259's
    # runners have one that answers 4), and no answer an earlier test left in the cache.
    monkeypatch.setattr(launcher, "_engine_cpus", {})
    monkeypatch.setattr(launcher, "podman_info_cpus", lambda podman, timeout=30: None)
    assert m.host_cpus_default() == "2"
    assert m.engine_cpus() == 4
    monkeypatch.setattr(launcher, "podman_machine", lambda runner=None: {})  # (no machine to ask: this host's)
    assert m.host_cpus_default() == "6"
    monkeypatch.setattr(launcher, "_engine_cpus", {})
    monkeypatch.setattr(launcher, "podman_info_cpus", lambda podman, timeout=30: 8)  # an engine that answers
    assert m.host_cpus_default() == "4"


def test_a_pull_that_fails_for_another_reason_says_its_error_and_is_not_made_again():
    """(The live matrix's amd64 fallback, 2026-12-21: only Podman's "no image found in image index for architecture"
    pulls again for linux/amd64; any other failure is said as before, its error lines included.)"""
    calls = []

    class Failed:
        def __init__(self, argv, **kwargs):
            calls.append(argv)
            self.stdout = io.StringIO("Error: initializing source docker://x: pinging container registry: timeout\n")

        def wait(self):
            return 125
    out = []
    with pytest.raises(subprocess.CalledProcessError):
        m.pull_image("ghcr.io/x/y@sha256:" + "a" * 64, "y", out=out.append, popen=Failed)
    assert len(calls) == 1 and any("pinging container registry" in line for line in out), out


def test_on_macos_an_added_catalog_server_is_one_that_runs_there(tmp_path, monkeypatch):
    """Live matrix 2026-12-21: on a Mac `mcp add time` succeeded (amd64 image) and only the start said that catalog
    servers do not run on macOS yet. 0.2.89: they run there (podman machine's VM, tests/test_mcp_macos_images.py) -
    what does not is refused before the download - so an added one says no such warning."""
    sources = catalog(tmp_path, [BINWALK], signed=False)
    out = []
    monkeypatch.setattr(m.sys, "platform", "darwin")
    m.add("binwalk", catalogs=sources, pull=False, out=out.append, unsigned=True)
    assert not any("on macOS" in line or "do not run yet" in line for line in out), out
    assert "binwalk" in m.definitions()
    monkeypatch.setattr(m.sys, "platform", "linux")
    out.clear()
    m.add("binwalk", local="binwalk-linux", catalogs=sources, pull=False, out=out.append, unsigned=True)
    assert not any("on macOS" in line for line in out), out


def test_on_macos_claude_s_lock_is_taken_without_o_path(tmp_path, monkeypatch):
    """Live matrix 2026-12-21 (macOS): `sandbox-ai agents remove START AGENT --helper` ended in a traceback -
    "module 'os' has no attribute 'O_PATH'" (claude_config_lock: Linux has O_PATH, macOS does not). The lock is
    taken through a plain directory descriptor there, never through a link."""
    monkeypatch.delattr(m.os, "O_PATH", raising=False)
    home = tmp_path / "home"
    home.mkdir()
    with m.claude_config_lock(home):
        assert (home / ".claude.json.lock").is_dir()
    assert not (home / ".claude.json.lock").exists()
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "elsewhere")
    with pytest.raises(OSError):
        with m.claude_config_lock(tmp_path / "link"):
            pass


def test_on_macos_a_helper_refused_while_it_runs_names_the_restart_that_gives_it(live, monkeypatch):
    """Live matrix 2026-12-21 (macOS): `agents add START codex --helper` said "restart it with the server (sandbox-ai
    mcp attach helper-codex-0fd5833e START --restart)" - a server name `mcp attach` does not know ("Unknown MCP
    server"). A helper's restart is `sandbox-ai resume START --restart --helper AGENT` (which works there)."""
    live.make(agent="claude")
    monkeypatch.setattr(m.launcher(), "machine_record", lambda record: True)
    with pytest.raises(ValueError) as caught:
        m.attach_live(None, "web", helper="codex", out=live.out)
    assert "sandbox-ai resume web --restart --helper codex" in str(caught.value), str(caught.value)
    with pytest.raises(ValueError, match=r"sandbox-ai mcp attach demo web --restart"):
        m.attach_live("demo", "web", out=live.out)
    # (audit r3, R3: a program gets the restart as words - code "restart" -, not a refusal with a line to copy)
    assert caught.value.code == "restart" and caught.value.restart == ["resume", "web", "--restart", "--helper", "codex"]
    refused = m.launcher().live_refusal(pytest.raises(ValueError, m.attach_live, "demo", "web", out=live.out).value)
    assert refused["code"] == "restart" and refused["restart"] == ["mcp", "attach", "demo", "web", "--restart"]
