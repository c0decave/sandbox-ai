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
from .files import printable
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
    answered(("password", PASSWORD) | ("plain", None) | None for cancel); remember: the box was ticked."""
    answered = Signal(object)

    def __init__(self, host, name, parent=None):
        super().__init__(parent)
        self.host, self.name, self.remember_host = host, name, False
        self.setObjectName("secret-ask")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setAccessibleName(tr("Question: how to keep the secret"))
        outer = QVBoxLayout(self)
        where = host_name(host)
        self.question = widgets.plain_label(tr(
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
            field.setEchoMode(QLineEdit.EchoMode.Password)
            field.setPlaceholderText(label)
            field.setAccessibleName(label)
            field.textChanged.connect(lambda *_: self.checked())
            field.returnPressed.connect(lambda: self.confirm_password())
            box.addWidget(field)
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
        self.done = False
        self.back()

    # -- the steps (also what a test or a key press calls) --

    def view(self, which):
        self.choices.setVisible(which == "choices")
        self.password_box.setVisible(which == "password")
        self.plain_box.setVisible(which == "plain")
        self.which = which

    def back(self):
        self.first.clear()
        self.second.clear()
        self.view("choices")
        self.checked()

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
        self.setWindowTitle(tr("Keep the secret"))
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.addWidget(strip)

    def reject(self):
        self.strip.cancel()
        super().reject()


class Request:
    def __init__(self, host, name, call):
        self.host, self.name, self.call = host, name, call
        self.answer, self.strip, self.dialog, self.timer = None, None, None, None
        self.event, self.loop, self.over = threading.Event(), None, False


class Asker(QObject):
    """What SandboxAI.set_secret calls on the marked refusal (backend.SandboxAI.secret_asker): (host, name) ->
    ("password", PASSWORD) | ("plain", None) | None. Made on the GUI thread."""
    _ask = Signal(object)
    _drop = Signal(object)

    def __init__(self):
        super().__init__()
        self._ask.connect(self.show)
        self._drop.connect(self.give_up)
        self.shown = []  # the questions asked now (a test looks at them)

    def __call__(self, host, name):
        if remembered(host):
            return "plain", None
        on_gui = QThread.currentThread() is QApplication.instance().thread()
        request = Request(host, name, None if on_gui else getattr(widgets._worker, "call", None))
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
        strip = request.strip = SecretStrip(request.host, request.name)
        strip.answered.connect(lambda answer, request=request: self.answered(request, answer))
        dialog = self.target()
        if dialog is not None:
            layout = dialog.layout()
            layout.insertWidget(max(layout.count() - 1, 0), strip)
            request.dialog = dialog
            dialog.adjustSize()
        else:
            window = QApplication.activeWindow()
            request.dialog = SecretAskDialog(strip, None if isinstance(window, SecretAskDialog) else window)
            request.dialog.open()
        strip.password_button.setFocus()
        self.shown.append(request)
        applog.log("INFO", "secret_ask", f"asked how to keep a secret on {request.host}: no primary password there")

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
            dialog.layout().removeWidget(strip)
            dialog.adjustSize()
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
