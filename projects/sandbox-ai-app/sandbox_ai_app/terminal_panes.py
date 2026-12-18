"""Terminals in split panes (user 2026-12-17: "terminals: several windows as panes side by side and one below the other,
also for the shells").

A terminal view (an agent's tab, a shell in the sandbox, a host shell - a tab, a window or inside its agent's tab) can be
split to the right (side by side) or down (one below the other), again and again: its Tree puts QSplitters in the place
of its web view, each leaf in a PaneFrame (a border in the accent colour on the pane that has the keyboard). The first
leaf is the view's own terminal; every other is a TerminalView of its own - by default a shell in the sandbox of the same
session (`sandbox-ai shell`), or, chosen in the menu, a shell on the host - opened by the HostShells that open the
shells of a tab (host_shell.py: open_sandbox, open), which hand the finished terminal to place().

Each pane has its own page, bar and command, so copy, paste and the status lines act on the pane that has the
keyboard (the key goes to its web view, its bar says what it did). A pane closes on its own (Close pane, or its shell
ends well); the tab's own terminal closes on its own too, except an attach to a session (closing that is the tab's
close); the last leaf that goes closes the tab. Closing the view ends every pane. Panes are not kept for the next
start of the app. A Restart or Attach again keeps them: the new terminal takes the place of the old one in the tree.

Keys (the Terminals page's, while it or one of its terminals has the keyboard; none of them is used by the window's
menus, the terminal's own keys or the page's): KEYS. No Qt widgets of its own besides the frames."""
from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QFrame, QSplitter, QVBoxLayout, QWidget
from shiboken6 import isValid

from . import button_icons, theme
from .i18n import tr

RIGHT, DOWN = "right", "down"
ORIENTATION = {RIGHT: Qt.Orientation.Horizontal, DOWN: Qt.Orientation.Vertical}
KEYS = {"right": "Ctrl+Shift+E", "down": "Ctrl+Shift+U", "close": "Ctrl+Shift+W", "next": "Ctrl+Shift+P"}
LEAVES_MAX = 12  # panes in one view at most (each is a terminal with its own web page)
FRAME = 2  # px of a pane's border
HANDLE = 5  # px of a splitter handle


class PaneFrame(QFrame):
    """One leaf of the tree: a border (the accent colour while it has the keyboard) round its terminal."""

    def __init__(self, terminal, widget):
        super().__init__()
        self.setObjectName("terminalPane")
        self.terminal = terminal  # the TerminalView whose command this pane shows (the view's own, or a pane's)
        self.widget = widget  # what sits in the frame: the web view of the view's own terminal, or the pane's view
        self.setProperty("focused", False)
        column = QVBoxLayout(self)
        column.setContentsMargins(FRAME, FRAME, FRAME, FRAME)
        column.setSpacing(0)
        column.addWidget(widget)

    def mark(self, focused):
        if bool(self.property("focused")) != focused:
            self.setProperty("focused", focused)
            self.style().unpolish(self)
            self.style().polish(self)


class Split:
    """The request that stands for "a new pane here" while the shell for it is being made: HostShells.open and
    open_sandbox take it for the tab they open INTO, and hand the finished terminal to place()."""
    inside = ()  # (a tab's shells: a pane is none)

    def __init__(self, tree, terminal, where):
        self.tree, self.terminal, self.where = tree, terminal, where

    def valid(self):
        if not self.tree.alive():
            return False
        return self.tree.frame_of(self.terminal) is not None or (self.tree.root is None and self.terminal is self.tree.owner)

    def make(self, page, argv, title, cwd):
        """The terminal of the new pane (hidden until it is placed); None when the tree is gone meanwhile."""
        from .terminal import TerminalView
        if not self.valid():
            return None
        view = TerminalView(argv, page.web, cwd, self.tree.owner)
        view.start_host = view.start_name = None
        view.tab_title = title
        view.hide()
        return view

    def place(self, view):
        """The finished terminal VIEW becomes the pane: beside or below the one it was asked from."""
        if not self.valid() or self.tree.count() >= LEAVES_MAX:
            view.close_terminal()
            view.deleteLater()
            return None
        return self.tree.insert(self.terminal, view, self.where)


