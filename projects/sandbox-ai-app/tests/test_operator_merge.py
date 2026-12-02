"""The operator window after its three reviews were merged (docs/reviews/operator-2026-11-26-1..3.md): where two
reviewers' fixes meet, and reviewer 1's proposal P2 (one Add agent dialog) with reviewer 3's dry run and question.

Offscreen, on the app's window with sandbox-ai's commands answered here (test_operator_window's ops fixture)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import agents_live_view, operator_agents as OA, operator_window as OW, widgets  # noqa: E402
from test_operator_safe import agents_api  # noqa: E402
from test_operator_window import ops, running, settle  # noqa: E402,F401
from test_projects import env, window  # noqa: E402,F401 - shared fixtures

LISTING = {"ok": True, "agents": [
    {"agent": "claude", "kind": "lead", "how": "start", "state": "running", "terminal": ["attach", "web"]}],
    "can": {"companion_live": ["codex"], "companion_restart": ["hermes"], "helper": ["codex", "goose", "hermes"],
            "team": True, "why": {"hermes": "its image lacks it"}}}


def api_window(ops, qapp, wait, monkeypatch, answers=None):
    asked = agents_api(ops, monkeypatch, {("agents", "list"): LISTING, **(answers or {})})
    operator = ops.open_operator(running(ops))
    settle(qapp, wait, operator)
    assert operator.agents_source == "api"
    return operator, asked


def test_add_agent_with_the_api_is_the_sessions_pages_dialog_and_its_choice_is_still_dry_run_and_asked(
        ops, qapp, wait, monkeypatch):
    """P2: the window's Add agent… shows what each agent can (join now, only with a restart, why not) - the Sessions
    page's dialog - and a companion chosen there is still added only after its dry run and the human's yes (review 3)."""
    operator, asked = api_window(ops, qapp, wait, monkeypatch, {
        ("agents", "add", "web", "codex", "--dry-run"): {"ok": True, "dry_run": True, "would": "live",
                                                          "opened": ["api.openai.com"]},
        ("agents", "add", "web", "codex", "--json"): {"ok": True, "added": "live", "message": "codex works there"}})
    dialog = operator.add_agent()
    try:
        assert isinstance(dialog, agents_live_view.AddAgentDialog)
        dialog.agent.setCurrentIndex(dialog.agent.findData("codex"))
        assert "joins this sandbox now" in dialog.note.text()
        monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
        widgets.SHOWN.clear()
        asked.clear()
        dialog.accept()
        assert wait(lambda: any("api.openai.com" in str(text) for _t, text, *_ in widgets.SHOWN), 10), widgets.SHOWN
        qapp.processEvents()
        assert ["agents", "add", "web", "codex", "--dry-run", "--json"] in asked
        assert not any(w[:2] == ["agents", "add"] and "--dry-run" not in w for w in asked), "added without a yes"
    finally:
        OW.alive(dialog) and dialog.deleteLater()  # (show_modeless deletes it once answered)


def test_an_agent_the_api_says_cannot_join_is_said_and_only_a_restart_one_is_offered_its_restart(
        ops, qapp, wait, monkeypatch):
    operator, asked = api_window(ops, qapp, wait, monkeypatch)
    started = []
    monkeypatch.setattr(ops, "in_terminal", lambda argv, title, **kw: started.append(argv) or True)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # the restart refused
    dialog = operator.add_agent()
    try:
        dialog.agent.setCurrentIndex(dialog.agent.findData("hermes"))
        assert "only with a restart" in dialog.note.text()
        widgets.SHOWN.clear()
        dialog.accept()
        assert wait(lambda: any("team image" in str(text) for _t, text, *_ in widgets.SHOWN), 10), widgets.SHOWN
        assert started == [] and not any(w[:2] == ["agents", "add"] for w in asked)
    finally:
        OW.alive(dialog) and dialog.deleteLater()  # (show_modeless deletes it once answered)
    dialog = operator.add_agent()
    try:
        dialog.agent.setCurrentIndex(dialog.agent.findData("goose"))  # (neither now nor with a restart)
        widgets.SHOWN.clear()
        dialog.accept()
        qapp.processEvents()
        assert any(title == "Add agent" for title, *_ in widgets.SHOWN), widgets.SHOWN
        assert not any(w[:2] == ["agents", "add"] for w in asked) and started == []
    finally:
        OW.alive(dialog) and dialog.deleteLater()  # (show_modeless deletes it once answered)


def test_a_helper_chosen_in_that_dialog_is_asked_first(ops, qapp, wait, monkeypatch):
    operator, asked = api_window(ops, qapp, wait, monkeypatch)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    dialog = operator.add_agent()
    try:
        dialog.agent.setCurrentIndex(dialog.agent.findData("goose"))
        dialog.helper.setChecked(True)
        asked.clear()
        dialog.accept()
        qapp.processEvents()
        assert not any(w[:2] == ["agents", "add"] for w in asked), "a helper without the human's yes"
    finally:
        OW.alive(dialog) and dialog.deleteLater()  # (show_modeless deletes it once answered)


def test_an_older_sandbox_ai_keeps_the_windows_own_dialog(ops, qapp, wait):
    """No `agents list` there (the stand-in): nothing says what each agent can, so the window's dialog stays."""
    operator = ops.open_operator(running(ops))
    settle(qapp, wait, operator)
    assert operator.agents_source == "stand-in"
    dialog = operator.add_agent()
    try:
        assert isinstance(dialog, OW.AddAgentDialog)
    finally:
        OW.alive(dialog) and dialog.deleteLater()  # (show_modeless deletes it once answered)


def test_a_kept_agent_pane_still_waits_when_the_first_layout_was_put_in_its_place(ops, qapp, wait):
    """Review 2: a kept layout naming nothing that is there gives the first layout. Review 1: a kept pane of an agent
    not known yet (added live) is opened once it is. Both: the first layout, and the companion's pane later."""
    instance = running(ops)
    ops.state.section(OW.STATE_KEY)[instance.key] = {"panes": ["agent:companion:codex", "tor-browser"]}
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    assert set(operator.panes) == {"agent:lead", "shell"}
    assert operator.waiting_panes == ["agent:companion:codex"]
    operator.agents.append(OA.Agent("companion", "codex", instance.name, "local", "running"))
    operator.open_waiting()
    assert "agent:companion:codex" in operator.panes


def test_the_waiting_panes_are_bounded(ops, qapp, wait):
    instance = running(ops)
    ops.state.section(OW.STATE_KEY)[instance.key] = {"panes": [f"agent:helper:x{n}" for n in range(5000)]}
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    assert len(operator.waiting_panes) == OW.WAITING_KEPT


def test_the_unused_cut_keys_are_gone():
    """Review 3, P8: CUT_KEYS was unused and named "remote+api", which is no choice of the kill switch."""
    assert not hasattr(OW, "CUT_KEYS")
