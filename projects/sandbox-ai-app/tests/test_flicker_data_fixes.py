"""Flickers found with realistic, large and changing data (tests/test_flicker_data.py, user 2026-12-10: "bitte auch nochmal
3 tiefe Reviews zu flickernden Fenstern machen"), each with the test that failed before its fix."""
import json
import os

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import backend, pages, terminal, widgets  # noqa: E402

from flicker_probe import Probe, own_reads, settle, spin, usage_read  # noqa: E402
from test_approvals_steady import KINDS, fake_run, now  # noqa: E402
from test_monitor_page import GIB  # noqa: E402
from test_ui import env  # noqa: E402,F401 - the isolated home of the UI tests

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def rows(count, tick=0):
    return [[f"row{i}", "running" if (i + tick) % 7 else "kept", i + tick] for i in range(count)]


@pytest.mark.parametrize("many", [False, True])
def test_a_refill_says_the_selection_once_and_never_as_empty(qapp, many):
    """fill() cleared the selection of a table and selected the rows again by their keys: the page that follows the
    selection (the Approvals page's details and answer buttons: hidden, then shown again) was told twice, once with
    nothing selected. Measured: 24 Hide and 24 Show of the Details button and its line in 6 s of a question list that
    changes. Now the selection that stays is told once - and not at all when nothing was and nothing is selected."""
    table = widgets.table(["Name", "State", "Count"], stretch=0, numeric=(2,), many=many)
    table.resize(600, 300)
    table.show()
    widgets.fill(table, rows(40))
    settle(200)
    table.selectRow(20)
    seen = []
    table.itemSelectionChanged.connect(lambda: seen.append(widgets.selected_keys(table)))
    widgets.fill(table, rows(40, 1))
    assert seen in ([["row20"]], []) and (many or seen == [["row20"]]), f"the selection was told as {seen}"
    assert widgets.selected_keys(table) == ["row20"]
    seen.clear()
    widgets.fill(table, rows(41, 1))  # (a row more)
    assert all(keys == ["row20"] for keys in seen) and len(seen) <= 1, seen
    table.clearSelection()
    seen.clear()
    widgets.fill(table, rows(42, 2))
    assert seen == [], f"nothing was selected and nothing is: {seen}"
    table.close()


def test_the_details_of_a_question_stay_shown_while_the_list_fills_again(qapp, env):  # noqa: F811
    """A new question refilled the list of questions; the selection was cleared and made again, and the page hid the
    Details button and the line that says why it is asked, and showed them again."""
    folder = fake_run(env)
    for index in range(8):
        kind, fields = KINDS[index % len(KINDS)]
        ident = f"17635000{index:02d}-7-{index}"
        (folder / f"{ident}.json").write_text(json.dumps({"id": ident, "time": now(-index), "timeout": 600, **fields}))
    page = pages.ApprovalsPage(backend.SandboxAI(), interval=0, remote_interval=0)
    try:
        page.resize(1000, 700)
        page.show()
        page.poll()
        settle(300)
        page.open.selectRow(1)
        settle(200)
        assert page.current() is not None
        chosen = page.current()[1]["id"]  # (the open questions are in the order asked since 0.2.86: whichever row 1 is)
        ident = "1763600099-7-99"
        (folder / f"{ident}.json").write_text(json.dumps({"id": ident, "time": now(), "timeout": 600,
                                                          **KINDS[0][1]}))
        with Probe() as probe:
            page.poll()
            spin(100)
        changes = probe.of(page, ["Show", "Hide"])
        assert changes == {}, f"parts of the page hidden and shown again: {changes}"
        assert page.current() is not None and page.current()[1]["id"] == chosen
    finally:
        page.close()


def listing(count, tick=0):
    """`sandbox-ai list --json` with COUNT running starts, one of them with a state that changes with TICK."""
    return [{"name": f"start-{n}", "agent": "claude", "kind": "session", "state": "paused" if n == 4 and tick % 2 else
             "running", "workspace": f"/srv/projects/p{n}", "attachable": True, "terminal": "ready"}
            for n in range(count)]


def test_the_terminals_list_of_starts_keeps_its_buttons_when_one_start_changes(qapp, env, monkeypatch):  # noqa: F811
    """Every change of one start's row (its state, a step of its start) removed the Open terminal button of each row
    and made them all again: measured with 40 starts, one flipping, 194 Show and ~400 Move and Resize of the cells
    in 6 s. The buttons stay; the one whose row says something else is set."""
    monkeypatch.setattr(terminal, "available", lambda web=None: (False, "not in this test"))
    page = terminal.TerminalsPage(sai=backend.SandboxAI())
    page.refresh_starts = lambda: None  # (the listing is given by the test)
    page.resize(900, 600)
    page.show()
    page.sessions_fold.setChecked(True)
    page.starts_read(terminal.LOCAL, listing(40), None)
    settle(300)
    buttons = [page.list.cellWidget(row, 4) for row in range(page.list.rowCount())]
    assert len(buttons) == 40 and all(buttons)
    page.list.selectRow(20)
    with Probe() as probe:
        for tick in range(1, 6):
            page.starts_read(terminal.LOCAL, listing(40, tick), None)
            spin(60)
    assert [page.list.cellWidget(row, 4) for row in range(40)] == buttons, "the buttons were made again"
    assert widgets.selected_keys(page.list) == [widgets.row_key(page.list, 20)] and page.list.currentRow() == 20
    changes = probe.of(page, ["Show", "Hide", "Move", "Resize"])
    cells = {key: number for key, number in changes.items() if "QPushButton" in key[0] or "viewport/QWidget" in key[0]}
    assert cells == {}, f"the buttons moved, were shown or sized again: {cells}"
    page.starts_read(terminal.LOCAL, listing(40, 1)[:39] + [{**listing(41)[40], "attachable": False}], None)
    assert page.list.cellWidget(39, 4) is None and page.list.cellWidget(0, 4) is buttons[0]
    page.close()


