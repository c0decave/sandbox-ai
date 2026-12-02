"""User 2026-11-27 (docs/reviews/released-holds-2026-11-27.md, proposal 2): "Allow for this run" is the main
(highlighted, primary) answer of a connection and of a lookup question - on the Approvals page, in the Questions window and on the
toast - and "Allow once" stays beside it; everything else keeps "Allow once" as its main one (since 0.2.43 the buttons
keep one order: the main one is highlighted where it stands). Enter in a list answers with that main button, but
never by accident: not in a list the human did not choose (the Questions window opens by itself over
a dialog), and no answer is a dialog's default. A click on a toast's text answers nothing. A lookup's buttons and the
note after its answer say what a name opens: HTTPS (port 443) of its addresses."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QFocusEvent, QKeyEvent, QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from sandbox_ai_app import pages  # noqa: E402
from test_approvals_buttons import CONNECT, HTTP, env, fake_run, page, question  # noqa: E402,F401

DNS = {"kind": "dns", "name": "cdn.example.net"}


def shown_order(owner):
    layout = owner.allow_button.parentWidget().layout()
    return [layout.itemAt(i).widget() for i in range(3)]


@pytest.mark.parametrize("fields, main", [(CONNECT, "run"), (DNS, "run"), (HTTP, "once")])
def test_the_main_answer_is_primary_in_its_place(env, qapp, page, fields, main):
    # (user 2026-11-28: the buttons changed places under the mouse with the kind - the main one is emphasised where
    # it is, the order stays once, run, always: tests/test_approvals_steady.py)
    question(fake_run(env), "1763500000-7-1", **fields)
    page.poll()
    page.open.selectRow(0)
    first = page.allow_run_button if main == "run" else page.allow_button
    assert page.main_scope == main
    assert shown_order(page) == [page.allow_button, page.allow_run_button, page.allow_always_button]
    assert first.property("role") == "primary"
    assert [b for b in (page.allow_button, page.allow_run_button, page.allow_always_button)
            if b.property("role") == "primary"] == [first]


def test_a_lookup_says_what_its_answer_opens(env, qapp, page):
    question(fake_run(env), "1763500000-7-2", **DNS)
    page.poll()
    page.open.selectRow(0)
    for button in (page.allow_button, page.allow_run_button, page.allow_always_button):
        assert "HTTPS (port 443)" in button.toolTip(), button.text()
    assert "HTTPS (port 443)" in pages.describe(page.questions[page.open_keys()[0]][1])
    note = pages.answered_note("allow", "once", "dns")
    assert note.startswith("Allowed for this run") and "HTTPS (port 443)" in note
    asked = {**CONNECT, "destination": "192.0.2.7:80", "port": 80, "https_only": "cdn.example.net"}
    assert "cdn.example.net is released for HTTPS (port 443) only: this port asks" in pages.describe(asked)
    question(fake_run(env, "opencode-2"), "1763500000-7-3", **HTTP)
    page.poll()
    page.open.selectRow([page.questions[k][1].get("kind") for k in page.open_keys()].index("http"))
    assert "HTTPS (port 443)" not in page.allow_button.toolTip()


def press(widget, key):
    event = QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, event)
    return event


def test_a_stray_enter_in_a_window_that_just_opened_answers_nothing(env, qapp, page, monkeypatch):
    question(fake_run(env), "1763500000-7-4", **CONNECT)
    page.poll()
    answers = []
    monkeypatch.setattr(page, "answer", lambda decision, scope=None, **kwargs: answers.append((decision, scope)))
    window = page.questions_window = pages.QuestionsWindow(page)
    try:
        window.show()
        window.show_questions()
        qapp.processEvents()
        page.watch_keys(window)
        page.keys_on = True
        # No answer is the dialog's default (QDialog made its first auto-default button, Allow once, the default).
        answers_ = (window.allow_button, window.allow_run_button, window.allow_always_button, window.deny_button,
                    window.block_button, window.allow_name_button)
        assert not any(b.isDefault() or b.autoDefault() for b in answers_)
        # The focus the window got when it opened: Enter there answers nothing.
        QApplication.sendEvent(window.table, QFocusEvent(QEvent.Type.FocusIn, Qt.FocusReason.ActiveWindowFocusReason))
        press(window.table, Qt.Key.Key_Return)
        press(window.table.viewport(), Qt.Key.Key_Delete)
        assert answers == [], "a stray key answered a question"
        # Chosen by the human (a click into the list): Enter is the main button, for this run on a connection.
        click = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5), Qt.MouseButton.LeftButton,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(window.table.viewport(), click)
        press(window.table, Qt.Key.Key_Return)
        assert answers == [("allow", "run")]
        # Tab into it counts as chosen too; the window opening again does not.
        QApplication.sendEvent(window.table, QFocusEvent(QEvent.Type.FocusIn, Qt.FocusReason.ActiveWindowFocusReason))
        press(window.table, Qt.Key.Key_Return)
        assert answers == [("allow", "run")]
        QApplication.sendEvent(window.table, QFocusEvent(QEvent.Type.FocusIn, Qt.FocusReason.TabFocusReason))
        press(window.table, Qt.Key.Key_Return)
        assert answers == [("allow", "run"), ("allow", "run")]
    finally:
        page.questions_window = None
        window.deleteLater()


def test_a_click_on_a_toast_s_text_and_a_key_after_it_answer_nothing(qapp):
    from sandbox_ai_app import notifications
    answered = []
    toast = notifications.Toast("warning", "sandbox-ai asks: claude-abc", "connect to 192.0.2.7:443", 15,
                                action=[(label, lambda l=label: answered.append(l)) for label in
                                        ("Allow for this run", "Allow once", "Allow always", "Deny for this run")])
    try:
        toast.show()
        qapp.processEvents()
        click = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(3, 3), QPointF(3, 3), Qt.MouseButton.LeftButton,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(toast.text, click)
        toast.take_keyboard()
        qapp.processEvents()
        focus = QApplication.focusWidget() or toast
        for key in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            press(focus, key)
            qapp.processEvents()
        assert answered == [], f"{type(focus).__name__} had the keyboard and a key answered"
    finally:
        toast.close()
        toast.deleteLater()
