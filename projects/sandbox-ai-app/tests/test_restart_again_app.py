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
    # (every one ticked: exactly the ids shown, never a bare --again - r5 M1: an end of the run adds after the list)
    assert stop_keep.again_words(answered("Restart and release the ticked again"), ("local", "web")) == [
        "--again-only=host:cdn.example.net", "--again-only=address:93.184.216.99:8443"]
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
    # (its plan read first, the same words with --fix-plan: fix_step, 0.2.87)
    assert [args for _, args in sai.asked if args[0] == "resume" and args[-1] != "--fix-plan"] == [("resume", "--again-only=host:cdn.example.net", "--again-only=address:93.184.216.99:8443", "--restart", RUN)]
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


# --- review 2026-12-21 R2-7: the mode's and the MCP server's restarts ask what you kept 'always' too ------------------

KEPT = {"start": RUN, "project": "/srv/app/.sandbox-ai.json", "file": "trusted", "items": [
    {"id": "host:kept.example.org", "kind": "host", "value": "kept.example.org", "source": "project file",
     "option": ["--allow-host", "kept.example.org"], "applied": False, "offered": True,
     "why": "it is started with --no-config"}]}


def kept_with(monkeypatch, take=True, found=None):
    """ask_kept answered by TAKE (True: Take them in, False: without them, None: Cancel); what it was asked in FOUND."""
    found = [] if found is None else found

    def ask_kept(parent, listing, run=None, restart=False):
        found.append((sorted(listing), restart))
        return None if take is None else {(*key, "kept"): take for key in listing}
    monkeypatch.setattr(stop_keep, "ask_kept", ask_kept)
    return found


def test_the_security_modes_restart_of_a_start_without_its_project_file_asks_what_you_kept(sandboxes, sai,
                                                                                         monkeypatch):
    """A session started with --no-config (a duplicated one) lacks what you kept 'always' for its project: Change and
    restart asked what its run released, never about that - its new start went without it, unasked. Now asked as
    Restart asks it, and the answer goes with `mode --restart` (--take-kept, --no-take-kept); Cancel changes nothing."""
    page, instance = sandboxes
    monkeypatch.setattr(sai, "host_statuses", lambda refresh=False, cached=True: {"ct1": {"version": "0.2.89"}})
    answer(sai, ["keep", RUN, "--last-run", "--json"], LISTING)
    answer(sai, ["keep", RUN, "--kept-always", "--json"], KEPT)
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
    for take, word in ((True, "--take-kept"), (False, "--no-take-kept")):
        sets.clear()
        found = kept_with(monkeypatch, take)
        security_mode.change(page, sai, instance, "high", restart=True)
        assert found == [([("ct1", RUN)], True)], "asked, as a restart"
        assert sets == [(RUN, "high", True, ["--again-only=host:cdn.example.net", word])], sets
    sets.clear()
    kept_with(monkeypatch, None)
    security_mode.change(page, sai, instance, "high", restart=True)
    assert sets == [], "Cancel: nothing changed"
    assert backend.again_args(["--no-again", "--take-kept"]) == ["--no-again", "--take-kept"]


def test_the_mcp_servers_restarts_ask_what_you_kept(sandboxes, sai, monkeypatch):
    """McpPage: Attach to… and Start… for a running start with its restart ticked (`mcp attach --restart`, `mcp start
    --for START --restart`) ask what you kept 'always' after what the run released, and hand on the answer."""
    from sandbox_ai_app import ui, ui_mcp
    monkeypatch.setattr(ui, "background", synchronous)
    monkeypatch.setattr(ui_mcp, "background", synchronous)
    page = ui.McpPage(sai)
    MADE.append(page)
    monkeypatch.setattr(sai, "host_statuses", lambda refresh=False, cached=True: {"ct1": {"version": "0.2.89"}})
    answer(sai, ["keep", RUN, "--last-run", "--json"], LISTING)
    answer(sai, ["keep", RUN, "--kept-always", "--json"], KEPT)
    asked_with(monkeypatch, {("ct1", RUN): ([], False)})  # Restart without them
    found = kept_with(monkeypatch, True)
    targets = [{"name": RUN, "state": "running", "agent": "claude", "mcp": []}]
    monkeypatch.setattr(ui.McpStartDialog, "exec", lambda dialog: (
        dialog.start.setCurrentIndex(1), dialog.restart.setChecked(True), QtWidgets.QDialog.DialogCode.Accepted)[-1])
    page.start_server("ct1", "demo", targets)
    assert [args for _, args in sai.asked if args[:2] == ("mcp", "start")] == [
        ("mcp", "start", f"--for={RUN}", "--json", "--restart", "--no-again", "--take-kept", "demo")]
    assert found == [([("ct1", RUN)], True)]
    attached = []
    monkeypatch.setattr(sai, "host_mcp_attach", lambda host, name, start, restart, again=(): attached.append(
        (host, name, start, restart, list(again))) or {"attached": "restarted"})
    monkeypatch.setattr(ui_mcp, "selected", lambda widget: "demo")
    monkeypatch.setattr(page, "host", lambda: "ct1")
    monkeypatch.setattr(sai, "host_mcp_targets", lambda host: targets)
    monkeypatch.setattr(ui_mcp.widgets, "exec_dropped", lambda dialog: QtWidgets.QDialog.DialogCode.Accepted)
    monkeypatch.setattr(ui_mcp.AttachServerDialog, "values", lambda dialog: (RUN, True))
    monkeypatch.setattr(ui_mcp, "ask_first", lambda *args, **kw: True)
    monkeypatch.setattr(page, "attached", lambda name, result, error, **more: None)  # (0.2.87: host, start, again, live)
    found.clear()
    page.attach()
    assert attached == [("ct1", "demo", RUN, True, ["--no-again", "--take-kept"])], attached
    assert found == [([("ct1", RUN)], True)]
    attached.clear()
    kept_with(monkeypatch, None)
    page.attach()
    assert attached == [], "Cancel: nothing attached, nothing restarted"


