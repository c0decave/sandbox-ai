"""The project file's editor (.sandbox-ai.json): a window to change it with a parser that shows every error where it is,
completion for the options and keys, and - after a save - a restart.

Where it is reached: a Terminals tab's right click, a Sessions row's (Look inside), the File manager on a .sandbox-ai.json
or a folder (one is made with a small skeleton where there is none). A session's project folder is read and written on its
host too, over the same SFTP helpers as the File manager (files.Root, remote.RemoteRoot): the file is never written
through a link, a changed file is not replaced without a question.

While you type (200 ms after the last key) the text is checked by sandbox-ai's own checker (sandbox/projectfile.py:
`sandbox-ai wizard check`): JSON syntax, then the keys, the agent, and each option as the launcher reads it. Every problem
is underlined where it is (errors red, warnings amber), its line number is coloured, the message is the tooltip and a row
of the list below the text (click or F8 jumps to it). Save refuses text that is no JSON (it says why, with the position);
other problems are said in one line and the file is saved all the same - the launcher on that host may know more than
this machine's. Ctrl+Space (also the Suggest button) lists, at the cursor, the options or keys that fit what was typed -
`--a`, Ctrl+Space: every option from --a... with its help; a chosen one comes with an example value to type over
(`"--allow-host", "example.org"`) - and a help pane tells what the option under the cursor does.

A file that was trusted stays trusted: the saved bytes are trusted as the app's own writes are (backend.write_project), so
that a restart reads them. One that was not trusted (changed by someone else since, or never) is saved as it is and not
trusted: "Review and trust…" asks the launcher's own question. After a save one bar offers what applies: a running session
Restart now with this file (its tab opens, as Restart does), a stopped one Start now, the rules Reload (`rules reload`),
a one-off start says that a new start reads it.
"""
from __future__ import annotations

import json
import posixpath
import re

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QKeySequence, QShortcut, QSyntaxHighlighter, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QCompleter, QDialog, QHBoxLayout, QListWidget, QListWidgetItem, QMenu, QPlainTextEdit, QPushButton, QSplitter,
    QVBoxLayout, QWidget,
)
from shiboken6 import isValid

from . import applog, code_editor, files, theme, widgets
from . import project_context as PC
from .files import printable, printable_text
from .project_store import LOCAL, NAME, Loaded, ProjectStore, Saved  # noqa: F401 (the store: in the editor's threads)
from .i18n import tr
from .widgets import ask_first, background, button, plain_label, safe_tooltip, set_enabled

CHECK_DELAY = 200  # ms after the last key the text is checked
SYNC_LIMIT = 40000  # characters: a text this long is checked in a thread, a shorter one on the GUI thread (1-3 ms)
POPUP_ROWS = 10
HELP_ROW = 64  # characters of an item's help in the popup (the help pane has the whole)
HELP_DELAY = 120  # ms after the cursor moved the help pane follows it
_windows = {}  # (host, folder, name): the editor open for that file


# -- positions: Python text counts characters, Qt counts UTF-16 units --

def qt_position(text, offset):
    return len(text[:offset].encode("utf-16-le", "surrogatepass")) // 2


def text_offset(text, position):
    data = text.encode("utf-16-le", "surrogatepass")
    return len(data[:position * 2].decode("utf-16-le", "surrogatepass"))


def finding_of(text, problem):
    """The code editor's finding {"line", "column", "length", "severity", "message"} of a checker PROBLEM of TEXT."""
    lines = text.split("\n")
    row = min(problem["line"], len(lines)) - 1
    line = lines[row] if row >= 0 else ""
    start = problem["column"] - 1
    stop = problem["end_column"] - 1 if problem["end_line"] == problem["line"] else len(line)
    column = len(line[:start].encode("utf-16-le", "surrogatepass")) // 2
    length = len(line[start:max(stop, start + 1)].encode("utf-16-le", "surrogatepass")) // 2
    return {"line": problem["line"], "column": column, "length": max(1, length), "severity": problem["severity"],
            "message": problem["message"]}


def syntax_only(text):
    """The checker for a sandbox-ai that has no projectfile.py yet (an older one): JSON syntax with its place."""
    try:
        json.loads(text)
    except RecursionError:
        problem = {"severity": "error", "message": "not valid JSON: nested deeper than can be read", "line": 1,
                   "column": 1, "end_line": 1, "end_column": 2, "offset": 0, "end": 1, "path": "", "syntax": True}
        return {"ok": False, "errors": [problem], "warnings": [], "problems": [problem]}
    except json.JSONDecodeError as exc:
        line, column = exc.lineno, exc.colno
        problem = {"severity": "error", "message": f"not valid JSON: {exc.msg}", "line": line, "column": column,
                   "end_line": line, "end_column": column + 1, "offset": exc.pos, "end": exc.pos + 1, "path": "",
                   "syntax": True}
        return {"ok": False, "errors": [problem], "warnings": [], "problems": [problem]}
    return {"ok": True, "errors": [], "warnings": [], "problems": []}


def is_syntax(problem):
    return problem["message"].startswith("not valid JSON") or problem["message"].startswith("the file is longer")


# -- the highlighter --

