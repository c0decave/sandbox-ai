"""What the main window is made of: the navigation (SECTIONS), the project bar and tabs, the page stack, the docks."""
from __future__ import annotations

import os
import time
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QDockWidget, QFrame, QHBoxLayout, QLabel, QScrollArea, QStackedWidget, QTabBar, QWidget,
)
from PySide6.QtCore import QEvent, QObject, QSize, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut

from .i18n import N_, tr
from . import backend, start_link, theme, why_view, widgets
from .start_tree import owners
from .files import printable
from .widgets import safe_tooltip, tame_combos
from .host_choice import valid_host

from .ui_common import alive, LOCAL
from .ui_sessions_data import STATE_TITLES
from .ui_hooks import background


QUIT_WAIT = 10  # seconds the window waits, when it is closed, for the work still running
SESSION_GRACE = 60  # seconds after a logout request after which the logout counts as cancelled
TRAY_WAIT = 30  # seconds a start at login waits for the system tray to appear


# The navigation: sections with their pages, in this order (Ctrl+1 ... Ctrl+9 open the first nine).
# (user 2026-11-24: the page Start is called Board, and it stands in the section of what runs, renamed Project; user
# 2026-11-18: the terminals right after the sessions they belong to, then the approvals)
SECTIONS = ((N_("Project"), (("launch", N_("Board")), ("board", N_("Board")), ("sandboxes", N_("Sessions")),
                             ("terminals", N_("Terminals")), ("approvals", N_("Approvals")))),
            # Manage before Monitoring, the Files page first under Manage (it manages files; it watches nothing).
            (N_("Manage"), (("files", N_("File manager")), ("kits", N_("Kits & plugins")), ("mcp", N_("MCP servers")),
                            ("llm", N_("LLM servers")), ("images", N_("Images")), ("credentials", N_("Credentials")),
                            ("team", N_("Teams")), ("prompts", N_("Prompts")))),
            (N_("Monitoring"), (("connections", N_("Connections")), ("activity", N_("Activity")),
                             ("traffic", N_("LLM traffic")), ("statistics", N_("Statistics")),
                             ("monitor", N_("System monitor")))),
            (N_("System"), (("system", N_("System")), ("hosts", N_("Hosts")), ("help", N_("Help")))))
PAGES = tuple(page for _, pages in SECTIONS for page in pages)
# The Start page has two views of one start, with a switch above them (start_link.py): Board ("board", the default)
# and Expert ("launch": every option a field, and the command line). Each view is a page of the window of its own key -
# its panels, help, video and tour are its own - but the navigation has one entry for both, Start: the row of
# "launch". VIEW_OF: {a view without a row of its own: the page whose row it is shown under}.
VIEW_OF = {"board": "launch"}
# A view of the Board page by its own name, where the page's name alone does not say which (Go, the area tours).
VIEW_TITLES = {"launch": N_("Board: Expert view"), "board": N_("Board: Board view")}
START_VIEWS = start_link.VIEW_KEYS
SHORTCUT_PAGES = 9
HISTORY_KEPT = 50  # the steps Back can go (MainWindow.page_history)
SHOW_ME_SECONDS = 6  # how long the Help's "Show me" outlines a control
NOTIFY_AT_ONCE = 5  # new questions announced one by one at once; more are counted in one notification
NAV_WIDTH, COMPACT_NAV_WIDTH = 224, 52  # the navigation with titles, and as a strip of icons
STATUS_ABOUT = 200  # characters the Sessions page's two status lines ask for at most (cut where their row ends)
NAV_MAX_WIDTH = 300  # the navigation with titles at most, however long a title is in the language chosen
OWN_START_WINDOW = 120  # seconds in which a run that shows up is the one the app just started in its terminal
START_MESSAGE_MS = 15000  # the status line's "sandbox-ai VERSION from PATH" at the start (the version stays bottom right)
PROJECT_SOURCES = {"recent": N_("opened in this app"), "trusted": N_("trusted project configuration"),
                   "session": N_("a session"), "running": N_("a running sandbox"),
                   "approvals": N_("answers remembered always"), "earlier": N_("an earlier run")}