class Tree:
    """The panes of one terminal view OWNER: a root splitter (or one frame) in the place of its web view."""

    def __init__(self, owner):
        self.owner, self.root, self.frames, self.parked, self.last = owner, None, [], [], None
        self.handler = None
        self.alone = False  # the view's own terminal is all that is left (a plain view again)

    # -- looking --

    def alive(self):
        return isValid(self.owner) and getattr(self.owner, "panes", None) is self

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

    def frame_of(self, terminal):
        return next((frame for frame in self.frames if frame.terminal is terminal), None)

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

    def terminals(self):
        return [frame.terminal for frame in self.frames]

    def body(self):
        """What the view shows in the place of its web view (what show_inside hides and shows)."""
        return self.root if self.root is not None else self.owner.view

    # -- building --

    def start(self):
        """The first split: the web view of the owner goes into a frame, in the place it had."""
        if self.root is not None:
            return
        view, layout = self.owner.view, self.owner.layout()
        place, hidden = layout.indexOf(view), view.isHidden()
        frame = PaneFrame(self.owner, view)
        layout.insertWidget(place, frame, 1)
        view.show()
        frame.setHidden(hidden)
        self.frames.append(frame)
        self.root = frame
        self.alone = False
        self.watch()

    def watch(self):
        """The frame that has the keyboard is marked (the application's focus changes)."""
        if self.handler is not None:
            return
        tree = self

        class Follow(QObject):
            def follow(self, _old, _new):
                if tree.alive():
                    tree.mark()
        self.handler = Follow(self.owner)
        QApplication.instance().focusChanged.connect(self.handler.follow)

    def mark(self):
        """The border of the pane with the keyboard (none is marked while the view has a single pane)."""
        current = self.focused() if self.count() > 1 else None
        for frame in self.frames:
            if isValid(frame):
                frame.mark(frame is current)

    def replace(self, old, new):
        """NEW in the place of OLD (a widget of the owner's layout or of a splitter) - its size and its place kept."""
        hidden = old.isHidden()
        parent = old.parentWidget()
        if isinstance(parent, QSplitter):
            parent.replaceWidget(parent.indexOf(old), new)
        else:
            layout = self.owner.layout()
            layout.replaceWidget(old, new)
            layout.setStretchFactor(new, 1)
        new.setVisible(not hidden)
        if self.root is old:
            self.root = new

    def insert(self, terminal, view, where):
        """VIEW (a TerminalView) as a new pane beside (RIGHT) or below (DOWN) the pane of TERMINAL."""
        if self.root is None:
            self.start()
        target = self.frame_of(terminal)
        if target is None:
            target = self.focused()
        fresh = PaneFrame(view, view)
        splitter = QSplitter(ORIENTATION[where], self.owner)  # (a parent: the C++ side owns it, replaceWidget does not say so)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(HANDLE)
        self.replace(target, splitter)
        splitter.addWidget(target)
        splitter.addWidget(fresh)
        splitter.setSizes([1000, 1000])
        self.frames.append(fresh)
        view.pane_owner = self.owner
        view.show()
        fresh.show()
        target.show()
        self.focus(fresh)
        return view

    def focus(self, frame):
        if frame is None or not isValid(frame):
            return
        self.last = frame
        frame.terminal.view.setFocus(Qt.FocusReason.OtherFocusReason)
        self.mark()

    def next(self, step=1):
        """The keyboard to the next (STEP 1) or previous (-1) pane."""
        leaves = self.leaves()
        if len(leaves) < 2:
            return
        current = self.focused()
        at = leaves.index(current) if current in leaves else 0
        self.focus(leaves[(at + step) % len(leaves)])

    # -- going --

    def remove(self, frame):
        """FRAME out of the tree (its terminal is the caller's to end). A splitter left with one child gives its place
        to it; a view left with its own terminal alone gets its web view back."""
        if frame not in self.frames:
            return
        self.frames.remove(frame)
        if self.last is frame:
            self.last = None
        splitter = frame.parentWidget()
        if frame is self.root or not isinstance(splitter, QSplitter):
            self.root = None
            self.park(frame)
            return
        frame.hide()
        frame.setParent(self.owner)  # (never left to Python: its wrapper going would delete what it holds)
        if splitter.count() == 1:
            only = splitter.widget(0)
            hidden = splitter.isHidden()
            only.setParent(self.owner)
            outer = splitter.parentWidget()
            if isinstance(outer, QSplitter):
                outer.replaceWidget(outer.indexOf(splitter), only)
            else:
                layout = self.owner.layout()
                layout.replaceWidget(splitter, only)
                layout.setStretchFactor(only, 1)
                self.root = only
            only.setVisible(not hidden)
            splitter.hide()
            splitter.setParent(self.owner)
            splitter.deleteLater()
        self.park(frame)
        self.settle()

    def park(self, frame):
        """A frame that left the tree: its terminal widget is kept (the view's own web view is used all over), the frame
        hidden under the owner; a pane's own view is for the caller to delete."""
        if frame.terminal is self.owner:
            frame.hide()
            frame.setParent(self.owner)
            frame.hide()
            self.parked.append(frame)
        else:
            frame.widget.hide()
            frame.widget.setParent(self.owner)  # (its closer deletes it)
            frame.hide()
            frame.deleteLater()

    def settle(self):
        """One frame left and it is the view's own terminal: a plain view again (its web view back in its place)."""
        if self.count() == 1 and self.frames[0].terminal is self.owner:
            frame, view, layout = self.frames[0], self.owner.view, self.owner.layout()
            hidden = frame.isHidden()
            frame.layout().removeWidget(view)
            layout.replaceWidget(frame, view)
            layout.setStretchFactor(view, 1)
            view.setVisible(not hidden)
            frame.hide()
            frame.setParent(self.owner)
            frame.deleteLater()
            self.frames.clear()
            self.root = None
            self.alone = True
        else:
            self.mark()

    def running(self):
        return [frame.terminal for frame in self.frames if frame.terminal is not self.owner and frame.terminal.running]

    def end_all(self):
        """The commands of every pane end (the view is closing)."""
        for frame in list(self.frames):
            terminal = frame.terminal
            if terminal is not self.owner and isValid(terminal):
                terminal.close_terminal()

    def rehome(self, new):
        """The terminal view NEW (the same agent attached again, a command run again) takes the place of the owner's own
        terminal: the panes stay as they are."""
        old, root = self.owner, self.root
        if root is None:
            return
        own, hidden = self.frame_of(old), root.isHidden()
        if own is not None:
            own.layout().removeWidget(old.view)
            old.view.setParent(old)
            old.view.hide()
        new.layout().replaceWidget(new.view, root)
        new.layout().setStretchFactor(root, 1)
        root.setVisible(not hidden)
        if own is not None:
            own.layout().addWidget(new.view)
            new.view.show()
            own.terminal = new
        self.owner = new
        for frame in self.frames:
            if frame.terminal is not new:
                frame.terminal.pane_owner = new
        old.panes, new.panes = None, self
        if self.handler is not None:
            self.handler.setParent(new)


