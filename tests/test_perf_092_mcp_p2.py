"""Performance and RAM round p2 of 0.2.92 (MCP).

- A definition with an endpoint (Burp, x64dbg) or a remote server loaded http.client, ssl, http.server, hashlib and
  secrets for its URL checks (mcp_http.py, mcp_oauth.py, endpoints.py at import): ~15 ms of every `mcp list`, `mcp
  show` and start that reads the definitions. They are loaded at the first connection, login or hash now.
- `mcp list`: the starts it asks for the starts each server serves (starts.entries) loaded a second mcp.py with all of
  its parts for each server's status, and the status of every server was looked up twice (for the starts, for the
  rows). The starts take this mcp.py, and a listing looks each server's status up once.
- mcp's parser was built with all 28 commands' 150 options for every command (8 ms; the start's and the attach's
  options loaded sessions.py too): only the command that is run is made now (the whole parser for no command, an
  unknown one, --help of mcp itself) - the same options, the same help, the same errors.
- Each running server's log reader loaded approvals.py (7000 lines, 12 MiB) for the questions it might be asked: once
  there is a question now (23 -> 11.5 MiB a server).
- `mcp exchange` loaded the launcher and the runtime to find the start directories (46 -> 17 MiB).

`mcp list --json` with 83 servers 135 -> 100 ms, 30 -> 25.5 MiB; `mcp show` 89 -> 58 ms, 26 -> 17.5 MiB; `mcp
exchange --json` 109 -> 50 ms, 34 -> 17 MiB. The guards count (modules loaded, parsers made, lookups) - never a time.
"""
import argparse
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def environment(tmp_path):
    return {"XDG_STATE_HOME": str(tmp_path / "state"), "XDG_CONFIG_HOME": str(tmp_path / "cfg"),
            "XDG_DATA_HOME": str(tmp_path / "data"), "XDG_CACHE_HOME": str(tmp_path / "cache"),
            "HOME": str(tmp_path / "home")}


@pytest.fixture
def m(tmp_path, monkeypatch):
    for key, value in environment(tmp_path).items():
        monkeypatch.setenv(key, value)
    module = load("sandbox_mcp_for_perf_092_p2", "mcp.py")
    monkeypatch.setitem(sys.modules, "sandbox_mcp_for_perf_092_p2", module)  # (as `sandbox-ai mcp` has it: __main__)
    monkeypatch.setattr(module, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    return module


DIGEST = "sha256:" + "ab" * 32
REMOTE = {"remote": {"url": "https://api.example.com/v1/mcp", "transport": "http", "login": "oauth"},
          "endpoint": "https://api.example.com/v1/mcp", "network": "none"}
ENDPOINT = {"image": f"ghcr.io/example/burp@{DIGEST}", "endpoint": "http://127.0.0.1:9876/mcp", "network": "none",
            "burp": {"mode": "host", "edition": None, "jar": None}}


def write_servers(tmp_path, count=6):
    servers = {f"srv{index}": {"image": f"ghcr.io/example/srv{index}@{DIGEST}", "network": "none"}
               for index in range(count)}
    servers.update(remote=REMOTE, burp=ENDPOINT)
    config = tmp_path / "cfg/sandbox-ai"
    config.mkdir(parents=True, exist_ok=True)
    (config / "mcp.json").write_text(json.dumps(servers))
    return servers


HEAVY = ("http.client", "ssl", "http.server", "hashlib", "secrets")
LOADED = r'''
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("mcp", SANDBOX + "/mcp.py")
m = importlib.util.module_from_spec(spec); sys.modules["mcp"] = m; spec.loader.exec_module(m)
before = set(sys.modules)
found = m.definitions()
print(json.dumps({"servers": sorted(found), "loaded": sorted(set(sys.modules) - before)}))
'''


def test_definitions_of_an_endpoint_and_a_remote_server_load_no_http_client_ssl_or_server(tmp_path):
    write_servers(tmp_path)
    env = {key: value for key, value in os.environ.items() if not key.startswith(("CODEX", "CLAUDE", "ANTHROPIC"))}
    env.update(environment(tmp_path))
    done = subprocess.run([sys.executable, "-I", "-c", LOADED.replace("SANDBOX", repr(str(SANDBOX)))],
                          capture_output=True, text=True, timeout=120, env=env)
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout)
    assert {"remote", "burp"} <= set(result["servers"])
    assert not [name for name in HEAVY if name in result["loaded"]], result["loaded"]


