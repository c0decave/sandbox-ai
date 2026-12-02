"""Review 24h (docs/reviews/release-2026-11-28/review-1-network.md): the click guard of 0.2.43 (pages.FRESH_CLICK - a
click pressed less than 0.6 s after the question its button answers appeared or changed answers nothing) beyond the
Approvals page, where its own test proved it: the Questions window, a toast's buttons, and a question's right-click
menu, whose answer must go to the question it was opened for."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import backend, notifications as N, pages, theme, widgets  # noqa: E402
from test_ui import env  # noqa: E402,F401 - the isolated home of the UI tests
from test_approvals_steady import KINDS, fake_run, now  # noqa: E402
from test_projects import window  # noqa: E402,F401 - shared fixtures
from test_operator_window import ops  # noqa: E402,F401


def ask(run, ident, kind=2):
    (run / f"{ident}.json").write_text(json.dumps({"id": ident, "time": now(), "timeout": 60, **KINDS[kind][1]}))


@pytest.fixture
def page(env, qapp, monkeypatch):  # noqa: F811
    made = pages.ApprovalsPage(backend.SandboxAI(), interval=0, remote_interval=0)
    made.sent = []
    monkeypatch.setattr(made, "answer", lambda decision, scope=None, entry=None, **kwargs: made.sent.append(
        (decision, scope, made.key_of(entry)[2] if entry is not None else None)))
    yield made
    window = getattr(made, "questions_window", None)
    if window is not None:
        window.hide()
        window.deleteLater()
    made.timer.stop()
    made.blocked.timer.stop()
    made.deleteLater()


def test_the_questions_window_holds_back_a_click_pressed_as_its_question_came(env, qapp, page):  # noqa: F811
    run = fake_run(env)
    ask(run, "1763500001-7-1")
    page.poll()
    window = page.questions_window = pages.QuestionsWindow(page)
    window.show_questions()  # (the one question: selected by itself, the buttons answer it now)
    window.show()
    assert window.current() is not None
    QTest.mouseClick(window.allow_button, Qt.MouseButton.LeftButton)
    assert page.sent == [], "a click a moment after the question appeared answered it"
    window.answers_changed_at -= pages.FRESH_CLICK  # (a while later)
    QTest.mouseClick(window.allow_button, Qt.MouseButton.LeftButton)
    assert page.sent == [("allow", "once", "1763500001-7-1")]


def test_a_toasts_button_pressed_as_the_toast_appeared_acts_not(qapp):
    theme.apply("light")
    notifier = N.Notifier(None)
    try:
        acted = []
        toast = notifier.show("warning", "sandbox-ai asks: one", "a question", seconds=60,
                              action=("Allow once", lambda: acted.append(1)))
        assert toast is not None and toast.actions
        QTest.mouseClick(toast.actions[0], Qt.MouseButton.LeftButton)
        qapp.processEvents()
        assert acted == [], "a press as the toast appeared answered it"
        toast.shown_at -= N.FRESH_CLICK
        QTest.mouseClick(toast.actions[0], Qt.MouseButton.LeftButton)
        qapp.processEvents()
        assert acted == [1]
    finally:
        notifier.close_all()
        qapp.processEvents()
        theme.apply("system")


@pytest.mark.parametrize("where", ["page", "window"])
def test_a_right_click_menus_answer_goes_to_the_question_it_was_opened_for(env, qapp, page, where):  # noqa: F811
    """The menu shows the answer buttons' commands for the row right-clicked; it stays open in an event loop of its own
    while the questions are read again. A question that went meanwhile (answered elsewhere, in the web or on a
    phone) must not hand its menu to the one that is selected now."""
    run = fake_run(env)
    ask(run, "1763500001-7-1")
    ask(run, "1763500002-7-2", kind=0)
    page.poll()
    if where == "window":
        owner = page.questions_window = pages.QuestionsWindow(page)
        owner.show_questions()
        owner.show()
    else:
        owner = page
        page.resize(900, 600)
        page.show()
    view = owner.open if where == "page" else owner.table
    first = next(row for row in range(view.rowCount()) for column in range(view.columnCount())
                 if view.item(row, column) is not None and "registry.example.org" in view.item(row, column).text())
    view.selectRow(first)
    qapp.processEvents()
    assert page.key_of(owner.current())[2] == "1763500001-7-1"
    menu = widgets.menu_of(view)  # (opened on that row)
    allow = next(action for action in menu.actions() if action.text() == owner.allow_run_button.text()
                 or action.text() == owner.allow_button.text())
    # Meanwhile the question is answered elsewhere: it goes; the one left is selected (by itself, or by the human)
    (run / "1763500001-7-1.json").unlink()
    page.poll()
    if where == "window":
        owner.show_questions()
    view.selectRow(0)
    qapp.processEvents()
    assert page.key_of(owner.current())[2] == "1763500002-7-2"
    owner.answers_changed_at -= 2 * pages.FRESH_CLICK  # (the menu stayed open a while)
    allow.trigger()
    qapp.processEvents()
    assert [sent for sent in page.sent if sent[2] == "1763500002-7-2"] == [], \
        "the menu opened for one question answered another"
    # a menu opened for the question selected now answers it
    widgets.menu_of(view).actions()[0].trigger()
    qapp.processEvents()
    assert [sent[2] for sent in page.sent] == ["1763500002-7-2"]


def test_the_operators_approvals_pane_holds_back_a_fresh_click_and_a_stale_menu(ops, qapp, wait, monkeypatch):
    from test_operator_window import question, running, settle as settled
    instance = running(ops)
    page = ops.approvals
    page.show_open([("local", "claude-abc", {"workspace": "/srv/web"}, question("q1")),
                    ("local", "claude-abc", {"workspace": "/srv/web"}, question("q2", host_name="other.org"))])
    monkeypatch.setattr(page, "answer_rules", lambda entry: {"allow": None, "deny": None, "block": None}
                        if entry else {"allow": "x", "deny": "x", "block": "x"})
    monkeypatch.setattr(page, "scope_refused", lambda entry, scope: None)
    answered = []
    monkeypatch.setattr(page, "answer", lambda decision, scope=None, entry=None, **kw: answered.append(
        (decision, scope, entry[1]["id"])))
    operator = ops.open_operator(instance)
    settled(qapp, wait, operator)
    pane = operator.open_pane("approvals").widget()
    pane.table.selectRow(0)
    qapp.processEvents()
    first = pane.current()[1]["id"]
    QTest.mouseClick(pane.allow_button, Qt.MouseButton.LeftButton)
    assert answered == [], "a click a moment after its question came answered it"
    pane.answers_changed_at -= pages.FRESH_CLICK
    QTest.mouseClick(pane.allow_button, Qt.MouseButton.LeftButton)
    assert answered == [("allow", "once", first)]
    answered.clear()
    menu = widgets.menu_of(pane.table)  # (opened on the first question)
    pane.table.selectRow(1)  # (meanwhile another one is selected)
    qapp.processEvents()
    pane.answers_changed_at -= 2 * pages.FRESH_CLICK
    menu.actions()[0].trigger()
    qapp.processEvents()
    assert answered == [], "the menu opened for one question answered another"