class JsonHighlighter(QSyntaxHighlighter):
    """JSON in the theme's colours: keys (title, bold), a string that is an option (accent, bold), other strings, numbers,
    true/false/null and the punctuation; refreshed when the theme changes (restyle)."""

    TOKEN = re.compile(r'(?P<string>"(?:[^"\\\n]|\\.)*"?)(?P<colon>\s*:)?|(?P<number>-?\d[\d.eE+-]*)|'
                       r'(?P<literal>\b(?:true|false|null)\b)|(?P<punct>[{}\[\],])')

    def __init__(self, document):
        super().__init__(document)
        self.restyle(rehighlight=False)

    def restyle(self, rehighlight=True):
        c = theme.colors()

        def form(color, bold=False, italic=False):
            result = QTextCharFormat()
            result.setForeground(QColor(color))
            if bold:
                result.setFontWeight(QFont.Weight.Bold)
            result.setFontItalic(italic)
            return result
        self.formats = {"key": form(c["title"], bold=True), "option": form(c["accent"], bold=True),
                        "string": form(theme.color("ok")), "number": form(theme.color("warn")),
                        "literal": form(c["accent"], italic=True), "punct": form(c["secondary"])}
        if rehighlight:
            self.rehighlight()

    def highlightBlock(self, text):  # noqa: N802
        for found in self.TOKEN.finditer(text):
            kind = found.lastgroup
            if found.group("string") is not None:
                word = found.group("string")
                kind = "key" if found.group("colon") else "option" if word.startswith('"-') else "string"
                self.setFormat(found.start("string"), len(word), self.formats[kind])
                if found.group("colon"):
                    self.setFormat(found.start("colon"), len(found.group("colon")), self.formats["punct"])
            elif kind in self.formats:
                self.setFormat(found.start(), found.end() - found.start(), self.formats[kind])


# -- the text widget --

