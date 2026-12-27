"""The question every place that keeps a secret asks when the private files there have no primary password.

`sandbox-ai secrets set` (and every command that keeps a secret) refuses with the exit status 3 when there is no system
keyring, no primary password and nobody to ask on a terminal (backend.SandboxAI.no_primary_password). The app used to
show the command line's words (user 2026-12-10: "... no primary password is set: ... sandbox-ai secrets password set,
then repeat the command"). Now every dialog that keeps a secret - an LLM server's key, a VPN profile's, a Git or publish
login's token, a secret of the Credentials page, a key the Board asks for - asks, in the dialog itself (an inline strip,
no message box):

- Set primary password now: two password fields, a strength hint, and that it cannot be recovered. On OK the password is
  set on the right host (`secrets password set --password-stdin`, over SSH there too: never an argument), then the
  secret is kept.
- Store unencrypted: a clear warning (a private file only your user can read, not encrypted), then the secret is kept
  with `secrets set NAME --plain`. "Remember for this host" keeps that choice (the app's state, per host name).
- Cancel: nothing is kept; the dialog stays open with everything typed, the value included.

The store LOCKED (a primary password is set, nobody typed it: `secrets set` ends with "the secrets are locked ...",
user 2026-12-11) asks one thing instead: the primary password (SecretStrip locked=True: "The secrets on HOST are locked.
Type the primary password: they stay unlocked for 8 hours." - Unlock, Cancel). The password goes to `secrets unlock
--password-stdin` on that host (standard input, never an argument, never logged) in a thread of its own; a wrong one is
said in the step, which stays; an older sandbox-ai there is told to be updated; Cancel keeps nothing. Then only the
store is repeated. A caller that saves something naming the secret keeps the secret FIRST (the LLM server, the VPN
profile, the wizard's server, a Git or publish login): no entry ever names a secret that was not kept.

One asker serves them all: SandboxAI.set_secret calls it (secret_asker) on the marked refusal, from whatever thread
runs it, and repeats only the store - what the caller did before it (an LLM server added, a profile made) is not done
twice. It blocks the calling worker until the human answered (the call's timeout does not run meanwhile); on the GUI
thread it waits in a nested event loop. The strip goes into the dialog that is open (above its buttons); with none
open (the Credentials page, the Board) a small dialog of its own holds it. The password never leaves this module but
for the answer, on its way to secrets_new_password's standard input."""
from __future__ import annotations

import threading

from PySide6.QtCore import QEventLoop, Qt, QObject, QThread, Signal
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFrame, QHBoxLayout, QLineEdit, QPushButton,
                               QVBoxLayout, QWidget)

from . import applog, backend, theme, widgets
from .files import printable, printable_text
from .i18n import tr

REMEMBERED = "secrets_plain_hosts"  # the state's list of hosts whose secrets are kept unencrypted without asking
WAIT = 3600  # seconds a worker waits for the human before it gives up (cancelled)
PASSWORD_MIN = 8  # sandbox-ai secret_store.PASSWORD_MIN
LOCAL = "local"


def colored(label, status):
    """LABEL's text in a status colour ("ok", "bad"...; None: the usual one)."""
    widgets.set_sheet(label, f"color: {theme.color(status)};" if status else "")


def host_name(host):
    return tr("this computer") if host in (None, "", LOCAL) else printable(host)


def strength(password):
    """(0-3, the words) of PASSWORD: 0 too short, 1 weak, 2 fair, 3 strong - a hint, never a rule (sandbox-ai only asks
    for 8 characters)."""
    if len(password) < PASSWORD_MIN:
        return 0, tr("Too short: {count} characters or more.", count=PASSWORD_MIN)
    classes = sum(any(test(c) for c in password) for test in (str.islower, str.isupper, str.isdigit,
                                                              lambda c: not c.isalnum()))
    score = (len(password) >= 12) + (len(password) >= 16) + (classes >= 3)
    if len(set(password)) <= 3:
        score = 0
    return (1, tr("Strength: weak. Longer, with a few unrelated words, is stronger.")) if score <= 0 else \
        (2, tr("Strength: fair.")) if score == 1 else (3, tr("Strength: strong."))


def remembered(host):
    from . import state
    kept = state.current()
    return host in (kept.get(REMEMBERED, [], list) if kept is not None else _remembered)


_remembered = []  # without a State (tests, a dialog before the window): this run's


