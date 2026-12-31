"""Copy, paste and links in the terminal tabs: the page's second QWebChannel object ("helper") and the bar a tab
asks its questions in.

The page never touches the clipboard itself (JavascriptCanAccessClipboard stays off): it hands the selection to
copy() and asks paste() for text, and Qt's clipboard (QGuiApplication.clipboard()) is read and written here. A paste
is checked first (terminal_text.check_paste): control characters - an escape sequence among them - are always asked
about, several lines when a line break would act as Enter (no bracketed paste) unless Settings say not to ask. A
program's OSC 52 request only ever writes, and only after a yes by default (Settings: terminal_osc52); one to read the
clipboard is never answered. Links: links() finds them in the rows around the mouse (also a URL tmux or Claude Code's
interface drew over several rows), openLink() opens one - a sign-in page of an agent's provider in the app's login
browser (login_browser.py) or the system browser, as Settings say.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time

from PySide6.QtCore import QEvent, QObject, QTimer, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QClipboard, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QToolButton

from . import terminal_text as T
from .backend import setting
from .i18n import tr
from .widgets import single_shot

PREVIEW = 160  # characters of a paste or an OSC 52 text shown in a question
PROGRAM_COPY_SECONDS = 300  # a program's last copy (OSC 52) is what Copy takes while nothing is marked, this long
LINKS_LIMIT = 64 << 10  # characters of rows one links() request may hand over


# What hides text or turns it around in a preview: bidi controls, zero-width characters (named: ⟨U+202E⟩) - as the web
# page's copy bar has them (app.js copyPreview).
HIDDEN_CHARS = frozenset([0x00ad, 0x061c, 0x180e, *range(0x200b, 0x2010), *range(0x202a, 0x202f),
                          *range(0x2060, 0x2065), *range(0x2066, 0x2070), 0xfeff, 0xfff9, 0xfffa, 0xfffb])


def preview(text, limit=PREVIEW):
    """TEXT for a question: control characters visible (ESC as ␛ ...), line breaks as ⏎, bidi and zero-width
    characters named, cut at LIMIT."""
    shown = []
    for char in str(text)[:limit]:
        if ord(char) in HIDDEN_CHARS:
            shown.append(f"⟨U+{ord(char):04X}⟩")
            continue
        if char in "\r\n":
            shown.append("⏎")
        elif char == "\t":
            shown.append("⇥")
        elif char == "\x1b":
            shown.append("␛")
        elif ord(char) < 0x20:
            shown.append(chr(0x2400 + ord(char)))
        elif 0x7f <= ord(char) <= 0x9f:
            shown.append("�")
        else:
            shown.append(char)
    return "".join(shown) + ("…" if len(str(text)) > limit else "")


URL_QUERY = re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s?#]+)[?#]\S*", re.I)


def for_log(text):
    """A bar's TEXT for the log: redacted, and every address without its query (a sign-in's code and state travel
    there)."""
    from . import applog
    return URL_QUERY.sub(r"\1?…", applog.redact(text))


class TerminalBar(QFrame):
    """A line above a terminal: a sentence and its buttons (a question), or a note that goes by itself. One at a
    time: a new one replaces the one shown (a question replaced counts as Cancel). Each into the log (LOGGED; a
    sign-in's bar is not: it shows the login's code)."""
    logged = True
    # Seconds after a question showed (and after any other key typed at it) that Return, Enter and Space do not choose:
    # a program of the sandbox raises its question when it likes, the bar takes the focus, and the Return the human
    # typed for the shell a moment before must not answer it (as a browser's delay on a download's or a permission's
    # default button). A click is never delayed; Esc dismisses at once.
    CONFIRM_DELAY = 0.6
    CONFIRM_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.confirm_delay, self.armed_at = self.CONFIRM_DELAY, 0.0
        self.setObjectName("terminalBar")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        # Never taller than its text needs (it had half a tab's height, 20 rows, beside a terminal that did not stretch)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(6, 2, 2, 2)
        self.label = QLabel()
        self.label.setTextFormat(Qt.TextFormat.PlainText)  # what a program printed is never HTML
        self.label.setWordWrap(True)
        self.label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.row.addWidget(self.label, 1)
        self.buttons, self.cancelled, self.full, self.compact = [], None, "", False
        self.close_button = QToolButton()
        self.close_button.setText("×")
        self.close_button.setToolTip(tr("Hide this message"))
        self.close_button.clicked.connect(self.dismiss)
        self.row.addWidget(self.close_button)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.dismiss)
        self.hide()

    def clear_buttons(self):
        for widget in self.buttons:
            self.row.removeWidget(widget)
            widget.deleteLater()
        self.buttons = []

    def ask(self, text, choices, cancelled=None, level="warn", compact=False):
        """TEXT with CHOICES ([(label, callback)]; the first is the default, focused: Return chooses it). CANCELLED():
        called when it goes without a choice (×, Esc, replaced). COMPACT: one line, a longer TEXT cut with … (all of it
        in the tooltip) - a question that comes often must not take the terminal's rows (it took 20 beside its
        buttons)."""
        self.finish()
        self.timer.stop()
        if self.logged:
            from . import applog
            applog.log({"error": "WARNING", "warn": "INFO"}.get(level, "INFO" if choices else "DEBUG"),
                       "terminal", f"bar: {for_log(text)[:600]}"
                       + (f" [{', '.join(str(label) for label, _ in choices)}]" if choices else ""))
        self.full, self.compact = str(text), compact
        self.label.setWordWrap(not compact)
        self.label.setSizePolicy(QSizePolicy.Policy.Ignored if compact else QSizePolicy.Policy.Preferred,
                                 QSizePolicy.Policy.Preferred)
        from .widgets import safe_tooltip  # (a program's text: shown, never read as markup)
        self.label.setToolTip(safe_tooltip(self.full) if compact else "")
        self.label.setText(self.full)
        self.setProperty("level", level)
        for index, (label, callback) in enumerate(choices):
            button = QPushButton(str(label))
            button.clicked.connect(lambda _=False, f=callback, chosen=label: self.chosen(f, chosen))
            button.installEventFilter(self)  # (keys: see eventFilter)
            if index == 0:
                button.setDefault(True)
            self.row.insertWidget(self.row.count() - 1, button)
            self.buttons.append(button)
        self.cancelled = cancelled
        self.armed_at = time.monotonic() + self.confirm_delay
        self.show()
        if self.buttons:
            self.buttons[0].setFocus()
            first = self.buttons[0]
            # (again once the event loop ran: the terminal's page can take the focus back as the bar shows; the bar
            # as its context - a tab closed meanwhile takes the call along: its button is gone)
            single_shot(0, self, lambda: first in self.buttons and first.isVisible() and first.setFocus())
        if compact:
            self.elide()

    def elide(self):
        """The compact question's TEXT cut to the label's width (one line; … where it is cut)."""
        if not self.compact:
            return
        width = max(self.label.width(), 40)
        line = " ".join(self.full.split())
        self.label.setText(self.label.fontMetrics().elidedText(line, Qt.TextElideMode.ElideRight, width))

    def resizeEvent(self, event):  # noqa: N802 - Qt's name
        super().resizeEvent(event)
        if self.compact:
            QTimer.singleShot(0, self.elide)  # (after the layout gave the label its width)

    def say(self, text, seconds=6, level="info"):
        """A note that goes after SECONDS (0: stays until closed)."""
        self.ask(text, [], level=level)
        if seconds:
            self.timer.start(int(seconds * 1000))

    def chosen(self, callback, label=None):
        if self.logged:
            from . import applog
            applog.log("INFO", "terminal", f"bar: chosen {label if label is not None else '?'}: "
                                           f"{for_log(self.label.text())[:200]}")
        self.cancelled = None
        self.hide_bar()
        callback()

    def finish(self):
        """The question shown goes unanswered: its CANCELLED is called."""
        cancelled, self.cancelled = self.cancelled, None
        self.clear_buttons()
        if cancelled is not None:
            cancelled()

    def dismiss(self):
        self.finish()
        self.hide_bar()

    def hide_bar(self):
        self.clear_buttons()
        self.full, self.compact = "", False
        self.label.setToolTip("")
        self.label.setText("")
        self.hide()

    def key_chooses(self, key):
        """Whether the key KEY just pressed at the bar may choose: Return, Enter and Space only once the question has
        been in view for confirm_delay seconds without another key typed at it (another key moves that on)."""
        now = time.monotonic()
        if key not in self.CONFIRM_KEYS:
            if key != Qt.Key.Key_Escape:
                self.armed_at = max(self.armed_at, now + self.confirm_delay)
            return False
        return now >= self.armed_at

    def eventFilter(self, watched, event):  # noqa: N802 - Qt's name
        """The question's buttons: a Return or Space that comes too early is swallowed, never a click."""
        if event.type() == QEvent.Type.KeyPress and watched in self.buttons:
            chooses = self.key_chooses(event.key())
            if event.key() in self.CONFIRM_KEYS and not chooses:
                return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event):  # noqa: N802 - Qt's name
        if event.key() == Qt.Key.Key_Escape:
            self.dismiss()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.buttons:
            if self.key_chooses(event.key()):
                self.buttons[0].click()  # (the focus on the label or the bar itself: Return is the default still)
            return
        self.key_chooses(event.key())
        super().keyPressEvent(event)

    def text(self):
        """The whole sentence shown (a compact one: not cut)."""
        return (self.full or self.label.text()) if not self.isHidden() else ""

    def choices(self):
        return [button.text() for button in self.buttons]

    def choose(self, label):
        """Click the button LABEL (tests, the guided tour)."""
        for button in self.buttons:
            if button.text() == label:
                button.click()
                return True
        return False


