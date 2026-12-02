"""A team's board (or a helper) that runs with another definition (user report 2026-12-01: `resume` refused with
"MCP server team-... is running with a different definition or other rules, and a team's board runs once: stop it
first" - left running by the session's own run that had ended): one that no running start reaches any more is
stopped and started anew for this start, said in a note; one a running start uses is refused naming that start and
both ways out (stop that start, or the board)."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_mcp_board_left", ROOT / "sandbox/mcp.py")
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)


@pytest.fixture
def board(monkeypatch):
    stopped = []
    monkeypatch.setattr(m, "start_definition", lambda name, a, servers=None: (name, {"command": ["board"]}, "new"))
    monkeypatch.setattr(m, "status", lambda name: "stopped" if name in stopped else "running")
    monkeypatch.setattr(m, "load_state", lambda name: {"definition": "old"})
    monkeypatch.setattr(m, "stop_locked", lambda name, timeout=30, quiet=False: stopped.append(name) or 0)
    return stopped


def test_a_board_no_running_start_reaches_is_stopped_and_started_anew(board, monkeypatch):
    monkeypatch.setattr(m, "serving_runs", lambda name, runs=None: {})
    instance, definition, digest, note = m.start_instance("team-axross", object())
    assert (instance, digest) == ("team-axross", "new") and board == ["team-axross"]
    assert "no running start reaches it" in note and "stopped" in note


def test_a_board_a_running_start_uses_is_refused_naming_it_and_the_ways_out(board, monkeypatch):
    monkeypatch.setattr(m, "serving_runs", lambda name, runs=None: {"claude-805d": {
        "run": "claude-805d", "name": "axross-other", "mcp_servers": ["team-axross"]}})
    with pytest.raises(ValueError) as refused:
        m.start_instance("team-axross", object())
    text = str(refused.value)
    assert "a team's board runs once" in text and "axross-other" in text
    assert "sandbox-ai stop axross-other" in text and "sandbox-ai mcp stop team-axross" in text
    assert board == [], "a board a running start uses is never stopped by another's start"


def test_a_start_that_reaches_only_another_instance_does_not_count(board, monkeypatch):
    monkeypatch.setattr(m, "serving_runs", lambda name, runs=None: {"claude-9": {
        "run": "claude-9", "mcp_servers": ["team-axross"], "mcp_instances": {"team-axross": "team-axross.1a2b3c4d"}}})
    _, _, _, note = m.start_instance("team-axross", object())
    assert board == ["team-axross"] and note
