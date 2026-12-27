"""A start's own logs in a window of the app (user 2026-11-25: "Terminals / Sessions & Sitzungen rechte Maustaste
Menü: Logfile der Sandbox öffnen"): the Logs submenu of a start's right click on the Sessions page (Look inside ›
Logs) and of its terminal tab, and the log viewer each entry opens.

The logs (LOGS): its supervisor log (supervisor.log of a session or an MCP server), the launcher log of its host
(launcher.log: every sandbox-ai command writes it), the connection log (the Connections page, as the Network
submenu opens it), its MCP calls (mcp-calls.jsonl, one row per call), its blocked egress and file access with the
suggestions (`sandbox-ai logs NAME`) and the approvals history (`sandbox-ai approvals history RUN`, while it runs).
What a start does not have is greyed out with why (why_not: by its kind and state, nothing read for the menu).

Everything is read through sandbox-ai on the start's host (`sandbox-ai logs NAME --supervisor|--launcher|--mcp-calls
--json`; over SSH for a host): bounded there (its last VIEW_BYTES), what looks like a secret masked as launcher.log
masks it; shown here through printable_text (control characters and bidi controls escaped) in a plain-text view,
never as markup. Every read runs in the background. Follow reads what was written since the last look (--since its
end) every few seconds; a host whose sandbox-ai does not know these options says so (update it). One window per
(host, start, log): opened again, it is raised."""
from __future__ import annotations

import os
import posixpath

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout,
)

from . import l10n
from . import backend, widgets
from .files import printable, printable_text
from .i18n import N_, tr
from .name_fields import alive
from .widgets import MONO, background, plain_label, safe_tooltip, set_enabled

LOCAL = "local"
# (key, title, what it is): the order of the Logs submenu.
LOGS = (
    ("supervisor", N_("Supervisor log"), N_("What its launcher and agent said: supervisor.log of a session or an MCP "
                                            "server ({command})")),
    ("launcher", N_("Launcher log"), N_("launcher.log of its host: what every sandbox-ai command there was asked and "
                                        "decided ({command})")),
    ("connections", N_("Connection log"), N_("The connection proxy's log of its project, on the Connections page")),
    ("mcp-calls", N_("MCP calls"), N_("Its MCP tool calls, one row each: time, server, tool, decision, why, "
                                      "arguments ({command})")),
    ("summary", N_("Blocked egress and file access"), N_("What was blocked and which files were used, with the option "
                                                         "that would allow each ({command})")),
    ("approvals", N_("Approvals history"), N_("Its questions with their answers, while it runs ({command})")),
    ("tor", N_("Tor log"), N_("What the tor of a start behind Tor says in its own log: notices, warnings, errors, read "
                              "from its Tor container ({command})")),
)
TITLES = {key: title for key, title, _ in LOGS}
WHAT = {key: what for key, _, what in LOGS}
COMMANDS = {"supervisor": "sandbox-ai logs NAME --supervisor", "launcher": "sandbox-ai logs --launcher",
            "mcp-calls": "sandbox-ai logs NAME --mcp-calls", "summary": "sandbox-ai logs NAME",
            "approvals": "sandbox-ai approvals history NAME", "connections": "sandbox-ai activity",
            "tor": "sandbox-ai tor log NAME"}
FOLLOWED = ("supervisor", "launcher", "mcp-calls", "tor")  # read as they grow; the others are read whole, again on Reload
FOLLOW_MS = {True: 2000, False: 5000}  # how often Follow looks: this machine, a host (over SSH)
KEPT_LINES = 100_000  # lines the view keeps; the oldest go first


def cli_name(instance):
    """The start INSTANCE as `sandbox-ai logs` there takes it: a session by its id (a rename keeps it), an MCP server
    of this machine as mcp-NAME, a run by its run; a host's start by the name its list gives."""
    if getattr(instance, "host", LOCAL) != LOCAL:
        return instance.name
    if instance.kind == "session":
        return instance.ident or instance.session or instance.name
    if instance.kind == "mcp":
        return f"mcp-{instance.mcp or instance.name}"
    return instance.run or instance.name


