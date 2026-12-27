"""Notes of a session (user 2026-11-29: "terminals/sandboxes sollten Notiz Fenster haben, dass auch markdown versteht.
Notizen sollten auch an agenten sendbar sein."): a window per session with its notes - Markdown, written on the left
and shown rendered on the right (markdown_view, as the file manager's viewer) - kept on this machine, and sent to one
of the session's agents.

Where they live: ~/.config/sandbox-ai/app/notes/HOST/SESSION/NAME.md (next to the app's settings; folders 0700, files
0600, written through a temporary file renamed over the note). They are the human's own: never inside a sandbox, so
an agent can neither read nor change them - until one is sent.

Sending (the human's choice, user 2026-11-29): typed into the agent's terminal tab as if typed there (as the program
asked for a paste: bracketed or not; a program that has not asked gets it as one line, a line break would be Enter;
control characters are left out), then Enter where "Press Enter after it" is ticked; or "As a file": the note is
written as notes/NAME.md into the session's workspace (its /work; never through a link the agent put there: files.Root
and remote.RemoteRoot write through a temporary file in the folder), and only its path in the sandbox is typed in.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QInputDialog, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout, QWidget)

from . import widgets
from .notes_store import (LOCAL, folder_name, note_names, notes_folder, read_note, remove_note,  # noqa: F401
                          rename_note, sandbox_path, typed_text, valid_name, write_into_workspace, write_note,
                          create_note, taken_name, session_folder, carry_notes, set_aside, host_folder, BY_ID)
from .files import printable, printable_text
from .i18n import tr

SAVE_DELAY = 600  # ms after the last key a note is written
_windows = {}  # (host, session): the NotesWindow open for it


def session_key(instance):
    """(host, id) of INSTANCE's session: its id stays when it is renamed (class review round 2, R2A-4)."""
    return (getattr(instance, "host", LOCAL) or LOCAL,
            getattr(instance, "ident", None) or getattr(instance, "name", "") or "")


def instance_created(instance):
    record = getattr(instance, "record", None)
    return str(getattr(instance, "created", "") or (record.get("created") if isinstance(record, dict) else "") or "")


def open_notes(main, instance):
    """The notes window of INSTANCE's session (raised where it is open)."""
    from shiboken6 import isValid
    key = session_key(instance)
    window = _windows.get(key)
    if window is None or not isValid(window):
        window = _windows[key] = NotesWindow(main, instance)
    window.instance = instance
    window.retitle()
    window.show()
    window.raise_()
    window.activateWindow()
    window.read_targets()
    return window


