"""User 2026-12-01 ("can it be that new network approvals get lost on a restart? always ask whether the old approvals
should be taken over, and if yes, take them over"): every restart or resume the app runs in the background - without
a terminal sandbox-ai could ask on, so it released nothing again and a line said so - asks the question of Resume
first (stop_keep.ask_again: a tick per item, Restart and release the ticked again, Restart without them, Cancel) and
hands the answer to the command (--again, --again-only=ID ..., --no-again). A restart in a terminal tab asks on that
terminal, sandbox-ai's own question."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QCheckBox, QPushButton  # noqa: E402

from sandbox_ai_app import backend, security_mode, stop_keep, widgets  # noqa: E402
from test_remote_parity import MADE, SESSION, answer, cleaned, env, sai, sandboxes, synchronous  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
RUN = "wild-dromouse"
LISTING = {"start": RUN, "setting": "ask", "items": [
    {"id": "host:cdn.example.net", "kind": "host", "value": "cdn.example.net", "source": "approval", "scope": "run",
     "option": ["--allow-host", "cdn.example.net"], "offered": True, "why": None},
    {"id": "address:93.184.216.99:8443", "kind": "address", "value": "93.184.216.99:8443", "source": "approval",
     "scope": "run", "option": ["--allow-tcp", "93.184.216.99:8443"], "offered": True, "why": None}]}


def asked_with(monkeypatch, answer_=None, found=None):
    """ask_again answered by ANSWER_ ({key: (ids, every)}, None: Cancel); what it was asked in FOUND (a list)."""
    found = [] if found is None else found

    def ask_again(parent, listing, run=None, restart=False):
        found.append((dict(listing), restart))
        return answer_
    monkeypatch.setattr(stop_keep, "ask_again", ask_again)
    return found


def test_the_words_each_command_takes_are_checked_and_put_before_the_start(monkeypatch):
    assert backend.resume_args("web", restart=True, again=["--again-only=host:cdn.example.net"]) == [
        "resume", "--again-only=host:cdn.example.net", "--restart", "web"]
    assert backend.resume_args("web", restart=True) == ["resume", "--restart", "web"], "nothing asked: as before"
    assert backend.resume_args("web", again=["--no-again"]) == ["resume", "--no-again", "web"]
    for bad in (["--allow-host=x"], ["--again-only=host:x\n--restart"], ["--again=1"], ["--again-only="]):
        with pytest.raises(ValueError):
            backend.again_args(bad)
    assert backend.mcp_start_args("demo", for_start="web", restart=True, again=["--again"]) == [
        "mcp", "start", "--for=web", "--json", "--restart", "--again", "demo"]
    sai = backend.SandboxAI()
    calls = []
    monkeypatch.setattr(sai, "host_run", lambda host, *args, **kw: calls.append((host, *args)) or (
        0, json.dumps({"applied": {"live": True, "restart": True}, "mode": "high"}), ""))
    sai.mode_set("web", "high", restart=True, again=["--no-again"], host="ct1")
    assert calls == [("ct1", "mode", "web", "high", "--yes", "--restart", "--no-again", "--json")]
    monkeypatch.setattr(sai, "call", lambda *args, **kw: calls.append(("local", *args)) or (0, "{}", ""))
    sai.mcp_attach("demo", "web", True, ["--again"])
    assert calls[-1] == ("local", "mcp", "attach", "demo", "web", "--json", "--restart", "--again")
    with pytest.raises(ValueError):
        sai.mcp_attach("demo", "web", True, ["--rm"])


def test_the_question_of_a_restart_says_restart(qapp):
    def answered(label):
        def run(dialog):
            [b for b in dialog.findChildren(QPushButton) if b.text() == label][0].click()
        return stop_keep.ask_again(None, {("local", "web"): LISTING}, run=run, restart=True)
    assert stop_keep.again_words(answered("Restart and release the ticked again"), ("local", "web")) == ["--again"]
    assert stop_keep.again_words(answered("Restart without them"), ("local", "web")) == ["--no-again"]


def test_a_resume_of_one_stopped_session_asks_about_the_last_runs_releases(sandboxes, sai, monkeypatch):
    """Resume of ONE selected session (the button's usual case) ran `resume NAME` in the background and released
    nothing again: only Resume of several asked."""
    page, instance = sandboxes
    instance.state = "stopped"
    monkeypatch.setattr(page, "resume_checked", lambda instance, go: go())
    answer(sai, ["keep", RUN, "--last-run", "--json"], LISTING)
    found = asked_with(monkeypatch, {("ct1", RUN): (["host:cdn.example.net"], False)})
    page.session("resume")
    assert [(host, args) for host, args in sai.asked if args[0] == "resume"] == [
        ("ct1", ("resume", "--again-only=host:cdn.example.net", RUN))]
    assert found[0][1] is False and list(found[0][0]) == [("ct1", RUN)], "asked as a resume, about this session"


def test_cancel_resumes_nothing_and_a_session_with_nothing_released_is_not_asked(sandboxes, sai, monkeypatch):
    page, instance = sandboxes
    instance.state = "stopped"
    monkeypatch.setattr(page, "resume_checked", lambda instance, go: go())
    answer(sai, ["keep", RUN, "--last-run", "--json"], LISTING)
    asked_with(monkeypatch, None)  # Cancel
    page.session("resume")
    assert not [args for _, args in sai.asked if args[0] == "resume"]
    sai.asked.clear()
    answer(sai, ["keep", RUN, "--last-run", "--json"], {**LISTING, "items": []})
    found = asked_with(monkeypatch, None)
    page.session("resume")
    assert found == [] and [args for _, args in sai.asked if args[0] == "resume"] == [("resume", RUN)]


def test_the_restart_after_an_mcp_server_is_added_asks_and_hands_on_the_answer(sandboxes, sai, monkeypatch):
    page, instance = sandboxes
    answer(sai, ["keep", RUN, "--last-run", "--json"], LISTING)
    found = asked_with(monkeypatch, {("ct1", RUN): (["host:cdn.example.net", "address:93.184.216.99:8443"], True)})
    page.restart_agent("ct1", RUN, "Add MCP server")
    assert [args for _, args in sai.asked if args[0] == "resume"] == [("resume", "--again", "--restart", RUN)]
    assert found[0][1] is True, "asked as a restart"


def test_the_start_of_a_server_for_a_running_start_asks_before_it_restarts_it(sandboxes, sai, monkeypatch):
    """McpPage: Start… with a running start and Restart it now: `mcp start --for START --restart` in the background."""
    from sandbox_ai_app import ui
    monkeypatch.setattr(ui, "background", synchronous)
    page = ui.McpPage(sai)
    MADE.append(page)
    answer(sai, ["keep", RUN, "--last-run", "--json"], LISTING)
    asked_with(monkeypatch, {("ct1", RUN): ([], False)})  # Restart without them
    targets = [{"name": RUN, "state": "running", "agent": "claude", "mcp": []}]
    monkeypatch.setattr(ui.McpStartDialog, "exec", lambda dialog: (
        dialog.start.setCurrentIndex(1), dialog.restart.setChecked(True), QtWidgets.QDialog.DialogCode.Accepted)[-1])
    page.start_server("ct1", "demo", targets)
    assert [args for _, args in sai.asked if args[:2] == ("mcp", "start")] == [
        ("mcp", "start", f"--for={RUN}", "--json", "--restart", "--no-again", "demo")]
    # a start that does not run: nothing to ask about (nothing restarted)
    sai.asked.clear()
    found = asked_with(monkeypatch, None)
    page.start_server("ct1", "demo", [{**targets[0], "state": "stopped"}])
    assert found == [] and [args for _, args in sai.asked if args[:2] == ("mcp", "start")] == [
        ("mcp", "start", f"--for={RUN}", "--json", "--restart", "demo")]


def test_the_security_modes_restart_asks_and_hands_on_the_answer(sandboxes, sai, monkeypatch):
    page, instance = sandboxes
    answer(sai, ["keep", RUN, "--last-run", "--json"], LISTING)
    asked_with(monkeypatch, {("ct1", RUN): (["host:cdn.example.net"], False)})
    plan = {"was": "medium", "mode": "high", "direction": "stricter", "refused": None, "confirm": False, "opens": [],
            "closes": [], "reset": False, "live": [], "restart": [], "drop": [], "can_live": True, "live_why": None,
            "can_restart": True, "restart_why": None}
    monkeypatch.setattr(sai, "mode_plan", lambda run, mode, host="local": dict(plan))
    sets = []
    monkeypatch.setattr(sai, "mode_set", lambda run, mode, restart=False, drop=(), host="local", again=(): sets.append(
        (run, mode, restart, list(again))) or {**plan, "applied": {"live": True, "restart": True}})
    monkeypatch.setattr(widgets, "AUTO_CHOICE", None, raising=False)
    monkeypatch.setattr(widgets, "background", synchronous)
    security_mode.change(page, sai, instance, "high", restart=True)
    assert sets == [(RUN, "high", True, ["--again-only=host:cdn.example.net"])], sets
