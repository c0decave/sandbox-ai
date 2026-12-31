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
import re
import threading

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLineEdit, QPlainTextEdit, QProgressBar,
    QPushButton, QToolButton, QVBoxLayout, QWidget,
)

from . import applog
from . import backend, unlock_offer
from . import l10n
from .files import printable, printable_text
from .host_choice import HostChooser, follow_hosts
from .i18n import tr
from .name_fields import alive
from .widgets import (BOUNDED_LINES, ask_first, background, bounded, confirm, output_text, outcome, plain_label,
                      safe_tooltip, set_enabled)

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


class FromHost:
    """The backend as the dialog of a session of the host SOURCE asks it: the session's plan is read there, and its
    copy or move is `session copy|move SOURCE:NAME TARGET` (relayed by this machine). Everything else is the backend's."""

    def __init__(self, sai, source):
        self._sai, self._source = sai, source

    def __getattr__(self, name):
        return getattr(self._sai, name)

    def session_transfer_plan(self, name):
        return self._sai.session_transfer_plan(name, host=self._source)

    def transfer_fix_plan(self, name, host, maps=()):
        return self._sai.transfer_fix_plan(name, host, maps, source=self._source)

    def session_folder_plan(self, name, host, **words):
        return self._sai.session_folder_plan(name, host, **{**words, "source": self._source})

    def session_copy(self, *args, **state):
        return self._sai.session_copy(*args, **{**state, "state": True, "source": self._source})

    def session_move(self, *args, **state):
        return self._sai.session_move(*args, **{**state, "state": True, "source": self._source})


