"""The Files page split like the terminals (user 2026-12-26: "es soll auch einen geteilten dateimanager pane geben";
asked: split as the terminals are, again and again): each pane a file manager of its own - its own place (this
machine, a sandbox's folder, a remote system: one connection shared), its own folder - split right and down with the
terminals' keys (Ctrl+Shift+E, Ctrl+Shift+U; Ctrl+Shift+W closes, Ctrl+Shift+P the next pane), files dragged from pane
to pane copied (Shift: moved), F5 into the pane used last; the line between two panes resizes, each pane's grip moves
it, Move left/right/up/down and Swap with... in its menus, and it goes into a tab or a window of its own and back. The
page's own two panes stay (they move; the panes beside them close). Everything changed is below tmp_path."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import files_page, pane_tree as T  # noqa: E402
from test_files_dnd import world  # noqa: E402,F401
from test_files_manager import drop_at, dragged, empty_point, row_point, shown  # noqa: E402
from test_files_page import finish, names, select, settle, setup  # noqa: E402,F401

ACTIONS = Qt.DropAction.MoveAction | Qt.DropAction.CopyAction


def key(page, name):
    """The page's key NAME of the panes (pane_tree.KEYS) pressed."""
    keys = {shortcut.key().toString(): shortcut for shortcut in page.pane_keys}
    keys[T.KEYS[name]].activated.emit()
    QtWidgets.QApplication.processEvents()


def shape(page, tree=None):
    tree = tree or page.main_tree
    label = {id(page.left): "L", id(page.right): "R"}
    for number, pane in enumerate((p for p in page.all_panes() if p not in (page.left, page.right)), 1):
        label[id(pane)] = str(number)

    def walk(widget):
        if isinstance(widget, T.PaneFrame):
            return label[id(widget.content)]
        mark = "|" if widget.orientation() == Qt.Orientation.Horizontal else "-"
        return "(" + mark.join(walk(widget.widget(i)) for i in range(widget.count())) + ")"
    return walk(tree.root)


def entry(page, pane, text):
    found = [e for e in page.pane_entries(pane) if e and e[0].startswith(text)]
    assert len(found) == 1, [e[0] for e in page.pane_entries(pane) if e]
    return found[0]


def run(page, pane, text):
    found = entry(page, pane, text)
    assert found[1], found[2]
    return found[3]()


def test_the_two_panes_are_a_tree_with_a_line_to_drag_and_their_grips(setup, wait, qapp):
    page, _ws, _host, _ = setup
    shown(page)
    assert shape(page) == "(L|R)" and isinstance(page.split, T.Splitter)
    handle = page.split.handle(1)
    assert isinstance(handle, T.Handle) and handle.width() >= T.HANDLE
    for pane in (page.left, page.right):
        assert pane.grip is pane.title and isinstance(pane.grip, T.TitleGrip) and pane.grip.isVisible(), \
            "its title is its grip (a grip beside it: the page wider than a small screen)"
        assert pane.grip.frame is page.main_tree.frame_of(pane) and pane.grip.toolTip()
        assert pane.grip.cursor().shape() == Qt.CursorShape.OpenHandCursor
    assert page.main_tree.frame_of(page.left).layout().contentsMargins().left() == 0, "its border alone"
    first = page.split.sizes()[0]
    start = handle.rect().center()
    QTest.mousePress(handle, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    for step in range(1, 9):
        QTest.mouseMove(handle, start + QPoint(-20 * step, 0))
    QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start + QPoint(-160, 0))
    assert page.split.sizes()[0] < first - 100 and page.keep_split, "a width dragged by hand stays"
    QTest.mouseDClick(handle, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, handle.rect().center())
    assert abs(page.split.sizes()[0] - page.split.sizes()[1]) <= 1
    assert not page.pane_tabs.tabBar().isVisible(), "one tab of panes: no tab bar"


