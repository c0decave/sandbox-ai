"""Locked secrets: ONE password question, straight away (user 2026-12-25: "auch bei den secrets, nicht erst sagen OK oder
Entsperren, sondern System: Name secrets unlock password eingeben").

A warning whose text is the locked refusal used to be a message box with OK and Unlock…: only Unlock… asked for the
primary password. Now the password dialog comes up in its place (unlock_offer.offer): its title names the system whose
secrets it unlocks - "this computer" or the host's name -, its text the same with the password asked, nothing else.
Cancel does nothing more; a wrong password is said in the next question; once unlocked, what failed runs once. Where no
SandboxAI is there to unlock with, or the warning is about something else, the warning is shown as before."""
import os

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QPushButton, QWidget  # noqa: E402

from sandbox_ai_app import backend, i18n, secret_ask, unlock_offer, widgets  # noqa: E402
from test_secret_ask import PASSWORD, lock  # noqa: E402,F401
from test_unlock_everywhere_app import (  # noqa: E402,F401
    DRY_RUN_REFUSAL, LLM_WORDS, SENT_WORDS, STORE_WORDS, Page, board, buttons_of, cli, open_box, real_boxes, sai)

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def message_boxes():
    """The message boxes open now (a QMessageBox or the app's MessageDialog) - never the password dialog."""
    return [w for w in QApplication.topLevelWidgets() if w.isVisible() and (
        isinstance(w, QMessageBox) or w.objectName() == "message_dialog")]


@pytest.fixture
def asked(monkeypatch):
    """The password question, answered from a list (set .answers; None: Cancel). Each question is recorded with the
    message boxes that were open when it came: (title, text, accept, boxes)."""
    class Asked(list):
        answers = []
    record = Asked()

    def ask(parent, title, text, accept):
        record.append((str(title), str(text), str(accept), message_boxes()))
        return record.answers.pop(0) if record.answers else None
    monkeypatch.setattr(widgets, "ask_password", ask)
    return record


def unlocks(cli):
    return [h for h, a, _ in cli.log if a[:2] == ("secrets", "unlock")]


# -- a warning that says the secrets are locked: the password dialog instead -----------------------------------------

@pytest.mark.parametrize("words", [STORE_WORDS, LLM_WORDS])
def test_a_locked_warning_asks_the_password_at_once_names_the_host_and_runs_what_failed_once(
        qapp, sai, cli, wait, real_boxes, asked, words):
    lock(cli, "ct1")
    page = Page(sai)
    asked.answers = [PASSWORD]
    then = []
    widgets.warn(page, "Not started", "The launcher refuses: " + words, unlock=lambda: then.append(1))
    assert wait(lambda: then)
    qapp.processEvents()
    assert then == [1], "what failed runs once"
    (title, text, accept, boxes), = asked
    assert boxes == [], "no message box with OK and Unlock… before the password"
    assert "ct1" in title and "ct1" in text and title.startswith("Unlock secrets")
    assert unlocks(cli) == ["ct1"] and "ct1" not in cli.locked
    assert message_boxes() == [], "nothing else is shown"
    page.deleteLater()


def test_cancel_runs_nothing_again_and_shows_nothing_else(qapp, sai, cli, wait, real_boxes, asked):
    lock(cli, "ct1")
    page = Page(sai)
    asked.answers = [None]
    then = []
    widgets.warn(page, "Not started", STORE_WORDS, unlock=lambda: then.append(1))
    assert wait(lambda: asked)
    for _ in range(5):
        qapp.processEvents()
    assert then == [] and unlocks(cli) == [] and "ct1" in cli.locked
    assert message_boxes() == [] and asked[0][3] == []
    page.deleteLater()


def test_a_wrong_password_is_said_in_the_same_question_then_the_right_one_runs_what_failed_once(
        qapp, sai, cli, wait, real_boxes, asked):
    lock(cli, "ct1")
    page = Page(sai)
    asked.answers = ["wrong", PASSWORD]
    then = []
    widgets.warn(page, "Not started", STORE_WORDS, unlock=lambda: then.append(1))
    assert wait(lambda: then)
    assert len(asked) == 2 and then == [1]
    assert "Not unlocked" in asked[1][1] and asked[1][1].index("Not unlocked") < asked[1][1].index("ct1"), \
        "the error first"
    assert asked[0][0] == asked[1][0], "the same question again"
    assert all(boxes == [] for *_, boxes in asked)
    page.deleteLater()


def test_this_machines_store_is_named_this_computer(qapp, sai, cli, wait, real_boxes, asked):
    lock(cli)
    page = Page(sai, host="local")
    asked.answers = [PASSWORD]
    then = []
    widgets.warn(page, "Not started", STORE_WORDS, unlock=lambda: then.append(1))
    assert wait(lambda: then)
    title, text, _accept, _boxes = asked[0]
    assert title == "Unlock secrets - this computer" and "this computer" in text
    assert unlocks(cli) == ["local"]
    page.deleteLater()


