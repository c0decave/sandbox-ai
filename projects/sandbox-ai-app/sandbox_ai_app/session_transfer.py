"""Copy to host… and Move to host… of the Sessions page: a session of this machine started again on a host of
`sandbox-ai hosts` (`sandbox-ai session copy|move NAME HOST [--as NAME] [--map=LOCAL=REMOTE]... [--check]`).

The dialog offers the hosts (this machine left out), the session's name there and every folder or file of this machine
the session's options name, each where it lies there (the same path unless changed: only a changed one becomes
--map). Check only runs sandbox-ai's dry run on that host (the folders there, the MCP servers it knows, its login of the
agent, a session of that name there already); Copy (Move) checks and starts it there - Move then stops the session here,
asked first (session-move). A session of that name there is refused, or replaced when chosen (--replace, asked first:
session-replace). The command runs in the background; what it says (the problems, the dry run's complaints and
warnings) is shown in the dialog, with a progress bar and the phase it is in (checking, sending, importing, starting:
`--progress json`, which the command says on standard error as it goes). Cancel - and Close while it runs, after a
question - end the command (SIGTERM to its group: it ends the connection and what it started there, removes its partial
files and thaws the session), so that nothing keeps running unseen in the background and the next copy is not refused
by what this one left.

With a sandbox-ai that carries a session's state (0.1.193 on), Its state along (on by default) takes its HOME with the
agent's conversation, its memory, checkpoints and network approvals too (sandbox-ai session_state.transfer: the archive
sent over SSH and imported there, then resumed there); off, only its configuration (--config-only), as before. Its
workspace's files (--with-workspace), its logins and keys (--include-secrets: session-export-secrets) and its network
approvals granted again there (--grant-approvals: session-grant-approvals) go along only when ticked, the last two
asked first."""
from __future__ import annotations

import functools
import os
import threading

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLineEdit, QPlainTextEdit, QProgressBar,
    QPushButton, QScrollArea, QToolButton, QVBoxLayout, QWidget,
)

from . import applog
from . import backend, unlock_offer
from . import l10n
from .files import printable, printable_text
from .host_choice import HostChooser, follow_hosts
from .i18n import tr
from .name_fields import alive
from .widgets import ask_first, background, confirm, output_text, outcome, plain_label, safe_tooltip, set_enabled

OUTPUT_LINES = 400  # lines of the command's output the dialog keeps (the last ones)
PROGRESS_STEPS = 1000  # the bar's resolution


def phase_texts():
    """The phase a command says it is in (transfer_progress.PHASES), as the dialog shows it."""
    return {"checking": tr("Checking"), "packing": tr("Packing the state"),
            "transferring": tr("Sending the state"), "unpacking": tr("Unpacking on the host"),
            "importing": tr("Checking and keeping it on the host"), "starting": tr("Starting it on the host"),
            "cleaning": tr("Cleaning up"), "done": tr("Done")}


def size_text(size):
    size = float(size or 0)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if size < 1024 or unit == "GiB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{l10n.decimal(size, 1)} {unit}"  # (the language's mark)
        size /= 1024