def test_split_right_and_down_with_the_keys_each_pane_a_file_manager_of_its_own(setup, wait, qapp):
    page, ws, host, _ = setup
    shown(page)
    page.activate(page.left)
    page.left.table.setFocus()
    key(page, "right")
    assert page.main_tree.count() == 3 and shape(page) == "(L|1|R)"
    new = page.active
    assert new not in (page.left, page.right) and new.side == "sandbox"
    settle(new)
    assert new.root is page.left.root and new.path_text() == str(ws) and names(new) == names(page.left)
    new.go("sub")
    settle(new)
    assert new.path_text() == str(ws / "sub") and page.left.path_text() == str(ws), "its own folder"
    page.activate(page.right)
    page.right.table.setFocus()
    key(page, "down")
    below = page.active
    assert shape(page) == "(L|1|(R-2))" and below.side == "host" and below.root is page.local
    settle(below)
    assert below.path_text() == str(host)
    index = below.roots.findData(files_page.LOCAL)
    assert below.roots.currentIndex() == index
    key(page, "next")
    assert page.active is page.left, "the next pane of the tree: round to the first"
    page.activate(below)
    below.table.setFocus()
    key(page, "close")
    assert shape(page) == "(L|1|R)" and page.active in page.all_panes()
    page.activate(page.left)
    page.left.table.setFocus()
    key(page, "close")
    assert page.main_tree.count() == 3 and "the page's own two panes" in page.message.text()
    found = entry(page, page.right, "Close pane")
    assert not found[1] and found[2] == "One of the page's own two panes: close the panes beside it"


def test_files_dragged_between_split_panes_are_copied_and_with_shift_moved(setup, wait, qapp):
    page, ws, host, _ = setup
    shown(page)
    new = page.split_pane(page.right, T.DOWN)
    settle(new)
    (host / "x.txt").write_text("x")
    new.go_path(str(ws / "sub"))
    settle(new)
    page.right.list()
    settle(page.right)
    taken = []
    dragged(page, page.right, ["x.txt"], lambda m: taken.append(drop_at(new, m, empty_point(new))))
    finish(page, wait)
    assert taken == [True] and (ws / "sub" / "x.txt").read_text() == "x" and (host / "x.txt").exists(), "copied"
    (host / "y.txt").write_text("y")
    page.right.list()
    settle(page.right)
    dragged(page, page.right, ["y.txt"], lambda m: drop_at(new, m, empty_point(new),
                                                           Qt.KeyboardModifier.ShiftModifier))
    finish(page, wait)
    assert (ws / "sub" / "y.txt").exists() and not (host / "y.txt").exists(), "with Shift: moved"


def test_f5_copies_into_the_pane_used_last(setup, wait, qapp):
    page, ws, host, _ = setup
    shown(page)
    third = page.split_pane(page.right, T.RIGHT)
    third.go_path(str(ws / "sub"))
    settle(third)
    page.activate(page.left)
    assert page.other(page.left) is third, "the one used last before it"
    select(page.left, "a.txt")
    page.copy_selected(page.left)
    finish(page, wait)
    assert (ws / "sub" / "a.txt").read_text() == "alpha" and not (host / "a.txt").exists()
    page.close_pane(third)
    assert page.other(page.left) is page.right, "of the page's own two: the other one"