def remember(host):
    from . import state
    kept = state.current()
    if kept is None:
        if host not in _remembered:
            _remembered.append(host)
        return
    hosts = list(kept.get(REMEMBERED, [], list))
    if host not in hosts:
        kept.set(REMEMBERED, [*hosts, host])


def forget(host):
    """The unencrypted choice for HOST is asked again."""
    from . import state
    kept = state.current()
    if host in _remembered:
        _remembered.remove(host)
    if kept is not None and host in kept.get(REMEMBERED, [], list):
        kept.set(REMEMBERED, [h for h in kept.get(REMEMBERED, [], list) if h != host])


class PasswordField(QLineEdit):
    """A password field whose Enter is the strip's own (returnPressed) and goes no further: a QLineEdit leaves Enter to the
    dialog it sits in, which pressed its default button (OK of the LLM server's dialog) with the question's answer."""

    def keyPressEvent(self, event):
        super().keyPressEvent(event)
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()


class SecretStrip(QFrame):
    """The question, inside a dialog: three choices; the first two ask a little more (a password twice, a warning).
    answered(("password", PASSWORD) | ("plain", None) | None for cancel); remember: the box was ticked.

    LOCKED: the store there is encrypted and locked (the primary password is set): one step instead, the password once
    (Unlock, Cancel). The strip does not answer with it: unlock_requested(PASSWORD) goes to whoever tries it (the
    Asker), which says the outcome back (unlock_failed(words): the step stays, the field is empty again; a success
    ends it with finish(("unlocked", None)))."""
    answered = Signal(object)
    unlock_requested = Signal(str)

    def __init__(self, host, name, parent=None, locked=False):
        super().__init__(parent)
        self.host, self.name, self.remember_host = host, name, False
        self.locked, self.unlocking = locked, False
        self.setObjectName("secret-ask")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setAccessibleName(tr("Question: how to keep the secret"))
        outer = QVBoxLayout(self)
        where = host_name(host)
        self.question = widgets.plain_label(tr(
            "The secrets on {host} are locked. Type the primary password: they stay unlocked for 8 hours.",
            host=where) if locked else tr(
            "No system keyring on {host}, and no primary password for its private files: the secret {name} would be "
            "kept in a file nobody encrypted. What do you want to do?", host=where, name=printable(name)), selectable=True)
        self.question.setAccessibleName(tr("The question about the secret"))
        outer.addWidget(self.question)
        # 1. the three choices
        self.choices = QWidget()
        row = QHBoxLayout(self.choices)
        row.setContentsMargins(0, 0, 0, 0)
        self.password_button = QPushButton(tr("Set primary password now"))
        self.plain_button = QPushButton(tr("Store unencrypted"))
        self.cancel_button = QPushButton(tr("Cancel"))
        for button in (self.password_button, self.plain_button, self.cancel_button):
            button.setAutoDefault(True)  # (Enter on a focused button presses it, not the dialog's own default)
            button.setAccessibleName(button.text())
            row.addWidget(button)
        row.addStretch(1)
        self.password_button.clicked.connect(lambda _=False: self.choose_password())
        self.plain_button.clicked.connect(lambda _=False: self.choose_plain())
        self.cancel_button.clicked.connect(lambda _=False: self.cancel())
        outer.addWidget(self.choices)
        # 2. a password, twice
        self.password_box = QWidget()
        box = QVBoxLayout(self.password_box)
        box.setContentsMargins(0, 0, 0, 0)
        self.password_note = widgets.plain_label(tr(
            "A primary password encrypts the secrets kept on {host}. It is asked once per session. There is no way to "
            "recover it: if it is lost, the secrets it protects are lost.", host=where))
        box.addWidget(self.password_note)
        self.first = PasswordField()
        self.second = PasswordField()
        for field, label in ((self.first, tr("Primary password ({count} characters or more)", count=PASSWORD_MIN)),
                             (self.second, tr("Primary password again"))):
            field.setPlaceholderText(label)
            field.setAccessibleName(label)
            field.textChanged.connect(lambda *_: self.checked())
            field.returnPressed.connect(lambda: self.confirm_password())
            box.addWidget(widgets.secret_value(field, private=True))
        self.hint = widgets.plain_label()
        self.hint.setAccessibleName(tr("How strong the password is"))
        box.addWidget(self.hint)
        buttons = QHBoxLayout()
        self.set_button = QPushButton(tr("Set and keep the secret"))
        self.password_back = QPushButton(tr("Back"))
        for button in (self.set_button, self.password_back):
            button.setAutoDefault(True)  # (Enter on a focused button presses it, not the dialog's own default)
            button.setAccessibleName(button.text())
            buttons.addWidget(button)
        buttons.addStretch(1)
        self.set_button.clicked.connect(lambda _=False: self.confirm_password())
        self.password_back.clicked.connect(lambda _=False: self.back())
        box.addLayout(buttons)
        outer.addWidget(self.password_box)
        # 3. unencrypted, with its warning
        self.plain_box = QWidget()
        box = QVBoxLayout(self.plain_box)
        box.setContentsMargins(0, 0, 0, 0)
        self.plain_note = widgets.plain_label(tr(
            "{name} will be a private file only your user can read, not encrypted: a copy of the disk, a backup or "
            "another program of yours that reads your home folder shows it. A primary password would encrypt it.",
            name=printable(name)))
        colored(self.plain_note, "warn")
        box.addWidget(self.plain_note)
        self.remember_box = QCheckBox(tr("Remember for {host}: do not ask again", host=where))
        self.remember_box.setAccessibleName(tr("Remember for this host"))
        box.addWidget(self.remember_box)
        buttons = QHBoxLayout()
        self.confirm_plain_button = QPushButton(tr("Store unencrypted"))
        self.plain_back = QPushButton(tr("Back"))
        for button in (self.confirm_plain_button, self.plain_back):
            button.setAutoDefault(True)  # (Enter on a focused button presses it, not the dialog's own default)
            button.setAccessibleName(button.text())
            buttons.addWidget(button)
        buttons.addStretch(1)
        self.confirm_plain_button.clicked.connect(lambda _=False: self.confirm_plain())
        self.plain_back.clicked.connect(lambda _=False: self.back())
        box.addLayout(buttons)
        outer.addWidget(self.plain_box)
        # 4. locked: the primary password, once
        self.unlock_box = QWidget()
        box = QVBoxLayout(self.unlock_box)
        box.setContentsMargins(0, 0, 0, 0)
        self.unlock_field = PasswordField()
        self.unlock_field.setPlaceholderText(tr("Primary password"))
        self.unlock_field.setAccessibleName(tr("Primary password"))
        self.unlock_field.textChanged.connect(lambda *_: self.unlock_checked())
        self.unlock_field.returnPressed.connect(lambda: self.confirm_unlock())
        box.addWidget(widgets.secret_value(self.unlock_field, private=True))
        self.unlock_note = widgets.plain_label(selectable=True)  # (a wrong password says so here)
        self.unlock_note.setAccessibleName(tr("What the unlock said"))
        colored(self.unlock_note, "bad")
        box.addWidget(self.unlock_note)
        buttons = QHBoxLayout()
        self.unlock_button = QPushButton(tr("Unlock"))
        self.unlock_cancel_button = QPushButton(tr("Cancel"))
        for button in (self.unlock_button, self.unlock_cancel_button):
            button.setAutoDefault(True)  # (Enter on a focused button presses it, not the dialog's own default)
            button.setAccessibleName(button.text())
            buttons.addWidget(button)
        buttons.addStretch(1)
        self.unlock_button.clicked.connect(lambda _=False: self.confirm_unlock())
        self.unlock_cancel_button.clicked.connect(lambda _=False: self.cancel())
        box.addLayout(buttons)
        outer.addWidget(self.unlock_box)
        self.done = False
        self.back()

    # -- the steps (also what a test or a key press calls) --

    def view(self, which):
        self.unlock_box.setVisible(which == "unlock")
        self.choices.setVisible(which == "choices")
        self.password_box.setVisible(which == "password")
        self.plain_box.setVisible(which == "plain")
        self.which = which
        if self.step_changed is not None:
            self.step_changed(which)

    step_changed = None  # (SecretAskDialog: the step's own button becomes the dialog's default)

    def step_button(self, which=None):
        """The button Enter presses in the step WHICH (the shown one): the first choice, Set, Store unencrypted,
        Unlock."""
        return {"choices": self.password_button, "password": self.set_button,
                "plain": self.confirm_plain_button, "unlock": self.unlock_button}[which or self.which]

    def back(self):
        self.first.clear()
        self.second.clear()
        if self.locked:
            self.view("unlock")
            self.unlock_checked()
            return
        self.view("choices")
        self.checked()

    def unlock_checked(self):
        self.unlock_button.setEnabled(bool(self.unlock_field.text()) and not self.unlocking)

    def confirm_unlock(self):
        """Unlock with what is typed: asked of whoever listens (unlock_requested); until it says (unlock_failed or an
        answer) the step is busy."""
        password = self.unlock_field.text()
        if self.done or self.unlocking or not password or "\n" in password:
            return
        self.unlocking = True
        self.unlock_note.setText(tr("Unlocking…"))
        colored(self.unlock_note, None)
        self.unlock_field.setEnabled(False)
        self.unlock_checked()
        self.unlock_requested.emit(password)

    def unlock_failed(self, words):
        """The password did not unlock: WORDS under the field, the field empty and ready for the next try."""
        self.unlocking = False
        self.unlock_field.setEnabled(True)
        self.unlock_field.clear()
        self.unlock_note.setText(words)
        colored(self.unlock_note, "bad")
        self.unlock_checked()
        self.unlock_field.setFocus()

    def choose_password(self):
        self.view("password")
        self.first.setFocus()
        self.checked()

    def choose_plain(self):
        self.view("plain")

    def checked(self):
        """The strength hint, and whether Set may go: 8 characters or more, the same twice."""
        first, second = self.first.text(), self.second.text()
        level, words = strength(first) if first else (0, tr("Type it twice."))
        if first and second and first != second:
            words = tr("The two are not the same.")
            level = 0
        self.hint.setText(words)
        colored(self.hint, {0: "bad", 1: "warn", 2: None, 3: "ok"}[level] if first else None)
        self.set_button.setEnabled(len(first) >= PASSWORD_MIN and first == second)

    def confirm_password(self):
        if self.done or not self.set_button.isEnabled():
            return
        self.finish(("password", self.first.text()))

    def confirm_plain(self):
        if self.done:
            return
        self.remember_host = self.remember_box.isChecked()
        self.finish(("plain", None))

    def cancel(self):
        if not self.done:
            self.finish(None)

    def finish(self, answer):
        self.done = True
        self.first.clear()
        self.second.clear()
        self.unlock_field.clear()
        self.answered.emit(answer)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:  # (the question's own: the dialog it sits in stays open)
            self.cancel()
            event.accept()
            return
        super().keyPressEvent(event)


