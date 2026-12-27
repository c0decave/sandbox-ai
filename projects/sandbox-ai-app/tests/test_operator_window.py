"""Operator mode (user 2026-11-24): one window for one sandbox - its title and header strip, its panes of every kind,
the layout kept per sandbox and the ready layouts, its open questions answered with the Approvals page's keys, a
host whose sandbox-ai is too old greyed with "update it", an agent added live only when the image holds it (else the
restart with the team image), and the ways to it (Sessions, a terminal tab, the Board, the tray, --operator)."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6 import QtCore  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import backend, operator_agents as OA, operator_window as OW, terminal, widgets  # noqa: E402

from test_projects import env, window  # noqa: E402,F401 - shared fixtures

Qt = QtCore.Qt


def running(window, name="web", run="claude-abc", host="local", agent="claude", **record):  # noqa: F811
    record = {"mode": "medium", "mode_started": "medium", "workspace": "/srv/web", **record}
    instance = backend.Instance("session", f"{host}:{name}", name, run=run, state="running", agent=agent,
                                session=name, host=host, record=record, project="/srv/web")
    window.sandboxes.instances[instance.key] = instance
    window.sandboxes.show_instances()
    return instance


@pytest.fixture
def ops(window, monkeypatch, qapp, wait):  # noqa: F811
    """The window with sandbox-ai's commands answered here: every live-agents command unknown (an older sandbox-ai),
    `top --json` with no run; what was asked recorded in window.asked."""
    asked = []

    def host_run(host, *args, timeout=120, input=None):
        asked.append((host, list(args), input))
        if args[:1] == ("top",):
            return 0, json.dumps({"runs": []}), ""
        return 2, "", f"sandbox-ai: error: argument COMMAND: invalid choice: '{args[0]}'"
    monkeypatch.setattr(window.sai, "host_run", host_run)
    window.asked = asked
    # The Sessions page read once, then still: its own reads of this machine (where none of the tests' sandboxes runs)
    # take them away - an operator window then shows its sandbox as ended.
    assert wait(lambda: getattr(window.sandboxes, "loaded", False), 30), "the Sessions page's first read"
    monkeypatch.setattr(window.sandboxes, "refresh_soon", lambda *a, **k: None)
    window.sandboxes.timer.stop()
    yield window
    for found in OW.windows():
        found.close()
    qapp.processEvents()


def settle(qapp, wait, operator):
    assert wait(lambda: not operator.agents_reading, 10)
    qapp.processEvents()


def test_one_window_per_sandbox_titled_with_name_host_agent_and_mode(ops, qapp, wait):
    one, two = running(ops), running(ops, "api", run="codex-1", agent="codex")
    first = ops.open_operator(one)
    assert isinstance(first, OW.OperatorWindow) and first.isVisible()
    title = first.windowTitle()
    for part in ("web", "this machine", "claude", "medium"):
        assert part in title, title
    assert ops.open_operator(one) is first, "one window per sandbox: shown again"
    second = ops.open_operator(two)
    assert second is not first and "api" in second.windowTitle()
    for button in (first.cut_button, first.stop_button, first.mode_button):
        assert button.isVisibleTo(first), "the header strip with the kill switch is always there"
    qapp.processEvents()
    area = first.screen().availableGeometry()
    assert area.contains(first.geometry()), "sized to its screen (the rule of every extra window)"
    middle = first.geometry().center()
    assert abs(middle.x() - area.center().x()) <= area.width() // 4 and \
        abs(middle.y() - area.center().y()) <= area.height() // 4, "and placed by the rule"
    settle(qapp, wait, first)
    settle(qapp, wait, second)


def test_closing_the_window_never_stops_the_sandbox(ops, qapp, wait, monkeypatch):
    stopped = []
    monkeypatch.setattr(ops.sandboxes, "stop", lambda *a, **k: stopped.append(a))
    monkeypatch.setattr(ops.sandboxes, "session", lambda *a, **k: stopped.append(a))
    operator = ops.open_operator(running(ops))
    settle(qapp, wait, operator)
    operator.close()
    qapp.processEvents()
    assert stopped == [] and OW.windows() == []
    # (session parts is a read: what runs for it, for the header's line)
    assert not any(words[:1] == ["stop"] or words[:1] == ["session"] and words[1:2] != ["parts"]
                   for _host, words, _ in ops.asked)


@pytest.mark.parametrize("ident, kind", [("agent:lead", OW.AgentPane), ("shell", OW.TerminalPane),
                                         ("browser", OW.BrowserPane), ("files", OW.FilesPane),
                                         ("network", OW.NetworkPane), ("approvals", OW.ApprovalsPane),
                                         ("connections", OW.ConnectionsPane), ("monitor", OW.MonitorPane)])
def test_every_kind_of_pane_opens(ops, qapp, wait, ident, kind):
    operator = ops.open_operator(running(ops))
    settle(qapp, wait, operator)
    dock = operator.open_pane(ident)
    assert dock is not None and isinstance(dock.widget(), kind), ident
    assert dock.isVisible() and operator.panes[ident] is dock
    assert dock.features() & QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetFloatable, "it can be floated"
    if kind in (OW.TerminalPane, OW.AgentPane):  # (no QtWebEngine in this test: why, and a terminal window)
        pane = dock.widget() if kind is OW.TerminalPane else dock.widget().terminal
        assert pane.window_button.isVisibleTo(dock.widget()) and "not in this test" in pane.note.text()
    if kind is OW.BrowserPane:
        assert "--browser" in dock.widget().note.text(), "no browser of its own: said"
    dock.close()
    qapp.processEvents()
    assert ident not in operator.panes
    assert wait(lambda: not getattr(dock.widget() if OW.alive(dock) else None, "reading", False), 5)


def test_the_file_manager_shows_this_sandboxs_folders_only(ops, qapp, wait, tmp_path):
    mine, other = tmp_path / "mine", tmp_path / "other"
    mine.mkdir()
    other.mkdir()
    operator = ops.open_operator(running(ops, workspace=str(mine)))
    settle(qapp, wait, operator)
    files = operator.open_pane("files").widget().page
    left = files.left
    left.sandbox_roots = [("run", "web", str(mine)), ("run", "elsewhere", str(other))]
    left.roots.blockSignals(True)
    left.fill()
    left.roots.blockSignals(False)
    listed = [left.roots.itemData(i) for i in range(left.roots.count()) if left.roots.itemData(i)]
    assert str(mine) in listed and str(other) not in listed, listed
    assert not any(str(d).startswith(("ssh://", "host:")) for d in listed), "no host or remote system there"
    assert not files.host_row.isVisibleTo(files)
    assert str(other) in files.sandbox_folders(), "another sandbox's files still count as an agent's"
    assert wait(lambda: not files.roots_reading, 20)


def test_the_layout_is_kept_per_sandbox_and_the_ready_layouts(ops, qapp, wait):
    instance = running(ops, companions=["codex"])
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    assert set(operator.panes) == {"agent:lead", "shell"}, "Agent + Shell at first"
    wanted = {"agent-shell": {"agent:lead", "shell"}, "agent-browser": {"agent:lead", "browser"},
              "analysis": {"agent:lead", "files", "network"},
              "team": {"agent:lead", "agent:companion:codex"}}
    for key, panes in wanted.items():
        operator.apply_layout(key)
        qapp.processEvents()
        assert set(operator.panes) == panes, key
        assert all(dock.isVisible() for dock in operator.panes.values()), key
    operator.apply_layout("analysis")
    qapp.processEvents()
    operator.close()
    qapp.processEvents()
    kept = ops.state.section(OW.STATE_KEY)[instance.key]
    assert set(kept["panes"]) == {"agent:lead", "files", "network"} and kept["state"] and kept["geometry"]
    again = ops.open_operator(instance)
    settle(qapp, wait, again)
    assert again is not operator and set(again.panes) == {"agent:lead", "files", "network"}
    other = ops.open_operator(running(ops, "api", run="codex-1", agent="codex"))
    settle(qapp, wait, other)
    assert set(other.panes) == {"agent:lead", "shell"}, "another sandbox has its own layout"


def test_the_left_bar_folds_away_whole_and_comes_back_kept_per_sandbox(ops, qapp, wait):
    """User 2026-11-27: the left bar with its sections can be folded away whole - by its button in the header (always
    shown, so it comes back), its key and the Layout menu; the panes take its room; kept for this sandbox."""
    instance = running(ops)
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    assert operator.bar.isVisibleTo(operator) and operator.bar_button.isChecked()
    assert OW.key_text(OW.bar_keys()) in operator.bar_button.toolTip() and operator.bar_button.accessibleName()
    assert OW.bar_keys("linux") == "Alt+B" and OW.bar_keys("darwin") == "Meta+B", "not Ctrl+B: tmux's own key"
    operator.bar_button.click()
    qapp.processEvents()
    assert not operator.bar.isVisibleTo(operator) and not operator.bar_button.isChecked()
    assert operator.bar_button.isVisibleTo(operator), "what brings it back stays"
    operator.fill_layout_menu()
    entry = next(a for a in operator.layout_menu.actions() if a.objectName() == "bar-shown")
    assert entry.isCheckable() and not entry.isChecked()
    entry.trigger()
    qapp.processEvents()
    assert operator.bar.isVisibleTo(operator) and operator.bar_button.isChecked()
    operator.toggle_bar()  # (its key)
    qapp.processEvents()
    assert not operator.bar.isVisibleTo(operator)
    operator.close()
    qapp.processEvents()
    assert ops.state.section(OW.STATE_KEY)[instance.key]["bar"] is False
    again = ops.open_operator(instance)
    settle(qapp, wait, again)
    assert not again.bar.isVisibleTo(again) and not again.bar_button.isChecked(), "folded as it was left"
    other = ops.open_operator(running(ops, "api", run="codex-1", agent="codex"))
    settle(qapp, wait, other)
    assert other.bar.isVisibleTo(other), "another sandbox's window has its own"


def question(ident, kind="connect", host_name="example.org"):
    return {"id": ident, "kind": kind, "host": host_name, "port": 443, "time": "2026-11-25T10:00:00Z",
            "timeout": 3600, "state": "open"}


def test_its_questions_are_answered_with_the_approvals_keys(ops, qapp, wait, monkeypatch):
    instance = running(ops)
    page = ops.approvals
    page.show_open([("local", "claude-abc", {"workspace": "/srv/web"}, question("q1")),
                    ("local", "codex-zzz", {"workspace": "/srv/other"}, question("q2", host_name="other.org"))])
    monkeypatch.setattr(page, "answer_rules", lambda entry: {"allow": None, "deny": None, "block": None}
                        if entry else {"allow": "x", "deny": "x", "block": "x"})
    monkeypatch.setattr(page, "scope_refused", lambda entry, scope: None)
    answered = []
    monkeypatch.setattr(page, "answer", lambda decision, scope=None, entry=None, **kw: answered.append(
        (decision, scope, entry[1]["id"])))
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    pane = operator.open_pane("approvals").widget()
    assert pane.keys == [("local", "claude-abc", "q1")], "only this sandbox's question"
    assert "1 question" in operator.questions_label.text()
    pane.table.setFocus()
    for key, modifiers in ((Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier),
                           (Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier),
                           (Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier),
                           (Qt.Key.Key_Delete, Qt.KeyboardModifier.NoModifier),
                           (Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)):
        QTest.keyClick(pane.table, key, modifiers)
        qapp.processEvents()
    assert answered == [("allow", "once", "q1"), ("allow", "run", "q1"), ("allow", "always", "q1"),
                        ("deny", "run", "q1"), ("allow", "run", "q1")]  # (Return: the main button)
    answered.clear()
    QTest.keyClick(pane.allow_button, Qt.Key.Key_Delete)
    assert answered == [], "Delete answers in the list of questions only"


def test_another_host_whose_sandbox_ai_is_older_is_greyed_with_update_it(ops, qapp, wait, monkeypatch):
    instance = running(ops, "api", run="codex-1", host="lab", agent="codex",
                       browser={"kind": "chromium", "control": "human", "vnc": "/run/user/1000/b/vnc.sock"})
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    assert "lab" in operator.windowTitle()
    assert operator.agents_source == "stand-in" and "update" in operator.agents_note.lower()
    assert operator.agents_note_label.isVisibleTo(operator)
    assert ("lab", ["agents", "list", "api", "--json"], None) in ops.asked, "asked on its own host"
    browser = operator.open_pane("browser").widget()
    # (2026-12-13: a remote browser is shown through an SSH forward of its display - no "only this machine" refusal)
    assert "only a browser of this" not in browser.note.text().lower(), browser.note.text()
    monkeypatch.setattr(ops.sai.module("hosts"), "older_than", lambda host, version: "0.1.90")
    operator.close_pane("shell")  # (the first layout's: made again now)
    qapp.processEvents()
    shell = operator.open_pane("shell").widget()
    assert isinstance(shell, QtWidgets.QLabel) and "update it first" in shell.text().lower()
    widgets.SHOWN.clear()
    operator.agent_chosen("goose", "helper")
    assert wait(lambda: any("update it" in text for _title, text, *_ in widgets.SHOWN), 10), widgets.SHOWN
    assert any("hosts update lab" in text for _title, text, *_ in widgets.SHOWN)


def test_an_agent_added_live_needs_it_in_the_image_else_a_restart_with_the_team_image(ops, qapp, wait,
                                                                                         monkeypatch):
    instance = running(ops)
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    monkeypatch.setattr(OA, "image_agents", lambda sai, inst: ["claude", "codex", "opencode"])
    started = []
    monkeypatch.setattr(ops, "in_terminal", lambda argv, title, **kw: started.append(argv) or True)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # the restart refused
    asked = len(widgets.SHOWN)
    operator.agent_chosen("hermes", "here")  # (the image is read in the background: asked once it is known)
    assert wait(lambda: len(widgets.SHOWN) > asked, 10)
    assert "team image" in widgets.SHOWN[-1][1]
    assert started == [] and not any(words[:2] == ["agents", "add"] for _h, words, _ in ops.asked)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)  # the restart chosen
    operator.agent_chosen("hermes", "here")
    assert wait(lambda: started, 10)
    assert len(started) == 1 and started[0][-5:] == ["resume", "web", "--restart", "--with", "hermes"]
    assert not any(words[:2] == ["agents", "add"] for _h, words, _ in ops.asked), "never a live add then"
    operator.agent_chosen("codex", "here")  # (in the image: the live add asked for)
    assert wait(lambda: any(words[:2] == ["agents", "add"] for _h, words, _ in ops.asked), 10)


def test_a_task_reaches_each_agent_its_way_and_answers_in_its_pane(ops, qapp, wait, monkeypatch):
    instance = running(ops, companions=["codex"])
    calls = []

    def host_run(host, *args, timeout=120, input=None):
        calls.append(list(args))
        if args[:1] == ("shell",):
            return 0, "codex says: fixed\n", ""
        return 2, "", "invalid choice"
    monkeypatch.setattr(ops.sai, "host_run", host_run)
    monkeypatch.setattr(terminal, "available", lambda web=None: (True, ""))
    from sandbox_ai_app import chromium
    monkeypatch.setattr(chromium, "check", lambda **kw: chromium.Probe(True, True, "ok", ""))
    typed = []

    class FakeView(QtWidgets.QWidget):
        def paste_line(self, text):
            typed.append(text)

        def close_terminal(self):
            pass
    monkeypatch.setattr(OW.TerminalPane, "make_view", staticmethod(lambda argv, parent: FakeView(parent)))
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    lead = operator.open_pane("agent:lead").widget()
    assert wait(lambda: lead.terminal.view is not None, 10)
    companion = operator.open_pane("agent:companion:codex").widget()
    assert companion.terminal is None and companion.answers.isVisibleTo(companion)
    operator.broadcast.setText("fix the tests")
    assert operator.send_to_all() == 2
    assert typed == ["fix the tests"], "typed into the lead's terminal"
    assert wait(lambda: "codex says: fixed" in companion.answers.toPlainText(), 10)
    assert ["shell", "-n", "web", "--", "codex", "exec", "--skip-git-repo-check", "--", "fix the tests"] in calls


def test_the_ways_to_it(ops, qapp, wait, monkeypatch):
    instance = running(ops)
    page = ops.sandboxes
    page.table.selectRow(0)
    page.update_buttons()
    assert page.operator_button.isEnabled()
    menu = widgets.context_menu(page.table, page.table.menu_entries())
    try:
        assert "Operator mode" in [a.text() for a in menu.actions()]
    finally:
        menu.deleteLater()
    tab = terminal.TerminalsPage.__new__(terminal.TerminalsPage)
    tab.operator_request = lambda inst: ("opened", inst)
    text, enabled, why, call = terminal.TerminalsPage.operator_entry(tab, instance)
    assert text == "Operator mode" and enabled and call() == ("opened", instance)
    tray = ops.operator_menu(ops)
    assert [a.text() for a in tray.actions()] == ["web"]
    tray.deleteLater()
    opened = []
    monkeypatch.setattr(ops, "open_operator", lambda inst: opened.append(inst.key))
    ops.open_operator_for_project("local", "/srv/web")
    assert opened == ["local:web"], "the Board's agent part: the start that runs its project"


def test_the_command_lines_operator_waits_for_the_sessions_page(ops, qapp, wait):
    assert OW.open_target(ops, "web", wait_ms=2000) is False, "not read yet"
    instance = running(ops)
    ops.sandboxes.updated.emit(ops.sandboxes.instances)
    assert wait(lambda: any(w.key == instance.key for w in OW.windows()), 5)
    for found in OW.windows():
        settle(qapp, wait, found)
    widgets.SHOWN.clear()
    OW.open_target(ops, "bad name")
    assert any("NAME@HOST" in text for _title, text, *_ in widgets.SHOWN)


def test_the_live_checks_driver_runs_on_the_apps_window(ops, qapp, wait, monkeypatch):
    """tests/live_operator_app_driver.py (the live check operator-live) on this window with a stand-in session: the
    window opened, its agents read, the agent its image lacks refused with the restart offered (declined), the kill
    switch cut and lifted through the Sessions page's own cut."""
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[3] / "tests" / "live_operator_app_driver.py"
    spec = importlib.util.spec_from_file_location("live_operator_app_driver", path)
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    assert wait(lambda: getattr(ops.sandboxes, "loaded", False), 30), "the Sessions page's first read"
    monkeypatch.setattr(ops.sandboxes, "refresh_soon", lambda *a, **k: None)
    ops.sandboxes.timer.stop()
    running(ops)
    monkeypatch.setattr(OA, "image_agents", lambda sai, inst: ["codex"])
    state = {"cut": ""}
    monkeypatch.setattr(ops.sandboxes, "cut", lambda mode: state.update(cut="" if mode == "off" else mode))
    result = driver.drive(qapp, ops, "web", seconds=10, cut_state=lambda: state["cut"])
    assert result["problem"] is None, result
    assert result["opened"] and result["source"] == "stand-in" and ("lead", "claude") in result["agents"]
    assert result["offered"]["agent"] == "hermes" and any("team image" in t for t in result["offered"]["asked"])
    assert result["cut"] is True and result["lifted"] is True and result["added"] is None
    assert not any(words[:2] == ["agents", "add"] for _h, words, _ in ops.asked)


