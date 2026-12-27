"""Views split in panes, again and again, whose panes are resized, moved, swapped and taken out (user 2026-12-26: "die
geteilte pane soll verschiebbar sein und es soll auch einen geteilten dateimanager pane geben"). The terminals
(terminal_panes.py) and the Files page (files_page_06_panes.py) both use it: what is the same for both is here, what a
pane is (a terminal, a file manager) and where one goes when it leaves its view (a tab, a window) is theirs (a Tree's
subclass).

A Tree puts splitters (Splitter) in the place of a view (its host's layout), each leaf a PaneFrame round one CONTENT
(the object the pane stands for: a terminal view, a file pane). A view without its panes is the BASE content alone
(the terminal of a tab), shown as it was; a tree without a base (the Files page) always has frames.

- The line between two panes (Handle) is drawn in the theme's border colour and filled with the accent colour while
  the mouse is over it or drags it; the resize cursor shows there, a drag resizes, a double click makes the panes of
  that splitter equal. No pane gets smaller than Tree.minimum, none collapses. Sizes stay while the panes live (a
  split takes half of the pane it splits, the others keep theirs).
- Each pane has a grip (Grip: six dots; shown while its view has more than one pane, or while it is out of the view it
  came from; or its title: TitleGrip, a file pane's). Dragged onto another pane it shows that pane's drop zones (Zones: its left, right, top or bottom half -
  the pane goes there - or its middle: the two are swapped; between two views, the edges only); a click on it, or its
  right click, has the pane's commands: Move left/right/up/down (move_why says why one cannot), Swap with... and
  what the kind adds (a new tab, a new window, back where it came from, close). Panes of the same KIND (the
  terminals of the app, the file panes of one Files page) go from one view to another: Tree.take, Tree.receive.
  While a pane is dragged over a tab bar that follow_drags watches, the tab under it is shown.
- KEYS: split right, split down, close the pane, the keyboard to the next pane - the same for every kind."""
from __future__ import annotations

import weakref

from PySide6.QtCore import QByteArray, QMimeData, QObject, QEvent, QPoint, QRect, QTimer, Qt
from PySide6.QtGui import QColor, QDrag, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QFrame, QLabel, QSplitter, QSplitterHandle, QToolButton, QVBoxLayout,
                               QWidget)
from shiboken6 import isValid

from . import theme
from .i18n import tr

RIGHT, DOWN, LEFT, UP, SWAP = "right", "down", "left", "up", "swap"
DIRECTIONS = (LEFT, RIGHT, UP, DOWN)
ORIENTATION = {RIGHT: Qt.Orientation.Horizontal, LEFT: Qt.Orientation.Horizontal, DOWN: Qt.Orientation.Vertical,
               UP: Qt.Orientation.Vertical}
BEFORE = (LEFT, UP)  # (a pane put there comes first in its splitter)
KEYS = {"right": "Ctrl+Shift+E", "down": "Ctrl+Shift+U", "close": "Ctrl+Shift+W", "next": "Ctrl+Shift+P"}
LEAVES_MAX = 12  # panes in one view at most
FRAME = 2  # px of a pane's border
HANDLE = 6  # px of the line between two panes (5 was hard to find: drawn in the window's colour it did not show)
GRIP = 18  # px of a pane's grip
EDGE = 0.3  # the part of a pane's width (height) at each side that is the drop zone of that side; the middle swaps
MIME = "application/x-sandbox-ai-pane"  # (a drag of a pane: only this app's own, while _dragging names it)
TAB_FOLLOW_MS = 450  # a pane dragged over a tab this long: the tab is shown

_trees = weakref.WeakSet()  # every Tree made (live ones: Tree.alive)
_dragging = None  # the PaneFrame dragged now, or None
_dropped = None  # (tree, frame, zone) the drag ended on, done once the drag is over


def exec_drag(drag):
    """The window system's drag (tests: replaced, as files_page.FilesPage.exec_drag is)."""
    return drag.exec(Qt.DropAction.MoveAction)


def trees(kind):
    """The live trees of KIND."""
    return [tree for tree in list(_trees) if tree.kind == kind and tree.alive()]


def dragging():
    return _dragging


# -- the line between two panes --