# --- coordinator 2026-12-21 (bug class B2): a host whose sandbox-ai is older than the answers -----------------------

def notices(monkeypatch):
    said = []
    monkeypatch.setattr(stop_keep, "short_notice", lambda parent, title, text, **kw: said.append((title, text)))
    return said


def at_version(sai, monkeypatch, version):
    """Host ct1's kept status names VERSION (sandbox-ai hosts list), as a 0.2.85 host's does now."""
    monkeypatch.setattr(sai, "host_statuses", lambda refresh=False, cached=True: {"ct1": {"version": version}})


def test_the_security_modes_restart_on_an_older_host_asks_only_what_it_takes(sandboxes, sai, monkeypatch):
    """0.2.85's `mode --restart` takes --again ... but no --take-kept: the restart is asked what the run released
    (its answer goes with it), not what you kept 'always' (sandbox-ai there would refuse the word: no restart at all);
    a short notice says the host is older."""
    page, instance = sandboxes
    at_version(sai, monkeypatch, "0.2.85")
    answer(sai, ["keep", RUN, "--last-run", "--json"], LISTING)
    answer(sai, ["keep", RUN, "--kept-always", "--json"], KEPT)
    asked_with(monkeypatch, {("ct1", RUN): (["host:cdn.example.net"], False)})
    found = kept_with(monkeypatch, True)
    said = notices(monkeypatch)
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
    assert found == [], "not asked: that host does not take the answer"
    assert sets == [(RUN, "high", True, ["--again-only=host:cdn.example.net"])], sets
    assert len(said) == 1 and "ct1" in said[0][0] and "0.2.85" in said[0][1], said
    # A host that takes them: both asked, no notice.
    at_version(sai, monkeypatch, "0.2.89")  # (RESTART_ANSWERS_SINCE: v0.2.87/88 lack them)
    sets.clear(), said.clear()
    security_mode.change(page, sai, instance, "high", restart=True)
    assert sets == [(RUN, "high", True, ["--again-only=host:cdn.example.net", "--take-kept"])] and said == []


def test_the_mcp_servers_restarts_on_an_older_host_ask_only_what_it_takes(sandboxes, sai, monkeypatch):
    from sandbox_ai_app import ui, ui_mcp
    monkeypatch.setattr(ui, "background", synchronous)
    monkeypatch.setattr(ui_mcp, "background", synchronous)
    page = ui.McpPage(sai)
    MADE.append(page)
    at_version(sai, monkeypatch, "0.2.85")
    answer(sai, ["keep", RUN, "--last-run", "--json"], LISTING)
    answer(sai, ["keep", RUN, "--kept-always", "--json"], KEPT)
    asked_with(monkeypatch, {("ct1", RUN): ([], False)})
    found = kept_with(monkeypatch, True)
    said = notices(monkeypatch)
    targets = [{"name": RUN, "state": "running", "agent": "claude", "mcp": []}]
    monkeypatch.setattr(ui.McpStartDialog, "exec", lambda dialog: (
        dialog.start.setCurrentIndex(1), dialog.restart.setChecked(True), QtWidgets.QDialog.DialogCode.Accepted)[-1])
    page.start_server("ct1", "demo", targets)
    assert [args for _, args in sai.asked if args[:2] == ("mcp", "start")] == [
        ("mcp", "start", f"--for={RUN}", "--json", "--restart", "--no-again", "demo")]
    attached = []
    monkeypatch.setattr(sai, "host_mcp_attach", lambda host, name, start, restart, again=(): attached.append(
        list(again)) or {"attached": "restarted"})
    monkeypatch.setattr(ui_mcp, "selected", lambda widget: "demo")
    monkeypatch.setattr(page, "host", lambda: "ct1")
    monkeypatch.setattr(sai, "host_mcp_targets", lambda host: targets)
    monkeypatch.setattr(ui_mcp.widgets, "exec_dropped", lambda dialog: QtWidgets.QDialog.DialogCode.Accepted)
    monkeypatch.setattr(ui_mcp.AttachServerDialog, "values", lambda dialog: (RUN, True))
    monkeypatch.setattr(ui_mcp, "ask_first", lambda *args, **kw: True)
    monkeypatch.setattr(page, "attached", lambda name, result, error, **more: None)  # (0.2.87: host, start, again, live)
    page.attach()
    assert attached == [["--no-again"]] and found == []
    assert len(said) == 2 and all("0.2.85" in text for _, text in said), said