class PopupRows(QAbstractListModel):
    """The rows of the suggestions' popup: text, tooltip and the PC.Item of each (no QStandardItem: see
    tests/test_standard_item_wrappers.py)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []  # [(text, tooltip, item)]

    def replace(self, rows):
        self.beginResetModel()
        self.rows = list(rows)
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):  # noqa: N802
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.rows):
            return None
        text, tip, item = self.rows[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return text
        if role == Qt.ItemDataRole.ToolTipRole:
            return tip
        if role == Qt.ItemDataRole.UserRole + 1:
            return item
        return None


class ProjectCodeEditor(code_editor.CodeEditor):
    """The text: line numbers, the highlighting, the checker's findings underlined, and the suggestions' popup. SUGGEST is
    emitted by Ctrl+Space (Ctrl, Meta or Alt+/ : the key the user asked for, and where the system keeps Ctrl+Space)."""

    HIGHLIGHTER = JsonHighlighter
    suggest = Signal()
    chosen = Signal(object)  # the PC.Item taken from the popup
    highlighted = Signal(object)  # the PC.Item the popup's selection is on (None: it closed)

    def __init__(self):
        super().__init__()
        self.setAccessibleName(tr("Text of the project file"))
        self.setTabChangesFocus(True)
        self.model = PopupRows(self)
        self.completer = QCompleter(self.model, self)
        self.completer.setWidget(self)
        self.completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer.setMaxVisibleItems(POPUP_ROWS)
        self.completer.activated[QModelIndex].connect(self.take)
        self.completer.highlighted[QModelIndex].connect(self.hovered)
        self.popup_items = []
        self.refresh = None  # called after a key typed while the popup is open: new items for the text now

    def finding_tip(self, item):
        return str(item.get("message", ""))

    # -- the popup --

    def show_items(self, items, anchor=None):
        """Show ITEMS in the popup under the cursor (nothing to show: it closes)."""
        self.popup_items = list(items)
        popup = self.completer.popup()
        if not items:
            popup.hide()
            return False
        rows = []
        for item in items:
            short = item.help if len(item.help) <= HELP_ROW else item.help[:HELP_ROW - 1].rstrip() + "…"
            rows.append((f"{item.label}   —   {short}" if short else item.label,
                         safe_tooltip(item.help) if item.help else "", item))
        self.model.replace(rows)
        self.completer.setCompletionPrefix("")
        popup.setCurrentIndex(self.completer.completionModel().index(0, 0))
        rect = self.cursorRect()
        width = min(max(popup.sizeHintForColumn(0) + 24, 320), max(320, self.viewport().width()))
        rect.setWidth(width)
        self.completer.complete(rect)
        self.hovered(self.item_at(0))
        return True

    def item_at(self, row):
        index = self.completer.completionModel().index(row, 0)
        return index.data(Qt.ItemDataRole.UserRole + 1) if index.isValid() else None

    def open(self):
        return self.completer.popup().isVisible()

    def take(self, value):
        item = value.data(Qt.ItemDataRole.UserRole + 1) if hasattr(value, "data") else value
        self.completer.popup().hide()
        if isinstance(item, PC.Item):
            self.chosen.emit(item)

    def hovered(self, value):
        item = value.data(Qt.ItemDataRole.UserRole + 1) if hasattr(value, "data") else value
        self.highlighted.emit(item if isinstance(item, PC.Item) else None)

    def keyPressEvent(self, event):  # noqa: N802
        popup = self.completer.popup()
        if popup.isVisible() and event.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return, Qt.Key.Key_Escape, Qt.Key.Key_Tab,
                                                 Qt.Key.Key_Backtab):
            event.ignore()  # (the completer's own: take the choice / close)
            return
        modifiers = event.modifiers()
        if event.key() == Qt.Key.Key_Space and modifiers & (Qt.KeyboardModifier.ControlModifier
                                                           | Qt.KeyboardModifier.MetaModifier):
            self.suggest.emit()
            return
        if event.key() == Qt.Key.Key_Slash and modifiers & Qt.KeyboardModifier.AltModifier:
            self.suggest.emit()
            return
        super().keyPressEvent(event)
        if popup.isVisible() and self.refresh is not None and event.text():
            self.refresh()


# -- reading and writing the file --

# -- the window --

class ProjectEditor(QDialog):
    """The editor of one project file. STORE: its ProjectStore. INSTANCE: the start it was opened for (a Sessions row or a
    terminal tab: what the bar after a save offers), MAIN: the window that knows how to restart it. AGENT: the agent of a
    new file's skeleton."""

    def __init__(self, parent, sai, store, instance=None, main=None, agent="claude", shown=None):
        super().__init__(parent)
        self.sai, self.store, self.instance, self.main, self.agent = sai, store, instance, main, agent
        self.shown = shown or store.path
        self.loaded, self.report = None, None
        self.listing, self.names, self.checker = None, {}, None
        self.newline, self.bom = "\n", False
        self.loading, self.saving, self.warm, self.closing = True, False, False, False
        self.sequence = 0
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(CHECK_DELAY)
        self.timer.timeout.connect(self.check_now)
        self.help_timer = QTimer(self)
        self.help_timer.setSingleShot(True)
        self.help_timer.setInterval(HELP_DELAY)
        self.help_timer.timeout.connect(self.show_help)
        self.saved_rules = None  # the file's "rules" as last read or saved: a changed one offers Reload
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.resize(1000, 660)
        layout = QVBoxLayout(self)
        self.where = plain_label(printable(self.shown), role="secondary")
        self.where.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.where)
        self.notice = plain_label(selectable=True, log="project-editor")
        self.notice.hide()
        layout.addWidget(self.notice)
        self.editor = ProjectCodeEditor()
        self.editor.setReadOnly(True)
        self.editor.document().modificationChanged.connect(self.modification_changed)
        self.editor.textChanged.connect(self.typed)
        self.editor.cursorPositionChanged.connect(self.cursor_moved)
        self.editor.suggest.connect(self.suggest)
        self.editor.chosen.connect(self.choose)
        self.editor.highlighted.connect(self.show_help_for_item)
        self.editor.refresh = self.refresh_popup
        self.editor.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.editor.customContextMenuRequested.connect(self.editor_menu)
        self.help = QPlainTextEdit()
        self.help.setReadOnly(True)
        self.help.setAccessibleName(tr("Help for the option under the cursor"))
        self.help.setPlaceholderText(tr("Put the cursor on an option or a key for its help. Ctrl+Space suggests what "
                                        "fits the text typed so far."))
        self.help.setMinimumWidth(180)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.editor)
        split.addWidget(self.help)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        split.setSizes([700, 260])
        layout.addWidget(split, 1)
        self.problems = QListWidget()
        self.problems.setAccessibleName(tr("Problems"))
        self.problems.setMaximumHeight(110)
        self.problems.setWordWrap(True)
        self.problems.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.problems.itemActivated.connect(self.jump)
        self.problems.itemClicked.connect(self.jump)
        layout.addWidget(self.problems)
        self.status = plain_label(role="secondary", word_wrap=False)
        layout.addWidget(self.status)
        self.after = self.make_after()
        layout.addWidget(self.after)
        self.suggest_button = button(tr("Suggest…"), tr("List the options or keys that fit what is typed at the cursor, "
                                                       "with help and an example (Ctrl+Space)"), self.suggest)
        self.next_button = button(tr("Next problem"), tr("Go to the next problem of the text (F8; Shift+F8: the one "
                                                        "before)"), lambda: self.step(1))
        self.save_button = button(tr("Save ({shortcut})", shortcut=widgets.key_text(QKeySequence.StandardKey.Save)),
                                  tr("Write the file (asks first if it changed on disk meanwhile)"), self.save)
        self.reload_button = button(tr("Reload"), tr("Read the file again from disk"), self.reload)
        self.cancel_button = button(tr("Cancel"), tr("Close without saving (asks first about changes not saved)"),
                                    self.cancel)
        from .file_editor import BarLayout
        self.bar = QWidget()
        bar = BarLayout(self.bar)
        for group in ((self.suggest_button, self.next_button), (self.save_button, self.reload_button, self.cancel_button)):
            holder = QWidget()
            row = BarLayout(holder, line=True)
            for widget in group:
                row.addWidget(widget)
            bar.addWidget(holder)
        layout.addWidget(self.bar)
        for widget in self.findChildren(QPushButton):
            widget.setAutoDefault(False)
            widget.setDefault(False)
        self.save_button.setAutoDefault(True)
        self.save_button.setDefault(True)  # Enter outside the text: Save
        self.after.show()
        self.setMinimumSize(self.minimumSizeHint())  # (told once: with the bar after a save shown, it never changes)
        self.after.hide()
        QShortcut(QKeySequence(QKeySequence.StandardKey.Save), self, activated=self.save)
        QShortcut(QKeySequence("F8"), self, activated=lambda: self.step(1))
        QShortcut(QKeySequence("Shift+F8"), self, activated=lambda: self.step(-1))
        closing = {key.toString(): key for key in QKeySequence.keyBindings(QKeySequence.StandardKey.Close)}
        closing.setdefault(QKeySequence("Ctrl+W").toString(), QKeySequence("Ctrl+W"))
        for key in closing.values():
            QShortcut(key, self, activated=self.cancel)
        self.update_title()
        self.load()

    # -- the bar after a save --

    def make_after(self):
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        self.after_text = plain_label(role="secondary", selectable=True)
        row.addWidget(self.after_text, 1)
        self.trust_button = button(tr("Review and trust…"), tr("Show what the launcher would trust and ask first: a start "
                                                              "refuses a file that is not trusted"), self.review)
        self.rules_button = button(tr("Reload the rules"), tr("The running session reads its HTTP rules anew, as this file "
                                                              "and yours hold them now"), self.reload_rules)
        self.act_button = button(tr("Restart now with this file"), "", self.act)
        self.later_button = button(tr("Not now"), tr("Close this bar"), lambda: self.after.hide())
        for widget in (self.trust_button, self.rules_button, self.act_button, self.later_button):
            row.addWidget(widget)
        return holder

    def show_after(self, saved, reviewed=False):
        """The one bar after a save (REVIEWED: after the launcher's own question trusted it): what the launcher does with
        the file now and what can be done about it."""
        state = self.start_state()
        trusted = saved.trusted
        parts = [tr("The file is trusted now.") if reviewed else tr("Saved.")]
        if saved.trusted is True and not reviewed:
            parts.append(tr("The saved file is trusted as it was before."))
        elif saved.trusted is False:
            parts.append(tr("It is not trusted: a start refuses it until you review it."))
        if saved.note:
            parts.append(tr("It could not be trusted: {error}", error=saved.note))
        self.act_button.hide()
        self.rules_button.hide()
        self.trust_button.setVisible(trusted is False and self.store.host not in (None, ""))
        if state in ("running", "paused"):
            parts.append(tr("The running session reads it at its next start."))
            self.act_button.setText(tr("Restart now with this file"))
            self.act_button.setToolTip(safe_tooltip(tr("Start the session again: its sandbox is set up anew and the agent "
                                                       "continues its conversation (asked first)")))
            self.act_button.show()
            set_enabled(self.act_button, trusted is not False,
                        None if trusted is not False else tr("Review and trust the file first."))
            if self.rules_changed():
                self.rules_button.show()
        elif state == "stopped":
            parts.append(tr("The session is stopped: it reads the file when it starts again."))
            self.act_button.setText(tr("Start it now"))
            self.act_button.setToolTip(safe_tooltip(tr("Resume the session with this file")))
            self.act_button.show()
            set_enabled(self.act_button, trusted is not False,
                        None if trusted is not False else tr("Review and trust the file first."))
        elif state == "run":
            parts.append(tr("This run keeps the file it started with; a new start reads this one."))
        else:
            parts.append(tr("A new start in this folder reads it."))
        self.after_text.setText(" ".join(parts))
        self.after.show()

    def start_state(self):
        """running, paused, stopped, run (a one-off start) or None for no start: what a fresh look at the start says."""
        instance = self.instance
        if instance is None:
            return None
        listed = None
        sandboxes = getattr(self.main, "sandboxes", None)
        if sandboxes is not None:
            listed = (getattr(sandboxes, "instances", None) or {}).get(getattr(instance, "key", None))
        instance = listed or instance
        self.instance = instance
        if getattr(instance, "kind", None) == "session":
            return {"running": "running", "paused": "paused"}.get(instance.state, "stopped" if instance.state in (
                "stopped",) else None)
        if getattr(instance, "kind", None) == "run" and getattr(instance, "state", None) in ("running", "paused"):
            return "run"
        return None

    def rules_changed(self):
        try:
            now = json.loads(self.editor.toPlainText()).get("rules")
        except (ValueError, AttributeError, RecursionError):
            return False
        return now != self.saved_rules

    def act(self):
        """Restart (a running session) or Start (a stopped one), as the Sessions page does it: asked first."""
        sandboxes = getattr(self.main, "sandboxes", None)
        if sandboxes is None or self.instance is None:
            return
        state = self.start_state()
        if state in ("running", "paused"):
            host, name = sandboxes.start_host(self.instance)
            from . import restart_question
            if restart_question.restart_now(sandboxes, self.sai, host, name):
                self.after.hide()
        elif state == "stopped":
            sandboxes.session("resume", self.instance)
            self.after.hide()

    def reload_rules(self):
        sandboxes = getattr(self.main, "sandboxes", None)
        target = sandboxes.target_of(self.instance) if sandboxes is not None and self.instance is not None else None
        if target is None:
            return
        host, run = target
        title = tr("Reload the rules of {run}", run=printable(run))
        from .widgets import ask_first
        if not ask_first(self, "rules-reload", title, tr(
                "Let {run} read its HTTP rules anew, as your rulesets and its project's are now? What you loosened in "
                "them applies at once; the administrator's and the security mode's rules stay as they were.",
                run=printable(run)), tr("Reload")):
            return
        background(self.sai.rules_reload, run, host, owner=self, timeout=120, work=True,
                   done=lambda result, error: self.rules_reloaded(title, result, error))

    def rules_reloaded(self, title, result, error):
        if error is not None:
            widgets.warn(self, title, tr("Not reloaded: {error}", error=printable_text(error)[-800:]))
            return
        self.saved_rules = self.current_rules()
        self.rules_button.hide()
        self.after_text.setText(tr("Its connection proxy holds the rules as this file has them now."))

    def current_rules(self):
        try:
            return json.loads(self.editor.toPlainText()).get("rules")
        except (ValueError, AttributeError, RecursionError):
            return None

    def review(self):
        """Review and trust…: the launcher's own question (host_trust), then the bar offers the restart."""
        from . import host_trust
        host_trust.review_and_trust(self, self.sai, self.store.host, self.store.path, done=self.reviewed,
                                    source=self.trust_button)

    def reviewed(self, trusted, _document):
        if self.loaded is not None:
            self.loaded.trusted = bool(trusted)
        if trusted:
            self.show_after(Saved(None, True), reviewed=True)
        self.update_title()

    # -- loading --

    def title_text(self):
        name = posixpath.basename(self.store.folder.rstrip("/")) if self.store.folder else ""
        if len(name) > 40:  # (the whole path is under the title: a window title is as wide as the screen at most)
            name = name[:19] + "…" + name[-20:]
        return ("* " if self.editor.document().isModified() else "") + tr(
            "Project file: {name}", name=printable(name or self.store.name))

    def update_title(self):
        title = self.title_text()
        if title != self.windowTitle():
            self.setWindowTitle(title)

    def say(self, text, warning=False):
        self.notice.setText(text)
        widgets.set_sheet(self.notice, f"color: {theme.color('warn')};" if warning else "")
        self.notice.setVisible(bool(text))

    def load(self):
        self.loading = True
        set_enabled(self.save_button, False)
        self.editor.setReadOnly(True)
        self.say(tr("Reading {name}…", name=printable(NAME)))
        store = self.store

        def read():
            loaded = store.read()
            return loaded, self.prepare()
        background(read, owner=self, done=self.loaded_now, timeout=None if store.remote else 120)

    def prepare(self):
        """(the checker, its listing): sandbox-ai's projectfile.py as this app has it (None: an older sandbox-ai)."""
        sai = self.sai
        module = sai.projectfile() if hasattr(sai, "projectfile") else None
        if module is None:
            return None, None
        return module, module.listing()

    def loaded_now(self, result, error):
        self.loading = False
        if not isValid(self):
            return
        if error is not None:
            applog.log("WARNING", "files", f"project editor: {self.shown} cannot be opened: {applog.error_text(error)}")
            self.say(tr("Cannot open {name}: {error}", name=printable(self.shown), error=printable_text(error)), True)
            return
        loaded, (checker, listing) = result
        self.loaded, self.checker, self.listing = loaded, checker, listing
        self.warm = checker is not None
        if loaded.problem:
            self.say(loaded.problem, True)
            self.editor.setPlainText(printable_text(loaded.bytes_.decode("utf-8", "replace")))
            self.editor.setReadOnly(True)
            set_enabled(self.save_button, False, loaded.problem)
            return
        if loaded.text is None:
            text = self.skeleton()
            self.say(tr("There is no {name} here yet: this is a new one (nothing is written until you Save).",
                        name=NAME))
            self.editor.setPlainText(text)
            self.editor.document().setModified(True)
        else:
            text = loaded.text
            self.bom = text.startswith("\ufeff")
            text = text.removeprefix("\ufeff")
            self.newline = "\r\n" if "\r\n" in text else "\n"
            text = text.replace("\r\n", "\n")
            self.editor.setPlainText(text)
            self.editor.document().setModified(False)
            self.saved_rules = self.current_rules()
            from .file_editor import text_warning  # (Trojan Source: what is shown may differ from what a tool reads)
            notes = [text_warning(text)]
            if loaded.trusted is False:
                notes.append(tr("This file is not trusted (it changed since you trusted it, or was never trusted): a "
                                "start refuses it until you review it. Saving writes it and leaves it untrusted."))
            notes = [note for note in notes if note]
            self.say("\n".join(notes), bool(notes))
        self.editor.setReadOnly(False)
        set_enabled(self.save_button, True)
        self.editor.setFocus()
        self.update_title()
        self.check_now()

    def skeleton(self):
        module = self.checker
        if module is not None:
            return module.skeleton(self.agent)
        return json.dumps({"version": 1, "agent": self.agent, "options": []}, indent=2) + "\n"

    def reload(self):
        if self.editor.document().isModified() and not widgets.ask_first(
                self, "editor-discard", tr("Discard changes?"), tr("{name} has changes that are not saved. Read the file "
                                                                    "again and discard them?", name=printable(self.shown)),
                tr("Discard"), reject=tr("Keep editing")):
            return False
        self.load()
        return True

    # -- checking --

    def typed(self):
        self.timer.start()

    def modification_changed(self, changed):
        self.update_title()

    def check_now(self):
        """Check the text now (a short one on this thread once the checker is warm, else in a thread)."""
        self.timer.stop()
        text = self.editor.toPlainText()
        self.sequence += 1
        sequence = self.sequence
        remote = self.store.remote
        checker = self.checker
        if checker is not None and self.warm and len(text) <= SYNC_LIMIT:
            self.checked(sequence, text, self.run_check(checker, text, remote), None)
            return
        background(self.run_check, checker, text, remote, owner=self, timeout=60,
                   done=lambda report, error: self.checked(sequence, text, report, error))

    @staticmethod
    def run_check(checker, text, remote):
        return checker.check(text, remote=remote) if checker is not None else syntax_only(text)

    def checked(self, sequence, text, report, error):
        if not isValid(self) or sequence != self.sequence or self.closing:
            return
        self.warm = True
        if error is not None:
            report = syntax_only(text)
        self.report = report
        found = report["problems"]
        self.editor.set_findings([finding_of(text, problem) for problem in found])
        self.problems.clear()
        if not found:
            item = QListWidgetItem(tr("No problems"))
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.problems.addItem(item)
        for problem in found:
            item = QListWidgetItem(f"{problem['line']}:{problem['column']}  {printable(problem['message'])}")
            item.setData(Qt.ItemDataRole.UserRole, problem)
            item.setForeground(QColor(theme.color("bad" if problem["severity"] == "error" else "warn")))
            item.setToolTip(safe_tooltip(problem["message"]))
            self.problems.addItem(item)
        self.cursor_moved()
        self.next_button.setEnabled(bool(found))

    def problem_at_cursor(self):
        if not self.report:
            return None
        text = self.editor.toPlainText()
        offset = text_offset(text, self.editor.textCursor().position())
        inside = [p for p in self.report["problems"] if p["offset"] <= offset <= max(p["end"], p["offset"])]
        return min(inside, key=lambda p: (p["end"] - p["offset"])) if inside else None

    def cursor_moved(self):
        problem = self.problem_at_cursor()
        cursor = self.editor.textCursor()
        place = tr("Line {line}, column {column}", line=cursor.blockNumber() + 1, column=cursor.positionInBlock() + 1)
        counts = ""
        if self.report is not None:
            errors, warnings = len(self.report["errors"]), len(self.report["warnings"])
            counts = tr("No problems") if not errors and not warnings else tr(
                "{errors} errors, {warnings} warnings", errors=errors, warnings=warnings)
        if problem is not None:
            self.status.setText(f"{place}   {printable(problem['message'])}")
            widgets.set_sheet(self.status, f"color: {theme.color('bad' if problem['severity'] == 'error' else 'warn')};")
        else:
            self.status.setText(f"{place}   {counts}")
            widgets.set_sheet(self.status, "")
        self.help_timer.start()

    def step(self, direction):
        """F8 / Shift+F8: the next (previous) problem from the cursor, round."""
        if not self.report or not self.report["problems"]:
            return False
        text = self.editor.toPlainText()
        here = text_offset(text, self.editor.textCursor().position())
        found = sorted(self.report["problems"], key=lambda p: p["offset"])
        if direction > 0:
            target = next((p for p in found if p["offset"] > here), found[0])
        else:
            target = next((p for p in reversed(found) if p["offset"] < here), found[-1])
        self.go_to(target)
        return True

    def go_to(self, problem):
        text = self.editor.toPlainText()
        lines = text.split("\n")
        row = min(problem["line"], len(lines)) - 1
        column = len(lines[row][:problem["column"] - 1].encode("utf-16-le", "surrogatepass")) // 2
        self.editor.go_to(problem["line"], column)

    def jump(self, item):
        problem = item.data(Qt.ItemDataRole.UserRole)
        if problem:
            self.go_to(problem)

    # -- the help --

    def show_help(self):
        if not isValid(self) or self.listing is None or self.editor.open():  # (the popup's choice has the pane)
            return
        text = self.editor.toPlainText()
        position = text_offset(text, self.editor.textCursor().position())
        self.fill_help(PC.help_at(text, position, self.listing))

    def show_help_for_item(self, item):
        if item is None:
            self.show_help()
            return
        entry = item.entry
        if entry is None:
            return
        if item.kind == "key":
            self.fill_help({"kind": "key", "title": entry["name"], "text": entry.get("help", ""),
                            "example": f'"{entry["name"]}": {entry["example"]}', "group": "", "choices": [], "short": [],
                            "aliases": [], "repeatable": False, "value": None})
        else:
            self.fill_help({"kind": "option", "title": entry["name"] + (f" {entry['value']}" if entry.get("value") else ""),
                            "text": entry.get("help", ""), "example": ", ".join(PC.quoted(t) for t in entry["tokens"]),
                            "group": entry.get("group", ""), "choices": entry.get("choices", []),
                            "short": entry.get("short", []), "aliases": entry.get("aliases", []),
                            "repeatable": bool(entry.get("repeatable")), "value": entry.get("value")})

    def fill_help(self, info):
        if info is None:
            self.help.clear()
            return
        lines = [info["title"], "", printable_text(info["text"]) if info["text"] else ""]
        if info["choices"]:
            lines += ["", tr("One of: {choices}", choices=", ".join(info["choices"]))]
        if info["short"] or info["aliases"]:
            lines += ["", tr("Also written: {names}", names=", ".join([*info["short"], *info["aliases"]]))]
        if info["repeatable"]:
            lines += ["", tr("It may be given more than once.")]
        lines += ["", tr("Example:"), "  " + info["example"]]
        if info["group"]:
            lines += ["", tr("Group: {group}", group=info["group"])]
        self.help.setPlainText("\n".join(lines))

    # -- suggestions --

    def suggest(self):
        """Ctrl+Space: what fits at the cursor, in the popup."""
        if self.listing is None:
            self.say(tr("This sandbox-ai is too old to suggest options: update it (sandbox-ai update)."), True)
            return False
        if self.editor.isReadOnly():
            return False
        context = self.context()
        if context.kind == "value" and context.option not in self.names and self.store.host in (None, LOCAL, ""):
            self.read_names(context.option)  # (this machine's names for it: filled in when read)
        items = PC.items_for(context, self.listing, self.names)
        if not items:
            self.editor.completer.popup().hide()
            self.status.setText(tr("Nothing to suggest here."))
            return False
        return self.editor.show_items(items)

    def context(self):
        text = self.editor.toPlainText()
        return PC.context_at(text, text_offset(text, self.editor.textCursor().position()), self.listing)

    def refresh_popup(self):
        """A key typed while the popup is open: the items for the text now."""
        if self.listing is None:
            return
        items = PC.items_for(self.context(), self.listing, self.names)
        if items:
            self.editor.show_items(items)
        else:
            self.editor.completer.popup().hide()

    def read_names(self, option):
        module = self.checker
        if module is None:
            return
        self.names[option] = []
        background(module.candidates, option, owner=self, timeout=30, done=lambda found, error: self.names_read(
            option, found, error))

    def names_read(self, option, found, error):
        if not isValid(self):
            return
        self.names[option] = list(found) if error is None and isinstance(found, list) else []
        if self.editor.open() or not self.names[option]:
            return
        if self.context().option == option and self.editor.hasFocus():
            self.suggest()

    def choose(self, item):
        """A choice of the popup: it replaces the string the cursor is in, the example to type over selected."""
        text = self.editor.toPlainText()
        context = self.context()
        start = qt_position(text, context.start)
        end = qt_position(text, context.end)
        cursor = self.editor.textCursor()
        cursor.beginEditBlock()
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(item.insert)
        cursor.endEditBlock()
        if item.select is not None:
            low, high = (qt_position(item.insert, item.select[0]), qt_position(item.insert, item.select[1]))
            cursor.setPosition(start + low)
            cursor.setPosition(start + high, QTextCursor.MoveMode.KeepAnchor)
        self.editor.setTextCursor(cursor)
        self.editor.setFocus()
        self.show_help_for_item(item)

    def editor_menu(self, point):
        """The text's right click: the commands of the buttons - Suggest, Next problem, Save, Reload - and the usual ones."""
        menu = self.editor.createStandardContextMenu()
        menu.addSeparator()
        for text, slot, enabled in ((tr("Suggest…"), self.suggest, not self.editor.isReadOnly()),
                                    (tr("Next problem"), lambda: self.step(1), bool(self.report and self.report["problems"])),
                                    (tr("Save"), self.save, self.save_button.isEnabled()), (tr("Reload"), self.reload, True)):
            action = QAction(text, menu)
            action.setEnabled(bool(enabled))
            action.triggered.connect(lambda _=False, s=slot: s())
            menu.addAction(action)
        widgets.exec_dropped(menu, self.editor.mapToGlobal(point))

    # -- saving --

    def save(self, replace=False, in_place=False):
        """Save: the text is checked first - text that is no JSON is refused with its place; any other problem is said in
        one line and the file is written all the same."""
        if self.saving or self.loading or self.editor.isReadOnly():
            return False
        text = self.editor.toPlainText()
        report = self.run_check(self.checker, text, self.store.remote)
        broken = [p for p in report["errors"] if is_syntax(p)]
        if broken:
            problem = broken[0]
            self.go_to(problem)
            self.say(tr("Not saved: {why} (line {line}, column {column}).", why=printable(problem["message"]),
                        line=problem["line"], column=problem["column"]), True)
            return False
        others = [p for p in report["errors"] if not is_syntax(p)]
        if others:
            self.say(tr("Saved with {count} problem(s) the launcher would refuse; the first: {why} (line {line}).",
                        count=len(others), why=printable(others[0]["message"]), line=others[0]["line"]), True)
        else:
            self.say("")
        self.saving = True
        set_enabled(self.save_button, False)
        loaded = self.loaded
        if replace:  # (the human said yes to a file that changed or was removed: written over what is there now)
            loaded = Loaded(loaded.text, None, loaded.mode, loaded.trusted)
        # A file trusted before is trusted again with the human's own edit (ProjectStore.write): no question for that
        # (detail kept); a file not trusted is saved untrusted, and "Review and trust…" asks.
        if loaded.trusted and not ask_first(self, "project-trust", tr("Keep the project file trusted?"),
                                            tr("Your edit is trusted for the next start of this project."), tr("Save"),
                                            detail={"kept": True}):
            self.saving = False
            set_enabled(self.save_button, True)
            return False
        store, newline, bom = self.store, self.newline, self.bom
        background(lambda: store.write(text, loaded, newline=newline, in_place=in_place, bom=bom), owner=self, work=True,
                   timeout=None if store.remote else 120, done=lambda saved, error: self.saved(saved, error, text))
        return True

    def saved(self, saved, error, text):
        self.saving = False
        if not isValid(self):
            return
        set_enabled(self.save_button, True)
        if error is not None:
            self.save_failed(error)
            return
        applog.log("INFO", "files", f"project editor: saved {printable(self.shown)}")
        self.loaded = Loaded(text, saved.identity, self.loaded.mode if self.loaded else 0, saved.trusted)
        self.editor.document().setModified(False)
        self.update_title()
        self.show_after(saved)
        if self.main is not None and hasattr(self.main, "project_file_saved"):
            self.main.project_file_saved(self.store.host, self.store.folder)

    def save_failed(self, error):
        title = tr("Not saved")
        if isinstance(error, files.Gone):
            if widgets.confirm(self, title, tr("{name} is no longer there: it was removed or moved since it was opened. "
                                              "Write it anew here?", name=printable(self.shown)), tr("Write anew")):
                self.save(replace=True)
            return
        if isinstance(error, files.Changed):
            if widgets.ask_first(self, "files-replace", title, tr(
                    "{name} changed on disk since it was opened - the agent writes this file too. Replace it with "
                    "your text?", name=printable(self.shown)), tr("Replace")):
                self.save(replace=True)
            return
        if isinstance(error, files.NoTemporary):
            if widgets.ask_first(self, "files-replace", title, tr(
                    "{name} cannot be replaced through a temporary file here: {why} Write it in place (not atomic)?",
                    name=printable(self.shown), why=printable_text(error)), tr("Write in place")):
                self.save(in_place=True)
            return
        self.say(tr("Not saved: {error}", error=printable_text(error)), True)

    # -- closing --

    def may_close(self):
        if getattr(self, "dropped", False):
            return True
        if self.saving:
            return widgets.ask_first(self, "editor-discard", tr("Still saving"), tr(
                "{name} is being saved right now. Close the window anyway?", name=printable(self.shown)), tr("Close"),
                reject=tr("Keep editing"))
        return not self.editor.document().isModified() or widgets.ask_first(
            self, "editor-discard", tr("Discard changes?"), tr("{name} has changes that are not saved. Close and discard "
                                                              "them?", name=printable(self.shown)), tr("Discard"),
            reject=tr("Keep editing"))

    def closeEvent(self, event):  # noqa: N802
        if self.may_close():
            self.closing = True
            self.editor.document().setModified(False)
            for key, window in list(_windows.items()):
                if window is self:
                    _windows.pop(key, None)
            store = self.store
            background(store.close, done=lambda *_: None, timeout=30)
            event.accept()
        else:
            event.ignore()

    @property
    def dirty(self):
        """Changes not saved (what FilesPage.may_quit and the window's quit ask about)."""
        return self.editor.document().isModified()

    @dirty.setter
    def dirty(self, value):
        self.editor.document().setModified(bool(value))

    def cancel(self):
        return self.reject()

    def reject(self):
        if self.may_close():
            self.editor.document().setModified(False)
            super().reject()

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() == Qt.Key.Key_Escape and self.editor.open():
            event.accept()
            return
        super().keyPressEvent(event)


