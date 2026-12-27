"""No primary password where a secret is to be kept (user 2026-12-10): the app asks in the dialog itself - set a primary
password now, store unencrypted, or cancel (everything typed stays) - instead of showing the command line's words.

`sandbox-ai secrets set` ends with the exit status 3 then (sandbox-ai secret_store.EXIT_NO_PASSWORD); SandboxAI.set_secret
asks (secret_ask.Asker) and repeats only the store. Each dialog is driven through its real save path, the commands a
stand-in that behaves as the CLI does: no real secret, no real home."""
import json
import threading

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from sandbox_ai_app import backend, credentials_page, llm_page, secret_ask, vpn_page, widgets  # noqa: E402

import os  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

VALUE = "value-typed-in-the-test-" + os.urandom(6).hex()  # (a made-up value: never a real key)
PASSWORD = "pw-" + os.urandom(6).hex()  # (a made-up primary password)


class Cli:
    """What `sandbox-ai` answers on each host: a store without a primary password refuses `secrets set` (status 3)
    unless --plain; `secrets password set --password-stdin` sets one; llm add / vpn add count."""

    def __init__(self):
        self.password, self.kept, self.log, self.refusals = {}, {}, [], 0
        self.locked = set()  # hosts whose encrypted store is locked (the primary password is set)
        self.old = set()  # hosts whose sandbox-ai has no `secrets unlock --password-stdin`
        self.broken = set()  # names whose `llm add` / `vpn add` the CLI refuses

    def run(self, host, args, stdin):
        self.log.append((host, args, stdin))
        if args[:2] == ("secrets", "unlock"):
            if host in self.old:
                return 2, "", "usage: sandbox-ai secrets unlock [-h]\nsandbox-ai secrets unlock: error: unrecognized arguments: --password-stdin"
            if stdin.strip() != self.password.get(host):
                return 1, "", "sandbox-ai secrets: wrong primary password"
            self.locked.discard(host)
            return 0, "secrets unlocked for 8 hours", ""
        if args[:2] == ("secrets", "set") and host in self.locked:
            return 1, "", "sandbox-ai secrets: the secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock"
        if args[:2] in (("llm", "add"), ("vpn", "add")) and any(a in self.broken for a in args):
            return 1, "", "refused"
        if args[:2] == ("secrets", "delete"):
            self.kept.pop((host, args[2]), None)
            return 0, "deleted", ""
        if args[:2] == ("secrets", "set"):
            name, plain = args[2], "--plain" in args
            if not self.password.get(host) and not plain:
                self.refusals += 1
                return 3, "", ("sandbox-ai secrets: no primary password is set: these private files would hold the "
                               "secret unencrypted. Set one first: sandbox-ai secrets password set")
            self.kept[(host, name)] = (stdin.strip(), "encrypted" if self.password.get(host) else "plain")
            return 0, f"{name} kept", ""
        if args[:3] == ("secrets", "password", "set"):
            if self.password.get(host):
                return 1, "", "a primary password is already set"
            self.password[host] = stdin.strip()
            return 0, "primary password set", ""
        if args[:2] == ("secrets", "list"):
            return 0, "no secrets\n", ""
        if args[:2] == ("llm", "list"):
            return 0, "[]", ""
        return 0, "added", ""

    def count(self, *words):
        return sum(1 for _, args, _ in self.log if args[:len(words)] == words)


@pytest.fixture
def cli():
    return Cli()


