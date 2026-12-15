"""Flickers found by the probe (tests/flicker_probe.py, user 2026-12-10: "bitte alle windows in-depth nach flickers
prüfen"), each with the test that failed before its fix: what a window shows does not change, move or lay out again
when what it is told is what it shows."""
import os

import pytest

QtCore = pytest.importorskip("PySide6.QtCore", reason="PySide6 is not installed")
QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sandbox_ai_app import backend, tor_view as T  # noqa: E402

from flicker_probe import Calls, Probe, describe, settle, spin, usage_read  # noqa: E402
from test_cloud_providers_app import sai  # noqa: E402,F401 - the fake sandbox-ai of the app's tests
from test_dialog_wm_fight import SCREEN, WindowManager, llm_dialog, shown_dialogs, window_system  # noqa: E402,F401
from test_monitor_page import page  # noqa: E402,F401 - a System monitor page with three runs
from test_tor_view import FakeSai, READY  # noqa: E402
from test_ui import env  # noqa: E402,F401 - the isolated home of the UI tests

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.mark.parametrize("traffic", [True, False])
def test_the_tor_window_changes_nothing_when_tor_says_what_it_said(qapp, env, traffic):  # noqa: F811
    """Its read every ten seconds put "Reading…" in the status line and the answer back (two layouts of the window),
    emptied the circuits' tree and filled it again (the folds, the selection and the scroll position gone) and
    replaced tor's warnings (the text the human had marked, gone): measured 16 LayoutRequests of the window in one
    second of idle with the read every 120 ms. Now an answer that is the one shown touches nothing."""
    sai = FakeSai(READY if traffic else {key: value for key, value in READY.items() if key != "traffic"})
    T.LAST.clear()
    window = T.TorWindow(None, sai, "local", "alpha")
    window.show()
    spin(300)
    assert sai.asked, "its first read"
    settle()
    window.tree.topLevelItem(0).setData(0, QtCore.Qt.ItemDataRole.UserRole, "mine")
    window.tree.topLevelItem(0).child(1).setSelected(True)
    cursor = window.warnings.textCursor()
    cursor.select(cursor.SelectionType.Document)
    window.warnings.setTextCursor(cursor)
    reads = len(sai.asked)
    with Probe() as probe:
        for _ in range(4):
            window.load()
            spin(200)
    assert len(sai.asked) >= reads + 4, "it read again each time"
    assert window.tree.topLevelItem(0).data(0, QtCore.Qt.ItemDataRole.UserRole) == "mine", "the circuits are the ones " \
                                                                                           "it had"
    assert window.tree.topLevelItem(0).child(1).isSelected()
    assert window.warnings.textCursor().hasSelection()
    assert probe.of(window, ["LayoutRequest"]) == {}, "no layout of the window for an answer that says the same"
    window.close()


@pytest.mark.parametrize("width", [480, 560, 640, 720])
def test_the_monitor_page_keeps_its_horizontal_scroll_bar_through_a_refill(qapp, env, monkeypatch, width):  # noqa: F811
    """The runs tree of the System monitor was emptied and filled again with every read (every 10 s): the fit gave
    the Trend column the width of its title, then show_data widened it to 110 px - in a page a little narrower than
    its columns the horizontal scroll bar was hidden and shown again with each read (measured: 3 Hide and 3 Show in
    600 ms of fast polls at a window 800 wide). The column has its least width in the fit itself now."""
    from sandbox_ai_app import monitor_page
    page = monitor_page.MonitorPage(backend.SandboxAI())
    page.resize(width, 500)
    page.show()
    settle(600)
    usage_read(page)
    page.data = {"time": 1, "sort": "cpu", "runs": [], "host": None, "warnings": []}
    page.show_data()
    settle(300)
    widths = []
    page.tree.header().sectionResized.connect(lambda column, old, new: widths.append(new) if column == 7 else None)
    with Probe() as probe:
        for _ in range(5):
            page.show_data()
            spin(50)
    assert all(size >= 110 for size in widths), f"the Trend column was {min(widths)} px for a moment: {widths}"
    scroll = [key for key in probe.of(page, ["Show", "Hide"]) if "QScrollBar" in key[0]]
    assert scroll == [], f"the scroll bar came and went: {scroll}"
    page.close()


def test_the_monitor_page_refills_nothing_for_the_runs_it_shows(qapp, page, monkeypatch):  # noqa: F811
    """A read of `top` that says what the last one said (the same runs and samples: a run sampled every 10 s is read
    every 10 s) emptied the runs tree and the warnings table and filled them again: the folds, the selection and the
    scroll position went and came back, and the horizontal scroll bar with them. Now the tree and the table that
    show these rows are left alone."""
    page.resize(900, 600)
    page.show()
    page.refresh(measure=True)
    for _ in range(300):
        spin(50)
        if page.data and page.data.get("runs"):
            break
    assert page.data and page.data["runs"], "its first read"
    settle()
    page.tree.topLevelItem(0).setData(0, QtCore.Qt.ItemDataRole.UserRole + 99, "mine")
    first_warnings = page.warnings.item(0, 0) if page.warnings.rowCount() else None
    with Calls(monkeypatch) as calls:
        page.show_data()
        page.show_data()
    assert page.tree.topLevelItem(0).data(0, QtCore.Qt.ItemDataRole.UserRole + 99) == "mine", "the tree was refilled"
    assert calls.of(page, more_than=0) == {}, calls.of(page, more_than=0)
    if first_warnings is not None:
        assert page.warnings.item(0, 0) is first_warnings or page.warnings.item(0, 0).text() == first_warnings.text()


