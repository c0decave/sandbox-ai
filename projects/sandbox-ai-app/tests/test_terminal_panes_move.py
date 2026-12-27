"""Split terminal panes that move (user 2026-12-26: "die geteilte pane soll verschiebbar sein"): the line between two
panes is drawn and resizes with the mouse also between two real terminals (offscreen QtWebEngine); a pane moves
left/right/up/down and swaps from its menus, and goes by a drag of its grip onto another pane's edge or middle; a
pane goes to a tab or a window of its own and back - Put back into TAB, or its grip dragged onto a pane of that tab
(the tab under the drag is shown) - and stays the same terminal all the way: its page, its bridge and its process.
The tab's own terminal stays in its tab, and says why."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from shiboken6 import isValid  # noqa: E402
from sandbox_ai_app import host_shell as H, pane_tree as T, terminal_panes as P  # noqa: E402
from test_host_shell import host_shell_view, page, session  # noqa: E402,F401
from test_host_shell_in_tab import agent_tab, choose, wand_entry  # noqa: E402
from test_terminal_panes import shapes, split  # noqa: E402
from test_terminal_reopen import sai, stub_web, terminal  # noqa: E402,F401

ACTIONS = Qt.DropAction.MoveAction | Qt.DropAction.CopyAction


def two(page, wait, sai, where="Split right"):
    view = agent_tab(page, sai)
    page.resize(1100, 700)
    page.show()
    tree = split(page, wait, view, where, 2)
    return view, tree, tree.terminals()[1]


def entry(page, view, text):
    found = [e for e in P.entries(page, view) if e and e[0].startswith(text)]
    assert len(found) == 1, [e[0] for e in P.entries(page, view) if e]
    return found[0]


def run(page, view, text):
    found = entry(page, view, text)
    assert found[1], found[2]
    return found[3]()


def drop_on(monkeypatch, target, where):
    """The next pane drag drops at WHERE ("left", "right", "up", "down", "middle") of the frame TARGET."""
    def exec_drag(drag):
        zones = [w for w in target.findChildren(T.Zones) if w.frame is target][0]
        rect = zones.rect()
        point = {"left": QPoint(5, rect.height() // 2), "right": QPoint(rect.width() - 5, rect.height() // 2),
                 "up": QPoint(rect.width() // 2, 5), "down": QPoint(rect.width() // 2, rect.height() - 5),
                 "middle": rect.center()}[where]
        mime, button, none = drag.mimeData(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
        QtWidgets.QApplication.sendEvent(zones, QDragEnterEvent(QPointF(point), ACTIONS, mime, button, none))
        QtWidgets.QApplication.sendEvent(zones, QDragMoveEvent(QPointF(point), ACTIONS, mime, button, none))
        QtWidgets.QApplication.sendEvent(zones, QDropEvent(QPointF(point), ACTIONS, mime, button, none))
        return Qt.DropAction.MoveAction
    monkeypatch.setattr(T, "exec_drag", exec_drag)


def test_the_line_between_two_terminals_shows_and_a_drag_resizes_them(page, qapp, wait, sai):
    _view, tree, _pane = two(page, wait, sai)
    qapp.processEvents()
    root = tree.root
    handle = root.handle(1)
    assert isinstance(handle, T.Handle) and root.handleWidth() >= 6
    assert handle.isVisible() and handle.width() >= 6, "the line is there to be grabbed"
    first, _second = root.sizes()
    start = handle.rect().center()
    QTest.mousePress(handle, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    for step in range(1, 9):
        QTest.mouseMove(handle, start + QPoint(25 * step, 0))
    QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start + QPoint(200, 0))
    qapp.processEvents()
    assert root.sizes()[0] > first + 150, "dragged over the web views, the line followed the mouse"
    QTest.mouseDClick(handle, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, handle.rect().center())
    assert abs(root.sizes()[0] - root.sizes()[1]) <= 1
    root.setSizes([5000, 1])
    qapp.processEvents()
    assert root.widget(1).width() >= P.Tree.minimum[0], "no pane goes smaller than its least size"


def test_a_pane_moves_and_swaps_from_its_menus(page, qapp, wait, sai):
    view, tree, pane = two(page, wait, sai)
    split(page, wait, view, "Split down", 3)
    assert shapes(tree) == "(o|(1-2))"
    second = tree.terminals()[2]
    run(page, second, "Move up")
    assert shapes(tree) == "(o|(2-1))"
    run(page, second, "Move left")
    assert shapes(tree) == "(o|2|1)"
    assert all(t.running for t in tree.terminals()), "they run on"
    names = [e[0] for e in page.host_shells.actions(second) if e]
    assert {"Move left", "Move right", "Move up", "Move down", "Swap with…", "Move to a new tab",
            "Move to a new window"} <= set(names), "a pane's right click"
    sub = [c for t, e, c in second.menu_actions({}) if c is not None and t == "Move to a new tab"]
    assert sub, "the terminal's own right click too"
    tree.focus(tree.frame_of(view))
    choose(page, view, "Move right")  # (the wand's menu acts on the pane with the keyboard: the tab's own terminal)
    assert shapes(tree) == "(2|o|1)"


def test_a_pane_dragged_by_its_grip_goes_beside_another_or_swaps(page, qapp, wait, sai, monkeypatch):
    view, tree, pane = two(page, wait, sai)
    grip = tree.frame_of(pane).grip
    assert grip.isVisible() and grip.parentWidget() is pane.host_header, "a shell's grip is in its header"
    own = tree.frame_of(view).grip
    assert own.isVisible() and own.parentWidget() is tree.frame_of(view), "the tab's terminal's: on it"
    drop_on(monkeypatch, tree.frame_of(view), "left")
    tree.drag(tree.frame_of(pane))
    assert shapes(tree) == "(1|o)" and pane.running and pane.pane_owner is view
    drop_on(monkeypatch, tree.frame_of(view), "middle")
    tree.drag(tree.frame_of(pane))
    assert shapes(tree) == "(o|1)"
    drop_on(monkeypatch, tree.frame_of(view), "down")
    tree.drag(tree.frame_of(pane))
    assert shapes(tree) == "(o-1)"


def test_a_pane_to_a_tab_of_its_own_and_back_is_the_same_running_terminal(page, qapp, wait, sai):
    view, tree, pane = two(page, wait, sai)
    bridge, web, count = pane.bridge, pane.view.page(), page.tabs.count()
    run(page, pane, "Move to a new tab")
    assert page.tabs.count() == count + 1 and page.tabs.indexOf(pane) >= 0 and page.tabs.currentWidget() is pane
    assert tree.count() == 0 and P.body(view) is view.view, "the agent's tab as it was"
    assert pane.bridge is bridge and pane.view.page() is web and bridge.running, "the same terminal, running"
    assert not P.is_pane(pane) and pane.host_header.button.isVisibleTo(pane)
    assert pane.panes.frames[0].grip.isVisibleTo(pane), "its grip stays, to drag it back"
    back = [e for e in page.host_shells.actions(pane) if e and e[0].startswith("Put back into")]
    assert back and back[0][1] and back[0][0] == f"Put back into {page.tabs.tabText(page.tabs.indexOf(view))}"
    back[0][3]()
    assert page.tabs.indexOf(pane) < 0 and page.tabs.count() == count
    assert P.is_pane(pane) and pane.pane_owner is view and shapes(view.panes) == "(o|1)", "where it was"
    assert pane.bridge is bridge and bridge.running and page.tabs.currentWidget() is view


def test_a_pane_to_a_window_of_its_own_and_back_by_a_drag_of_its_grip(page, qapp, wait, sai, monkeypatch):
    view, tree, pane = two(page, wait, sai, "Split down")
    bridge = pane.bridge
    window = run(page, pane, "Move to a new window")
    assert isinstance(window, H.Frame) and window.isVisible() and pane.window() is window
    assert page.host_shells.frame_of(pane) is window and bridge.running
    assert "Put back into" in " ".join(e[0] for e in page.host_shells.actions(pane) if e)
    own = pane.panes.frames[0]
    assert tree.root is None, "the agent's own terminal alone: its web view shows the zones"

    def exec_drag(drag):
        zones = [w for w in view.view.findChildren(T.Zones)][0]
        point = QPointF(zones.width() - 5, zones.height() / 2)
        mime, button, none = drag.mimeData(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
        for kind in (QDragEnterEvent, QDragMoveEvent, QDropEvent):
            QtWidgets.QApplication.sendEvent(zones, kind(point, ACTIONS, mime, button, none))
    monkeypatch.setattr(T, "exec_drag", exec_drag)
    pane.panes.drag(own)
    qapp.processEvents()
    assert P.is_pane(pane) and pane.pane_owner is view and shapes(view.panes) == "(o|1)"
    assert page.host_shells.frame_of(pane) is None and bridge.running
    assert not isValid(window) or not window.isVisible(), "its window went"


def test_the_tabs_own_terminal_stays_and_says_why(page, qapp, wait, sai):
    view, tree, pane = two(page, wait, sai)
    tree.focus(tree.frame_of(view))
    for text in ("Move to a new tab", "Move to a new window"):
        found = entry(page, view, text)
        assert not found[1] and found[2] == "This pane is the tab itself: move the panes beside it"
    assert P.leave_why(page, view) == "This pane is the tab itself: move the panes beside it"


def test_put_back_says_why_when_its_tab_is_gone(page, qapp, wait, sai, monkeypatch):
    from sandbox_ai_app import terminal
    view, tree, pane = two(page, wait, sai)
    run(page, pane, "Move to a new tab")
    monkeypatch.setattr(terminal, "ask_first", lambda *a, **k: True)
    page.close_tab(page.tabs.indexOf(view))
    assert pane.running, "its own tab: it runs on"
    found = [e for e in page.host_shells.actions(pane) if e and e[0].startswith("Put back")][0]
    assert not found[1] and found[2] == "Its tab is closed: drag it onto a pane of another tab"


def test_a_pane_goes_onto_another_tabs_pane_and_the_tab_under_the_drag_is_shown(page, qapp, wait, sai, monkeypatch):
    first, tree, pane = two(page, wait, sai)
    other = agent_tab(page, sai, name="more")
    other_tree = split(page, wait, other, "Split right", 2)
    page.tabs.setCurrentWidget(first)
    target = other_tree.frame_of(other)
    bar = page.tabs.tabBar()

    def exec_drag(drag):
        mime, button, none = drag.mimeData(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
        point = QPointF(bar.tabRect(page.tabs.indexOf(other)).center())
        QtWidgets.QApplication.sendEvent(bar, QDragEnterEvent(point, ACTIONS, mime, button, none))
        assert wait(lambda: page.tabs.currentWidget() is other, 3), "the tab under the drag is shown"
        zones = [w for w in target.findChildren(T.Zones) if w.frame is target][0]
        at = QPointF(5, zones.height() / 2)
        for kind in (QDragEnterEvent, QDragMoveEvent, QDropEvent):
            QtWidgets.QApplication.sendEvent(zones, kind(at, ACTIONS, mime, button, none))
    monkeypatch.setattr(T, "exec_drag", exec_drag)
    bridge = pane.bridge
    tree.drag(tree.frame_of(pane))
    assert P.is_pane(pane) and pane.pane_owner is other and shapes(other_tree) == "(2|o|1)"
    assert tree.count() == 0 and bridge.running and pane.bridge is bridge
