"""A part of files_page.py (see FILES_PAGE_PARTS: the parts run in its namespace, in order, as if their text stood in it). One pane of the page (Pane) and the owner dialog."""
from __future__ import annotations


class Pane(QWidget):
    """One side: a folder below a root, its list and its path bar. SIDE "sandbox" (roots to choose from) or
    "host" (this machine, Root("/") walked down to the folder shown)."""

    def __init__(self, page, side):
        super().__init__()
        self.page, self.side = page, side
        self.root, self.relative, self.entries, self.by_name = None, "", [], {}
        self.list_token = 0  # the newest listing: one that comes back after another began is dropped
        self.listing = None  # the token of the listing on its way, or None
        # A drop onto the chooser waiting for the place chosen after it to be shown (FilesPage.drop_at_place), or None.
        self.pending_drop = None
        # Counts what the human chose here (chosen_by_hand): a connection made for this pane shows itself in it only while
        # the count is what it was when the connection was asked for (FilesPage.connected).
        self.wanted = 0
        self.on_way = {}  # the listings on their way, by what they list: {key: {root, waiters, began}} (Pane.list)
        # What the chooser shows now (its data: a sandbox's folder, LOCAL, a host, a remote system) - a host chosen that
        # is not connected yet leaves it showing this until it is (choose_root); this machine's folder shown last.
        self.place, self.local_relative = None, host_relative(os.path.realpath(os.path.expanduser("~")))
        # The sandbox side's folders of this machine as read last ([(kind, label, path)]: refresh_roots) - what its
        # chooser lists under them, and what folder_sources takes for the sandboxes' folders (also those a host
        # filter does not list now: their files stay an agent's).
        self.sandbox_roots = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        top = self.top = QHBoxLayout()
        # Its title is its grip (pane_tree.TitleGrip): dragged onto another pane it moves there, a click has the pane's
        # commands (FilesPage.pane_entries).
        self.pane_origin = None  # (out in a tab or window of its own: where it came from - FilesPage.put_back)
        self.title = self.grip = pane_tree.TitleGrip(tr("Sandbox") if side == "sandbox" else tr("Files on:"))
        top.addWidget(self.title)
        # Where the pane lists: the left one a sandbox's folder (or a project's, one chosen), the right one this
        # machine - and either of them this machine, one of sandbox-ai's hosts by name or a remote system (SSH…).
        self.roots = QComboBox()
        self.roots.setAccessibleName(tr("Folder of a sandbox") if side == "sandbox" else tr("Where this pane lists"))
        self.title.setBuddy(self.roots)
        # (its entries' length never widens the page: a host's long address made it wider than a small screen - both
        # panes' rows fit 900 px in German and Finnish; its least width is characters of its font, never pixels: 190 px
        # beside Finnish "Hiekkalaatikko" made the page 910 px)
        self.roots.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.roots.setMinimumContentsLength(12 if side == "sandbox" else 5)
        self.roots.currentIndexChanged.connect(lambda _=0: self.chosen_by_hand())
        self.roots.setToolTip(safe_tooltip(tr("Choose what this pane lists ({shortcut}; Alt+Down opens the list)",
                                              shortcut=key_text("Alt+F1" if side == "sandbox" else "Alt+F2"))))
        # Files dropped onto it go to a place chosen after the drop (FilesPage.chooser_drop: its places and recent
        # folders).
        self.roots.setAcceptDrops(True)
        top.addWidget(self.roots, 1)
        if side == "sandbox":
            top.addWidget(nav_button(tr("Refresh"), tr("Look for sandboxes and sessions again"), self.refresh_roots,
                                     "refresh"))
            self.other_button = nav_button(tr("Other folder…"), tr("Browse another folder as an agent's"),
                                           self.add_other)
            top.addWidget(self.other_button)
        self.ssh_button = nav_button(tr("SSH…"), tr("Browse a remote system over SSH and SFTP in this pane (keys and "
                                                    "your ssh-agent only)"), lambda: self.page.remote_dialog(self))
        top.addWidget(self.ssh_button)
        if side == "host":
            self.root, self.relative, self.place = page.local, self.local_relative, LOCAL
            self.roots.blockSignals(True)
            self.fill()
            self.roots.setCurrentIndex(max(0, self.roots.findData(LOCAL)))
            self.roots.blockSignals(False)
        layout.addLayout(top)
        where = QHBoxLayout()
        where.addWidget(nav_button(tr("Up"), tr("The folder above (Backspace, Alt+Up)"), self.up, "up"))
        # (beside Up in both panes - where each lists: this machine's HOME, a remote system's, a sandbox folder's top)
        where.addWidget(nav_button(tr("Home"), tr("HOME of what the pane shows - this machine or a remote system -, or the top of a sandbox's folder "
                                       "(Alt+Home)"), self.home, "home"))
        self.path = QLineEdit()
        self.path.setAccessibleName(tr("Folder"))
        self.path.setToolTip(safe_tooltip(tr("Type a folder and press Enter; files dropped here go into the folder "
                                             "shown. {shortcut} gets here.", shortcut=key_text("Ctrl+L"))))
        self.path.returnPressed.connect(self.go_path)
        # The folders visited lately, most recent first: SANDBOX [(root path, relative)], kept while that root is in
        # the chooser; HOST [absolute path], kept in the app's state across restarts. Their menu opens from the arrow
        # at the end of the path field or with Alt+Down in it (in the field: a button beside it made the page too
        # wide for a small screen in German).
        self.recent = [] if side == "sandbox" else self.kept_recent()
        self.recent_menu = QMenu(self.path)
        self.recent_menu.setAccessibleName(tr("Recently visited folders"))
        self.recent_menu.aboutToShow.connect(self.fill_recent_menu)
        self.recent_action = self.path.addAction(self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowDown),
                                                 QLineEdit.ActionPosition.TrailingPosition)
        self.recent_action.setToolTip(tr("Folders visited recently in this pane, the latest first (Alt+Down)"))
        self.recent_action.triggered.connect(lambda *_: self.show_recent())
        for arrow in self.path.findChildren(QToolButton):  # (the field's own button: an icon, no text to cut off)
            if arrow.defaultAction() is self.recent_action:
                arrow.setAccessibleName(tr("Recent"))
        self.path.installEventFilter(self)  # Alt+Down
        where.addWidget(self.path, 1)
        where.addWidget(nav_button(tr("Refresh"), tr("List the folder again ({shortcut})", shortcut=key_text("Ctrl+R")),
                                   self.list, "refresh"))
        # The search below the folder shown (file_search_view.py): names with wildcards, content (Ctrl+Shift+F).
        where.addWidget(nav_button(tr("Search…"), tr("Search this folder and its subfolders: names with wildcards, "
                                                     "optionally the content ({shortcut})", shortcut=key_text("Ctrl+Shift+F")),
                                   lambda: self.page.search_dialog(self), "search"))
        layout.addLayout(where)
        # The Name takes the room. A ModelTable: a folder of 20,000 entries is shown in one step.
        self.table = table([tr(column) for column in COLUMNS], multi=True, stretch=0, many=True,
                           compact=(1, 2, 3, 5, 6), view=FileTable)
        self.table.pane = self
        self.table.setAccessibleName(tr("Files of the sandbox") if side == "sandbox" else tr("Files of the right pane"))
        self.table.setTabKeyNavigation(False)
        # Always there: a scroll bar coming and going with the length of a folder would change the list's width, and
        # with it the columns', at every change of folder.
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.table.cellDoubleClicked.connect(self.open_row)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(lambda point: page.context_menu(self, point))
        self.table.installEventFilter(page)
        self.shown = None  # the folder the list shows (relative): another one is shown from its top
        self.seed_columns()
        # The quick filter (user 2026-11-19): the rows narrowed to the names holding what is typed (* and ?: wildcards);
        # what it leaves out is not in the list, so nothing acts on it. Ctrl+F gets here, Escape empties it.
        quick_row = QHBoxLayout()
        quick_row.setContentsMargins(0, 0, 0, 0)
        self.quick = QLineEdit()
        self.quick.setClearButtonEnabled(True)
        self.quick.setPlaceholderText(tr("Filter names…"))
        self.quick.setAccessibleName(tr("Filter names"))
        self.quick.setToolTip(safe_tooltip(tr("Only the names that hold this text ({shortcut}; * and ? as wildcards; "
                                              "Escape empties it)", shortcut=key_text("Ctrl+F"))))
        self.quick.textChanged.connect(lambda _text: self.show_rows())
        self.quick.installEventFilter(self)
        quick_row.addWidget(self.quick, 1)
        self.quick_count = plain_label(role="secondary", word_wrap=False)
        self.quick_count.hide()
        quick_row.addWidget(self.quick_count)
        layout.addLayout(quick_row)
        self.full_rows = None  # what the last listing found, before the quick filter: show_rows
        layout.addWidget(self.table, 1)
        # The free space of the file system of the folder shown (read with each listing: after a change of folder and
        # after every copy, move or delete).
        self.space = plain_label(role="secondary", word_wrap=False)
        self.space.setAccessibleName(tr("Free space"))
        layout.addWidget(self.space)
        # A remote system's files (either pane): an agent's or the human's own (RemoteRoot.agents) - on for
        # sandbox-ai's hosts, where sandboxes run and their agents may have written any file (FilesPage.connected);
        # turned off only after a question (agents_chosen).
        self.agents_box = QCheckBox(tr("An agent's files"))
        self.agents_box.setToolTip(tr("Treat the files of this remote system as an agent's: copied to this machine "
                                      "they are never executable and files that tools run are named; no set-ID or "
                                      "sticky bit is set there. On for sandbox-ai's hosts, where sandboxes run."))
        self.agents_box.setAccessibleName(tr("An agent's files"))
        self.agents_box.toggled.connect(self.agents_chosen)
        self.agents_box.hide()
        layout.addWidget(self.agents_box)
        self.note = plain_label(role="secondary")
        self.note.hide()
        layout.addWidget(self.note)
        # Up and Home by key anywhere in the pane (Backspace too, in its list).
        context = Qt.ShortcutContext.WidgetWithChildrenShortcut
        QShortcut(QKeySequence("Alt+Up"), self, context=context, activated=self.up)
        QShortcut(QKeySequence("Alt+Home"), self, context=context, activated=self.home)
        QShortcut(QKeySequence("Ctrl+F"), self, context=context, activated=self.focus_quick)
        # The pane the toolbar's buttons act on (bold): also the one whose path field, chooser or buttons were used last
        # (a folder typed in the right pane's path field, then New folder: it was made in the left pane, the one whose
        # list had the keyboard before).
        for widget in (self.path, self.roots):
            widget.installEventFilter(self)
        for widget in self.findChildren(QPushButton):
            widget.pressed.connect(lambda: self.page.activate(self))

    def changeEvent(self, event):  # noqa: N802
        """Another look (theme): the buttons' glyphs in its text colour."""
        super().changeEvent(event)
        repaint_glyphs(self, event)

    def seed_columns(self):
        """Fit the columns to rows of the widths they will mostly need (SEED_ROW, in the app's language) before the
        first folder is listed: later folders hardly ever widen a column, so the list does not jump."""
        kinds = max((tr(kind) for kind in KINDS.values()), key=len)
        try:
            group = group_name(os.getgid())
        except Exception as _exc:  # noqa: BLE001 - only a width
            applog.swallowed("files_page", "Pane.seed_columns: only a width", _exc)
            group = "groupname"
        row = list(SEED_ROW)
        row[1], row[5] = kinds, max([row[5], f"{user_name(os.getuid())}:{group}"], key=len)
        fill(self.table, [row], keys=[""])
        fill(self.table, [])

    # -- where --

    def path_text(self):
        return self.path_at(self.relative)

    def path_at(self, relative):
        """The absolute path (shown) of the folder RELATIVE of this pane."""
        if self.root is None:
            return ""
        if self.mode() != "sandbox":
            return "/" + relative
        return self.root.path + ("/" + relative if relative else "")

    def remote(self):
        """Whether the pane shows a remote system (remote.RemoteRoot: its root is the remote "/")."""
        return bool(getattr(self.root, "remote", False))

    def mode(self):
        """What the pane shows: "remote" (a remote system: remote.RemoteRoot), "host" (this machine, the human's own:
        the page's Root("/"), walked down to the folder shown) or "sandbox" (a sandbox's folder, a project's, one
        chosen - an agent may have written everything below it). Without a root: as its side starts."""
        if self.remote():
            return "remote"
        if self.root is None:
            return "sandbox" if self.side == "sandbox" else "host"
        return "host" if self.root is getattr(self.page, "local", None) or not self.root.sandbox else "sandbox"

    def path_of_entry(self, entry):
        """The absolute path (shown) of ENTRY of the folder shown."""
        return os.path.join(self.path_text(), entry.name)

    def untrusted(self):
        """True if an agent may have written what is shown: a sandbox root, or a host folder in one."""
        return self.untrusted_at(self.relative)

    def untrusted_at(self, relative, unknown=True):
        """Whether an agent may have written in the folder RELATIVE; UNKNOWN when that could not be looked at (a host
        folder on a file system that hangs: sandbox_holding) - True where the agent's is the safe side (what is copied
        from there, set there), None for a target (transfer_items: as the agent's, what is copied out of a sandbox's
        folder into it kept its executable bits)."""
        if self.remote():
            # (the human's own system unless its files count as an agent's - a host of sandbox-ai's: RemoteRoot.agents;
            # what comes from any remote system into a sandbox's folder counts as the agent's)
            return bool(getattr(self.root, "agents", False))
        if self.mode() == "sandbox":
            return True
        if relative == self.shown and getattr(self, "inside", False):
            return True  # (as its listing found it, in its thread: also a sandbox's folder moved here)
        holder = self.page.sandbox_holding(self.path_at(relative), unknown=UNKNOWN)
        return unknown if holder is UNKNOWN else holder is not None

    def scope_top(self):
        """The folder (relative, as this pane has it) the sandbox side of a page with a scope (set_scope: an operator
        window's file manager) never leaves: a sandbox's folder of another host, opened on that host's connection,
        whose top is the host's "/" (a folder of this machine is a root of its own: nothing above it is reached).
        None: no such bound."""
        scope = self.page.scope if self.side == "sandbox" else None
        if scope is None or self.root is None or not self.remote():
            return None
        folder = host_folder_parts(self.roots.currentData())
        if folder is None or folder[0] != scope[0] or folder[1] not in scope[1]:
            return "\0"  # (no folder of the scope chosen: nothing of that host is listed)
        return "/".join(files.parts(folder[1].lstrip("/")))

    def in_scope_top(self, relative):
        top = self.scope_top()
        return top is None or relative == top or (top != "\0" and relative.startswith(top + "/"))

    def can_go_up(self, relative=None):
        """Whether the folder RELATIVE (default: the one shown) has one above it in this pane."""
        relative = self.relative if relative is None else relative
        if self.root is None or not files.parts(relative):
            return False
        top = self.scope_top()
        return top is None or "/".join(files.parts(relative)) != top

    def go(self, relative, then=None):
        relative = "/".join(files.parts(relative))
        if not self.in_scope_top(relative):
            # (the operator window's file manager: this sandbox's folder on its host and below it, nothing else of
            # that host - typed, gone up to, HOME)
            self.page.message.setText(tr("Not a folder of this sandbox: {path}", path=printable("/" + relative)))
            self.path.setText(printable(self.path_text()))
            if then is not None:
                then(False)
            return False
        if relative != self.relative:
            self.table.clearSelection()  # names selected in another folder mean other files here
        self.relative = relative
        return self.list(then)

    def up(self):
        """The folder above; the folder come from is the current row there."""
        if not self.can_go_up():
            return
        components = files.parts(self.relative)
        self.go("/".join(components[:-1]), then=lambda listed: listed and self.focus_name(components[-1]))

    def focus_name(self, name):
        """Select the row of NAME, make it the current one and scroll to it."""
        self.select([name])
        row = find_row(self.table, name)
        if row >= 0:
            index = self.table.model().index(row, 0)
            self.table.selectionModel().setCurrentIndex(index, QItemSelectionModel.SelectionFlag.NoUpdate)
            self.table.scrollTo(index)

    def home(self):
        """HOME: this machine's, a remote system's (where it starts), the top of a sandbox's folder."""
        mode = self.mode()
        if self.root is None:
            return False
        top = self.scope_top()
        if top is not None:  # (a scope's folder of another host: its top, not that host's HOME)
            return self.go(top) if top != "\0" else False
        if mode == "remote":
            return self.go("/".join(files.parts(self.root.home.lstrip("/"))))
        return self.go(host_relative(os.path.realpath(os.path.expanduser("~"))) if mode == "host" else "")

    def go_path(self, text=None, exact=False):
        """Show the folder typed in the path bar (absolute, or relative to the folder shown); EXACT: TEXT is a path as
        it is (Recent), never stripped of spaces."""
        raw = self.path.text() if text is None else text
        self.path.setModified(False)  # (taken: the listing that follows shows the folder's path again)
        # The bar shows the folder's path escaped (printable: a line break as \x0a, a byte that is no UTF-8 as \udcff):
        # that text, or more typed after it, stands for the folder itself, as it is (Enter went to the escaped text's
        # folder, which does not exist, or - stripped - to another one for a name that ends in a space; the pane fell
        # back to its top or HOME).
        here = self.path_text() if self.root is not None else ""
        shown = printable(here)
        if here and (raw == shown or (shown != here and raw.startswith(shown.rstrip("/") + "/"))):
            text = here + raw[len(shown):]
        else:
            text = raw if exact else raw.strip()
        if self.root is None or not text:
            return False
        try:
            if self.mode() == "host":
                path = os.path.expanduser(text)
                path = os.path.normpath(path if os.path.isabs(path) else os.path.join(self.path_text(), path))
                # (where it leads, in a thread - answered: a path on a file system that hangs held up the window; one
                # that does not answer is gone to as typed, and its listing follows no link on its way)
                folders, identities = self.page.sandbox_folders(), dict(self.page.identities)

                def look():
                    real = os.path.realpath(path)
                    return real, real != path and through_link(path, folders, identities)
                done, found = answered(look, key=answer_key("go", path, folders, identities))
                if done and found[1]:
                    raise files.Refused(tr("{path} goes through a symbolic link in a sandbox's folder; it is not "
                                           "followed.", path=printable(path)))
                return self.go(host_relative(found[0] if done else path))
            else:
                base = self.root.path.rstrip("/")
                if text == base or text.startswith(base + "/"):
                    relative = text[len(base):]
                elif text.startswith("/") and not self.remote() and below(os.path.normpath(text), base, folded=True):
                    # (macOS: /users/me/ws/sub typed is the folder /Users/me/ws/sub - it was "not below the folder")
                    relative = relative_to(os.path.normpath(text), base)
                elif text.startswith("/"):
                    raise files.Refused(tr("Not a path below the folder: {path}", path=printable(text)))
                else:
                    relative = f"{self.relative}/{text}" if self.relative else text
                # ".." typed goes up, as in the host pane - by the names alone (nothing here follows a link, so the
                # folder above a name is the one it was reached from); above the pane's top it stays refused (it was
                # refused anywhere: "..", "../other" in sub/deeper gave "“..” is not followed")
                relative = posixpath.normpath(relative.strip("/") or ".")
                return self.go("" if relative == "." else relative)  # (one ".." left: parts() refuses it)
        except (OSError, ValueError) as exc:
            self.page.message.setText(printable(exc))
            # (escaped, as every listing shows it: as it is, a byte that is no UTF-8 was dropped - a\xffb showed as "ab",
            # and Enter went to the folder ab)
            self.path.setText(printable(self.path_text()))
            return False

    # -- the sandbox side's roots --

    def refresh_roots(self, select=None, then=None, hosts=True):
        """The folders of sandboxes, sessions and projects, read in the background (sandbox-ai's registry may ask
        Podman); the list changes when they are known. SELECT: the folder to show then; THEN() after that. HOSTS: those
        of sandbox-ai's hosts' sandboxes read again too (FilesPage.read_host_folders: one call per host, each in a
        thread of its own; not when a connection was just made). (The right pane: its places at once - this machine,
        the hosts, the remote systems connected.)"""
        if self.side == "host":
            self.show_places(select)
            if then is not None:
                then()
            return
        self.roots_token, self.roots_reading = getattr(self, "roots_token", 0) + 1, True
        token, keep = self.roots_token, select or self.roots.currentData()
        extra = list(self.page.projects()) + self.page.others
        known, sai = self.page.folder_sources()[1], self.page.sai

        def read():
            # (in the thread, all of it: the folders that are there when sandbox-ai cannot say - isdir on the GUI
            # thread held up the window for a folder on a file system that hangs -, and the folders' identities)
            # The projects and folders chosen are added here, each read for RESOLVE_WAIT at most (looked_up): sandbox-ai
            # read their paths itself, and one on a file system that hangs left the list without any sandbox for a
            # minute, then with the projects alone. (One that does not answer is listed as given: it opens in the
            # background when chosen.)
            problem = None
            try:
                roots = list(sai.file_roots(extra=()))
            except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai, Podman not answering: the folders chosen
                applog.swallowed("files_page", "refresh_roots.read: an older sandbox-ai, Podman not answering: …", _exc)
                roots, problem = [], _exc
            seen = {path for _kind, _label, path in roots}
            for kind, label, path in extra:
                real = looked_up(("real", str(path)), lambda path=path: read_real(path), RESOLVE_WAIT) or \
                    given_path(path)
                there = looked_up(("folder", real), lambda real=real: os.path.isdir(real), RESOLVE_WAIT)
                if real not in seen and there is not False:
                    seen.add(real)
                    roots.append((kind, label, real))
            return roots, resolve_folders([path for _kind, _label, path in roots if str(path).startswith("/")],
                                          known)[1], problem

        def read_done(found, error):
            if not isValid(self) or token != self.roots_token:
                return None  # (a pane closed meanwhile, or read again)
            roots, identities, problem = found if error is None else (list(extra), {}, error)
            if problem is not None:
                # (the sandboxes' folders are not in the list: said, not left to look like "no sandbox is running" - a
                # read that took longer than ROOTS_TIMEOUT or failed dropped them without a word)
                self.page.message.setText(tr("The sandboxes' folders could not be read ({error}): only the projects and "
                                             "folders chosen are listed. Refresh tries again.", error=said_fix.inside(
                                                 str(problem) or type(problem).__name__)) +
                                          said_fix.block_after(problem))
            before = (self.page.folder_sources()[0], set(self.page.identities))
            self.page.keep_identities(identities)
            shown = self.show_roots(roots, keep, then)
            if (self.page.folder_sources()[0], set(self.page.identities)) != before:
                # (the host pane, listed before they were known, said nothing of a sandbox's folder it shows: no note,
                # its set-ID bits unmarked - until it was listed again by hand)
                for pane in self.page.all_panes():
                    if pane.mode() == "host":
                        pane.list()
            return shown
        background(read, owner=self.page, timeout=ROOTS_TIMEOUT, work=False, done=read_done)
        self.page.read_sandbox_paths()
        if hosts:
            self.page.read_host_folders()

    def show_roots(self, roots, keep, then=None):
        self.roots_reading = False
        self.sandbox_roots = list(roots)
        for other in self.page.sandbox_panes() if hasattr(self.page, "pane_trees") else ():
            if other is not self and isValid(other):  # (the sandbox side's other panes offer them too; what they show stays)
                other.sandbox_roots = list(roots)
                other.show_places()
        self.roots.blockSignals(True)
        self.fill()
        index = self.roots.findData(keep) if keep else -1
        if index < 0:
            index = self.shown_index()  # (this machine, a host or a host's sandbox's folder shown: it stays)
        self.roots.setCurrentIndex(index if index >= 0 else self.first_choice())
        self.roots.blockSignals(False)
        self.forget_roots()
        # The same folder chosen again (Refresh, a sandbox started or stopped): its folder shown stays - it was listed
        # from the top of the sandbox's folder after every Refresh. One gone since is listed from the top (list).
        chosen = self.roots.currentData()
        if self.root is not None and self.relative and chosen is not None and chosen == self.place:
            self.after_connect = (chosen, self.relative)
            self.after_open = (getattr(self, "open_token", 0) + 1, self.relative)
        self.choose_root()
        if then is not None:
            then()

    def fill(self):
        """The chooser made anew (its signals held by the caller, who chooses what it shows), in sections: the sandbox
        side's folders of this machine (sandbox_roots), the hosts - this machine and sandbox-ai's by name (connected
        when chosen) -, the folders of each host's sandboxes (the sandbox side: FilesPage.host_sections) and the remote
        systems connected with SSH… (FilesPage.places). A heading above each section once there is more than this
        machine to tell apart (a host of sandbox-ai's, a remote system); the page's host filter keeps the sandboxes'
        sections to that host's."""
        page = self.page
        # (the host filter's host, and the host of what is shown: its section stays until something else is chosen)
        only = page.host_filter() if self.side == "sandbox" else None
        hosts = None if only is None else {only, host_of(self.place) if self.root is not None else only}
        places = [(text, data, tip, True) for text, data, tip in page.places()]
        sections = []
        scope = page.scope if self.side == "sandbox" else None
        if scope is not None:  # (one sandbox's folders alone: an operator window's file manager)
            hosts = {scope[0]}
            places = []
        if self.side == "sandbox" and (hosts is None or LOCAL_HOST in hosts):
            sections.append((tr("Sandboxes on this machine"), with_lines(
                [root for root in self.sandbox_roots if page.in_scope(LOCAL_HOST, root[2])],
                lambda kind, label, path: (root_title(kind, label, path), path, None, True))))
        if scope is None:
            sections.append((tr("Hosts"), [place for place in places if not place[1].startswith("ssh://")]))
        if self.side == "sandbox":
            sections += [(heading, [item for item in items if item is None or scope is None or item[1] is None or
                                    page.in_scope(scope[0], (host_folder_parts(item[1]) or (None, None))[1])])
                         for heading, items in page.host_sections(hosts)]
        if scope is None:
            sections.append((tr("Remote systems"), [place for place in places if place[1].startswith("ssh://")]))
        headed = any(place[1].startswith((HOST_PREFIX, "ssh://")) for place in places)
        self.roots.clear()
        for heading, items in sections:
            if not items:
                continue
            if headed:
                self.roots.addItem(heading)
                index = self.roots.count() - 1
                self.roots.setItemData(index, True, HEADING_ROLE)
                font = self.roots.font()
                font.setBold(True)
                self.roots.setItemData(index, font, Qt.ItemDataRole.FontRole)
                widgets.set_row_enabled(self.roots, index, False, selectable=False)
            for item in items:
                if item is None:  # (a line: the sandboxes that run above, the kept ones below)
                    self.roots.insertSeparator(self.roots.count())
                    continue
                text, data, tip, enabled = item
                self.roots.addItem(text, data)
                index = self.roots.count() - 1
                if tip:
                    self.roots.setItemData(index, tip, Qt.ItemDataRole.ToolTipRole)
                if not enabled:
                    widgets.set_row_enabled(self.roots, index, False)

    def first_choice(self):
        """The first entry of the chooser that can be chosen (no heading, no note), or -1."""
        for index in range(self.roots.count()):
            if self.roots.itemData(index) and not widgets.is_separator(self.roots, index) and \
                    widgets.row_enabled(self.roots, index):
                return index
        return -1

    def shown_index(self):
        """The entry of what the pane shows while it is not chosen anew: this machine or a host (is_place), or the
        folder of a host's sandbox - else, when that folder is no longer listed (its host answers no more, the host
        filter shows another host), its host's own entry (the same connection: it shows that host's files). -1: none."""
        if self.root is None:
            return -1
        index = self.roots.findData(self.place) if (is_place(self.place) or host_folder_parts(self.place)) else -1
        folder = host_folder_parts(self.place)
        if index < 0 and folder is not None:
            index = self.roots.findData(HOST_PREFIX + folder[0])
            if index >= 0:
                self.place = HOST_PREFIX + folder[0]
        return index

    def show_places(self, select=None):
        """The chooser's places made anew (a connection made, a host added, a host's sandboxes read); SELECT (its data)
        shown then - else what is shown stays, without being listed again (a pane that shows the other pane's host
        stays where it is)."""
        current = self.roots.currentData()
        self.roots.blockSignals(True)
        self.fill()
        index = self.roots.findData(select if select is not None else current) \
            if (select if select is not None else current) is not None else -1
        if index < 0 and current is not None:
            # (a remote system connected with SSH… that is one of sandbox-ai's hosts chosen by name since: its entry)
            name = next((name for name, key in self.page.host_keys.items() if key == current), None)
            index = self.roots.findData(HOST_PREFIX + name) if name is not None else -1
            if index >= 0:
                self.place = HOST_PREFIX + name
        if index < 0 and select is None:
            index = self.shown_index()
        chosen = index >= 0
        self.roots.setCurrentIndex(index if chosen else self.first_choice())
        self.roots.blockSignals(False)
        self.forget_roots()
        if select is not None or not chosen:
            self.choose_root()

    def show_place(self, data):
        """The chooser shows DATA again (nothing chosen, nothing listed): a host not connected yet stays unchosen."""
        index = self.roots.findData(data) if data is not None else -1
        self.roots.blockSignals(True)
        self.roots.setCurrentIndex(index)
        self.roots.blockSignals(False)

    def add_other(self):
        path = choose_folder(self, tr("Folder to browse"), "browse")
        if path:
            self.page.others.append(("other", "", path))
            self.refresh_roots(select=real_folder(path))  # (not realpath here: a folder on a file system that hangs held up the window)

    def chosen_by_hand(self):
        """The chooser changed by the human (or a Recent folder of another place): what a connection still on its way
        was to show here is no longer wanted - it is made and offered, but this pane stays where it was put (it was
        switched to the host after the human had picked another place)."""
        self.wanted += 1
        return self.choose_root()

    def choose_root(self):
        path = self.roots.currentData()
        if path is None and self.roots.currentIndex() >= 0:
            self.show_place(self.place)  # (a heading or a note: nothing to show - what is shown stays)
            return
        pending = self.pending_drop
        if pending is not None and pending["root"] != path:
            self.pending_drop = None  # (another place chosen meanwhile: the drop onto the chooser was for that one)
        folder = host_folder_parts(path)
        if (isinstance(path, str) and path.startswith(HOST_PREFIX)) or folder is not None:
            # One of sandbox-ai's hosts by name, or the folder of a sandbox there: the host's connection, or one made
            # now - meanwhile the pane stays where it was (a host whose key is not trusted, or that cannot be reached,
            # changes nothing here).
            name = folder[0] if folder is not None else path[len(HOST_PREFIX):]
            root = self.page.host_root(name)
            if root is None or not root.alive:
                self.show_place(self.place)
                self.page.connect_host(name, self, select=path)
                return
        if self.mode() == "host" and self.root is not None:
            self.local_relative = self.relative  # (this machine chosen again: the folder shown last)
        after, self.after_connect = getattr(self, "after_connect", None), None
        self.place = path
        self.root, self.relative, self.shown, self.opening = None, "", None, None
        self.open_token = token = getattr(self, "open_token", 0) + 1
        self.table.clearSelection()
        if path == LOCAL:
            self.root, self.relative = self.page.local, self.local_relative
        elif isinstance(path, str) and path.startswith(HOST_PREFIX):
            self.root = self.page.host_root(path[len(HOST_PREFIX):])
            # (Recent: a folder of a host not connected then - its folder, once it is; else its HOME)
            self.relative = after[1] if after is not None and after[0] == path else \
                "/".join(files.parts(self.root.home.lstrip("/")))
        elif folder is not None:
            # A sandbox's folder on that host: its files over the host's connection (an agent's, as all of the host's:
            # RemoteRoot.agents), from that folder - the pane may go above it, as in the host's own entry.
            self.root = self.page.host_root(folder[0])
            self.relative = after[1] if after is not None and after[0] == path else \
                "/".join(files.parts(folder[1].lstrip("/")))
        elif path in self.page.remotes:
            root = self.page.remotes[path]
            if root.alive:
                self.root, self.relative = root, "/".join(files.parts(root.home.lstrip("/")))
            else:
                self.page.message.setText(tr("The connection to {host} has ended; SSH… connects again.",
                                             host=printable(root.label)))
        elif path:
            # Opened in a thread (local_step: done at once on a file system that answers): a folder on one that hangs
            # (sshfs whose server went away) held up the whole window when it was chosen. Meanwhile the rows of the
            # folder before stand for no entry (changing()).
            self.opening = path

            def opened(root, error):
                if token != getattr(self, "open_token", 0):
                    return False  # (another folder chosen meanwhile)
                self.opening = None
                after, self.after_open = getattr(self, "after_open", None), None
                if error is not None:
                    if files_denied.denied(error) and getattr(self.page, "local", None) is not None:
                        self.page.denied_at(Where(self.page.local, host_relative(path), path),
                                            lambda: self.choose_root())
                    self.page.message.setText(tr("Cannot open {path}: {error}", path=printable(path),
                                                 error=printable(error)))
                else:
                    self.root = root
                    if after is not None and after[0] == token:  # (Recent: its folder, not the top)
                        self.relative = after[1]  # (listed in its thread: one gone since falls back to the top)
                return self.root_chosen()
            local_step(lambda: files.Root(path), opened, owner=self)
            return
        self.root_chosen()

    def root_chosen(self):
        """The folder chosen is open (or could not be): the buttons, the notes, its listing - and, while the page's
        host filter offers one host's sandboxes, the chooser without the section of the host shown before."""
        if self.side == "sandbox" and self.page.host_filter() is not None and self.root is not None:
            self.show_places()
        if getattr(self.page, "buttons", None):  # (Take ownership: a sandbox's folder only, never a remote system)
            self.page.mark_active()
        if self.mode() != "host":  # (the note of a sandbox's folder on this machine: not under another place's files)
            self.note.setText("")
            self.note.hide()
        self.show_agents_box()
        self.list()
        return True

    def show_agents_box(self):
        """The choice of a remote system's pane: whether its files count as an agent's (RemoteRoot.agents)."""
        box = getattr(self, "agents_box", None)
        if box is None:
            return
        box.blockSignals(True)
        box.setChecked(self.remote() and bool(getattr(self.root, "agents", False)))
        box.blockSignals(False)
        box.setVisible(self.remote())

    def agents_chosen(self, on):
        """The box "An agent's files" of a remote system's pane: ON - its files count as an agent's here (copied to this
        machine never executable, files that tools run named, no set-ID or sticky bits set there); off only after a
        question (sandboxes of sandbox-ai's run on its hosts: their agents may have written any file there)."""
        root = self.root if self.remote() else None
        if root is None:
            return False
        if not on and root.agents and not confirm(
                self.page, tr("Not an agent's files?"),
                tr("Files of {host} are treated as an agent's: copied to this machine they are never executable, and "
                   "files that tools run are named. Sandboxes of sandbox-ai run on its hosts, and their agents may have "
                   "written any file there. Treat the files of this connection as your own?",
                   host=printable(root.label)), tr("Treat as my own")):
            self.show_agents_box()
            return False
        if not on and self.root is root and self.agents_box.isChecked():
            # (ticked again while the question was open - it blocks nothing: the box showed the files as an agent's,
            # and the answer made them the human's)
            return False
        root.agents = bool(on)
        self.list()
        return True

    # -- the list --

    def list(self, then=None):
        """List the folder shown, in a thread, its rows made there too (a folder of 20,000 entries); shown when it comes
        (the newest listing only). True when the listing began, False without a root (nothing to list). THEN(listed)
        once it is shown: listed is False when the folder could not be listed (the root's own folder, or HOME, is
        shown then). No local event loop: a click during a listing is handled as any other, in turn."""
        self.list_token += 1
        token = self.list_token
        if self.root is None:
            self.entries, self.by_name, self.listing = [], {}, None
            self.path.setText("")
            fill(self.table, [])
            self.show_space(None)
            if then is not None:
                then(False)
            return False
        root, relative = self.root, self.relative
        side = self.mode()  # (what the folder is: "sandbox", "host" - this machine - or "remote")
        fallback = "" if side == "sandbox" else host_relative(os.path.realpath(os.path.expanduser("~")))
        remote = self.remote()
        if remote:
            top = self.scope_top()  # (a scope's folder of another host: a folder that cannot be listed falls back to
            # its top, never to that host's HOME)
            fallback = top if top not in (None, "\0") else "/".join(files.parts(root.home.lstrip("/")))
        ranges = self.page.ranges
        # (widgets read here, not in the thread; the folders' paths and identities are read there - on the GUI thread a
        # sandbox's folder on a file system that hangs held up the window with every listing)
        sources = ([], []) if side != "host" else self.page.folder_sources()
        kept = {} if side != "host" else dict(self.page.identities)
        agents = remote and bool(getattr(root, "agents", False))

        # A folder that cannot be listed (typed and not there, gone, refused) leaves the pane in the folder it showed
        # before - HOME or the top only when that one cannot be listed either (it fell to HOME at once, with a bare
        # "[Errno 2] No such file or directory: 'name'" that did not say which path) - and the message names the path.
        came = self.shown if self.shown is not None and self.shown != relative else None
        tried = self.path_at(relative)

        def work():
            try:
                entries, shown, problem = root.list(relative), relative, None
            except (OSError, ValueError) as exc:
                reason = exc.strerror if isinstance(exc, OSError) and exc.strerror else exc
                problem = files.Refused(tr("Cannot open {path}: {error}", path=printable(tried), error=printable(reason)))
                for other in dict.fromkeys(name for name in (came, fallback) if name is not None):
                    try:
                        entries, shown = root.list(other), other
                        break
                    except (OSError, ValueError):
                        continue
                else:
                    entries, shown = [], fallback
            entries = name_order(entries)
            # Whether an agent may have written there (Pane.untrusted), for the folder actually listed (also a
            # sandbox's folder reached under another path: holding_folder; or moved here: those kept).
            identities = {}
            if remote:
                inside = agents
            elif side == "sandbox":
                inside = True
            else:
                folders, identities = resolve_folders(*sources)
                holder = holding_folder("/" + shown, folders, {**kept, **identities})
                inside = holder is not None
                met = folder_identity(holder) if inside and not any(holder == folder for folder in folders) else None
                if met in kept:  # (a sandbox's folder moved here, seen again: kept_identities keeps it on)
                    identities = {**identities, met: kept[met]}
            try:  # the free space of its file system (here: a hung file system holds up no window)
                space = root.free_space(shown)
            except (OSError, ValueError):
                space = None
            return entries, shown, problem, entry_rows(entries, ranges, inside, remote), inside, space, \
                entry_sorts(entries), identities
        # A listing of the same folder (with all it is made of) still on its way is not started again: on a file system
        # that hangs every Ctrl+R, Refresh or folder typed again left one more thread waiting for good. Asked for while
        # it was on its way, the folder is listed again once it has come (what it found may be from before a change).
        key = (id(root), answer_key(relative, fallback, side, remote, agents, sources, kept, ranges, language()))
        shared = self.on_way.get(key)
        waiter = {"token": token, "then": then, "answered": False, "again": shared is not None}
        if shared is None or shared["root"] is not root:
            # (a remote system's listings all end - a request without an answer ends its connection: a slow link's
            # listings of folders gone through quickly were refused as if the file system hung)
            now = time.monotonic()
            slow = 0 if remote else sum(1 for way in self.on_way.values()
                                        if not way["remote"] and now - way["began"] > LIST_SLOW)
            if slow >= LIST_STUCK:  # (and no more than LIST_STUCK of a pane that wait so)
                return self.not_listed(token, root, slow, then)
            waiter["again"] = False
            # (no time limit of its own: each one waiting for it has its own, LIST_TIMEOUT; a late listing never
            # reaches a pane deleted meanwhile)
            shared = self.start_listing(key, root, lambda done: background(work, owner=self, done=done))
        shared["waiters"].append(waiter)
        self.listing = token

        def still_listing():
            if self.listing == token:
                # (kept as it is said: found again by its text - by its English beginning it was never found in German,
                # "{path} wird aufgelistet…", and stayed)
                self.listing_note = tr("Listing {path}…", path=printable(self.path_text()))
                self.page.listing_says(self, self.listing_note)

        def expired():
            if not waiter["answered"]:
                waiter["answered"] = True
                self.listed(token, root, None, TimeoutError(tr("No answer within {seconds} s.",
                                                               seconds=int(LIST_TIMEOUT))), then)
        widgets.single_shot(LIST_WAIT, self, still_listing)
        widgets.single_shot(int(LIST_TIMEOUT * 1000), self, expired)
        return True

    def start_listing(self, key, root, begin):
        """BEGIN(done): Pane.list's work in a thread for the listing KEY - what it finds goes to every one waiting for
        it (those that asked for it once it was on its way get a listing made anew, in one thread for them all)."""
        shared = self.on_way[key] = {"root": root, "waiters": [], "began": time.monotonic(),
                                     "remote": bool(getattr(root, "remote", False))}

        def arrived(result, error):
            if self.on_way.get(key) is shared:
                self.on_way.pop(key, None)
            waiting = [waiter for waiter in shared["waiters"] if not waiter["answered"]]
            again = [waiter for waiter in waiting if waiter["again"]]
            for waiter in waiting:
                if not waiter["again"]:
                    waiter["answered"] = True
                    self.listed(waiter["token"], root, result, error, waiter["then"])
            if any(waiter["token"] == self.list_token for waiter in again) and root is self.root and \
                    key not in self.on_way:
                fresh = self.start_listing(key, root, begin)
                for waiter in again:
                    waiter["again"] = False
                    fresh["waiters"].append(waiter)
            else:
                for waiter in again:
                    waiter["answered"] = True
                    self.listed(waiter["token"], root, result, error, waiter["then"])
        begin(arrived)
        return shared

    def not_listed(self, token, root, count, then=None):
        """The listing of TOKEN is not started (COUNT of this pane's still wait for a file system that hangs): the pane
        stays on the folder it shows and says why (without one, as a listing that failed)."""
        text = tr("{path} was not listed: {count} listings of this pane still wait for a file system that does not "
                  "answer (one that hangs?). Try again once one of them has come.",
                  path=printable(self.path_text()), count=count)
        if self.shown is None:
            return self.listed(token, root, None, files.Refused(text), then)
        self.listing = None
        self.relative = self.shown
        self.path.setText(printable(self.path_text()))
        self.page.listing_says(self, text, ended=True)
        if then is not None:
            then(False)
        return False

    def listed(self, token, root, result, error, then=None):
        """Show what the listing of TOKEN found (dropped when another began since, or another root was chosen)."""
        if token != self.list_token or root is not self.root:
            return None
        self.listing = None
        if error is not None:  # the thread itself failed (or never came back)
            self.page.listing_says(self, printable(error), ended=True)
            self.entries, self.by_name = [], {}
            fill(self.table, [])
            self.show_space(None)
            self.path.setText(printable(self.path_text()))  # (it named the folder before, whose rows were gone)
            if then is not None:
                then(False)
            return False
        self.entries, relative, problem, (rows, colors), inside, space, sorts, identities = result
        self.page.keep_identities(identities)
        self.inside = inside and not self.remote()  # (untrusted_at: the folder shown, as its thread found it)
        self.by_name = {entry.name: entry for entry in self.entries}
        listed = problem is None
        self.show_space(space, unknown=self.remote())
        if listed:
            self.remember(relative)
        if not listed:
            self.page.denied_listing(self, self.relative, problem)  # (refused for permissions: its fix, then again)
            self.page.listing_says(self, printable(problem), ended=True)
            self.relative = relative
            self.table.clearSelection()
        elif listed and getattr(self.entries, "truncated", False):  # (Select all, Move, Delete: never the rest unsaid)
            self.page.listing_says(self, tr("This folder holds more than {count} entries: only {count} are listed, and "
                                            "what is selected here leaves the others out.", count=files.MAX_ENTRIES),
                                   ended=True)
        else:
            self.page.listing_says(self, None, ended=True)
        # (the folder listed again - after a copy, a save, a Refresh -: what the human is typing in the path bar stays;
        # it was replaced by the folder's path in the middle of the typing)
        if relative != self.shown or not (self.path.hasFocus() and self.path.isModified()):
            self.path.setText(printable(self.path_text()))
        # "." and ".." first, in every folder (not entries: chosen() never has them, and they cannot be selected);
        # at the top of the pane ".." is greyed out, its tooltip says why.
        top = not self.can_go_up(relative)
        keys = [HERE, UP, *(entry.name for entry in self.entries)]
        blank = ["", "", "", "", "", ""]
        rows, colors = [[HERE, *blank], [UP, *blank], *rows], [None, "muted" if top else None, *colors]
        tips = [tr("This folder: Enter or a double click lists it again; drop or paste here to put things into it"),
                tr("{path} is the top of this pane: nothing above it is shown here.", path=printable(
                    self.path_at(relative))) if top else tr("The folder above (Backspace)"),
                *([None] * len(self.entries))]
        self.table.rows_model.up_enabled = not top
        moved = relative != self.shown
        if moved and self.quick.text():  # another folder: from its top, unfiltered
            self.quick.blockSignals(True)
            self.quick.clear()
            self.quick.blockSignals(False)
        self.full_rows = (rows, colors, tips, keys, [None, None, *sorts])
        self.show_rows(moved)
        self.shown = relative
        if self.mode() == "host":
            self.note.setText(tr("This folder belongs to a sandbox: what is copied from here is treated like the "
                                 "agent's files (never executable, links not followed).") if inside else "")
            self.note.setVisible(inside)
        if then is not None:
            then(listed)
        if listed and self.pending_drop is not None and self.pending_shown():
            widgets.single_shot(0, self, lambda: self.page.run_pending(self))  # (out of the listing's own call)
        return listed

    def quick_matches(self, name):
        """Whether NAME is shown under the quick filter's text (none: all; * and ?: wildcards; else held in it;
        letters' case and marks aside: l10n.fold - "zrodlo" shows "Źródło.txt")."""
        text = l10n.fold(self.quick.text().strip())
        if not text:
            return True
        name = l10n.fold(name)
        if "*" in text or "?" in text:
            return fnmatch.fnmatchcase(name, text) or fnmatch.fnmatchcase(name, f"*{text}*")
        return text in name

    def show_rows(self, moved=False):
        """The last listing's rows (full_rows) in the list, those the quick filter leaves out not among them ("." and
        ".." always); the count shown while it filters. One paint for the new rows."""
        if self.full_rows is None:
            return
        rows, colors, tips, keys, sorts = self.full_rows
        kept = [i for i, key in enumerate(keys) if key in (HERE, UP) or self.quick_matches(key)]
        filtering = len(kept) != len(keys)
        if filtering:
            rows, colors, tips, keys = ([seq[i] for i in kept] for seq in (rows, colors, tips, keys))
        total = len(self.full_rows[3]) - 2
        self.quick_count.setText(tr("{shown} of {total}", shown=len(keys) - 2, total=total) if filtering else "")
        self.quick_count.setVisible(bool(self.quick.text().strip()))
        self.table.setUpdatesEnabled(False)
        try:
            if moved:  # (selected in the rows of the folder before: other files here)
                self.table.clearSelection()
            fill(self.table, rows, colors, tooltips=tips, keys=keys, sort=sorts)
            if moved:  # another folder: from its top (a folder listed again keeps where it was scrolled to)
                self.table.scrollToTop()
                if rows:
                    self.table.selectionModel().setCurrentIndex(self.table.model().index(0, 0),
                                                                QItemSelectionModel.SelectionFlag.NoUpdate)
        finally:
            self.table.setUpdatesEnabled(True)

    def focus_quick(self):
        self.page.activate(self)
        self.quick.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.quick.selectAll()

    def pending_shown(self):
        """Whether the pane shows now where the drop onto its chooser waits to go (pending_drop)."""
        kind, value = self.pending_drop["wanted"]
        if kind == "place":
            return self.place == value
        return self.recent_key(self.relative) == value

    def path_of(self, entry):
        return f"{self.relative}/{entry.name}" if self.relative else entry.name

    def changing(self):
        """True while the rows are another folder's: go() (or another root) takes the new folder at once, its rows
        come with its listing - until then no row is an entry of the folder RELATIVE (none is chosen, none opens). So
        while a folder chosen is still being opened (choose_root)."""
        return getattr(self, "opening", None) is not None or self.listing is not None and self.shown != self.relative

    def waiting(self):
        """CHANGING(), said in the page's message: an action on entries waits for the listing."""
        if not self.changing():
            return False
        self.page.message.setText(tr("Wait until {path} is listed: the list still shows the folder before.",
                                     path=printable(getattr(self, "opening", None) or self.path_text())))
        return True

    def entry_at(self, row):
        """The entry shown in the visual ROW (found by its name: the table may be sorted), or None."""
        return None if self.changing() else self.by_name.get(row_key(self.table, row))

    def chosen(self):
        return [entry for entry in (self.entry_at(row) for row in selected_rows(self.table)) if entry is not None]

    def current(self):
        """The entry of the current row, or the first one selected."""
        entry = self.entry_at(self.table.currentRow()) if self.table.currentRow() >= 0 else None
        chosen = self.chosen()
        return entry if entry is not None and (not chosen or entry in chosen) else (chosen[0] if chosen else None)

    def is_up(self, row):
        return row >= 0 and not self.changing() and row_key(self.table, row) == UP

    def is_here(self, row):
        return row >= 0 and not self.changing() and row_key(self.table, row) == HERE

    def is_pinned(self, row):
        """Whether ROW is "." or ".." (no entry: never acted on as one)."""
        return self.is_here(row) or self.is_up(row)

    def select_all(self):
        """Ctrl+A: every entry, never "." or ".."."""
        self.table.clearSelection()
        model, count = self.table.model(), self.table.rowCount()
        rows = [row for row in range(count) if row_key(self.table, row) not in (HERE, UP)]
        if not rows:
            return
        runs = []  # (first, last) of rows next to each other: a folder of 20,000 is one or two ranges
        for row in rows:
            if runs and runs[-1][1] == row - 1:
                runs[-1][1] = row
            else:
                runs.append([row, row])
        selection = QItemSelection()
        for first, last in runs:
            selection.select(model.index(first, 0), model.index(last, model.columnCount() - 1))
        self.table.selectionModel().select(selection, QItemSelectionModel.SelectionFlag.Select)

    def open_row(self, row, _column=0):
        """A double click or Enter on ROW: "." lists the folder again, ".." goes up (at the top of the pane it says
        so), a folder is entered, a file opens in the editor."""
        if self.waiting():
            return
        if self.is_here(row):
            self.list()
            return
        if self.is_up(row):
            if not self.can_go_up():
                self.page.message.setText(tr("{path} is the top of this pane: nothing above it is shown here.",
                                             path=printable(self.path_text())))
            self.up()
            return
        entry = self.entry_at(row)
        if entry is not None:
            self.open_entry(entry)

    def open_entry(self, entry, mode="auto", read_only=False, enter=True):
        """Enter the folder ENTRY, or open the file ENTRY in the editor (MODE "auto", "text" or "hex"). ENTER False
        (View, Edit: F3, F4): a folder - or a link to one - is not entered; the page says it is a folder."""
        if entry.kind == "dir":
            if mode == "auto" and enter:
                self.go(self.path_of(entry))
            else:
                self.page.message.setText(tr("{name} is a folder.", name=printable(entry.name)))
        elif entry.kind == "file":
            self.page.open_editor(self.root, self.path_of(entry), self.path_of_entry(entry), mode, read_only)
        elif entry.kind == "link":
            self.open_link(entry, mode, read_only, enter)
        else:
            self.page.message.setText(tr("{name} is not a regular file.", name=printable(entry.name)))

    def open_link(self, entry, mode="auto", read_only=False, enter=True):
        """A link is followed only on the host and out of every sandbox's folder (where it lies and where it points);
        it opens the folder (Open: ENTER) or the file it points to."""
        not_followed = tr("{name} is a symbolic link to {target}; it is not followed.", name=printable(entry.name),
                          target=printable(entry.target))
        if self.untrusted() or self.remote():  # (a remote system's links: named, never followed)
            self.page.message.setText(not_followed)
            return
        link = os.path.join(self.path_text(), entry.name)
        folders, identities = self.page.sandbox_folders(), dict(self.page.identities)

        def look():  # (in a thread - answered: a link to a file system that hangs held up the window)
            real = os.path.realpath(link)
            # (where it points, and every link on the way there: a host's link to a link of the agent's is not followed)
            agents = holding_folder(real, folders, identities) is not None or through_link(link, folders, identities)
            return real, agents, os.path.isdir(real), os.path.isfile(real)
        try:
            done, found = answered(look, key=answer_key("link", link, folders, identities))
        except (OSError, ValueError):
            done, found = True, (link, True, False, False)
        if not done:
            self.page.message.setText(tr("{path} does not answer (a file system that hangs?); nothing was opened.",
                                         path=printable(link)))
            return
        real, agents, folder, plain = found
        if agents:
            self.page.message.setText(not_followed)
        elif folder and mode == "auto" and enter:
            self.go(host_relative(real))
        elif folder:  # (View, Edit, the hex editor: as on the folder itself - F3 and F4 entered it, "not followed" was
            # said of a link Open follows)
            self.page.message.setText(tr("{name} is a folder.", name=printable(entry.name)))
        elif plain:
            self.page.open_editor(self.page.local, host_relative(real), real, mode, read_only)
        else:
            self.page.message.setText(not_followed)

    def select(self, names):
        select_keys(self.table, list(names))

    # -- the free space, the folders visited recently --

    def show_space(self, space, unknown=False):
        """SPACE: (free, total) bytes of the file system of the folder shown, or None (not known: said so where UNKNOWN -
        a remote system's SFTP server that does not tell -, else nothing)."""
        if space is None or space[1] <= 0:
            self.space.setText(tr("Free space: not known (the SFTP server does not tell)") if unknown else "")
            return
        free, total = space
        self.space.setText(tr("{free} free of {total}", free=files.size_text(free), total=files.size_text(total)))

    @staticmethod
    def kept_recent():
        """The host pane's recent folders kept in the app's state: this machine's (absolute paths) and those of
        sandbox-ai's hosts ([host:NAME, relative path]); anything else is dropped."""
        kept = app_state.current()
        values = kept.get(RECENT_KEY, [], list) if kept is not None else []
        found = []
        for value in values:
            if isinstance(value, str) and os.path.isabs(value) and len(value) < 4096 and "\0" not in value:
                found.append(value)
            elif isinstance(value, (list, tuple)) and len(value) == 2 and all(isinstance(v, str) for v in value) and \
                    value[0].startswith(HOST_PREFIX) and len(value[0]) + len(value[1]) < 4096 and \
                    not any(c in "".join(value) for c in "\0\n\r") and ".." not in value[1].split("/"):
                found.append((value[0], value[1].strip("/")))
        return list(dict.fromkeys(found))[:RECENT]

    def recent_key(self, relative):
        """What the Recent menu keeps of the folder RELATIVE: this machine's absolute path; elsewhere (the place as the
        chooser has it - a sandbox's folder, a host by name, a remote system -, relative), kept while it is in the
        chooser (the hosts by name: always; so per host)."""
        if self.mode() == "host":
            return self.path_at(relative)
        folder = host_folder_parts(self.roots.currentData())
        if folder is not None:  # (a host's sandbox's folder: a folder of that host, relative to its "/")
            return (HOST_PREFIX + folder[0], relative)
        return (self.roots.currentData(), relative)

    def remember(self, relative):
        """The folder RELATIVE was shown: first in the Recent menu (once, at most RECENT)."""
        if self.root is None or (self.mode() != "host" and not self.roots.currentData()):
            return
        key = self.recent_key(relative)
        self.recent = [key, *(entry for entry in self.recent if entry != key)][:RECENT]
        if hasattr(self.page, "pane_trees"):
            self.page.pane_shown(self)  # (its tab or window of its own named after it)
        if self.side == "host" and getattr(self.page, "right", None) is self:  # (the page's own: the one kept)
            kept = app_state.current()
            if kept is not None:  # (this machine's folders and the hosts' by name: a connection's ssh:// key is not)
                kept.set(RECENT_KEY, [entry if isinstance(entry, str) else list(entry) for entry in self.recent
                                      if isinstance(entry, str) or entry[0].startswith(HOST_PREFIX)])

    def forget_roots(self):
        """A sandbox's folders that left the chooser leave the Recent menu too (this machine's folders stay)."""
        listed = {self.roots.itemData(i) for i in range(self.roots.count())} | \
            {path for _kind, _label, path in self.sandbox_roots}  # (also those the host filter does not list now)
        self.recent = [entry for entry in self.recent if isinstance(entry, str) or entry[0] in listed]

    def recent_entries(self):
        """[(text shown, key)] of the Recent menu: the latest first, not the folder shown now; a sandbox's folders only
        while their root is in the chooser; a host's as NAME:/path."""
        here = self.recent_key(self.relative) if self.root is not None else None
        found = []
        for key in self.recent:
            if key == here:
                continue
            if isinstance(key, str):
                found.append((printable(key), key))
            elif key[0].startswith(HOST_PREFIX) and self.roots.findData(key[0]) >= 0:
                found.append((printable(f"{key[0][len(HOST_PREFIX):]}:/{key[1]}"), key))
            elif self.roots.findData(key[0]) >= 0:  # (a remote system's root ends in "/": ssh://you@host/)
                found.append((printable(key[0].rstrip("/") + "/" + key[1] if key[1] else key[0]), key))
        return found

    def eventFilter(self, watched, event):  # noqa: N802
        if watched is getattr(self, "quick", None) and event.type() == QEvent.Type.KeyPress and \
                event.key() == Qt.Key.Key_Escape and not event.modifiers():
            self.quick.clear()
            self.table.setFocus(Qt.FocusReason.ShortcutFocusReason)
            return True
        if watched is getattr(self, "path", None) and event.type() == QEvent.Type.KeyPress and \
                event.key() == Qt.Key.Key_Escape and not event.modifiers() and self.root is not None:
            # (Ctrl+L got here from the list: Escape gives up what was typed and goes back to it)
            self.path.setText(printable(self.path_text()))
            self.path.setModified(False)
            self.table.setFocus(Qt.FocusReason.ShortcutFocusReason)
            return True
        if event.type() in DRAG_EVENTS and watched in (getattr(self, "path", None), getattr(self, "roots", None)):
            return self.page.bar_drag(self, watched, event)  # (onto the path bar or the chooser)
        if event.type() == QEvent.Type.FocusIn and watched in (getattr(self, "path", None), getattr(self, "roots", None)) \
                and getattr(self.page, "buttons", None):
            self.page.activate(self)
        if watched is getattr(self, "path", None) and event.type() == QEvent.Type.KeyPress and \
                event.key() == Qt.Key.Key_Down and event.modifiers() & Qt.KeyboardModifier.AltModifier:
            self.show_recent()
            return True
        return super().eventFilter(watched, event)

    def show_recent(self):
        """The Recent menu, below the path field."""
        self.recent_menu.popup(self.path.mapToGlobal(self.path.rect().bottomLeft()))
        return self.recent_menu

    def fill_recent_menu(self):
        menu = self.recent_menu
        menu.clear()
        entries = self.recent_entries()
        for text, key in entries:
            action = menu.addAction(text.replace("&", "&&"))
            action.triggered.connect(lambda *_, key=key: self.go_recent(key))
        if not entries:
            menu.addAction(tr("No folders visited yet")).setEnabled(False)

    def go_recent(self, key):
        """Show the recent folder KEY through the path bar's own checks (go_path: a link in a sandbox's folder is
        refused, as when it is typed). In a sandbox's folder of another root, that root is chosen first."""
        if isinstance(key, str):
            if self.mode() != "host":  # (this machine's folder: this machine chosen first)
                index = self.roots.findData(LOCAL)
                if index < 0:
                    return False
                self.roots.setCurrentIndex(index)
            return self.go_path(key, exact=True)
        root_path, relative = key
        index = self.roots.findData(root_path)
        if index < 0:
            self.recent = [entry for entry in self.recent if entry != key]
            self.page.message.setText(tr("{path} is no longer in the list of folders.", path=printable(root_path)))
            return False
        if self.roots.currentIndex() != index:
            self.after_connect = (root_path, relative)  # (a host not connected yet: its folder once it is)
            self.roots.setCurrentIndex(index)  # (choose_root: that root, from its top)
            if self.roots.currentData() != root_path:
                return False  # (connecting: choose_root shows the folder once it is connected)
            self.after_connect = None
        if self.root is None:
            if self.opening is not None:
                # (a folder on a file system slower than a moment is opened in a thread: its folder RELATIVE is listed
                # once it is open - Recent gave up, and the folder's top was shown)
                self.after_open = (self.open_token, relative)
            return False
        return self.go_path(self.path_at(relative), exact=True)