def clipboard():
    return QGuiApplication.clipboard()


def put(text, selection=False):
    """TEXT on the clipboard (SELECTION: the primary selection of X11 and Wayland, where there is one): whether it
    holds it afterwards (widgets.copy_to_clipboard)."""
    from .widgets import copy_to_clipboard
    return copy_to_clipboard(text, selection)


def system_browser(url):
    return QDesktopServices.openUrl(QUrl(url))


class TerminalHelper(QObject):
    """The page's "helper": the clipboard, links and OSC 52 for one terminal tab (VIEW, a terminal.TerminalView)."""
    pasteText = Signal(str)  # noqa: N815 - the page's name for it: text for xterm.js's paste() (bracketed if asked)

    def __init__(self, view, parent=None):
        super().__init__(parent)
        self.view = view
        self.osc52_allowed = False  # "Always for this tab" was chosen
        self.osc52_pending = None
        self.program_copied = None  # (text, when): the program's last copy (OSC 52), for Copy with nothing marked

    # -- copying --

    def selection_text(self, payload):
        try:
            data = json.loads(payload)
        except (ValueError, RecursionError):
            return ""
        if not isinstance(data, dict):
            return ""
        if isinstance(data.get("segments"), list):
            segments = [s for s in data["segments"] if isinstance(s, dict)][:20000]
            return T.joined_selection(segments, int(data.get("cols") or 0))
        return str(data.get("text") or "")

    @Slot(str)
    def copy(self, payload):
        """Ctrl+Shift+C, Cmd+C, Ctrl+Insert or Copy in the menu: the selection, onto the clipboard."""
        text = self.selection_text(payload)
        if not text:
            return
        self.say_copied(text, put(text))
        put(text, selection=True)

    def say_copied(self, text, taken):
        from .widgets import not_copied
        self.view.status(tr("Copied {count} characters", count=len(text)) if taken else not_copied())

    @Slot(str)
    def selected(self, payload):
        """The selection changed: the primary selection gets it (Linux), and the clipboard too when Settings say
        to copy what is selected."""
        text = self.selection_text(payload)
        if not text:
            return
        put(text, selection=True)
        if setting("copy_on_select"):
            put(text)

    def copy_text(self, text):
        self.say_copied(text, put(text))
        put(text, selection=True)

    def program_copy(self):
        """The text the program copied last (OSC 52), while it is recent (PROGRAM_COPY_SECONDS) and the human sees what
        it is - its question in view, with its preview (or this tab's program may copy: Always, Settings' allow) -;
        else None: never one the human chose Ignore for, nor one whose question is gone (0.2.90 review)."""
        policy = setting("terminal_osc52")
        if self.program_copied is None or policy == "off":
            return None
        text, when = self.program_copied
        if time.monotonic() - when >= PROGRAM_COPY_SECONDS:
            return None
        return text if policy == "allow" or self.osc52_allowed or self.asking_copy(text) else None

    def asking_copy(self, text):
        """Whether the bar asks about the program's copy TEXT now (its preview in view)."""
        return bool(self.view.bar.choices()) and self.view.bar.text().endswith(f"“{preview(text)}”")

    @Slot(result=bool)
    def copyProgram(self):  # noqa: N802 - the page's name
        """Copy (the menu, Ctrl+Shift+C) with nothing marked here: what the program copied last, its question answered
        with it. False when there is none."""
        text = self.program_copy()
        if text is None:
            return False
        if self.asking_copy(text):
            self.view.bar.dismiss()  # (its own question: answered by this)
        self.copy_text(text)
        return True

    def ignore_copy(self):
        """Ignore of a program's copy: Copy with nothing marked never takes it afterwards."""
        self.program_copied = None

    # -- pasting --

    @Slot(str, bool)
    def paste(self, source, bracketed):
        """The page wants to paste (Ctrl+Shift+V, Cmd+V, Shift+Insert, a middle click, the menu): SOURCE "clipboard"
        or "selection"; BRACKETED: the program asked for bracketed paste (then a line break is no Enter)."""
        board = clipboard()
        if source == "selection":
            if not board.supportsSelection():
                return
            text = board.text(QClipboard.Mode.Selection)
        else:
            text = board.text(QClipboard.Mode.Clipboard)
        if text:
            self.offer(text, bool(bracketed))

    def offer(self, text, bracketed):
        """Paste TEXT, after a question when check_paste finds something to ask about."""
        check = T.check_paste(text, bracketed)
        if check.too_large:
            self.view.bar.say(tr("Not pasted: the text is larger than {limit} characters.", limit=T.PASTE_LIMIT),
                              level="warn")
            return
        if not check.controls and (not check.runs or not setting("paste_warn")):
            self.send(text)
            return
        lines = [tr("Paste into the terminal: “{text}”", text=preview(text))]
        if check.controls:
            lines.append(tr("It holds control characters ({names}): an escape sequence could make the program do "
                            "something other than what you see.", names=", ".join(check.controls)))
        if check.runs:
            lines.append(tr("It has {count} lines, and the program has not asked for bracketed paste: each line "
                            "break acts as Enter, a shell runs each line at once.", count=check.lines))
        clean = T.without_controls(text)
        choices = []
        if check.controls:
            choices.append((tr("Paste without them"), lambda: self.send(clean)))
            if check.runs:
                choices.append((tr("As one line, without them"), lambda: self.send(T.one_line(clean))))
        else:
            choices.append((tr("Paste"), lambda: self.send(text)))
            choices.append((tr("Paste as one line"), lambda: self.send(T.one_line(text))))
        choices.append((tr("Cancel"), lambda: None))
        self.view.bar.ask(" ".join(lines), choices)

    def send(self, text):
        if text:
            self.pasteText.emit(text)
            self.view.focus_terminal()

    # -- links --

    @Slot(str, result=str)
    def links(self, payload):
        """The links in the rows the page hands over ({"first", "cols", "rows", "wrapped", "target"}) that reach
        row TARGET: [{"url", "start": [row, column], "end": [row, column]}] as JSON."""
        if len(payload) > LINKS_LIMIT:
            return "[]"
        try:
            data = json.loads(payload)
            rows = [str(r) for r in data["rows"]][:200]
            wrapped = [bool(w) for w in data.get("wrapped", [])][:200]
            cols, first, target = int(data["cols"]), int(data["first"]), int(data["target"])
        except (ValueError, KeyError, TypeError, RecursionError):
            return "[]"
        found = T.links_in_rows(rows, wrapped, max(1, min(cols, 1000)), first=first, touching=target)
        return json.dumps([{"url": link.url, "start": list(link.start), "end": list(link.end)} for link in found])

    @Slot(str)
    def openLink(self, url):  # noqa: N802 - the page's name
        """A Ctrl+click (Cmd+click) on a link."""
        self.view.open_link(url)

    # -- OSC 52 --

    @Slot(str)
    def osc52(self, payload):
        """A program asks to set (or read) the clipboard with OSC 52: a read is never answered; a write is done
        after a yes (Settings: ask, the default), at once (allow, said in the status bar) or never (off)."""
        from . import applog
        request = T.parse_osc52(payload)
        policy = setting("terminal_osc52")
        if request.kind == "read":
            applog.log("WARNING", "terminal", f"{self.view.title()}: a program asked to read the clipboard (OSC 52); "
                                              "not answered")
            return
        if request.kind != "set" or not request.text or policy == "off":
            return
        text = request.text
        self.program_copied = (text, time.monotonic())
        if policy == "allow" or self.osc52_allowed:
            self.copy_text(text)
            self.view.status(tr("The program in {tab} copied {count} characters to the clipboard",
                                tab=self.view.title(), count=len(text)))
            return

        def always():
            self.osc52_allowed = True
            self.copy_text(text)
        self.view.bar.ask(tr("The program in this tab wants to put {count} characters on the clipboard: “{text}”",
                             count=len(text), text=preview(text)),
                          [(tr("Copy to the clipboard"), lambda: self.copy_text(text)),
                           (tr("Always for this tab"), always), (tr("Ignore"), self.ignore_copy)], level="info",
                          compact=True)


