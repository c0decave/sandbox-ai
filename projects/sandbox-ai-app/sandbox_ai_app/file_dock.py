"""Files docked into the Files page (user 2026-12-13: "der dateimanager scheint fenster kein maximize und minimize and
docking feature zu geben. z.b. bei markdowns aber auch anderen dateien").

A file the File manager opens - text, hex, rendered Markdown (file_editor.EditorWindow) - is a window of its own with a
minimize and a maximize button. Its header's Dock button (Ctrl+Shift+D, a double click on the header, its right click)
puts the very same widget into a tab of the dock below the Files page's panes: its text, its undo stack and its
changes stay, nothing is read or asked again. Several files are several tabs; the tab's [x] and Ctrl+W close one as its
Cancel does (asking only about changes not saved, as before). Undock - the same button and key, a double click on the
tab, its right click - makes it a window again, at the size and place it had. The dock is not there while it is empty."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QRect, QTimer, Qt
from PySide6.QtWidgets import QTabWidget
from shiboken6 import isValid

from . import browser_tabs
from .files import printable
from . import widgets

# The share of the page's height the dock takes when the first file is docked (the panes keep the rest).
DOCK_SHARE = 0.45
DOCK_MIN_HEIGHT = 120  # px: the least height of the dock (the page's own least height does not grow by it)


class FileDock(QTabWidget):
    """The tabs of the docked files of one Files page PAGE, below its panes (in the splitter SPLIT the page makes)."""

    def __init__(self, page):
        super().__init__()
        self.page, self.split = page, None
        self.setObjectName("fileDock")
        widgets.inset_close_tabs(self)  # (the [x] inside its tab, as the Terminals page's tabs)
        self.setTabsClosable(True)
        self.setDocumentMode(True)
        self.setMovable(True)
        self.tabCloseRequested.connect(self.close_tab)
        bar = self.tabBar()
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        bar.customContextMenuRequested.connect(self.tab_menu)
        bar.installEventFilter(self)
        self.hide()  # (until a file is docked)

    def minimumSizeHint(self):  # noqa: N802 - Qt's name
        hint = super().minimumSizeHint()
        hint.setHeight(min(hint.height(), DOCK_MIN_HEIGHT))
        hint.setWidth(min(hint.width(), 200))
        return hint

    # -- docking --

    def docked(self):
        return [self.widget(index) for index in range(self.count())]

    def dock(self, editor):
        """The file EDITOR (a window) into a tab here: the same widget, shown in the tab, chosen."""
        if editor.docked or not isValid(editor):
            return None
        if editor.isVisible():
            editor.floating = QRect(editor.geometry())
        else:
            editor.floating = QRect(editor.x(), editor.y(), editor.width(), editor.height())
        editor.hide()
        editor.setParent(self, Qt.WindowType.Widget)
        editor.set_docked(True)
        index = self.addTab(editor, self.title_of(editor))
        self.setTabToolTip(index, printable(editor.shown))
        if not getattr(editor, "follows_title", False):
            editor.follows_title = True
            editor.windowTitleChanged.connect(lambda _text, e=editor: self.retitle(e))
        first = not self.isVisible()
        self.setCurrentIndex(index)
        editor.show()
        self.show_dock(first)
        self.reveal(editor)
        return index

    def undock(self, editor):
        """The file EDITOR out of its tab into a window of its own, where and as large as it was."""
        index = self.indexOf(editor)
        if index < 0:
            return None
        self.removeTab(index)
        editor.setParent(self.page, editor_flags())
        editor.set_docked(False)
        rect = editor.floating
        if rect is not None:
            editor.setGeometry(rect)
        browser_tabs.raise_window(editor, self.page)
        if rect is not None:  # (the rule that places a window as it is shown may have placed it: it was moved by hand)
            QTimer.singleShot(0, editor, lambda: editor.docked or editor.setGeometry(rect))
        editor.setFocus(Qt.FocusReason.OtherFocusReason)
        return editor

    def release(self, editor):
        """The tab of EDITOR, which closes, removed at once."""
        index = self.indexOf(editor)
        if index >= 0:
            self.removeTab(index)

    def reveal(self, editor):
        """The tab of EDITOR shown: the Files page in the window, the tab chosen, the keyboard in its text."""
        window = self.page.window()
        show_page = getattr(window, "show_page", None)
        if show_page is not None and not self.page.isVisible():
            show_page("files", raise_window=False)
        self.setCurrentWidget(editor)
        view = getattr(editor, "stack", None)
        focus = view.currentWidget() if view is not None else editor
        (focus or editor).setFocus(Qt.FocusReason.OtherFocusReason)

    def show_dock(self, first):
        """The dock shown below the panes - the first time with its share of the page's height."""
        self.show()
        split = self.split
        if first and split is not None and split.height() > 0:
            total = split.height()
            split.setSizes([int(total * (1 - DOCK_SHARE)), int(total * DOCK_SHARE)])

    def tabRemoved(self, index):  # noqa: N802 - Qt's name
        super().tabRemoved(index)
        if self.count() == 0:
            self.hide()

    # -- the tabs --

    @staticmethod
    def title_of(editor):
        return editor.windowTitle() or printable(editor.name)

    def retitle(self, editor):
        index = self.indexOf(editor) if isValid(editor) else -1
        if index >= 0:
            self.setTabText(index, self.title_of(editor))

    def close_tab(self, index):
        editor = self.widget(index)
        if editor is not None:
            editor.cancel()  # (asks about changes not saved, as its Cancel does)

    def tab_menu(self, position):
        bar = self.tabBar()
        editor = self.widget(bar.tabAt(position))
        if editor is None:
            return
        widgets.exec_dropped(widgets.context_menu(self, editor.header_actions()), bar.mapToGlobal(position))

    def eventFilter(self, watched, event):  # noqa: N802 - Qt's name
        """A double click on a tab takes its file out into a window."""
        if watched is self.tabBar() and event.type() == QEvent.Type.MouseButtonDblClick \
                and event.button() == Qt.MouseButton.LeftButton:
            editor = self.widget(self.tabBar().tabAt(event.position().toPoint()))
            if editor is not None:
                QTimer.singleShot(0, self, lambda e=editor: isValid(e) and e.docked and self.undock(e))
                return True
        return super().eventFilter(watched, event)


def editor_flags():
    from .file_editor import WINDOW_FLAGS
    return WINDOW_FLAGS