def test_the_monitor_warnings_keep_their_order_when_the_runs_change_theirs(qapp, page, monkeypatch):  # noqa: F811
    """The runs come sorted by their samples (CPU, memory), so the same warnings came in another order at every look
    where two runs swapped places - the warnings table was filled again for rows it had (GitHub CI 0.2.81: its scroll
    bar went and came back in the flicker test of the Monitor; here 16 fills in 6 s with three warnings). The table
    lists them by their own order (since, name, kind): the order of the tree is not its."""
    from sandbox_ai_app import monitor_page
    warning = {"kind": "memory", "level": "warning", "since": 1_800_000_000, "values": {"used": 7, "limit": 8, "peak": 7,
                                                                                         "high": 1}}
    runs = [{"run": f"claude-r{number}", "name": f"r{number}", "warnings": [warning]} for number in range(3)]
    filled = []
    original = monitor_page.fill
    monkeypatch.setattr(monitor_page, "fill", lambda widget, rows, **kw: filled.append([row[1] for row in rows])
                        or original(widget, rows, **kw))
    page.show_warnings(runs, {})
    page.show_warnings(runs[::-1], {})
    page.show_warnings(runs[1:] + runs[:1], {})
    assert filled == [["r0", "r1", "r2"]], filled
    assert [page.warnings.item(row, 1).text() for row in range(3)] == ["r0", "r1", "r2"]
    assert [key["name"] for key in page.warning_keys] == ["r0", "r1", "r2"], "the keys follow the rows"


def test_the_tor_indicator_paints_nothing_when_tor_says_what_it_said(qapp, env):  # noqa: F811
    """The indicator beside the browser view's address bar read tor every few seconds and set its icon and tool tip
    again with the answer: a new icon asks the button's layout (the strip around it) for a layout, at every read."""
    sai = FakeSai()
    T.LAST.clear()
    strip = QtWidgets.QWidget()
    indicator = T.TorIndicator()
    QtWidgets.QHBoxLayout(strip).addWidget(indicator)
    indicator.bind(sai, "local", "alpha", "alpha")
    strip.show()
    spin(300)
    assert sai.asked
    settle()
    reads = len(sai.asked)
    with Probe() as probe:
        for _ in range(4):
            indicator.refresh()
            spin(200)
    assert len(sai.asked) >= reads + 4
    assert probe.of(strip, ["LayoutRequest"]) == {}
    strip.close()


def test_the_spotlight_of_a_tour_raises_and_shows_itself_once_while_it_follows(qapp, env, monkeypatch):  # noqa: F811
    """The frame the tour draws around a control looked at it every 250 ms: setGeometry, raise_ and show again each
    time (a raise asks the parent to repaint the frame's area; measured 4 raise_ and 4 show in a second). It acts
    only on what changed."""
    from sandbox_ai_app import ui
    parent = QtWidgets.QWidget()
    parent.resize(400, 300)
    target = QtWidgets.QPushButton("target", parent)
    target.move(40, 40)
    parent.show()
    spot = ui.Spotlight(parent)
    spot.target = target
    spin(100)
    spot.place()
    settle()
    with Calls(monkeypatch) as calls:
        for _ in range(4):
            spot.place()
            spin(30)
    assert calls.of(parent, more_than=0) == {}, calls.of(parent, more_than=0)
    target.move(80, 90)
    spot.place()
    assert spot.geometry().topLeft() == QtCore.QPoint(80 - 4, 90 - 4), "it follows the control"
    parent.close()


def test_a_dialog_that_changes_under_a_tiling_window_manager_moves_nothing_while_it_is_open(shown_dialogs, window_system,
                                                                                         sai, monkeypatch):  # noqa: F811
    """The probe sees the fight of the New LLM server dialog (test_dialog_wm_fight.py) that the stand-in window manager
    answers with a size of its own: without ContentFollower's refusals it counted 1824 Move events of one label and 912
    Resize events of a field in 1.5 s of idle (160 sizes asked for); with them none. Every other dialog of the app is
    measured so in test_flicker.py - only this one has a drop-down entry (Melious) that changes what it needs."""
    from sandbox_ai_app import llm_page
    monkeypatch.setattr(llm_page, "background", lambda function, *args, done, **kw: done(function(*args), None))
    page = llm_page.LlmPage(sai)
    page.show()
    spin(100)
    dialog = llm_dialog(sai, page)
    dialog.show()
    spin(200)
    manager = WindowManager(dialog, QtCore.QSize(700, SCREEN.height()))
    window_system.append(manager)
    dialog.provider.setCurrentIndex(dialog.provider.findData("melious"))
    settle(600)
    with Probe() as probe:
        spin(1500)
    assert probe.churn(dialog) == {}, describe(probe.churn(dialog))
    dialog.close()
    page.close()
