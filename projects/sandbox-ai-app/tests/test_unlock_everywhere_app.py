"""Locked secrets: Unlock… offered wherever the app meets them (user 2026-12-14: "when the secrets are still locked you
cannot say 'unlock' in the app").

A command that needs a secret while the primary password's key is not held ends with `the secrets are locked ...:
sandbox-ai secrets unlock` (secret_store, the LLM endpoint and the SSH key each have their own words). On a terminal the
launcher asks itself; the app's background calls have none, so each place that shows such a failure offers Unlock…
(unlock_offer): the password asked hidden, `secrets unlock --password-stdin` on the host the command ran on, a wrong
password said and asked again, and what failed run once more. The commands are a stand-in that behaves as the CLI does
(test_secret_ask.Cli); the last tests run the real CLI in a home of their own."""
import os
import re
import socket
import time

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QPushButton, QWidget  # noqa: E402

from sandbox_ai_app import backend, secret_ask, unlock_offer, widgets  # noqa: E402
from test_secret_ask import PASSWORD, VALUE, Cli, lock, unlocking  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

STORE_WORDS = "sandbox-ai secrets: the secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock"
LLM_WORDS = ("sandbox-ai llm: LLM endpoint mine: the secret X is kept in the encrypted private files, and they are "
             "locked (nothing here holds the primary password's key): sandbox-ai secrets unlock")
SSH_WORDS = "the secret KEY cannot be read: the secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock (sandbox-ai secrets unlock)"


class Cli2(Cli):
    """test_secret_ask.Cli that also refuses a command that reads a secret (llm add, llm check ...) while locked."""

    def run(self, host, args, stdin):
        if args[:2] in (("llm", "add"), ("llm", "check"), ("llm", "models")) and host in self.locked:
            self.log.append((host, args, stdin))
            return 1, "", LLM_WORDS
        if args[:1] == ("claude",) and host in self.locked:
            self.log.append((host, args, stdin))
            return 1, "", "agent-sandbox: " + LLM_WORDS.split(": ", 1)[1]
        if args[:2] == ("secrets", "send"):  # (this machine reads it, then the host keeps it: secret_store.send)
            self.log.append((host, args, stdin))
            if host in self.locked:
                return 1, "", STORE_WORDS
            if args[3] in self.locked:
                return 1, "", f"sandbox-ai secrets: {args[3]} did not keep it: {STORE_WORDS}"
            return 0, f"{args[2]} sent to {args[3]}", ""
        return super().run(host, args, stdin)


@pytest.fixture
def cli():
    return Cli2()


@pytest.fixture
def sai(qapp, cli, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    one = backend.SandboxAI()
    monkeypatch.setattr(one, "call", lambda *args, timeout=60, input=None, **k: cli.run("local", tuple(args), input or ""))
    monkeypatch.setattr(one, "host_run", lambda host, *args, timeout=60, input=None, **k:
                        cli.run(host, tuple(args), input or ""))
    monkeypatch.setattr(one, "hosts_supported", lambda: True)
    return one


def typed(monkeypatch, *answers):
    """The password question answers each of ANSWERS in turn (None: Cancel); what was asked is returned."""
    asked, left = [], list(answers)
    monkeypatch.setattr(widgets, "ask_password", lambda parent, title, text, accept: (
        asked.append((title, text, accept)) or (left.pop(0) if left else None)))
    return asked


# -- what says "locked" ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("words", [STORE_WORDS, LLM_WORDS, SSH_WORDS,
                                   "this host's secret store is locked (sandbox-ai secrets unlock)"])
def test_every_wording_of_a_locked_store_is_recognised(words):
    assert backend.SandboxAI.locked_words(words) and unlock_offer.locked(words)
    assert unlock_offer.locked((1, "", words)) and unlock_offer.locked((None, words)) and unlock_offer.locked(ValueError(words))
    assert not unlock_offer.locked((0, "", words)), "a command that succeeded is no refusal"


@pytest.mark.parametrize("words", ["", None, "no primary password is set: sandbox-ai secrets password set",
                                   "the keyring is locked: unlock it", "wrong primary password",
                                   "sandbox-ai secrets unlock unlocks them (the page's help)"])
def test_other_failures_are_not_a_locked_store(words):
    assert not unlock_offer.locked(words) and not unlock_offer.locked((1, "", words or ""))


# -- the offer -------------------------------------------------------------------------------------------------------

def test_the_offer_asks_hidden_unlocks_on_the_host_and_repeats_what_failed_once(qapp, sai, cli, wait, monkeypatch):
    lock(cli, "ct1")
    asked, again = typed(monkeypatch, PASSWORD), []
    assert unlock_offer.retry_if_locked(None, sai, "ct1", (1, "", STORE_WORDS), lambda: again.append(1)) is True
    assert wait(lambda: again)
    assert len(asked) == 1 and asked[0][0] == "Primary password" and asked[0][2] == "Unlock"
    assert "(on ct1)" in asked[0][1] and "8 hours" in asked[0][1], asked
    assert [(h, a) for h, a, _ in cli.log if a[:2] == ("secrets", "unlock")] == [("ct1", ("secrets", "unlock", "--password-stdin"))]
    assert [s for _, a, s in cli.log if a[:2] == ("secrets", "unlock")] == [PASSWORD + "\n"], "on standard input only"
    assert not any(PASSWORD in " ".join(a) for _, a, _ in cli.log) and "ct1" not in cli.locked and again == [1]


