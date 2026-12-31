"""A part of files_page.py (see FILES_PAGE_PARTS: the parts run in its namespace, in order, as if their text stood in it). A mixin of FilesPage: its panes split, moved and taken out like the terminals' (pane_tree.py)."""
from __future__ import annotations

from PySide6.QtWidgets import QTabWidget

PANES_TITLE = N_("Files")  # (the page's own tab, once there is another one)


class FileTree(pane_tree.Tree):
    """The file panes of one place of the Files page: its own tab (HOLDER None), a tab of their own or a window of their
    own (HOLDER: a PanesWindow, or the container's tab)."""
    frame_name = "filePane"
    minimum = (0, 180)  # (its least width is what its rows need, its minimumSizeHint: none is cut)
    margin = 0  # (its border alone: the page's rows fit 900 px in Finnish)

    def __init__(self, page, holder=None):
        self.page, self.holder = page, holder
        self.kind = f"files:{id(page)}"  # (the panes of one page go from one of its trees to another)
        self.container = QWidget()
        self.container.setObjectName("filePanes")
        column = QVBoxLayout(self.container)
        column.setContentsMargins(0, 0, 0, 0)
        super().__init__()

    def host(self):
        return self.container

    def alive(self):
        return isValid(self.page) and isValid(self.container) and self in getattr(self.page, "pane_trees", ())

    def focus_widget(self, frame):
        return frame.content.table

    def focused(self):
        """The pane the page's toolbar acts on (FilesPage.active) when it is in this tree, else as pane_tree says."""
        active = getattr(self.page, "active", None)
        frame = self.frame_of(active) if active is not None else None
        return frame if frame is not None else super().focused()

    def say(self, text):
        self.page.message.setText(text)

    def title(self, frame):
        return self.page.pane_title(frame.content)

    def detached(self):
        return self.holder is not None

    def grip_for(self, frame):
        return frame.content.grip  # (its own: its title)

    def entries(self, frame):
        return self.page.pane_entries(frame.content)

    def may_leave(self, frame):
        return self.page.pane_leave_why(frame.content)

    def left_tree(self, content):
        if self.count() == 0 and self.holder is not None and not getattr(self, "closing", False):
            self.page.close_holder(self, empty=True)  # (its last pane went elsewhere: its tab or window goes)

    def receive(self, content, target, zone):
        content.pane_origin = None
        shown = self.put(self.make_frame(content, content), target, zone)
        self.page.activate(content)
        self.page.retitle(self)
        return shown


