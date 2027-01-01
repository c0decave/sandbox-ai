"""The Sessions page: storage, inspect, checkpoints, export, browser, restart, rename, history, report, disk usage, stop."""
from __future__ import annotations

import contextlib
import functools
import os
import re
import time

from PySide6.QtWidgets import QInputDialog
from PySide6.QtCore import QTimer

from . import agents_live_view, applog, backend, row_work, state, stop_keep, why_view, widgets
from .host_choice import on_host
from .widgets import outcome, safe_tooltip, set_enabled, show_text
from .files import printable, printable_text
from .i18n import tr

from .ui_common import LOCAL
from .ui_sessions_data import (
    damaged_folders, damaged_lines, detail_lines, gc_lines, gc_pending_lines, history_details, history_time,
    remove_damaged, START_NAME, STATE_TITLES, STOP_ALL_STATES, STOP_WAIT, usage_lines,
)
from .ui_hooks import ask_first, background, inform, short_notice, warn

ORPHANS_TOLD = "orphans_told"  # the app's state: the orphaned runs told ("HOST KEY RUN"), so a restart tells none again
ORPHANS_TOLD_KEEP = 300
# Browser clicked while a session's browser comes up (its run not registered yet, right after its start or resume): its
# tab opens once a read has it; after this long without it, why not is said (browser_waited)
BROWSER_COMING_SECONDS = 90


def orphan_mark(host, instance):
    """The orphaned run of INSTANCE on HOST, as ORPHANS_TOLD keeps it: told once per run."""
    record = instance.record if isinstance(instance.record, dict) else {}
    run = (why_view.orphan_cause(record) or {}).get("run") or record.get("run") or instance.run or ""
    return f"{host} {instance.key} {run}"


