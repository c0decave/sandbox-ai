"""Windows of long-running operations that can be minimized (user 2026-12-09: "alle Arten von Fenstern, die aufgehen,
z.B. fuer Kopieren und Verschieben ... irgendwo minimieren, aber auch wieder maximieren, durch z.B. Klicken auf ein
Icon").

The mark is on the shared base, not in each window: every dialog gets its [x] when it is first shown
(widgets.close_controls, from QDialog.showEvent); a dialog that is long-running - a class with MINIMIZABLE = True, or one
of the app's own in REGISTERED (the copy and move of a session, the state's duplicate, export and import, a bundle's
export and import) - gets a [-] beside it, shown while the operation runs (its `running` or `busy` flag). The [-] hides
the window into the indicator at the right of the main window's status bar: the operation keeps running (the window is
only hidden, its command reports to it as before - a caller that waits in exec() goes on, and its deleteLater() of
the window is held back until the window is closed), the indicator counts the windows and says for each whether it
still runs or has finished, and a click on it (or on its entry in the menu) shows the window again. A window closed
while minimized leaves the indicator."""
from __future__ import annotations

import weakref

from PySide6.QtCore import QObject, QTimer, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QDialog, QMenu, QMessageBox, QToolButton

from .files import printable
from .i18n import N_, tr
from .widgets import safe_tooltip

# "module.Class" of the app's dialogs that run an operation of their own for a long time; subclasses count too.
REGISTERED = frozenset({
    "session_transfer.SessionTransferDialog",
    "session_state_dialogs.StateDialog",
    "bundle_dialogs.ExportDialog",
    "bundle_dialogs.ImportDialog",
})
MINIMIZE_KEY = "Ctrl+M"
POLL_MS = 600  # how often the windows' state is looked at (a flag a window sets itself: nothing signals it)
STATE_WORDS = {"running": N_("running"), "finished": N_("finished")}


def long_running_class(cls):
    """Whether dialogs of CLS run an operation of their own for a long time (MINIMIZABLE, or registered)."""
    if getattr(cls, "MINIMIZABLE", False):
        return True
    return any(f"{base.__module__.rsplit('.', 1)[-1]}.{base.__name__}" in REGISTERED for base in cls.__mro__)


def takes_minimize(dialog):
    """Whether DIALOG gets a minimize button: a dialog (no message box) of a long-running class."""
    return isinstance(dialog, QDialog) and not isinstance(dialog, QMessageBox) and long_running_class(type(dialog))


def running_now(dialog):
    """Whether the operation of DIALOG still runs: its minimized_state() when it has one, else its running / busy flag
    (a window without either counts as running while it is open)."""
    state = getattr(dialog, "minimized_state", None)
    if callable(state):
        return state() == "running"
    for name in ("running", "busy"):
        if hasattr(dialog, name):
            return bool(getattr(dialog, name))
    return True


def running_of(name, parent):
    """The window of the class called NAME, a child of PARENT, that is minimized while its operation still runs (None
    when there is none): it counts as open - a second one of its kind is not made beside it (exec_nonblocking)."""
    for dialog in list(windows().minimized):
        try:
            if windows().alive(dialog) and type(dialog).__name__ == name and dialog.parentWidget() is parent \
                    and running_now(dialog):
                return dialog
        except RuntimeError:  # deleted meanwhile
            continue
    return None