def shortcut_names(platform=None):
    """The copy and paste keys, as the context menu shows them."""
    platform = sys.platform if platform is None else platform
    if platform == "darwin":
        return "⌘C", "⌘V"
    return "Ctrl+Shift+C", "Ctrl+Shift+V"


def offer_webengine(parent, what):
    """QtWebEngine is missing and WHAT (a sentence: what needs it) was asked for: asked once, then installed by the
    Terminals page (its own Install QtWebEngine, shown while it runs; done, its "Restart the app") - no box that only
    names the command or the page (dead-end audit r2, A13, A14). True when the install was started."""
    from . import terminal, widgets
    if not terminal.MISSING or os.environ.get("SANDBOX_AI_APP_NO_WEBENGINE"):
        return False
    window = parent.window() if parent is not None and callable(getattr(parent, "window", None)) else parent
    if not callable(getattr(window, "show_page", None)) or not callable(getattr(window, "built", None)):
        return False
    if not widgets.confirm(parent, tr("Install QtWebEngine"), what + " " + tr(
            "Install QtWebEngine into the app's Python now? The app is restarted afterwards."),
            tr("Install QtWebEngine")):
        return False
    window.show_page("terminals")
    page = window.built("terminals")
    if page is None or not callable(getattr(page, "install_webengine", None)):
        return False
    page.install_webengine()
    return True