def monitor_runs(count, tick):
    """COUNT runs of three projects as `sandbox-ai top --json` gives them: every look has other samples."""
    return [{"run": f"claude-web{n}", "name": f"web{n}", "agent": "claude", "project": f"/p/project{n % 3}",
             "interval": 10, "spark": [[i, 0.1 * i, GIB * i, 0, 0] for i in range(1, 10)],
             "warnings": [{"kind": "memory", "level": "warning", "since": 1_800_000_000, "text": "high"}]
             if (n + tick // 3) % 5 == 0 else [],
             "sample": {"cpu": 0.5 + (tick + n) % 7 * 0.1, "cpu_pct": 10.0 + (tick * 3 + n) % 80, "cpu_lim": 4,
                        "mem": int((2 + n % 5 + tick * 0.01) * GIB), "mem_lim": 8 * GIB, "rd": 2048 * tick,
                        "wr": 4096 * tick, "rx": 100 * tick, "tx": 50 * tick, "pids": 40 + tick % 5}}
            for n in range(count)]


def by_cpu(runs):
    """RUNS as `top --sort cpu` lists them: the busiest first (so the order changes with every look)."""
    return sorted(runs, key=lambda row: -row["sample"]["cpu_pct"])


def test_the_monitor_tree_is_updated_in_place_when_the_runs_are_the_same(qapp, env, monkeypatch):  # noqa: F811
    """Every look at `top` has other samples, so the tree of the runs was emptied and built again at each of them (a look
    every 10 s): the rows under the mouse and their tool tips, the folds and the scroll bar of the tree - hidden with the
    rows and shown again - measured 31 Hide and 33 Show of the tree's horizontal scroll bar and 72 Move and Resize of its
    header in 6 s with 30 runs. The rows of the same runs are set in place now.

    Measured are the looks alone (CI and a loaded machine, 0.2.84; the same with 0.2.83's code): the page's own reads
    are done first (its `top`, its history, the spend of the run chosen - one answered between the looks), and no short
    notice of the runs' warnings fades meanwhile - a fading notice is drawn through its opacity effect, and Qt then
    hands every hidden widget of the window its pending moves and sizes (the tree's hidden scroll bars too)."""
    from sandbox_ai_app import monitor_page, short_notices
    monkeypatch.setattr(short_notices, "_enabled", [False])
    page = monitor_page.MonitorPage(backend.SandboxAI())
    page.resize(800, 600)
    page.show()
    settle(600)
    usage_read(page)
    own_reads(page)
    page.data = {"time": 1, "sort": "cpu", "runs": by_cpu(monitor_runs(30, 0)), "host": None, "warnings": []}
    page.show_data()
    settle(300)
    items = page.tree.findItems("*", QtCore.Qt.MatchFlag.MatchWildcard | QtCore.Qt.MatchFlag.MatchRecursive)
    assert len(items) == 33
    page.tree.setCurrentItem(items[12])
    page.tree.setCurrentItem(items[12])
    own_reads(page)
    key = page.selected_key()
    page.tree.verticalScrollBar().setValue(page.tree.verticalScrollBar().maximum() // 2)
    scrolled = page.tree.verticalScrollBar().value()
    with Probe() as probe:
        for tick in range(1, 7):
            page.data = {"time": tick, "sort": "cpu", "runs": by_cpu(monitor_runs(30, tick)), "host": None, "warnings": []}
            page.show_data()
            spin(40)
    again = page.tree.findItems("*", QtCore.Qt.MatchFlag.MatchWildcard | QtCore.Qt.MatchFlag.MatchRecursive)
    assert len(again) == len(items) and all(a is b for a, b in zip(again, items)), "the rows were made again"
    assert page.selected_key() == key and page.tree.currentItem().data(0, monitor_page.ROW_ROLE) == key, \
        "the selection follows its run"
    assert page.tree.verticalScrollBar().value() == scrolled
    assert page.tree.topLevelItem(0).text(2) != "", "the cells follow"
    bars = {key: number for key, number in probe.of(page, ["Show", "Hide", "Move", "Resize"]).items() if "QTreeWidget" in key[0] and (
            "scrollarea" in key[0] or "QHeaderView" in key[0])}
    assert bars == {}, f"the tree's scroll bars came and went: {bars}"
    # a run that came is another tree
    page.data = {"time": 9, "sort": "cpu", "runs": by_cpu(monitor_runs(31, 9)), "host": None, "warnings": []}
    page.show_data()
    assert len(page.tree.findItems("*", QtCore.Qt.MatchFlag.MatchWildcard | QtCore.Qt.MatchFlag.MatchRecursive)) == 34
    assert page.selected_key() == key
    page.close()


def test_the_monitor_columns_do_not_creep_as_the_numbers_change(qapp, env):  # noqa: F811
    """The columns of the runs were as wide as their first texts ("12 B/s / 0 B/s") and widened by a few pixels each time
    a longer number came ("1.5 KiB/s / 400.0 KiB/s", "12.5 MiB/s"): every column to the right of it moved, again and
    again while the runs worked (measured: four widths of the I/O column in 6 s). The columns of numbers have the width
    of the longest number they show (a reading of the usual units) from the start."""
    from sandbox_ai_app import monitor_page
    page = monitor_page.MonitorPage(backend.SandboxAI())
    page.resize(1300, 600)
    page.show()
    settle(600)
    usage_read(page)
    header = page.tree.header()

    def widths():
        return [header.sectionSize(i) for i in range(header.count())]
    rates = [0, 12, 900, 2048 * 3, 400 * 1024, 5 * 1024 * 1024, 30 * 1024 * 1024]
    seen = []
    for tick, rate in enumerate(rates):
        runs = monitor_runs(6, tick)
        for row in runs:
            row["sample"].update({"rd": rate, "wr": rate * 3, "rx": rate, "tx": rate * 2, "pids": 3 + tick * 40,
                                  "mem": GIB * (1 + tick) // 3, "cpu": 0.05 + tick * 1.3, "cpu_pct": 4.0 + tick * 14})
        page.data = {"time": tick, "sort": "cpu", "runs": runs, "host": None, "warnings": []}
        page.show_data()
        settle(60)
        seen.append(widths())
    assert all(width == seen[0] for width in seen), f"the columns changed their widths: {seen}"
    page.close()


class Paints(QtCore.QObject):
    """The rectangles a widget was asked to paint."""

    def __init__(self, widget):
        super().__init__(widget)
        self.rects = []
        widget.installEventFilter(self)

    def eventFilter(self, watched, event):  # noqa: N802
        if event.type() == QtCore.QEvent.Type.Paint:
            self.rects.append(event.rect())
        return False


def test_the_browsers_display_paints_only_the_rectangle_that_changed(qapp):
    """Every rectangle the browser's display sent (a blinking cursor, a spinner, a scrolled line) painted the whole view
    again, scaled: a window of 1920x1080 painted 2 million pixels twice (the fill and the picture) for 16 of them. The
    view asks for the rectangle, in its own coordinates, and Qt paints only that."""
    from sandbox_ai_app import vnc_view
    from PySide6.QtGui import QImage
    client = vnc_view.RfbClient()
    client.image = QImage(800, 600, QImage.Format.Format_RGB32)
    client.image.fill(QtCore.Qt.GlobalColor.black)
    view = vnc_view.VncView(client)
    view.resize(400, 300)
    view.show()
    settle(300)
    paints = Paints(view)
    client.updated.emit(QtCore.QRect(100, 100, 50, 40))
    spin(100)
    assert paints.rects, "it painted"
    area = sum(rect.width() * rect.height() for rect in paints.rects)
    assert area < 400 * 300 // 4, f"painted {area} of {400 * 300} pixels for a rectangle of 50x40 (at half size): {paints.rects}"
    painted = QtCore.QRect()
    for rect in paints.rects:
        painted = painted.united(rect)
    assert painted.contains(QtCore.QRect(50, 50, 25, 20)), "the rectangle itself, at half its size, is painted"
    paints.rects.clear()
    view.resize(500, 300)  # (the display is drawn at another place and size: all of it)
    spin(100)
    assert sum(rect.width() * rect.height() for rect in paints.rects) >= 500 * 300
    view.close()


@pytest.mark.parametrize("many", [False, True])
def test_a_refill_keeps_the_current_row_with_the_selection(qapp, many):
    """fill() selected the rows again by their keys but not the current row: of a table of many rows (a model) the
    keyboard started from the top again after every refill (the next arrow key jumped to the first row), and in a table
    filled with a row more above the chosen one the current row stayed where it was while the selection moved."""
    table = widgets.table(["Name", "State", "Count"], stretch=0, numeric=(2,), many=many)
    table.resize(600, 300)
    table.show()
    widgets.fill(table, rows(40))
    settle(200)
    table.selectRow(20)
    table.setCurrentCell(20, 0)
    widgets.fill(table, [["new", "running", 0]] + rows(40, 1))
    assert widgets.selected_keys(table) == ["row20"]
    assert table.currentRow() == widgets.find_row(table, "row20") == 21, table.currentRow()
    table.clearSelection()
    widgets.fill(table, rows(40, 2))
    assert widgets.selected_keys(table) == [], "nothing selected before, nothing after"
    table.close()