class Windows(QObject):
    """The long-running windows seen and the minimized ones among them. changed: the minimized list or a state in it
    changed (the indicator reads rows()); ended(title): a minimized window's operation ended."""
    changed = Signal()
    ended = Signal(str)

    def __init__(self):
        super().__init__()
        self.watched = []  # weakrefs of the windows with a minimize button
        self.minimized = []  # the windows hidden into the indicator, in the order they were minimized
        self.last = {}  # id(window): its last state seen
        self.shadowed = set()  # id(window) whose deleteLater() is held back until it is closed
        self.releasing = set()  # id(window) whose finished signal is only the release of its caller (minimize)
        self.timer = QTimer(self)
        self.timer.setInterval(POLL_MS)
        self.timer.timeout.connect(self.poll)

    # -- the button --

    def attach(self, dialog):
        """DIALOG (just shown, long-running) gets its [-] beside the [x]; it follows the window's size and state."""
        corner = self.corner(dialog)
        if corner is None:
            corner = QToolButton(dialog)
            corner.setObjectName("minimizeCorner")
            corner.setText("–")
            corner.setAutoRaise(True)
            hint = corner.sizeHint()
            side = max(hint.width(), hint.height(), 22)
            corner.setFixedSize(side, side)
            corner.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            corner.setToolTip(safe_tooltip(tr("Minimize: the window goes to the status bar and the operation keeps "
                                              "running; click the indicator there to open it again") + f" ({MINIMIZE_KEY})"))
            corner.setAccessibleName(tr("Minimize"))
            corner.clicked.connect(lambda _=False, d=dialog: self.minimize(d))
            # (the keyboard's way: the button takes no focus, as the [x] takes none; Cmd+M on macOS, the key of it)
            shortcut = QShortcut(QKeySequence(MINIMIZE_KEY), dialog)
            shortcut.activated.connect(lambda d=dialog: self.minimize_if_running(d))
            self.watched.append(weakref.ref(dialog))
        self.refresh(dialog)
        self.place(dialog)
        if not self.timer.isActive():
            self.timer.start()

    @staticmethod
    def corner(dialog):
        return dialog.findChild(QToolButton, "minimizeCorner", Qt.FindChildOption.FindDirectChildrenOnly)

    def place(self, dialog):
        """The [-] left of the [x]."""
        from .widgets import CLOSE_MARGIN, CloseCorner
        corner, close = self.corner(dialog), dialog.findChild(CloseCorner, "closeCorner",
                                                              Qt.FindChildOption.FindDirectChildrenOnly)
        if corner is None:
            return
        right = close.x() if close is not None else dialog.width() - CLOSE_MARGIN
        corner.move(right - corner.width() - CLOSE_MARGIN, close.y() if close is not None else CLOSE_MARGIN)
        corner.raise_()

    def refresh(self, dialog):
        """The [-] is there while the operation runs."""
        corner = self.corner(dialog)
        if corner is not None:
            corner.setVisible(running_now(dialog))

    # -- minimize and restore --

    def minimize_if_running(self, dialog):
        """The key: minimize DIALOG while its [-] is there (its operation runs)."""
        try:
            corner = self.corner(dialog)
            if corner is not None and corner.isVisible():
                self.minimize(dialog)
        except RuntimeError:  # deleted meanwhile
            pass

    def minimize(self, dialog):
        """Hide DIALOG into the indicator. It stays alive: an exec() the caller waits in returns and the caller's
        deleteLater() is held back (shadowed) until the window is closed."""
        if dialog in self.minimized:
            return
        self.minimized.append(dialog)
        self.last[id(dialog)] = "running" if running_now(dialog) else "finished"
        if id(dialog) not in self.shadowed:
            self.shadowed.add(id(dialog))
            dialog.deleteLater = lambda: None  # (an instance's own: the caller's call finds this one)
            dialog.finished.connect(lambda *_, d=dialog: self.closed(d))
            dialog.destroyed.connect(lambda *_, key=id(dialog): self.vanished(key))
        dialog.hide()
        # The caller that waits for the window (exec(): the app's own waits in an event loop of its own, the page
        # veiled until the window ends) goes on: the window ends for it, not for the operation.
        self.releasing.add(id(dialog))
        try:
            dialog.finished.emit(int(QDialog.DialogCode.Rejected))
        finally:
            self.releasing.discard(id(dialog))
        self.changed.emit()

    def restore(self, dialog):
        """Show DIALOG again (not modal: the rest of the app stays usable) and take it out of the indicator."""
        if dialog in self.minimized:
            self.minimized.remove(dialog)
        try:
            dialog.setWindowModality(Qt.WindowModality.NonModal)
            dialog.show()
            dialog.raise_()
            dialog.activateWindow()
        except RuntimeError:  # deleted meanwhile
            pass
        self.changed.emit()

    def closed(self, dialog):
        """DIALOG was closed (accepted, rejected): it leaves the indicator and goes for good, as its caller wanted."""
        if id(dialog) in self.releasing:
            return
        if dialog in self.minimized:
            self.minimized.remove(dialog)
        self.last.pop(id(dialog), None)
        if id(dialog) in self.shadowed:
            self.shadowed.discard(id(dialog))
            try:
                del dialog.deleteLater  # (the method of the class again)
                dialog.deleteLater()
            except (AttributeError, RuntimeError):
                pass
        self.changed.emit()

    def vanished(self, key):
        self.shadowed.discard(key)
        self.last.pop(key, None)
        self.minimized[:] = [d for d in self.minimized if id(d) != key and self.alive(d)]
        try:
            self.changed.emit()
        except RuntimeError:  # the app ends
            pass

    @staticmethod
    def alive(dialog):
        try:
            from shiboken6 import isValid
            return isValid(dialog)
        except ImportError:  # pragma: no cover
            return True

    # -- state --

    def rows(self):
        """[(window, title, state)] of the minimized windows, state "running" or "finished"."""
        return [(d, printable(d.windowTitle()), "running" if running_now(d) else "finished")
                for d in self.minimized if self.alive(d)]

    def poll(self):
        """The windows' buttons and states, looked at again: a minimized window whose operation ended is told once."""
        live = []
        for ref in self.watched:
            dialog = ref()
            if dialog is not None and self.alive(dialog):
                live.append(ref)
                try:
                    self.refresh(dialog)
                except RuntimeError:
                    pass
        self.watched[:] = live
        changed = False
        for dialog, title, state in self.rows():
            if self.last.get(id(dialog)) != state:
                if state == "finished" and self.last.get(id(dialog)) == "running":
                    self.ended.emit(title)
                self.last[id(dialog)] = state
                changed = True
        if changed:
            self.changed.emit()
        if not self.watched and not self.minimized:
            self.timer.stop()

    def forget_all(self):
        """Nothing minimized and nothing watched (tests; the app's end)."""
        self.minimized.clear()
        self.watched.clear()
        self.last.clear()
        self.timer.stop()
        self.changed.emit()