def test_a_wrong_password_is_said_and_asked_again_a_right_one_goes_on(qapp, sai, cli, wait, monkeypatch):
    lock(cli)
    asked, again = typed(monkeypatch, "not-it-at-all", PASSWORD), []
    unlock_offer.offer(None, sai, "local", lambda: again.append(1))
    assert wait(lambda: again)
    assert len(asked) == 2 and "Not unlocked" in asked[1][1] and "wrong primary password" in asked[1][1], asked
    assert "Not unlocked" not in asked[0][1] and "not-it-at-all" not in asked[1][1]
    assert cli.count("secrets", "unlock") == 2 and "local" not in cli.locked


def test_cancel_unlocks_nothing_and_repeats_nothing(qapp, sai, cli, wait, monkeypatch):
    lock(cli)
    typed(monkeypatch, None)
    again = []
    assert unlock_offer.retry_if_locked(None, sai, "local", (1, "", LLM_WORDS), lambda: again.append(1))
    qapp.processEvents()
    time.sleep(0.05)
    qapp.processEvents()
    assert again == [] and cli.count("secrets", "unlock") == 0 and "local" in cli.locked


def test_a_failure_that_is_not_the_locked_store_is_not_offered_an_unlock(sai, monkeypatch):
    asked = typed(monkeypatch, PASSWORD)
    assert unlock_offer.retry_if_locked(None, sai, "local", (1, "", "refused"), lambda: None) is False
    assert unlock_offer.retry_if_locked(None, sai, "local", (0, "ok", ""), lambda: None) is False
    assert unlock_offer.retry_if_locked(None, None, "local", (1, "", STORE_WORDS), lambda: None) is False
    assert asked == []


def test_a_store_locked_again_right_after_an_unlock_is_not_asked_a_second_time(qapp, sai, cli, wait, monkeypatch):
    lock(cli)
    typed(monkeypatch, PASSWORD, PASSWORD)
    done = []
    unlock_offer.offer(None, sai, "local", lambda: done.append(1))
    assert wait(lambda: done)
    assert unlock_offer.retry_if_locked(None, sai, "local", (1, "", STORE_WORDS), lambda: None) is False


def test_an_older_host_without_password_stdin_is_told_to_update_it(qapp, sai, cli, wait, monkeypatch):
    lock(cli, "ct1")
    cli.old.add("ct1")
    monkeypatch.setattr(sai, "version", lambda: "0.2.77")
    shown = []
    monkeypatch.setattr(widgets, "warn", lambda parent, title, text, *a, **k: shown.append(text))
    typed(monkeypatch, PASSWORD)
    unlock_offer.offer(None, sai, "ct1", lambda: shown.append("then"))
    assert wait(lambda: shown)
    assert "update" in shown[0].lower() and "ct1" in shown[0] and "then" not in shown and PASSWORD not in shown[0]


# -- the worker threads: the question in the dialog that is open ----------------------------------------------------

def test_a_command_of_a_worker_that_ends_locked_asks_in_the_dialog_and_runs_again(sai, cli):
    secret_ask.install()
    try:
        lock(cli)
        seen = {}
        unlocking([PASSWORD], seen)
        result = unlock_offer.run_unlocking(sai, "local", "llm", "add", "mine", "-s", "X")
        assert result[0] == 0, result
        assert "locked" in seen["text"] and "this computer" in seen["text"]
        assert cli.count("llm", "add") == 2 and cli.count("secrets", "unlock") == 1
    finally:
        secret_ask.uninstall()


def test_the_same_with_the_questions_cancelled_the_refusal_comes_back_as_it_was(sai, cli):
    secret_ask.install()
    try:
        lock(cli, "ct1")
        unlocking(["wrong"], cancel_after=True)
        result = unlock_offer.run_unlocking(sai, "ct1", "llm", "check", "mine")
        assert result[0] == 1 and backend.SandboxAI.locked_words(result[2]) and cli.count("llm", "check") == 1
    finally:
        secret_ask.uninstall()


def test_without_a_window_to_ask_in_a_locked_command_comes_back_as_it_is(sai, cli):
    lock(cli)
    result = unlock_offer.run_unlocking(sai, "local", "llm", "add", "mine")
    assert result[0] == 1 and cli.count("llm", "add") == 1 and cli.count("secrets", "unlock") == 0


def test_a_stand_in_without_the_unlocking_run_is_called_as_before():
    class Plain:
        def host_run(self, host, *args, **kwargs):
            return 0, f"{host} {args}", ""
    assert unlock_offer.run_unlocking(Plain(), "ct1", "x", timeout=5) == (0, "ct1 ('x',)", "")


# -- every warning that says it ------------------------------------------------------------------------------------

def open_box():
    boxes = [w for w in QApplication.topLevelWidgets() if isinstance(w, (QMessageBox, QDialog)) and w.isVisible()
             and w.objectName() in ("message_dialog", "") and w.findChildren(QPushButton)]
    return boxes[-1] if boxes else None


def buttons_of(box):
    return [b.text() for b in box.findChildren(QPushButton) if b.isVisible()]


class Page(QWidget):
    """A page that works on host ct1 with a SandboxAI, as every page of the app."""

    def __init__(self, sai, host="ct1"):
        super().__init__()
        self.sai, self.chosen = sai, host

    def host(self):
        return self.chosen