# -- what the windows of the app ask --

def owner_of(view):
    """The terminal view whose tree VIEW is in: the view itself, or the one a pane belongs to."""
    return getattr(view, "pane_owner", None) or view


def is_pane(view):
    return getattr(view, "pane_owner", None) is not None


def tree_of(view):
    return getattr(owner_of(view), "panes", None)


def has_panes(view):
    tree = getattr(view, "panes", None)
    return tree is not None and tree.root is not None and tree.count() > 1


def body(view):
    """What the view shows where its web view was (the root of its panes, or the web view)."""
    tree = getattr(view, "panes", None)
    return tree.body() if tree is not None else view.view


def focus_widget(view):
    """The web view that gets the keyboard when VIEW's tab is chosen: that of the pane that had it."""
    tree = getattr(view, "panes", None)
    if tree is not None and tree.root is not None:
        frame = tree.focused()
        if frame is not None:
            return frame.terminal.view
    return getattr(view, "view", None)


def running_titles(view):
    """The titles of the panes of VIEW whose command still runs."""
    from . import host_shell
    tree = getattr(view, "panes", None)
    return [host_shell.of(t).title() if host_shell.of(t) is not None else t.tab_title
            for t in (tree.running() if tree is not None else [])]


def end_panes(view):
    tree = getattr(view, "panes", None)
    if tree is not None:
        tree.end_all()


