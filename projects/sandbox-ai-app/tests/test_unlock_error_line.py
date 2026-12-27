"""A wrong primary password in the unlock question (user 2026-12-25, after fix/087-unlock-direct): the line "Not
unlocked: wrong primary password" stood as plain text above the question, in the launcher's English inside a German
dialog. It is an error line of its own now - first, highlighted as the app's other errors (role notice-error) - and
said in the app's language; what the launcher says that the app has no words for stays as it was said."""
import os

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from sandbox_ai_app import backend, i18n, ssh_offer, unlock_offer, widgets  # noqa: E402
from test_secret_ask import PASSWORD, lock  # noqa: E402
from test_unlock_everywhere_app import STORE_WORDS, Page, cli, real_boxes, sai, typed  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def test_the_error_is_a_highlighted_line_of_its_own_above_the_question(qapp):
    text = unlock_offer.question("ct1", "Not unlocked: wrong primary password")
    dialog = widgets.SecretValueDialog(None, unlock_offer.title("ct1"), text, "Unlock")
    try:
        error = dialog.findChild(QLabel, "secret_value_error")
        assert error is not None and error.text() == "Not unlocked: wrong primary password"
        assert error.property("role") == "notice-error", "highlighted as the app's other errors"
        assert not error.isHidden()
        shown = dialog.findChild(object, "secret_value_text").toPlainText()
        assert shown == "Primary password of the secrets on ct1:", "the question without the error said twice"
        layout = dialog.layout()
        assert layout.indexOf(error) < layout.indexOf(dialog.findChild(object, "secret_value_text")), "the error first"
    finally:
        dialog.deleteLater()
    # no error: no line (never an empty one)
    plain = widgets.SecretValueDialog(None, "t", unlock_offer.question("ct1"), "Unlock")
    try:
        assert plain.findChild(QLabel, "secret_value_error") is None
    finally:
        plain.deleteLater()


@pytest.mark.parametrize("code, said", [
    ("en", "Not unlocked: wrong primary password"),
    ("de", "Nicht entsperrt: falsches Hauptpasswort"),
    ("pl", None), ("fi", None)])
def test_a_wrong_password_is_said_in_the_apps_language(qapp, sai, cli, wait, monkeypatch, code, said):
    lock(cli)
    asked, again = typed(monkeypatch, "not-it-at-all", PASSWORD), []
    try:
        i18n.set_language(code)
        unlock_offer.offer(None, sai, "local", lambda: again.append(1))
        assert wait(lambda: again)
        second = asked[1][1]
    finally:
        i18n.set_language("en")
    assert getattr(second, "error", ""), "the error is the question's error line"
    assert second.startswith(second.error + "\n\n"), "and comes first in what is logged and read out"
    if said:
        assert second.error == said, second
    else:
        assert "wrong primary password" not in second and "Not unlocked" not in second, second


def test_the_launchers_words_the_app_knows_are_translated_others_stay(qapp):
    throttled = "wrong primary password; too many wrong passwords: wait 120 s before the next attempt"
    assert unlock_offer.failure_words(throttled) == throttled
    assert unlock_offer.failure_words("the store file is damaged") == "the store file is damaged"
    try:
        i18n.set_language("de")
        german = unlock_offer.failure_words(throttled)
        assert "120" in german and "wrong" not in german and "password" not in german, german
        assert unlock_offer.failure_words("the store file is damaged") == "the store file is damaged"
    finally:
        i18n.set_language("en")


def test_the_ssh_keys_passphrase_question_has_the_same_error_line(qapp, monkeypatch):
    seen = []
    monkeypatch.setattr(widgets, "ask_password", lambda parent, title, text, accept: seen.append(text))
    ssh_offer.unlock_key(None, None, "ct1", "/home/u/.ssh/id_ed25519", note="Not unlocked: bad passphrase")
    assert seen and seen[0].error == "Not unlocked: bad passphrase" and seen[0].startswith("Not unlocked: bad")


def test_end_to_end_the_real_dialog_after_a_wrong_password_shows_the_german_error_line(qapp, sai, cli, wait,
                                                                                       real_boxes, monkeypatch):
    """No stand-in for ask_password: a warning that says "locked" on a German app, a wrong password typed into the
    real dialog, and the dialog that comes next."""
    monkeypatch.setattr(widgets, "AUTO_SECRET", NotImplemented)
    lock(cli, "ct1")
    page = Page(sai)
    seen, then = [], []

    def look():
        dialog = next((w for w in QApplication.topLevelWidgets() if w.isVisible()
                       and w.objectName() == "password_dialog"), None)
        if dialog is None:
            QTimer.singleShot(20, look)
            return
        error = dialog.findChild(QLabel, "secret_value_error")
        seen.append((error.text(), error.property("role"), error.isVisible(),
                     dialog.findChild(object, "secret_value_text").toPlainText()) if error is not None else None)
        if len(seen) == 1:
            dialog.edit.setText("not-it-at-all")
            dialog.accept()
            QTimer.singleShot(20, look)
        else:
            dialog.reject()
    try:
        i18n.set_language("de")
        QTimer.singleShot(0, look)
        widgets.warn(page, "Nicht gestartet", STORE_WORDS, unlock=lambda: then.append(1))
        assert wait(lambda: len(seen) == 2)
    finally:
        i18n.set_language("en")
    for _ in range(5):
        qapp.processEvents()
    assert seen[0] is None, "the first question has no error line"
    text, role, visible, question = seen[1]
    assert text == "Nicht entsperrt: falsches Hauptpasswort" and role == "notice-error" and visible
    assert "ct1" in question and "entsperrt" not in question and "wrong" not in question
    assert then == [] and "ct1" in cli.locked
    page.deleteLater()
