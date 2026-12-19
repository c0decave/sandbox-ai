"""A probe for flicker (user 2026-12-10: "bitte alle windows in-depth nach flickers prüfen"): what a window does while
nothing happens. A flickering window is one that is resized, moved, shown, hidden, laid out or painted again and again
without anyone asking - a size fight with the window manager (tests/test_dialog_wm_fight.py), a timer that refills a
table with the rows it has, a label whose height changes at every tick, a scroll bar that comes and goes.

Probe(): an event filter on the application that counts, for every widget, the events that redraw or rearrange it
(Resize, Move, Show, Hide, LayoutRequest, WinIdChange, PlatformSurface, StyleChange, PolishRequest, ...). Used as

    with Probe() as probe:
        spin(1500)
    assert probe.churn(window) == {}

the counts of what happened inside the block, per widget (named by its place in the window). `churn(window)` is what
repeats: the events the widgets of WINDOW got MORE than REPEATS times (a layout settling takes a few; a flicker takes
sixty a second). Counting starts at `with`; settle the window first (`settle`).

fast_timers(): the pages poll on timers of seconds; clamped to a few tenths here, so that a few seconds see many
rounds of every poll (`QTimer.start`, `setInterval`: the ones set after the clamp is on).
"""
import time

from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtWidgets import QApplication, QWidget

Kind = QEvent.Type
# What a repeated one is a flicker or a waste: the window or a part of it moved, sized, shown, hidden, restyled,
# re-created or asked to be laid out again. (Paint and UpdateRequest are counted too, but only reported: a cursor
# blinks and a progress bar runs.)
STRUCTURAL = {
    Kind.Resize: "Resize", Kind.Move: "Move", Kind.Show: "Show", Kind.Hide: "Hide", Kind.LayoutRequest: "LayoutRequest",
    Kind.WinIdChange: "WinIdChange", Kind.PlatformSurface: "PlatformSurface", Kind.StyleChange: "StyleChange",
    Kind.PolishRequest: "PolishRequest", Kind.Polish: "Polish", Kind.WindowStateChange: "WindowStateChange",
    Kind.ParentChange: "ParentChange", Kind.FontChange: "FontChange", Kind.PaletteChange: "PaletteChange",
    Kind.WindowTitleChange: "WindowTitleChange", Kind.ShowToParent: "ShowToParent", Kind.HideToParent: "HideToParent",
}
SEEN = {**STRUCTURAL, Kind.Paint: "Paint", Kind.UpdateRequest: "UpdateRequest"}
REPEATS = 3  # events of one kind a widget may get while it settles, in a few seconds of nothing


def where(widget):
    """WIDGET's place in its window, as a name that tells it from its sisters: Class#name/Class#name/..."""
    parts = []
    try:
        while widget is not None:
            name = widget.objectName()
            parts.append(type(widget).__name__ + (f"#{name}" if name else ""))
            widget = widget.parentWidget()
    except RuntimeError:  # (deleted)
        pass
    return "/".join(reversed(parts))


