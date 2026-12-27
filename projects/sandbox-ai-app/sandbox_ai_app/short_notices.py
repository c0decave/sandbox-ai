"""Short notices ("toasts"): what only says that something is done or how it is ("Written and trusted: …",
"Forgotten.", "Nothing to remove.") shows for a moment near the bottom of the window and goes by itself - no box,
no OK to click.

A notice is a small frame inside the window (never a window of its own: it takes no focus when it appears, the
window stays active, the keyboard stays where it was). It stays VISIBLE_MS (a longer text a little longer,
LONGEST_MS at most), then fades out over FADE_MS; while the pointer is over it, or the focus is in it, it stays (and
goes HOVER_MS after the pointer left); a click that marks nothing takes it away. Its text says at a glance what it
is about (rich_notice.py: addresses, decisions, states, commands in their colours) and can be marked with the mouse
and copied: Ctrl+C (the whole text when nothing is marked), its right click's Copy and Copy all; after Esc, or when it
goes, the keyboard is back where it was. Several stack upwards from the bottom, MAX_SHOWN at a time (the oldest goes
first). Screen readers get it as an alert (its title as the accessible name, its text as the description, plain).

Every notice is also written to the app's log (INFO, component "notice": app.log and the log window) and to the
status bar of the main window - also with the setting short_notices off ("Show short notices (toasts)"), which
shows none at all.

What needs reading (an error, a warning with a decision, a question) stays a dialog (widgets.inform, warn, confirm) -
but for an error the user asked to see in passing (an answer on the Approvals page that sandbox-ai refused: "no box
with OK"): short_notice(..., error=True), framed in the theme's error colour, at least ERROR_MS and longer for a
longer text (ERROR_LONGEST_MS at most), logged at ERROR; its page keeps the text in its note line to read again.
"""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPropertyAnimation, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QFrame, QGraphicsOpacityEffect, QMainWindow, QVBoxLayout, QWidget

from . import applog, theme
from .notifications import NoticeText
from .files import printable_text
from .widgets import safe_tooltip

SETTING = "short_notices"
VISIBLE_MS = 1000  # a short text
FREE_CHARS = 60  # characters read within VISIBLE_MS
PER_CHAR_MS = 25  # each character beyond those
LONGEST_MS = 4000
FADE_MS = 300
HOVER_MS = 1000  # after the pointer left it
MAX_SHOWN = 3
TEXT_LIMIT = 600  # characters shown (the log gets all of it)
WIDTH = 520  # at most, in pixels (less in a narrow window)
MARGIN = 16  # from the window's edges and between notices
STATUS_MS = 8000  # the status bar keeps it that long
ERROR_MS = 1500  # an error notice stays at least that long (the user: "about a second"; a little more to read it)
ERROR_PER_CHAR_MS = 45  # and that much longer per character of its text
ERROR_LONGEST_MS = 9000

_enabled = [True]
SHOWN = []  # tests: (title, text) of every notice shown


def set_enabled(on):
    """The setting short_notices: off, nothing is shown (the log and the status bar still get every notice)."""
    _enabled[0] = bool(on)


def enabled():
    return _enabled[0]


def lifetime(text, error=False):
    """How long (ms) TEXT stays before it fades: VISIBLE_MS, a little longer for a longer text, LONGEST_MS at most; an
    ERROR at least ERROR_MS, longer by its length (ERROR_LONGEST_MS at most), so a long one can be read."""
    if error:
        return min(ERROR_LONGEST_MS, max(ERROR_MS, VISIBLE_MS + len(str(text)) * ERROR_PER_CHAR_MS))
    return min(LONGEST_MS, VISIBLE_MS + max(0, len(str(text)) - FREE_CHARS) * PER_CHAR_MS)


def _alive(widget):
    try:
        return widget is not None and widget.objectName() is not None
    except RuntimeError:  # deleted
        return False


def _main_window():
    windows = [w for w in QApplication.topLevelWidgets() if isinstance(w, QMainWindow) and _alive(w)]
    return next((w for w in windows if w.isVisible()), windows[0] if windows else None)


def target_window(parent):
    """The window a notice for PARENT shows in: PARENT's window; when that is hidden, the active window or the
    main window (a dialog closed meanwhile)."""
    window = None
    if isinstance(parent, QWidget) and _alive(parent):
        window = parent.window()
    if window is None or not window.isVisible():
        for other in (QApplication.activeWindow(), _main_window()):
            if _alive(other) and other.isVisible():
                return other
    return window


def one_line(title, text):
    text = " ".join(str(text).split())
    return f"{title}: {text}" if title else text


def _status(window, title, text):
    main = window if isinstance(window, QMainWindow) else _main_window()
    if main is None:
        return
    try:
        main.statusBar().showMessage(one_line(title, text)[:300], STATUS_MS)
    except RuntimeError:
        pass