class NotesWindow(QWidget):
    """The notes of one session: the list, the note written (left) and shown (right), and Send to agent."""

    def __init__(self, main, instance):
        super().__init__(None, Qt.WindowType.Window)
        self.main, self.instance = main, instance
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        host, ident = session_key(instance)
        self.folder = session_folder(host, ident, getattr(instance, "name", "") or "", instance_created(instance))
        self.retitle()
        self.resize(980, 620)
        self.current = None
        layout = QVBoxLayout(self)
        split = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget()
        self.list.setAccessibleName(tr("Notes"))
        self.list.currentItemChanged.connect(self.chosen)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.list_menu)
        left_layout.addWidget(self.list, 1)
        buttons = QHBoxLayout()
        self.new_button = QPushButton(tr("New…"))
        self.new_button.clicked.connect(self.new_note)
        self.rename_button = QPushButton(tr("Rename…"))
        self.rename_button.clicked.connect(self.rename)
        self.remove_button = QPushButton(tr("Delete"))
        self.remove_button.clicked.connect(self.remove)
        for button in (self.new_button, self.rename_button, self.remove_button):
            buttons.addWidget(button)
        left_layout.addLayout(buttons)
        split.addWidget(left)
        self.editor = QPlainTextEdit()
        self.editor.setAccessibleName(tr("Note"))
        self.editor.setPlaceholderText(tr("Write the note here (Markdown); it is kept as you type."))
        self.editor.textChanged.connect(self.typed)
        split.addWidget(self.editor)
        from .markdown_view import MarkdownView
        self.preview = MarkdownView(None, outline=False)
        split.addWidget(self.preview)
        split.setStretchFactor(1, 1)
        split.setStretchFactor(2, 1)
        split.setSizes([200, 390, 390])
        layout.addWidget(split, 1)
        send = QHBoxLayout()
        self.target = QComboBox()
        self.target.setAccessibleName(tr("Agent"))
        self.target.setToolTip(tr("The agent's terminal tab the note goes to (the session's tabs open now)"))
        send.addWidget(self.target, 1)
        self.as_file = QCheckBox(tr("As a file (notes/NAME.md in the workspace, its path typed in)"))
        send.addWidget(self.as_file)
        self.enter = QCheckBox(tr("Press Enter after it"))
        self.enter.setChecked(True)
        send.addWidget(self.enter)
        self.send_button = QPushButton(tr("Send to agent"))
        self.send_button.clicked.connect(self.send)
        send.addWidget(self.send_button)
        layout.addLayout(send)
        self.status = widgets.plain_label(role="secondary")
        layout.addWidget(self.status)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(SAVE_DELAY)
        self.timer.timeout.connect(self.save)
        self.fill()
        self.read_targets()
        widgets.close_controls(self)  # an [x] at its top right; Esc closes it (the note is kept first: closeEvent)

    def retitle(self):
        """The title with the session's name shown now (a renamed session keeps its notes and this window)."""
        host = getattr(self.instance, "host", LOCAL) or LOCAL
        session = getattr(self.instance, "name", "") or ""
        shown = session if host == LOCAL else f"{session} ({host})"
        self.setWindowTitle(tr("Notes: {session}", session=printable(shown)))

    # -- the notes --

    def fill(self, select=None):
        self.list.blockSignals(True)
        self.list.clear()
        for name in note_names(self.folder):
            self.list.addItem(QListWidgetItem(name))
        self.list.blockSignals(False)
        names = [self.list.item(i).text() for i in range(self.list.count())]
        if select in names:
            self.list.setCurrentRow(names.index(select))
        elif names:
            self.list.setCurrentRow(0)
        else:
            self.show_note(None)
        self.update_buttons()

    def chosen(self, item, _previous=None):
        self.save()
        self.show_note(item.text() if item is not None else None)

    def show_note(self, name):
        self.current = name
        text = read_note(self.folder, name) if name else ""
        self.editor.blockSignals(True)
        self.editor.setPlainText(text)
        self.editor.blockSignals(False)
        self.editor.setEnabled(name is not None)
        self.preview.render(text)
        self.update_buttons()

    def typed(self):
        if self.current is None:
            return
        self.preview.show_later(self.editor.toPlainText())
        self.timer.start()

    def save(self):
        self.timer.stop()
        if self.current is None:
            return
        text = self.editor.toPlainText()
        if text == read_note(self.folder, self.current):
            return
        try:
            write_note(self.folder, self.current, text)
        except OSError as exc:
            self.say(tr("Not kept: {error}", error=printable_text(exc)))

    def ask_name(self, title, text=""):
        name, ok = QInputDialog.getText(self, title, tr("Name (letters, digits, space, '_', '.', '-'; up to 64):"),
                                        text=text)
        name = name.strip()
        if not ok or not name:
            return None
        if not valid_name(name):
            self.say(tr("Not a name for a note: {name}", name=printable(name)))
            return None
        return name

    def new_note(self):
        name = self.ask_name(tr("New note"))
        if name is None:
            return
        same = taken_name(self.folder, name)
        if same is not None:  # (casefolded: on a file system that ignores case "plan" is Plan.md)
            self.fill(select=same)
            return
        self.save()
        try:
            if not create_note(self.folder, name):  # (exclusive: never over a note of that name)
                self.fill(select=taken_name(self.folder, name))
                return
        except OSError as exc:
            self.say(tr("Not kept: {error}", error=printable_text(exc)))
            return
        self.fill(select=name)
        self.editor.setFocus()

    def rename(self):
        if self.current is None:
            return
        name = self.ask_name(tr("Rename note"), self.current)
        if name is None or name == self.current:
            return
        self.save()
        try:
            if not rename_note(self.folder, self.current, name):
                self.say(tr("A note named {name} is there already.", name=printable(name)))
                return
        except OSError as exc:
            self.say(tr("Not renamed: {error}", error=printable_text(exc)))
            return
        # Review 2026-12-02 r3-3: the window's note is the new one from here on: fill() selects it, and the change of
        # selection saves the editor's text under self.current - the old name, which came back beside the new note.
        self.current = name
        self.fill(select=name)

    def remove(self):
        if self.current is None:
            return
        if not widgets.ask_first(self, "notes-delete", tr("Notes"), tr("Delete the note {name}?",
                                                                       name=printable(self.current)), tr("Delete")):
            return
        self.timer.stop()
        remove_note(self.folder, self.current)
        self.current = None
        self.fill()

    def list_menu(self, point):
        widgets.select_under(self.list, point)
        menu = widgets.context_menu(self, [self.new_button, self.rename_button, self.remove_button, None,
                                           self.send_button])
        widgets.exec_dropped(menu, self.list.viewport().mapToGlobal(point))

    def update_buttons(self):
        has = self.current is not None
        self.rename_button.setEnabled(has)
        self.remove_button.setEnabled(has)
        self.send_button.setEnabled(has and self.target.count() > 0 and bool(self.target.currentData()))

    def say(self, text):
        self.status.setText(text)

    # -- sending --

    def views(self):
        """[(title, view)] of the terminal tabs of this session that run now (the agent's own, its companions')."""
        terminals = self.main.built("terminals") if hasattr(self.main, "built") else None
        if terminals is None or not hasattr(terminals, "tabs"):
            return []
        found = []
        host, session = session_key(self.instance)
        key = getattr(self.instance, "key", None)
        for index in range(terminals.tabs.count()):
            view = terminals.tabs.widget(index)
            if not hasattr(view, "paste_line") or not getattr(view, "running", False):
                continue
            instance = terminals.instance_of(view) if hasattr(terminals, "instance_of") else None
            same = instance is not None and (getattr(instance, "key", None) == key or session_key(instance) ==
                                             (host, session))
            if same:
                title = terminals.plain_text(index) if hasattr(terminals, "plain_text") else terminals.tabs.tabText(index)
                found.append((title, view))
        return found

    def read_targets(self):
        before = self.target.currentText()
        self.target.blockSignals(True)
        self.target.clear()
        for title, view in self.views():
            self.target.addItem(title, view)
        self.target.blockSignals(False)
        if self.target.count() == 0:
            self.target.addItem(tr("No terminal tab of this session is open"), None)
        elif before:
            found = self.target.findText(before)
            if found >= 0:
                self.target.setCurrentIndex(found)
        self.update_buttons()

    def showEvent(self, event):  # noqa: N802 - Qt's name
        self.read_targets()
        super().showEvent(event)

    def send(self):
        self.save()
        self.read_targets()
        view = self.target.currentData()
        if self.current is None or view is None:
            self.say(tr("No terminal tab of this session is open: open it in Terminals, then send."))
            return
        name, text = self.current, self.editor.toPlainText()
        if self.as_file.isChecked():
            # (in a thread: a workspace on a file system that hangs, or a host over SSH, never holds up the window)
            def written(path, error):
                if error is not None:
                    self.say(tr("Not written into the workspace: {error}", error=printable_text(error)))
                    return
                self.type_into(view, path, tr("Written as {path}; its path typed in.", path=printable(path)))
            widgets.background(write_into_workspace, self.main.sai, self.instance, name, text, owner=self,
                               source=self.send_button, work=True, timeout=60, done=written,
                               what="the note written into the session's workspace")
            return
        self.type_into(view, text, None)

    def type_into(self, view, text, done):
        def with_mode(bracketed):
            typed, note = typed_text(text, bool(bracketed))
            if typed is None:
                self.say(note)
                return
            try:
                if self.enter.isChecked():
                    view.paste_line(typed)
                else:
                    view.helper.send(typed)
            except RuntimeError:  # (the tab closed meanwhile)
                self.say(tr("That terminal tab is closed."))
                return
            self.say(done or note or tr("Sent to {tab}.", tab=printable(self.target.currentText())))
        try:
            view.run_js("window.sandboxTerminal ? window.sandboxTerminal.bracketed() : false", with_mode)
        except RuntimeError:
            self.say(tr("That terminal tab is closed."))

    def closeEvent(self, event):  # noqa: N802 - Qt's name
        self.save()
        _windows.pop(session_key(self.instance), None)
        super().closeEvent(event)