@pytest.fixture
def real_boxes(qapp, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", None)
    yield
    for w in QApplication.topLevelWidgets():
        if isinstance(w, (QMessageBox, QDialog)) and w.isVisible():
            w.close()
    qapp.processEvents()


@pytest.mark.parametrize("words", [STORE_WORDS, LLM_WORDS])
def test_a_warning_that_says_the_secrets_are_locked_has_unlock_and_it_unlocks_the_pages_host(
        qapp, sai, cli, wait, monkeypatch, real_boxes, words):
    lock(cli, "ct1")
    page = Page(sai)
    asked, then = typed(monkeypatch, PASSWORD), []
    widgets.warn(page, "Not started", "The launcher refuses: " + words, unlock=lambda: then.append(1))
    assert wait(lambda: open_box() is not None)
    box = open_box()
    assert "Unlock…" in buttons_of(box) and "OK" in buttons_of(box)
    next(b for b in box.findChildren(QPushButton) if b.text() == "Unlock…").click()
    assert wait(lambda: then)
    assert [h for h, a, _ in cli.log if a[:2] == ("secrets", "unlock")] == ["ct1"] and "ct1" not in cli.locked
    page.deleteLater()


def test_a_warning_of_something_else_has_no_unlock_and_a_plain_unlock_says_to_do_it_again(
        qapp, sai, cli, wait, monkeypatch, real_boxes):
    page = Page(sai)
    widgets.warn(page, "Not started", "The launcher refuses: no such image")
    assert wait(lambda: open_box() is not None)
    assert "Unlock…" not in buttons_of(open_box())
    open_box().close()
    qapp.processEvents()
    lock(cli, "ct1")
    typed(monkeypatch, PASSWORD)
    notices = []
    from sandbox_ai_app import short_notices
    monkeypatch.setattr(short_notices, "short_notice", lambda parent, title, text, *a, **k: notices.append(text))
    widgets.warn(page, "Not copied", "Not copied: " + STORE_WORDS)  # (no repeat given)
    assert wait(lambda: open_box() is not None)
    next(b for b in open_box().findChildren(QPushButton) if b.text() == "Unlock…").click()
    assert wait(lambda: notices)
    assert "do it again" in notices[0]
    page.deleteLater()


def test_a_message_that_is_no_warning_gets_no_unlock(qapp, sai, wait, real_boxes):
    page = Page(sai)
    widgets.inform(page, "Done", STORE_WORDS)
    assert wait(lambda: open_box() is not None)
    assert "Unlock…" not in buttons_of(open_box())
    page.deleteLater()


def test_without_a_sandbox_ai_to_unlock_with_a_warning_has_no_unlock(qapp, wait, real_boxes):
    plain = QWidget()
    widgets.warn(plain, "Not started", STORE_WORDS)
    assert wait(lambda: open_box() is not None)
    assert "Unlock…" not in buttons_of(open_box())
    plain.deleteLater()



# -- whose store it is (review 0.2.81 d): a refusal passed on from another host, a command of this machine on a page
#    of another host -------------------------------------------------------------------------------------------------

SENT_WORDS = "sandbox-ai secrets: ct1 did not keep it: " + STORE_WORDS


def test_the_store_a_refusal_is_about_is_the_one_it_names_else_the_one_its_command_ran_on():
    assert unlock_offer.store_host(STORE_WORDS, "ct2") == "ct2" and unlock_offer.store_host(LLM_WORDS, "local") == "local"
    assert unlock_offer.store_host(SENT_WORDS, "local") == "ct1", "a send passes on the refusal of the host it sent to"
    assert unlock_offer.store_host("Not sent to ct1: ct1 did not keep it: " + STORE_WORDS, "local") == "ct1"
    assert unlock_offer.store_host("the secrets are locked on this machine: KEY was not sent", "ct1") == "local"
    assert unlock_offer.store_host("the secrets are locked on ct3 (encrypted with the primary password): KEY was not "
                                   "kept (the primary password was not typed)", "local") == "ct3"
    assert unlock_offer.store_host("", None) == "local" and unlock_offer.store_host(None, "") == "local"


def test_a_warning_that_passes_on_another_hosts_locked_store_unlocks_that_host_not_the_pages(
        qapp, sai, cli, wait, monkeypatch, real_boxes):
    """The Credentials page with This machine chosen sent a secret to ct1, whose store is locked: Unlock… asked for
    this machine's password - the store the secret had just been read from - and ct1 stayed locked."""
    lock(cli, "ct1")
    page = Page(sai, host="local")
    asked, then = typed(monkeypatch, PASSWORD), []
    widgets.warn(page, "Send the secret", "Not sent to ct1: " + SENT_WORDS, unlock=lambda: then.append(1))
    assert wait(lambda: open_box() is not None)
    next(b for b in open_box().findChildren(QPushButton) if b.text() == "Unlock…").click()
    assert wait(lambda: then)
    assert [h for h, a, _ in cli.log if a[:2] == ("secrets", "unlock")] == ["ct1"] and "ct1" not in cli.locked
    assert "(on ct1)" in asked[0][1], "the question names the host whose password is typed"
    page.deleteLater()


def test_the_unlock_beside_a_message_about_another_hosts_store_unlocks_that_host(qapp, sai, cli, wait, monkeypatch):
    lock(cli, "ct1")
    page = Page(sai, host="local")
    button = unlock_offer.UnlockButton(page, None, parent=page)
    assert button.show_for("Not sent to ct1: ct1 did not keep it: " + STORE_WORDS)
    asked = typed(monkeypatch, PASSWORD)
    button.ask()
    assert wait(lambda: cli.count("secrets", "unlock") == 1)
    assert [h for h, a, _ in cli.log if a[:2] == ("secrets", "unlock")] == ["ct1"] and "(on ct1)" in asked[0][1]
    assert button.show_for(STORE_WORDS), "its own host's again"
    typed(monkeypatch, PASSWORD)
    lock(cli)
    button.ask()
    assert wait(lambda: cli.count("secrets", "unlock") == 2)
    assert [h for h, a, _ in cli.log if a[:2] == ("secrets", "unlock")][-1] == "local"
    page.deleteLater()


def test_a_send_from_this_machine_asks_about_the_store_that_is_locked_and_sends_again(sai, cli, monkeypatch):
    """unlock_offer.send_unlocking: this machine's store locked - asked here; the host's - asked there (never the
    page's host by default); then sent once more."""
    asker = secret_ask.install()
    try:
        for locked_host in ("local", "ct1"):
            cli.log.clear()
            backend.SandboxAI.UNLOCKED_AT.clear()
            lock(cli, locked_host)
            seen = {}
            unlocking([PASSWORD], seen)
            assert unlock_offer.send_unlocking(sai, "KEY", "ct1")[0] == 0
            assert [h for h, a, _ in cli.log if a[:2] == ("secrets", "unlock")] == [locked_host]
            assert cli.count("secrets", "send") == 2 and locked_host not in cli.locked
            assert ("this computer" in seen["text"]) == (locked_host == "local"), seen["text"]
    finally:
        secret_ask.uninstall()
        assert asker is not None


def test_a_stand_in_without_send_secret_sends_with_the_command_as_before():
    ran = []

    class Plain:
        def call(self, *args, **kwargs):
            ran.append((args, kwargs))
            return 0, "sent", ""
    assert unlock_offer.send_unlocking(Plain(), "KEY", "ct1", replace=True) == (0, "sent", "")
    assert ran == [(("secrets", "send", "KEY", "ct1", "--yes", "--replace"), {"timeout": 180})]


# -- the Board: the launcher's check, the dry run, a refused start ----------------------------------------------------

@pytest.fixture
def board(qapp, tmp_path, monkeypatch, sai, cli):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    (tmp_path / "runtime").mkdir()
    (tmp_path / "cwd").mkdir()
    monkeypatch.chdir(tmp_path / "cwd")
    from sandbox_ai_app.board_view import BoardPage
    page = BoardPage(sai, lambda *a, **kw: None, lambda: {"board_grid": 20})
    yield page
    page.deleteLater()


DRY_RUN_REFUSAL = "agent-sandbox: " + LLM_WORDS.split(": ", 1)[1]


def verdict_of(page, message, plan=None):
    page.checking_state = page.board.state()
    page.check_token += 1
    page.checked(page.check_token, (plan, message), None, "local")


def test_the_boards_check_that_is_refused_as_locked_offers_unlock_then_checks_again(board, cli, wait, monkeypatch):
    lock(cli)
    checks = []
    monkeypatch.setattr(board, "check", lambda: checks.append(True))
    verdict_of(board, backend.Refusal(DRY_RUN_REFUSAL))
    assert not board.unlock_button.isHidden() and board.unlock_button.text() == "Unlock…"
    assert "secrets unlock" in board.unlock_button.toolTip()
    asked = typed(monkeypatch, PASSWORD)
    board.unlock_button.click()
    assert wait(lambda: checks)
    assert asked and "this computer" not in asked[0][1] and cli.count("secrets", "unlock") == 1
    verdict_of(board, "", plan={"agent": "claude"})
    assert board.unlock_button.isHidden(), "the launcher accepts the board: no Unlock…"


def test_a_refusal_that_is_not_the_locked_store_has_no_unlock_on_the_board(board):
    verdict_of(board, backend.Refusal("agent-sandbox: no LLM endpoint mine"))
    assert board.unlock_button.isHidden()


def test_the_unlock_of_a_board_on_another_host_is_that_hosts(board, cli, wait, monkeypatch):
    lock(cli, "ct1")
    monkeypatch.setattr(board, "host", lambda: "ct1")
    monkeypatch.setattr(board, "check", lambda: None)
    verdict_of(board, backend.Refusal(DRY_RUN_REFUSAL))
    typed(monkeypatch, PASSWORD)
    board.unlock_button.click()
    assert wait(lambda: cli.count("secrets", "unlock") == 1)
    assert [h for h, a, _ in cli.log if a[:2] == ("secrets", "unlock")] == ["ct1"]



def test_the_boards_send_of_a_key_whose_own_store_is_locked_unlocks_this_machine_not_the_starts_host(
        board, cli, wait, monkeypatch, real_boxes):
    """The start runs on ct1, this machine keeps the key and its store is locked: `secrets send` (a command of this
    machine) said so, and the warning's Unlock… asked for ct1's password and unlocked ct1."""
    lock(cli)
    monkeypatch.setattr(board, "host", lambda: "ct1")
    monkeypatch.setattr(board, "check", lambda: None)
    monkeypatch.setattr(widgets, "confirm", lambda *a, **k: True)  # "Send it"
    asked = typed(monkeypatch, PASSWORD)
    board.offer_send("KEY", "ct1", True)
    assert wait(lambda: open_box() is not None)
    assert "Not sent" in "".join(label.text() for label in open_box().findChildren(QtWidgets.QLabel))
    next(b for b in open_box().findChildren(QPushButton) if b.text() == "Unlock…").click()
    assert wait(lambda: cli.count("secrets", "unlock") == 1)
    assert [h for h, a, _ in cli.log if a[:2] == ("secrets", "unlock")] == ["local"] and "local" not in cli.locked
    assert "(on ct1)" not in asked[0][1]


def test_a_dry_run_refused_as_locked_unlocks_and_runs_the_dry_run_again(
        board, cli, wait, monkeypatch, real_boxes):
    lock(cli)
    runs = []
    monkeypatch.setattr(board, "dry_run", lambda also=None: runs.append(also))
    board.dry_run_done((None, backend.Refusal(DRY_RUN_REFUSAL)), None, None, "the button")
    assert wait(lambda: open_box() is not None)
    assert "Unlock…" in buttons_of(open_box())
    typed(monkeypatch, PASSWORD)
    next(b for b in open_box().findChildren(QPushButton) if b.text() == "Unlock…").click()
    assert wait(lambda: runs) and runs == ["the button"], "the same dry run, for the same button"


def test_a_start_the_launcher_refused_as_locked_unlocks_and_starts_again(board, cli, wait, monkeypatch, real_boxes):
    lock(cli)
    board.launcher_refusal = (re.sub(r"^agent-sandbox: ", "", DRY_RUN_REFUSAL), board.board.state(), board.host())
    board.ways, board.ways_state = [], None
    starts = []
    monkeypatch.setattr(board, "start", lambda embedded=False, session=None, recheck=True: starts.append((embedded, session)))
    assert board.start_refused(False, None, recheck=False) is True
    assert wait(lambda: open_box() is not None)
    typed(monkeypatch, PASSWORD)
    next(b for b in open_box().findChildren(QPushButton) if b.text() == "Unlock…").click()
    assert wait(lambda: starts) and starts == [(False, None)]


# -- the Secrets tab: Unlock… for every host, also when the status could not be read --------------------------------

from test_primary_password import LOCKED, FakeSai as TabSai  # noqa: E402


class UnreadableSai(TabSai):
    """A host whose `secrets status` does not answer (a timeout, an odd answer) - the unlock itself works."""

    def __init__(self, protection, broken=True, fail_with="no answer within 60 s"):
        super().__init__(protection)
        self.broken, self.fail_with = broken, fail_with

    def secrets_protection(self, host="local"):
        if self.broken:
            raise ValueError(self.fail_with)
        return super().secrets_protection(host)

    def secrets_unlock(self, password, host="local"):
        found = super().secrets_unlock(password, host)
        if found[0] == 0:
            self.broken = False
        return found


@pytest.fixture
def tab(qapp, monkeypatch, wait):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    pages = []

    def build(fake):
        from sandbox_ai_app.credentials_page import CredentialsPage
        page = CredentialsPage(fake, lambda *a, **k: None)
        pages.append(page)
        page.refresh()
        assert wait(lambda: "asking" not in page.store_label.text() and page.store_label.text() != "")
        return page
    yield build
    for page in pages:
        page.deleteLater()


def test_the_secrets_tab_offers_unlock_when_what_protects_the_secrets_could_not_be_read(tab, wait, monkeypatch):
    page = tab(UnreadableSai(LOCKED))
    assert "not known" in page.store_label.text()
    assert page.protect_button.isEnabled() and page.protect_button.text() == "Unlock…", "not disabled, not hidden"
    monkeypatch.setattr(widgets, "AUTO_SECRET", "the right password")
    page.protect_button.click()
    assert wait(lambda: page.protect_button.text() == "Lock" and "unlocked" in page.store_label.text())
    assert page.sai.calls[-1] == ("unlock", "the right password", "local")


def test_the_secrets_tab_of_a_host_whose_status_failed_unlocks_that_host(tab, wait, monkeypatch):
    page = tab(TabSai(LOCKED))
    page.hosts.changed.emit("ct1")  # (the chooser's host: ct1's status is read now)
    page.sai.protection = None
    page.protections.pop("ct1", None)
    page.protection_unread.add("ct1")
    monkeypatch.setattr(page, "host", lambda: "ct1")
    page.show_protection("ct1")
    assert page.protect_button.isEnabled() and page.protect_button.text() == "Unlock…"
    monkeypatch.setattr(widgets, "AUTO_SECRET", "the right password")
    page.protect_button.click()
    assert wait(lambda: page.sai.calls and page.sai.calls[-1][0] == "unlock")
    assert page.sai.calls[-1][2] == "ct1"


def test_a_host_that_is_read_and_has_no_primary_password_still_offers_nothing_to_unlock(tab):
    page = tab(TabSai({"backend": "keyring", "password": False, "locked": None, "left": None, "plain": 0,
                       "encrypted": 0}))
    assert not page.protect_button.isEnabled(), "the keyring encrypts them: no password to type"


def test_a_status_with_a_password_and_no_word_on_locked_still_offers_unlock(tab):
    page = tab(TabSai({"backend": "file", "password": True, "locked": None, "left": None, "plain": 0, "encrypted": 1}))
    assert page.protect_button.isEnabled() and page.protect_button.text() == "Unlock…"


def test_a_credentials_read_that_ends_locked_makes_unlock_the_button_when_the_status_is_not_known(tab, wait):
    page = tab(UnreadableSai(LOCKED))
    page.protections.clear()
    page.protection_unread.clear()
    page.locked_said("local", "Not read: " + STORE_WORDS)
    assert page.protect_button.isEnabled() and page.protect_button.text() == "Unlock…"


def test_a_message_of_a_tab_that_says_locked_has_unlock_beside_it_and_other_messages_do_not(tab, wait, monkeypatch):
    page = tab(TabSai(LOCKED))
    git = page.git
    git.message.setText("Not done: " + STORE_WORDS)
    assert not git.unlock_button.isHidden()
    git.message.setText("Not done: the token is wrong")
    assert git.unlock_button.isHidden()
    git.message.setText("Not done: " + LLM_WORDS)
    monkeypatch.setattr(widgets, "AUTO_SECRET", "the right password")
    git.unlock_button.click()
    assert wait(lambda: page.sai.calls and page.sai.calls[-1][0] == "unlock")


# -- the LLM page: a server whose key is kept already, a check, the status ------------------------------------------

from test_secret_ask import drive, fill_llm, llm  # noqa: E402,F401


def test_an_llm_server_added_with_a_key_that_is_kept_already_unlocks_in_its_dialog_and_is_added(
        llm, sai, cli, monkeypatch):
    secret_ask.install()
    try:
        lock(cli)
        monkeypatch.setattr(sai, "secret_exists", lambda name, host="local": True)

        def fill(dialog):
            fill_llm(dialog)
            dialog.value.setText("")  # (the secret is kept: its name only)
        made = drive(monkeypatch, fill)
        seen = {}
        unlocking([PASSWORD], seen)
        llm.add()
        assert seen["parent"] is made[0], "the question is inside the LLM dialog"
        assert cli.count("llm", "add") == 2 and cli.count("secrets", "unlock") == 1 and made[0].saved
        assert "local" not in cli.locked
    finally:
        secret_ask.uninstall()


def test_an_llm_server_the_human_does_not_unlock_for_says_why_it_was_not_added(llm, sai, cli, monkeypatch):
    secret_ask.install()
    try:
        lock(cli)
        monkeypatch.setattr(sai, "secret_exists", lambda name, host="local": True)

        def fill(dialog):
            fill_llm(dialog)
            dialog.value.setText("")
        made = drive(monkeypatch, fill)
        unlocking([], cancel_after=True)
        llm.add()
        assert cli.count("llm", "add") == 1 and not made[0].saved
        assert "secrets unlock" in made[0].note.text() or "locked" in made[0].note.text(), made[0].note.text()
        made[0].reject()
        made[0].deleteLater()
    finally:
        secret_ask.uninstall()


def test_the_llm_pages_status_that_cannot_be_read_for_a_locked_key_has_unlock_beside_it(llm, sai, cli, wait, monkeypatch):
    lock(cli)
    llm.entries = [{"name": "mine"}]
    llm.loaded_host = "local"
    shown = {"mine": {"reachable": False, "error": LLM_WORDS.split(": ", 1)[1], "loaded": None, "usage": {},
                      "not_reported": [], "read_at": "", "limits": None}}
    llm.statuses, llm.status_host = shown, "local"
    llm.show_statuses()
    assert not llm.unlock_status.isHidden() and "locked" in llm.server_status.text()
    monkeypatch.setattr(llm, "read_status", lambda host=None: reads.append(1))
    reads = []
    typed(monkeypatch, PASSWORD)
    llm.unlock_status.click()
    assert wait(lambda: reads)
    llm.statuses = {"mine": dict(shown["mine"], reachable=True, error=None, loaded=[], kind="lmstudio")}
    llm.show_statuses()
    assert llm.unlock_status.isHidden()


def test_the_llm_check_that_ends_locked_unlocks_in_the_dialog_and_runs_again(llm, sai, cli, wait, monkeypatch):
    secret_ask.install()
    try:
        lock(cli)
        seen = {}
        unlocking([PASSWORD], seen)
        monkeypatch.setattr(llm, "checked", lambda host, name, result, error: seen.update(result=result))
        llm.run_check("local", "mine", None)
        assert wait(lambda: "result" in seen)
        assert seen["result"][0] == 0 and cli.count("llm", "check") == 2 and cli.count("secrets", "unlock") == 1
    finally:
        secret_ask.uninstall()


# -- a session's copy or move, an MCP server's copy ------------------------------------------------------------------

def at_once(function, *args, done, **kw):
    try:
        result = function(*args)
    except Exception as exc:  # noqa: BLE001 - as background hands it on
        done(None, exc)
        return
    done(result, None)


def test_a_session_copy_that_ends_locked_has_unlock_in_the_dialog_and_runs_the_same_check_again(
        qapp, sai, cli, wait, monkeypatch):
    from sandbox_ai_app import session_transfer
    monkeypatch.setattr(session_transfer, "background", at_once)
    monkeypatch.setattr(sai, "host_entries", lambda: [{"name": "local", "kind": "local"},
                                                      {"name": "ct1", "kind": "ssh", "ssh": "admin@192.0.2.10"}])
    monkeypatch.setattr(sai, "session_transfer_plan", lambda name: {"folders": [], "files": []}, raising=False)
    dialog = session_transfer.SessionTransferDialog(None, sai, "web")
    try:
        runs = []
        monkeypatch.setattr(dialog, "run", lambda check=False: runs.append(check))
        lock(cli)
        dialog.running = True
        dialog.ran("ct1", True, (1, "", STORE_WORDS), None)
        assert not dialog.unlock_button.isHidden() and "failed" in dialog.status.text()
        typed(monkeypatch, PASSWORD)
        dialog.unlock_button.click()
        assert wait(lambda: runs) and runs == [True], "the check, as it was asked"
        assert [h for h, a, _ in cli.log if a[:2] == ("secrets", "unlock")] == ["local"]
        dialog.running = True
        dialog.ran("ct1", False, (1, "", "refused for another reason"), None)
        assert dialog.unlock_button.isHidden()
    finally:
        dialog.deleteLater()


def test_an_mcp_copy_check_that_cannot_read_a_locked_secret_has_unlock_and_checks_again(qapp, sai, cli, wait, monkeypatch):
    from sandbox_ai_app import mcp_copy_view
    monkeypatch.setattr(mcp_copy_view, "background", at_once)
    monkeypatch.setattr(sai, "host_entries", lambda: [{"name": "local", "kind": "local"},
                                                      {"name": "ct1", "kind": "ssh", "ssh": "admin@192.0.2.10"}])
    monkeypatch.setattr(sai, "host_mcp_elsewhere", lambda target: [
        ("local", [{"name": "own", "kind": "image", "catalog": "own (mcp.json)"}], None)])
    monkeypatch.setattr(sai, "host_mcp_copy_check", lambda *a, **k: (_ for _ in ()).throw(ValueError(STORE_WORDS)))
    dialog = mcp_copy_view.McpCopyDialog(None, sai, "ct1")
    try:
        dialog.check()
        assert "Not checked" in dialog.plan.toPlainText() and not dialog.unlock_button.isHidden()
        checks = []
        monkeypatch.setattr(dialog, "check", lambda *a, **k: checks.append(1))
        lock(cli)
        typed(monkeypatch, PASSWORD)
        dialog.unlock_button.click()
        assert wait(lambda: checks)
        assert [h for h, a, _ in cli.log if a[:2] == ("secrets", "unlock")] == ["local"], "the source host's secrets"
    finally:
        dialog.deleteLater()


# -- "Preparing the start": what could not be made because the secrets are locked ----------------------------------

def test_preparing_the_start_that_failed_locked_offers_unlock_then_goes_on_with_the_check(qapp, monkeypatch):
    """The quick steps (no terminal tab): `mcp add` of a server whose variable is a kept secret ends locked. The message
    of what could not be made carries Unlock…, which runs the check (and the start that waited) once more."""
    import test_prepare_progress as P
    from sandbox_ai_app import prerequisites, terminal
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, ""))
    monkeypatch.setattr(prerequisites, "background", at_once)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])

    class LockedSai(P.FakeSai):
        def host_run(self, host, *args, timeout=None):
            self.ran.append((host, args))
            return (1, "", STORE_WORDS) if args[:2] == ("mcp", "add") else (0, "done", "")

    page = P.Page(LockedSai("unused", terminal_setting="window"))
    shown, checks, started = [], [], []
    monkeypatch.setattr(prerequisites, "warn", lambda parent, title, text, *a, unlock=None, **k:
                        shown.append((title, text, unlock)))
    monkeypatch.setattr(page, "check_prerequisites", lambda then=None, why="start": checks.append((then, why)) or True)
    page.provide({"--mcp": ["fetch"]}, [], "local", ("local", "{}"), lambda: started.append(True), "start",
                 context="local", agent="claude")
    (title, text, unlock), = shown
    assert title == "Preparing the start" and "locked" in text and callable(unlock), shown
    assert started == [] and checks == []
    unlock()
    assert len(checks) == 1 and checks[0][1] == "start" and checks[0][0] is not None, "checked again, the start waiting"
    page.deleteLater()