@pytest.fixture
def sai(qapp, cli, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    monkeypatch.setattr(widgets, "SHOWN", [])
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    one = backend.SandboxAI()
    monkeypatch.setattr(one, "call", lambda *args, timeout=60, input=None, **k: cli.run("local", tuple(args), input or ""))
    monkeypatch.setattr(one, "host_run", lambda host, *args, timeout=60, input=None, **k:
                        cli.run(host, tuple(args), input or ""))
    monkeypatch.setattr(one, "secret_exists", lambda name, host="local": False)
    monkeypatch.setattr(one, "hosts_supported", lambda: True)
    asker = secret_ask.install()
    monkeypatch.setattr(secret_ask, "_remembered", [])
    # (no State of an earlier test's window: "remember for this host" is the module's own list here, as without a window)
    from sandbox_ai_app import state
    monkeypatch.setattr(state, "current", lambda: None)
    yield one
    secret_ask.uninstall()


def synchronous(function, *args, done, **kw):
    try:
        result = function(*args)
    except Exception as exc:  # noqa: BLE001 - as ThreadCall hands it on
        done(None, exc)
        return
    done(result, None)


def unlocking(passwords, seen=None, cancel_after=False):
    """Answer the LOCKED question: type each of PASSWORDS in turn (the next once the strip answered the one before: a
    wrong one stays in the step - SEEN["notes"] gets the words each left); CANCEL_AFTER: Cancel after the last."""
    passwords = list(passwords)
    state = {"typed": 0, "waiting": False}

    def poll():
        asker = secret_ask._installed[0]
        if not asker.shown:
            QTimer.singleShot(5, poll)
            return
        strip = asker.shown[0].strip
        if seen is not None:
            seen.update(parent=strip.parent(), text=strip.question.text(), strip=strip, dialog=asker.shown[0].dialog)
            seen.setdefault("notes", [])
        if state["waiting"]:
            if strip.unlocking:
                QTimer.singleShot(5, poll)
                return
            state["waiting"] = False
            if seen is not None:
                seen["notes"].append(strip.unlock_note.text())
                seen["visible_after"] = strip.unlock_box.isVisible()
        if state["typed"] < len(passwords):
            strip.unlock_field.setText(passwords[state["typed"]])
            state["typed"] += 1
            state["waiting"] = True
            strip.confirm_unlock()
            QTimer.singleShot(5, poll)
        elif cancel_after:
            strip.cancel()
    QTimer.singleShot(0, poll)


def asked_then(what, seen=None, password=PASSWORD, remember=False):
    """Answer the question the moment it is asked (the strip is there): WHAT "password", "plain", "cancel", "back-plain"
    (a Back first). SEEN gets {parent, text, host-words} of the strip as it stood."""
    def poll():
        asker = secret_ask._installed[0]
        if not asker.shown:
            QTimer.singleShot(5, poll)
            return
        strip = asker.shown[0].strip
        if seen is not None:
            seen.update(parent=strip.parent(), text=strip.question.text(), strip=strip, dialog=asker.shown[0].dialog)
        if what == "password":
            strip.choose_password()
            strip.first.setText(password)
            strip.second.setText(password)
            strip.confirm_password()
        elif what == "plain":
            strip.choose_plain()
            strip.remember_box.setChecked(remember)
            strip.confirm_plain()
        else:
            strip.cancel()
    QTimer.singleShot(0, poll)


# -- the strip -----------------------------------------------------------------------------------------------------

def test_the_strip_has_three_choices_and_each_asks_only_what_it_needs(qapp):
    strip = secret_ask.SecretStrip("ct1", "LLM_KEY")
    strip.show()
    answers = []
    strip.answered.connect(answers.append)
    assert "No system keyring on ct1" in strip.question.text() and "LLM_KEY" in strip.question.text()
    assert [b.text() for b in (strip.password_button, strip.plain_button, strip.cancel_button)] == [
        "Set primary password now", "Store unencrypted", "Cancel"]
    assert strip.choices.isVisible() and not strip.password_box.isVisible() and not strip.plain_box.isVisible()
    strip.choose_password()
    assert strip.password_box.isVisible() and not strip.choices.isVisible()
    assert "cannot" not in strip.password_note.text() and "no way to recover it" in strip.password_note.text()
    assert not strip.set_button.isEnabled()
    strip.first.setText("short")
    assert "Too short" in strip.hint.text() and not strip.set_button.isEnabled()
    strip.first.setText(PASSWORD)
    strip.second.setText(PASSWORD + "x")
    assert "not the same" in strip.hint.text() and not strip.set_button.isEnabled()
    strip.confirm_password()
    assert answers == [], "two different passwords never answer"
    strip.second.setText(PASSWORD)
    assert strip.set_button.isEnabled() and "Strength" in strip.hint.text()
    strip.back()
    assert strip.choices.isVisible() and strip.first.text() == "" and strip.second.text() == ""
    strip.choose_plain()
    assert "not encrypted" in strip.plain_note.text() and "only your user can read" in strip.plain_note.text()
    strip.confirm_plain()
    assert answers == [("plain", None)]
    strip.deleteLater()


def test_the_strengths_are_a_hint_never_a_rule():
    assert secret_ask.strength("abc")[0] == 0
    assert secret_ask.strength("aaaaaaaa")[0] == 0 or secret_ask.strength("aaaaaaaa")[0] == 1
    assert secret_ask.strength("abcdefgh")[0] == 1
    assert secret_ask.strength("correct horse battery staple")[0] == 3


def test_escape_in_the_strip_cancels_the_question_not_the_dialog(qapp):
    strip = secret_ask.SecretStrip("local", "K")
    answers = []
    strip.answered.connect(answers.append)
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import QEvent, Qt
    strip.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
    assert answers == [None]
    strip.deleteLater()


def strip_in_a_dialog(qapp):
    """The strip above the buttons of a dialog that has a default button of its own (the LLM server's OK)."""
    from PySide6.QtWidgets import QPushButton, QVBoxLayout
    dialog = QDialog()
    layout = QVBoxLayout(dialog)
    ok = QPushButton("OK")
    ok.setDefault(True)
    pressed = []
    ok.clicked.connect(lambda: pressed.append("OK"))
    strip = secret_ask.SecretStrip("lab", "KEY")
    answers = []
    strip.answered.connect(answers.append)
    layout.addWidget(strip)
    layout.addWidget(ok)
    dialog.show()
    qapp.processEvents()
    return dialog, strip, answers, pressed


def test_enter_on_a_button_of_the_strip_presses_that_button_not_the_dialogs_default(qapp):
    """Enter on a focused button of the question pressed the dialog's OK instead (its buttons were not auto-default)."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    dialog, strip, answers, pressed = strip_in_a_dialog(qapp)
    strip.cancel_button.setFocus()
    qapp.processEvents()
    QTest.keyClick(strip.cancel_button, Qt.Key.Key_Return)
    assert answers == [None] and pressed == []
    dialog.deleteLater()


def test_enter_in_the_password_field_answers_the_question_and_goes_no_further(qapp):
    """The Enter that sets the password is the strip's own: the dialog's OK is not pressed with it."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    dialog, strip, answers, pressed = strip_in_a_dialog(qapp)
    strip.choose_password()
    strip.first.setText(PASSWORD)
    strip.second.setText(PASSWORD)
    QTest.keyClick(strip.second, Qt.Key.Key_Return)
    assert answers == [("password", PASSWORD)] and pressed == []
    dialog.deleteLater()


def test_enter_in_the_unlock_field_asks_to_unlock_and_goes_no_further_esc_cancels(qapp):
    """The locked step: Enter in its field is the strip's own (not the dialog's OK); Esc cancels the question only."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    dialog = QDialog()
    layout = QtWidgets.QVBoxLayout(dialog)
    ok = QtWidgets.QPushButton("OK")
    ok.setDefault(True)
    pressed = []
    ok.clicked.connect(lambda: pressed.append("OK"))
    strip = secret_ask.SecretStrip("lab", "KEY", locked=True)
    answers, requests = [], []
    strip.answered.connect(answers.append)
    strip.unlock_requested.connect(requests.append)
    layout.addWidget(strip)
    layout.addWidget(ok)
    dialog.show()
    qapp.processEvents()
    QTest.keyClick(strip.unlock_field, Qt.Key.Key_Return)
    assert requests == [] and pressed == [], "nothing typed: nothing to unlock"
    strip.unlock_field.setText(PASSWORD)
    QTest.keyClick(strip.unlock_field, Qt.Key.Key_Return)
    assert requests == [PASSWORD] and pressed == [] and answers == []
    strip.unlock_failed("wrong primary password")
    assert strip.step_button() is strip.unlock_button
    QTest.keyClick(strip, Qt.Key.Key_Escape)
    assert answers == [None] and pressed == [] and dialog.isVisible()
    dialog.deleteLater()


# -- the asker: set_secret ------------------------------------------------------------------------------------------

def test_a_store_that_is_refused_repeats_only_the_store_after_a_password(sai, cli):
    asked_then("password")
    result = sai.set_secret("LLM_KEY", VALUE)
    assert result[0] == 0, result
    assert cli.password["local"] == PASSWORD and cli.kept[("local", "LLM_KEY")] == (VALUE, "encrypted")
    assert cli.count("secrets", "password", "set") == 1 and cli.count("secrets", "set") == 2
    # the password and the value only ever on standard input
    assert not any(PASSWORD in " ".join(args) or VALUE in " ".join(args) for _, args, _ in cli.log)
    assert [stdin for _, args, stdin in cli.log if args[:3] == ("secrets", "password", "set")] == [PASSWORD + "\n"]
    assert ("secrets", "password", "set", "--password-stdin") in [args for _, args, _ in cli.log]


def test_unencrypted_is_repeated_with_plain_for_that_command_only(sai, cli):
    asked_then("plain")
    assert sai.set_secret("LLM_KEY", VALUE)[0] == 0
    assert cli.kept[("local", "LLM_KEY")] == (VALUE, "plain")
    assert cli.log[-1][1] == ("secrets", "set", "LLM_KEY", "--plain") and "local" not in cli.password
    asked_then("cancel")
    assert sai.set_secret("OTHER", VALUE)[0] == 3, "the next secret asks again: nothing was remembered"


def test_cancel_keeps_nothing_and_says_so(sai, cli):
    asked_then("cancel")
    status, out, err = sai.set_secret("LLM_KEY", VALUE)
    assert status == 3 and "was not kept" in err and VALUE not in err
    assert cli.kept == {} and cli.count("secrets", "password", "set") == 0
    assert backend.SandboxAI.no_primary_password((status, out, err))


def test_without_an_asker_the_refusal_comes_back_as_it_is(sai, cli):
    secret_ask.uninstall()
    assert sai.set_secret("LLM_KEY", VALUE)[0] == 3 and cli.refusals == 1


def test_an_older_sandbox_ai_is_told_by_its_words(sai):
    old = (1, "", "sandbox-ai secrets: no primary password is set: these private files would hold the secret ...")
    assert backend.SandboxAI.no_primary_password(old) and not backend.SandboxAI.no_primary_password((1, "", "other"))
    assert not backend.SandboxAI.no_primary_password((0, "", ""))


def test_a_worker_thread_waits_for_the_human_in_the_dialog_that_is_open(sai, cli, qapp):
    """The call made on a worker (as every dialog's save is): the strip is in the open dialog above its buttons."""
    dialog = QDialog()
    layout = QtWidgets.QVBoxLayout(dialog)
    layout.addWidget(QtWidgets.QLineEdit("typed stays"))
    layout.addWidget(QtWidgets.QPushButton("OK"))
    dialog.open()
    seen, results = {}, []
    asked_then("password", seen)
    worker = threading.Thread(target=lambda: results.append(sai.set_secret("LLM_KEY", VALUE)))
    worker.start()
    while worker.is_alive():
        QApplication.processEvents()
        worker.join(0.005)
    QApplication.processEvents()
    assert results[0][0] == 0 and cli.kept[("local", "LLM_KEY")][1] == "encrypted"
    assert seen["dialog"] is dialog and seen["parent"] is dialog, "in the dialog itself, not in a message box"
    assert dialog.findChildren(secret_ask.SecretStrip) == [] or all(
        strip.isHidden() for strip in dialog.findChildren(secret_ask.SecretStrip)), "taken out again once answered"
    assert dialog.layout().count() == 2
    assert dialog.findChild(QtWidgets.QLineEdit).text() == "typed stays"
    dialog.close()


def test_a_page_with_no_dialog_open_asks_in_a_small_dialog_of_its_own(sai, cli, qapp):
    seen = {}
    asked_then("plain", seen)
    assert sai.set_secret("LLM_KEY", VALUE)[0] == 0
    assert isinstance(seen["dialog"], secret_ask.SecretAskDialog)


def test_the_calls_timeout_waits_while_the_human_decides(qapp):
    """The window's background() timer of a worker is stopped while the question is open, and restarted after."""
    from PySide6.QtCore import QTimer as Timer

    class State:
        timer, timeout, answered = Timer(), 100, False
    state = State()
    state.timer.setSingleShot(True)
    state.timer.start(100)

    class Call:
        pass
    call = Call()
    call.state = state
    asker = secret_ask.Asker()
    request = secret_ask.Request("local", "K", call)
    asker.show(request)
    assert not state.timer.isActive(), "stopped while asking"
    request.strip.cancel()
    assert state.timer.isActive(), "running again once answered"
    assert request.answer is None
    state.timer.stop()


# -- remember for this host ------------------------------------------------------------------------------------------

def test_a_remote_host_is_named_and_remembered_unencrypted_is_not_asked_again(sai, cli):
    seen = {}
    asked_then("plain", seen, remember=True)
    assert sai.set_secret("LLM_KEY", VALUE, host="ct1")[0] == 0
    assert "No system keyring on ct1" in seen["text"], "the host the secret goes to is named"
    assert cli.kept[("ct1", "LLM_KEY")] == (VALUE, "plain") and "ct1" in secret_ask._remembered
    assert sai.set_secret("SECOND", VALUE, host="ct1")[0] == 0  # nobody answers: it must not ask
    assert cli.kept[("ct1", "SECOND")][1] == "plain"
    asked_then("cancel", seen)
    assert sai.set_secret("OTHER", VALUE, host="ct2")[0] == 3, "another host asks again"
    secret_ask.forget("ct1")
    assert "ct1" not in secret_ask._remembered


def test_the_password_is_set_on_the_host_that_asked(sai, cli):
    asked_then("password")
    assert sai.set_secret("LLM_KEY", VALUE, host="ct1")[0] == 0
    assert cli.password == {"ct1": PASSWORD} and cli.kept[("ct1", "LLM_KEY")][1] == "encrypted"
    assert [h for h, args, _ in cli.log if args[:3] == ("secrets", "password", "set")] == ["ct1"]


def test_the_choice_is_remembered_in_the_apps_state(sai, qapp, tmp_path, monkeypatch):
    from sandbox_ai_app import state
    kept = {}

    class Kept:
        def get(self, key, default=None, kind=None):
            return kept.get(key, default)

        def set(self, key, value):
            kept[key] = value
    monkeypatch.setattr(state, "current", lambda: Kept())
    secret_ask.remember("ct1")
    assert kept == {secret_ask.REMEMBERED: ["ct1"]} and secret_ask.remembered("ct1")
    secret_ask.forget("ct1")
    assert kept == {secret_ask.REMEMBERED: []}


# -- the LLM server dialog -----------------------------------------------------------------------------------------

def fill_llm(dialog, name="lm2"):
    dialog.name.setText(name)
    dialog.kind.setCurrentIndex(dialog.kind.findData("lmstudio"))
    dialog.url.setText("http://192.168.1.21:1234")
    dialog.secret.setText("LLM_KEY")
    dialog.value.setText(VALUE)


@pytest.fixture
def llm(sai, cli, monkeypatch):
    monkeypatch.setattr(llm_page, "background", synchronous)
    monkeypatch.setattr(sai, "host_entries", lambda: [{"name": "local", "kind": "local"},
                                                      {"name": "ct1", "kind": "ssh", "ssh": "admin@192.0.2.10"}])
    page = llm_page.LlmPage(sai)
    page.show()
    yield page
    page.close()
    page.deleteLater()


def drive(monkeypatch, fill):
    """Every dialog of the page's Add: filled in, shown modal and OK pressed - and left as it is (the page's
    open_dialog returns only once the human closed it: here it stays for the test to look at)."""
    made = []

    def open_dialog(self, dialog, host, old):
        made.append(dialog)
        self.dialog = dialog
        dialog.on_save = lambda fields, value: self.save(dialog, host, fields, value, old)
        fill(dialog)
        dialog.open()
        dialog.accept()
    monkeypatch.setattr(llm_page.LlmPage, "open_dialog", open_dialog)
    return made


def test_the_llm_dialog_asks_in_itself_and_a_password_stores_the_key_once(llm, sai, cli, monkeypatch):
    made = drive(monkeypatch, fill_llm)
    seen = {}
    asked_then("password", seen)
    llm.add()
    assert seen["parent"] is made[0], "the question is inside the LLM dialog"
    assert cli.count("llm", "add") == 1 and cli.kept[("local", "LLM_KEY")] == (VALUE, "encrypted")
    assert made[0].saved and not made[0].isVisible(), "saved: the dialog closed"
    assert "no primary password" not in llm.status.text()


def test_the_llm_dialog_unencrypted_stores_the_key_once(llm, sai, cli, monkeypatch):
    made = drive(monkeypatch, fill_llm)
    seen = {}
    asked_then("plain", seen)
    llm.add()
    assert cli.count("llm", "add") == 1 and cli.kept[("local", "LLM_KEY")] == (VALUE, "plain")
    assert "not encrypted" in seen["strip"].plain_note.text()


def test_cancel_leaves_the_llm_dialog_open_with_everything_and_adds_nothing(llm, sai, cli, monkeypatch):
    """The key is kept first: nothing chosen means no server entry naming a secret that does not exist (user
    2026-12-11: melious_api_key_... was named by a saved server, the key was not kept)."""
    made = drive(monkeypatch, fill_llm)
    asked_then("cancel")
    llm.add()
    dialog = made[0]
    assert cli.count("llm", "add") == 0 and cli.kept == {}, "no entry naming a secret that is not there"
    assert dialog.isVisible() and not dialog.saved, "the dialog stays open"
    assert (dialog.name.text(), dialog.url.text(), dialog.secret.text(), dialog.value.text()) == (
        "lm2", "http://192.168.1.21:1234", "LLM_KEY", VALUE), "everything typed, the value field included"
    assert "Not added" in dialog.note.text() and "LLM_KEY" in dialog.note.text(), dialog.note.text()
    # Add again, with a password this time
    asked_then("password")
    dialog.accept()
    assert cli.count("llm", "add") == 1
    assert cli.kept[("local", "LLM_KEY")] == (VALUE, "encrypted") and dialog.saved
    dialog.deleteLater()


def test_the_llm_dialog_of_a_remote_host_names_the_host(llm, sai, cli, monkeypatch):
    llm.host_box.setCurrentIndex(llm.host_box.findData("ct1"))
    made = drive(monkeypatch, fill_llm)
    seen = {}
    asked_then("password", seen)
    llm.add()
    assert "No system keyring on ct1" in seen["text"] and seen["parent"] is made[0]
    assert cli.password == {"ct1": PASSWORD} and cli.kept[("ct1", "LLM_KEY")][1] == "encrypted"
    assert [h for h, args, _ in cli.log if args[:2] == ("llm", "add")] == ["ct1"]


def test_the_llm_edit_of_a_key_asks_the_same_way(llm, sai, cli, monkeypatch):
    """A refusal that nothing answers (the strip cancelled by Escape in a worker's absence) never loses the dialog."""
    made = drive(monkeypatch, fill_llm)
    asked_then("cancel")
    llm.add()
    assert made[0].isVisible()
    made[0].reject()
    made[0].deleteLater()


# -- the VPN dialog ------------------------------------------------------------------------------------------------

def vpn_run(monkeypatch, sai, cli, answer, seen=None):
    made = []

    def run(dialog):
        made.append(dialog)
        dialog.name.setText("wg1")
        dialog.kind.setCurrentIndex(dialog.kind.findData("openvpn"))
        dialog.file.setText("/home/x/wg1.ovpn")
        dialog.secret.setText("WG_KEY")
        dialog.value.setText(VALUE)
        dialog.open()
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(vpn_page.VpnDialog, "exec", run)
    monkeypatch.setattr(vpn_page, "background", synchronous)
    parent = QtWidgets.QWidget()
    names = []
    asked_then(answer, seen)
    vpn_page.add_profile(parent, sai, names.append)
    return made, names, parent


def test_the_vpn_dialog_asks_and_a_password_stores_the_key_after_the_profile(sai, cli, monkeypatch):
    seen = {}
    made, names, parent = vpn_run(monkeypatch, sai, cli, "password", seen)
    assert seen["parent"] is made[0], "inside the VPN dialog"
    assert cli.count("vpn", "add") == 1 and cli.kept[("local", "WG_KEY")] == (VALUE, "encrypted")
    assert names == ["wg1"]
    parent.deleteLater()


def test_cancel_keeps_the_vpn_dialog_open_with_the_key_and_adds_no_profile(sai, cli, monkeypatch):
    made, names, parent = vpn_run(monkeypatch, sai, cli, "cancel")
    dialog = made[0]
    assert cli.count("vpn", "add") == 0 and cli.kept == {}, "no profile naming a key that is not kept"
    assert dialog.isVisible() and dialog.value.text() == VALUE and dialog.name.text() == "wg1"
    assert "Not added" in dialog.note.text() and not dialog.note.isHidden()
    asked_then("plain")
    dialog.accept()
    assert cli.count("vpn", "add") == 1, "the profile is added once"
    assert cli.kept[("local", "WG_KEY")] == (VALUE, "plain")
    parent.deleteLater()


# -- the Credentials page: Git and publish logins, secrets -----------------------------------------------------------

class Box:
    """A GitLoginsBox over the real SandboxAI (its add_login keeps the token first, then adds the login)."""


@pytest.fixture
def git_box(sai, cli, monkeypatch):
    monkeypatch.setattr(credentials_page, "background", synchronous)
    box = credentials_page.GitLoginsBox(sai, lambda *a, **k: None)
    box.show_entries([], [], known=True)
    monkeypatch.setattr(widgets, "exec_dropped", lambda dialog, *a: dialog.exec())
    yield box
    box.deleteLater()


def test_a_git_login_whose_token_was_not_kept_comes_back_with_the_token_and_adds_once(git_box, sai, cli, monkeypatch):
    dialogs, snapshots = [], []

    def run(dialog):
        dialogs.append(dialog)
        if len(dialogs) == 1:
            dialog.edits["url"].setText("https://git.example.org")
            dialog.edits["user"].setText("ci")
            dialog.value.setText(VALUE)
        snapshots.append(dialog.values())
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(credentials_page.LoginDialog, "exec", run)
    monkeypatch.setattr(credentials_page.LoginDialog, "check_and_accept", lambda self: self.accept())
    monkeypatch.setattr(sai, "login_url_problem", lambda command, values: None)
    asked_then("cancel")
    git_box.add()
    assert len(dialogs) == 1 and cli.count("git-logins", "add") == 0 and cli.kept == {}, "nothing was done"
    assert "Not added" in git_box.message.text() and VALUE not in git_box.message.text()
    asked_then("password")
    QApplication.processEvents()  # (the dialog comes back: queued after the answer)
    assert len(dialogs) == 2, "the dialog comes back"
    assert snapshots[1] == snapshots[0] and snapshots[1]["value"] == VALUE, "with everything typed, the token too"
    assert snapshots[1]["url"] == "https://git.example.org" and snapshots[1]["user"] == "ci"
    assert cli.count("git-logins", "add") == 1 and cli.kept[("local", snapshots[1]["secret"])] == (VALUE, "encrypted")
    for dialog in dialogs:
        dialog.deleteLater()


def test_the_secrets_tab_keeps_the_typed_value_when_nothing_was_chosen(sai, cli, qapp, monkeypatch):
    monkeypatch.setattr(credentials_page, "background", synchronous)
    monkeypatch.setattr(widgets, "SHOWN", [])
    page = credentials_page.CredentialsPage(sai, lambda *a, **k: None)
    page.name.setText("WG_KEY")
    page.value.setText(VALUE)
    monkeypatch.setattr(page, "protection_step", lambda host: None)  # (the page's own up-front question: not here)
    asked_then("cancel")
    page.set_secret()
    assert page.value.text() == VALUE, "not kept: still typed"
    assert "Not kept" in page.message.text()
    asked_then("plain")
    page.set_secret()
    assert page.value.text() == "" and cli.kept[("local", "WG_KEY")] == (VALUE, "plain")
    page.deleteLater()


# -- a host older than 0.2.76 has no --plain (final review B) ---------------------------------------------------------

def test_unencrypted_on_a_host_without_plain_says_update_the_host_not_the_usage(sai, cli, monkeypatch):
    """`secrets set --plain` is new in 0.2.76: a host before it refused the first store in words (status 1), the human
    chose "store unencrypted", and the repeat ended in argparse's "unrecognized arguments: --plain". It says to update."""
    def old(host, args, stdin):
        cli.log.append((host, args, stdin))
        if "--plain" in args:
            return 2, "", "usage: sandbox-ai secrets set [-h] name\nsandbox-ai secrets set: error: unrecognized arguments: --plain"
        return 1, "", "sandbox-ai secrets: no primary password is set: sandbox-ai secrets password set"
    monkeypatch.setattr(sai, "host_run", lambda host, *args, timeout=60, input=None, **k: old(host, tuple(args), input or ""))
    monkeypatch.setattr(sai, "version", lambda: "0.2.76")
    asked_then("plain")
    status, out, err = sai.set_secret("LLM_KEY", VALUE, host="ct1")
    # (0.2.87: the words name no update to copy any more - the warning that shows them has "Update sandbox-ai on ct1"
    # beside OK: backend.too_old_said is what update_offer.box_button asks)
    assert status != 0 and "ct1" in err and "newer version" in err and "unrecognized" not in err, err
    assert backend.too_old_said(err) == ("ct1", True), "its update is offered where the words are shown"
    assert VALUE not in err


# -- the secrets are locked (user 2026-12-11) --------------------------------------------------------------------------

LOCKED_WORDS = "the secrets are locked (encrypted with the primary password)"


def lock(cli, host="local"):
    cli.password[host] = PASSWORD
    cli.locked.add(host)


def test_a_locked_store_asks_for_the_primary_password_unlocks_and_repeats_only_the_store(sai, cli):
    lock(cli)
    seen = {}
    unlocking([PASSWORD], seen)
    result = sai.set_secret("LLM_KEY", VALUE)
    assert result[0] == 0, result
    assert "locked" in seen["text"] and "8 hours" in seen["text"] and "this computer" in seen["text"], seen["text"]
    assert cli.kept[("local", "LLM_KEY")] == (VALUE, "encrypted")
    assert cli.count("secrets", "unlock") == 1 and cli.count("secrets", "set") == 2 and "local" not in cli.locked
    assert ("secrets", "unlock", "--password-stdin") in [args for _, args, _ in cli.log]
    # the password only on standard input, the value too
    assert not any(PASSWORD in " ".join(args) or VALUE in " ".join(args) for _, args, _ in cli.log)
    assert [stdin for _, args, stdin in cli.log if args[:2] == ("secrets", "unlock")] == [PASSWORD + "\n"]


def test_a_wrong_password_says_so_and_stays_in_the_step(sai, cli):
    lock(cli)
    seen = {}
    unlocking(["not-it-at-all", PASSWORD], seen)
    result = sai.set_secret("LLM_KEY", VALUE)
    assert result[0] == 0 and cli.count("secrets", "unlock") == 2
    assert "wrong" in seen["notes"][0].lower() and seen["visible_after"], seen
    assert "not-it-at-all" not in seen["notes"][0]
    assert cli.kept[("local", "LLM_KEY")] == (VALUE, "encrypted")


def test_cancel_in_the_locked_step_keeps_nothing_and_says_so(sai, cli):
    lock(cli)
    unlocking(["not-it-at-all"], cancel_after=True)
    status, out, err = sai.set_secret("LLM_KEY", VALUE)
    assert status != 0 and "locked" in err and "LLM_KEY was not kept" in err and VALUE not in err, err
    assert cli.kept == {} and "local" in cli.locked and cli.count("secrets", "set") == 1


def test_a_locked_store_without_an_asker_comes_back_as_it_is(sai, cli):
    lock(cli)
    secret_ask.uninstall()
    status, out, err = sai.set_secret("LLM_KEY", VALUE)
    assert status == 1 and LOCKED_WORDS in err and cli.count("secrets", "unlock") == 0


def test_a_locked_store_is_unlocked_on_the_host_that_asked(sai, cli):
    lock(cli, "ct1")
    seen = {}
    unlocking([PASSWORD], seen)
    assert sai.set_secret("LLM_KEY", VALUE, host="ct1")[0] == 0
    assert "The secrets on ct1 are locked" in seen["text"], seen["text"]
    assert [h for h, args, _ in cli.log if args[:2] == ("secrets", "unlock")] == ["ct1"]
    assert cli.kept[("ct1", "LLM_KEY")][1] == "encrypted"


def test_a_host_without_password_stdin_is_told_to_update_the_host(sai, cli, monkeypatch):
    lock(cli, "ct1")
    cli.old.add("ct1")
    monkeypatch.setattr(sai, "version", lambda: "0.2.77")
    seen = {}
    unlocking([PASSWORD], seen)
    status, out, err = sai.set_secret("LLM_KEY", VALUE, host="ct1")
    # (0.2.87: the words name no update to copy any more - the warning that shows them has "Update sandbox-ai on ct1"
    # beside OK: backend.too_old_said is what update_offer.box_button asks)
    assert status != 0 and "ct1" in err and "newer version" in err and "unrecognized" not in err, err
    assert backend.too_old_said(err) == ("ct1", True), "its update is offered where the words are shown"
    assert cli.kept == {} and PASSWORD not in err


def test_a_store_locked_again_after_the_unlock_is_not_asked_twice(sai, cli, monkeypatch):
    lock(cli)
    real = cli.run

    def run(host, args, stdin):
        result = real(host, args, stdin)
        if args[:2] == ("secrets", "unlock") and result[0] == 0:
            cli.locked.add(host)  # (locked again at once: an idle lock, say)
        return result
    monkeypatch.setattr(cli, "run", run)
    unlocking([PASSWORD])
    status, _out, err = sai.set_secret("LLM_KEY", VALUE)
    assert status == 1 and LOCKED_WORDS in err and cli.count("secrets", "unlock") == 1


def test_the_locked_strip_is_one_step_with_a_password_and_two_buttons(qapp):
    strip = secret_ask.SecretStrip("ct1", "LLM_KEY", locked=True)
    strip.show()
    answers = []
    strip.answered.connect(answers.append)
    assert strip.question.text() == "The secrets on ct1 are locked. Type the primary password: they stay unlocked for 8 hours."
    assert strip.unlock_box.isVisible() and not strip.choices.isVisible() and not strip.password_box.isVisible()
    assert strip.unlock_field.echoMode() == QtWidgets.QLineEdit.EchoMode.Password
    assert [strip.unlock_button.text(), strip.unlock_cancel_button.text()] == ["Unlock", "Cancel"]
    assert not strip.unlock_button.isEnabled(), "nothing typed: nothing to unlock"
    requests = []
    strip.unlock_requested.connect(requests.append)
    strip.unlock_field.setText(PASSWORD)
    strip.confirm_unlock()
    assert requests == [PASSWORD] and answers == [] and strip.unlocking
    strip.unlock_failed("wrong")
    assert strip.unlock_field.text() == "" and not strip.unlocking and strip.unlock_note.text() == "wrong"
    strip.unlock_cancel_button.click()
    assert answers == [None]
    strip.deleteLater()


# -- the dialogs that save something naming the secret: the key first, the entry after ---------------------------------

def test_the_llm_dialog_unlocks_in_itself_and_adds_the_server_after_the_key(llm, sai, cli, monkeypatch):
    lock(cli)
    made = drive(monkeypatch, fill_llm)
    seen = {}
    unlocking(["wrong-one-here", PASSWORD], seen)
    llm.add()
    assert seen["parent"] is made[0], "the question is inside the LLM dialog"
    assert cli.kept[("local", "LLM_KEY")] == (VALUE, "encrypted") and cli.count("llm", "add") == 1
    order = [args[:2] for _, args, _ in cli.log if args[:2] in (("secrets", "set"), ("llm", "add"))]
    assert order == [("secrets", "set"), ("secrets", "set"), ("llm", "add")], "the key is kept before the entry"
    assert made[0].saved


def test_cancel_when_locked_adds_no_server_and_the_dialog_says_so(llm, sai, cli, monkeypatch):
    """The user's case: a server entry that names a secret which was never kept, and the next start failed."""
    lock(cli)
    made = drive(monkeypatch, fill_llm)
    unlocking([], cancel_after=True)
    llm.add()
    dialog = made[0]
    assert cli.count("llm", "add") == 0 and cli.kept == {}
    assert dialog.isVisible() and not dialog.saved and dialog.value.text() == VALUE
    assert "Not added" in dialog.note.text() and "LLM_KEY" in dialog.note.text() and "locked" in dialog.note.text(), \
        dialog.note.text()
    dialog.reject()
    dialog.deleteLater()


def test_a_server_the_cli_refuses_leaves_no_orphan_key_that_was_new(llm, sai, cli, monkeypatch):
    cli.broken.add("lm2")
    made = drive(monkeypatch, fill_llm)
    asked_then("password")
    llm.add()
    assert cli.count("llm", "add") == 1 and cli.kept == {}, "the key kept for a refused server is removed again"
    assert made[0].isVisible() and not made[0].saved
    made[0].reject()
    made[0].deleteLater()


def test_a_remote_llm_dialog_that_is_locked_unlocks_that_host(llm, sai, cli, monkeypatch):
    lock(cli, "ct1")
    llm.host_box.setCurrentIndex(llm.host_box.findData("ct1"))
    made = drive(monkeypatch, fill_llm)
    seen = {}
    unlocking([PASSWORD], seen)
    llm.add()
    assert "The secrets on ct1 are locked" in seen["text"]
    assert [h for h, args, _ in cli.log if args[:2] == ("llm", "add")] == ["ct1"]
    assert cli.kept[("ct1", "LLM_KEY")][1] == "encrypted"


def test_the_vpn_dialog_unlocks_and_adds_the_profile_after_the_key(sai, cli, monkeypatch):
    lock(cli)
    seen = {}
    made = []

    def run(dialog):
        made.append(dialog)
        dialog.name.setText("wg1")
        dialog.kind.setCurrentIndex(dialog.kind.findData("openvpn"))
        dialog.file.setText("/home/x/wg1.ovpn")
        dialog.secret.setText("WG_KEY")
        dialog.value.setText(VALUE)
        dialog.open()
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(vpn_page.VpnDialog, "exec", run)
    monkeypatch.setattr(vpn_page, "background", synchronous)
    parent = QtWidgets.QWidget()
    unlocking([PASSWORD], seen)
    names = []
    vpn_page.add_profile(parent, sai, names.append)
    assert seen["parent"] is made[0] and names == ["wg1"]
    order = [args[:2] for _, args, _ in cli.log if args[:2] in (("secrets", "set"), ("vpn", "add"))]
    assert order == [("secrets", "set"), ("secrets", "set"), ("vpn", "add")], order
    parent.deleteLater()


def test_a_locked_store_cancelled_adds_no_git_login(git_box, sai, cli, monkeypatch):
    lock(cli)
    dialogs = []

    def run(dialog):
        dialogs.append(dialog)
        if len(dialogs) == 1:
            dialog.edits["url"].setText("https://git.example.org")
            dialog.edits["user"].setText("ci")
            dialog.value.setText(VALUE)
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(credentials_page.LoginDialog, "exec", run)
    monkeypatch.setattr(credentials_page.LoginDialog, "check_and_accept", lambda self: self.accept())
    monkeypatch.setattr(sai, "login_url_problem", lambda command, values: None)
    unlocking([], cancel_after=True)
    git_box.add()
    assert cli.count("git-logins", "add") == 0 and cli.kept == {}
    assert "locked" in git_box.message.text() or "Not added" in git_box.message.text()
    for dialog in dialogs:
        dialog.deleteLater()


def test_the_question_never_shrinks_the_dialog_it_is_asked_in(sai, cli, qapp):
    """Class review R5-12: the strip went into the open dialog with adjustSize(), twice (asked, answered): a dialog
    the human had widened snapped back to its size hint."""
    dialog = QDialog()
    layout = QtWidgets.QVBoxLayout(dialog)
    layout.addWidget(QtWidgets.QLineEdit("typed stays"))
    layout.addWidget(QtWidgets.QPushButton("OK"))
    dialog.open()
    dialog.resize(1100, 700)  # the human's size
    QApplication.processEvents()
    sizes = []
    asked_then("password", {})
    worker = threading.Thread(target=lambda: sai.set_secret("LLM_KEY", VALUE))
    worker.start()
    while worker.is_alive():
        QApplication.processEvents()
        sizes.append((dialog.width(), dialog.height()))
        worker.join(0.005)
    QApplication.processEvents()
    sizes.append((dialog.width(), dialog.height()))
    assert all(width >= 1100 and height >= 700 for width, height in sizes), sorted(set(sizes))[:5]
    dialog.close()