def test_another_hosts_refusal_asks_for_that_hosts_password(qapp, sai, cli, wait, real_boxes, asked):
    lock(cli, "ct1")
    page = Page(sai, host="local")
    asked.answers = [PASSWORD]
    then = []
    widgets.warn(page, "Send the secret", "Not sent to ct1: " + SENT_WORDS, unlock=lambda: then.append(1))
    assert wait(lambda: then)
    assert asked[0][0] == "Unlock secrets - ct1" and asked[0][3] == []
    assert unlocks(cli) == ["ct1"]
    page.deleteLater()


@pytest.mark.parametrize("output", [
    "sandbox-ai resume: Session failed to start: the secrets are locked (encrypted with the primary password): "
    "sandbox-ai secrets unlock\nLog: /state/sessions/s1/supervisor.log\n",
    "sandbox-ai resume: Session failed to start: could not start\n" + STORE_WORDS + "\nLog: /l\n",
    "sandbox-ai resume: Session failed to start: could not start\nwarning: " + STORE_WORDS + "\nLog: /l\n"])
def test_a_failed_start_that_says_locked_anywhere_asks_the_password_at_once(
        qapp, sai, cli, wait, real_boxes, asked, output):
    lock(cli, "ct1")
    page = Page(sai)
    asked.answers = [PASSWORD]
    then = []
    widgets.warn(page, "Resume s1", output, unlock=lambda: then.append(1))
    assert wait(lambda: then)
    assert then == [1] and asked[0][3] == [] and unlocks(cli) == ["ct1"]
    page.deleteLater()


def test_without_a_repeat_the_unlock_is_said_as_done_never_do_it_again(qapp, sai, cli, wait, real_boxes, asked, monkeypatch):
    lock(cli, "ct1")
    page = Page(sai)
    asked.answers = [PASSWORD]
    notices = []
    from sandbox_ai_app import short_notices
    monkeypatch.setattr(short_notices, "short_notice", lambda parent, title, text, *a, **k: notices.append(text))
    widgets.warn(page, "Not copied", "Not copied: " + STORE_WORDS)
    assert wait(lambda: notices)
    assert notices[0] == "The secrets are unlocked." and asked[0][3] == []
    page.deleteLater()


def test_a_store_locked_again_right_after_its_unlock_is_shown_not_asked_again(qapp, sai, cli, wait, real_boxes, asked):
    """A key nothing can hold: unlocked, what failed fails locked again at once - said in its warning, never a loop of
    password questions."""
    lock(cli, "ct1")
    page = Page(sai)
    asked.answers = [PASSWORD, PASSWORD, PASSWORD]
    runs = []

    def again():
        runs.append(1)
        widgets.warn(page, "Not started", STORE_WORDS, unlock=again)
    widgets.warn(page, "Not started", STORE_WORDS, unlock=again)
    assert wait(lambda: open_box() is not None)
    for _ in range(5):
        qapp.processEvents()
    assert len(asked) == 1 and runs == [1], "asked once, run once"
    assert "Unlock…" not in buttons_of(open_box())
    page.deleteLater()


def test_other_warnings_and_no_sandbox_ai_keep_their_message_box(qapp, sai, wait, real_boxes, asked):
    page = Page(sai)
    widgets.warn(page, "Not started", "The launcher refuses: no such image")
    assert wait(lambda: open_box() is not None)
    assert "Unlock…" not in buttons_of(open_box()) and asked == []
    open_box().close()
    qapp.processEvents()
    plain = QWidget()
    widgets.warn(plain, "Not started", STORE_WORDS)
    assert wait(lambda: open_box() is not None)
    assert "Unlock…" not in buttons_of(open_box()) and asked == [], "nothing to unlock with: the warning as it was"
    page.deleteLater()
    plain.deleteLater()


def test_a_message_that_is_no_warning_asks_nothing(qapp, sai, wait, real_boxes, asked):
    page = Page(sai)
    widgets.inform(page, "Done", "Kept: the key of ct1.")
    assert wait(lambda: open_box() is not None)
    assert asked == []
    open_box().close()
    # (audit r6 F11, on purpose: a refusal said through an information box is a warning with its fix - the locked
    # store's words ask the password in its place, whatever kind of box the caller chose. Before: a box, no question)
    widgets.inform(page, "Done", STORE_WORDS)
    assert wait(lambda: len(asked) == 1) and "ct1" in asked[0][0] + asked[0][1]
    page.deleteLater()


# -- the Board: the dry run, a refused start, a key sent -------------------------------------------------------------

def test_a_dry_run_refused_as_locked_asks_the_password_at_once_and_runs_it_again(board, cli, wait, real_boxes, asked,
                                                                               monkeypatch):
    lock(cli)
    runs = []
    monkeypatch.setattr(board, "dry_run", lambda also=None: runs.append(also))
    asked.answers = [PASSWORD]
    board.dry_run_done((None, backend.Refusal(DRY_RUN_REFUSAL)), None, None, "the button")
    assert wait(lambda: runs) and runs == ["the button"]
    assert asked[0][3] == [] and asked[0][0] == "Unlock secrets - this computer"