class SessionTransferDialog(QDialog):
    """Session NAME of this machine to a host: copied (MOVE False) or moved. OWNER (the page) counts the command as
    its work; SUCCEEDED(host) runs after a copy or move that succeeded (the page reads its lists again). IDENT: the
    session's id (its notes go along: notes_store.carry_notes). SOURCE: the session is that host's - it goes to
    another host or to this machine, through this machine (FromHost), always with its state."""
    _fed = Signal(str)  # what the command says, from the worker thread: queued to the GUI thread

    def __init__(self, parent, sai, name, move=False, owner=None, succeeded=None, ident=None, source=None):
        super().__init__(parent)
        self.ident = ident or name
        self.source = source if source not in (None, "", "local") else None
        if self.source:
            sai = FromHost(sai, self.source)
        # (moving and done_on: never move or done, which would hide QWidget.move and QDialog.done - reject() calls
        # done() through Python, and Close did nothing: "'bool' object is not callable")
        self.sai, self.name, self.moving = sai, name, move
        self.owner, self.succeeded = owner, succeeded
        self.paths, self.edits, self.problems, self.running, self.done_on = [], {}, [], False, None
        self.proposed, self.typed, self.plan_asked = {}, set(), 0  # (the places the host proposed; fields typed in)
        self.cancel_event, self.cancelling, self.close_when_done, self.said = threading.Event(), False, False, ""
        self._fed.connect(self.fed)
        self.setWindowTitle((tr("Move session {name} of {host}", name=printable(name), host=printable(self.source))
                             if move else tr("Copy session {name} of {host}", name=printable(name),
                                             host=printable(self.source))) if self.source else
                            tr("Move session {name} to a host", name=printable(name)) if move else
                            tr("Copy session {name} to a host", name=printable(name)))
        layout = QVBoxLayout(self)
        self.state_supported = _state_supported(sai)
        self.intro = plain_label("")
        layout.addWidget(self.intro)
        self.logins_note = plain_label("", role="secondary")
        layout.addWidget(self.logins_note)
        self.host = HostChooser(sai, tr("Where it starts: this machine or another host (sandbox-ai hosts)")
                                if self.source else
                                tr("The host it starts on (sandbox-ai hosts; this machine is not offered)"),
                                local=bool(self.source))
        self.host.changed.connect(lambda _host: (self.update_buttons(), self.propose()))
        layout.addWidget(self.host)
        # No host yet: Add a host… here (the Hosts page's own dialog and command), and the one added is chosen -
        # not "add one on the Hosts page (sandbox-ai hosts add)" with nothing to press (dead-end audit r5 S15).
        self.no_host = plain_label(tr("No host yet."), role="secondary")
        self.add_host_button = QPushButton(tr("Add a host…"))
        self.add_host_button.setObjectName("add_host_button")
        self.add_host_button.clicked.connect(lambda _=False: self.add_host())
        none = QHBoxLayout()
        none.addWidget(self.no_host)
        none.addWidget(self.add_host_button)
        none.addStretch(1)
        layout.addLayout(none)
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
        self.replace.toggled.connect(lambda _on: self.propose())
        self.new_name.editingFinished.connect(lambda: self.propose())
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
            # (a host's session goes with its state always: no choice of "only its configuration")
            box.setVisible(self.state_supported and not (self.source and box is self.state))
        # A move leaves the session behind, stopped, its HOME kept: deleted right away on request, once it runs there
        # (--delete-source: the command line and the web interface have it; off by default).
        self.delete_here = QCheckBox(tr("Delete it on {host} afterwards, its HOME too", host=printable(source))
                                     if source else tr("Delete it here afterwards, its HOME too"))
        self.delete_here.setToolTip(safe_tooltip(tr(
            "Once it runs on the host (every file of its state was checked there), the session it leaves behind is "
            "deleted with its HOME - logins and caches that were not copied go with it (--delete-source). Without, "
            "it stays stopped until you delete it.")))
        layout.addWidget(self.delete_here)
        self.delete_here.setVisible(bool(move) and self.state_supported and _delete_source_supported(sai))
        self.state.toggled.connect(lambda _on: self.update_texts())
        self.with_workspace.toggled.connect(lambda _on: self.propose())  # (its files along: its folder must be free)
        self.update_texts()
        layout.addWidget(plain_label(tr("Folders and files of the session: where each one lies on the host. One that "
                                        "lies elsewhere there is changed here (--map); the others stay the same.")))
        self.folders = QWidget()
        self.folders_form = QFormLayout(self.folders)
        self.folders_form.setContentsMargins(0, 0, 0, 0)
        # (each path above its field: beside it, a long path was a column a few letters wide in a large font - lower
        # than its text, most of it cut)
        self.folders_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        layout.addWidget(bounded(self.folders, rows=4, name=tr("Folders of the session")))  # (many: they scroll)
        self.status = plain_label(tr("Reading the session's folders…"), role="secondary", selectable=True)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        # (the dialog has its own "Update sandbox-ai on HOST" below the line: the line adds no second one - live
        # audit r6, low 14: two Update buttons)
        self.status.too_old_fix = False
        layout.addWidget(bounded(self.status, lines=BOUNDED_LINES))  # (a place proposed per folder: many scroll)
        # The command read a secret (the session's, or what it takes along) and they are locked: Unlock… right here,
        # then the same check, copy or move runs once more (this machine's secrets: where the command reads them).
        self.unlock_button = unlock_offer.UnlockButton(self, lambda: self.run(check=self.last_check), host="local")
        self.last_check = False
        layout.addWidget(self.unlock_button, 0, Qt.AlignmentFlag.AlignLeft)
        # (shown when the host could not hold the state: its storage clean-up, then the copy again)
        # "Update sandbox-ai on HOST": the host whose sandbox-ai is too old for the copy or move (the target's, or the
        # one the session is on) - updated right here, then the same copy or move once more (review 3, 2026-12-25).
        from . import update_offer
        self.update_button = update_offer.UpdateButton(self, then=self.again_after_fix)
        layout.addWidget(self.update_button, 0, Qt.AlignmentFlag.AlignLeft)
        # "Replace it on HOST": a session of that name is there already - one click, the one question of a
        # replacement, and the same copy or move (the name's field above takes another name instead).
        self.replace_button = QPushButton(tr("Replace it there"))
        self.replace_button.setObjectName("replace_button")
        self.replace_button.hide()
        self.replace_button.clicked.connect(lambda *_: self.replace_there())
        layout.addWidget(self.replace_button, 0, Qt.AlignmentFlag.AlignLeft)
        # "Answer the canary…": the copy or move was refused for a canary's mark on the session, and the canary's
        # question (asked at once) was answered with No - the same question once more, then the copy or move.
        self.canary_button = QPushButton(tr("Answer the canary…"))
        self.canary_button.setObjectName("canary_button")
        self.canary_button.hide()
        self.canary_button.clicked.connect(lambda *_: self.canary_ask is not None and self.canary_ask())
        self.canary_ask = None
        layout.addWidget(self.canary_button, 0, Qt.AlignmentFlag.AlignLeft)
        # "Start it on HOST (and finish the move)": it was imported there and its start there failed (or the
        # connection ended and whether it was kept could not be told) - started there now, then a move stops it here
        # (`session move NAME HOST --finish`): never two sessions running, never the half of a move to type.
        self.finish_button = QPushButton(tr("Start it there"))
        self.finish_button.setObjectName("finish_button")
        self.finish_button.hide()
        self.finish_button.clicked.connect(lambda *_: self.finish_there())
        self.finish_target = None
        layout.addWidget(self.finish_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.room_button = QPushButton(tr("Optimize…"))
        self.room_button.setObjectName("room_button")
        self.room_button.hide()
        self.room_button.clicked.connect(lambda *_: self.free_room())
        layout.addWidget(self.room_button, 0, Qt.AlignmentFlag.AlignLeft)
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
        delete_here = getattr(self, "delete_here", None)
        if delete_here is not None:  # (only its configuration: its HOME is nowhere else - never deleted)
            delete_here.setEnabled(state)
            if not state:
                delete_here.setChecked(False)
        if self.source:
            self.intro.setText(tr("It goes there with its state and continues there, checked there first; then it is "
                                  "stopped on {host} (its HOME stays there until it is deleted).",
                                  host=printable(self.source)) if self.moving else
                               tr("It goes there with its state and continues there as a session of its own, checked "
                                  "there first; this one stays as it is."))
            self.logins_note.setText(tr("Logins and keys go along only when ticked (asked first); otherwise the host "
                                        "uses its own."))
            return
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
        paths, self.problems, *rest = result
        self.along = list(rest[0]) if rest else []  # (the project's MCP servers, its ruleset: they go along)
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
            edit.textEdited.connect(lambda _text, p=path: self.typed.add(p))  # (typed: never replaced by a proposal)
        lines = [tr("No folder or file of this machine is named.") if not self.paths else
                 tr("Folders and files: {count}", count=len(self.paths))]
        lines += [tr("Goes along: {what}", what=printable_text(line)[:400]) for line in self.along]
        lines += [tr("Cannot be taken along: {problem}", problem=printable_text(problem)[:400]) for problem in self.problems]
        self.status.setText("\n".join(lines))
        self.propose()

    def propose(self):
        """Where each folder goes on the host chosen, asked of that host (session_folder_plan: nothing is sent) and
        put into its field - a folder that cannot be made at its path there (no such disk, not writable) gets the
        place sandbox-ai proposes, below the home there; a field the user typed in or chose stays as it is."""
        host = self.host.host()
        places = getattr(self.sai, "session_places_supported", None)
        if host is None or not self.paths or self.running or not (callable(places) and places()) or \
                (self.source and host == self.source):
            return
        self.plan_asked += 1
        asked = self.plan_asked
        # (the host is asked with what was typed: its answer then names these places, not others)
        maps = [(path, self.edits[path].text().strip()) for path in self.typed if self.edits[path].text().strip()]
        workspace = self.with_state() and self.with_workspace.isChecked()
        # (planned as it will run: its name there and whether a session of that name is replaced - the host then
        # answers with the place an earlier run of this copy made, not a second folder beside it)
        again = {}
        new_name = self.new_name.text().strip()
        if new_name and new_name != self.name:
            again["new_name"] = new_name
        if not self.replace.isHidden() and self.replace.isChecked():
            again["replace"] = True
        background(lambda: self.sai.session_folder_plan(self.name, host, maps=maps, with_workspace=workspace, **again),
                   timeout=100, what=f"asking {host} where the folders of session {self.name} go "
                                     "(sandbox-ai session copy --plan-folders)",
                   done=lambda result, error: alive(self) and asked == self.plan_asked and
                   self.host.host() == host and self.proposals(host, result, error))

    def proposals(self, host, plan, error):
        if error is not None or self.running:
            applog.log("INFO", "session transfer", f"the folders of {printable(self.name)} on {printable(host)} were "
                       f"not planned: {applog.error_text(error) if error is not None else 'a command runs'}")
            return
        lines = []
        for folder in plan["folders"]:
            path, there = folder["path"], folder["there"]
            edit = self.edits.get(path)
            if edit is None or path in self.typed or not there:
                continue
            if edit.text().strip() in (path, self.proposed.get(path, path)) and edit.text().strip() != there:
                edit.setText(there)
            self.proposed[path] = there
            if there.rstrip("/") != path.rstrip("/"):
                why = printable_text(str(folder.get("why") or ""))[:200]
                lines.append(tr("{path} goes to {there} on {host}", path=printable(path), there=printable(there),
                                host=printable(host)) + (f" ({why})" if why else ""))
        if lines:
            self.status.setText("\n".join([tr("Proposed places (change a field or choose with … before Copy or Move):")]
                                          + lines))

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
            self.typed.add(local)

    def maps(self):
        """[(local, remote)] of the folders whose place on the host was changed."""
        found = []
        for local, edit in self.edits.items():
            remote = edit.text().strip()
            if remote and remote.rstrip("/") != local.rstrip("/"):
                found.append((local, remote))
        return found

    def add_host(self):
        """Add a host… from the dialog (hosts_page.add_host_from); the host added is the one it goes to."""
        from . import hosts_page

        def added(name, _said):
            if not alive(self):
                return
            self.host.load()
            self.host.set_host(name)
            self.update_buttons()
            self.propose()
        hosts_page.add_host_from(self, self.sai, then=added, source=self.add_host_button)

    # -- the command --

    def update_buttons(self):
        if not alive(self):
            return
        host = self.host.host()
        self.no_host.setVisible(host is None)
        self.add_host_button.setVisible(host is None)
        why = (tr("A command runs.") if self.running else
               tr("Choose a host first.") if host is None else
               tr("The session is on {host}: choose where it goes.", host=printable(host))
               if self.source and host == self.source else None)
        set_enabled(self.check_button, why is None, why)
        # Done there (or moved: it no longer runs here): not a second time; a copy may go to another host still.
        go_why = why or ((tr("Done: it is on {host}, not started (a canary had paused it).",
                             host=printable(self.done_on)) if getattr(self, "kept_marked", False) else
                          tr("Done: it runs on {host}.", host=printable(self.done_on)))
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
            backend.session_transfer_args(command, self.name, host, new_name, maps, check, replace, progress=progress,
                                          **({"source": self.source} if self.source else {}))
        except ValueError as exc:
            applog.log("INFO", "session transfer", f"{command} of session {printable(self.name)} to "
                                                   f"{printable(host)} refused: {applog.error_text(exc)}")
            self.show_output(tr("Not started: {error}", error=printable_text(exc)))
            return
        state = self.with_state()
        secrets = state and self.with_secrets.isChecked() and not check
        grant = state and self.grant.isChecked() and not check
        delete_here = bool(self.moving and state and not check and not self.delete_here.isHidden()
                           and self.delete_here.isChecked())
        if self.moving and not check and not ask_first(
                self, "session-move", tr("Move to host"),
                (tr("Take session {name} of {source} with its state to {host} as {new} and start it there? Once it "
                    "runs there it is deleted on {source}, its HOME too (logins and caches that were not copied go "
                    "with it).", name=printable(self.name), source=printable(self.source), host=printable(host),
                    new=printable(new_name)) if self.source else
                 tr("Take session {name} with its state to {host} as {new} and start it there? Once it runs there "
                    "it is deleted here, its HOME too (logins and caches that were not copied go with it).",
                    name=printable(self.name), host=printable(host), new=printable(new_name))) if delete_here else
                tr("Take session {name} of {source} with its state to {host} as {new}, start it there, then stop it "
                   "on {source}? Its HOME stays there until it is deleted.", name=printable(self.name),
                   source=printable(self.source), host=printable(host), new=printable(new_name)) if self.source else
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
        def go():
            self.go_again = go  # (after a fix of what it met: this copy or move once more, nothing asked twice)
            function = self.sai.session_move if self.moving else self.sai.session_copy
            if self.state_supported:  # (an older sandbox-ai is called as before: it knows none of these)
                function = functools.partial(function, state=state,
                                             with_workspace=state and self.with_workspace.isChecked(),
                                             include_secrets=secrets, grant=grant, progress=progress,
                                             **({"delete_source": True} if delete_here else {}))
            elif progress:
                function = functools.partial(function, progress=progress)
            applog.log("INFO", "session transfer", f"{'check of the ' if check else ''}{command} of session "
                       f"{printable(self.name)} to {printable(host)} as {printable(new_name)}"
                       + (f", folders mapped: {len(maps)}" if maps else "")
                       + (", replacing it there" if replace else "")
                       + (", with its state" if state else ", only its configuration" if self.state_supported else ""))
            self.running = True
            self.unlock_button.hide()
            self.room_button.hide()
            self.replace_button.hide()
            self.finish_button.hide()
            self.canary_button.hide()
            self.update_button.show_for(None)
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
                       done=lambda result, error: self.ran(host, check, result, error, new_name))
        # The secrets its options name that the host keeps none of (an --llm server's key, --secret-env, ...): asked
        # about and copied first, as every other start on a host does (secret_copy; review 2026-12-21 R1-2). Not for
        # Check only, which changes nothing.
        from . import fix_step, secret_copy

        def planned():
            # What it lacks on the TARGET host (its image, an MCP server, a toolchain, a VPN profile...), read there
            # as a start of what the copy starts (transfer_fix_plan), asked once and made there - then the check or
            # the copy (before: the 12 lines of the host's refusal, "see what sandbox-ai said below").
            fix_step.before(self, self.sai, [(host, lambda: self.sai.transfer_fix_plan(self.name, host, maps))],
                            lambda: alive(self) and not self.running and go(),
                            tr("the move of {name} to {host}", name=printable(self.name), host=printable(host))
                            if self.moving else
                            tr("the copy of {name} to {host}", name=printable(self.name), host=printable(host)),
                            runner=lambda *args, **kwargs: plan_runner(*args, **kwargs))
        # (a host's session: its secrets are that host's, not this machine's to copy - the import there says what lacks)
        if not check and not self.source and secret_copy.gate(self, host, [], planned, still=lambda: alive(self) and not self.running and
                                          self.host.host() == host, saved=self.name, saved_on="local",
                                          runner=lambda *args, **kwargs: secret_runner(*args, **kwargs)):
            return
        planned()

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

    def carry_notes(self, host, target):
        """The session's notes (kept on this machine by its id) go with it to TARGET on HOST: copied, or moved (class
        review round 2, R2A-4: the moved session had none)."""
        from . import notes_store
        try:
            notes_store.carry_notes(self.source or notes_store.LOCAL, self.ident, host, target, move=self.moving)
        except OSError as exc:
            applog.log("WARNING", "session transfer", f"the notes of session {printable(self.name)} did not go "
                                                      f"along: {applog.error_text(exc)}")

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

    def ran(self, host, check, result, error, new_name=None):
        status, out, err = outcome(result, error)
        cancelled = status == backend.CANCELLED
        applog.log("INFO" if status == 0 else "WARNING", "session transfer",
                   f"{'check of the ' if check else ''}{'move' if self.moving else 'copy'} of session "
                   f"{printable(self.name)} to {printable(host)}: "
                   + ("cancelled" if cancelled else f"exit status {status}")
                   + (f"\n{applog.tail(err or out)}" if status != 0 or "warning:" in (out + err) else ""))
        if status == 0 and not check:
            self.carry_notes(host, new_name or self.name)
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
        from . import canary_pause
        # (a session with a canary's mark arrives marked and is never started by the copy: transfer_canary)
        self.kept_marked = status == 0 and not check and canary_pause.kept_marked(said)
        fix = self.fix_of(host, status, said) if status != 0 and not cancelled else None
        if fix is not None and fix[0] == "ssh":
            said = ""  # (ssh's raw words - its banner, "ssh-keygen -R ...": the fix's question stands for them)
        if self.kept_marked or (fix is not None and fix[0] == "canary"):
            said = canary_pause.shown(said)  # (never the commands to type: the question, or the row's Resume)
        self.show_output(said or (tr("Done.") if status == 0 else tr("Cancelled.") if cancelled else
                                  fix[1] if fix is not None else tr("It failed (exit {status}).", status=status)))
        warned = "warning:" in said
        self.status.setText(
            tr("Cancelled: what it made was removed and the session is as it was. Nothing runs in the background.")
            if cancelled else fix[1] if fix is not None else
            (tr("It can start on {host}, with warnings: see below.", host=printable(host)) if warned else
             tr("It can start on {host}.", host=printable(host))) if status == 0 and check else
            tr("Done: it is on {host}, stopped, not started: a canary had paused it. Its Resume there asks about "
               "the canary first.", host=printable(host)) if self.kept_marked else
            (tr("Done: it runs on {host}, with warnings: see below.", host=printable(host)) if warned else
             tr("Done: it runs on {host}.", host=printable(host))) if status == 0 else
            tr("It failed (exit {status}): see what sandbox-ai said below.", status=status))
        self.last_check = check
        self.unlock_button.show_for(said if status != 0 else "")
        self.room_button.setVisible(fix is not None and fix[0] == "room")
        self.update_button.show_for(fix[2] if fix is not None and fix[0] == "older" else None, True)
        self.replace_button.setVisible(fix is not None and fix[0] == "taken")
        self.finish_target = fix[2] if fix is not None and fix[0] == "finish" else None
        self.finish_button.setVisible(self.finish_target is not None)
        if self.finish_target is not None:
            self.finish_button.setText(
                tr("Start it on {host} and finish the move", host=printable(host)) if self.moving else
                tr("Start it on {host}", host=printable(host)))
        self.canary_ask = fix[2] if fix is not None and fix[0] == "canary" else None
        self.canary_button.setVisible(self.canary_ask is not None)
        if fix is not None and fix[0] == "taken":
            self.replace_button.setText(tr("Replace it on {host}", host=printable(host)))
        if fix is not None and fix[0] == "room":
            self.room_host = host
            self.room_button.setText(tr("Optimize on {host}…", host=printable(host)))
        self.update_buttons()
        if self.close_when_done:
            self.close_when_done = False
            super().reject()
            return
        if fix is not None and fix[0] == "ssh":
            from . import ssh_offer
            ssh_offer.offer(self, self.sai, fix[2][0], fix[2][1], self.again_after_fix)
        if self.canary_ask is not None and not canary_pause.answered(self.canary_ask.host, self.canary_ask.name):
            # the canary's own question in the refusal's place (No first): on yes the mark is answered on the host
            # that holds the session, then the same copy or move runs - nothing else is asked twice
            from PySide6.QtCore import QTimer
            ask = self.canary_ask
            QTimer.singleShot(0, lambda: alive(self) and not self.running and ask())

    def again_after_fix(self):
        """The copy or move that met something with a fix, once more (the fix is done)."""
        again = getattr(self, "go_again", None)
        if alive(self) and not self.running and callable(again):
            again()

    def fix_of(self, host, status, said):
        """What a failed copy or move met that has a fix from here: ("ssh", words, (host, problem)) - the host's SSH
        failure (a changed host key, a refused key, no sandbox-ai there: asked at once, ssh_offer) - or ("room",
        words) - the host cannot hold the state (its clean-up behind a button) -, else None (live audit 2026-12-25,
        R6 and R20: "It failed (exit 1): see what sandbox-ai said below.")."""
        from . import canary_pause, ssh_offer
        # (a canary's mark on the session - paused, or stopped with the canary unanswered: `canary-paused`. Whose
        # answer it is: the host a relayed refusal names, else where the session is.)
        ask = canary_pause.question(self, said, self.canary_answered, self.source or "local", self.sai)
        if ask is not None:
            return "canary", (tr("Not moved: a canary had paused {name}.", name=printable(self.name)) if self.moving
                              else tr("Not copied: a canary had paused {name}.", name=printable(self.name))), ask
        found = ssh_offer.problem_of(said)
        reached = NOT_REACHED.search(said)
        if found is None and reached:
            found = ssh_offer.tab_problem(self.sai, reached[1], int(reached[2]), said)
        if found is not None and found[0] == host and not ssh_offer.fixed_recently(*found) and \
                callable(getattr(self.sai, "host_key_review", None)):
            what = tr("Not moved") if self.moving else tr("Not copied")
            return "ssh", what + ": " + ssh_offer.title(*found), found
        old = OLDER_ON.search(said)
        if old and old[1] in (host, self.source) and old[1] != "local":
            return "older", (tr("Not moved: the sandbox-ai on {host} is too old for it.", host=printable(old[1]))
                             if self.moving else
                             tr("Not copied: the sandbox-ai on {host} is too old for it.", host=printable(old[1]))), \
                old[1]
        taken = TAKEN_ON.search(said)
        if taken and not self.replace.isHidden():
            return "taken", tr("{host} has a session {name} already: replace it, or give this one another name "
                               "there.", host=printable(host), name=printable(taken[1] or taken[2]))
        landed, untold = IMPORTED_ON.search(said), UNTOLD_ON.search(said)
        if (landed or untold) and _finish_supported(self.sai):
            target = (landed or untold)[1]
            if untold and not landed:
                return "finish", tr("The connection to {host} ended: whether it kept {name} is not known yet. Look "
                                    "again: if it is there, it is started.", host=printable(host),
                                    name=printable(target)), (host, target)
            return "finish", (tr("Imported on {host} as {name}, but not started there: start it there and finish the "
                                 "move.", host=printable(host), name=printable(target)) if self.moving else
                              tr("Imported on {host} as {name}, but not started there.", host=printable(host),
                                 name=printable(target))), (host, target)
        if NO_ROOM.search(said):
            return "room", (tr("Not moved: {host} has too little room for its state.", host=printable(host))
                            if self.moving else
                            tr("Not copied: {host} has too little room for its state.", host=printable(host)))
        return None

    def finish_there(self):
        """Start it on HOST (and finish the move): `session copy|move NAME HOST --as NEW --finish` - what the copy or
        move imported there is started there, a move then stops the session here (deleted with the box ticked)."""
        if self.running or self.finish_target is None:
            return
        host, target = self.finish_target
        delete_here = bool(self.moving and not self.delete_here.isHidden() and self.delete_here.isChecked())
        # (a move's finish stops it where it was - and deletes it there with the box ticked meanwhile: asked as the
        # move itself is; a copy's only starts it there. --finish sends nothing: no replacement, no approvals granted)
        if self.moving and not ask_first(
                self, "session-move", tr("Move to host"),
                tr("Start {new} on {host} and finish the move? Once it runs there, {name} is deleted where it was, its "
                   "HOME too (logins and caches that were not copied go with it).", new=printable(target),
                   host=printable(host), name=printable(self.name)) if delete_here else
                tr("Start {new} on {host} and finish the move? Once it runs there, {name} is stopped where it was; its "
                   "HOME stays there until it is deleted.", new=printable(target), host=printable(host),
                   name=printable(self.name)), tr("Move")):
            return
        self.finish_button.hide()
        function = functools.partial(self.sai.session_move if self.moving else self.sai.session_copy, finish=True,
                                     **({"delete_source": True} if delete_here else {}))
        applog.log("INFO", "session transfer", f"finish of the {'move' if self.moving else 'copy'} of session "
                                               f"{printable(self.name)} on {printable(host)} as {printable(target)}")
        self.running, self.cancelling, self.said = True, False, ""
        self.cancel_event.clear()
        self.status.setText(tr("Starting it on {host}… (this can take minutes)", host=printable(host)))
        self.begin_progress()
        self.update_buttons()

        def watched():
            with self.sai.watching(output=self.feed, cancelled=self.cancel_event.is_set):
                return function(self.name, host, target, self.maps(), False)
        background(watched, owner=self.owner, work=True, what=f"sandbox-ai session {'move' if self.moving else 'copy'} "
                   f"{self.name} {host} --finish", source=[self.finish_button],
                   timeout=backend.TRANSFER_SECONDS + 60,
                   done=lambda result, error: self.ran(host, False, result, error, target))

    def canary_answered(self):
        """The canary was answered with yes (the mark is off on the session's host): the copy or move itself."""
        if alive(self):
            self.canary_button.hide()
            self.again_after_fix()

    def replace_there(self):
        """Replace it on HOST: the box is ticked and the same copy or move runs, asking the one question of a
        replacement."""
        if self.running:
            return
        self.replace.setChecked(True)
        self.replace_button.hide()
        self.run(check=bool(getattr(self, "last_check", False)))

    def free_room(self):
        """Optimize on HOST…: the storage clean-up of the host that could not hold the state; closed, the copy or
        move runs again."""
        from . import storage_view
        host = getattr(self, "room_host", None)
        if not host:
            return
        shown = storage_view.open_dialog(self, self.sai, host)
        self.room_button.hide()
        finished = getattr(shown, "finished", None)
        if finished is not None:
            finished.connect(lambda *_: self.again_after_fix())

    def show_output(self, text):
        self.output.show()
        self.output.setPlainText(output_text(text))


# The CLI's words for a host it did not reach (sessions_03: "HOST was not reached over SSH (exit status N): ...") and
# for a host that cannot hold the state (session_state: "... it cannot hold the state that is coming - free space").
NOT_REACHED = re.compile(r"([A-Za-z0-9][A-Za-z0-9_.-]{0,63}) was not reached over SSH \(exit status (\d{1,3})\)")
NO_ROOM = re.compile(r"cannot hold the state that is coming")
# (transfer_finish: imported there, its start failed; the connection ended and whether it was kept is not known)
IMPORTED_ON = re.compile(r"was imported on \S+ as ([A-Za-z0-9][A-Za-z0-9_.-]{0,63}), but its start there failed")
UNTOLD_ON = re.compile(r"whether it kept ([A-Za-z0-9][A-Za-z0-9_.-]{0,63}) cannot be told yet")
# (session_state: "the sandbox-ai on HOST is older and cannot send|take a session's state" - the web interface's words too)
# (transfer_folders.settle_name, session_state.import_archive: a session of that name is there)
TAKEN_ON = re.compile(r"has a session ([A-Za-z0-9][A-Za-z0-9_.-]{0,63}) already|there is a session "
                      r"([A-Za-z0-9][A-Za-z0-9_.-]{0,63}) here already")
# (and session_state: "a canary had paused NAME, and the sandbox-ai on HOST is too old to keep that mark: nothing was
# sent" - a marked session is never kept unmarked by an older sandbox-ai: its update, then the copy again)
OLDER_ON = re.compile(r"the sandbox-ai on ([A-Za-z0-9][A-Za-z0-9_.-]{0,63}) is (?:older and cannot (?:send|take) a "
                      r"session's state|too old to keep that mark)")


def secret_runner(*args, **kwargs):
    """widgets.background for the secret question's read and copy before a copy or move (a test runs them at once)."""
    from . import widgets
    return widgets.background(*args, **kwargs)


def plan_runner(*args, **kwargs):
    """widgets.background for what the target host lacks, read and made before a copy or move (fix_step; a test runs
    them at once)."""
    from . import widgets
    return widgets.background(*args, **kwargs)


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


def _finish_supported(sai):
    """Whether this sandbox-ai's session copy|move takes --finish (0.2.91)."""
    try:
        return bool(sai.session_finish_supported())
    except Exception as _exc:  # noqa: BLE001 - not known: not offered
        applog.swallowed("session_transfer", "_finish_supported: not known: not offered", _exc)
        return False


def _delete_source_supported(sai):
    """Whether this sandbox-ai's session move deletes the session it leaves behind on request (--delete-source)."""
    try:
        return bool(sai.session_delete_source_supported())
    except Exception as _exc:  # noqa: BLE001 - not known: not offered
        applog.swallowed("session_transfer", "_delete_source_supported: not known: not offered", _exc)
        return False


def _replace_supported(sai):
    """Whether this sandbox-ai's session copy|move takes --replace (an older one is called without it)."""
    try:
        return bool(sai.session_replace_supported())
    except Exception as _exc:  # noqa: BLE001 - not known: not offered
        applog.swallowed("session_transfer", "_replace_supported: not known: not offered", _exc)
        return False