class Probe(QObject):
    """Counts the events SEEN of every widget of the application while it is on (a `with` block or start/stop)."""

    def __init__(self, visible_only=False, within=None):
        super().__init__()
        self.within, self.watching = within, []  # WITHIN: a widget; its parts are watched, not the application (QtWebEngine
        # makes objects of its own that PySide cannot always make a wrapper for while it counts: a crash)
        self.visible_only = visible_only  # only what is on the screen: not a page that is not shown (its widgets are
        # sized and moved when the window is, nobody sees it)
        self.counts = {}  # (widget id, kind name) -> number
        self.widgets = {}  # widget id -> (weak name, top-level's id)
        self.on = False

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.stop()

    def start(self):
        self.counts.clear()
        self.widgets.clear()
        self.on = True
        if self.within is None:
            QApplication.instance().installEventFilter(self)
            return
        self.watching = [self.within, *self.within.findChildren(QWidget)]
        for widget in self.watching:
            widget.installEventFilter(self)

    def stop(self):
        self.on = False
        try:
            if self.within is None:
                QApplication.instance().removeEventFilter(self)
            for widget in self.watching:
                widget.removeEventFilter(self)
        except RuntimeError:
            pass
        self.watching = []

    def eventFilter(self, watched, event):  # noqa: N802
        kind = SEEN.get(event.type())
        if kind is not None and watched.isWidgetType():
            if self.visible_only:
                shown = watched.parentWidget() is None or watched.parentWidget().isVisible()
                if not shown or (event.type() not in (Kind.Show, Kind.Hide, Kind.ShowToParent, Kind.HideToParent)
                                 and not watched.isVisible()):
                    return False
            key = id(watched)
            if key not in self.widgets:
                self.widgets[key] = (where(watched), id(watched.window()), type(watched).__name__)
            self.counts[key, kind] = self.counts.get((key, kind), 0) + 1
        return False

    def of(self, window, kinds=None):
        """{(place, kind): number} of the widgets inside WINDOW (itself too), for the KINDS (default: STRUCTURAL's)."""
        wanted = set(kinds or STRUCTURAL.values())
        top = id(window)
        found = {}
        for (key, kind), number in self.counts.items():
            name, owner, _ = self.widgets[key]
            if owner == top and kind in wanted:
                found[name, kind] = found.get((name, kind), 0) + number
        return found

    def churn(self, window, repeats=REPEATS, kinds=None):
        """What repeated in WINDOW: {(place, kind): number} of those that happened more than REPEATS times."""
        return {key: number for key, number in self.of(window, kinds).items() if number > repeats}

    def top(self, window, kinds=None):
        """The events of WINDOW itself (not its parts): {kind: number}."""
        found = {}
        for (name, kind), number in self.of(window, kinds).items():
            if name == where(window):
                found[kind] = number
        return found


def spin(ms):
    """Run the event loop for MS milliseconds."""
    app = QApplication.instance()
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.002)


def sizes_over(window, ms, step=20):
    """The sizes WINDOW has over MS milliseconds, looked at every STEP: {"size", "minimum", "maximum"} -> the distinct
    values in the order they came (a window manager is told its minimum size at every change: a minimum that follows
    the content of a page that polls re-tiles the screen)."""
    found = {"size": [], "minimum": [], "maximum": []}
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        spin(step)
        for name, now in (("size", window.size()), ("minimum", window.minimumSize()), ("maximum", window.maximumSize())):
            value = (now.width(), now.height())
            if not found[name] or found[name][-1] != value:
                found[name].append(value)
    return found


def settle(ms=400):
    """The events waiting handled and the layouts Qt was asked for done (what a window does as it is shown)."""
    spin(ms)
    for _ in range(5):
        QApplication.sendPostedEvents(None, Kind.LayoutRequest)
        QApplication.instance().processEvents()


def usage_read(page, ms=30000):
    """The Monitor page's first read of the usage limits done and laid out (its section's status line and its room
    in the splitter): a read that came late, on a loaded machine, changed the runs tree's height in the middle of a
    measurement of the runs' own refresh (0.2.82)."""
    import time
    usage = getattr(page, "usage", None)
    end = time.monotonic() + ms / 1000
    while usage is not None and usage.feed.reads < 1 and time.monotonic() < end:
        spin(50)
    settle(300)


def own_reads(page, ms=30000):
    """The reads PAGE started itself (background(owner=page)) done and laid out: the Monitor page's `top` and its
    history after it (`stats usage`: each run's cost in the tree) as it is shown, the spend of a run chosen
    (`spend run`). One that came in the middle of a measurement on a loaded machine changed what was measured (CI of
    0.2.84: `sandbox-ai spend run` answered between the looks of the runs' refresh)."""
    import time

    from sandbox_ai_app import widgets
    end = time.monotonic() + ms / 1000
    while widgets.busy(page) and time.monotonic() < end:
        spin(50)
    settle(100)


def fast_timers(monkeypatch, milliseconds=120):
    """The timers that poll started from now on fire at least every MILLISECONDS (a poll of 5 s is seen 25 times in
    3 s). Single shots are left alone. Returns the timers made fast, to count them."""
    made = []
    start, set_interval = QTimer.start, QTimer.setInterval

    def fast_start(self, *args):
        if self.isSingleShot():  # (a time-out, a delay: it is not a poll)
            return start(self, *args)
        if args and isinstance(args[0], int) and args[0] > milliseconds:
            args = (milliseconds, *args[1:])
        elif not args and self.interval() > milliseconds:
            self.setInterval(milliseconds)
        if self not in made:
            made.append(self)
        return start(self, *args)

    def fast_interval(self, value):
        poll = not self.isSingleShot() and value > milliseconds
        return set_interval(self, milliseconds if poll else value)

    monkeypatch.setattr(QTimer, "start", fast_start)
    monkeypatch.setattr(QTimer, "setInterval", fast_interval)
    return made


