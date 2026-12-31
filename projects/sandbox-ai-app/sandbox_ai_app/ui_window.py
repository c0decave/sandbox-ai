"""The main window (MainWindow): its start, the pages it builds and the history of its pages. The rest of it is in the ui_window_*.py mixins."""
from __future__ import annotations

import time
import weakref

from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMenu, QSystemTrayIcon,
    QToolButton, QVBoxLayout, QWidget,
)
from PySide6.QtGui import QBrush, QColor
from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal

from .pages import ApprovalsPage, StatisticsPage
from .widgets import AsyncCommand, plain_label
from .board_view import BoardPage
from .host_choice import HostFollow
from .start_link import StartLink, ViewSwitch
from .state import State
from . import (
    applog, backend, board_follow, button_icons, copying, help_view, labels, notifications, short_notices,
    start_link, storage_hosts, terminal, theme, unlock_offer, why_view, widgets,
)
from .files import printable
from .i18n import tr
from .lazy import lazy

from .ui_common import alive, LOCAL, same_folder
from .ui_connections import ConnectionsPage
from .ui_launch import LaunchPage
from .ui_mcp import McpPage
from .ui_sessions_data import (
    OUTDATED_EVERY_SECONDS, OUTDATED_FIRST_SECONDS, STORAGE_FIRST_SECONDS, UPDATE_EVERY_SECONDS,
)
from .ui_sessions import SandboxesPage
from .ui_shell import (
    BUILD_ORDER, FIRST_PAGES, FOLLOWERS, HISTORY_KEPT, InputWatch, LAZY_FALLBACK, LAZY_PATIENCE, LAZY_QUIET,
    MAIN_MIN_HEIGHT, MAIN_MIN_WIDTH, make_llm_page, make_monitor_page, make_team_page, NARROW_NAV_WIDTH, NAV_WIDTH,
    PageScroll, PageStack, PROJECT_PAGES, ProjectBar, ProjectTabs, SECTION_ROLE, SECTIONS, SHORTCUT_PAGES,
    SideButtons, START_MESSAGE_MS, START_VIEWS, UNSCROLLED_PAGES, USAGE_START_MS, VIDEO_PROBE_SECONDS, VIEW_OF,
)
from .ui_system import risk_text, SystemPage
from .ui_window_chrome import WindowChromeMixin
from .ui_window_life import WindowLifeMixin
from .ui_window_notices import WindowNoticesMixin
from .ui_window_projects import WindowProjectsMixin
from .ui_hooks import ask_first, late

lazy(globals(), "ActivityPage", ".activity_page")
lazy(globals(), "CredentialsPage", ".credentials_page")
lazy(globals(), "FilesPage", ".files_page")
lazy(globals(), "HostsPage", ".hosts_page")
lazy(globals(), "ImagesPage", ".images_page")
lazy(globals(), "KitsPage", ".kits_page")
lazy(globals(), "PromptsPage", ".prompts_page")
lazy(globals(), "TrafficPage", ".traffic_page")