class Handle(QSplitterHandle):
    """The line between two panes: visible (a line in the border colour), the accent colour while the mouse is over
    it or drags it, the resize cursor; a double click makes the panes of its splitter equal."""

    def __init__(self, orientation, parent):
        super().__init__(orientation, parent)
        self.hovered = self.pressed = False
        self.setObjectName("paneHandle")
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.follow_cursor()
        self.setToolTip(tr("Drag to resize the panes; a double click makes them equal"))

    def follow_cursor(self):
        self.setCursor(Qt.CursorShape.SplitHCursor if self.orientation() == Qt.Orientation.Horizontal
                       else Qt.CursorShape.SplitVCursor)

    def changeEvent(self, event):  # noqa: N802 - Qt's name
        super().changeEvent(event)
        self.follow_cursor()

    def enterEvent(self, event):  # noqa: N802
        self.hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        self.hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):  # noqa: N802
        self.pressed = event.button() == Qt.MouseButton.LeftButton
        self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        self.pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        splitter = self.splitter()
        if isinstance(splitter, Splitter):
            splitter.equalize()
        event.accept()

    def paintEvent(self, _event):  # noqa: N802
        colors = theme.colors()
        painter = QPainter(self)
        rect = self.rect()
        if self.hovered or self.pressed:
            painter.fillRect(rect, QColor(colors["accent"]))
        else:
            painter.fillRect(rect, QColor(colors["window"]))
            painter.setPen(QPen(QColor(colors["border"]), 1))
            if self.orientation() == Qt.Orientation.Horizontal:
                x = rect.center().x()
                painter.drawLine(x, rect.top(), x, rect.bottom())
            else:
                y = rect.center().y()
                painter.drawLine(rect.left(), y, rect.right(), y)
        painter.end()


class Splitter(QSplitter):
    """A splitter of a pane tree: its handles are Handles, no pane collapses."""

    def __init__(self, orientation, parent=None):
        super().__init__(orientation, parent)
        self.setObjectName("paneSplitter")
        self.setChildrenCollapsible(False)
        self.setHandleWidth(HANDLE)

    def createHandle(self):  # noqa: N802 - Qt's name
        return Handle(self.orientation(), self)

    def equalize(self):
        """Its panes of equal size (the room they have together)."""
        sizes = self.sizes()
        count, total = len(sizes), sum(sizes)
        if count < 2 or total <= 0:
            return False
        self.setSizes([total // count + (1 if index < total % count else 0) for index in range(count)])
        return True


# -- a pane --

class Grabbing:
    """What makes a widget a pane's grip (Grip, TitleGrip): dragged, the pane moves (Tree.drag); a click or the right
    click opens its commands. FRAME: the frame it is the grip of now (Tree.make_frame, show_grips)."""
    hides = True  # (shown while its view has more than one pane: Tree.show_grips; a title always shows)

    def grab_setup(self):
        self.frame = None
        self.pressed_at = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if self.hides:
            self.setAccessibleName(tr("Move pane"))
        else:  # (a title keeps its text as its name)
            self.setAccessibleDescription(tr("Move pane"))
        self.setToolTip(tr("Drag onto another pane to move this one there (its edge: beside it; its middle: the two "
                           "swap); a click shows the pane's commands"))

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.pressed_at = event.position().toPoint()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        at = self.pressed_at
        if at is not None and (event.position().toPoint() - at).manhattanLength() >= \
                QApplication.startDragDistance():
            self.pressed_at = None
            frame = self.frame
            if frame is not None and isValid(frame) and frame.tree is not None:
                frame.tree.drag(frame)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        if self.pressed_at is not None and event.button() == Qt.MouseButton.LeftButton:
            self.pressed_at = None
            self.menu(event.position().toPoint())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event):  # noqa: N802
        self.menu(event.pos())
        event.accept()

    def menu(self, position=None):
        """The pane's commands (Tree.entries) below the grip."""
        frame = self.frame
        if frame is None or not isValid(frame) or frame.tree is None:
            return None
        from .widgets import context_menu, exec_dropped
        frame.tree.focus(frame)  # (the commands act on the pane with the keyboard: this one)
        menu = context_menu(self, frame.tree.entries(frame))
        return exec_dropped(menu, self.mapToGlobal(position if position is not None else QPoint(0, self.height())))


class Grip(Grabbing, QToolButton):
    """The grip of a pane: six dots. Made by the tree for its frame (an overlay at its top right), or by the content
    for a place of its own (a shell's header: FRAME then names the frame it is in now)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("paneGrip")
        self.setAutoRaise(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedSize(GRIP, GRIP)
        self.grab_setup()
        self.paint_icon()
        self.hide()

    def paint_icon(self):
        from . import button_icons
        self.setIcon(button_icons.icon("grip", theme.colors()["secondary"], GRIP - 4))

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.Type.PaletteChange, QEvent.Type.StyleChange):
            self.paint_icon()


class TitleGrip(Grabbing, QLabel):
    """A pane's title as its grip (a file pane: "Sandbox", "Files on:" - a grip beside it made the page wider than a
    small screen): always shown, the hand cursor over it, dragged or clicked as a Grip."""
    hides = False

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setObjectName("paneTitleGrip")
        self.grab_setup()


class PaneFrame(QFrame):
    """One leaf of a tree: a border (the accent colour while it has the keyboard) round its CONTENT's WIDGET (a
    terminal's web view, a terminal, a file pane), and its grip."""

    def __init__(self, content, widget, name="terminalPane", tree=None, minimum=(0, 0), margin=FRAME):
        super().__init__()
        self.setObjectName(name)
        self.content = content  # what the pane stands for (a TerminalView, a file pane)
        self.widget = widget  # what sits in the frame
        self.tree = tree
        self.grip = None
        self.setProperty("focused", False)
        if any(minimum):
            self.setMinimumSize(*minimum)  # (its own: a content wider than that is cut, the window never grows)
        column = QVBoxLayout(self)
        column.setContentsMargins(margin, margin, margin, margin)  # (inside its border)
        column.setSpacing(0)
        column.addWidget(widget)

    @property
    def terminal(self):  # (terminal_panes' name of the content)
        return self.content

    @terminal.setter
    def terminal(self, value):
        self.content = value

    def mark(self, focused):
        if bool(self.property("focused")) != focused:
            self.setProperty("focused", focused)
            self.style().unpolish(self)
            self.style().polish(self)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self.seat_grip()

    def seat_grip(self):
        """A grip of the frame's own (an overlay) at its top right corner, above what it holds."""
        grip = self.grip
        if grip is not None and isValid(grip) and grip.parentWidget() is self:
            grip.move(max(0, self.width() - grip.width() - FRAME - 14), FRAME + 2)  # (left of a scroll bar)
            grip.raise_()


