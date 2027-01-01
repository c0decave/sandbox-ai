"""A part of files_page.py (see FILES_PAGE_PARTS: the parts run in its namespace, in order, as if their text stood in it). A mixin of FilesPage: the frame of the page."""
from __future__ import annotations


class FilesPageFrameMixin:
    """The frame of the Files page: its panes, roots, hosts, keys and listings (FilesPage)."""

    def __init__(self, sai, projects=lambda: []):
        super().__init__()
        self.sai, self.projects = sai, projects
        self.workspace_request = None  # the window: (host, path) for a running session (MainWindow.add_workspace_from)
        self.others, self.last_report = [], []
        self.listing_notes, self.before_listing = {}, ""  # (listing_says: the panes' "Listing…" notes, what they replaced)
        # {host folder: its path in the sandbox} of the running sandboxes and sessions (backend.sandbox_paths, read in
        # the background with the list of folders): Copy relative path and Copy path in the sandbox.
        self.sandbox_paths = {}
        self.sandbox_paths_at = None  # when they were read (monotonic; None: never - copy_path's "sandbox" form)
        # The running sessions of this machine with their workspaces and browsers (backend.browser_targets, read in the
        # background beside the paths): Open in the session's browser.
        self.browser_targets, self.browser_targets_at, self.browser_reading = [], None, False
        # {(st_dev, st_ino): folder} of the sandboxes' folders (keep_identities): read in threads - with the list of
        # folders and every listing -, never on the GUI thread (a folder on a file system that hangs held up the window);
        # those of the runs before kept in the app's state (kept_identities), with the day each was seen last
        self.identities, self.identity_days = kept_identities()
        # Connected remote systems ({key: remote.RemoteRoot}, in the sandbox pane's chooser) and how to reach them:
        # the ssh program (tests: a command that speaks SFTP), the known_hosts and ssh_config files (None: the user's).
        self.remotes, self.ssh_program, self.known_hosts, self.ssh_config = {}, "ssh", None, None
        # {name: the key of its connection in REMOTES} of sandbox-ai's hosts chosen by name in a pane (connect_host)
        self.host_keys = {}
        # The folders of the sandboxes on sandbox-ai's hosts (read_host_folders: one call per host, in threads): {name:
        # (state, [(kind, label, path)], why)} - "reading" (what was read before stays listed meanwhile), "listed",
        # "failed" (no answer in time: its section says so and why); a host whose sandbox-ai is older is left out (its
        # own entry still works). STALE: to be read once the page is shown (no SSH for a page nobody looks at).
        self.host_folders, self.host_tokens, self.hosts_stale = {}, {}, True
        # The question about an unknown host's keys open now (its target) and the keys that came while it was open
        # (trust_host: one question at a time).
        self.trusting, self.trust_waiting = None, []
        self.pending_start = None  # (host, folder) a terminal tab's "File manager" waits for (show_start)
        # The left pane's host shown once its sandboxes' folders come ((host, the place shown then), or None): its host
        # filter set to a host whose folders were still on their way (follow_target) - unless another was chosen since.
        self.follow_waiting = None
        # Whose sandboxes the left pane offers: all hosts, this machine or one of sandbox-ai's hosts - the Sandboxes
        # page's host, followed as the other pages follow it (ui.FOLLOWERS, host_choice.HostFollow); shown once there is
        # a host of sandbox-ai's.
        self.host_box = QComboBox()
        self.host_box.setAccessibleName(tr("Sandboxes from:"))
        self.host_box.setToolTip(tr("Whose sandboxes the left pane offers: of all hosts, of this machine or of one of "
                                    "sandbox-ai's hosts (their folders over SSH)"))
        self.host_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.host_box.addItem(tr("All hosts"), None)
        self.host_box.addItem(tr("This machine"), LOCAL_HOST)
        self.host_box.currentIndexChanged.connect(lambda _=0: self.host_filter_changed())
        self.follow_note = follow_note()
        # (host, [folders]) of the one sandbox an operator window's file manager shows (set_scope), or None: all.
        self.scope = None
        # This machine (the human's own): what the right pane shows first, and either pane when "This machine" is chosen.
        self.local = files.Root("/", label=tr("This machine"), sandbox=False)
        self.ranges = files.subordinate_ranges()
        self.message = plain_label(selectable=True, log="files")
        self.message.notice_once = True  # (a result's error colour holds until the page says something else: say_report)
        # Copied or cut items (Ctrl+C, Ctrl+X), what is dragged now, the editors and dialogs open.
        self.clipboard, self.drag, self.editors, self.dialogs = None, None, [], []
        # While a drag of this window goes on: what the status line says of what other programs get of it (DRAG_NOTE),
        # why the last drop was refused (DROP_REFUSED), whether a drop here took it (DROP_TAKEN) - start_drag.
        self.drag_note, self.drop_refused, self.drop_taken = None, None, False
        self.left = Pane(self, "sandbox")
        self.right = Pane(self, "host")
        self.active = self.left
        layout = QVBoxLayout(self)
        # "Sandboxes from:" stands above the pane it is for, the left one, inside its width (it stretched across the
        # page and stood above the right pane, beside that pane's own chooser: two host choosers on the right - user
        # report 2026-11-26). The right pane gets a gap of the same height, so the panes' rows stay level.
        self.host_row = QWidget()
        row = QHBoxLayout(self.host_row)
        row.setContentsMargins(0, 0, 0, 0)
        label = QLabel(tr("Sandboxes from:"))
        label.setBuddy(self.host_box)
        row.addWidget(label)
        row.addWidget(self.host_box, 1)
        row.addWidget(self.follow_note)
        self.host_gap = QWidget()
        self.left.layout().insertWidget(0, self.host_row)
        self.right.layout().insertWidget(0, self.host_gap)
        self.show_host_row(False)
        self.fill_host_box()
        # The two panes half and half (a width the human dragged, or the one the app kept from before, stays), in the
        # page's tree of panes (files_page_06_panes: split, moved, taken out into tabs and windows of their own).
        self.pane_order = []  # (the panes activated lately, the latest first: other())
        splitter = self.panes_init()
        self.keep_split = False  # True: a position moved by the human or kept by the app (state.splitter) wins
        splitter.splitterMoved.connect(lambda *_: setattr(self, "keep_split", True))
        # Below the panes the files docked into the page (file_dock.py: Dock in a file's window), one tab each; not there
        # while none is.
        from .file_dock import FileDock
        self.file_dock = FileDock(self)
        self.dock_split = QSplitter(Qt.Orientation.Vertical)
        self.dock_split.setChildrenCollapsible(False)
        self.dock_split.addWidget(self.pane_tabs)
        self.dock_split.addWidget(self.file_dock)
        self.dock_split.setStretchFactor(0, 1)
        self.dock_split.setStretchFactor(1, 1)
        self.file_dock.split = self.dock_split
        layout.addWidget(self.dock_split, 1)
        self.buttons = {
            "copy": button(tr("Copy (F5)"), tr("Copy the selected items into the other pane's folder"),
                           lambda: self.copy_selected()),
            "move": button(tr("Move (F6)"), tr("Move the selected items into the other pane's folder: copied, the "
                                               "source removed only when the copy is complete"),
                           lambda: self.copy_selected(move=True)),
            "mkdir": button(tr("New folder (F7)"), tr("Create a new folder in the "
                                                      "active pane"), lambda: self.mkdir_dialog()),
            "touch": button(tr("New file (Shift+F4)"), tr("Create a new empty file in the active pane and open it in "
                                                          "the editor"),
                            lambda: self.new_file_dialog()),
            "delete": button(tr("Delete (F8)"), tr("Delete the selected items (asks first)"),
                             lambda: self.delete_selected(), role="danger"),
            "rename": button(tr("Rename (F2)"), tr("Rename the selected item"), lambda: self.rename_dialog()),
            "chmod": button(tr("Permissions…"), tr("Change the permission bits (never set-ID or sticky bits in a "
                                                   "sandbox's folder)"), lambda: self.chmod_dialog()),
            "chown": button(tr("Owner…"), tr("Give the selected items to you or one of your groups"),
                            lambda: self.chown_dialog()),
            "own": button(tr("Take ownership…"), tr("Take back what a rootless Podman sandbox wrote as another user "
                                                    "(podman unshare chown)"), lambda: self.own_selected()),
        }
        self.replace = QCheckBox(tr("Replace existing files"))
        self.replace.setToolTip(tr("Without it, names that exist in the target are left alone; with it, you are "
                                   "asked before they are replaced"))
        for widget in self.buttons.values():  # a toolbar's actions: no focus from a click (it would look pressed)
            widget.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        layout.addWidget(flow(*self.buttons.values(), self.replace))
        # Copies (up to 1 GiB), moves, deletes and owner changes run in a thread with Cancel; one at a time.
        self.task = Task()
        self.task.changed.connect(self.running)
        # The search windows ({pane side: file_search_view.SearchDialog}): Ctrl+Shift+F anywhere in the page, the
        # panes' search buttons and their context menus.
        self.searches = {}
        QShortcut(QKeySequence("Ctrl+Shift+F"), self, context=Qt.ShortcutContext.WidgetWithChildrenShortcut,
                  activated=lambda: self.search_dialog())
        QShortcut(QKeySequence(PROJECT_FILE_KEY), self, context=Qt.ShortcutContext.WidgetWithChildrenShortcut,
                  activated=lambda: self.edit_project_file())
        # The keyboard's way to what a click reaches (Tab in a list swaps the panes, so neither the path bar nor the
        # chooser was on its chain): Ctrl+L the active pane's path bar, as in file managers (from there Tab and Shift+Tab
        # walk its buttons and the filter), Alt+F1 and Alt+F2 the left and the right pane's chooser.
        for keys, slot in (("Ctrl+L", lambda: self.focus_path()), ("Alt+F1", lambda: self.focus_chooser(self.left)),
                           ("Alt+F2", lambda: self.focus_chooser(self.right))):
            QShortcut(QKeySequence(keys), self, context=Qt.ShortcutContext.WidgetWithChildrenShortcut, activated=slot)
        self.task.cancel_button.clicked.connect(lambda *_: self.cancelling())
        self.job_roots = []  # the roots of the job running (Cancel interrupts a remote one's stalled request)
        layout.addWidget(self.task)
        layout.addWidget(self.message)
        self.host_failures = {}  # (what each host said when its folders were not read: said once - host_failed)
        self.denied_init(layout)  # (Permissions…, Owner…, Take ownership… below a refusal: files_denied)
        layout.addWidget(explanation(tr("Symbolic links are shown but never followed or copied; copies stop at {limit} "
                                        "MiB.", limit=files.LIMIT >> 20)))
        self.progress, self.progress_text = None, ""
        self.timer = QTimer(self)
        self.timer.setInterval(PROGRESS_INTERVAL)
        self.timer.timeout.connect(self.show_progress)
        self.refresh_roots()
        self.right.list()
        self.mark_active()
        follow_hosts(self, self.hosts_changed)  # a host added, renamed or removed on the Hosts page: here at once

    # -- the old page's names: the sandbox pane --

    @property
    def roots(self):
        return self.left.roots

    @property
    def table(self):
        return self.left.table

    @property
    def root(self):
        return self.left.root

    @property
    def relative(self):
        return self.left.relative

    @property
    def entries(self):
        return self.left.entries

    def go(self, relative, then=None):
        return self.left.go(relative, then)

    def up(self):
        self.left.up()

    def list(self, then=None):
        return self.left.list(then)

    def open_row(self, row, column=0):
        self.left.open_row(row, column)

    def entry_at(self, row):
        return self.left.entry_at(row)

    def chosen(self):
        return self.left.chosen()

    def path_of(self, entry):
        return self.left.path_of(entry)

    def choose_root(self):
        self.left.choose_root()

    def add_other(self):
        self.left.add_other()

    def showEvent(self, event):  # noqa: N802
        """Shown with its real width at last: the panes half and half, unless their division was moved or kept. The
        hosts' sandboxes' folders read now if they were not while it was hidden."""
        super().showEvent(event)
        if not self.keep_split:
            widgets.single_shot(0, self, self.halve)  # once the layout gave the splitter its width
        if self.hosts_stale:
            self.read_host_folders()

    def halve(self):
        if not isValid(self.split) or self.split is not self.main_tree.root or self.split.count() != 2:
            return  # (the panes were split or moved: their sizes are the human's)
        total = sum(self.split.sizes())
        if not self.keep_split and total > 0:
            self.split.setSizes([total - total // 2, total // 2])

    def refresh_roots(self, select=None, then=None):
        self.left.refresh_roots(select, then)

    def set_scope(self, host, folders):
        """The sandbox side of ONE sandbox (the operator window's file manager): FOLDERS of HOST listed alone - no
        other sandbox's, no host or remote system to choose there; the other side is this machine as always. What
        counts as an agent's files stays as everywhere (every sandbox's folders are still read for it)."""
        local = host in (None, LOCAL_HOST)
        self.scope = (LOCAL_HOST if local else host, [real_folder(f) if local else f for f in folders])
        self.show_host_row(False)
        self.left.other_button.hide()  # (its side shows this sandbox's folders, nothing else)
        self.left.ssh_button.hide()

    def in_scope(self, host, path):
        """PATH (a folder of HOST's sandboxes) is one the scope shows (always, without a scope)."""
        if self.scope is None:
            return True
        return host == self.scope[0] and (real_folder(str(path)) if host == LOCAL_HOST else path) in self.scope[1]

    @property
    def roots_reading(self):
        """The sandbox side's folders are being read (in the background)."""
        return getattr(self.left, "roots_reading", False)

    def show_start(self, host, folder, anywhere=False):
        """The left pane on a start's folder FOLDER (a terminal tab's "File manager"): on this machine its folder among
        the sandboxes' folders; on sandbox-ai's host HOST that folder of its sandboxes (`list --folders` there, read
        first when it has not been: selected once it came; a host that does not list it says so). ANYWHERE: a folder
        of HOST that is no sandbox's (a start's log folder, an MCP server's exchange folder): the host's own entry,
        at that folder."""
        if not folder:
            return False
        if anywhere and host not in (None, LOCAL_HOST):
            if host not in self.sandbox_hosts():
                self.message.setText(tr("{host} does not list {folder} among its sandboxes' folders.",
                                        host=printable(host), folder=printable(folder)))
                return True
            self.pending_start = None
            place = HOST_PREFIX + host
            self.left.after_connect = (place, "/".join(files.parts(folder.lstrip("/"))))
            if self.left.roots.currentData() == place:
                self.left.choose_root()
            else:
                self.left.show_places(select=place)
            return True
        if host in (None, LOCAL_HOST):
            self.pending_start = None
            wanted = real_folder(folder)

            def there():
                # A folder the sandboxes' list does not name (a session whose record names no workspace, one listed
                # under another path): opened as it is - never another sandbox's folder, the list's first, instead.
                # It is added to the list as a folder chosen (Other folder… does the same: the sandbox side, every file
                # in it an agent's) and shown.
                shown = self.left.root is not None and real_folder(str(self.left.root.path)) == wanted
                # (looked at in a thread, as refresh_roots does for the folders chosen: isdir of a folder on a file system
                # that hangs held up the window; one that does not answer is opened as it is, in the background)
                there = looked_up(("folder", wanted), lambda: os.path.isdir(wanted), RESOLVE_WAIT)
                if not shown and there is False:  # (said: the page was shown, and nothing else changed)
                    self.message.setText(tr("{path} is not there (any more): nothing to show.", path=printable(wanted)))
                if not shown and there is not False:
                    if not any(real_folder(str(entry[2])) == wanted for entry in self.others):
                        self.others.append(("other", "", wanted))
                    self.refresh_roots(select=wanted)
            self.refresh_roots(select=wanted, then=there)
            return True
        _state, roots, _why = self.host_folders.get(host, (None, [], None))
        if any(root[2] == folder for root in roots):
            self.pending_start = None
            self.left.show_places(select=host_folder(host, folder))
            return True
        if host not in self.sandbox_hosts():  # (removed from the hosts since the start: nothing would ever answer)
            self.pending_start = None
            self.message.setText(tr("{host} does not list {folder} among its sandboxes' folders.", host=printable(host),
                                    folder=printable(folder)))
            return True
        self.pending_start = (host, folder)
        self.message.setText(tr("Asking {host} for its sandboxes' folders…", host=printable(host)))
        self.read_host_folders()
        return True

    def set_project(self, path):
        """Show the current project's folder (its real path read as real_folder reads it: on a file system that hangs, the
        window waits no longer than a moment)."""
        self.refresh_roots(select=real_folder(path))

    # -- the panes --

    def other(self, pane):
        """The pane F5 and F6 copy and move into: the one activated last before PANE (of the page's own two, the other
        one)."""
        live = self.all_panes()
        for other in getattr(self, "pane_order", []):
            if other is not pane and other in live and isValid(other):
                return other
        return self.right if pane is self.left else self.left

    def folder_sources(self):
        """(the sandbox side's folders, the projects' and folders chosen as given): what sandbox_folders and
        resolve_folders take - read from the widgets, no file system asked (the GUI thread)."""
        # (the folders read last, also those the host filter does not list now: their files stay an agent's)
        listed = [str(path) for _kind, _label, path in self.left.sandbox_roots if path and str(path).startswith("/")]
        try:
            known = [str(entry[2]) for entry in [*self.projects(), *self.others]
                     if isinstance(entry, (tuple, list)) and len(entry) > 2 and entry[2]]
        except Exception as _exc:  # noqa: BLE001 - the list alone, as before
            applog.swallowed("files_page", "FilesPage.folder_sources: the list alone, as before", _exc)
            known = []
        return listed, known

    def sandbox_folders(self):
        """The folders an agent may write: those of the sandbox side's list, and the projects and folders chosen,
        known at once (the list is read in the background: until it came, every host folder counted as the host's
        own - a workspace opened in the host pane meanwhile kept the agent's exec bits and followed its links). Their
        real paths as read last in a thread (real_folder: never held up by a folder on a file system that hangs)."""
        listed, known = self.folder_sources()
        return list(dict.fromkeys(listed + [real_folder(path) for path in known]))

    def keep_identities(self, found):
        """FOUND ({(st_dev, st_ino): folder} of the sandboxes' folders, read in a thread) kept for the GUI thread - and
        those seen before stay: a sandbox's folder moved or renamed on this machine (by a rename: the same folder) is
        still the agent's, under its new name (it became the human's own: its links followed, its programs copied
        executable) - also when the app is started again: kept in the app's state with the day each was seen last
        (kept_identities; a listing in a moved one sees it too)."""
        day, changed = today(), False
        for identity, folder in (found or {}).items():
            if identity not in self.identities:
                self.identities[identity], changed = folder, True
            if self.identity_days.get(identity) != day:
                self.identity_days[identity], changed = day, True
        kept = app_state.current()
        if kept is not None and (changed or id(kept) != getattr(self, "identities_saved", None)):
            self.identities_saved = id(kept)  # (in each state at least once: one made after the page too)
            latest = sorted(self.identities, key=lambda identity: -self.identity_days.get(identity, 0))
            kept.set(IDENTITIES_KEY, [[*identity, self.identities[identity], self.identity_days.get(identity, day)]
                                      for identity in latest[:KEPT_IDENTITIES]])

    def identities_reader(self):
        """A function for a thread: the identities of the sandboxes' folders read now (resolve_folders, with the
        sources taken here on the GUI thread) and those kept (keep_identities)."""
        sources, kept = self.folder_sources(), dict(self.identities)

        def read():
            return {**kept, **resolve_folders(*sources)[1]}
        return read

    def below_sandbox(self, path):
        return self.sandbox_holding(path) is not None

    def sandbox_holding(self, path, unknown=None):
        """The outermost sandbox's folder that holds the absolute host PATH, by name or as the folder itself under
        another path (holding_folder: a bind mount of it), as it lies on PATH's way; or None. The folders on PATH's way
        are looked at in a thread (answered; on the GUI thread they held up the window): for one that does not answer
        (a file system that hangs) UNKNOWN, by default PATH itself - as a folder that lies in one."""
        if not path:
            return None
        folders, identities = self.sandbox_folders(), dict(self.identities)
        by_name = holding_folder(path, folders)  # (by the names alone: no file system asked)
        if by_name is not None or not identities:
            return by_name
        done, found = answered(lambda: holding_folder(path, folders, identities),
                               key=answer_key("holding", path, folders, identities))
        return found if done else path if unknown is None else unknown

    def held_now(self, path):
        """Whether a sandbox's folder of now holds the host PATH: by its path (sandbox_folders), or under another path by
        its identity as read now (resolve_folders, in a thread: answered) - not by one kept from before (keep_identities:
        a folder moved since, its sandbox gone; or a device and inode number met again by chance - a USB stick in
        place of another, the disks numbered anew after a reboot, the first folder of every fresh ext4 is inode 12).
        Not known in time: False - what a target is taken for where the human's is the safe side (transfer_items)."""
        folders, sources = self.sandbox_folders(), self.folder_sources()
        if holding_folder(path, folders) is not None:
            return True

        def look():
            known, identities = resolve_folders(*sources)
            return holding_folder(path, list(dict.fromkeys([*folders, *known])), identities) is not None
        done, found = answered(look, key=answer_key("held", path, folders, sources))
        return bool(done and found)

    def through_sandbox_link(self, path, limit=40):
        """Whether the absolute host PATH (as typed or given: not resolved) is resolved through a symbolic link that lies
        in a sandbox's folder (through_link, in a thread: answered - one that does not answer counts as through one).
        Only the path as typed was compared with the sandboxes' folders: through another path to the same folder, the
        agent's link was followed."""
        folders, identities = self.sandbox_folders(), dict(self.identities)
        done, found = answered(lambda: through_link(path, folders, identities, limit),
                               key=answer_key("through", path, folders, identities, limit))
        return found if done else True

    def remote_hosts(self):
        """The names of the other hosts (`sandbox-ai hosts`), as kept on this machine (no SSH)."""
        try:
            return sorted(self.sai.host_statuses(cached=True) or {})
        except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai, no hosts: none shown
            applog.swallowed("files_page", "FilesPage.remote_hosts: an older sandbox-ai, no hosts: none shown", _exc)
            return []

    # -- the sandboxes of sandbox-ai's hosts: their folders in the left chooser, whose are offered --

    def sandbox_hosts(self):
        """The names of sandbox-ai's hosts whose sandboxes' folders may be listed (remote_hosts, this machine and a name
        that could read as an option left out)."""
        return [name for name in self.remote_hosts() if name != LOCAL_HOST and valid_host(name) == name]

    def host_filter(self):
        """Whose sandboxes the left pane offers: None (all hosts), LOCAL_HOST or a host's name."""
        box = getattr(self, "host_box", None)
        return box.currentData() if box is not None and box.count() else None

    def fill_host_box(self):
        """All hosts, this machine and each host of `sandbox-ai hosts`; the choice stays while its host does (one that
        left: all hosts). Shown only when there is a host of sandbox-ai's; filled again only when the hosts changed."""
        names, box = self.sandbox_hosts(), self.host_box
        shown = [box.itemData(index) for index in range(2, box.count())]
        if shown != names:
            chosen = box.currentData()
            box.blockSignals(True)
            while box.count() > 2:
                box.removeItem(2)
            for name in names:
                box.addItem(printable(name), name)
            index = box.findData(chosen) if chosen is not None else 0
            box.setCurrentIndex(max(index, 0) if names else 0)
            box.blockSignals(False)
            if box.currentData() != chosen:
                self.host_filter_changed()
        self.show_host_row(bool(names))

    def show_host_row(self, on):
        """"Sandboxes from:" above the left pane, shown or not - with the right pane's gap of its height."""
        self.host_row.setVisible(on)
        self.host_gap.setFixedHeight(self.host_row.sizeHint().height())
        self.host_gap.setVisible(on)

    def host_filter_changed(self):
        """The left pane offers the sandboxes of the host chosen (by the human here, or as the Sessions page's host:
        HostFollow) - and shows that host's: what it shows stays when it is that host's, else that host's first
        sandbox's folder (this machine's: its first; a host's whose folders are on their way: the host itself until
        they come, then its first)."""
        self.follow_waiting = None
        left = getattr(self, "left", None)
        if left is None:
            return
        left.show_places(select=self.follow_target(self.host_filter()))

    def follow_target(self, host):
        """The entry of the left chooser to show for HOST chosen as whose sandboxes it offers: its first sandbox's
        folder. None: what it shows stays - HOST None (all hosts), what it shows is HOST's already, or HOST has no
        sandbox's folder (its section says so); while HOST's folders are on their way (or not read yet: the page was
        hidden), its first once they come, unless something else was chosen meanwhile (follow_waiting)."""
        left = self.left
        if host is None or host_of(left.place if left.root is not None else None) == host:
            return None
        if host == LOCAL_HOST:
            return left.sandbox_roots[0][2] if left.sandbox_roots else None
        state, roots, _why = self.host_folders.get(host, (None, [], None))
        if roots:
            return host_folder(host, roots[0][2])
        if state in (None, "reading") and host in self.sandbox_hosts():
            self.follow_waiting = (host, left.place)
        return None

    def read_host_folders(self):
        """The folders of the sandboxes on each of sandbox-ai's hosts, read again: one call per host
        (backend.host_file_roots), each in a thread of its own with a time limit - a host that does not answer holds up
        neither the window nor the list (its section says so once its time is up). What a host listed before stays
        listed while it is read anew. Only while the page is shown (hidden: once it is shown next)."""
        if not self.isVisible():
            self.hosts_stale = True
            return
        self.hosts_stale = False
        names = self.sandbox_hosts()
        reader = getattr(self.sai, "host_file_roots", None)
        for name in [name for name in self.host_folders if name not in names or reader is None]:
            del self.host_folders[name]
        for name in names if reader is not None else []:
            token = self.host_tokens[name] = self.host_tokens.get(name, 0) + 1
            _state, roots, _why = self.host_folders.get(name, (None, [], None))
            self.host_folders[name] = ("reading", roots, None)
            background(lambda name=name: reader(name, timeout=HOST_FOLDERS_WAIT), owner=self, work=False,
                       timeout=HOST_FOLDERS_WAIT * 1.5, what=f"the folders of {name}'s sandboxes",
                       done=lambda found, error, name=name, token=token: self.host_folders_read(name, token, found,
                                                                                               error))
        for pane in self.sandbox_panes():
            pane.show_places()

    def host_failed(self, name, error):
        """Host NAME's sandboxes' folders were not read (ERROR, new or another than before): said in the status line
        whole, with the fix of what the host said - Unlock…, its update, its SSH fix, the lines in a terminal there -
        or Try again; then they are read again. (The chooser's entry alone - greyed, the command in brackets - had
        nothing to press: audit r6 F9.)"""
        from . import ran
        why = tr("no answer within {seconds} s", seconds=HOST_FOLDERS_WAIT) if isinstance(error, TimeoutError) \
            else str(error)
        # (its words are that host's, whoever read them: the fix runs there - ran.py)
        with ran.handling([(time.monotonic(), name, ran.lines_of((1, "", why)))]):
            self.message.setText(tr("{host}: its sandboxes are not available", host=printable(name))
                                 + said_fix.bracketed(why, 1500))
        self.message.fix_runs(self.read_host_folders)
        if self.message.fix_entry() is None:
            self.message.offer(tr("Try again"), self.read_host_folders)

    def host_folders_read(self, name, token, found, error):
        """Host NAME's sandboxes' folders came (FOUND), or not (ERROR): its section of the left chooser anew."""
        if self.host_tokens.get(name) != token or name not in self.host_folders:
            return False  # (read again meanwhile, or the host is gone)
        if error is None and found is None:
            del self.host_folders[name]  # (its sandbox-ai is older: the host's own entry only)
        elif error is not None:
            why = tr("no answer within {seconds} s", seconds=HOST_FOLDERS_WAIT) if isinstance(error, TimeoutError) \
                else printable(error)[:300]
            applog.log("INFO", "files", f"the folders of {name}'s sandboxes: not read ({applog.redact(why)})")
            before = self.host_failures.get(name)
            self.host_folders[name] = ("failed", [], why)
            self.host_failures[name] = str(error)
            if before != str(error) and not self.task.running:
                self.host_failed(name, error)
        else:
            self.host_folders[name] = ("listed", list(found), None)
        if error is None:
            self.host_failures.pop(name, None)
        waiting, self.follow_waiting = self.follow_waiting, None
        select = None
        pending = getattr(self, "pending_start", None)
        if pending is not None and pending[0] == name:  # a terminal tab's "File manager" waited for this host
            self.pending_start = None
            if any(root[2] == pending[1] for root in self.host_folders.get(name, (None, []))[1]):
                self.left.show_places(select=host_folder(name, pending[1]))
                self.message.setText("")
                return True
            self.message.setText(tr("{host} does not list {folder} among its sandboxes' folders.",
                                    host=printable(name), folder=printable(pending[1])))
        if waiting is not None and waiting[0] == name and self.host_filter() == name and \
                self.left.place == waiting[1] and self.host_folders.get(name, (None, []))[1]:
            select = host_folder(name, self.host_folders[name][1][0][2])  # (the host's first, as it was followed)
        elif waiting is not None and waiting[0] != name:
            self.follow_waiting = waiting
        self.left.show_places(select=select)
        return True

    def host_sections(self, hosts=None):
        """[(heading, [(text, data, tooltip, enabled)])] of the sandboxes' folders of each of sandbox-ai's hosts (HOSTS:
        a set of the hosts' whose alone; None: all) for the left chooser: "lab: Running sandbox NAME: workspace
        (/path)", or a note while they are read the first time, when none runs or is kept there, or when the host did
        not answer (and why)."""
        sections = []
        for name in sorted(self.host_folders):
            if hosts is not None and name not in hosts:
                continue
            state, roots, why = self.host_folders[name]
            host = printable(name)
            tip = tr("A sandbox's folder on {host}: its files over SSH and SFTP; they count as an agent's", host=host)
            items = with_lines(roots, lambda kind, label, path: (
                tr("{host}: {folder}", host=host, folder=root_title(kind, label, path)), host_folder(name, path), tip,
                True))
            if state == "failed":
                items = [(tr("{host}: its sandboxes are not available ({why})", host=host, why=why), None, why, False)]
            elif not items:
                items = [(tr("{host}: reading its sandboxes…", host=host) if state == "reading" else
                          tr("{host}: no sandbox runs or is kept there", host=host), None, None, False)]
            sections.append((tr("Sandboxes on {host}", host=host), items))
        return sections

    def hosts_changed(self):
        """The list of sandbox-ai's hosts changed (the Hosts page, the hosts file): the host filter, both choosers'
        places and the hosts' sandboxes' folders anew (read now while the page is shown, else once it is)."""
        self.fill_host_box()
        for pane in self.host_panes():
            pane.show_places()
        self.read_host_folders()
        if not self.isVisible():
            names = self.sandbox_hosts()
            for name in [name for name in self.host_folders if name not in names]:
                del self.host_folders[name]
            for pane in self.sandbox_panes():
                pane.show_places()

    def mark_active(self):
        for pane in self.all_panes():
            font = pane.title.font()
            font.setBold(pane is self.active)
            pane.title.setFont(font)
        for tree in getattr(self, "pane_trees", ()):
            tree.mark()  # (the border of the active pane, while a tree has more than one)
        # (not while a job runs: a focus change re-enabled it, which running() had switched off)
        busy = getattr(self, "task", None) is not None and self.task.running
        # (a sandbox's folder here, or the files of one of sandbox-ai's hosts: `sandbox-ai folder own` there checks it)
        set_enabled(self.buttons["own"], (self.active.mode() == "sandbox" or self.own_host(self.active) is not None)
                    and not busy, tr("Taking ownership works only below a sandbox's folder."))
        set_enabled(self.buttons["chown"], not busy)

    def activate(self, pane):
        self.active = pane
        order = getattr(self, "pane_order", None)
        if order is not None and (not order or order[0] is not pane):
            self.pane_order = [pane, *(other for other in order if other is not pane)][:pane_tree.LEAVES_MAX * 2]
        self.mark_active()

    def focus_path(self, pane=None):
        """The path bar of PANE (default: the active one) has the keyboard, its text selected."""
        pane = pane or self.active
        self.activate(pane)
        pane.path.setFocus(Qt.FocusReason.ShortcutFocusReason)
        pane.path.selectAll()
        return pane.path

    def focus_chooser(self, pane):
        """The chooser of PANE has the keyboard (Alt+Down or the arrows choose in it)."""
        self.activate(pane)
        pane.roots.setFocus(Qt.FocusReason.ShortcutFocusReason)
        return pane.roots

    def eventFilter(self, watched, event):  # noqa: N802
        # Events reach the filter while the panes are still being built: the panes are looked up, not assumed.
        pane = getattr(watched, "pane", None) if isinstance(watched, FileTable) else None
        if pane is not None and (not isValid(pane) or getattr(pane, "table", None) is not watched):
            pane = None
        if pane is None:
            return super().eventFilter(watched, event)
        if event.type() == QEvent.Type.FocusIn:
            self.activate(pane)
        elif event.type() == QEvent.Type.ShortcutOverride and self.is_key(event.key(), event.modifiers()):
            event.accept()  # the list's keys (Ctrl+C copies files here): before any shortcut of the window
            return True
        elif event.type() == QEvent.Type.KeyPress and self.key(pane, event.key(), event.modifiers()):
            return True
        return False

    def is_key(self, key, modifiers):
        """Whether KEY with MODIFIERS means something in a pane's list (see key())."""
        Key, plain = Qt.Key, modifiers & ~Qt.KeyboardModifier.KeypadModifier
        control = bool(plain & Qt.KeyboardModifier.ControlModifier)
        if control:
            # Ctrl alone: with Shift or Alt it is the window's (Ctrl+Shift+X: the emergency stop of every sandbox) -
            # but Ctrl+Shift+C, Copy relative path. (macOS: Cmd+Backspace, Delete.)
            if key == Key.Key_C and plain & Qt.KeyboardModifier.ShiftModifier and \
                    not plain & Qt.KeyboardModifier.AltModifier:
                return True
            return not plain & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.AltModifier) and \
                key in (Key.Key_A, Key.Key_C, Key.Key_R, Key.Key_V, Key.Key_X, *((Key.Key_Backspace,) if MACOS else ()))
        if key == Key.Key_F10:
            return bool(plain & Qt.KeyboardModifier.ShiftModifier)  # (F10 alone: the window's)
        return key in (Key.Key_F2, Key.Key_F3, Key.Key_F4, Key.Key_F5, Key.Key_F6, Key.Key_F7, Key.Key_F8,
                       Key.Key_Delete, Key.Key_Backspace, Key.Key_Return, Key.Key_Enter)

    def key(self, pane, key, modifiers=Qt.KeyboardModifier.NoModifier):
        """Do what KEY means in PANE's list; True if it meant something."""
        Key = Qt.Key
        control = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
        alt = bool(modifiers & Qt.KeyboardModifier.AltModifier)
        shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        if control and shift and not alt and key == Key.Key_C:
            self.activate(pane)
            if not pane.waiting():
                self.copy_path(pane, form="relative")
            return True
        if control and (shift or alt) and key in (Key.Key_A, Key.Key_C, Key.Key_R, Key.Key_V, Key.Key_X):
            return False  # the window's keys (Ctrl+Shift+X: the emergency stop), never the list's
        if MACOS and control and not (shift or alt) and key == Key.Key_Backspace:
            key, control = Key.Key_Delete, False  # Cmd+Backspace: Delete, as in the Finder (it went up a folder)
        self.activate(pane)
        changing = (Key.Key_F2, Key.Key_F5, Key.Key_F6, Key.Key_F7, Key.Key_F8, Key.Key_Delete)
        new_file = key == Key.Key_F4 and shift  # Shift+F4: a new file (F4 alone edits the current one)
        if self.task.running and (key in changing or new_file or (control and key == Key.Key_V)):
            # Its buttons are greyed out meanwhile: so are its keys (a rename or a new folder in the middle of a copy
            # or move would change what it works on).
            self.message.setText(tr("Wait until the copy, move or delete running now has finished (or cancel it)."))
            return True
        entries = (Key.Key_Return, Key.Key_Enter, Key.Key_F2, Key.Key_F3, Key.Key_F4, Key.Key_F5, Key.Key_F6,
                   Key.Key_F8, Key.Key_Delete)
        if (key in entries and not new_file or (control and key in (Key.Key_C, Key.Key_X))) and pane.waiting():
            return True  # the rows are the folder's before (the new one's listing is on its way)
        if key in (Key.Key_Tab, Key.Key_Backtab) and not control:
            # (the next pane of its tree - of the page's own two, the other one; Shift+Tab the one before)
            tree = self.tree_of(pane) if hasattr(self, "pane_trees") else None
            leaves = tree.leaves() if tree is not None else []
            if len(leaves) > 1 and tree.frame_of(pane) in leaves:
                at = leaves.index(tree.frame_of(pane))
                going = leaves[(at + (-1 if key == Key.Key_Backtab else 1)) % len(leaves)].content
            else:
                going = self.other(pane)
            going.table.setFocus(Qt.FocusReason.TabFocusReason)
            self.activate(going)
        elif key in (Key.Key_Return, Key.Key_Enter) and alt:
            self.properties(pane)
        elif key in (Key.Key_Return, Key.Key_Enter):
            pane.open_row(pane.table.currentRow())
        elif key == Key.Key_Backspace:
            pane.up()
        elif key == Key.Key_F3:
            self.open_current(pane, read_only=True)
        elif new_file:
            self.new_file_dialog(pane)
        elif key == Key.Key_F4:
            self.open_current(pane)
        elif key == Key.Key_F5:
            self.copy_selected(pane)
        elif key == Key.Key_F6:
            self.copy_selected(pane, move=True)
        elif key == Key.Key_F7:
            self.mkdir_dialog(pane)
        elif key in (Key.Key_F8, Key.Key_Delete):
            self.delete_selected(pane)
        elif key == Key.Key_F2:
            self.rename_dialog(pane)
        elif key == Key.Key_F10 and shift:
            row = pane.table.currentRow()
            rect = pane.table.visualRect(pane.table.model().index(row, 0)) if row >= 0 else None
            self.context_menu(pane, rect.center() if rect is not None else QPoint(8, 8))
        elif key == Key.Key_A and control:
            pane.select_all()
        elif key == Key.Key_R and control:
            pane.list()
        elif key == Key.Key_C and control:
            self.copy_items(pane)
        elif key == Key.Key_X and control:
            self.copy_items(pane, cut=True)
        elif key == Key.Key_V and control:
            self.paste(pane)
        else:
            return False
        return True

    def listing_says(self, pane, text, ended=False):
        """What the listing of PANE says in the message line: TEXT ("Listing…" while it is on its way; once it ENDED, why
        it could not be listed, or None: nothing). The page's own message - the report of the job that just ended, which
        lists both panes again - stays: a "Listing…" note gives it back when it goes (it went with the note: what was
        skipped, what lost its executable bit, unsaid), and what a listing says comes after it (the other pane's
        folder, deleted, fell back to HOME, and its "No such file" took the report's place)."""
        notes, current = self.listing_notes, self.message.text()
        mine = notes.pop(pane, None)
        if current not in notes.values() and current != mine:
            self.before_listing = current  # (the page's own message, not a note)
        if not ended:
            notes[pane] = text
            self.message.setText(text)
            return
        if mine is not None and current != mine:
            mine = None  # (said something else meanwhile: it stays)
        if mine is None and text is None:
            return
        kept = [note for other, note in notes.items() if other.listing is not None]
        if mine is not None:
            base = kept[-1] if kept else self.before_listing
        else:
            base = current if current not in notes.values() else self.before_listing
        report = "\n".join(self.last_report)
        # (the report given back keeps its error colour: say_report)
        level = getattr(self, "report_level", None) if base and base == report else None
        if text is None:
            widgets.set_notice(self.message, base, level) if level else self.message.setText(base)
        elif base and base == report:
            widgets.set_notice(self.message, f"{base}\n{text}", level) if level else \
                self.message.setText(f"{base}\n{text}")
        else:
            self.message.setText(text)

    def say_report(self, lines, problems=()):
        """A job's result in the status line (and last_report): LINES (what was done), PROBLEMS (what failed, each a
        line of LINES or not) first and in the error colour - the user 2026-12-16: the real error first, highlighted
        (a delete, a change of permissions or owners, a copy said "1 file(s) ... deleted." and the failure below it,
        in the plain colour)."""
        problems = [str(problem) for problem in problems if str(problem or "").strip()]
        shown = [*problems, *(line for line in lines if line not in problems)]
        self.last_report, self.report_level = shown, "error" if problems else None
        widgets.set_notice(self.message, "\n".join(shown), self.report_level)
        return shown

    def refresh_panes(self, pane=None, select=()):
        """List both panes again; SELECT (names) in PANE once its listing is shown."""
        def shown(side):
            # (a name the quick filter leaves out is not in the rows: a folder made, a file made or a name given that the
            # filter's text does not match was "selected" among rows without it - the filter is emptied then, as
            # Show in folder of the search does)
            if side.quick.text() and not all(side.quick_matches(name) for name in select):
                side.quick.clear()
            side.select(select)
        for side in self.all_panes():
            side.list(then=(lambda _listed, side=side: shown(side)) if side is pane and select else None)

    # -- background work --

    def running(self, busy):
        for widget in self.buttons.values():
            widget.setEnabled(not busy)
        if not busy:
            self.timer.stop()
            self.progress = None
            self.mark_active()

    def root_job(self, root, work, done, text):
        """WORK(cancelled) on ROOT, then DONE(result, error) on the GUI thread: at once for a local root, as the job of
        the page's Task for a remote one (its busy bar and Cancel; a request that stalls is interrupted once Cancel
        was pressed and INTERRUPT_AFTER passed). Returns DONE's result for a local root; for a remote one whether the
        job began (one at a time, as copies are). Never while a job runs: a rename, a new folder or the permissions
        asked for before it began (their dialogs block nothing) changed what a copy or move was working on."""
        if self.task.running:
            self.taken(False)
            self.message.setText(tr("Wait until the copy, move or delete running now has finished (or cancel it)."))
            return False
        if not getattr(root, "remote", False):
            # (a step on a file system that hangs goes on as the page's job: its buttons greyed out - a copy or a delete
            # started meanwhile worked on what it changes - and Cancel, which gives the page back)
            stop = threading.Event()

            def slow(ended):
                self.denied_next = self.denied_taken  # (the same step, as the page's job: what it said it works in)
                return self.run_job([root], lambda cancelled: ended(lambda: cancelled() and (stop.set() or True)),
                                    done, text)
            self.taken()
            return local_step(lambda: work(stop.is_set), done, self, slow=slow)
        started = self.run_job([root], work, done, text)
        if not started:
            self.message.setText(tr("Wait until the copy, move or delete running now has finished (or cancel it)."))
        return started

    def run_job(self, roots, work, done, text):
        """WORK(cancelled) as the page's Task (one at a time; Cancel), on ROOTS: those of them on a remote system have
        their stalled request interrupted after Cancel (cancelling). (Only root_job named its roots: Cancel of a copy,
        move or delete with a remote side waited for the request's timeout, or interrupted another job's connection.)"""
        started = self.task.thread(work, done, text, cancellable=True)
        if started:
            self.job_roots = [root for root in roots if root is not None]
        self.taken(bool(started))  # (the folder this job said it works in: what a refusal of permissions is about)
        return started

    def cancelling(self):
        """Cancel was pressed: a remote job that has not stopped after INTERRUPT_AFTER has its stalled request
        interrupted (that connection ends; SSH… connects again)."""
        roots = [root for root in getattr(self, "job_roots", []) if getattr(root, "remote", False)]
        if not roots:
            return
        running = self.task.call

        def interrupt():
            if self.task.running and self.task.call is running:
                for root in roots:
                    root.sftp.interrupt()
        widgets.single_shot(INTERRUPT_AFTER, self, interrupt)

    def follow(self, started, progress, text):
        """Show PROGRESS of the job that STARTED with TEXT in the task's line."""
        if started:
            self.progress, self.progress_text = progress, text
            self.timer.start()
        else:
            # (whatever the job running is - a delete, a permission change of Properties: "Another copy still runs." was
            # said of a copy there was none of)
            self.message.setText(tr("Wait until the copy, move or delete running now has finished (or cancel it)."))
        return started

    def show_progress(self):
        progress = self.progress
        if progress is None or not self.task.running or self.task.cancel_event.is_set():
            return
        self.task.label.setText(tr("{text} {count} file(s) and folder(s), {size}", text=self.progress_text,
                                   count=progress.count, size=files.size_text(progress.bytes)))
