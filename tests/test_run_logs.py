"""sandbox-ai logs NAME --supervisor|--launcher|--mcp-calls|--list [--follow] [--lines N] [--since BYTES] (user
2026-11-25: "Logfile der Sandbox öffnen" from the app's right-click menus): a start's own logs, bounded, secrets
masked, control characters escaped, followed while they grow; which of them a start has and why not."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(f"sandbox_{name}_run_logs_test", ROOT / "sandbox" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


logs = load("logs")


@pytest.fixture
def state(tmp_path, monkeypatch):
    root = tmp_path / "state"
    (root / "sandbox-ai").mkdir(parents=True)
    monkeypatch.setenv("XDG_STATE_HOME", str(root))
    return root / "sandbox-ai"


def session(state, name="auburn-kakapo", text="started\n"):
    directory = state / "sessions" / name
    directory.mkdir(parents=True)
    (directory / "supervisor.log").write_text(text)
    return {"name": name, "id": name, "kind": "session", "state": "stopped", "directory": str(directory)}


def test_the_end_of_a_log_is_read_bounded_and_whole_lines_only(tmp_path):
    path = tmp_path / "supervisor.log"
    path.write_bytes(b"".join(b"line %d\n" % n for n in range(1000)))
    look = logs.tail(path, lines=5)
    assert look["lines"] == [f"line {n}" for n in range(995, 1000)]
    assert look["skipped_bytes"] == 0 and look["end"] == look["size"] == path.stat().st_size
    bounded = logs.tail(path, lines=0, limit=100)
    assert bounded["skipped_bytes"] == bounded["size"] - 100
    assert bounded["lines"][-1] == "line 999" and all(line.startswith("line ") for line in bounded["lines"])
    assert len(bounded["lines"][0]) >= len("line 990"), "never the cut first line"


def test_a_follow_look_reads_only_what_was_written_and_waits_for_a_whole_line(tmp_path):
    path = tmp_path / "launcher.log"
    path.write_text("one\n")
    first = logs.tail(path)
    with open(path, "a") as stream:
        stream.write("two\nthr")
    second = logs.tail(path, since=first["end"], inode=first["inode"])
    assert second["lines"] == ["two"] and not second["restarted"]
    with open(path, "a") as stream:
        stream.write("ee\n")
    third = logs.tail(path, since=second["end"], inode=second["inode"])
    assert third["lines"] == ["three"]
    path.write_text("new\n")  # rotated or emptied: smaller than where the last look ended
    fourth = logs.tail(path, since=third["end"], inode=third["inode"])
    assert fourth["restarted"] and fourth["lines"] == ["new"]
    os.rename(path, tmp_path / "launcher.log.1")  # rotated: another file, larger than the end by then
    path.write_text("x" * 50 + "\nfresh\n")
    fifth = logs.tail(path, since=4, inode=fourth["inode"])
    assert fifth["restarted"] and fifth["lines"][-1] == "fresh"


def test_secrets_are_masked_and_mcp_calls_read_as_rows(tmp_path):
    path = tmp_path / "supervisor.log"
    path.write_text("Authorization: Bearer abcdefghijklmnop1234\nGITHUB_TOKEN=ghp_" + "a" * 36 + "\n")
    text = "\n".join(logs.tail(path)["lines"])
    assert "abcdefghijklmnop1234" not in text and "ghp_" + "a" * 36 not in text
    calls = tmp_path / "mcp-calls.jsonl"
    calls.write_text(json.dumps({"time": "2026-11-25T10:00:00Z", "server": "fetch", "event": "call", "tool": "get",
                                 "decision": "deny", "reason": "rule r1", "arguments": "{\"url\": \"x\"}"}) + "\n"
                     + "not json\n")
    rows = logs.tail(calls, rows=True)["lines"]
    assert rows[0].split("  ")[:6] == ["2026-11-25T10:00:00Z", "fetch", "call", "get", "deny", "rule r1"]
    assert rows[1] == "not json"


def test_the_mcp_calls_view_shows_a_record_as_it_was_written_and_the_other_logs_masked(tmp_path):
    """The user, 2026-12-12: a record follows redact_activity when it is written (off: nothing masked), so the view of
    the mcp-calls record must not mask it again; the supervisor's own log (no record) stays masked."""
    token = "ghp_" + "b" * 36
    calls = tmp_path / "mcp-calls.jsonl"
    calls.write_text(json.dumps({"time": "t", "server": "fetch", "event": "call", "tool": "get",
                                 "arguments": json.dumps({"token": token})}) + "\n")
    assert token in "\n".join(logs.tail(calls, rows=True)["lines"])
    log = tmp_path / "supervisor.log"
    log.write_text(f"GITHUB_TOKEN={token}\n")
    assert token not in "\n".join(logs.tail(log)["lines"])