def why_not(instance, which):
    """Why the start INSTANCE has no log WHICH (one of LOGS), else None - by its kind and state, as `sandbox-ai logs
    NAME --list` says it (nothing is read for it)."""
    if instance is None:
        return tr("Select a start first.")
    kind, state = instance.kind, instance.state
    if kind == "unregistered":
        return None if which == "launcher" else tr(
            "It has not registered with sandbox-ai (yet): only the launcher log of this machine.")
    if str(instance.key).startswith("ended:"):
        return None if which == "launcher" else tr("It ended: History… shows what happened to it.")
    if which == "supervisor" and kind not in ("session", "mcp"):
        return tr("A run without a kept start writes to its terminal: it has no supervisor log (a session has one).")
    if which == "summary" and kind == "mcp":
        return tr("An MCP server has no log folder of its own: see its MCP calls.")
    if which == "tor":
        record = instance.record if isinstance(getattr(instance, "record", None), dict) else None
        if kind == "mcp" or (record is not None and record.get("vpn_type") != "tor"):
            return tr("Only a session or run behind Tor has a Tor log (start it with --vpn and a Tor profile).")
        if state != "running":
            return tr("Only while it runs: tor and its log go with its Tor container.")
    if which == "approvals" and state not in ("running", "paused"):
        return tr("Only while it runs: its questions go with its run folder.")
    if which == "connections":
        host = getattr(instance, "host", LOCAL)
        if host != LOCAL:
            return None if backend.valid_run(instance.name) else tr("Not a start name sandbox-ai there takes.")
        return None if instance.project else tr("No project folder known for it: its connection log is not found.")
    if not backend.valid_run(cli_name(instance)):
        return tr("Not a start name sandbox-ai takes.")
    return None


def menu_entries(instance, open_log, connection_log):
    """The Logs submenu's entries for INSTANCE (widgets.context_menu's (text, enabled, why, callback)): each log of
    LOGS, greyed with why the start has none; OPEN_LOG(which) opens one in its viewer, CONNECTION_LOG() the
    connection log on the Connections page."""
    entries = []
    for key, title, _ in LOGS:
        why = why_not(instance, key)
        callback = connection_log if key == "connections" else (lambda k=key: open_log(k))
        entries.append((tr(title), why is None, why, callback))
    return entries


def failure_text(host, status, out, err):
    """What a failed read said, for the viewer: a host whose sandbox-ai does not know the option is too old."""
    text = printable_text((err or out or "").strip()[-600:]) or tr("exit status {status}", status=status)
    if status == 2 and ("unrecognized arguments" in text or "invalid choice" in text):
        return tr("{host}'s sandbox-ai is too old for this log: update it (Hosts › Update sandbox-ai).",
                  host=printable(host)) if host != LOCAL else \
            tr("This machine's sandbox-ai is too old for this log: update it (sandbox-ai update).")
    return text


WINDOWS = {}  # (host, name, which): its open LogViewer


def open_viewer(parent, sai, instance, which, folder_request=None, owner=None):
    """The viewer of INSTANCE's log WHICH: the one open raised, else a new one shown (not modal)."""
    host = getattr(instance, "host", LOCAL) or LOCAL
    name = cli_name(instance)
    key = (host, name, which)
    window = WINDOWS.get(key)
    if window is not None and alive(window):
        if window.isMinimized():
            window.showNormal()
        window.raise_()
        window.activateWindow()
        return window
    run = instance.run if host == LOCAL else instance.name
    window = LogViewer(parent, sai, host, name, which, title=instance.name, run=run, folder_request=folder_request,
                       owner=owner)
    WINDOWS[key] = window
    window.destroyed.connect(lambda _=None, k=key: WINDOWS.pop(k, None))
    widgets.show_modeless(window)
    return window