PROJECT_STATES = {"none": N_("no .sandbox-ai.json yet"), "trusted": N_(".sandbox-ai.json trusted"),
                  "changed": N_(".sandbox-ai.json changed since you trusted it"),
                  "untrusted": N_(".sandbox-ai.json not trusted yet"), "unreadable": N_(".sandbox-ai.json cannot be read")}
# What each state means for a start in the project: the project bar's icon says it on hover.
PROJECT_STATE_MEANINGS = {
    "none": N_("This folder has no project configuration: a start here takes only the options you give it. A click "
               "here opens Save as project configuration…, which writes one."),
    "trusted": N_("You reviewed this file and trusted exactly its content: every start in this folder applies its "
                  "options. If it changes, it is not used until you trust it again."),
    "changed": N_("The file changed since you trusted it: the launcher refuses to start here until you review and "
                  "trust it again: a click here shows it for that."),
    "untrusted": N_("Nobody has trusted this file yet: the launcher refuses to start here until you review and trust "
                    "it: a click here shows it for that."),
    "unreadable": N_("The file is there but cannot be read: the launcher cannot use it.")}
PROJECT_WARNINGS = ("changed", "untrusted", "unreadable")  # states that hold up a start in the project


def middle(text, limit=90):
    text = str(text)
    return text if len(text) <= limit else text[:limit // 2 - 1] + "…" + text[-(limit // 2):]


class KnownProjects(QObject):
    """SandboxAI.known_projects() as last read, read again in the background (it reads sandbox-ai's registry, which
    may ask Podman, and the folders of sessions): the "+" menu of the tabs and the menus show at once what is known and
    change when a newer read differs (changed)."""
    changed = Signal()

    def __init__(self, sai, parent=None):
        super().__init__(parent)
        self.sai, self.value, self.reading, self.again = sai, [], None, False

    def refresh(self):
        if self.reading is not None:
            self.again = True
            return
        self.again = False
        self.reading = background(self.sai.known_projects, timeout=60, done=self.read)

    def read(self, result, error):
        self.reading = None
        if error is None and list(result) != self.value:
            self.value = list(result)
            self.changed.emit()
        if self.again:
            self.refresh()


# What a click on the project bar's state does (go_to: the Expert view's own action; dead-end audit r5 S15: the
# tooltip said "Review and trust… on the Board page" and nothing could be pressed).
PROJECT_STATE_ACTIONS = ("none", "changed", "untrusted")


class StateIcon(QLabel):
    """The project bar's state icon: pressed (the mouse, Return or Space) it does ACT when it has one."""

    def __init__(self):
        super().__init__()
        self.act = None

    def set_action(self, act):
        self.act = act
        self.setCursor(Qt.CursorShape.PointingHandCursor if act else Qt.CursorShape.ArrowCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus if act else Qt.FocusPolicy.NoFocus)

    def mouseReleaseEvent(self, event):  # noqa: N802 - Qt's name
        if self.act is not None and event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.pos()):
            self.act()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):  # noqa: N802 - Qt's name
        if self.act is not None and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.act()
            return
        super().keyPressEvent(event)