def test_the_https_connection_is_made_at_its_first_use_and_is_the_same_class():
    import http.client
    http_ = load("mcp_http_for_perf_092_p2", "mcp_http.py")
    assert "PublicHTTPSConnection" not in vars(http_)
    made = http_.PublicHTTPSConnection
    assert issubclass(made, http.client.HTTPSConnection) and http_.PublicHTTPSConnection is made
    assert http_.https_connection_class() is made
    bridge = http_.Bridge.__new__(http_.Bridge)
    bridge.remote, bridge.host, bridge.port, bridge.timeout = True, "api.example.com", 443, 5
    assert isinstance(bridge.connection(), made)
    bridge.remote = False
    assert type(bridge.connection()) is http.client.HTTPConnection
    with pytest.raises(AttributeError):
        http_.NoSuchName  # noqa: B018
    oauth = load("mcp_oauth_for_perf_092_p2", "mcp_oauth.py")
    verifier, challenge = oauth.pkce()
    assert len(verifier) == 64 and len(challenge) == 43


def test_the_starts_of_a_listing_use_this_mcp_not_a_second_one(m, tmp_path):
    starts = m.starts_module()
    assert starts.module("mcp") is m, "starts.entries loaded mcp.py again (6 parts) for each server's status"
    # Loaded by path alone (nothing names it): the starts load their own, as before.
    other = load("sandbox_mcp_for_perf_092_p2_unnamed", "mcp.py")
    assert other.this_module() is None and other.starts_module().module("mcp") is not other


def test_mcp_list_looks_up_each_servers_status_once(m, tmp_path, monkeypatch, capsys):
    write_servers(tmp_path)
    for name in ("srv0", "srv1", "srv2", "srv2.0000abcd"):
        m.state_dir(name).mkdir(parents=True)
        m.save_state(name, {"pid": 4_000_000, "pid_start": 1})
    asked = []
    looked_up = m.looked_up_status
    monkeypatch.setattr(m, "looked_up_status", lambda name: asked.append(name) or looked_up(name))
    assert m.cli(["list", "--json"]) == 0
    found = json.loads(capsys.readouterr().out)
    assert {e["name"] for e in found} >= {"srv0", "srv1", "remote", "burp"}
    assert sorted(asked) == sorted(set(asked)), f"a status looked up more than once: {sorted(asked)}"
    assert {"srv0", "srv1", "srv2", "srv2.0000abcd"} <= set(asked)
    # Outside a listing each is looked up when asked (a start, a stop: as it is now).
    asked.clear()
    m.status("srv0"), m.status("srv0")
    assert asked == ["srv0", "srv0"]


def subcommands(parser):
    return next(action for action in parser._actions if isinstance(action, argparse._SubParsersAction)).choices