def test_preparing_the_start_that_failed_for_another_reason_offers_no_unlock(qapp, monkeypatch):
    import test_prepare_progress as P
    from sandbox_ai_app import prerequisites, terminal
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, ""))
    monkeypatch.setattr(prerequisites, "background", at_once)
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])

    class FailedSai(P.FakeSai):
        def host_run(self, host, *args, timeout=None):
            return (1, "", "no space left") if args[:2] == ("mcp", "add") else (0, "done", "")
    page = P.Page(FailedSai("unused", terminal_setting="window"))
    shown = []
    monkeypatch.setattr(prerequisites, "warn", lambda parent, title, text, *a, unlock=None, **k:
                        shown.append(unlock))
    page.provide({"--mcp": ["fetch"]}, [], "local", ("local", "{}"), None, "start", context="local", agent="claude")
    assert shown == [None]
    page.deleteLater()


# -- the real command line, a store locked for real --------------------------------------------------------------------

from test_primary_password import home  # noqa: E402,F401


def locked_llm_home(sai, url="http://10.0.0.5:1234"):
    """A real store with a primary password, a secret, an LLM server (URL) whose key it is - then locked."""
    assert sai.secrets_new_password(PASSWORD)[0] == 0
    assert sai.set_secret("MINE_KEY", VALUE)[0] == 0
    status, out, err = sai.call("llm", "add", "mine", "-k", "lmstudio", "-u", url, "-s", "MINE_KEY",
                                "-m", "m")
    assert status == 0, err
    assert sai.secrets_lock()[0] == 0