# -- the ways in --

def start_place(instance):
    """(host, folder, name) of the project file of the start INSTANCE: the file its run read (its record's project_file),
    else .sandbox-ai.json in its workspace; folder None where it has none."""
    record = instance.record if isinstance(getattr(instance, "record", None), dict) else {}
    host = getattr(instance, "host", LOCAL) or LOCAL
    used = record.get("project_file") if isinstance(record.get("project_file"), dict) else {}
    path = used.get("path")
    if isinstance(path, str) and path.startswith("/") and posixpath.basename(path):
        return host, posixpath.dirname(path) or "/", posixpath.basename(path)
    folder = record.get("workspace") or getattr(instance, "project", "") or ""
    return host, folder if isinstance(folder, str) and folder.startswith("/") else None, NAME


def why_not(instance):
    """Why the project file of INSTANCE cannot be edited, or None."""
    if instance is None:
        return tr("Select a start first.")
    if str(getattr(instance, "key", "")).startswith("ended:"):
        return tr("It ended: its project folder is in the file manager.")
    if getattr(instance, "kind", None) == "unregistered":
        return tr("It has not registered with sandbox-ai (yet).")
    if start_place(instance)[1] is None:
        return tr("This start names no project folder.")
    return None


def agent_of(instance):
    record = instance.record if isinstance(getattr(instance, "record", None), dict) else {}
    agent = record.get("agent") or getattr(instance, "agent", None)
    return agent if isinstance(agent, str) and re.fullmatch(r"[a-z0-9]+", agent) else "claude"


