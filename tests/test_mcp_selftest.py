"""`sandbox-ai mcp selftest [NAME...] [--json]` (the user, 2026-12-03: "why does it never work although you should test
all MCPs with all presets"): each server really started as a start starts it, MCP spoken to it (initialize, tools/list,
the catalog's own smoke calls), stopped again if the test started it; one result per server, a hanging server does not
block the rest, nothing is asked."""
import json
import subprocess
import sys
import time

import pytest

from test_mcp_robust import DIGEST, define, isolated, m  # noqa: F401 - (the fixture)

IMAGE = f"ghcr.io/c0decave/sandbox-ai-mcp-gowitness@{DIGEST}"
BAD = IMAGE.replace("gowitness", "x")


def two_servers(monkeypatch):
    define({"good": {"image": IMAGE, "network": "none"}, "bad": {"image": BAD, "network": "none"}})
    monkeypatch.setattr(m, "image_present", lambda image, run=None: "x@" not in image)
    monkeypatch.setattr(m, "below_recommended", lambda d: {})
    stopped = []
    monkeypatch.setattr(m, "ensure_running", lambda name, a, vpn=None: (
        m.runnable_problems(name, m.definitions()[name], a) and "started") or "started")
    monkeypatch.setattr(m, "stop", lambda name, timeout=30: stopped.append(name) or 0)
    return stopped


def test_selftest_rows_have_name_ok_seconds_tools_reason_fix(isolated, monkeypatch, capsys):
    stopped = two_servers(monkeypatch)
    monkeypatch.setattr(m, "handshake", lambda sock, timeout, popen=None, calls=(): (["a", "b"], None))
    status = m.cli(["selftest", "--json"])
    rows = {row["name"]: row for row in json.loads(capsys.readouterr().out)}
    assert status == 1
    assert set(rows["good"]) == {"name", "ok", "seconds", "tools", "reason", "fix", "fixes"}
    assert rows["good"]["ok"] is True and rows["good"]["tools"] == 2 and rows["good"]["reason"] is None
    assert rows["bad"]["ok"] is False and "is not there" in rows["bad"]["reason"]
    assert rows["bad"]["fix"] == f"sandbox-ai mcp pull bad --image {BAD}"
    # (the same as the plan's items, for programs: the app's Test offers them as buttons - audit G1)
    assert rows["good"]["fixes"] == [] and \
        [fix["command"] for fix in rows["bad"]["fixes"]] == [f"sandbox-ai mcp pull bad --image {BAD}"]
    assert "good" in stopped and "bad" not in stopped  # (what the test started is stopped again)


def test_selftest_exit_status_is_0_when_all_passed_and_text_names_the_fix(isolated, monkeypatch, capsys):
    two_servers(monkeypatch)
    monkeypatch.setattr(m, "handshake", lambda sock, timeout, popen=None, calls=(): (["a"], None))
    assert m.cli(["selftest", "good"]) == 0
    assert "good: ok - 1 tool," in capsys.readouterr().out
    assert m.cli(["selftest", "bad"]) == 1
    out = capsys.readouterr().out
    assert "bad: FAILED - " in out and f"fix: sandbox-ai mcp pull bad --image {BAD}" in out and "0 of 1 ok; failed: bad" in out


def test_selftest_unknown_name_and_bad_timeout(isolated):
    define({})
    with pytest.raises(ValueError, match="Unknown MCP server: x"):
        m.cli(["selftest", "x"])
    with pytest.raises(ValueError, match="--timeout"):
        m.cli(["selftest", "--timeout", "1"])


def test_a_hanging_server_is_reported_stopped_and_the_rest_goes_on(isolated, monkeypatch):
    define({"hang": {"image": IMAGE, "network": "none"}, "good": {"image": IMAGE, "network": "none"}})
    monkeypatch.setattr(m, "image_present", lambda image, run=None: True)
    monkeypatch.setattr(m, "below_recommended", lambda d: {})
    stopped = []
    monkeypatch.setattr(m, "stop", lambda name, timeout=30: stopped.append(name) or 0)

    def ensure(name, a, vpn=None):
        if name == "hang":
            time.sleep(30)
        return "started"
    monkeypatch.setattr(m, "ensure_running", ensure)
    monkeypatch.setattr(m, "handshake", lambda sock, timeout, popen=None, calls=(): (["t"], None))
    begun = time.monotonic()
    rows = {row["name"]: row for row in m.selftest_servers([], seconds=1, out=lambda text: None)}
    assert time.monotonic() - begun < 10
    assert rows["hang"]["ok"] is False and "did not finish within 1 s" in rows["hang"]["reason"]
    assert rows["good"]["ok"] is True
    assert "hang" in stopped