START = ("claude", "--llm", "mine", "--dry-run")


def test_the_real_launchers_refusal_of_a_locked_key_is_what_the_app_recognises(home):
    _, sai = home
    # A server that answers (on loopback): `llm check` reaches the key only once the port answers - an address no one
    # answers timed out first on GitHub's runners and the check never came to the key (CI 0.2.81).
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(8)
    try:
        locked_llm_home(sai, f"http://127.0.0.1:{listener.getsockname()[1]}")
        refusal_is_recognised(sai)
    finally:
        listener.close()


def refusal_is_recognised(sai):
    status, out, err = sai.call(*START, timeout=120)
    assert status != 0 and sai.secrets_locked((status, out, err)), (out, err)
    assert unlock_offer.locked(backend.parse_dry_run(status, out, err)), "also as the dry run's refusal"
    status, out, err = sai.call("llm", "check", "mine", timeout=120)
    assert sai.secrets_locked((status, out, err)), (out, err)
    status, out, err = sai.call("secrets", "list")
    assert status == 0 and "MINE_KEY" in out, "the names are listed while locked"


def test_a_real_locked_command_is_unlocked_in_the_dialog_and_run_again(home, monkeypatch):
    _, sai = home
    locked_llm_home(sai)
    asks = []

    def asker(host, name, unlock=None):
        asks.append(host)
        words, final = unlock(PASSWORD)
        return ("unlocked", None) if words is None else None
    monkeypatch.setattr(sai, "secret_asker", asker, raising=False)
    status, out, err = unlock_offer.run_unlocking(sai, "local", *START, timeout=120)
    assert asks == ["local"] and not sai.secrets_locked((status, out, err)), (out, err)
    assert sai.secrets_protection()["locked"] is False
    # a wrong password never unlocks, and the refusal comes back as it was
    sai.secrets_lock()
    sai.UNLOCKED_AT.clear()
    monkeypatch.setattr(sai, "secret_asker", lambda host, name, unlock=None: (
        ("unlocked", None) if unlock("not-" + PASSWORD)[0] is None else None), raising=False)
    status, out, err = unlock_offer.run_unlocking(sai, "local", *START, timeout=120)
    assert sai.secrets_locked((status, out, err)) and sai.secrets_protection()["locked"] is True


