"""Start its browser now (the user, 2026-11-27: the Operator said a browser cannot be started because the session was
started without --browser): the Operator's "Its browser" pane, the Sessions page's Browser button and a terminal
tab's menu offer it for a running session without one, offscreen, against a stand-in for sandbox-ai that records
what it was asked (backend.host_run - this machine's and a host's alike, the app's remote path): the default in one
click, another browser asked once, its progress, then the live view; a missing image offers its build, a run of an
older sandbox-ai offers Restart with it (asked first)."""
import json
from types import SimpleNamespace

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, browser_start, operator_window as OW, vnc_view, widgets  # noqa: E402

from test_live_mcp_ui import at_once, page_on, ran, sai, ui  # noqa: E402,F401 - shared fixtures

STARTED = {"ok": True, "start": "api", "run": "claude-1", "already": False, "kind": "chromium", "control": "human",
           "container": "agent-session-api-service-browser", "vnc": "/run/user/1000/sandbox-ai/runs/x.browser-vnc/"
                                                                   "vnc.sock", "cdp": None, "tor": False,
           "message": "api has its browser now (Chromium, control human; the app's Browser button shows it)."}


@pytest.fixture(autouse=True)
def answered_here(request, monkeypatch):
    if "ui" in request.fixturenames:
        module = request.getfixturevalue("ui")
        monkeypatch.setattr(browser_start, "ask_first", module.ask_first)
        monkeypatch.setattr(browser_start, "background", at_once)
    # The dialog which browser opens now (none predefined): answered with what it shows first, unless a test picks.
    DIALOGS.clear()
    monkeypatch.setattr(widgets, "exec_dropped", lambda dialog: DIALOGS.append(dialog) or
                        QtWidgets.QDialog.DialogCode.Accepted)


DIALOGS = []


def session(host="local", live=True, record=None, state="running"):
    return backend.Instance("session", f"{host}:api" if host != "local" else "session:api", "api", run="claude-1",
                            session="api", state=state, agent="claude", host=host,
                            record={"components_live": ["browser"] if live else [], **(record or {})})


def answer(data, status=0):
    return lambda host, args: (status, json.dumps(data), "")


def opened_views(page, monkeypatch):
    found = []
    page.browser_opener = lambda instance: found.append(instance) or "panel"
    return found


def terminals(page, monkeypatch):
    found = []
    monkeypatch.setattr(page, "terminal", lambda argv, title, **kw: found.append((argv, title, kw)))
    return found


def test_the_button_offers_it_for_a_running_session_without_one(ui, sai, monkeypatch):
    instance = session()
    page = page_on(ui, sai, monkeypatch, instance)
    page.update_buttons()
    button = page.run_named["browser"]
    assert button.isEnabled() and "start it now" in button.toolTip()
    monkeypatch.setattr(page, "current", lambda: session(state="stopped"))  # (stopped: Resume)
    page.update_buttons()
    assert not page.run_named["browser"].isEnabled()
    # an older sandbox-ai runs it, which adds none while it runs: Restart with it (audit r5 S12; it was greyed)
    monkeypatch.setattr(page, "current", lambda: session(live=False))
    page.update_buttons()
    assert page.run_named["browser"].isEnabled() and "restart it with one" in page.run_named["browser"].toolTip()


def test_a_predefined_browser_is_one_click_then_shown(ui, sai, monkeypatch):
    """The session predefines it (sandbox-ai list's browser_preset: its --browser, the kind chosen before): the short
    question, then started and shown."""
    instance = session(record={"browser_preset": {"kind": "chromium", "control": "human", "from": "chosen"}})
    page = page_on(ui, sai, monkeypatch, instance)
    shown = opened_views(page, monkeypatch)
    sai.answers[("browser", "start")] = answer(STARTED)
    widgets.SHOWN.clear()
    page.open_browser()
    assert widgets.SHOWN and widgets.SHOWN[0][0] == "Browser" and "has no browser yet" in widgets.SHOWN[0][1]
    assert "(Chromium, for you only)" in widgets.SHOWN[0][1] and not DIALOGS
    assert ran(sai, "local", "browser", "start") == ("local", "browser", "start", "--control", "human", "--json",
                                                     "--", "api", "chromium")
    assert shown == [instance] and vnc_view.browser_record(instance)["vnc"] == STARTED["vnc"]