class MainWindow(WindowChromeMixin, WindowProjectsMixin, WindowNoticesMixin, WindowLifeMixin, QMainWindow):
    """The window. With a system tray (and the setting, on by default), closing it hides it: the approvals
    are still polled and announced; Quit in the tray menu ends the app (with the usual questions)."""
    closed = Signal()  # the window really closed: the app ends (main connects it to quit)

    def __init__(self, sai, check_updates=True, approvals_interval=1000, risk=None, lazy=False):
        super().__init__()
        # The videos that can be downloaded ((version, size), probe_video_offer) and the pages whose video the release
        # turned out not to have (video_state).
        self.video_offer, self.video_offer_missing, self.video_probe = None, set(), None
        labels.set_flags_shown(backend.setting("show_flags"))  # before the forms that show them are made
        widgets.set_explanations_shown(backend.setting("explanations"))  # the pages' info texts: before they are made
        button_icons.set_texts_shown(backend.setting("button_texts"))  # the icon buttons' texts: before they are made
        # The mouse wheel over a combo box, spin box or slider nobody clicked scrolls the page, on every window of the
        # app (one guard for the whole run: widgets.WheelGuard).
        widgets.wheel_guard(QApplication.instance())
        # quitting: SIGTERM or logout (no questions); leaving: a confirmed quit from the tray menu (no hiding);
        # finished: the window has closed for good (shutdown ran, exactly once).
        self.sai, self.quitting, self.leaving, self.finished, self.stopped = sai, False, False, False, False
        self.close_seen, self.usage_started = False, False
        if lazy:  # the first pages' reads start once the window has painted itself (eventFilter), at the latest after
            widgets.hold_background()  # a while (shown minimized; a window that failed to be made)
            QTimer.singleShot(LAZY_FALLBACK, widgets.release_background)
        # What the window looked like when it was left (state.json); file dialogs remember their folders there.
        self.state = State(parent=self)
        from . import secret_ask
        secret_ask.install()  # every place that keeps a secret asks the same way when there is no primary password
        if sai.hosts_supported():
            # hosts added, changed or removed outside the app (sandbox-ai hosts, the web interface): every host
            # chooser follows, as for a change on the Hosts page (review 6 M-H2); a file watch, never a poll
            from .host_choice import watch_hosts_file
            watch_hosts_file(sai.hosts_file())
        self.setWindowTitle(f"sandbox-ai {sai.version()}")
        self.setWindowIcon(theme.app_icon())  # (the taskbar's, X11's window list; macOS and .desktop have their own)
        self.setMinimumSize(MAIN_MIN_WIDTH, MAIN_MIN_HEIGHT)  # the only time (see MAIN_MIN_WIDTH)
        self.resize(1240, 840)
        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        # RISK (backend.InsideSandbox from the start check): stays on screen for as long as the app runs.
        self.banner = plain_label(role="notice-error")
        if risk is not None:
            self.banner.setText(risk_text(risk))
        outer.addWidget(self.banner)
        self.banner.setVisible(risk is not None)  # (in the window first: else a window of its own for a moment)
        problems = [p for p in (backend.settings_problem(), self.state.problem) if p]
        self.notice_bar = plain_label(tr("Saved settings could not be read; the app started with defaults: {problems}",
                                         problems=printable("; ".join(problems))) if problems else "",
                                      role="notice-warn", selectable=True)
        outer.addWidget(self.notice_bar)
        self.notice_bar.setVisible(bool(problems))
        layout = QHBoxLayout()
        outer.addLayout(layout, 1)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setIconSize(QSize(20, 20))
        self.nav.setFixedWidth(NAV_WIDTH)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # compact_nav: the navigation is the strip of icons now (what is shown); nav_chosen_compact: the human chose it
        # (kept: nav_compact); nav_narrow: the window is narrower than NARROW_NAV_WIDTH, the strip whatever was chosen.
        self.compact_nav = self.nav_chosen_compact = self.nav_narrow = False
        # Back and Forward (the mouse's side buttons, Alt+Left and Alt+Right, Go > Back and Forward): the pages shown,
        # in order, with the Help section shown; HISTORY_AT is where Back and Forward are now (go_history).
        self.page_history, self.history_at, self.history_moving = [], -1, False
        self.side_buttons = SideButtons(self)
        self.own_starts = []  # (agent, project folder, when) of sandboxes started in the app's terminal
        self.pages = PageStack()
        # The host chosen on the Sessions page: the pages with a host chooser of their own show it too (FOLLOWERS).
        self.host_follow = HostFollow(self)
        self.project = None
        # The pages: made by PAGE_MAKERS. Lazy (the app's start): the first page, the Board and the open questions
        # (their panels) and what runs (the tabs follow it) with the window, every other page after the first paint,
        # one at a time in idle time (build_later) - or at once, when anything asks for it first (__getattr__: the
        # window's self.PAGE builds PAGE). Not lazy (the tests): every page now, as always.
        self.lazy, self.ready, self.page_holders, self.idle_build = bool(lazy), False, {}, None
        self.page_makers = {
            "launch": lambda: LaunchPage(sai, self.in_terminal),
            "board": lambda: BoardPage(sai, self.in_terminal, sai.settings),
            "sandboxes": lambda: SandboxesPage(sai, self.in_terminal),
            "activity": lambda: ActivityPage(sai, self),
            "traffic": lambda: TrafficPage(sai, self),  # what an agent and its model exchanged (sandbox-ai llm traffic)
            "approvals": lambda: ApprovalsPage(sai, interval=approvals_interval
                                               and backend.setting("approvals_interval")),
            "connections": lambda: ConnectionsPage(sai),
            "statistics": lambda: StatisticsPage(sai),
            "monitor": lambda: make_monitor_page(sai),  # the system monitor: what the runs use (sandbox-ai top)
            "files": lambda: FilesPage(sai, self.projects),
            "kits": lambda: KitsPage(sai, self.in_terminal),
            "mcp": lambda: McpPage(sai),
            "llm": lambda: make_llm_page(sai),  # the LLM servers of `sandbox-ai llm`, on this machine or a host
            "team": lambda: make_team_page(sai, self.in_terminal),  # the teams of `sandbox-ai team`, here or a host
            "images": lambda: ImagesPage(sai, self.in_terminal),
            "prompts": lambda: PromptsPage(sai),  # the prompt library of `sandbox-ai prompts`
            "credentials": lambda: CredentialsPage(sai, self.in_terminal),
            "terminals": lambda: terminal.TerminalsPage(sai=sai, in_terminal=self.in_terminal),
            "system": lambda: SystemPage(sai, self.in_terminal),
            "hosts": lambda: HostsPage(sai, self.in_terminal),
            "help": lambda: help_view.HelpPage(),  # the Help area; every (?) of the app leads here
        }
        for key in FIRST_PAGES if self.lazy else BUILD_ORDER:
            self.build_page(key)
        # The navigation: a header per section (not selectable), then its pages; rows are found by page key.
        self.keys, self.nav_rows, self.section_rows, self.collapsed = [], {}, {}, set()
        # The Start page's view: the one chosen last (kept: start_view), Board for a new installation; view_wanted:
        # the view something asked for by its own key (show_page("board")), until the row shows it.
        self.start_view, self.view_wanted, self.start_link = start_link.DEFAULT_VIEW, None, None
        # The Start page's switch between its two views, Board and Expert (shown on that page only; each view names
        # it as its own view_switch: the tours point at it).
        self.view_switch = ViewSwitch()
        self.view_switch.chosen.connect(self.choose_view)
        self.view_switch.hide()
        for section, pages in SECTIONS:
            header = QListWidgetItem(tr(section).upper())
            header.setFlags(Qt.ItemFlag.NoItemFlags)
            header.setData(Qt.ItemDataRole.AccessibleTextRole, tr(section))
            header.setData(SECTION_ROLE, section)
            header.setIcon(theme.glyph("fold-open", theme.colors()["nav_text"], 14))
            self.nav.addItem(header)
            self.section_rows[section] = (self.nav.count() - 1, [])
            for key, title in pages:
                if key in VIEW_OF:  # a view of the page before it (the Board: of Start): under that page's row
                    self.nav_rows[key] = self.nav_rows[VIEW_OF[key]]
                else:
                    self.section_rows[section][1].append(self.nav.count())
                    item = QListWidgetItem(theme.glyph(key), tr(title))
                    item.setData(Qt.ItemDataRole.UserRole, key)
                    item.setData(Qt.ItemDataRole.AccessibleTextRole, tr(title))  # also in the strip of icons
                    self.nav_rows[key] = self.nav.count()
                    self.nav.addItem(item)
                page = self.built(key)
                if page is not None:
                    self.pages.add_page(page, scroll=key not in UNSCROLLED_PAGES)
                else:  # made when it is first shown, or in idle time after the first paint
                    self.page_holders[key] = self.pages.add_holder(key)
                self.keys.append(key)
                if len(self.keys) <= SHORTCUT_PAGES and key not in VIEW_OF:
                    item.setToolTip(tr("{page} (Ctrl+{number})", page=tr(title), number=len(self.keys)))
        self.nav.currentRowChanged.connect(self.nav_changed)
        self.nav.viewport().installEventFilter(self)  # a click on a section's header folds it
        self.nav.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.nav.customContextMenuRequested.connect(self.nav_menu)
        for key in BUILD_ORDER:  # the pages' signals to the window and to each other
            if self.built(key) is not None:
                self.link_page(key)
        panel = QWidget()
        panel.setObjectName("navPanel")
        side = QVBoxLayout(panel)
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(0)
        self.brand = brand = QLabel("sandbox-ai")
        brand.setObjectName("brand")
        # The toggle between titles and the strip of icons: at the top, beside the name (alone in the strip).
        self.compact_button = QToolButton()
        self.compact_button.setObjectName("navCompact")
        self.compact_button.setAutoRaise(True)
        self.compact_button.clicked.connect(lambda: self.set_compact_nav(not self.nav_chosen_compact))
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 4, 0)
        top.setSpacing(0)
        top.addWidget(brand, 1)
        top.addWidget(self.compact_button, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        side.addLayout(top)
        side.addWidget(self.nav, 1)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(panel)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        self.project_bar = ProjectBar(sai)
        content_layout.addWidget(self.project_bar)
        # Open projects, sessions and sandboxes as tabs; "+" opens another.
        strip = self.tab_strip = QWidget()
        strip.setObjectName("tabStrip")
        strip.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        strip_layout = QHBoxLayout(strip)
        strip_layout.setContentsMargins(12, 2, 12, 0)
        strip_layout.setSpacing(4)
        self.tabs = ProjectTabs()
        self.tabs.currentChanged.connect(self.tab_changed)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.middle_clicked.connect(self.close_tab)
        self.tabs.tabMoved.connect(lambda *_: self.save_tabs())
        self.tabs.customContextMenuRequested.connect(self.tab_menu)
        self.add_tab_button = QToolButton()
        self.add_tab_button.setObjectName("addTab")
        self.add_tab_button.setText("+")
        self.add_tab_button.setToolTip(tr("Open a project, session or running sandbox in a new tab"))
        self.add_tab_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.add_tab_menu = QMenu(self)
        self.add_tab_menu.aboutToShow.connect(self.fill_add_tab_menu)
        self.project_bar.known.changed.connect(self.known_projects_changed)
        self.add_tab_button.setMenu(self.add_tab_menu)
        strip_layout.addWidget(self.tabs, 1)
        strip_layout.addWidget(self.add_tab_button)
        # Hidden on the pages the project does not change (PROJECT_TAB_PAGES), keeping their place: nothing below moves.
        for widget in (self.tabs, self.add_tab_button):
            policy = widget.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            widget.setSizePolicy(policy)
        strip_layout.addWidget(self.view_switch, 0, Qt.AlignmentFlag.AlignVCenter)
        # (the (?) of the page is in the header row, beside Emergency stop and the film: a page without project tabs has
        # no strip at all - show_project_tabs - and so no row of its own for a single button)
        self.page_help = help_view.HelpButton("page.launch")  # explains the page shown (page_changed)
        content_layout.addWidget(strip)
        # The pages, with panels (the Board's parts and inspector, the open questions) that can be floated,
        # docked elsewhere, closed and brought back from View > Panels.
        self.workspace = QMainWindow()
        self.workspace.setObjectName("workspace")
        self.workspace.setWindowFlags(Qt.WindowType.Widget)
        self.workspace.setDockOptions(QMainWindow.DockOption.AnimatedDocks | QMainWindow.DockOption.AllowTabbedDocks
                                      | QMainWindow.DockOption.AllowNestedDocks)
        holder = QWidget()
        holder_layout = QVBoxLayout(holder)
        holder_layout.setContentsMargins(14, 6, 14, 4)
        holder_layout.addWidget(self.pages)
        self.workspace.setCentralWidget(holder)
        content_layout.addWidget(self.workspace, 1)
        layout.addWidget(content, 1)
        self.setCentralWidget(central)
        # The keyboard starts in the navigation, on the page shown (else on the « that folds it: the first in the tab
        # order, its focus ring the first thing seen once the focus became visible, design review 0.1.95).
        self.nav.setFocus(Qt.FocusReason.OtherFocusReason)
        self.make_docks()
        widgets.LOG_WINDOW_OPENER = self.open_log_window  # Ctrl+Shift+L inside the dialogs too
        unlock_offer.default_sai = sai  # (a warning that says the secrets are locked offers Unlock… with it)
        from . import update_offer
        update_offer.default_window = self  # (its terminal tabs: for a fix of a window that has none - Operator)
        # Terminal tabs: an OpenGL window from the start - else the first tab made Qt make the window again.
        settings_now = sai.settings() if hasattr(sai, "settings") else {}
        self.gl_surface = terminal.prepare_window(self, wanted=settings_now.get("terminal", "app") == "app")
        help_view.OPENER = self.show_help
        help_view.WINDOW[:] = [weakref.ref(self)]  # the Help's screenshots show this window's pages
        help_view.SHOW_ME = self.show_me
        help_view.VIDEO_OPENER = self.watch_video  # the videos about the pages (the Help page's list, the (?)s)
        help_view.VIDEO_STATE = self.video_state  # (and whether a (?)'s button for one is shown)
        help_view.VIDEO_SAI[:] = [sai]
        help_view.set_shown(backend.setting("help_buttons"))  # the setting; the Help page and F1 stay either way
        short_notices.set_enabled(backend.setting("short_notices"))  # off: only the status bar and the log
        # The (?)s of the pages' areas and controls, hover explanations (a page made later gets its own then).
        self.help_buttons = help_view.install(self, {key: page for key in BUILD_ORDER
                                                     if (page := self.built(key)) is not None})
        help_view.explain_windows(QApplication.instance())  # and those of the dialogs, when they are opened
        # Copy (Ctrl+C, the context menu) in every list, table and tree: the pages' now, a later one's and the
        # dialogs' when they get the focus; not in the navigation (no data in it).
        self.nav.setProperty(copying.PROPERTY, False)
        for page in (self.built(key) for key in BUILD_ORDER):
            if page is not None:
                copying.copyable_all(page)
        copying.watch_focus(QApplication.instance())
        self.statusBar().showMessage(tr("sandbox-ai {version} from {path}", version=sai.version(), path=sai.directory),
                                     START_MESSAGE_MS)
        self.make_busy_indicator()
        self.make_minimized_indicator()
        self.tray, self.tray_timer = None, None
        # The emergency stop and Lift every cut (request_cut): those on their way, the one to go after them.
        self.cut_jobs, self.cut_next, self.cut_serial, self.lift_question = [], None, 0, None
        self.session_timer = QTimer(self)
        self.session_timer.setSingleShot(True)
        self.session_timer.timeout.connect(self.session_goes_on)
        self.make_window_controls()
        self.make_menus()
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.make_tray()
        else:
            self.show_tray_state()
        self.notifier = notifications.Notifier(self, self.tray)
        # While this window watches the questions and notifies of them, the launchers show no notification of their
        # own (one prompt per question: this one, with its answers): a heartbeat every few seconds.
        self.heartbeat_timer = QTimer(self)
        self.heartbeat_timer.setInterval(5000)
        self.heartbeat_timer.timeout.connect(self.beat)
        if approvals_interval:
            self.heartbeat_timer.start()
            QTimer.singleShot(0, self.beat)
        # The running sandboxes' safeguards that refuse or end something: popups (grouped) and the Safeguards tab.
        from .safeguards_view import SafeguardAlerts
        self.safeguard_alerts = SafeguardAlerts(sai, self.safeguard_popup,
                                                interval=approvals_interval and backend.setting("sandboxes_interval"),
                                                parent=self, hosts=self.safeguard_hosts)
        self.safeguard_alerts.arrived.connect(self.safeguards_arrived)
        self.update_window_controls()
        self.update_check = AsyncCommand(timeout=60, parent=self)
        self.update_check.finished.connect(self.update_checked)
        self.make_update_notice()
        # The update check: at the start, then every hour whether the day's check is due (an app that runs for days
        # still sees a new release; the update mode's last check, shared with the command line, says when).
        self.update_clock = time.time
        self.update_timer = QTimer(self)
        self.update_timer.setInterval(UPDATE_EVERY_SECONDS * 1000)
        self.update_timer.timeout.connect(self.start_update_check)
        if check_updates:
            QTimer.singleShot(1500, self.start_update_check)
            self.update_timer.start()
            QTimer.singleShot(VIDEO_PROBE_SECONDS * 1000, self.probe_video_offer)
        # What runs here and has an update (sandbox-ai outdated --check, while the app runs): its count in the status
        # line (a click opens Settings › Updates), a notification once per new version, mode ask's question, what
        # mode auto took.
        self.make_outdated_notice()
        self.outdated_timer = QTimer(self)
        self.outdated_timer.setInterval(OUTDATED_EVERY_SECONDS * 1000)
        self.outdated_timer.timeout.connect(self.start_outdated_check)
        from . import image_changes  # (a build, an update ended: what is outdated is read anew, not at its next hour)
        image_changes.follow(self, self.images_changed)
        if check_updates and getattr(self.sai, "has_outdated", lambda: False)():
            QTimer.singleShot(OUTDATED_FIRST_SECONDS * 1000, self.start_outdated_check)
            self.outdated_timer.start()
        # The storage check (sandbox-ai gc --check, storage.py): at the start (after a while: the window first) and
        # then as Settings › Storage says - weekly by default, daily, or off; it applies the storage rules, records
        # each start's size (the Size column) and says above the threshold what could be freed (Optimize…). As the
        # update check: not in a window made without it (the tests').
        self.storage_running = False
        self.storage_timer = QTimer(self)  # (the window's own: it ends with it)
        self.storage_timer.timeout.connect(self.storage_timed)
        if check_updates:
            self.storage_timer.start(STORAGE_FIRST_SECONDS * 1000)
        self.questions_changed(self.approvals.open.rowCount(), [])
        self.nav.setCurrentRow(self.nav_rows["launch"])
        # What runs is known with the first read of the Sessions page (in the background): what starts after that
        # opens a tab of its own (setting auto_tabs); what ran already at the first read does not (sync_tabs).
        self.seen_running = None
        self.register_state()
        self.ready = True  # a page made from now on is linked, explained and kept at once (page_ready)
        self.restore_tabs()
        self.restore_docks()
        self.restore_window()
        self.show_project_tabs(self.current_page())
        if self.lazy:  # the other pages: after the first paint (eventFilter), else (a start in the tray) after a while
            QTimer.singleShot(LAZY_FALLBACK, self.build_later)

    # -- pages --

    def nav_item(self, key):
        return self.nav.item(self.nav_rows[key])

    def built(self, key):
        """Page KEY if it was made already, else None (never makes it: for what only concerns the pages that exist)."""
        return self.__dict__.get(key)

    def __getattr__(self, name):
        """self.PAGE: the page, made now if it was not made yet (lazy start); every other unknown name is an error."""
        makers = self.__dict__.get("page_makers")
        if makers is None or name not in makers:
            raise AttributeError(f"{type(self).__name__!r} object has no attribute {name!r}")
        if name in self.__dict__.get("pages_making", ()):  # (asked for by itself while it is made: not there yet -
            # the Help page's first screenshot is of the Help page; it made another one, ~100 deep, 8 s at the start)
            raise AttributeError(f"page {name!r} is being made")
        return self.build_page(name)

    def build_page(self, key):
        """Make page KEY (once): in its place in the stack of pages, and - once the window is ready - linked with the
        window and the other pages, its (?)s placed, its tables and filters kept, the current project shown."""
        page = self.built(key)
        if page is not None:
            return page
        begin = time.perf_counter()
        holder = self.page_holders.get(key)
        if holder is not None and key not in UNSCROLLED_PAGES and not isinstance(holder, PageScroll):
            # Its frame in its place first: under the app's style sheet a widget is styled again each time it is put
            # into another, so the page is put in once, into its place in the window.
            frame = PageScroll()
            self.pages.replace_holder(holder, frame)
            holder = self.page_holders[key] = frame
        making = self.__dict__.setdefault("pages_making", set())
        making.add(key)
        try:
            page = self.page_makers[key]()
        except AttributeError as exc:  # (not "no such page", which __getattr__ would make of it)
            raise RuntimeError(f"page {key}: {exc}") from exc
        finally:
            making.discard(key)
        setattr(self, key, page)
        self.page_holders.pop(key, None)
        if isinstance(holder, PageScroll):
            holder.setWidget(page)
        elif holder is not None:
            self.pages.replace_holder(holder, page)
        if self.ready:
            self.page_ready(key)
        applog.debug("page built", key=key, ms=round((time.perf_counter() - begin) * 1000))
        return page

    def page_ready(self, key):
        """A page made after the window: what the window did for the pages it was made with."""
        page = getattr(self, key)
        self.link_page(key, late=True)
        self.help_buttons.update(help_view.install(self, {key: page}, tree=page))
        copying.copyable_all(page)
        self.register_page_state(key)
        if self.project:
            self.show_project_in(key, self.project)

    def build_later(self):
        """Lazy start: the pages not made yet, one at a time (in BUILD_ORDER), each when the human has not used the
        mouse or the keyboard for LAZY_QUIET ms (a page takes up to about a tenth of a second: never under the hand)."""
        if self.idle_build or not self.lazy or getattr(self, "shut_down", False):
            return
        self.idle_build, self.idle_waits = QTimer(self), 0
        self.idle_build.setSingleShot(True)
        self.idle_build.setInterval(late("LAZY_STEP"))
        self.idle_build.timeout.connect(self.build_next)
        self.input_watch = InputWatch(QApplication.instance())
        self.idle_build.start()

    def build_next(self):
        key = next((key for key in BUILD_ORDER if self.built(key) is None), None)
        if key is None or getattr(self, "shut_down", False):
            self.input_watch.stop()
            return
        now = time.monotonic()
        if now - self.input_watch.last < LAZY_QUIET / 1000:
            self.idle_build.start()
            return
        # And while the rest of the app idles: the reads of the pages made so far (other threads) would share Python
        # with the build and lengthen it; they are waited for LAZY_PATIENCE steps at most.
        others = time.process_time() - time.thread_time()
        mark, self.idle_mark = getattr(self, "idle_mark", None), (others, now)
        if mark is not None and now > mark[1] and (others - mark[0]) / (now - mark[1]) > late("LAZY_BUSY") \
                and self.idle_waits < LAZY_PATIENCE:
            self.idle_waits += 1
            self.idle_build.start()
            return
        self.idle_waits = 0
        # (Not watched while it is made: the thousands of events a page's widgets get as they are made, each through
        # a filter in Python, made it take about twice as long - and no input is handled meanwhile anyway.)
        self.input_watch.pause()
        try:
            self.build_page(key)
        finally:
            self.input_watch.resume()
        if all(self.built(key) is not None for key in BUILD_ORDER):
            self.input_watch.stop()  # (the last one: nothing more to wait for)
            return
        self.idle_mark = (time.process_time() - time.thread_time(), time.monotonic())
        self.idle_build.start()

    def build_pages(self):
        """Every page now (a test of a lazy window that needs them all)."""
        for key in BUILD_ORDER:
            self.build_page(key)

    def link_page(self, key, late=False):
        """The signals of page KEY to the window and to the other pages; LATE (made after the window): what the
        others said meanwhile, too."""
        page = getattr(self, key)
        if key in START_VIEWS:
            page.view_switch = self.view_switch
        if key in START_VIEWS and self.start_link is None and all(self.built(view) is not None
                                                                  for view in START_VIEWS):
            # The two views of the Start page show one start from now on (before their state is read: attach_state).
            self.start_link = StartLink(self.built("board"), self.built("launch"))
        if key in FOLLOWERS:  # the Sessions page's host (chosen there before it was made: taken when shown)
            combos, note = FOLLOWERS[key](page)
            self.host_follow.attach(key, page, combos, note)
        if key == "help":
            page.tour_requested.connect(self.start_any_tour)
            page.section_shown.connect(self.help_section_shown)
        elif key == "monitor":  # the header's usage limits are of the host the page has chosen, and follow its reading
            page.hosts.changed.connect(lambda _host: self.usage_indicator.host_changed())
            page.usage.feed.changed.connect(lambda: self.usage_indicator.adopt(page.usage.feed))
            # (one branch for the page: a second `elif key == "monitor"` below was never reached - 0.2.82's CI)
            page.go_terminal = self.go_to_terminal  # a run's right click: its terminal tab, its row on Sessions
            page.go_session = self.go_to_session
            page.go_limits = lambda host, run: self.sandboxes.limits(target=(host, run))  # its Limits…
            if page.host() != "local":
                self.usage_indicator.host_changed()
        elif key == "launch":
            page.opened.connect(self.project_opened)
            page.images_wanted.connect(self.show_your_images)
            page.view_wanted.connect(self.choose_view)
        elif key == "sandboxes":
            page.board_request = self.show_on_board  # its "Show on the Board" (button and right-click menu)
            page.new_board_request = self.new_board_from_start  # New from this sandbox › New project on the Board
            page.folder_request = self.show_local_folder  # a log viewer's Open in the file manager
            page.operator_request = self.open_operator  # its "Operator mode" (button and right-click menu)
            page.notes_request = self.open_notes  # Look inside › Notes…
            page.project_file_request = self.open_project_editor  # Look inside › Edit project file…
            combo = page.host_filter
            combo.currentIndexChanged.connect(lambda _=0: self.host_follow.choose(combo.currentData()))
            page.open_log.connect(self.show_log)
            page.open_remote_log.connect(self.show_remote_log)
            page.open_credentials.connect(self.show_credentials_of)
            page.open_given.connect(self.show_given_of)
            page.show_reach.connect(self.show_reach_of)
            page.start_wanted.connect(lambda agent, argv, arguments, host: self.show_start_line(
                agent, argv, arguments, host))
            page.updated.connect(self.sync_tabs)
            # A read that found its start stopped meanwhile (widgets.stopped_meanwhile): the list is read again.
            # (held weakly: a closed window's page and backend go - test_performance's closed window)
            widgets.on_stopped_meanwhile(page.stopped_meanwhile)
            # The Board's Bridge parts offer the sessions that run here.
            page.updated.connect(lambda local: self.built("board") is not None and self.board.set_running(local))
            page.browser_opener = self.open_start_browser  # a start's browser: a tab of Terminals
            page.browser_closer = self.close_start_browser  # (its tab closes when it was stopped)
            page.start_tab = lambda host, name: self.built("terminals") is not None and \
                self.terminals.has_start_tab(host, name)  # (a start that failed in a tab said why there)
            page.terminal_loads = lambda marks: self.built("terminals") is not None and \
                self.terminals.mark_loads(marks)  # (a start that keeps working at a limit: its tabs say so)
            # The fleet: the Hosts page lists what the Sandboxes and Approvals pages last saw of every host; the
            # Approvals page asks only the hosts where something runs for questions.
            page.fleet_changed.connect(self.fleet_changed)
            page.started_on.connect(lambda host: self.approvals.wake_hosts([host]))
            page.notice.connect(lambda level, title, text: self.notify(title, text, level=level))
            # A sandbox that died or lost its supervisor: an error, shown whatever the notification setting says (the
            # user, 2026-12-28: "I only ever notice by chance"), with what acts on it there
            page.ended_notice.connect(lambda title, text, target, page=page: self.notify(
                title, text, level="error", always=True, action=(tr("Why…"), lambda: why_view.show_why(
                    self, self.sai, target[0], target[1], owner=page))))
            page.orphan_notice.connect(lambda title, text, target, page=page: self.orphan_told(page, title, text,
                                                                                               target))
            page.host_shell_wanted.connect(self.open_host_shell)
        elif key == "approvals":
            page.pending_changed.connect(self.questions_changed)
            # Add a release… of a question: the Sessions page's Allow… dialog for its run, filled in.
            page.release_wanted.connect(lambda host, run, prefill: self.sandboxes.release_for(host, run, prefill))
            page.show_files.connect(self.show_project_files)  # Supply chain: the project's folder
            sandboxes = self.built("sandboxes")
            if sandboxes is not None and getattr(sandboxes, "loaded", False):
                page.set_fleet(sandboxes.fleet())
                page.set_remote_starts(sandboxes.remote_running())
        elif key == "hosts":
            # ... and leads to them filtered by a host; a host removed there leaves both at once.
            page.host_removed.connect(lambda name: self.sandboxes.forget_host(name))
            page.host_removed.connect(lambda name: self.approvals.forget_host(name))
            page.show_starts.connect(lambda host: (self.sandboxes.show_host(host), self.show_page("sandboxes")))
            page.show_questions.connect(lambda host: (self.approvals.show_host(host), self.show_page("approvals")))
            page.refresh_requested.connect(lambda: (self.sandboxes.refresh_remote(), self.approvals.poll_remote()))
            # Each host's storage check: its last result in the list, its setting beside it (storage_hosts.py)
            page.storage_used = lambda: self.state.get(storage_hosts.USED, [], list)
            page.set_storage(self.storage_hosts_checked())
            if late and getattr(self.sandboxes, "loaded", False):
                page.set_fleet(self.sandboxes.fleet())
            if late:
                self.show_asking()
        elif key == "kits":
            page.enable_kit.connect(self.enable_kit)
            page.inventory_loaded.connect(lambda *found: self.board.set_kit_inventory(*found))
            # How `sandbox-ai plugins claude` went (in the background, no terminal): a failure leads to the log.
            page.notice.connect(lambda level, title, text: self.notify(
                title, text, level=level,
                action=(tr("Show the log"), lambda: self.set_panel("log", True)) if level != "success" else None))
        elif key == "board":
            page.opened.connect(self.project_opened)
            page.opened_remote.connect(self.remote_project_opened)
            page.images_wanted.connect(self.show_your_images)  # a start refused for a service's image
            # A Team part's "Open on the Teams page": that team on the board's host
            page.team_wanted.connect(lambda name, host: (self.show_page("team"), self.team.show_named(host, name)))
            # An MCP part's "The server's defaults…" (its menu): the server's Properties on the MCP page; "Save as the
            # server's defaults…" (its properties): the same with the board's values filled in
            page.server_properties.connect(lambda name, host: (self.show_page("mcp"),
                                                               self.mcp.properties(name, host)))
            page.server_defaults.connect(lambda name, host, values: (self.show_page("mcp"),
                                                                     self.mcp.properties(name, host, values)))
            page.operator_wanted.connect(self.open_operator_for_project)  # its agent part's "Operator mode"
            # A part's Add now / Remove now on the running start (board_live_parts): the Sessions page's own calls
            page.sessions_page = lambda: self.sandboxes
            page.open_request = self.choose_project_folder
            page.project_request = self.set_project  # a project folder dropped on the board opens in its tab
            page.inspector_request = lambda: self.reopen_panel("inspector")  # a part selected: its inspector
            page.close_request = self.close_inspector  # OK or Cancel in it: the properties close
            page.fit_request = self.fit_inspector  # its rows were made: big enough for them (centred when opened)
            page.score_request = lambda shown: self.set_panel("findings", shown)  # the score's button
        elif key == "system":
            page.update_button.clicked.connect(self.check_updates)
            page.settings_button.clicked.connect(lambda: self.open_settings())
            page.policy_button.clicked.connect(lambda: self.open_settings(policy=True))
            page.theme_changed.connect(lambda _mode: self.check_theme_action())
            if late:
                self.show_tray_state()
                self.check_theme_action()
                if getattr(self, "update_said", None):
                    page.update_text.setText(self.update_said)
                    if getattr(self, "update_said_offer", None) is not None:
                        page.update_text.offer(*self.update_said_offer)

    def fleet_changed(self, fleet):
        self.storage_hosts_used(fleet)
        hosts = self.built("hosts")  # (one made later asks the Sessions page then)
        if hosts is not None:
            hosts.set_fleet(fleet)
        approvals = self.built("approvals")
        if approvals is not None:
            approvals.set_fleet(fleet)
            sandboxes = self.built("sandboxes")
            if sandboxes is not None:  # the hosts' running starts: Blocked and Allowed now of one of them
                approvals.set_remote_starts(sandboxes.remote_running())

    def show_project_in(self, key, path):
        """The current project PATH on page KEY (apply_project, and a page made later)."""
        page = self.built(key)
        if page is None:
            return
        if key == "board":
            page.activate(path)
        elif key == "connections":
            page.open_for_workspace(path)
        elif key == "launch":
            page.set_project(path, running=self.running_start(path))
        elif key in PROJECT_PAGES:
            page.set_project(path)

    def running_start(self, path):
        """(agent, launcher options, agent arguments) a session of project PATH was started with - the current tab's
        session, else one that runs in the project (this machine's, as its session.json says) - or None."""
        entry = self.tabs.entry(self.tabs.currentIndex()) if self.__dict__.get("tabs") is not None else None
        idents = [entry.get("id")] if entry and entry.get("kind") == "session" and \
            same_folder(entry.get("path"), path) else []
        sandboxes = self.built("sandboxes")
        for instance in (getattr(sandboxes, "instances", None) or {}).values():
            if instance.kind == "session" and instance.host == LOCAL and instance.state == "running" and \
                    same_folder(instance.project, path):
                idents.append(instance.ident)
        for ident in idents:
            start = self.sai.session_start(ident)
            if start is not None:
                return start
        return None

    def nav_changed(self, row):
        item = self.nav.item(row)
        key = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if key in VIEW_OF.values():
            # The Start page's row: the view asked for by its key (show_page), else the one chosen last.
            wanted, self.view_wanted = self.view_wanted, None
            key = wanted if wanted in START_VIEWS else self.start_view
        if key in self.nav_rows:
            applog.debug("page", key=key)
            self.remember_page(key)
            if hasattr(self, "docks"):
                # the panels of the page left go first: shown beside the next page's minimum for that moment, they
                # would widen the window for good (Qt grows it at once; review 6 N1, the Board's two panels)
                self.put_away_docks(key)
            previous = self.current_page()
            page = getattr(self, key)
            self.host_follow.before_show(key)  # the Sessions page's host, while the page is still hidden
            if key in START_VIEWS and previous in board_follow.SOURCES:
                # From a session on Terminals or Sessions to the Board: its tab and project are the ones shown.
                board_follow.follow(self, previous)
            self.pages.setCurrentWidget(page)
            if hasattr(self, "docks"):
                self.page_changed(key)

    def current_page(self):
        widget = self.pages.currentWidget()
        return next((key for key in self.keys if self.built(key) is widget and widget is not None), None)

    def show_your_images(self):
        """The Images page's Your images (a start was refused for a service's image that is none of yours)."""
        self.show_page("images")
        page = self.built("images") or getattr(self, "images", None)
        if page is not None and hasattr(page, "show_your_images"):
            page.show_your_images()

    def show_page(self, key, raise_window=True, unfold=True):
        """Page KEY shown. A view of the Board page ("board", "launch": the Expert view) is that page in that view."""
        section = self.section_of(key)
        if unfold and section in self.collapsed and not self.compact_nav:
            self.toggle_section(section, False)  # a page reached another way shows where it is
        row = self.nav_rows[key]
        if key in START_VIEWS:
            self.view_wanted = key
            if self.nav.currentRow() == row:  # the page is shown: its other view (the row does not change)
                self.nav_changed(row)
        self.nav.setCurrentRow(row)
        self.view_wanted = None
        if raise_window:
            self.bring_forward()

    def bring_forward(self):
        """The window shown, in front and active. Nothing is asked of the window manager when it is so already: a tiling
        one (spectrwm) answers each request for the active window by tiling anew - the tour's first step moved the
        window to the other tile, flicker review 3."""
        if not self.isVisible():  # hidden in the tray
            self.show()
        elif self.isActiveWindow() and not self.isMinimized():
            return
        self.raise_()
        self.activateWindow()

    def show_start(self, raise_window=True):
        """The Board page in the view chosen last (its row of the navigation, Ctrl+1, Go > Start)."""
        return self.show_page(self.start_view, raise_window=raise_window)

    def choose_view(self, key, raise_window=False):
        """The human chose the view KEY of the Board page (the switch, its key, Ctrl+2, Show on the Board): shown, and
        the view the page opens in from now on (kept: start_view). A tour or a link that shows a view by its key
        (show_page) chooses nothing."""
        if key not in START_VIEWS:
            return
        self.show_page(key, raise_window=raise_window)
        if key != self.start_view:
            self.start_view = key
            self.state.set("start_view", key)

    def switch_view(self):
        """The other view of the Board page (the switch's key): Board <-> Expert. Nothing on another page."""
        current = self.current_page()
        if current in START_VIEWS:
            self.choose_view(next(view for view in START_VIEWS if view != current))

    def show_start_line(self, agent, argv, agent_args=(), host=None, raise_window=True):
        """The start AGENT ARGV -- AGENT_ARGS put onto the Board page (one step of its Undo: the parts that are there
        stay where they are) and the page shown in the view chosen last: for what leads to a start from elsewhere."""
        board = self.board
        if host and host != board.host():
            board.choose_host_by_hand(host)  # (what leads to a start asked for it: the Board stays there)
        if self.start_link is not None:
            self.start_link.flush()
        board.take_start(agent, list(argv), list(agent_args))
        self.show_start(raise_window=raise_window)

    # -- Back and Forward: the mouse's side buttons, Alt+Left and Alt+Right, Go > Back and Forward --

    def page_place(self, key):
        """Where on page KEY the human is, as far as Back and Forward come back to it: the Help page's section."""
        if key == "help":
            help_page = self.built("help")
            return getattr(help_page, "shown", None)
        return None

    def remember_page(self, key):
        """Page KEY is shown now (or another section of it): a step of the history, unless Back or Forward show it.
        What was ahead of the current step (Forward) goes, as in a browser."""
        if self.history_moving:
            return
        entry = (key, self.page_place(key))
        history = self.page_history
        if 0 <= self.history_at < len(history) and history[self.history_at] == entry:
            return
        del history[self.history_at + 1:]
        history.append(entry)
        del history[:-HISTORY_KEPT]
        self.history_at = len(history) - 1
        self.update_history_actions()

    def help_section_shown(self, _ident):
        if self.current_page() == "help":
            self.remember_page("help")

    def can_go(self, step):
        return 0 <= self.history_at + step < len(self.page_history)

    def go_history(self, step):
        """Back (STEP -1) or Forward (+1): the page shown before or after the current one, at the Help section it
        showed; False when there is none."""
        if not self.can_go(step):
            return False
        target = self.history_at + step
        key, place = self.page_history[target]
        self.history_at = target
        self.history_moving = True
        try:
            if key in self.nav_rows:
                self.show_page(key, raise_window=False)
            if key == "help" and place:
                self.help.show_section(place)
        finally:
            self.history_moving = False
        self.update_history_actions()
        return True

    def go_back(self):
        return self.go_history(-1)

    def go_forward(self):
        return self.go_history(1)

    def update_history_actions(self):
        actions = self.__dict__.get("actions") or {}
        for name, step in (("back", -1), ("forward", 1)):
            if name in actions:
                actions[name].setEnabled(self.can_go(step))

    def side_button(self, button):
        """A side button of the mouse over the window: back, forward, or (the next one) the settings. True if it is
        one of them."""
        if button == Qt.MouseButton.BackButton:
            self.go_back()
        elif button == Qt.MouseButton.ForwardButton:
            self.go_forward()
        elif button == Qt.MouseButton.TaskButton:
            # (after the press is handled: the dialog's own loop never runs inside the window's input)
            QTimer.singleShot(0, lambda: alive(self) and not self.finished and self.open_settings())
        else:
            return False
        return True

    def mousePressEvent(self, event):  # noqa: N802
        """What no widget took (a press on a label, a button, a free place): the side buttons too. Most presses of the
        side buttons are taken before any widget sees them (SideButtons: lists and tables would keep them)."""
        if self.side_button(event.button()):
            event.accept()
            return
        super().mousePressEvent(event)

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self.side_buttons.watch(self.windowHandle())
        if not self.usage_started:  # (the header's usage limits: first read a moment after the window is up)
            self.usage_started = True
            QTimer.singleShot(USAGE_START_MS, self.start_usage)
        else:  # (back from the tray: read again now, every minute from then)
            self.start_usage()

    def start_usage(self):
        if not self.finished and not self.quitting and self.isVisible():  # (in the tray nobody sees it)
            self.usage_indicator.start()

    def hideEvent(self, event):  # noqa: N802
        """To the tray (or minimized): the header's usage limits are not read while no one can see them."""
        super().hideEvent(event)
        if getattr(self, "usage_indicator", None) is not None:
            self.usage_indicator.stop()

    def eventFilter(self, watched, event):  # noqa: N802
        if event.type() == QEvent.Type.Paint and self.__dict__.get("idle_build", 0) is None and self.lazy \
                and self.ready:
            # The window's first paint (the navigation is part of it): the other pages are made from a moment on, the
            # first pages' reads start right after it.
            self.idle_build = False
            QTimer.singleShot(0, widgets.release_background)
            QTimer.singleShot(late("LAZY_START"), self.build_later)
            QTimer.singleShot(0, lambda: alive(self) and self.approvals.first_scan())  # (see there)
        if (event.type() == QEvent.Type.MouseButtonRelease and getattr(self, "nav", None) is not None
                and watched is self.nav.viewport()):
            item = self.nav.itemAt(event.position().toPoint())
            if item is not None and item.data(SECTION_ROLE):
                self.toggle_section(item.data(SECTION_ROLE))
                return True
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        narrow = event.size().width() < NARROW_NAV_WIDTH
        if narrow != self.nav_narrow:  # (the window's width does not depend on the navigation's: no loop)
            self.nav_narrow = narrow
            if (self.nav_chosen_compact or narrow) != self.compact_nav:
                self.show_nav(self.nav_chosen_compact or narrow)

    def changeEvent(self, event):  # noqa: N802
        """A new theme: the navigation's icons and the question count take its colours."""
        if event.type() == QEvent.Type.PaletteChange and getattr(self, "nav_rows", None):
            for key in self.keys:
                if key not in VIEW_OF:
                    self.nav_item(key).setIcon(theme.glyph(key, size=24 if self.compact_nav else 20))
            self.show_question_count()  # the Approvals entry's badge, in the new colours
            QTimer.singleShot(0, lambda: alive(self) and self.fit_nav_width())  # the new theme's frame, once applied
            for section, (header, _) in getattr(self, "section_rows", {}).items():
                self.nav.item(header).setIcon(theme.glyph("fold-closed" if section in self.collapsed else "fold-open",
                                                          theme.colors()["nav_text"], 14))
            if getattr(self, "pending_count", 0):
                self.nav_item("approvals").setForeground(QBrush(QColor(theme.color("bad"))))
            if getattr(self, "project_bar", None) is not None:
                self.project_bar.restyle()
                self.tabs.restyle()
                self.update_window_controls()
                for key in self.keys:
                    self.actions[f"page:{key}"].setIcon(theme.glyph(key, theme.colors()["text"], 16))
        if event.type() == QEvent.Type.WindowStateChange:
            self.update_window_controls()
        super().changeEvent(event)

    def closeEvent(self, event):  # noqa: N802
        self.close_seen = True
        if self.finished:  # closed for good already (e.g. app.quit() closing the windows once more)
            event.accept()
            return
        if self.quitting:  # SIGTERM or logout: nobody is there to answer a question
            self.finish(event)
            return
        if not self.leaving and self.keep_in_tray():
            event.ignore()
            self.hide_to_tray()
            return
        if not self.questions_refused_without_window():  # really closing (no tray, or Quit in its menu)
            event.ignore()
            return
        # The file manager's editors with changes not saved: asked before anything is shut down ("Keep editing" keeps
        # the whole app; asked by Qt's quit afterwards, it left an editor open in an app already shut down).
        files_page = self.built("files")
        if files_page is not None and hasattr(files_page, "may_quit") and not files_page.may_quit():
            event.ignore()
            return
        from . import operator_window, project_editor
        if not operator_window.may_quit_all():  # (the same for the file managers of the operator windows)
            event.ignore()
            return
        if not project_editor.may_quit():  # (and for the project file editors)
            event.ignore()
            return
        # Tabs of sessions and attached starts only detach (the sandbox and its agent run on): no question for
        # them. Asked only for commands that really end with the app, by name.
        terminals = self.built("terminals")
        ending = terminals.ending() if terminals is not None else []
        if ending and not ask_first(self, "app-quit", tr("Quit"),
                                    tr("These end with the app: {list}. Sessions keep running (attach again from "
                                       "Terminals or with sandbox-ai attach NAME). Quit?", list=", ".join(ending)),
                                    tr("End them and quit"), reject=tr("Keep the window")):
            event.ignore()
            return
        if terminals is not None and terminals.detaching():
            applog.write(f"{applog.header('INFO', 'quit')}\n  sessions keep running; attach again from Terminals or "
                         f"with sandbox-ai attach NAME\n")
        work = self.running_work()
        if work:
            if not ask_first(self, "app-quit", tr("Quit"),
                             tr("Still at work: {pages}. Quit anyway? Copies are cancelled and what they created is "
                                "removed; running sandbox-ai commands are stopped.", pages=", ".join(work)),
                             tr("Stop and quit"), reject=tr("Keep working")):
                event.ignore()
                return
            event.ignore()  # closed once the work has stopped (in a thread: the window keeps painting)
            self.stop_work_and_quit()
            return
        self.finish(event)