class Zones(QWidget):
    """The drop zones over one pane FRAME of TREE (or, FRAME None, over the view of a tree without panes) while a pane
    is dragged: the half of it at the side the pointer is nearest, or - within the same tree - its middle (the two
    swap), filled in the accent colour; dropped there, the pane goes there (drop). A pane that cannot come here (the
    other view is full, the pane cannot leave its own) is not taken, and the view's status says why."""

    def __init__(self, tree, frame, over):
        super().__init__(over)
        self.tree, self.frame, self.zone, self.said = tree, frame, None, None
        self.setObjectName("paneZones")
        self.setAcceptDrops(True)
        self.setGeometry(over.rect())
        self.raise_()
        self.show()

    @staticmethod
    def source(event):
        mime = event.mimeData()
        return _dragging if mime is not None and mime.hasFormat(MIME) and _dragging is not None and \
            isValid(_dragging) else None

    def zone_at(self, point):
        source = _dragging
        if source is None or source is self.frame or self.width() <= 0 or self.height() <= 0:
            return None
        x, y = point.x() / self.width(), point.y() / self.height()
        if source.tree is self.tree and self.frame is not None and EDGE < x < 1 - EDGE and EDGE < y < 1 - EDGE:
            return SWAP
        nearest = {LEFT: x, RIGHT: 1 - x, UP: y, DOWN: 1 - y}
        return min(nearest, key=nearest.get)

    def why(self, source):
        if source.tree is self.tree:
            return None
        return self.tree.accepts(source.tree, source) or source.tree.may_leave(source)

    def follow(self, event):
        source = self.source(event)
        zone = self.zone_at(event.position().toPoint()) if source is not None else None
        why = self.why(source) if zone is not None else None
        if why is not None:
            zone = None
            if why != self.said:
                self.said = why
                self.tree.say(why)
        if zone != self.zone:
            self.zone = zone
            self.update()
        if zone is None:
            event.ignore()
        else:
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        return zone

    def dragEnterEvent(self, event):  # noqa: N802
        if self.source(event) is None:
            event.ignore()
            return
        self.follow(event)
        event.accept()  # (the moves over it follow; the zone decides whether a drop is taken)

    def dragMoveEvent(self, event):  # noqa: N802
        self.follow(event)

    def dragLeaveEvent(self, event):  # noqa: N802
        self.zone = None
        self.update()
        event.accept()

    def dropEvent(self, event):  # noqa: N802
        global _dropped
        zone = self.follow(event)
        self.zone = None
        self.update()
        if zone is None:
            event.ignore()
            return
        _dropped = (self.tree, self.frame, zone)  # (done once the drag is over: Tree.drag)
        event.accept()

    def area(self, zone):
        rect = self.rect()
        width, height = rect.width(), rect.height()
        return {LEFT: QRect(0, 0, width // 2, height), RIGHT: QRect(width - width // 2, 0, width // 2, height),
                UP: QRect(0, 0, width, height // 2), DOWN: QRect(0, height - height // 2, width, height // 2),
                SWAP: rect.adjusted(width // 6, height // 6, -width // 6, -height // 6)}.get(zone)

    def paintEvent(self, _event):  # noqa: N802
        area = self.area(self.zone) if self.zone is not None else None
        if area is None:
            return
        accent = QColor(theme.colors()["accent"])
        painter = QPainter(self)
        fill = QColor(accent)
        fill.setAlpha(80)
        painter.fillRect(area, fill)
        painter.setPen(QPen(accent, 2))
        painter.drawRect(area.adjusted(1, 1, -1, -1))
        painter.end()


def drop(source, tree, frame, zone):
    """The pane SOURCE (a PaneFrame) dropped at ZONE of FRAME of TREE (FRAME None: the view of a tree without panes):
    moved or swapped within its own tree, else taken from its tree into TREE. True when it moved."""
    if source is None or not isValid(source) or source.tree is None or not tree.alive():
        return False
    home = source.tree
    if home is tree:
        if frame is None or frame is source or not isValid(frame):
            return False
        return tree.swap(source, frame) if zone == SWAP else tree.move(source, frame, zone)
    why = tree.accepts(home, source) or home.may_leave(source)
    if why is not None:
        tree.say(why)
        return False
    content = home.take(source)
    if content is None:
        return False
    return tree.receive(content, frame if frame is not None and isValid(frame) else None,
                        RIGHT if zone == SWAP else zone)


class TabFollow(QObject):
    """A pane dragged over a tab of the tab bar it watches: that tab is shown after TAB_FOLLOW_MS (its panes' drop zones
    are there to drop on)."""

    def __init__(self, tabs):
        super().__init__(tabs)
        self.tabs, self.index = tabs, -1
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(TAB_FOLLOW_MS)
        self.timer.timeout.connect(self.show_tab)
        bar = tabs.tabBar()
        bar.setAcceptDrops(True)
        bar.installEventFilter(self)

    def show_tab(self):
        if isValid(self.tabs) and 0 <= self.index < self.tabs.count():
            self.tabs.setCurrentIndex(self.index)

    def eventFilter(self, watched, event):  # noqa: N802
        kind = event.type()
        if kind in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
            if Zones.source(event) is None:
                return False
            index = watched.tabAt(event.position().toPoint())
            if index != self.index:
                self.index = index
                self.timer.start()
            event.accept()  # (moves over the bar follow; a drop on it is no drop)
            if kind == QEvent.Type.DragMove:
                event.setDropAction(Qt.DropAction.IgnoreAction)
            return True
        if kind in (QEvent.Type.DragLeave, QEvent.Type.Drop):
            self.timer.stop()
            self.index = -1
            if kind == QEvent.Type.Drop and Zones.source(event) is not None:
                event.ignore()
                return True
        return False


def follow_drags(tabs):
    """The tab under a pane being dragged over the tab bar of TABS (a QTabWidget) is shown (TabFollow)."""
    return TabFollow(tabs)


# -- the tree --


class FocusFollow(QObject):
    """The application's focusChanged for one Tree: its pane with the keyboard marked. The tree is held weakly - the
    application's signal outlives every window, and a handler that named its tree kept a closed window with its
    backend and all its pages in memory (test_performance: a closed window goes entirely)."""

    def __init__(self, tree, parent):
        super().__init__(parent)
        self.tree = weakref.ref(tree)

    def follow(self, _old, _new):
        tree = self.tree()
        if tree is not None and tree.alive():
            tree.mark()

class Tree:
    """The panes of one view: a root splitter (or one frame) in the place of what its HOST's layout showed. Subclasses
    say what a pane is (the hooks below)."""
    kind = "panes"  # trees of one kind take each other's panes
    frame_name = "terminalPane"  # (the frames' object name: their border in the theme)
    minimum = (160, 80)  # px a pane keeps at least
    margin = FRAME  # px between a pane's border and what it holds

    def __init__(self):
        self.root, self.frames, self.parked, self.last = None, [], [], None
        self.handler = None
        self.alone = False  # the base content is all that is left (a plain view again)
        _trees.add(self)

    # -- what a subclass says --

    def host(self):
        """The widget whose layout holds the root."""
        raise NotImplementedError

    def layout(self):
        return self.host().layout()

    def base(self):
        """The content shown without frames while it is alone (a tab's terminal), or None (always framed)."""
        return None

    def base_widget(self):
        """The widget of the base content (what start() frames, what settle() puts back)."""
        return None

    def alive(self):
        return isValid(self.host())

    def focus_widget(self, frame):
        """What gets the keyboard when FRAME is chosen."""
        return frame.widget

    def say(self, text):
        """TEXT where this view says what happened (its status line)."""

    def title(self, frame):
        """What FRAME's pane is called in a menu (Swap with...)."""
        return ""

    def accepts(self, source, frame):
        """Why the pane FRAME of the tree SOURCE cannot come into this tree (a sentence), or None."""
        if source.kind != self.kind:
            return tr("Only a pane of the same kind can go there")
        if self.count() >= LEAVES_MAX:
            return tr("{count} panes are open here: close one first.", count=LEAVES_MAX)
        return None

    def may_leave(self, frame):
        """Why the pane FRAME cannot leave this tree for another (a sentence), or None."""
        return None

    def take(self, frame):
        """FRAME's content out of this tree for another (kept alive, its widget out of the frame); None if it cannot."""
        if frame not in self.frames:
            return None
        self.detach(frame)
        content, widget = frame.content, frame.widget
        self.release(frame)
        frame.layout().removeWidget(widget)
        widget.hide()
        widget.setParent(self.host())  # (never left to Python: its wrapper going would delete it)
        frame.hide()
        frame.deleteLater()
        self.settle()
        self.left_tree(content)
        return content

    def left_tree(self, content):
        """CONTENT went to another tree (take): what the view does then (a view left without panes closes)."""

    def receive(self, content, target, zone):
        """CONTENT (taken from another tree) as a pane at ZONE of TARGET (None: beside the pane with the keyboard)."""
        frame = self.make_frame(content, content)
        return self.put(frame, target, zone)

    def entries(self, frame):
        """The pane's commands (its grip's menu): moves and swap; a subclass adds its own."""
        return self.move_entries(frame)

    def grip_for(self, frame):
        """FRAME's grip: one of its own, at its top right (a subclass may seat the content's own)."""
        grip = Grip(frame)
        return grip

    # -- looking --

    def count(self):
        return len(self.frames)

    def leaves(self):
        """The frames in the order they are on the screen (left to right, top to bottom)."""
        found = []

        def walk(widget):
            if isinstance(widget, PaneFrame):
                found.append(widget)
            elif isinstance(widget, QSplitter):
                for index in range(widget.count()):
                    walk(widget.widget(index))
        if self.root is not None:
            walk(self.root)
        return found

    def contents(self):
        return [frame.content for frame in self.frames]

    def frame_of(self, content):
        return next((frame for frame in self.frames if frame.content is content), None)

    def focused(self):
        """The frame that has the keyboard now, else the one that had it last, else the first."""
        widget = QApplication.focusWidget()
        for frame in self.frames:
            if widget is not None and isValid(frame) and (frame is widget or frame.isAncestorOf(widget)):
                self.last = frame
                return frame
        if self.last in self.frames:
            return self.last
        leaves = self.leaves()
        return leaves[0] if leaves else None

    def body(self):
        """What the view shows in the place of its base widget (what a host hides and shows)."""
        return self.root if self.root is not None else self.base_widget()

    def detached(self):
        """Whether this tree's panes are out of the view they came from (a tab or window of their own): their grips
        show also when they are alone, so they can be dragged back."""
        return False

    # -- building --

    def make_frame(self, content, widget):
        frame = PaneFrame(content, widget, self.frame_name, self, self.minimum, self.margin)
        frame.grip = self.grip_for(frame)
        frame.grip.frame = frame
        frame.seat_grip()
        return frame

    def release(self, frame):
        """FRAME's grip is no longer its (it leaves the tree): hidden, the frame forgotten."""
        grip = frame.grip
        if grip is not None and isValid(grip):
            if grip.hides:
                grip.hide()
            if grip.frame is frame:
                grip.frame = None

    def start(self):
        """The first split: the base widget goes into a frame, in the place it had."""
        if self.root is not None:
            return
        view, layout = self.base_widget(), self.layout()
        place, hidden = layout.indexOf(view), view.isHidden()
        frame = self.make_frame(self.base(), view)
        layout.insertWidget(place, frame, 1)
        view.show()
        frame.setHidden(hidden)
        self.frames.append(frame)
        self.root = frame
        self.alone = False
        self.watch()
        self.show_grips()

    def seed(self, root):
        """ROOT (a frame or splitter of frames made with make_frame) as the tree's root, at the end of the host's
        layout (a tree without a base)."""
        self.root = root
        self.frames = [frame for frame in self.walk(root)]
        self.layout().addWidget(root, 1)
        self.watch()
        self.show_grips()

    @staticmethod
    def walk(widget):
        if isinstance(widget, PaneFrame):
            yield widget
        elif isinstance(widget, QSplitter):
            for index in range(widget.count()):
                yield from Tree.walk(widget.widget(index))

    def watch(self):
        """The frame that has the keyboard is marked (the application's focus changes)."""
        if self.handler is not None:
            return
        self.handler = FocusFollow(self, self.host())
        QApplication.instance().focusChanged.connect(self.handler.follow)

    def mark(self):
        """The border of the pane with the keyboard (none is marked while the view has a single pane)."""
        current = self.focused() if self.count() > 1 else None
        for frame in self.frames:
            if isValid(frame):
                frame.mark(frame is current)

    def show_grips(self):
        shown = self.count() > 1 or (self.count() == 1 and self.detached())
        for frame in self.frames:
            grip = frame.grip
            if grip is not None and isValid(grip):
                grip.frame = frame
                if grip.hides:
                    grip.setVisible(shown)
                frame.seat_grip()

    def replace(self, old, new):
        """NEW in the place of OLD (a widget of the host's layout or of a splitter) - its size and its place kept."""
        hidden = old.isHidden()
        parent = old.parentWidget()
        if isinstance(parent, QSplitter) and self.inside(parent):
            parent.replaceWidget(parent.indexOf(old), new)
        else:
            layout = self.layout()
            layout.replaceWidget(old, new)
            layout.setStretchFactor(new, 1)
        new.setVisible(not hidden)
        if self.root is old:
            self.root = new

    def inside(self, widget):
        """Whether WIDGET is the root or below it (a splitter of this tree, never one round the host)."""
        root = self.root
        return root is not None and (widget is root or root.isAncestorOf(widget))

    def put(self, frame, target, zone):
        """FRAME (made for this tree, not in it yet) at ZONE (LEFT, RIGHT, UP, DOWN) of the pane TARGET (None: the one
        with the keyboard, or - no panes yet - the base's): it takes half of TARGET's room. In a splitter of the same
        direction it becomes TARGET's neighbour there, else TARGET and it share a new splitter in TARGET's place."""
        if self.root is None:
            if self.base() is not None:
                self.start()
            else:
                frame.tree = self
                self.frames.append(frame)
                self.root = frame
                self.layout().addWidget(frame, 1)
                frame.widget.show()
                frame.show()
                self.watch()
                self.show_grips()
                self.focus(frame)
                return frame.content
        if target is None or target not in self.frames:
            target = self.focused()
        frame.tree = self
        orientation, before = ORIENTATION[zone], zone in BEFORE
        parent = target.parentWidget()
        if isinstance(parent, Splitter) and self.inside(parent) and parent.orientation() == orientation:
            index, sizes = parent.indexOf(target), parent.sizes()
            half = sizes[index] // 2
            at = index if before else index + 1
            parent.insertWidget(at, frame)
            sizes[index] -= half
            sizes.insert(at, half)
            parent.setSizes(sizes)
        else:
            splitter = Splitter(orientation, self.host())  # (a parent: the C++ side owns it, replaceWidget does not)
            self.replace(target, splitter)
            for widget in ((frame, target) if before else (target, frame)):
                splitter.addWidget(widget)
            splitter.setSizes([1000, 1000])
        self.frames.append(frame)
        frame.widget.show()
        frame.show()
        target.show()
        self.show_grips()
        self.focus(frame)
        return frame.content

    def insert(self, target_content, content, where, widget=None):
        """CONTENT (its WIDGET: itself by default) as a new pane beside (RIGHT) or below (DOWN) the pane of
        TARGET_CONTENT (the one with the keyboard when it has none)."""
        if self.root is None and self.base() is not None:
            self.start()
        frame = self.make_frame(content, widget if widget is not None else content)
        return self.put(frame, self.frame_of(target_content), where)

    def focus(self, frame):
        if frame is None or not isValid(frame):
            return
        self.last = frame
        widget = self.focus_widget(frame)
        if widget is not None and isValid(widget):
            widget.setFocus(Qt.FocusReason.OtherFocusReason)
        self.mark()

    def next(self, step=1):
        """The keyboard to the next (STEP 1) or previous (-1) pane."""
        leaves = self.leaves()
        if len(leaves) < 2:
            return
        current = self.focused()
        at = leaves.index(current) if current in leaves else 0
        self.focus(leaves[(at + step) % len(leaves)])

    # -- moving --

    def path(self, frame):
        """[(splitter, index of the child on the way to FRAME)] from FRAME's own splitter up to the root."""
        found, child, parent = [], frame, frame.parentWidget()
        while isinstance(parent, QSplitter) and self.inside(parent):
            found.append((parent, parent.indexOf(child)))
            if parent is self.root:
                break
            child, parent = parent, parent.parentWidget()
        return found

    def move_why(self, frame, direction):
        """Why FRAME cannot move one place towards DIRECTION (a sentence), or None."""
        if frame not in self.frames or self.count() < 2:
            return tr("There is no other pane here")
        orientation, step = ORIENTATION[direction], -1 if direction in BEFORE else 1
        for splitter, index in self.path(frame):
            if splitter.orientation() == orientation and 0 <= index + step < splitter.count():
                return None
        root, parent = self.root, frame.parentWidget()
        if parent is root and isinstance(root, QSplitter) and root.orientation() == orientation:
            return {LEFT: tr("The pane is at the left edge already"),
                    RIGHT: tr("The pane is at the right edge already"),
                    UP: tr("The pane is at the top already"),
                    DOWN: tr("The pane is at the bottom already")}[direction]
        return None

    def move_to(self, frame, direction):
        """FRAME one place towards DIRECTION: before (after) its neighbour in the nearest splitter of that direction -
        out of the column (row) it is in, when it is in one -, else to that edge of the whole view."""
        if self.move_why(frame, direction) is not None:
            return False
        orientation, step = ORIENTATION[direction], -1 if direction in BEFORE else 1
        for splitter, index in self.path(frame):
            if splitter.orientation() != orientation or not 0 <= index + step < splitter.count():
                continue
            if splitter.widget(index) is frame:  # (its neighbour in its own splitter: the two change places)
                sizes = splitter.sizes()
                splitter.insertWidget(index + step, frame)
                sizes[index], sizes[index + step] = sizes[index + step], sizes[index]
                splitter.setSizes(sizes)
            else:  # (out of its column: a column of its own beside it, towards DIRECTION)
                self.detach(frame)
                if not isValid(splitter):
                    return False
                own = splitter.widget(index)
                self.frames.append(frame)
                frame.tree = self
                sizes = splitter.sizes()
                half = sizes[index] // 2
                at = index if step < 0 else index + 1
                splitter.insertWidget(at, frame)
                sizes[index] -= half
                sizes.insert(at, half)
                splitter.setSizes(sizes)
                frame.show()
                frame.widget.show()
                own.show()
            self.after_move(frame)
            return True
        # (at that edge of its splitters: to the edge of the whole view, the height (width) of all of it)
        self.detach(frame)
        root = self.root
        splitter = Splitter(orientation, self.host())
        self.replace(root, splitter)
        for widget in ((frame, root) if step < 0 else (root, frame)):
            splitter.addWidget(widget)
        splitter.setSizes([1000, 2000] if step < 0 else [2000, 1000])
        self.frames.append(frame)
        frame.tree = self
        frame.show()
        frame.widget.show()
        root.show()
        self.after_move(frame)
        return True

    def move(self, frame, target, zone):
        """FRAME to ZONE (LEFT, RIGHT, UP, DOWN) of the pane TARGET of this tree (a drop of its grip there)."""
        if frame is target or frame not in self.frames or target not in self.frames:
            return False
        self.detach(frame)
        if not isValid(target):
            return False
        self.put(frame, target, zone)
        self.after_move(frame)
        return True

    def swap(self, one, other):
        """The panes ONE and OTHER change places (each takes the other's size)."""
        if one is other or one not in self.frames or other not in self.frames:
            return False
        first, second = one.parentWidget(), other.parentWidget()
        if not (isinstance(first, QSplitter) and isinstance(second, QSplitter)):
            return False
        holders = (QWidget(), QWidget())
        at_one, at_other = first.indexOf(one), second.indexOf(other)
        first.replaceWidget(at_one, holders[0])
        second.replaceWidget(at_other, holders[1])
        first.replaceWidget(first.indexOf(holders[0]), other)
        second.replaceWidget(second.indexOf(holders[1]), one)
        for holder in holders:
            holder.hide()
            holder.deleteLater()
        for frame in (one, other):
            frame.show()
            frame.widget.show()
        self.after_move(one)
        return True

    def after_move(self, frame):
        self.show_grips()
        self.focus(frame)

    def swap_choices(self, frame):
        return [(index, self.title(other) or tr("Pane {number}", number=index + 1))
                for index, other in enumerate(self.leaves()) if other is not frame]

    def swap_with(self, frame, parent=None):
        """Swap with...: the pane to change places with FRAME - the other one at once when there are two, else asked."""
        leaves = self.leaves()
        others = [other for other in leaves if other is not frame]
        if not others:
            return False
        if len(others) == 1:
            return self.swap(frame, others[0])
        from .widgets import choose
        chosen = choose(parent or frame, tr("Swap with"), tr("Which pane takes this pane's place?"),
                        self.swap_choices(frame))
        if chosen is None or not isValid(frame) or frame not in self.frames:
            return False
        leaves = self.leaves()
        return 0 <= chosen < len(leaves) and self.swap(frame, leaves[chosen])

    def move_entries(self, frame):
        """(text, enabled, why, callback, tip) of Move left/right/up/down and Swap with..."""
        found = []
        for direction, text in ((LEFT, tr("Move left")), (RIGHT, tr("Move right")), (UP, tr("Move up")),
                                (DOWN, tr("Move down"))):
            why = self.move_why(frame, direction)
            found.append((text, why is None, why, lambda d=direction: self.move_to(frame, d),
                          tr("Or drag the pane's grip onto another pane")))
        why = None if self.count() > 1 else tr("There is no other pane here")
        found.append((tr("Swap with…"), why is None, why, lambda: self.swap_with(frame),
                      tr("This pane and another change places")))
        return found

    # -- dragging --

    def targets(self):
        """[(frame or None, the widget its zones cover)]: every pane, or the base's view of a tree without panes."""
        if self.root is None:
            widget = self.base_widget()
            return [(None, widget)] if widget is not None and isValid(widget) else []
        return [(frame, frame) for frame in self.frames if isValid(frame)]

    def drag(self, frame):
        """FRAME dragged by its grip: every pane of its kind shows its drop zones until the drag ends; the drop is
        done then (drop)."""
        global _dragging, _dropped
        if _dragging is not None or frame not in self.frames:
            return False
        mime = QMimeData()
        mime.setData(MIME, QByteArray(self.kind.encode("utf-8", "replace")))
        drag = QDrag(frame.grip if frame.grip is not None and isValid(frame.grip) else frame)
        drag.setMimeData(mime)
        picture = frame.grab()
        if not picture.isNull() and picture.width() > 240:
            picture = picture.scaledToWidth(240, Qt.TransformationMode.SmoothTransformation)
        if not picture.isNull():
            drag.setPixmap(picture)
            drag.setHotSpot(QPoint(picture.width() // 2, 10))
        _dragging, _dropped = frame, None
        overlays = [Zones(tree, target, over) for tree in trees(self.kind) for target, over in tree.targets()]
        try:
            exec_drag(drag)
        finally:
            _dragging = None
            for overlay in overlays:
                if isValid(overlay):
                    overlay.hide()
                    overlay.setParent(None)
                    overlay.deleteLater()
        done, _dropped = _dropped, None
        if done is None:
            return False
        tree, target, zone = done
        return drop(frame, tree, target, zone)

    # -- going --

    def detach(self, frame):
        """FRAME out of the splitters (alive, hidden, under the host): a splitter left with one child gives its place to
        it."""
        if frame not in self.frames:
            return
        self.frames.remove(frame)
        if self.last is frame:
            self.last = None
        splitter = frame.parentWidget()
        host = self.host()
        if frame is self.root or not isinstance(splitter, QSplitter) or not self.inside(splitter):
            if frame is self.root:
                self.layout().removeWidget(frame)
            self.root = None
            frame.hide()
            frame.setParent(host)
            return
        frame.hide()
        frame.setParent(host)  # (never left to Python: its wrapper going would delete what it holds)
        if splitter.count() == 1:
            only = splitter.widget(0)
            hidden = splitter.isHidden()
            only.setParent(host)
            outer = splitter.parentWidget()
            if isinstance(outer, QSplitter) and splitter is not self.root:
                outer.replaceWidget(outer.indexOf(splitter), only)
            else:
                layout = self.layout()
                layout.replaceWidget(splitter, only)
                layout.setStretchFactor(only, 1)
                self.root = only
            only.setVisible(not hidden)
            splitter.hide()
            splitter.setParent(host)
            splitter.deleteLater()

    def remove(self, frame):
        """FRAME out of the tree (its content is the caller's to end). A splitter left with one child gives its place
        to it; a view left with its base alone gets its base widget back."""
        if frame not in self.frames:
            return
        self.detach(frame)
        self.release(frame)
        self.park(frame)
        self.settle()

    def park(self, frame):
        """A frame that left the tree: the base's frame is kept (hidden under the host: its widget is used all over),
        another frame goes; its content's widget is for the caller to delete."""
        if frame.content is self.base():
            frame.hide()
            frame.setParent(self.host())
            frame.hide()
            self.parked.append(frame)
        else:
            frame.widget.hide()
            frame.widget.setParent(self.host())  # (its closer deletes it)
            frame.hide()
            frame.deleteLater()

    def settle(self):
        """One frame left and it is the base: a plain view again (its base widget back in its place)."""
        base = self.base()
        if base is not None and self.count() == 1 and self.frames[0].content is base:
            frame, view, layout = self.frames[0], self.base_widget(), self.layout()
            hidden = frame.isHidden()
            self.release(frame)
            frame.layout().removeWidget(view)
            layout.replaceWidget(frame, view)
            layout.setStretchFactor(view, 1)
            view.setVisible(not hidden)
            frame.hide()
            frame.setParent(self.host())
            frame.deleteLater()
            self.frames.clear()
            self.root = None
            self.alone = True
        else:
            self.mark()
            self.show_grips()