def describe(found):
    """FOUND ({(place, kind): number}) as lines for an assertion message, the most first."""
    lines = sorted(found.items(), key=lambda item: -item[1])
    return "\n".join(f"  {number:5d}  {kind:18s} {place}" for (place, kind), number in lines[:25])


# -- calls of the app that rebuild what is shown --

class Calls:
    """Counts the calls the app makes that rebuild or relayout what is shown: a table, list or tree emptied or filled
    again (`setRowCount`, `clear`, `clearContents`, `setModel`), a style sheet, text, tool tip or size set again with
    what it already is (Qt lays out or polishes again at some of them), `adjustSize`, `setWindowFlags`, `raise_`,
    `activateWindow`. Each as (method, place of the widget) -> number. Used as

        with Calls(monkeypatch) as calls:
            spin(2000)
        assert calls.of(window) == {}

    The methods marked (same) are counted only when the call changes nothing: the value is the one it has."""

    EVERY = (("QTableWidget", "setRowCount"), ("QTableWidget", "clearContents"), ("QTableWidget", "clear"),
             ("QTreeWidget", "clear"), ("QListWidget", "clear"), ("QComboBox", "clear"), ("QTreeView", "setModel"),
             ("QTableView", "setModel"), ("QListView", "setModel"), ("QWidget", "adjustSize"),
             ("QWidget", "setWindowFlags"), ("QWidget", "raise_"), ("QWidget", "activateWindow"),
             ("QTextEdit", "clear"), ("QPlainTextEdit", "clear"), ("QTextEdit", "setHtml"),
             ("QTextEdit", "setPlainText"), ("QPlainTextEdit", "setPlainText"), ("QStandardItemModel", "clear"),
             ("QStandardItemModel", "setRowCount"))
    # (QLabel.setText and QAbstractButton.setText with the text they have return early in Qt: not counted; a tool tip
    # set again only sends a ToolTipChange)
    SAME = (("QWidget", "setStyleSheet", "styleSheet"), ("QWidget", "setMinimumWidth", "minimumWidth"), ("QWidget", "setMinimumHeight", "minimumHeight"),
            ("QWidget", "setFixedHeight", "height"), ("QWidget", "setFixedWidth", "width"),
            ("QWidget", "setWindowTitle", "windowTitle"))

    def __init__(self, monkeypatch):
        from PySide6 import QtGui, QtWidgets
        self.monkeypatch = monkeypatch
        self.counts = {}
        self.on = False

        def find(name):
            return next(getattr(module, name) for module in (QtWidgets, QtGui) if hasattr(module, name))

        for name, method in self.EVERY:
            self.wrap(find(name), method, None)
        for name, method, getter in self.SAME:
            self.wrap(find(name), method, getter)
        from sandbox_ai_app import widgets
        self.wrap(widgets.RowModel, "set_rows", None)  # (a ModelTable filled: one model reset)

    def wrap(self, cls, method, getter):
        original = getattr(cls, method)
        counts = self.counts

        def counted(widget, *args, **kwargs):
            if self.on:
                same = False
                if getter and args:
                    try:
                        same = getattr(widget, getter)() == args[0]
                    except (RuntimeError, TypeError):
                        same = False
                if getter is None or same:
                    place = widget if isinstance(widget, QWidget) else widget.parent()  # (a model: its table)
                    key = (method + (" (same)" if getter else ""), where(place))
                    counts[key] = counts.get(key, 0) + 1
            return original(widget, *args, **kwargs)
        counted.__name__ = method
        self.monkeypatch.setattr(cls, method, counted)

    def __enter__(self):
        self.counts.clear()
        self.on = True
        return self

    def __exit__(self, *exc):
        self.on = False

    def of(self, window=None, more_than=REPEATS):
        """{(method, place): number} of the calls made more than MORE_THAN times (inside WINDOW, when given)."""
        prefix = where(window) if window is not None else ""
        return {key: n for key, n in self.counts.items() if n > more_than and key[1].startswith(prefix)}