def test_a_running_server_is_asked_read_only_and_left_running(isolated, monkeypatch):
    define({"good": {"image": IMAGE, "network": "none"}})
    monkeypatch.setattr(m, "image_present", lambda image, run=None: True)
    monkeypatch.setattr(m, "below_recommended", lambda d: {})
    monkeypatch.setattr(m, "ensure_running", lambda name, a, vpn=None: "running")
    monkeypatch.setattr(m, "stop", lambda name, timeout=30: pytest.fail("a server some start uses stays"))
    seen = []
    monkeypatch.setattr(m, "smoke_calls", lambda name, definition, **kw: [{"tool": "t", "arguments": {}, "expect": "x"}])
    monkeypatch.setattr(m, "handshake", lambda sock, timeout, popen=None, calls=(): seen.append(calls) or (["t"], None))
    row = m.selftest_servers(["good"], out=lambda text: None)[0]
    assert row["ok"] and seen == [()]  # (no smoke call against a server that serves a start)


def test_a_question_is_never_asked(isolated, monkeypatch):
    define({"good": {"image": IMAGE, "network": "none"}})
    answers = []

    def ensure(name, a, vpn=None):
        answers.append(m.launcher_ask("release a target?"))
        return "started"
    monkeypatch.setattr(m, "ensure_running", ensure)
    monkeypatch.setattr(m, "image_present", lambda image, run=None: True)
    monkeypatch.setattr(m, "below_recommended", lambda d: {})
    monkeypatch.setattr(m, "stop", lambda name, timeout=30: 0)
    monkeypatch.setattr(m, "handshake", lambda sock, timeout, popen=None, calls=(): (["t"], None))
    m.selftest_servers(["good"], out=lambda text: None)
    assert answers == [False]


def test_the_catalogs_smoke_calls_that_need_nothing_else_are_made(tmp_path):
    folder = tmp_path / "sandbox-ai-mcp" / "servers" / "time"
    folder.mkdir(parents=True)
    (folder / "smoke.json").write_text(json.dumps({"calls": [
        {"tool": "get_time", "arguments": {"tz": "UTC"}, "expect": "UTC"},
        {"tool": "read", "arguments": {"path": "${FIXTURES}/a"}, "expect": "x"},
        {"tool": "bad", "arguments": {}, "expect": "e", "expect_error": True}]}))
    env = {m.LOCAL_CATALOGS_VARIABLE: str(tmp_path)}
    assert m.smoke_calls("time", {}, environ=env) == [{"tool": "get_time", "arguments": {"tz": "UTC"}, "expect": "UTC"}]
    assert m.smoke_calls("time", {}, environ={}) == []  # (no catalog checkout asked for: nothing downloaded)
    assert m.smoke_calls("other", {}, environ=env) == []


STAND_IN = r'''
import json, sys
for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg:
        continue
    method = msg["method"]
    if method == "initialize":
        result = {"protocolVersion": "2025-11-25", "capabilities": {}, "serverInfo": {"name": "x"}}
    elif method == "tools/list":
        result = {"tools": [{"name": "get_time"}]}
    else:
        result = {"content": [{"type": "text", "text": "the time is UTC"}]}
    print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}), flush=True)
'''


def stand_in(*args, **kwargs):
    return subprocess.Popen([sys.executable, "-c", STAND_IN], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)


def test_handshake_makes_the_smoke_calls_and_names_one_that_fails(tmp_path):
    ok = {"tool": "get_time", "arguments": {}, "expect": "UTC"}
    assert m.handshake(tmp_path / "s", 20, popen=stand_in, calls=[ok]) == (["get_time"], None)
    names, why = m.handshake(tmp_path / "s", 20, popen=stand_in, calls=[{**ok, "expect": "Berlin"}])
    assert names is None and why.startswith("tools/call get_time: expected 'Berlin', got 'the time is UTC'")
    assert m.handshake(tmp_path / "s", 20, popen=stand_in) == (["get_time"], None)