def test_in_a_terminal_tab_the_launcher_asks_for_the_password_itself_and_goes_on(home):
    """A start's terminal tab is a real pseudo-terminal with a controlling terminal (pty_bridge.Pty): the launcher finds a
    terminal, asks for the primary password there (not shown) and the start goes on - no Unlock… is needed in the tab."""
    from sandbox_ai_app.pty_bridge import Pty
    _, sai = home
    locked_llm_home(sai)
    pty = Pty(sai.command(*START), cols=120, rows=30)
    try:
        seen, sent, deadline = b"", False, time.monotonic() + 90
        while time.monotonic() < deadline:
            chunk = pty.read()
            if chunk is None:
                break
            seen += chunk
            if not sent and b"not shown" in seen:
                sent = pty.write((PASSWORD + "\n").encode()) == 0 or True
            if not chunk:
                time.sleep(0.02)
        assert b"Primary password" in seen and b"not shown" in seen, seen[-400:]
        assert pty.wait(30) == 0, seen[-600:]
        assert b'"agent"' in seen and PASSWORD.encode() not in seen.replace(b"\r", b""), "typed hidden, never echoed"
    finally:
        pty.close()
    assert sai.secrets_protection()["locked"] is False, "and the secrets stay unlocked for the session"


# -- a session's duplicate, export and import --------------------------------------------------------------------------

