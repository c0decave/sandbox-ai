"""A part of pages.py (see PAGES_PARTS: the parts run in its namespace, in order, as if their text stood in it). The Approvals page (ApprovalsPage)."""
from __future__ import annotations


class ApprovalsPage(BulkMixin, QWidget):
    """Open questions of every running sandbox, on this machine and on every host of `sandbox-ai hosts`, answered
    through `sandbox-ai approvals` (there: over SSH); the history (of this machine).

    Rows are found by their (host, run, question id) key, never by their position: the table can be sorted, and a
    question that disappears leaves nothing selected, so Allow can only answer the question highlighted. The other
    hosts are read every REMOTE_POLL ms in threads, one look per host at a time, whether the page is shown or not
    (their questions are refused after a minute too)."""
    pending_changed = Signal(int, list)  # number of open questions (all hosts), the new ones [(sandbox, question)]
    # Add a release… of a question: (host, run, {"hosts": [...], "tcp": [...]}) - the Sessions page's Allow… dialog
    # for that run, filled in (the window links it).
    release_wanted = Signal(str, str, dict)
    show_files = Signal(str, str)  # (host, folder): the project's folder in the File manager (Supply chain)

    def __init__(self, sai, interval=1000, remote_interval=None):
        super().__init__()
        self.sai = sai
        layout = QVBoxLayout(self)
        open_box = QGroupBox(tr("Questions from every host"))
        open_layout = SteadyColumn(open_box)
        self.url = plain_label()
        font = QFont()
        font.setPointSize(font.pointSize() + 3)
        font.setBold(True)
        self.url.setFont(font)
        self.url.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.url.hide()  # (in the room below the answers: info_area)
        # Whose questions are listed: every host's, this machine's or one host's (Hosts › Show questions).
        self.host_filter = QComboBox()
        self.host_filter.setAccessibleName(tr("Questions from:"))
        self.host_filter.setToolTip(tr("Whose questions are listed: every host's, this machine's or one host's"))
        self.host_filter.addItem(tr("All hosts"), None)
        self.host_filter.addItem(tr("This machine"), LOCAL)
        self.host_filter.currentIndexChanged.connect(lambda _=0: self.show_all())
        questions_of = QLabel(tr("Questions from:"))
        questions_of.setBuddy(self.host_filter)
        from .host_choice import follow_note
        self.follow_note = follow_note()  # whose questions, when the window's pages follow the Sessions page's host
        # ... and which sandbox's (all, or one of the host's: the buttons below the answers act on it). A row that wraps.
        # The lists' rows on two lines (a long sandbox name, a URL, a question with its options: wrapped, not cut), or
        # folded to one line by this check box (user 2026-12-20: "per default zweizeilig und default ausgeklappt, kann
        # aber alles eingeklappt dargestellt werden mit Häkchen"); kept for the next start (keep_details).
        self.one_line = QCheckBox(tr("One line per row"))
        self.one_line.setAccessibleName(tr("One line per row"))
        self.one_line.setToolTip(tr("Every question and answer on one line, long texts cut (their whole text on hover "
                                    "and in Details); unchecked, on two lines"))
        open_layout.addWidget(flow(together(questions_of, self.host_filter), self.make_sandbox_filter(),
                                   self.one_line, self.follow_note))
        # One table for every state, its tabs above it with their counts: Open | Allowed | Refused | Timed out | All.
        self.state_tabs = widgets.ArrowTabBar()  # (the app's one kind of tab row)
        self.state_tabs.setObjectName("stateTabs")  # (theme.CHROME_BUTTONS: narrower tabs: five in a small window)
        self.state_tabs.setAccessibleName(tr("Which questions"))
        self.state_tabs.setExpanding(False)
        self.state_tabs.setDrawBase(False)
        for key, label in STATE_TABS:
            self.state_tabs.addTab(tr(label))
            self.state_tabs.setTabData(self.state_tabs.count() - 1, key)
        self.state_tabs.currentChanged.connect(lambda _=0: self.state_tab_changed())
        open_layout.addWidget(self.state_tabs)
        self.open = table([tr("Sandbox"), tr("Kind"), tr("Question"), tr("Asked"), tr("Time left / answer"), tr("Host")],
                          stretch=2, compact=(1, 3, 4, 5), multi=True)  # several at once: their answers together
        self.open.setAccessibleName(tr("Questions"))
        self.open.itemSelectionChanged.connect(self.selection_changed)
        # The list and the room below the answers share the height in a fixed proportion (steady_room): what comes
        # and goes there - a page's URL, the note after an answer and Undo, Details opening by itself - never moves
        # the list or the answers (user 2026-11-28: "verrutscht das Fenster immer von oben nach unten").
        open_layout.addWidget(self.open, 2)
        self.none_waiting = plain_label(tr("Nothing is waiting for an answer."), role="secondary")
        widgets.keep_room(self.none_waiting)  # (hidden while questions are listed: its line stays, empty)
        open_layout.addWidget(self.none_waiting)
        # What the selected question's line does not say - why it is asked, a call's arguments in full, what the
        # run's log knows of it - in one Details box below the answers, folded at first and as the human left it
        # (user 2026-11-18: the parts below the table read as the table again). A question that cannot be answered
        # safely from its line (its arguments shortened there, a write's diff, a decoy file touched) opens it by
        # itself. (Below the answers, not above: a box that opens by itself never moves the buttons away.)
        self.details_box = QWidget()
        details_layout = QVBoxLayout(self.details_box)
        details_layout.setContentsMargins(0, 0, 0, 0)
        # Why the selected question is asked, in plain words.
        self.why = plain_label(selectable=True)
        self.why.setAccessibleName(tr("Why it is asked"))
        self.why.hide()
        details_layout.addWidget(self.why)
        # A tool call's arguments in full, as the call will send them (its line in the table may be shortened).
        self.arguments = ArgumentsBox()
        details_layout.addWidget(self.arguments)
        # What the selected question means (resolved names, the run's earlier connections): in a thread.
        self.context = plain_label(role="secondary")
        self.context.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        details_layout.addWidget(self.context)
        # The run's log entries to the same address or name: quoted, monospace, read-only, under a label that
        # says whose words they are - the agent chose these names and URLs.
        self.context_log_label = plain_label(tr("Last connections:"), role="secondary")
        self.context_log_label.setToolTip(tr("Last connections of this run to it, from its log (text the agent "
                                             "chose, shown as it is):"))
        self.context_log = QPlainTextEdit()
        self.context_log.setReadOnly(True)
        self.context_log.setFont(MONO)
        self.context_log.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.context_log.setMaximumHeight(110)
        for widget in (self.context_log_label, self.context_log):
            widget.hide()
            details_layout.addWidget(widget)
        self.details = disclosure(QToolButton())  # (an arrow and text: never a button stuck pressed)
        self.details.setText(tr("Details"))
        self.details.setAccessibleName(tr("Details of the question"))
        self.details.setToolTip(tr("Why it is asked, a call's arguments in full and what the run's log knows of it; "
                                   "it opens by itself where a question needs it to be answered safely"))
        self.details_wanted = False  # the human's choice, opened or folded (state.json: keep_details)
        self.details_store = None
        self.details_key = None  # the question the box was opened or folded for (the same one again keeps it)
        # One button per scope of an allow (user 2026-11-19), each one click: Allow once, Allow for this run (every
        # same request until this sandbox stops), Allow always (remembered for the project); a scope the caps forbid
        # is a disabled button that says why. Deny is for the run (as the web interface's and the command line's),
        # Deny once only this time; Block always is a deny remembered for the project. Each acts at once, on every
        # row selected it fits (no question first: Undo beside the note takes it back for a few seconds).
        allow_buttons(self, {"once": tr("Ctrl+Enter"), "run": tr("Ctrl+Shift+Enter"), "always": tr("Ctrl+Shift+A")})
        self.deny_button = QPushButton(tr("Deny for this run"))
        self.deny_button.setAccessibleName(tr("Deny for this run"))
        self.deny_button.setToolTip(tr("Refused; not asked again in this run (Delete, Ctrl+Shift+D)"))
        self.deny_button.clicked.connect(lambda: self.act("deny"))
        self.deny_once_button = QPushButton(tr("Deny once"))
        self.deny_once_button.setAccessibleName(tr("Deny once"))
        self.deny_once_button.setToolTip(tr("Refused this time only: the sandbox may ask again"))
        self.deny_once_button.clicked.connect(lambda: self.act("deny-once"))
        self.block_button = QPushButton(tr("Block always"))
        self.block_button.setAccessibleName(tr("Block always"))
        self.block_button.setProperty("role", "danger")
        self.block_button.setToolTip(tr("Refused now and at every later start of this project, without a question "
                                        "(Inspection › Remembered › Forget… lifts it; Ctrl+Shift+K)"))
        self.block_button.clicked.connect(lambda: self.act("block"))
        self.ask_again_button = QPushButton(tr("Ask again"))
        self.ask_again_button.setAccessibleName(tr("Ask again"))
        self.ask_again_button.setToolTip(tr("Forget what the run decided: its next try is asked again"))
        self.ask_again_button.clicked.connect(lambda: self.act("ask-again"))
        # The administrator's max_approval_scope caps the allows (sandbox-ai refuses wider ones anyway); read again
        # at every scan, so a policy changed meanwhile counts.
        self.max_scope = sai.max_scope()
        # Allow the name (a connection whose name can be proven): every address that proves to be it, one answer.
        name_button(self)
        kind_button(self)  # one answer for every question of its kind in this run
        # A row that wraps when the window is narrow (in German it made the window 1100 px wide).
        open_layout.addWidget(flow(self.allow_button, self.allow_run_button, self.allow_always_button,
                                   self.allow_name_button, self.deny_button, self.deny_once_button, self.block_button,
                                   self.ask_again_button, self.kind_button))
        # The answers for a whole sandbox (the one chosen above, else every one of the host): allow all, deny all,
        # block everything new, ask again (approvals_bulk.py).
        open_layout.addWidget(self.make_bulk_buttons())
        PressClock(self, answers_of(self))  # (a click pressed as its question appeared answers nothing: fresh_click)
        # (the right click in the buttons' own order: the allows, the name, the denials)
        # (Release more stands where the Allow the name button's entry stood, after the three allows: its first entry,
        # All addresses of NAME, is what that button does - one entry, not two)
        widgets.list_menu(self.open, lambda: [self.allow_button, self.allow_run_button, self.allow_always_button,
                                              release_group(self, self, self.menu_entry()), self.deny_button,
                                              self.deny_once_button, None, self.kind_button, None, self.block_button,
                                              self.ask_again_button, None, *self.bulk_buttons])
        # Tab goes from whose questions to the questions and the answers, in the order they are read.
        order = (self.host_filter, self.sandbox_filter, self.state_tabs, self.open, self.allow_button,
                 self.allow_run_button, self.allow_always_button, self.allow_name_button, self.deny_button,
                 self.deny_once_button, self.block_button, self.ask_again_button, self.kind_button,
                 *self.bulk_buttons)
        for first, second in zip(order, order[1:]):
            QWidget.setTabOrder(first, second)
        # What was done (with Undo for a few seconds) and what failed (also a short notice that goes by itself).
        self.message = plain_label(selectable=True, log="approvals")
        guard_menu(self, self.open, self.message)  # (its menu: the question it was opened for, or nothing)
        self.undo_button = QPushButton(tr("Undo"))
        self.undo_button.setAccessibleName(tr("Undo"))
        self.undo_button.setToolTip(tr("Take back the answer just given"))
        self.undo_button.clicked.connect(lambda: self.undo())
        self.undo_button.hide()
        self.undo_timer = QTimer(self)
        self.undo_timer.setSingleShot(True)
        self.undo_timer.timeout.connect(lambda: self.undo_button.hide())
        self.undoable = []  # [(entry, action, scope)] of the last answers, as Undo takes them back
        widgets.keep_room(self.undo_button)  # (its row as high with Undo as without)
        message_row = QHBoxLayout()
        message_row.addWidget(self.message, 1)
        message_row.addWidget(self.undo_button, 0, Qt.AlignmentFlag.AlignTop)
        # Below the answers, in a room of its own that scrolls (info_area): the page's URL, the note, Details.
        info = QWidget()
        info_layout = QVBoxLayout(info)
        info_layout.setContentsMargins(0, 0, 0, 0)
        info_layout.addWidget(self.url)
        info_layout.addLayout(message_row)
        info_layout.addWidget(self.details, 0, Qt.AlignmentFlag.AlignLeft)
        info_layout.addWidget(self.details_box)
        self.info_area = steady_room(info)
        open_layout.addWidget(self.info_area, 1)
        steady_list(self.open)
        self.details.hide()  # (in the box first: never a window of its own for a moment)
        self.details_box.hide()
        self.details.toggled.connect(lambda on: self.details_box.setVisible(on))
        self.details.clicked.connect(lambda on: self.details_chosen(on))  # (by hand only: kept)
        QWidget.setTabOrder(self.ask_again_button, self.details)  # (after the answers: in the box now)
        self.remote_note = plain_label(role="secondary")  # hosts that did not answer
        self.remote_note.hide()
        info_layout.addWidget(self.remote_note)
        self.seconds = sai.approval_seconds
        info_layout.addWidget(explanation(tr(
            "A request waits up to {seconds} seconds for your answer (a page to open: until answered), then fails; "
            "allowed later under Timed out, its next try goes through. A click answers at once (Undo takes it back), "
            "Allowed and Refused change it. A deny holds for the run, “always” for the project.",
            seconds=self.seconds)))
        info_layout.addStretch(1)
        history_box = QGroupBox(tr("History"))
        history_layout = QVBoxLayout(history_box)
        # Whose history: this machine's (read at every scan) or a host's (`sandbox-ai approvals history` there, as
        # its table says it, when chosen or refreshed).
        history_row = QHBoxLayout()
        self.history_host = QComboBox()
        self.history_host.setAccessibleName(tr("Answers from:"))
        self.history_host.setToolTip(tr("Whose answers: this machine's or a host's"))
        self.history_host.addItem(tr("This machine"), LOCAL)
        self.history_host.activated.connect(lambda _=0: self.load_history())
        history_refresh = QPushButton(tr("Refresh"))
        history_refresh.setAccessibleName(tr("Refresh the history"))
        history_refresh.clicked.connect(lambda: self.load_history())
        history_of = QLabel(tr("Answers from:"))
        history_of.setBuddy(self.history_host)
        for widget in (history_of, self.history_host, history_refresh):
            history_row.addWidget(widget)
        history_row.addStretch()
        history_layout.addLayout(history_row)
        # A ModelTable: a long-running sandbox's history (hundreds of answers) is filled in one step.
        self.history = table([tr("Time"), tr("Sandbox"), tr("Question"), tr("Answer"), tr("Scope"), tr("Reason")],
                             stretch=2, compact=(0, 3, 4), many=True, multi=True)  # several: to copy them
        self.history.setAccessibleName(tr("History of the answers"))
        history_layout.addWidget(self.history)
        self.one_line.toggled.connect(lambda _=False: self.show_lines())
        self.show_lines()
        self.history_text = QPlainTextEdit()  # a host's history: its own table, escaped
        self.history_text.setReadOnly(True)
        self.history_text.setFont(MONO)
        self.history_text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.history_text.setAccessibleName(tr("History of the answers on the host chosen"))
        self.history_text.hide()
        history_layout.addWidget(self.history_text)
        # (why a host's answers could not be read: a status line, so its fix stands beside it - audit r5 S11)
        self.history_note = plain_label("", role="notice-error", selectable=True)
        self.history_note.update_then = lambda: self.load_history()
        self.history_note.hide()
        history_layout.addWidget(self.history_note)
        self.history_token = 0
        always_box = QGroupBox(tr("Allowed or blocked always, per project: the next starts keep to it"))
        always_layout = QVBoxLayout(always_box)
        self.always = table([tr("Project"), tr("Allowed"), tr("Kind")], stretch=0, compact=(2,))
        self.always.setAccessibleName(tr("Allowed or blocked always"))
        widgets.multi_select(self.always)  # several at once (Ctrl, Shift): Forget… (and the Delete key) takes them all
        widgets.delete_key(self.always, lambda: self.forget(), tr("Forget"))
        always_layout.addWidget(self.always)
        row = QHBoxLayout()
        # Whose list: this machine's (sandbox-ai's file) or a host's (`sandbox-ai approvals remembered` there).
        self.always_host = QComboBox()
        self.always_host.setAccessibleName(tr("Remembered on"))
        self.always_host.setToolTip(tr("Whose list: this machine's or a host's"))
        self.always_host.addItem(tr("This machine"), LOCAL)
        self.always_host.activated.connect(lambda _=0: self.load_always())
        refresh = QPushButton(tr("Refresh"))
        refresh.setAccessibleName(tr("Refresh the remembered answers"))
        refresh.clicked.connect(lambda: self.load_always())
        self.forget_button = QPushButton(tr("Forget…"))
        self.forget_button.setAccessibleName(tr("Forget"))
        self.forget_button.setToolTip(tr("The project's sandboxes ask again next time"))
        self.forget_button.clicked.connect(lambda: self.forget())
        for widget in (self.always_host, refresh, self.forget_button):
            row.addWidget(widget)
        widgets.list_menu(self.always, lambda: [self.forget_button, None, refresh])
        row.addStretch()
        always_layout.addLayout(row)
        self.always_message = plain_label(role="secondary", selectable=True)
        always_layout.addWidget(self.always_message)
        # Two tabs (user 2026-11-24: "zwei große Bereiche: das, was aktuell aktiv angefragt wird, und die Sandboxes
        # selber"): Questions - what is asked now, of every host - and Inspection - which sandbox the page is about (the
        # active tab's, one chosen, all) and its sections, each a tab of the whole height: what it may reach now and
        # what is remembered for the projects (what was refused and the answers given are tabs of the questions'
        # table). The page opens on Questions; the tab chosen stays while the app runs; a new question never switches
        # it (the count in its title and the notification say it).
        self.active_entry, self.last_runs = None, {}
        self.header = ContextHeader(sai, sai.approval_seconds)
        self.blocked = BlockedSection(sai, self.header)
        self.allowed = AllowedSection(sai, self.header)
        self.allowed.steady_text()  # (what it says about a sandbox that does not answer never moves the page)
        self.sections = QTabWidget()
        widgets.arrow_tabs(self.sections)  # (the app's tab row: arrows at its end when the tabs do not fit)
        self.sections.setAccessibleName(tr("Inspection"))
        self.history_box, self.always_box = history_box, always_box
        self.section_titles = {}
        # (Blocked and History are tabs of the one table now: Refused, Timed out, All. The Blocked section reads what
        # the sandboxes refused without a question for it, unseen, and does what is allowed about those.)
        for widget, title in ((self.allowed, tr("Allowed now")), (always_box, tr("Remembered"))):
            self.section_titles[widget] = title
            self.sections.addTab(widget, title)
        for hidden in (self.blocked, history_box):  # (children of the page: they go with it)
            hidden.setParent(self)
            hidden.hide()
        self.inspection = QWidget()
        inspection_layout = QVBoxLayout(self.inspection)
        inspection_layout.setContentsMargins(0, 0, 0, 0)
        inspection_layout.addWidget(self.header)
        inspection_layout.addWidget(self.sections, 1)
        self.page_tabs = QTabWidget()
        widgets.arrow_tabs(self.page_tabs)
        self.page_tabs.setAccessibleName(tr("Approvals"))
        # The supply-chain check of the project of the tab shown (set_active_tab), on its host.
        from .supply_chain_view import SupplyChainView
        self.supply_chain = SupplyChainView(sai)
        self.supply_chain.counted.connect(lambda count: self.count_section(self.supply_chain, count))
        self.supply_chain.show_files.connect(self.show_files)
        for widget, title in ((open_box, tr("tab|Questions")), (self.inspection, tr("Inspection")),
                              (self.supply_chain, tr("Supply chain"))):
            self.section_titles[widget] = title
            self.page_tabs.addTab(widget, title)
        self.page_tabs.setTabToolTip(0, tr("What your sandboxes ask now, on every host: answer it here"))
        self.page_tabs.setTabToolTip(1, tr("One sandbox at a time: what it may reach and why, what it was given during "
                                           "the run, and what is remembered for the projects"))
        self.page_tabs.setTabToolTip(2, tr("The project's lockfiles and CI files checked for risky packages, on the "
                                           "project's host"))
        self.section_counts = {}
        self.blocked.counted.connect(lambda count: self.show_all())
        self.allowed.counted.connect(lambda count: self.count_section(self.allowed, count))
        self.header.changed.connect(self.context_changed)
        self.header.changed.connect(self.mirror_header)  # (a sandbox chosen in the header is the chooser's too)
        self.sections.currentChanged.connect(lambda _=0: self.section_shown())
        self.page_tabs.currentChanged.connect(lambda _=0: self.section_shown())
        layout.addWidget(self.page_tabs, 1)
        self.entries, self.questions, self.labels, self.seen, self.history_key = [], {}, {}, set(), None
        self.entry_keys, self.local_pending = [], []
        # The other hosts: {host: [RemoteQuestion]} as last read, why a host did not answer, the reads running
        # ({host: ThreadCall}) and the hosts to read once more when their read is done (after an answer).
        self.remote, self.remote_problems, self.remote_reading, self.remote_again = {}, {}, {}, set()
        self.remote_failures, self.remote_next = {}, {}  # hosts that do not answer: how often, when to ask again
        # When each host answered last (time.monotonic() when that read began), and the questions answered there
        # ({(host, run, id): time.monotonic() of the answer}) that a read begun after the answer still listed.
        self.remote_seen, self.answered_there = {}, {}
        self.hosts_reading, self.hosts_again, self.known_hosts = None, False, None
        # Questions only come from sandboxes that run: a host whose starts were read (the Sessions page, set_fleet)
        # and showed none running is not asked for questions at all (quiet), until a read of its starts shows one or
        # the app starts something there (woken: {host or None for every host: time.monotonic() until then}). This
        # machine the same way: while its registry lists no running sandbox, no question folder is read (scan).
        self.quiet_hosts, self.woken = set(), {}
        # The last scan of this machine applied ((open, answered, widest)): the same again, while no question counts
        # down anywhere, changes nothing on the page - nothing is done for it.
        self.local_read = None
        self.project, self.marked, self.project_pending = None, None, 0
        self.open_box = open_box
        self.records, self.contexts, self.always_token, self.always_loaded = {}, {}, 0, False
        # The answers on their way, per question ({(host, run, id): ThreadCall}): a slow host's answer (over SSH, up
        # to REMOTE_ANSWER_WAIT) never holds up the others, whose time runs.
        self.answers = {}
        self.answered_recently = set()  # questions answered from here, until they are no longer listed (the log)
        # Questions sandbox-ai had no open question of when answered from here (answered elsewhere, withdrawn, its
        # sandbox ended: question_gone): {key: time.monotonic()} until they are no longer listed - done, never sent
        # again (the user, 2026-11-29: the same ten answers went out again a second later, each an error notice).
        self.gone = {}
        # The answers of one click on several rows (act): counted, and said once when the last is back (batch_said).
        self.batch_report = None
        # Questions asked while a modal dialog blocks this page are offered in a window above it; the questions
        # open when it was closed are not offered again.
        self.questions_window, self.dismissed = None, set()
        # The page's own questions before an answer (Allow…, Block always…) are open: no Questions window above them,
        # where a second answer could be started on top of the first.
        self.confirming = 0
        # The keys of the answers (eventFilter): taken from the open questions and every widget in them (watch_keys),
        # while they are shown (keys_on).
        self.keys_on = False
        self.watch_keys(open_box)
        # The timer scans in a thread, so the questions are read even while something else keeps the window
        # busy; a newer scan (or a direct poll) makes an older result void.
        self.polling, self.generation = None, 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_soon)
        if interval:
            self.timer.start(interval)
        self.remote_timer = QTimer(self)
        self.remote_timer.timeout.connect(lambda: self.poll_remote(polled=True))
        remote_interval = (REMOTE_POLL if interval else 0) if remote_interval is None else remote_interval
        if remote_interval:
            self.remote_timer.start(remote_interval)
            QTimer.singleShot(0, lambda: self.poll_remote())
        # The app's page: its first scan in a thread too, after the window's first paint (MainWindow.eventFilter) or
        # at the timer's first tick (in a thread meanwhile it would slow the window's making and first paint down);
        # a page without its timer (the tests): scanned now.
        self.first_scan_due = bool(interval)
        if not interval:
            self.poll()

    def questions_place(self):
        """The Questions window's place and size (QWidget.saveGeometry) as it was left: while the app runs, else as
        the window's State kept it from the last run; None at first."""
        kept = getattr(self, "questions_geometry", None)
        if kept is None and self.details_store is not None:
            text = self.details_store.get("questions-window")
            if isinstance(text, str) and 0 < len(text) < 4096:
                kept = self.questions_geometry = QByteArray.fromBase64(text.encode())
        return kept

    def keep_questions_place(self, geometry):
        self.questions_geometry = geometry
        if self.details_store is not None:
            self.details_store.set("questions-window", bytes(geometry.toBase64()).decode())

    def first_scan(self):
        """The window has painted itself: the first scan (in a thread), unless the timer did it already."""
        if self.first_scan_due:
            self.poll_soon()

    def poll_soon(self):
        """Scan in a thread (the timer's way); the result is applied on the GUI thread."""
        self.first_scan_due = False
        if self.polling is not None:
            return
        self.generation += 1
        token = self.generation
        self.polling = background(self.scan, SNAPSHOT_WAIT, timeout=SNAPSHOT_WAIT + 5,
                                  done=lambda result, error: self.polled(token, result, error))

    def scan(self, wait):
        """(open, answered) of this machine's questions and the policy's widest scope, read together. While no sandbox
        runs here (the registry, files and /proc only), no question folder and no policy is read: there can be no
        question (the widest scope stays as last read; it is read again with the first question)."""
        runs = self.sai.live_runs()
        self.last_runs = runs  # (read by update_context on the GUI thread: one assignment)
        if not runs:
            return self.with_ended(self.sai.approvals_snapshot(runs={}, wait=wait)), getattr(self, "max_scope", "once")
        # A session bridge (sandbox-ai bridge) asks from its own folder: its questions are answered here as well.
        # (and an MCP server's state directory: its gateway's tool-call questions)
        if hasattr(self.sai, "asking_runs"):
            asking = self.sai.asking_runs(runs)
        else:
            asking = {**runs, **(self.sai.bridge_runs() if hasattr(self.sai, "bridge_runs") else {})}
        snapshot = self.with_ended(self.sai.approvals_snapshot(runs=asking, wait=wait))
        try:
            widest = self.sai.max_scope()
        except Exception as _exc:  # noqa: BLE001
            # (a policy that cannot be read: the narrowest, sandbox-ai decides anyway)
            applog.swallowed("pages", "ApprovalsPage.scan: a policy that cannot be read: the narrowest, sandbox…", _exc)
            widest = "once"
        return snapshot, widest

    def with_ended(self, snapshot):
        """SNAPSHOT (open, answered) with the answers of this machine's ended runs among the answered: their run
        directories are gone, sandbox-ai kept what they asked and what was answered (backend.ended_questions)."""
        pending, answered = snapshot
        ended = self.sai.ended_questions() if hasattr(self.sai, "ended_questions") else []
        return self.with_kept((pending, [*answered, *ended] if ended else answered))

    def with_kept(self, snapshot):
        """SNAPSHOT (open, answered) with each answer the project still keeps "always" marked so ("kept": "always",
        as another host's list says it): Block always and Allow always are never shown as only "for this run"
        (review 2026-12-21 r3 L2). An older sandbox-ai that cannot say: as before."""
        pending, answered = snapshot
        if not answered or not hasattr(self.sai, "kept_always_questions"):
            return snapshot
        try:
            kept = self.sai.kept_always_questions()
        except Exception as _exc:  # noqa: BLE001 - a file that cannot be read: shown as before
            applog.swallowed("pages", "ApprovalsPage.with_kept: what the projects keep cannot be read", _exc)
            return snapshot
        if not kept:
            return snapshot
        marked = []
        for run, record, q in answered:
            result = q.get("result") if isinstance(q, dict) and isinstance(q.get("result"), dict) else None
            workspace = record.get("workspace") if isinstance(record, dict) else None
            if result and isinstance(workspace, str) and q.get("id") in kept.get(workspace_key(workspace), ()):
                q = {**q, "result": {**result, "kept": "always"}}
            marked.append((run, record, q))
        return pending, marked

    def polled(self, token, result, error):
        self.polling = None
        if token == self.generation:
            if error is None:
                result, self.max_scope = result
            self.apply(result, error)

    def poll(self, now=None):
        """Scan now (cached: a question file is parsed once; a few small files, no command)."""
        try:
            (result, self.max_scope), error = self.scan(POLL_WAIT), None
        except TimeoutError:  # a scan in a thread holds the cache (maybe stuck): its result, or the next, comes
            self.poll_soon()
            return
        except Exception as exc:  # noqa: BLE001 - shown, polled again
            result, error = None, exc
        self.generation += 1
        self.apply(result, error, now)

    def apply(self, result, error, now=None):
        if error is not None:
            applog.changed(("approvals host", LOCAL), "WARNING", "approvals", "this machine's questions cannot be "
                           f"read: {applog.error_text(error)}", quiet="DEBUG")
            self.local_read = None
            self.message.setText(tr("Cannot read the questions: {error}", error=printable_text(error)))
            return
        self.update_context()
        # What the sandboxes refused without a question (the Refused tab): read again now and then while it is shown.
        if self.state_tab() in ("refused", "all") and self.shown_now() and \
                time.monotonic() - getattr(self, "blocked_read", 0) > BLOCKED_REFRESH:
            self.blocked_read = time.monotonic()
            self.blocked.refresh()
        pending, answered = result
        read, previous = (pending, answered, self.max_scope), self.local_read
        self.local_read = read
        if read == previous and not any(entry_state(q) == "open" for _, q, _ in self.questions.values()):
            if self.sandboxes_changed():  # (a sandbox that runs now and has asked nothing yet: the chooser lists it)
                self.show_all(now)
            return  # nothing new, and no question anywhere whose time runs: the page stays as it is
        self.local_pending, self.local_answered = pending, answered
        if previous is None or answered != previous[1]:
            self.show_history(answered)
            if previous is not None:
                self.answers_changed()
        self.show_all(now)

    def answers_changed(self):
        """An answer was given - here or anywhere else (the web, the CLI, a notification): the lists that show what it
        changed follow it (review 2026-12-21 r3 L3) - Allowed now while it is shown, Remembered when the file of
        approvals changed since it was read."""
        if self.shown_now() and self.page_tabs.currentWidget() is self.inspection and \
                self.sections.currentWidget() is self.allowed:
            self.allowed.refresh()
        signature = self.sai.approved_signature() if hasattr(self.sai, "approved_signature") else None
        if signature is not None and self.always_loaded and signature != getattr(self, "always_signature", None) \
                and (self.always_host.currentData() or LOCAL) == LOCAL:
            self.load_always()
        self.always_signature = signature

    def show_all(self, now=None):
        """Every question of this machine and of the other hosts in one table (the tab chosen: open, allowed, refused,
        timed out, all), with what the sandboxes here refused without a question (Refused); new open ones are
        announced once, and only the open ones are counted as waiting."""
        rows = [(LOCAL, run, record, q) for run, record, q in self.local_pending] + \
            [(LOCAL, run, record, q) for run, record, q in getattr(self, "local_answered", [])] + [
            (host, q.get("run", ""), {}, q) for host in sorted(self.remote) for q in self.remote[host]]
        known = {(host, run, q.get("id")) for host, run, _, q in rows}
        rows += [entry for entry in self.blocked_rows() if (entry[0], entry[1], entry[3].get("question_id")) not in known]
        self.refresh_sandboxes(rows)
        self.show_open(rows, now)
        pending = [row for row in rows if entry_state(row[3]) == "open"]
        keys = {(host, run, q.get("id")) for host, run, _, q in pending}
        new = [(self.label_of(host, run, record, q), q, (host, run, q.get("id"))) for host, run, record, q in pending
               if (host, run, q.get("id")) not in self.seen]
        self.log_questions(new, keys)
        self.seen = keys
        self.offer_questions()
        self.pending_changed.emit(len(pending), new)

    def blocked_rows(self):
        """What the sandboxes shown above (Allowed now's choice) refused without a question of their own - by a rule,
        the network options, the mode, the policy, the kill switch (sandbox-ai approvals blocked) - as rows of the
        Refused tab: [(host, run, record, entry)]; a refusal of a question is that question's own row."""
        found = []
        for item in getattr(self.blocked, "entries", []) or []:
            if item.get("kind") in ("unanswered", "denied") and item.get("question"):
                continue  # (its question's own row says it)
            host = item.get("host") or LOCAL
            run = str(item.get("run") or "")
            ident = "blocked:" + json.dumps([item.get("kind"), item.get("what"), item.get("source")], sort_keys=True)
            found.append((host, run, self.header.runs.get(run, {}), BlockedRow(item, ident)))
        return found

    def state_tab_changed(self):
        """Another tab of the table: its rows; what was refused without a question is read when it is shown."""
        if self.state_tab() in ("refused", "all"):
            self.blocked.refresh()
        self.show_all()

    def state_tab(self):
        return self.state_tabs.tabData(self.state_tabs.currentIndex()) or "open"

    def log_questions(self, new, keys):
        """The questions that came (NEW) and those no longer listed (SEEN before, not in KEYS) into the log at INFO,
        once each: who asks, on which host, what (redacted) and how long it may wait; a question gone without an answer
        from here was answered elsewhere, timed out (sandbox-ai refused it) or its start ended."""
        for label, question, key in new:
            try:
                left = self.timing((key[1], question, key[0]))[1]
            except Exception as exc:  # noqa: BLE001 - only the line's note
                applog.swallowed("pages", "ApprovalsPage.log_questions: the time left of a question", exc)
                left = None
            where = "this machine" if key[0] == LOCAL else printable(key[0])
            timed = isinstance(left, (int, float)) and left
            wait = f" ({left:.0f} s to answer it, else it is refused)" if timed else ""
            applog.log("INFO", "approvals", f"question {printable(key[2])[:60]} from {printable(label)} on {where}: "
                       f"{applog.redact(describe(question))[:300]}{wait}")
        for key in sorted(set(getattr(self, "seen", ()) or ()) - set(keys), key=str):
            mine = key in self.answered_recently or key in self.answered_there
            applog.log("INFO" if not mine else "DEBUG", "approvals", f"question {printable(key[2])[:60]} on "
                       f"{'this machine' if key[0] == LOCAL else printable(key[0])} is no longer asked"
                       + (" (answered here)" if mine else " (answered elsewhere, its time ran out - sandbox-ai refused "
                                                         "it - or its start ended)"))
            self.answered_recently.discard(key)
            self.gone.pop(key, None)

    def label_of(self, host, run, record, question):
        """Which sandbox asks, and on which host when it is not this machine."""
        if host == LOCAL:
            return asker(run, record)
        return tr("{sandbox} on {host}", sandbox=printable(question.get("sandbox") or run), host=printable(host))

    # -- the other hosts --

    def poll_remote(self, hosts=None, polled=False):
        """Read the open questions of the other hosts in threads, one read per host at a time: HOSTS (after an answer
        there; read once more when a read of it runs already), or every host of `sandbox-ai hosts`."""
        if hosts is not None:
            for host in hosts:
                if host in self.remote_reading:
                    self.remote_again.add(host)
                else:
                    self.read_host(host)
            return
        # A host whose read hangs (it gives up only after its timeout): its questions go after REMOTE_GRACE all the same.
        if [host for host in list(self.remote_problems) if host in self.remote and self.expire_remote(host)]:
            self.show_all()
        if self.hosts_reading is not None:
            self.hosts_again = True
            return
        self.hosts_polled = polled  # (the timer: hosts that did not answer wait; a refresh asks every host)
        self.hosts_reading = background(self.sai.remote_hosts, timeout=30, done=self.hosts_listed)

    def forget_host(self, name):
        """Host NAME was removed from the list (the Hosts page): its questions go at once, not at the next read."""
        if self.known_hosts is not None:
            self.known_hosts.discard(name)
        self.drop_host(name)
        self.remote_again.discard(name)
        self.fill_hosts(sorted(self.known_hosts or ()))
        self.show_remote_note()
        self.show_all()

    def drop_host(self, name):
        self.sandbox_memory.pop(name, None)
        for store in (self.remote, self.remote_problems, self.remote_seen, self.remote_failures, self.remote_next):
            store.pop(name, None)
        for key in [key for key in self.answered_there if key[0] == name]:
            del self.answered_there[key]

    def fill_hosts(self, hosts):
        """The host choices of the question filter and of the remembered list: the choice stays while its host does
        (filled again only when the hosts changed: an open list must not close under the mouse every few seconds)."""
        if list(hosts) == getattr(self, "filled_hosts", None):
            return
        self.filled_hosts = list(hosts)
        remembered_on, history_of = self.always_host.currentData(), self.history_host.currentData()
        for combo, extra in ((self.host_filter, [(tr("All hosts"), None)]), (self.always_host, []),
                             (self.history_host, [])):
            chosen = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            for text, data in extra + [(tr("This machine"), LOCAL)] + [(printable(host), host) for host in hosts]:
                combo.addItem(text, data)
            index = combo.findData(chosen)
            combo.setCurrentIndex(index if index >= 0 else 0)
            combo.blockSignals(False)
        if self.always_host.currentData() != remembered_on and self.always_loaded:
            self.load_always()  # its host is gone: this machine's list, not that host's rows under another name
        if self.history_host.currentData() != history_of:
            self.load_history()

    def show_host(self, host):
        """List only HOST's questions (None: every host's), e.g. for Hosts › Show questions."""
        index = self.host_filter.findData(host)
        if index < 0 and host is not None:  # not read yet (the page was not polled since the host came)
            self.fill_hosts(sorted({*(self.known_hosts or ()), host}))
            index = self.host_filter.findData(host)
        self.host_filter.setCurrentIndex(max(0, index))
        self.show_questions()
        self.show_all()

    def select_question(self, key):
        """Select the question KEY (host, run, id), e.g. from its notification; False when it is gone."""
        if key not in self.questions:
            return False
        self.show_questions()
        if self.host_filter.currentData() not in (None, key[0]):
            self.host_filter.setCurrentIndex(0)  # every host's: the question must be seen
        if self.sandbox_filter.currentData() is not None and \
                not self.in_sandbox((key[0], key[1], {}, self.questions[key][1])):
            self.sandbox_filter.setCurrentIndex(0)  # every sandbox's, for the same reason
            self.sandbox_memory.pop(self.host_filter.currentData(), None)
        self.show_all()
        row = find_row(self.open, key)
        if row < 0:
            return False
        self.open.clearSelection()
        self.open.selectRow(row)
        self.open.setFocus()
        return True

    def hosts_listed(self, hosts, error):
        self.hosts_reading = None
        hosts = list(hosts or []) if error is None else list(self.remote)
        self.known_hosts = set(hosts)
        self.fill_hosts(sorted(hosts))
        for gone in (set(self.remote) | set(self.remote_problems)) - set(hosts):
            self.drop_host(gone)
        now = time.monotonic()
        for host in hosts:
            # A host that did not answer is asked again after a while (remote_next), not every REMOTE_POLL: each look
            # is a Python process and an ssh that waits for its timeout. One where nothing runs is not asked (quiet).
            if host not in self.remote_reading and (not getattr(self, "hosts_polled", False)
                                                    or now >= self.remote_next.get(host, 0)) \
                    and not self.quiet(host, now):
                self.read_host(host)
        if self.hosts_again:
            self.hosts_again = False
            self.poll_remote()
        self.show_remote_note()
        self.show_all()

    def quiet(self, host, now=None):
        """True while HOST is not asked for questions: its starts were read last with none running, it lists no
        question, and the app has not started anything there within WAKE_SECONDS."""
        if host not in self.quiet_hosts or self.remote.get(host):
            return False
        now = time.monotonic() if now is None else now
        return not any(now < self.woken.get(key, 0) for key in (host, None))

    def set_fleet(self, fleet):
        """What the last reads of the hosts' starts showed (SandboxesPage.fleet: {host: {"active": starts running,
        paused or starting, None when not known}}): a host with none is not asked for questions any more; one that
        has one again (or is not known any more) is asked again at once."""
        for host, seen in (fleet or {}).items():
            if host == LOCAL:
                continue
            active = seen.get("active") if isinstance(seen, dict) else None
            if active == 0:
                if host not in self.quiet_hosts:
                    self.quiet_hosts.add(host)
                    if self.quiet(host):  # not asked any more: no note about its last read either
                        for store in (self.remote_problems, self.remote_failures, self.remote_next):
                            store.pop(host, None)
                        self.show_remote_note()
            elif host in self.quiet_hosts:
                self.quiet_hosts.discard(host)
                self.wake(host)

    def wake_hosts(self, hosts=None, seconds=WAKE_SECONDS):
        """The app started something on HOSTS (None: wherever, e.g. in a terminal): they are asked for questions for
        at least SECONDS from now on, whatever the last read of their starts said, and at once."""
        until = time.monotonic() + seconds
        for key in ([None] if hosts is None else hosts):
            if key != LOCAL:
                self.woken[key] = max(until, self.woken.get(key, 0))
        for host in (sorted(self.quiet_hosts) if hosts is None else hosts):
            if host != LOCAL and host in self.quiet_hosts:
                self.wake(host)

    def wake(self, host):
        """HOST is asked for questions again: now (or once more after the read that runs), whatever its back-off."""
        self.remote_next.pop(host, None)
        if self.known_hosts is not None and host not in self.known_hosts:
            return
        if host in self.remote_reading:
            self.remote_again.add(host)
        else:
            self.read_host(host)

    def read_host(self, host, wait=False):
        """Read HOST's questions in a thread. WAIT: the long poll - `approvals watch` there waits for a change (at most
        WATCH_SECONDS), so one SSH command serves every change instead of one every REMOTE_POLL ms; a host that does
        not know `watch` is read as before, by the timer."""
        started = time.monotonic()
        extra = backend.WATCH_SECONDS + backend.REMOTE_QUESTION_WAIT if wait else 0
        self.remote_reading[host] = background(
            self.sai.host_questions, host, backend.REMOTE_QUESTION_WAIT + extra, True, wait,
            timeout=backend.REMOTE_QUESTION_WAIT + 15 + extra,
            done=lambda result, error, h=host: self.host_read(h, result, error, started))

    def host_read(self, host, result, error, started=None):
        self.remote_reading.pop(host, None)
        started = time.monotonic() if started is None else started
        if self.known_hosts is not None and host not in self.known_hosts:
            self.remote_again.discard(host)
            return  # removed from the list meanwhile: its questions are not answered from here any more
        if error is None:
            self.remote[host] = list(result or [])
            if self.remote_problems.get(host) is not None:
                applog.changed(("approvals host", host), "INFO", "approvals", f"the questions of {printable(host)} "
                               "are read again")
            self.remote_problems.pop(host, None)
            self.remote_next.pop(host, None)
            self.remote_failures.pop(host, None)
            self.remote_seen[host] = started
            # An answer there counts until a read that began after it no longer lists the question.
            listed = {(host, q.get("run", ""), q.get("id")) for q in self.remote[host]}
            for key, at in list(self.answered_there.items()):
                if key[0] == host and started >= at and key not in listed:
                    del self.answered_there[key]
        else:
            # Its last questions stay while their time runs, at most REMOTE_GRACE seconds after its last answer (a
            # host that answers again soon must not announce them anew; one that stopped answering must not keep
            # them, a page to open with no deadline included, for ever).
            self.remote_problems[host] = printable_text(error)[:200]
            applog.changed(("approvals host", host), "WARNING", "approvals", f"the questions of {printable(host)} "
                           f"cannot be read (asked again later): {applog.error_text(error)}", quiet="DEBUG")
            self.expire_remote(host)
            failures = self.remote_failures[host] = self.remote_failures.get(host, 0) + 1
            self.remote_next[host] = time.monotonic() + min(REMOTE_BACKOFF, REMOTE_POLL / 1000 * 2 ** failures)
        if host in self.remote_again:
            self.remote_again.discard(host)
            self.read_host(host)
        elif error is None and self.watching(host):
            self.read_host(host, wait=True)  # (the long poll: the next read waits there for a change)
        self.show_remote_note()
        self.show_all()

    def watching(self, host):
        """HOST is read by the long poll: its last read was an `approvals watch` that gave a stamp, the page still reads
        the other hosts (its timer runs) and nothing says the host needs no look (quiet)."""
        watched = getattr(self.sai, "questions_watched", None)
        return bool(watched and watched(host) is True and self.remote_timer.isActive() and not self.quiet(host)
                    and (self.known_hosts is None or host in self.known_hosts))

    def expire_remote(self, host, now=None):
        """The questions of HOST, a host that does not answer, that may still be listed: those whose time runs, while
        its last answer is at most REMOTE_GRACE seconds old."""
        now = time.monotonic() if now is None else now
        seen = self.remote_seen.get(host)
        kept = [q for q in self.remote.get(host, []) if q.timing()[1] != 0] \
            if seen is not None and now - seen <= REMOTE_GRACE else []
        if kept:
            self.remote[host] = kept
        elif self.remote.pop(host, None) is not None:
            for key in [key for key in self.answered_there if key[0] == host]:
                del self.answered_there[key]
            return True
        return False

    def show_remote_note(self):
        # A read of the hosts can end while the page is taken down: the page still valid, its note deleted already
        # (test_layout, 2026-12-02) - nothing to show then.
        from shiboken6 import isValid
        if not isValid(self.remote_note):
            return
        problems = sorted(self.remote_problems.items())
        self.remote_note.setVisible(bool(problems))
        self.remote_note.setText("\n".join(tr("{host}: no answer", host=printable(host)) + f" ({text})"
                                           for host, text in problems))

    def open_keys(self):
        """The questions that still wait for an answer from here, in their order: not those whose answer is on its
        way or taken by another host - one answer anywhere settles a question everywhere."""
        return [key for key in self.questions if not self.settled(key)]

    def offer_questions(self):
        """While a modal dialog blocks the window, open questions are shown in a window above it; one answered
        already (from its notification, say) is never offered again."""
        keys = set(self.open_keys())
        self.dismissed &= keys
        window = self.questions_window
        if window is not None and window.isVisible():
            if keys:
                window.show_questions()
            else:
                window.hide()
            return
        if not keys - self.dismissed or not self.blocked_by_dialog():
            return
        if window is None:
            window = self.questions_window = QuestionsWindow(self)
            window.finished.connect(lambda _=0: self.dismissed.update(self.questions))
            self.watch_keys(window)  # its Show and Hide turn the keys of the answers on and off
        window.show_questions()
        window.show()
        window.raise_()
        window.activateWindow()

    def blocked_by_dialog(self):
        """True while a modal dialog of another part of the app (a message, the wizard, Settings, the gallery) blocks
        the window: then the open questions are offered above it. Never over the answers' own confirmations (Allow…,
        Block always…, from this page or the Questions window): a second answer must not be stacked on the first."""
        modal = QApplication.activeModalWidget()
        if modal is None or self.confirming:
            return False
        window = self.questions_window
        return modal is not window and not (window is not None and window.isAncestorOf(modal))

    def set_project(self, path):
        """Questions of the current project's sandboxes are shown in bold, and counted in the box's title."""
        self.project = os.path.realpath(path) if path else None
        self.poll()

    # -- which sandbox the page is about --

    def set_active_tab(self, entry):
        """The window's active tab (a project's, a session's or a run's entry): Blocked and Allowed now follow it."""
        self.active_entry = dict(entry) if isinstance(entry, dict) else None
        path = self.active_entry.get("path") if self.active_entry else None
        self.supply_chain.set_project(path if isinstance(path, str) and path.startswith("/") else None,
                                      (self.active_entry or {}).get("host"))
        self.update_context()

    def show_supply_chain(self, entry=None):
        """The Supply chain tab, for the project of ENTRY (a tab's entry: its folder and host) or of the tab shown."""
        if isinstance(entry, dict):
            self.set_active_tab(entry)
        self.page_tabs.setCurrentWidget(self.supply_chain)

    def set_remote_starts(self, starts):
        """The running starts of the other hosts ({host: [(name, record)]}, SandboxesPage.remote_running): Blocked and
        Allowed now offer each of them (read and changed there)."""
        if self.header.set_remote(starts):
            self.context_changed()

    def update_context(self):
        runs = dict(getattr(self, "last_runs", {}) or {})
        if self.header.set_runs(runs, run_for_tab(self.active_entry, runs)):
            self.context_changed()
        else:
            self.header.show_state()

    def context_changed(self):
        self.header.show_state()
        # Hidden in the window (another page shown, the window in the tray): read when the page is shown, not at
        # every switch of the tabs - each was a Blocked read (the newest 4 MiB of every log) and a `sandbox-ai net
        # show` (a Python start) for a page nobody looked at.
        if not self.shown_now():
            self.context_stale = True
            return
        self.context_stale = False
        self.blocked.refresh(force=True)
        self.allowed.refresh()

    def shown_now(self):
        """False while the page sits hidden in its window; a page on its own (no window: the tests) always True."""
        return self.window() is self or self.isVisible()

    def section_shown(self):
        if self.page_tabs.currentWidget() is not self.inspection:
            return
        current = self.sections.currentWidget()
        if current is self.blocked:
            self.blocked.refresh()
        elif current is self.allowed:
            self.allowed.refresh()

    def count_section(self, widget, count):
        """A tab says how many entries it has (Questions: how many wait for an answer)."""
        for tabs in (self.page_tabs, self.sections):
            index = tabs.indexOf(widget)
            if index >= 0:
                title = self.section_titles.get(widget, "")
                text = f"{title} ({count})" if count else title
                if tabs.tabText(index) != text:
                    tabs.setTabText(index, text)

    def show_reach(self, host, run):
        """Inspection › Allowed now for RUN of HOST (Sessions › What it may reach…, a terminal tab's While it runs):
        everything it may reach and why, with Revoke…, Untaint…, Keep for later starts… and Copy as text."""
        if host == LOCAL and run not in self.header.runs:
            try:
                self.last_runs = self.sai.live_runs()  # (started a moment ago: not scanned yet)
            except Exception as exc:  # noqa: BLE001 - shown as not running
                applog.swallowed("pages", "ApprovalsPage.show_reach: the running sandboxes cannot be read", exc)
            self.update_context()
        self.header.choose(host, run)
        self.show_inspection("allowed")
        self.context_changed()

    def show_questions(self):
        """The Questions tab (a question's notification, Hosts › Show questions)."""
        self.page_tabs.setCurrentWidget(self.open_box)

    def show_inspection(self, section=None):
        """The Inspection tab, at SECTION ("allowed": Allowed now, "always": Remembered; None: as it was left) - every
        way to a section below the questions leads here (Sessions › What it may reach…, a refusal's Forget)."""
        widget = {"allowed": self.allowed, "always": self.always_box}.get(section)
        if widget is not None:
            self.sections.setCurrentWidget(widget)
        self.page_tabs.setCurrentWidget(self.inspection)

    def of_project(self, record):
        workspace = record.get("workspace") if isinstance(record, dict) else None
        return bool(self.project and workspace and os.path.realpath(str(workspace)) == self.project)

    def show_open(self, pending, now=None):
        """PENDING: [(host, run, record, question)] of every state, LOCAL ones first; the table lists those of the
        host and the tab chosen."""
        # In the order they were asked first, the oldest on top, each host's apart (this machine's first, then the
        # others by name): a question a retry opened again keeps its place, and the ids are compared as numbers ("10"
        # after "9"). (The answered tabs are sorted by their answers below.) Equal in all that (asked in the same
        # second with the same id: two runs, two hosts): by the run's name, then the id as text - never in the order
        # the runs and hosts were read in, which differs from one read to the next (user 2026-12-26: "die einträge
        # ... schwanken in ihrer position").
        pending = sorted(pending, key=listed_order)
        keys = [(host, run, q.get("id")) for host, run, _, q in pending]
        waiting = [entry for entry in pending if entry_state(entry[3]) == "open"]
        self.project_pending = sum(1 for host, _, record, _ in waiting if host == LOCAL and self.of_project(record))
        elsewhere = sum(1 for host, *_ in waiting if host != LOCAL)
        title = tr("Questions from every host")
        if elsewhere:
            title += "  " + tr("({count} waiting on other hosts)", count=elsewhere)
        if self.project_pending:
            title += "  " + tr("({count} of the current project)", count=self.project_pending)
        self.open_box.setTitle(title)
        if hasattr(self, "page_tabs"):
            self.count_section(self.open_box, len(waiting))
        # The questions themselves are taken every time (a host's newer read counts down from its own time left).
        self.questions = {key: (run, q, host) for key, (host, run, _, q) in zip(keys, pending)}
        self.labels = {key: self.label_of(host, run, record, q) for key, (host, run, record, q) in zip(keys, pending)}
        self.records = {key: record for key, (_, _, record, _) in zip(keys, pending)}
        # The table lists the questions of the host and the tab chosen (all are counted, announced and offered).
        chosen = self.host_filter.currentData()
        pending = [entry for entry in pending if chosen is None or entry[0] == chosen]
        pending = [entry for entry in pending if self.in_sandbox(entry)]  # (the sandbox chosen: approvals_bulk)
        counts = {key: 0 for key, _ in STATE_TABS}
        for entry in pending:
            counts[entry_state(entry[3])] += 1
            counts["all"] += 1
        for index, (key, label) in enumerate(STATE_TABS):
            text = f"{tr(label)} ({counts[key]})"
            if self.state_tabs.tabText(index) != text:
                self.state_tabs.setTabText(index, text)
        tab = self.state_tab()
        pending = [entry for entry in pending if tab == "all" or entry_state(entry[3]) == tab]
        if tab != "open":
            # The newest ANSWER first, the same for every run, host and look (backend.answer_order): not by when the
            # question was asked - one that waited a minute for its answer sat among those asked a minute later, and
            # the answers of one second came oldest first, so the list looked shuffled (user 2026-12-01, the Allowed
            # tab). The open ones keep the order they were asked in: the oldest, nearest its time out, stays on top.
            # (stable: answers equal in it keep the order above, by host, run and id)
            pending.sort(key=lambda entry: backend.answer_order(entry[3]), reverse=True)
        if hasattr(self, "none_waiting"):
            self.none_waiting.setVisible(not pending)
            self.none_waiting.setText(tr("Nothing is waiting for an answer.") if tab == "open" else
                                      tr("Nothing here."))
        keys = [(host, run, q.get("id")) for host, run, _, q in pending]
        states = [state_text(q) for _, _, _, q in pending]
        if keys != self.entry_keys or self.marked != self.project or states != getattr(self, "entry_states", None):
            self.marked = self.project
            had_selection = selected_rows(self.open) != []
            self.entry_keys, self.entry_states = keys, states
            self.entries = [(run, q, host) for host, run, _, q in pending]
            self.contexts = {key: text for key, text in self.contexts.items() if key in self.questions}
            # fill() selects the highlighted questions again where they now are, or nothing when they are gone.
            # (an answer of an ended run: no record is left, its "sandbox" says which one it was, with the session's
            # name; greyed out - the status colour of what is over - and its first cell says why)
            fill(self.open, [[asker(run, record) if host == LOCAL and not ended(q) else printable(q.get("sandbox") or run),
                              kind_name(q.get("kind")), describe(q), "", state_text(q),
                              tr("this machine") if host == LOCAL else printable(host)]
                             for host, run, record, q in pending],
                 colors=["muted" if ended(q) else {"allowed": "ok", "refused": "bad", "timeout": "warn"}.get(
                     entry_state(q)) for _, _, _, q in pending],
                 tooltips=[ENDED_WHY() if ended(q) else None for _, _, _, q in pending], keys=keys)
            if not had_selection and self.current() is None and len(self.entries) == 1 and tab == "open":
                # The one open question (e.g. after its notification) is ready to answer; a selection that
                # just lost its question never moves to another one.
                self.open.selectRow(0)
            for row in range(self.open.rowCount()):
                key = row_key(self.open, row)
                entry = self.questions.get(key)
                mine = self.of_project(self.records.get(key))
                for column in range(self.open.columnCount()):
                    if mine or (column == 2 and entry and entry[1].get("kind") == "browser"):
                        item = self.open.item(row, column)
                        font = item.font()
                        font.setBold(True)
                        item.setFont(font)
                        if mine and column == 0:
                            item.setToolTip(safe_tooltip(tr("A sandbox of the current project")))
            fit_columns(self.open)  # bold text is wider
            self.selection_changed()
        # The cells themselves, collected first; set with the sorting off, then sorted once: sorted by Asked or Time
        # left (a header clicked once: the window's state keeps it), each cell set moved its row at once (Qt re-sorts
        # a changed cell), among rows that still had the second before - of questions asked in the same second, the
        # first one set went below the others, and back at the next second: the rows swapped every second (user
        # 2026-12-26: "die liste sich mit den sekunden ändert"). Sorted once after them, rows equal in the column keep
        # their order (a stable sort).
        cells = [(self.questions.get(row_key(self.open, row)), self.open.item(row, 3), self.open.item(row, 4))
                 for row in range(self.open.rowCount())]
        sorting = self.open.isSortingEnabled() and self.open.horizontalHeader().sortIndicatorSection() in (3, 4)
        if sorting:
            self.open.setSortingEnabled(False)
        before = [(asked.text(), cell.text()) for _, asked, cell in cells if asked is not None and cell is not None]
        for entry, asked, cell in cells:
            if entry is None or asked is None or cell is None:
                continue
            age, left = self.timing(entry, now)
            asked.setText(ago(age) if age is not None else "?")
            asked.setData(SORT_ROLE, age if age is not None else -1)
            # The tabs of the answered questions are in the order of the answers, this column says when it was ASKED:
            # when it was answered is its tooltip.
            answered_at = backend.parse_time(entry[1].get("answered")) if entry_state(entry[1]) != "open" else None
            asked.setToolTip(safe_tooltip(tr("Answered {when}", when=ago(max(0, (time.time() if now is None else now)
                                                                              - answered_at))))
                             if answered_at is not None else "")
            if entry_state(entry[1]) != "open":
                continue  # (said once by state_text: answered, refused or timed out)
            if self.key_of(entry) in self.answered_there:
                cell.setText(tr("answered"))
                cell.setData(SORT_ROLE, 1 << 30)
                cell.setForeground(QColor(theme.color("muted")))
            elif left is None:
                cell.setText(tr("no time limit"))
                cell.setData(SORT_ROLE, 1 << 30)
                cell.setForeground(self.open.palette().text())
            else:
                cell.setText(tr("{seconds} s", seconds=left) if left else tr("timed out"))
                cell.setData(SORT_ROLE, left)
                color = "bad" if left <= 10 else "warn" if left <= 30 else None
                cell.setForeground(QColor(theme.color(color)) if color else self.open.palette().text())
        if sorting:
            self.open.setSortingEnabled(True)  # (sorts by that column again: the rows set above, once)
        after = [(asked.text(), cell.text()) for _, asked, cell in cells if asked is not None and cell is not None]
        if any(len(new) > len(old) for pair_before, pair_after in zip(before, after)
               for old, new in zip(pair_before, pair_after)):
            # The columns were fitted before these cells had their text ("39…go"): wider where it grew.
            fit_columns(self.open)
        self.update_buttons()

    def timing(self, entry, now=None):
        """(age, seconds left) of ENTRY (run, question, host); another host's counts down from its own time left."""
        question = entry[1]
        if isinstance(question, backend.RemoteQuestion) and not ended(question):
            return question.timing(now)
        return backend.question_timing(question, now, default=self.seconds)

    def show_history(self, answered, host=LOCAL):
        """The history table: ANSWERED [(run, record, question)] of HOST - only of the host chosen (this machine's
        scans never replace a host's rows)."""
        if host != (self.history_host.currentData() or LOCAL):
            return
        key = (host,) + tuple((run, q.get("id"), json.dumps(q.get("result"), sort_keys=True)) for run, _, q in answered)
        if key == self.history_key:
            return
        self.history_key = key
        rows, colors, keys, order = [], [], [], []
        # The newest first; of one second the highest id first, then by the run: never in the order the runs were read.
        for run, record, q in sorted(answered, key=lambda e: (*backend.asked_order(e[2]), str(e[0]),
                                                              str(e[2].get("id"))), reverse=True):
            result = q.get("result") if isinstance(q.get("result"), dict) else {}
            decision = result.get("decision")
            # Local time, as everywhere in the app; the scope (with the name where the name was allowed) and the
            # reason in the app's language (sandbox-ai records them in English).
            rows.append([widgets.local_time(q.get("time", ""), seconds=True), asker(run, record), describe(q),
                         {"allow": tr("allowed"), "deny": tr("denied")}.get(decision, tr("open")),
                         scope_text(result) or printable(str(result.get("scope") or "")),
                         reason_text(result.get("reason", ""))])
            colors.append("ok" if decision == "allow" else "bad" if decision == "deny" else None)
            keys.append((run, q.get("id")))
            order.append([str(q.get("time", "")), None, None, None, None, None])  # (Time sorts by the moment)
        fill(self.history, rows, colors, keys=keys, sort=order)

    def current(self):
        """(run, question, host) of the highlighted row, found by its key; None when nothing is selected."""
        rows = selected_rows(self.open)
        return self.questions.get(row_key(self.open, rows[0])) if rows else None

    def chosen(self):
        """(run, question, host) of every row selected, in the table's order."""
        keys = [row_key(self.open, row) for row in selected_rows(self.open)]
        return [self.questions[key] for key in keys if key in self.questions]

    def past_actions(self, entry):
        """What may be done about ENTRY, a question answered already (or an older sandbox's refusal of one nobody
        answered): allow, deny, ask-again - as its host's sandbox-ai says (approvals.entry_actions; another host
        lists them with the question)."""
        run, question, host = entry
        if isinstance(question, BlockedRow) or ended(question):
            return []
        if host != LOCAL:
            return list(question.get("actions") or [])
        try:
            module = self.sai.module("approvals")
            if not hasattr(module, "entry_actions"):
                return []
            return list(module.entry_actions({**question, "state": entry_state(question)},
                                             self.records.get(self.key_of(entry)) or {}, self.max_scope))
        except Exception as exc:  # noqa: BLE001 - nothing offered for it, said in the log
            applog.swallowed("pages", "ApprovalsPage.past_actions", exc)
            return []

    def fits(self, entry, action):
        """None when ACTION (allow - once -, allow-for-run, allow-always, deny, deny-once, block, ask-again) may be
        done on ENTRY, else why not."""
        run, question, host = entry
        scope = SCOPE_OF.get(action)
        if ended(question):
            return ENDED_WHY()
        if action in KIND_OF_ACTION:
            return kind_refused(self, entry, KIND_OF_ACTION[action])
        if action == KIND_HOST_ACTION:
            return kind_host_refused(self, entry)
        if isinstance(question, BlockedRow):
            if scope == "once":
                return tr("Refused without a question: “Allow for this run” allows it until this sandbox stops.")
            wanted = {"allow-for-run": "allow-run", "allow-always": "allow-always", "deny": "deny-run",
                      "ask-again": "ask-again"}.get(action)
            return None if wanted and wanted in (question["blocked"].get("actions") or []) else \
                tr("Not possible for this refusal (its reason, the security mode or the administrator's policy).")
        if backend.answerable(question):
            if action == "ask-again":
                return tr("Still open: its next try waits for your answer.")
            if scope is not None:
                return self.answer_rules(entry)["allow"] or self.scope_refused(entry, scope)
            return self.answer_rules(entry)["deny" if action == "deny-once" else action]
        if self.key_of(entry) in self.answers:
            return tr("The answer is on its way.")
        if scope == "once":
            return tr("Answered already: “Allow for this run” allows it until this sandbox stops.")
        if scope is not None and "allow" in self.past_actions(entry):
            return self.scope_refused(entry, scope)
        if action in self.past_actions(entry):
            return None
        return tr("Answered already: change it with Allow, Deny or Ask again where they are offered.") \
            if action in ("deny-once", "block") else tr("Not possible for this answer.")

    @property
    def answering(self):
        """An answer on its way (any question's), or None when none is."""
        return next(iter(self.answers.values()), None)

    @staticmethod
    def key_of(entry):
        run, question, host = entry
        return host, run, question.get("id")

    def widest(self, entry):
        """The widest allow ENTRY may get: this machine's policy, the run's security mode and the kind (as sandbox-ai
        caps it), or what the other host said of it (the same, there). A deny is never capped."""
        if entry is not None and entry[2] != LOCAL:
            scope = entry[1].get("max_scope")
            return scope if scope in backend.SCOPES else "once"
        if entry is not None:
            return local_widest(self.max_scope, self.records.get(self.key_of(entry)), entry[1],
                                remembers=self.push_remembers(entry[1]))
        return self.max_scope if self.max_scope in backend.SCOPES else "once"

    def push_remembers(self, question):
        """QUESTION is a push of this machine whose Allow always sandbox-ai keeps for the project: its repository and
        the rules of its warnings (approvals.push_question); False for any other question, or from an older sandbox-ai
        that does not know it."""
        if not isinstance(question, dict) or question.get("kind") not in ("push", "http") or \
                isinstance(question, backend.RemoteQuestion):
            return False
        try:
            module = self.sai.module("approvals")
            if question.get("kind") == "http":  # (a question of the URL guard: "always" is --decide in the project file;
                # the package guard's of an exact version: that version on the allow-list of every project)
                return bool(hasattr(module, "guard_question") and module.guard_question(question)) or \
                    bool(hasattr(module, "package_remembers") and module.package_remembers(question))
            return bool(hasattr(module, "push_question") and module.push_question(question))
        except Exception as exc:  # noqa: BLE001 - the run's own cap, said in the log
            applog.swallowed("pages", "ApprovalsPage.push_remembers", exc)
            return False

    def expired(self, entry, now=None):
        """True when sandbox-ai refused ENTRY already (its time is up and its sandbox-ai, older than 0.1.98, keeps no
        question open); a question to open a page has no deadline, one that timed out stays answerable."""
        if entry[1].get("kind") == "browser" or entry_state(entry[1]) != "open" or entry[1].get("state") == "open" \
                or (entry[2] == LOCAL and self.records.get(self.key_of(entry), {}).get("ask_timeout") is not None):
            return False
        return self.timing(entry, now)[1] == 0

    def answer_rules(self, entry):
        """{"allow", "deny", "block"}: None where the button may answer ENTRY, else why not."""
        if entry is None:
            why = tr("Select a question first.")
        elif ended(entry[1]):
            why = ENDED_WHY()
        elif self.key_of(entry) in self.answers:
            why = tr("The answer is on its way.")
        elif self.key_of(entry) in self.answered_there:
            why = tr("Answered: {host} lists it until it has read the answer.", host=printable(entry[2]))
        elif self.key_of(entry) in self.gone:
            why = GONE_TEXT()
        elif self.expired(entry):
            why = tr("Its time is up: sandbox-ai refused it already.")
        else:
            why = None
        rules = {"allow": why, "deny": why, "block": why}
        if why is None and entry[2] != LOCAL:
            rules["allow"] = self.remote_allow_refused(entry)
        elif why is None and self.widest(entry) is None:
            rules["allow"] = tr("This run approves at most once, and an allowed name stays pinned for the run: deny "
                                "it, or allow the name at the next start (--allow-host).")
        if why is None and entry[1].get("kind") not in ("connect", "dns"):
            rules["block"] = tr("Only names and addresses can be blocked always.")
        elif why is None and self.widest(entry) != "always":
            # (a block is remembered for the project as an allow always: the same caps - approvals.block_refused)
            record = self.records.get(self.key_of(entry)) if entry[2] == LOCAL else None
            mode = record.get("mode") if isinstance(record, dict) and isinstance(record.get("mode"), dict) else {}
            rules["block"] = tr("Block always is capped by the security mode {mode}: deny it for this run.",
                                mode=printable(mode["name"])) \
                if mode.get("name") and mode.get("approval_scope") in ("once", "run") else \
                tr("Block always is capped by the administrator's policy or the run's security mode: deny it for "
                   "this run.")
        return rules

    @staticmethod
    def allow_refused_words(reason):
        """Why another host allows only a deny (approvals list --json "allow_refused"), in the app's language where its
        sandbox-ai's English sentence is known (its DNS_ONCE; the app's own default for a null "max_scope") - the
        German page said it in English (weekly review R2-C, B15); any other reason as it came."""
        reason = str(reason or "")
        if reason.startswith("an allowed name stays pinned for the run"):
            return tr("This run approves at most once, and an allowed name stays pinned for the run: deny it, or allow "
                      "the name at the next start (--allow-host).")
        if not reason or reason == "its host allows only a deny":
            return tr("its policy or the run's security mode allows only a deny")
        return printable(reason)

    @staticmethod
    def remote_allow_refused(entry):
        """Why another host's question ENTRY cannot be allowed from here, or None: that host allows no allow (its
        policy, the run's mode), or its page cannot be opened here (refused there, not http/https, not whole)."""
        question = entry[1]
        if question.get("allow_refused") or question.get("max_scope") is None:
            return tr("On {host} this can only be denied: {reason}", host=printable(entry[2]),
                      reason=ApprovalsPage.allow_refused_words(question.get("allow_refused")))
        if question.get("kind") != "browser":
            return None
        if question.get("url_refused"):
            return tr("{host} does not let the page be opened elsewhere: {reason}", host=printable(entry[2]),
                      reason=printable(question["url_refused"]))
        if question.get("url_truncated"):
            return tr("The address came shortened from {host}: it is not opened here.", host=printable(entry[2]))
        if openable_url(question.get("url")) is None:
            return tr("Only http and https pages are opened here.")
        return None

    def update_buttons(self):
        chosen = self.chosen()
        entry = chosen[0] if chosen else None
        # Another host's page is opened here, where the human is: that host may have no screen at all.
        self.show_allow_text(entry)
        # Each button on the rows selected it fits; none fits: disabled, its tooltip says why (the first row's).
        for button, action in ((self.allow_button, "allow"), (self.allow_run_button, "allow-for-run"),
                               (self.allow_always_button, "allow-always"), (self.deny_button, "deny"),
                               (self.deny_once_button, "deny-once"), (self.block_button, "block"),
                               (self.ask_again_button, "ask-again")):
            why = [self.fits(one, action) for one in chosen]
            possible = any(reason is None for reason in why)
            set_enabled(button, possible, None if possible else (why[0] if why else tr("Select a question first.")))
        update_name_button(self, self, entry if len(chosen) == 1 else None)
        update_kind_button(self, self, entry if len(chosen) == 1 else None)
        arrange_answers(self, self, entry, self.open, main=self.selection_main(chosen))
        answers_for(self, tuple(self.key_of(one) for one in chosen))
        self.update_bulk()
        if self.questions_window is not None:
            self.questions_window.update_buttons()

    def act_name(self, scope, entry=None):
        """Allow the name (its menu, the right-click menu's All addresses of NAME): the question highlighted (one;
        ENTRY: the menu's), its NAME allowed with SCOPE - every address that proves to be it passes without a question
        (approvals allow ID --name)."""
        if entry is None:
            chosen = self.chosen()
            entry = chosen[0] if len(chosen) == 1 else None
        if fresh_click(self, self.message):
            return
        why = name_refused(self, entry, scope)
        if why:
            self.message.setText(why)
            return
        self.release_name(entry, scope)

    def menu_entry(self):
        """The row the right-click menu is for: the one highlighted (one of several: none)."""
        chosen = self.chosen()
        return chosen[0] if len(chosen) == 1 else None

    def release_name(self, entry, scope, parent=None):
        """Every address of ENTRY's NAME with SCOPE: an open question that offers its name is answered with it (as
        the Allow the name button did); a name only claimed, or one of an answered question, is released as net
        allow releases it (approvals allow ID --name: the connection goes on where it proves the name)."""
        question = entry[1]
        if scope == EVERY:  # (the name at every address, for the run: offered where it keeps asking)
            self.answer("allow", "run", entry=entry, parent=parent, name=True, every_address=True)
        elif scope == MIRRORS:  # (a workbench's package mirrors, for the run: approvals allow ID --mirrors)
            self.answer("allow", "run", entry=entry, parent=parent, mirrors=True)
        elif backend.answerable(question) and backend.name_offer(question) is not None:
            self.answer("allow", scope, entry=entry, parent=parent, name=True)
        else:
            self.release(entry, scope, name=True)

    def release_refused(self, entry, scope):
        """Why a name or a domain of ENTRY cannot be released with SCOPE (run or always), or None: its answer on its
        way, the administrator's policy, the run's security mode."""
        if entry is None:
            return tr("Select a question first.")
        if ended(entry[1]):
            return ENDED_WHY()
        if self.key_of(entry) in self.answers:
            return tr("The answer is on its way.")
        if scope == "once":
            return tr("A domain is released for this run or always.")
        if backend.SCOPES.index(scope) > backend.SCOPES.index(self.max_scope if self.max_scope in backend.SCOPES
                                                              else "always"):
            return tr("Allowed at most {scope} here: the administrator's policy (max_approval_scope).",
                      scope=tr("for this run") if self.max_scope == "run" else tr("once"))
        record = self.records.get(self.key_of(entry)) or {}
        mode = record.get("mode") if isinstance(record.get("mode"), dict) else {}
        cap = mode.get("approval_scope")
        if cap in backend.SCOPES and backend.SCOPES.index(scope) > backend.SCOPES.index(cap):
            return tr("Allowed at most {scope} here: the run's security mode.",
                      scope=tr("for this run") if cap == "run" else tr("once"))
        return None

    def release_domain(self, entry, domain, scope, shared=None, parent=None):
        """The domain DOMAIN of ENTRY and every name below it with SCOPE, asked first with what it opens (and, below
        a SHARED service, its risk by itself): approvals allow ID --domain DOMAIN [--yes]."""
        run = printable(entry[0])
        title = tr("Release {domain} for {run}", domain=printable(domain), run=run)
        text = tr("Release {domain} and every name below it for {run}? Every name below {domain} is reached, as its "
                  "connection proves it (HTTPS, port 443); other ports and plain HTTP still ask.",
                  domain=printable(domain), run=run)
        if scope == "always":
            text += "\n\n" + tr("Also for its later starts: written into the project's trusted .sandbox-ai.json "
                                 "(--allow-domain {domain}). Revoke (Inspection › Allowed now) takes it back for this "
                                 "run, Forget… (Inspection › Remembered) for later starts.", domain=printable(domain))
        if not ask_first(parent or self, "net-allow", title, text, tr("Release")):
            return
        if shared and not ask_first(parent or self, "shared-wildcard", title, tr(
                "{domain} lies below {suffix}, a shared service where anyone can rent a name: the agent could open any "
                "server anyone rents below {suffix}, and send data there.\n\nRelease it anyway?",
                domain=printable(domain), suffix=printable(shared)), tr("Release anyway")):
            return
        self.release(entry, scope, domain=domain, yes=bool(shared))

    def release_address(self, entry, address, scope, parent=None):
        """Every port of ENTRY's ADDRESS with SCOPE, asked first with what it opens: approvals allow ID --address (net
        allow --allow-net ADDRESS) - a port scan's next ports are asked about no more."""
        run = printable(entry[0])
        title = tr("Every port of {address} for {run}", address=printable(address), run=run)
        text = tr("Allow every port of {address} for {run}? Its next ports are not asked about any more (as "
                  "--allow-net {address}).", address=printable(address), run=run)
        if scope == "always":
            text += "\n\n" + tr("Also for its later starts: written into the project's trusted .sandbox-ai.json "
                                 "(--allow-net {address}).", address=printable(address))
        if backend.metadata_held(address):  # (a cloud's metadata service: opened as you choose, its risk said)
            text += "\n\n" + tr("Warning: {target} is a cloud's metadata service: the sandbox can take this host's "
                                 "cloud credentials there (its instance role, tokens).", target=printable(address))
        if not ask_first(parent or self, "net-allow", title, text, tr("Allow")):
            return
        self.release(entry, scope, address=True)

    def release(self, entry, scope, name=False, domain=None, yes=False, address=False):
        """Send the release of ENTRY's NAME or DOMAIN (approvals allow ID --name | --domain DOMAIN [--yes] --scope
        SCOPE; on another host through it) in the background; the note says what it released and whether the
        waiting connection went on."""
        key = self.key_of(entry)
        if key in self.answers:
            return
        run, question, host = entry
        ident = str(question.get("id", ""))
        if not self.sai.question_id.fullmatch(ident):
            self.message.setText(tr("Not a question of sandbox-ai: {ident}", ident=printable(ident)[:60]))
            return
        self.message.setText(tr("Sending the answer…"))
        applog.log("INFO", "approvals", f"release {'the domain ' + printable(domain) if domain else 'the name'} "
                                        f"(scope {scope}) of question {printable(ident)[:60]} of {printable(run)} on "
                                        f"{printable(host)}")
        done = lambda result, error: self.released(result, error, key, host)  # noqa: E731
        if host == LOCAL:
            self.answers[key] = background(lambda: self.sai.answer(ident, "allow", scope, name=name, domain=domain,
                                                                   yes=yes, **({"address": True} if address else {})),
                                           timeout=ANSWER_WAIT, work=True, done=done)
        else:
            argv = ["approvals", "allow", ident, "--scope", scope] + (["--name"] if name else []) + \
                (["--domain", domain] if domain else []) + (["--yes"] if domain and yes else []) + \
                (["--address"] if address else [])
            self.answers[key] = background(lambda: self.sai.host_answer(host, argv, timeout=REMOTE_ANSWER_WAIT - 30),
                                           timeout=REMOTE_ANSWER_WAIT, done=done)
        self.update_buttons()

    def released(self, result, error, key, host):
        """What a release said (its first line and how its connection went on), or why it was refused."""
        self.answers.pop(key, None)
        status, out, err = outcome(result, error)
        text = printable_text((out + err).strip())
        applog.log("INFO" if status == 0 else "WARNING", "approvals", f"release on {printable(host)}: exit status "
                   f"{status}" + (f"\n{applog.tail(out + err)}" if status != 0 else ""))
        if status != 0:
            why = text or tr("sandbox-ai refused the answer.")
            self.message.setText(tr("Not released: {why}", why=why))
            from .short_notices import short_notice
            short_notice(self, tr("Not released"), why, error=True)
        else:
            went_on = "its connection went on" in out or "the question is closed" in out
            self.message.setText(tr("Released: {what}", what=text.splitlines()[0][:400] if text else "") + " " + (
                tr("Its connection went on.") if went_on else tr("The question stays open where nothing proves the "
                                                                  "name for this connection.")))
        if host == LOCAL:
            self.poll()
        else:
            self.poll_remote([host])
            self.update_buttons()

    def add_release_refused(self, entry):
        """Why Add a release… cannot be offered for ENTRY, or None."""
        if entry is None:
            return tr("Select a question first.")
        if ended(entry[1]):
            return ENDED_WHY()
        if not release_prefill(entry):
            return tr("Offered for a connection: this question asks for something else.")
        return None

    def add_release(self, entry, parent=None):
        """Add a release…: the Sessions page's Allow… dialog for ENTRY's run, filled in with what it asks for (the
        window shows it); what it releases lets a waiting connection go on where it covers it."""
        prefill = release_prefill(entry) if entry is not None else None
        if prefill:
            applog.log("INFO", "approvals", f"add a release for {printable(entry[0])} on {printable(entry[2])}")
            self.release_wanted.emit(str(entry[2]), str(entry[0]), prefill)

    def show_allow_text(self, entry=None):
        """Allow once says what it does (another host's page: Open here and allow - opened here, allowed there)."""
        entry = self.current() if entry is None else entry
        self.allow_button.setText(tr("Open here and allow") if remote_browser(entry) else tr("Allow once"))
        self.allow_button.setAccessibleName(self.allow_button.text())

    def watch_keys(self, root):
        """The keys of the answers are taken from ROOT (the open questions, the Questions window) and every widget in
        it, also one added later: a filter on each of them. Never one on the whole application: a filter in Python
        sees every event of every object there, Chromium's of the terminal tabs too, and while it was on (the open
        questions shown), the next terminal tab ended the process - a segmentation fault (stability round 3, the
        soak)."""
        for widget in [root, *root.findChildren(QWidget)]:
            if not widget.property("answerKeys"):
                widget.setProperty("answerKeys", True)
                widget.installEventFilter(self)

    def eventFilter(self, watched, event):  # noqa: N802
        """Ctrl+Return (allow), Ctrl+Shift+D (deny for the run) and Ctrl+Shift+K (block always, asked first) while the
        focus is in the open questions (on this page, in their panel wherever it is docked, or in the Questions
        window): taken before any shortcut of the window, while one of them is shown (update_key_filter)."""
        kind = event.type()
        if kind in (QEvent.Type.Show, QEvent.Type.Hide) and (
                watched is self.open_box or watched is self.questions_window):
            if kind == QEvent.Type.Show:
                self.watch_keys(watched)
            QTimer.singleShot(0, self.update_key_filter)  # once the change of visibility is done
            return False
        if kind == QEvent.Type.ChildPolished and isinstance(event.child(), QWidget):
            self.watch_keys(event.child())  # (a widget put in later: ready by now, unlike at ChildAdded)
            return False
        if isinstance(watched, QWidget):
            arm_keys(watched, event)
        if kind in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress) and self.keys_on \
                and isinstance(watched, QWidget):
            action = shortcut_of(event)
            if action in PLAIN_KEYS and not in_question_list(watched):
                action = None  # Enter and Delete answer only in a list of questions (a box takes them otherwise)
            elif action in PLAIN_KEYS and not plain_keys_armed(watched):
                event.accept()  # a list the human did not choose (a window that just opened): the key answers nothing
                return True
            target = self.key_target(watched) if action else None
            if target is not None:
                event.accept()
                if kind == QEvent.Type.KeyPress:
                    target.shortcut(action)
                return True
        return False

    def key_target(self, widget):
        """Who answers a key pressed in WIDGET: the Questions window, this page (its open questions), or None."""
        window = self.questions_window
        if window is not None and window.isVisible() and (widget is window or window.isAncestorOf(widget)):
            return window
        box = self.open_box
        if box.isVisible() and (widget is box or box.isAncestorOf(widget)):
            return self
        return None

    def update_key_filter(self):
        window = self.questions_window
        try:
            self.keys_on = self.open_box.isVisible() or (window is not None and window.isVisible())
        except RuntimeError:  # the page is being deleted
            return

    def selection_main(self, chosen):
        """The main (emphasised) answer for the rows CHOSEN, which Enter in the list gives: main_scope of the first -
        Allow for this run on a connection or a lookup that may get it, Allow the name for this run from the second
        question for a name -, else Allow once. Allow the name answers one question: with several rows selected its
        button is off, and the main answer is their address for this run (else once), as highlighted."""
        entry = chosen[0] if chosen else None
        main = main_scope(self, entry) if entry is not None else "once"
        if main == "name" and len(chosen) > 1:
            main = "run" if self.fits(entry, "allow-for-run") is None else "once"
        return main

    def shortcut(self, action):
        if action == "allow-run":
            # Enter in the list: what the main (emphasised) button says (selection_main) - Allow the name for this
            # run, Allow for this run, else Allow once (a request, a tool call, a canary's alarm, a page to open, a
            # policy or mode that approves only once).
            chosen = self.chosen()
            main = self.selection_main(chosen) if chosen else None
            if main == "name":
                self.act_name("run")
            elif main == "run":
                self.act("allow-for-run")
            elif main == "once" and self.allow_button.isEnabled():
                self.act("allow")
            return
        button = {"allow": self.allow_button, "always": self.allow_run_button, "always-later": self.allow_always_button,
                  "deny": self.deny_button, "deny-key": self.deny_button, "block": self.block_button}[action]
        if button.isEnabled():
            button.click()

    def selection_changed(self):
        entry = self.current()
        why = why_asked(entry[1]) if entry else ""
        self.why.setText(why)
        self.why.setVisible(bool(why))
        self.arguments.show_for(entry[1] if entry else None)
        url = backend.question_url(entry[1]) if entry else None
        destination = entry[1].get("url_host") if entry and entry[2] != LOCAL and entry[1].get("kind") == "browser" \
            else None
        self.url.setVisible(bool(url or destination))
        if url and entry[2] != LOCAL:
            self.url.setText(tr("{host} asks to open: {url}", host=printable(entry[2]), url=url)
                             + (" " + tr("(shortened)") if entry[1].get("url_truncated") else ""))
        elif destination:  # the page itself stays on that host (url_refused): where it leads is said
            self.url.setText(tr("{host} asks to open a page on {destination}", host=printable(entry[2]),
                                destination=printable(destination)))
        else:
            self.url.setText(tr("Open in your browser: {url}", url=url) if url else "")
        self.update_buttons()
        self.show_context()

    def details_chosen(self, on):
        """Details opened or folded by hand: so for every question from now on (one that needs them still opens
        them by itself), and at the next start."""
        self.details_wanted = bool(on)
        if self.details_store is not None:
            self.details_store.section("checks")["approvals-details"] = bool(on)
            self.details_store.schedule()

    def show_lines(self):
        """The lists' rows on one line or two, as the check box says."""
        lines = 1 if self.one_line.isChecked() else 2
        for view in (self.open, self.history):
            widgets.row_lines(view, lines)

    def keep_details(self, store):
        """Whether Details is open and whether the rows take one line, kept in STORE (the window's State) as the
        human leaves them."""
        store.check("approvals-one-line", self.one_line)
        self.details_store = store
        self.details_wanted = store.section("checks").get("approvals-details") is True
        self.details_key = None
        self.show_details()

    def show_details(self):
        """Details for the selected question: there when it has any; open as the human wants it, or by itself for a
        question that cannot be answered safely from its line (needs_details). The same question again keeps what
        was done by hand."""
        entry = self.current()
        has = entry is not None and bool(self.why.text() or not self.arguments.isHidden() or self.context.text())
        self.details.setVisible(has)
        key = (entry[2], entry[0], entry[1].get("id")) if entry is not None else None
        if key != self.details_key:
            self.details_key = key
            self.details.setChecked(self.details_wanted or (has and needs_details(entry[1], self.arguments)))
        self.details_box.setVisible(has and self.details.isChecked())

    def show_context(self):
        """Details of the selected question, looked up once per question in a thread (a name lookup may
        take seconds); another host's from that host (host_context: its run's log is read there)."""
        entry = self.current()
        if not entry or entry[1].get("kind") not in ("dns", "connect") or isinstance(entry[1], BlockedRow):
            self.set_context("", [])
            return
        run, question, host = entry
        key = (host, run, question.get("id"))
        if key in self.contexts:
            self.set_context(*self.contexts[key])
            return
        self.contexts[key] = (tr("Reading what the run's log knows about it…"), [])
        self.set_context(*self.contexts[key])
        done = lambda result, error: self.context_ready(key, result, error)  # noqa: E731
        if host != LOCAL:
            background(host_context.question_context, self.sai, host, question, timeout=90, done=done)
            return
        background(self.sai.question_context, run, self.records.get(key, {}), question, timeout=30, done=done)

    def context_ready(self, key, result, error):
        if key not in self.questions:
            return
        self.contexts[key] = context_text(result) if error is None else \
            (tr("No details: {error}", error=printable_text(error)), [])
        entry = self.current()
        if entry and (entry[2], entry[0], entry[1].get("id")) == key:
            self.set_context(*self.contexts[key])

    def set_context(self, text, log):
        self.context.setText(text)
        self.context_log.setPlainText("\n".join(log))
        self.context_log_label.setVisible(bool(log))
        self.context_log.setVisible(bool(log))
        self.show_details()

    # -- the history of another host --

    def load_history(self):
        """The history of the host chosen, in the one table: this machine's from the scans; a host's from its
        questions in every state (host_questions), read in the background. The text box says only that it is being
        asked, or why there was no answer."""
        self.history_token += 1
        token, host = self.history_token, self.history_host.currentData() or LOCAL
        self.history.setVisible(True)
        self.history_text.setVisible(False)
        self.history_note.setText("")
        self.history_note.setVisible(False)
        self.history_key = None
        if host == LOCAL:
            self.show_history(getattr(self, "local_answered", []), LOCAL)
            return
        if host in self.remote:  # (read by the scans already: shown at once, then read again)
            self.show_history(host_context.answered(self.remote[host]), host)
        else:
            self.history.setVisible(False)
            self.history_text.setVisible(True)
            self.history_text.setPlainText(tr("Asking {host}…", host=printable(host)))
        background(self.sai.host_questions, host, timeout=90,
                   done=lambda found, error: self.history_ready(token, host, found, error))

    def history_ready(self, token, host, found, error):
        if token != self.history_token:
            return
        if error is not None:
            self.history.setVisible(False)
            self.history_text.setVisible(False)
            self.history_note.setText(tr("{host}: no answer", host=printable(host)) + said_fix.bracketed(error))
            self.history_note.setVisible(True)
            return
        self.history_text.setVisible(False)
        self.history.setVisible(True)
        self.show_history(host_context.answered(found or []), host)

    # -- allowed always --

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self.update_key_filter()
        if not self.always_loaded:
            self.load_always()
        if getattr(self, "context_stale", False):  # the sandbox shown changed while the page was hidden
            self.context_changed()

    def hideEvent(self, event):  # noqa: N802
        super().hideEvent(event)
        QTimer.singleShot(0, self.update_key_filter)

    def load_always(self, note=None):
        """What was allowed "always", per project (read from sandbox-ai's file in a thread); NOTE is shown
        when it is there (e.g. "Forgotten.")."""
        self.always_loaded = True
        self.always_signature = self.sai.approved_signature() if hasattr(self.sai, "approved_signature") else None
        self.always_token += 1
        token = self.always_token
        host = self.always_host.currentData() or LOCAL
        if host == LOCAL:
            background(self.sai.remembered, timeout=30,
                       done=lambda rows, error: self.always_ready(token, rows, error, note, host))
        else:  # `sandbox-ai approvals remembered --json` there, over SSH
            self.always_message.setText(tr("Asking {host}…", host=printable(host)))
            background(lambda: self.sai.host_remembered(host), timeout=90,
                       done=lambda rows, error: self.always_ready(token, rows, error, note, host))

    def always_ready(self, token, rows, error, note=None, host=LOCAL):
        if token != self.always_token:
            return
        self.always_shown = host
        if isinstance(error, AttributeError):
            self.always_message.setText(tr("This sandbox-ai version cannot list them yet: update it."))
            rows = []
        elif error is not None:
            self.always_message.setText(tr("Cannot read them: {error}", error=printable_text(error)))
            rows = []
        else:
            self.always_message.setText(note or ("" if rows else tr("Nothing is allowed always.")))
        # (each entry's kind: Forget… says what a running sandbox keeps - an allow, or the refusal of a block)
        self.always_kinds = {(project, entry): kind for project, entry, kind in rows}
        fill(self.always, [[printable(project), remembered_text(entry, kind), remembered_kind(kind)]
                           for project, entry, kind in rows], [("bad" if kind.startswith("blocked") else None)
                                                             for _, _, kind in rows],
             keys=[(project, entry) for project, entry, _ in rows])

    def forget(self):
        rows = selected_rows(self.always)
        if len(rows) > 1:
            self.forget_several([row_key(self.always, row) for row in rows])
            return
        key = row_key(self.always, rows[0]) if rows else None
        if not key:
            self.always_message.setText(tr("Select an entry first."))
            return
        project, entry = key
        host = getattr(self, "always_shown", LOCAL)  # the host whose list is shown, never the one chosen meanwhile
        if str(getattr(self, "always_kinds", {}).get(key, "")).startswith("blocked"):
            # (a running sandbox read its blocked lists at its start: it keeps refusing it - review r5 I2)
            text = tr("Forget the block of {entry} for {project}? The project's next sandboxes ask again. Sandboxes "
                      "running now keep refusing it until they end (allow it there on the Blocked tab).",
                      entry=remembered_text(entry, ""), project=printable(project))
        else:
            text = tr("Forget {entry} for {project}? The project's next sandboxes ask again. Sandboxes running now "
                      "keep what they already allowed until they end (take it back there with Sessions › Revoke…).",
                      entry=remembered_text(entry, getattr(self, "always_kinds", {}).get(key, "")),
                      project=printable(project))
        if host != LOCAL:
            text = tr("On {host}: {text}", host=printable(host), text=text)
        if not ask_first(self, "approval-forget", tr("Forget"), text, tr("Forget")):
            return
        if host == LOCAL:
            background(self.sai.forget_remembered, project, entry, owner=self, source=self.forget_button, timeout=90,
                       work=True, done=self.forgotten)
        else:
            background(lambda: self.sai.forget_remembered(project, entry, host=host), owner=self, work=True,
                       source=self.forget_button, timeout=120, done=self.forgotten)

    def forget_several(self, keys):
        """Forget… with several entries selected: one question naming them, then each (approvals forget)."""
        keys = [key for key in keys if key]
        host = getattr(self, "always_shown", LOCAL)  # the host whose list is shown, never the one chosen meanwhile
        kinds = getattr(self, "always_kinds", {})
        if any(str(kinds.get(key, "")).startswith("blocked") for key in keys):
            asked = tr("Forget these {count} entries? Their projects' next sandboxes ask again. Sandboxes running now "
                       "keep what they already allowed, and refusing what was blocked, until they end.",
                       count=len(keys))
        else:
            asked = tr("Forget these {count} entries? Their projects' next sandboxes ask again. Sandboxes running "
                       "now keep what they already allowed until they end (take it back there with Sessions › "
                       "Revoke…).", count=len(keys))
        text = widgets.several(asked, [f"{printable(entry)} ({printable(project)})" for project, entry in keys])
        if host != LOCAL:
            text = tr("On {host}: {text}", host=printable(host), text=text)
        if not keys or not ask_first(self, "approval-forget", tr("Forget"), text, tr("Forget")):
            return

        def forget(key):
            project, entry = key
            return self.sai.forget_remembered(project, entry) if host == LOCAL else \
                self.sai.forget_remembered(project, entry, host=host)

        def done(outcomes):
            failures = widgets.report_each(self, tr("Forget"), outcomes,
                                           lambda key: f"{printable(key[1])} ({printable(key[0])})")
            self.load_always(note=tr("Forgotten: {count} of {total}.", count=len(keys) - len(failures),
                                     total=len(keys)))
        widgets.run_each(forget, keys, owner=self, source=self.forget_button, timeout=120 * len(keys), done=done)

    def forgotten(self, result, error):
        status, out, err = outcome(result, error)
        self.load_always(note=printable_text((out + err).strip()) if status != 0 else tr("Forgotten."))

    def act(self, action):
        """A button (or its key): ACTION (allow - once -, allow-for-run, allow-always, deny, deny-once, block,
        ask-again) on every row selected it fits, at once - an open question (also one that timed out) is answered,
        an answered one changed (sandbox-ai approvals allow|deny|ask-again ID), what was refused without a question
        allowed as its entry offers (Allowed now's net allow, an exception rule). Undo takes the answers back for a
        few seconds."""
        if fresh_click(self, self.message):
            return
        chosen = [entry for entry in self.chosen() if self.fits(entry, action) is None]
        if not chosen:
            entry = self.current()
            self.message.setText(self.fits(entry, action) if entry else tr("Select a question first."))
            return
        if action == KIND_HOST_ACTION:
            # The host of each question chosen, once per host (the first of its rows asks for it).
            self.undoable, self.undo_batch = [], getattr(self, "undo_batch", 0) + 1
            self.undo_button.hide()
            self.batch_report = None
            for where in dict.fromkeys(self.sai.kind_host(entry[1]) for entry in chosen):
                entry = next(one for one in chosen if self.sai.kind_host(one[1]) == where)
                self.answer("allow", "run", entry=entry, all_of_kind=True, keep_host=True)
            return
        if action in KIND_OF_ACTION:
            # The whole kind of each question chosen, once per kind (the first of its rows asks for it).
            self.undoable, self.undo_batch = [], getattr(self, "undo_batch", 0) + 1
            self.undo_button.hide()
            self.batch_report = None
            for kind in dict.fromkeys(entry[1].get("category") for entry in chosen):
                entry = next(one for one in chosen if one[1].get("category") == kind)
                self.answer(KIND_OF_ACTION[action], "run", entry=entry, all_of_kind=True)
            return
        self.undoable, self.undo_batch = [], getattr(self, "undo_batch", 0) + 1
        self.undo_button.hide()
        scope = SCOPE_OF.get(action)  # an Allow button's scope
        blocked = []
        # Several rows: their answers are counted and said once, when the last is back (batch_said) - not one note
        # and one notice per row (ten "Not answered" notices for one click, the user 2026-11-29).
        report = {"batch": self.undo_batch, "sending": True, "sent": 0, "finished": 0, "ok": 0, "gone": 0,
                  "failed": [], "said": None} if len(chosen) > 1 else None
        self.batch_report = report
        for entry in chosen:
            question = entry[1]
            if isinstance(question, BlockedRow):
                blocked.append(question["blocked"])
                continue
            if backend.answerable(question):
                if scope is not None:
                    decision, given = "allow", scope
                elif action == "block":
                    decision, given = "deny", "always"
                else:
                    decision, given = "deny", "once" if action == "deny-once" else "run"
                sent = self.answer(decision, given, entry=entry)
            else:
                decision, given = "allow" if scope is not None else action, scope
                sent = self.change(entry, decision, scope)
            if sent and report is not None:
                report["sent"] += 1
                report["said"] = report["said"] or (decision, given, question.get("kind"))
        if report is not None:
            report["sending"] = False
            self.batch_said()
        if blocked:
            wanted = {"allow-for-run": "allow-run", "allow-always": "allow-always", "deny": "deny-run",
                      "ask-again": "ask-again"}[action]
            self.blocked.act(wanted, chosen=blocked)

    def change(self, entry, action, scope=None, undoing=False):
        """Change what the run decided about ENTRY, a question answered already: allow (for the run, or always where
        that is kept: SCOPE), deny (for the run) or ask-again - through `sandbox-ai approvals` there, in the
        background."""
        run, question, host = entry
        key, ident = self.key_of(entry), question.get("id", "")
        if key in self.answers or key in self.gone or not self.sai.question_id.fullmatch(str(ident)):
            return False
        scope = None if action != "allow" or scope in (None, "once") else scope
        applog.log("INFO", "approvals", f"{'undo: ' if undoing else ''}{action}"
                   f"{f' (scope {scope})' if scope else ''} on the answered question {printable(ident)[:60]} "
                   f"({question.get('kind', '?')}) of {printable(run)} on {printable(host)}")
        done = lambda result, error: self.answered(result, error, action, scope, host, None, key, entry=entry,  # noqa
                                                  undoing=undoing, batch=self.undo_batch)
        if host == LOCAL:
            self.answers[key] = background(self.sai.answer, ident, action, scope, timeout=ANSWER_WAIT, work=True,
                                           done=done)
        else:
            argv = ["approvals", action, ident, *(["--scope", scope] if scope else [])]
            self.answers[key] = background(lambda: self.sai.host_answer(host, argv, timeout=REMOTE_ANSWER_WAIT - 30),
                                           timeout=REMOTE_ANSWER_WAIT, done=done)
        self.message.setText(tr("Sending the answer…"))
        self.update_buttons()
        return True

    def undo(self):
        """Take back the answers just given (Undo): a question answered from open is asked again (the run forgets
        the answer: a connection allowed for the run is closed again), a changed answer is changed back. An "always"
        stays remembered for the project (Remembered: Forget lifts it); what was allowed as a refusal's entry is
        undone on Allowed now."""
        items, self.undoable = list(self.undoable), []
        self.undo_timer.stop()
        self.undo_button.hide()
        self.undo_batch = getattr(self, "undo_batch", 0) + 1
        for entry, action, scope, was_open in items:
            question = entry[1]
            if was_open:
                back, back_scope = "ask-again", None
            elif action == "ask-again":
                result = question.get("result") if isinstance(question.get("result"), dict) else {}
                back, back_scope = ("allow" if result.get("decision") == "allow" else "deny"), "run"
            else:
                back, back_scope = ("deny" if action == "allow" else "allow"), "run"
            self.answers.pop(self.key_of(entry), None)
            self.change(entry, back, back_scope, undoing=True)
        self.undo_note = tr("Undone for the run; “always” stays remembered for the project until you forget it "
                            "under Inspection › Remembered.") if any(scope == "always" for _, _, scope, _ in items) else tr("Undone.")
        self.message.setText(tr("Undoing…"))

    def answer(self, decision, scope=None, entry=None, parent=None, open_here=False, asked=False, name=False,
               all_of_kind=False, keep_host=False, every_address=False, mirrors=False, private=False):
        """Send the answer in the background (`sandbox-ai approvals` may take up to a minute; on another host through
        `sandbox-ai hosts run HOST --`), one per question: a slow host's answer holds up no other question. It goes
        at once, as clicked - no question first, also not for "always" (Undo beside the note takes it back): Allow
        takes the SCOPE of its button (default once; one the caps forbid is not sent: said why); Deny lasts for the
        run (as the web interface's and the command line's), SCOPE "once" (Deny once) this time only; Block always
        is a deny with the scope "always".
        A question that timed out is still answered: its answer counts for the request's next try. ENTRY: the (run,
        question, host) to answer (default: the one highlighted); PARENT: the window asking; OPEN_HERE (a browser
        question of another host, always so for Allow): allowed there with --no-open, the page opened here once that
        host took the answer. ASKED: given from the question's notification. NAME: a connection's NAME allowed, not
        only its address (--name). ALL_OF_KIND: the answer for every question of its kind in this run, the open ones and
        the rest of it (--all-of-kind; scope run). KEEP_HOST (an allow with ALL_OF_KIND): for the push's host only and
        kept in the project file (--host --keep: pushes@HOST, later starts never ask). MIRRORS (an allow for the
        run): every package mirror its workbench question offers (--mirrors). PRIVATE (an allow of a lookup whose name
        points only at non-public addresses, the human's yes in private_offered): opened all the same (--private)."""
        entry = entry or self.current()
        if not entry or self.key_of(entry) in self.answers or self.key_of(entry) in self.answered_there:
            return False
        if keep_host and not (all_of_kind and decision == "allow"):
            return False
        if all_of_kind:
            refused = kind_host_refused(self, entry) if keep_host else kind_refused(self, entry, decision)
            if refused:
                self.message.setText(refused)
                return False
        run, question, host = entry
        key = self.key_of(entry)
        if key in self.gone:  # sandbox-ai had no open question of it: done, never sent again
            return False
        if decision == "deny":
            refused = self.answer_rules(entry)["deny"]  # (its time is up where its sandbox-ai keeps nothing open)
            if refused:
                self.message.setText(refused)
                return
            # A deny is for the run unless "once" was chosen (the Deny once button); "always" is Block always. The
            # policy caps allows only: a deny is never narrowed.
            scope = scope if scope in backend.SCOPES else "run"
        else:
            refused = self.answer_rules(entry)["allow"] if self.key_of(entry) not in self.answers else None
            if refused:
                self.message.setText(refused)
                return
            scope = scope if scope in backend.SCOPES else "once"
            refused = self.scope_refused(entry, scope)
            if refused:
                self.message.setText(refused)
                return
            # Another host's page is opened here (that host may have no screen): allowed there with --no-open.
            open_here = open_here or remote_browser(entry)
        url = openable_url(question.get("url")) if open_here and question.get("kind") == "browser" else None
        if open_here and url is None:
            self.message.setText(tr("Only http and https pages are opened here."))
            return
        # Answered meanwhile (in the other window): not sent.
        if key in self.answers or key in self.answered_there or key not in self.questions:
            return
        callback = question.get("callback") if isinstance(question.get("callback"), dict) else None
        if decision == "allow" and callback and (url is not None or host == LOCAL):
            # No question first (the answer goes as clicked): the note says what happens to the login's callback.
            self.message.setText(tr("Its login sends the browser back to {url} in the sandbox: sandbox-ai relays that "
                                    "one request into the sandbox (port {port} on this computer, 10 minutes at most). "
                                    "If that port is busy here, use the agent's device-code login instead.",
                                    url=printable(str(callback.get("url", "")))[:200],
                                    port=printable(str(callback.get("port", "")))[:8]))
        else:
            self.message.setText(tr("Sending the answer…"))
        ident = question.get("id", "")
        applog.log("INFO", "approvals", f"answer {decision} (scope {scope}) to question {printable(ident)[:60]} "
                                        f"({question.get('kind', '?')}) of {printable(run)} on {printable(host)}"
                                        + (" - the page is opened here" if url is not None else ""))
        batch = getattr(self, "undo_batch", 0)
        where = self.sai.kind_host(question) if keep_host else None
        done = lambda result, error: self.answered(result, error, decision, scope, host, url, key,  # noqa: E731
                                                  entry=entry, batch=batch, was_open=True, all_of_kind=all_of_kind,
                                                  keep_host=where)
        name = bool(name) and decision == "allow" and backend.name_offer(question) is not None
        # (the name at every address for the run: --every-address, where the question offers it)
        every = name and bool(every_address) and backend.every_address_offer(question) and scope == "run"
        mirrors = bool(mirrors) and decision == "allow" and scope == "run" and not name and not all_of_kind and \
            backend.mirrors_offer(question) is not None
        if host == LOCAL and all_of_kind:
            self.answers[key] = background(
                lambda: self.sai.answer(ident, decision, "run", all_of_kind=True, **({"keep_host": True}
                                                                                     if keep_host else {})),
                timeout=ANSWER_WAIT, work=True, done=done)
        elif host == LOCAL and mirrors:
            self.answers[key] = background(lambda: self.sai.answer(ident, decision, "run", open_only=True, mirrors=True),
                                           timeout=ANSWER_WAIT, work=True, done=done)
        elif host == LOCAL and name:
            self.answers[key] = background(lambda: self.sai.answer(ident, decision, scope, name=True, open_only=True,
                                                                   **({"every_address": True} if every else {})),
                                           timeout=ANSWER_WAIT, work=True, done=done)
        elif host == LOCAL:
            # sandbox-ai answers within 60 s; a call that hangs past that (e.g. on a stuck pipe) frees the buttons.
            # (--open-only: answered elsewhere meanwhile, it is not changed from here - "no open question", r3 M6)
            private = bool(private) and decision == "allow"
            self.answers[key] = background(lambda: self.sai.answer(ident, decision, scope, open_only=True,
                                                                   **({"private": True} if private else {})),
                                           timeout=ANSWER_WAIT, work=True, done=done)
        elif not self.sai.question_id.fullmatch(str(ident)):
            self.message.setText(tr("Not a question of sandbox-ai: {ident}", ident=printable(ident)[:60]))
            return
        else:
            argv = ["approvals", decision, ident, "--scope", scope] + (["--no-open"] if url is not None else []) + \
                (["--name"] if name else []) + (["--every-address"] if every else []) + \
                (["--mirrors"] if mirrors else []) + \
                (["--all-of-kind"] if all_of_kind else []) + \
                (["--host", "--keep"] if keep_host else []) + \
                (["--private"] if private and decision == "allow" else []) + \
                (["--open-only"] if self.sai.takes_open_only(host) else [])
            if url is not None and decision == "allow" and isinstance(question.get("callback"), dict):
                # A login's callback to the sandbox's loopback: this machine's catcher relays it (oauth_relay.py).
                self.answers[key] = background(
                    lambda: self.sai.host_answer_relaying(host, argv, ident, question.get("url"),
                                                          timeout=REMOTE_ANSWER_WAIT - 30),
                    timeout=REMOTE_ANSWER_WAIT, done=done)
            else:
                self.answers[key] = background(lambda: self.sai.host_answer(host, argv,
                                                                            timeout=REMOTE_ANSWER_WAIT - 30),
                                               timeout=REMOTE_ANSWER_WAIT, done=done)
        self.update_buttons()
        self.offer_questions()  # the Questions window lists it no more
        return True

    def scope_refused(self, entry, scope):
        """Why ENTRY cannot be allowed with SCOPE (once, run, always), or None - its button's tooltip while disabled,
        the note when it is asked for all the same (a key, a notification). As sandbox-ai caps it
        (approvals.widest_answer, past_cap): a canary's alarm and a page to open once; pushes, requests, tool calls
        and devices at most for the run; the administrator's policy and the run's security mode; another host's
        question as that host said (its max_scope). Whether it may be allowed at all is answer_rules'."""
        if scope == "once" or scope not in backend.SCOPES:
            return None
        run, question, host = entry
        kind = question.get("kind")
        if kind == "canary":
            return tr("A canary's alarm is answered this once: Allow once lets the sandbox go on, Deny stops it.")
        if kind in ONCE_ONLY or backend.question_url(question):
            return tr("A page is opened once: nothing is kept for it.")
        if malicious_package(question):
            return tr("A known malicious package version is allowed for this one download at most: never for the run "
                      "or for later sessions.")
        widest = self.widest(entry) if backend.answerable(question) else self.past_widest(entry)
        if widest is not None and backend.SCOPES.index(scope) <= backend.SCOPES.index(widest):
            return None
        words = {"once": tr("once"), "run": tr("for this run")}
        if host != LOCAL:
            return tr("{host} allows it at most {scope} (its policy, the run's security mode or the kind of "
                      "question).", host=printable(host), scope=words.get(widest, tr("once")))
        record = self.records.get(self.key_of(entry)) or {}
        mode = record.get("mode") if isinstance(record.get("mode"), dict) else {}
        policy = self.max_scope if self.max_scope in backend.SCOPES else "always"
        if kind in RUN_AT_MOST and widest == "run" and policy == "always" and \
                mode.get("approval_scope") in (None, "always"):
            if package_of(question) and package_of(question).get("allow"):
                return self.allowed_for_project(entry, record, package_of(question)["allow"], tr(
                    "A download is allowed at most for this run; its package can be allowed in every run of the "
                    "project."))
            if secret_of(question) and secret_of(question).get("allow"):
                return self.allowed_for_project(entry, record, secret_of(question)["allow"], tr(
                    "A request with a secret is allowed at most for this run (the same kind of value to the same "
                    "host is then not asked about again); that kind of value to that host can be allowed in every "
                    "run of the project."))
            return tr("Pushes, requests, tool calls and devices are allowed at most for this run: none of them is "
                      "kept for later sessions.")
        if mode.get("approval_scope") in backend.SCOPES and \
                backend.SCOPES.index(mode["approval_scope"]) <= backend.SCOPES.index(policy):
            return tr("Allowed at most {scope} here: the run's security mode.",
                      scope=words.get(mode["approval_scope"], tr("once")))
        return tr("Allowed at most {scope} here: the administrator's policy (max_approval_scope).",
                  scope=words.get(widest, tr("once")))

    def allowed_for_project(self, entry, record, command, text):
        """TEXT (why ENTRY is allowed at most for this run) with what allows it in every run of the project as its
        fix (live_fixes.with_fix: the button greyed with it stays pressable): asked once, then COMMAND - the allow-list
        command the guard's question names, sandbox-ai's own only (guard_allow_argv) - runs for the project of the
        run that asked (RECORD's workspace), and ENTRY is allowed for this run. Audit r4 P7: the command was shown
        to copy. Without a command of the guard's own or a project: plain words, nothing to run."""
        from . import live_fixes
        argv, project = guard_allow_argv(command), record.get("workspace")
        if argv is None or not isinstance(project, str) or not project:
            return tr("Pushes, requests, tool calls and devices are allowed at most for this run: none of them is "
                      "kept for later sessions.")

        def maker(widget, again=None):
            def fix():
                what = " ".join(argv[2:])
                if choose(self, tr("Allow always"), text + "\n\n" + tr(
                        "Allow {what} in every run of the project {project}, and this one for this run?",
                        what=printable(what), project=printable(project)),
                        [("do", tr("Allow in every run"))]) != "do":
                    return

                def done(result, error):
                    status, out, err = result if error is None else (1, "", printable_text(error))
                    if status != 0:
                        warn(self, tr("Allow always"), printable_text((err or out).strip()[-800:])
                             or tr("exit status {status}", status=status))
                        return
                    self.answer("allow", "run", entry=entry)
                background(self.sai.host_run, LOCAL, *argv, "--project", project, timeout=60, owner=self, work=True,
                           done=done)
            return fix
        return live_fixes.with_fix(text, maker)

    def past_widest(self, entry):
        """The widest scope an answered ENTRY may be allowed again with (sandbox-ai's approvals.past_cap: another
        host's as it said, max_scope), "run" where that is not known (an older sandbox-ai's own default)."""
        run, question, host = entry
        if host != LOCAL:
            scope = question.get("max_scope")
            return scope if scope in backend.SCOPES else "run"
        try:
            module = self.sai.module("approvals")
            if hasattr(module, "past_cap"):
                return module.past_cap({**question, "state": entry_state(question)},
                                       self.records.get(self.key_of(entry)) or {}, self.max_scope)
        except Exception as exc:  # noqa: BLE001 - the run's own default, said in the log
            applog.swallowed("pages", "ApprovalsPage.past_widest", exc)
        return "run"

    def settled(self, key):
        """True when the question KEY needs no answer from here any more: it is not open (answered elsewhere, ended,
        refused), or its answer is on its way, or another host took it and lists it until it has read it."""
        if key not in self.questions or key in self.answers or key in self.answered_there:
            return True
        return entry_state(self.questions[key][1]) != "open"

    def open_here(self):
        """A browser question of another host: allowed there without opening it (--no-open), opened here."""
        self.answer("allow", "once", open_here=True)

    def batch_said(self):
        """The answers of one click on several rows (act's batch_report), once the last is back: one line - what
        all of them were given ("Allowed once."), else how many were answered, how many were no longer open and
        how many failed (the first reason) - and one notice in the error colour only when some failed."""
        report = self.batch_report
        if report is None or report["sending"] or report["finished"] < report["sent"]:
            return
        self.batch_report = None
        if not report["sent"]:
            return
        total, failed = report["sent"], report["failed"]
        applog.log("INFO", "approvals", f"{total} answers of one click: {report['ok']} answered, {report['gone']} no "
                                        f"longer open, {len(failed)} not answered")
        if not report["gone"] and not failed:
            decision, scope, kind = report["said"] or ("allow", "once", None)
            self.message.setText(answered_note(decision, scope, kind))
            return
        said = [tr("Answered: {done} of {total}.", done=report["ok"], total=total)]
        if report["gone"]:
            said.append(tr("No longer open (answered elsewhere, withdrawn or ended), nothing to answer: {count}.",
                           count=report["gone"]))
        if failed:
            said.append(tr("Not answered: {count} ({why})", count=len(failed), why=failed[0]))
        self.message.setText(" ".join(said))
        if failed:
            from .short_notices import short_notice
            short_notice(self, tr("Not answered"), " ".join(said), error=True)

    def private_offered(self, text, decision, scope, entry):
        """An allow refused because the name points only at non-public addresses (TEXT says PRIVATE_SAID: the LAN,
        this host, a VPN): asked here whether to open them all the same - yes sends the answer again with --private,
        no leaves the question open. Never the option to type (dead-end round R06). True when it was asked."""
        if decision != "allow" or entry is None or PRIVATE_SAID not in text:
            return False
        why = text.removeprefix("sandbox-ai approvals: ").split("; open them anyway")[0].strip()
        if widgets.confirm(self, tr("Not a public address"), tr("{why}. Open it for the sandbox all the same?",
                                                                why=why), tr("Open anyway")):
            self.answer("allow", scope, entry=entry, private=True)
        else:
            self.message.setText(tr("Not answered: {why}", why=why))
        return True

    def answered(self, result, error, decision="deny", scope="once", host=LOCAL, url=None, key=None, entry=None,
                 undoing=False, batch=None, was_open=False, all_of_kind=False, keep_host=None):
        self.answers.pop(key, None)
        if key is not None and len(self.answered_recently) < 1000:
            self.answered_recently.add(key)
        status, out, err = outcome(result, error)
        text = printable_text((out + err).strip())
        # sandbox-ai had no open question of that ID: it was answered elsewhere, withdrawn or its sandbox ended - the
        # question is done, said in one quiet line, never in the error colour, and not sent again (self.gone).
        gone = status != 0 and question_gone(out + err)
        if gone and key is not None and len(self.gone) < 1000:
            self.gone[key] = time.monotonic()
        report = self.batch_report if batch is not None and self.batch_report is not None and \
            self.batch_report["batch"] == batch else None
        ident = entry[1].get("id", "?") if entry is not None and hasattr(entry[1], "get") else "?"
        if gone:
            applog.log("INFO", "approvals", f"answer {decision} (scope {scope}) on {printable(host)}: question "
                       f"{printable(ident)[:60]} is no longer open there (answered elsewhere, withdrawn or its sandbox "
                       "ended): done, not sent again")
        else:
            applog.log("INFO" if status == 0 else "WARNING", "approvals", f"answer {decision} (scope {scope}) on "
                       f"{printable(host)}: exit status {status}" + (f"\n{applog.tail(out + err)}" if status != 0
                                                                     else ""))
        if report is not None:
            report["finished"] += 1
            if gone:
                report["gone"] += 1
            elif status != 0:
                report["failed"].append(text or tr("sandbox-ai refused the answer."))
            else:
                report["ok"] += 1
        if gone:
            if report is None:
                self.message.setText(GONE_TEXT())
        elif status != 0:
            # No box with OK to click: a short notice in the error colour that goes by itself, and the same in the
            # note line below the table (to read it again; the log has it too). Several rows: said once (batch_said).
            why = text or tr("sandbox-ai refused the answer.")
            if report is None and self.private_offered(text, decision, scope, entry):
                pass  # (a name of the LAN: the human's choice asked, the answer sent again with it)
            elif report is None:
                self.message.setText(tr("Not answered: {why}", why=why))
                from .short_notices import short_notice
                short_notice(self, tr("Not answered"), why, error=True)
        elif decision == "allow" and not undoing and closed_note(out):
            # Allowed, but its name does not exist: sandbox-ai closed the question (denied for the run, nothing
            # opened) - said in one line and a notice that goes by itself, no error and nothing to undo.
            said = tr("Closed, not allowed: {why}", why=printable_text(closed_note(out))[:600])
            self.message.setText(said)
            from .short_notices import short_notice
            short_notice(self, tr("Question closed"), said)
        else:
            # (only what was done, in a few words: the table shows the question and its answer - the whole question
            # once more below it, a login's long address and all, said nothing new; the log keeps sandbox-ai's text)
            kind = entry[1].get("kind") if entry is not None and hasattr(entry[1], "get") else None
            if report is None:
                self.message.setText(getattr(self, "undo_note", tr("Undone.")) if undoing else
                                     kind_host_note(keep_host, out) if keep_host else
                                     kind_note(decision) if all_of_kind else answered_note(decision, scope, kind))
            if url is not None and decision == "allow":
                QDesktopServices.openUrl(url)
            if host != LOCAL and key is not None:
                self.answered_there[key] = time.monotonic()  # until a read begun from now on no longer lists it
            if entry is not None and not undoing and batch == getattr(self, "undo_batch", 0) and \
                    entry[1].get("kind") != "browser" and not all_of_kind:
                self.undoable.append((entry, decision, scope, was_open))
                self.undo_button.show()
                self.undo_timer.start(UNDO_MS)
        if report is not None:
            self.batch_said()
        if host == LOCAL:
            self.poll()
            if status == 0 and scope == "always" and self.always_host.currentData() == LOCAL:
                self.load_always()  # it is listed there now
        else:
            self.poll_remote([host])  # read again now, also when a read of it runs already
            self.update_buttons()
            if status == 0 and scope == "always" and self.always_host.currentData() == host:
                self.load_always()