class OwnerDialog(QDialog):
    """Owner and group for chown: only you, and only one of your groups. REMOTE ((uid, gid) of the login there, or ()
    when the system does not say): a remote system's - its login's user and group, or a numeric ID typed in (the
    server decides what the login may give)."""

    def __init__(self, parent, count, folders, remote=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Owner and group"))
        form = QFormLayout(self)
        form.addRow(plain_label(tr("Owner and group of {count} item(s):", count=count)))
        self.owner = QComboBox()
        self.owner.addItem(tr("unchanged"), -1)
        self.group = QComboBox()
        self.group.addItem(tr("unchanged"), -1)
        if remote is None:
            self.owner.addItem(f"{printable(user_name(os.getuid()))} ({os.getuid()})", os.getuid())
            for gid in files.user_groups():
                self.group.addItem(f"{printable(group_name(gid))} ({gid})", gid)
        else:
            for box, ident, name in zip((self.owner, self.group), remote, (tr("user ID"), tr("group ID"))):
                box.addItem(tr("the login there ({id})", id=ident), ident)
            for box, name in ((self.owner, tr("user ID")), (self.group, tr("group ID"))):
                box.setEditable(True)
                box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
                box.setToolTip(safe_tooltip(tr("Or type a numeric {name} of that system.", name=name)))
        self.recursive = QCheckBox(tr("Also everything in the folders"))
        self.recursive.setEnabled(folders)
        form.addRow(tr("Owner"), self.owner)
        form.addRow(tr("Group"), self.group)
        form.addRow(self.recursive)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    @staticmethod
    def chosen(box):
        """The ID of BOX: its entry's, or the number typed in; None for what is neither."""
        text = box.currentText().strip()
        index = box.findText(text)
        if index >= 0:
            return box.itemData(index)
        return int(text) if text.isdigit() and int(text) < 1 << 32 else None

    def values(self):
        """(uid, gid, recursive); an ID typed in that is no number: None in its place."""
        if self.owner.isEditable():
            return self.chosen(self.owner), self.chosen(self.group), self.recursive.isChecked()
        return self.owner.currentData(), self.group.currentData(), self.recursive.isChecked()