class ProjectBar(QWidget):
    """The header row at the top of the window: at its left the state of the current project's .sandbox-ai.json as an
    icon (its name and meaning on hover) - no count of what runs and no folder (the user 2026-12-15: "kann weg"; the
    tab names the project); at its right the buttons (the app's browser, the videos, the emergency stop, the
    window's controls). The project itself is chosen with the tabs and their "+" (the user 2026-12-12: the project
    drop-down at the top left "frisst nur Platz"); this row is as high as its buttons."""

    def __init__(self, sai):
        super().__init__()
        self.sai, self.path = sai, None
        # A child of the bar: a QObject of Python's own whose signal is connected to a lambda that refers to the bar
        # would keep both alive for good (the connection is held in C++, where the cycle collector does not look).
        self.known = KnownProjects(sai, self)
        self.setObjectName("projectBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 2, 12, 2)
        # The state of its .sandbox-ai.json as an icon (theme.TRUST_GLYPHS); hovering says which and what it means.
        self.state, self.state_key = StateIcon(), None
        self.state.setFixedSize(QSize(20, 20))
        layout.addWidget(self.state)
        layout.addStretch(1)
        self.controls = layout
        self.show_state(None)

    def add_controls(self, buttons, window_buttons=()):
        """BUTTONS (the browser, the emergency stop) and the window's own WINDOW_BUTTONS (minimize, maximize, full
        screen, tray, quit) at the right end: in one row where there is room; on a narrow window (a 800 px screen)
        the window's buttons go below the others, together (Board review 2, R2-19: as one row the bar set the
        window's least width, 878 px with the light theme's icons)."""
        self.controls.addSpacing(10)
        holder = QWidget()
        row = widgets.FlowLayout(holder, line=True)
        for group in (buttons, window_buttons):
            if group:
                row.addWidget(widgets.together(*group))
        self.controls.addWidget(holder, 0, Qt.AlignmentFlag.AlignVCenter)
        self.control_row = holder

    def restyle(self):
        self.show_state(self.state_key, self.state_detail)

    def show_project(self, path, state=None, detail=""):
        """PATH as the current project; STATE: of its .sandbox-ai.json (a key of PROJECT_STATES; None: not read
        yet), DETAIL: why it cannot be read."""
        self.path = path
        self.show_state(state if path else None, detail)

    def show_state(self, state, detail=""):
        """The icon of the .sandbox-ai.json's STATE (None: none shown); its tooltip and accessible name say the
        state, the tooltip also what it means (and DETAIL: why it cannot be read)."""
        self.state_key, self.state_detail = (state, detail) if state in PROJECT_STATES else (None, "")
        self.state.setVisible(self.state_key is not None)
        self.state.set_action(self.state_action if self.state_key in PROJECT_STATE_ACTIONS else None)
        if self.state_key is None:
            self.state.clear()
            self.state.setToolTip("")
            self.state.setAccessibleName("")
            return
        self.state.setPixmap(theme.trust_glyph(state, 20).pixmap(20, 20))
        name = tr(PROJECT_STATES[state])
        meaning = tr(PROJECT_STATE_MEANINGS[state]) + (f" ({printable(detail)[:200]})" if detail else "")
        self.state.setToolTip(safe_tooltip(f"{name}\n{meaning}"))
        self.state.setAccessibleName(name)
        self.state.setAccessibleDescription(meaning)

    def state_action(self):
        """The state's own way on, in the Expert view: the file reviewed for the trust (changed, not trusted yet), or
        Save as project configuration… (none yet)."""
        from . import go_to
        path = self.path
        if self.state_key == "none":
            return go_to.open(self, "launch", "write_button")
        return go_to.open(self, "launch", lambda page: page.load_project(path))


MENU_LOGO_PX = 18  # the logo at the menu bar's left
USAGE_START_MS = 3000  # the header's usage limits are read first this long after the window is shown
SECTION_ROLE = Qt.ItemDataRole.UserRole + 1  # the navigation's section headers
STATE_COLORS = {"running": "ok", "paused": "warn", "starting": "warn", "stopped": "muted", "damaged": "bad",
                "failed": "bad", "orphaned": "bad"}
# A session's or sandbox's tab in the window's tab row whose start ended normally closes by itself after this moment
# (the human sees it end); one whose run failed (an exit status other than 0) stays, marked as failed.
AUTO_CLOSE_MS = 3000
VIDEO_PROBE_SECONDS = 4  # after the start: is there something to download? (probe_video_offer)
ACTIVE_TAB_STATES = ("running", "paused", "starting", "orphaned")


def menu_text(text):
    """TEXT for a menu entry or tab: shown as it is (an & would mark a shortcut key)."""
    return printable(text).replace("&", "&&")


def project_entry(path, host=None):
    """The tab of a project folder of this machine, or (HOST given) of a folder of that host of `sandbox-ai hosts`:
    its path stays that host's as it is there - never resolved or looked at here - and the key names the host."""
    if host and host != LOCAL:
        return {"key": f"project:{host}:{path}", "kind": "project", "path": str(path), "host": host}
    path = os.path.realpath(os.path.expanduser(str(path)))
    return {"key": f"project:{path}", "kind": "project", "path": path}


def parts_of_starts(instances):
    """The keys of INSTANCES (backend.Instance, of any hosts) that belong to another start (start_tree.owners, host by
    host): the starts the Sessions page shows below another one."""
    hosts = {}
    for instance in instances:
        hosts.setdefault(getattr(instance, "host", "local"), []).append(instance)
    return {key for group in hosts.values() for key in owners(group)}


def instance_entry(instance):
    """The tab of a session or sandbox (backend.Instance)."""
    kind = "session" if instance.kind == "session" else "run"
    name = instance.session if kind == "session" else instance.run
    # Keyed by its id (a session's directory, a run's registry name): a rename keeps the tab; NAME is what attach takes.
    ident = getattr(instance, "ident", None) if kind == "session" else instance.run
    ident = ident if backend.valid_run(ident) else name
    entry = {"key": f"{kind}:{ident}", "kind": kind, "name": name, "id": ident, "path": instance.project or "",
             "agent": instance.agent, "backend": instance.backend, "state": instance.state}
    if instance.state == "orphaned":  # (its tooltip: why it runs without its supervisor - why_view.orphan_notice)
        notice = why_view.orphan_notice(getattr(instance, "host", LOCAL), instance.name, instance.record)
        entry["problem"] = f"{notice['title']}\n{notice['text']}"
    return entry


def tab_entry(value):
    """A saved tab ({"kind", "path", "name"} from the settings) as a tab entry, or None if it is not one (a
    project whose folder is gone, a damaged value)."""
    if not isinstance(value, dict):
        return None
    kind, path, name = value.get("kind"), value.get("path"), value.get("name")
    path = path if isinstance(path, str) and os.path.isabs(path) and "\0" not in path else ""
    host = value.get("host")
    if kind == "project" and host:  # a folder of another host: never looked at here
        return project_entry(path, host) if path and valid_host(host) and host != LOCAL else None
    if kind == "project":  # kept while the disk does not answer at once (the tab looks again when shown)
        return project_entry(path) if path and backend.is_folder(path) is not False else None
    if kind in ("session", "run") and backend.valid_run(name):
        ident = value.get("id") if backend.valid_run(value.get("id")) else name
        return {"key": f"{kind}:{ident}", "kind": kind, "name": name, "id": ident, "path": path, "agent": "",
                "backend": "", "state": "stopped"}
    return None


class ProjectTabs(widgets.ArrowTabBar):
    """The open projects, sessions and sandboxes. Closable, movable, closed with a middle click too; the
    entry of a tab (its tab data) says what it stands for. The app's tab row: ← → at its end when they do not fit."""
    middle_clicked = Signal(int)

    def __init__(self):
        super().__init__()
        self.setObjectName("projectTabs")
        self.setMovable(True)
        self.setExpanding(False)
        self.setDocumentMode(True)
        self.setIconSize(QSize(14, 14))
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

    def mouseReleaseEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.MiddleButton:
            index = self.tabAt(event.position().toPoint())
            if index >= 0:
                self.middle_clicked.emit(index)
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def entry(self, index):
        data = self.tabData(index) if 0 <= index < self.count() else None
        return dict(data) if isinstance(data, dict) else None

    def find(self, key):
        return next((i for i in range(self.count()) if (self.entry(i) or {}).get("key") == key), -1)

    def add(self, entry, index=None):
        """Insert a tab for ENTRY at INDEX (default: the end); when it is the first, it becomes current and
        currentChanged is sent once its entry is there."""
        first = self.count() == 0
        self.blockSignals(True)
        try:
            index = self.insertTab(self.count() if index is None else index, "")
            holder, _close = widgets.tab_close_button(self)  # (inside the tab: Qt puts it flush with its edge)
            widgets.set_tab_button(self, index, QTabBar.ButtonPosition.RightSide, holder)  # (Qt's own [x] goes)
            self.set_entry(index, entry)
        finally:
            self.blockSignals(False)
        if first:
            self.currentChanged.emit(index)
        return index

    def set_entry(self, index, entry):
        self.setTabData(index, dict(entry))
        self.decorate(index)

    def decorate(self, index):
        entry = self.entry(index)
        if entry is None:
            return
        close = getattr(self.tabButton(index, QTabBar.ButtonPosition.RightSide), "close_button", None)
        if close is not None:
            close.setIcon(theme.glyph("quit", theme.colors()["text"], 12))
        path = entry.get("path") or ""
        if entry["kind"] == "project":
            self.setTabText(index, menu_text(Path(path).name or path))
            self.setTabIcon(index, theme.glyph("project", theme.colors()["text"], 16))
            self.setTabToolTip(index, safe_tooltip(tr("{folder} on {host}", folder=path, host=entry["host"])
                                                   if entry.get("host") else path))
            return
        state = entry.get("state") or "stopped"
        details = ", ".join(filter(None, [entry.get("agent"), entry.get("backend")]))
        text = menu_text(entry.get("name", "") + (f" ({details})" if details else ""))
        if self.tabText(index) != text:  # (a text set again lays the whole row out again, unchanged too)
            self.setTabText(index, text)
        self.setTabIcon(index, theme.dot(STATE_COLORS.get(state, "muted")))
        kind = tr("Session") if entry["kind"] == "session" else tr("Run")
        tip = safe_tooltip(" · ".join(filter(None, [
            f"{kind} {entry.get('name', '')}", details, tr(STATE_TITLES.get(state, state)), path]))
            + (f"\n{entry['problem']}" if entry.get("problem") else ""))
        if self.tabToolTip(index) != tip:
            self.setTabToolTip(index, tip)

    def restyle(self):
        for index in range(self.count()):
            self.decorate(index)


# The pages with a host chooser of their own, which follow the host chosen on the Sessions page (host_choice.HostFollow):
# key -> ([its choosers, the page's own first], the line beside it that says whose host it shows). Not the Start page
# and the Board: they choose where a start runs, kept with the project and the board.
FOLLOWERS = {
    "approvals": lambda page: ([page.host_filter, page.always_host, page.history_host], page.follow_note),
    "mcp": lambda page: ([page.host_choice], page.follow_note),
    "llm": lambda page: ([page.host_box], page.follow_note),
    # (whose sandboxes the left pane offers: that host's, the pane showing one of them)
    "files": lambda page: ([page.host_box], page.follow_note),
    **{key: (lambda page: ([page.hosts.box], page.hosts.note))
       for key in ("kits", "images", "credentials", "team", "connections", "activity", "traffic", "statistics",
                   "monitor", "prompts")},
}
# Pages with a canvas or terminal of their own that fills the page: never in a scroll area.
UNSCROLLED_PAGES = ("board", "terminals")
# The order the pages are made in. A lazy window (the app's start) makes FIRST_PAGES with itself - the first page, the
# Board and the open questions (their panels are the window's), what runs (the tabs follow it) - and the others after
# the first paint (LAZY_START ms after it: the first moments are the human's; in the tray: after LAZY_FALLBACK ms), or
# when they are first asked for: one at a time, LAZY_STEP ms apart, each once the mouse and the keyboard rested LAZY_QUIET ms and the other threads used less than LAZY_BUSY of
# a processor (waited for LAZY_PATIENCE steps at most).
BUILD_ORDER = ("launch", "board", "sandboxes", "activity", "approvals", "connections", "statistics", "files", "kits",
               "mcp", "llm", "team", "images", "credentials", "terminals", "system", "hosts", "help", "traffic",
               "monitor", "prompts")
FIRST_PAGES = ("launch", "board", "sandboxes", "approvals")
LAZY_START, LAZY_STEP, LAZY_FALLBACK, LAZY_QUIET, LAZY_BUSY, LAZY_PATIENCE = 1000, 50, 3000, 400, 0.25, 20
PROJECT_PAGES = ("launch", "files", "approvals", "sandboxes", "kits", "statistics", "team")  # (set_project)
# The pages the current project (the tab chosen) changes - MainWindow.apply_project: the Start page's workspace, the
# Board, Sandboxes and Approvals (its rows and questions marked), Connections and Statistics (its logs), Files (its
# folder), Kits (what it uses), Teams (the workspace a new team is offered). On the others the tabs are hidden.
# Of these the strip with the tabs is shown on PROJECT_TAB_DEFAULT only (user 2026-12-13: the tabs on Sessions,
# Approvals, File manager, Teams and Connections "nehmen nur weiter Platz weg"); the setting project_tab_pages (Settings >
# Window, View > Show the project tabs on this page) brings any of them back, at once. The current project applies on
# all of them either way (apply_project).
PROJECT_TAB_PAGES = backend.PROJECT_TAB_PAGES
PROJECT_TAB_DEFAULT = backend.PROJECT_TAB_DEFAULT
SCROLL_MIN_HEIGHT = 220  # the height a scrolled page may shrink to before the window does
# The width a scrolled page may shrink to before the window does: a wider page scrolls sideways there instead of
# making the window wider than the screen (and Qt never shrinks a window back by itself).
SCROLL_MIN_WIDTH = 640
# The main window's minimum size: ONE, from its construction to its end, whatever page is shown (flicker review 3,
# 2026-12-10). A window manager that tiles (spectrwm, i3, dwm) keeps to the minimum a window tells it (WM_NORMAL_HINTS),
# grows the window to it and never makes it smaller again - and the window used to tell it at every change of what its
# layout needed: the page shown, its panels, the navigation's titles in the language chosen (570 to 900 px wide; 8 times
# in the first seconds of the lazy start). The width is what half of a 1366 px screen gives (a tile beside a terminal);
# the pages scroll below what they need (PageScroll; the Board and the Terminals fit it themselves), the project bar
# and the tabs fit it in every language and theme (test_flicker_min), and the navigation is the strip of icons below
# NARROW_NAV_WIDTH (the titles need up to 812 px of window with the chrome in the languages and themes there are),
# whatever was chosen. The height: the chrome (about 310 px) and a page of 170.
MAIN_MIN_WIDTH, MAIN_MIN_HEIGHT = 640, 480
NARROW_NAV_WIDTH = 840
# What the stack of pages asks of the window's layout (the pages' own minimums are theirs): less than the room at the
# minimum window, so that a page never makes the layout wider or higher than MAIN_MIN_*.
PAGE_MIN_WIDTH, PAGE_MIN_HEIGHT = 200, 120


def make_llm_page(sai):
    from .llm_page import LlmPage
    return LlmPage(sai)


def make_monitor_page(sai):
    from .monitor_page import MonitorPage
    return MonitorPage(sai)


def make_team_page(sai, in_terminal):
    from .team_page import TeamPage
    return TeamPage(sai, in_terminal)


class PageScroll(QScrollArea):
    """A page that scrolls when the window is lower or narrower than the page needs, instead of squeezing its
    sections (Settings, Credentials, long forms) or cutting text off; it asks the window for at most
    SCROLL_MIN_HEIGHT x SCROLL_MIN_WIDTH, so that no page makes the window larger than the screen."""

    def __init__(self, page=None):
        super().__init__()
        self.setObjectName("pageScroll")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        if page is not None:  # (a page made later is put in when it is made: MainWindow.build_page)
            self.setWidget(page)

    def minimumSizeHint(self):  # noqa: N802
        if self.widget() is None:
            return super().minimumSizeHint()
        hint = self.widget().minimumSizeHint()
        bar = self.verticalScrollBar().sizeHint().width()
        return QSize(min(hint.width() + bar, SCROLL_MIN_WIDTH), min(hint.height(), SCROLL_MIN_HEIGHT))

    def sizeHint(self):  # noqa: N802
        return self.widget().sizeHint() if self.widget() is not None else super().sizeHint()


class PageStack(QStackedWidget):
    """The pages. Most sit in a PageScroll; currentWidget() and setCurrentWidget() speak of the pages themselves.
    Its minimum size is one for all pages (minimumSizeHint): the main window's does not change with the page."""

    def __init__(self):
        super().__init__()
        self.currentChanged.connect(self.shown)

    def shown(self, _index=None):
        """A page is shown: its combo boxes with long items (filled meanwhile) no wider than about 28 characters
        (tame_combos)."""
        page = self.currentWidget()
        if page is not None:
            tame_combos(page)
            widgets.name_views(page)
        self.updateGeometry()

    def add_page(self, page, scroll=True):
        return self.addWidget(PageScroll(page) if scroll else page)

    def add_holder(self, key):
        """An empty place for page KEY, made later (MainWindow.build_page): replace_holder puts it there."""
        holder = QWidget()
        holder.setObjectName(f"pageHolder-{key}")
        self.addWidget(holder)
        return holder

    def replace_holder(self, holder, frame):
        """FRAME (a page, or the PageScroll it is put in) in the place of HOLDER."""
        index = self.indexOf(holder)
        self.insertWidget(index, frame)
        if QStackedWidget.currentWidget(self) is holder:
            QStackedWidget.setCurrentWidget(self, frame)
        self.removeWidget(holder)
        holder.deleteLater()

    def frame_of(self, page):
        for index in range(self.count()):
            frame = self.widget(index)
            if frame is page or (isinstance(frame, PageScroll) and frame.widget() is page):
                return frame
        return None

    def currentWidget(self):  # noqa: N802
        frame = super().currentWidget()
        return frame.widget() if isinstance(frame, PageScroll) else frame

    def setCurrentWidget(self, page):  # noqa: N802
        frame = self.frame_of(page)
        if frame is not None:
            super().setCurrentWidget(frame)

    def minimumSizeHint(self):  # noqa: N802
        """The same for every page (PAGE_MIN_*): the window's minimum size is its own (MAIN_MIN_*) and does not follow
        the page shown. A page that needs more scrolls (PageScroll) or is cut at its edge (the Board, the Terminals:
        their parts wrap and fold)."""
        return QSize(PAGE_MIN_WIDTH, PAGE_MIN_HEIGHT)

    def sizeHint(self):  # noqa: N802
        frame = super().currentWidget()
        return frame.sizeHint() if frame is not None else super().sizeHint()


class InputWatch(QObject):
    """When the human last used the mouse or the keyboard anywhere in the app (last: time.monotonic()), while it is
    installed (MainWindow.build_later: until every page is made)."""
    KINDS = {QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseMove, QEvent.Type.Wheel,
             QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate}

    # Watched where the platform's input arrives first: the app's own windows (their QWindow), each one shown or given
    # the focus meanwhile (a dialog). Never with a filter on the whole application: a filter in Python sees every event
    # of every object, Chromium's of the terminal tabs too, and with one installed the next terminal tab ended the
    # process (a segmentation fault in PySide; stability round 3, the soak).

    def __init__(self, app):
        super().__init__()
        self.app, self.last, self.windows, self.paused = app, 0.0, [], False
        app.focusWindowChanged.connect(self.focused)
        self.resume()

    def eventFilter(self, _watched, event):  # noqa: N802
        if event.type() in self.KINDS:
            self.last = time.monotonic()
        return False

    def own_windows(self):
        return [handle for widget in QApplication.topLevelWidgets() if alive(widget) and widget.isVisible()
                and (handle := widget.windowHandle()) is not None and alive(handle)]

    def watch(self, window):
        """Watch WINDOW (once). A window that goes is forgotten as it goes: dialogs are deleted when they close, and
        a wrapper kept of one - its address taken by a new window - raised "already deleted" at every focus change."""
        try:
            if not alive(window) or any(seen is window for seen in self.windows):
                return
            window.installEventFilter(self)
            self.windows.append(window)
            window.destroyed.connect(lambda _=None, w=window: self.forget(w))
        except RuntimeError:  # gone meanwhile
            return

    def forget(self, window):
        self.windows = [seen for seen in self.windows if seen is not window]

    def focused(self, window):
        if self.app is None or self.paused or window is None or not alive(window):
            return
        if any(own is window for own in self.own_windows()):
            self.watch(window)

    def pause(self):
        self.paused = True
        for window in self.windows:
            if alive(window):
                window.removeEventFilter(self)
        self.windows = []

    def resume(self):
        if self.app is None:
            return
        self.paused = False
        for window in self.own_windows():
            self.watch(window)

    def stop(self):
        if self.app is not None:
            self.pause()
            try:
                self.app.focusWindowChanged.disconnect(self.focused)
            except (RuntimeError, TypeError):
                pass
            self.app = None


class SideButtons(QObject):
    """The mouse's side buttons (back, forward, and the one after them: the settings) anywhere over the window and its
    floated panels: watched on their QWindow, where the input arrives before any widget gets it - lists, tables,
    text fields, the board and the terminals' web views take a press of any button and never pass it on to the
    window. Never with a filter on the whole application (see InputWatch). The press goes to WINDOW.side_button;
    the press, its release and a double click of those buttons go nowhere else."""
    BUTTONS = (Qt.MouseButton.BackButton, Qt.MouseButton.ForwardButton, Qt.MouseButton.TaskButton)
    KINDS = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick)

    def __init__(self, window):
        super().__init__(window)
        self.window, self.watched = window, []

    def watch(self, handle):
        try:
            if handle is None or not alive(handle) or any(seen is handle for seen in self.watched):
                return
            handle.installEventFilter(self)
            self.watched.append(handle)
            handle.destroyed.connect(lambda _=None, h=handle: self.forget(h))
        except RuntimeError:  # gone meanwhile (see InputWatch.watch)
            return

    def forget(self, handle):
        self.watched = [seen for seen in self.watched if seen is not handle]

    def eventFilter(self, _watched, event):  # noqa: N802
        if event.type() not in self.KINDS or event.button() not in self.BUTTONS:
            return False
        if event.type() == QEvent.Type.MouseButtonPress:
            self.window.side_button(event.button())
        return True


