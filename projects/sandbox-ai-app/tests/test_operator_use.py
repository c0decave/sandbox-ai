"""The operator window as the place to be for a running sandbox (review 2026-11-26, reviewer 1: superior use): the
common jobs at least as fast there as in the main window, and by keyboard alone - the agent's terminal takes the
keys at once, the panes cycle with Ctrl+Tab, its questions are one key away and the focus goes back afterwards, a new
question is shown without hiding a pane or taking the keys, what was refused is listed with Allow, the logs and the
run's state (Pause, Resume, Stop) are there, an ended terminal is attached again, the layout and the folded sections
come back as they were left, its dialogs open over it, and only its own notifications are said in it."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6 import QtCore, QtGui  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import chromium, operator_window as OW, terminal, widgets  # noqa: E402

from test_projects import env, window  # noqa: E402,F401 - shared fixtures
from test_operator_window import ops, question, running, settle  # noqa: E402,F401

Qt = QtCore.Qt
CTRL, SHIFT = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.ShiftModifier


class FakeView(QtWidgets.QPlainTextEdit):
    """A terminal of the tests: takes the keyboard as the real one does; exits when told."""
    exited = QtCore.Signal(int)
    made = []

    def __init__(self, argv, parent):
        super().__init__(parent)
        self.argv = list(argv)
        self.typed = []
        FakeView.made.append(self)

    def paste_line(self, text):
        self.typed.append(text)

    def focus_terminal(self):
        self.setFocus()

    def close_terminal(self):
        pass


@pytest.fixture
def terms(monkeypatch):
    monkeypatch.setattr(terminal, "available", lambda web=None: (True, ""))
    monkeypatch.setattr(chromium, "check", lambda **kw: chromium.Probe(True, True, "ok", ""))
    monkeypatch.setattr(OW.TerminalPane, "make_view", staticmethod(lambda argv, parent: FakeView(argv, parent)))
    FakeView.made = []
    return FakeView


def opened(ops, qapp, wait, instance=None, **record):  # noqa: F811
    operator = ops.open_operator(instance or running(ops, **record))
    settle(qapp, wait, operator)
    qapp.processEvents()
    return operator


def quiet(ops, wait, monkeypatch):
    """The Sessions page read once and then left alone: the starts a test lists there stay listed."""
    assert wait(lambda: getattr(ops.sandboxes, "loaded", False), 30), "the Sessions page's first read"
    monkeypatch.setattr(ops.sandboxes, "refresh_soon", lambda *a, **k: None)
    ops.sandboxes.timer.stop()


def lead_view(operator):
    pane = operator.panes["agent:lead"].widget()
    return pane.terminal.view


def focused_pane(qapp, operator):
    return operator.pane_of(qapp.focusWidget())


def shown(dock):
    return dock.isVisible() and not dock.visibleRegion().isEmpty()


def test_at_first_the_agents_terminal_takes_the_keys(ops, qapp, wait, terms):
    operator = opened(ops, qapp, wait)
    assert wait(lambda: lead_view(operator) is not None, 10)
    assert wait(lambda: qapp.focusWidget() is lead_view(operator), 5), qapp.focusWidget()


def test_ctrl_tab_goes_from_pane_to_pane(ops, qapp, wait, terms):
    operator = opened(ops, qapp, wait)
    assert wait(lambda: qapp.focusWidget() is lead_view(operator), 10)
    assert wait(lambda: operator.panes["shell"].widget().view is not None, 10)
    QTest.keyClick(qapp.focusWidget(), Qt.Key.Key_Tab, CTRL)
    assert focused_pane(qapp, operator) == "shell"
    assert qapp.focusWidget() is operator.panes["shell"].widget().view
    QTest.keyClick(qapp.focusWidget(), Qt.Key.Key_Tab, CTRL)
    assert focused_pane(qapp, operator) == "agent:lead", "round again"
    QTest.keyClick(qapp.focusWidget(), Qt.Key.Key_Backtab, CTRL | SHIFT)
    assert focused_pane(qapp, operator) == "shell", "and back"
    files = operator.open_pane("files", raise_it=False)  # (tabbed behind another pane: raised when gone to)
    qapp.processEvents()
    for _ in range(3):
        QTest.keyClick(qapp.focusWidget(), Qt.Key.Key_Tab, CTRL)
        if focused_pane(qapp, operator) == "files":
            break
    assert focused_pane(qapp, operator) == "files" and shown(files)
    assert wait(lambda: not files.widget().page.roots_reading, 20)
    shell = operator.panes["shell"]  # (floated: a window of its own - the keys work there too)
    shell.setFloating(True)
    shell.show()
    operator.focus_pane("shell")
    assert wait(lambda: qapp.activeWindow() is shell and focused_pane(qapp, operator) == "shell", 5)
    QTest.keyClick(qapp.focusWidget(), Qt.Key.Key_Tab, CTRL)
    assert wait(lambda: focused_pane(qapp, operator) == "files" and qapp.activeWindow() is operator, 5)


def test_its_questions_are_one_key_away_and_the_keys_go_back_to_the_agent(ops, qapp, wait, terms, monkeypatch):
    instance = running(ops)
    page = ops.approvals
    page.show_open([("local", "claude-abc", {"workspace": "/srv/web"}, question("q1"))])
    monkeypatch.setattr(page, "answer_rules", lambda entry: {"allow": None, "deny": None, "block": None}
                        if entry else {"allow": "x", "deny": "x", "block": "x"})
    monkeypatch.setattr(page, "scope_refused", lambda entry, scope: None)
    answered = []

    def answer(decision, scope=None, entry=None, **kw):
        answered.append((decision, scope, entry[1]["id"]))
        page.show_open([])
    monkeypatch.setattr(page, "answer", answer)
    operator = opened(ops, qapp, wait, instance)
    assert wait(lambda: qapp.focusWidget() is lead_view(operator), 10)
    assert operator.question_key == OW.question_keys()
    QTest.keySequence(qapp.focusWidget(), QtGui.QKeySequence(OW.question_keys()))
    pane = operator.panes["approvals"]
    assert shown(pane) and qapp.focusWidget() is pane.widget().table, "the list of its questions has the keys"
    # (Return in the list - chosen by the questions' key: its main button, Allow for this run on a connection)
    QTest.keyClick(qapp.focusWidget(), Qt.Key.Key_Return)
    assert answered == [("allow", "run", "q1")]
    assert wait(lambda: qapp.focusWidget() is lead_view(operator), 5), "the last one answered: back to the agent"
    page.show_open([("local", "claude-abc", {"workspace": "/srv/web"}, question("q2"))])
    operator.questions_changed(1, [("claude-abc", question("q2"))])
    operator.questions_label.click()  # (the strip's "1 question")
    assert qapp.focusWidget() is pane.widget().table, "the strip's button also gives the list the keys"


def test_a_new_question_is_shown_without_hiding_a_pane_or_taking_the_keys(ops, qapp, wait, terms):
    instance = running(ops)
    operator = opened(ops, qapp, wait, instance)
    assert wait(lambda: qapp.focusWidget() is lead_view(operator), 10)
    before = {ident: shown(dock) for ident, dock in operator.panes.items()}
    ops.approvals.show_open([("local", "claude-abc", {"workspace": "/srv/web"}, question("q1"))])
    operator.questions_changed(1, [("claude-abc", question("q1"))])
    qapp.processEvents()
    pane = operator.panes.get("approvals")
    assert pane is not None and shown(pane), "the question is in sight"
    assert {ident: shown(operator.panes[ident]) for ident in before} == before, "no pane hidden by it"
    assert qapp.focusWidget() is lead_view(operator), "the keys stay where they were"
    assert operator.questions_label.text() == "1 question" and "1 question of" in pane.widget().summary.text()


def test_what_it_refused_is_listed_with_allow(ops, qapp, wait, monkeypatch):
    quiet(ops, wait, monkeypatch)
    instance = running(ops)
    ops.approvals.last_runs = {"claude-abc": {"run": "claude-abc", "directory": "/run/x"},
                               "codex-zzz": {"run": "codex-zzz", "directory": "/run/y"}}
    read = []
    approvals = ops.sai.module("approvals")
    monkeypatch.setattr(approvals, "blocked", lambda record, runs: read.append(record["run"]) or [
        {"time": "2026-11-25T10:00:00Z", "run": record["run"], "kind": "network", "what": "evil.example:443",
         "count": 1, "target": {"host": "evil.example"}, "actions": ["allow-run"], "why": "not allowed"}])
    operator = opened(ops, qapp, wait, instance)
    assert any(b.text() == "What it refused" for b in operator.sections["network"].findChildren(QtWidgets.QPushButton))
    blocked = operator.open_pane("blocked").widget()
    assert wait(lambda: blocked.section.table.rowCount() == 1, 10)
    assert read and set(read) == {"claude-abc"}, "only this sandbox's refusals are read"
    assert blocked.section.allow_run.text() == "Allow for this run"


def test_its_logs_are_there(ops, qapp, wait, monkeypatch):
    from sandbox_ai_app import run_logs
    operator = opened(ops, qapp, wait)
    opened_logs = []
    monkeypatch.setattr(run_logs, "open_viewer", lambda parent, sai, instance, which, **kw: opened_logs.append(
        (parent, instance.name, which)))
    menu = operator.logs_menu()
    texts = [a.text() for a in menu.actions() if not a.isSeparator()]
    assert "Supervisor log" in texts and "MCP calls" in texts and "Connection log" in texts, texts
    next(a for a in menu.actions() if a.text() == "Supervisor log").trigger()
    assert opened_logs == [(operator, "web", "supervisor")], "its viewer, over this window"
    connections = next(a for a in menu.actions() if a.text() == "Connection log")
    connections.trigger()
    assert "connections" in operator.panes, "the connection log is its pane"
    menu.deleteLater()


def test_a_paused_or_stopped_sandbox_says_so_and_offers_resume(ops, qapp, wait, monkeypatch, terms):
    instance = running(ops)
    operator = opened(ops, qapp, wait, instance)
    assert not operator.resume_button.isVisibleTo(operator), "nothing to resume while it runs"
    clicked = []
    monkeypatch.setattr(operator, "act", lambda kind, key: clicked.append((kind, key)) or True)
    for state, said in (("paused", "paused"), ("stopped", "stopped")):
        instance.state = state
        operator.first_follow = True
        operator.follow({instance.key: instance})
        assert said in operator.windowTitle() and said in operator.heading.text()
        assert operator.resume_button.isVisibleTo(operator) and operator.resume_button.isEnabled()
        assert not operator.cut_button.isEnabled() or state == "paused"
        operator.resume_button.click()
        assert clicked[-1] == ("session", "resume")
    texts = [b.text() for b in operator.sections["evidence"].findChildren(QtWidgets.QPushButton)]
    assert {"Pause", "Resume", "Stop…"} <= set(texts), texts


def test_a_terminal_whose_command_ended_is_attached_again(ops, qapp, wait, terms):
    operator = opened(ops, qapp, wait)
    assert wait(lambda: lead_view(operator) is not None, 10)
    pane = operator.panes["agent:lead"].widget().terminal
    first = pane.view
    first.exited.emit(0)
    qapp.processEvents()
    assert pane.again_button.isVisibleTo(pane) and "ended" in pane.note.text()
    pane.again_button.click()
    assert wait(lambda: pane.view is not None and pane.view is not first, 10)
    assert pane.view.argv == first.argv and not pane.again_button.isVisibleTo(pane)


def test_the_team_layout_and_the_folded_sections_come_back_as_they_were(ops, qapp, wait, terms):
    instance = running(ops, companions=["codex"])
    operator = opened(ops, qapp, wait, instance)
    operator.apply_layout("team")
    operator.sections["resources"].header.setChecked(True)
    operator.sections["agents"].header.setChecked(False)
    qapp.processEvents()
    operator.close()
    qapp.processEvents()
    again = opened(ops, qapp, wait, instance)
    assert set(again.panes) == {"agent:lead", "agent:companion:codex"}, "every agent's pane again"
    assert again.sections["resources"].header.isChecked() and not again.sections["agents"].header.isChecked()
    assert again.sections["network"].header.isChecked(), "the others as they were"


def test_its_dialogs_open_over_it(ops, qapp, wait, monkeypatch):
    quiet(ops, wait, monkeypatch)
    operator = opened(ops, qapp, wait)
    anchors = []
    page = ops.sandboxes
    monkeypatch.setattr(page, "limits", lambda: anchors.append(widgets.anchor_of(QtWidgets.QDialog(page))))
    page.run_named["limits"].clicked.disconnect()
    page.run_named["limits"].clicked.connect(lambda _=False: page.limits())
    page.run_named["limits"].setEnabled(True)
    monkeypatch.setattr(page, "update_buttons", lambda *a, **k: None)
    assert operator.act("run", "limits")
    assert anchors == [operator], "placed over the window it was asked in, not over the main window"
    assert widgets.anchor_of(QtWidgets.QDialog(page)) is not operator, "and only while it was asked there"


def test_the_resource_menus_open_at_their_button(ops, qapp, wait, monkeypatch):
    quiet(ops, wait, monkeypatch)
    operator = opened(ops, qapp, wait)
    where = []
    monkeypatch.setattr(widgets, "exec_dropped", lambda menu, point=None: where.append(point))
    button = operator.add_button
    operator.run_group_menu(0)
    assert where == [button.mapToGlobal(button.rect().bottomLeft())]


def test_only_its_own_notifications_are_said_in_it(ops, qapp, wait):
    operator = opened(ops, qapp, wait)
    OW.forward("Session web2 ended", "web2 stopped.")
    OW.forward("The website", "website.example answered")
    assert operator.statusBar().currentMessage() == "", "another sandbox's name that begins with its name"
    OW.forward("sandbox-ai asks: claude-abc", "example.org:443")
    assert "claude-abc" in operator.statusBar().currentMessage(), "its run's id is its own"
    OW.forward("Session web ended.", "Resume starts it again.")
    assert "Session web ended" in operator.statusBar().currentMessage()


def test_its_shell_is_with_its_files_and_f1_shows_its_help(ops, qapp, wait, monkeypatch):
    operator = opened(ops, qapp, wait)
    texts = [b.text() for b in operator.sections["files"].findChildren(QtWidgets.QPushButton)]
    assert "Shell" in texts, texts
    shown_help = []
    monkeypatch.setattr(ops, "show_help", lambda section=None: shown_help.append(section))
    operator.setFocus()
    QTest.keyClick(operator, Qt.Key.Key_F1)
    assert shown_help == ["app-operator"]


def test_it_opens_large_on_a_large_screen(ops, qapp, wait, monkeypatch):
    monkeypatch.setattr(widgets, "screen_area", lambda _w: QtCore.QRect(0, 0, 3840, 2100), raising=False)
    operator = opened(ops, qapp, wait)
    assert operator.width() >= 3000 and operator.height() >= 1700, operator.size()
    monkeypatch.setattr(widgets, "screen_area", lambda _w: QtCore.QRect(0, 0, 1366, 728), raising=False)
    other = opened(ops, qapp, wait, running(ops, "api", run="codex-1", agent="codex"))
    assert other.width() <= 1366 and other.height() <= 728, other.size()


def test_the_layout_menu_lists_every_pane_to_bring_one_back(ops, qapp, wait):
    operator = opened(ops, qapp, wait)
    operator.close_pane("shell")
    qapp.processEvents()
    operator.fill_layout_menu()
    panes = {a.objectName(): a for a in operator.layout_menu.actions() if a.objectName().startswith("pane-")}
    assert {"pane-agent:lead", "pane-shell", "pane-files", "pane-network", "pane-blocked", "pane-approvals",
            "pane-browser", "pane-connections", "pane-monitor"} <= set(panes), sorted(panes)
    assert panes["pane-agent:lead"].isChecked() and not panes["pane-shell"].isChecked()
    panes["pane-shell"].trigger()
    assert "shell" in operator.panes, "brought back"
    key = QtGui.QKeySequence(OW.question_keys()).toString(QtGui.QKeySequence.SequenceFormat.NativeText)
    assert panes["pane-approvals"].text().endswith("\t" + key), "its key said beside it"
    assert panes["pane-agent:lead"].text().startswith("claude (lead)")


@pytest.mark.parametrize("language", ["en", "de", "pl", "fi"])
def test_nothing_is_cut_on_a_laptop_in_either_language(ops, qapp, wait, monkeypatch, language):
    """Every layout of the operator window, running and paused, in each language (Finnish's words the longest): no
    text, list entry or table header cut (test_l10n_layout), and it fits a laptop's screen."""
    from sandbox_ai_app import i18n
    from test_layout import clipped, settle as laid_out
    from test_l10n_layout import cut_entries, cut_headers
    monkeypatch.setattr(widgets, "screen_area", lambda _w: QtCore.QRect(0, 0, 1366, 728), raising=False)
    i18n.set_language(language)
    try:
        instance = running(ops, companions=["codex"])
        operator = opened(ops, qapp, wait, instance)
        for section in operator.sections.values():
            section.header.setChecked(True)
        for state in ("running", "paused"):
            instance.state = state
            operator.first_follow = True
            operator.follow({instance.key: instance})
            for key, _title in OW.LAYOUTS:
                operator.apply_layout(key)
                laid_out(qapp)
                found = clipped(operator) + cut_entries(operator) + cut_headers(operator)
                assert not found, (state, key, found)
                need = operator.minimumSizeHint()
                assert need.width() <= 1366 and need.height() <= 728, (state, key, need)
    finally:
        i18n.set_language("en")


def test_a_sandbox_that_ended_greys_what_needs_it_running(ops, qapp, wait, terms, monkeypatch):
    quiet(ops, wait, monkeypatch)
    instance = running(ops)
    operator = opened(ops, qapp, wait, instance)
    assert operator.cut_button.isEnabled() and operator.add_agent_button.isEnabled()
    operator.follow({})  # (this machine's list no longer has it)
    qapp.processEvents()
    assert "no longer runs" in operator.heading.text() and "ended" in operator.windowTitle()
    for button in (operator.cut_button, operator.add_agent_button, operator.broadcast_button):
        assert not button.isEnabled() and button.toolTip(), button.text()
    lead = operator.panes["agent:lead"].widget()
    assert not lead.task.isEnabled() and "does not run" in lead.task.toolTip()
    assert not operator.resume_button.isVisibleTo(operator), "a run without a kept start: nothing to resume"
    operator.follow({})
    assert operator.heading.text().count("no longer runs") == 1


def test_a_failed_read_of_what_runs_is_no_end(ops, qapp, wait, monkeypatch):
    quiet(ops, wait, monkeypatch)
    operator = opened(ops, qapp, wait)
    ops.sandboxes.apply(None, OSError("podman did not answer"))
    qapp.processEvents()
    assert "no longer runs" not in operator.heading.text() and operator.cut_button.isEnabled()


def test_a_sandbox_of_another_host_is_followed_too(ops, qapp, wait, monkeypatch):
    quiet(ops, wait, monkeypatch)
    from sandbox_ai_app import backend
    instance = running(ops, "api", run="codex-1", host="lab", agent="codex")
    operator = opened(ops, qapp, wait, instance)
    page = ops.sandboxes
    paused = backend.Instance("session", instance.key, "api", run="codex-1", state="paused", agent="codex",
                              session="api", host="lab", record=dict(instance.record), project="/srv/web")
    page.remote_problems = {"lab": "ssh: timed out"}
    page.instances = {}
    page.fleet_changed.emit({})
    assert "paused" not in operator.windowTitle() and "no longer" not in operator.heading.text(), \
        "a host that did not answer says nothing of it"
    page.remote_problems = {}
    page.remote = {"lab": [paused]}
    page.instances = {paused.key: paused}
    page.fleet_changed.emit({})
    assert "paused" in operator.windowTitle() and operator.resume_button.isVisibleTo(operator)
    page.remote = {"lab": []}
    page.instances = {}
    instance.state = "running"
    operator.instance = instance
    page.fleet_changed.emit({})
    assert "no longer runs" in operator.heading.text(), "its host answered without it: it ended"


def test_a_closed_approvals_pane_is_not_pushed_in_again(ops, qapp, wait, terms):
    """User 2026-11-28 ("verrutscht das Fenster immer"): the Approvals pane comes in by itself at the first question
    (below the others) and stays, also when none waits; closed by the human, a new question does not push it in
    again and move the panes - the strip's count and the status line say it, its key brings the pane back."""
    instance = running(ops)
    operator = opened(ops, qapp, wait, instance)
    strip = lambda: [b.geometry() for b in (operator.why_button, operator.questions_label,  # noqa: E731
                                             operator.layout_button)]
    before = strip()
    ops.approvals.show_open([("local", "claude-abc", {"workspace": "/srv/web"}, question("q1"))])
    operator.questions_changed(1, [("claude-abc", question("q1"))])
    qapp.processEvents()
    pane = operator.panes.get("approvals")
    assert pane is not None and shown(pane), "the first question brings its pane"
    assert strip() == before, "the strip's count moved its buttons"
    ops.approvals.show_open([])
    operator.questions_changed(0, [])
    qapp.processEvents()
    assert operator.panes.get("approvals") is pane and shown(pane), "it stays while none waits"
    assert "No question of this sandbox waits." in pane.widget().summary.text()
    operator.close_pane("approvals")
    qapp.processEvents()
    places = {ident: dock.geometry() for ident, dock in operator.panes.items()}
    ops.approvals.show_open([("local", "claude-abc", {"workspace": "/srv/web"}, question("q2"))])
    operator.questions_changed(1, [("claude-abc", question("q2"))])
    qapp.processEvents()
    assert "approvals" not in operator.panes, "pushed in again after the human closed it"
    assert {ident: dock.geometry() for ident, dock in operator.panes.items()} == places, "a pane moved"
    assert "a new question" in operator.statusBar().currentMessage()
    assert operator.questions_label.text() == "1 question"