class PanesWindow(QWidget):
    """File panes in a window of their own (Move to a new window): closing it puts the page's own two panes back and
    closes the others."""

    def __init__(self, page, tree):
        super().__init__(None, Qt.WindowType.Window)
        self.page, self.tree, self.going = page, tree, False
        self.setObjectName("filePanesWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(tree.container, 1)
        self.keys = page.install_pane_keys(self)
        self.resize(900, 560)
        widgets.close_controls(self)  # (its [x] at the top right, Esc closes it: the panes go back or close)

    def closeEvent(self, event):  # noqa: N802 - Qt's name
        if not self.going:
            self.going = True
            self.page.close_holder(self.tree)
        super().closeEvent(event)


class FilesPagePanesMixin:
    """The panes of the Files page in trees (FileTree): split right and down again and again (Pane.side as the pane it
    was split from, at its place), closed, moved, swapped, dragged by their grips, and taken out into a tab or window of
    their own and back. The page's own two panes (left: the sandbox side, right: this machine) are always there: they
    move, but close only with... nothing - the panes beside them close."""

    def panes_init(self):
        """The page's own tree (left and right side by side, half and half) in the page's tab of panes (its bar
        shown once there is a second tab), the keys."""
        self.pane_trees, self.pane_windows = [], []
        tree = self.main_tree = FileTree(self)
        self.pane_trees.append(tree)
        splitter = self.split = pane_tree.Splitter(Qt.Orientation.Horizontal, tree.container)
        splitter.addWidget(tree.make_frame(self.left, self.left))
        splitter.addWidget(tree.make_frame(self.right, self.right))
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([1, 1])
        tree.seed(splitter)
        self.pane_tabs = QTabWidget()
        inset_close_tabs(self.pane_tabs)  # (the app's one tab row, the [x] inside its tab - as the terminals')
        self.pane_tabs.setObjectName("filePaneTabs")
        self.pane_tabs.setDocumentMode(True)
        self.pane_tabs.setTabBarAutoHide(True)
        self.pane_tabs.setTabsClosable(True)
        self.pane_tabs.addTab(tree.container, tr(PANES_TITLE))
        set_tab_button(self.pane_tabs.tabBar(), 0, self.pane_tabs.tabBar().ButtonPosition.RightSide, None)
        self.pane_tabs.tabCloseRequested.connect(self.close_pane_tab)
        self.pane_follow = pane_tree.follow_drags(self.pane_tabs)
        self.pane_keys = self.install_pane_keys(self)
        return splitter

    # -- looking --

    def all_panes(self):
        """Every pane of the page: in its own tree, in tabs and windows of their own (left and right first)."""
        found = [self.left, self.right]
        for tree in getattr(self, "pane_trees", ()):
            found += [frame.content for frame in tree.leaves() if frame.content not in found]
        return found

    def sandbox_panes(self):
        return [pane for pane in self.all_panes() if pane.side == "sandbox"]

    def host_panes(self):
        return [pane for pane in self.all_panes() if pane.side == "host"]

    def tree_of(self, pane):
        return next((tree for tree in getattr(self, "pane_trees", ()) if tree.frame_of(pane) is not None), None)

    def pane_of(self, widget):
        """The pane WIDGET is in (or is), or None."""
        for pane in self.all_panes():
            if widget is not None and isValid(pane) and (widget is pane or pane.isAncestorOf(widget)):
                return pane
        return None

    def keyed_pane(self, widget=None):
        """The pane the keys of WIDGET (the page, a window of panes) act on: of the panes in it, the one with the
        keyboard, else the active one, else its first."""
        inside = [pane for pane in self.all_panes() if widget is None or widget.isAncestorOf(pane)]
        pane = self.pane_of(QApplication.focusWidget())
        if pane in inside:
            return pane
        return self.active if self.active in inside else (inside[0] if inside else None)

    def pane_title(self, pane):
        """What a pane is called in a menu and on its tab: its folder (its place's name before it, a remote one's)."""
        path = printable(pane.path_text()) if pane.root is not None else ""
        place = printable(pane.roots.currentText()) if pane.roots.currentIndex() >= 0 else ""
        if pane.mode() == "remote" or (pane.remote() and place):
            return tr("{host}: {folder}", host=place, folder=path or "/")
        return path or place or tr("Pane")

    def retitle(self, tree):
        """The tab or window of TREE named after its first pane's folder."""
        if tree is None or tree.holder is None:
            return
        leaves = tree.leaves()
        if not leaves:
            return
        title = self.pane_title(leaves[0].content)
        if isinstance(tree.holder, PanesWindow):
            if isValid(tree.holder):
                tree.holder.setWindowTitle(tr("Files: {path}", path=title))
            return
        index = self.pane_tabs.indexOf(tree.container)
        if index > 0:
            short = posixpath.basename(title.rstrip("/")) or title
            self.pane_tabs.setTabText(index, short.replace("&", "&&"))
            self.pane_tabs.setTabToolTip(index, safe_tooltip(title))

    def pane_shown(self, pane):
        """PANE showed another folder (Pane.remember): its tab or window says so."""
        self.retitle(self.tree_of(pane))

    # -- splitting and closing --

    def split_why(self, pane):
        tree = self.tree_of(pane)
        if tree is None:
            return tr("This pane is not on the page")
        if tree.count() >= pane_tree.LEAVES_MAX:
            return tr("{count} panes are open here: close one first.", count=pane_tree.LEAVES_MAX)
        return None

    def split_pane(self, pane=None, where=pane_tree.RIGHT):
        """A new pane right of (or below) PANE (the active one), of its side, showing what it shows - its own place from
        then on (its chooser, its folder, its history)."""
        pane = pane or self.active
        why = self.split_why(pane)
        if why is not None:
            self.message.setText(tr("No pane: {why}", why=why))
            return None
        new = Pane(self, pane.side)
        self.follow_pane(new, pane)
        tree = self.tree_of(pane)
        tree.insert(pane, new, where)
        self.activate(new)
        new.table.setFocus(Qt.FocusReason.OtherFocusReason)
        return new

    def follow_pane(self, new, pane):
        """NEW shows the place and folder PANE shows (the same connection of a remote system: one shared)."""
        new.sandbox_roots = list(self.left.sandbox_roots)
        new.recent = list(pane.recent)
        new.local_relative = pane.local_relative
        new.roots.blockSignals(True)
        new.place, new.root, new.relative = pane.place, pane.root, pane.relative
        new.fill()
        index = new.roots.findData(pane.place) if pane.place is not None else -1
        new.roots.setCurrentIndex(index if index >= 0 else new.first_choice())
        new.roots.blockSignals(False)
        if new.root is not None:
            new.root_chosen()
        else:
            new.choose_root()

    def close_why(self, pane):
        """Why PANE cannot be closed (a sentence), or None."""
        if pane in (self.left, self.right):
            return tr("One of the page's own two panes: close the panes beside it")
        if self.tree_of(pane) is None:
            return tr("This pane is not on the page")
        return None

    def close_pane(self, pane=None):
        """PANE (the active one) closed: its frame goes, the pane beside it takes the room; the last of a tab or window
        of its own closes that."""
        pane = pane or self.active
        why = self.close_why(pane)
        if why is not None:
            self.message.setText(tr("Not closed: {why}", why=why))
            return False
        tree = self.tree_of(pane)
        tree.remove(tree.frame_of(pane))
        self.forget_pane(pane)
        if tree.count() == 0 and tree.holder is not None:
            self.close_holder(tree, empty=True)
        else:
            leaves = tree.leaves()
            if leaves:
                self.activate(leaves[0].content if self.active is pane else self.active)
                tree.focus(tree.frame_of(self.active))
        return True

    def forget_pane(self, pane):
        """PANE closed: nothing of the page waits for it any more; deleted."""
        dialog = self.searches.pop(pane, None)
        if dialog is not None and isValid(dialog):
            dialog.close()
        self.listing_notes.pop(pane, None)
        self.pane_order = [other for other in getattr(self, "pane_order", []) if other is not pane]
        if self.active is pane:
            self.active = self.left
        pane.hide()
        pane.deleteLater()

    # -- taken out and put back --

    def pane_leave_why(self, pane):
        """Why PANE cannot leave its tree (a sentence), or None: the page's own tree keeps one pane at least."""
        tree = self.tree_of(pane)
        if tree is None:
            return tr("This pane is not on the page")
        if tree is self.main_tree and tree.count() <= 1:
            return tr("The last pane of the page stays here")
        return None

    def origin_of(self, pane):
        """(the tree, the pane beside it, the side it was on) of PANE: where Put back puts it."""
        tree = self.tree_of(pane)
        frame = tree.frame_of(pane)
        splitter = frame.parentWidget()
        if not isinstance(splitter, QSplitter) or splitter.count() < 2:
            return (tree, None, pane_tree.RIGHT)
        index = splitter.indexOf(frame)
        horizontal = splitter.orientation() == Qt.Orientation.Horizontal
        if index > 0:
            leaves = list(pane_tree.Tree.walk(splitter.widget(index - 1)))
            return (tree, leaves[-1].content if leaves else None, pane_tree.RIGHT if horizontal else pane_tree.DOWN)
        leaves = list(pane_tree.Tree.walk(splitter.widget(1)))
        return (tree, leaves[0].content if leaves else None, pane_tree.LEFT if horizontal else pane_tree.UP)

    def pane_taken(self, pane):
        """PANE out of its tree for a tab or window of its own: (where it came from), or None (said why)."""
        why = self.pane_leave_why(pane)
        if why is not None:
            self.message.setText(why)
            return None
        origin = self.origin_of(pane)
        tree = self.tree_of(pane)
        if tree.take(tree.frame_of(pane)) is None:
            return None
        return origin

    def own_tree(self, pane, holder_of, origin):
        tree = FileTree(self)
        tree.holder = holder_of(tree)
        self.pane_trees.append(tree)
        tree.put(tree.make_frame(pane, pane), None, pane_tree.RIGHT)
        pane.pane_origin = origin
        return tree

    def pane_to_tab(self, pane=None):
        """Move to a new tab: PANE (the active one) as the only pane of a tab of its own on the page."""
        pane = pane or self.active
        origin = self.pane_taken(pane)
        if origin is None:
            return None
        tree = self.own_tree(pane, lambda tree: tree.container, origin)
        index = self.pane_tabs.addTab(tree.container, "")
        self.retitle(tree)
        self.pane_tabs.setCurrentIndex(index)
        self.activate(pane)
        pane.table.setFocus(Qt.FocusReason.OtherFocusReason)
        return index

    def pane_to_window(self, pane=None):
        """Move to a new window: PANE (the active one) as the only pane of a window of its own."""
        pane = pane or self.active
        origin = self.pane_taken(pane)
        if origin is None:
            return None
        tree = self.own_tree(pane, lambda tree: PanesWindow(self, tree), origin)
        window = tree.holder
        self.pane_windows.append(window)
        self.retitle(tree)
        from . import browser_tabs
        browser_tabs.raise_window(window, self)
        self.activate(pane)
        pane.table.setFocus(Qt.FocusReason.OtherFocusReason)
        return window

    def back_target(self, pane):
        """(the tree, the pane beside it, the side) PANE goes back to: where it came from, else the page's own tree."""
        origin = getattr(pane, "pane_origin", None)
        tree, neighbour, zone = origin if origin else (self.main_tree, None, pane_tree.RIGHT)
        if tree is None or not tree.alive():
            tree, neighbour, zone = self.main_tree, None, pane_tree.RIGHT
        return tree, neighbour, zone

    def back_name(self, tree):
        if tree is self.main_tree or tree.holder is None:
            return tr(PANES_TITLE)
        if isinstance(tree.holder, PanesWindow):
            return tree.holder.windowTitle()
        return self.pane_tabs.tabText(self.pane_tabs.indexOf(tree.container))

    def back_why(self, pane):
        tree = self.tree_of(pane)
        if tree is None or tree.holder is None:
            return tr("This pane is in the page's own tab")
        target = self.back_target(pane)[0]
        if target is tree:
            return tr("This pane is where it came from")
        if target.count() >= pane_tree.LEAVES_MAX:
            return tr("{count} panes are open here: close one first.", count=pane_tree.LEAVES_MAX)
        return None

    def put_back(self, pane=None):
        """PANE (out in a tab or window of its own) back where it came from - beside the pane it was beside -, else into
        the page's own tab."""
        pane = pane or self.active
        why = self.back_why(pane)
        if why is not None:
            self.message.setText(why)
            return False
        target, neighbour, zone = self.back_target(pane)
        tree = self.tree_of(pane)
        if tree.take(tree.frame_of(pane)) is None:
            return False
        frame = target.frame_of(neighbour) if neighbour is not None else None
        target.receive(pane, frame, zone)
        self.show_tree(target)
        target.focus(target.frame_of(pane))
        return True

    def show_tree(self, tree):
        """The tab or window of TREE in front."""
        if isinstance(tree.holder, PanesWindow):
            from . import browser_tabs
            browser_tabs.raise_window(tree.holder, self)
        else:
            index = self.pane_tabs.indexOf(tree.container)
            if index >= 0:
                self.pane_tabs.setCurrentIndex(index)

    def close_pane_tab(self, index):
        tree = next((tree for tree in self.pane_trees if tree.container is self.pane_tabs.widget(index)), None)
        if tree is not None and tree is not self.main_tree:
            self.close_holder(tree)

    def close_holder(self, tree, empty=False):
        """The tab or window of TREE closed: the page's own two panes in it go back, the others close with it."""
        if tree not in self.pane_trees or tree is self.main_tree or getattr(tree, "closing", False):
            return False
        tree.closing = True
        for frame in list(tree.leaves()) if not empty else []:
            pane = frame.content
            if pane in (self.left, self.right):
                target, neighbour, zone = self.back_target(pane)
                if target is tree:
                    target, neighbour, zone = self.main_tree, None, pane_tree.RIGHT
                if tree.take(frame) is not None:
                    target.receive(pane, target.frame_of(neighbour) if neighbour is not None else None, zone)
            else:
                tree.remove(frame)
                self.forget_pane(pane)
        self.pane_trees.remove(tree)
        holder = tree.holder
        if isinstance(holder, PanesWindow):
            if holder in self.pane_windows:
                self.pane_windows.remove(holder)
            if isValid(holder) and not holder.going:
                holder.going = True
                holder.close()
        else:
            index = self.pane_tabs.indexOf(tree.container)
            if index > 0:
                self.pane_tabs.removeTab(index)
            tree.container.deleteLater()
        if self.tree_of(self.active) is None:
            self.activate(self.left)
        return True

    # -- the menus and the keys --

    def pane_entries(self, pane):
        """The pane's commands (its grip's menu, the Pane submenu of its right click): split, close, the moves, a new
        tab or window, back where it came from."""
        tree = self.tree_of(pane)
        if tree is None:
            return []
        frame = tree.frame_of(pane)
        keys = pane_tree.KEYS
        why = self.split_why(pane)
        found = [(tr("Split right"), why is None, why, lambda: self.split_pane(pane, pane_tree.RIGHT),
                  tr("A file manager of its own beside this pane, at its folder ({keys})", keys=key_text(keys["right"]))),
                 (tr("Split down"), why is None, why, lambda: self.split_pane(pane, pane_tree.DOWN),
                  tr("A file manager of its own below this pane, at its folder ({keys})", keys=key_text(keys["down"])))]
        why = self.close_why(pane)
        found.append((tr("Close pane"), why is None, why, lambda: self.close_pane(pane),
                      tr("This pane goes; the one beside it takes its room ({keys})", keys=key_text(keys["close"]))))
        found += [None, *tree.move_entries(frame)]
        why = self.pane_leave_why(pane)
        found += [(tr("Move to a new tab"), why is None, why, lambda: self.pane_to_tab(pane),
                   tr("This pane as a tab of its own on the page")),
                  (tr("Move to a new window"), why is None, why, lambda: self.pane_to_window(pane),
                   tr("This pane in a window of its own"))]
        if tree.holder is not None:
            target = self.back_target(pane)[0]
            why = self.back_why(pane)
            found.append((tr("Put back into {tab}", tab=self.back_name(target)), why is None, why,
                          lambda: self.put_back(pane), tr("Back as a pane where it was")))
        return found

    def install_pane_keys(self, widget):
        """The keys of the panes (pane_tree.KEYS: split right, split down, close, the next pane) in WIDGET (the page, a
        window of panes)."""
        def act(name):
            pane = self.keyed_pane(widget)
            if pane is None or self.tree_of(pane) is None:
                return
            if name == "close":
                self.close_pane(pane)
            elif name == "next":
                tree = self.tree_of(pane)
                leaves = tree.leaves()
                if len(leaves) > 1:
                    at = leaves.index(tree.frame_of(pane))
                    self.activate(leaves[(at + 1) % len(leaves)].content)
                    tree.focus(leaves[(at + 1) % len(leaves)])
            else:
                self.split_pane(pane, name)
        keys = []
        for name, sequence in pane_tree.KEYS.items():
            shortcut = QShortcut(QKeySequence(sequence), widget)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda n=name: act(n))
            keys.append(shortcut)
        return keys