def open_window(main, parent, sai, store, instance=None, agent="claude", shown=None):
    """The editor of STORE's file: the one open for it already, raised, or a new one."""
    key = (store.host, store.folder, store.name)
    window = _windows.get(key)
    if window is not None and isValid(window):
        window.show()
        window.raise_()
        window.activateWindow()
        store.close()
        return window
    window = ProjectEditor(parent, sai, store, instance, main, agent, shown)
    _windows[key] = window
    window.show()
    return window


def open_for_start(main, instance):
    """Edit the project file of the start INSTANCE (a Sessions row, a terminal tab), on its host."""
    why = why_not(instance)
    if why is not None:
        widgets.inform(main, tr("Edit project file"), why)
        return None
    host, folder, name = start_place(instance)
    store = ProjectStore(main.sai, host, folder, name=name)
    shown = folder + "/" + name if host == LOCAL else f"{host}: {folder}/{name}"
    return open_window(main, main, main.sai, store, instance, agent_of(instance), shown)


def open_for_folder(main, parent, sai, root, relative, host, folder, shown=None):
    """Edit the .sandbox-ai.json of the folder RELATIVE of ROOT (a pane of the file manager); HOST: the sandbox-ai host it
    belongs to ("local", a name, None for another system), FOLDER: that folder as the host names it."""
    store = ProjectStore(sai, host, folder, root=root, relative=relative)
    return open_window(main, parent, sai, store, None, "claude", shown or posixpath.join(folder, NAME))


def may_quit():
    """Whether the app may quit as far as the project file editors are concerned: each one with changes not saved is shown
    and asked about; one kept open ("Keep editing") keeps the whole app."""
    for window in [w for w in _windows.values() if isValid(w) and w.isVisible() and w.dirty]:
        window.raise_()
        window.activateWindow()
        if not window.may_close():
            return False
    return True


def drop_changes():
    """The app quits for good (everything was asked, or nobody is there to answer): the editors close without asking."""
    for window in [w for w in _windows.values() if isValid(w)]:
        window.dirty = False
        window.dropped = True