class SecretAskDialog(QDialog):
    """A dialog of its own for the strip, where no dialog is open to hold it (the Credentials page, the Board)."""

    def __init__(self, strip, parent=None):
        super().__init__(parent)
        self.strip = strip
        if strip.locked:  # (the system whose secrets the password unlocks, as every unlock's question names it)
            from .unlock_offer import title
            self.setWindowTitle(title(strip.host))
        else:
            self.setWindowTitle(tr("Keep the secret"))
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.addWidget(strip)
        # A dialog of its own: Enter presses the shown step's button (its default), and an answer - Esc in the strip
        # is Cancel - closes it (the asker hides it first where one asked).
        strip.step_changed = self.step_default
        self.step_default(strip.which)
        strip.answered.connect(lambda _answer: self.isVisible() and super(SecretAskDialog, self).reject())

    def step_default(self, which):
        for button in (self.strip.password_button, self.strip.set_button, self.strip.confirm_plain_button,
                       self.strip.unlock_button):
            button.setDefault(button is self.strip.step_button(which))

    def reject(self):
        self.strip.cancel()
        super().reject()


class Request:
    def __init__(self, host, name, call, unlock=None):
        self.host, self.name, self.call = host, name, call
        self.unlock = unlock  # (the locked question: PASSWORD -> (words of a failure or None, whether it is final))
        self.answer, self.strip, self.dialog, self.timer = None, None, None, None
        self.event, self.loop, self.over = threading.Event(), None, False


