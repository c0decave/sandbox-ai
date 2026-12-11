"""What a page keeps while its data changes (user 2026-12-10: "bitte auch nochmal 3 tiefe Reviews zu flickernden Fenstern":
the earlier passes ran the pages with empty or tiny data; what flickers with many rows, long texts and data that changes
at every poll was not seen). Used with tests/flicker_probe.py:

    keep = Keep(window)             # what the parts of the window keep: scroll, selection, current row, column widths
    run_changing(window, change, ms=6000, keep=keep)    # CHANGE(round) makes the data the next poll reads
    assert keep.lost() == {}        # a selection or a scroll position that went, a scroll bar that came or went
    assert keep.jumps() == {}       # a column whose width took more than two values

`stage(window, page)` chooses a row in the middle of every view of the page and scrolls it there, so that a refill that
loses them is seen."""
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QApplication, QHeaderView, QPlainTextEdit, QTextEdit, QTreeView

from flicker_probe import settle, where


def _selected(view, limit=4000):
    """The texts of the first column of the selected rows of an item VIEW, sorted."""
    selection = view.selectionModel()
    if selection is None:
        return ()
    model = view.model()
    found = []
    for index in selection.selectedIndexes()[:limit]:
        if index.column() == 0:
            found.append(str(model.data(index, Qt.ItemDataRole.DisplayRole)))
    return tuple(sorted(found))


def views_of(window):
    return [widget for widget in window.findChildren(QAbstractItemView) + window.findChildren(QTextEdit) +
            window.findChildren(QPlainTextEdit) if widget.isVisibleTo(window) and "navPanel" not in where(widget)
            and not isinstance(widget, QHeaderView)]


def keep_state(window):
    """{place: what a part of WINDOW keeps}: for each item view its scroll position, the selection (the texts of its first
    column), the current row, its columns' widths and whether its scroll bars show; for each text box its scroll position
    and whether text is selected."""
    found = {}
    for widget in views_of(window):
        place, number = where(widget), 2
        while place in found:  # (sisters of one name)
            place, number = f"{where(widget)}#{number}", number + 1
        horizontal, vertical = widget.horizontalScrollBar(), widget.verticalScrollBar()
        entry = {"scroll": (horizontal.value(), vertical.value()),
                 "bars": (horizontal.isVisibleTo(widget), vertical.isVisibleTo(widget))}
        if isinstance(widget, QAbstractItemView):
            entry["selected"] = _selected(widget)
            current = widget.currentIndex()
            entry["current"] = str(widget.model().data(current.siblingAtColumn(0), Qt.ItemDataRole.DisplayRole)) \
                if current.isValid() else None
            header = widget.horizontalHeader() if hasattr(widget, "horizontalHeader") else \
                widget.header() if hasattr(widget, "header") else None
            if header is not None:
                entry["widths"] = tuple(header.sectionSize(header.logicalIndex(i)) for i in range(header.count())
                                        if not header.isSectionHidden(header.logicalIndex(i)))
            entry["rows"] = widget.model().rowCount()
        else:
            entry["selected"] = widget.textCursor().hasSelection()
        found[place] = entry
    return found


def visible_rows(view):
    """The indexes (first column) of the rows of VIEW that can be reached: all of a table, the unfolded ones of a tree."""
    model = view.model()
    if isinstance(view, QTreeView):
        found, index = [], model.index(0, 0)
        while index.isValid() and len(found) < 20000:
            found.append(index)
            index = view.indexBelow(index)
        return found
    return [model.index(row, 0) for row in range(model.rowCount())]


def stage(window, minimum_rows=12):
    """In every item view of WINDOW with at least MINIMUM_ROWS rows: select the row in the middle and scroll to it, as a
    person reading the list has done. Returns the places staged."""
    done = []
    for widget in views_of(window):
        if not isinstance(widget, QAbstractItemView) or widget.model() is None:
            continue
        rows = visible_rows(widget)
        if "navPanel" in where(widget) or len(rows) < minimum_rows or \
                widget.selectionMode() == QAbstractItemView.SelectionMode.NoSelection:
            continue
        middle = rows[len(rows) // 2]
        widget.setCurrentIndex(middle)
        widget.scrollTo(middle, QAbstractItemView.ScrollHint.PositionAtTop)
        done.append(where(widget))
    settle(200)
    return done


class Keep:
    """Watches what the parts of WINDOW keep while data changes: `Keep(window)` takes the state at once (`mark()` again
    after `stage`), `look()` compares with it. `lost()` is {(place, what): [values seen]} of everything that differed
    from the mark at some look; `jumps()` the tables whose columns' widths took more than two different values."""

    def __init__(self, window):
        self.window = window
        self.mark()

    def mark(self):
        self.base = keep_state(self.window)
        self.seen = {}  # (place, what) -> [values in order]
        self.widths = {}  # place -> [tuples of widths in order]

    def look(self):
        for place, entry in keep_state(self.window).items():
            was = self.base.get(place)
            if was is None:
                continue
            for what, value in entry.items():
                if what == "rows":
                    if value == 0 and was.get("rows"):  # (a list that was emptied for a moment: blank until it is filled)
                        self.seen.setdefault((place, "emptied"), []).append(0)
                    continue
                if what == "widths":
                    seen = self.widths.setdefault(place, [was["widths"]] if "widths" in was else [])
                    if not seen or seen[-1] != value:
                        seen.append(value)
                elif value != was.get(what):
                    seen = self.seen.setdefault((place, what), [])
                    if not seen or seen[-1] != value:
                        seen.append(value)

    def lost(self, what=None):
        return {key: values for key, values in self.seen.items() if what is None or key[1] in what}

    def jumps(self, more_than=2):
        return {place: values for place, values in self.widths.items() if len(values) > more_than}


def run_changing(window, change, ms=6000, every=150, step=6, keep=None):
    """Spin the event loop for MS ms, calling CHANGE(round) every EVERY ms (the data the next poll reads) and looking at
    what the window keeps (KEEP) every STEP ms. Returns the number of rounds."""
    app = QApplication.instance()
    end = time.monotonic() + ms / 1000
    next_change, rounds = 0, 0
    while time.monotonic() < end:
        now = time.monotonic()
        if now >= next_change:
            change(rounds)
            rounds += 1
            next_change = now + every / 1000
        app.processEvents()
        time.sleep(step / 1000)
        if keep is not None:
            keep.look()
    return rounds


def describe_keep(found):
    return "\n".join(f"  {place} {what}: {values[:4]}{' ...' if len(values) > 4 else ''}"
                     for (place, what), values in sorted(found.items()))
