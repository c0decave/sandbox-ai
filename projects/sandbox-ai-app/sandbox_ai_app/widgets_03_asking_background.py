"""A part of widgets.py (see WIDGETS_PARTS: the parts run in its namespace, in order, as if their text stood in it). Questions (confirm, choose, secrets), commands and threads that run in the background."""
from __future__ import annotations


AUTO_SECRET = NotImplemented  # tests: the value ask_secret_value() answers (None: declined; NotImplemented: ask)


class ErrorFirst(str):
    """A question's text with why the last try failed in front (error_first): the whole text for what reads or logs
    it as one string - ERROR, an empty line, REST - and the two parts for a dialog that shows the error as a line of
    its own, highlighted (SecretValueDialog)."""
    error = ""
    rest = ""


def error_first(error, text):
    """TEXT with ERROR (why the last try failed: a wrong password) first, as an ErrorFirst; without ERROR just TEXT."""
    if not error:
        return str(text)
    whole = ErrorFirst(f"{error}\n\n{text}")
    whole.error, whole.rest = str(error), str(text)
    return whole


class SecretValueDialog(QDialog):
    """A question for one secret's value: a password field (what is typed is never shown), Keep and Cancel. value() is
    the text typed, or None while nothing is typed. Nothing of it is ever logged."""

    def __init__(self, parent, title_text, text, accept):
        super().__init__(parent)
        self.setWindowTitle(str(title_text))
        self.setObjectName("secret_value_dialog")
        layout = QVBoxLayout(self)
        if getattr(text, "error", ""):  # (error_first: the error first, a line of its own, as the app's other errors)
            error = plain_label(text.error, role="notice-error", selectable=True)
            error.setObjectName("secret_value_error")
            layout.addWidget(error)
            text = text.rest
        label = wrapping_text(text)
        label.setObjectName("secret_value_text")
        fit_text(label, text, parent or self, room_beside=80)  # (user 2026-12-14: the primary password's was too small)
        layout.addWidget(label)
        self.edit = QLineEdit()
        self.edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit.setAccessibleName(tr("Value"))
        self.edit.setPlaceholderText(tr("the value (it is never shown or logged)"))
        # (no clipboard history, no completion: what is typed here goes to the secret store and nowhere else)
        self.edit.setClearButtonEnabled(False)
        layout.addWidget(self.edit)
        self.buttons = QDialogButtonBox()
        self.keep_button = self.buttons.addButton(str(accept), QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.addButton(tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.edit.returnPressed.connect(self.accept)
        self.edit.setFocus()

    def value(self):
        return self.edit.text().strip() or None


def ask_secret_value(parent, title_text, text, accept):
    """The value of a secret typed into a password field (the dialog's own text says which secret), or None when the
    human cancelled or typed nothing. The question goes into the log, the answer's word only - never the value."""
    if AUTO_SECRET is not NotImplemented:
        SHOWN.append((title_text, text, None))
        log_answer(parent, title_text, text, accept if AUTO_SECRET else tr("Cancel"))
        return AUTO_SECRET or None
    dialog = SecretValueDialog(parent, title_text, text, accept)
    value = None
    if exec_dropped(dialog) == QDialog.DialogCode.Accepted:
        value = dialog.value()
    dialog.edit.clear()
    log_answer(parent, title_text, text, accept if value else tr("Cancel"))
    return value


def ask_password(parent, title_text, text, accept):
    """A password typed into a hidden field, exactly as typed (the dialog's text says which), or None when the human
    cancelled or typed nothing. The question goes into the log, the answer's word only - never the password."""
    if AUTO_SECRET is not NotImplemented:
        SHOWN.append((title_text, text, None))
        log_answer(parent, title_text, text, accept if AUTO_SECRET else tr("Cancel"))
        return AUTO_SECRET or None
    dialog = SecretValueDialog(parent, title_text, text, accept)
    dialog.setObjectName("password_dialog")
    dialog.edit.setAccessibleName(tr("Password"))
    dialog.edit.setPlaceholderText(tr("the password (it is never shown or logged)"))
    value = None
    if exec_dropped(dialog) == QDialog.DialogCode.Accepted:
        value = dialog.edit.text() or None
    dialog.edit.clear()
    log_answer(parent, title_text, text, accept if value else tr("Cancel"))
    return value


# tests: the key choose() answers while AUTO_ANSWER is set (None, or a key the question does not have: its first
# choice, or none)
AUTO_CHOICE = None


def accept_license(parent, what, terms=None, text=None):
    """True when the human accepts a license for WHAT (the toolchain android-sdk, the service image android-emulator):
    TERMS ({"title", "by", "url"}: what sandbox-ai's catalog or template says of it) or TEXT (what a fix of the
    launcher's plan says is security-relevant about it). A question of its own, No its default: a license is never
    accepted by Enter or by "Fix all"."""
    said = text or tr("{by} publishes it under the {title} ({url}), which forbids passing it on.", by=terms["by"],
                      title=terms["title"], url=terms["url"])
    return choose(parent, tr("Licence"), tr(
        "{what} is built on this machine from its publisher's downloads. {said}\n\nsandbox-ai ships nothing of it: "
        "each file is fetched from its publisher, checked against sandbox-ai's signed pins and kept on this "
        "machine.\n\nDo you accept that licence?", what=what, said=said),
        [("accept", tr("Accept"))], cancel=tr("Do not accept")) == "accept"


def accept_terms(parent, what, terms, building=""):
    """True when the human accepts the license TERMS of the MCP server WHAT - an entry's "terms" as `mcp catalog --json`
    and `mcp add --build-plan` say them ({"name", "url", "file", "summary", "kept_in"}): the key sentences, where the
    full text is, and that the acceptance is kept once for the user (not per start). BUILDING: what is built when
    they are accepted (the commit, the source archive: a build is asked in the same breath). Accept or Cancel,
    Cancel the default: a license is never accepted by Enter, by "Fix all" or by a start."""
    full = terms["url"] + (f" ({terms['file']} in the server's source)" if terms.get("file") else "")
    where = terms.get("kept_in") or "~/.config/sandbox-ai/mcp-terms.json"
    return choose(parent, tr("Licence terms of {what}", what=what), tr(
        "{what} is under the {name}.\n\n{summary}\n\nThe full text: {full}\n\n{building}Accept these terms? Your "
        "acceptance is kept once for your user in {where} (not per start); with it the server is built on this "
        "machine and given the variable {variable}={value}. Cancel builds and adds nothing.", what=what,
        name=terms["name"], summary=terms["summary"], full=full, where=where,
        building=(building + "\n\n") if building else "", variable=terms.get("accept_env") or "",
        value=terms.get("accept_value") or "1"),
        [("accept", tr("Accept"))], cancel=tr("Cancel")) == "accept"


def choose(parent, title_text, text, choices, cancel=None, destructive=()):
    """One of several answers: the key of CHOICES ([(key, text)], in their order) the human chose, or None for CANCEL
    (default "Cancel", also Esc and the default button). Keys in DESTRUCTIVE are marked as such."""
    from . import again
    again.said()
    if AUTO_ANSWER is not None:
        SHOWN.append((title_text, text, None))
        answer = None if not AUTO_ANSWER else AUTO_CHOICE if AUTO_CHOICE in [key for key, _ in choices] else \
            (choices[0][0] if choices else None)
        log_answer(parent, title_text, text, "Cancel" if answer is None else answer)
        return answer
    box = _box(parent, QMessageBox.Icon.Question, title_text, text)
    chosen, buttons = [], []
    for key, label in choices:
        button = box.addButton(label, QMessageBox.ButtonRole.AcceptRole)
        if key in destructive:
            button.setProperty("role", "danger")
        button.clicked.connect(lambda *_, k=key: chosen.append(k))
        buttons.append(button)
    no = box.addButton(cancel or tr("Cancel"), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(no)
    box.setEscapeButton(no)
    exec_dropped(box)  # (made anew for each question)
    log_answer(parent, title_text, text, chosen[0] if chosen else cancel or tr("Cancel"))
    return chosen[0] if chosen else None


class DropdownChoice(QDialog):
    """A question with one answer out of a list that grows (this computer and every host): the text, a drop-down of
    the choices and one button to go on, beside Cancel (instead of one button per choice)."""

    def __init__(self, parent, title_text, text, choices, accept, default=None):
        super().__init__(parent)
        self.setWindowTitle(str(title_text))
        self.setObjectName("dropdown_choice_dialog")
        layout = QVBoxLayout(self)
        label = wrapping_text(text)
        label.setObjectName("dropdown_choice_text")
        fit_text(label, text, parent or self, room_beside=80)
        layout.addWidget(label)
        self.combo = QComboBox()
        self.combo.setAccessibleName(tr("Where"))
        for key, words in choices:
            self.combo.addItem(str(words), key)
        if default is not None and self.combo.findData(default) >= 0:
            self.combo.setCurrentIndex(self.combo.findData(default))
        layout.addWidget(self.combo)
        self.buttons = QDialogButtonBox()
        self.accept_button = self.buttons.addButton(str(accept), QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.addButton(tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.combo.setFocus()

    def key(self):
        return self.combo.currentData()


def choose_in_list(parent, title_text, text, choices, accept, default=None):
    """The key of CHOICES ([(key, text)]) picked in a drop-down and confirmed with ACCEPT, or None for Cancel. For a
    list that grows with the hosts: choose() makes a button for each. With AUTO_ANSWER as choose()."""
    if AUTO_ANSWER is not None:
        SHOWN.append((title_text, text, None))
        answer = None if not AUTO_ANSWER else AUTO_CHOICE if AUTO_CHOICE in [key for key, _ in choices] else \
            (choices[0][0] if choices else None)
        log_answer(parent, title_text, text, "Cancel" if answer is None else answer)
        return answer
    dialog = DropdownChoice(parent, title_text, text, choices, accept, default)
    answer = dialog.key() if exec_dropped(dialog) == QDialog.DialogCode.Accepted else None
    log_answer(parent, title_text, text, answer if answer is not None else tr("Cancel"))
    return answer


def ask_first(parent, action, title_text, text, accept, detail=None, details=None, reject=None, keep=None):
    """The app's one confirmation policy: True when ACTION (a key of backend.NEEDS_CONFIRM or APP_NEEDS_CONFIRM) may
    go ahead - at once when backend.needs_confirm(ACTION, DETAIL) says it needs no confirmation, else only when the
    human chose ACCEPT in a destructive confirmation (Cancel the default). KEEP (a stop: {(host, name): listing} of
    stop_keep.read_lists): where a host asks what of a run to save into its project file, the question shows that list
    with a tick per item instead (Stop and save, Stop without saving, Cancel; asked whatever DETAIL says) and returns
    a stop_keep.StopAnswer (true) or False."""
    from . import backend  # here: backend never imports Qt, and the widgets need no backend otherwise
    if keep:
        from . import stop_keep
        lists = stop_keep.asking(keep)
        text = "\n\n".join([str(text), *stop_keep.unsavable(keep)])
        if lists:
            return stop_keep.ask(parent, title_text, text, lists)
    if backend.needs_confirm(action, detail) is None:
        applog.log("INFO", where_of(parent), f"{said(title_text, 200)}: goes ahead without a question (the setting "
                                             f"of {action} needs none)")
        return True
    return confirm(parent, title_text, text, accept, destructive=True, details=details, reject=reject)


# -- fields where a secret's value is typed: a "Show value" toggle beside each, on by default --
# What is typed is shown while typing unless the human turns it off; the choice is one for every such field, kept in the
# app's state (state.json: SHOW_VALUES). A value already stored is never read back into any field.
SHOW_VALUES = "show_secret_values"
_values_shown = [True]  # without a State (tests, a dialog before the window): this run's choice
_toggles = []  # the toggles shown now: a change in one is the change of all


def values_shown():
    from . import state
    kept = state.current()
    return kept.get(SHOW_VALUES, True, bool) if kept is not None else _values_shown[0]


def set_values_shown(on):
    from . import state
    _values_shown[0] = bool(on)
    kept = state.current()
    if kept is not None:
        kept.set(SHOW_VALUES, bool(on))
    try:
        from shiboken6 import isValid
    except ImportError:  # pragma: no cover
        isValid = lambda _w: True  # noqa: E731
    _toggles[:] = [t for t in _toggles if isValid(t)]
    for toggle in _toggles:
        toggle.blockSignals(True)
        toggle.setChecked(bool(on))
        toggle.blockSignals(False)
        apply_echo(toggle.edit)


def apply_echo(edit):
    """EDIT's echo mode: hidden (Password) only for a secret's value while "Show value" is off. A private field (a primary
    password: secret_value(..., private=True)) is hidden until its own toggle is ticked - never by the setting of the
    others."""
    from PySide6.QtWidgets import QLineEdit
    if edit.property("private_value"):
        toggle = getattr(edit, "show_toggle", None)
        hidden = toggle is None or not toggle.isChecked()
    else:
        hidden = bool(edit.property("secret_value")) and not values_shown()
    edit.setEchoMode(QLineEdit.EchoMode.Password if hidden else QLineEdit.EchoMode.Normal)


def secret_value(edit, secret=True, private=False):
    """EDIT (a QLineEdit for a secret's value) with its "Show value" toggle beside it: the row's widget to lay out.
    SECRET False: not a secret's value now (e.g. a token field that names a variable): shown as typed, the toggle
    greyed out. The toggle is edit.show_toggle. PRIVATE: a primary password, not a value kept: hidden by default, whatever
    the others' setting is; its toggle (off at first) shows this field alone, and the setting stays as it is."""
    from PySide6.QtWidgets import QCheckBox
    if private:
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        toggle = QCheckBox(tr("Show value"))
        toggle.setAccessibleName(tr("Show value"))
        toggle.setToolTip(tr("Show what is typed here (a value kept already is never read back)"))
        toggle.edit = edit
        toggle.setChecked(False)
        toggle.toggled.connect(lambda _on, field=edit: apply_echo(field))
        edit.show_toggle = toggle
        edit.setProperty("private_value", True)
        row.addWidget(edit, 1)
        row.addWidget(toggle)
        mark_secret(edit, True)
        return box
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    toggle = QCheckBox(tr("Show value"))
    toggle.setAccessibleName(tr("Show value"))
    toggle.setToolTip(tr("Show what is typed here (a value kept already is never read back)"))
    toggle.edit = edit
    toggle.setChecked(values_shown())
    toggle.toggled.connect(set_values_shown)
    edit.show_toggle = toggle
    _toggles.append(toggle)
    row.addWidget(edit, 1)
    row.addWidget(toggle)
    mark_secret(edit, secret)
    return box


def mark_secret(edit, secret=True):
    """Whether EDIT holds a secret's value now (its echo and toggle follow)."""
    edit.setProperty("secret_value", bool(secret))
    toggle = getattr(edit, "show_toggle", None)
    if toggle is not None:
        toggle.setEnabled(bool(secret))
    apply_echo(edit)


def dry_run_answer(asked, now):
    """(title suffix, note) for a dry run's answer: ASKED and NOW are (what was asked: "board" or "form", its state,
    host, time) when it was asked and when it answered. ("", "") while both are the same; else the answer is for what
    was asked then - said above it, with the host and the time (R2-20: it was shown as the plan of what is shown)."""
    from .files import printable
    kind, state, host, when = asked
    _kind, state_now, host_now, _when = now
    if host != host_now:
        note = tr("Another host was chosen while the dry run ran: this answer is from {host} (asked at {time}), not "
                  "from {now}. Run Dry run again for {now}.", host=printable(host), time=when, now=printable(host_now))
    elif state != state_now and kind == "board":
        note = tr("The board changed while the dry run ran: this answer is for the board as it was at {time} on "
                  "{host}. Run Dry run again for the board as it is now.", time=when, host=printable(host))
    elif state != state_now:
        note = tr("The form changed while the dry run ran: this answer is for the options as they were at {time} on "
                  "{host}. Run Dry run again for the form as it is now.", time=when, host=printable(host))
    else:
        return "", ""
    return " – " + tr("out of date"), note


def show_text(parent, title_text, text, modal=True, error=None, warnings=()):
    """TEXT in a read-only view; returns at once, MODAL: its page veiled until it is closed (see inform). ERROR (the
    reason, one line: the theme's error colour, bold) is above it, WARNINGS (lines) in the warning colour above it too
    - the structure of a message box (MessageDialog), for a text that is long."""
    warnings = [str(line) for line in warnings or () if line]
    # (the launcher's "What fixes it (copy these lines)": never the lines - the button below the text, said_fix.py)
    from . import said_fix
    said = "\n".join(str(line) for line in (error, text, *warnings) if line)
    block = said_fix.found(said) if said_fix.carries(said) else None
    whole = (text, error, list(warnings))  # (as said: the window's fix row reads it - TextWindow)
    if said_fix.carries(said):
        error, text = (said_fix.shown(error) or None) if error else error, said_fix.shown(text)
        warnings = [line for line in (said_fix.shown(line) for line in warnings) if line]
        said_fix.SEEN.append((str(title_text), block))
        del said_fix.SEEN[:-64]
    if AUTO_ANSWER is not None:
        SHOWN.append((title_text, "\n".join([line for line in (error, text, *warnings) if line]) if error or warnings
                      else text, None))
        return
    from . import again
    dialog = TextWindow(parent, title_text, whole[0], error=whole[1], warnings=whole[2],
                        then=again.current(parent), mono=True)
    dialog.resize(760, 520)
    (show_veiled if modal else show_modeless)(dialog)


class Notice(QWidget):
    """An inline message of a page: a sentence in plain words, the raw details expandable (plain text)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.label = plain_label()
        self.label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.toggle = QToolButton()
        self.toggle.setText(tr("Details"))
        self.toggle.setToolTip(tr("Show or hide what sandbox-ai printed"))
        disclosure(self.toggle)
        self.toggle.toggled.connect(lambda on: self.details.setVisible(on))
        close = QToolButton()
        close.setText("×")
        close.setToolTip(tr("Hide this message"))
        close.clicked.connect(self.clear)
        row.addWidget(self.label, 1)
        row.addWidget(self.toggle, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(row)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setFont(MONO)
        self.details.setMaximumHeight(160)
        self.details.hide()
        layout.addWidget(self.details)
        self.hide()

    def show_message(self, text, level="info", details=None):
        if str(text) != self.label.text() or (details or "").strip() != self.details.toPlainText():
            log_notice(self, text, level, details)
        self.label.setText(str(text))
        self.label.setProperty("role", {"warn": "notice-warn", "error": "notice-error", "ok": "notice-ok"}.get(level))
        self.label.style().unpolish(self.label)
        self.label.style().polish(self.label)
        details = (details or "").strip()
        self.details.setPlainText(details)
        self.toggle.setVisible(bool(details))
        self.toggle.setChecked(False)
        self.details.hide()
        self.show()

    def text(self):
        return self.label.text() if self.isVisibleTo(self.parentWidget() or self) or not self.isHidden() else ""

    def clear(self):
        self.label.setText("")
        self.details.setPlainText("")
        self.hide()


# -- background work --

# The command becomes the leader of a process group of its own, so that Cancel reaches its children too.
SETSID = ("import os, sys\n"
          "os.setsid()\n"
          "try:\n"
          "    os.execvp(sys.argv[1], sys.argv[1:])\n"
          "except OSError as exc:\n"
          "    sys.stderr.write(f'cannot run {sys.argv[1]!r}: {exc.strerror}\\n')\n"
          "    sys.exit(127)\n")
CANNOT_RUN = "cannot run "  # the wrapper's own message: the command did not start (status -1, not 127)


class AsyncCommand(QObject):
    """A command run with QProcess, without blocking the window: finished(exit status, stdout, stderr).
    A command that cannot start, crashes, is cancelled or takes longer than TIMEOUT seconds finishes with
    status -1. INPUT (bytes) is written to its standard input, which is then closed (secrets go this way)."""
    finished = Signal(int, str, str)
    KILL_AFTER = 1500  # ms between SIGTERM and SIGKILL when a command is stopped
    stopped = {}  # {QProcess: pid} of every stopped command still running (end_stopped at the app's end)

    def __init__(self, timeout=120, parent=None):
        super().__init__(parent)
        self.timeout, self.process, self.cancelled = timeout, None, False
        # (again.py: what a fix met while its result is handled runs once more - None: this command again, with the
        # same input; Task.run sets its own; origin: the human's action that started it)
        self.again, self.origin, self.input_run = None, None, None
        self.stopping = set()  # stopped commands that have not ended yet (kept until they have)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.stop)

    @property
    def running(self):
        return self.process is not None

    def start(self, argv, input=None):
        if self.process is not None:
            return False
        # Without a parent: a QProcess child that deleteLater() was called on crashes PySide6 when its parent
        # is garbage-collected first. The process is kept in self.process while it runs.
        process = QProcess()
        process.setProgram(sys.executable)
        process.setArguments(["-I", "-c", SETSID, *argv])
        if input is None:
            process.setStandardInputFile(QProcess.nullDevice())
        process.finished.connect(lambda code, status, p=process: self._done(
            p, code if status == QProcess.ExitStatus.NormalExit and not self.cancelled else -1))
        process.errorOccurred.connect(lambda error, p=process: error == QProcess.ProcessError.FailedToStart
                                      and self._done(p, -1, p.errorString()))
        self.process, self.cancelled = process, False
        self.timer.start(int(self.timeout * 1000))
        self.started_at = time.monotonic()
        self.argv_shown = applog.argv_text(argv)
        self.argv_run, self.input_run = list(argv), input
        from . import again
        self.origin = again.current(self.parent() if isinstance(self.parent(), QWidget) else None)
        applog.log("DEBUG", "command", f"started: {self.argv_shown} (timeout {self.timeout:g} s)")
        process.start()
        if input is not None:
            process.write(input if isinstance(input, bytes) else str(input).encode())
            process.closeWriteChannel()
        return True

    def _done(self, process, status, error=""):
        try:
            from shiboken6 import isValid
            if not isValid(process):  # destroyed while it still ran (the app quit): nothing left to read
                return
        except ImportError:  # pragma: no cover
            pass
        if process is not self.process:
            if process in self.stopping:  # a stopped command has ended: no SIGKILL for it any more
                self.stopping.discard(process)
                AsyncCommand.stopped.pop(process, None)
                process.deleteLater()
            return
        self.process = None
        self.timer.stop()
        out = bytes(process.readAllStandardOutput()).decode("utf-8", "replace")
        err = bytes(process.readAllStandardError()).decode("utf-8", "replace") + error
        if status == 127 and err.startswith(CANNOT_RUN):
            status = -1
        took = applog.seconds(time.monotonic() - getattr(self, "started_at", time.monotonic()))
        applog.log("INFO" if status else "DEBUG", "command",
                   f"{'stopped' if self.cancelled else f'exit status {status}'} after {took}: "
                   f"{getattr(self, 'argv_shown', '')}" + (f"\n{applog.tail(err)}" if status and err.strip() else ""))
        if process.state() == QProcess.ProcessState.NotRunning:
            process.deleteLater()
        else:  # stopped: deleted once it has ended (deleting a running QProcess waits for it)
            self.stopping.add(process)
            AsyncCommand.stopped[process] = process.processId()
        from . import image_changes  # (a build, a pull, a removal: the pages that show images read again)
        image_changes.ended(getattr(self, "argv_run", ()), status)
        self.report(status, out, err)

    def sandbox_args(self):
        """The words after `sandbox-ai` of the command that ran (SandboxAI.command's argv: Python, -I, main.py, …),
        or None for another program."""
        argv = [str(word) for word in getattr(self, "argv_run", ()) or ()]
        if len(argv) > 2 and argv[1] == "-I" and argv[2].endswith("main.py"):
            return argv[3:]
        return None

    def report(self, status, out, err):
        """finished(STATUS, OUT, ERR) as SandboxAI.call hands a result on (audit r8 A8-6: the Images page, a board's
        service image, the package search bypassed it): a too-old sandbox-ai's usage said as what it means (with its
        Update), a host's SSH failure cleaned, the words noted with the host they came from (ran.py) and with the fix
        they name (said_fix), and while the handlers run, what failed is the command again (again.py: a fix met
        there - the unlock, the update - runs it once more, with the same handlers)."""
        from . import again, ran, unlock_offer
        args = self.sandbox_args()
        host = ran.host_of_args(args) if args else None
        if args and status not in (0, -2):
            sai = unlock_offer.sai_of(self.parent() if isinstance(self.parent(), QWidget) else None)
            try:
                if host == ran.LOCAL and sai is not None:
                    status, out, err = sai.usage_here(args, (status, out, err))
                elif sai is not None:
                    words = args[4:] if len(args) > 4 and args[3] == "--" else args[3:]
                    status, out, err = sai.usage_clean(host, sai.ssh_clean(host, (status, out, err)), words)
            except Exception as _exc:  # noqa: BLE001 - said as it came
                applog.swallowed("widgets", "AsyncCommand.report: said as it came", _exc)
            from . import said_fix
            said_fix.note((status, out, err), host)
        ran.begin()
        result = ran.note(host, (status, out, err)) if args else (status, out, err)
        noted = ran.taken()
        argv, given = list(getattr(self, "argv_run", ()) or ()), self.input_run
        rerun = self.again or (lambda: self.start(argv, input=given))
        failed = args is not None and status not in (0, -2) and not self.cancelled
        with ran.handling(noted), again.acting(rerun if failed else self.origin), \
                again.handling(rerun if failed else None):
            self.finished.emit(*result)

    def stop(self):
        """End the command and every process it started (its process group): SIGTERM now, SIGKILL after
        KILL_AFTER ms if it still runs. Nothing is waited for (this runs on the GUI thread): the command counts
        as stopped at once (finished(-1, ...)), a new one may start right away."""
        process = self.process
        if process is None:
            return
        self.cancelled = True
        pid = process.processId()
        if pid:
            self._terminate(process, pid)
        else:  # still starting: ended as soon as it runs
            process.started.connect(lambda p=process: self._terminate(p, p.processId()))
        self._done(process, -1, tr("stopped"))

    def _terminate(self, process, pid):
        try:
            os.killpg(pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
        single_shot(self.KILL_AFTER, self, lambda p=process, n=pid: self._kill(p, n))

    @classmethod
    def end_stopped(cls, grace=1.5):
        """When the app quits (no timer fires any more): one wait of at most GRACE seconds for every stopped
        command still running, then SIGKILL to the groups of those still there."""
        deadline = time.monotonic() + grace
        for process, pid in list(cls.stopped.items()):
            if process.state() != QProcess.ProcessState.NotRunning and \
                    not process.waitForFinished(max(0, int((deadline - time.monotonic()) * 1000))):
                try:
                    os.killpg(pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass

    def _kill(self, process, pid):
        """SIGKILL to the group of a stopped command whose lead has not ended yet (while it has not, the group
        number cannot have been reused)."""
        if process in self.stopping and process.state() != QProcess.ProcessState.NotRunning:
            try:
                os.killpg(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass


_keepers = []


class _Run:
    """One call's run on a worker thread, as a thread is asked about it: is_alive() until the call has ended (its
    result handed on), join(timeout) waits for that. The thread itself goes on to the next call."""
    __slots__ = ("ended",)

    def __init__(self):
        self.ended = threading.Event()

    def is_alive(self):
        return not self.ended.is_set()

    def join(self, timeout=None):
        self.ended.wait(timeout)


class _Workers:
    """The daemon threads the ThreadCalls run on: a thread that has finished a call waits up to IDLE seconds for the
    next one, so a page that polls every second (the questions) or every few seconds (the starts, the hosts) does not
    start a new thread each time. Never a queue: a call starts at once on a waiting thread or on a new one, however
    many run (a host that hangs for its whole timeout holds up no other read). At most KEPT threads wait."""
    IDLE = 30.0
    KEPT = 8

    def __init__(self):
        self.lock = threading.Lock()
        self.waiting = []  # [_Worker] with nothing to do
        self.made = 0
        self.held = None  # [function] while calls are held (hold_background), else None

    def hold(self):
        with self.lock:
            if self.held is None:
                self.held = []

    def release(self):
        with self.lock:
            held, self.held = self.held or [], None
        for function in held:
            self.run(function)

    def run(self, function):
        with self.lock:
            if self.held is not None:
                self.held.append(function)
                return
            worker = self.waiting.pop() if self.waiting else None
            if worker is None:
                self.made += 1
                number = self.made
        if worker is None:
            worker = _Worker(self, number)
            worker.job = function
            worker.thread.start()
        else:
            worker.give(function)

    def done(self, worker):
        """WORKER finished a call: True if it waits for the next one, False if it ends (enough wait already)."""
        with self.lock:
            if len(self.waiting) >= self.KEPT:
                return False
            self.waiting.append(worker)
            return True

    def retire(self, worker):
        """WORKER waited IDLE seconds for nothing: True if it may end (no call was given to it meanwhile)."""
        with self.lock:
            if worker in self.waiting:
                self.waiting.remove(worker)
                return True
            return False

    def count(self):
        with self.lock:
            return len(self.waiting)


class _Worker:
    def __init__(self, pool, number):
        self.pool, self.job, self.given, self.taken = pool, None, threading.Event(), threading.Event()
        self.thread = threading.Thread(target=self.loop, name=f"worker-{number}", daemon=True)

    def give(self, function):
        """FUNCTION to run, returning once the thread has taken it - as Thread.start() returns once the thread runs:
        the call's function starts before its caller goes on (a closure the caller changes right after, say)."""
        self.taken.clear()
        self.job = function
        self.given.set()
        self.taken.wait(5)

    def loop(self):
        while True:
            job, self.job = self.job, None
            self.taken.set()
            job()
            del job  # (nothing of the call stays referenced by a waiting thread)
            if not self.pool.done(self):
                return
            if not self.given.wait(self.pool.IDLE):
                if self.pool.retire(self):
                    return
                self.given.wait()  # taken from the waiting ones just now: its call comes
            self.given.clear()


_workers = _Workers()


def hold_background():
    """The calls started from now on wait, in their order, until release_background(): while the window makes itself
    and paints for the first time, the first pages' reads (sandbox-ai's modules loaded and run in their threads, a
    preset catalogue read) would share Python with it - about a seventh of the time to the first paint."""
    _workers.hold()


def release_background():
    """The calls held since hold_background() start now, in their order; those started later at once. (Again: nothing.)"""
    _workers.release()


def _keeper():
    """The parent of every ThreadCall (made on the GUI thread with the first call)."""
    if not _keepers:
        _keepers.append(QObject())
    return _keepers[0]


class ThreadCall(QObject):
    """FUNCTION(*args) in a daemon thread (one of _workers, kept for the next call); finished(result, error) is
    emitted on the GUI thread (the thread that made the ThreadCall), so whatever is connected to it, a lambda too,
    may touch widgets. Whatever the function raises - SystemExit and KeyboardInterrupt too - comes back as ERROR: a
    call always reports.

    An abandoned call (abandon_all() when the window closes) emits nothing: the check and the emit happen under
    one lock, so no result reaches a receiver after it was given up. Once it has reported (or was abandoned and
    its thread has ended), its connections are cut and the Qt object is deleted, so nothing it held stays alive:
    a page that polls makes thousands of calls a day. WORK: what a human started (an install, a copy), not a read;
    wait_all(work_only=True) waits for those alone."""
    finished = Signal(object, object)
    _result = Signal(object, object)  # from the worker thread to this object's (the GUI) thread: queued
    _disposed = Signal()  # from the worker thread, for an abandoned call: let go of it on the GUI thread
    _alive = set()
    _lock = threading.Lock()

    def __init__(self, function, *args, work=True):
        # A child of the keeper: Qt owns it, so the Python object going (on whatever thread drops it last) never
        # deletes it - deleteLater() does, on the GUI thread, once it has reported (never inside its own event).
        super().__init__(_keeper())
        self.function, self.args, self.abandoned, self.thread, self.work = function, args, False, None, work
        self.reported, self.state = False, None  # state: what background() keeps for the call (see _dispose)
        self.noted = ()  # (ran.py: the failed commands of the call, each with the host it ran on)
        with ThreadCall._lock:
            ThreadCall._alive.add(self)
        self._result.connect(self._deliver)
        self._disposed.connect(self._dispose)

    def start(self):
        """Run it on a worker thread (one waiting from an earlier call, or a new one). self.thread answers
        is_alive() and join() for this call, as a thread of its own did."""
        self.thread = _Run()
        _workers.run(self._run)
        return self

    def _run(self):
        try:
            self._call()
        finally:
            self.thread.ended.set()

    def _call(self):
        _worker.call = self
        applog.set_work(self.work)
        from . import ran
        ran.begin()  # (what its commands say is noted with their host, and handed on with its result: ran.py)
        try:
            result, error = self.function(*self.args), None
        except BaseException as exc:  # noqa: BLE001 - reported to the page; SystemExit too (argparse, sys.exit)
            result, error = None, exc
        finally:
            self.noted = ran.taken(error)
            _worker.call = None
            applog.set_work(None)
            if _worker_processes:
                _forget_reaped()
        with ThreadCall._lock:
            if self.abandoned:
                ThreadCall._alive.discard(self)
                try:
                    self._disposed.emit()
                except RuntimeError:  # the Qt object is gone already (the app is closing)
                    pass
                return
            try:
                self._result.emit(result, error)
            except RuntimeError:  # the Qt object is gone already (the app is closing)
                ThreadCall._alive.discard(self)

    @Slot(object, object)
    def _deliver(self, result, error):
        with ThreadCall._lock:
            ThreadCall._alive.discard(self)
            abandoned = self.abandoned
        if not abandoned:
            self.reported = True
            from . import ran
            with ran.handling(self.noted):  # (the words its commands said are their host's while it is handled)
                self.finished.emit(result, error)
        self._dispose()

    @Slot()
    def _dispose(self):
        """On the GUI thread, once the call has reported or was abandoned and its thread is done: everything it holds
        is let go of here (the function, background()'s state: pages, buttons, timers - Qt objects must never be
        deleted by the worker thread dropping the last reference), every connection is cut (a receiver that refers to
        this call would keep both alive for good: the connection is held by the Qt object), and the Qt object is
        deleted later, on this thread. Python attributes (abandoned, thread, work) stay readable for whoever still
        holds the call.

        The connections are cut first, and only then is anything let go of: background()'s state is the receiver of
        finished (a method of a plain object, held weakly), and PySide deletes the receiver of a method that went with
        the GIL released - its QObject destructor, holding one of Qt's signal-slot locks, called this call's Python
        disconnectNotify and waited for the GIL, while a worker that held the GIL waited for the same lock (a connect:
        markdown_view's image reads): both for good (app part 2 of 0.2.84, test_background_deadlock). Cut here, with
        the GIL held, the receiver has no sender left to ask when it goes."""
        import warnings
        with warnings.catch_warnings():  # PySide warns (RuntimeWarning) about a signal with nothing connected
            warnings.simplefilter("ignore", RuntimeWarning)
            for signal_ in (self.finished, self._result, self._disposed):
                try:
                    signal_.disconnect()
                except (RuntimeError, TypeError):  # nothing connected
                    pass
        self.function, self.args, self.state = None, (), None
        try:
            self.deleteLater()
        except RuntimeError:
            pass

    @classmethod
    def running(cls, work_only=False):
        with cls._lock:
            return [call for call in cls._alive if call.thread is not None and call.thread.is_alive()
                    and (call.work or not work_only)]

    @classmethod
    def wait_all(cls, timeout, work_only=False):
        """Wait up to TIMEOUT seconds for every running call (WORK_ONLY: every running call that is work) to
        end; the calls still running."""
        deadline = time.monotonic() + timeout
        for call in cls.running(work_only):
            call.thread.join(max(0.0, deadline - time.monotonic()))
        return cls.running(work_only)

    @classmethod
    def abandon_all(cls):
        with cls._lock:
            for call in cls._alive:
                call.abandoned = True


# -- garbage collection on the GUI thread only --

_collectors = []


def collect_on_gui_thread(interval=250, idle_interval=2000):
    """Python's cycle collector runs in whatever thread happens to allocate: in a worker thread it may delete a Qt
    object (a dialog or page that went, held in a reference cycle), which crashes. From this call on it runs only
    here, on the GUI thread (a QTimer every INTERVAL ms, as often as Python's own thresholds would); the app's start
    and the tests call it once. While little is allocated (the app idles, in the tray say) the look comes less often,
    up to every IDLE_INTERVAL ms (doubled each time nothing was due): fewer wakeups of an idle app."""
    if _collectors:
        return _collectors[0]
    import gc
    thresholds = gc.get_threshold()
    gc.disable()
    timer = QTimer()

    def check():
        counts = gc.get_count()
        if counts[0] > thresholds[0]:
            generation = 2 if counts[1] > thresholds[1] and counts[2] > thresholds[2] else \
                1 if counts[1] > thresholds[1] else 0
            gc.collect(generation)
            if timer.interval() != interval:
                timer.setInterval(interval)
        elif counts[0] < thresholds[0] // 2 and timer.interval() < idle_interval:
            timer.setInterval(min(idle_interval, timer.interval() * 2))
    timer.timeout.connect(check)
    timer.start(interval)
    _collectors.append(timer)
    return timer


# -- the processes background work starts --

_worker = threading.local()  # .call: the ThreadCall whose function runs on this thread
_worker_processes = set()  # subprocess.Popen objects started on a ThreadCall's thread (track_worker_processes)
_worker_lock = threading.Lock()


def track_worker_processes():
    """From now on every subprocess.Popen started on a ThreadCall's thread - also deep inside sandbox-ai's modules
    (`podman pod ps` of the registry read, ssh) - is remembered until it is reaped, so that end_worker_processes()
    can end what still runs when the app quits (otherwise it outlives the app). The app's start calls it once (it
    changes subprocess.Popen for the whole process); returns a function that undoes it (tests)."""
    import subprocess
    original = subprocess.Popen.__init__
    if getattr(original, "_tracks_workers", False):
        return lambda: None

    def init(popen, *args, **kwargs):
        original(popen, *args, **kwargs)
        if getattr(_worker, "call", None) is not None:
            with _worker_lock:
                _worker_processes.add(popen)
    init._tracks_workers = True
    subprocess.Popen.__init__ = init

    def undo():
        subprocess.Popen.__init__ = original
    return undo


def end_worker_processes():
    """SIGKILL to every process a ThreadCall's thread started that has not been reaped yet (an unreaped process keeps
    its number: no other process can be hit), to its whole process group when it leads one (a command and the ssh it
    started); the number signalled. When the app quits: what reads still run is ended without a question (the work
    was asked about and stopped before)."""
    with _worker_lock:
        found = [popen for popen in _worker_processes if popen.returncode is None]
        _worker_processes.clear()
    ended = 0
    for popen in found:
        try:
            if os.getpgid(popen.pid) == popen.pid:
                os.killpg(popen.pid, signal.SIGKILL)
            else:
                os.kill(popen.pid, signal.SIGKILL)
            ended += 1
        except (ProcessLookupError, PermissionError):
            pass
    return ended


def _forget_reaped():
    with _worker_lock:
        for popen in [p for p in _worker_processes if p.returncode is not None]:
            _worker_processes.discard(popen)


def _hold(widget):
    """Disable WIDGET while a background() call that started from it runs; calls with the same widget are counted,
    so the first one to end does not enable it while another still runs. What it was before the first comes back."""
    try:
        held = widget.property("_background_held") or 0
        if not held:
            widget.setProperty("_background_enabled", widget.isEnabled())
        widget.setProperty("_background_held", held + 1)
        widget.setEnabled(False)
    except RuntimeError:  # deleted meanwhile
        pass


def _release(widget):
    try:
        held = (widget.property("_background_held") or 1) - 1
        widget.setProperty("_background_held", held)
        if not held:
            widget.setEnabled(widget.property("_background_enabled") is not False)
    except RuntimeError:  # deleted meanwhile
        pass


def held(widget):
    """True while a background() call started from WIDGET runs."""
    return bool(widget.property("_background_held"))


class _Call:
    """What one background() call keeps: never the ThreadCall itself, so nothing connected to the call refers
    back to it (see ThreadCall._dispose)."""

    def __init__(self, done, sources, owner, counted, work, name, timeout, what=None, rerun=None, origin=None):
        self.done, self.sources, self.owner, self.counted, self.work = done, sources, owner, counted, work
        # (again.py: RERUN starts this call once more with the same DONE; ORIGIN is the human's action it is part of)
        self.rerun, self.origin = rerun, origin
        from . import again
        self.after = again.continued()  # (the start that was resumed for the action this call is part of, or None)
        self.name, self.began, self.answered, self.timer, self.timeout = name, time.monotonic(), False, None, timeout
        self.what = what or name  # what the call does, in words (background's WHAT, or describe()'s)

    def owner_alive(self):
        if self.owner is None:
            return True
        try:
            from shiboken6 import isValid
            return isValid(self.owner)
        except ImportError:  # pragma: no cover
            return True

    def ended(self, result, error):
        """The thread's result (on the GUI thread): the sources work again, the owner's count goes down, and DONE
        gets it - unless DONE got a TimeoutError already (the late result is dropped)."""
        if self.timer is not None:  # (dropped here, not in expired(): never inside its own signal)
            self.timer.stop()
            self.timer = None
        ended_log(self.what, self.work, time.monotonic() - self.began, error, self.answered)
        for widget in self.sources:
            _release(widget)
        alive = self.owner_alive()
        if self.counted and alive:  # a late result (after the window's end) never reaches a deleted page
            self.owner._background -= 1
            if self.work:
                self.owner._work -= 1
            activity().changed.emit()
        if alive:
            self.answer(result, error)

    def expired(self):
        """No result within TIMEOUT: DONE gets a TimeoutError now. The thread cannot be stopped: its buttons stay
        disabled and its owner busy until it really ends (a second start of the same action meanwhile would run
        it twice)."""
        applog.log("WARNING", "background", f"no answer within {int(self.timeout)} s: {self.what} - still running "
                   "(it cannot be stopped; its buttons stay disabled until it ends, its result is dropped)")
        if self.owner_alive():
            self.answer(None, TimeoutError(tr("No answer within {seconds} s.", seconds=int(self.timeout))))

    def answer(self, result, error):
        if self.answered:
            return
        self.answered = True
        done, self.done = self.done, None
        rerun, self.rerun = self.rerun, None
        origin, self.origin = self.origin, None
        from . import again
        try:
            # (a fix met while the result is handled runs the call again when the call itself failed, else the
            # action it is part of: again.current)
            failed = rerun is not None and again.failed(result, error)
            after, shown = self.after, again.SAID[0]
            with again.acting(rerun if failed else origin), again.handling(rerun if failed else None):
                if after is None:
                    done(result, error)
                else:  # (what it starts in turn goes on after that resume too)
                    with again.continuing(*after):
                        done(result, error)
            if after is not None and failed and again.SAID[0] == shown:
                # What went on after a resume failed and its handler showed no box: said, with Try again - never
                # dropped (live audit r6 G9).
                from . import live_fixes
                live_fixes.continued_failed(self.owner if self.owner_alive() else None, after, result, error, rerun)
        except Exception as exc:  # noqa: BLE001 - written as the exception hook writes it, the app goes on as before
            # Raised by what handles the call's result: the entry names the call whose result it was - the hook named
            # only the widget that had the focus then.
            text = applog.entry(type(exc), exc, exc.__traceback__,
                                delivered=f"the result of a background call: {self.what}")
            applog.write(text)
            applog.notify("ERROR", applog.component(exc.__traceback__)[0], text.split("\n", 1)[1])


_described = {}  # describe(): {code object: the words found for it}
_DESCRIBE_SKIP = {"self", "sai", "page", "window", "host", "args", "kwargs", "get", "append", "items", "keys", "values",
                  "isinstance", "len", "list", "dict", "set", "tuple", "str", "int", "bool", "sorted", "any", "all",
                  "min", "max", "print", "range", "enumerate", "zip", "getattr", "hasattr", "json", "os", "path",
                  "Path", "strip", "split", "join", "startswith", "endswith", "partition", "format", "update",
                  "setdefault", "pop", "add", "extend", "lower", "replace", "exists", "time", "monotonic", "Exception",
                  "OSError", "ValueError", "RuntimeError", "TypeError", "KeyError", "type", "iter", "next", "float",
                  "frozenset", "repr", "open", "read", "write", "close", "dumps", "loads", "isfile", "isdir"}


def _called_names(code, depth=0):
    """The names CODE (and the functions and lambdas defined in it) looks up, in order: what it calls."""
    names = list(code.co_names)
    if depth < 3:
        for const in code.co_consts:
            if hasattr(const, "co_names"):
                names += _called_names(const, depth + 1)
    return list(dict.fromkeys(names))


# SandboxAI's methods that run the command their arguments name: described as "sandbox-ai command" (its arguments
# follow), not by their docstring ("(exit status, stdout, stderr) of a sandbox-ai command that does not need…").
RUNNERS = ("call", "host_run", "host_json")


def describe(function):
    """What FUNCTION (handed to background()) does, in words, for the log: its name without the "<locals>" parts, the
    first sentence of its docstring and, for a lambda or an inner function, the sandbox-ai calls it makes - not only
    `Prerequisites.check_prerequisites.<locals>.read`. Worked out once per function's code."""
    import functools
    inner = function
    while isinstance(inner, functools.partial):
        inner = inner.func
    code = getattr(inner, "__code__", None) or getattr(getattr(inner, "__func__", None), "__code__", None)
    key = code if code is not None else getattr(inner, "__qualname__", None) or type(inner).__name__
    found = _described.get(key)
    if found is not None:
        return found
    qualname = str(getattr(inner, "__qualname__", None) or getattr(inner, "__name__", None) or type(inner).__name__)
    if type(getattr(inner, "__self__", None)).__name__ == "SandboxAI":
        if getattr(inner, "__name__", None) in RUNNERS:  # (its arguments are the command: arguments_text)
            _described[key] = "sandbox-ai command" if inner.__name__ == "call" else "sandbox-ai command on a host"
            return _described[key]
        qualname = f"sandbox-ai {getattr(inner, '__name__', qualname)}"
    short = qualname.replace(".<locals>", "")
    doc = (getattr(inner, "__doc__", None) or "").strip() if code is not None else ""
    sentence = " ".join(doc.split("\n\n")[0].split()).split(". ")[0].rstrip(".")
    words = short + (f" ({sentence[:117] + '…' if len(sentence) > 118 else sentence})" if sentence else "")
    if code is not None and ("<lambda>" in qualname or "<locals>" in qualname or not sentence):
        names = _called_names(code)
        try:
            from . import backend
            known = [n for n in names if n not in _DESCRIBE_SKIP and hasattr(backend.SandboxAI, n)]
        except Exception:  # noqa: BLE001 - the names it looks up then
            known = []
        if not known:
            known = [n for n in names if n not in _DESCRIBE_SKIP and not n.startswith("_")][:4]
        if known:
            words += " calling " + ", ".join(known[:5]) + (" …" if len(known) > 5 else "")
    if len(_described) > 4000:
        _described.clear()
    _described[key] = words
    return words


# Parameters whose argument is never logged (set_secret's VALUE, save_token's TOKEN, add_login's SECRET...).
SECRET_PARAMETER = re.compile(r"(?i)value|secret|token|passw|key|cred|auth|code|input|data|content|text")


def arguments_text(function, args, limit=200):
    """ARGS of a background call of FUNCTION for the log: the argument of a parameter whose name says it may be a
    secret (value, secret, token, password, key, ...) masked, and so is one whose parameter is not known; short values
    as they are (one that looks like a token masked: applog.argv_text), a list or a mapping by its size, anything else
    by its type."""
    import inspect
    try:
        bound = inspect.signature(function).bind_partial(*args).arguments
    except (TypeError, ValueError):
        return f"<{len(args)} arguments>"
    shown = []
    for name, value in bound.items():
        for one in (value if isinstance(value, tuple) and name not in ("self",) and
                    inspect.signature(function).parameters[name].kind == inspect.Parameter.VAR_POSITIONAL
                    else (value,)):
            if SECRET_PARAMETER.search(name):
                shown.append("***")
            elif isinstance(one, (str, int, float, bool)) or one is None:
                shown.append(str(one))
            elif isinstance(one, (list, tuple, set, frozenset, dict)):
                shown.append(f"<{type(one).__name__} of {len(one)}>")
            else:
                shown.append(f"<{type(one).__name__}>")
    return applog.argv_text(shown, limit)


# A read of a start that ended between the list and the question ("NAME is stopped: its devices are listed while it
# runs ...", "NAME does not run now (...)": sandbox-ai net.NotRunning) is no failure: it stopped meanwhile.
STOPPED_MEANWHILE = re.compile(r"\bis stopped: |\bdoes not run now \(")
# Called on the GUI thread when a call found its start stopped meanwhile: the list is read again (the Sandboxes page
# registers its stopped_meanwhile through on_stopped_meanwhile). A page is held weakly (weakref.WeakMethod): a module
# list that held the page - and through it its window's backend - kept every closed window alive.
stopped_meanwhile_hooks = []


def on_stopped_meanwhile(method):
    """Call the bound METHOD (a page's) when a call found its start stopped meanwhile, for as long as its object lives:
    held weakly, never keeping a closed window's page or backend alive; a dead one is dropped at the next call."""
    import weakref
    stopped_meanwhile_hooks.append(weakref.WeakMethod(method))


def stopped_meanwhile(error):
    """ERROR (a background call's) says that the start it asked about is stopped now (STOPPED_MEANWHILE)."""
    return error is not None and not isinstance(error, TimeoutError) and bool(
        STOPPED_MEANWHILE.search(applog.error_text(error)))


def ended_log(what, work, seconds, error, timed_out=False):
    """The end of a background call in the log: work (a human's action) at INFO; a read at DEBUG, its failure at INFO
    once per change of the error (a poll that fails every few seconds is said once, then at DEBUG). TIMED_OUT: its
    caller was told of a timeout already (the late end is said, its result dropped)."""
    took = applog.seconds(seconds)
    late = " (late: its caller had a timeout already, the result is dropped)" if timed_out else ""
    if error is None:
        applog.log("INFO" if work or timed_out else "DEBUG", "background", f"done in {took}: {what}{late}")
        return
    if stopped_meanwhile(error):
        # What it is: the start ended meanwhile - said at INFO, and the list is read again (never "failed ...").
        applog.log("INFO", "background", f"it stopped meanwhile ({took}): {what}: {applog.error_text(error)}")
        for hook in list(stopped_meanwhile_hooks):
            call = hook() if isinstance(hook, weakref.WeakMethod) else hook  # (a test's plain function: as it is)
            if call is None:  # its page is gone: so is the hook
                with contextlib.suppress(ValueError):
                    stopped_meanwhile_hooks.remove(hook)
                continue
            try:
                call()
            except Exception as exc:  # noqa: BLE001 - a page that is gone: its hook goes too
                with contextlib.suppress(ValueError):
                    stopped_meanwhile_hooks.remove(hook)
                applog.log("DEBUG", "background", f"a refresh after a stop meanwhile was dropped: {exc}")
        return
    said = f"failed after {took}: {what}: {applog.error_text(error)}{late}"
    if work:
        applog.log("WARNING", "background", said)
    else:
        applog.changed(("background", what), "INFO", "background", said, quiet="DEBUG")


def background(function, *args, done, source=None, owner=None, timeout=None, work=False, what=None):
    """Run FUNCTION(*args) in a thread, never on the GUI thread (which must keep answering approvals);
    DONE(result, error) runs on the GUI thread, once. SOURCE (a widget or a list of them, e.g. the button
    that started it) is disabled until the thread ends; OWNER (a page) counts its running calls for busy(), and
    a late result never reaches it once it is deleted. WORK (True for what a human started that changes
    something: an install, a start, a write) also counts for working(): the window's busy bar and the question
    when it is closed. A read or a poll (the default) shows as neither, and quitting ends it without a question.
    After TIMEOUT seconds without a result, DONE gets a TimeoutError (a late result is dropped). WHAT: what the call
    does, in words, for the log (else describe()d from FUNCTION); its start and end are logged with it (work at
    INFO, a read at DEBUG, a timeout at WARNING). Returns the ThreadCall."""
    sources = [w for w in (source if isinstance(source, (list, tuple)) else [source]) if w is not None]
    for widget in sources:
        _hold(widget)
    counted = owner is not None
    if counted:
        owner._background = getattr(owner, "_background", 0) + 1
        owner._work = getattr(owner, "_work", 0) + (1 if work else 0)
        activity().changed.emit()  # the window's busy indicator: which pages have work running
    name = getattr(function, "__qualname__", None) or repr(function)
    words = str(what) if what else describe(function)
    runner = not what and args and words.startswith("sandbox-ai command")
    if runner:  # the command is what it does: named in its end line too (a failed read is said at INFO)
        words = f"{words}: {arguments_text(function, args)}"
    if work or applog.debugging() or applog._debug_wanted:
        on = f" for {type(owner).__name__}" if owner is not None else ""
        given = f" with {arguments_text(function, args)}" if args and not runner else ""
        applog.log("INFO" if work else "DEBUG", "background",
                   f"started: {words}{given}{on}" + (f" (timeout {timeout:g} s)" if timeout else ""))
    from . import again

    def rerun():
        if owner is not None and not again.alive(owner):
            return None
        return background(function, *args, done=done, source=[w for w in sources if again.alive(w)], owner=owner,
                          timeout=timeout, work=work, what=what)
    state = _Call(done, sources, owner, counted, work, name, timeout, words, rerun=rerun,
                  origin=again.current(owner if owner is not None else sources[0] if sources else None))
    call = ThreadCall(function, *args, work=work)
    # PySide holds a connected method of a plain Python object only weakly: the call keeps STATE (STATE never
    # refers to the call, so nothing is held in a circle; both go once the call has reported).
    call.state = state
    call.finished.connect(state.ended)
    if timeout:
        state.timer = QTimer()
        state.timer.setSingleShot(True)
        state.timer.timeout.connect(state.expired)
        state.timer.start(int(timeout * 1000))
    return call.start()
