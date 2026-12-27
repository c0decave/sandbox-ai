"""The windows the File manager opens for a file have minimize and maximize buttons and can be docked (user 2026-12-13:
"der dateimanager scheint fenster kein maximize und minimize and docking feature zu geben. z.b. bei markdowns aber auch
anderen dateien, bitte einbauen"): the window is a top-level one with both hints (tiling window managers honour them),
its header's Dock button (Ctrl+Shift+D, a double click on the header, its right click) puts the very same widget into a
tab below the Files page's panes - several files, several tabs - and Undock brings it back as a window with the size and
place it had. The text, the undo stack and the unsaved changes survive; closing asks only what it always asked."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QEvent, QPointF, QRect, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent, QShortcut  # noqa: E402

from sandbox_ai_app import file_dock, file_editor, widgets  # noqa: E402
from test_files_manager import editor_of  # noqa: E402
from test_files_page import setup  # noqa: E402,F401


def open_file(page, ws, wait, name="a.txt", text="alpha\nbeta\n", mode="auto", read_only=False):
    (ws / name).write_text(text)
    window = page.open_editor(page.left.root, name, str(ws / name), mode, read_only)
    assert wait(lambda: not window.loading, 30), "the file is read"
    return window


def test_the_window_has_minimize_and_maximize_buttons_and_is_a_top_level_window(setup, wait):
    page, ws, *_ = setup
    window = open_file(page, ws, wait)
    flags = window.windowFlags()
    assert window.isWindow() and window.windowType() == Qt.WindowType.Window
    for hint in (Qt.WindowType.WindowMinimizeButtonHint, Qt.WindowType.WindowMaximizeButtonHint,
                 Qt.WindowType.WindowCloseButtonHint):
        assert flags & hint
    markdown = open_file(page, ws, wait, "r.md", "# Title\n", "markdown", True)
    assert markdown.windowFlags() & Qt.WindowType.WindowMinimizeButtonHint and markdown.windowFlags() & \
        Qt.WindowType.WindowMaximizeButtonHint
    window.close()
    markdown.close()


def test_minimize_and_maximize_work_on_the_window(setup, wait, qapp):
    page, ws, *_ = setup
    window = open_file(page, ws, wait)
    window.showMaximized()
    qapp.processEvents()
    assert window.isMaximized()
    window.showNormal()
    window.showMinimized()
    qapp.processEvents()
    assert window.isMinimized() or window.windowState() & Qt.WindowState.WindowMinimized
    window.showNormal()
    window.close()


def test_the_header_has_the_dock_button_and_every_command_is_on_the_right_click_too(setup, wait):
    page, ws, *_ = setup
    window = open_file(page, ws, wait)
    assert window.header.button.text() == "Dock" and not window.header.button.isHidden()
    assert "Ctrl+Shift+D" in window.header.button.toolTip()
    names = [entry[0] for entry in window.header_actions() if entry]
    assert names == ["Dock", "Minimize", "Maximize", "Copy path", "Cancel"]
    assert [entry[0] for entry in open_file(page, ws, wait, "v.txt", "x", read_only=True).header_actions() if entry][-1] \
        == "Close"
    window.close()


def test_docking_puts_the_same_widget_into_a_tab_below_the_panes_and_undocking_brings_it_back(setup, wait):
    page, ws, *_ = setup
    dock = page.file_dock
    assert dock.isHidden() and dock.count() == 0, "no dock while no file is docked"
    window = open_file(page, ws, wait)
    window.text.setPlainText("typed")
    window.text.moveCursor(window.text.textCursor().MoveOperation.End)
    window.text.insertPlainText(" more")
    assert window.dirty and window.text.document().isUndoAvailable()
    window.toggle_dock()
    assert window.docked and dock.count() == 1 and dock.widget(0) is window and not window.isWindow()
    assert window.parentWidget() is not None and dock.isAncestorOf(window) and not dock.isHidden()
    assert page.dock_split.indexOf(dock) == 1 and page.dock_split.indexOf(page.pane_tabs) == 0, "below the panes"
    assert page.pane_tabs.isAncestorOf(page.split), "(the panes: in the page's tabs of panes - files_page_06_panes)"
    assert window.header.button.text() == "Undock" and dock.tabText(0).startswith("* ")
    assert window.text.toPlainText() == "typed more" and window.dirty, "the same text, the changes stay"
    window.text.undo()
    assert window.text.toPlainText() == "typed", "the undo stack came along"
    window.text.redo()
    assert window.minimumWidth() == 0 and window.minimumHeight() == 0
    corner = window.findChild(widgets.CloseCorner, "closeCorner", Qt.FindChildOption.FindDirectChildrenOnly)
    assert corner is None or corner.isHidden(), "no [x] in the corner of a tab"
    window.toggle_dock()
    assert not window.docked and dock.count() == 0 and dock.isHidden() and window.isWindow()
    assert window.windowFlags() & Qt.WindowType.WindowMinimizeButtonHint
    assert window.text.toPlainText() == "typed more" and window.dirty and window.minimumWidth() > 0
    window.dirty = False
    window.close()


def test_several_files_are_several_tabs_and_the_titles_follow(setup, wait):
    page, ws, *_ = setup
    one = open_file(page, ws, wait, "a.txt")
    two = open_file(page, ws, wait, "b.txt", "bee")
    three = open_file(page, ws, wait, "r.md", "# T\n", "markdown", True)
    for window in (one, two, three):
        window.toggle_dock()
    dock = page.file_dock
    assert dock.docked() == [one, two, three] and dock.currentWidget() is three
    assert [dock.tabText(i) for i in range(3)] == ["a.txt – editor", "b.txt – editor", "r.md (read-only)"]
    two.text.setPlainText("changed")
    assert dock.tabText(1) == "* b.txt – editor", "the tab says it has changes"
    two.dirty = False
    dock.close_tab(1)
    assert dock.count() == 2 and dock.docked() == [one, three]
    dock.undock(one)
    assert dock.docked() == [three] and one.isWindow()
    dock.close_tab(0)
    assert dock.count() == 0 and dock.isHidden()
    one.close()


def test_the_undocked_window_comes_back_at_its_size_and_place(setup, wait, qapp):
    page, ws, *_ = setup
    window = open_file(page, ws, wait)
    window.setGeometry(QRect(120, 90, 777, 555))
    window.show()
    qapp.processEvents()
    before = window.geometry()
    window.toggle_dock()
    window.toggle_dock()
    wait(lambda: False, 0.2)
    assert window.geometry().size() == before.size() and window.geometry().topLeft() == before.topLeft()
    window.close()


def test_closing_asks_exactly_what_it_asked_before(setup, wait, monkeypatch):
    page, ws, *_ = setup
    asked = []
    monkeypatch.setattr(file_editor, "ask_first", lambda *a, **k: asked.append(a[2]) or False)
    window = open_file(page, ws, wait)
    window.toggle_dock()
    window.close_now = None
    page.file_dock.close_tab(0)
    assert asked == [] and page.file_dock.count() == 0, "nothing changed: no question"
    window = open_file(page, ws, wait, "b.txt", "x")
    window.toggle_dock()
    window.text.insertPlainText("y")
    page.file_dock.close_tab(0)
    assert asked == ["Discard changes?"] and page.file_dock.count() == 1 and window.docked, "Keep editing: it stays"
    monkeypatch.setattr(file_editor, "ask_first", lambda *a, **k: asked.append(a[2]) or True)
    page.file_dock.close_tab(0)
    assert page.file_dock.count() == 0 and asked[-1] == "Discard changes?"


def test_quitting_asks_about_a_docked_file_with_changes_even_while_its_page_is_not_shown(setup, wait, monkeypatch):
    page, ws, *_ = setup
    window = open_file(page, ws, wait)
    window.toggle_dock()
    window.text.insertPlainText("y")
    asked = []
    monkeypatch.setattr(file_editor, "ask_first", lambda *a, **k: asked.append(a[2]) or False)
    assert not page.isVisible()
    assert page.may_quit() is False and asked == ["Discard changes?"]
    page.drop_changes()
    assert page.may_quit() is True


def test_escape_closes_nothing_in_a_tab(setup, wait):
    from PySide6.QtGui import QKeyEvent
    page, ws, *_ = setup
    window = open_file(page, ws, wait)
    window.toggle_dock()
    event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
    window.keyPressEvent(event)
    assert page.file_dock.count() == 1 and window.docked


def test_a_double_click_on_the_header_and_on_the_tab_dock_and_undock(setup, wait, qapp):
    page, ws, *_ = setup
    window = open_file(page, ws, wait)
    click = QMouseEvent(QEvent.Type.MouseButtonDblClick, QPointF(3, 3), QPointF(3, 3), Qt.MouseButton.LeftButton,
                        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    window.header.mouseDoubleClickEvent(click)
    assert window.docked
    page.show()
    page.resize(900, 700)
    qapp.processEvents()
    bar = page.file_dock.tabBar()
    spot = bar.tabRect(0).center()
    tab_click = QMouseEvent(QEvent.Type.MouseButtonDblClick, QPointF(spot), QPointF(bar.mapToGlobal(spot)),
                            Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QtWidgets.QApplication.sendEvent(bar, tab_click)
    assert wait(lambda: not window.docked, 10), "a double click on the tab undocks it"
    window.header.mouseDoubleClickEvent(click)
    assert window.docked
    window.dirty = False
    page.file_dock.close_tab(0)


def test_the_keyboard_docks_the_focused_file(setup, wait):
    page, ws, *_ = setup
    one = open_file(page, ws, wait)
    two = open_file(page, ws, wait, "b.txt", "bee")
    assert file_editor.DOCK_KEY == "Ctrl+Shift+D"
    keys = [s for s in one.findChildren(QShortcut) if s.key().toString() == "Ctrl+Shift+D"]
    assert len(keys) == 1 and keys[0].context() == Qt.ShortcutContext.WidgetWithChildrenShortcut
    keys[0].activated.emit()
    assert one.docked and not two.docked, "only the focused file's own key answers"
    one.toggle_dock()
    one.close()
    two.close()
    # every key of the editor answers for its own file only (several are in one window when docked)
    assert all(s.context() == Qt.ShortcutContext.WidgetWithChildrenShortcut for s in two.findChildren(QShortcut))


def test_the_right_click_menus_dock_and_undock(setup, wait, monkeypatch):
    page, ws, *_ = setup
    window = open_file(page, ws, wait)
    shown = []
    monkeypatch.setattr(widgets, "exec_dropped", lambda menu, position: shown.append([a.text() for a in menu.actions()]))
    window.header.customContextMenuRequested.emit(window.header.rect().center())
    assert shown[0][0] == "Dock"
    window.toggle_dock()
    window.header.customContextMenuRequested.emit(window.header.rect().center())
    assert shown[1][0] == "Undock"
    bar = page.file_dock.tabBar()
    bar.customContextMenuRequested.emit(bar.tabRect(0).center())
    assert shown[2][0] == "Undock" and "Cancel" in shown[2]
    window.dirty = False
    window.close()


def test_a_window_without_a_page_has_no_dock_button(tmp_path, qapp, wait):
    from sandbox_ai_app import files
    (tmp_path / "a.txt").write_text("x")
    window = file_editor.EditorWindow(None, files.Root(tmp_path), "a.txt", str(tmp_path / "a.txt"))
    assert window.header.button.isHidden() and "Dock" not in [e[0] for e in window.header_actions() if e]
    assert not [s for s in window.findChildren(QShortcut) if s.key().toString() == "Ctrl+Shift+D"]
    window.toggle_dock()  # (nothing)
    assert not window.docked
    window.dirty = False
    window.close()


def test_the_dock_does_not_make_the_page_taller_than_its_panes_need(setup, wait):
    page, ws, *_ = setup
    least = page.minimumSizeHint().height()
    window = open_file(page, ws, wait)
    window.toggle_dock()
    assert page.minimumSizeHint().height() <= least + file_dock.DOCK_MIN_HEIGHT + 40
    window.dirty = False
    page.file_dock.close_tab(0)
    assert page.minimumSizeHint().height() == least