def fix_said(parent, text):
    """Whether TEXT names something the app fixes from where it is said: a too-old sandbox-ai (backend.too_old_said)
    or a host's SSH failure (ssh_offer.problem_of)."""
    try:
        from . import backend, said_fix, ssh_offer
        return bool(text) and (backend.too_old_said(text) is not None or ssh_offer.problem_of(text) is not None
                               or said_fix.carries(text))
    except Exception as _exc:  # noqa: BLE001 - said as a notice then
        applog.swallowed("notice", "fix_said: said as a notice", _exc)
        return False


def short_notice(parent, title_text, text, details=None, modal=None, warning=False, error=False):
    """Say TEXT (TITLE_TEXT: what it is about) briefly in PARENT's window; it goes by itself. Takes what inform()
    takes (MODAL means nothing here: a notice never waits). ERROR: what failed, in the error colour, a little longer
    (lifetime). Returns the Notice shown, or None (setting off, or no window)."""
    title_text, text = str(title_text or ""), printable_text(str(text or "")).strip()
    if fix_said(parent, text):
        # (a notice goes by itself and holds no button: one that says a sandbox-ai is too old, or a host's SSH
        # failure with a fix from here, is the warning with that fix instead - "Update sandbox-ai on HOST" beside OK,
        # the SSH fix's question; audit r3 A9: "… Update it on the page Hosts." in a toast)
        from . import widgets
        widgets.warn(parent if _alive(parent) else None, title_text, text, details=details, modal=False)
        return None
    applog.log("ERROR" if error else "WARNING" if warning else "INFO", "notice",
               (f"{title_text}: {text}" if title_text else text)  # (its lines kept: a list of what was removed)
               + (f"\n{printable_text(details)}" if details else ""))
    window = target_window(parent)
    _status(window, title_text, text)
    if not text or not enabled() or window is None:
        return None
    SHOWN.append((title_text, text))
    return Stack.of(window).add(title_text, text, error=error)


class NoticeLabel(NoticeText):
    """A notice's text (notifications.NoticeText: rich text that wraps, marked and copied), centred; the keyboard
    only after a click into it (a notice never takes it when it appears)."""

    def __init__(self, notice, text):
        super().__init__("short_notice_text", centered=True, focus=Qt.FocusPolicy.ClickFocus)
        self.notice = notice
        self.pressed_at = None
        self.copy_all.connect(notice.copy_all)
        self.set_message(text, TEXT_LIMIT)

    def mousePressEvent(self, event):  # noqa: N802
        self.pressed_at = event.position()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        super().mouseReleaseEvent(event)
        start, self.pressed_at = self.pressed_at, None
        moved = start is not None and (event.position() - start).manhattanLength() > 4
        if event.button() == Qt.MouseButton.LeftButton and start is not None and not moved \
                and not self.hasSelectedText():
            self.notice.dismiss_soon()  # a click that marked nothing: as on the notice's edge (not a double click)

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        self.notice.dismiss_timer.stop()  # a double click marks a word
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.notice.dismiss()
            event.accept()
            return
        super().keyPressEvent(event)