_windows = []


def windows():
    if not _windows:
        _windows.append(Windows())
    return _windows[0]


class Indicator(QToolButton):
    """In the main window's status bar: how many windows are minimized (and whether one still runs); a click shows the
    window when there is one, else the menu of them; hidden while none is minimized."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("minimized_indicator")
        self.setAutoRaise(True)
        self.setAccessibleName(tr("Minimized windows"))
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.setMenu(QMenu(self))
        self.setPopupMode(QToolButton.ToolButtonPopupMode.DelayedPopup)
        self.clicked.connect(self.opened)
        windows().changed.connect(self.update_rows)
        self.update_rows()

    def opened(self, _checked=False):
        rows = windows().rows()
        if len(rows) == 1:
            windows().restore(rows[0][0])
        elif rows:
            self.showMenu()

    def update_rows(self):
        rows = windows().rows()
        menu = self.menu()
        menu.clear()
        for dialog, title, state in rows:
            action = menu.addAction(f"{title}: {tr(STATE_WORDS[state])}")
            action.triggered.connect(lambda _=False, d=dialog: windows().restore(d))
        running = any(state == "running" for _d, _t, state in rows)
        self.setProperty("state", "running" if running else "finished")
        self.setText(tr("Minimized: {count}", count=len(rows)) + ("" if running else " ✓"))
        self.setToolTip(safe_tooltip(tr("Windows hidden here: {names}. Click to open it again; the operation runs on "
                                        "while it is hidden.",
                                        names="; ".join(f"{title} ({tr(STATE_WORDS[state])})"
                                                        for _d, title, state in rows))))
        self.setHidden(not rows)
        self.style().unpolish(self)
        self.style().polish(self)