def test_which_logs_a_start_has_and_why_not(state):
    kept = logs.start_logs(session(state))
    assert kept["supervisor"]["path"].endswith("sessions/auburn-kakapo/supervisor.log") and \
        kept["supervisor"]["why"] is None
    assert kept["launcher"]["path"] == str(state / "launcher.log") and kept["launcher"]["why"] == "not written yet"
    assert "only while it runs" in kept["approvals"]["why"]
    run = logs.start_logs({"name": "r", "id": "claude-1", "kind": "run", "run": "claude-1", "state": "running"})
    assert run["supervisor"]["path"] is None and "no supervisor.log" in run["supervisor"]["why"]
    assert run["approvals"]["why"] is None
    server = state / "mcp" / "fetch"
    server.mkdir(parents=True)
    (server / "mcp-calls.jsonl").write_text("{}\n")
    mcp = logs.start_logs({"name": "mcp-fetch", "kind": "mcp", "state": "running", "directory": str(server)})
    assert mcp["mcp-calls"] == {"path": str(server / "mcp-calls.jsonl"), "why": None}
    assert mcp["summary"]["path"] is None and "MCP server" in mcp["summary"]["why"]


def test_the_cli_prints_a_starts_log_escaped_and_lists_its_logs(state, monkeypatch, capsys):
    entry = session(state, text="ok\n\x1b[2Jforged\u202eevil\nlast\n")
    monkeypatch.setattr(logs, "find_start", lambda name: entry if name == "auburn-kakapo" else None)
    assert logs.cli(["auburn-kakapo", "--supervisor", "--lines", "2"]) == 0
    out = capsys.readouterr().out
    assert out.splitlines() == ["\\x1b[2Jforged\\u202eevil", "last"]
    assert logs.cli(["auburn-kakapo", "--supervisor", "--json"]) == 0
    look = json.loads(capsys.readouterr().out)
    assert look["log"] == "supervisor" and look["lines"][-1] == "last" and look["limit"] == logs.VIEW_BYTES
    assert logs.cli(["auburn-kakapo", "--supervisor", "--json", "--since", str(look["end"])]) == 0
    assert json.loads(capsys.readouterr().out)["lines"] == []
    assert logs.cli(["auburn-kakapo", "--list"]) == 0
    listed = capsys.readouterr().out
    assert listed.splitlines()[0].startswith("supervisor  yes") and "launcher    no: not written yet" in listed
    assert logs.cli(["auburn-kakapo", "--list", "--json"]) == 0
    assert set(json.loads(capsys.readouterr().out)["logs"]) == set(logs.START_LOGS)
    assert logs.cli(["nobody", "--supervisor"]) == 1
    assert "no start or directory named nobody" in capsys.readouterr().err
    assert logs.cli(["--launcher"]) == 1 and "no launcher log yet" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        logs.cli(["auburn-kakapo", "--follow"])  # (--follow goes with a log)
    assert "go with --supervisor" in capsys.readouterr().err


def test_follow_prints_what_is_written(state, monkeypatch):
    (state / "launcher.log").write_text("first\n")
    printed = []

    def later(_seconds):
        with open(state / "launcher.log", "a") as stream:
            stream.write(f"more {len(printed)}\n")
    assert logs.show_log("launcher", None, 10, True, False, out=printed.append, rounds=2, sleep=later) == 0
    assert printed == ["first", "more 1", "more 2"]


def test_the_real_command_reads_a_session_log_and_follows_it(tmp_path):
    """e2e through ./sandbox-ai: a kept start's supervisor.log by its name; --follow prints a line written later."""
    env = {**os.environ, "XDG_STATE_HOME": str(tmp_path / "state"), "XDG_RUNTIME_DIR": str(tmp_path / "run"),
           "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_DATA_HOME": str(tmp_path / "data")}
    (tmp_path / "run").mkdir(mode=0o700)
    directory = tmp_path / "state" / "sandbox-ai" / "sessions" / "auburn-kakapo"
    directory.mkdir(parents=True)
    (directory / "session.json").write_text(json.dumps({"name": "auburn-kakapo", "agent": "claude", "options": [],
                                                        "cwd": str(tmp_path)}))
    (directory / "supervisor.log").write_text("agent-sandbox: started\n")
    done = subprocess.run([str(ROOT / "sandbox-ai"), "logs", "auburn-kakapo", "--supervisor"], env=env,
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip().splitlines()[-1] == "agent-sandbox: started"
    follow = subprocess.Popen([str(ROOT / "sandbox-ai"), "logs", "auburn-kakapo", "--supervisor", "--follow"],
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert follow.stdout.readline().strip() == "agent-sandbox: started"
        with open(directory / "supervisor.log", "a") as stream:
            stream.write("agent-sandbox: later\n")
        assert follow.stdout.readline().strip() == "agent-sandbox: later"
    finally:
        follow.kill()
        follow.communicate(timeout=30)