def test_on_macos_the_selftest_speaks_to_a_command_server_through_the_machine(isolated, monkeypatch, capsys):
    """Live matrix 2026-12-21 (macOS): `sandbox-ai mcp selftest demo` (a server defined with a command, which a start
    there runs) failed with "MCP server socket unavailable: ~/.local/state/.../demo/sock/server.sock": the server's
    socket lies in a Podman volume in podman machine's VM, not on the Mac. The check speaks MCP to it as a start's
    probe does - runtime.py's bridge, run by `podman exec` in the server's container."""
    define({"demo": {"command": ["python3", "-I", "/opt/sandbox-ai/mcp_demo.py"]}})
    monkeypatch.setattr(m.sys, "platform", "darwin")
    monkeypatch.setattr(m.launcher().sys, "platform", "darwin")
    monkeypatch.setattr(m, "start_problems", lambda a, names, servers, fixes=None: ([], {}))
    monkeypatch.setattr(m, "ensure_running", lambda name, a, vpn=None: "started")
    monkeypatch.setattr(m, "stop", lambda name, timeout=30: 0)
    commands = []

    class Bridge:
        def __init__(self, command, **kwargs):
            commands.append(command)
            requests = []
            self.stdin = self
            self.written = requests
            import io
            self.stderr = io.BytesIO(b"")
            self.pipe_r, self.pipe_w = __import__("os").pipe()
            self.stdout = __import__("os").fdopen(self.pipe_r, "rb")

        def write(self, data):
            request = json.loads(data)
            if "id" in request:
                result = {"tools": [{"name": "add"}, {"name": "echo"}]} if request["method"] == "tools/list" else \
                    {"protocolVersion": request["params"]["protocolVersion"], "capabilities": {"tools": {}},
                     "serverInfo": {"name": "demo", "version": "1"}}
                __import__("os").write(self.pipe_w, (json.dumps({"jsonrpc": "2.0", "id": request["id"],
                                                                 "result": result}) + "\n").encode())

        def flush(self):
            pass

        def close(self):
            pass

        def kill(self):
            pass

        def terminate(self):
            pass

        def wait(self, timeout=None):
            with __import__("contextlib").suppress(OSError):
                __import__("os").close(self.pipe_w)
            return 0

        def poll(self):
            return None
    monkeypatch.setattr(m.subprocess, "Popen", Bridge)
    assert m.cli(["selftest", "demo"]) == 0, capsys.readouterr()
    assert "demo: ok - 2 tools," in capsys.readouterr().out
    command = commands[-1]
    assert command[:2] == ["podman", "exec"] and "--interactive" in command, command
    assert command[-3:] == ["/sandbox/runtime.py", "--internal-mcp-bridge", "/sandbox/mcp-sock/server.sock"], command
    assert any(part.startswith("sandbox-ai-mcp-") or "demo" in part for part in command), command


LIMITED_STAND_IN = STAND_IN.replace('{"type": "text", "text": "the time is UTC"}',
                                    '{"type": "text", "text": "DuckDuckGo answered HTTP 202 (rate limited? retry later)"}'
                                    ).replace('result = {"content"', 'result = {"isError": True, "content"')


def limited_stand_in(*args, **kwargs):
    return subprocess.Popen([sys.executable, "-c", LIMITED_STAND_IN], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)


def test_a_service_that_limits_its_callers_is_no_failure_of_the_server(tmp_path, isolated, monkeypatch, capsys):
    """Inventory 2026-12-21 (backlog l591, again in the weekly review 2026-12-27): duckduckgo's smoke call answered
    "DuckDuckGo answered HTTP 202" - DuckDuckGo's own rate limit - and `mcp selftest`/`mcp check` called the server
    failed: the smoke spec's "upstream_limited" markers (which the catalog's CI and `mcp add --build` honour) were
    dropped by smoke_calls. Such an answer is the service's refusal, not counted against the server."""
    folder = tmp_path / "sandbox-ai-mcp" / "servers" / "duckduckgo"
    folder.mkdir(parents=True)
    (folder / "smoke.json").write_text(json.dumps({"calls": [
        {"tool": "get_time", "arguments": {"query": "x"}, "expect": "\"results\"",
         "upstream_limited": ["DuckDuckGo answered HTTP 202", "DuckDuckGo answered HTTP 429"]}]}))
    calls = m.smoke_calls("duckduckgo", {}, environ={m.LOCAL_CATALOGS_VARIABLE: str(tmp_path)})
    assert calls and calls[0]["upstream_limited"] == ["DuckDuckGo answered HTTP 202", "DuckDuckGo answered HTTP 429"]
    assert m.handshake(tmp_path / "s", 20, popen=limited_stand_in, calls=calls) == (["get_time"], None)
    # (without the marker the same answer is the server's failure, as before)
    names, why = m.handshake(tmp_path / "s", 20, popen=limited_stand_in, calls=[{**calls[0], "upstream_limited": []}])
    assert names is None and "HTTP 202" in why
    # The real entry point: `mcp selftest duckduckgo` with the catalog checkout passes.
    define({"duckduckgo": {"image": IMAGE, "network": "none"}})
    monkeypatch.setenv(m.LOCAL_CATALOGS_VARIABLE, str(tmp_path))
    monkeypatch.setattr(m, "image_present", lambda image, run=None: True)
    monkeypatch.setattr(m, "below_recommended", lambda d: {})
    monkeypatch.setattr(m, "ensure_running", lambda name, a, vpn=None: "started")
    monkeypatch.setattr(m, "stop", lambda name, timeout=30: 0)
    real = m.handshake
    monkeypatch.setattr(m, "handshake", lambda sock, timeout, popen=None, calls=(), **kw: real(
        sock, timeout, popen=limited_stand_in, calls=calls))
    assert m.cli(["selftest", "duckduckgo"]) == 0, capsys.readouterr()