def hand_over(old, new):
    """The panes of OLD go to NEW (TerminalsPage.replace_view)."""
    tree = getattr(old, "panes", None)
    if tree is not None and tree.root is not None:
        tree.rehome(new)


def leaf_of(page, view):
    """The terminal the split or close entries of VIEW's menu act on: VIEW itself when it is a pane, else the pane with
    the keyboard in VIEW's tree (VIEW's own terminal while it has no panes)."""
    if is_pane(view):
        return view
    tree = getattr(view, "panes", None)
    if tree is not None and tree.root is not None:
        frame = tree.focused()
        if frame is not None:
            return frame.terminal
    return view


def session_of(page, view):
    """The Sessions start whose shells the panes of VIEW open (VIEW: an agent's tab, a shell of it, a pane): that of the
    agent's tab, or - for a shell of its own - the start its shell was opened for, by name and host."""
    from . import host_shell
    owner = owner_of(view)
    home = page.host_shells.home_of(owner)
    shell = host_shell.of(owner)
    if shell is None or home is not None:
        return page.instance_of(home or owner)
    sessions = page.sessions_page() if getattr(page, "sessions_page", None) is not None else None
    for instance in (getattr(sessions, "instances", None) or {}).values():
        if getattr(instance, "kind", None) == "session" and instance.name == shell.name \
                and (getattr(instance, "host", host_shell.LOCAL) or host_shell.LOCAL) == shell.host:
            return instance
    return None


def splittable(page, view):
    """Whether VIEW is a terminal that can be split: an agent's tab of a session, or a shell (a tab, a window, inside a
    tab, a pane)."""
    from . import host_shell
    owner = owner_of(view)
    return host_shell.of(owner) is not None or page.host_shells.eligible(owner)


def why_not(page, view, where):
    """Why the terminal VIEW cannot be split now (a sentence), or None."""
    from . import host_shell
    if not splittable(page, view):
        return tr("Only a session's terminal and its shells can be split")
    tree = tree_of(view)
    if tree is not None and tree.count() >= LEAVES_MAX:
        return tr("{count} panes are open here: close one first.", count=LEAVES_MAX)
    return host_shell.HostShells.why_not(page, session_of(page, view))


def split(page, view, where, host=False):
    """Split the pane of VIEW (see leaf_of) to the right or down (WHERE): the new pane opens a shell of its session - in
    the sandbox, or, HOST, on the host. The reason first in the status line when it cannot."""
    owner, leaf = owner_of(view), leaf_of(page, view)
    why = why_not(page, view, where)
    if why is not None:
        page.status_line(tr("No pane: {why}", why=why))
        return False
    instance = session_of(page, view)
    if owner.panes is None:
        owner.panes = Tree(owner)
    request = Split(owner.panes, leaf, where)
    if host:
        page.host_shells.open(instance, page.host_shells.agent_of(owner, instance), into=request)
    else:
        page.host_shells.open_sandbox(instance, into=request)
    return True