class SessionToolsMixin:
    """The Sessions page's storage, inspect, export, browser, restart, rename, history, report, disk usage and stop."""

    def update_transfer_buttons(self, instance, why=None):
        """Copy to host… and Move to host…, Duplicate…, Export with state…: a session of this machine or of a host
        (a host's goes to another host or to this machine, relayed here; the others run where it is); Export…: a
        session of this machine or a host (export_why)."""
        given = why
        if why is None:
            state = getattr(instance, "state", None)
            remote = instance is not None and getattr(instance, "host", LOCAL) != LOCAL
            why = (self.no_start() if instance is None else
                   tr("Only for sessions: a run without a kept start has no configuration to start again elsewhere.")
                   if instance.kind != "session" or not (instance.session or remote) else
                   None if state in ("running", "paused", "stopped") else
                   tr("Not while the session is {state}.", state=tr(STATE_TITLES.get(state, state))))
        for key, button in self.transfer_buttons.items():
            if key not in ("export", "checkpoints", "memory", "files", "import"):
                set_enabled(button, why is None, why)
        if "import" in self.transfer_buttons:  # (no start to select: an archive of anywhere)
            set_enabled(self.transfer_buttons["import"], True)
        export_why = given if given is not None else self.export_why(instance)
        set_enabled(self.transfer_buttons["export"], export_why is None, export_why)
        ended = instance is not None and getattr(instance, "key", "").startswith("ended:")
        checkpoints_why = self.checkpoints_why(instance) if given is None or ended else given
        set_enabled(self.transfer_buttons["checkpoints"], checkpoints_why is None, checkpoints_why)
        inspect_why = self.inspect_why(instance) if given is None or ended else given
        for key in ("memory", "files"):
            set_enabled(self.transfer_buttons[key], inspect_why is None, inspect_why)
        storage_why = self.storage_why(instance) if given is None or ended else given
        set_enabled(self.transfer_buttons["storage"], storage_why is None, storage_why)

    def storage_why(self, instance):
        """Why Storage… cannot open for INSTANCE, else None: a kept start of an agent (a session, of this machine or a
        host) in any state but damaged."""
        if instance is None:
            return self.no_start()
        if instance.kind == "mcp" or getattr(instance, "mcp", None):
            return tr("Only for starts of agents: an MCP server's sandbox keeps no HOME.")
        if getattr(instance, "key", "").startswith("ended:") or instance.kind != "session":
            return tr("Only a kept start (a session) has a HOME to look at.")
        if getattr(instance, "state", None) == "damaged":
            return tr("Not while the session is {state}.", state=tr(STATE_TITLES.get("damaged", "damaged")))
        if getattr(instance, "host", LOCAL) != LOCAL and self.stale(instance) is not None:
            return self.unanswered(instance.host, tr("{host} does not answer.", host=printable(instance.host)))
        return None

    def open_storage(self, instance=None):
        """Storage…: the selected start's storage (storage_view.StorageDialog: gc --check --home NAME on its host)."""
        instance = instance or self.current()
        why = self.storage_why(instance)
        if why is not None:
            inform(self, tr("Storage"), why)
            return None
        host = getattr(instance, "host", LOCAL)
        name = instance.session if host == LOCAL and instance.session else instance.name
        self.log_asked("storage", instance)
        from .storage_view import open_dialog
        return open_dialog(self, self.sai, host, name, owner=self, applied=self.storage_applied)

    def optimize(self, host=None):
        """Optimize…: the storage check's plan on the host chosen above (All hosts: the selected start's host)."""
        host = host or self.clean_host()
        if host is None:
            inform(self, tr("Optimize"), tr("Choose a host above (or select a start of the host to clean up on)."),
                   modal=False)
            return None
        from .storage_view import open_dialog
        return open_dialog(self, self.sai, host, None, owner=self, applied=self.storage_applied)

    def storage_applied(self, host):
        """Something of the plan was applied on HOST: its starts read again (a packed HOME, the sizes)."""
        self.refresh_soon(again=True)
        if host != LOCAL:
            self.refresh_remote([host])

    def inspect_why(self, instance):
        """Why Memory… and Session files… cannot open for INSTANCE, else None: a start of an agent (of this machine or
        a host) that runs, is paused, or stopped with its HOME kept - as sandbox-ai session memory|files refuse."""
        if instance is None:
            return self.no_start()
        if instance.kind == "mcp" or getattr(instance, "mcp", None):
            return tr("Only for starts of agents: an MCP server's sandbox has no agent's memory or session files.")
        state = getattr(instance, "state", None)
        if getattr(instance, "key", "").startswith("ended:") or (state == "stopped" and instance.kind != "session"):
            return tr("It ended without keeping its HOME: there is nothing to read.")
        if state not in ("running", "paused", "orphaned", "stopped"):
            return tr("Not while the session is {state}.", state=tr(STATE_TITLES.get(state, state)))
        if not self.sai.session_inspect_supported(getattr(instance, "host", LOCAL)):
            return tr("This sandbox-ai cannot read a start's memory and session files yet ({command}): update it.",
                      command="sandbox-ai session memory")
        return None

    def open_inspect(self, kind, instance=None):
        """Memory… (KIND "memory") and Session files… ("files"): the selected start's agent memory or the agents' own
        session files, read only (session_inspect_dialog: sandbox-ai session memory|files on its host); Export…
        there writes the folder of a kept start of this machine."""
        instance = instance or self.current()
        why = self.inspect_why(instance)
        if why is not None:
            inform(self, tr("Agent memory") if kind == "memory" else tr("Session files"), why)
            return
        host = getattr(instance, "host", LOCAL)
        name = instance.session if host == LOCAL and instance.session else instance.name
        # (a host's kept start too: its archive is written there, at a place chosen on that host)
        exportable = instance.kind == "session" and (host != LOCAL or bool(instance.session))
        export_why = None if exportable else tr(
            "Only a kept start (a session) has a folder to export: a run without one keeps nothing.")
        self.log_asked("memory" if kind == "memory" else "session-files", instance)
        from .session_inspect_dialog import open_dialog
        open_dialog(self, self.sai, name, kind, host=host, exportable=exportable, export_why=export_why, owner=self)

    def checkpoints_why(self, instance):
        """Why Checkpoints… cannot open for INSTANCE, else None: a start of an agent (of this machine or a host, in any
        state but damaged - one that ended keeps its checkpoints too)."""
        if instance is None:
            return self.no_start()
        if instance.kind == "mcp" or getattr(instance, "mcp", None):
            return tr("Only for starts of agents: an MCP server's sandbox has no checkpoints.")
        if getattr(instance, "state", None) == "damaged":
            return tr("Not while the session is {state}.", state=tr(STATE_TITLES.get("damaged", "damaged")))
        if not self.sai.checkpoints_supported():
            return tr("This sandbox-ai has no checkpoints yet ({command}): update it.",
                      command="sandbox-ai checkpoint")
        return None

    def open_checkpoints(self, instance=None):
        """Checkpoints…: the selected start's workspace checkpoints (checkpoints_dialog.CheckpointsDialog: sandbox-ai
        checkpoint on its host)."""
        instance = instance or self.current()
        why = self.checkpoints_why(instance)
        if why is not None:
            inform(self, tr("Checkpoints"), why)
            return
        host = getattr(instance, "host", LOCAL)
        name = instance.session if host == LOCAL and instance.session else instance.name
        self.log_asked("checkpoints", instance)
        from .checkpoints_dialog import CheckpointsDialog
        dialog = CheckpointsDialog(self, self.sai, name, host=host,
                                   running=getattr(instance, "state", None) in ("running", "paused"), owner=self,
                                   state=getattr(instance, "state", None))
        dialog.exec()
        dialog.deleteLater()

    def export_why(self, instance):
        """Why Export… cannot write the bundle of INSTANCE now, else None: a session (of this machine or a host;
        running, paused or stopped)."""
        state = getattr(instance, "state", None)
        if instance is None:
            return self.no_start()
        if getattr(instance, "key", "").startswith("ended:"):
            return tr("It ended: History… shows what happened to it.")
        if instance.kind != "session" or not (instance.session or getattr(instance, "host", LOCAL) != LOCAL):
            return tr("Only for sessions: a run without a kept start has no configuration to export.")
        if state not in ("running", "paused", "stopped"):
            return tr("Not while the session is {state}.", state=tr(STATE_TITLES.get(state, state)))
        if not self.sai.board_bundle_supported():
            return tr("This sandbox-ai cannot export a session yet ({command}): update it.",
                      command="sandbox-ai board export")
        return None

    def export_session(self, instance=None):
        """Export…: the selected session (of this machine or a host) as one file written here
        (bundle_dialogs.ExportDialog: sandbox-ai board export --session NAME, with --host for a host's)."""
        instance = instance or self.current()
        why = self.export_why(instance)
        if why is not None:
            widgets.inform(self, tr("Sessions"), why)
            return
        host = getattr(instance, "host", LOCAL)
        name = instance.session if host == LOCAL and instance.session else instance.name
        self.log_asked("export", instance)
        from .bundle_dialogs import ExportDialog
        dialog = ExportDialog(self, self.sai, name, session=name, host=host, owner=self)
        dialog.exec()
        dialog.deleteLater()

    def update_browser_button(self, instance):
        """Browser: shows the browser of a running start of this machine that has one with a display (--browser,
        --browser-control human or both). It can be clicked for every start selected: when there is nothing to show,
        the click says why (a greyed-out entry of the right click did nothing, its reason only in a tooltip). Greyed
        out only for what has no browser at all: no start selected, an MCP server, a start without --browser."""
        from . import browser_start, vnc_view
        button = self.run_named["browser"]
        why = self.browser_why(instance) if instance is not None else self.no_start()
        # A running kept start without one (the user, 2026-11-27): a click offers to start it now.
        startable = browser_start.can_start(instance)
        restart = vnc_view.browser_record(instance) is None and browser_start.restartable(instance)
        has = instance is not None and (vnc_view.browser_record(instance) is not None or self.wants_browser(instance)
                                        or startable or restart)
        set_enabled(button, has, None if startable or restart else why)
        if startable:
            button.setToolTip(safe_tooltip(tr("It has no browser yet: a click offers to start it now.")))
        elif restart:
            button.setToolTip(safe_tooltip(tr("It has no browser: a click offers to restart it with one.")))
        elif has and why is not None:
            button.setToolTip(safe_tooltip(tr("Not now: {why}", why=why)))

    def wants_browser(self, instance):
        """Whether the kept start INSTANCE has the browser in its options (--browser): its run may have been started
        without it (the Board's part added later), or its browser still comes up (browser_coming). Of another host:
        its listing's "browser_preset" from its start (its options there; check s2 of 2027-01-01)."""
        if instance is None or instance.kind != "session":
            return False
        if getattr(instance, "host", LOCAL) != LOCAL:
            record = getattr(instance, "record", None) or {}
            preset = record.get("browser_preset") if isinstance(record, dict) else None
            return isinstance(preset, dict) and preset.get("from") == "start"
        ident = getattr(instance, "ident", instance.name)
        if hasattr(self.sai, "session_options"):  # (also a session the listing has not read yet: its own file)
            options = self.sai.session_options(ident)
        else:
            start = self.sai.session_start(ident) if hasattr(self.sai, "session_start") else None
            options = start[1] if start else []
        return any(option in ("--browser", "-bw") or option.startswith("--browser=") for option in options)

    def browser_why(self, instance):
        """Why INSTANCE's browser cannot be shown now (vnc_view.why_not, its display's socket refused, a session
        whose options have the browser but whose run was started without it), or None."""
        from . import vnc_view
        why = vnc_view.why_not(instance)
        if why is None:
            problem = vnc_view.display_problem(instance)
            if problem and problem != tr("it is not there (yet)"):
                return tr("Its browser's display cannot be opened: {path} is refused ({why}).",
                          path=vnc_view.browser_record(instance)["vnc"], why=problem)
            return None
        if vnc_view.browser_record(instance) is None and self.wants_browser(instance):
            if instance.state not in ("running", "paused"):
                return self.stopped_why(instance, tr("It does not run: its browser starts with it (Resume)."))
            from . import browser_start
            return browser_start.why_not_now(instance) or tr(
                "This session's options have the browser, but this run was started without it: Start its browser "
                "now starts it.")
        return why

    def browser_coming(self, instance):
        """INSTANCE is a running session whose options have the browser, listed without it because its run is not
        registered yet (right after its start or resume: this machine's or its host's listing has the session running
        before its run): its browser comes up. Check s2 of 2027-01-01: Browser then said "This start has no browser
        of its own (start it with --browser)"."""
        from . import vnc_view
        if instance is None or instance.kind != "session" or instance.state != "running" or \
                str(getattr(instance, "key", "")).startswith("ended:"):
            return False
        if vnc_view.browser_record(instance) is not None or not self.wants_browser(instance):
            return False
        if getattr(instance, "host", LOCAL) == LOCAL:
            return not getattr(instance, "run", None)
        record = getattr(instance, "record", None) or {}
        return isinstance(record, dict) and not record.get("run_dir")

    def wait_for_browser(self, instance):
        """Browser of a session whose browser comes up: said, and its tab opens once a read has it (browser_waited) -
        its host is read again now."""
        waits = self.__dict__.setdefault("browser_waits", {})
        name, host = printable(getattr(instance, "name", "") or "?"), getattr(instance, "host", LOCAL) or LOCAL
        waits[instance.key] = (time.monotonic() + BROWSER_COMING_SECONDS, name)
        applog.log("INFO", "browser", f"the browser of {name} is asked for while it comes up (its run is not "
                                      f"listed yet): it opens once it is there")
        self.status_message(tr("{name}: its browser is starting - it opens here once it is there.", name=name))
        with contextlib.suppress(RuntimeError, AttributeError):
            if host != LOCAL:
                self.refresh_remote([host])
            else:
                self.refresh_soon(again=True)
        widgets.single_shot(int(BROWSER_COMING_SECONDS * 1000) + 100, self, self.browser_waited)  # (none once the page is gone)
        return None

    def browser_waited(self):
        """After each read (and when a wait is over): a browser asked for while it came up opens once its start is
        listed with it; one that did not come (its start ended, its run came without it, the wait is over) is said."""
        from . import vnc_view
        waits = self.__dict__.get("browser_waits")
        if not waits:
            return
        now = time.monotonic()
        for key, (until, name) in list(waits.items()):
            instance = (getattr(self, "instances", None) or {}).get(key)
            if instance is not None and instance.state == "running" and vnc_view.browser_record(instance) is not None:
                del waits[key]
                applog.log("INFO", "browser", f"the browser of {name} is there now: it opens")
                self.open_browser(instance)
                continue
            if instance is not None and self.browser_coming(instance) and now < until:
                continue
            del waits[key]
            why = (self.browser_why(instance) if instance is not None and not self.browser_coming(instance) else None) \
                or (tr("It does not run.") if instance is None or instance.state != "running" else
                    tr("Its run is not listed with its browser after {seconds} s.", seconds=BROWSER_COMING_SECONDS))
            applog.log("WARNING", "browser", f"the browser of {name} did not come: {applog.redact(why)}")
            inform(self, tr("Browser"), tr("The browser of {name} did not come: {why}", name=name, why=why),
                   warning=True, modal=False)

    def open_browser(self, instance=None):
        """The live browser of INSTANCE (default: the selected start): a tab of Terminals beside its terminal
        (browser_opener), else a window of its own. When it cannot be shown, a dialog says why (and app.log); while
        its browser comes up (browser_coming) that is said and its tab opens once it is there."""
        from . import browser_start, vnc_view
        instance = instance or self.current()
        name = printable(getattr(instance, "name", "") or "?") if instance is not None else "-"
        if self.browser_coming(instance):
            return self.wait_for_browser(instance)
        if browser_start.can_start(instance):
            # Started without it: Start its browser now (asked: the default, or another), then its live view.
            return self.start_browser(instance)
        why = self.browser_why(instance)
        if why is not None and vnc_view.browser_record(instance) is None and browser_start.restartable(instance):
            applog.log("WARNING", "browser", f"the browser of {name} is not opened: {applog.redact(why)}")
            return browser_start.restart_offer(self, instance)  # (an older sandbox-ai runs it: Restart with it)
        if why is not None:
            applog.log("WARNING", "browser", f"the browser of {name} is not opened: {applog.redact(why)}")
            inform(self, tr("Browser"), why)
            return None
        applog.log("INFO", "browser", f"the browser of {name} is asked for")
        if self.browser_opener is not None:
            return self.browser_opener(instance)
        window = vnc_view.open_browser(instance)
        from . import tor_view
        tor_view.bind_panel(window, self.sai, instance)
        return window

    def restart_why(self, instance, kind, state, gone=None):
        """(enabled, why) of Restart for INSTANCE (KIND, STATE as the row shows it; GONE: why it cannot be acted on)."""
        why = gone or (self.no_start() if instance is None else tr("Only for kept starts (sessions).")
                       if kind != "session" else None if state in ("running", "paused") else
                       tr("It does not run: Resume starts it."))
        return why is None, why

    def restart_titled(self, instance):
        """Restart is Restart with it while the selected session runs on an older image than its name has now (its
        row: "newer image"): the same restart, which takes the newer one."""
        from . import restart_question
        text = tr("Restart with it") if restart_question.newer_image(instance) else tr("Restart")
        if self.restart_button.label != text:
            self.restart_button.setText(text)
            self.restart_button.setAccessibleName(text)

    def restart_start(self):
        """Restart: the selected running or paused session started again as it is (restart_question.restart_now)."""
        instance = self.current()
        if instance is None or instance.kind != "session" or instance.state not in ("running", "paused"):
            widgets.inform(self, tr("Restart"), tr("Select a running session first."))
            return False
        host, name = self.start_host(instance)
        if not backend.valid_run(name):
            warn(self, tr("Restart"), tr("Not a start's name: {ident}", ident=printable(name)[:60]))
            return False
        self.log_asked("restart", instance)
        from . import restart_question
        return restart_question.restart_now(self, self.sai, host, name)

    def restart_with(self, key=None):
        """Restart with…: what only a restart gives the selected running session (restart_question.COMPONENTS), the
        one restart question with why; on yes the restart in a terminal tab."""
        target = self.live_start()
        if not target:
            return False
        host, name, instance = target
        self.log_asked("restart with", instance)
        from . import restart_question
        return restart_question.restart_with(self, self.sai, host, name, key)

    def add_service(self, instance=None, spec=None, done=None):
        """Add a service…: `sandbox-ai service add` for the selected running session (service_live_view.py)."""
        from . import service_live_view
        return service_live_view.Services(self).add(instance or self.current(), spec, done)

    def remove_service(self, instance=None, name=None, done=None):
        """Remove a service…: one added while it runs, ended (sandbox-ai service remove)."""
        from . import service_live_view
        return service_live_view.Services(self).remove(instance or self.current(), name, done)

    # -- the browser of a start as a whole (a terminal tab's menu, a part's right click): open, reconnect, other, stop --

    def browser_running(self, instance):
        """INSTANCE is a running start that has a browser now."""
        from . import browser_start
        return browser_start.running(instance)

    def browser_entries(self, instance):
        """[(text, enabled, why, callback)] of what can be done with INSTANCE's browser: Open it (or Start it), Reconnect,
        Other browser…, Stop it - each greyed with why. One list for the right click of a terminal tab, of a part's
        row and of the Board's browser part."""
        from . import browser_start, vnc_view
        if instance is None:
            why = tr("Select a start first.")
            return [(text, False, why, None) for text in (tr("Open its browser"), tr("Reconnect"),
                                                          tr("Other browser…"), tr("Stop its browser"))]
        has = vnc_view.browser_record(instance) is not None
        startable = browser_start.can_start(instance)
        # (an older sandbox-ai runs it, which adds none while it runs: Open and Other browser… offer the restart with
        # it - open_browser's own; dead-end round R16: both were greyed, the one naming a Restart the menu lacks)
        restart = not has and browser_start.restartable(instance)
        # Open (or Start) it: as the Sessions page's Browser button - a click always answers, with the reason if need be.
        can_open = has or startable or restart or self.wants_browser(instance)
        # (a stopped session: resumed first by this page's own Resume, then its browser - R16)
        open_why = None if can_open else self.stopped_why(instance, tr(
            "This start has no browser of its own (start it with --browser)."))
        reconnect_why = vnc_view.why_not(instance)
        running = browser_start.running(instance)
        if running:
            other_why = None
        elif startable:
            other_why = None
        elif restart:
            from . import live_fixes
            other_why = live_fixes.with_fix(browser_start.why_not_now(instance), lambda widget, again=None: (
                lambda: browser_start.restart_offer(self, instance)))
        elif getattr(instance, "state", None) == "running":
            other_why = browser_start.why_not_now(instance)
        else:
            other_why = self.stopped_why(instance, tr("It does not run."))
        stop_why = None if running else tr("It has no browser now.") if getattr(instance, "state", None) == "running" \
            else tr("It does not run.")
        return [(tr("Open its browser") if has else tr("Start its browser…"), can_open, open_why,
                 lambda: self.open_browser(instance)),
                (tr("Reconnect"), reconnect_why is None, reconnect_why, lambda: self.reconnect_browser(instance)),
                (tr("Other browser…"), other_why is None, other_why, lambda: self.choose_browser(instance)),
                (tr("Stop its browser"), stop_why is None, stop_why, lambda: self.stop_browser(instance))]

    def browser_group(self, instance):
        """Browser ▸ (a terminal tab's right click): browser_entries."""
        return widgets.MenuGroup(tr("Browser"), self.browser_entries(instance))

    def choose_browser(self, instance=None):
        """Other browser…: the one dialog - which browser, who drives it - for a start that has none (it starts), or
        that has one (it is replaced); the live view follows."""
        instance = instance or self.current()
        if instance is None:
            inform(self, tr("Browser"), self.no_start())
            return None
        return self.start_browser(instance, choose=True)

    def stop_browser(self, instance=None):
        """Stop its browser (`sandbox-ai browser stop`), asked first; its tab closes."""
        from . import browser_start
        instance = instance or self.current()
        if instance is None or not self.browser_running(instance):
            inform(self, tr("Browser"), self.no_start() if instance is None else tr("It has no browser now."))
            return None
        return browser_start.Starter(self, instance, progress=self.status_message).stop()

    def reconnect_browser(self, instance=None):
        """Reconnect: its live view (opened first when it is not) connects to the browser's display again, from the first
        try, and says how it went."""
        from . import vnc_view
        instance = instance or self.current()
        panel = self.open_browser(instance) if instance is not None else None
        if isinstance(panel, vnc_view.BrowserPanel):
            panel.reconnect()
        return panel

    def start_browser(self, instance, kind=None, control=None, ask=True, progress=None, done=None, choose=False):
        """Start its browser now (browser_start.Starter: `sandbox-ai browser start` on its host), then its live view
        here (a host's: its display is a socket there - said). ASK: the question first (the default, Other browser…,
        Cancel); else KIND and CONTROL as given (None: the start's own, else Chromium for you)."""
        from . import browser_start, vnc_view

        def started(result):
            if result is not None and vnc_view.why_not(instance) is None:
                (self.browser_opener or vnc_view.open_browser)(instance)
            elif result is not None:
                self.status_message(printable_text(str(result.get("message") or ""))[:400])
            if done is not None:
                done(result)
        starter = browser_start.Starter(self, instance, done=started, progress=progress or self.status_message)
        if choose:  # (Other browser…: the dialog at once, whether or not the session predefines one)
            return starter.choose()
        return starter.offer(kind, control) if ask else starter.run(kind, control)

    def status_message(self, text):
        """TEXT in the window's status line for a while (the progress of a start of its browser)."""
        window = self.window()
        bar = getattr(window, "statusBar", None)
        if callable(bar):
            with contextlib.suppress(RuntimeError, AttributeError):
                bar().showMessage(str(text), 12000)

    def update_mcp_buttons(self, instance, why=None):
        """Add and Remove MCP server: a kept start (a session) that runs now - sandbox-ai mcp attach --live checks it
        against what the start keeps; paused, it is resumed first."""
        given = why is not None
        if why is None and instance is not None:
            state = tr(STATE_TITLES.get(instance.state, instance.state))
            why = (tr("An MCP server's sandbox: a server is attached to an agent's start.") if instance.kind == "mcp"
                   else tr("Only for kept starts (sessions): a run without one keeps nothing to check the server "
                           "against.") if instance.kind != "session" else
                   self.paused_why(instance, tr("It is paused: resume it first.")) if instance.state == "paused"
                   else None if instance.state == "running" else
                   self.stopped_why(instance, tr("Not while its state is {state}.", state=state)))
        paused = not given and instance is not None and instance.kind == "session" and instance.state == "paused"
        set_enabled(self.run_named["add-mcp"], why is None, why,
                    fix=self.start_fix(instance, self.run_named["add-mcp"], why) if paused else None)
        # Skills and plugins for a running kept start (kits attach), more agents and a team made of it (Agents ▸):
        # the same choice as an MCP server's.
        for key in ("add-kits", "remove-kits", "add-service", "remove-service", "restart-with"):
            set_enabled(self.run_named[key], why is None, why)
        # (Agents ▸ in its own words: its reason names no MCP server)
        agents_why = why if given else self.agents_why(instance, why)
        for key in (action[0] for action in agents_live_view.ACTIONS):
            set_enabled(self.run_named[key], agents_why is None, agents_why)
        # Swap agent…: a stopped kept start too (it starts with the new agent; a running one restarts).
        swap_why = agents_why
        if instance is not None and instance.kind == "session" and instance.state in ("stopped", "paused",
                                                                                       "orphaned") and not given:
            swap_why = None
        set_enabled(self.run_named["agents-swap"], swap_why is None, swap_why)
        # Remove: a stopped or paused kept start too (mcp detach without --live: out of its later starts).
        remove_why = why
        if instance is not None and instance.kind == "session" and instance.state not in ("damaged",):
            remove_why = None
        set_enabled(self.run_named["remove-mcp"], remove_why is None, remove_why)

    @staticmethod
    def agents_why(instance, why):
        """WHY (update_mcp_buttons' reason for INSTANCE, None: none) as Agents ▸ says it."""
        if why is None or instance is None:
            return why
        if instance.kind == "mcp":
            return tr("An MCP server's sandbox: agents are added only to an agent's start.")
        return tr("Only for kept starts (sessions).") if instance.kind != "session" else why

    def update_manage_buttons(self, instance, gone=None):
        """Rename… and History… follow the selected start; Clean up… acts on the host chosen above."""
        if instance is None:
            why = self.no_start()
        elif instance.kind in ("mcp", "unregistered"):
            why = tr("Only the starts of agents have a name to change.")
        elif not backend.valid_run(instance.name):
            why = tr("Not a start's name: {ident}", ident=printable(instance.name)[:60])
        else:
            why = None
        set_enabled(self.manage_buttons["rename"], (gone or why) is None, gone or why)
        history_why = self.no_start() if instance is None else None if backend.valid_run(instance.name) \
            and instance.kind != "unregistered" else tr("Not a start's name: {ident}",
                                                        ident=printable(instance.name)[:60])
        if history_why is None and gone and self.stale(instance) is not None:
            history_why = gone
        set_enabled(self.manage_buttons["history"], history_why is None, history_why)
        reason = self.why_reason(instance)
        set_enabled(self.manage_buttons["why"], reason is None, reason)
        self.update_report_button()
        host = self.clean_host(instance)
        stale_host = host not in (None, LOCAL) and host in self.remote_problems
        why = tr("Choose a host above (or select a start of the host to clean up on).") if host is None else \
            self.unanswered(host, tr("{host} does not answer.", host=printable(host))) if stale_host else None
        set_enabled(self.manage_buttons["usage"], why is None, why)
        why = why or self.clean_wait(host)
        set_enabled(self.manage_buttons["clean"], why is None, why)
        set_enabled(self.manage_buttons["optimize"], why is None, why)

    def clean_wait(self, host):
        """Why Clean up… and Optimize… wait on HOST: a command acts on one of its starts now (row_work) - they may
        remove what it changes. None: they need not."""
        doing = row_work.on_host(self, host) if host is not None else None
        return None if doing is None else tr("A start of this host is {doing} Clean up waits until that is done.",
                                             doing=doing)

    def clean_host(self, instance=None):
        """The host Clean up… acts on: the one chosen above, else (All hosts) the selected start's; None: neither."""
        chosen = self.host_filter.currentData()
        if chosen is not None:
            return chosen
        instance = instance if instance is not None else self.current()
        return getattr(instance, "host", LOCAL) if instance is not None else None

    def start_host(self, instance):
        """(host, name) as `sandbox-ai rename`, `list --history` take a start there."""
        host = getattr(instance, "host", LOCAL)
        name = instance.session if host == LOCAL and instance.session else instance.name
        return host, name

    def rename(self):
        instance = self.current()
        if instance is None or instance.kind in ("mcp", "unregistered"):
            return
        host, old = self.start_host(instance)
        title = tr("Rename {name} on {host}", name=printable(old), host=printable(host)) if host != LOCAL else \
            tr("Rename {name}", name=printable(old))
        new, ok = QInputDialog.getText(self, title, tr("New name (1-40 letters, digits, _ . -; its run id stays)"),
                                       text=old)
        new = (new or "").strip()
        if not ok or not new or new == old:
            applog.log("DEBUG", "sandboxes", f"rename of {printable(old)}: cancelled or unchanged")
            return
        self.log_asked("rename", instance, f"new name {printable(new)}")
        if not re.fullmatch(START_NAME, new) or not backend.valid_run(old):
            warn(self, title, tr("A name is 1-40 letters, digits, '_', '.' or '-', beginning with a letter or digit."))
            return

        def done(result, error):
            self.command_done(title, result, error, quiet_success=False)
            if host != LOCAL:
                self.refresh_remote([host])
        # (its row held, not the page: row_work)
        row_work.start(self, [instance], "rename", lambda: self.sai.host_run(host, "rename", old, new, timeout=60),
                       timeout=90, runner=background, done=done,
                       what=f"sandbox-ai rename {old} {new}" + (f" on {host}" if host != LOCAL else ""))

    def note_ends(self, host, instances):
        """Starts of HOST seen stopped that ran at the last look: told together a few seconds later (ends that came
        with the next looks join them), one notification for several."""
        notes = self.__dict__.setdefault("end_notices", why_view.EndNotices())
        for instance in instances:
            record = instance.record if isinstance(instance.record, dict) else {}
            if record.get("ended_by") == "start-failed" and self.started_in_a_tab(instance):
                continue  # (its tab of the Terminals page said why, as the start's own error: not a second time)
            notes.seen(host, self.start_host(instance)[1], record)
        if notes.pending and not getattr(self, "ends_due", False):
            self.ends_due = True
            QTimer.singleShot(why_view.TOGETHER * 1000 + 1000, self.tell_ends)

    def note_orphans(self, host, instances):
        """Starts of HOST seen orphaned now (their supervisor gone, their pod on): told once per run - kept in the
        app's state, so a restart of the app does not tell them again (ORPHANS_TOLD) - as one error notice: a
        start's own (why_view.orphan_notice: what ended its supervisor, when, what to do; Stop, Resume and its log at
        hand), or one for several seen together (why_view.orphans_notice); their terminal tabs are marked too."""
        told = self.orphans_told()
        new = []
        for instance in instances:
            mark = orphan_mark(host, instance)
            if mark not in told:
                told.append(mark)
                new.append(instance)
        if not new:
            return
        self.keep_orphans_told(told)
        if len(new) == 1:
            instance = new[0]
            notice = why_view.orphan_notice(host, self.start_host(instance)[1], instance.record)
            target = {"host": host, "name": notice["target"][1], "keys": [instance.key]}
        else:
            notice = why_view.orphans_notice(host, tr("this machine") if host == LOCAL else host, [
                (self.start_host(instance)[1], instance.record) for instance in new])
            own = [why_view.orphan_notice(host, self.start_host(instance)[1], instance.record) for instance in new]
            target = {"host": host, "name": None, "keys": [instance.key for instance in new],
                      "names": [one["target"][1] for one in own],  # (each tab marked with its own start's words)
                      "texts": {one["target"][1]: f"{one['title']}\n{one['text']}" for one in own}}
        applog.log("ERROR", "sandboxes", f"{notice['title']}: {notice['text']}")
        self.__dict__.setdefault("orphan_notices", []).append(target)
        self.orphan_notice.emit(notice["title"], notice["text"], target)

    def started_in_a_tab(self, instance):
        """INSTANCE has a tab of the Terminals page (the window's start_tab): a start that failed there said why."""
        has = getattr(self, "start_tab", None)
        host, name = self.start_host(instance)
        with contextlib.suppress(Exception):  # noqa: BLE001 - not known: told
            return bool(callable(has) and has(host, name))
        return False

    def orphans_told(self):
        """The orphaned runs told so far ("HOST KEY RUN", newest last), from the app's state."""
        told = self.__dict__.get("orphans_told_list")
        if told is None:
            kept = state.current().get(ORPHANS_TOLD, [], list) if state.current() is not None else []
            told = self.orphans_told_list = [mark for mark in kept if isinstance(mark, str)][-ORPHANS_TOLD_KEEP:]
        return told

    def keep_orphans_told(self, told):
        del told[:-ORPHANS_TOLD_KEEP]
        if state.current() is not None:
            state.current().set(ORPHANS_TOLD, list(told))

    def orphans_now(self, host, states):
        """What HOST's starts are now (STATES: key -> state, as listed): an orphan notice of starts none of which is
        orphaned any more (stopped, resumed) is taken away, and their tabs lose the mark."""
        notices = self.__dict__.setdefault("orphan_notices", [])
        for target in list(notices):
            if target["host"] != host or any(states.get(key, "orphaned") == "orphaned" for key in target["keys"]):
                continue
            notices.remove(target)
            toast = target.get("toast")
            with contextlib.suppress(RuntimeError, AttributeError):  # (closed by the human, or gone)
                if toast is not None:
                    toast.close()
            for name in target.get("names") or [target.get("name")]:
                if name and callable(target.get("unmark")):
                    target["unmark"](host, name)

    def orphan_action(self, action, key):
        """Stop, Resume or the supervisor log of the start KEY from its orphan notice: as its row's own (asked as
        there), the start as it is listed now; gone meanwhile: said."""
        instance = self.instances.get(key)
        if instance is None:
            short_notice(self, tr("Nothing done"), tr("It is no longer listed: nothing was done."), warning=True)
            return
        if action == "log":
            self.open_run_log(instance, "supervisor")
            return
        self.session(action, instance)

    def tell_ends(self):
        self.ends_due = False
        for notice in self.__dict__.setdefault("end_notices", why_view.EndNotices()).take():
            self.ended_notice.emit(notice["title"], notice["text"], notice["target"])

    def why_reason(self, instance):
        """Why Why… cannot say why INSTANCE ended, or None (a stopped or orphaned start of an agent)."""
        if instance is None:
            return self.no_start()
        if instance.kind in ("mcp", "unregistered") or not backend.valid_run(instance.name):
            return tr("Only an agent's start says why it ended.")
        if instance.state in ("running", "paused", "starting"):
            return tr("It runs: it has not ended.")
        return None

    def why(self, instance=None):
        """The full text of `sandbox-ai why NAME` of the selected start, from its host, in a window of its own."""
        instance = instance or self.current()
        if instance is None or self.why_reason(instance) is not None:
            return
        host, name = self.start_host(instance)
        why_view.show_why(self, self.sai, host, name, owner=self)

    def history(self):
        instance = self.current()
        if instance is None:
            return
        host, name = self.start_host(instance)
        if not backend.valid_run(name):
            return
        title = tr("History of {name} on {host}", name=printable(name), host=printable(host)) if host != LOCAL else \
            tr("History of {name}", name=printable(name))
        background(self.sai.start_history, name, host, owner=self, source=self.manage_buttons["history"], timeout=90,
                   done=lambda found, error: self.history_shown(title, name, found, error))

    def history_shown(self, title, name, found, error):
        self.update_buttons()
        if error is not None:
            warn(self, title, printable_text(error), modal=False)
            return
        lines = ["  ".join([history_time(entry.get("time")), printable(str(entry.get("event") or "?")),
                            printable(str(entry.get("run") or "-")), history_details(entry)]).rstrip()
                 for entry in found]
        show_text(self, title, "\n".join(lines) or tr("No history of {name}.", name=printable(name)), modal=False)

    # -- reports (sandbox-ai report) --

    @staticmethod
    def report_name(instance):
        """The name `sandbox-ai report` takes for INSTANCE: a start's name, an MCP server's run (mcp-NAME)."""
        if instance.kind == "mcp":
            if instance.run:
                return instance.run
            name = instance.mcp or instance.name
            return name if str(name).startswith("mcp-") else f"mcp-{name}"
        return instance.name

    def report_why(self, instance):
        """Why INSTANCE has no report here (None: it has; a start of another host too - made there)."""
        if getattr(instance, "host", LOCAL) != LOCAL and self.stale(instance) is not None:
            return self.unanswered(instance.host, tr("{host} does not answer.", host=printable(instance.host)))
        if instance.kind == "unregistered":
            return tr("It has not registered with sandbox-ai (yet).")
        if not backend.valid_run(self.report_name(instance)):
            return tr("Not a start's name: {ident}", ident=printable(instance.name)[:60])
        return None

    def report_targets(self):
        """([instance], why): the selected starts a report covers - one host's: this machine's when any is selected
        (the others are left out), else those of the one host selected; why none can."""
        starts = self.selected_starts() if self.several() else [i for i in [self.current()] if i is not None]
        able = [instance for instance in starts if self.report_why(instance) is None]
        hosts = list(dict.fromkeys(getattr(i, "host", LOCAL) for i in able))
        if len(hosts) > 1:
            if LOCAL not in hosts:
                return [], tr("The selected starts are on several hosts: a report is of one host's starts.")
            able = [i for i in able if getattr(i, "host", LOCAL) == LOCAL]
        why = None if able else self.report_why(starts[0]) if starts else self.no_start()
        return able, why

    def update_report_button(self):
        able, why = self.report_targets()
        if able and getattr(able[0], "host", LOCAL) == LOCAL and not self.sai.has_report():
            able, why = [], tr("This sandbox-ai writes no reports yet: update it (sandbox-ai update).")
        set_enabled(self.manage_buttons["report"], bool(able), why)

    def report(self):
        """Report… for the selected starts of this machine: one report of all of them, with their runs and parts."""
        able, why = self.report_targets()
        if not able:
            inform(self, tr("Report"), why or self.no_start(), modal=False)
            return None
        host = getattr(able[0], "host", LOCAL)
        names = list(dict.fromkeys(self.report_name(instance) for instance in able))
        label = names[0] if len(names) == 1 else tr("{count} starts", count=len(names))
        what = tr("A report of {names}: each with all its runs, running or stopped.", names=", ".join(
            printable(name) for name in names))
        from .reports import make_report
        return make_report(self, self.sai, label, what, names=names, owner=self,
                           source=[self.manage_buttons["report"]], host=host,
                           notice=lambda level, title, text: self.notice.emit(level, title, text))

    def host_title(self, host):
        """HOST by name, for a title or text said of another host (this machine's are whole texts of their own)."""
        return printable(host)

    def disk_usage(self):
        """`sandbox-ai gc --usage` on the host chosen above (All hosts: the selected start's host): what takes how much
        space there, then Clean up… (with or without the download caches) from there."""
        host = self.clean_host()
        if host is None:
            inform(self, tr("Disk usage"), tr("Choose a host above (or select a start of the host to clean up on)."),
                   modal=False)
            return
        title = tr("Disk usage on this machine") if host in (None, LOCAL) else \
            tr("Disk usage on {host}", host=self.host_title(host))
        background(self.sai.state_usage, host, owner=self, source=list(self.manage_buttons.values()), timeout=360,
                   done=lambda found, error: self.usage_shown(host, title, found, error))

    def usage_shown(self, host, title, found, error):
        self.update_buttons()
        if error is not None:
            warn(self, title, printable_text(error), modal=False)
            return
        choice = widgets.choose(self, title, on_host(host, "\n".join(usage_lines(found))),
                                [("clean", tr("Clean up…")), ("caches", tr("Clean up with the caches…")),
                                 ("detail", tr("HOMEs in depth…"))],
                                cancel=tr("Close"))
        if choice == "detail":
            self.homes_in_depth(host)
        elif choice is not None and self.clean_host() == host:
            self.clean_up(caches=choice == "caches")

    def homes_in_depth(self, host):
        """`sandbox-ai gc --usage --detail` on HOST: what in each kept HOME is big, by kind (download caches,
        toolchains, agent state, build output, the agent's work) - measured only."""
        title = tr("HOMEs in depth on this machine") if host in (None, LOCAL) else \
            tr("HOMEs in depth on {host}", host=self.host_title(host))
        background(self.sai.home_details, host, owner=self, source=list(self.manage_buttons.values()), timeout=360,
                   done=lambda found, error: self.details_shown(host, title, found, error))

    def details_shown(self, host, title, found, error):
        self.update_buttons()
        if error is not None:
            warn(self, title, printable_text(error), modal=False)
            return
        inform(self, title, on_host(host, "\n".join(detail_lines(found))), modal=False)

    def clean_up(self, caches=False):
        """`sandbox-ai gc` on the host chosen above (All hosts: the selected start's host): what would go is shown
        first (--dry-run), the host named in the question. CACHES: the download caches of the kept HOMEs too."""
        host = self.clean_host()
        if host is None:
            inform(self, tr("Clean up"), tr("Choose a host above (or select a start of the host to clean up on)."),
                   modal=False)
            return
        title = tr("Clean up on this machine") if host in (None, LOCAL) else \
            tr("Clean up on {host}", host=self.host_title(host))
        collect = functools.partial(self.sai.collect, caches=True) if caches else self.sai.collect
        background(collect, host, True, owner=self, source=list(self.manage_buttons.values()), timeout=150,
                   done=lambda found, error: self.clean_previewed(host, title, found, error, caches))

    def clean_previewed(self, host, title, found, error, caches=False):
        self.update_buttons()
        if error is not None:
            warn(self, title, printable_text(error), modal=False)
            return
        lines, pending = gc_lines(found), gc_pending_lines(found)
        if not lines:
            short_notice(self, title, "\n".join([tr("Nothing to remove."), *pending]))
            return
        text = on_host(host, tr("Remove these? Kept starts are deleted with their HOME; this cannot be undone.")) + \
            "\n\n" + "\n".join([*lines, *([""] + pending if pending else [])])
        if not ask_first(self, "gc", title, text, tr("Remove")):
            return

        def done(result, error_):
            if isinstance(error_, backend.GcChanged):
                warn(self, title, tr("Nothing was removed: what would go has changed since it was shown. Clean up… "
                                     "shows it again."), modal=False)
            elif error_ is not None:
                warn(self, title, printable_text(error_), modal=False)
            elif damaged_folders(found):
                self.remove_damaged(host, title, damaged_folders(found), gc_lines(result, damaged=False))
            else:
                lines = gc_lines(result)
                short_notice(self, title, tr("Removed:") + "\n" + "\n".join(lines) if lines else
                             tr("Nothing to remove."))
            self.refresh_soon(again=True)
            if host != LOCAL:
                self.refresh_remote([host])
        # The same --older-than as the list shown, and only if a dry run still lists exactly that (GcChanged).
        remove = functools.partial(self.sai.collect_as_shown, caches=True) if caches else self.sai.collect_as_shown
        background(remove, host, found, owner=self, source=list(self.manage_buttons.values()), work=True,
                   timeout=1830, done=done)

    def remove_damaged(self, host, title, folders, lines):
        """The damaged session FOLDERS the clean-up's question listed go too (asked there: clean_previewed), after
        `sandbox-ai gc` removed LINES: on this machine by the app (ui_sessions_data.remove_damaged), on HOST by
        sandbox-ai there (`sandbox-ai delete NAME --damaged --yes`, each by its name)."""
        if host in (None, LOCAL):
            def removed(result, error):
                gone, failed = result if error is None else ([], [(", ".join(folders), str(error))])
                said = [*lines, *damaged_lines(gone)]
                if failed:  # (what failed is the warning; what went is said as every removal is: a short notice)
                    if said:
                        short_notice(self, title, tr("Removed:") + "\n" + "\n".join(said))
                    warn(self, title, "\n".join(
                        tr("Not removed: {path}: {why}", path=printable(path), why=printable_text(why))
                        for path, why in failed), modal=False)
                else:
                    short_notice(self, title, tr("Removed:") + "\n" + "\n".join(said) if said else
                                 tr("Nothing to remove."))
                self.refresh_soon(again=True)
            background(remove_damaged, folders, owner=self, source=list(self.manage_buttons.values()), work=True,
                       timeout=600, done=removed)
            return
        def delete():  # (its thread) each by its name, as sandbox-ai there deletes a damaged start
            gone, failed = [], []
            for path in folders:
                name = os.path.basename(path)
                if not backend.valid_run(name):
                    failed.append((path, "not a start's name"))
                    continue
                status, out, err = self.sai.host_run(host, "delete", name, "--damaged", "--yes", timeout=300)
                if status == 0:
                    gone.append(path)
                else:
                    failed.append((path, (err or out).strip()[-600:] or f"exit status {status}"))
            return gone, failed

        def removed(result, error):
            gone, failed = result if error is None else ([], [(", ".join(folders), str(error))])
            said = [*lines, *damaged_lines(gone)]
            if failed:  # (an older sandbox-ai there: its words name the update, offered beside them)
                if said:  # (what went is said as every removal is: a short notice; the warning is what failed)
                    short_notice(self, title, tr("Removed:") + "\n" + "\n".join(said))
                warn(self, title, "\n".join(
                    tr("Not removed: {path}: {why}", path=printable(path), why=printable_text(why))
                    for path, why in failed), modal=False)
            else:
                short_notice(self, title, tr("Removed:") + "\n" + "\n".join(said) if said else
                             tr("Nothing to remove."))
            self.refresh_remote([host])
        background(delete, owner=self, source=list(self.manage_buttons.values()), work=True, timeout=1200,
                   done=removed)

    def stop_all_targets(self):
        """{host: [Instance]} of what Stop all… stops: the starts (not the MCP servers) that run, are paused or
        orphaned - on this machine and every host (All hosts), or on the host chosen above."""
        chosen = self.host_filter.currentData()
        found = {}
        local = [i for i in self.instances.values() if getattr(i, "host", LOCAL) == LOCAL]
        for host, starts in [(LOCAL, local), *self.remote.items()]:
            if chosen is not None and host != chosen:
                continue
            wanted = [i for i in starts if i.kind in ("session", "run") and i.state in STOP_ALL_STATES]
            if wanted:
                found[host] = wanted
        return found

    def stop_all(self, found=None, targets=None):
        """Stop all…: the list asked about first (start-stop; Cancel the default), then `sandbox-ai stop --all --yes`
        on this machine and `hosts run HOST -- stop --all --yes` on each host, in the background; the list is read
        again after it. What each got during its run that its project file lacks (FOUND, stop_keep.read_lists): read
        first, one list per start in the one question, saved before its host's stops. TARGETS: what ran when Stop all
        was chosen (the lists are theirs: a re-read of the list meanwhile changes neither the question nor them).
        True: asked (after the read, in the background); False: nothing runs that could be stopped (or Cancel)."""
        targets = self.stop_all_targets() if targets is None else targets
        if targets and found is None:
            stop_keep.with_lists(self, self.sai, [(host, i.name) for host, starts in targets.items() for i in starts
                                                  if i.state != "orphaned"],
                                 lambda lists: self.stop_all(lists, targets),
                                 runner=row_work.runner(self, [i for starts in targets.values() for i in starts],
                                                        run=background))
            return True
        self.log_asked("stop all", detail="; ".join(
            f"{'this machine' if host == LOCAL else printable(host)}: " + ", ".join(printable(i.name) for i in starts)
            for host, starts in targets.items()) or "nothing runs that could be stopped")
        if not targets:
            short_notice(self, tr("Stop all"), tr("Nothing runs that could be stopped."))
            return False
        lines = [f"{tr('this machine') if host == LOCAL else printable(host)}: "
                 + ", ".join(printable(i.name) for i in starts) for host, starts in targets.items()]
        count = sum(len(starts) for starts in targets.values())
        answer = ask_first(self, "start-stop", tr("Stop all"), tr(
            "Stop these {count} starts? Each ends as Stop ends it; what a session keeps stays.", count=count)
            + "\n\n" + "\n".join(lines), tr("Stop all"), keep=found)
        if not answer:
            return False
        hosts = list(targets)

        def one(host):
            try:
                for instance in targets[host]:  # what to save first (stop_keep): refused, that host stops nothing
                    stop_keep.save_first(self.sai, answer, found, (host, instance.name))
                return host, (self.sai.host_run(host, "stop", "--all", "--yes", timeout=900)
                              if host != LOCAL else self.sai.call("stop", "--all", "--yes", timeout=900))
            except Exception as exc:  # noqa: BLE001 - said with the others
                return host, (1, "", str(exc))

        def run():  # (each host's stop --all side by side, at most widgets.PARALLEL at once; said in their order)
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(widgets.PARALLEL, len(hosts))),
                                                       thread_name_prefix="sandbox-ai-app-stop-all") as pool:
                return list(pool.map(one, hosts))

        def done(results, error):
            if error is not None:
                warn(self, tr("Stop all"), printable_text(error), modal=False)
            else:
                applog.log("INFO" if all(r[0] == 0 for _host, r in results) else "WARNING", "sandboxes",
                           "stop all ended: " + ", ".join(
                               f"{'this machine' if host == LOCAL else printable(host)} exit status {r[0]}"
                               for host, r in results))
                said = [f"{tr('this machine') if host == LOCAL else printable(host)}: "
                        + printable_text(((out or "") + (err or "")).strip())[-1500:]
                        for host, (status, out, err) in results]
                failed = any(status != 0 for _, (status, _out, _err) in results)
                (warn if failed else inform)(self, tr("Stop all"), "\n\n".join(said), modal=False)
            stop_keep.said(self)
            self.refresh_soon(again=True)
            remote = [host for host in hosts if host != LOCAL]
            if remote:
                self.refresh_remote(remote)
        # (the rows it stops held, each saying so - not the page: a stopped session's Delete waits for nothing -,
        # and Stop all itself until it is done; each host's stop --all side by side: run)
        row_work.start(self, [i for starts in targets.values() for i in starts], "stop", run, timeout=1900,
                       runner=background, done=done, hold=[self.stop_all_button])
        return True

    def end_unregistered(self, instance, asked=False):
        """Stop a start that has not registered with sandbox-ai (still starting, or started by an older one): there
        is no name `sandbox-ai net stop` could take, so its launcher process is ended as its own terminal would
        (backend.end_launcher: SIGTERM - it stops its sandbox and cleans up), asked first. Before, Stop was greyed
        with "End it in its terminal." (dead-end audit r2 S4)."""
        pid = instance.pid
        self.log_asked("stop", instance, f"its launcher process {pid}")
        text = tr("Stop the start with process {pid}? It has not registered with sandbox-ai (yet), so its launcher "
                  "is ended as in its terminal: its agent ends; what it did not save is lost.", pid=pid)
        if not asked and not ask_first(self, "start-stop", tr("Stop"), text, tr("Stop")):
            return

        def ended(_result, error):
            if error is not None:
                warn(self, tr("Stop"), tr("Not stopped: {error}", error=printable_text(error)))
            self.refresh_soon()
        row_work.start(self, [instance], "stop", self.sai.end_launcher, pid, timeout=30, runner=background, done=ended,
                       what=f"ending the launcher process {pid} (a start that has not registered)")

    def stop(self, instance=None, asked=False, found=None):
        """Stop the selected start (several: each), or INSTANCE; asked first unless ASKED (the human chose Stop
        session in a question of its own already: a terminal tab's Close). FOUND: what it got during its run that its
        project file lacks (stop_keep.read_lists), read first in the background, then asked about in the Stop
        question (a tick per item) - also after ASKED - and saved before it stops."""
        if instance is None and self.several():
            self.bulk("stop")
            return
        instance = instance or self.current()
        if instance is None:
            return
        host = getattr(instance, "host", LOCAL)
        if instance.kind == "unregistered":
            self.end_unregistered(instance, asked)
            return
        if instance.kind != "mcp" and found is None:
            stop_keep.with_lists(self, self.sai, [(host, instance.name)],
                                 lambda lists: self.stop(instance, asked, lists),
                                 runner=row_work.runner(self, [instance], run=background))
            return
        self.log_asked("stop", instance, f"wait {self.stop_wait.value()} s" + (" (asked already)" if asked else ""))
        what = {"session": tr("session {name}", name=printable(instance.name)),
                "mcp": tr("MCP server {name}", name=printable(instance.name))}.get(instance.kind,
                                                                                  tr("run {name}", name=printable(instance.name)))
        text = tr("Stop {what}? Its agent ends; what it did not save is lost.", what=what)
        if instance.kind == "session":
            text = tr("Stop {what}? It ends; its HOME is kept and Resume starts it again.", what=what)
        elif instance.kind == "mcp":
            text = tr("Stop {what}? Agents that use it lose it until it is started again.", what=what)
        remote = host != "local"
        if remote:  # the host is named: the same name may run on this machine too
            text = tr("On {host}: {text}", host=printable(instance.host), text=text)
        # An MCP server is shared by every start that uses it (mcp-stop); any other start ends alone (start-stop),
        # with the list of what it got during its run (keep).
        if instance.kind == "mcp":
            if not asked and not ask_first(self, "mcp-stop", tr("Stop"), text, tr("Stop")):
                return
            answer = True
        else:
            answer = ask_first(self, "start-stop", tr("Stop"), text, tr("Stop"), detail={"asked": asked}, keep=found)
            if not answer:
                return
        key = (host, instance.name)

        def ended(result, error):
            self.command_done(tr("Stop"), result, error)
            stop_keep.said(self)
        wait = self.stop_wait.value()
        if remote:
            self.remote_action(instance, "stop", wait if instance.kind == "session" else None,
                               keep=(answer, found, key))
            return

        # The log names the stop's command itself (as before the lists), not only the inner function below.
        if instance.kind == "session":
            what = "sandbox-ai command: " + applog.argv_text(
                backend.stop_args(instance.name, wait) if wait != STOP_WAIT else ["session", "stop", instance.name])
        else:
            what = f"sandbox-ai {'stop_mcp' if instance.kind == 'mcp' else 'stop_run'} with " + applog.argv_text(
                [instance.mcp if instance.kind == "mcp" else instance.run])
        saving = stop_keep.to_save(answer, found, key)
        if saving:
            what += f" ({len(saving)} item(s) saved into its project file first: sandbox-ai keep)"

        def stopping():  # (its thread) what to save first, then the stop
            stop_keep.save_first(self.sai, answer, found, key)
            if instance.kind == "session" and wait != STOP_WAIT:  # sandbox-ai stop NAME --wait SECONDS
                return self.sai.call(*backend.stop_args(instance.name, wait), timeout=wait + 60)
            if instance.kind == "session":
                return self.sai.call("session", "stop", instance.name)
            if instance.kind == "mcp":
                return self.sai.stop_mcp(instance.mcp)
            return self.sai.stop_run(instance.run)
        # (its row held, not the page: another start's stop runs beside it - row_work)
        row_work.start(self, [instance], "stop", stopping, timeout=wait + 420, runner=background, done=ended, what=what)

    def command_done(self, title, result, error, quiet_success=True):
        status, out, err = outcome(result, error)
        if status != 0 or not quiet_success:
            # The outcome of a job in the background: shown without blocking (a question may wait meanwhile).
            (inform if status == 0 else warn)(self, title, (out + err).strip(), modal=False)
        self.refresh_soon(again=True)
