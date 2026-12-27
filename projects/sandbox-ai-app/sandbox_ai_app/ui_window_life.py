"""The main window: the terminal windows, the busy indicators, the tray and the end of the app."""
from __future__ import annotations

import os
import shlex
import shutil
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMenu, QProgressBar, QSystemTrayIcon
from PySide6.QtGui import QCloseEvent
from PySide6.QtCore import QProcess, QTimer

from .widgets import AsyncCommand, ThreadCall, working
from .session_start import StartTab, TunnelEnd
from . import applog, backend, minimized, terminal, terminal_tools, theme, unlock_offer, widgets
from .files import printable
from .i18n import tr

from .ui_common import LOCAL
from .ui_sessions_data import running_session, started_agent
from .ui_shell import PAGES, SESSION_GRACE, TRAY_WAIT
from .ui_hooks import ask_first, background, late


class WindowLifeMixin:
    """The main window's terminal windows, busy indicators, tray and end."""

    # -- terminals --

    def in_terminal(self, argv, title, embedded=None, cwd=None, ended=None):
        """Run ARGV in a terminal: a tab of the app (EMBEDDED True, or None and the setting says so, QtWebEngine with
        xterm.js is there and Chromium's sandbox can start now: TerminalsPage.chromium_ready, checked in a thread),
        else a terminal window. True when it runs or will (the tab or, if Chromium's sandbox cannot start, the
        window follows the check), False when no terminal window could be started. ENDED(status): called with the
        command's exit status when it ends (in a window too: terminal_window)."""
        if embedded is None:
            embedded = self.sai.settings().get("terminal", "app") == "app"
        running = running_session(self, argv)
        if running is not None:
            # A start with the name of a session that runs already (the Start page's or the Board's name field): its
            # terminal, as Attach does (its open tab shown), not a start that ends with "is running; attach with".
            argv, title = self.sai.command("session", "attach", running.session), \
                tr("session {name}", name=printable(running.name))
            ended = None
            applog.log("INFO", "terminal", f"{printable(running.name)} runs already: its session is attached instead "
                                           "of a second start")
            self.statusBar().showMessage(tr("{name} runs already: its terminal is opened", name=printable(running.name)),
                                         8000)
        directory = cwd if cwd and os.path.isdir(cwd) else None
        approvals = vars(self).get("approvals")  # (made already; and a stand-in window of the tests has none)
        if approvals is not None:  # what it starts may ask (on any host): every host is asked for questions a while
            approvals.wake_hosts()
        applog.log("INFO", "terminal", f"{printable(title)}: runs in " + (
            "a tab of the app" if embedded and terminal.available()[0] else
            "a terminal window" + (f" (tabs of the app not available: {terminal.available()[1]})" if embedded
                                   else "")) + f": {applog.argv_text(argv, 1500)}")
        if embedded and terminal.available()[0]:
            def opened(view):
                if view is None:  # Chromium's sandbox cannot start now: a terminal window instead
                    applog.log("INFO", "terminal", f"{printable(title)}: Chromium's sandbox cannot start now - a "
                                                   "terminal window instead of a tab")
                    if ended is None:
                        self.terminal_window(argv, title, tab=False)
                    elif not self.terminal_window(argv, title, ended=ended, tab=False):
                        ended(-1)
                    return
                told = ended
                if isinstance(ended, (StartTab, TunnelEnd)):  # (TunnelEnd: handed on to its StartTab)
                    ended.view = view  # (a start: its page says in this tab why it did not run, start_ended)
                    if not hasattr(getattr(view, "bridge", view), "exited"):
                        told = None  # (no tab whose command's end is told: nothing is said then)
                if not isinstance(ended, (StartTab, TunnelEnd)) and list(argv[:1]) == ["ssh"] and \
                        hasattr(getattr(view, "bridge", view), "exited") and callable(getattr(view, "start_tail", None)):
                    # A command on a host (resume, attach, shell, login ...) that ended on an SSH failure with a fix
                    # from here: the fix is offered in place of ssh's raw words, then the same tab again (a start
                    # does it itself: session_start.start_fix) - live audit 2026-12-25, R1.
                    def fix_offered(status, view=view):
                        from . import ssh_offer
                        try:
                            tail = view.start_tail()
                        except RuntimeError:  # the tab is gone
                            tail = ""
                        ssh_offer.tab_ended(self, self.sai, argv, status, tail,
                                            lambda: self.in_terminal(argv, title, embedded, cwd, ended))
                    getattr(view, "bridge", view).exited.connect(fix_offered)
                if told is not None:
                    # From the tab's terminal bridge, which outlives a tab closed while its command runs until the
                    # command is gone: the tab's own signal went with the tab, and the end was never told (a start
                    # being prepared stayed so until the app was restarted).
                    getattr(view, "bridge", view).exited.connect(told)
                self.show_page("terminals")
                started = started_agent(argv)
                options = argv[:argv.index("--")] if "--" in argv else argv  # not the agent's own arguments
                if started and "--dry-run" not in options and "--session" not in options:
                    # Its terminal tab shows this sandbox: no second tab for its run when it shows up (sync_tabs). A
                    # session is not a one-off run (it gets its session tab): counted, it would swallow the tab of
                    # the next run of the same agent and project started elsewhere.
                    self.own_starts.append((started, os.path.realpath(directory or self.project or ""),
                                            time.monotonic()))
            self.terminals.open(argv, title, directory, done=opened)
            return True
        return self.terminal_window(argv, title) if ended is None else self.terminal_window(argv, title, ended=ended)

    def fresh_starts(self, host, within):
        """The starts of HOST (this machine: "local") as the Sessions page saw them at most WITHIN seconds ago
        ([backend.Instance]), or None when its look is older, failed or was never made: a start under a session's
        name asks the host itself then (session_start.py)."""
        page = self.built("sandboxes")
        if page is None or host == LOCAL:
            return None  # (this machine's own are asked for directly: a moment, and with what `list --json` says)
        seen = getattr(page, "remote_seen", {}).get(host)
        if seen is None or time.time() - seen > within or host in getattr(page, "remote_problems", {}):
            return None
        return list(getattr(page, "remote", {}).get(host) or [])

    def refresh_starts(self, host):
        """The Sessions page looks at HOST again now (a start there was stopped, or started)."""
        page = self.built("sandboxes")
        if page is None:
            return
        if host == LOCAL:
            page.refresh()
        else:
            page.refresh_remote([host])

    def terminal_window(self, argv, title, ended=None, tab=True):
        """ARGV in a terminal window of the desktop (SANDBOX_AI_TERMINAL, or one found); False if none starts.
        ENDED(status): called with ARGV's exit status, which the window's shell writes to a file of a private folder
        (looked for every second: the window's own process says nothing, a terminal may hand it to a server). No
        terminal emulator: a tab of the app when it has them (TAB: not when the tab itself could not be)."""
        if tab and self.sai.in_terminal(argv, title) is None and terminal.available()[0]:
            applog.log("INFO", "terminal", f"{printable(title)}: no terminal emulator found - a tab of the app instead")
            return self.in_terminal(argv, title, embedded=True, ended=ended)
        status_file = None
        if ended is not None:
            import tempfile
            status_file = Path(tempfile.mkdtemp(prefix="sandbox-ai-app-status.")) / "status"
            argv = ["sh", "-c", 'f=$1; shift; "$@"; s=$?; echo "$s" > "$f.part" && mv -f "$f.part" "$f"; exit "$s"',
                    "sh", str(status_file), *argv]
        command = self.sai.in_terminal(argv, title)
        if command is None:
            applog.log("WARNING", "terminal", f"{printable(title)}: not started - no terminal emulator found (set "
                                              "SANDBOX_AI_TERMINAL)")
            if terminal_tools.offer_webengine(self, tr("No terminal emulator found, and the app's own terminal tabs need "
                                                 "QtWebEngine, which is not installed.")):
                return False  # (installed from here: the app's own tabs, after its restart)
            # (the command line in the fixed-width font, open: what the human runs instead)
            widgets.warn(self, tr("No terminal"), tr("No terminal emulator found. Set SANDBOX_AI_TERMINAL, or run:"),
                         details=shlex.join(argv), details_shown=True)
            if terminal.MISSING and callable(getattr(self, "show_page", None)):
                self.show_page("terminals")  # (its Install QtWebEngine gives the app its own terminal tabs)
            return False
        started = QProcess.startDetached(command[0], command[1:])
        ok = started[0] if isinstance(started, tuple) else started
        applog.log("INFO" if ok else "WARNING", "terminal", f"{printable(title)}: terminal window "
                   f"{'started' if ok else 'did not start'}: {applog.argv_text(command, 1500)}")
        if not ok:
            widgets.warn(self, tr("Not started"), tr("The terminal window did not start. Its command:"),
                         details=shlex.join(command), details_shown=True)
        elif status_file is not None:
            self.await_status_file(status_file, ended)
        return ok

    STATUS_LIMIT = 6 * 3600  # seconds a command in a terminal window is waited for (then its end is not reported)

    def await_status_file(self, path, ended):
        """ENDED(status) once PATH holds the exit status (terminal_window); its folder is removed then."""
        timer, began = QTimer(self), time.monotonic()

        def look():
            try:
                said = path.read_text().strip()
            except OSError:
                if time.monotonic() - began < self.STATUS_LIMIT:
                    return
                said = None
            timer.stop()
            timer.deleteLater()
            shutil.rmtree(path.parent, ignore_errors=True)
            applog.log("INFO", "terminal", f"the command of a terminal window ended: exit status {said}"
                       if said is not None else
                       f"a terminal window's command was not seen to end within {self.STATUS_LIMIT} s")
            if said is not None:
                ended(int(said) if said.isdigit() else -1)
        timer.timeout.connect(look)
        timer.start(1000)

    def make_busy_indicator(self):
        """At the right of the status bar, while a page has work in the background (a command, a copy, an install): a
        busy bar and which pages ("Running: Kits & plugins…"), so a click that takes a while is seen to be working
        while the window stays usable; gone when nothing runs."""
        self.busy_bar = QProgressBar()
        self.busy_bar.setRange(0, 0)
        self.busy_bar.setMaximumWidth(90)
        self.busy_bar.setMaximumHeight(10)
        self.busy_bar.setTextVisible(False)
        self.busy_bar.setAccessibleName(tr("Running"))
        self.busy_label = widgets.plain_label(word_wrap=False, role="secondary")
        self.statusBar().addPermanentWidget(self.busy_label)
        self.statusBar().addPermanentWidget(self.busy_bar)
        self.version_label = self.make_version_label()
        self.statusBar().addPermanentWidget(self.version_label)
        widgets.activity().changed.connect(self.show_busy)
        self.show_busy()

    def make_minimized_indicator(self):
        """At the right of the status bar, while a long-running window (a copy or move, an export) is minimized
        (minimized.py): how many, whether one still runs; a click opens it again. Told when one ended meanwhile."""
        self.minimized_indicator = minimized.Indicator()
        self.statusBar().addPermanentWidget(self.minimized_indicator)
        minimized.windows().ended.connect(self.minimized_ended)

    def minimized_ended(self, title):
        self.statusBar().showMessage(tr("{title}: finished - open it from the indicator at the right", title=title),
                                     15000)

    def make_version_label(self):
        """Bottom right, always: the app's version, and sandbox-ai's where it differs (an app left running through an
        update of sandbox-ai: "App 0.1.97 · sandbox-ai 0.1.99"); where both run from on hover."""
        from . import __version__
        try:
            launcher = self.sai.version()
        except Exception as _exc:  # noqa: BLE001 - a launcher that does not load: the app's version alone
            applog.swallowed("ui", "MainWindow.make_version_label: a launcher that does not load: the app's ver…", _exc)
            launcher = None
        text = f"v{__version__}" if launcher in (None, __version__) else \
            tr("App {app} · sandbox-ai {sai}", app=__version__, sai=printable(launcher))
        label = widgets.plain_label(text, word_wrap=False, role="secondary")
        label.setObjectName("version_label")
        label.setAccessibleName(tr("Version"))
        label.setToolTip(widgets.safe_tooltip(tr("sandbox-ai-app {app} from {app_path}\n"
                                                 "sandbox-ai {version} from {path}", app=__version__,
                                                 app_path=printable(backend.PACKAGE_DIR),
                                                 version=printable(launcher or "?"),
                                                 path=printable(self.sai.directory))))
        return label

    def show_busy(self):
        if getattr(self, "stopping", False):  # "Stop and quit": says that, until the window closes
            return
        try:
            pages = self.running_work()
        except (AttributeError, RuntimeError):  # still being built, or closing
            return
        self.busy_label.setText(tr("Running: {pages}…", pages=", ".join(pages)) if pages else "")
        self.busy_label.setVisible(bool(pages))
        self.busy_bar.setVisible(bool(pages))

    def running_work(self):
        """The titles of the pages with work in the background that a human started (commands, copies, an answer
        being sent). Reads and polls are not work: never shown as running, never asked about when quitting."""
        found = [key for key, _ in PAGES if working(self.built(key))]  # its work=True calls and its Task's job
        if self.approvals.answering is not None:
            found.append("approvals")
        return [tr(title) for key, title in PAGES if key in found]

    def stop_work(self, timeout=None):
        """Cancel the copies (they stop at their next chunk and remove what they created), stop the
        sandbox-ai commands that run (their whole process groups), and wait up to TIMEOUT (QUIT_WAIT)
        seconds for the background work to end (reads are not waited for: shutdown() ends them); the work
        still running. Blocking: for SIGTERM and logout (nobody looks at the window); "Stop and quit" uses
        stop_work_and_quit()."""
        self.stopped = True
        if self.built("files") is not None:
            self.files.task.cancel()
        self.sai.stop_commands()  # on the GUI thread on purpose: quitting, bounded by one grace period
        return ThreadCall.wait_all(late("QUIT_WAIT") if timeout is None else timeout, work_only=True)

    def stop_work_and_quit(self):
        """"Stop and quit": what stop_work() does, in a thread - the window stays painted and says that it stops the
        work (up to a grace period and QUIT_WAIT seconds), takes no more input, and closes when that is done."""
        self.stopped = self.stopping = True
        if self.built("files") is not None:
            self.files.task.cancel()
        self.setEnabled(False)
        self.busy_label.setText(tr("Stopping the work that runs, then quitting…"))
        self.busy_label.setVisible(True)
        self.busy_bar.setVisible(True)

        def stop():
            self.sai.stop_commands()
            return ThreadCall.wait_all(late("QUIT_WAIT"), work_only=True)
        background(stop, owner=self, done=lambda *_: self.quit_now())

    def quit_now(self):
        """Close for good, without another question (everything was asked)."""
        self.quitting, self.leaving, self.close_seen = True, True, False
        self.close()
        if not self.close_seen:  # never shown (in the tray): no close event was sent
            self.closeEvent(QCloseEvent())

    def terminate(self):
        """SIGTERM (logout, systemctl stop): no question, the work is stopped (bounded), the app quits."""
        self.quitting = True
        self.keep_state_now()
        files_page = self.built("files")
        if files_page is not None and hasattr(files_page, "drop_changes"):
            # (Qt's quit stops at a window that stays open: an editor of changes not saved asked with nobody there to
            # answer, and the app went on running)
            files_page.drop_changes()
        from . import operator_window, project_editor
        project_editor.drop_changes()
        operator_window.shutdown_all()  # (the same for the operator windows' file managers; their layouts kept)
        self.stop_work()
        QApplication.quit()

    def make_tray(self):
        self.tray = QSystemTrayIcon(theme.app_icon(), self)  # (with a dot while a question waits)
        self.tray.setToolTip("sandbox-ai")
        self.tray.activated.connect(lambda *_: self.show_page("approvals"))
        self.tray.messageClicked.connect(lambda: self.show_page("approvals"))
        self.tray_menu = QMenu(self)
        self.tray_menu.addAction(tr("Show sandbox-ai"), lambda: self.show_page("approvals"))
        # Operator mode: a running sandbox's window of its own, from the tray (its entries read when it opens).
        self.tray_operator = QMenu(tr("Operator mode"), self.tray_menu)
        self.tray_operator.aboutToShow.connect(self.fill_tray_operator)
        self.tray_menu.addMenu(self.tray_operator)
        self.tray_menu.addAction(tr("Quit"), self.quit_app)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.show()
        self.show_tray_state()
        self.tray_attention = None  # (a new tray: its dot follows the count)
        self.show_question_count()  # the open questions in its tooltip

    def show_tray_state(self):
        """The System page's tray setting: off without a system tray (a System page made later shows it then)."""
        system = self.built("system")
        if system is None:
            return
        tray = getattr(self, "tray", None) is not None
        system.tray_box.setEnabled(tray)
        system.tray_box.setToolTip("" if tray else tr("There is no system tray here"))

    def start_hidden(self, seconds=TRAY_WAIT, interval=1000, available=QSystemTrayIcon.isSystemTrayAvailable):
        """A start at login (--hidden): stay in the tray. The panel may come up after the app, so without a
        tray yet, look again every INTERVAL ms; after SECONDS the window is shown instead (nobody would
        see the questions otherwise)."""
        widgets.release_background()  # (no first paint to wait for)
        if self.tray is not None:
            return
        deadline = time.monotonic() + seconds
        self.tray_timer = QTimer(self)

        def look():
            if available():
                self.tray_timer.stop()
                self.make_tray()
            elif time.monotonic() >= deadline:
                self.tray_timer.stop()
                self.show()
        self.tray_timer.timeout.connect(look)
        self.tray_timer.start(interval)

    def quit_app(self):
        """Quit from the tray menu: a real close (so Qt knows the window is gone), which closeEvent neither
        hides to the tray nor asks about twice."""
        self.leaving, self.close_seen = True, False
        accepted = self.close()
        if not self.close_seen:  # never shown (started in the tray): no close event was sent
            event = QCloseEvent()
            self.closeEvent(event)
            accepted = event.isAccepted()
        if not accepted:
            self.leaving = False
        return accepted

    def quit_for_another_start(self):
        """A newer start of the app (an update, another installation) asked this one to make way: the usual Quit, its
        questions and all (the Board's changes not applied are kept, as at every quit). True when the app quits (or
        stops its work to quit)."""
        applog.log("INFO", "quit", "a newer start of the app asked this one to quit (single_instance.py)")
        return bool(self.quit_app() or getattr(self, "stopping", False))

    def end_of_session(self, *_):
        """Logout: no questions and no hiding (an ignored close would cancel the logout); the work is
        stopped within QUIT_WAIT. If the session goes on after all (the logout was cancelled), the window
        behaves as before after SESSION_GRACE seconds."""
        self.quitting = True
        self.keep_state_now()
        if not self.stopped:
            self.stop_work()
        self.session_timer.start(SESSION_GRACE * 1000)

    def commit_edits(self):
        """What is being typed on the board (its inspector) taken now, before the state is written for good."""
        board = self.built("board")
        if board is not None:
            try:
                board.commit_edits()
            except Exception as exc:  # noqa: BLE001 - never stops the quitting
                applog.log("WARNING", "board", f"what was being typed could not be taken: {exc}")

    def keep_state_now(self):
        """The window's state (panels, tabs, the board's changes not applied) on the disk now, before the work is
        stopped: at a logout or SIGTERM the app may be killed before shutdown() writes it."""
        if getattr(self, "shut_down", False):
            return
        try:
            from . import operator_window
            self.commit_edits()
            self.save_docks()
            self.save_tabs()
            operator_window.save_all()  # (each operator window's layout)
            self.state.flush()
        except Exception as exc:  # noqa: BLE001 - never stops the quitting
            applog.log("WARNING", "state", f"not written before quitting: {exc}")

    def session_goes_on(self):
        if not self.finished:
            self.quitting, self.stopped = False, False

    def keep_in_tray(self):
        return self.tray is not None and bool(self.sai.settings().get("tray", True))

    def hide_to_tray(self):
        self.hide()
        if not self.sai.settings().get("tray_notice_shown"):
            self.notify("sandbox-ai", tr("sandbox-ai keeps answering in the system tray; quit it from the tray menu."),
                        level="info")
            self.sai.save_setting("tray_notice_shown", True)

    def questions_refused_without_window(self):
        """Without a tray, closing ends the answering: True if nothing runs or the human quits anyway. What runs: as the
        registry's files and /proc (live_runs: never Podman, so quitting never waits for it)."""
        try:
            runs = self.sai.live_runs()
        except Exception as _exc:  # noqa: BLE001 - nothing known to run
            applog.swallowed("ui", "MainWindow.questions_refused_without_window: nothing known to run", _exc)
            runs = {}
        if not runs:
            return True
        return ask_first(self, "app-quit", tr("Quit"),
                         tr("{count} sandbox(es) still run. Without this window nobody answers their questions: a "
                            "request that asks fails after {seconds} seconds (its question stays open for sandbox-ai "
                            "approvals and the web interface). Quit anyway?", count=len(runs),
                            seconds=self.sai.approval_seconds), tr("Quit"), reject=tr("Keep the window"))

    def finish(self, event):
        self.finished = True
        files_page = self.built("files")
        if files_page is not None and hasattr(files_page, "drop_changes"):
            files_page.drop_changes()  # (asked before: may_quit; closed by Qt's quit now without a second question)
        from . import project_editor
        project_editor.drop_changes()
        self.shutdown()
        event.accept()
        self.start_again()  # "Restart the app": the new one waits until this process has ended
        self.closed.emit()

    def shutdown(self):
        """Stop timers, commands and terminals; once (closing, app.aboutToQuit and tests may all call it)."""
        if getattr(self, "shut_down", False):
            return
        from . import operator_window
        self.commit_edits()
        self.save_docks()
        self.save_tabs()
        operator_window.shutdown_all()  # their layouts kept, their terminals closed: before the state is written
        terminals = self.built("terminals")
        if terminals is not None and hasattr(terminals, "save_tabs"):
            terminals.save_tabs()  # the terminals of running starts, reopened at the next start
        self.state.flush()
        board = self.built("board")
        if board is not None and hasattr(board, "end_bridge_waits"):
            board.end_bridge_waits()  # (kept by the write above: the next start waits on)
        if terminals is not None:
            terminals.store = None  # what ends with the app (its tabs) changes the kept list no more
        self.shut_down = True
        if widgets.LOG_WINDOW_OPENER == self.open_log_window:
            widgets.LOG_WINDOW_OPENER = None
        if unlock_offer.default_sai is self.sai:
            unlock_offer.default_sai = None
        from . import update_offer
        if update_offer.default_window is self:
            update_offer.default_window = None
        if widgets.EMERGENCY_ACTION is self.actions.get("emergency-cut"):
            widgets.EMERGENCY_ACTION = None
        if getattr(self, "log_window", None) is not None:
            self.log_window.close()
            self.log_window.deleteLater()
            self.log_window = None
        self.heartbeat_timer.stop()
        if getattr(self, "usage_indicator", None) is not None:
            self.usage_indicator.stop()
        if getattr(self, "heartbeat_on", False):  # the launchers notify again from now on
            self.sai.watcher_heartbeat(False)
            self.heartbeat_on = False
        widgets.release_background()  # (closed before its first paint: what was held runs, its result abandoned)
        ThreadCall.abandon_all()  # no result reaches a page after this
        # What still runs is reads and polls (the work was asked about and stopped before): ended without a grace
        # period, with what they started, so that no `sandbox-ai hosts run`, ssh or podman outlives the app.
        self.sai.stop_commands(grace=0, closing=True)  # (and one a thread begins after this ends at once)
        widgets.end_worker_processes()
        if self.idle_build:
            self.idle_build.stop()
            self.input_watch.stop()
        self.approvals.timer.stop()
        if self.built("connections") is not None:
            self.connections.timer.stop()
        self.sandboxes.timer.stop()
        self.sandboxes.remote_timer.stop()
        self.update_check.stop()
        self.update_timer.stop()
        if getattr(self, "notifier", None) is not None:
            self.notifier.close_all()  # the popups are windows of their own
        if self.built("images") is not None:
            self.images.list_command.stop()
            self.images.package_command.stop()
        AsyncCommand.end_stopped()  # the timers that would SIGKILL them do not fire any more
        if self.built("activity") is not None:
            self.activity.shutdown()
        if self.built("traffic") is not None:
            self.traffic.shutdown()
        if self.built("terminals") is not None:
            self.terminals.close_all()
        if self.tray is not None:
            self.tray.hide()