def test_none_predefined_asks_which_browser_opens_now_in_one_dialog(ui, sai, monkeypatch):
    """The user (2026-11-28): a session that predefines no browser asks which one opens now - one dialog, each kind
    with the line that tells it apart, and who drives it; no question before it. The kind chosen is the session's
    from then on (asked no more)."""
    instance = session()
    page = page_on(ui, sai, monkeypatch, instance)
    shown = opened_views(page, monkeypatch)
    sai.answers[("browser", "start")] = answer({**STARTED, "kind": "firefox"})

    def pick(dialog):
        assert dialog.windowTitle() == "Which browser opens now?"
        assert list(dialog.radio) == ["chromium", "firefox", "torbrowser"]
        assert not dialog.radio["torbrowser"].isEnabled() and "Only in a Tor start" in dialog.lines["torbrowser"].text()
        assert "the agent too" in dialog.lines["chromium"].text() and "the agent too" in dialog.lines["firefox"].text()
        dialog.choose_kind("firefox")
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(widgets, "exec_dropped", pick)
    widgets.SHOWN.clear()
    page.open_browser()
    assert not widgets.SHOWN, "one dialog, not a question before it"
    assert ran(sai, "local", "browser", "start")[-2:] == ("api", "firefox") and shown == [instance]
    assert browser_start.preset_of(sai, instance) == ("firefox", "human")


def test_behind_tor_the_lines_say_what_tor_means_for_them(ui, sai, monkeypatch, qapp):
    """In a Tor start Tor Browser comes first, chosen, the one that fits; yours by default, the agent's too when you
    choose so (said: 2026-11-29)."""
    dialog = browser_start.OptionsDialog(None, "api", tor=True, asking=True)
    assert all("Tor exit" in dialog.lines[key].text() for key in ("chromium", "firefox"))
    assert list(dialog.radio)[0] == "torbrowser" and dialog.chosen_kind() == "torbrowser"
    assert "Every user looks alike" in dialog.lines["torbrowser"].text()
    assert dialog.control.currentData() == "human" and "not inspected" not in dialog.note.text()
    assert dialog.control.model().item(dialog.control.findData("agent")).isEnabled()
    dialog.deleteLater()


def test_tor_browser_in_a_tor_session_is_asked_started_and_its_build_offered(ui, sai, monkeypatch):
    """The user (2026-11-28): Tor Browser among the browsers - in a Tor session the one dialog offers it first; a
    missing image offers its own build (sandbox-ai build torbrowser) in a terminal tab, then starts it."""
    instance = session(record={"vpn_type": "tor", "vpn_profile": "anon"})
    page = page_on(ui, sai, monkeypatch, instance)
    opened_views(page, monkeypatch)
    tabs = terminals(page, monkeypatch)
    sai.answers[("browser", "start")] = answer({"ok": False, "code": "image-missing", "build": ["build", "torbrowser"],
                                                "error": "The image of the browser (localhost/sandbox-ai-torbrowser:"
                                                         "latest) is not built on this host: sandbox-ai build "
                                                         "torbrowser"}, 1)
    page.open_browser()
    assert ran(sai, "local", "browser", "start")[-2:] == ("api", "torbrowser"), "chosen first in a Tor session"
    (argv, title, kw), = tabs
    assert argv[-2:] == ["build", "torbrowser"] and title == "sandbox-ai build torbrowser"
    sai.answers[("browser", "start")] = answer({**STARTED, "kind": "torbrowser", "tor": True})
    kw["ended"](0)
    assert ran(sai, "local", "browser", "start")[-2:] == ("api", "torbrowser")


def test_the_starts_own_browser_options_are_the_default(ui, sai, monkeypatch):
    """The Board added --browser firefox (its kind) after the run began: that is what one click starts."""
    instance = session()
    page = page_on(ui, sai, monkeypatch, instance)
    opened_views(page, monkeypatch)
    monkeypatch.setattr(sai, "session_start", lambda ident: ("claude", ["--browser", "firefox"], []))
    sai.answers[("browser", "start")] = answer({**STARTED, "kind": "firefox"})
    page.open_browser()
    assert ran(sai, "local", "browser", "start")[-2:] == ("api", "firefox") and not DIALOGS


