"""Dead-end round R07 (0.2.90 gate), the desktop app offscreen: what a live action refused is offered in place.

- Add agent… as a helper of a session on macOS: only a restart gives it (agents list's can.helper_restart, the add's
  code "restart"). Before: Add greyed with "restart it with the server (sandbox-ai resume ...)" to type, and the add's
  own refusal a warning with that command; now Add stays, and the restart is the one restart question.
"""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import agents_live_view, backend, board_agents_live, restart_question  # noqa: E402

from test_agents_live_app import answer, chosen, session  # noqa: E402
from test_agents_live_app import answered_here  # noqa: E402,F401 - fixture
from test_live_mcp_ui import page_on, sai, ui  # noqa: E402,F401 - shared fixtures

RESTART = ["resume", "api", "--restart", "--helper", "codex"]
WHY = ("on macOS a running start cannot take an MCP server (podman machine's VM takes no socket handed over): "
       "restart it with the server (sandbox-ai resume api --restart --helper codex)")


def listed():
    return {"ok": True, "start": "api", "state": "running", "host_agent": "claude",
            "agents": [{"agent": "claude", "kind": "lead", "how": "start", "state": "running"}], "team": None,
            "can": {"companion_live": ["codex"], "companion_restart": [], "helper": [], "helper_restart": ["codex"],
                    "team": False, "why": {}, "why_helper": {"codex": WHY}}}


def test_add_agent_offers_a_helper_that_comes_with_a_restart(qapp):
    dialog = agents_live_view.AddAgentDialog(None, "api", listed())
    dialog.helper.setChecked(True)
    dialog.agent.setCurrentIndex(dialog.agent.findData("codex"))
    assert dialog.add.isEnabled(), "a helper that a restart gives is offered (asked as a restart)"
    assert "restart" in dialog.note.text() and "sandbox-ai resume" not in dialog.note.text()


def test_the_board_offers_a_helper_that_comes_with_a_restart():
    assert board_agents_live.why_not({"state": "running", "can": listed()["can"]}, "api", "codex", "helper") is None


def test_the_helpers_restart_is_the_one_restart_question(ui, sai, monkeypatch):
    page = page_on(ui, sai, monkeypatch, session())
    sai.answers[("agents", "list")] = answer(listed())
    refused = {"ok": False, "error": WHY, "code": "restart", "restart": RESTART}
    sai.answers[("agents", "add")] = lambda host, args: (1, json.dumps(refused), "")
    offered, warned = [], []
    monkeypatch.setattr(restart_question, "offer_restart",
                        lambda page_, sai_, host, name, words, why=None, title=None, **kw:
                        offered.append((host, name, list(words))))
    monkeypatch.setattr(agents_live_view, "warn", lambda *a, **kw: warned.append(a))

    def pick(dialog):
        dialog.helper.setChecked(True)
        dialog.agent.setCurrentIndex(dialog.agent.findData("codex"))
    chosen(monkeypatch, agents_live_view.AddAgentDialog, pick)
    page.agents.add_agent(session())
    assert offered == [("local", "api", RESTART)] and warned == []


def test_a_refusal_with_fixes_from_agents_carries_them_for_live_fixes():
    error = backend.AgentsRefused("x", "paused", {"resume": "api", "fixes": []})
    sai_ = backend.SandboxAI.__new__(backend.SandboxAI)
    sai_.host_run = lambda host, *args, **kw: (1, json.dumps({"ok": False, "error": "api is paused", "code": "paused",
                                                              "resume": "api"}), "")
    with pytest.raises(backend.AgentsRefused) as caught:
        sai_.agents_json("local", ["agents", "add", "--json"])
    assert caught.value.code == "paused" and caught.value.resume == "api" and caught.value.fixes == ()
    del error


def test_a_readme_not_installed_is_opened_on_its_page_from_here(qapp, tmp_path, monkeypatch):
    from PySide6.QtGui import QDesktopServices
    from sandbox_ai_app import ui_window_chrome, widgets
    monkeypatch.setattr(backend, "PACKAGE_DIR", tmp_path / "pkg")
    asked, opened = [], []
    monkeypatch.setattr(widgets, "choose", lambda parent, title, text, choices, **kw: asked.append(
        (text, [label for _key, label in choices])) or "open")
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True)
    ui_window_chrome.WindowChromeMixin.readme(QtWidgets.QWidget())
    assert asked == [("The README is not installed with this copy of the app.", ["Open it on GitHub"])]
    assert opened == [ui_window_chrome.README_URL] and "https://" not in asked[0][0]


# --- a terminal tab's Open shell and Add folder of a paused or stopped session: resumed first, then done --------------

def test_open_shell_and_add_folder_of_a_session_that_does_not_run_offer_its_resume(qapp, monkeypatch):
    from PySide6.QtWidgets import QWidget
    from sandbox_ai_app import live_fixes, terminal_entries, widgets

    class Page:
        def __init__(self, instance):
            self.instances = {instance.key: instance}
            self.reasons = []

        def paused_why(self, instance, text):
            self.reasons.append(("paused", instance.name))
            return live_fixes.reason(text, "local", instance.name)

        def stopped_why(self, instance, text):
            self.reasons.append(("stopped", instance.name))
            return live_fixes.stopped_reason(text, instance.name, "local", lambda: None, lambda: True)

    for state in ("paused", "stopped"):
        instance = backend.Instance("session", "session:web", "web", session="web", state=state, host="local")
        page = Page(instance)
        tab = terminal_entries.TabEntries()
        tab.sessions_page = lambda page=page: page
        tab.shell_request = tab.workspace_request = lambda found: None
        for entry in (tab.shell_entry(instance), tab.workspace_entry(instance)):
            text, enabled, why, _callback = entry
            assert not enabled and live_fixes.fix_for(QWidget(), why) is not None, (state, text, why)
            menu = widgets.context_menu(QWidget(), [entry])
            assert menu.actions()[0].isEnabled(), "the entry offers the resume (a click asks it)"
        tab.sai = object()
        from sandbox_ai_app import host_shell
        why = host_shell.HostShells.why_not(tab, instance)
        assert live_fixes.fix_for(QWidget(), why) is not None, "Session HOST Shell, Shell in the sandbox: the same"
        assert page.reasons == [(state, "web")] * 3
    running = backend.Instance("session", "session:web", "web", session="web", state="running", host="local")
    tab.sessions_page = lambda: Page(running)
    assert tab.shell_entry(running)[1] is True and tab.workspace_entry(running)[1] is True