@pytest.mark.parametrize("kind", ["duplicate", "export", "import"])
def test_the_state_dialogs_offer_unlock_when_the_command_ended_locked_and_run_again(qapp, sai, cli, wait, monkeypatch, kind):
    from sandbox_ai_app import session_state_dialogs as D
    dialog = {"duplicate": lambda: D.DuplicateDialog(None, sai, "web"), "export": lambda: D.StateExportDialog(None, sai, "web"),
              "import": lambda: D.ImportDialog(None, sai)}[kind]()
    try:
        runs = []
        if kind == "import":
            monkeypatch.setattr(dialog, "run", lambda check: runs.append(check))
            dialog.ran(True, None, ValueError(STORE_WORDS))
        else:
            monkeypatch.setattr(dialog.go_button, "click", lambda: runs.append(True))
            dialog.ran(None, ValueError(STORE_WORDS))
        assert not dialog.unlock_button.isHidden()
        lock(cli)
        typed(monkeypatch, PASSWORD)
        dialog.unlock_button.click()
        assert wait(lambda: runs)
        assert runs == ([True] if kind == "import" else [True]) and [
            h for h, a, _ in cli.log if a[:2] == ("secrets", "unlock")] == ["local"]
        if kind == "import":
            dialog.ran(True, {"name": "x"}, None)
        else:
            dialog.ran({"name": "x"} if kind == "duplicate" else {"files": 1, "bytes": 2, "path": "/x"}, None)
        assert dialog.unlock_button.isHidden()
    finally:
        dialog.deleteLater()