class LogViewer(QDialog):
    """The log WHICH (a key of LOGS) of start NAME (as `sandbox-ai logs` on HOST takes it; TITLE: as the app shows it)
    in a window of its own: Follow (on: what is written comes in, the view at its end), Wrap lines, Find (Ctrl+F; F3
    and Enter the next match, Shift+F3 and Shift+Enter the one before, round the end), Copy (the selection, else all),
    Save a copy…, Open in the file manager (the log's folder on the Files page: this machine only; FOLDER_REQUEST
    (folder) does it), Reload. RUN: its run (the approvals history takes it)."""

    def __init__(self, parent, sai, host, name, which, title=None, run=None, folder_request=None, owner=None):
        super().__init__(parent)
        self.sai, self.host, self.name, self.which, self.run = sai, host or LOCAL, name, which, run
        self.folder_request, self.owner = folder_request, owner
        self.reading, self.end, self.path, self.read_once = False, None, None, False
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        where = "" if self.host == LOCAL else " " + tr("on {host}", host=printable(self.host))
        self.setWindowTitle(tr("{log} of {name}", log=tr(TITLES.get(which, which)), name=printable(title or name))
                            + where)
        layout = QVBoxLayout(self)
        self.where = plain_label("", role="secondary", selectable=True)
        self.where.setToolTip(safe_tooltip(tr(WHAT.get(which, ""), command=COMMANDS.get(which, ""))))
        layout.addWidget(self.where)
        row = QHBoxLayout()
        self.follow = QCheckBox(tr("Follow"))
        self.follow.setToolTip(safe_tooltip(tr("Show what is written to the log as it comes, the view at its end")))
        self.wrap = QCheckBox(tr("Wrap lines"))
        self.wrap.toggled.connect(lambda on: self.text.setLineWrapMode(
            QPlainTextEdit.LineWrapMode.WidgetWidth if on else QPlainTextEdit.LineWrapMode.NoWrap))
        self.find_field = QLineEdit()
        self.find_field.setPlaceholderText(tr("Find"))
        self.find_field.setAccessibleName(tr("Find in the log"))
        self.find_field.setClearButtonEnabled(True)
        self.find_field.returnPressed.connect(lambda: self.find())
        self.find_field.textChanged.connect(lambda _text: self.update_buttons())
        self.previous_button = widgets.button(tr("Previous"), tr("The match before (Shift+F3, Shift+Enter)"),
                                              lambda: self.find(backward=True))
        self.next_button = widgets.button(tr("Next"), tr("The next match (F3, Enter)"), lambda: self.find())
        for widget in (self.follow, self.wrap):
            row.addWidget(widget)
        row.addStretch(1)
        for widget in (self.find_field, self.previous_button, self.next_button):
            row.addWidget(widget, 2 if widget is self.find_field else 0)
        layout.addLayout(row)
        self.text = QPlainTextEdit()  # plain text: what was written there is never read as markup
        self.text.setReadOnly(True)
        self.text.setFont(MONO)
        self.text.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)  # (never sideways: Wrap lines off is)
        self.text.setMaximumBlockCount(KEPT_LINES)
        self.text.setAccessibleName(tr("Text of the log"))
        layout.addWidget(self.text, 1)
        self.wrap.setChecked(True)
        self.status = plain_label("", role="secondary", selectable=True)
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        self.copy_button = widgets.button(tr("Copy"), tr("Copy the selected text, else all of it"), lambda: self.copy())
        self.save_button = widgets.button(tr("Save a copy…"), tr("Write the text shown into a file of this machine"),
                                          lambda: self.save_copy())
        self.folder_button = widgets.button(tr("Open in the file manager"),
                                            tr("Open the log's folder in the File manager"),
                                            lambda: self.open_folder())
        self.reload_button = widgets.button(tr("Reload"), tr("Read the log anew"), lambda: self.load())
        close = QPushButton(tr("Close"))
        close.clicked.connect(lambda _=False: self.close())
        for widget in (self.copy_button, self.save_button, self.folder_button, self.reload_button):
            buttons.addWidget(widget)
        buttons.addStretch(1)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        for keys, slot in ((QKeySequence.StandardKey.Find, self.focus_find), (QKeySequence("F3"), self.find),
                           (QKeySequence("Shift+F3"), lambda: self.find(backward=True))):
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.activated.connect(lambda s=slot: s())
        back = QShortcut(QKeySequence("Shift+Return"), self.find_field)
        back.setContext(Qt.ShortcutContext.WidgetShortcut)
        back.activated.connect(lambda: self.find(backward=True))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        followed = which in FOLLOWED
        self.follow.setChecked(followed)
        set_enabled(self.follow, followed, tr("Read once: Reload reads it anew."))
        self.follow.toggled.connect(lambda _on: self.follow_changed())
        self.resize(1000, 640)
        self.update_buttons()
        self.load()

    # --- state ---------------------------------------------------------------------------------------------------

    def update_buttons(self):
        if not alive(self):
            return
        set_enabled(self.reload_button, not self.reading, tr("A read runs."))
        has_text = bool(self.text.document().characterCount() > 1)
        set_enabled(self.copy_button, has_text, tr("Nothing shown yet."))
        set_enabled(self.save_button, has_text, tr("Nothing shown yet."))
        why = (tr("No file of its own: it is read from its log folder.") if self.which not in FOLLOWED
               else tr("Not read yet.") if not self.path else
               tr("The file manager is not here.") if self.folder_request is None else None)
        set_enabled(self.folder_button, why is None, why)
        has_needle = bool(self.find_field.text())
        for widget in (self.previous_button, self.next_button):
            set_enabled(widget, has_needle, tr("Type a text to find."))

    def follow_changed(self):
        if self.follow.isChecked() and self.which in FOLLOWED:
            self.timer.start(FOLLOW_MS[self.host == LOCAL])
            self.tick()
            self.to_end()
        else:
            self.timer.stop()

    # --- reading -------------------------------------------------------------------------------------------------

    def read_look(self, since=None):
        """One look at the log (FOLLOWED): (look, None) or (None, why not). In the background only."""
        status, out, err, look = self.sai.start_log(self.host, self.name, self.which, since=since)
        if look is None:
            return None, failure_text(self.host, status, out, err)
        return look, None

    def read_whole(self):
        """The summary or the approvals history as text: (text, None) or (None, why not). In the background only."""
        if self.which == "approvals":
            try:
                return self.sai.host_approvals_history(self.host, self.run or self.name), None
            except ValueError as exc:
                return None, failure_text(self.host, 1, "", str(exc))
        status, out, err = self.sai.start_logs_summary(self.host, self.name)
        if status != 0:
            return None, failure_text(self.host, status, out, err)
        return out, None

    def load(self):
        """The log read anew: its newest lines (bounded by sandbox-ai there), then followed when Follow is on."""
        if self.reading:
            return
        self.reading = True
        self.status.setText(tr("Reading…"))
        self.update_buttons()
        which = self.which
        if which in FOLLOWED:
            background(lambda: self.read_look(), owner=self.owner,
                       what=f"sandbox-ai logs --{which}", done=lambda result, error: self.loaded(result, error, True))
        else:
            background(lambda: self.read_whole(), owner=self.owner,
                       what=f"sandbox-ai logs ({which})", done=lambda result, error: self.loaded(result, error, True))

    def tick(self):
        """Follow: what was written since the last look, unless a read runs."""
        if self.reading or self.end is None or not self.follow.isChecked() or not alive(self):
            return
        self.reading = True
        which, since = self.which, self.end
        background(lambda: self.read_look(since=since), owner=self.owner,
                   what=f"sandbox-ai logs --{which} --since", done=lambda result, error: self.loaded(result, error,
                                                                                                    False))

    def loaded(self, result, error, whole):
        if not alive(self):
            return
        self.reading = False
        found, why = result if error is None and isinstance(result, tuple) else (None, printable_text(error))
        if found is None:
            self.status.setText(tr("Not read: {error}", error=why or ""))
            if whole and not self.read_once:
                self.text.setPlainText("")
            self.update_buttons()
            return
        self.read_once = True
        if isinstance(found, str):  # (the summary, the approvals history: read whole)
            self.text.setPlainText(printable_text(found))
            self.where.setText(tr("As {command} on {host} says it.", command=COMMANDS.get(self.which, ""),
                                  host=printable(self.host)) if self.host != LOCAL else
                               tr("As {command} on this machine says it.", command=COMMANDS.get(self.which, "")))
            self.status.setText(tr("Read once: Reload reads it anew."))
            self.update_buttons()
            return
        lines = [printable_text(line) for line in found.get("lines") or [] if isinstance(line, str)]
        self.path = found.get("path") if isinstance(found.get("path"), str) else None
        if isinstance(found.get("end"), int):
            self.end = found["end"]
        if whole or found.get("restarted"):
            self.text.setPlainText("\n".join(lines))
            if found.get("restarted") and not whole:
                self.status.setText(tr("The log began anew (rotated or emptied)."))
        elif lines or found.get("gap_bytes"):
            gap = found.get("gap_bytes") if isinstance(found.get("gap_bytes"), int) else 0
            cut = found.get("skipped_lines") if isinstance(found.get("skipped_lines"), int) else 0
            if cut > 0 or gap > 0:
                # Follow left lines out (more than it asks for, or than sandbox-ai reads at a look): said in the text
                # where they would have been, and in the status.
                said = tr("{count} lines", count=cut) if cut > 0 else tr("{size} MiB", size=l10n.decimal(
                    gap / (1 << 20), 1))
                lines = [tr("[… {what} skipped: written faster than they are read …]", what=said), *lines]
                self.status.setText(tr("Follow skipped {what}: the log grows faster than it is read.", what=said))
            self.text.appendPlainText("\n".join(lines))
        if whole:
            self.where.setText(printable(self.path or "") + ("" if self.host == LOCAL else
                                                            " " + tr("on {host}", host=printable(self.host))))
            self.status.setText(self.bound_text(found, len(lines)))
            if self.follow.isChecked() and self.which in FOLLOWED:
                self.timer.start(FOLLOW_MS[self.host == LOCAL])  # (the next look in a while: this one is fresh)
        if self.follow.isChecked():
            self.to_end()
        self.update_buttons()

    @staticmethod
    def bound_text(found, count):
        """What the first look shows of the log: all of it, or its newest part (and how much was left out)."""
        size = found.get("size") if isinstance(found.get("size"), int) else 0
        skipped = found.get("skipped_bytes") if isinstance(found.get("skipped_bytes"), int) else 0
        limit = found.get("limit") if isinstance(found.get("limit"), int) else 0
        if skipped > 0:
            return tr("The newest {count} lines: only the last {limit} MiB of its {size} MiB are read; the oldest "
                      "lines go once {kept} are shown.", count=count, limit=max(1, limit >> 20),
                      size=l10n.decimal(size / (1 << 20), 1), kept=KEPT_LINES)
        if count >= backend.LOG_VIEW_LINES:
            return tr("The newest {count} lines.", count=count)
        return tr("{count} lines.", count=count)

    def to_end(self):
        bar = self.text.verticalScrollBar()
        bar.setValue(bar.maximum())

    # --- find ----------------------------------------------------------------------------------------------------

    def focus_find(self):
        selected = self.text.textCursor().selectedText()
        if selected and "\u2029" not in selected:
            self.find_field.setText(selected)
        self.find_field.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.find_field.selectAll()

    def find(self, backward=False):
        """The next match of the find field's text (BACKWARD: the one before), round the end; True if there is one."""
        needle = self.find_field.text()
        self.update_buttons()
        if not needle:
            return False
        flags = QTextDocument.FindFlag.FindBackward if backward else QTextDocument.FindFlag(0)
        if self.text.find(needle, flags):
            self.status.setText("")
            return True
        cursor = self.text.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End if backward else QTextCursor.MoveOperation.Start)
        self.text.setTextCursor(cursor)
        if self.text.find(needle, flags):
            self.status.setText(tr("Searched again from the other end."))
            return True
        self.status.setText(tr("Not found: {text}", text=printable(needle)))
        return False

    # --- copy, save, the folder ----------------------------------------------------------------------------------

    def shown_text(self):
        return self.text.toPlainText()

    def copy(self):
        selected = self.text.textCursor().selectedText().replace("\u2029", "\n")
        from .widgets import copy_to_clipboard, not_copied
        self.status.setText(tr("Copied.") if copy_to_clipboard(selected or self.shown_text()) else not_copied())

    def save_copy(self):
        from .state import choose_save
        path = choose_save(self, tr("Save a copy of the log"), f"{self.name}-{self.which}.log", key="log-copy")
        if not path:
            return
        text = self.shown_text()

        def write():
            with open(path, "w", encoding="utf-8") as stream:
                stream.write(text + ("\n" if text and not text.endswith("\n") else ""))
            return path
        background(write, owner=self.owner, work=True, what="a copy of a log written",
                   done=lambda result, error: alive(self) and self.status.setText(
                       tr("Not saved: {error}", error=printable_text(error)) if error is not None else
                       tr("Saved: {path}", path=printable(result))))

    def open_folder(self):
        if not self.path or self.folder_request is None:
            return
        if self.host != LOCAL:  # the log's folder on its host: the Files page, over that host's SFTP
            self.folder_request(posixpath.dirname(self.path), self.host, True)
            return
        self.folder_request(os.path.dirname(self.path))
