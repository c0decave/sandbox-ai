"""A part of files_page.py (see FILES_PAGE_PARTS: the parts run in its namespace, in order, as if their text stood in it). A mixin of FilesPage: menus, paste, drag and drop and file operations."""
from __future__ import annotations


class FilesPageMenusMixin:
    """The context menu, opening in a browser, paste, drag and drop, delete, rename, new, chmod and chown (FilesPage)."""

    # -- the context menu --

    def context_menu(self, pane, point):
        """The menu of a right click at POINT of PANE's list: for the rows selected, or for the folder shown when the
        click is on no row (or on "." or "..": Paste, New folder, Properties of the folder shown)."""
        self.activate(pane)
        menu = self.menu(pane, at_row=pane.table.indexAt(point).isValid() and not pane.is_pinned(
            pane.table.indexAt(point).row()))
        self.exec_menu(menu, pane.table.viewport().mapToGlobal(point))
        return menu

    def exec_menu(self, menu, where):
        exec_dropped(menu, where)  # (made for this one use: freed once it closed - widgets.exec_dropped)

    def menu(self, pane, at_row=True):
        """The context menu of PANE (AT_ROW: for its selection, else for the folder shown)."""
        menu = QMenu(self)
        menu.setAccessibleName(tr("File actions"))
        entries = pane.chosen() if at_row else []
        one = entries[0] if len(entries) == 1 else None
        busy = self.task.running
        has_root = pane.root is not None
        # The folder the menu is about: its actions find their items by name in the folder shown when they run, and
        # the folder may change while the menu is open (the list of folders read anew chose another one) - an item
        # of the same name there was renamed, deleted or copied instead.
        shown = (pane.root, pane.relative)

        def run(slot):
            if (pane.root, pane.relative) != shown:
                self.message.setText(tr("The folder shown changed meanwhile; nothing was done."))
                return
            slot()

        def add(text, slot, shortcut=None, enabled=True, tip=None):
            action = menu.addAction(text)
            if shortcut:
                action.setShortcut(shortcut)
                action.setShortcutVisibleInContextMenu(True)
            action.setEnabled(bool(enabled))
            if tip:
                action.setToolTip(tip)
            action.triggered.connect(lambda *_: run(slot))
            return action
        menu.setToolTipsVisible(True)
        if entries:
            file_like = one is not None and one.kind in ("file", "link")
            add(tr("Open"), lambda: pane.open_entry(one), "Return", one is not None)
            add(tr("View"), lambda: pane.open_entry(one, read_only=True, enter=False), "F3", file_like)
            add(tr("Edit"), lambda: pane.open_entry(one, "text"), "F4", file_like)
            add(tr("Open with the hex editor"), lambda: pane.open_entry(one, "hex"), None, file_like)
            add(tr("View as Markdown"), lambda: pane.open_entry(one, "markdown", read_only=True), None, file_like)
            options, browser_why = self.session_browser_options(pane, one)
            add(tr("Open in the session's browser"), lambda: self.open_in_session_browser(pane, one), None,
                bool(options), browser_why or tr("In the browser of the running session whose workspace holds it: "
                                                 "the session sees the file read-only"))
            system_why = self.system_browser_why(pane, one)
            add(tr("Open in the system browser"), lambda: self.open_in_system_browser(pane, one), None,
                system_why is None, system_why or tr("In your own browser, outside the sandbox; a page runs there "
                                                     "with your profile"))
            menu.addSeparator()
            add(tr("Copy"), lambda: self.copy_items(pane, entries), "Ctrl+C")
            add(tr("Cut"), lambda: self.copy_items(pane, entries, cut=True), "Ctrl+X")
        folder = one if one is not None and one.kind == "dir" else None
        # (an "&" of the name doubled: a menu takes one for its shortcut key - a&b showed as "ab")
        add(tr("Paste into {name}", name=printable(folder.name).replace("&", "&&")) if folder else tr("Paste"),
            lambda: self.paste(pane, pane.path_of(folder) if folder else None), "Ctrl+V",
            has_root and not busy and self.can_paste())
        if entries:
            other = self.other(pane)
            add(tr("Copy to the other pane"), lambda: self.transfer(pane, entries, other), "F5",
                not busy and other.root is not None)
            add(tr("Move to the other pane"), lambda: self.transfer(pane, entries, other, move=True), "F6",
                not busy and other.root is not None)
            menu.addSeparator()
            add(tr("Rename…"), lambda: self.rename_dialog(pane, one), "F2", one is not None and not busy)
            add(tr("Delete…"), lambda: self.delete_selected(pane, entries), "Ctrl+Backspace" if MACOS else "Del",
                not busy)
            # The buttons below the panes that have no entry above: as they are now (for this pane's selection).
            for key in ("chmod", "chown", "own"):
                found = self.buttons.get(key)
                if found is not None and widgets.shown_button(found, pane):
                    add(widgets.button_text(found), found.click, None, found.isEnabled(),
                        None if found.isEnabled() else found.toolTip())
        menu.addSeparator()
        add(tr("New folder…"), lambda: self.mkdir_dialog(pane), "F7", has_root and not busy)
        add(tr("New file…"), lambda: self.new_file_dialog(pane), "Shift+F4", has_root and not busy)
        project_why = self.project_file_why(pane, one if entries else None, entries)
        add(tr("Edit project file (.sandbox-ai.json)…"), lambda: self.edit_project_file(pane, one if entries else None),
            PROJECT_FILE_KEY, has_root and project_why is None,
            project_why or tr("The .sandbox-ai.json of this folder in an editor that shows errors as you type and "
                              "suggests options (Ctrl+Space); one is made where there is none"))
        add(tr("Copy path"), lambda: self.copy_path(pane, entries), None, has_root)
        add(tr("Copy relative path"), lambda: self.copy_path(pane, entries, "relative"), "Ctrl+Shift+C", has_root,
            tr("Relative to the sandbox's folder (its workspace: the agent's /work, or its HOME)"))
        paths = [pane.path_of_entry(entry) for entry in entries] or ([pane.path_text()] if has_root else [])
        # (never for a remote system's file: its path may be that of a sandbox's folder here, and is none of it)
        inside = bool(paths) and all(self.sandbox_base(path, pane) is not None for path in paths)
        add(tr("Copy path in the sandbox"), lambda: self.copy_path(pane, entries, "sandbox"), None, inside,
            tr("The path as the agent sees it (/work/…, its HOME /root/…)") if inside else
            tr("Only for a folder of a running sandbox or session"))
        quoted = menu.addMenu(tr("Copy quoted for the shell"))
        quoted.setEnabled(has_root)
        for text, form, enabled in ((tr("Path"), "absolute", True), (tr("Relative path"), "relative", True),
                                    (tr("Path in the sandbox"), "sandbox", inside)):
            action = quoted.addAction(text)
            action.setEnabled(enabled)
            action.triggered.connect(lambda *_, form=form: run(lambda: self.copy_path(pane, entries, form, True)))
        source = self.workspace_source(pane, one) if has_root and (not entries or one is not None) else None
        add(tr("Add to a running session…"), lambda: self.add_to_session(source), None,
            source is not None and getattr(self, "workspace_request", None) is not None,
            tr("Mount it into a session that runs: as a workspace, until the session ends (asked first)")
            if source is not None else tr("Choose one folder or file (or none: the folder shown)"))
        # The pane's own buttons - Up, Home, Refresh - are here too, whatever is selected (Refresh was offered on an empty
        # place only, Up and Home not at all).
        add(tr("Refresh"), lambda: pane.list(), "Ctrl+R", has_root)
        add(tr("Up"), lambda: pane.up(), "Alt+Up", has_root and pane.can_go_up(), tr("The folder above (Backspace, Alt+Up)"))
        add(tr("Home"), lambda: pane.home(), "Alt+Home", has_root)
        add(tr("Properties…"), lambda: self.properties(pane, entries), "Alt+Return", has_root,
            None if entries else tr("Of the folder shown"))
        add(tr("Search this folder and its subfolders…"), lambda: self.search_dialog(pane), "Ctrl+Shift+F", has_root)
        self.places_menu(menu, pane)
        # The pane's own commands (its grip's): split, close, move, a tab or window of its own, back (pane_entries).
        menu.addSeparator()
        panes = QMenu(tr("Pane"), menu)
        panes.setAccessibleName(tr("Pane"))
        widgets.context_menu(self, self.pane_entries(pane), into=panes)
        menu.addMenu(panes)
        return menu

    # -- Open in the session's browser, Open in the system browser --

    def session_browser_options(self, pane, entry):
        """([option], why): the running sessions of this machine whose workspace holds the file ENTRY of PANE - each a
        backend.browser_targets entry with "sandbox_path" (where the agent has the file) - and, when there is none, why
        (the menu's tooltip). Not for a remote system's file, a folder or a link."""
        if entry is None or entry.kind != "file":
            return [], tr("Choose one file (a folder or a link is not opened in the browser)")
        path = pane.path_of_entry(entry)
        found = []
        if pane.remote():  # a host of sandbox-ai hosts: its running starts whose workspace holds the file
            host = self.own_host(pane)
            known = self.sai.host_sandbox_paths(host) if host and hasattr(self.sai, "host_sandbox_paths") else {}
            for folder, (there, start) in known.items():
                if start and below(path, folder):
                    found.append({"start": start, "host": host, "workspaces": [(folder, there)], "can_start": True,
                                  "browser": {"files": True},  # (not known here: `browser open` there says it)
                                  "sandbox_path": posixpath.join(there, relative_to(path, folder))})
            if not found:
                return [], tr("Only for a folder of a running sandbox or session") if host else \
                    tr("Only for a file of this computer: a remote system's file is in no session's workspace here")
            return found, None
        for target in self.browser_targets:
            inside = [(host, there) for host, there in target.get("workspaces", []) if below(path, host, folded=True)]
            if inside:
                host, there = max(inside, key=lambda pair: len(pair[0]))
                found.append({**target, "sandbox_path": posixpath.join(there, relative_to(path, host))})
        if not found:
            return [], tr("Only for a file in a workspace of a running session on this computer")
        return found, None

    def open_in_session_browser(self, pane, entry):
        """The file ENTRY of PANE in the browser of the running session whose workspace holds it (several: which one is
        asked; none yet: starting it is offered, asked first): `sandbox-ai browser open` hands it over - the browser has
        the workspace read-only, nothing outside it opens."""
        options, why = self.session_browser_options(pane, entry)
        if not options:
            self.message.setText(why)
            return None
        path = pane.path_of_entry(entry)
        if self.browser_targets_at is None or time.monotonic() - self.browser_targets_at > BROWSER_TARGETS_FRESH:
            self.read_browser_targets()  # (for the next one)
        if len(options) > 1:
            answer = choose(self, tr("Open in the session's browser"),
                            tr("Several running sessions have this folder as a workspace. Which session's browser "
                               "opens {name}?", name=printable(entry.name)),
                            [(option["start"], printable(option["start"])) for option in options])
            options = [option for option in options if option["start"] == answer]
            if not options:
                return None
        return self.open_in_browser_of(options[0], path)

    def open_in_browser_of(self, option, path, started=False):
        """PATH in the browser of the session OPTION (session_browser_options). No browser yet: its start is offered."""
        start = option["start"]
        if option.get("browser") is None:
            if not option.get("can_start") or started:
                # (the one restart question with --browser, right here: never "Sessions page, Browser")
                from . import restart_question
                restart_question.restart_option(self, self.sai, option.get("host", "local"), start, "--browser", None,
                                                tr("Browser"))
                return None
            if choose(self, tr("Browser"), tr("{start} has no browser yet. Start its browser now - one that only you "
                                              "drive, beside the agent on its network - and open the file in it?",
                                              start=printable(start)),
                      [("start", tr("Start its browser and open the file"))]) != "start":
                return None
            if not ask_first(self, "browser-start", tr("Browser"), tr(
                    "Start the browser of {name}? You drive it; the agent reaches nothing of it.",
                    name=printable(start)), tr("Start its browser now"),
                    detail={"control": "human", "asked": True}):
                return None
            return self.start_browser_for(option, path)
        self.message.setText(tr("Opening {name} in the browser of {start}…", name=printable(os.path.basename(path)),
                                start=printable(start)))
        return background(self.sai.browser_open, option.get("host", "local"), start, path, owner=self, work=True,
                          what=f"browser open {start}",
                          done=lambda result, error: self.browser_opened(option, path, result, error))

    def start_browser_for(self, option, path, kind=None, control=None):
        """The browser of the session OPTION started (asked before), then PATH opens in it (browser_started)."""
        start = option["start"]
        self.message.setText(tr("Starting its browser… (a minute at most)"))
        return background(self.sai.browser_start, option.get("host", "local"), start, kind, control, owner=self,
                          work=True, what=f"browser start {start}",
                          done=lambda result, error: self.browser_started(option, path, result, error, kind, control))

    def browser_refused(self, option, error, again, lead=None):
        """What sandbox-ai said (ERROR) to a browser command for the session OPTION: in the line and as a warning,
        whole, each with its fix on the start's host - the canary's own question for a start a canary paused, the
        primary password's for a locked store, the update, "Run in a terminal…" for the lines to copy
        (widgets.inform's funnel) - and then AGAIN(), what was refused (audit r6 F11: an information box with OK,
        the raw refusal in the line)."""
        from . import ran
        host, said = option.get("host", "local") or "local", files.printable_text(str(error))[:1500]
        with ran.handling([(time.monotonic(), host, ran.lines_of((1, "", str(error))))]):
            self.message.setText(said)
        self.message.fix_runs(again)
        warn(self, tr("Browser"), lead.format(why=said) if lead else said, unlock=again, unlock_host=host)
        return None

    def browser_started(self, option, path, result, error, kind=None, control=None):
        if error is not None:
            applog.log("WARNING", "files", f"the browser of {printable(option['start'])} did not start: "
                                           f"{applog.redact(str(error))[:600]}")
            return self.browser_refused(option, error, lambda: self.start_browser_for(option, path, kind, control),
                                        tr("Its browser did not start: {why}"))
        self.read_browser_targets()
        return self.open_in_browser_of({**option, "browser": {"kind": result.get("kind"), "control": result.get(
            "control"), "files": True}}, path, started=True)

    def browser_opened(self, option, path, result, error):
        if error is None:
            lines = [str(result.get("message") or ""), *[str(note) for note in result.get("notes") or []]]
            self.message.setText(printable(" ".join(line for line in lines if line))[:700])
            return result
        applog.log("INFO", "files", f"open in the browser of {printable(option['start'])}: "
                                    f"{applog.redact(str(error))[:600]}")
        code = getattr(error, "code", None)
        if code == "no-browser":  # (it ended since the list was read)
            self.read_browser_targets()
            return self.open_in_browser_of({**option, "browser": None, "can_start": True}, path)
        if code == "restart-browser":
            self.message.setText(files.printable_text(str(error))[:600])
            if choose(self, tr("Browser"), tr("{why}\n\nStop its browser and start it again now? Its open pages go, and "
                                              "with a fresh profile its cookies and history.",
                                              why=printable(str(error))[:1200]),
                      [("restart", tr("Stop it, start it again and open the file"))]) == "restart":
                return self.restart_browser_for(option, path)
            return None
        return self.browser_refused(option, error, lambda: self.open_in_browser_of(option, path))

    def restart_browser_for(self, option, path, asked=False):
        """A browser of an older sandbox-ai has no workspace mounted: stopped (asked first) and started as it was, then PATH
        opens in it."""
        start, have = option["start"], option.get("browser") or {}
        if not asked and not ask_first(self, "browser-stop", tr("Browser"), tr(
                "Stop the browser of {name}? Its open pages go, and with a fresh profile its cookies and history.",
                name=printable(start)), tr("Stop its browser"), detail={"asked": True}):
            return None
        self.message.setText(tr("Stopping its browser…"))

        def stopped(result, error):
            if error is not None:
                return self.browser_refused(option, error, lambda: self.restart_browser_for(option, path, True),
                                            tr("Its browser did not stop: {why}"))
            return self.start_browser_for(option, path, have.get("kind"), have.get("control"))
        return background(self.sai.browser_stop, option.get("host", "local"), start, owner=self, work=True, what=f"browser stop {start}",
                          done=stopped)

    def system_browser_why(self, pane, entry):
        """Why Open in the system browser is not offered for ENTRY of PANE (the menu's tooltip), or None: one plain file
        of a kind a browser renders (BROWSER_FILE_SUFFIXES) - a program or a script is not handed to the system."""
        if entry is None or entry.kind != "file":
            return tr("Choose one file (a folder or a link is not opened)")
        if not browser_shows(entry.name):
            return tr("Only what a browser shows: a page, image, PDF, text, sound or video - the system would run or "
                      "install anything else")
        if entry.mode & (0o111 | files.SPECIAL_BITS):
            return tr("An executable file (or one with a set-ID bit) is not handed to the system")
        return None  # (a remote file over EXPORT_LIMIT is copied after a question: open_in_system_browser)

    def open_in_system_browser(self, pane, entry):
        """The file ENTRY of PANE in the system's own browser (QDesktopServices: the program the system has for the file;
        an HTML page: your default browser) - outside the sandbox, in the human's own profile, said in the status line for
        a page. A file of this machine opens by its path, except in an agent's folder (a copy in the app's own folder, as a
        drag out hands one: the agent could turn the name into a link meanwhile) and a remote system's file (a copy too)."""
        why = self.system_browser_why(pane, entry)
        if why is not None:
            self.message.setText(why)
            return None
        name = entry.name
        if pane.remote():
            root, path = pane.root, pane.path_of(entry)
            limit, timeout = EXPORT_LIMIT, 120
            if isinstance(entry.size, int) and entry.size > EXPORT_LIMIT:
                # (weekly review R3-B, B11: was not offered at all - the human decides, asked once)
                if not confirm(self, tr("Copy a large file first?"), tr(
                        "{name} is {size}: a remote file is copied to a private folder of this machine first, which "
                        "may take a while. Copy it and open it?", name=printable(name),
                        size=files.size_text(entry.size)), tr("Copy and open")):
                    return None
                limit, timeout = entry.size + (1 << 20), max(120, entry.size >> 20)  # (a second per MiB at least)
            self.message.setText(tr("Copying {name} to a private folder first…", name=printable(name)))
            return background(lambda: self.copy_for_system_browser(root, path, name, limit), owner=self, work=True,
                              timeout=timeout, what=f"copy {name} for the system browser",
                              done=lambda found, error: self.system_browser_opens(found, name, True, error))
        ready, later = self.export_work(pane, [entry])
        if later is None:
            return self.system_browser_opens(ready[0] if ready else None, name, False, None)
        self.message.setText(tr("Copying {name} to a private folder first…", name=printable(name)))
        deadline = time.monotonic() + EXPORT_WAIT
        return background(lambda: next(iter(within(lambda give_up: later(lambda: give_up() or time.monotonic() > deadline),
                                                    EXPORT_WAIT + 1, "files-export", key=getattr(later, "key", None))
                                           or []), None), owner=self, work=True, timeout=EXPORT_WAIT + 30,
                          what=f"copy {name} for the system browser",
                          done=lambda found, error: self.system_browser_opens(found, name, True, error))

    @staticmethod
    def copy_for_system_browser(root, path, name, limit=None):
        """A copy of the file PATH of the remote ROOT in a folder of the app's own: its path - or None when it was not
        a plain file or larger than LIMIT (default EXPORT_LIMIT; files.copy_entry: nothing executable, links never
        followed). A copy that did not complete is removed with its folder."""
        import shutil
        aside = handed_out_folder()
        try:
            done = files.copy_entry(root, path, files.Root(aside, sandbox=False), "", untrusted=True,
                                    limit=EXPORT_LIMIT if limit is None else limit, entries=1)
            if done.changed or done.files != 1 or done.directories:
                shutil.rmtree(aside, ignore_errors=True)
                return None
        except BaseException:
            shutil.rmtree(aside, ignore_errors=True)
            raise
        return os.path.join(aside, name)

    def system_browser_opens(self, path, name, copied, error):
        """The local PATH (a copy where COPIED) handed to the system (system_open); the status line says where it runs.
        Whatever the way here, only what the menu offers goes: a name a browser renders and a plain file as it is now."""
        if error is not None or not path:
            self.message.setText(tr("{name} was not opened: it could not be copied to a private folder (a plain file of "
                                    "at most {limit} MiB is).", name=printable(name), limit=EXPORT_LIMIT >> 20))
            return None
        try:
            plain = browser_shows(os.path.basename(path)) and files.is_plain_file(os.lstat(path).st_mode)
        except OSError:
            plain = False
        if not plain:
            self.message.setText(tr("{name} was not opened: only a plain file of a kind a browser shows is handed to the "
                                    "system.", name=printable(name)))
            return None
        if not system_open(file_url(path)):
            self.message.setText(tr("The system did not open {name}.", name=printable(name)))
            return None
        if path.lower().endswith(PAGE_SUFFIXES):
            text = tr("{name} opened in your normal browser, outside the sandbox: a page runs there with your own "
                      "profile.", name=printable(name))
        else:
            text = tr("{name} opened with your system's program for it.", name=printable(name))
        if copied:
            text += " " + tr("(A copy: what the file loads from its folder is not beside it.)")
        self.message.setText(text)
        return path

    def workspace_source(self, pane, entry=None):
        """(host, path) for Add to a running session…: ENTRY (else the folder shown) as `sandbox-ai workspace add` of
        that host takes it - this machine's path for this machine's sessions, a sandbox-ai host's path for that host's,
        a remote system's as sshfs://[user@]machine[:port]/path for this machine's; None for nothing usable."""
        path = pane.path_of_entry(entry) if entry is not None else pane.path_text()
        if not path or not str(path).startswith("/"):
            return None
        if not pane.remote():
            return "local", path
        host = self.sandbox_host_name(pane.root)
        if host is not None:
            return host, path
        target = getattr(pane.root, "target", None)
        if target is None:
            return None
        who = f"{target.user}@" if target.user else ""
        port = f":{target.port}" if target.port else ""
        return "local", f"sshfs://{who}{target.host}{port}{path}"

    def sandbox_host_name(self, root):
        """The name in `sandbox-ai hosts` of the remote ROOT when it is one of sandbox-ai's hosts, else None."""
        if not self.sandbox_host(root):
            return None
        target = getattr(root, "target", None)
        endpoint = getattr(root, "endpoint", None)
        names = {target.host.lower(), *([endpoint[0]] if endpoint else [])} if target is not None else set()
        for name, known in self.sandbox_targets():
            if known.host.lower() in names or name.lower() in names:
                return name
        return None

    def add_to_session(self, source):
        if source is not None and getattr(self, "workspace_request", None) is not None:
            self.workspace_request(*source)

    def places_menu(self, menu, pane):
        """The pane's chooser and its buttons (Other folder…, SSH…) as a submenu of MENU: where PANE lists."""
        menu.addSeparator()
        where = menu.addMenu(tr("Show in this pane"))
        where.setToolTipsVisible(True)
        for index in range(pane.roots.count()):
            data = pane.roots.itemData(index)
            if widgets.is_separator(pane.roots, index):
                where.addSeparator()  # (the line between the running sandboxes and the others)
                continue
            if pane.roots.itemData(index, HEADING_ROLE):
                where.addSection(pane.roots.itemText(index).replace("&", "&&"))  # (a heading of the chooser)
                continue
            action = where.addAction(pane.roots.itemText(index).replace("&", "&&"))
            action.setEnabled(bool(data) and widgets.row_enabled(pane.roots, index))
            tip = pane.roots.itemData(index, Qt.ItemDataRole.ToolTipRole)
            if tip:
                action.setToolTip(tip)
            action.triggered.connect(lambda *_, data=data: self.show_in(pane, data))
        if pane.side == "sandbox" and self.scope is not None:
            return where  # (one sandbox's folders alone: as its buttons Other folder… and SSH…, these are hidden)
        where.addSeparator()
        if pane.side == "sandbox":
            where.addAction(tr("Other folder…")).triggered.connect(lambda *_: pane.add_other())
        where.addAction(tr("SSH…")).triggered.connect(lambda *_: self.remote_dialog(pane))
        return where

    def show_in(self, pane, data):
        """PANE lists DATA of its chooser (a host by name: once it is connected)."""
        index = pane.roots.findData(data)
        if index < 0:
            self.message.setText(tr("{path} is no longer in the list of folders.", path=printable(data)))
            return False
        if index == pane.roots.currentIndex():
            pane.choose_root()  # (chosen again: from its start, as a click on the chooser's entry does not)
        else:
            pane.roots.setCurrentIndex(index)
        return True

    # -- the clipboard: Ctrl+C, Ctrl+X, Ctrl+V --

    def copy_items(self, pane, entries=None, cut=False):
        """Copy (CUT: cut) ENTRIES (default: those selected) of PANE: Paste copies (moves) them into a folder of
        either pane. The system clipboard gets their paths as text, and as files where another program may take them
        (export_urls)."""
        entries = pane.chosen() if entries is None else entries
        if not entries or pane.root is None:
            pane.waiting() or self.message.setText(tr("Select files or folders first."))
            return False
        clip = Clip(pane.root, [(entry.name, pane.path_of(entry), None) for entry in entries], pane.untrusted(),
                    pane.path_text(), cut)
        clip.folders = frozenset(entry.name for entry in entries if entry.kind == "dir")
        self.clipboard = clip
        text = "\n".join(printable(pane.path_of_entry(entry)) for entry in entries)
        # (the files other programs may get: those known at once now, the others once looked at - export_later)
        ready, later = self.export_work(pane, entries)
        keep_handed_out(ready)  # (the copies of what the clipboard named before may go now)
        QGuiApplication.clipboard().setMimeData(self.clip_mime(clip, text, ready))
        if later is not None:
            self.export_later(clip, text, ready, later)
        # (the keys as the system writes them: on macOS Cmd+V, not the Ctrl+V the text said)
        self.message.setText(tr("{count} item(s) cut: Paste ({shortcut}) moves them into the folder shown.",
                                count=len(entries), shortcut=key_text("Ctrl+V")) if cut else
                             tr("{count} item(s) copied: Paste ({shortcut}) copies them into the folder shown.",
                                count=len(entries), shortcut=key_text("Ctrl+V")))
        return True

    def pasted(self):
        """What a paste would take: ("clip", the items copied or cut here) - unless another program has put text or
        files on the clipboard since -, ("paths", the local files another program put there), or None."""
        mime = QGuiApplication.clipboard().mimeData()
        clip = self.clipboard
        if clip is not None and (clip.owns(mime) or mime is None or not mime.formats()):
            return "clip", clip
        paths = [path for path in map(local_path, mime.urls() if mime is not None else []) if path]
        if paths:
            return "paths", paths
        if clip is not None and not (mime.hasText() or mime.hasUrls()):
            return "clip", clip
        return None

    def can_paste(self):
        """Whether Paste has something (pasted(): the menu offered Paste for items copied here while another
        program's text was on the clipboard - and Paste said there was nothing to paste)."""
        return self.pasted() is not None

    def paste(self, pane, target_dir=None):
        """Paste into the folder TARGET_DIR (default: the one shown) of PANE: what was copied or cut here (a cut is
        moved, once), else the local files another program put on the clipboard (copied)."""
        if pane.root is None:
            return False
        target_dir = pane.relative if target_dir is None else target_dir
        found = self.pasted()
        if found is not None and found[0] == "clip":
            return self.paste_clip(found[1], pane, target_dir)
        if found is not None:
            return self.copy_paths(found[1], pane, target_dir, foreign=True)
        self.message.setText(tr("Nothing to paste: copy or cut files first ({copy}, {cut}).", copy=key_text("Ctrl+C"),
                                cut=key_text("Ctrl+X")))
        return False

    def paste_clip(self, clip, pane, target_dir):
        same = clip.folder_text == pane.path_at(target_dir) and same_root(clip.root, pane.root)
        if same and clip.cut:
            self.message.setText(tr("They are in this folder already."))
            return False
        if same:  # a copy beside the original, under a name of its own (a remote system's: through this machine)
            # (on_root: done at once - or, on a file system that hangs, when the names are read: its result came back
            # as True then, and unpacking it failed)
            root, names = pane.root, [copy_name(name, n, name in clip.folders) for name, _, _ in clip.items
                                      for n in range(1, 21)]
            return on_root(root, lambda: set(files.exists_in(root, target_dir, names)),
                           lambda taken, error: self.paste_beside(clip, pane, target_dir, taken, error, root),
                           owner=self)
        return self.paste_items(clip, pane, target_dir)

    def paste_beside(self, clip, pane, target_dir, taken, error, root=None):
        """A copy of CLIP's items beside them, each under the first name of copy_name not TAKEN there (in ROOT: the
        pane's when the paste began)."""
        if error is not None:
            self.message.setText(printable(error))
            return False
        if root is not None and (pane.root is None or not same_root(pane.root, root)):
            # (a slow file system: the names were read in the background, and another sandbox's folder chosen meanwhile
            # got the copies - in its folder of that name)
            self.message.setText(tr("The folder shown changed meanwhile; nothing was done."))
            return False
        # (each name given is taken from then on: two long names that differ only near their end are cut to one name
        # for their copies, and the second copy was refused - "already exists there")
        items, taken = [], set(taken)
        for name, path, _ in clip.items:
            folder = name in clip.folders
            new = next((copy_name(name, n, folder) for n in range(1, 21) if copy_name(name, n, folder) not in taken),
                       None)
            if new is None:
                self.message.setText(tr("{name}: too many copies here already.", name=printable(name)))
                return False
            taken.add(new)
            items.append((name, path, new))
        return self.paste_items(Clip(clip.root, items, clip.untrusted, clip.folder_text), pane, target_dir)

    def paste_items(self, clip, pane, target_dir):
        def began():
            # (once the move has begun - not when the paste returned: the question whether to replace what exists may
            # come after that, and answered No, nothing was moved and the cut was gone all the same)
            if self.clipboard is clip:
                self.clipboard = None  # moved: a second paste has nothing to move
            # (nor from the system clipboard: it named the files where they were, and a second paste copied from there)
            if clip.owns(QGuiApplication.clipboard().mimeData()):
                QGuiApplication.clipboard().clear()
        return self.transfer_items(clip, pane, target_dir, move=clip.cut, began=began if clip.cut else None)

    def export_urls(self, pane, entries):
        """The file URLs of ENTRIES that other programs may get (a drag out, the clipboard): never a link or a special
        file; from a sandbox's folder only plain files that are not executable (a folder could hold hooks or
        programs, which another program would copy as they are, executable bits and all), and those as copies made now
        (handed_out_folder: what the agent does to its files afterwards reaches no other program). What export_work
        leaves to a thread is waited for EXPORT_WAIT (the GUI thread waits: a drag needs them as it begins)."""
        ready, later = self.export_work(pane, entries)
        found = None if later is None else within(later, EXPORT_WAIT, "files-export", key=getattr(later, "key", None))
        return [file_url(path) for path in (ready if found is None else found)]

    def export_work(self, pane, entries):
        """([paths of ENTRIES other programs may get at once], LATER(give_up) or None): LATER, for a thread, gives the
        paths of all that may go (export_urls), those at once among them, in the order of ENTRIES - looking until
        GIVE_UP() is true. LATER.key: what it looks at (within's KEY: a look of the same still on its way is waited for,
        not started again)."""
        if pane.remote() or pane.root is None:
            return [], None  # (a remote file is no local one another program could take)
        if not pane.untrusted():
            # Never a folder that is a sandbox's or holds one, however deep (holds_agents: ~/projects/ws listed in
            # ~/projects went out as it is; so did ~/projects with a workspace moved into it, or one mounted deep
            # inside) - looked through in a thread: what is not known by then stays.
            paths = [pane.path_of_entry(entry) for entry in entries]
            ready = [path for path, entry in zip(paths, entries) if entry.kind == "file"]
            folders = [path for path, entry in zip(paths, entries) if entry.kind == "dir"]
            if not folders:
                return ready, None
            sources, kept = self.folder_sources(), dict(self.identities)

            def plain_folders(give_up):
                known, identities = resolve_folders(*sources)
                identities = {**kept, **identities}
                free = {path for path in folders if not holds_agents(path, known, identities, give_up)}
                return [path for path, entry in zip(paths, entries)
                        if entry.kind == "file" or entry.kind == "dir" and path in free]
            plain_folders.key = answer_key("folders", paths, [entry.kind for entry in entries], sources, kept)
            return ready, plain_folders
        # An agent's: as they are now, not as they were listed - it may have made a file executable since, or put a link
        # to a folder in its place (lstat relative to the folder opened once, never through a link). In a thread: a file
        # system that does not answer in time gives nothing out.
        # (the URL named the file in the agent's folder: the agent could swap it for a link to a key of the human's
        # between the drop and the other program's read - a mail program attached the key)
        root, relative, names = pane.root, pane.relative, [entry.name for entry in entries if entry.kind == "file"]
        if not names:
            return [], None

        def plain_files(give_up):  # (in a thread: files.copy_aside reads and writes the files)
            return files.copy_aside(root, relative, names, handed_out_folder, EXPORT_LIMIT, give_up)
        plain_files.key = ("aside", id(root), answer_key(root.path, relative, names))
        return [], plain_files

    def export_later(self, clip, text, ready, later):
        """The system clipboard of CLIP (Ctrl+C, Ctrl+X) gets the files LATER(give_up) finds (export_work: in a thread,
        given up after EXPORT_WAIT) instead of those READY - once it is done, if the clipboard still holds CLIP then.
        The GUI thread waited for them: every Ctrl+C of a big folder held up the window, also for a paste in the other
        pane."""
        deadline = time.monotonic() + EXPORT_WAIT

        def look():
            # (through within, as a drag: on a file system that hangs the look never ends - one waiting for the same is
            # not started again, and no more than EXPORT_STUCK wait; this thread ends a moment after the deadline)
            return within(lambda give_up: later(lambda: give_up() or time.monotonic() > deadline), EXPORT_WAIT + 1,
                          "files-export", key=getattr(later, "key", None))

        def done(found, error):
            board = QGuiApplication.clipboard()
            if error is not None or not found or self.clipboard is not clip or not clip.owns(board.mimeData()):
                return  # (copied, cut or pasted again meanwhile, or another program's on the clipboard by now)
            if list(found) != list(ready):
                keep_handed_out(found)  # (an agent's files' copies: kept while the clipboard names them)
                board.setMimeData(self.clip_mime(clip, text, found))
        background(look, owner=self, timeout=EXPORT_WAIT + 30, done=done)

    @staticmethod
    def clip_mime(clip, text, paths=()):
        """What the system clipboard gets for CLIP: its token, the paths as TEXT, the file URLs of PATHS."""
        mime = QMimeData()
        mime.setData(MIME, clip.token.encode("ascii"))
        mime.setText(text)
        if paths:
            mime.setUrls([file_url(path) for path in paths])
        return mime

    # -- drag and drop --

    def start_drag(self, pane):
        """Drag what is selected in PANE: to the other pane, onto a folder, a chooser or a path bar (the drop copies;
        with Shift it moves), onto an editor (opens the files), or to another program (export_urls - what it does not
        get is said in the status line while the drag goes on: drag_out_note). A drag that ends without a drop (Esc,
        or let go where nothing takes it) says so - or why the drop was refused there."""
        entries = pane.chosen()
        if not entries or pane.root is None:
            return None
        clip = Clip(pane.root, [(entry.name, pane.path_of(entry), None) for entry in entries], pane.untrusted(),
                    pane.path_text())
        clip.pane, clip.folder = pane, pane.relative
        clip.folders = frozenset(entry.name for entry in entries if entry.kind == "dir")
        clip.files = frozenset(entry.name for entry in entries if entry.kind == "file")
        mime = QMimeData()
        mime.setData(MIME, clip.token.encode("ascii"))
        urls = self.export_urls(pane, entries)
        if urls:
            mime.setUrls(urls)
        drag = QDrag(pane.table)
        drag.setMimeData(mime)
        drag.setPixmap(self.drag_picture(entries))
        note = self.drag_out_note(pane, entries, urls)
        self.drag, self.drag_note, self.drop_refused, self.drop_taken = clip, note, None, False
        if note:
            self.message.setText(note)
        result = None
        try:
            result = self.exec_drag(drag)
            return result
        finally:
            self.drag = None
            self.drop_hint(None)
            self.drag_note = None
            if not self.drop_taken and result in (None, Qt.DropAction.IgnoreAction):
                self.message.setText(self.drop_refused or note or tr(
                    "The drag ended without a drop (Esc, or let go where nothing takes it): nothing was copied or "
                    "moved."))

    def exec_drag(self, drag):
        return drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction, Qt.DropAction.CopyAction)

    @staticmethod
    def drag_out_note(pane, entries, urls):
        """What the status line says while ENTRIES of PANE are dragged, when other programs get less than all of them
        (URLS: what they get), else None. A remote system's files go to no other program (a drag would have to fetch
        them before it began, holding up the window: they are copied to this machine first)."""
        if pane.remote():
            return tr("Other programs get nothing of a remote system's files: copy them to this machine first (F5 into "
                      "a folder of this machine), then drag them from there.")
        if len(urls) < len(entries):
            return tr("Dragged items other programs get: {count} of {total}. Never a link, a special file or a "
                      "folder that holds a sandbox's folder; out of an agent's folder only plain files that are not "
                      "executable (as copies).", count=len(urls), total=len(entries))
        return None

    def drag_picture(self, entries):
        """What moves with the mouse: the first name, and how many there are."""
        text = printable(entries[0].name) if len(entries) == 1 else tr("{count} items", count=len(entries))
        metrics = self.fontMetrics()
        text = metrics.elidedText(text, Qt.TextElideMode.ElideMiddle, 320)
        picture = QPixmap(metrics.horizontalAdvance(text) + 16, metrics.height() + 8)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        painter.setBrush(self.palette().color(QPalette.ColorRole.Highlight))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(picture.rect(), 4, 4)
        painter.setPen(QColor(self.palette().color(QPalette.ColorRole.HighlightedText)))
        painter.drawText(picture.rect(), Qt.AlignmentFlag.AlignCenter, text)
        painter.end()
        return picture

    def drop_source(self, mime):
        """What MIME brings: (the items dragged in this window - a Clip -, the local files of another program, why none
        of it can be dropped). (None, [], None): nothing for the page (text, say - the path bar's own)."""
        if mime is None:
            return None, [], None
        if self.drag is not None and self.drag.owns(mime):
            return self.drag, [], None
        if mime.hasFormat(MIME):
            # (another window's - or forged: what is dragged is kept in the page, never read back from the data)
            return None, [], tr("these items were dragged in another window of the app (or that drag has ended); copy "
                                "and paste them instead.")
        paths = [path for path in map(local_path, mime.urls()) if path] if mime.hasUrls() else []
        if paths:
            return None, paths, None
        if mime.hasUrls():
            return None, [], tr("only files of this machine can be dropped here (not web addresses or files of other "
                                "systems).")
        return None, [], None

    def plan_into(self, pane, target_dir, row, move=False, clip=None, paths=(), place=None):
        """The DropPlan of CLIP's items (MOVE: moved) or the host PATHS into TARGET_DIR of PANE - refused, with the
        reason, where it cannot go: no folder shown yet, a job running, the folder still being listed, where they are
        already, a folder into itself."""
        action = Qt.DropAction.MoveAction if move and clip is not None else Qt.DropAction.CopyAction

        def refused(why):
            return DropPlan(pane, target_dir, row, action, clip, paths, refused=why, place=place)
        if pane.root is None and place != "chooser":  # (onto the chooser: a place is chosen after the drop)
            return refused(tr("no folder is shown in this pane yet."))
        if self.task.running:  # (said while it is dragged: dropped, it asked nothing and said "Wait until…")
            return refused(tr("a copy, move or delete is running; drop once it has finished (or cancel it)."))
        if place != "chooser":
            if pane.changing():  # (while the rows are another folder's: no row to drop onto)
                return refused(tr("the folder is still being listed; drop once it is shown."))
            if clip is not None and same_root(clip.root, pane.root):
                if target_dir == getattr(clip, "folder", None):
                    return refused(tr("they are already in this folder."))
                if any(target_dir == path or target_dir.startswith(path + "/") for _, path, _ in clip.items):
                    return refused(tr("a folder cannot go into itself."))
        return DropPlan(pane, target_dir, row, action, clip, paths, place=place)

    def drop_plan(self, pane, mime, point, modifiers):
        """What a drop of MIME at POINT of PANE's list does (DropPlan - refused where it cannot be made, with the
        reason), or None where it is nothing for the list: into the folder of the row at POINT ("." the folder shown,
        ".." the one above - at the top of the pane: the folder shown), else into the folder shown. Items dragged in
        this window are copied, with Shift moved; local files of another program are copied."""
        clip, paths, why = self.drop_source(mime)
        if clip is None and not paths and why is None:
            return None
        target_dir, row = pane.relative, -1
        index = pane.table.indexAt(point) if pane.root is not None and not pane.changing() else None
        if index is not None and index.isValid():
            entry = pane.entry_at(index.row())
            if pane.is_up(index.row()) and pane.can_go_up():
                target_dir, row = "/".join(files.parts(pane.relative)[:-1]), index.row()
            elif pane.is_here(index.row()):
                row = index.row()  # "." is the folder shown
            elif entry is not None and entry.kind == "dir":
                target_dir, row = pane.path_of(entry), index.row()
        if why:
            return DropPlan(pane, target_dir, row, Qt.DropAction.CopyAction, refused=why)
        return self.plan_into(pane, target_dir, row, bool(modifiers & Qt.KeyboardModifier.ShiftModifier), clip, paths)

    def drop_hint(self, plan):
        """While something is dragged over a list, a path bar or a chooser: what a drop there does, or why it cannot be
        made there (None: it left - what the drag said of other programs again)."""
        if plan is not None:
            self.message.setText(plan.text())
            return
        text = self.message.text()
        if text.startswith(tr("Drop: {rest}", rest="")) or text.startswith(tr("Cannot drop here: {why}", why="")):
            self.message.setText(self.drag_note or "")

    def refuse_drop(self, plan):
        """A drop that cannot be made was let go: not taken, and the status line keeps saying why."""
        self.drop_refused = plan.text()
        self.message.setText(self.drop_refused)

    def run_drop(self, plan):
        """Do what PLAN says (after the drop has ended)."""
        if plan.pane.root is None:
            return False
        if plan.clip is not None:
            return self.transfer_items(plan.clip, plan.pane, plan.target_dir, move=plan.move)
        return self.copy_paths(plan.paths, plan.pane, plan.target_dir, foreign=True)

    # -- dropped onto a path bar or a chooser --

    def bar_drag(self, pane, widget, event):
        """A drag event over PANE's path bar (WIDGET: a drop goes into the folder shown) or its chooser (where it goes
        is chosen after the drop: chooser_drop). True when it was handled here; text dragged onto the path bar is
        the field's own (typed in)."""
        kind = event.type()
        if kind == QEvent.Type.DragLeave:
            self.mark_drop(widget, False)
            self.drop_hint(None)
            return False
        chooser = widget is pane.roots
        clip, paths, why = self.drop_source(event.mimeData())
        if clip is None and not paths and why is None:
            return False
        place = "chooser" if chooser else "path"
        if why:
            plan = DropPlan(pane, pane.relative, None, Qt.DropAction.CopyAction, refused=why, place=place)
        else:
            move = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            plan = self.plan_into(pane, pane.relative, None, move, clip, paths, place)
        if kind == QEvent.Type.Drop:
            self.mark_drop(widget, False)
            self.drop_hint(None)
            if plan.refused:
                self.refuse_drop(plan)
                event.ignore()
                return True
            self.drop_taken = True
            event.setDropAction(plan.action)
            event.accept()
            # (after the drop has ended: a menu or a question inside a drop handler would hold up where it came from)
            widgets.single_shot(0, self, lambda: self.chooser_drop(plan) if chooser else self.run_drop(plan))
            return True
        self.mark_drop(widget, not plan.refused)
        self.drop_hint(plan)
        if plan.refused:
            if kind == QEvent.Type.DragEnter:
                event.accept()  # (the moves over it follow: each is refused, the "no" cursor shows)
            else:
                event.ignore()
            return True
        event.setDropAction(plan.action)
        event.accept()
        return True

    @staticmethod
    def mark_drop(widget, on):
        """WIDGET (a path bar, a chooser) framed in the look's highlight colour while a drop there would be taken."""
        if bool(widget.property("dropTarget")) == on:
            return
        widget.setProperty("dropTarget", on)
        if on:
            widget.setProperty("styleBeforeDrop", widget.styleSheet())
            color = widget.palette().color(QPalette.ColorRole.Highlight).name()
            kind = "QComboBox" if isinstance(widget, QComboBox) else "QLineEdit"
            widget.setStyleSheet(f"{kind} {{ border: 2px solid {color}; }}")
        else:
            widget.setStyleSheet(widget.property("styleBeforeDrop") or "")

    def chooser_drop(self, plan):
        """After a drop onto a pane's chooser: a menu of where it goes - the chooser's places (as the pane opens them:
        a sandbox's folder at its top, a host or a remote system at its HOME, this machine at the folder shown there
        last) and the pane's recent folders. Chosen, the pane goes there (a host connected first), and once it shows
        that folder the drop goes into it as onto its list (drop_at_place); closed with Esc, nothing happens."""
        pane = plan.pane
        count = len(plan.clip.items) if plan.clip is not None else len(plan.paths)
        menu = QMenu(self)
        menu.setAccessibleName(tr("Where the drop goes"))
        title = tr("Move {count} item(s) into…", count=count) if plan.move else \
            tr("Copy {count} item(s) into…", count=count)
        menu.addAction(title).setEnabled(False)
        picked = []

        def add(where, text, wanted, tip=None):
            action = where.addAction(text.replace("&", "&&"))
            if tip:
                action.setToolTip(tip)
            action.triggered.connect(lambda *_: picked.append(wanted) or self.drop_at_place(plan, wanted))
        for index in range(pane.roots.count()):
            data, text = pane.roots.itemData(index), pane.roots.itemText(index)
            if widgets.is_separator(pane.roots, index):
                continue
            if pane.roots.itemData(index, HEADING_ROLE):
                menu.addSection(text)
            elif data and widgets.row_enabled(pane.roots, index):
                add(menu, text, ("place", data), pane.roots.itemData(index, Qt.ItemDataRole.ToolTipRole))
        recent = pane.recent_entries()
        if recent:
            menu.addSection(tr("Recent folders"))
            for text, key in recent:
                add(menu, text, ("recent", key))
        self.exec_menu(menu, QCursor.pos())
        if not picked:
            self.message.setText(tr("Nothing was dropped: no place was chosen."))
            return False
        return True

    def drop_at_place(self, plan, wanted):
        """The drop of PLAN goes where WANTED is - ("place", the chooser's data) or ("recent", a Recent key): its pane
        goes there, and the drop follows once that folder is listed (Pane.listed: run_pending) - not when another place
        is chosen meanwhile, nor after PENDING_DROP_WAIT."""
        pane = plan.pane
        kind, value = wanted
        root = value if kind == "place" else LOCAL if isinstance(value, str) else value[0]
        pane.pending_drop = {"plan": plan, "wanted": wanted, "root": root, "began": time.monotonic()}
        if kind == "place":
            return self.show_in(pane, value)
        return pane.go_recent(value)

    def run_pending(self, pane):
        """PANE shows the folder a drop onto its chooser waited for: the drop goes into it now (asked, refused, done
        as one onto its list)."""
        pending, pane.pending_drop = pane.pending_drop, None
        if pending is None or pane.root is None:
            return False
        if time.monotonic() - pending["began"] > PENDING_DROP_WAIT:
            self.message.setText(tr("Nothing was dropped: {path} was shown too late.",
                                    path=printable(pane.path_text())))
            return False
        plan = pending["plan"]
        again = self.plan_into(pane, pane.relative, -1, plan.move, plan.clip, plan.paths)
        if again.refused:
            self.message.setText(again.text())
            return False
        return self.run_drop(again)

    # -- dropped onto an editor --

    def editor_drop(self, mime):
        """What a drop of MIME onto an editor window does: None - nothing of the page's (text: the editor's own) -, else
        (why the files cannot be opened, or None; OPEN(window): each file in an editor of its own, after the drop). A
        folder, a link or a special file is not opened (said in the window)."""
        clip, paths, why = self.drop_source(mime)
        if clip is None and not paths and why is None:
            return None
        if why:
            return why, None
        if clip is not None:
            chosen = [(name, path) for name, path, _new in clip.items if name in getattr(clip, "files", ())]
            others = [name for name, _path, _new in clip.items if name not in getattr(clip, "files", ())]
            if not chosen:
                return tr("only files open in the editor - {names}: a folder, a link or a special file.",
                          names=", ".join(printable(name) for name in others[:5])), None
            root, folder = clip.root, clip.folder_text

            def open_items(window):
                return self.open_dropped(window, root, [(path, os.path.join(folder, name)) for name, path in chosen],
                                         others)
            return None, open_items

        def open_paths(window):
            found, problems = self.host_items(paths)
            items = [("/" + relative, relative) for _name, relative, _new in found.items]

            def kinds():  # (in a thread - answered: a file system that hangs held up the window)
                found = []
                for path, _relative in items:
                    try:
                        found.append(stat.S_ISREG(os.lstat(path).st_mode))
                    except OSError:
                        found.append(False)
                return found
            done, regular = answered(kinds, key=answer_key("dropped-kinds", [path for path, _ in items]))
            if not done:
                regular = [False] * len(items)
            chosen = [(relative, path) for (path, relative), plain in zip(items, regular) if plain]
            others = [os.path.basename(path) for (path, _relative), plain in zip(items, regular) if not plain]
            return self.open_dropped(window, self.local, chosen, others, problems)
        return None, open_paths

    def open_dropped(self, window, root, chosen, others=(), problems=()):
        """The files CHOSEN [(relative, shown)] of ROOT dropped onto the editor WINDOW, each in an editor of its own (at
        most EDITOR_DROP_LIMIT); what was not opened - OTHERS, not files, and PROBLEMS - said in WINDOW."""
        said = list(problems)
        if others:
            said.append(tr("Only files open in the editor - {names}: a folder, a link or a special file.",
                           names=", ".join(printable(name) for name in list(others)[:5])))
        if len(chosen) > EDITOR_DROP_LIMIT:
            said.append(tr("{count} more file(s) not opened: at most {limit} at once.",
                           count=len(chosen) - EDITOR_DROP_LIMIT, limit=EDITOR_DROP_LIMIT))
        opened = [self.open_editor(root, relative, shown) for relative, shown in chosen[:EDITOR_DROP_LIMIT]]
        if said and window is not None and isValid(window):
            window.say("\n".join(said), True)
        return opened

    # -- delete --

    def delete_selected(self, pane=None, entries=None):
        pane = pane or self.active
        entries = pane.chosen() if entries is None else entries
        if not entries or pane.root is None:
            pane.waiting() or self.message.setText(tr("Select files or folders first."))
            return False
        chosen = Chosen.of(pane, entries)
        if not ask_first(self, "files-delete", tr("Delete?"), delete_question(chosen), tr("Delete"),
                         details="\n".join(printable(path) for path in full_paths(chosen))):
            return False
        return self.delete_items(chosen)

    def delete_items(self, chosen, unlimited=False):
        """Delete the items of CHOSEN (whatever the pane shows by now), in a thread. UNLIMITED: without the budget of
        entries (the human chose it after a refusal of it: offer_unlimited_delete)."""
        root, items = chosen.root, chosen.items
        progress = files.Progress()
        entries = files.UNLIMITED if unlimited else files.WALK_ENTRIES  # (read now, not as delete_entry's default)
        over = []  # the names the budget refused (counted first: nothing of them was deleted)

        def work(cancelled):
            removed, problems = 0, []
            for name, path in items:
                try:
                    removed += root.delete_entry(path, entries=entries, cancelled=cancelled, progress=progress).removed
                except files.OverBudget as exc:
                    over.append(name)
                    problems.append(f"{printable(name)}: {printable(exc)}")
                except files.Cancelled as exc:
                    removed += getattr(getattr(exc, "partial", None), "removed", 0)
                    problems.append(str(exc))
                    break
                except (OSError, ValueError) as exc:
                    removed += getattr(getattr(exc, "partial", None), "removed", 0)
                    problems.append(f"{printable(name)}: {printable(exc)}")
            return removed, problems
        text = tr("Deleting {count} item(s)…", count=len(items))
        self.acting(chosen, lambda: self.delete_items(chosen, unlimited))

        def done(result, error):
            self.deleted(result, error)
            if over:
                self.offer_unlimited_delete(chosen, over)
        started = self.run_job([root], work, done, text)
        return self.follow(started, progress, text)

    def offer_unlimited_delete(self, chosen, over):
        """The items OVER of CHOSEN hold more than a delete walks (files.OverBudget; nothing of them was deleted): the
        human decides - asked once, they are deleted without a limit."""
        items = [item for item in chosen.items if item[0] in over]
        if not items or not ask_first(
                self, "files-delete", tr("Delete without the limit?"),
                tr("{list}: more than {count} files and folders - nothing of it was deleted. Delete it anyway, "
                   "without the limit? It may take long; Cancel stops it (what is deleted by then stays deleted).",
                   list=", ".join(printable(item[0]) for item in items[:10]), count=files.WALK_ENTRIES),
                tr("Delete without the limit")):
            return False
        import copy
        again = copy.copy(chosen)
        again.items = items
        return self.delete_items(again, unlimited=True)

    def deleted(self, result, error):
        removed, problems = result if error is None else (0, [str(error)])
        self.refresh_panes()
        self.last_report = [tr("{count} file(s) and folder(s) deleted.", count=removed),
                            *(printable(problem) for problem in problems)]
        self.message.setText("\n".join(self.last_report))

    # -- rename, new folder, permissions --

    def rename_dialog(self, pane=None, entry=None):
        pane = pane or self.active
        entry = entry or pane.current()
        if entry is None:
            pane.waiting() or self.message.setText(tr("Select files or folders first."))
            return False
        chosen = Chosen.of(pane, [entry])
        new, ok = QInputDialog.getText(self, tr("Rename"), shown_as_text(tr("New name for {name}:",
                                                                            name=printable(entry.name))),
                                       QLineEdit.EchoMode.Normal, entry.name)
        # (Qt drops what is no UTF-8 from the name it shows - a\xffb shows as "ab": left as it was, it is no new name)
        if ok and new in (entry.name, "".join(c for c in entry.name if not "\ud800" <= c <= "\udfff")):
            return False
        return bool(ok and new) and self.rename(pane, entry, new, chosen)

    def rename(self, pane, entry, new_name, chosen=None):
        """ENTRY (of the folder CHOSEN was taken in; default: the one PANE shows) renamed NEW_NAME."""
        chosen = chosen or Chosen.of(pane, [entry])

        def renamed(_result, error):
            if error is not None:
                self.message.setText(printable(error))
                return False
            self.refresh_panes(pane if chosen.shown_in(pane) else None, [new_name])
            self.message.setText(tr("{name} renamed to {new}.", name=printable(entry.name), new=printable(new_name)))
            return True
        self.acting(chosen, lambda: self.rename(pane, entry, new_name, chosen))
        return self.root_job(chosen.root, lambda _cancelled: chosen.root.rename_entry(chosen.items[0][1], new_name),
                             renamed, tr("Renaming {name}…", name=printable(entry.name)))

    def mkdir_dialog(self, pane=None):
        pane = pane or self.active
        if pane.root is None:
            return False
        where = Chosen.of(pane, [])
        name, ok = QInputDialog.getText(self, tr("New folder"), shown_as_text(tr(
            "Name of the new folder in {folder}:", folder=printable(where.folder_text))))
        return bool(ok and name) and self.make_folder(pane, name, where)

    def make_folder(self, pane, name, where=None):
        """A folder NAME in the folder WHERE (a Chosen, taken before the name was asked; default: the one PANE
        shows)."""
        where = where or Chosen.of(pane, [])

        def made(_result, error):
            if error is not None:
                self.message.setText(printable(error))
                return False
            self.refresh_panes(pane if where.shown_in(pane) else None, [name])
            self.message.setText(tr("Folder {name} created.", name=printable(name)))
            return True
        self.acting(where, lambda: self.make_folder(pane, name, where))
        return self.root_job(where.root, lambda _cancelled: where.root.make_folder(where.relative, name), made,
                             tr("Creating the folder {name}…", name=printable(name)))

    def project_file_why(self, pane, entry, entries=()):
        """Why Edit project file… is not for what is chosen in PANE, or None: a folder (the one chosen, or the one shown
        when nothing is) or a .sandbox-ai.json is."""
        if pane.root is None:
            return tr("Choose a folder first.")
        if len(entries) > 1:
            return tr("Choose one folder or one {name}.", name=PROJECT_FILE)
        if entry is not None and entry.kind != "dir" and entry.name != PROJECT_FILE:
            return tr("Choose a folder or a {name}.", name=PROJECT_FILE)
        return None

    def edit_project_file(self, pane=None, entry=None):
        """Edit project file… (Ctrl+Shift+J): the .sandbox-ai.json of the folder PANE shows - or of the folder ENTRY, or the
        one ENTRY is - in the project file's editor (project_editor.py); a new one with a skeleton where there is none. It is
        read and written through the pane's root as every file of the manager, trusted as the launcher's own trust says."""
        from . import project_editor
        pane = pane or self.active
        if entry is None and pane is self.active:
            chosen = pane.chosen()
            entry = chosen[0] if len(chosen) == 1 else None
        why = self.project_file_why(pane, entry, pane.chosen() if entry is None else [entry])
        if why is not None:
            self.message.setText(why)
            return None
        folder_entry = entry if entry is not None and entry.kind == "dir" else None
        relative = pane.path_of(folder_entry) if folder_entry is not None else pane.relative
        folder = pane.path_at(relative)
        if pane.remote():
            host = self.sandbox_host_name(pane.root)
        else:
            host = "local"
        return project_editor.open_for_folder(self.window(), self, self.sai, pane.root, relative, host, folder,
                                              shown=pane.path_at(relative).rstrip("/") + "/" + PROJECT_FILE)

    def new_file_dialog(self, pane=None):
        """Shift+F4: the name of a new empty file in the folder PANE (the active one) shows, then make_file."""
        pane = pane or self.active
        if pane.root is None:
            return False
        where = Chosen.of(pane, [])
        name, ok = QInputDialog.getText(self, tr("New file"), shown_as_text(tr(
            "Name of the new file in {folder}:", folder=printable(where.folder_text))))
        return bool(ok and name) and self.make_file(pane, name, where)

    def make_file(self, pane, name, where=None, edit=True):
        """An empty file NAME in the folder WHERE (a Chosen, taken before the name was asked; default: the one PANE
        shows): Root.make_file (O_EXCL, never through a link; 0600 where an agent may have written), selected once it
        is listed, and (EDIT) opened in the editor."""
        where = where or Chosen.of(pane, [])

        def made(_result, error):
            if error is not None:
                self.message.setText(printable(error))
                return False
            self.refresh_panes(pane if where.shown_in(pane) else None, [name])
            self.message.setText(tr("File {name} created.", name=printable(name)))
            if edit:
                relative = f"{where.relative}/{name}" if where.relative else name
                self.open_editor(where.root, relative, os.path.join(where.folder_text, name), "text")
            return True
        self.acting(where, lambda: self.make_file(pane, name, where, edit))
        return self.root_job(where.root, lambda _cancelled: where.root.make_file(where.relative, name,
                                                                                untrusted=where.untrusted),
                             made, tr("Creating the file {name}…", name=printable(name)))

    def chmod_dialog(self, pane=None):
        pane = pane or self.active
        entries = pane.chosen()
        if not entries:
            pane.waiting() or self.message.setText(tr("Select files or folders first."))
            return False
        chosen = Chosen.of(pane, entries)
        text, ok = QInputDialog.getText(self, tr("Permissions"),
                                        shown_as_text(tr("Mode (octal, e.g. 644 or 755) for {count} item(s):",
                                                         count=len(entries))),
                                        QLineEdit.EchoMode.Normal, f"{stat.S_IMODE(entries[0].mode):o}")
        if not ok or not text.strip():
            return False
        try:
            mode = int(text.strip(), 8)
        except ValueError:
            self.message.setText(tr("Not a permission mode: {mode}", mode=printable(text)))
            return False
        return self.chmod_items(chosen, mode)

    def chmod(self, pane, entries, mode):
        return self.chmod_items(Chosen.of(pane, entries), mode)

    def chmod_items(self, chosen, mode):
        """MODE for the items of CHOSEN (no set-ID or sticky bits where an agent may have written), through
        root_job. Typed for files and folders at once (as one octal mode: 644), a folder also gets the execute (search)
        bit wherever it may be read - chmod's X; the mode was set as it was, and nobody could enter the folders."""
        kinds = chosen.kinds if len(chosen.kinds) == len(chosen.items) else [None] * len(chosen.items)
        mixed = "dir" in kinds and any(kind != "dir" for kind in kinds)
        searchable = mode | (mode & 0o444) >> 2
        # (a sandbox's folder listed in a host folder of the human's - ~/projects/ws seen from ~/projects - is the
        # agent's itself: it got set-ID and sticky bits, only a folder shown inside it was refused them)
        # (their identities read in the job's thread: identities_reader)
        reader = None if getattr(chosen.root, "remote", False) else self.identities_reader()
        # (a remote system whose files count as an agent's by now - the box ticked after they were chosen: as one)
        special = not chosen.untrusted and not getattr(chosen.root, "agents", False)

        def work(cancelled):
            changed, problems = 0, []
            agents = frozenset(reader()) if reader is not None else frozenset()
            for (name, path), kind in zip(chosen.items, kinds):
                if cancelled():
                    problems.append(tr("Cancelled."))
                    break
                try:
                    chosen.root.chmod_entry(path, searchable if mixed and kind == "dir" else mode, special=special,
                                            **({"agents": agents} if agents else {}))
                    changed += 1
                except (OSError, ValueError) as exc:
                    problems.append(f"{printable(name)}: {printable(exc)}")
            return changed, problems

        def changed(result, error):
            count, problems = result if error is None else (0, [printable(error)])
            self.refresh_panes()
            self.last_report = [tr("Permissions of {count} item(s) changed.", count=count)] + problems
            if mixed and searchable != mode:
                self.last_report.append(tr("The folders got the execute (search) bit wherever they may be read "
                                           "({mode}): a mode for files and folders at once.", mode=f"{searchable:o}"))
            self.message.setText("\n".join(self.last_report))
            self.fixed(count == len(chosen.items))  # (a fix of a refusal: what was refused runs again)
            return count == len(chosen.items)
        self.fixing(chosen)
        return self.root_job(chosen.root, work, changed, tr("Changing the permissions of {count} item(s)…",
                                                            count=len(chosen.items)))

    # -- owners --

    def chown_dialog(self, pane=None, entries=None):
        pane = pane or self.active
        entries = pane.chosen() if entries is None else entries
        if not entries or pane.root is None:
            pane.waiting() or self.message.setText(tr("Select files or folders first."))
            return False
        return self.owner_of(Chosen.of(pane, entries))

    def owner_of(self, chosen):
        """Owner… for CHOSEN: this machine's at once; a remote system's once its login's IDs are read (in a thread:
        the dialog offers that system's, never this machine's user and groups)."""
        if not getattr(chosen.root, "remote", False):
            return self.ask_owner(chosen)
        return bool(background(chosen.root.login_ids, owner=self, timeout=30, done=lambda found, error: self.ask_owner(
            chosen, remote=tuple(found) if error is None and found else ())))

    def ask_owner(self, chosen, remote=None):
        """The owner and group for the items of CHOSEN (taken before the dialog opened), then chown_items. REMOTE: a
        remote system's ((uid, gid) of its login, or ())."""
        dialog = OwnerDialog(self, len(chosen.items), chosen.folders, **({} if remote is None else {"remote": remote}))
        # (freed once answered: each Owner… left its dialog behind, a child of the page as long as the window lived)
        if exec_dropped(dialog) != QDialog.DialogCode.Accepted:
            return False
        uid, gid, recursive = dialog.values()
        if uid is None or gid is None:
            self.message.setText(tr("Not a user or group ID: {value}", value=printable(
                (dialog.owner if uid is None else dialog.group).currentText())))
            return False
        if uid == -1 and gid == -1:
            return False
        return self.chown_items(chosen, uid, gid, recursive)

    def chown(self, pane, entries, uid=-1, gid=-1, recursive=False):
        """Give ENTRIES of PANE to UID and GID (yours, -1: unchanged), in a thread."""
        return self.chown_items(Chosen.of(pane, entries), uid, gid, recursive)

    def chown_items(self, chosen, uid=-1, gid=-1, recursive=False):
        root, items = chosen.root, chosen.items
        progress, sandbox = files.Progress(), chosen.sandbox

        def work(cancelled):
            done, problems = [], []
            for name, path in items:
                try:
                    done.append(root.chown_entry(path, uid, gid, recursive=recursive, cancelled=cancelled,
                                                 progress=progress))
                except files.Cancelled as exc:
                    done.append(getattr(exc, "partial", None) or files.Result())
                    problems.append(str(exc))
                    break
                except (OSError, ValueError) as exc:
                    done.append(getattr(exc, "partial", None) or files.Result())
                    problems.append(f"{printable(name)}: {printable(exc)}")
            return done, problems
        text = tr("Changing the owner of {count} item(s)…", count=len(items))
        self.fixing(chosen)
        started = self.run_job([root], work, lambda result, error: self.owned(result, error, sandbox), text)
        return self.follow(started, progress, text)

    def owned(self, result, error, sandbox, host=None):
        done, problems = result if error is None else ([], [])
        self.refresh_panes()
        lines = [tr("{count} file(s) and folder(s) changed.", count=sum(r.files for r in done))]
        skipped = [p for r in done for p in r.skipped]
        if skipped:
            lines.append(tr("not changed: {list}", list=", ".join(f"{printable(p)} ({printable(why)})"
                                                                   for p, why in skipped[:10])))
            if sandbox:
                lines.append(tr("What a rootless Podman sandbox wrote as another user can be taken back with "
                                "“Take ownership”."))
        lines += [printable(problem) for problem in problems]
        if error is not None:  # (the command's own refusal: its lines as they are, the ones that fix it offered)
            lines.append(files.printable_text(str(error)))
            problems = [str(error)]
        self.last_report = lines
        from . import ran
        # (what HOST's sandbox-ai said is that host's: its fix runs there - ran.py)
        with ran.handling([(time.monotonic(), host, ran.lines_of((1, "", str(error))))] if error is not None and host
                          else ran.HANDLED[-1] if ran.HANDLED else []):
            self.message.setText("\n".join(lines))
        self.fixed(not problems and not skipped and any(r.files for r in done))  # (files_denied: then it again)

    def podman_first(self, then):
        """True when Podman is missing on this computer and its install was offered instead (THEN once it ended
        well); False: Podman is there, or no fix is known (the action says what is missing, as before)."""
        import shutil
        from . import root_fix
        if shutil.which("podman"):
            return False
        try:
            fix = self.sai.module("fixes").tool_fix(["podman"])
        except Exception as exc:  # noqa: BLE001 - an older sandbox-ai: said by the action itself
            applog.swallowed("files_page", "podman_first: no tool fix known", exc)
            return False
        if not root_fix.runnable(fix):
            return False
        return bool(root_fix.run(self, self.sai, "local", fix["commands"], tr("Take ownership"),
                                 ended=lambda status: status == 0 and then(),
                                 what=tr("Podman was not found: taking ownership needs rootless Podman (podman "
                                         "unshare).")))

    def own_host(self, pane):
        """The host of `sandbox-ai hosts` whose files PANE shows (Take ownership… runs there: `sandbox-ai folder
        own`), else None."""
        if pane is None or pane.root is None or not pane.remote():
            return None
        return self.sandbox_host_name(pane.root)

    def own_on_host(self, pane, host):
        """Take ownership of what is selected in a sandbox folder of HOST: `sandbox-ai folder own --root FOLDER NAME...`
        there (it checks the folder is a sandbox's and runs podman unshare chown), in a thread."""
        entries = pane.chosen()
        if not entries:
            pane.waiting() or self.message.setText(tr("Select files or folders first."))
            return False
        return self.own_items(Chosen.of(pane, entries), host)

    def own_items(self, chosen, host=None, asked=False):
        """Take ownership of the items of CHOSEN: on HOST of sandbox-ai's (`folder own` there), else on this machine
        (podman unshare chown; without Podman its install first, then this - ASKED: no second question)."""
        if host is None:
            return self.own_here(chosen, asked)
        folder, names = chosen.folder_text, [name for name, _ in chosen.items]
        if not confirm(self, tr("Take ownership"), on_host(host, tr(
                "Make you the owner of {count} item(s) in {folder} and of everything in them? What the "
                "sandbox wrote as another user (one of your subordinate UIDs) becomes yours again "
                "(podman unshare chown); links are changed themselves, never followed.",
                count=len(names), folder=printable(folder))),
                tr("Take ownership"), details="\n".join(printable(name) for name in names)):
            return False
        sai = self.sai

        def work(_cancelled):
            status, out, err = sai.host_run(host, "folder", "own", "--root", folder, "--json", "--", *names, timeout=900)
            try:
                answer = json.loads(out)
            except (ValueError, RecursionError):
                answer = None
            if not isinstance(answer, dict):
                old = getattr(sai, "too_old_error", lambda *a: None)(host, (status, out, err), ("folder", "own"))
                # (what it said whole, with the lines that fix it: the line offers them - r6 F12)
                raise old if old is not None else ValueError(
                    files.printable_text((err or out).strip()[-1500:]) or f"exit status {status}")
            done = files.Result(files=int(answer.get("changed") or 0))
            done.skipped = [(str(item[0]), str(item[1])) for item in answer.get("skipped") or []
                            if isinstance(item, list) and len(item) == 2]
            return [done], [str(problem) for problem in answer.get("problems") or []]
        text = tr("Taking ownership of {count} item(s)…", count=len(names))
        self.fixing(chosen)
        started = self.run_job([chosen.root], work, lambda result, error: self.owned(result, error, False, host), text)
        return self.follow(started, None, text)

    def own_selected(self, pane=None, asked=False):
        """Make you the owner of what is selected in the sandbox pane, also of what the sandbox wrote as one of
        your subordinate UIDs (files.take_ownership: podman unshare chown), in a thread. Without Podman here: its
        install is offered (the doctor's fix, in a terminal tab), then this goes on (ASKED: no second question) -
        no "Podman was not found" per item (dead-end audit r2, A24)."""
        pane = pane or self.active
        host = self.own_host(pane)
        if host is not None:
            return self.own_on_host(pane, host)
        if pane.mode() != "sandbox" or pane.root is None:
            self.message.setText(tr("Taking ownership works only below a sandbox's folder."))
            return False
        entries = pane.chosen()
        if not entries:
            pane.waiting() or self.message.setText(tr("Select files or folders first."))
            return False
        return self.own_here(Chosen.of(pane, entries), asked, lambda: self.own_selected(pane, asked=True))

    def own_here(self, chosen, asked=False, later=None):
        """own_items on this machine. LATER(): how it goes on once Podman is installed (None: this, for CHOSEN)."""
        if not asked and self.podman_first(later or (lambda: self.own_here(chosen, asked=True))):
            return False
        if not asked and not confirm(self, tr("Take ownership"),
                       tr("Make you the owner of {count} item(s) in {folder} and of everything in them? What the "
                          "sandbox wrote as another user (one of your subordinate UIDs) becomes yours again "
                          "(podman unshare chown); links are changed themselves, never followed.",
                          count=len(chosen.items), folder=printable(chosen.folder_text)),
                       tr("Take ownership"), details="\n".join(printable(name) for name, _ in chosen.items)):
            return False
        root, items = chosen.root, chosen.items

        def work(cancelled):
            done, problems = [], []
            for name, path in items:
                try:
                    done.append(files.take_ownership(root, path, cancelled=cancelled))
                except files.Cancelled as exc:
                    problems.append(str(exc))
                    break
                except (OSError, ValueError) as exc:
                    problems.append(f"{printable(name)}: {printable(exc)}")
            return done, problems
        text = tr("Taking ownership of {count} item(s)…", count=len(items))
        self.fixing(chosen)
        started = self.run_job([root], work, lambda result, error: self.owned(result, error, False), text)
        return self.follow(started, None, text)