class SessionTransferDialog(QDialog):
    """Session NAME of this machine to a host: copied (MOVE False) or moved. OWNER (the page) counts the command as
    its work; SUCCEEDED(host) runs after a copy or move that succeeded (the page reads its lists again)."""
    _fed = Signal(str)  # what the command says, from the worker thread: queued to the GUI thread

    def __init__(self, parent, sai, name, move=False, owner=None, succeeded=None):
        super().__init__(parent)
        # (moving and done_on: never move or done, which would hide QWidget.move and QDialog.done - reject() calls
        # done() through Python, and Close did nothing: "'bool' object is not callable")
        self.sai, self.name, self.moving = sai, name, move
        self.owner, self.succeeded = owner, succeeded
        self.paths, self.edits, self.problems, self.running, self.done_on = [], {}, [], False, None
        self.cancel_event, self.cancelling, self.close_when_done, self.said = threading.Event(), False, False, ""
        self._fed.connect(self.fed)
        self.setWindowTitle(tr("Move session {name} to a host", name=printable(name)) if move else
                            tr("Copy session {name} to a host", name=printable(name)))
        layout = QVBoxLayout(self)
        self.state_supported = _state_supported(sai)
        self.intro = plain_label("")
        layout.addWidget(self.intro)
        self.logins_note = plain_label("", role="secondary")
        layout.addWidget(self.logins_note)
        self.host = HostChooser(sai, tr("The host it starts on (sandbox-ai hosts; this machine is not offered)"),
                                local=False)
        self.host.changed.connect(lambda _host: self.update_buttons())
        layout.addWidget(self.host)
        self.no_host = plain_label(tr("No host yet: add one on the Hosts page (sandbox-ai hosts add)."),
                                   role="secondary")
        layout.addWidget(self.no_host)
        form = QFormLayout()
        self.new_name = QLineEdit(name)
        self.new_name.setAccessibleName(tr("Name there"))
        self.new_name.setToolTip(safe_tooltip(tr("The session's name on the host (--as; the same unless changed)")))
        self.new_name.setMaxLength(40)
        form.addRow(tr("Name there"), self.new_name)
        layout.addLayout(form)
        self.replace = QCheckBox(tr("Replace a session of that name there"))
        self.replace.setToolTip(safe_tooltip(tr(
            "A session of that name on the host is deleted first, its HOME there too (--replace). Without, the copy "
            "is refused when there is one: started again, it would keep its own options, not these.")))
        layout.addWidget(self.replace)
        self.replace.setVisible(_replace_supported(sai))  # (in the dialog first: no window of its own for a moment)
        # What goes along: its state (on by default), or only its configuration.
        self.state = QCheckBox(tr("With its state: HOME, the agent's conversation, memory, checkpoints"))
        self.state.setToolTip(safe_tooltip(tr(
            "Its HOME with the agent's conversation, the project's agent memory, the checkpoints and its network "
            "approvals go along, checked there before anything is kept; a running session pauses for the snapshot. "
            "Off: only its configuration, started afresh there (--config-only)")))
        self.state.setChecked(True)
        self.with_workspace = QCheckBox(tr("Its workspace's files too"))
        self.with_workspace.setToolTip(safe_tooltip(tr(
            "The workspace's files go along into its folder there, which must be new or empty (--with-workspace); "
            "without, the folder of that path there (or as mapped below) is used")))
        self.with_secrets = QCheckBox(tr("With logins and keys"))
        self.with_secrets.setToolTip(safe_tooltip(tr(
            "Its logins, keys and secrets go along (asked first; --include-secrets); without, the host uses its own "
            "login")))
        self.grant = QCheckBox(tr("Grant its network approvals again there"))
        self.grant.setToolTip(safe_tooltip(tr(
            "What it was allowed on the network is granted again there as options of that session (asked first; "
            "--grant-approvals); without, it asks again when it needs them")))
        for box in (self.state, self.with_workspace, self.with_secrets, self.grant):
            layout.addWidget(box)
            box.setVisible(self.state_supported)
        self.state.toggled.connect(lambda _on: self.update_texts())
        self.update_texts()
        layout.addWidget(plain_label(tr("Folders and files of the session: where each one lies on the host. One that "
                                        "lies elsewhere there is changed here (--map); the others stay the same.")))
        self.folders = QWidget()
        self.folders_form = QFormLayout(self.folders)
        self.folders_form.setContentsMargins(0, 0, 0, 0)
        # (each path above its field: beside it, a long path was a column a few letters wide in a large font - lower
        # than its text, most of it cut)
        self.folders_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.folders)
        scroll.setMaximumHeight(220)
        scroll.setAccessibleName(tr("Folders of the session"))
        layout.addWidget(scroll)
        self.status = plain_label(tr("Reading the session's folders…"), role="secondary", selectable=True)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.status)
        # The command read a secret (the session's, or what it takes along) and they are locked: Unlock… right here,
        # then the same check, copy or move runs once more (this machine's secrets: where the command reads them).
        self.unlock_button = unlock_offer.UnlockButton(self, lambda: self.run(check=self.last_check), host="local")
        self.last_check = False
        layout.addWidget(self.unlock_button, 0, Qt.AlignmentFlag.AlignLeft)
        # How far it is: the phase it is in and a bar (busy while its size is not known); only while it runs.
        self.progress_box = QWidget()
        row = QHBoxLayout(self.progress_box)
        row.setContentsMargins(0, 0, 0, 0)
        self.bar = QProgressBar()
        self.bar.setAccessibleName(tr("Progress"))
        self.bar.setTextVisible(False)
        self.bar.setMaximumHeight(14)
        self.phase = plain_label("", role="secondary")
        row.addWidget(self.bar, 1)
        row.addWidget(self.phase, 2)
        self.progress_box.hide()
        layout.addWidget(self.progress_box)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setAccessibleName(tr("What sandbox-ai said"))
        self.output.setMaximumBlockCount(OUTPUT_LINES)
        self.output.setMinimumHeight(110)
        self.output.hide()
        layout.addWidget(self.output, 1)
        buttons = QDialogButtonBox()
        self.check_button = QPushButton(tr("Check only"))
        self.check_button.setAccessibleName(tr("Check only"))
        self.check_button.setToolTip(safe_tooltip(tr("Only check that it can start on the host as it is: a dry run "
                                                     "there, nothing starts (--check)")))
        self.check_button.clicked.connect(lambda _=False: self.run(check=True))
        self.go_button = QPushButton(tr("Move") if move else tr("Copy"))
        self.go_button.setAccessibleName(tr("Move to the host") if move else tr("Copy to the host"))
        self.go_button.setToolTip(safe_tooltip(
            tr("Check it on the host, start it there, then stop it here ({command})", command="sandbox-ai session move")
            if move else tr("Check it on the host and start it there ({command})", command="sandbox-ai session copy")))
        if move:
            self.go_button.setProperty("role", "danger")
        self.go_button.clicked.connect(lambda _=False: self.run(check=False))
        self.cancel_button = QPushButton(tr("Cancel"))
        self.cancel_button.setAccessibleName(tr("Cancel the command"))
        self.cancel_button.setToolTip(safe_tooltip(tr(
            "Ends the command that runs, the connection and what it started on the host; what it made is removed "
            "and the session is thawed")))
        self.cancel_button.clicked.connect(lambda _=False: self.cancel())
        self.cancel_button.hide()
        self.close_button = QPushButton(tr("Close"))
        self.close_button.clicked.connect(lambda _=False: self.reject())
        buttons.addButton(self.check_button, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.addButton(self.go_button, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.addButton(self.cancel_button, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.addButton(self.close_button, QDialogButtonBox.ButtonRole.RejectRole)
        layout.addWidget(buttons)
        self.resize(640, 480)
        follow_hosts(self, self.update_buttons)  # a host added or removed meanwhile: the buttons follow
        self.update_buttons()
        background(self.sai.session_transfer_plan, name, timeout=60,
                   what=f"reading which folders session {name} names (sandbox-ai session plan)",
                   done=lambda result, error: alive(self) and self.plan_read(result, error))

    def with_state(self):
        return self.state_supported and self.state.isChecked()

    def update_texts(self):
        state = self.with_state()
        for box in (self.with_workspace, self.with_secrets, self.grant):
            box.setEnabled(state)
        self.intro.setText(
            (tr("It goes there with its state and continues there, checked there first; then it is stopped here (its "
                "HOME stays until it is deleted).") if self.moving else
             tr("It goes there with its state and continues there as a session of its own, checked there first; this "
                "one stays as it is.")) if state else
            (tr("Its configuration starts again there as a session of its own, checked there first; then it is "
                "stopped here (its HOME stays until it is deleted).") if self.moving else
             tr("Its configuration starts again there as a session of its own, checked there first; this one stays "
                "as it is.")))
        self.logins_note.setText(
            tr("Logins and keys go along only when ticked (asked first); otherwise the host uses its own.") if state
            else tr("Logins and the session's HOME are not copied: the host uses its own."))

    # -- the session's folders --

    def plan_read(self, result, error):
        if error is not None:
            self.status.setText(tr("The session's folders could not be read: {error}",
                                   error=printable_text(error)[:400]))
            return
        paths, self.problems = result
        self.paths = [path for path in paths if isinstance(path, str)]
        applog.log("INFO", "session transfer", f"session {printable(self.name)}: {len(self.paths)} folders and files "
                   "named" + (f"; cannot go along: {applog.redact('; '.join(map(str, self.problems)))[:600]}"
                              if self.problems else ""))
        for path in self.paths:
            edit = QLineEdit(path)
            edit.setAccessibleName(tr("{path} on the host", path=printable(path)))
            edit.setToolTip(safe_tooltip(tr("Where {path} lies on the host (the same unless changed)",
                                            path=printable(path))))
            # … chooses it from the host's folders (remote_chooser: listed over SSH, its path there as it is)
            browse = QToolButton()
            browse.setText("…")
            browse.setAccessibleName(tr("Choose…"))
            browse.setToolTip(tr("Choose where it lies from the folders of the host chosen"))
            browse.clicked.connect(lambda _=False, p=path, e=edit: self.browse(p, e))
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.addWidget(edit, 1)
            line.addWidget(browse)
            self.folders_form.addRow(printable(path), row)
            self.edits[path] = edit
        lines = [tr("No folder or file of this machine is named.") if not self.paths else
                 tr("Folders and files: {count}", count=len(self.paths))]
        lines += [tr("Cannot be taken along: {problem}", problem=printable_text(problem)[:400]) for problem in self.problems]
        self.status.setText("\n".join(lines))

    def browse(self, local, edit):
        """Where LOCAL (a folder or file of this machine) lies on the host chosen: chosen from that host's folders."""
        host = self.host.host()
        if host is None:
            self.status.setText(tr("Choose a host first."))
            return
        from . import remote_chooser as RC
        path = RC.choose(self, host, tr("{path} on the host", path=printable(local)),
                         "file" if os.path.isfile(local) else "folder", "transfer", start=edit.text().strip(),
                         sai=self.sai)
        if path:
            edit.setText(path)

    def maps(self):
        """[(local, remote)] of the folders whose place on the host was changed."""
        found = []
        for local, edit in self.edits.items():
            remote = edit.text().strip()
            if remote and remote.rstrip("/") != local.rstrip("/"):
                found.append((local, remote))
        return found

    # -- the command --

    def update_buttons(self):
        if not alive(self):
            return
        host = self.host.host()
        self.no_host.setVisible(host is None)
        why = (tr("A command runs.") if self.running else
               tr("Choose a host first.") if host is None else None)
        set_enabled(self.check_button, why is None, why)
        # Done there (or moved: it no longer runs here): not a second time; a copy may go to another host still.
        go_why = why or (tr("Done: it runs on {host}.", host=printable(self.done_on))
                         if self.done_on and (self.moving or self.done_on == host) else None)
        set_enabled(self.go_button, go_why is None, go_why)
        self.cancel_button.setVisible(self.running)

    def run(self, check=False):
        """Check only (CHECK) or Copy/Move: `sandbox-ai session copy|move ...` in the background; a move is asked
        first (session-move)."""
        host = self.host.host()
        if host is None or self.running:
            return
        new_name = self.new_name.text().strip() or self.name
        command = "move" if self.moving else "copy"
        maps = self.maps()
        replace = not self.replace.isHidden() and self.replace.isChecked()
        progress = _progress_supported(self.sai)
        try:
            backend.session_transfer_args(command, self.name, host, new_name, maps, check, replace, progress=progress)
        except ValueError as exc:
            applog.log("INFO", "session transfer", f"{command} of session {printable(self.name)} to "
                                                   f"{printable(host)} refused: {applog.error_text(exc)}")
            self.show_output(tr("Not started: {error}", error=printable_text(exc)))
            return
        state = self.with_state()
        secrets = state and self.with_secrets.isChecked() and not check
        grant = state and self.grant.isChecked() and not check
        if self.moving and not check and not ask_first(
                self, "session-move", tr("Move to host"),
                (tr("Take session {name} with its state to {host} as {new}, start it there, then stop it here? Its "
                    "HOME stays here until it is deleted.", name=printable(self.name), host=printable(host),
                    new=printable(new_name)) if state else
                 tr("Start session {name} on {host} as {new}, then stop it here? Its HOME stays here until it is "
                    "deleted; logins and HOME are not copied.", name=printable(self.name), host=printable(host),
                    new=printable(new_name))), tr("Move")):
            return
        if secrets and not ask_first(self, "session-export-secrets", tr("With logins and keys"), tr(
                "Take the logins, keys and secrets of its HOME along ({what})? Whoever has them can log in as you.",
                what=printable(host)), tr("Yes, with logins and keys")):
            return
        if grant and not ask_first(self, "session-grant-approvals", tr("Grant network approvals"), tr(
                "Grant its network approvals again, as options of that session ({what})? It reaches those "
                "destinations at every start.", what=printable(host)), tr("Yes, grant them")):
            return
        if not check and not ask_first(
                self, "session-replace", tr("Replace on host"),
                tr("Delete the session {new} on {host} first, its HOME there too, if there is one?",
                   new=printable(new_name), host=printable(host)), tr("Replace"), detail={"replace": replace}):
            return
        function = self.sai.session_move if self.moving else self.sai.session_copy
        if self.state_supported:  # (an older sandbox-ai is called as before: it knows none of these)
            function = functools.partial(function, state=state, with_workspace=state and self.with_workspace.isChecked(),
                                         include_secrets=secrets, grant=grant, progress=progress)
        elif progress:
            function = functools.partial(function, progress=progress)
        applog.log("INFO", "session transfer", f"{'check of the ' if check else ''}{command} of session "
                   f"{printable(self.name)} to {printable(host)} as {printable(new_name)}"
                   + (f", folders mapped: {len(maps)}" if maps else "") + (", replacing it there" if replace else "")
                   + (", with its state" if state else ", only its configuration" if self.state_supported else ""))
        self.running = True
        self.unlock_button.hide()
        self.cancel_event.clear()
        self.cancelling, self.said = False, ""
        self.status.setText(tr("Checking on {host}…", host=printable(host)) if check else
                            tr("Checking and starting on {host}… (this can take minutes)", host=printable(host)))
        self.begin_progress()
        self.update_buttons()
        # --replace only when chosen: a sandbox-ai without it is called as before
        args = (self.name, host, new_name, maps, check) + ((True,) if replace else ())

        def watched():
            # what the command says comes into the dialog as it comes; Cancel ends it with everything it started
            with self.sai.watching(output=self.feed, cancelled=self.cancel_event.is_set):
                return function(*args)
        background(watched, owner=self.owner, work=True,
                   what=f"sandbox-ai session {command} {self.name} {host}" + (" (check only)" if check else ""),
                   source=[self.check_button, self.go_button],
                   timeout=backend.TRANSFER_SECONDS + 60 + (backend.STATE_SECONDS if state else 0),
                   done=lambda result, error: self.ran(host, check, result, error))

    # -- how far it is --

    def feed(self, text):
        """What the command says (any thread): its progress lines move the bar, the rest is shown as it comes."""
        try:
            self._fed.emit(str(text))
        except RuntimeError:  # the dialog is gone
            pass

    @Slot(str)
    def fed(self, text):
        self.said += text
        *lines, self.said = self.said.split("\n")
        shown = []
        for line in lines:
            event = self.sai.progress_event(line)
            if event is None:
                shown.append(line)
            else:
                self.apply_event(event)
        if shown and self.running:
            self.output.show()
            self.output.appendPlainText(output_text("\n".join(shown)))

    def begin_progress(self):
        self.progress_box.show()
        self.bar.setRange(0, 0)  # busy until a phase gives a size
        self.phase.setText(tr("Starting…"))

    def apply_event(self, event):
        """One line of `--progress json` (transfer_progress): the phase, and how far it is."""
        if not self.running:
            return
        name = phase_texts().get(event.get("phase"), str(event.get("phase")))
        step = (tr("Step {step} of {steps}: ", step=event["step"], steps=event["steps"])
                if isinstance(event.get("step"), int) and isinstance(event.get("steps"), int) else "")
        total, done = event.get("bytes_total"), event.get("bytes_done")
        if event.get("event") == "phase" or event.get("phase") == "done":
            if isinstance(total, int) and total > 0:
                self.bar.setRange(0, PROGRESS_STEPS)
                self.bar.setValue(0)
            else:
                self.bar.setRange(0, 0)
            self.phase.setText(f"{step}{name}")
            return
        if isinstance(total, int) and total > 0 and isinstance(done, int):
            self.bar.setRange(0, PROGRESS_STEPS)
            self.bar.setValue(min(PROGRESS_STEPS, int(PROGRESS_STEPS * done / total)))
            files = event.get("files_done")
            self.phase.setText(f"{step}{name}: " + tr("{done} of {total}", done=size_text(done), total=size_text(total))
                               + (tr(", {files} files", files=files) if isinstance(files, int) and files else ""))
        else:
            self.bar.setRange(0, 0)
            self.phase.setText(f"{step}{name}")

    def end_progress(self):
        self.progress_box.hide()
        self.bar.setRange(0, PROGRESS_STEPS)

    # -- cancelling: what runs is ended, never left in the background --

    def cancel(self):
        """End the command (Cancel, or Close while it runs): its group gets SIGTERM and cleans up - the connection,
        what it started on the host, its partial files, the pause of the session - and the dialog says so."""
        if not self.running or self.cancelling:
            return
        self.cancelling = True
        self.cancel_event.set()
        self.cancel_button.setEnabled(False)
        self.status.setText(tr("Cancelling… the command is ended with what it started, and cleans up."))
        applog.log("INFO", "session transfer", f"cancel asked: {'move' if self.moving else 'copy'} of session "
                                               f"{printable(self.name)}")

    def reject(self):
        """Close: while a command runs, asked - it is ended (never left running in the background, never silently
        kept: a copy that went on unseen made the next one fail) - or the dialog stays and shows it."""
        if self.running and not self.cancelling:
            if not confirm(self, tr("A command is still running"),
                           tr("The copy or move is still running. Cancel it and close? It is ended with the "
                              "connection and what it started on the host; what it made is removed and the session "
                              "is thawed. Nothing is kept running in the background."),
                           tr("Cancel it and close"), reject=tr("Keep it running")):
                return
            self.close_when_done = True
            self.cancel()
            return
        if self.running:  # (asked to cancel already: closes when it has ended)
            self.close_when_done = True
            return
        super().reject()

    def ran(self, host, check, result, error):
        status, out, err = outcome(result, error)
        cancelled = status == backend.CANCELLED
        applog.log("INFO" if status == 0 else "WARNING", "session transfer",
                   f"{'check of the ' if check else ''}{'move' if self.moving else 'copy'} of session "
                   f"{printable(self.name)} to {printable(host)}: "
                   + ("cancelled" if cancelled else f"exit status {status}")
                   + (f"\n{applog.tail(err or out)}" if status != 0 or "warning:" in (out + err) else ""))
        if status == 0 and not check and self.succeeded is not None:
            self.succeeded(host)  # the lists follow, also when the dialog was closed meanwhile
        if not alive(self):
            return
        self.running = False
        self.cancelling = False
        self.cancel_button.setEnabled(True)
        self.end_progress()
        if status == 0 and not check:
            self.done_on = host
        said = "\n".join(line for line in (out + err).strip().splitlines() if self.sai.progress_event(line) is None)
        self.show_output(said or (tr("Done.") if status == 0 else tr("Cancelled.") if cancelled else
                                  tr("It failed (exit {status}).", status=status)))
        warned = "warning:" in said
        self.status.setText(
            tr("Cancelled: what it made was removed and the session is as it was. Nothing runs in the background.")
            if cancelled else
            (tr("It can start on {host}, with warnings: see below.", host=printable(host)) if warned else
             tr("It can start on {host}.", host=printable(host))) if status == 0 and check else
            (tr("Done: it runs on {host}, with warnings: see below.", host=printable(host)) if warned else
             tr("Done: it runs on {host}.", host=printable(host))) if status == 0 else
            tr("It failed (exit {status}): see what sandbox-ai said below.", status=status))
        self.last_check = check
        self.unlock_button.show_for(said if status != 0 else "")
        self.update_buttons()
        if self.close_when_done:
            self.close_when_done = False
            super().reject()

    def show_output(self, text):
        self.output.show()
        self.output.setPlainText(output_text(text))


def _progress_supported(sai):
    """Whether this sandbox-ai says how far a copy or move is (--progress json)."""
    try:
        return bool(sai.session_progress_supported())
    except Exception as _exc:  # noqa: BLE001 - not known: no bar, as before
        applog.swallowed("session_transfer", "_progress_supported: not known: no progress", _exc)
        return False


def _state_supported(sai):
    """Whether this sandbox-ai takes a session's state along (session copy|move with state: 0.1.193 on)."""
    try:
        return bool(sai.session_state_supported())
    except Exception as _exc:  # noqa: BLE001 - not known: only its configuration, as before
        applog.swallowed("session_transfer", "_state_supported: not known: only the configuration", _exc)
        return False


def _replace_supported(sai):
    """Whether this sandbox-ai's session copy|move takes --replace (an older one is called without it)."""
    try:
        return bool(sai.session_replace_supported())
    except Exception as _exc:  # noqa: BLE001 - not known: not offered
        applog.swallowed("session_transfer", "_replace_supported: not known: not offered", _exc)
        return False