class PanelDock(QDockWidget):
    """A panel of a page (View > Panels): closing it by its button is remembered (closed_by_user); hiding
    it because another page is shown is not."""
    closed_by_user = Signal()

    def closeEvent(self, event):  # noqa: N802
        super().closeEvent(event)
        self.closed_by_user.emit()


def escape_closes(dock):
    """Esc closes a panel floated out of the window (as it closes the app's dialogs): a shortcut of that panel, on
    only while it floats (docked, Esc keeps its meaning in the window - the board folds its properties). Never an
    application-wide filter (see InputWatch)."""
    shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), dock)
    shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    shortcut.activated.connect(lambda: dock.isFloating() and dock.close())
    shortcut.setEnabled(dock.isFloating())
    dock.topLevelChanged.connect(shortcut.setEnabled)
    return shortcut


class KeepFocusOnActivation(QObject):
    """A panel shown floating without being asked for the keyboard (reopen_panel): when the window system activates
    its window anyway (offscreen, window managers that ignore WA_ShowWithoutActivating), the keyboard goes back to
    WIDGET. Watched on the panel's QWindow (where the platform's events arrive first) until that activation, until
    the human presses a button in the panel (then it is wanted there) or for DEADLINE seconds. Not a fixed delay: a
    busy GUI thread (a loaded machine) handles the window system's activation after any timer due meanwhile (one
    pass of the event loop runs the timers first), and the keyboard stayed in the panel (test_board_mouse)."""
    DEADLINE = 5.0
    PRESSES = {QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.TouchBegin,
               QEvent.Type.TabletPress}

    def __init__(self, handle, widget, keep):
        super().__init__(handle)
        self.handle, self.widget, self.keep = handle, widget, keep
        self.since, self.pressed, self.activated = time.monotonic(), False, False
        for old in handle.findChildren(KeepFocusOnActivation):  # shown again meanwhile: only the latest watches
            if old is not self:
                old.stop()
        handle.installEventFilter(self)

    def eventFilter(self, watched, event):  # noqa: N802
        kind = event.type()
        if kind in self.PRESSES:
            self.pressed = True
            if not self.activated:
                self.stop()
        elif kind == QEvent.Type.FocusIn and not self.activated:
            self.activated = True
            if time.monotonic() - self.since > self.DEADLINE:
                self.stop()
            else:  # once Qt has handled the activation (it gives the panel's first field the keyboard)
                widgets.single_shot(0, self, self.give_back)
        return False

    def give_back(self):
        pressed = self.pressed
        self.stop()
        if not pressed:
            self.keep(self.widget)

    def stop(self):
        try:
            self.handle.removeEventFilter(self)
            self.deleteLater()
        except RuntimeError:  # the window is gone meanwhile (docked again)
            pass


# (name, title, page, default area) of the panels that can be floated, docked elsewhere and closed.
# The inspector (properties) also folds to a strip while docked and unfolds when a part is clicked (dock_fold); the
# findings are closed until asked for.
DOCKS = (("parts", N_("Board: parts"), "board", Qt.DockWidgetArea.LeftDockWidgetArea),
         ("inspector", N_("Board: properties"), "board", Qt.DockWidgetArea.RightDockWidgetArea),
         ("findings", N_("Board: security score and findings"), "board", Qt.DockWidgetArea.BottomDockWidgetArea),
         # (The Approvals page's open questions were a panel above it until 2026-11-24: its first tab now.)
         # The log window: on every page (page None), at the bottom, folded to its title bar at first.
         ("log", N_("Log"), None, Qt.DockWidgetArea.BottomDockWidgetArea))
CLOSED_AT_FIRST = {"findings"}  # panels closed until asked for (also when the saved state predates them)