def close_pane(page, view, ask=True):
    """Close the pane of VIEW (see leaf_of): its command ends, the tab goes with its last pane."""
    from .widgets import ask_first
    owner = owner_of(view)
    tree = getattr(owner, "panes", None)
    leaf = leaf_of(page, view)
    frame = tree.frame_of(leaf) if tree is not None else None
    if frame is None or close_why(page, view) is not None:
        return False
    if ask and leaf.running and not ask_first(page, "terminal-end", tr("Close terminal"),
                                              tr("The command in this pane still runs. End it?"), tr("End it")):
        return False
    tree.remove(frame)
    if leaf is owner:
        owner.close_terminal(panes=False)
    else:
        leaf.close_terminal()
        leaf.deleteLater()
    if tree.count() == 0 and not tree.alone:
        QTimer.singleShot(0, lambda: close_owner(page, owner))
    elif tree.alone and not owner.running \
            and getattr(owner, "exit_status", None) == 0 and page.host_shells.home_of(owner) is None:
        QTimer.singleShot(0, lambda: close_owner(page, owner, ended=True))  # (its own command ended well: nothing is left)
    return True


def close_owner(page, owner, ended=False):
    """The last pane of OWNER went: its tab, window or place inside its agent's tab goes."""
    if not isValid(owner):
        return
    if owner.panes is not None and (owner.panes.count() or (owner.panes.alone and not ended)):
        return
    from . import host_shell
    if host_shell.of(owner) is not None:
        page.host_shells.close(owner, ask=False)
    elif page.index_of(owner) >= 0:
        page.close_tab(page.index_of(owner), ask=False)


def close_why(page, view):
    """Why the pane of VIEW cannot be closed on its own, or None: only the terminal of an attach (a session's own) is kept."""
    owner = owner_of(view)
    if tree_of(view) is None or tree_of(view).root is None:
        return tr("This terminal has no other panes: close the tab")
    if leaf_of(page, view) is owner and page.attaches(owner):
        return tr("The session's own terminal: close the tab, or the panes beside it")
    return None


def entries(page, view):
    """The entries of the menus for VIEW: Split right, Split down, the same with a shell on the host, Close pane (when it
    has other panes). (text, enabled, why, callback, tip, icon) as widgets.context_menu takes them."""
    if not splittable(page, view):
        return []
    from . import shell_menu
    icon = button_icons.icon("panes", theme.colors()["text"], shell_menu.ICON)
    red = button_icons.icon("panes", theme.color("bad"), shell_menu.ICON)
    found = []
    for where, text, host_text in ((RIGHT, tr("Split right"), tr("Split right with a shell on the host")),
                                   (DOWN, tr("Split down"), tr("Split down with a shell on the host"))):
        why = why_not(page, view, where)
        key = KEYS[where]
        found += [(text, why is None, why, lambda w=where: split(page, view, w),
                   tr("A shell in the sandbox of this session beside this pane ({keys})", keys=key) if where == RIGHT
                   else tr("A shell in the sandbox of this session below this pane ({keys})", keys=key), icon),
                  (host_text, why is None, why, lambda w=where: split(page, view, w, host=True),
                   tr("A shell on the host, outside the sandbox, with all your rights, in a new pane"), red)]
    tree = tree_of(view)
    if tree is not None and tree.root is not None:
        why = close_why(page, view)
        found += [(tr("Close pane"), why is None, why, lambda: close_pane(page, view),
                   tr("Ends the command of this pane and closes it ({keys})", keys=KEYS["close"]), None)]
    return found


def install_keys(page):
    """The page's keys (KEYS): split right, split down, close the pane, the keyboard to the next pane - for the tab shown
    (or the shell shown in it)."""
    def current():
        widget = page.tabs.currentWidget()
        shown = getattr(widget, "inside_shown", None)
        return shown if shown is not None else widget

    def act(name):
        view = current()
        if view is None or not hasattr(view, "bridge"):
            return
        if name == "close":
            close_pane(page, view)
        elif name == "next":
            tree = getattr(view, "panes", None)
            if tree is not None:
                tree.next()
        else:
            split(page, view, name)
    keys = []
    for name, sequence in KEYS.items():
        shortcut = QShortcut(QKeySequence(sequence), page)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(lambda n=name: act(n))
        keys.append(shortcut)
    return keys
