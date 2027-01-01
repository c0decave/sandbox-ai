"""The main window: its menus, the window controls, the help, videos and tours, the navigation, the panels and the settings."""
from __future__ import annotations

import contextlib
import os
import sys
import textwrap
from pathlib import Path

from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QDockWidget, QLabel, QMenu, QPushButton, QTabWidget, QToolButton, QTreeView, QWidget,
)
from PySide6.QtCore import QByteArray, QEvent, QSize, Qt, QTimer, qVersion

from .usage_view import UsageIndicator
from . import (
    applog, backend, button_icons, dock_fold, help_view, l10n, labels, short_notices, start_link, theme, widgets,
)
from .files import error_words, printable, printable_text
from .widgets import safe_tooltip, set_enabled, show_text
from .i18n import tr

from .ui_common import alive, LOCAL, same_folder
from .ui_options import OptionsForm
from .ui_sessions_data import EMERGENCY_HELP, EMERGENCY_KEYS
from .ui_shell import (
    BUILD_ORDER, CLOSED_AT_FIRST, COMPACT_NAV_WIDTH, DOCKS, escape_closes, KeepFocusOnActivation, MENU_LOGO_PX,
    menu_text, middle, NAV_MAX_WIDTH, NAV_WIDTH, PAGES, PanelDock, PROJECT_TAB_PAGES, SECTIONS, SHORTCUT_PAGES,
    SHOW_ME_SECONDS, START_VIEWS, VIEW_OF, VIEW_TITLES,
)
from .ui_system import guide_module, Spotlight
from .ui_hooks import background, inform

README_URL = "https://github.com/c0decave/sandbox-ai#readme"
QUIT_KEYS = "Ctrl+Q"  # (macOS: Cmd+Q)
QUIT_KEYS_TERMINALS = "Ctrl+Shift+Q"  # Quit while the Terminals page is shown (Ctrl+Q is the terminal's there)