def test_other_browser_asks_kind_and_who_drives_it(ui, sai, monkeypatch, qapp):
    instance = session()
    page = page_on(ui, sai, monkeypatch, instance)
    opened_views(page, monkeypatch)
    sai.answers[("browser", "start")] = answer({**STARTED, "control": "agent", "vnc": None})
    monkeypatch.setattr(sai, "session_start", lambda ident: ("claude", ["--browser", "chromium"], []))
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "other")

    def pick(dialog):
        # User (2026-11-29): 'warum kann nicht firefox oder tor-browser vom agent gesteuert werden??' - they can now
        # (WebDriver BiDi); Tor Browser driven by the agent is said, never greyed.
        dialog.choose_kind("firefox")
        assert dialog.control.model().item(dialog.control.findData("agent")).isEnabled()
        dialog.choose_kind("torbrowser")
        dialog.control.setCurrentIndex(dialog.control.findData("both"))
        assert dialog.control.currentData() == "both" and "not inspected" in dialog.note.text()
        dialog.choose_kind("chromium")
        dialog.control.setCurrentIndex(dialog.control.findData("agent"))
        assert "The agent drives it" in dialog.note.text()
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(widgets, "exec_dropped", pick)
    page.open_browser()
    assert ran(sai, "local", "browser", "start") == ("local", "browser", "start", "--control", "agent", "--json",
                                                     "--", "api", "chromium")


def test_a_missing_image_is_built_in_a_terminal_tab_then_started(ui, sai, monkeypatch):
    instance = session()
    page = page_on(ui, sai, monkeypatch, instance)
    opened_views(page, monkeypatch)
    tabs = terminals(page, monkeypatch)
    sai.answers[("browser", "start")] = answer({"ok": False, "code": "image-missing", "build": ["build", "browser"],
                                                "error": "The image of the browser (localhost/sandbox-ai-browser:"
                                                         "latest) is not built on this host (nothing is pulled at a "
                                                         "start): sandbox-ai build browser"}, 1)
    widgets.SHOWN.clear()
    page.open_browser()
    assert any("is not built on this machine yet" in text for _title, text, _ in widgets.SHOWN), widgets.SHOWN
    (argv, title, kw), = tabs
    assert argv[-2:] == ["build", "browser"] and title == "sandbox-ai build browser"
    sai.answers[("browser", "start")] = answer(STARTED)
    kw["ended"](0)  # built: started now
    assert sum(1 for asked in sai.asked if asked[1:3] == ("browser", "start")) == 2


def test_a_run_of_an_older_sandbox_ai_offers_restart_with_it(ui, sai, monkeypatch):
    """Its options have the browser (the Board added it), its run cannot take one while it runs: asked first, then the
    restart in a terminal tab (the session is started again with --browser, its conversation continues)."""
    instance = session(live=False)
    page = page_on(ui, sai, monkeypatch, instance)
    tabs = terminals(page, monkeypatch)
    monkeypatch.setattr(sai, "session_start", lambda ident: ("claude", ["--browser"], []))
    page.update_buttons()
    assert page.run_named["browser"].isEnabled()
    page.open_browser()
    assert ui.asked and ui.asked[-1][0] == "start-restart" and "started without it" in ui.asked[-1][1]
    assert ui.asked[-1][1].startswith("api needs a restart for --browser chromium: restart it now"), \
        "the one restart question (restart_question)"
    (argv, title, _kw), = tabs
    assert argv[-5:] == ["resume", "api", "--restart", "--browser", "chromium"]
    ui.asked.clear()
    ui.answer_yes = False
    page.open_browser()
    assert len(tabs) == 1, "declined: nothing restarted"


def test_a_refusal_of_the_live_command_offers_its_restart(ui, sai, monkeypatch):
    instance = session()
    page = page_on(ui, sai, monkeypatch, instance)
    tabs = terminals(page, monkeypatch)
    sai.answers[("browser", "start")] = answer({"ok": False, "code": "restart", "error": "api runs with Bubblewrap",
                                                "restart": ["resume", "api", "--restart", "--backend", "podman",
                                                            "--browser", "chromium"]}, 1)
    page.open_browser()
    assert ui.asked[-1][0] == "start-restart" and "Bubblewrap" in ui.asked[-1][1]
    assert tabs[0][0][-7:] == ["resume", "api", "--restart", "--backend", "podman", "--browser", "chromium"]


