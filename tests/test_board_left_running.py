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
    instance, definition, digest, note = m.start_instance("team-axross", object(), stop=True)
    assert (instance, digest) == ("team-axross", "new") and board == ["team-axross"]
    assert "no running start reaches it" in note and "stopped" in note


def test_a_board_a_running_start_uses_is_refused_naming_it_and_the_ways_out(board, monkeypatch):
    monkeypatch.setattr(m, "serving_runs", lambda name, runs=None: {"claude-805d": {
        "run": "claude-805d", "name": "axross-other", "mcp_servers": ["team-axross"]}})
    with pytest.raises(ValueError) as refused:
        m.start_instance("team-axross", object(), stop=True)
    text = str(refused.value)
    assert "a team's board runs once" in text and "axross-other" in text
    assert "sandbox-ai stop axross-other" in text and "sandbox-ai mcp stop team-axross" in text
    assert board == [], "a board a running start uses is never stopped by another's start"
    # (dead-end round R01: the way out is offered - the start, the app and the web ask and do it - never only named)
    assert [item["commands"] for item in refused.value.fixes] == [[["sandbox-ai", "mcp", "stop", "team-axross"]]]
    assert refused.value.fixes[0]["choice"], "a choice: the starts that use it lose it, never done by --fix"


def test_a_linked_server_running_with_another_definition_offers_its_stop(monkeypatch):
    """Dead-end round R01: an MCP server linked to a service of the start (--mcp-service) that runs with another
    definition was refused with "stop it first: sandbox-ai mcp stop ..." to type - now offered as the fix."""
    monkeypatch.setattr(m, "start_definition", lambda name, a, servers=None: (
        "ssh.1a2b3c4d", {"command": ["x"], "service_link": {"service": "s", "port": 22, "run": "r"}}, "new"))
    monkeypatch.setattr(m, "status", lambda name: "running")
    monkeypatch.setattr(m, "load_state", lambda name: {"definition": "old"})
    with pytest.raises(ValueError, match="different definition") as refused:
        m.start_instance("ssh", object())
    assert [item["commands"] for item in refused.value.fixes] == [[["sandbox-ai", "mcp", "stop", "ssh.1a2b3c4d"]]]


def test_a_start_that_reaches_only_another_instance_does_not_count(board, monkeypatch):
    monkeypatch.setattr(m, "serving_runs", lambda name, runs=None: {"claude-9": {
        "run": "claude-9", "mcp_servers": ["team-axross"], "mcp_instances": {"team-axross": "team-axross.1a2b3c4d"}}})
    _, _, _, note = m.start_instance("team-axross", object(), stop=True)
    assert board == ["team-axross"] and note


# --- the read-only checks stop nothing (review 2026-12-02 r3-4) -----------------------------------------------------


def test_start_instance_stops_nothing_unless_asked_to(board, monkeypatch):
    """Review 2026-12-02 r3-4: commit 19fb9514 put the stop into start_instance, which start_problems calls for every
    dry run, --fix-plan, check_restart and the swap's checks: a mere look stopped a running server. The default
    looks only and says what a start would do."""
    monkeypatch.setattr(m, "serving_runs", lambda name, runs=None: {})
    instance, _definition, digest, note = m.start_instance("team-axross", object())
    assert (instance, digest) == ("team-axross", "new") and board == [], "nothing was stopped"
    assert "would be stopped and started anew" in note
    # asked to (the start itself: ensure_running, begin_running), it stops it - once, under the server's lock
    m.start_instance("team-axross", object(), stop=True)
    assert board == ["team-axross"]


def test_start_problems_stops_nothing(board, monkeypatch):
    """Review 2026-12-02 r3-4: start_problems is a check; it asks start_instance to look only."""
    asked = []
    monkeypatch.setattr(m, "start_instance", lambda name, a, servers=None, lent_by=None, stop="unset":
                        asked.append(stop) or (name, {}, "d", None))
    monkeypatch.setattr(m, "start_servers", lambda a: {"demo": {"command": ["x"]}})
    monkeypatch.setattr(m, "instance_for", lambda *args, **kw: ("demo", {"command": ["x"]}))
    monkeypatch.setattr(m, "check_start_mounts", lambda *args: None)
    a = type("A", (), {"mcp_limits": [], "mcp_mount": [], "mcp_env": [], "vpn": None})()
    m.start_problems(a, ["demo"], {"demo": {"command": ["x"]}}, present=lambda image: True)
    assert asked == [False]  # (asked to look only, explicitly)


def test_the_run_being_restarted_is_no_user_of_the_board(board, monkeypatch):
    """Review 2026-12-02 r3-4: the check of a restart (the launcher's dry run of the saved start) saw its own running
    run as a user of the board: refused "stop that start first", which is what the restart does."""
    own = {"run": "claude-1", "name": "axross", "start": "axross", "mcp_servers": ["team-axross"]}
    monkeypatch.setattr(m, "serving_runs", lambda name, runs=None: {"claude-1": own})
    a = type("A", (), {"start_key": "axross"})()
    instance, _definition, _digest, note = m.start_instance("team-axross", a, stop=True)
    assert board == ["team-axross"] and note
    other = {"run": "claude-2", "name": "other", "start": "other", "mcp_servers": ["team-axross"]}
    monkeypatch.setattr(m, "serving_runs", lambda name, runs=None: {"claude-1": own, "claude-2": other})
    board.clear()
    with pytest.raises(ValueError, match="other use"):
        m.start_instance("team-axross", a, stop=True)
    assert board == []


def test_an_orphaned_run_still_uses_the_board(monkeypatch):
    """Review 2026-12-02 r3-4: a run whose launcher was killed (its pod runs on) reaches its servers all the same."""
    class Net:
        @staticmethod
        def running(orphans=None):
            if orphans is not None:
                orphans["claude-9"] = {"run": "claude-9", "name": "lost", "mcp_servers": ["team-axross"],
                                       "orphaned": True}
            return {}
    monkeypatch.setattr(m, "net_module", lambda: Net)
    assert list(m.serving_runs("team-axross")) == ["claude-9"]