class WindowChromeMixin:
    """The main window's menus, controls, help, videos, tours, navigation, panels and settings."""

    # -- the window's own controls and menus (for desktops whose window manager shows none) --

    def make_window_controls(self):
        """Minimize, maximize/restore, full screen, to the tray and quit, as buttons in the header bar."""
        self.window_buttons = {}
        for key, slot in (("minimize", self.showMinimized), ("maximize", self.toggle_maximized),
                          ("fullscreen", self.toggle_full_screen), ("tray", self.to_tray), ("quit", self.quit_app)):
            button = QToolButton()
            button.setObjectName("windowControl")
            button.setAutoRaise(True)
            button.setIconSize(QSize(18, 18))
            button.clicked.connect(lambda _=False, s=slot: s())
            self.window_buttons[key] = button
        # The emergency stop, always in sight (File menu and EMERGENCY_KEYS too).
        self.emergency_button = QPushButton(tr("Emergency stop"))
        self.emergency_button.setObjectName("emergencyStop")
        self.emergency_button.setProperty("role", "danger")
        self.emergency_button.setAccessibleName(tr("Emergency stop: cut every sandbox's network"))
        self.emergency_button.setToolTip(safe_tooltip(tr(EMERGENCY_HELP) + f" ({EMERGENCY_KEYS})"))
        self.emergency_button.clicked.connect(lambda _=False: self.emergency_cut())
        # The app's browser (File > Browser too).
        self.browser_button = QToolButton()
        self.browser_button.setObjectName("windowControl")
        self.browser_button.setAutoRaise(True)
        self.browser_button.setIconSize(QSize(18, 18))
        self.browser_button.setToolTip(tr("Open the app's browser (Ctrl+Shift+O), to sign in to a cloud subscription"))
        self.browser_button.setAccessibleName(tr("Browser"))
        self.browser_button.clicked.connect(lambda _=False: self.open_browser())
        # The video about the page shown (video_player.py), in the row of the emergency stop - there only while the video
        # can be played or downloaded (show_page_video); a click always leads somewhere visible (watch_video).
        self.page_video = QToolButton()
        self.page_video.setObjectName("pageVideo")
        self.page_video.setAutoRaise(True)
        self.page_video.setIconSize(QSize(18, 18))
        self.page_video.setIcon(theme.glyph("video", theme.colors()["accent"], 18))
        self.page_video.setCursor(Qt.CursorShape.PointingHandCursor)
        self.page_video.clicked.connect(lambda _=False: self.watch_video(self.current_page()))
        # The usage limits' indicator (usage_view.py): the most used window of the plans and keys in use; hidden until
        # there is one, of a fixed size; a click shows the Usage limits section of the Monitor page.
        self.usage_indicator = UsageIndicator(self.sai, host=self.usage_host)
        self.usage_indicator.clicked.connect(lambda _=False: self.show_usage_limits())
        self.project_bar.add_controls([self.usage_indicator, self.browser_button, self.page_help, self.page_video,
                                       self.emergency_button], self.window_buttons.values())
        self.show_page_video(self.current_page() or "launch")

    def usage_host(self):
        """The host the header's usage limits are of: the one the Monitor page has chosen (this machine until the page is
        made) - the click leads to that page, which shows the same."""
        monitor = self.built("monitor")
        return monitor.host() if monitor is not None else "local"

    def show_usage_limits(self):
        """The Monitor page with its Usage limits section in sight (the header's indicator)."""
        self.show_page("monitor")
        self.monitor.show_usage()

    def make_menus(self):
        """File, View, Go and Help: every action also has a button or a page; shortcuts that a terminal needs
        (Ctrl+W, Ctrl+Tab) are given up while the Terminals page is shown."""
        self.actions = {}

        def action(menu, key, text, slot, shortcuts=(), checkable=False):
            item = QAction(text, self)
            item.setCheckable(checkable)
            if shortcuts:
                item.setShortcuts([QKeySequence(s) for s in shortcuts])
            item.triggered.connect(lambda _=False, s=slot: s())
            menu.addAction(item)
            self.actions[key] = item
            return item
        bar = self.menuBar()
        # The logo at the menu bar's left, before File (the user 2026-12-15); a picture, no button (nothing to tab to).
        # (macOS's own menu bar at the top of the screen shows no corner widget: the app's name is there already)
        logo = self.menu_logo = QLabel(bar)  # (a parent, and kept: without them PySide drops it at once)
        logo.setObjectName("menuLogo")
        logo.setPixmap(theme.app_icon().pixmap(QSize(MENU_LOGO_PX, MENU_LOGO_PX), self.devicePixelRatioF()))
        logo.setContentsMargins(8, 0, 4, 0)
        logo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        logo.setAccessibleName("sandbox-ai")
        logo.setToolTip("sandbox-ai")
        bar.setCornerWidget(logo, Qt.Corner.TopLeftCorner)
        file_menu = bar.addMenu(tr("&File"))
        action(file_menu, "open", tr("Open project folder…"), self.choose_project_folder)
        action(file_menu, "new", tr("New project…"), self.new_project)
        action(file_menu, "save-board", tr("Save the board"), lambda: self.board.save_board())
        action(file_menu, "save-preset", tr("Save the board as a preset…"), lambda: self.board.save_as_preset())
        self.switch_menu = file_menu.addMenu(tr("Switch project"))
        self.switch_menu.aboutToShow.connect(self.fill_switch_menu)
        file_menu.addSeparator()
        # The app's browser: Chromium with the login browser's profile (a sign-in at a cloud subscription stays).
        browser = action(file_menu, "browser", tr("Browser"), lambda: self.open_browser(), ["Ctrl+Shift+O"])
        browser.setToolTip(safe_tooltip(tr("A browser in the app (Chromium): sign in to a cloud subscription, read "
                                           "a provider's page; never this machine or the local network")))
        file_menu.addSeparator()
        action(file_menu, "close-tab", tr("Close tab"), self.close_current_tab, ["Ctrl+W"])
        file_menu.addSeparator()
        # The emergency stop: every sandbox's network cut at once, here and on every host; no question (it must be
        # instant, and it only takes away). Also the header's button.
        emergency = action(file_menu, "emergency-cut", tr("Emergency stop: cut every sandbox's network"),
                           self.emergency_cut, [EMERGENCY_KEYS])
        emergency.setToolTip(safe_tooltip(tr(EMERGENCY_HELP)))
        # From every window of the app (the log, the questions, an editor), as Qt's own shortcut: no event filter.
        emergency.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        widgets.EMERGENCY_ACTION = emergency  # also added to the dialogs: Qt takes none in a window a modal one blocks
        action(file_menu, "lift-cut", tr("Lift every cut…"), self.lift_every_cut)
        file_menu.setToolTipsVisible(True)
        file_menu.addSeparator()
        action(file_menu, "quit", tr("Quit"), self.quit_app, [QUIT_KEYS])
        view = bar.addMenu(tr("&View"))
        view.setToolTipsVisible(True)
        view.aboutToShow.connect(self.update_window_controls)
        action(view, "minimize", tr("Minimize"), self.showMinimized)
        action(view, "maximize", tr("Maximize"), self.toggle_maximized)
        action(view, "fullscreen", tr("Full screen"), self.toggle_full_screen, ["F11"], checkable=True)
        action(view, "tray", tr("Hide to the system tray"), self.to_tray)
        view.addSeparator()
        action(view, "project-tabs", tr("Show the project tabs on this page"), lambda: self.toggle_project_tabs(),
               checkable=True)
        themes = view.addMenu(tr("Theme"))
        self.theme_group = QActionGroup(self)
        self.theme_group.setExclusive(True)
        self.theme_actions = {}
        for key, text in theme.choices():
            item = action(themes, f"theme:{key}", tr(text), lambda k=key: self.choose_theme(k), checkable=True)
            self.theme_group.addAction(item)
            self.theme_actions[key] = item
        self.check_theme_action()
        zoom = view.addMenu(tr("Board zoom"))
        action(zoom, "zoom-in", tr("Zoom in"), lambda: self.board.view.zoom(1.2), [QKeySequence.StandardKey.ZoomIn])
        action(zoom, "zoom-out", tr("Zoom out"), lambda: self.board.view.zoom(1 / 1.2), [QKeySequence.StandardKey.ZoomOut])
        action(zoom, "zoom-fit", tr("Fit the board"), self.board.fit)
        panels = view.addMenu(tr("Panels"))
        self.panel_actions = {}
        for name, title, page, _ in DOCKS:
            item = action(panels, f"panel:{name}", tr(title), lambda n=name: self.toggle_panel(n), checkable=True)
            item.setChecked(True)
            self.panel_actions[name] = item
        panels.addSeparator()
        action(panels, "panels-reset", tr("Reset the panels"), self.reset_docks)
        action(view, "log-window", tr("Log in its own window"), self.open_log_window, [widgets.LOG_WINDOW_KEYS])
        navigation = view.addMenu(tr("Navigation"))
        action(navigation, "nav-compact", tr("Only icons"), lambda: self.set_compact_nav(not self.nav_chosen_compact),
               ["Ctrl+Shift+B"], checkable=True).setChecked(self.nav_chosen_compact)
        action(navigation, "nav-fold", tr("Fold all sections"), lambda: self.fold_all(True))
        action(navigation, "nav-unfold", tr("Unfold all sections"), lambda: self.fold_all(False))
        # Settings: the app's own (themes, intervals, notifications, the agents' defaults ...) and the
        # administrator's policy, from the menu bar as well as from the System page.
        settings_menu = bar.addMenu(tr("&Settings"))
        action(settings_menu, "settings", tr("Settings…"), lambda: self.open_settings(), ["Ctrl+,"])
        action(settings_menu, "policy", tr("Administrator policy…"), lambda: self.open_settings(policy=True))
        # Install: what starts need - images, MCP servers, toolchains, what presets need - all, nothing or a part, on
        # this machine or a host (install_view: a checklist; sandbox-ai install in a terminal tab).
        from . import install_view
        install_menu = bar.addMenu(tr("&Install"))
        install_menu.setToolTipsVisible(True)
        for key, text, kind, every in install_view.MENU:
            if key == "everything":
                install_menu.addSeparator()
            item = action(install_menu, f"install:{key}", tr(text),
                          lambda k=kind, e=every: install_view.open_dialog(self, k, e))
            if key in install_view.MENU_TIPS:
                item.setToolTip(safe_tooltip(tr(install_view.MENU_TIPS[key])))
        go = bar.addMenu(tr("&Go"))
        self.shortcuts = []
        for number, (key, title) in enumerate(PAGES, 1):
            # Board (Ctrl+1): the page in the view chosen last; Board: Board view (Ctrl+2, as ever): in its Board view.
            text = tr(VIEW_TITLES[key]) if key in VIEW_OF else tr(title)
            item = action(go, f"page:{key}", text,
                          (lambda: self.show_start()) if key in VIEW_OF.values() else
                          (lambda k=key: self.choose_view(k, raise_window=True)) if key in VIEW_OF else
                          (lambda k=key: self.show_page(k)),
                          [f"Ctrl+{number}"] if number <= SHORTCUT_PAGES else ())
            item.setIcon(theme.glyph(key, theme.colors()["text"], 16))
            if number <= SHORTCUT_PAGES:
                self.shortcuts.append(item)
            if key in VIEW_OF:  # right after the page's views: the switch between them (on that page only)
                switch = action(go, "switch-view", tr("Board: switch between the Board and Expert views"),
                                self.switch_view)
                switch.setToolTip(safe_tooltip(tr("The other view of the Board page: Board (parts and connections) "
                                                  "or Expert (fields and the command line); both show one start")))
        go.addSeparator()
        # The platform's keys (Alt+Left and Alt+Right; Cmd+[ and Cmd+] on macOS), and the mouse's side buttons.
        for name, text, slot, standard, fallback in (
                ("back", tr("Back"), self.go_back, QKeySequence.StandardKey.Back, "Alt+Left"),
                ("forward", tr("Forward"), self.go_forward, QKeySequence.StandardKey.Forward, "Alt+Right")):
            item = action(go, name, text, slot)
            keys = [key for key in QKeySequence.keyBindings(standard) if not key.isEmpty()] or [QKeySequence(fallback)]
            item.setShortcuts(keys)
            item.setToolTip(safe_tooltip(tr("{what} ({keys}, or the mouse's side button)", what=text,
                                            keys=keys[0].toString(QKeySequence.SequenceFormat.NativeText))))
        self.update_history_actions()
        go.setToolTipsVisible(True)
        go.addSeparator()
        action(go, "next-tab", tr("Next tab"), lambda: self.next_tab(1), ["Ctrl+Tab"])
        action(go, "previous-tab", tr("Previous tab"), lambda: self.next_tab(-1), ["Ctrl+Shift+Tab", "Ctrl+Backtab"])
        # Help: the topics, then the tours and the videos one submenu each (the user 2026-11-24: x times Tour, Help
        # ... in 1-2 entries or submenus); the keys stay (an entry of a submenu takes its key as any other).
        help_menu = bar.addMenu(tr("&Help"))
        action(help_menu, "help", tr("Help: every topic"), lambda: self.show_help(),
               ["Shift+F1"])
        tours_menu = help_menu.addMenu(tr("Tours"))
        action(tours_menu, "area-tour", tr("Tour of this page"), lambda: self.start_area_tour(self.current_page()),
               ["F1"])
        action(tours_menu, "tour", tr("Guided tour"), lambda: self.start_tour())
        action(tours_menu, "tour-about", tr("Tour about…"), lambda: self.tour_about(), ["Ctrl+F1"])
        tours_menu.addSeparator()
        areas = tours_menu.addMenu(tr("Area tours"))
        from . import tours
        for key, title in PAGES:
            if key in tours.AREA_TOURS:
                item = action(areas, f"area-tour:{key}", tr(VIEW_TITLES.get(key, title)),
                              lambda k=key: self.start_area_tour(k))
                item.setIcon(theme.glyph(key, theme.colors()["text"], 16))
        tasks = tours_menu.addMenu(tr("Tours through a task"))
        for key, tour in tours.TASK_TOURS.items():
            action(tasks, f"task-tour:{key}", tours.say(tour.title), lambda k=key: self.start_task_tour(k))
        videos_menu = help_menu.addMenu(tr("Videos"))
        action(videos_menu, "page-video", tr("Watch the video about this page"),
               lambda: self.watch_video(self.current_page()), ["Shift+F2"])
        action(videos_menu, "videos", tr("Videos about the pages"), lambda: self.show_help(help_view.VIDEOS))
        action(videos_menu, "intro", tr("Watch the intro again"), self.play_intro)
        help_menu.addSeparator()
        action(help_menu, "check-updates", tr("Check for updates"), self.check_updates)
        action(help_menu, "self-update", tr("Update sandbox-ai…"), self.update_now).setEnabled(False)
        help_menu.addSeparator()
        action(help_menu, "log", tr("Show the log"), self.show_log_file)
        action(help_menu, "readme", tr("Read the README"), self.readme)
        action(help_menu, "about", tr("About sandbox-ai-app"), self.about)
        # One Alt letter per menu in every language (Finnish Asenna and Asetukset, Polish Plik and Przejdź had one).
        widgets.unique_mnemonics(bar.actions())
        self.terminal_keys = {key: self.actions[key].shortcuts() for key in ("close-tab", "next-tab", "previous-tab",
                                                                         "back", "forward")}

    # -- the kill switch for every sandbox (sandbox-ai net cut --all-runs) --

    def emergency_cut(self):
        """The emergency stop (File menu, EMERGENCY_KEYS from every window of the app, the header's button): every
        running sandbox's network cut at once, the model API too, here and on every host of `sandbox-ai hosts` (read
        afresh); no question - it must be instant, and it only takes away. A notification says what was cut, which
        host or sandbox was not reached, and how to lift it."""
        # A "Lift every cut?" still open was asked before this stop: answered afterwards it would lift it at once.
        question, self.lift_question = self.lift_question, None
        if question is not None and alive(question):
            question.close()
        self.request_cut("all")

    def lift_every_cut(self):
        """File › Lift every cut: every sandbox reaches again what it may reach (sandbox-ai net cut --all-runs off), also
        what was cut on purpose one by one - so asked first, in a question that blocks nothing."""
        text = tr("Lift every cut, on this machine and on every host? Every sandbox reaches again what it may reach, "
                  "also those you cut one by one.")
        if widgets.AUTO_ANSWER is not None:  # the tests' answer
            widgets.SHOWN.append((tr("Lift every cut"), text, None))
            if widgets.AUTO_ANSWER:
                self.request_cut("off")
            return
        open_already = self.lift_question
        if open_already is not None and alive(open_already) and open_already.isVisible():
            open_already.raise_()  # one at a time: an emergency stop closes the one open (a second stayed open)
            open_already.activateWindow()
            return
        box, lift = widgets.question_box(self, tr("Lift every cut"), text, tr("Lift every cut"), destructive=True)
        box.setWindowModality(Qt.WindowModality.NonModal)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        lift.clicked.connect(lambda _=False: self.request_cut("off"))
        # show(), never open(): open() makes it window-modal, and the window it blocked took neither Ctrl+Shift+X nor
        # the header's Emergency stop while the question was open.
        box.show()  # nothing waits for it: an emergency stop meanwhile goes ahead at once
        self.lift_question = box

    def request_cut(self, mode):
        """MODE ("all": the emergency stop, "off": lift every cut) for every sandbox. In the order they were asked for,
        so the later one holds in the end: an emergency stop goes at once, also while a lift is on its way, and runs
        once more after it (that lift may reach a host after it); a lift waits for what is on its way."""
        self.cut_serial += 1
        job = {"serial": self.cut_serial, "mode": mode, "quiet": False}
        # The Sessions page's own cuts on their way would land after this one: the later choice holds there too.
        if mode == "all":
            self.sandboxes.emergency_follows(tr("Emergency stop: every sandbox's network is cut"))
        else:
            self.sandboxes.lift_follows()
        if not self.cut_jobs:
            self.start_every_cut(job)
        elif mode == "all":
            lifting = any(running["mode"] == "off" for running in self.cut_jobs)
            self.start_every_cut(job)
            self.cut_next = {**job, "quiet": True} if lifting else None  # no lift chosen before it goes after it
        else:
            self.cut_next = job

    def start_every_cut(self, job):
        page = self.sandboxes
        mode = job["mode"]
        self.cut_jobs.append(job)

        def done(result, error):
            self.cut_jobs.remove(job)
            if not self.cut_jobs and self.cut_next is not None:
                following, self.cut_next = self.cut_next, None
                self.start_every_cut(following)
            self.cut_reported(mode, result, error, quiet=job["quiet"])
        background(self.sai.cut_every_host, mode, owner=page, work=True, timeout=backend.CUT_WAIT + 90, done=done)

    def cut_title(self, mode):
        return tr("Emergency stop: every sandbox's network is cut") if mode == "all" else tr("Every cut lifted")

    def cut_reported(self, mode, result, error, quiet=False, retry=None):
        """The outcome of the emergency stop (MODE "all") or of Lift every cut ("off") - RESULT {host: (status, out,
        err)} - said: what was reached in a notification; what failed always in the window (the setting
        notifications is off by default: audit r8 A8-2), one warning per host that failed, the error first, with that
        host's fix (Unlock…, Update…, its SSH fix, Run in a terminal…) or Try again, and then the cut once more on
        that host alone. RETRY: what runs again when the whole call failed (default: the same for every host)."""
        page = self.sandboxes
        title = self.cut_title(mode)

        def where(name, host):
            return printable(name) if host == LOCAL else tr("{name} on {host}", name=printable(name),
                                                            host=printable(host))
        if error is not None:
            self.cut_failed(mode, None, printable_text(error)[:1500], retry or (lambda: self.request_cut(mode)))
            return
        reached, failures, failed_hosts = [], [], {}
        for host, outcome in sorted(result.items(), key=lambda item: item[0] != LOCAL):
            report = backend.cut_report(outcome)
            if report is None:
                said = [line for line in (str(outcome[2] or "") + str(outcome[1] or "")).splitlines() if line.strip()]
                failures.append(f"{tr('this machine') if host == LOCAL else printable(host)}: "
                                f"{printable_text(said[-1] if said else outcome[0])[:200]}")
                failed_hosts[host] = printable_text("\n".join(said) or str(outcome[0]))[-1500:]
                continue
            for entry in report:
                if entry["ok"]:
                    reached.append(where(entry["name"], host))
                else:
                    failures.append(f"{where(entry['name'], host)}: {printable(entry['error'])[:200]}")
                    failed_hosts.setdefault(host, "")
                    failed_hosts[host] += f"{printable(entry['name'])}: {printable(entry['error'])[:300]}\n"
        if quiet and not failures:
            return  # the emergency stop once more, after a lift that was on its way: said already
        if mode == "all":
            text = tr("Cut: {names}.", names=", ".join(reached)) if reached else tr("No sandbox runs.")
        else:
            text = tr("Lifted: {names}.", names=", ".join(reached)) if reached else tr("No sandbox runs.")
        if failures:
            text += "\n" + (tr("Not cut:") if mode == "all" else tr("Not lifted:")) + " " + "; ".join(failures)
        # (after an emergency stop, the way back is the notification's button - never menus and a command in words:
        # audit r8 A8-20)
        self.notify(title, text, level="error" if failures else "warning" if mode == "all" else "success",
                    action=(tr("Lift every cut…"), self.lift_every_cut) if mode == "all" else
                    (tr("Show the sandboxes"), lambda: (self.show_page("sandboxes"), self.sandboxes.show_sessions())))
        for host, said in failed_hosts.items():
            if host == "sandbox-ai hosts":  # (the list of hosts was not read: every host's cut once more)
                self.cut_failed(mode, None, said, lambda: self.request_cut(mode))
            else:
                self.cut_failed(mode, host, said.strip(), lambda host=host: self.cut_host(mode, host))
        page.refresh_soon(again=True)
        page.refresh_remote()

    def cut_host(self, mode, host):
        """The emergency stop or Lift every cut (MODE) once more on HOST alone (after its fix, or Try again)."""
        background(self.sai.cut_everywhere, mode, [host], owner=self.sandboxes, work=True,
                   timeout=backend.CUT_WAIT + 90, done=lambda result, error: self.cut_reported(
                       mode, result, error, retry=lambda: self.cut_host(mode, host)))

    def cut_failed(self, mode, host, said, again):
        """What HOST (None: the call as a whole) said when MODE's cut failed there - SAID -, in the window: its error
        first; a refusal with a fix from here is that fix (asked at once, or its button beside OK) and AGAIN runs after
        it; any other failure has Try again (AGAIN)."""
        from . import ssh_offer
        title = self.cut_title(mode)
        if host == LOCAL:  # (this machine has whole texts of its own: Polish and Finnish inflect a host)
            error = tr("Not cut on this machine.") if mode == "all" else tr("Not lifted on this machine.")
            words = tr("Try again on this machine")
        elif host:
            error = tr("Not cut on {host}.", host=printable(host)) if mode == "all" else \
                tr("Not lifted on {host}.", host=printable(host))
            words = tr("Try again on {host}", host=printable(host))
        else:
            error = tr("The emergency stop could not be done.") if mode == "all" else \
                tr("Every cut could not be lifted.")
            words = tr("Try again")
        if widgets.refusal_said(said) or host and ssh_offer.problem_of(said, ran_on=host) is not None:
            widgets.warn(self, title, said, error=error, unlock=again, unlock_host=host or LOCAL, modal=False)
            return
        if widgets.AUTO_ANSWER is not None:  # the tests' answer
            widgets.SHOWN.append((title, f"{error}\n{said}", None))
            return
        box, retry = widgets.question_box(self, title, f"{error}\n{said}", words)
        box.setWindowModality(Qt.WindowModality.NonModal)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        retry.clicked.connect(lambda _=False: again())
        box.show()

    def show_log_file(self):
        """The end of the app's log (app.log): errors with time, component and versions; in debug mode every step."""
        from . import applog
        path = applog.log_path()
        try:
            with open(path, "rb") as stream:
                stream.seek(0, os.SEEK_END)
                size = stream.tell()
                stream.seek(max(0, size - (256 << 10)))
                text = stream.read().decode("utf-8", "replace")
        except OSError as exc:
            text = tr("No log yet: {error}", error=error_words(exc))
        show_text(self, tr("Log: {path}", path=printable(str(path))),
                  (tr("Debug mode is on.") if applog.debugging() else
                   tr("Debug mode is off (Settings › Window): only errors and warnings are logged.")) + "\n\n" + text)

    def start_area_tour(self, page):
        """The tour of PAGE's area (tours.py) in the guide's panel: one step per control, outlined on the page."""
        from . import tours
        from .guide_view import AreaTourPanel
        if page not in tours.AREA_TOURS:
            return
        panel = AreaTourPanel(page)
        panel.page_requested.connect(lambda key: self.show_page(key))
        panel.target_requested.connect(self.point_at)
        panel.closed.connect(lambda: self.tour_dock.hide())
        if getattr(self, "tour", None) is not None:
            self.tour.hide()  # the overview tour gives way; Help > Guided tour brings it back
        self.area_tour = panel
        self.put_in_tour_dock(panel)
        self.tour_dock.show()
        self.tour_dock.raise_()
        panel.start()

    def show_help(self, section=None):
        """The Help page, at SECTION (a help_content id) when given (first: Back leads to the page shown before)."""
        if section:
            self.help.show_section(section)
        self.show_page("help")
        return self.help

    @contextlib.contextmanager
    def showing(self, key):
        """For a picture of page KEY (the Help's screenshots): the page and its panels in the window's workspace for
        the moment, as the navigation shows them - without the navigation (no history, nothing remembered) - and
        the page shown before back right after. Nothing is painted on screen in between (no event loop runs)."""
        before = self.current_page()
        page = getattr(self, key)
        if before == key:
            yield page
            return
        old = self.built(before) if before else None
        # (The window's minimum size follows the page it shows - up to 900 px wide, and the window system is told at
        # each change, at once, no event loop needed: a tiling window manager made the window as wide as that page, a
        # tile too wide for it, and left it so. It stays what it is while the picture is made.)
        with widgets.held_minimum_size(self):
            if hasattr(self, "docks"):
                self.put_away_docks(key)
            self.pages.setCurrentWidget(page)
            if hasattr(self, "docks"):
                self.update_docks()
            QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
            QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
            try:
                yield page
            finally:
                if hasattr(self, "docks"):
                    self.put_away_docks(before)
                if old is not None:  # (back as it was: no page takes this for being switched to - PICTURE_RESTORE)
                    self.picture_restore = True
                    try:
                        self.pages.setCurrentWidget(old)
                    finally:
                        self.picture_restore = False
                if hasattr(self, "docks"):
                    self.update_docks()
                QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)

    def show_me(self, page, target):
        """The Help's "Show me": page PAGE with its control TARGET outlined - the attribute its tours outline - for a
        few seconds (a tour's own outline is left alone)."""
        from PySide6.QtCore import QTimer
        if page not in self.nav_rows:
            return None
        self.show_page(page)
        self.point_at(page, target)
        widget = getattr(getattr(self, page, None), target, None)
        spotlight = getattr(self, "spotlight", None)

        def done():
            try:
                if spotlight is not None and getattr(spotlight, "target", None) is widget:
                    spotlight.follow(None)
            except RuntimeError:
                pass
        QTimer.singleShot(SHOW_ME_SECONDS * 1000, done)
        return widget

    def video_state(self, page):
        """What the video about PAGE can be: "ready" (on this computer: played at a click), "offer" (not here, but the
        release of this version - or the newest published - has the videos: the click offers the download, with its
        size) or "none" (neither: no film button, and what asks for it says why)."""
        from . import videos
        if page not in videos.PAGE_TITLES:
            return "none"
        if page in videos.installed_pages(videos.folders(getattr(self.sai, "directory", None))):
            return "ready"
        return "offer" if self.video_offer is not None and page not in self.video_offer_missing else "none"

    def show_page_video(self, key):
        """The film button of the video about page KEY (in the row of the emergency stop): there only while that video
        can be played or at least downloaded (video_state) - a button that does nothing is worse than none."""
        from . import videos
        button = getattr(self, "page_video", None)
        if button is None:
            return
        state = self.video_state(key)
        button.setVisible(state != "none")
        if state != "none":
            page = videos.page_title(key)
            text = (tr("Watch the video about this page: {page}", page=page) if state == "ready" else
                    tr("The video about this page: {page} - not on this computer, the click offers its download "
                       "({size})", page=page, size=self.video_size_text()))
            button.setToolTip(widgets.safe_tooltip(text))
            button.setAccessibleName(text)

    def video_size_text(self):
        size = (self.video_offer or (None, None))[1]
        return l10n.size(size, binary=False) if size else tr("size not known")

    def videos_changed(self):
        """The videos on this computer changed (a download): the film button follows, the Help page's list too."""
        self.show_page_video(self.current_page() or "launch")
        help_view.videos_changed()

    def probe_video_offer(self):
        """Is there something to download? Asked once, in the background, of the release of this version (else the
        newest published): a few bytes of headers, nothing kept. Nothing is asked while every page has its video here."""
        from . import videos
        if self.video_probe is not None:
            return
        have = videos.installed_pages(videos.folders(getattr(self.sai, "directory", None)))
        if set(videos.PAGE_TITLES) <= have:
            return
        try:
            version = str(self.sai.version() or "")
        except Exception as exc:  # noqa: BLE001 - a launcher that does not load: no release to ask for
            applog.swallowed("videos", "MainWindow.probe_video_offer: the version could not be read", exc)
            return
        if not version:
            return
        self.video_probe = background(videos.find_offer, videos.source(), version, timeout=60,
                                      done=self.video_offer_known, what="look for the videos of the release")

    def video_offer_known(self, result, error):
        self.video_probe = None
        if error is not None:
            applog.log("INFO", "videos", f"no videos to download known: {error}")
            return
        self.video_offer = result
        self.show_page_video(self.current_page() or "launch")

    def watch_video(self, page=None):
        """The video about PAGE (None: the first of the series) in the app's player; when the videos are not on this
        computer, the offer to download them once (video_player.py); an error on the way is said. A click never ends
        in nothing: the status bar says what it does, and the window it opens floats over this one."""
        from . import video_player
        state = self.video_state(page) if page else ("ready" if self.video_catalog_has_any() else "offer")
        if state != "ready":
            self.statusBar().showMessage(tr("Videos: not on this computer - the offer to download them is open"), 6000)
        elif page:
            self.statusBar().showMessage(tr("Videos: playing the video about this page"), 6000)
        return video_player.watch(page, sai=self.sai, parent=self, offer=self.video_offer)

    def video_catalog_has_any(self):
        from . import videos
        return bool(videos.installed_pages(videos.folders(getattr(self.sai, "directory", None))))

    def open_start_browser(self, instance):
        """The sandbox's own browser of INSTANCE (SandboxesPage.open_browser checked it): a tab of Terminals right
        beside its terminal, shown at once (or its window of its own, raised)."""
        terminals = self.terminals
        panel = terminals.browsers.open(instance)
        if terminals.browsers.frame_of(panel) is None:
            self.show_page("terminals")
            terminals.tabs.setCurrentWidget(panel)
            panel.view.setFocus()
        self.statusBar().showMessage(tr("The browser of {name} is open in Terminals",
                                        name=printable(getattr(instance, "name", "") or "?")), 8000)
        return panel

    def close_start_browser(self, instance):
        """The tab (or window) of INSTANCE's browser closes: the browser was stopped."""
        terminals = self.built("terminals")
        panel = terminals.browsers.find(instance.key) if terminals is not None else None
        if panel is not None:
            terminals.browsers.close(panel, why="closed (its browser was stopped)")

    def open_browser(self, url=None):
        """The app's browser (web_browser.py: Chromium with the login browser's profile and rules), at URL."""
        from . import web_browser
        return web_browser.open_browser(url, parent=self)

    def tour_about(self, text=""):
        """Tour about…: the human types a topic; the matching tours start, the matching Help sections open on the
        Help page (help_view.TourSearchDialog)."""
        from .help_view import TourSearchDialog
        dialog = TourSearchDialog(self, text)
        dialog.tour_requested.connect(self.start_any_tour)
        dialog.section_requested.connect(lambda ident: self.show_help(ident))
        dialog.show()
        self.tour_search = dialog
        return dialog

    def start_any_tour(self, ident):
        """A tour from the Help page: a task tour by its id, or area:PAGE."""
        if ident.startswith("area:"):
            return self.start_area_tour(ident[len("area:"):])
        return self.start_task_tour(ident)

    def start_task_tour(self, ident):
        """A tour through a whole task (tours.TASK_TOURS) in the guide's panel: each step shows its page, outlines
        its control and is ticked off when the window sees it done."""
        from . import tours
        from .guide_view import TaskTourPanel
        if ident not in tours.TASK_TOURS:
            return None
        panel = TaskTourPanel(ident, self.tour_check)
        panel.page_requested.connect(lambda key: self.show_page(key))
        panel.target_requested.connect(self.point_at)
        panel.closed.connect(lambda: self.tour_dock.hide())
        if getattr(self, "tour", None) is not None:
            self.tour.hide()
        self.task_tour = panel
        self.put_in_tour_dock(panel)
        self.tour_dock.show()
        self.tour_dock.raise_()
        panel.start()
        return panel

    def tour_check(self, check):
        """Whether the window sees CHECK (a step of a task tour, tours.py) done."""
        from . import presets
        kind, _, value = check.partition(":")
        board = self.board.board
        if kind == "project":
            return bool(self.project)
        if kind == "page":
            return self.current_page() == value
        if kind == "board-has":
            return board.first(value) is not None
        if kind == "board-connected":
            return any(board.connected(n) for n in board.of_kind(value))
        if kind == "board-option":
            node_kind, _, option = value.partition(":")
            return any(n.props.get(option) for n in board.of_kind(node_kind))
        if kind == "board-no-errors":
            return not self.board.errors()
        if kind == "board-applied":
            return bool(self.board.directory) and not self.board.dirty() and \
                os.path.isfile(os.path.join(self.board.directory, ".sandbox-ai.json"))
        if kind == "preset-mine":
            return bool(presets.load_mine(self.sai)[0])
        if kind == "help-search":
            return bool(self.help.search.text().strip())
        if kind == "tip-opened":
            return bool(help_view.OPENED)
        return False

    def point_at(self, page, target):
        """Outline the page's control TARGET (an attribute of the page) while a tour explains it; "" removes it.
        A control on a tab that is not shown brings its tab to the front."""
        if getattr(self, "spotlight", None) is None:
            self.spotlight = Spotlight(self)
        widget = getattr(getattr(self, page, None), target, None) if target else None
        if not isinstance(widget, QWidget):
            self.spotlight.follow(None)
            return
        for name, dock in getattr(self, "docks", {}).items():  # a control on a closed panel: the panel opens
            if (name in self.closed_docks or name == "inspector" and self.inspector_fold.is_folded()) \
                    and dock.widget() is not None and (
                    dock.widget() is widget or dock.widget().isAncestorOf(widget)):
                self.set_panel(name, True)
        reveal = getattr(getattr(self, page, None), "reveal", None)
        if callable(reveal):  # a control the page has folded away opens
            reveal(target)
        child = widget
        while child is not None and child is not self:
            parent = child.parentWidget()
            stack = parent.parentWidget() if parent is not None else None
            if isinstance(stack, QTabWidget) and stack.indexOf(child) >= 0:
                stack.setCurrentWidget(child)
            child = parent
        self.spotlight.follow(widget)

    def put_in_tour_dock(self, panel):
        """PANEL (a tour) in the guide's dock, made with the first tour. The tour it replaces goes (Qt's setWidget only
        hides it: every tour started stayed, a task tour still checking its step twice a second) - the guided tour
        stays, hidden, for Help > Guided tour."""
        dock = getattr(self, "tour_dock", None)
        if dock is None:
            dock = self.tour_dock = QDockWidget(tr("Guide"), self.workspace)
            dock.setObjectName("dock-tour")
            self.workspace.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
        old = dock.widget()
        if old is panel:
            return
        dock.setWidget(panel)
        if old is not None and old is not getattr(self, "tour", None):
            timer = getattr(old, "timer", None)
            if timer is not None:
                timer.stop()
            old.deleteLater()

    def play_intro(self):
        """The intro once more (Help menu, Settings), skippable as at the start; it changes no setting."""
        from . import intro
        if getattr(self, "intro", None) is None or self.intro.over:
            self.intro = intro.play(self, self.sai.settings(), force=True, state=self.state)  # (the next one)
        return self.intro

    def start_tour(self, index=None):
        """The guided tour (guide.py) in a panel below the pages: one step per page, Back and Next show the page.
        It starts where it was left (or at INDEX)."""
        from .guide_view import TourPanel
        if getattr(self, "tour", None) is None:
            self.tour = TourPanel(self.state.get("tour_step", 0) if index is None else index)
            self.tour.page_requested.connect(lambda key: self.show_page(key))
            self.tour.step_changed.connect(lambda step: self.state.set("tour_step", step))
            self.tour.area_requested.connect(self.start_area_tour)
            self.tour.closed.connect(lambda: self.tour_dock.hide())
        elif index is not None:
            self.tour.go(index)
        self.put_in_tour_dock(self.tour)
        self.tour.show()
        self.tour_dock.show()
        self.tour_dock.raise_()
        self.show_page(guide_module().tour_step(self.tour.index).page)
        self.state.set("tour_offered", True)

    def page_changed(self, key):
        """A page was shown: its panels appear (those of other pages are put away unless floating), and on the
        Terminals page the keys a terminal needs go to the terminal."""
        self.update_docks()
        self.show_project_tabs(key)
        self.show_view_switch(key)
        if key in help_view.H.PAGE_SECTIONS and hasattr(self, "page_help"):
            self.page_help.set_tip(f"page.{key}")
        self.show_page_video(key)
        if hasattr(self, "help_buttons") and isinstance(getattr(self, key, None), QWidget):
            help_view.explain_tree(getattr(self, key))  # what the page made since (it fills some parts later)
        for name, keys in getattr(self, "terminal_keys", {}).items():
            self.actions[name].setShortcuts([] if key == "terminals" else keys)
        if "quit" in getattr(self, "actions", {}):
            # Ctrl+Q is a terminal's too (XON, Emacs' quoted-insert): typed there it quit the app (a running session's
            # tabs closed without a word). There Quit is Ctrl+Shift+Q, as in a terminal emulator; macOS: Cmd+Q
            # (Qt's Ctrl+Q there) never reaches a terminal program - it stays.
            self.actions["quit"].setShortcuts([QKeySequence(QUIT_KEYS_TERMINALS if key == "terminals" and
                                                            sys.platform != "darwin" else QUIT_KEYS)])
        if key == "terminals" and self.built("terminals") is not None:
            self.terminals.focus_current()  # what one types goes to the selected terminal at once

    def show_view_switch(self, key):
        """The Board page's switch (Board | Expert) on that page only, the view shown down. What was typed in the
        Expert view is on the board before the Board is looked at; the switch's key works on that page only (F6 is
        the Files page's own elsewhere)."""
        on_start = key in START_VIEWS
        if getattr(self, "view_switch", None) is not None:
            self.view_switch.setVisible(on_start)
            if on_start:
                self.view_switch.set_view(key)
        if "switch-view" in getattr(self, "actions", {}):
            self.actions["switch-view"].setShortcuts([QKeySequence(start_link.SWITCH_KEYS)] if on_start else [])
            self.actions["switch-view"].setEnabled(on_start)
        if on_start and self.start_link is not None:
            self.start_link.flush()

    def project_tab_pages(self):
        """The pages that show the strip of project tabs now: those of the setting project_tab_pages that can (a key the
        app does not know is ignored), in PROJECT_TAB_PAGES' order."""
        chosen = backend.setting("project_tab_pages")
        return [page for page in PROJECT_TAB_PAGES if page in chosen]

    def show_project_tabs(self, key):
        """The strip with the project tabs and its + only on the pages of the setting project_tab_pages (by default
        PROJECT_TAB_DEFAULT); on the others the whole row is gone and the page has its height - except on the Start page,
        whose strip also holds the switch between its views (show_view_switch)."""
        if hasattr(self, "tabs"):
            shown = key in self.project_tab_pages()
            self.tabs.setVisible(shown)
            self.add_tab_button.setVisible(shown)
            self.tab_strip.setVisible(shown or key in START_VIEWS)
        self.update_project_tabs_action(key)

    def update_project_tabs_action(self, key=None):
        """View > Show the project tabs on this page: checked while this page has them, greyed out where a page cannot
        (the pages the project does not change)."""
        item = getattr(self, "actions", {}).get("project-tabs")
        if item is None:
            return
        key = key or self.current_page() or ""
        item.setEnabled(key in PROJECT_TAB_PAGES)
        item.setChecked(key in self.project_tab_pages())

    def toggle_project_tabs(self, key=None):
        """The page KEY (default: the one shown) gets the strip of project tabs, or loses it: the setting changes and it
        applies at once."""
        key = key or self.current_page()
        if key not in PROJECT_TAB_PAGES:
            return
        pages = [page for page in PROJECT_TAB_PAGES if page in self.project_tab_pages() and page != key]
        if key not in self.project_tab_pages():
            pages.append(key)
        try:
            self.sai.save_setting("project_tab_pages", [page for page in PROJECT_TAB_PAGES if page in pages])
        except (OSError, ValueError) as exc:
            widgets.warn(self, tr("Not saved"), printable_text(exc), modal=False)
            self.update_project_tabs_action()
            return
        self.apply_setting("project_tab_pages")

    def strip_actions(self):
        """[(key, text, enabled, function)] of the right click on the tab strip, beside what a tab's menu has: the page's
        strip goes (View > Show the project tabs on this page brings it back)."""
        key = self.current_page()
        return [("project-tabs", tr("Hide the project tabs on this page"), key in PROJECT_TAB_PAGES,
                 lambda: self.toggle_project_tabs(key))]

    def window_icon(self, name):
        return theme.glyph(name, theme.colors()["title"], 18)

    def update_window_controls(self):
        """The buttons and View entries follow the window's state (maximized, full screen) and the tray."""
        if not getattr(self, "window_buttons", None):
            return
        maximized, full = self.isMaximized(), self.isFullScreen()
        buttons = self.window_buttons
        buttons["minimize"].setIcon(self.window_icon("minimize"))
        buttons["minimize"].setToolTip(tr("Minimize"))
        buttons["maximize"].setIcon(self.window_icon("restore" if maximized else "maximize"))
        buttons["maximize"].setToolTip(tr("Restore") if maximized else tr("Maximize"))
        buttons["fullscreen"].setIcon(self.window_icon("fullscreen"))
        buttons["fullscreen"].setToolTip(tr("Leave full screen (F11)") if full else tr("Full screen (F11)"))
        buttons["quit"].setIcon(self.window_icon("quit"))
        buttons["quit"].setToolTip(tr("Quit sandbox-ai-app (Ctrl+Q)"))
        buttons["tray"].setIcon(self.window_icon("tray"))
        if getattr(self, "browser_button", None) is not None:
            self.browser_button.setIcon(self.window_icon("browser"))
        if getattr(self, "page_video", None) is not None:
            self.page_video.setIcon(theme.glyph("video", theme.colors()["accent"], 18))
        tray_why = None if self.tray is not None else tr("There is no system tray here")
        # (none at the app's start: a click looks again - a panel that came later, a tray extension switched on -
        # and hides the window there, else says so; dead-end round R26: greyed until the app's next start)
        set_enabled(buttons["tray"], tray_why is None, tray_why,
                    tooltip=tr("Hide to the system tray: sandbox-ai keeps answering there"),
                    fix=None if tray_why is None else self.look_for_tray)
        if hasattr(self, "actions"):
            self.actions["maximize"].setText(tr("Restore") if maximized else tr("Maximize"))
            self.actions["fullscreen"].setChecked(full)
            self.actions["tray"].setEnabled(True)
            self.actions["tray"].setToolTip(safe_tooltip(tray_why or tr("Hide to the system tray: sandbox-ai keeps answering there")))

    def toggle_maximized(self):
        if self.isFullScreen():
            self.showNormal()
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()
        self.update_window_controls()

    def toggle_full_screen(self):
        if self.isFullScreen():
            self.showMaximized() if getattr(self, "was_maximized", False) else self.showNormal()
        else:
            self.was_maximized = self.isMaximized()
            self.showFullScreen()
        self.update_window_controls()

    def to_tray(self):
        """Into the system tray (the app keeps answering there); without one since the start, looked for again."""
        if self.tray is not None:
            self.hide_to_tray()
        else:
            self.look_for_tray()

    def look_for_tray(self, available=None):
        """No system tray when the app started: is there one now? Then it is made and the window hides into it;
        else the status line says so (the window stays). True when it hid."""
        from PySide6.QtWidgets import QSystemTrayIcon
        if not (available or QSystemTrayIcon.isSystemTrayAvailable)():
            self.statusBar().showMessage(tr("There is no system tray here: the window stays open."), 8000)
            return False
        self.make_tray()  # (the notifier follows the window's tray by itself)
        self.update_window_controls()
        self.hide_to_tray()
        return True

    def choose_theme(self, key):
        """A theme from the View menu: as on the System page (applied at once and saved)."""
        index = self.system.theme.findData(key)
        if index >= 0:
            self.system.theme.setCurrentIndex(index)
        self.check_theme_action()

    def check_theme_action(self):
        system = self.built("system")
        if system is not None:
            current = system.theme.currentData()
        else:  # (as the System page will choose it)
            current, keys = self.sai.settings().get("theme", "system"), [key for key, _ in theme.choices()]
            current = current if current in keys else keys[0]
        for key, item in getattr(self, "theme_actions", {}).items():
            item.setChecked(key == current)

    def known_projects_changed(self):
        """A newer read of the known projects: a menu open now lists them."""
        if self.add_tab_menu.isVisible():
            self.fill_add_tab_menu(read=False)
        if getattr(self, "switch_menu", None) is not None and self.switch_menu.isVisible():
            self.fill_switch_menu(read=False)

    def fill_switch_menu(self, read=True):
        self.switch_menu.clear()
        if read:
            self.project_bar.known.refresh()  # an open menu is filled again when a newer read differs
        known = self.project_bar.known.value
        group = QActionGroup(self.switch_menu)  # one current project: a radio choice
        group.setExclusive(True)
        for path, _ in known:
            item = self.switch_menu.addAction(menu_text(f"{Path(path).name or path}  —  {middle(path, 60)}"))
            item.setCheckable(True)
            item.setChecked(same_folder(path, self.project))
            group.addAction(item)
            item.triggered.connect(lambda _=False, p=path: self.set_project(p))
        if not known:
            self.switch_menu.addAction(tr("No project known yet")).setEnabled(False)

    def about(self):
        import platform
        import PySide6
        from . import reading_fonts
        from . import __version__
        inform(self, tr("About sandbox-ai-app"), tr(
            "sandbox-ai-app {app} from {app_path}\nsandbox-ai {sai} from {path}\nPySide6 {pyside}, Qt {qt}\n"
            "Python {python}", app=__version__, app_path=printable(backend.PACKAGE_DIR), sai=self.sai.version(),
            path=printable(self.sai.directory), pyside=PySide6.__version__, qt=qVersion(),
            python=platform.python_version()) + "\n\n" + tr(
            "Fonts that come with the app: {fonts} (SIL Open Font License 1.1; the licences are in {folder})",
            fonts="Atkinson Hyperlegible Next, Atkinson Hyperlegible Mono, OpenDyslexic, Lexend",
            folder=printable(str(reading_fonts.FOLDER))))

    def readme(self):
        """The app's README, as text (it comes with the app; nothing is opened in another program)."""
        path = backend.PACKAGE_DIR.parent / "README.md"
        try:
            text = path.read_text(errors="replace")[:400_000]
        except OSError:
            # (its page, a click away - dead-end round R07: the address was the only way on, to copy)
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            from .widgets import choose
            if choose(self, tr("Read the README"), tr("The README is not installed with this copy of the app."),
                      [("open", tr("Open it on GitHub"))]) == "open":
                QDesktopServices.openUrl(QUrl(README_URL))
            return
        show_text(self, tr("Read the README"), text)

    # -- what is kept for the next start (state.py) --

    def register_state(self):
        """The tables (sort order, widths the human gave), splitters, filters and check boxes of the pages, the
        Board page's form per agent, the Board's drafts and zoom, the Sessions page's selection, the log folders,
        the window itself: all come back at the next start (a page made later: register_page_state, then)."""
        s = self.state
        for key in BUILD_ORDER:
            if self.built(key) is not None:
                self.register_page_state(key)
        for section in s.get("nav_collapsed", []):
            if isinstance(section, str):
                section = {"Insight": "Monitoring"}.get(section, section)  # (the section's name before 0.1.95)
            if isinstance(section, str) and section in self.section_rows:
                self.toggle_section(section, True)
        self.set_compact_nav(s.get("nav_compact", False) is True)
        s.collect(self.keep_window)

    def register_page_state(self, key):
        """What register_state keeps of page KEY."""
        s, page = self.state, getattr(self, key)
        tables = {"sandboxes": [("sandboxes", "table")], "connections": [("connections", "table")],
                  "approvals": [("approvals-open", "open"), ("approvals-history", "history"),
                                ("approvals-always", "always")],
                  "files": [("files", "table")],
                  "kits": [("kits", "table"), ("kits-marketplaces", "market"), ("kits-plugins", "plugins")],
                  "mcp": [("mcp", "servers"), ("mcp-catalog", "catalog")],
                  "images": [("images", "images"), ("images-packages", "packages")],
                  "credentials": [("credentials-logins", "logins"), ("credentials-secrets", "secrets")]}
        kept = [(name, getattr(page, attribute)) for name, attribute in tables.get(key, ())]
        if key == "statistics":
            kept += [(f"statistics-{name}", widget) for name, widget in page.tables.items()]
        if key == "images":  # the results of the package search under each list of the extension (per kind)
            kept += [(f"images-found-{kind}", plist.browser.results) for kind, plist in page.lists.items()]
        for name, widget in kept:
            s.table(name, widget)
        from . import tables as fitted
        fitted.keep_tables(s, {key: page})  # every other table, as PAGE-NAME
        if key == "files":
            page.workspace_request = self.add_workspace_from
            saved = s.section("splitters").get("files")
            page.keep_split = isinstance(saved, list) and len(saved) == page.split.count()  # kept: it wins
        splitters = {"connections": [("connections", "split"), ("connections-panes", "panes")],
                     "kits": [("kits", "split"), ("kits-marketplaces", "market_split")], "files": [("files", "split")]}
        for name, attribute in splitters.get(key, ()):
            s.splitter(name, getattr(page, attribute))
        if key == "connections":
            s.check("connections-follow", page.follow)
            page.keep_search_state(s)  # the filters and the search, as they were left (0.2.85's keys taken over)
            s.check("connections-parsed", page.parsed)  # the parsed record instead of the wire: as it was left
            s.choice("connections-view", page.view_box)
            s.check("connections-json", page.format_json)  # Format JSON: off by default (the wire as it went), as left
            s.check("connections-response", page.show_response)  # the Response pane: shown unless hidden by the human
            s.check("connections-proxy", page.show_proxy)  # the TLS proxy pane (offered with the default tls_debug)
        elif key == "traffic":
            s.choice("traffic-view", page.view_box)  # recorded, as the agent sent it, or as forwarded: as it was left
        elif key == "images":
            s.text("images-filter", page.filter)
        elif key == "sandboxes":
            s.check("sandboxes-only-project", page.only_project)
            s.tab("sandboxes", page.tabs)  # its tab (sessions or schedules), as it was left
        elif key == "approvals" and hasattr(page, "keep_details"):
            page.keep_details(s)  # its Details opened or folded, as it was left
        if key == "terminals" and hasattr(page, "reopen"):
            # The terminal tabs of the starts that ran on when the app ended: attached again (never started).
            page.store = s
            page.sessions_page = lambda: self.built("sandboxes")
            page.focus_start = self.show_instance
            page.files_request = self.show_files_for
            page.shell_request = lambda instance: self.sandboxes.open_shell(instance)
            page.workspace_request = self.add_folder_to
            page.run_menu_request = self.run_menu_for
            page.logs_menu_request = lambda instance: self.sandboxes.logs_group(instance)  # a tab's Logs ▸
            # a tab's File manager ▸: the same folders as Sessions › Look inside › Open in the file manager
            page.folders_menu_request = lambda instance: self.sandboxes.folders_group(instance, tr("File manager"))
            page.mode_menu_request = self.mode_menu_for
            page.pentest_entry_request = self.pentest_entry_for
            page.board_request = self.show_on_board  # a tab's "Show on the Board"
            page.new_from_menu_request = lambda instance: self.sandboxes.new_from_group(instance)  # New from this sandbox ▸
            page.operator_request = self.open_operator  # a tab's "Operator mode"
            page.notes_request = self.open_notes  # a tab's "Notes…"
            page.project_file_request = self.open_project_editor  # a tab's "Edit project file…"
            QTimer.singleShot(0, page.reopen)
        if key in ("connections", "statistics"):
            name = f"{key}-folder"
            folder = s.get(name, "")
            if folder and os.path.isabs(folder):
                page.refresh_directories(select=folder)
            page.directory.currentIndexChanged.connect(
                lambda _i, k=name, p=page: s.set(k, p.directory.currentData() or ""))
        if key in ("launch", "sandboxes", "board"):
            page.attach_state(s)

    def keep_window(self):
        full, maximized = self.isFullScreen(), self.isMaximized()
        self.state.data["window"] = {"geometry": bytes(self.saveGeometry().toBase64()).decode(),
                                     "state": "fullscreen" if full else "maximized" if maximized else "normal"}
        self.state.data["page"] = self.current_page()

    def restore_window(self):
        """Size, place and state of the window and the page shown when it was left."""
        saved = self.state.get("window", {})
        if isinstance(saved.get("geometry"), str) and len(saved["geometry"]) < 4096:
            self.restoreGeometry(QByteArray.fromBase64(saved["geometry"].encode()))
        if saved.get("state") == "maximized":
            self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)
        elif saved.get("state") == "fullscreen":
            self.setWindowState(self.windowState() | Qt.WindowState.WindowFullScreen)
        view = self.state.get("start_view", "")
        if view in START_VIEWS:
            self.start_view = view  # the Board page's view chosen last: the one it opens in
        page = self.state.get("page", "")
        if page in START_VIEWS:
            page = self.start_view  # (one page: left on it, it comes back in the view chosen last)
        elif page not in self.nav_rows:
            page = self.start_view if self.current_page() in START_VIEWS else ""
        if page in self.nav_rows:
            self.show_page(page, raise_window=False, unfold=False)  # sections stay as they were left
        self.update_window_controls()

    def toggle_section(self, section, folded=None):
        """Fold or unfold a section of the navigation (kept for the next start)."""
        folded = section not in self.collapsed if folded is None else folded
        (self.collapsed.add if folded else self.collapsed.discard)(section)
        header, rows = self.section_rows[section]
        for row in rows:
            self.nav.setRowHidden(row, folded and not self.compact_nav)  # the icon strip shows every page
        self.nav.item(header).setIcon(theme.glyph("fold-closed" if folded else "fold-open",
                                                  theme.colors()["nav_text"], 14))
        self.state.set("nav_collapsed", sorted(self.collapsed))

    def fold_all(self, folded):
        """Fold (FOLDED) or unfold everything that folds: every section of the navigation (the current page's
        section stays open; in the strip of icons, which shows every page, it is kept for when the titles come back)
        and every tree of the page shown (the kits and what they bring, the doctor's checks, the canaries, the hosts and
        starts of the Sessions page, which keeps it), which collapse to their top level or open all the way. Said in
        the status bar."""
        current = self.current_page()
        for section, (_, rows) in self.section_rows.items():
            here = any(self.nav.item(row).data(Qt.ItemDataRole.UserRole) == current for row in rows)
            self.toggle_section(section, folded and not here)
        page = getattr(self, current, None) if current else None
        trees = [tree for tree in (page.findChildren(QTreeView) if isinstance(page, QWidget) else [])
                 if tree.isVisibleTo(page)]
        for tree in trees:
            if folded:
                tree.collapseAll()
            else:
                tree.expandAll()
        said = tr("Sections folded") if folded else tr("Sections unfolded")
        if trees:
            said += " · " + tr("the lists of this page too")
        if self.compact_nav:
            said += " · " + tr("the strip of icons shows every page: Only icons off shows the sections")
        self.statusBar().showMessage(said, 5000)

    def section_of(self, key):
        return next((section for section, (_, rows) in self.section_rows.items() if self.nav_rows.get(key) in rows),
                    None)

    def set_compact_nav(self, compact):
        """The navigation as a narrow strip of icons (each page's title in its tooltip), or with titles and
        sections; kept for the next start. Saves room on a small screen. In a window narrower than NARROW_NAV_WIDTH it
        is the strip whatever is chosen (the choice is kept, and shown again when the window is wider)."""
        self.nav_chosen_compact = bool(compact)
        self.show_nav(self.nav_chosen_compact or self.nav_narrow)
        if "nav-compact" in getattr(self, "actions", {}):
            self.actions["nav-compact"].setChecked(self.nav_chosen_compact)
        self.state.set("nav_compact", self.nav_chosen_compact)

    def show_nav(self, compact):
        """The navigation as the strip of icons (COMPACT) or with its titles."""
        self.compact_nav = bool(compact)
        # The strip's own paddings (theme.COMPACT_NAV): the icons fit in its narrow rows, in every theme.
        self.nav.setProperty("compact", "true" if self.compact_nav else "false")
        self.nav.style().unpolish(self.nav)
        self.nav.style().polish(self.nav)
        # A re-polish reads the ::item rules again but not the list's own padding (its contents margins): the strip
        # kept the titles' side padding, its viewport 40 px wide, the icons cut. A style change reads that too.
        QApplication.sendEvent(self.nav, QEvent(QEvent.Type.StyleChange))
        self.nav.setIconSize(QSize(24, 24) if self.compact_nav else QSize(20, 20))
        for key, row in self.nav_rows.items():
            if key in VIEW_OF:
                continue  # (a view of another page: that page's row)
            item = self.nav.item(row)
            item.setText("" if self.compact_nav else self.nav_title(key))
            item.setIcon(theme.glyph(key, size=24 if self.compact_nav else 20))  # never an empty icon
            item.setToolTip(self.nav_tooltip(key))  # the app's own words
            item.setData(Qt.ItemDataRole.AccessibleTextRole, self.nav_title(key))  # a strip of icons has no text
        self.show_question_count()
        for section, (header, rows) in self.section_rows.items():
            self.nav.setRowHidden(header, self.compact_nav)
            for row in rows:
                self.nav.setRowHidden(row, not self.compact_nav and section in self.collapsed)
        self.fit_nav_width()
        self.brand.setVisible(not self.compact_nav)
        self.compact_button.setText("»" if self.compact_nav else "«")
        self.compact_button.setToolTip(safe_tooltip(tr("Show the page titles") if self.compact_nav
                                       else tr("Only icons: more room for the pages")))

    def fit_nav_width(self):
        """The strip of icons is COMPACT_NAV_WIDTH inside the theme's own frame (a border or margin of the
        navigation, e.g. win311, amber, fallout): its rows keep the room their icons need in every theme."""
        margins = self.nav.contentsMargins()
        if self.compact_nav:
            self.nav.setFixedWidth(COMPACT_NAV_WIDTH + margins.left() + margins.right())
        else:
            # Wide enough for the longest title in the language chosen (German "Sandboxen & Sitzungen" was cut off),
            # at most NAV_MAX_WIDTH.
            needed = self.nav.sizeHintForColumn(0) + margins.left() + margins.right() + 2 * self.nav.frameWidth() \
                + self.nav.verticalScrollBar().sizeHint().width()
            self.nav.setFixedWidth(max(NAV_WIDTH, min(needed, NAV_MAX_WIDTH)))

    def nav_title(self, key):
        return tr(next(title for _, pages in SECTIONS for k, title in pages if k == key))

    def nav_tooltip(self, key):
        """The page's title (in the strip of icons), or its title and shortcut; below it what the page is for, in a
        sentence (its help text: it stays when the (?)s are off)."""
        index = self.keys.index(key)
        if self.compact_nav or index >= SHORTCUT_PAGES:
            title = self.nav_title(key)
        else:
            title = tr("{page} (Ctrl+{number})", page=self.nav_title(key), number=index + 1)
        about = help_view.summary(f"page.{key}") if f"page.{key}" in help_view.H.TIPS else ""
        lines = [title, *textwrap.wrap(about, 60)]
        for view, page in VIEW_OF.items():  # the page's other view (the Board, of Start): its key and what it is
            if page == key:
                number = self.keys.index(view) + 1
                name = start_link.view_title(view)
                lines.append(name if self.compact_nav or number > SHORTCUT_PAGES else
                             tr("{page} (Ctrl+{number})", page=name, number=number))
                if f"page.{view}" in help_view.H.TIPS:
                    lines += textwrap.wrap(help_view.summary(f"page.{view}"), 60)
        return "\n".join(lines)

    def nav_menu(self, position):
        menu = QMenu(self)
        compact = menu.addAction(tr("Only icons"), lambda: self.set_compact_nav(not self.nav_chosen_compact))
        compact.setCheckable(True)
        compact.setChecked(self.nav_chosen_compact)
        menu.addSeparator()
        menu.addAction(tr("Fold all sections"), lambda: self.fold_all(True))
        menu.addAction(tr("Unfold all sections"), lambda: self.fold_all(False))
        item = self.nav.itemAt(position)
        key = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if key in self.nav_rows and hasattr(guide_module(), "AREA_TOURS") and key in guide_module().AREA_TOURS:
            menu.addSeparator()
            menu.addAction(tr("Tour of this area"), lambda k=key: self.start_area_tour(k))
        widgets.exec_dropped(menu, self.nav.viewport().mapToGlobal(position))

    # -- panels (docks) --

    def make_docks(self):
        """The Board's parts, its inspector and findings, and the log, as panels of the page area: they can be floated
        (a floating one stays on every page), docked elsewhere and closed."""
        from . import logview
        self.log_panel = logview.LogPanel(self.state.get("log_level", logview.DEFAULT_LEVEL)
                                          if isinstance(self.state.get("log_level"), str) else logview.DEFAULT_LEVEL,
                                          detachable=True)
        self.log_panel.own_window.connect(self.open_log_window)
        self.log_panel.level.currentIndexChanged.connect(
            lambda _i: self.state.set("log_level", self.log_panel.chosen()))
        widgets = {"parts": self.board.parts_panel, "inspector": self.board.side, "findings": self.board.findings_panel,
                   "log": self.log_panel}
        self.docks, self.closed_docks = {}, set(CLOSED_AT_FIRST)
        for name, title, _, area in DOCKS:
            dock = PanelDock(tr(title), self.workspace)
            dock.setObjectName(f"dock-{name}")
            # Floating, a panel is a window of its own: it paints its whole area (never what lay on the screen there).
            dock.setAutoFillBackground(True)
            if name in widgets:
                dock.setWidget(widgets[name])
                tip = widgets[name].toolTip()  # escaped when it was set (safe_tooltip)
                dock.setToolTip(tip)  # its title explains it on hover (the parts: how to add)
            dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable
                             | QDockWidget.DockWidgetFeature.DockWidgetMovable
                             | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
            self.workspace.addDockWidget(area, dock)
            dock.closed_by_user.connect(lambda n=name: self.panel_closed(n))
            escape_closes(dock)  # floating: Esc closes it
            # Undocked by its button or a double click: centred over the window, sized to its content (a drag: where
            # it was dropped, unless partly off the screen; where the user put it before: kept).
            dock.placement = dock_fold.FloatPlacement(dock, self)
            dock.topLevelChanged.connect(lambda _floating: self.docks_changed())
            dock.topLevelChanged.connect(lambda floating, d=dock: floating and self.settle_floating(d))
            # a floated panel is a window of its own: its side buttons too (its QWindow is there once it is shown)
            dock.topLevelChanged.connect(lambda floating, d=dock: floating and QTimer.singleShot(
                0, lambda: alive(d) and self.side_buttons.watch(d.windowHandle())))
            dock.dockLocationChanged.connect(lambda _area: self.docks_changed())
            self.docks[name] = dock
        self.board.palette.setMinimumWidth(150)
        self.board.side.setMinimumWidth(240)
        # The inspector: folded to a strip at first; a click on a part unfolds it (or shows it, closed), Esc or a
        # click on the empty canvas fold it again while it is docked.
        self.inspector_fold = dock_fold.DockFold(self.docks["inspector"], self.workspace, folded=True)
        self.inspector_fold.changed.connect(lambda _folded: self.docks_changed())
        self.board.fold_request = self.fold_inspector
        # The log window: folded to its title bar at first (it counts the warnings and errors that came meanwhile);
        # unfolded, it takes about a fifth of the height.
        self.log_fold = dock_fold.DockFold(self.docks["log"], self.workspace, folded=True, height=180)
        self.log_fold.changed.connect(lambda _folded: (self.log_watch(), self.docks_changed()))
        self.log_panel.unread.connect(self.log_unread)
        self.workspace.resizeDocks([self.docks["parts"]], [170], Qt.Orientation.Horizontal)
        self.default_docks = self.workspace.saveState()

    def open_log_window(self):
        """The log in a window of its own (logview.LogWindow): no dialog blocks it (they are window modal)."""
        from . import logview
        window = getattr(self, "log_window", None)
        if window is None:
            window = self.log_window = logview.LogWindow(self.log_panel.chosen())
            window.panel.level.currentIndexChanged.connect(
                lambda _i: self.state.set("log_level", window.panel.chosen()))
        window.bring_up()
        return window

    def settle_floating(self, dock, tries=20):
        """A panel floated out of the window ends up a window the window manager manages. While it is dragged Qt
        makes it bypass the window manager (X11BypassWindowManagerHint); on spectrwm the drag's end could get lost
        and the panel stayed so - a frameless window over every workspace, not to be moved or resized, painting
        nothing ("Board: Eigenschaften" over a copy of the screen). Once no mouse button is held, the hint goes."""
        def check(left=tries):
            try:
                if not dock.isFloating():
                    return
                if QApplication.mouseButtons() != Qt.MouseButton.NoButton and left > 0:
                    QTimer.singleShot(250, lambda: check(left - 1))  # still dragged
                    return
                if dock.windowFlags() & Qt.WindowType.X11BypassWindowManagerHint:
                    dock.setWindowFlag(Qt.WindowType.X11BypassWindowManagerHint, False)
                    dock.show()
                    dock.raise_()
                placement = getattr(dock, "placement", None)
                if placement is not None:  # (a drop partly off the screen: brought back, centred)
                    placement.settled()
            except RuntimeError:  # gone meanwhile
                return
        QTimer.singleShot(250, check)

    def fold_inspector(self):
        """Esc or a click on the Board's empty canvas: its inspector folds if it is docked, shown and unfolded (never
        a floating one). True if it folded."""
        dock = self.docks["inspector"]
        if dock.isFloating() or not dock.isVisible() or self.inspector_fold.is_folded():
            return False
        self.inspector_fold.fold()
        return True

    def close_inspector(self):
        """OK or Cancel of the Board's properties: docked, they fold to their strip; floating, the panel closes (the
        next part selected opens it again where it was)."""
        dock = self.docks["inspector"]
        if not dock.isVisible():
            return
        if dock.isFloating():
            self.closed_docks.add("inspector")
            self.update_docks()
            self.save_docks()
        elif not self.inspector_fold.is_folded():
            self.inspector_fold.fold()

    def log_unread(self, count):
        """The log window's title names the warnings and errors that arrived while it was folded or hidden."""
        dock = self.docks["log"]
        title = tr("Log") if not count else tr("Log ({count} new)", count=count)
        dock.setWindowTitle(title)  # (the fold's title bar follows it)

    def log_watch(self):
        """Read while unfolded and shown: nothing counts as new then."""
        fold, dock = getattr(self, "log_fold", None), self.docks.get("log")
        if fold is not None and dock is not None:
            self.log_panel.set_watching(dock.isVisible() and not fold.is_folded())

    def put_away_docks(self, key):
        """Hide the docked (not floating) panels that are not of the page KEY, before it is shown."""
        for name, _, dock_page, _ in DOCKS:
            dock = self.docks[name]
            if dock_page is not None and dock_page != key and not dock.isFloating() and not dock.isHidden():
                dock.setVisible(False)

    def update_docks(self):
        page = self.current_page()
        for name, _, dock_page, _ in DOCKS:
            dock = self.docks[name]
            wanted = name not in self.closed_docks and (dock.isFloating() or dock_page is None or dock_page == page)
            if dock.isHidden() == wanted:
                dock.setVisible(wanted)
            if hasattr(self, "panel_actions"):
                self.panel_actions[name].setChecked(name not in self.closed_docks)
        self.board.score_button.setChecked("findings" not in self.closed_docks)
        self.log_watch()

    def panel_closed(self, name):
        page = dict((n, p) for n, _, p, _ in DOCKS)[name]
        if page is None or self.current_page() == page or self.docks[name].isFloating():
            self.closed_docks.add(name)
        self.update_docks()
        self.save_docks()

    def toggle_panel(self, name):
        """View > Panels: bring a closed panel back (on its page) or close it."""
        self.set_panel(name, self.panel_actions[name].isChecked())

    def set_panel(self, name, shown):
        """Show the panel NAME (on its page, unfolded) or close it. The log while a dialog blocks the window: in its
        own window (the panel could not be reached)."""
        page = dict((n, p) for n, _, p, _ in DOCKS)[name]
        if shown and name == "log" and QApplication.activeModalWidget() is not None:
            self.open_log_window()
            return
        if shown:
            self.closed_docks.discard(name)
            if name == "inspector":
                self.inspector_fold.unfold()
            if name == "log":
                self.log_fold.unfold()
            if page is not None and not self.docks[name].isFloating() and self.current_page() != page:
                self.show_page(page)
        else:
            self.closed_docks.add(name)
        self.update_docks()
        self.save_docks()

    def reopen_panel(self, name):
        """Show the panel NAME again where it was (floating or docked) if it was closed, unfold it if it was folded,
        and raise it; the keyboard focus stays where it is (the Board's canvas, when a part was selected there)."""
        if not hasattr(self, "docks") or name not in self.docks:
            return
        dock, focus = self.docks[name], QApplication.focusWidget()
        if name == "inspector" and (name in self.closed_docks or self.inspector_fold.is_folded()):
            self.inspector_opened = True  # (fit_inspector: opened now - centred when it floats)
        if name in self.closed_docks:
            self.closed_docks.discard(name)
            dock.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)  # a floating one: not activated
            try:
                self.update_docks()
            finally:
                dock.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
            self.save_docks()
            if focus is not None:  # also once the window system has activated a panel shown floating
                self.keep_focus(focus)
                if dock.isWindow() and dock.windowHandle() is not None:
                    KeepFocusOnActivation(dock.windowHandle(), focus, self.keep_focus)
        if name == "inspector":
            self.inspector_fold.unfold()
        if name == "log":
            self.log_fold.unfold()
        if dock.isVisible():
            dock.raise_()

    @staticmethod
    def keep_focus(widget):
        try:
            if QApplication.focusWidget() is not widget and widget.isVisible():
                widget.activateWindow()
                widget.setFocus(Qt.FocusReason.OtherFocusReason)
        except RuntimeError:  # gone meanwhile
            pass

    def docks_changed(self):
        self.update_docks()
        self.save_docks()

    def reset_docks(self):
        self.closed_docks.clear()
        self.closed_docks.update(CLOSED_AT_FIRST)
        for dock in self.docks.values():
            dock.setFloating(False)
        self.inspector_fold.folded = True  # (as at the first start)
        self.log_fold.folded = True
        self.workspace.restoreState(self.default_docks)
        self.inspector_fold.apply()
        self.log_fold.apply()
        self.update_docks()
        self.save_docks()

    def save_docks(self):
        if getattr(self, "restoring_docks", False):
            return
        fold = getattr(self, "inspector_fold", None)
        if fold is None:  # (still being made)
            return
        log = getattr(self, "log_fold", None)
        folded = (["inspector"] if fold.folded else []) + (["log"] if log is not None and log.folded else [])
        sizes = {"inspector": fold.sizes, **({"log": log.sizes} if log is not None else {})}
        self.state.set("docks", {"state": bytes(self.workspace.saveState().toBase64()).decode(),
                                 "closed": sorted(self.closed_docks), "known": sorted(self.docks),
                                 "folded": folded, "sizes": sizes})

    def restore_docks(self):
        """Where the panels were at the last start (QMainWindow.saveState, kept in the app's state file)."""
        saved = self.state.get("docks", {})
        state, closed = saved.get("state"), saved.get("closed")
        self.restoring_docks = True
        try:
            if isinstance(state, str) and len(state) < 65536:
                self.workspace.restoreState(QByteArray.fromBase64(state.encode()))
            # A panel restored floating is a window the window manager manages (settle_floating): one saved while
            # Qt's drag flag stuck came up on spectrwm unmanaged - over every workspace, not to be moved or resized,
            # painting nothing ("Board: Eigenschaften" over a copy of the screen).
            for dock in self.docks.values():
                if dock.isFloating():
                    self.settle_floating(dock)
            known = saved.get("known") if isinstance(saved.get("known"), list) else []
            known = [n for n in known if isinstance(n, str)]
            if isinstance(closed, list):
                self.closed_docks = {n for n in closed if isinstance(n, str) and n in self.docks} | \
                    (CLOSED_AT_FIRST - set(known))
            sizes = saved.get("sizes")
            for name, fold in (("inspector", self.inspector_fold), ("log", self.log_fold)):
                # (else folded, as at the first start; also the log window of a state from before it existed)
                if isinstance(saved.get("folded"), list) and name in known:
                    fold.folded = name in saved["folded"] and not self.docks[name].isFloating()
                if isinstance(sizes, dict) and isinstance(sizes.get(name), dict):
                    for key in ("width", "height"):
                        value = sizes[name].get(key)
                        if isinstance(value, int) and 80 <= value <= 4000:
                            fold.sizes[key] = value
                fold.apply()
        finally:
            self.restoring_docks = False
        self.update_docks()

    def settings_dialog(self, host="local", loaded=None):
        from .settings import SettingsDialog
        dialog = SettingsDialog(self.sai, self, **({} if host == "local" else {"host": host, "loaded": loaded}))
        dialog.changed.connect(self.apply_setting)
        dialog.intro_requested.connect(self.play_intro)
        return dialog

    def open_settings(self, policy=False, updates=False, take=False, tab=None, host=None):
        """TAKE: the Updates tab takes what is outdated once it read it (the question was asked: outdated_checked).
        TAB: the tab of this title shown (a greyed control that names a setting opens it: hosts_page). HOST: that
        host's defaults (read first, as the dialog's own host chooser reads them) instead of this machine's."""
        if host not in (None, "local"):
            from . import defaults_on_host
            # (read in the background; what it could not read is said in the dialog)
            background(defaults_on_host.load, self.sai, host, owner=self, timeout=90,
                       done=lambda loaded, error: self.show_settings(policy, updates, take, tab, host, loaded if
                                                                     error is None else ({}, None, str(error))))
            return
        self.show_settings(policy, updates, take, tab)

    def show_settings(self, policy=False, updates=False, take=False, tab=None, host=None, loaded=None):
        """open_settings, with the defaults of a host read (LOADED)."""
        dialog = self.settings_dialog(host or "local", loaded)
        for index in range(dialog.tabs.count() if tab else 0):
            if dialog.tabs.tabText(index).replace("&", "") == tab:
                dialog.tabs.setCurrentIndex(index)
        if policy:
            dialog.show_policy()
        if updates:
            dialog.show_updates()
        if take and getattr(getattr(dialog, "updates", None), "outdated", None) is not None:
            dialog.updates.outdated.take_when_read()
        dialog.exec()
        while getattr(dialog, "next_host", None):  # the defaults of another host chosen: the dialog anew, for it
            host, loaded, tab = dialog.next_host, dialog.next_loaded, dialog.tabs.currentIndex()
            widgets.drop_after_exec(dialog)
            dialog = self.settings_dialog(host, loaded)
            dialog.tabs.setCurrentIndex(tab)
            dialog.exec()
        widgets.drop_after_exec(dialog)  # (made anew each time)
        return dialog

    def apply_setting(self, key):
        """What can change at once does (theme: by the dialog; polling intervals and the (?)s here)."""
        if key == "help_buttons":
            help_view.set_shown(backend.setting("help_buttons"))
            return
        if key == "explanations":  # the info texts of every page and dialog, at once (the dialog did it already)
            widgets.set_explanations_shown(backend.setting("explanations"))
            return
        if key == "short_notices":
            short_notices.set_enabled(backend.setting("short_notices"))
            return
        if key == "usage_limits":  # what the lines and bars say (left or used): read again where they are shown
            connections, monitor = self.built("connections"), self.built("monitor")
            for page, feed in ((connections, None if connections is None else connections.limits),
                               (monitor, None if monitor is None else monitor.usage.feed)):
                if feed is not None:
                    feed.refresh(user=True) if page.isVisible() else feed.forget()  # (a page not shown reads when it is)
            return
        if key == "project_tab_pages":  # the strip on the page shown now, at once
            self.show_project_tabs(self.current_page())
            return
        if key == "button_texts":  # the icon buttons' texts beside their icons, at once
            button_icons.set_texts_shown(backend.setting("button_texts"))
            return
        if key == "policy_source" and self.built("board") is not None:  # the board judged by the other policy at once
            self.board.policy_source_changed()
            return
        if key == "board_grid" and self.built("board") is not None:  # its dots drawn again at the new spacing
            self.board.view.resetCachedContent()
            self.board.view.viewport().update()
        if key == "show_flags":  # the options (--…) beside the fields' names: the Board page's form, the board's
            labels.set_flags_shown(backend.setting("show_flags"))
            for form in self.findChildren(OptionsForm):
                form.show_flags()
            self.board.inspect_timer.start()  # its inspector is made again
            return
        if key == "sandboxes_interval" and self.safeguard_alerts.timer.isActive():
            self.safeguard_alerts.timer.setInterval(backend.setting(key))
        pages = {"approvals_interval": "approvals", "sandboxes_interval": "sandboxes",
                 "connections_interval": "connections"}
        page = self.built(pages.get(key, ""))  # (one made later reads the setting then)
        if page is not None and page.timer.isActive():
            page.timer.setInterval(backend.setting(key))

    def show_board(self, board, directory):
        """Open BOARD for the project DIRECTORY on the Board page (the wizard ends here)."""
        self.board.show_board(board, directory)
        self.show_page("board")