def test_a_session_made_a_team_gets_what_to_tell_its_lead_in_its_task_field(ops, qapp, wait, monkeypatch):
    instance = running(ops)
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    asked = []

    def host_run(host, *args, timeout=120, input=None):
        asked.append(list(args))
        if args[:2] == ("team", "from-session"):
            return 0, json.dumps({"ok": True, "team": "web", "prompt": "You lead the team web: post tasks."}), ""
        return 2, "", "invalid choice"
    monkeypatch.setattr(ops.sai, "host_run", host_run)
    monkeypatch.setattr(OW, "widgets_ask_name", lambda *a, **k: ("", True))
    operator.make_team()
    assert wait(lambda: "agent:lead" in operator.panes and
                operator.panes["agent:lead"].widget().task.text().startswith("You lead the team"), 10)
    lead = operator.panes["agent:lead"].widget()
    assert ["team", "from-session", "web", "--json"] in asked
    assert lead.task.text() == "You lead the team web: post tasks.", "only put there: sent on Return"
    settle(qapp, wait, operator)


def test_the_file_managers_connections_end_with_its_pane(ops, qapp, wait):
    """Weekly review R3-B (B6): the Files pane of an operator window of a host's sandbox connects over SFTP (an ssh of
    its own); closing the pane or the window left that ssh running until the app ended - one more for every time the
    window was opened. They end with the pane."""
    import threading
    operator = ops.open_operator(running(ops))
    settle(qapp, wait, operator)
    page = operator.open_pane("files").widget().page
    closed = []

    class Root:
        remote, alive, key = True, True, "ssh://lab"

        def close(self):
            closed.append(threading.current_thread() is threading.main_thread())
    page.remotes["ssh://lab"] = Root()
    operator.close()
    assert wait(lambda: closed, 10), "the pane's ssh was left running"
    assert closed == [False], "closed in the background (ssh's end is waited for), once"
    assert page.remotes == {} if OW.alive(page) else True
