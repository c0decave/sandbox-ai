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
    assert set(rows["good"]) == {"name", "ok", "seconds", "tools", "reason", "fix"}
    assert rows["good"]["ok"] is True and rows["good"]["tools"] == 2 and rows["good"]["reason"] is None
    assert rows["bad"]["ok"] is False and "is not there" in rows["bad"]["reason"]
    assert rows["bad"]["fix"] == f"podman pull {BAD}"
    assert "good" in stopped and "bad" not in stopped  # (what the test started is stopped again)


def test_selftest_exit_status_is_0_when_all_passed_and_text_names_the_fix(isolated, monkeypatch, capsys):
    two_servers(monkeypatch)
    monkeypatch.setattr(m, "handshake", lambda sock, timeout, popen=None, calls=(): (["a"], None))
    assert m.cli(["selftest", "good"]) == 0
    assert "good: ok - 1 tool," in capsys.readouterr().out
    assert m.cli(["selftest", "bad"]) == 1
    out = capsys.readouterr().out
    assert "bad: FAILED - " in out and f"fix: podman pull {BAD}" in out and "0 of 1 ok; failed: bad" in out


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
