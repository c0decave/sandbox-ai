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
menus, the terminal's own keys or the page's): KEYS.

The tree itself is pane_tree.Tree's (user 2026-12-26: the panes are resized, moved and taken out the same way as the
Files page's): its line between two panes shows and resizes (a double click: equal sizes), each pane's grip (in the
header of a shell, else at the top right of the terminal) drags it onto another pane's edge (beside it) or middle
(swapped), and Move left/right/up/down and Swap with... are in its menus. A pane - never the tab's own terminal - goes
to a tab of its own or a window of its own (Move to a new tab, Move to a new window) and back (Put back into TAB, or
its grip dragged onto a pane of that tab: a tab under the drag is shown), its command running on: the same terminal,
page and process. Between the tabs any shell pane goes onto any terminal that can be split; one that has panes of
its own stays where it is."""
from __future__ import annotations

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QSplitter
from shiboken6 import isValid

from . import button_icons, pane_tree, theme
from .i18n import tr
from .pane_tree import DOWN, FRAME, HANDLE, KEYS, LEAVES_MAX, LEFT, ORIENTATION, RIGHT, UP, PaneFrame  # noqa: F401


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


class Tree(pane_tree.Tree):
    """The panes of one terminal view OWNER: a root splitter (or one frame) in the place of its web view."""
    kind = "terminal"
    frame_name = "terminalPane"
    minimum = (160, 80)

    def __init__(self, owner, page=None):
        self.owner, self.terminals_page = owner, page
        super().__init__()

    # -- what pane_tree asks --

    def host(self):
        return self.owner

    def base(self):
        return self.owner

    def base_widget(self):
        return self.owner.view

    def alive(self):
        return isValid(self.owner) and getattr(self.owner, "panes", None) is self

    def focus_widget(self, frame):
        return frame.content.view

    def page(self):
        page = self.terminals_page
        if page is None or not isValid(page):
            page = self.terminals_page = self.owner.terminals_page() if isValid(self.owner) else None
        return page

    def say(self, text):
        page = self.page()
        if page is not None:
            page.status_line(text)

    def title(self, frame):
        return title_of(frame.content)

    def detached(self):
        return getattr(self.owner, "pane_origin", None) is not None

    def grip_for(self, frame):
        """A shell pane's grip in its header (left of the header's button); the tab's own terminal's at the top right of
        its terminal."""
        content = frame.content
        header = getattr(content, "host_header", None) if content is not self.owner else None
        if header is None or not isValid(header):
            return pane_tree.Grip(frame)
        grip = getattr(content, "pane_grip", None)
        if grip is None or not isValid(grip):
            grip = content.pane_grip = pane_tree.Grip(header)
            row = header.layout().itemAt(0).layout()
            row.insertWidget(max(0, row.count() - 1), grip)
        return grip

    def entries(self, frame):
        page = self.page()
        return entries(page, frame.content) if page is not None else self.move_entries(frame)

    def accepts(self, source, frame):
        why = super().accepts(source, frame)
        page = self.page()
        if why is None and (page is None or not splittable(page, self.owner)):
            why = tr("Only a session's terminal and its shells can be split")
        return why

    def may_leave(self, frame):
        page = self.page()
        return leave_why(page, frame.content) if page is not None else tr("Not a terminal of the app's tabs")

    def take(self, frame):
        page = self.page()
        return take_out(page, frame.content) if page is not None else None

    def receive(self, content, target, zone):
        return self.adopt(content, target, zone)

    # -- the terminals --

    def terminals(self):
        return self.contents()

    def insert(self, terminal, view, where, widget=None):
        """VIEW (a TerminalView) as a new pane beside (RIGHT) or below (DOWN) the pane of TERMINAL."""
        return self.adopt(view, self.frame_of(terminal), where)

    def adopt(self, view, target, zone):
        """The terminal VIEW (a new one, or one taken from elsewhere: its command runs on) as a pane at ZONE of the
        pane TARGET (None: the one with the keyboard)."""
        if self.root is None:
            self.start()
        view.pane_owner = self.owner
        view.pane_origin = None
        header = getattr(view, "host_header", None)
        if header is not None and isValid(header):
            header.button.hide()  # (a pane is not undocked: it moves to a tab or window of its own)
        frame = self.make_frame(view, view)
        self.put(frame, target, zone)
        return view

    def settle(self):
        if self.detached() and self.count() == 1:  # (a pane on its own: its grip stays, to drag it back)
            self.mark()
            self.show_grips()
            return
        super().settle()

    def running(self):
        return [frame.terminal for frame in self.frames if frame.terminal is not self.owner and frame.terminal.running]

    def end_all(self):
        """The commands of every pane end (the view is closing)."""
        for frame in list(self.frames):
            terminal = frame.terminal
            if terminal is not self.owner and isValid(terminal):
                terminal.close_terminal()

    def unframe(self):
        """The owner's own frame given up (it alone is left, and it goes elsewhere): its web view back in its place."""
        if self.count() != 1 or self.frames[0].content is not self.owner:
            return False
        frame, view, layout = self.frames[0], self.owner.view, self.owner.layout()
        hidden = frame.isHidden()
        self.release(frame)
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
        return True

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
        owner.panes = Tree(owner, page)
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
    has other panes), the pane's moves (Move left/right/up/down, Swap with..., Move to a new tab, Move to a new window)
    and - for a pane taken out into a tab or window of its own - Put back into TAB. (text, enabled, why, callback, tip,
    icon) as widgets.context_menu takes them."""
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
        frame = tree.frame_of(leaf_of(page, view))
        if frame is not None and tree.count() > 1:
            found += [*tree.move_entries(frame)]
            why = detach_why(page, view)
            found += [(tr("Move to a new tab"), why is None, why, lambda: to_tab(page, view),
                       tr("This pane as a tab of its own; its command runs on"), None),
                      (tr("Move to a new window"), why is None, why, lambda: to_window(page, view),
                       tr("This pane in a window of its own; its command runs on"), None)]
    back = back_entry(page, owner_of(view))
    return found + ([back] if back is not None else [])


# -- a pane taken out and put back --

def title_of(view):
    """What the terminal VIEW is called in a menu or a tab: its shell's title, else its tab's."""
    from . import host_shell
    shell = host_shell.of(view) if isValid(view) else None
    return shell.title() if shell is not None else str(getattr(view, "tab_title", "") or "")


def leave_why(page, view):
    """Why the terminal VIEW cannot leave where it is for another tab's panes (a sentence), or None: a pane can; the
    terminal of a tab only when it is a shell with no panes of its own (it was a pane, or a shell's tab)."""
    from . import host_shell
    if is_pane(view):
        return None
    if host_shell.of(view) is None:
        return tr("This pane is the tab itself: move the panes beside it")
    tree = getattr(view, "panes", None)
    if tree is not None and tree.count() > 1:
        return tr("It has panes of its own: move or close them first")
    return None


def take_out(page, view):
    """The terminal VIEW out of where it is - a pane of a tree, a tab, a window, a place inside its agent's tab -,
    its command running on; None when it cannot leave (leave_why)."""
    if leave_why(page, view) is not None:
        return None
    shells = page.host_shells
    if is_pane(view):
        owner = owner_of(view)
        tree = owner.panes
        frame = tree.frame_of(view)
        if frame is None:
            return None
        tree.detach(frame)
        tree.release(frame)
        frame.layout().removeWidget(view)
        view.hide()
        view.setParent(owner)  # (until its new place takes it: never left to Python)
        frame.hide()
        frame.deleteLater()
        tree.settle()
        view.pane_owner = None
        if tree.count() == 0 and not tree.alone:
            QTimer.singleShot(0, lambda: close_owner(page, owner))
        page.update_close_key()
        return view
    tree = getattr(view, "panes", None)
    if tree is not None and tree.root is not None:
        tree.unframe()
    view.panes = None
    window = shells.frame_of(view)
    if window is not None:
        window.returning = True
        window.layout().removeWidget(view)
        view.setParent(None)
        shells.frames.remove(window)
        window.close()
    elif shells.home_of(view) is not None:
        shells.take_out(view)
        view.shell_home = None
    else:
        index = page.index_of(view)
        if index >= 0:
            page.tabs.removeTab(index)
    view.hide()
    page.update_close_key()
    return view


def origin_of(page, view):
    """(the owner, the terminal beside it, the side it was on) of the pane VIEW: where Put back puts it."""
    tree = tree_of(view)
    frame = tree.frame_of(view) if tree is not None else None
    if frame is None:
        return None
    splitter = frame.parentWidget()
    if not isinstance(splitter, QSplitter) or splitter.count() < 2:
        return (tree.owner, None, RIGHT)
    index, horizontal = splitter.indexOf(frame), splitter.orientation() == Qt.Orientation.Horizontal
    if index > 0:
        leaves = list(pane_tree.Tree.walk(splitter.widget(index - 1)))
        return (tree.owner, leaves[-1].content if leaves else None, RIGHT if horizontal else DOWN)
    leaves = list(pane_tree.Tree.walk(splitter.widget(1)))
    return (tree.owner, leaves[0].content if leaves else None, LEFT if horizontal else UP)


def detach_why(page, view):
    """Why the pane of VIEW (see leaf_of) cannot go to a tab or a window of its own (a sentence), or None."""
    from . import host_shell
    leaf = leaf_of(page, view)
    if not is_pane(leaf):
        return tr("This pane is the tab itself: move the panes beside it")
    if host_shell.of(leaf) is None:
        return tr("Only a shell's pane can have a tab of its own")
    return None


def taken_for_own(page, view):
    """The pane of VIEW out of its tree for a tab or window of its own: (the terminal, where it came from), or None."""
    leaf = leaf_of(page, view)
    why = detach_why(page, view)
    if why is not None:
        page.status_line(why)
        return None
    origin = origin_of(page, leaf)
    if take_out(page, leaf) is None:
        return None
    leaf.pane_origin = origin
    leaf.host_header.button.show()
    return leaf, origin


def own_frame(page, view):
    """VIEW (a pane on its own now) framed in a tree of its own: its grip drags it back."""
    tree = view.panes = Tree(view, page)
    tree.start()
    return tree


def to_tab(page, view):
    """Move to a new tab: the pane of VIEW as a tab of the Terminals page (after the others), its command running on."""
    from . import host_shell
    taken = taken_for_own(page, view)
    if taken is None:
        return None
    leaf = taken[0]
    leaf.shell_home = None
    index = page.tabs.addTab(leaf, host_shell.of(leaf).tab_text())
    page.host_shells.mark_tab(leaf, index)
    own_frame(page, leaf)
    leaf.show()
    page.tabs.setCurrentIndex(index)
    leaf.host_header.show_state()
    leaf.view.setFocus()
    page.update_close_key()
    return index


def to_window(page, view):
    """Move to a new window: the pane of VIEW in a window of its own (a shell's window: host_shell.Frame), its command
    running on."""
    from . import browser_tabs, host_shell
    taken = taken_for_own(page, view)
    if taken is None:
        return None
    leaf, shells = taken[0], page.host_shells
    leaf.shell_home = None
    window = host_shell.Frame(shells, leaf)
    shells.frames.append(window)
    own_frame(page, leaf)
    leaf.host_header.show_state()
    browser_tabs.raise_window(window, page)
    leaf.view.setFocus()
    page.update_close_key()
    return window


def back_why(page, view):
    """Why the pane VIEW, out in a tab or window of its own, cannot go back where it came from (a sentence), or None."""
    origin = getattr(view, "pane_origin", None)
    owner = origin[0] if origin else None
    shells = page.host_shells
    if owner is None or not isValid(owner) or (page.index_of(owner) < 0 and shells.frame_of(owner) is None
                                               and shells.home_of(owner) is None):
        return tr("Its tab is closed: drag it onto a pane of another tab")
    if leave_why(page, view) is not None:
        return leave_why(page, view)
    tree = getattr(owner, "panes", None)
    if tree is not None and tree.count() >= LEAVES_MAX:
        return tr("{count} panes are open here: close one first.", count=LEAVES_MAX)
    if not splittable(page, owner):
        return tr("Only a session's terminal and its shells can be split")
    return None


def tab_name(page, owner):
    """The name of the tab (or window) OWNER is in, for Put back into TAB."""
    index = page.index_of(owner)
    if index >= 0:
        return page.tabs.tabText(index)
    return title_of(owner)


def back_entry(page, view):
    """Put back into TAB for VIEW (a pane out in a tab or window of its own), or None for any other terminal."""
    origin = getattr(view, "pane_origin", None) if isValid(view) else None
    if origin is None or is_pane(view):
        return None
    why = back_why(page, view)
    owner = origin[0]
    name = tab_name(page, owner) if isValid(owner) else ""
    return (tr("Put back into {tab}", tab=name) if name else tr("Put back"), why is None, why,
            lambda: put_back(page, view), tr("Back as a pane where it was; its command runs on"), None)


def put_back(page, view):
    """The pane VIEW (out in a tab or window of its own) back into the panes of the tab it came from, beside the pane
    it was beside (else the one with the keyboard there); its command runs on."""
    why = back_why(page, view)
    if why is not None:
        page.status_line(why)
        return False
    owner, neighbour, zone = view.pane_origin
    if take_out(page, view) is None:
        return False
    if getattr(owner, "panes", None) is None:
        owner.panes = Tree(owner, page)
    tree = owner.panes
    target = tree.frame_of(neighbour) if neighbour is not None and isValid(neighbour) else None
    tree.adopt(view, target, zone)
    shows(page, owner)
    tree.focus(tree.frame_of(view))
    page.update_close_key()
    return True


def shows(page, owner):
    """The tab (window, place in its agent's tab) of OWNER is shown."""
    from . import browser_tabs
    shells = page.host_shells
    window = shells.frame_of(owner)
    home = shells.home_of(owner)
    if window is not None:
        browser_tabs.raise_window(window, page)
    elif home is not None:
        shells.show_inside(home, owner, select=True, focus=False)
    elif page.index_of(owner) >= 0:
        page.tabs.setCurrentWidget(owner)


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
    page.pane_follow = pane_tree.follow_drags(page.tabs)  # (a pane dragged over a tab: that tab is shown)
    for name, sequence in KEYS.items():
        shortcut = QShortcut(QKeySequence(sequence), page)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(lambda n=name: act(n))
        keys.append(shortcut)
    return keys