class Notice(QFrame):
    """One notice inside WINDOW: the text, the theme's colours, a fade at its end; never focused when it appears."""

    def __init__(self, window, title, text, stack, error=False):
        super().__init__(window)
        self.setObjectName("short_notice")
        self.stack, self.title, self.text = stack, title, text
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        self.label = NoticeLabel(self, text)
        layout.addWidget(self.label)
        self.setAccessibleName(title or text)
        self.setAccessibleDescription(text)
        if title:
            self.setToolTip(safe_tooltip(title))  # (a title may name a start or a path)
        colors = theme.data()["colors"]
        self.error = bool(error)
        self.background = QColor(colors["base"])
        self.border = QColor(theme.color("bad") if error else colors["accent"])
        self.label.setStyleSheet(f"QTextEdit {{ color: {colors['text']}; background: transparent; border: none;"
                                 " padding: 0; margin: 0; }")
        self.opacity = QGraphicsOpacityEffect(self)
        self.opacity.setOpacity(1.0)
        self.setGraphicsEffect(self.opacity)
        self.fade = QPropertyAnimation(self.opacity, b"opacity", self)
        self.fade.setDuration(FADE_MS)
        self.fade.setStartValue(1.0)
        self.fade.setEndValue(0.0)
        self.fade.setEasingCurve(QEasingCurve.Type.InQuad)
        self.fade.finished.connect(self.dismiss)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.expire)
        self.dismiss_timer = QTimer(self)
        self.dismiss_timer.setSingleShot(True)
        self.dismiss_timer.timeout.connect(self.dismiss)
        self.ms = lifetime(text, error=self.error)
        self.gone, self.menu_open, self.previous_focus = False, False, None
        QApplication.instance().focusChanged.connect(self.focus_moved)

    def start(self):
        self.show()
        self.raise_()
        self.timer.start(self.ms)
        self.announce()

    def announce(self):
        """Screen readers: an alert with the notice's text."""
        try:
            from PySide6.QtGui import QAccessible, QAccessibleEvent
            QAccessible.updateAccessibility(QAccessibleEvent(self, QAccessible.Event.Alert))
        except Exception:  # noqa: BLE001 - no accessibility bridge: the log and the status bar have it
            pass

    def plain(self):
        return self.label.plain()

    def keeps(self):
        """Not faded now: the pointer is over it, the focus is in its text (marking, copying) or its menu is open."""
        return self.underMouse() or self.label.hasFocus() or self.menu_open

    def expire(self):
        if self.keeps():
            self.timer.start(HOVER_MS)
            return
        self.fade.start()

    def focus_moved(self, old, new):
        if new is self.label and old is not None and old is not self.label:
            self.previous_focus = old  # (given back when the notice goes)

    def copy_all(self):
        QGuiApplication.clipboard().setText(self.plain())

    def contextMenuEvent(self, event):  # noqa: N802
        """Copy (what is marked) and Copy all; the notice stays while its menu is open."""
        from PySide6.QtWidgets import QMenu

        from .i18n import tr
        self.timer.stop()
        self.fade.stop()
        self.opacity.setOpacity(1.0)
        menu = QMenu(self)
        selected = self.label.selectedText()
        copy = menu.addAction(tr("Copy"), lambda: QGuiApplication.clipboard().setText(selected))
        copy.setEnabled(bool(selected))
        menu.addAction(tr("Copy all"), self.copy_all)
        self.menu_open = True
        menu.exec(event.globalPos())
        import shiboken6
        if not shiboken6.isValid(self):
            return
        self.menu_open = False
        menu.deleteLater()
        if not self.gone:
            self.timer.start(HOVER_MS)

    def paintEvent(self, _event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(self.rect().adjusted(1, 1, -1, -1), 7, 7)
        painter.fillPath(path, self.background)
        painter.setPen(QPen(self.border, 1.2))
        painter.drawPath(path)

    def enterEvent(self, event):  # noqa: N802 - the pointer over it: it stays
        self.timer.stop()
        self.fade.stop()
        self.opacity.setOpacity(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        if not self.gone:
            self.timer.start(HOVER_MS)
        super().leaveEvent(event)

    def mousePressEvent(self, event):  # noqa: N802 - a click on its edge takes it away
        self.dismiss()
        event.accept()

    def dismiss_soon(self):
        """A click into its text that marked nothing: it goes, unless that click was the first of a double click."""
        self.dismiss_timer.start(QApplication.doubleClickInterval())

    def dismiss(self):
        if self.gone:
            return
        self.gone = True
        self.timer.stop()
        self.fade.stop()
        self.dismiss_timer.stop()
        try:
            QApplication.instance().focusChanged.disconnect(self.focus_moved)
        except (RuntimeError, TypeError):
            pass
        had_focus, previous = self.label.hasFocus(), self.previous_focus
        self.hide()
        if had_focus and _alive(previous) and previous.isVisible():
            previous.setFocus(Qt.FocusReason.OtherFocusReason)  # the keyboard back where it was
        self.stack.remove(self)
        self.deleteLater()


class Stack(QObject):
    """The notices of one window, stacked upwards from its bottom (above its status bar); laid out again when the
    window's size changes."""

    def __init__(self, window):
        super().__init__(window)
        self.setObjectName("short_notices")
        self.window = window
        self.notices = []
        window.installEventFilter(self)

    @classmethod
    def of(cls, window):
        found = window.findChild(Stack, "short_notices", Qt.FindChildOption.FindDirectChildrenOnly)
        return found if found is not None else cls(window)

    def add(self, title, text, error=False):
        while len(self.notices) >= MAX_SHOWN:
            self.notices[0].dismiss()
        notice = Notice(self.window, title, text, self, error=error)
        self.notices.append(notice)
        self.layout()
        notice.start()
        return notice

    def remove(self, notice):
        if notice in self.notices:
            self.notices.remove(notice)
            self.layout()

    def bottom(self):
        """Where the lowest notice ends: above the window's status bar, if it shows one."""
        bottom = self.window.height() - MARGIN
        if isinstance(self.window, QMainWindow):
            bar = self.window.statusBar() if self.window.statusBar().isVisible() else None
            if bar is not None:
                bottom = min(bottom, bar.geometry().top() - MARGIN // 2)
        return bottom

    def layout(self):
        if not _alive(self.window):
            return
        room = max(120, min(WIDTH, self.window.width() - 2 * MARGIN))
        bottom = self.bottom()
        for notice in reversed(self.notices):  # the newest lowest
            margins = notice.layout().contentsMargins()
            inner = room - margins.left() - margins.right()
            wanted = min(inner, notice.label.ideal_width() + 4)
            width = wanted + margins.left() + margins.right()
            # Every wrapped line shown, no more: the height of its text at that width (a rich text label's size hint
            # guesses a narrower width, and the notice was twice as high as its text)
            height = max(notice.label.heightForWidth(wanted), notice.label.fontMetrics().height()) \
                + margins.top() + margins.bottom()
            notice.setGeometry((self.window.width() - width) // 2, bottom - height, width, height)
            notice.raise_()
            bottom -= height + MARGIN // 2

    def eventFilter(self, watched, event):  # noqa: N802
        if watched is self.window and event.type() == QEvent.Type.Resize:
            self.layout()
        return False
