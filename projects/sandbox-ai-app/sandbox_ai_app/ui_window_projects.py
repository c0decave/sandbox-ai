"""The main window: the projects, their tabs, the shown start and the opening of the other windows."""
from __future__ import annotations

import os
import time
from pathlib import Path

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMenu
from PySide6.QtCore import Qt, QTimer

from . import backend, board_follow, canary_pause, dock_fold, live_fixes, short_notices, theme, widgets
from .state import choose_folder
from .widgets import find_row, safe_tooltip
from .host_choice import on_host
from .files import printable
from .i18n import tr

from .ui_common import alive, LOCAL, same_folder, STATE_WAIT
from .ui_sessions_data import attach_why_of, ENDED_STATES, KIND_TITLES, STATE_TITLES
from .ui_shell import (
    ACTIVE_TAB_STATES, instance_entry, menu_text, middle, OWN_START_WINDOW, parts_of_starts, project_entry,
    PROJECT_PAGES, PROJECT_SOURCES, STATE_COLORS, tab_entry,
)
from .ui_hooks import ask_first, background, inform, warn, late


OPERATOR_START_SECONDS = 300  # how long Operator mode waits for the project it started to run


class WindowProjectsMixin:
    """The main window's projects and their tabs, and the opening of the other windows."""

    # -- the current project and its tabs --

    def choose_project_folder(self):
        directory = choose_folder(self, tr("Project folder"), "project")
        return self.set_project(directory) if directory else False

    def new_project(self):
        """New project… of the Board (BoardPage.new_project): this machine's - the wizard; it ends on the board, whose
        folder then opens in a tab of its own (the board shown before is kept for its project) - or a host's."""
        self.show_page("board")
        return self.board.new_project(ask=False)

    def project_opened(self, directory):
        """The Board or the Board page opened, reviewed or wrote a project folder: its tab is the current one."""
        if not directory:
            return
        current = self.tabs.entry(self.tabs.currentIndex())
        if not same_folder(directory, self.project) or (current or {}).get("host"):  # (a host's tab shown: this one now)
            self.set_project(directory)
        else:
            self.show_project_state()
            self.launch.show_project_note()
            self.show_project_in("kits", self.project)  # (one made later shows it then)

    def remote_project_opened(self, host, folder):
        """The Board opened the folder of a project on HOST (new project there, Open project folder…): its tab (named
        like the others) is the current one."""
        if not host or not folder:
            return
        entry = project_entry(folder, host)
        current = self.tabs.entry(self.tabs.currentIndex())
        if current is not None and current["key"] == entry["key"]:
            return
        self.open_tab(entry)

    def set_project(self, path):
        """Open the project PATH in its tab (made the current tab; an open one is reused). False if PATH is not a
        folder."""
        path = os.path.realpath(os.path.expanduser(str(path)))
        if not os.path.isdir(path):
            warn(self, tr("Project"), tr("{path} is not a folder.", path=printable(path)))
            return False
        self.open_tab(project_entry(path))
        return True

    def apply_project(self, path):
        """Make PATH the current project: the Board page's workspace, the Board (the project's own, as it was
        left), Connections and Statistics (its logs), Files, Approvals and Sandboxes (its rows marked), Kits
        (what it uses). Kept for the next start."""
        if self.start_link is not None:
            self.start_link.flush()  # what was typed for the project shown until now is its start, not the next one's
        try:
            self.project = self.sai.remember_project(path)
        except (OSError, ValueError):  # a read-only or unreadable configuration: the project is used, not kept
            self.project = path
        for key in ("board", *PROJECT_PAGES, "connections"):  # those made yet; one made later shows it then
            self.show_project_in(key, path)
        self.show_project_state()
        self.setWindowTitle(" — ".join([printable(Path(path).name or path), f"sandbox-ai {self.sai.version()}"]))

    def open_tab(self, entry, activate=True):
        """The tab of ENTRY (a project, session or run; see project_entry, instance_entry), added after the
        current one when it is not open yet; made current with ACTIVATE. Its index."""
        index = self.tabs.find(entry["key"])
        if index < 0:
            index = self.tabs.add(entry, self.tabs.currentIndex() + 1 if activate and self.tabs.count() else None)
        if activate:
            if self.tabs.currentIndex() == index:
                self.tab_changed(index)
            else:
                self.tabs.setCurrentIndex(index)
        self.save_tabs()
        return index

    def tab_changed(self, index):
        entry = self.tabs.entry(index)
        if entry is None:
            return
        approvals = self.built("approvals")
        if approvals is not None and hasattr(approvals, "set_active_tab"):
            approvals.set_active_tab(entry)  # its Blocked and Allowed now follow the active tab
        path = entry.get("path")
        if entry.get("host"):  # a folder of another host: the Board shows it there, this machine's folders are not it
            self.show_host_project(entry["host"], path)
            self.save_tabs()
            return
        folder = backend.is_folder(path) if path else False
        if folder:
            self.show_tab_project(path)
            self.show_tab_board(entry)
        elif folder is None:  # the disk does not answer at once (a network file system): looked at in a thread
            key = entry["key"]
            background(os.path.isdir, path, timeout=STATE_WAIT,
                       done=lambda found, error: found and error is None and self.tab_folder_found(key, path))
        self.save_tabs()

    def show_tab_board(self, entry):
        """The tab of a session of a folder that other sessions work in shows that session's own board (a duplicate and its
        original each have one: board_active.show_own); any other tab of the folder the project's board, where a
        session's own one was shown (the project's tab, a session that runs: its active board)."""
        board = self.board
        active = getattr(board, "active", None)
        page = self.built("sandboxes")
        instance = page.instances.get(entry.get("key")) if page is not None and entry.get("kind") == "session" else None
        if instance is not None and board_follow.shares_folder(self, instance):
            board.show_own(instance)
        elif active is not None and active.get("own") and active.get("start") != f"session:{entry.get('id')}" \
                and same_folder(entry.get("path"), board.directory):
            board.show_saved_board()

    def show_host_project(self, host, folder):
        """The tab of HOST's project FOLDER was chosen: the Board shows it (the host chosen there, the folder opened)
        unless it shows it already."""
        board = self.board
        self.setWindowTitle(" — ".join([printable(folder.rstrip("/").rsplit("/", 1)[-1] or folder),
                                        printable(host), f"sandbox-ai {self.sai.version()}"]))
        if board.remote_project == (host, folder) and board.host() == host:
            return
        if board.host() != host and not board.host_choice.choose(host):
            warn(self, tr("Project"), tr("{host} is not among the hosts the Board starts on.", host=printable(host)))
            return
        board.open_remote_project(folder)

    def tab_folder_found(self, key, path):
        current = self.tabs.entry(self.tabs.currentIndex())
        if current is not None and current["key"] == key:
            self.show_tab_project(path)

    def show_tab_project(self, path):
        if self.start_link is not None:
            self.start_link.flush()
        if same_folder(path, self.project):
            self.board.activate(path)
        else:
            self.apply_project(os.path.realpath(path))

    def close_tab(self, index):
        """Close tab INDEX; when it is the last tab of its project and the project's board has unapplied
        changes, only after the human agrees to drop them. False if the tab stays."""
        entry = self.tabs.entry(index)
        if entry is None:
            return False
        path = entry.get("path")
        if entry.get("host"):  # a host's folder: no board of this machine is kept or dropped for it
            self.tabs.removeTab(index)
            self.save_tabs()
            return True

        def last_of_its_project():
            return bool(path) and not [i for i in range(self.tabs.count()) if i != index
                                       and same_folder((self.tabs.entry(i) or {}).get("path"), path)]
        last = last_of_its_project()
        if last and self.board.dirty_for(path):
            if not ask_first(self, "tab-close", tr("Close tab"), tr("The board of {path} has changes that are not "
                                                                    "applied. Close the tab and drop them?",
                                                                    path=printable(path)),
                             tr("Close and drop them"), reject=tr("Keep the tab")):
                return False
            # The question blocks no window: the tabs may have been closed, opened or moved meanwhile. The tab is
            # found again by its key (by its old index another tab was closed, or none and the board dropped all
            # the same).
            index = self.tabs.find(entry.get("key"))
            if index < 0:
                return False
            last = last_of_its_project()
        self.tabs.removeTab(index)
        if last:
            self.board.forget(path)
            if same_folder(self.board.directory, path) and self.board.dirty():
                self.board.open_project(path, quiet=True)  # its changes were dropped: as it is on disk
        self.save_tabs()
        return True

    def close_current_tab(self):
        if self.tabs.count():
            self.close_tab(self.tabs.currentIndex())

    def next_tab(self, step=1):
        if self.tabs.count():
            self.tabs.setCurrentIndex((self.tabs.currentIndex() + step) % self.tabs.count())

    def save_tabs(self):
        """The open tabs, their order and the current one, in the app's settings (restored at the next start)."""
        if getattr(self, "restoring_tabs", False) or getattr(self, "shut_down", False):
            return
        entries = [self.tabs.entry(i) for i in range(self.tabs.count())]
        current = self.tabs.entry(self.tabs.currentIndex())
        self.state.set("tabs", [{k: e[k] for k in ("kind", "path", "name", "id", "host") if e.get(k)}
                                for e in entries])
        self.state.set("tab_current", current["key"] if current else None)

    def restore_tabs(self):
        """The tabs of the last start (projects whose folder is gone are left out), else the last project."""
        saved = self.state.get("tabs", [])
        entries = [entry for entry in (tab_entry(value) for value in saved) if entry is not None]
        if not entries and self.sai.current_project():
            entries = [project_entry(self.sai.current_project())]
        self.restoring_tabs = True
        try:
            for entry in entries:
                if self.tabs.find(entry["key"]) < 0:
                    if entry["kind"] in ("session", "run"):
                        entry["restored"] = True  # (sync_tabs: ended meanwhile, it goes at once)
                    self.tabs.add(entry)
        finally:
            self.restoring_tabs = False
        if not self.tabs.count():
            return
        self.sync_tabs(self.sandboxes.instances, open_new=False)
        target = max(0, self.tabs.find(self.state.get("tab_current", "")))
        if self.tabs.currentIndex() != target:
            self.tabs.setCurrentIndex(target)
        else:
            self.tab_changed(target)

    def sync_tabs(self, instances, open_new=True):
        """Session and sandbox tabs show their state; a session or sandbox that started since the last look opens a
        tab (setting auto_tabs). One that ran and ended normally loses its tab AUTO_CLOSE_MS later (a tab of an ended
        start makes no sense); one whose run failed (its exit status not 0) keeps it, marked as failed, until the
        human closes it; a tab kept from the last start of the app whose start has ended meanwhile goes at once.
        Before the Sessions page's first read (in the background) nothing is known: no tab counts as stopped yet."""
        loaded = getattr(self.sandboxes, "loaded", True)
        # (a read that failed lists nothing: no tab is taken for ended then - it would be closed under the human)
        trusted = loaded and not getattr(self.sandboxes, "problems", None)
        gone = []
        for index in range(self.tabs.count()):
            entry = self.tabs.entry(index)
            if entry and entry["kind"] in ("session", "run"):
                before = dict(entry)
                instance = instances.get(entry["key"])
                if instance is not None:
                    entry.update(instance_entry(instance))
                elif loaded:
                    entry["state"] = "stopped"
                if entry.get("state") in ACTIVE_TAB_STATES:
                    entry["seen_active"], entry["restored"] = True, False
                    entry.pop("closing", None)
                elif trusted and entry.get("state") in ("stopped", "ended"):
                    status = (getattr(instance, "record", None) or {}).get("status") if instance is not None else None
                    if isinstance(status, int) and not isinstance(status, bool) and status != 0:
                        entry["state"] = "failed"
                    elif entry.get("restored"):
                        gone.append(entry["key"])
                    elif entry.get("seen_active") and not entry.get("closing"):
                        entry["closing"] = True
                        QTimer.singleShot(late("AUTO_CLOSE_MS"), lambda key=entry["key"]: self.close_ended_tab(key))
                if entry != before:  # (each tab's text set again laid out the whole row: seconds per look for
                    self.tabs.set_entry(index, entry)  # hundreds of tabs)
        terminals = self.built("terminals")
        if terminals is not None and hasattr(terminals, "browsers"):  # the browser tabs follow their starts too
            terminals.browsers.sync(instances, trusted)
        for key in gone:  # (kept from the last start, ended meanwhile: never restored)
            index = self.tabs.find(key)
            if index >= 0:
                self.tabs.removeTab(index)
        if gone:
            self.save_tabs()
        if not loaded:
            return
        running = {key for key, i in instances.items() if i.kind in ("session", "run") and i.state == "running"}
        seen = getattr(self, "seen_running", set())
        if open_new and seen is not None and backend.setting("auto_tabs"):  # (None: the first read, what ran already)
            # One tab per start: what belongs to another start (a member of a team below its lead, a helper, an MCP
            # server - start_tree.owners) opens none; Open terminal or the Sessions page reach it.
            owned = parts_of_starts(instances.values()) if running - seen else set()
            for key in sorted(running - seen):
                if key in owned:
                    continue
                if self.tabs.find(key) < 0 and not self.own_start(instances[key]):
                    self.open_tab(instance_entry(instances[key]), activate=False)
        self.seen_running = running

    def close_ended_tab(self, key):
        """The tab of KEY, whose start ended normally AUTO_CLOSE_MS ago, closed - unless it runs again, failed or was
        closed meanwhile. The focus stays where the human has it."""
        try:
            index = self.tabs.find(key)
        except RuntimeError:  # the window is gone
            return
        entry = self.tabs.entry(index) if index >= 0 else None
        if entry is None or not entry.get("closing") or entry.get("state") not in ("stopped", "ended"):
            return
        instance = self.sandboxes.instances.get(key)
        if instance is not None and instance.state in ACTIVE_TAB_STATES:  # runs again (resumed meanwhile)
            return
        focus = QApplication.focusWidget()
        self.close_tab(index)
        try:
            if focus is not None and focus.isVisible() and QApplication.focusWidget() is not focus:
                focus.setFocus()
        except RuntimeError:
            pass

    def own_start(self, instance):
        """Whether INSTANCE is a one-off run the app started in its own terminal tab (the same agent and project,
        within OWN_START_WINDOW seconds): that tab shows it, a second one would be the same sandbox. Each start
        accounts for one run."""
        now = time.monotonic()
        self.own_starts = [s for s in self.own_starts if now - s[2] < OWN_START_WINDOW]
        if instance.kind != "run":
            return False
        project = os.path.realpath(instance.project) if instance.project else ""
        for index, (agent, folder, _) in enumerate(self.own_starts):
            if agent == instance.agent and (not folder or not project or folder == project):
                del self.own_starts[index]
                return True
        return False

    def tab_actions(self, index):
        """[(key, text, enabled, function)] of the context menu of tab INDEX."""
        entry = self.tabs.entry(index)
        if entry is None:
            return []
        found = []
        instance = self.sandboxes.instances.get(entry["key"])
        state = instance.state if instance else entry.get("state")
        if entry["kind"] == "session":
            for action, text, ok in (("attach-app", tr("Attach in the app"), state == "running"),
                                     ("shell", tr("Shell"), state == "running"),
                                     ("pause", tr("Pause"), state == "running"),
                                     ("resume", tr("Resume"), state in ("paused", "stopped"))):
                found.append((action, text, ok and instance is not None,
                              lambda a=action: self.sandboxes.session(a, self.sandboxes.instances.get(entry["key"]))))
        from . import browser_start
        if entry["kind"] in ("session", "run") and instance is not None and \
                (instance.record or {}).get("browser"):  # --browser: its live view (when not, the click says why)
            found.append(("browser", tr("Browser"), True,
                          lambda: self.sandboxes.open_browser(self.sandboxes.instances.get(entry["key"]))))
        elif browser_start.can_start(instance):  # started without it: started now (asked first), then shown
            found.append(("browser", tr("Start its browser now"), True,
                          lambda: self.sandboxes.open_browser(self.sandboxes.instances.get(entry["key"]))))
        if entry["kind"] in ("session", "run"):
            stoppable = state in ("running", "paused") and instance is not None and (
                entry["kind"] == "session" or self.sandboxes.stoppable)
            found.append(("stop", tr("Stop…"), stoppable,
                          lambda: self.sandboxes.stop(self.sandboxes.instances.get(entry["key"]))))
            record = instance.record if instance is not None and isinstance(instance.record, dict) else {}
            found.append(("files", tr("File manager"), bool(record.get("workspace") or getattr(instance, "project", "")),
                          lambda: self.show_files_for(self.sandboxes.instances.get(entry["key"]))))
            from . import project_editor
            project_why = project_editor.why_not(instance)
            found.append(("project-file", tr("Edit project file (.sandbox-ai.json)…"), project_why is None,
                          lambda: self.open_project_editor(self.sandboxes.instances.get(entry["key"]))))
            found.append(("show", tr("Show in Sessions"), True, lambda: self.show_instance(entry["key"])))
        found.append(("supply-chain", tr("Supply chain…"), bool(entry.get("path")),
                      lambda: self.show_supply_chain(entry["key"])))
        found.append(("close", tr("Close tab"), True, lambda: self.close_tab(self.tabs.find(entry["key"]))))
        found.append(("close-others", tr("Close other tabs"), self.tabs.count() > 1,
                      lambda: self.close_other_tabs(entry["key"])))
        return found

    def tab_menu(self, position):
        index = self.tabs.tabAt(position)
        actions = self.tab_actions(index)
        extra = self.strip_actions()
        if not actions and not extra:
            return
        menu = QMenu(self)
        for key, text, enabled, function in [*actions, *([("separator", "", False, None)] if actions else []), *extra]:
            if key == "separator":
                menu.addSeparator()
                continue
            if key in ("show", "close"):
                menu.addSeparator()
            action = menu.addAction(text)
            action.setEnabled(enabled)
            action.triggered.connect(lambda _=False, f=function: f())
        widgets.exec_dropped(menu, self.tabs.mapToGlobal(position))

    def close_other_tabs(self, key):
        # By key: closing one may ask first (a board's unapplied changes), and the tabs may change meanwhile.
        others = [entry["key"] for entry in map(self.tabs.entry, range(self.tabs.count()))
                  if entry and entry["key"] != key]
        for other in reversed(others):
            index = self.tabs.find(other)
            if index >= 0:
                self.close_tab(index)

    def run_menu_for(self, parent, instance):
        """The "While it runs" submenu of a terminal tab: the Sessions page's run actions (its buttons, as they are
        enabled for INSTANCE, with their reasons) for INSTANCE's row, chosen there first (not shown: the page stays
        where it is). None when the page does not list the start."""
        sandboxes = self.sandboxes
        if not self.select_quietly(instance.key):
            return None
        menu = QMenu(tr("While it runs"), parent)
        menu.setToolTipsVisible(True)

        def add(into, button):
            text = getattr(button, "label", "") or button.accessibleName()  # (its full text: "Allow…")
            action = QAction(text, into)
            action.setEnabled(button.isEnabled())
            tip = button.toolTip()  # (the button's own, made with safe_tooltip: taken as it is)
            action.setToolTip(tip)
            action.triggered.connect(lambda _=False, b=button, key=instance.key:
                                     self.select_quietly(key) and b.click())
            into.addAction(action)
        for entry in sandboxes.run_menu_entries():  # (Add… and Remove… as submenus, as on the page)
            if isinstance(entry, widgets.MenuGroup):
                sub = QMenu(entry.title, menu)
                sub.setToolTipsVisible(True)
                for button in entry.entries:
                    add(sub, button)
                menu.addMenu(sub)
            else:
                add(menu, entry)
        return menu

    def mode_menu_for(self, parent, instance):
        """The "Security mode" submenu of a terminal tab: the Sessions page's (SandboxesPage.mode_menu) for the tab's
        session, as the page lists it now (its mode ticked). None when the page does not list the start."""
        listed = (getattr(self.sandboxes, "instances", None) or {}).get(getattr(instance, "key", None))
        return self.sandboxes.mode_menu(parent, listed) if listed is not None else None

    def pentest_entry_for(self, instance):
        """The "Pentest Mode" entry of a terminal tab: the Sessions page's (SandboxesPage.pentest_entry) for the tab's
        session as the page lists it now. None when the page does not list the start."""
        listed = (getattr(self.sandboxes, "instances", None) or {}).get(getattr(instance, "key", None))
        return self.sandboxes.pentest_entry(listed) if listed is not None else None

    def select_quietly(self, key):
        """The start KEY's row selected on the Sessions page without showing the page (its host and Ended as
        show_instance sets them); its buttons follow the row. False when it is not listed."""
        page = self.sandboxes
        instance = page.instances.get(key)
        host = getattr(instance, "host", None)
        if host is not None and page.host_filter.currentData() not in (None, host):
            page.show_host(host)
        row = find_row(page.table, key)
        if row < 0 and instance is not None and instance.state in ENDED_STATES and not page.show_ended.isChecked():
            page.show_ended.setChecked(True)
            row = find_row(page.table, key)
        if row < 0:
            return False
        page.table.selectRow(row)
        page.update_buttons()
        return True

    def add_folder_to(self, instance):
        """A terminal tab's Add folder…: a folder (this machine's, its host's, another machine's over sshfs) for the
        running session INSTANCE - the Sessions page's Add workspace… for it."""
        target = self.sandboxes.target_of(instance)
        if target is None:
            inform(self, tr("Add folder"), tr("Only while the session runs."))
            return False
        self.sandboxes.add_workspace_for(*target)
        return True

    def add_workspace_from(self, host, path, started=False):
        """The Files page's Add to a running session…: PATH (a folder or file of HOST: this machine, a host of
        sandbox-ai, or an sshfs:// folder of another machine for this machine's sessions) for one of HOST's running
        sessions - chosen when several run - in the Add workspace dialog, filled in."""
        sandboxes = self.sandboxes
        targets = []
        for instance in sandboxes.instances.values():
            if getattr(instance, "host", "local") != host or instance.kind not in ("run", "session"):
                continue
            target = sandboxes.target_of(instance)
            if target is not None and instance.state == "running" and target not in targets:
                targets.append(target)
        if not targets and started:  # (offered once already: said, never asked in a loop)
            inform(self, tr("Add to a running session"), tr("No sandbox runs on this machine now.") if host == "local"
                   else tr("No sandbox runs on {host} now.", host=printable(host)))
            return False
        if not targets:
            # (dead-end R27: "No sandbox runs on this machine now." with only OK - the Board's start offered, and once
            # a session runs there, the folder goes on to it in the Add workspace dialog)
            from . import start_offer
            start_offer.offer(self, host, tr("No sandbox runs on this machine now.") if host == "local" else
                              tr("No sandbox runs on {host} now.", host=printable(host)), tr("Add to a running session"),
                              then=lambda: self.add_workspace_from(host, path, True))
            return False
        targets.sort(key=lambda target: (str(target[1]).casefold(), str(target[1])))  # (they run: A-Z by name)
        target = targets[0]
        if len(targets) > 1:
            from PySide6.QtWidgets import QInputDialog
            names = [printable(run) for _host, run in targets]
            chosen, ok = QInputDialog.getItem(self, tr("Add to a running session"), widgets.shown_as_text(tr(
                "Which session gets {path}?", path=printable(path))), names, 0, False)
            if not ok or chosen not in names:
                return False
            target = targets[names.index(chosen)]
        sandboxes.add_workspace_for(*target, path=path)
        return True

    def show_local_folder(self, folder, host="local", anywhere=False):
        """The Files page on FOLDER of HOST - this machine (a log viewer's Open in the file manager), or a host's
        folder of its sandboxes, over SSH (Sessions › Look inside › Open in the file manager). ANYWHERE: a folder of
        the host that is no sandbox's (a log folder, an exchange folder)."""
        if not folder:
            return False
        self.show_page("files")
        page = self.built("files")
        if page is None or not hasattr(page, "show_start"):
            return False
        return bool(page.show_start(host or "local", folder, True) if anywhere and host not in (None, "local")
                    else page.show_start(host or "local", folder))

    def show_files_for(self, instance):
        """A tab's "File manager": the Files page on INSTANCE's folder (its workspace; a start on another host: that
        folder among the host's sandboxes, over SSH)."""
        if instance is None:
            return False
        record = instance.record if isinstance(instance.record, dict) else {}
        folder = record.get("workspace") or instance.project
        if not folder:
            return False
        self.show_page("files")
        page = self.built("files")
        return bool(page is not None and hasattr(page, "show_start")
                    and page.show_start(getattr(instance, "host", "local"), folder))

    def show_project_files(self, host, folder):
        """The Files page on the project FOLDER of HOST (Approvals › Supply chain's Show in the File manager)."""
        self.show_page("files")
        page = self.built("files")
        return bool(page is not None and hasattr(page, "show_start") and page.show_start(host, folder))

    def show_supply_chain(self, key):
        """Approvals › Supply chain for the tab KEY's project (a tab's right-click menu): its folder, on its host."""
        index = self.tabs.find(key)
        entry = self.tabs.entry(index) if index >= 0 else None
        if entry is None or not entry.get("path"):
            return False
        self.show_page("approvals")
        self.approvals.show_supply_chain(entry)
        return True

    def show_instance(self, key):
        """The start KEY's row on the Sessions page selected, scrolled to and focused: its host chosen there first
        when another one is shown, the project filter off, Ended checked for a start that ended. False when it is
        not listed there."""
        self.show_page("sandboxes")
        page = self.sandboxes
        instance = page.instances.get(key)
        host = getattr(instance, "host", None)
        if host is not None and page.host_filter.currentData() not in (None, host):
            page.show_host(host)  # (another host was shown there: the start's own now)
        page.only_project.setChecked(False)
        row = find_row(page.table, key)
        if row < 0 and not page.show_ended.isChecked():
            # A start that ended is listed with "Ended" only: asked to be shown, it is (Ended checked for it).
            if instance is None or instance.state in ENDED_STATES:
                page.show_ended.setChecked(True)
                row = find_row(page.table, key)
        if row < 0:
            return False
        page.table.selectRow(row)
        item = page.table.selected_item() if hasattr(page.table, "selected_item") else None
        if item is not None:
            page.table.scrollToItem(item)
        page.table.setFocus(Qt.FocusReason.OtherFocusReason)
        return True

    # -- the System monitor's right click on a run: Go to Terminals, Go to Sessions --

    def run_start(self, host, run, name):
        """The start of the Sessions page (an Instance) that the run RUN (its run id; NAME: its name) of HOST is: by
        its run, else by its name; None when it is not listed there (it ended, or that host was not read yet)."""
        starts = [i for i in self.sandboxes.instances.values()
                  if getattr(i, "host", LOCAL) == host and i.kind in ("session", "run")]
        for instance in starts:
            record = instance.record if isinstance(instance.record, dict) else {}
            if run and run in (instance.run, record.get("run")):
                return instance
        for instance in starts:
            if name and name in (instance.name, instance.session, getattr(instance, "ident", None)):
                return instance
        return None

    def not_listed(self, title, host, name):
        text = tr("{name} is not listed in Sessions: it has ended, or it is not read yet.",
                  name=printable(name))
        short_notices.short_notice(self, title, on_host(host, text), warning=True)

    def go_to_terminal(self, host, run, name):
        """The System monitor's "Go to Terminals" on the run RUN (NAME) of HOST: its terminal tab shown on the
        Terminals page - attached first, as the Sessions page's Attach in the app does (over SSH for a host), when
        no tab shows it yet; never a second tab for it. Why not, briefly, when it has no terminal to attach to. True
        when its tab is shown or being opened."""
        title = tr("Go to Terminals")
        instance = self.run_start(host, run, name)
        if instance is None:
            self.not_listed(title, host, name)
            return False
        terminals = self.terminals
        for view in terminals.running():  # a tab that shows it already: the one it was started in, or attached
            shown = terminals.instance_of(view)
            if shown is not None and shown.key == instance.key:
                self.show_page("terminals")
                terminals.tabs.setCurrentWidget(view)
                view.view.setFocus()
                return True
        why = attach_why_of(instance)
        fix = live_fixes.fix_for(self, why, lambda: self.go_to_terminal(host, run, name)) if why else None
        if fix is not None:  # (paused, without its terminal, still starting: fixed from here, then its tab)
            fix()
            return False
        if why:
            short_notices.short_notice(self, title, on_host(host, tr("{name} has no terminal to attach to: {why}",
                                                                     name=printable(instance.name), why=why)),
                                       warning=True)
            return False
        self.sandboxes.session("attach-app", instance)  # (its tab, if one is open already: shown - TerminalsPage.open)
        return True

    def go_to_session(self, host, run, name):
        """The System monitor's "Go to Sessions" on the run RUN (NAME) of HOST: its row on the Sessions page
        selected and scrolled to (that host chosen there first); not listed there: said briefly."""
        instance = self.run_start(host, run, name)
        if instance is None:
            self.show_page("sandboxes")
            page = self.sandboxes
            if page.host_filter.currentData() not in (None, host):
                page.show_host(host)
            self.not_listed(tr("Go to Sessions"), host, name)
            return False
        if not self.show_instance(instance.key):
            self.not_listed(tr("Go to Sessions"), host, name)
            return False
        return True

    # -- operator mode: a window of its own for one sandbox (operator_window.py) --

    def open_notes(self, instance):
        """The notes window of INSTANCE's session (notes.py; user 2026-11-29): the one open already, raised, or a new
        one."""
        from . import notes
        listed = (getattr(self.sandboxes, "instances", None) or {}).get(getattr(instance, "key", None)) or instance
        return notes.open_notes(self, listed)

    def open_project_editor(self, instance):
        """The project file of INSTANCE's start in its editor (project_editor.py): the one open already, raised, or a new
        one; the start as the Sessions page lists it now, so that the restart after a save asks about the live one."""
        from . import project_editor
        listed = (getattr(self.sandboxes, "instances", None) or {}).get(getattr(instance, "key", None)) or instance
        return project_editor.open_for_start(self, listed)

    def project_file_saved(self, host, folder):
        """A project file was saved in its editor: the pages that show what it holds look again."""
        page = self.built("files")
        if page is not None and hasattr(page, "refresh_panes"):
            page.refresh_panes()

    def open_operator(self, instance):
        """The operator window of INSTANCE (a start of the Sessions page, a terminal tab's session): the one open
        already, raised, or a new one; None (said why) for a start that has none."""
        from . import operator_window
        listed = (getattr(self.sandboxes, "instances", None) or {}).get(getattr(instance, "key", None)) or instance
        why = operator_window.why_not(listed)
        if why is not None:
            inform(self, tr("Operator mode"), why, modal=False)
            return None
        return operator_window.open_for(self, listed)

    def open_operator_target(self, target):
        """`sandbox-ai-app --operator NAME[@HOST]` (also a later start's, through the running app)."""
        from . import operator_window
        return operator_window.open_target(self, target)

    def open_operator_for_project(self, host, path):
        """The Board's agent part: the operator window of the start that runs its project (on HOST) now."""
        wanted = os.path.realpath(path) if path and host == LOCAL else path

        def running():
            for instance in (getattr(self.sandboxes, "instances", None) or {}).values():
                record = instance.record if isinstance(instance.record, dict) else {}
                folder = record.get("workspace") or instance.project
                folder = os.path.realpath(folder) if folder and host == LOCAL else folder
                if getattr(instance, "host", LOCAL) == host and instance.kind in ("session", "run") and \
                        instance.state in ("running", "paused") and folder and folder == wanted:
                    return instance
            return None
        instance = running()
        if instance is not None:
            return self.open_operator(instance)
        # (nothing runs it: the Board's own Start, then the operator window once it runs - audit r3 A7: "No sandbox
        # runs this project now: start it first." with only OK)
        from . import live_fixes, widgets
        if widgets.choose(self, tr("Operator mode"), tr("No sandbox runs this project now."),
                          [("do", tr("Start the project"))]) == "do":
            self.board.start()
            live_fixes.wait_then(self, lambda: running() is not None, lambda: self.open_operator(running()),
                                 seconds=OPERATOR_START_SECONDS)
        return None

    def operator_menu(self, parent):
        """The tray's "Operator mode" submenu: each running sandbox of the Sessions page, opening its window."""
        menu = QMenu(tr("Operator mode"), parent)
        running = sorted((i for i in (getattr(self.sandboxes, "instances", None) or {}).values()
                          if i.kind in ("session", "run") and i.state in ("running", "paused")),
                         key=lambda i: (getattr(i, "host", LOCAL) != LOCAL, str(i.name)))
        for instance in running:
            host = getattr(instance, "host", LOCAL)
            text = printable(instance.name) if host == LOCAL else tr("{sandbox} on {host}", sandbox=printable(
                instance.name), host=printable(host))
            action = QAction(text.replace("&", "&&"), menu)
            action.triggered.connect(lambda _=False, i=instance: (self.open_operator(i)))
            menu.addAction(action)
        if not running:
            action = QAction(tr("No sandbox runs"), menu)
            action.setEnabled(False)
            menu.addAction(action)
        return menu

    def fill_tray_operator(self):
        menu = getattr(self, "tray_operator", None)
        if menu is None:
            return
        menu.clear()
        source = self.operator_menu(menu)
        for action in list(source.actions()):
            action.setParent(menu)
            menu.addAction(action)
        source.deleteLater()

    def show_on_board(self, instance, quiet=False, part=None):
        """Show on the Board (Sessions, a terminal tab): the Board with the project of the session or sandbox INSTANCE -
        its tab opened or selected, its board shown (a running session's: its active board), its Agent part selected
        (board_follow.show) - PART (kind, name): that part. QUIET: the Board following a session one comes from -
        nothing asked, nothing said, the page not changed."""
        return board_follow.show(self, instance, quiet=quiet, part=part)

    def new_board_from_start(self, host, agent, argv, agent_args, name):
        """New from this sandbox › New project on the Board: the Board page with a new board of the start AGENT ARGV --
        AGENT_ARGS of the session NAME of HOST (BoardPage.new_from_start), not applied."""
        if self.board.new_from_start(host, agent, argv, agent_args, name):
            self.show_page("board")
            return True
        return False

    def fit_inspector(self, opened=False):
        """The Board's properties show a part's rows: big enough for all of them - floating: sized to what they need
        and, when the panel was just opened (OPENED), centred over the window; docked at a side: at least as wide as
        they need (at most dock_fold.DOCK_SHARE of the window's width). User 2026-11-24: "Property-Fenster der Items müssen immer groß
        genug gestartet werden, dass alles sichtbar ist, und immer auch zentriert"."""
        dock = self.docks.get("inspector") if hasattr(self, "docks") else None
        if dock is None or not alive(dock) or not dock.isVisible():  # (asked in the next turn of the event loop: the panel may be gone)
            return
        opened = opened or bool(self.__dict__.pop("inspector_opened", False))
        if dock.isFloating():
            placement = getattr(dock, "placement", None)
            if placement is not None:
                placement.place(force=True) if opened else placement.grow()
        elif not self.inspector_fold.is_folded():
            dock_fold.fit_docked(dock, self.workspace, self.inspector_fold)

    def fill_add_tab_menu(self, read=True):
        """"+": the known projects, the sessions and sandboxes of the account not open yet, Open folder…, New
        project…."""
        menu = self.add_tab_menu
        menu.clear()
        menu.setToolTipsVisible(True)
        menu.addSection(tr("Projects"))
        if read:
            self.project_bar.known.refresh()
        known = self.project_bar.known.value
        for path, sources in known:
            # An action that opens (or shows) the project's tab, not a toggle: an open one says so in its text.
            shown = self.tabs.find(project_entry(path)["key"]) >= 0
            action = menu.addAction(menu_text(f"{Path(path).name or path}  —  {middle(path, 60)}" +
                                              (" " + tr("(open)") if shown else "")))
            names = ", ".join(tr(PROJECT_SOURCES[s]) for s in sorted(sources) if s in PROJECT_SOURCES)
            action.setToolTip(safe_tooltip(printable(path) + ("\n" + tr("Known from: {list}", list=names)
                                                                if names else "")))
            action.triggered.connect(lambda _=False, p=path: self.set_project(p))
        waiting = [i for i in self.sandboxes.instances.values() if i.kind in ("session", "run")
                   and getattr(i, "host", "local") == "local" and self.tabs.find(i.key) < 0]
        if waiting:
            menu.addSection(tr("Sessions and sandboxes"))
            for instance in sorted(waiting, key=lambda i: (i.kind, str(i.name))):
                text = " · ".join([f"{tr(KIND_TITLES[instance.kind])} {instance.name}", instance.agent,
                                   canary_pause.title(instance, tr(STATE_TITLES.get(instance.state, instance.state)))])
                action = menu.addAction(theme.dot(STATE_COLORS.get(instance.state, "muted")), menu_text(text))
                action.triggered.connect(lambda _=False, i=instance: self.open_tab(instance_entry(i)))
        menu.addSeparator()
        menu.addAction(tr("Open folder…"), self.choose_project_folder)
        menu.addAction(tr("New project (wizard)…"), self.new_project)

    def show_project_state(self):
        """The project bar: the project at once, the state of its .sandbox-ai.json once it is read (in a
        thread: a slow disk must not hold up a tab switch); until then the state read last time."""
        self.state_token = getattr(self, "state_token", 0) + 1
        if not self.project:
            self.project_bar.show_project(None)
            return
        token, project = self.state_token, self.project
        known = getattr(self, "project_states", {}).get(project)
        self.project_bar.show_project(project, *(known or (None, "")))
        background(self.sai.project_state, project, timeout=STATE_WAIT,
                   done=lambda result, error: self.project_state_read(token, project, result, error))

    def project_state_read(self, token, project, result, error):
        state = result[0] if error is None else "unreadable"
        detail = (result[1] or "" if state == "unreadable" else "") if error is None else str(error)
        self.project_states = getattr(self, "project_states", {})
        self.project_states[project] = (state, detail)
        if token != self.state_token or project != self.project:
            return
        self.project_bar.show_project(project, state, detail)

    def enable_kit(self, name):
        """Kits page: use kit NAME in the current project (--kit in its .sandbox-ai.json, through the
        review-and-trust step of the Board)."""
        if not self.project and not self.choose_project_folder() or not self.project:
            return False  # (no project yet: its chooser opened - audit r4 P17 - and none was chosen)
        return self.board.enable_kit(self.project, name)

    def show_log(self, workspace):
        self.connections.open_for_workspace(workspace)
        self.show_page("connections")

    def show_remote_log(self, host, source):
        self.connections.open_remote(host, source)
        self.show_page("connections")

    def show_credentials_of(self, host):
        """The Credentials page with HOST chosen (a start's Secrets and logins on HOST… of the Sessions page)."""
        page = self.credentials
        page.hosts.set_host(host)
        self.show_page("credentials")

    def show_reach_of(self, host, run):
        """Approvals › Inspection › Allowed now for the running start RUN of HOST: everything it may reach and why."""
        self.show_page("approvals")
        self.approvals.show_reach(host, run)

    def show_given_of(self, host, run):
        """The Credentials page's Given to sandboxes tab for HOST with the rows of the running start RUN selected:
        what it was given during its run (a Git login, an API key), each taken back with Revoke…."""
        self.credentials.show_given(host, run)
        self.show_page("credentials")

    def projects(self):
        """The "current project" folders for the file browser: the current project (else the folder the app
        was started in) and the Board page's first workspace when it is another one."""
        project = getattr(self, "project", None)
        # Without a project chosen the folder the app was started in, named as that (not "Current project": the
        # window says it has none).
        found = [("project", "", project) if project else ("started-in", "", os.getcwd())]
        workspace = self.launch.workspace()
        if workspace and not same_folder(workspace, found[0][2]):
            found.append(("project", "", workspace))
        return found
