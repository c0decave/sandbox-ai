"""The sandbox's own browser (--browser) in the app's window: a tab of the Terminals page, right beside the terminal tab
of its start - "Browser: NAME" with a browser icon -, its live view (vnc_view.BrowserPanel) inside.

One tab per start: asked for again (Sessions: the Browser button or its right click, a tab's menu), its
tab is shown. Its right click: Open in its own window (a window of the desktop, on the app's screen, raised; its
"Back into the tabs" puts it back beside its terminal), Focus in Sessions, Close tab, Close other tabs.
It follows its start as the terminal tabs do (the Sessions page's reads): when the start ends - its host lists it
stopped after the run it showed (said_ended), or CONFIRM_READS reads of its own host in a row do not list it running (a
failed read never counts; one such read asks its host once more at once) -, the tab (or its window) says so and closes
AUTO_CLOSE_MS later unless the start runs again meanwhile; a start that runs again with another run (a resumed
session) is connected to its new display. The browser tabs open when the app ends come back at its next start - only
those whose start still runs with a browser that shows a display; the others are left out and logged.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from . import applog, browser_forward, tor_view, vnc_view
from .files import printable
from .i18n import tr

SAVED = "browser-tabs"  # the app's state: [{"key", "name"}] of the browser tabs open when the app ended
SAVED_LIMIT = 20
LOCAL = "local"  # (backend.LOCAL: this machine)
AUTO_CLOSE_MS = 3000  # as a terminal tab of a session that ended (terminal.AUTO_CLOSE_MS)
# a start in these states keeps its browser's tab - an orphaned one too (its supervisor gone, its pod and browser on:
# its terminal's tab stays, ui_shell.ACTIVE_TAB_STATES; check s3, 2027-01-01: its browser's tab closed in 3 s)
ACTIVE = ("running", "paused", "starting", "orphaned")
# the reads of a start's own host in a row that do not list it running before its end is taken: one read alone closed
# the tab of a session that ran on (live checks 2027-01-01: a read while its run was written, a glitch of the host)
CONFIRM_READS = 2


def raise_window(window, near):
    """WINDOW shown, not minimised, on the screen of NEAR's window (centred there when it was not shown yet), inside
    it, raised and active - never left behind the app or on another screen."""
    from .widgets import fit_on_screen
    if window.isMinimized():
        window.setWindowState(window.windowState() & ~Qt.WindowState.WindowMinimized)
    if not window.isVisible():
        anchor = near.window() if near is not None else None
        screen = (anchor.screen() if anchor is not None else None) or window.screen()
        if screen is not None:
            area = screen.availableGeometry()
            window.move(area.center().x() - window.width() // 2, area.center().y() - window.height() // 2)
    window.show()
    fit_on_screen(window)
    window.raise_()
    window.activateWindow()


def title_of(name):
    return tr("Browser: {name}", name=printable(name))


class BrowserFrame(QWidget):
    """A browser tab opened in its own window: the panel is the whole window; closing the window closes the
    browser's view (Back into the tabs puts it back as a tab)."""

    def __init__(self, tabs, panel):
        super().__init__(None, Qt.WindowType.Window)
        from .widgets import close_controls
        self.tabs, self.panel, self.returning = tabs, panel, False
        self.setObjectName("browserWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(panel.title)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(panel)
        panel.set_in_window(True)
        panel.back.show()
        panel.show()
        self.resize(1080, 760)
        close_controls(self)  # an [x] at its top right, Esc closes it

    def changeEvent(self, event):  # noqa: N802 - maximised or full screen (its button, the window manager): said
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self.panel.refresh_maximise()

    def closeEvent(self, event):  # noqa: N802
        if not self.returning:
            applog.log("INFO", "browser", f"the browser of {printable(self.panel.name)}: its own window closed")
            self.panel.shutdown()
        self.tabs.frame_closed(self)
        super().closeEvent(event)


class BrowserTabs:
    """The browser tabs (and the windows they were opened in) of the Terminals page PAGE (terminal.TerminalsPage:
    its tabs, its store, its sessions_page and focus_start)."""

    def __init__(self, page):
        self.page, self.frames, self.restored = page, [], False
        self.pending = []  # the tabs kept from the app's last run whose host has not answered yet (restore_pending)

    # -- what is open --

    def in_tabs(self):
        tabs = self.page.tabs  # (a maximised one: its place holds its tab - vnc_view.MaximisedPlace)
        return [panel for panel in (vnc_view.panel_of(tabs.widget(i)) for i in range(tabs.count()))
                if panel is not None]

    def panels(self):
        return self.in_tabs() + [frame.panel for frame in self.frames]

    def find(self, key):
        return next((panel for panel in self.panels() if panel.instance_key == key), None)

    def frame_of(self, panel):
        return next((frame for frame in self.frames if frame.panel is panel), None)

    # -- opening --

    def terminal_index(self, key):
        """The index of the last terminal tab that shows the start KEY, or -1."""
        found = -1
        for index in range(self.page.tabs.count()):
            widget = self.page.tabs.widget(index)
            if vnc_view.panel_of(widget) is not None:
                continue
            try:
                instance = self.page.instance_of(widget)
            except (AttributeError, RuntimeError):
                instance = None
            if instance is not None and instance.key == key:
                found = index
        return found

    def open(self, instance, activate=True):
        """INSTANCE's browser (vnc_view.why_not said yes): its tab right after its terminal's tab (else at the end),
        shown (ACTIVATE); the tab or window it has already, shown. Returns its panel."""
        browser = vnc_view.browser_record(instance)
        name = str(getattr(instance, "name", "") or getattr(instance, "run", "") or "?")
        panel = self.find(instance.key)
        if panel is not None:
            panel.retarget(browser["vnc"])
            if activate:
                self.show(panel)
            applog.log("INFO", "browser", f"the browser of {printable(name)} is open already: its "
                                          f"{'window' if self.frame_of(panel) else 'tab'} is shown")
            return panel
        panel = vnc_view.BrowserPanel(title_of(name), browser["vnc"], browser.get("control") or "human",
                                      tor=vnc_view.tor_of(browser), kind=browser["kind"], name=name,
                                      where=browser.get("where"),
                                      forward=browser_forward.of(self.page.sai, instance, browser))  # (another host)
        panel.instance_key, panel.name = instance.key, name
        panel.tab_kind, panel.start_host = "browser", getattr(instance, "host", None)  # (its tab's icon: tab_icons)
        if panel.forward is not None:  # (its ends before the tab opened are not news: follow_remote)
            panel.ended_seen = ((vnc_view.remote_display(instance) or {}).get("ended") or {}).get("count", 0)
        panel.host_answers = lambda: self.host_answers(panel.start_host)  # (a dropped forward: tried while it does)
        panel.started_seen = started_of(instance)  # (an end its host says after it: said_ended)
        tor_view.bind_panel(panel, self.page.sai, instance)
        panel.back.clicked.connect(lambda _=False, p=panel: self.to_tabs(p))
        beside = self.terminal_index(instance.key)
        self.insert(panel, beside + 1 if beside >= 0 else self.page.tabs.count(), activate)
        applog.log("INFO", "browser", f"the browser of {printable(name)} opens in a tab of Terminals ("
                   + ("beside its terminal" if beside >= 0 else "no terminal tab of it: at the end")
                   + f"), its display {browser['vnc']} (control {browser.get('control')})")
        self.save()
        return panel

    def insert(self, panel, index, activate=True):
        tabs = self.page.tabs
        panel.set_in_window(False)
        panel.back.hide()
        index = tabs.insertTab(index, panel, panel.title)
        control = panel.control if panel.control in vnc_view.CONTROL_NOTES else "human"
        tabs.setTabToolTip(index, tr("The browser of {name} (its own container in the sandbox's pod). {control} Right "
                                     "click: Open in its own window, Reconnect, Other browser…, Stop its browser, "
                                     "Close tab", name=printable(panel.name), control=tr(vnc_view.CONTROL_NOTES[control])))
        self.page.mark_where(panel)  # (a globe, a server or a cloud behind it on another host; "On HOST: " first)
        if activate:
            tabs.setCurrentIndex(index)
            panel.view.setFocus()
        self.page.update_close_key()
        return index

    def show(self, panel):
        frame = self.frame_of(panel)
        if frame is not None:
            raise_window(frame, self.page)
            return
        self.page.tabs.setCurrentWidget(panel.place or panel)
        panel.view.setFocus()

    # -- moving and closing --

    def to_window(self, panel):
        """The tab of PANEL in a window of its own (on the app's screen, raised)."""
        panel.restore_view()  # (maximised in the app's window: back into its tab first)
        index = self.page.tabs.indexOf(panel)
        if index < 0:
            return None
        self.page.tabs.removeTab(index)
        frame = BrowserFrame(self, panel)
        self.frames.append(frame)
        raise_window(frame, self.page)
        applog.log("INFO", "browser", f"the browser of {printable(panel.name)}: opened in its own window")
        self.page.update_close_key()
        self.save()
        return frame

    def to_tabs(self, panel):
        """PANEL's window back into a tab beside its start's terminal."""
        frame = self.frame_of(panel)
        if frame is None:
            return None
        frame.returning = True
        frame.layout().removeWidget(panel)
        panel.setParent(None)
        frame.close()
        beside = self.terminal_index(panel.instance_key)
        index = self.insert(panel, beside + 1 if beside >= 0 else self.page.tabs.count())
        applog.log("INFO", "browser", f"the browser of {printable(panel.name)}: back in the tabs")
        self.save()
        return index

    def frame_closed(self, frame):
        if frame in self.frames:
            self.frames.remove(frame)
        if not frame.returning:
            self.save()

    def close(self, panel, why="closed"):
        """PANEL's tab (or window) closed: its connection ends."""
        frame = self.frame_of(panel)
        applog.log("INFO", "browser", f"the browser of {printable(panel.name)}: its "
                                      f"{'window' if frame else 'tab'} {why}")
        if frame is not None:
            frame.close()
            return
        panel.restore_view()  # (maximised: back into its tab, which closes now)
        index = self.page.tabs.indexOf(panel)
        panel.shutdown()
        if index >= 0:
            self.page.tabs.removeTab(index)
        panel.deleteLater()
        self.page.update_close_key()
        self.save()

    def actions(self, panel):
        """The context menu of a browser tab: [(text, enabled, why, callback) or None]."""
        known = self.focusable(panel)
        focus_why = None if known else tr("Not a session the app knows (yet): see Sessions")
        tabs = self.page.tabs
        sessions = self.page.sessions_page() if self.page.sessions_page is not None else None
        instance = (getattr(sessions, "instances", None) or {}).get(panel.instance_key) if sessions is not None \
            else None
        known_why = tr("Not a session the app knows (yet): see Sessions")
        return [(tr("Open in its own window"), True, None, lambda: self.to_window(panel)),
                (tr("Reconnect"), True, None, panel.reconnect),
                # (the one dialog of Sessions' Browser: which browser, who drives it - the one that runs is replaced)
                (tr("Other browser…"), instance is not None, None if instance is not None else known_why,
                 lambda: sessions.choose_browser(instance)),
                (tr("Stop its browser"), instance is not None, None if instance is not None else known_why,
                 lambda: sessions.stop_browser(instance)),
                (tr("Focus in Sessions"), known, focus_why, lambda: self.focus(panel)),
                None,
                (tr("Close tab"), True, None, lambda: self.close(panel)),
                (tr("Close other tabs"), tabs.count() > 1, None, lambda: self.page.close_others(panel))]

    def focusable(self, panel):
        page = self.page.sessions_page() if self.page.sessions_page is not None else None
        return page is not None and self.page.focus_start is not None and \
            panel.instance_key in (getattr(page, "instances", None) or {})

    def focus(self, panel):
        if self.focusable(panel):
            self.page.focus_start(panel.instance_key)

    # -- following the starts (the Sessions page's reads) --

    def sync(self, instances, trusted=True):
        """INSTANCES ({key: Instance} of this machine, as the Sessions page read them; TRUSTED: the read worked):
        a browser whose start ended says so and closes AUTO_CLOSE_MS later; one whose start runs again shows its
        new display. The first trusted read reopens the browser tabs kept from the app's last run. Each browser is
        judged by the read of its own start's host (judged_by): this machine's read lists this machine's starts only
        - a browser of another host's start was taken for ended by it and closed 3 s after it opened, without a word
        (the user's report 2026-12-21, again 2027-01-01)."""
        if not trusted:
            return
        if not self.restored:
            self.restored = True
            self.restore(instances)
        elif self.pending:
            self.restore_pending(instances)
        for panel in self.panels():
            found = self.judged_by(panel, instances)
            if found is None:  # (its host's read is not there, or failed: nothing is known of its start)
                continue
            key = panel.instance_key
            instance = self.same_start(panel, found)
            if panel.instance_key != key:
                self.save()  # (kept for the app's next start under the key its start has now)
            if instance is not None and instance.state in ACTIVE:
                panel.unlisted = []
                panel.started_seen = started_of(instance) or getattr(panel, "started_seen", None)
                renamed = bool(instance.name) and str(instance.name) != panel.name  # (sandbox-ai rename: its id stays)
                if panel.ended_at is not None or renamed:
                    panel.ended_at, panel.name = None, str(instance.name or panel.name)
                    panel.title = title_of(panel.name)
                    self.retitle(panel, panel.title)
                    panel.paused = False  # (its title anew: "(paused)" again below while it is)
                    self.save()
                browser = vnc_view.browser_record(instance)
                if browser is not None and browser.get("vnc"):
                    panel.retarget(browser["vnc"])
                self.follow_pause(panel, instance.state == "paused")
                panel.follow_remote(vnc_view.remote_display(instance))  # (another host's: its ends said there)
                continue
            if panel.ended_at is None and self.end_confirmed(panel, instances, instance):
                panel.ended_at = time.monotonic()
                self.retitle(panel, tr("{title} (ended)", title=title_of(panel.name)))
                # (said where it is seen, not in app.log alone: the tab goes by itself in a moment)
                panel.say(tr("Its session ended: its browser ended with it."), vnc_view.LINK_LOST)
                applog.log("INFO", "browser", f"the browser of {printable(panel.name)}: its start ended - its "
                           f"{'window' if self.frame_of(panel) else 'tab'} closes by itself in "
                           f"{AUTO_CLOSE_MS / 1000:g} s")
                QTimer.singleShot(AUTO_CLOSE_MS, lambda p=panel: self.close_ended(p))

    def follow_pause(self, panel, paused):
        """Its start PAUSED (its browser's container is paused with it: the display stands still and takes no key or
        click) or running again: said in the tab and its title, once - never "Connected" with its link green while
        it stands still (live on the Mac, 2027-01-01); resumed, the connection that stayed is said again."""
        if paused == bool(getattr(panel, "paused", False)):
            return
        panel.paused = paused
        applog.log("INFO", "browser", f"the browser of {printable(panel.name)}: its start is "
                                      f"{'paused' if paused else 'running again'}")
        if paused:
            self.retitle(panel, tr("{title} (paused)", title=panel.title))
            panel.say(tr("Its session is paused: its browser stands still until the session is resumed."),
                      vnc_view.LINK_WAIT)
            return
        self.retitle(panel, panel.title)
        image = panel.client.image
        if panel.client.ready:
            panel.say(tr("Connected: {width}×{height}", width=image.width(), height=image.height()), vnc_view.LINK_OK)
        else:
            panel.reconnect()  # (its connection did not outlast the pause: connected again at once)


    def end_confirmed(self, panel, instances, instance):
        """Whether PANEL's start has ended for certain: the read it is judged by now is the CONFIRM_READS-th read of its
        host in a row (each counted once: this machine's reads, the host's own answers) that does not list it running.
        The first such read asks its host once more at once - a read while its run was being written, a glitch of the
        host, closed a tab of a session that ran on (live checks 2027-01-01)."""
        host = getattr(panel, "start_host", None)
        if said_ended(panel, instance):
            applog.log("INFO", "browser", f"the browser of {printable(panel.name)}: {printable(host or LOCAL)} lists its "
                                          f"start {printable(instance.state)}, ended after its start")
            return True
        read = self.read_token(host, instances)
        seen = getattr(panel, "unlisted", None)
        if seen is None:
            seen = panel.unlisted = []
        if not any(read is earlier for earlier in seen):  # (the same read seen again - a read of another host: not
            seen.append(read)  # counted twice)
            del seen[:-CONFIRM_READS]
            if len(seen) < CONFIRM_READS:
                state = getattr(instance, "state", None) if instance is not None else None
                applog.log("INFO", "browser", f"the browser of {printable(panel.name)}: the read of "
                           f"{printable(host or LOCAL)} does not list its start running ("
                           + (f"listed {printable(state)}" if state else "not listed")
                           + ") - its host is read once more before its end is taken")
                self.read_again(host)
        return len(seen) >= CONFIRM_READS

    def read_token(self, host, instances):
        """What stands for the last read of HOST: this machine's read (INSTANCES, a new dict each read), another host's
        last answer (a new list each answer)."""
        if host in (None, LOCAL):
            return instances
        sessions = self.page.sessions_page() if self.page.sessions_page is not None else None
        return (getattr(sessions, "remote", None) or {}).get(host)

    def read_again(self, host):
        """HOST's starts read once more now (the Sessions page's own reads, in the background)."""
        sessions = self.page.sessions_page() if self.page.sessions_page is not None else None
        try:
            if host in (None, LOCAL):
                refresh = getattr(sessions, "refresh_soon", None)
                if callable(refresh):
                    refresh()
            else:
                refresh = getattr(sessions, "refresh_remote", None)
                if callable(refresh):
                    refresh([host])
        except RuntimeError:  # (the page is gone: the app ends)
            pass

    def host_answers(self, host):
        """Whether HOST answers the Sessions page's reads (this machine always; a host not read yet: as far as it is
        known, yes) - a dropped forward of its browser is made again only then (vnc_view.forward_retry)."""
        if host in (None, LOCAL):
            return True
        sessions = self.page.sessions_page() if self.page.sessions_page is not None else None
        return host not in (getattr(sessions, "remote_problems", None) or {})

    def judged_by(self, panel, instances):
        """The read PANEL's start is judged by ({key: Instance}), or None: this machine's (INSTANCES) for a start of
        this machine; for one on another host that host's own last answer (the Sessions page's remote reads) - none
        while it has not answered yet or its last read failed (a host out of reach has not ended its starts)."""
        return self.read_of(getattr(panel, "start_host", None), instances)

    def read_of(self, host, instances):
        """The last read of HOST's starts ({key: Instance}): INSTANCES for this machine; another host's own last answer,
        or None while it has not answered yet or its last read failed."""
        if host in (None, LOCAL):
            return instances
        sessions = self.page.sessions_page() if self.page.sessions_page is not None else None
        remote = getattr(sessions, "remote", None) or {}
        if host not in remote or host in (getattr(sessions, "remote_problems", None) or {}):
            return None
        return {instance.key: instance for instance in remote[host]}

    @staticmethod
    def same_start(panel, found):
        """PANEL's start in FOUND: by its key, else - a start listed by its run a moment before its session's row was
        read (run:RUN, then session:ID; host:H:RUN, then host:H:ID on another host) - by the display it shows (its
        browser's socket; another host's: the one its forward carries); its key follows then (its forward's too)."""
        instance = found.get(panel.instance_key)
        if instance is not None:
            return instance
        # (another host's: the panel's socket is its forward's here - the host's own path is the one it carries)
        shown = panel.forward.remote if panel.forward is not None else panel.path
        for key, other in found.items():
            browser = vnc_view.browser_record(other)
            if browser is not None and browser.get("vnc") and str(browser["vnc"]) == shown:
                applog.log("INFO", "browser", f"the browser of {printable(panel.name)}: its start is listed as {key} "
                                              f"now (was {panel.instance_key})")
                panel.instance_key = key
                if panel.forward is not None:
                    browser_forward.rekey(panel.forward, key)
                return other
        return None

    def close_ended(self, panel):
        try:
            if panel.ended_at is None or panel not in self.panels():
                return  # runs again, or closed meanwhile
        except RuntimeError:  # (gone)
            return
        self.close(panel, why="closed by itself (its start ended)")

    def retitle(self, panel, text):
        frame = self.frame_of(panel)
        if frame is not None:
            frame.setWindowTitle(text)
        index = self.page.tabs.indexOf(panel.place or panel)
        if index >= 0:
            self.page.tabs.setTabText(index, text)
        panel.refresh_frame()

    # -- kept for the app's next start --

    def save(self):
        store = getattr(self.page, "store", None)
        if store is None or not self.restored:  # (before the first read: what the last run kept is not lost)
            return
        entries = [{"key": panel.instance_key, "name": panel.name,
                    **({"host": panel.start_host} if getattr(panel, "start_host", None) not in (None, LOCAL) else {})}
                   for panel in self.panels() if isinstance(panel.instance_key, str) and panel.ended_at is None]
        keys = {entry["key"] for entry in entries}
        entries += [entry for entry in self.pending if entry["key"] not in keys]  # (their host has not answered yet)
        store.set(SAVED, entries[:SAVED_LIMIT])

    def restore(self, instances):
        """The browser tabs open when the app ended, again - each only if its start still runs with a browser that
        shows a display (vnc_view.why_not); the others are left out and logged. Each is judged by the read of its own
        start's host (read_of): one of another host waits for that host's answer (restore_pending) - this machine's
        read lists this machine's starts only, and took it for ended (live check 2027-01-01)."""
        store = getattr(self.page, "store", None)
        saved = store.get(SAVED, []) if store is not None else []
        self.pending = [entry for entry in saved if isinstance(entry, dict) and isinstance(entry.get("key"), str)
                        ][:SAVED_LIMIT] if isinstance(saved, list) else []
        if not self.pending:
            self.save()  # (a browser opened before the first read is kept now)
            return
        self.restore_pending(instances)

    def restore_pending(self, instances):
        """The kept tabs whose host has answered: reopened (in the background) while their start runs there with a
        browser, else left out, both logged; the others wait for their host's next read."""
        opened, skipped, waiting = [], [], []
        for entry in self.pending:
            found = self.read_of(host_of_entry(entry), instances)
            if found is None:
                waiting.append(entry)
                continue
            instance = found.get(entry["key"])
            why = vnc_view.why_not(instance) if instance is not None else tr("It does not run.")
            if why is None and instance.state in ("running", "orphaned"):  # (orphaned: its browser runs on)
                if self.find(instance.key) is None:
                    self.open(instance, activate=False)
                opened.append(printable(instance.name))
            else:
                skipped.append(f"{printable(str(entry.get('name') or entry['key']))} ({why or tr('It does not run.')})")
        self.pending = waiting
        if opened or skipped:
            applog.log("INFO", "browser", "browser tabs of the app's last run: reopened " + (", ".join(opened) or "none")
                       + (f"; not reopened: {'; '.join(skipped)}" if skipped else "")
                       + (f"; waiting for the read of {', '.join(sorted({host_of_entry(e) for e in waiting}))}"
                          if waiting else ""))
        self.save()


def stamp(value):
    """An ISO time of a listing ("2027-01-01T17:44:26Z") as a datetime, or None."""
    import datetime
    if not isinstance(value, str) or not value:
        return None
    try:
        found = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return found if found.tzinfo is not None else None


def started_of(instance):
    """When INSTANCE's run started, as its listing says ("started"), or None."""
    record = getattr(instance, "record", None) or {}
    return stamp(record.get("started") if isinstance(record, dict) else None) or stamp(getattr(instance, "started", None))


def said_ended(panel, instance):
    """Whether its host says explicitly that PANEL's start ended: listed stopped (or ended) with the time of its end
    ("ended": its exit record) after the start PANEL showed - never an end of a run before it (a stale exit record)."""
    if instance is None or instance.state not in ("stopped", "ended"):
        return False
    record = getattr(instance, "record", None) or {}
    ended = stamp(record.get("ended") if isinstance(record, dict) else None)
    started = getattr(panel, "started_seen", None)
    return ended is not None and started is not None and ended > started


def host_of_entry(entry):
    """The host of a kept tab's start: its "host", else the one its key names (backend.remote_key: host:HOST:ID - a
    tab kept by an app before the host was kept), else this machine."""
    host = entry.get("host")
    if isinstance(host, str) and host:
        return host
    key = entry.get("key") or ""
    if key.startswith("host:") and key.count(":") >= 2:
        return key.split(":", 2)[1] or LOCAL
    return LOCAL