def test_another_error_says_what_failed(ui, sai, monkeypatch):
    page = page_on(ui, sai, monkeypatch, session())
    sai.answers[("browser", "start")] = answer({"ok": False, "code": "refused", "error": "port 9222 of the sandbox is "
                                                                                        "in use already"}, 1)
    widgets.SHOWN.clear()
    page.open_browser()
    assert any("Its browser did not start: port 9222" in text for _title, text, _ in widgets.SHOWN), widgets.SHOWN
    # (a warning: only those carry the box's own fixes - dead-end audit r2, A22)
    with open(browser_start.__file__, encoding="utf-8") as handle:
        source = handle.read()
    box = source[source.index('tr("Its browser did not start: {why}"'):][:300]
    assert "warning=True" in box and "unlock=lambda: self.run(*self.wanted, asked=True)" in box


def test_on_another_host_through_the_remote_path(ui, sai, monkeypatch):
    """A host's session: asked there (host_run with its name: `sandbox-ai hosts run` over SSH); its display is a socket
    on that host: the live view opens at once, through its forward (browser_forward.py; tests/test_browser_remote.py);
    before 2026-12-13 it said "only a browser of this machine is shown here"."""
    instance = session(host="ct1")
    page = page_on(ui, sai, monkeypatch, instance)
    shown = opened_views(page, monkeypatch)
    said = []
    monkeypatch.setattr(page, "status_message", said.append)
    sai.answers[("browser", "start")] = answer(STARTED)
    page.update_buttons()
    assert page.run_named["browser"].isEnabled()
    page.open_browser()
    assert ran(sai, "ct1", "browser", "start") == ("ct1", "browser", "start", "--control", "human", "--json",
                                                   "--", "api", "chromium"), "asked here, started there"
    assert [i.key for i in shown] == [instance.key] and any("has its browser now" in text for text in said), said


def test_the_operator_pane_offers_it_shows_progress_then_the_live_view(ui, sai, monkeypatch, qapp):
    instance = session()
    page = page_on(ui, sai, monkeypatch, instance)
    made = []

    class Panel(QtWidgets.QWidget):
        def __init__(self, title, path, control, tor=None, **_kw):
            super().__init__()
            made.append((title, path, control))

        def shutdown(self):
            pass
    monkeypatch.setattr(vnc_view, "BrowserPanel", Panel)
    owner = SimpleNamespace(instance=instance, sai=sai, main=SimpleNamespace(sandboxes=page))
    pane = OW.BrowserPane(owner)
    assert "has no browser yet" in pane.note.text()
    assert pane.start_now.isVisibleTo(pane) and pane.other.isVisibleTo(pane) and not pane.again.isVisibleTo(pane)
    progress = []
    real = pane.note.setText
    monkeypatch.setattr(pane.note, "setText", lambda text: progress.append(text) or real(text))
    sai.answers[("browser", "start")] = answer(STARTED)
    pane.start_now.click()
    assert progress and progress[0].startswith("Starting its browser")
    assert made == [("Browser: api", STARTED["vnc"], "human")] and pane.panel is not None
    assert not pane.start_now.isVisibleTo(pane)
    pane.close_pane()


def test_the_operator_pane_of_an_older_run_offers_restart_with_it(ui, sai, monkeypatch, qapp):
    instance = session(live=False)
    page = page_on(ui, sai, monkeypatch, instance)
    monkeypatch.setattr(sai, "session_start", lambda ident: ("claude", ["--browser"], []))
    tabs = terminals(page, monkeypatch)
    pane = OW.BrowserPane(SimpleNamespace(instance=instance, main=SimpleNamespace(sandboxes=page)))
    assert "started without it" in pane.note.text() and pane.restart.isVisibleTo(pane)
    assert not pane.start_now.isVisibleTo(pane)
    pane.restart.click()
    assert tabs and tabs[0][0][-5:] == ["resume", "api", "--restart", "--browser", "chromium"]