def test_moves_swaps_and_a_drag_of_the_grip_rearrange_the_panes(setup, wait, qapp, monkeypatch):
    page, _ws, _host, _ = setup
    shown(page)
    one = page.split_pane(page.left, T.DOWN)
    assert shape(page) == "((L-1)|R)"
    run(page, one, "Move right")
    assert shape(page) == "(L|1|R)"
    run(page, page.right, "Move up")
    assert shape(page) == "(R-(L|1))"
    page.main_tree.swap(page.main_tree.frame_of(page.left), page.main_tree.frame_of(one))
    assert shape(page) == "(R-(1|L))"

    def exec_drag(drag):
        target = page.main_tree.frame_of(page.right)
        zones = [w for w in target.findChildren(T.Zones) if w.frame is target][0]
        point = QPointF(zones.width() - 4, zones.height() / 2)
        mime, button, none = drag.mimeData(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
        for kind in (QDragEnterEvent, QDragMoveEvent, QDropEvent):
            QtWidgets.QApplication.sendEvent(zones, kind(point, ACTIONS, mime, button, none))
    monkeypatch.setattr(T, "exec_drag", exec_drag)
    page.main_tree.drag(page.main_tree.frame_of(page.left))
    assert shape(page) == "((R|L)-1)", "dropped at the right half of the right pane: beside it"
    assert all(pane.isVisible() for pane in page.all_panes())


def test_a_pane_to_a_tab_and_a_window_of_its_own_and_back(setup, wait, qapp):
    page, ws, host, _ = setup
    shown(page)
    extra = page.split_pane(page.right, T.RIGHT)
    settle(extra)
    index = run(page, extra, "Move to a new tab")
    assert page.pane_tabs.count() == 2 and page.pane_tabs.currentIndex() == index and page.pane_tabs.tabBar().isVisible()
    tree = page.tree_of(extra)
    assert tree is not page.main_tree and tree.count() == 1 and extra.grip.isVisible(), "its grip: to drag it back"
    assert page.pane_tabs.tabText(index) == host.name and extra.path_text() == str(host), "named after its folder"
    assert shape(page) == "(L|R)"
    back = entry(page, extra, "Put back into")
    assert back[0] == "Put back into Files" and back[1]
    back[3]()
    assert page.pane_tabs.count() == 1 and shape(page) == "(L|R|1)", "where it was, beside the right pane"
    window = run(page, page.left, "Move to a new window")
    assert isinstance(window, files_page.PanesWindow) and window.isVisible() and page.left.window() is window
    assert shape(page) == "(R|1)" and window.windowTitle() == f"Files: {ws}"
    window_keys = {s.key().toString(): s for s in window.keys}
    page.left.table.setFocus()
    page.activate(page.left)
    window_keys[T.KEYS["right"]].activated.emit()
    assert page.tree_of(page.left).count() == 2, "the keys work in the window too"
    split_off = page.active
    window.close()
    qapp.processEvents()
    assert page.tree_of(page.left) is page.main_tree and shape(page) == "(L|R|1)", "the page's own pane came back"
    assert split_off not in page.all_panes(), "the other closed with the window"


def test_the_last_pane_of_the_page_stays(setup, wait, qapp):
    page, _ws, _host, _ = setup
    shown(page)
    run(page, page.right, "Move to a new tab")
    found = entry(page, page.left, "Move to a new tab")
    assert not found[1] and found[2] == "The last pane of the page stays here"
    page.close_pane_tab(1)
    assert page.pane_tabs.count() == 1 and shape(page) == "(L|R)", "closing its tab: the page's own pane comes back"


def test_the_context_menu_has_the_panes_commands(setup, wait, qapp):
    page, _ws, _host, _ = setup
    shown(page)
    menu = page.menu(page.left, at_row=False)
    sub = [a.menu() for a in menu.actions() if a.menu() is not None and a.text() == "Pane"]
    assert sub, [a.text() for a in menu.actions()]
    texts = [a.text() for a in sub[0].actions() if not a.isSeparator()]
    assert {"Split right", "Split down", "Close pane", "Move left", "Move right", "Swap with…", "Move to a new tab",
            "Move to a new window"} <= set(texts)


def test_a_remote_pane_split_shares_its_connection_and_files_go_both_ways(world, qapp):
    page, wait = world.page, world.wait
    remote = page.right
    assert remote.remote()
    connections = len(page.remotes)
    new = page.split_pane(remote, T.DOWN)
    settle(new)
    assert new.remote() and new.root is remote.root and len(page.remotes) == connections, "one connection shared"
    assert new.path_text() == remote.path_text()
    world.show(new, "remote", "in")
    (world.folders["remote"] / "far.txt").write_text("far")
    world.show(remote, "remote")
    dragged(page, remote, ["far.txt"], lambda m: drop_at(new, m, row_point(new, ".")))
    finish(page, wait)
    assert wait(lambda: (world.folders["remote"] / "in" / "far.txt").exists(), 10), page.message.text()
    world.show(page.left, "sandbox")
    (world.folders["sandbox"] / "near.txt").write_text("near")
    page.left.list()
    settle(page.left)
    dragged(page, page.left, ["near.txt"], lambda m: drop_at(new, m, row_point(new, ".")))
    finish(page, wait)
    assert wait(lambda: (world.folders["remote"] / "in" / "near.txt").exists(), 10), page.message.text()


def test_the_panes_mixin_hides_no_method_of_the_page():
    """Regression: the mixin's taken(pane) hid files_denied's taken(started) - every job of the page failed. None of
    its names is one the page has from another class."""
    from sandbox_ai_app import files_page
    mixin = files_page.FilesPagePanesMixin
    mine = {name for name in vars(mixin) if not name.startswith("__")}
    clashes = sorted(f"{name} ({cls.__name__})" for cls in files_page.FilesPage.__mro__ if cls is not mixin
                     for name in vars(cls) if name in mine)
    assert clashes == []