class Asker(QObject):
    """What SandboxAI.set_secret calls on the marked refusal (backend.SandboxAI.secret_asker): (host, name) ->
    ("password", PASSWORD) | ("plain", None) | None. Made on the GUI thread. The locked question (UNLOCK given:
    PASSWORD -> (words or None, final), run in a thread of its own; the strip stays until it unlocked, a wrong password
    says so in the step): ("unlocked", None) | ("failed", words of a final failure) | None."""
    _ask = Signal(object)
    _drop = Signal(object)
    _unlocked = Signal(object, object)

    def __init__(self):
        super().__init__()
        self._ask.connect(self.show)
        self._drop.connect(self.give_up)
        self._unlocked.connect(self.unlock_done)
        self.shown = []  # the questions asked now (a test looks at them)

    def __call__(self, host, name, unlock=None):
        if unlock is None and remembered(host):
            return "plain", None
        on_gui = QThread.currentThread() is QApplication.instance().thread()
        request = Request(host, name, None if on_gui else getattr(widgets._worker, "call", None), unlock)
        if on_gui:
            self.show(request)
            if not request.event.is_set():
                request.loop = QEventLoop()
                request.loop.exec()
        else:
            self._ask.emit(request)
            if not request.event.wait(WAIT):
                self._drop.emit(request)
                request.event.wait(5)
        return request.answer

    def target(self):
        """The dialog that is open, whose layout can hold the strip above its buttons, else None."""
        found = QApplication.activeModalWidget() or QApplication.activeWindow()
        if isinstance(found, QDialog) and not isinstance(found, (SecretAskDialog, widgets.MessageDialog)) \
                and isinstance(found.layout(), QVBoxLayout) and found.isVisible():
            return found
        return None

    def show(self, request):
        """On the GUI thread: the question where the human is working."""
        if request.over:
            return
        state = getattr(request.call, "state", None)
        if state is not None and getattr(state, "timer", None) is not None:
            request.timer = state.timer  # (the call's timeout does not run while the human decides)
            request.timer.stop()
        strip = request.strip = SecretStrip(request.host, request.name, locked=request.unlock is not None)
        strip.answered.connect(lambda answer, request=request: self.answered(request, answer))
        strip.unlock_requested.connect(lambda password, request=request: self.try_unlock(request, password))
        dialog = self.target()
        if dialog is not None:
            layout = dialog.layout()
            layout.insertWidget(max(layout.count() - 1, 0), strip)
            request.dialog = dialog
            widgets.grow_to_fit(dialog)  # (never smaller than the human made it)
        else:
            window = QApplication.activeWindow()
            request.dialog = SecretAskDialog(strip, None if isinstance(window, SecretAskDialog) else window)
            request.dialog.open()
        (strip.unlock_field if request.unlock is not None else strip.password_button).setFocus()
        self.shown.append(request)
        applog.log("INFO", "secret_ask", f"asked how to keep a secret on {request.host}: " + (
            "the secrets are locked" if request.unlock is not None else "no primary password there"))

    def try_unlock(self, request, password):
        """The password typed in the locked step: tried in a thread of its own (a host answers over SSH), the outcome
        back on the GUI thread (unlock_done). The password is never logged."""
        def work():
            try:
                outcome = request.unlock(password)
            except Exception as exc:  # noqa: BLE001 - said in the step
                applog.swallowed("secret_ask", "Asker.try_unlock: said in the step", exc)
                outcome = (printable_text(str(exc))[:300] or tr("The unlock failed."), False)
            self._unlocked.emit(request, outcome)
        threading.Thread(target=work, name="secret-unlock", daemon=True).start()

    def unlock_done(self, request, outcome):
        strip = request.strip
        if request.over or strip is None:
            return
        words, final = outcome
        if words is None:
            strip.finish(("unlocked", None))
        elif final:
            strip.finish(("failed", words))
        else:
            strip.unlock_failed(words)

    def answered(self, request, answer):
        if request.over:
            return
        request.over = True
        if answer is not None and answer[0] == "plain" and request.strip.remember_host:
            remember(request.host)
        strip, dialog = request.strip, request.dialog
        request.strip = None
        if isinstance(dialog, SecretAskDialog):
            strip.setParent(None)  # (out of it first: its closing says Cancel, which is answered already)
            dialog.hide()
            dialog.setParent(None)  # (a question asked while this one goes is no child of it)
            dialog.deleteLater()
        elif dialog is not None:
            dialog.layout().removeWidget(strip)  # (the dialog keeps its size: never shrunk under the human)
        strip.hide()
        strip.setParent(None)
        strip.deleteLater()
        if request in self.shown:
            self.shown.remove(request)
        applog.log("INFO", "secret_ask", f"answered for {request.host}: " + ("cancelled" if answer is None else answer[0]))
        if request.timer is not None:
            state = getattr(request.call, "state", None)
            if state is not None and getattr(state, "timer", None) is request.timer and not state.answered:
                request.timer.start(int(state.timeout * 1000))
        request.answer = answer
        request.event.set()
        if request.loop is not None:
            request.loop.quit()

    def give_up(self, request):
        if request.strip is not None and not request.over:
            request.strip.cancel()


_installed = []


def install():
    """The asker, made on the GUI thread, for every SandboxAI.set_secret from now on; once. The asker."""
    if not _installed:
        _installed.append(Asker())
    backend.SandboxAI.secret_asker = _installed[0]
    return _installed[0]


def uninstall():
    backend.SandboxAI.secret_asker = None
    _installed.clear()