def test_the_terminal_tabs_menu_offers_it(ui, sai, monkeypatch):
    """A terminal tab's right click (MainWindow.tab_actions): Start its browser now for a running session without one,
    which goes the Browser button's way (asked, started, shown); Browser for one that has it."""
    instance = session()
    page = page_on(ui, sai, monkeypatch, instance)
    asked = []
    monkeypatch.setattr(page, "open_browser", lambda found: asked.append(found))
    tabs = SimpleNamespace(entry=lambda index: {"key": instance.key, "kind": "session", "state": "running"},
                           count=lambda: 1, find=lambda key: 0)
    me = SimpleNamespace(tabs=tabs, sandboxes=SimpleNamespace(instances={instance.key: instance}, open_browser=
                                                              page.open_browser, stoppable=True))

    def entries():
        return {key: (text, enabled, function) for key, text, enabled, function in
                ui.MainWindow.tab_actions(me, 0)}
    text, enabled, function = entries()["browser"]
    assert text == "Start its browser now" and enabled
    function()
    assert asked == [instance]
    instance.record["browser"] = {"kind": "chromium", "control": "human", "vnc": "/x.browser-vnc/vnc.sock"}
    assert entries()["browser"][0] == "Browser"
    instance.record = {"components_live": []}
    assert "browser" not in entries(), "an older run: nothing in this menu (the Sessions page's button says why)"


# == the user (2026-11-29): "You cannot choose the browser in Terminals yet - Firefox, Chromium, Tor Browser" =========

STOPPED = {"ok": True, "start": "api", "run": "claude-1", "stopped": True, "container": "x-service-browser",
           "message": "api: its browser was stopped"}


def running_browser(kind="chromium", control="human"):
    return session(record={"browser": {"kind": kind, "control": control, "vnc": STARTED["vnc"]},
                           "browser_preset": {"kind": kind, "control": control, "from": "chosen"}})


def test_other_browser_is_the_one_dialog_at_once_even_when_the_session_predefines_one(ui, sai, monkeypatch):
    """A terminal tab's Browser > Other browser…: the dialog which browser opens now (Chromium, Firefox, Tor Browser
    and who drives it) at once - the session's own preselected -, not the short question that only offers the default."""
    instance = session(record={"browser_preset": {"kind": "chromium", "control": "human", "from": "chosen"}})
    page = page_on(ui, sai, monkeypatch, instance)
    opened_views(page, monkeypatch)
    sai.answers[("browser", "start")] = answer({**STARTED, "kind": "firefox", "control": "both"})
    seen = []

    def pick(dialog):
        seen.append((dialog.windowTitle(), dialog.chosen_kind(), list(dialog.radio)))
        dialog.choose_kind("firefox")
        dialog.control.setCurrentIndex(dialog.control.findData("both"))
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(widgets, "exec_dropped", pick)
    widgets.SHOWN.clear()
    page.choose_browser(instance)
    assert not widgets.SHOWN, "no short question first"
    assert seen == [("Start the browser of api", "chromium", ["chromium", "firefox", "torbrowser"])]
    assert ran(sai, "local", "browser", "start")[2:] == ("start", "--control", "both", "--json", "--", "api", "firefox")


def test_other_browser_of_a_running_one_replaces_it_stop_then_start(ui, sai, monkeypatch):
    instance = running_browser("chromium")
    page = page_on(ui, sai, monkeypatch, instance)
    closed, shown = [], opened_views(page, monkeypatch)
    page.browser_closer = closed.append
    sai.answers[("browser", "stop")] = answer(STOPPED)
    sai.answers[("browser", "start")] = answer({**STARTED, "kind": "firefox"})
    seen = []

    def pick(dialog):
        seen.append((dialog.windowTitle(), dialog.chosen_kind(), dialog.findChild(QtWidgets.QLabel).text()))
        dialog.choose_kind("firefox")
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(widgets, "exec_dropped", pick)
    page.choose_browser(instance)
    assert seen[0][0] == "Another browser for api" and seen[0][1] == "chromium" and "replaces the Chromium" in seen[0][2]
    order = [asked[1:3] for asked in sai.asked if asked[1] == "browser"]
    assert order == [("browser", "stop"), ("browser", "start")], "the old one ends, then the new one starts"
    assert closed == [instance], "its tab closed"
    assert shown == [instance] and vnc_view.browser_record(instance)["kind"] == "firefox"