def outcome(parser, argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            return vars(parser.parse_args(argv)), None, out.getvalue(), err.getvalue()
        except SystemExit as exc:
            return None, exc.code, out.getvalue(), err.getvalue()


def test_a_command_is_parsed_by_its_own_parser_alone_as_by_the_whole_one(m):
    names = list(subcommands(m.parser()))
    assert len(names) >= 28 and "list" in names and "image-load" in names
    cases = [["--help"], [], ["bogus"], ["lisst"], ["-V"], ["--", "list"]]
    for name in names:
        cases += [[name, "--help"], [name], [name, "x"], [name, "x", "y", "--json"], [name, "--bogus"],
                  [name, "x", "-h"]]
        for action in subcommands(m.parser())[name]._actions:
            if isinstance(action, argparse._SubParsersAction):
                cases += [[name, sub, *rest] for sub in action.choices for rest in ([], ["-h"], ["--json"])]
                cases += [[name, "x", sub, "-h"] for sub in action.choices]
    for argv in cases:
        assert outcome(m.command_parser(argv), argv) == outcome(m.parser(), argv), argv
    for name in names:
        own = m.command_parser([name])
        assert list(subcommands(own)) == [name], "the other commands' parsers made too"
    assert m.parser(only="bogus") is None and len(subcommands(m.command_parser(["bogus"]))) == len(names)
    assert len(subcommands(m.command_parser(["--help"]))) == len(names)


def test_parsing_a_command_loads_no_sessions_module_it_does_not_take(m):
    m.command_parser(["show", "x"]).parse_args(["show", "x"])
    assert m._starts is None, "sessions.py (through starts.py) loaded for start's and attach's options"
    m.command_parser(["start", "x"]).parse_args(["start", "x", "--restart"])
    assert m._starts is not None


def run_log_reader(tmp_path, folder, stdin):
    code = r'''
import atexit, json, sys
opened = []
sys.addaudithook(lambda event, args: opened.append(args[0]) if event == "open" and isinstance(args[0], str) else None)
atexit.register(lambda: open(OUT, "w").write(json.dumps(opened)))
sys.argv = sys.argv[1:]
exec(compile(open(RUNCACHED).read(), RUNCACHED, "exec"), {"__name__": "__main__"})
'''
    out = tmp_path / f"opened-{len(list(tmp_path.glob('opened-*')))}.json"
    code = code.replace("OUT", repr(str(out))).replace("RUNCACHED", repr(str(SANDBOX / "runcached.py")))
    env = {key: value for key, value in os.environ.items() if not key.startswith(("CODEX", "CLAUDE", "ANTHROPIC"))}
    env.update(environment(tmp_path), DISPLAY="", WAYLAND_DISPLAY="", DBUS_SESSION_BUS_ADDRESS="")
    done = subprocess.run([sys.executable, "-I", "-c", code, "runcached.py", str(SANDBOX / "mcp_06_watch_log_reader.py"),
                           "--internal-log", str(folder)], input=stdin, capture_output=True, timeout=120, env=env)
    assert done.returncode == 0, done.stderr
    return [Path(name).name.split(".")[0] for name in json.loads(out.read_text())]


def test_a_log_reader_without_a_question_loads_no_approvals(tmp_path):
    folder = tmp_path / "state/sandbox-ai/mcp/srv"
    (folder / "approvals").mkdir(parents=True)
    call = json.dumps({"tool": "t", "time": "2026-12-31T10:00:00"})
    opened = run_log_reader(tmp_path, folder, f"hi\nsandbox-ai-mcp-call {call}\n".encode())
    assert not [name for name in opened if name.startswith("approvals")], opened
    assert (folder / "supervisor.log").read_text() == "hi\n" and (folder / "mcp-calls.jsonl").is_file()
    # An open question of before: told at once, as ever.
    (folder / "approvals" / "1-2-3.json").write_text(json.dumps({"id": "1-2-3", "kind": "mcp"}))
    assert "approvals" in run_log_reader(tmp_path, folder, b"")


def test_the_first_question_loads_the_watch_and_it_looks_at_once(tmp_path):
    w = load("mcp_06_for_perf_092_p2", "mcp_06_watch_log_reader.py")
    folder = tmp_path / "approvals"
    folder.mkdir()
    stop, seen, waits = threading.Event(), [], []

    class Approvals:
        @staticmethod
        def watch(directory, given, interval):
            seen.append((directory, interval))
            waits.append(given.wait(30))  # (the first wait: at once)
            stop.set()
            waits.append(given.wait(30))

    loads = []
    thread = threading.Thread(target=w.questions_watch, args=(folder, stop, 0.05, lambda: loads.append(1) or
                                                              Approvals))
    thread.start()
    thread.join(0.3)
    assert thread.is_alive() and not loads, "approvals.py loaded while there is no question"
    (folder / ".1-2-3.json.4.ab").write_text("{}")  # (one being written)
    thread.join(0.2)
    assert not loads
    (folder / "1-2-3.json").write_text("{}")
    thread.join(10)
    assert not thread.is_alive() and loads == [1] and seen == [(folder, 0.05)] and waits == [False, True]
    assert w.questions_in(folder) and not w.questions_in(tmp_path / "none")
    # Stopped before any question: it ends, nothing loaded.
    stop = threading.Event()
    stop.set()
    w.questions_watch(tmp_path / "empty", stop, 0.01, lambda: loads.append(2))
    assert loads == [1]


def test_mcp_exchange_loads_no_launcher(m, tmp_path, capsys):
    sessions = m.starts_module().module("sessions")
    root = sessions.session_dir("sess")
    (root / "mcp-folders" / "exchange" / "r2").mkdir(parents=True)
    (root / "session.json").write_text(json.dumps({"agent": "codex", "name": "work-a"}))
    (root / "mcp-folders" / "exchange" / "r2" / "copy.bin").write_bytes(b"x" * 5000)
    assert m.cli(["exchange", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)["folders"]
    assert [(r["start"], r["server"], r["kind"]) for r in rows] == [("work-a", "r2", "exchange")]
    assert m.cli(["exchange", "work-a", "--json"]) == 0 and json.loads(capsys.readouterr().out)["folders"]
    assert m._launcher is None and sessions._launcher is None, "agent_sandbox.py and runtime.py loaded for it"