def test_a_start_refused_as_locked_asks_the_password_at_once_and_starts_again(board, cli, wait, real_boxes, asked,
                                                                            monkeypatch):
    import re
    lock(cli)
    board.launcher_refusal = (re.sub(r"^agent-sandbox: ", "", DRY_RUN_REFUSAL), board.board.state(), board.host())
    board.ways, board.ways_state = [], None
    starts = []
    monkeypatch.setattr(board, "start", lambda embedded=False, session=None, recheck=True:
                        starts.append((embedded, session)))
    asked.answers = [PASSWORD]
    assert board.start_refused(False, None, recheck=False) is True
    assert wait(lambda: starts) and starts == [(False, None)]
    assert asked[0][3] == []


def test_the_boards_send_whose_own_store_is_locked_asks_this_computers_password_at_once(
        board, cli, wait, real_boxes, asked, monkeypatch):
    lock(cli)
    monkeypatch.setattr(board, "host", lambda: "ct1")
    monkeypatch.setattr(board, "check", lambda: None)
    monkeypatch.setattr(widgets, "confirm", lambda *a, **k: True)
    asked.answers = [PASSWORD]
    board.offer_send("KEY", "ct1", True)
    assert wait(lambda: unlocks(cli) == ["local"])
    assert asked[0][0] == "Unlock secrets - this computer" and asked[0][3] == []


# -- the question itself -----------------------------------------------------------------------------------------------

def test_the_question_names_the_system_and_is_short():
    assert unlock_offer.title("ct1") == "Unlock secrets - ct1"
    assert unlock_offer.title("local") == unlock_offer.title(None) == "Unlock secrets - this computer"
    assert unlock_offer.question("ct1") == "Primary password of the secrets on ct1:"
    assert unlock_offer.question("local") == "Primary password of the secrets on this computer:"
    assert unlock_offer.question("ct1", "Not unlocked: wrong primary password") == \
        "Not unlocked: wrong primary password\n\nPrimary password of the secrets on ct1:", "the error first"
    assert "\x1b" not in unlock_offer.title("ct1\x1b[31m"), "a host's name is shown printable"


@pytest.mark.parametrize("code, local, host", [
    ("de", "Geheimnisse entsperren - dieser Computer", "Geheimnisse entsperren - ct1"),
    ("pl", "Odblokuj sekrety - ten komputer", "Odblokuj sekrety - ct1"),
    ("fi", "Avaa salaisuuksien lukitus - tämä kone", "Avaa salaisuuksien lukitus - ct1")])
def test_the_question_in_every_language(code, local, host):
    try:
        i18n.set_language(code)
        assert unlock_offer.title("local") == local and unlock_offer.title("ct1") == host
        assert "ct1" in unlock_offer.question("ct1") and not unlock_offer.question("local").startswith("Primary")
    finally:
        i18n.set_language("en")


def test_the_real_dialog_comes_up_alone_with_the_host_and_cancel_runs_nothing(qapp, sai, cli, wait, real_boxes,
                                                                            monkeypatch):
    """No stand-in for ask_password: the app's own password dialog is the one window that comes up."""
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
        text = dialog.findChild(QtWidgets.QPlainTextEdit, "secret_value_text")
        seen.append((dialog.windowTitle(), text.toPlainText() if text is not None else "", message_boxes()))
        dialog.reject()
    QTimer.singleShot(0, look)
    widgets.warn(page, "Not started", STORE_WORDS, unlock=lambda: then.append(1))
    assert wait(lambda: seen)
    for _ in range(5):
        qapp.processEvents()
    (title, text, boxes), = seen
    assert title == "Unlock secrets - ct1" and "ct1" in text and boxes == []
    assert then == [] and unlocks(cli) == []
    page.deleteLater()


# -- the other places that ask the primary password to unlock: the same question ---------------------------------------

def test_the_secrets_tabs_unlock_asks_the_same_question(qapp, monkeypatch, wait, asked):
    from test_primary_password import LOCKED, FakeSai
    from sandbox_ai_app.credentials_page import CredentialsPage
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    page = CredentialsPage(FakeSai(LOCKED), lambda *a, **k: None)
    page.refresh()
    assert wait(lambda: page.protect_button.text() == "Unlock…")
    asked.answers = [None]
    page.protect_button.click()
    assert asked and asked[0][0] == "Unlock secrets - this computer"
    assert asked[0][1] == "Primary password of the secrets on this computer:"
    page.deleteLater()


def test_the_strip_of_its_own_dialog_says_whose_secrets_it_unlocks(qapp):
    strip = secret_ask.SecretStrip("ct1", "KEY", locked=True)
    dialog = secret_ask.SecretAskDialog(strip)
    assert dialog.windowTitle() == "Unlock secrets - ct1"
    plain = secret_ask.SecretAskDialog(secret_ask.SecretStrip("ct1", "KEY"))
    assert plain.windowTitle() == "Keep the secret"
    for one in (dialog, plain):
        one.deleteLater()
