"""The operator window is safe (review 3 of the operator mode, 2026-11-26): scoped to ONE sandbox - nothing of
another one is seen or acted on through its panes; its keys answer only the question highlighted; what widens,
ends or removes is asked first, as on the Sessions page (ask_first and backend's confirmation table); and what a
host answers stays data (fixed command shapes, numbers that are numbers).

Offscreen, on the app's window with sandbox-ai's commands answered here (test_operator_window's ops fixture)."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6 import QtCore  # noqa: E402

from sandbox_ai_app import files_page, operator_agents as OA, operator_window as OW, widgets  # noqa: E402
from test_files_host_sandboxes import remote  # noqa: E402,F401 - the fixture of a host's sandboxes' folders
from test_files_page import FakeSai, settle as listed, setup  # noqa: E402,F401
from test_operator_window import ops, question, running, settle  # noqa: E402,F401
from test_projects import env, window  # noqa: E402,F401 - shared fixtures

Qt = QtCore.Qt


def answers_taken(page, monkeypatch):
    """PAGE (the Approvals page) answers every question it is asked to, into the list returned."""
    monkeypatch.setattr(page, "answer_rules", lambda entry: {"allow": None, "deny": None, "block": None}
                        if entry else {"allow": "x", "deny": "x", "block": "x"})
    monkeypatch.setattr(page, "scope_refused", lambda entry, scope: None)
    answered = []
    monkeypatch.setattr(page, "answer", lambda decision, scope=None, entry=None, **kw: answered.append(
        (decision, scope, entry[1]["id"])))
    return answered


# -- the questions: the keys answer the question highlighted, never one that came meanwhile --

def test_a_question_gone_leaves_nothing_selected_so_the_keys_never_answer_another(ops, qapp, wait, monkeypatch):
    instance = running(ops)
    page = ops.approvals
    page.show_open([("local", "claude-abc", {}, question("q1")), ("local", "claude-abc", {}, question("q2"))])
    answered = answers_taken(page, monkeypatch)
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    pane = operator.open_pane("approvals").widget()
    pane.table.setFocus()
    widgets.select_keys(pane.table, [("local", "claude-abc", "q1")])
    assert pane.current()[1]["id"] == "q1"
    # q1 is answered elsewhere (the main window, its time ran out) while q3 arrives: nothing is highlighted now.
    page.show_open([("local", "claude-abc", {}, question("q2")), ("local", "claude-abc", {}, question("q3"))])
    operator.questions_changed(2, [("claude-abc", question("q3"))])
    assert pane.current() is None, "the selection never moves to a question the human has not chosen"
    QtWidgets.QApplication.sendEvent(pane.table, _key(Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier))
    qapp.processEvents()
    assert answered == [], "Ctrl+Return answered a question nobody highlighted"
    # The one question of the sandbox (its pane opened, nothing chosen before) is ready to answer, as on the page.
    operator.close_pane("approvals")
    qapp.processEvents()
    page.show_open([("local", "claude-abc", {}, question("q4"))])
    pane = operator.open_pane("approvals").widget()
    assert pane.current()[1]["id"] == "q4"


def _key(key, modifiers):
    from PySide6.QtGui import QKeyEvent
    return QKeyEvent(QtCore.QEvent.Type.KeyPress, key, modifiers)


def test_another_hosts_question_of_a_sandbox_of_the_same_name_is_not_this_ones(ops, qapp, wait, monkeypatch):
    instance = running(ops, "web", run="claude-abc", host="lab")
    page = ops.approvals
    page.show_open([("local", "web", {}, question("q1"))])
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    operator.statusBar().clearMessage()
    operator.questions_changed(1, [("web", question("q1"))])
    assert "approvals" not in operator.panes or operator.panes["approvals"].widget().keys == []
    assert "asks" not in operator.statusBar().currentMessage(), "a question of this machine's web is not lab's"


def test_safeguard_records_of_this_machine_are_not_another_hosts_sandbox(ops, qapp, wait):
    here, there = running(ops, "web", run="claude-abc"), running(ops, "api", run="claude-abc", host="lab")
    local, remote_ = ops.open_operator(here), ops.open_operator(there)
    settle(qapp, wait, local)
    settle(qapp, wait, remote_)
    record = {"run": "claude-abc", "kind": "canary", "what": "read ~/.aws/credentials", "time": "2026-11-26T01:02:03Z"}
    for window_ in (local, remote_):
        window_.safeguards_arrived([record])
    assert "aws" in local.alarms.toPlainText()
    assert remote_.alarms.toPlainText() == "", "this machine's safeguards are read here only: never lab's sandbox"


def test_a_notification_lands_only_in_the_window_of_the_sandbox_it_names(ops, qapp, wait):
    web, webapp = running(ops, "web", run="claude-abc"), running(ops, "webapp", run="codex-1", agent="codex")
    one, two = ops.open_operator(web), ops.open_operator(webapp)
    settle(qapp, wait, one)
    settle(qapp, wait, two)
    for window_ in (one, two):
        window_.statusBar().clearMessage()
    OW.forward("Blocked", "webapp: a connection to internal.example was refused")
    assert "internal.example" in two.statusBar().currentMessage()
    assert one.statusBar().currentMessage() == "", "web's window said what happened in webapp"
    OW.forward("Questions", "sandbox-ai asks: my-web-2 wants github.com")
    assert one.statusBar().currentMessage() == "", "a part of another sandbox's name"
    OW.forward("Kill switch", "web: internet cut")
    assert "internet cut" in one.statusBar().currentMessage()


# -- the file manager: this sandbox's folders only, on another host too --

def test_a_hosts_sandbox_folder_in_scope_is_never_left_upwards_typed_or_by_home(remote, wait):  # noqa: F811
    page, home, ws, reader = remote
    left = page.left
    proj, kept = home / "lab" / "proj", home / "lab" / "kept"
    page.set_scope("lab", [str(proj)])
    left.refresh_roots()
    lab = files_page.host_folder("lab", str(proj))
    assert wait(lambda: left.roots.findData(lab) >= 0, 10)
    assert left.roots.findData(files_page.host_folder("lab", str(kept))) < 0, "another sandbox's folder not offered"
    left.roots.setCurrentIndex(left.roots.findData(lab))
    assert wait(lambda: left.root is not None and left.remote() and left.listing is None, 15), page.message.text()
    listed(left)
    assert left.path_text() == str(proj)
    assert not left.can_go_up(), "the top of this sandbox's folder is the top of the pane"
    left.up()
    listed(left)
    assert left.path_text() == str(proj)
    for typed in (str(kept), str(home / "lab"), "..", "/"):
        left.go_path(typed)
        listed(left)
        assert left.path_text() == str(proj), typed
    left.home()
    listed(left)
    assert left.path_text() == str(proj), "HOME there is no folder of this sandbox"
    left.go_path(str(proj / "missing").replace(str(proj), str(proj)))  # (below it: taken)
    listed(left)
    assert left.path_text().startswith(str(proj))
    menu = QtWidgets.QMenu()
    try:
        where = page.places_menu(menu, left)
        texts = [action.text() for action in where.actions()]
        assert "Other folder…" not in texts and "SSH…" not in texts, texts
    finally:
        menu.deleteLater()


# -- what widens, ends or removes: asked first, as on the Sessions page --

def agents_api(ops, monkeypatch, answers):
    """sandbox-ai with the live-agents API: ANSWERS {words prefix (tuple): JSON object}; every command recorded."""
    asked = []

    def host_run(host, *args, timeout=120, input=None):
        asked.append(list(args))
        for prefix, answer in answers.items():
            if tuple(args[:len(prefix)]) == prefix:
                return 0, json.dumps(answer), ""
        if args[:1] == ("top",):
            return 0, json.dumps({"runs": []}), ""
        return 2, "", f"sandbox-ai: error: argument COMMAND: invalid choice: '{args[0]}'"
    monkeypatch.setattr(ops.sai, "host_run", host_run)
    return asked


def test_a_companion_added_live_says_the_hosts_it_opens_first_and_nothing_without_a_yes(ops, qapp, wait,
                                                                                         monkeypatch):
    instance = running(ops)
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    monkeypatch.setattr(OA, "image_agents", lambda sai, inst: ["claude", "codex"])
    asked = agents_api(ops, monkeypatch, {
        ("agents", "add", "web", "codex", "--dry-run"): {"ok": True, "dry_run": True, "would": "live",
                                                          "opened": ["api.openai.com", "chatgpt.com"]},
        ("agents", "add", "web", "codex", "--json"): {"ok": True, "added": "live", "message": "codex works there"}})
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    widgets.SHOWN.clear()
    operator.agent_chosen("codex", "here")
    assert wait(lambda: any("api.openai.com" in str(text) for _t, text, *_ in widgets.SHOWN), 10), widgets.SHOWN
    qapp.processEvents()
    assert not any(words[:2] == ["agents", "add"] and "--dry-run" not in words for words in asked), \
        "added without the human's yes"
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    operator.agent_chosen("codex", "here")
    assert wait(lambda: ["agents", "add", "web", "codex", "--json"] in asked, 10), asked
    settle(qapp, wait, operator)


@pytest.mark.parametrize("action", ["helper", "team", "member", "remove-member", "remove-agent"])
def test_every_agents_action_that_widens_ends_or_removes_asks_first(ops, qapp, wait, monkeypatch, action):
    instance = running(ops, teams=["web"], companions=["codex"])
    listing = {"ok": True, "agents": [
        {"agent": "claude", "kind": "lead", "how": "start", "state": "running", "terminal": ["attach", "web"]},
        {"agent": "codex", "kind": "companion", "how": "live", "state": "running",
         "terminal": ["attach", "web", "--agent", "codex"]}],
        "team": {"name": "web", "role": "lead", "members": ["claude", "qwen"],
                 "sessions": {"claude": "web", "qwen": "web-qwen"}}}
    asked = agents_api(ops, monkeypatch, {("agents", "list"): listing})
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # every question answered No, every choice Cancel
    monkeypatch.setattr(widgets, "AUTO_CHOICE", None, raising=False)
    monkeypatch.setattr(OW, "widgets_ask_name", lambda *a, **k: ("", True))
    widgets.SHOWN.clear()
    asked.clear()
    if action == "helper":
        operator.agent_chosen("goose", "helper")
    elif action == "team":
        monkeypatch.setattr(OA, "TEAM", OA.TEAM)
        operator.instance.record["teams"] = []
        operator.make_team()
    elif action == "member":
        dialog = operator.add_member()
        dialog.accept()
    elif action == "remove-member":
        monkeypatch.setattr(widgets, "AUTO_ANSWER", True)  # the member chosen ...
        real = widgets.ask_first
        monkeypatch.setattr(widgets, "ask_first", lambda *a, **k: (widgets.SHOWN.append(("ask", a[1], None)), False)[1])
        operator.remove_member()
        # (the question comes once what the member got during its run is read: stop_keep, in the background)
        assert wait(lambda: any(shown[0] == "ask" for shown in widgets.SHOWN), 10), widgets.SHOWN
        monkeypatch.setattr(widgets, "ask_first", real)
    else:
        shown = []
        monkeypatch.setattr(widgets, "choose", lambda parent, title, text, choices, cancel=None, destructive=(): (
            shown.append([key for key, _ in choices if key in destructive]), widgets.SHOWN.append((title, text, None)),
            None)[2])
        operator.remove_agent()
        assert shown and shown[0], "the agent to remove is a destructive choice (Cancel the default)"
    for _ in range(20):
        qapp.processEvents()
    assert widgets.SHOWN, "nothing asked"
    acting = [words for words in asked if words[:2] in (["agents", "add"], ["agents", "remove"],
                                                        ["team", "from-session"], ["team", "add-member"],
                                                        ["team", "remove-member"]) and "--dry-run" not in words]
    assert acting == [], f"done without a yes: {acting}"
    settle(qapp, wait, operator)


def test_send_to_all_names_its_recipients_first(ops, qapp, wait, monkeypatch):
    instance = running(ops, companions=["codex"])
    asked = agents_api(ops, monkeypatch, {})
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    widgets.SHOWN.clear()
    operator.broadcast.setText("rm -rf the tests")
    assert operator.send_to_all() == 0
    assert any("codex" in str(text) and "claude" in str(text) for _t, text, *_ in widgets.SHOWN), widgets.SHOWN
    assert not any(words[:1] == ["shell"] for words in asked), "sent without a yes"
    assert operator.broadcast.text() == "rm -rf the tests", "kept for another try"
    settle(qapp, wait, operator)


# -- the connection log: this run's alone --

def test_the_connection_log_offers_this_runs_logs_only(ops, qapp, wait, tmp_path, monkeypatch):
    logs = tmp_path / "logs"
    logs.mkdir()
    for name in ("connections-20261126-010000-claude-abc.jsonl", "connections-20261126-020000-codex-zzz.jsonl",
                 "connections-20261125-230000-claude-abc.jsonl.1.gz"):
        (logs / name).write_text('{"event": "request", "host": "example.org"}\n')
    monkeypatch.setattr(ops.sai.launcher, "default_log_dir", lambda path: logs, raising=False)
    instance = running(ops)
    operator = ops.open_operator(instance)
    settle(qapp, wait, operator)
    page = operator.open_pane("connections").widget().page
    assert wait(lambda: page.file.count() > 0, 10)
    names = [page.file.itemText(i) for i in range(page.file.count())]
    assert names and all("claude-abc" in name for name in names), names
    assert page.file.currentText() == "connections-20261126-010000-claude-abc.jsonl"
    assert not page.summary_button.isVisibleTo(page), "a summary of every run of the folder"


# -- what a host answers stays data --

def test_a_hosts_monitor_answer_that_is_no_number_draws_nothing_and_breaks_nothing(ops, qapp, wait):
    operator = ops.open_operator(running(ops))
    settle(qapp, wait, operator)
    pane = operator.open_pane("monitor").widget()
    pane.show_row({"run": "claude-abc", "spark": [["late", 1, 2, 3, 4], [100, "x", 2, 3, 4], [110, 1, 2, 3, 4]],
                   "sample": {"mem_lim": True}})
    for chart in pane.charts.values():
        assert all(isinstance(point["t"], float) for point in chart.points)
        chart.window()
        chart.grab()  # (painted: a time that is no number raised in paintEvent)
    assert not any(line.label == "Limit" for line in pane.charts["mem"].lines), "True is no memory limit"


@pytest.mark.parametrize("words, kept", [
    (["attach", "web"], True), (["attach", "web", "--agent", "codex"], True),
    (["activity", "--session", "web", "--follow", "--kind", "mcp"], True),
    (["attach", "web", "--agent", "rm"], False), (["attach", "web", "--window", "x"], False),
    (["activity", "web", "--follow"], False), (["session", "attach", "other"], False),
    (["attach", "web", "--agent", "codex", "--follow"], False), (["delete", "web", "--yes"], False)])
def test_a_terminal_named_by_a_host_is_one_of_the_fixed_shapes_only(words, kept):
    assert (OA.clean_attach(words) is not None) is kept