def test_stop_its_browser_is_asked_first_and_its_tab_closes(ui, sai, monkeypatch):
    instance = running_browser()
    page = page_on(ui, sai, monkeypatch, instance)
    closed = []
    page.browser_closer = closed.append
    sai.answers[("browser", "stop")] = answer(STOPPED)
    ui.answer_yes = False
    page.stop_browser(instance)
    assert ran(sai, "local", "browser", "stop") is None and ui.asked[-1][0] == "browser-stop"
    ui.answer_yes = True
    page.stop_browser(instance)
    assert ran(sai, "local", "browser", "stop") == ("local", "browser", "stop", "--json", "--", "api")
    assert closed == [instance] and vnc_view.browser_record(instance) is None
    inform_texts = []
    monkeypatch.setattr(ui, "inform", lambda parent, title, text: inform_texts.append(text))
    page.stop_browser(instance)
    assert inform_texts == ["It has no browser now."]


def test_browser_entries_of_a_session_say_what_can_be_done_and_why_not(ui, sai, monkeypatch):
    """Open, Reconnect, Other browser…, Stop: the one list of a terminal tab, of a part's right click and of the Board's
    browser part - each greyed with why."""
    page = page_on(ui, sai, monkeypatch, session())
    none = {text: (enabled, why) for text, enabled, why, _ in page.browser_entries(session())}
    assert list(none) == ["Start its browser…", "Reconnect", "Other browser…", "Stop its browser"]
    assert none["Start its browser…"][0] and none["Other browser…"][0], "it can be started: the dialog chooses which"
    assert not none["Stop its browser"][0] and none["Stop its browser"][1] == "It has no browser now."
    assert not none["Reconnect"][0]
    has = {text: (enabled, why) for text, enabled, why, _ in page.browser_entries(running_browser())}
    assert list(has)[0] == "Open its browser" and has["Stop its browser"] == (True, None)
    assert has["Other browser…"] == (True, None) and has["Reconnect"] == (True, None)
    paused = running_browser()
    paused.state = "paused"
    entries = {text: (enabled, why) for text, enabled, why, _ in page.browser_entries(paused)}
    assert not entries["Stop its browser"][0] and not entries["Reconnect"][0]
    assert all(not enabled for text, enabled, why, _ in page.browser_entries(None))


def test_the_tab_menu_s_browser_entries_of_an_older_run_or_a_stopped_session_have_a_way_on(ui, sai, monkeypatch):
    """Dead-end round R16: a terminal tab's Browser ▸ of a running session that cannot take a browser while it runs
    (an older sandbox-ai) greyed "Start its browser…" ("start it with --browser") and "Other browser…" (its words named
    a Restart with it the menu does not have); of a stopped one "Start its browser…" was greyed the same. Now: the
    running one's both offer the restart with it (asked once, in a terminal tab); the stopped one's resumes it
    first (the Sessions page's own Resume), then its browser."""
    instance = session(live=False)
    page = page_on(ui, sai, monkeypatch, instance)
    tabs = terminals(page, monkeypatch)
    monkeypatch.setattr(sai, "session_start", lambda ident: ("claude", [], []))  # (no --browser in its options)
    entries = {text: (enabled, why, callback) for text, enabled, why, callback in page.browser_entries(instance)}
    enabled, why, callback = entries["Start its browser…"]
    assert enabled, why
    callback()
    assert ui.asked and ui.asked[-1][0] == "start-restart", ui.asked
    assert tabs and tabs[-1][0][-5:] == ["resume", "api", "--restart", "--browser", "chromium"]
    enabled, why, callback = entries["Other browser…"]
    fix = widgets.entry_fix(page, "Other browser…", why, callback) if not enabled else callback
    assert fix is not None, "greyed with nothing to press: " + str(why)
    ui.asked.clear()
    fix()
    assert ui.asked and ui.asked[-1][0] == "start-restart", ui.asked
    stopped = session(state="stopped")
    entries = {text: (enabled, why, callback) for text, enabled, why, callback in page.browser_entries(stopped)}
    enabled, why, callback = entries["Start its browser…"]
    assert enabled or widgets.entry_fix(page, "Start its browser…", why, callback) is not None, \
        "greyed with nothing to press: " + str(why)