@pytest.mark.parametrize("output", [
    # the cause itself is the locked store: failure.split puts it into the reason, not the body (review 0.2.83)
    "sandbox-ai resume: Session failed to start: the secrets are locked (encrypted with the primary password): "
    "sandbox-ai secrets unlock\nLog: /state/sessions/s1/supervisor.log\n",
    # a body line says it
    "sandbox-ai resume: Session failed to start: could not start\n" + STORE_WORDS + "\nLog: /l\n",
    # a warning below the reason says it
    "sandbox-ai resume: Session failed to start: could not start\nwarning: " + STORE_WORDS + "\nLog: /l\n"])
def test_a_failed_start_has_unlock_whether_the_reason_the_body_or_a_warning_says_the_store_is_locked(
        qapp, sai, cli, wait, monkeypatch, real_boxes, output):
    lock(cli, "ct1")
    page = Page(sai)
    asked, then = typed(monkeypatch, PASSWORD), []
    widgets.warn(page, "Resume s1", output, unlock=lambda: then.append(1))
    assert wait(lambda: open_box() is not None)
    box = open_box()
    assert "Unlock…" in buttons_of(box)
    next(b for b in box.findChildren(QPushButton) if b.text() == "Unlock…").click()
    assert wait(lambda: then)
    assert [h for h, a, _ in cli.log if a[:2] == ("secrets", "unlock")] == ["ct1"]
    page.deleteLater()
