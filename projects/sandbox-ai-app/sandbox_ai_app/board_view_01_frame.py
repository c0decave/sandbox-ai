"""A part of board_view.py (see BOARD_VIEW_PARTS: the parts run in its namespace, in order). A mixin of BoardPage: the frame of the page: its state, Undo, the nodes of the graph, drops, menus and the clipboard."""
from __future__ import annotations


class BoardFrameMixin:
    """The frame of the page: its state, Undo, the nodes of the graph, drops, menus and the clipboard (BoardPage)."""

    def __init__(self, sai, terminal, settings=None):
        super().__init__()
        self.sai, self.terminal = sai, terminal
        self.settings = settings or (lambda: {})
        from . import image_changes  # (an image built, pulled or removed anywhere in the app: the board's lists anew)
        image_changes.follow(self, self.images_changed)
        self.board, self.directory, self.items, self.edges = B.Board(), None, {}, []
        self.check_token, self.restoring, self.inspected, self.launcher_ok = 0, False, None, None
        self.problems = []
        self.untrusted = {}  # {project key: path} of boards loaded from a project file nobody trusted yet
        # (host, folder) of the board shown when it came from a folder of another host (open_remote_project): no
        # project of this machine (directory None, no project tab), its folder that host's as it is there
        self.remote_project = None
        # {project key: {"digest", "trusted"}}: the project file each board was read from (digest None: none read), kept
        # with a draft; a draft from another or an untrusted version is asked about again (restore_saved)
        self.sources = {}
        self.reasked = None  # the notice of a draft asked about again (restore_saved), shown once the project is open
        self.ghost = None  # the drop indicator while something is dragged over the board
        self.project_request = None  # the window: open a folder dropped on the board as the project (in its tab)
        self.inspector_request = None  # the window: show the inspector's panel again (a part was selected)
        self.fold_request = None  # the window: fold the inspector's docked panel (Esc, the empty canvas); True if so
        self.close_request = None  # the window: close the properties, folded or floating (their OK and Cancel)
        self.fit_request = None  # the window: the properties' panel as big as the rows just made need
        self.kit_inventory, self.kit_loading = None, False  # sandbox-ai kits list --json, once read
        # The agent sessions of this machine that run (the Sessions page's look): what a Bridge part may join; and the
        # waiters of the Bridge parts of the starts made here (each makes its bridges once both sessions run).
        self.running_sessions, self.bridge_waiters = [], []
        # ... and those of the user's hosts ({host: entries named HOST:NAME}), read in the background when a Bridge
        # part is inspected (at most every HOST_SESSIONS_EVERY seconds, each host apart): offered grouped by host
        self.host_sessions, self.host_session_problems, self.host_sessions_asking = {}, {}, set()
        self.host_sessions_read, self.peer_field = None, None
        # The logins of each host's sessions (sandbox-ai login --status --sessions there): {host: its answer}, read in
        # the background when the part HOME and login is inspected or the board takes a login from a session (at most
        # every SESSION_LOGINS_EVERY seconds per host); "Login from" offers them, the checks use them.
        self.session_login_data, self.session_login_asking, self.session_login_when = {}, set(), {}
        # The Team part: team start's verdict on the board's host (team start --dry-run --json; (board state, host,
        # result or None, error or None) of the last answer) and the team's board as last read (team show --json)
        self.team_token, self.team_running, self.team_pending, self.team_verdict = 0, False, False, None
        self.team_board_token, self.team_shown, self.team_view = 0, None, None
        self.live_agents_init()  # the running start's agents on their parts (board_agents_live)
        self.live_parts_init()  # each part: in the running sandbox now, only in the options, or a restart
        self.llm_servers, self.llm_loading = None, False  # sandbox-ai llm list --json, for the agent's Model server
        # {host: its store and signed catalog (backend.host_toolchains)}, as last read for a toolchain field: what each
        # toolchain needs of the network (toolchain_needs_text); the launcher's plan of the board as last checked.
        self.toolchains_found, self.plan_found, self.needs_label = {}, (None, None), None
        self.reach_label, self.reach_button = None, None  # the Network part's "Opened by other parts" (reach_row)
        # Your images (sandbox-ai images list) and the variants' bases of the host it starts on: the services choose
        # from them, the checks and the score use them (None: not read yet).
        self.user_images, self.image_bases, self.user_images_loading = None, None, False
        self.image_templates = None  # sandbox-ai's own Containerfiles for services there (images templates)
        # Your images listed elsewhere (the Images page added or removed one): the image lists read them again when
        # opened next.
        from .name_fields import hub as names_hub
        names_hub().changed.connect(self.names_changed)
        self.state, self.saved_boards, self.restored = None, {}, set()  # drafts and zoom kept between starts
        self.history_restoring = False  # restore_history puts kept steps back: a Change folder only changes the board
        self.local_forbidden = self.read_forbidden()  # (this machine's: BoardPolicy.forbidden is the one that applies)
        self.policy_data = self.read_policy()
        self.policy_init()
        # The inspector is rebuilt after the signal that changed the model has returned: its widgets may be
        # the ones that sent it.
        self.inspect_timer = QTimer(self)
        self.inspect_timer.setSingleShot(True)
        self.inspect_timer.setInterval(0)
        self.inspect_timer.timeout.connect(lambda: self.inspect(self.board.node(self.inspected)
                                                                if self.inspected in self.items else None))
        # The properties' "More options" (begin_more): open or folded per kind of part for this app session; what a
        # finding opened once (not again after the user folded it); a row to put the keyboard in once it is shown.
        self.more_open, self.more_auto, self.more_focus = {}, set(), None
        self.more_header, self.more_section, self.option_fields = None, None, {}
        self.list_kinds = {}  # the kind chosen in a part's list field (list_fields_row), per kind of part
        layout = QVBoxLayout(self)
        self.folder = plain_label(tr("No project folder"), word_wrap=False)
        open_button = self.open_button = QPushButton(tr("Open project folder…"))
        # In the window, "Open project folder…" opens the folder in a tab of its own (open_request) - a folder of this
        # machine; with another host chosen, a folder of that host, opened on the board (open_project).
        self.open_request = None
        open_button.clicked.connect(lambda: self.open_request() if self.open_request and self.host() == LOCAL
                                    else self.open_project())
        new_button = self.gallery_button = QPushButton(tr("New from preset…"))
        new_button.setToolTip(tr("Start from a ready board - simple, or with MCP servers, VPNs, LLM servers, rules - "
                                 "or from a preset of yours"))
        new_button.clicked.connect(lambda: self.open_gallery())
        # Save: the board where it belongs (the preset of yours it came from, its project file, or a new preset).
        save = self.save_button = QPushButton(tr("Save"))
        save.setToolTip(tr("Keep this board where it belongs (Ctrl+S): in the preset of yours it was made from, else in "
                           "its project's file, else as a new preset of yours"))
        save.clicked.connect(lambda: self.save_board())
        # The board as a preset of yours (with its values and folders), or the one of yours it came from updated.
        save_preset = self.save_preset_button = QPushButton(tr("Save as preset…"))
        save_preset.setToolTip(tr("Keep this board as a preset of your own, with its values, folders, notes and "
                                  "layout (never a secret); a board made from one of yours can replace it"))
        save_preset.clicked.connect(lambda: self.save_as_preset())
        self.own_preset = None  # the preset of yours the board came from (new_from_preset), to update
        # The board as one self-sufficient file (sandbox-ai board export), and such a file taken in (board import):
        # its parts written after its plan was confirmed, the board shown here (not started).
        export_button = self.export_button = QPushButton(tr("Export…"))
        export_button.setToolTip(tr("Write this board as one file another machine imports: its start, its MCP and LLM "
                                    "servers, rulesets, kits, presets and image recipes - folders as placeholders, "
                                    "secrets by name only"))
        export_button.clicked.connect(lambda: self.export_board())
        import_button = self.import_button = QPushButton(tr("Import…"))
        import_button.setToolTip(tr("Take a board's or session's file in: its plan first (what is created, reused, "
                                    "missing), then, confirmed, its parts written and the board shown here"))
        import_button.clicked.connect(lambda: self.import_board())
        # A new project: the wizard (its folder, agent, network ...), which ends on this board. First in the row,
        # named for what it does (it was "Wizard…" near the end: the user 2026-11-24 found no button for it).
        new_project = self.new_project_button = QPushButton(tr("New project…"))
        new_project.setToolTip(tr("Set up a new project: on this machine step by step (folder, agent, network), or "
                                  "in a folder of a host of sandbox-ai hosts; it ends on this board"))
        new_project.clicked.connect(lambda: self.new_project())
        # Another project folder for this very board: every part and setting stays (change_folder).
        self.change_folder_button = QPushButton(tr("Change folder…"))
        self.change_folder_button.setToolTip(tr(
            "The board works on another folder: every part and setting stays, its main workspace and where its "
            "project file and changes belong move there (nothing is written before Apply); undo takes it back"))
        self.change_folder_button.clicked.connect(lambda: self.change_folder())
        # One undo stack per project: the board of each project (its tab) keeps its changes, undo and zoom
        # while another project is shown (sessions, keyed by folder).
        self.undo_group = QUndoGroup(self)
        self.new_stack()
        self.sessions = {}
        undo = QToolButton()
        undo.setText(tr("Undo"))
        undo.clicked.connect(self.undo_group.undo)
        redo = QToolButton()
        redo.setText(tr("Redo"))
        redo.clicked.connect(self.undo_group.redo)
        # (greyed with its reason - dead-end audit r5 S14, window-wide in round 7)
        # (functions of the buttons alone: a callable that reached the page would keep it after it went)
        can_undo = functools.partial(can_step, undo, tr("No change of this board to take back yet."),
                                     tr("Take the last change back"))
        can_redo = functools.partial(can_step, redo, tr("No change taken back to make again."),
                                     tr("Make the change taken back again"))
        self.undo_group.canUndoChanged.connect(can_undo)
        self.undo_group.canRedoChanged.connect(can_redo)
        can_undo(False)
        can_redo(False)
        arrange = self.arrange_button = QToolButton()
        arrange.setText(tr("Arrange"))
        arrange.setToolTip(tr("Lay the nodes out in columns: files, agent, proxy, network"))
        arrange.clicked.connect(self.arrange)
        zoom_in, zoom_out, fit = QToolButton(), QToolButton(), QToolButton()
        zoom_in.setText("+")
        zoom_out.setText("−")
        zoom_in.setAccessibleName(tr("Zoom in"))
        zoom_out.setAccessibleName(tr("Zoom out"))
        fit.setText(tr("Fit"))
        # A row that wraps when the window is narrow (the folder's name is shortened, in full in its tooltip).
        # The security score, also the switch of its panel with the findings (closed until asked for).
        # A disclosure (an arrow: right folded, down open): its checked state never looks like a button stuck pressed.
        # (its text on two lines when its row is narrower: in a large font it was the widest of the row, R2-19)
        self.score_button = disclosure(widgets.TwoLineToolButton())
        self.score_button.setAccessibleName(tr("Security score and findings"))
        self.score_button.setToolTip(tr("Show or hide the security score and the findings"))
        self.score_button.clicked.connect(lambda on: self.show_findings(on))
        self.score_request = None  # the window: show (True) or hide (False) the findings' panel
        # The command line the board stands for, behind a button: rarely needed in the app, it took two lines.
        self.cli_button = disclosure(QToolButton())  # an arrow: open or folded, never a button stuck pressed
        self.cli_button.setText(tr("CLI command"))
        self.cli_button.setToolTip(tr("Show the sandbox-ai command this board starts (to copy it into a terminal)"))
        self.cli_button.toggled.connect(lambda on: self.show_cli(on))
        # Copy command: the board's start as a command line on the clipboard (the Expert view shows and edits it).
        self.copy_button = QToolButton()
        self.copy_button.setText(tr("Copy command"))
        self.copy_button.setToolTip(tr("Copy the command line of this board's start (to run it in a terminal); the "
                                       "Expert view shows it and takes a line typed or pasted"))
        self.copy_button.clicked.connect(lambda _=False: self.copy_command())
        # The project and its folder are named in the window's header row and tabs: not again here, the
        # row keeps its room for the buttons. (self.folder is still the board's record of its folder.)
        # What belongs together wraps together (user 2026-11-18): Undo with Redo, the zoom buttons, and Arrange beside
        # Fit - the zoom buttons right before them.
        layout.addWidget(flow(new_project, open_button, new_button, save, save_preset, export_button, import_button,
                              self.change_folder_button, widgets.together(undo, redo),
                              widgets.together(zoom_out, zoom_in), widgets.together(arrange, fit), self.cli_button,
                              self.copy_button, self.score_button))
        # The board's notes (a project file not trusted yet, placeholders to fill in, restored changes) go to the
        # window's log window, one place for every message; the last one is kept here (not shown).
        # (Not in a layout, so given the page as their parent: a widget of no parent whose signal holds the page
        # would keep both alive for good - a cycle through C++ that Python's collector cannot see.)
        self.notice = plain_label(role="secondary", selectable=True)
        self.notice.setParent(self)
        self.notice.hide()
        self.folder.setParent(self)
        self.folder.hide()
        self.logged_notice = ""
        self.discard_button = QPushButton(tr("Discard"), self)  # (kept for callers; the canvas menu offers it now)
        self.discard_button.clicked.connect(lambda _=False: self.discard_draft())
        self.discard_button.hide()
        split = QSplitter(Qt.Orientation.Horizontal)
        # The parts: dragged onto the board (where they are dropped), or added with a double-click or Enter.
        self.palette = PartsList()
        self.palette.setToolTip(tr("Drag a part onto the board, or double-click it"))
        for kind in B.KINDS.values():
            if not kind.required:
                item = QListWidgetItem(tr(kind.title))
                item.setData(Qt.ItemDataRole.UserRole, kind.key)
                item.setToolTip(tr(kind.help))
                self.palette.addItem(item)
        self.palette.itemDoubleClicked.connect(lambda item: self.add_node(item.data(Qt.ItemDataRole.UserRole),
                                                                          guided=True))
        self.palette.chosen.connect(lambda kind: self.add_node(kind, guided=True))
        # The palette (a dock of its own in the window); how to use it is in its tooltip and the (?), not in a line
        # that takes the list's room.
        self.parts_panel = QWidget()
        self.parts_panel.setMaximumWidth(230)
        self.parts_panel.setToolTip(safe_tooltip(self.palette.toolTip()))
        parts_layout = QVBoxLayout(self.parts_panel)
        parts_layout.setContentsMargins(0, 0, 0, 0)
        parts_layout.setSpacing(2)
        parts_layout.addWidget(help_view.HelpButton("board.palette"), 0, Qt.AlignmentFlag.AlignRight)
        parts_layout.addWidget(self.palette, 1)
        self.scene = BoardScene(self)
        self.scene.selectionChanged.connect(self.selection_changed)
        self.view = BoardView(self.scene, self)
        zoom_in.clicked.connect(lambda: self.view.zoom(1.2))
        zoom_out.clicked.connect(lambda: self.view.zoom(1 / 1.2))
        fit.clicked.connect(self.fit)
        right = QWidget()
        # The inspector (the selected part's properties): beside the canvas; in the window a panel of its own that can
        # be moved to another edge, undocked, folded to a strip and closed (ui.make_docks).
        self.side = right
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        self.inspector_title = plain_label(role="section")
        self.inspector_icon = QLabel()  # the selected part's kind's icon (decoration: the title names the part)
        self.inspector_icon.setFixedSize(board_icons.SIZE, board_icons.SIZE)
        self.inspector_icon.hide()
        self.inspector_help = help_view.HelpButton("board.inspector")  # the selected part's kind, else the inspector
        title_row = QHBoxLayout()
        title_row.addWidget(self.inspector_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addWidget(self.inspector_title, 1)
        title_row.addWidget(self.inspector_help, 0, Qt.AlignmentFlag.AlignVCenter)
        self.inspector_holder = QWidget()
        self.inspector = QFormLayout(self.inspector_holder)
        # (what changes its rows later - More options, a list read in the background - sizes them again: todos
        # 2026-11-26, the properties always big enough)
        widgets.on_layout_change(self.inspector_holder, lambda: (
            widgets.fit_labels(self.inspector_holder), self.fit_request is not None and self.fit_request()))
        scroll = self.inspector_scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.inspector_holder)
        right_layout.addLayout(title_row)
        right_layout.addWidget(scroll, 1)
        # The score and the findings: a panel of their own, shown only when asked for (the score's button; in the
        # window a panel of View > Panels), never together with the inspector.
        self.findings_panel = QWidget()
        findings_layout = QVBoxLayout(self.findings_panel)
        findings_layout.setContentsMargins(0, 0, 0, 0)
        self.score = plain_label(role="section")
        self.findings = QListWidget()
        self.findings.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        # A double click: the finding's window - its whole text, its part, what fixes it (board_problems).
        self.findings.itemDoubleClicked.connect(self.finding_details)
        widgets.list_menu(self.findings, self.finding_entries)
        findings_layout.addWidget(self.score)
        findings_layout.addWidget(self.findings, 1)
        self.findings_panel.hide()
        # The panels are the Board's wherever they are (in the window: docks of their own): a dialog of one of them
        # veils the Board, a dialog of the Board veils them too (widgets.page_of, veil_also).
        for panel in (self.parts_panel, right, self.findings_panel):
            panel.veil_page = self
        split.addWidget(self.parts_panel)
        split.addWidget(self.view)
        split.addWidget(right)
        split.setSizes([170, 700, 380])
        # Above the board: whether it is the active board of a running session (board_active), and what differs.
        self.active_init(layout)
        layout.addWidget(split, 1)
        layout.addWidget(self.findings_panel)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFont(MONO)
        self.preview.setMaximumHeight(64)
        self.preview.setAccessibleName(tr("Command line"))
        self.preview.hide()  # until CLI command is pressed
        layout.addWidget(self.preview)
        # One line under the board (the page does not scroll): a long refusal is cut there, whole in the tooltip,
        # copied with its context menu or Ctrl+C, shown whole on a double click.
        self.verdict = ElidedLabel(role="secondary")
        self.verdict.update_then = self.read_again  # (after the fix of what it says - audit r6 F3)
        self.problems_init()
        verdict_row = QHBoxLayout()
        verdict_row.setContentsMargins(0, 0, 0, 0)
        # The buttons of the verdict (Create now, Build now, Keep the key NAME…, Reach HOST past Tor…, the ways out
        # whose titles are the launcher's) wrap in rows of their own beside the line: this page is not in a scroll
        # area, so one row of all of them set the window's least width (2044 px with all shown) and Qt never shrinks
        # a window back - it was wider than the screen from then on (user 2026-12-01).
        self.verdict_buttons = QWidget()
        verdict_flow = widgets.FlowLayout(self.verdict_buttons, line=True)
        self.verdict.setMinimumWidth(120)
        verdict_row.addWidget(self.verdict, 1)
        # A model server of the local network refused behind Tor: the launcher names the --vpn-bypass-tcp it needs.
        self.bypass_target, self.bypass_state = None, None
        self.bypass_button = QPushButton()
        self.bypass_button.hide()
        self.bypass_button.clicked.connect(lambda: self.allow_past_tor())
        verdict_flow.addWidget(self.bypass_button)
        # A workspace folder that is not there yet: made at once (else at Start or Apply, after a yes).
        self.create_button = QPushButton(tr("Create now"))
        self.create_button.setToolTip(tr("Create the board's workspace folders that do not exist yet (with the "
                                         "folders above them)"))
        self.create_button.hide()
        self.create_button.clicked.connect(lambda: self.create_missing())
        verdict_flow.addWidget(self.create_button)
        # An image the start needs is not built on its host: built now in a terminal tab, then checked again.
        self.build_commands = []
        self.build_button = QPushButton(tr("Build now"))
        self.build_button.setToolTip(tr("Build the images the launcher's check names (sandbox-ai build ...) in a "
                                        "terminal tab, then check the board again"))
        self.build_button.hide()
        self.build_button.clicked.connect(lambda: self.build_missing())
        verdict_flow.addWidget(self.build_button)
        # A key the start names is not kept yet (--api-key, a preset's ANTHROPIC_API_KEY ...): kept now, from a password
        # field (the launcher's `secrets set NAME`, the value on its standard input), then checked again.
        self.offered_keys, self.secret_state = [], None
        self.secret_button = QPushButton()
        self.secret_button.hide()
        self.secret_button.clicked.connect(lambda: self.keep_secret())
        verdict_flow.addWidget(self.secret_button)
        # The launcher's refusal is that the secrets are locked (a key the start reads is kept encrypted with the primary
        # password: nobody typed it): Unlock… asks for it right here, then the board is checked again.
        self.unlock_button = unlock_offer.UnlockButton(self, lambda: self.check())
        self.unlock_state = None
        verdict_flow.addWidget(self.unlock_button)
        # The ways out the launcher's refusal names itself (its fixes: start without --dns, the hosts one by one):
        # one button each, the board changed as it says (take_way), then checked again.
        self.ways, self.ways_state, self.way_buttons = [], None, []
        for _ in range(WAY_BUTTONS):
            button = QPushButton()
            button.hide()
            button.clicked.connect(lambda _=False, index=len(self.way_buttons): self.take_way(index))
            verdict_flow.addWidget(button)
            self.way_buttons.append(button)
        verdict_row.addWidget(self.verdict_buttons)
        # What the start's preparation does now and how far (a bar for the whole, one per item; its line opens the
        # terminal tab where it runs), or what keeps a start from going on, with the buttons that make it.
        from .preparing import make_panel
        self.preparing_panel = make_panel()
        self.preparing_panel.clicked.connect(lambda: self.show_preparing_where())
        layout.addWidget(self.preparing_panel)
        layout.addLayout(verdict_row)
        self.apply_button = QPushButton(tr("Apply…"))
        self.apply_button.setToolTip(tr("Write .sandbox-ai.json into the first workspace and trust it, after showing "
                                        "it and what changes"))
        self.apply_button.clicked.connect(lambda: self.apply())
        self.dry_button = QPushButton(tr("Dry run"))
        self.dry_button.clicked.connect(lambda: self.dry_run())
        # Clone: this setup as a new project (another folder, its own .sandbox-ai.json) or as a new session.
        self.clone_button = QPushButton(tr("Clone"))
        self.clone_button.setToolTip(tr("This setup as a new project (another folder) or as a new session"))
        clone_menu = QMenu(self.clone_button)
        clone_menu.addAction(tr("As a new project…"), lambda: self.clone_to_project())
        clone_menu.addAction(tr("As a new session"), lambda: self.clone_to_session())
        self.clone_button.setMenu(clone_menu)
        # One Start: where, and whether as a session (a codename unless one is typed) - widgets.StartControls.
        self.start_controls = StartControls(lambda embedded, session: self.start(embedded=embedded, session=session),
                                            sai, self.settings())
        self.session = self.start_controls.name
        # Where it starts: this machine or a host (its own launcher checks and starts it; paths are that host's).
        self.host_choice = HostCombo(sai)
        self.host_choice.chosen.connect(lambda _host: self.host_changed())
        # The host the human chose in the list (None: none since the Board last showed a session it was asked to):
        # following the session of another page never takes it away (board_follow.follow; user 2026-12-09)
        self.host_by_hand = None
        self.host_choice.activated.connect(lambda _index: setattr(self, "host_by_hand", self.host()))
        self.host_known = {}  # {(host, agent): the option strings of that host's launcher, or None: not known}
        # {(host, agent): time.monotonic() of a read that failed}: asked again after HOST_RETRY s, or at once when the
        # host is chosen again or a start or dry run needs them (never "not known" for good after one failure).
        self.host_failed = {}
        self.host_reading = set()  # (host, agent) whose options are being read now
        # The launcher's verdict on another host is a dry run over SSH: one at a time, the last edit's after it.
        self.check_running, self.check_pending = False, False
        self.host_note = plain_label(role="secondary")
        self.host_note.hide()
        layout.addWidget(self.host_note)
        layout.addWidget(self.policy_note)  # (BoardPolicy: where the host's policy differs from this machine's)
        layout.addWidget(flow(self.host_choice, self.apply_button, self.dry_button, self.clone_button,
                              self.start_controls))
        self.check_timer = QTimer(self)
        self.check_timer.setSingleShot(True)
        self.check_timer.timeout.connect(self.check)
        self.set_board(B.with_backend(B.from_argv(sai, self.default_agent(), []),
                                      self.settings().get("default_backend")), None)
        help_view.on_shown_changed(self.show_help_marks)
        # Ctrl+S saves the board where it belongs (save_board): its preset of yours, its project file (Apply: it shows
        # the file and what changes, then writes and trusts it) or a new preset of yours.
        save = QShortcut(QKeySequence(QKeySequence.StandardKey.Save), self)
        save.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        save.activated.connect(lambda: self.save_board())
        self.edit_node, self.edit_index = None, 0  # the part whose properties are open, and Undo's index then

    def command_text(self):
        """The command line of the board's start, as Copy command copies it: a team's `sandbox-ai team start ...` with a
        Team part, else the start of its sandbox (B.start_argv) - on another host as this machine's shell starts it
        there (sandbox-ai hosts run HOST -- ...)."""
        from . import start_link
        if B.team_node(self.board) is not None:
            return B.command_line(self.sai, self.board)
        agent, argv, agent_args = B.start_argv(self.sai, self.board)
        return start_link.command_text(agent, argv, agent_args, self.host())

    def copy_command(self):
        """Copy command: the board's command line onto the clipboard, said in a short notice."""
        self.commit_edits()
        text = self.command_text()
        from .widgets import copy_to_clipboard, not_copied
        short_notice(self, tr("Command line"), tr("Copied: {command}", command=printable(text)[:300])
                     if copy_to_clipboard(text) else not_copied())
        return text

    def show_cli(self, shown):
        """CLI command: the command line of the board under it (SHOWN) or not; kept in the app's state."""
        self.preview.setVisible(bool(shown))
        if self.cli_button.isChecked() != bool(shown):
            self.cli_button.setChecked(bool(shown))
        if self.state is not None:
            self.state.set("board_cli", bool(shown))

    @property
    def session_suggestion(self):
        return self.start_controls.suggestion

    def start_session(self):
        """As a session, where the Start controls say (kept for callers)."""
        self.start_controls.as_session.setChecked(True)
        return self.start_controls.start()

    def show_help_marks(self, shown):
        """The (?) in each node's title band follows the setting help_buttons."""
        for item in self.items.values():
            item.help_mark.setVisible(shown)

    # -- settings and policy --

    def default_agent(self):
        agent = self.settings().get("default_agent")
        return agent if agent in B.AGENTS else "claude"

    def grid(self):
        value = self.settings().get("board_grid", 20)
        return int(value) if isinstance(value, int) and 0 <= value <= 200 else 20

    def read_forbidden(self):
        try:
            return self.sai.forbidden()
        except Exception as _exc:  # noqa: BLE001 - shown on the System page
            applog.swallowed("board_view", "BoardPage.read_forbidden: shown on the System page", _exc)
            return {}

    def read_policy(self):
        try:
            return self.sai.policy()[0]
        except Exception as _exc:  # noqa: BLE001
            applog.swallowed("board_view", "BoardPage.read_policy failed (went on without it)", _exc)
            return {}

    # -- the model --

    def show_folder(self):
        if self.remote_project is not None:  # a folder of another host (open_remote_project)
            host, folder = self.remote_project
            self.folder.setText(tr("{folder} on {host}", folder=printable(elide_middle(folder, 40)),
                                   host=printable(host)))
            self.folder.setToolTip(safe_tooltip(tr("{folder} on {host}", folder=folder, host=host)))
            return
        self.folder.setText(printable(elide_middle(self.directory, 48)) if self.directory else tr("No project folder"))
        self.folder.setToolTip(safe_tooltip(self.directory) if self.directory else "")

    def set_board(self, board, directory):
        self.active_left()  # (another board than a session's active one, unless it is that one: board_active)
        self.board, self.directory = board, (str(directory) if directory else None)
        self.remote_project = None  # (host, folder) of a board opened from another host's folder: set after load
        # The offer of the last verdict was the board's before: never applied to this one.
        self.bypass_target, self.bypass_state = None, None
        self.bypass_button.hide()
        self.offered_keys, self.secret_state = [], None
        self.secret_button.hide()
        self.unlock_button.hide()
        self.show_ways([])
        self.show_folder()
        self.undo.clear()
        self.show_notice("")
        self.discard_button.hide()
        # Every board that arrives here - new, from a preset, a file, a project, another host - is arranged and centred
        # first (the user 2026-11-23: "wenn man aufs Board wechselt oder ein neues Board lädt, egal woher, immer erst
        # anordnen und zentrieren"): laid out on the grid, no step of the Undo history, not a change to apply.
        self.board.layout(self.grid())
        self.rebuild()
        self.centre_soon()
        self.agents_live = None  # (another board: what ran the one before is not this one's)
        if self.isVisible():
            self.look_up_live_agents()

    def centre_soon(self):
        """The whole board in view once the view has its size (now, if it is shown; else when it is)."""
        if self.isVisible():
            widgets.single_shot(0, self, self.fit)  # (with the page as its context: not run once it went)
        else:
            self.fitted = False

    def arrange_quietly(self):
        """Arrange and centre without a step of the Undo history and without a change to apply: what showing the
        Board does (arrange() is the human's, which Undo takes back)."""
        self.board.layout(self.grid())
        self.rebuild()
        self.centre_soon()

    def dirty(self):
        """True while the board has changes that are not applied (written to .sandbox-ai.json)."""
        return not self.undo.isClean()

    # -- one board per project --

    @staticmethod
    def key_of(directory):
        return os.path.realpath(os.path.expanduser(str(directory))) if directory else ""

    def stash(self):
        """Keep the board shown now (model, undo stack, zoom, selection) for its project - a session's active board by
        its start instead (board_active): the project's saved board stays the one kept for it."""
        if getattr(self, "active", None) is not None:
            self.keep_active()
            return
        center = self.view.mapToScene(self.view.viewport().rect().center())
        self.sessions[self.key_of(self.directory)] = {
            "board": self.board, "stack": self.undo, "directory": self.directory, "transform": self.view.transform(),
            "center": center, "inspected": self.inspected, "notice": (self.notice.text(), self.notice.property("role")),
            "remote": self.remote_project}

    def new_stack(self):
        self.undo = QUndoStack(self)
        self.undo.setUndoLimit(UNDO_LIMIT)  # (the oldest steps go; a board whose first step went is not clean again)
        self.undo_group.addStack(self.undo)
        self.undo_group.setActiveStack(self.undo)

    def activate(self, directory):
        """Show the board of the project DIRECTORY: as it was left (unapplied changes, undo, zoom) when it was
        shown before, else read from its .sandbox-ai.json."""
        key = self.key_of(directory)
        if key == self.key_of(self.directory):
            return
        session = self.sessions.get(key)
        if session is not None and not alive(session["stack"]):
            # (never left so by the app itself - see drop_kept; whatever did: the project is read again, not an
            # exception at every switch to its tab)
            applog.log("WARNING", "board", f"the board kept for {printable(directory)} lost its Undo: read again")
            self.sessions.pop(key, None)
            session = None
        self.autosave()  # the board shown until now is kept at once
        if getattr(self, "unnamed_again", False) and self.directory is None:
            # The app was left with the board of no folder shown (another host's, a new one) beside a project's tab:
            # the tab's project is read, then that board is shown again as it was.
            self.unnamed_again = False
            widgets.single_shot(0, self, self.show_unnamed)
        if session is None:
            self.open_project(directory, quiet=True)  # load() keeps the board shown until now
            return
        self.stash()
        self.active_left()
        self.board, self.undo, self.directory = session["board"], session["stack"], session["directory"]
        self.remote_project = session.get("remote")  # (another host's folder it came from, if it did)
        self.undo_group.setActiveStack(self.undo)
        self.inspected = session["inspected"]
        self.show_folder()
        self.rebuild()
        self.view.setTransform(session["transform"])
        self.view.centerOn(session["center"])
        text, role = session["notice"]
        self.show_notice(text, role or "secondary")

    def forget(self, directory):
        """The project's tab was closed: its kept board goes (the one shown stays)."""
        key = self.key_of(directory)
        if key == self.key_of(self.directory):
            return
        self.drop_kept(key)

    def drop_kept(self, key):
        """The board kept for the project KEY goes; its Undo with it, unless the board shown or another kept one uses
        that very stack (deleted then, the board that still used it raised at every later switch to it)."""
        session = self.sessions.pop(key, None)
        if session is None:
            return
        stack = session["stack"]
        if stack is self.undo or not alive(stack) or any(kept["stack"] is stack for kept in self.sessions.values()):
            return
        self.undo_group.removeStack(stack)
        stack.deleteLater()

    def may_drop_kept(self, directory):
        """True if the board kept for the project DIRECTORY (the tab of another project than the one shown) may be
        replaced by one loaded for it: nothing unapplied there, or the human agrees (load() drops what is kept)."""
        if not directory or self.key_of(directory) == self.key_of(self.directory) or not self.dirty_for(directory):
            return True
        return ask_first(self, "board-discard", tr("Changes not applied"),
                         tr("The board of {path} has changes that are not applied. Drop them?",
                            path=printable(directory)), tr("Drop the changes"), reject=tr("Keep them"))

    def dirty_for(self, directory):
        """True while the board of the project DIRECTORY (shown or kept) has unapplied changes."""
        key = self.key_of(directory)
        if key == self.key_of(self.directory):
            return self.dirty()
        session = self.sessions.get(key)
        return bool(session) and not session["stack"].isClean()

    def may_discard(self):
        """True if the board may be replaced in place (by a template, the wizard, another folder opened on a
        board of its own): nothing is unapplied, or the human agrees to drop it."""
        if not self.dirty():
            return True
        question = tr("The board of {path} has changes that are not applied. Drop them?",
                      path=printable(self.directory)) if self.directory else \
            tr("The new board has changes that are not applied. Drop them?")
        return ask_first(self, "board-discard", tr("Changes not applied"), question, tr("Drop the changes"),
                         reject=tr("Keep them"))

    def show_notice(self, text, role="secondary"):
        """A note about the board: into the log window (a warning or an error by ROLE, else information), once per
        text; the last one is kept in self.notice. Nothing is shown above the board any more."""
        self.notice.setText(text)
        self.notice.setProperty("role", role)
        if text and text != self.logged_notice:
            level = {"notice-error": "ERROR", "notice-warn": "WARNING"}.get(role, "INFO")
            applog.log(level, "board", text)
        self.logged_notice = text
        self.noticed.emit(text, role)

    def restore(self, state):
        """The board as STATE says (a step of Undo or Redo): its parts updated where they are when only their
        properties or places changed - the usual step, which made the whole scene again before (a few ms each,
        with every item made anew) - else the scene made again."""
        self.restoring = True
        try:
            board = B.Board.from_state(state)
            same = bool(self.items) and {node.id for node in board.nodes} == set(self.items) and \
                sorted(board.edges) == sorted(getattr(edge, "ids", ()) for edge in self.edges)
            board.lineage = self.board.lineage  # (a step of this board's Undo: the same board - identity_of)
            self.board = board
            self.keep_lineage()
            if same:
                self.update_in_place()
            else:
                self.rebuild()
        finally:
            self.restoring = False

    def update_in_place(self):
        """The items of the parts (and their edges) follow self.board: places, texts, problems; the selection stays."""
        for node in self.board.nodes:
            item = self.items[node.id]
            if (item.pos().x(), item.pos().y()) != (node.x, node.y):
                item.setPos(node.x, node.y)  # (itemChange moves its edges)
        self.scene.setSceneRect(self.scene.itemsBoundingRect().adjusted(-200, -200, 400, 400))
        self.refresh()
        self.inspect_timer.start()

    def change(self, text, function, gesture=-1, live=True):
        """Apply FUNCTION to the model as one undo step (GESTURE: Snapshot). LIVE: a part that stands for an agent
        added or removed by it is offered on the start that runs the project now (board_agents_live)."""
        before, agents = self.board.state(), agents_wanted(self.board)
        lineage = self.board.lineage
        try:
            function()
        except ValueError as exc:
            warn(self, tr("Board"), printable_text(exc))
            return
        self.board.lineage = lineage  # (an edit of this board, also one that made it anew: the same board)
        self.keep_lineage()
        after = self.board.state()
        if after != before:
            self.undo.push(Snapshot(self, text, before, after, gesture))
            if live:
                self.live_agents_changed(agents, agents_wanted(self.board))

    # -- one start, two views: what the Expert view (or a command line) says, put onto this board --

    GESTURE_SECONDS = 1.5  # edits of one field no further apart are one step of Undo

    def gesture(self, source):
        """The number of the gesture an edit from SOURCE (a field's name, "line") belongs to: the one before it when
        that was from the same source a moment ago and is still the last step of Undo, else a new one."""
        now = time.monotonic()
        last = self.__dict__.get("last_gesture")
        if source and last is not None and last[0] == source and last[3] is self.undo and \
                last[4] == self.undo.index() and now - last[2] <= self.GESTURE_SECONDS:
            number = last[1]
        else:
            number = self.__dict__["gesture_serial"] = self.__dict__.get("gesture_serial", 0) + 1
        self.last_gesture = [source, number, now, self.undo, self.undo.index()]
        return number

    def seed_start(self, directory, agent, argv, agent_args=()):
        """The board of the project DIRECTORY as the start AGENT ARGV -- AGENT_ARGS (what a session of the project that
        runs was started with), when the board shown is that project's and has nothing of its own: no project file it
        was read from, no change, no draft. Its base, not a change (nothing to undo or to apply). True if taken."""
        key = self.key_of(directory)
        source = self.sources.get(key) or {}
        if not key or key != self.key_of(self.directory) or self.undo.count() or not self.undo.isClean() \
                or source.get("digest") is not None or self.untrusted.get(key) or agent not in self.sai.agents:
            return False
        try:
            board = B.from_argv(self.sai, agent, list(argv), list(agent_args), workspaces=[str(directory)])
            B.Board.checked(board.state(), self.sai, self.policy())
        except Exception as exc:  # noqa: BLE001 - a session's record this app cannot show: the board stays
            applog.log("INFO", "board", f"the options a session of {printable(directory)} was started with are not "
                                        f"shown: {applog.error_text(exc)}")
            return False
        if B.start_argv(self.sai, board) == B.start_argv(self.sai, self.board):
            return False
        if self.host() == LOCAL:  # (its project file's own MCP servers, where this machine has one)
            B.adopt_project_servers(self.sai, board, directory)
        board.layout(self.grid())
        board.place(B.read_layout(directory))
        notice = (self.notice.text(), self.notice.property("role"))
        self.set_board(board, directory)
        self.fit()
        self.show_notice(notice[0], notice[1] or "secondary")
        return True

    def take_start(self, agent, argv, agent_args=(), source=None):
        """The start AGENT ARGV -- AGENT_ARGS on this board (B.with_start: every part that is there stays where it
        is), as one step of Undo - edits of one SOURCE in a row as one. True if the board changed."""
        board = B.with_start(self.sai, self.board, agent, list(argv), list(agent_args))
        state = board.state()
        if state == self.board.state():
            return False
        for node in board.nodes:  # (parts made for the line: on the grid, as parts added by hand are)
            if self.board.node(node.id) is None:
                node.x, node.y = B.snap(node.x, self.grid()), B.snap(node.y, self.grid())
        state = board.state()
        number = self.gesture(source) if source else -1

        def put():
            self.board = B.Board.from_state(state)
        self.change(tr("Change the start"), put, number, live=False)  # (a line typed: offered nothing while typed)
        if source and self.__dict__.get("last_gesture"):
            self.last_gesture[4] = self.undo.index()
        return True

    def changeEvent(self, event):  # noqa: N802
        """A new theme: nodes, edges and the canvas are drawn again in its colours - once, however many
        change events a theme sends, and for a hidden board only when it is shown again."""
        if event.type() == QEvent.Type.PaletteChange and getattr(self, "items", None) is not None:
            self.restyle_pending = True
            if self.isVisible() and not getattr(self, "restyle_queued", False):
                self.restyle_queued = True
                # (not run once the page went, and not keeping it then: widgets.single_shot)
                widgets.single_shot(0, self, self.restyle)
        super().changeEvent(event)

    def restyle(self):
        self.restyle_queued = False
        if getattr(self, "restyle_pending", False):
            self.restyle_pending = False
            self.rebuild()
            self.view.resetCachedContent()  # the grid in the new theme's colours
            self.view.viewport().update()

    def rebuild(self):
        selected = self.inspected
        # A connection being dragged ends here: its port and its dashed line go with the scene's items (a Delete, a
        # new theme or another project meanwhile), and every later move of the mouse raised on the deleted port.
        self.scene.cancel_connect()
        self.scene.blockSignals(True)
        self.scene.clear()
        self.scene.blockSignals(False)
        self.items, self.edges = {}, []
        for node in self.board.nodes:
            item = NodeItem(self, node)
            self.scene.addItem(item)
            self.items[node.id] = item
        for source, target in sorted(self.board.edges):
            if source in self.items and target in self.items:
                a, b = self.board.node(source), self.board.node(target)
                edge = EdgeItem(self.items[source], self.items[target], {a.kind, b.kind} & B.CONNECTED_ONLY != set())
                edge.ids = (source, target)
                self.scene.addItem(edge)
                self.edges.append(edge)
        self.scene.setSceneRect(self.scene.itemsBoundingRect().adjusted(-200, -200, 400, 400))
        if selected in self.items:
            self.scene.blockSignals(True)
            self.items[selected].setSelected(True)
            self.scene.blockSignals(False)
        self.inspected = selected if selected in self.items else None
        self.refresh()
        self.inspect_timer.start()

    def node_moved(self, item):
        node = self.board.node(item.node_id)
        if node is not None:
            node.x, node.y = item.pos().x(), item.pos().y()
        for edge in self.edges:
            if item in (edge.source, edge.target):
                edge.update_path()

    def moved(self, before):
        """After a drag with the left button: the nodes it moved snap to the grid, kept as one undo step. Nodes it did
        not move stay where they are (off the grid of the setting, too): a click moves nothing."""
        grid = self.grid()
        was = {n["id"]: (n["x"], n["y"]) for n in before["nodes"]}
        for node in self.board.nodes:
            if was.get(node.id) != (node.x, node.y):
                node.x, node.y = B.snap(node.x, grid), B.snap(node.y, grid)
        after = self.board.state()
        if [(n["x"], n["y"]) for n in after["nodes"]] != [(n["x"], n["y"]) for n in before["nodes"]]:
            self.undo.push(Snapshot(self, tr("Move"), before, after))

    def add_node(self, kind, guided=False, at=None, **props):
        """Add a node of KIND (centred on the scene point AT, else in its column); GUIDED (from the parts list):
        then help set it up, unless the setting says no."""
        if kind == "workspace" and not props:
            props = {"path": "", "readonly": B.workspaces_read_only(self.board)}  # (one switch holds for all)
        if kind == "mount" and not props:
            props = {"source": "", "dest": "/mnt/data", "mode": "ro"}
        if kind == "mcp" and not props:
            names = self.mcp_names()
            props = {"name": names[0] if names else ""}
        if kind == "ssh" and not props:  # the first key the board has no part of yet (none yet: chosen in the inspector)
            taken = {n.props.get("name") for n in self.board.of_kind("ssh")}
            names = [row["name"] for row in self.ssh_keys() if row["name"] not in taken]
            props = {"name": names[0] if names else ""}
        if kind == "browser" and not props:
            props = {"--browser": "chromium"}  # on the board: a browser (for you, until you choose otherwise)
        if kind == "cairn" and not props:
            props = {"--cairn": True}  # on the board: Cairn's board, the session's agents its workers
        if kind == "artex" and not props:
            props = {"--artex": True}  # on the board: ARTEX beside the agent, its console on this computer
        if kind in ("companion", "helper") and not props:  # the first agent the board has no part of yet
            agent = self.board.first("agent")
            taken = {agent.props.get("agent") if agent is not None else None,
                     *B.agent_parts(self.board, kind, connected=False)}
            props = {"agent": next((a for a in B.AGENTS if a not in taken), B.AGENTS[0])}
        if kind == "team" and not props:  # the board's agent leads, one more member beside it (the least of a team)
            agent = self.board.first("agent")
            lead = agent.props.get("agent", "claude") if agent is not None else "claude"
            lead = lead if lead in backend.TEAM_AGENTS else "claude"
            props = {"name": "", "lead": lead, "members": [lead, "codex" if lead != "codex" else "claude"]}
        if kind == "bridge" and not props:  # the first session that runs here, messages (the least it can do)
            props = {"peer": self.running_sessions[0]["name"] if self.running_sessions else "", "direction": "out",
                     "message": True}
        if kind == "service" and not props:
            taken = {n.props.get("name") for n in self.board.of_kind("service")}
            name = next(f"service{i}" if i else "service" for i in range(100) if (f"service{i}" if i else "service")
                        not in taken)
            # The first of your images, else none yet (chosen in the guide or the inspector): never the part's own
            # name, which names no image of yours (the guide showed "service" as its Image).
            mine = sorted(self.user_image_names() or ())
            props = {**B.default_service(name), "image": mine[0] if mine else ""}

        added = []

        def add():
            node = self.board.add(kind, **props)
            if at is not None:
                node.x, node.y = B.snap(at.x() - NODE_W / 2, self.grid()), B.snap(at.y() - NODE_H / 2, self.grid())
            else:
                node.x, node.y = self.free_place(40.0 + B.KINDS[kind].column * 260.0, skip=node.id)
            self.inspected = node.id
            added.append(node.id)
        index = self.undo.index()
        self.change(tr("Add {name}", name=tr(B.KINDS[kind].title)), add)
        # Only the node just added (none when the board refused it: a second agent, say).
        if guided and added and self.settings().get("guide_nodes", True) and self.board.node(added[0]):
            if self.guide_node(added[0]) is False:
                # Cancel in the setup of a part just added: it was never added (user 2026-11-19) - its undo step
                # taken back and dropped (obsolete: no Redo of it left behind).
                self.drop_step(index)

    def drop_step(self, index):
        """The undo step pushed after INDEX taken back and removed from the stack (an add cancelled in its setup)."""
        if self.undo.index() != index + 1:
            return
        command = self.undo.command(index)
        self.undo.undo()  # the add taken back
        if command is not None:
            # (Qt runs neither undo() nor redo() of an obsolete step: redo() here only removes it from the stack)
            command.setObsolete(True)
            self.undo.redo()

    def free_place(self, x, skip=None):
        """(x, y) on the grid for a part added without a place of its own (the parts list's double click or Enter, a
        kit used): in the column at X, below the last part there that it would cover - never on another part. (It was
        40 + 110 * the number of parts, modulo 700: from the eighth part on, parts lay on each other, one hidden
        under the other until Arrange.)"""
        grid = self.grid()
        x = B.snap(x, grid)
        taken = []
        for node in self.board.nodes:
            if node.id == skip:
                continue
            item = self.items.get(node.id)
            height = item.rect().height() if item is not None else NODE_H
            taken.append(QRectF(node.x, node.y, NODE_W, height))
        gap = 24.0  # between two parts of a column (Arrange leaves 110 from top to top)
        y = B.snap(40.0, grid)
        while True:
            # (as tall as a part with three lines of text: the new one may grow once it is filled in)
            wanted = QRectF(x, y - gap / 2, NODE_W, NODE_H + 30.0 + gap)
            blocking = [rect for rect in taken if rect.intersects(wanted)]
            if not blocking:
                return x, y
            below = max(rect.bottom() for rect in blocking) + gap
            y = max(y + (grid if grid > 1 else 10.0), B.snap(below, grid) if grid > 1 else below)
            if grid > 1 and y < below:
                y += grid

    def guide_node(self, node_id):
        """The guide's dialog for node NODE_ID: its questions one by one, then what is still wrong with it. True: OK
        (the answers set, one undo step), False: cancelled (nothing set), None: no questions for that kind."""
        from . import guide, guide_view
        node = self.board.node(node_id)
        if node is None or not guide.questions(node.kind):
            return None  # no setup for it: nothing asked
        seen = self.intro_seen()
        dialog = guide_view.NodeGuide(node, self.problems, self, skip_intro=node.kind in seen)
        if self.state is not None and node.kind not in seen:  # its introduction shown: skipped from now on
            self.state.set("guide_intro_seen", sorted({*seen, node.kind}))
        if widgets.exec_dropped(dialog) == QDialog.DialogCode.Accepted:
            guide_view.apply(self, node_id, dialog.answers())
            return True
        return False  # cancelled: nothing set (the dialog works on a copy of the part)

    def intro_seen(self):
        """The kinds of part whose introduction the guide showed already (kept in the app's state): it starts at their
        first question then ("Show the introduction" in it goes back)."""
        seen = self.state.get("guide_intro_seen", []) if self.state is not None else []
        return {kind for kind in seen if isinstance(kind, str)} if isinstance(seen, list) else set()

    def connect_nodes(self, source, target):
        if self.board.can_connect(source, target):
            self.change(tr("Connect"), lambda: self.board.connect(source, target))

    # -- drag and drop: parts from the palette, folders and files from a file manager --

    def refresh_palette(self):
        """A part a board has once that is on the board already is greyed out: it cannot be added again."""
        movable = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsDragEnabled
        for row in range(self.palette.count()):
            item = self.palette.item(row)
            kind = item.data(Qt.ItemDataRole.UserRole)
            taken = B.KINDS[kind].single and self.board.first(kind) is not None
            flags = item.flags() & ~movable if taken else item.flags() | movable
            if flags != item.flags():  # (set again, unchanged, it laid the whole list out and drew it again)
                item.setFlags(flags)
            item.setToolTip(safe_tooltip(tr(B.KINDS[kind].help) + ("\n" + tr("On the board already: a board has one.")
                                                       if taken else "")))

    @staticmethod
    def drop_what(mime):
        """What a drag carries that the board takes: ("part", kind) or ("paths", [local paths]); else None."""
        if mime.hasFormat(MIME_PART):
            kind = bytes(mime.data(MIME_PART)).decode("utf-8", "replace")
            return ("part", kind) if kind in B.KINDS and not B.KINDS[kind].required else None
        if mime.hasUrls():
            paths = [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]
            return ("paths", paths) if paths and len(paths) <= 32 else None
        return None

    def show_ghost(self, what, point):
        """The drop indicator for WHAT at the scene POINT."""
        self.hide_ghost()
        kind, value = what
        if kind == "part":
            name = tr(B.KINDS[value].title)
            taken = B.KINDS[value].single and self.board.first(value) is not None
            self.ghost = DropGhost(tr("{name} is on the board already", name=name) if taken
                                   else tr("Drop to add {name}", name=name), refused=taken, kind=value)
        else:
            names = ", ".join(os.path.basename(p.rstrip("/")) or p for p in value[:3]) \
                + ("…" if len(value) > 3 else "")
            self.ghost = DropGhost(tr("Drop: {names}", names=printable(names)))
        self.scene.addItem(self.ghost)
        self.ghost.move_to(point, self.grid())

    def hide_ghost(self):
        ghost, self.ghost = self.ghost, None
        try:
            if ghost is not None and ghost.scene() is self.scene:
                self.scene.removeItem(ghost)
        except RuntimeError:  # gone with the scene's items (the board was rebuilt meanwhile)
            pass

    def drop(self, what, point, global_point=None):
        """WHAT dropped at the scene POINT: a part is added there (one step of Undo, then the guide); files and
        folders as drop_paths() says. Returns the node added or what was done (None: nothing)."""
        kind, value = what
        if kind == "part":
            if value not in B.KINDS or (B.KINDS[value].single and self.board.first(value) is not None):
                return None
            before = len(self.board.nodes)
            self.add_node(value, guided=True, at=point)
            return self.board.nodes[-1] if len(self.board.nodes) > before else None
        return self.drop_paths(value, point, global_point)

    def node_at(self, point):
        for item in self.scene.items(point):
            node = item.parentItem() if isinstance(item, (PortItem, NodeHelpMark)) else item
            if isinstance(node, NodeItem):
                return self.board.node(node.node_id)
        return None

    def drop_choices(self, paths, node=None):
        """What a drop of PATHS (onto NODE, or the free canvas) can do: [(key, text)], the likeliest first."""
        if len(paths) == 1 and os.path.isfile(paths[0]):
            path = paths[0]
            if os.path.basename(path) == ".sandbox-ai.json":
                return [("project", tr("Open the project {path}", path=printable(os.path.dirname(path))))]
            kind = preset_kind(path) if path.lower().endswith(".json") else None
            if kind == "app":
                return [("preset-board", tr("Import as my preset and build the board from it")),
                        ("preset", tr("Import as my preset"))]
            if kind == "sandbox-ai":
                return [("sandbox-ai-preset", tr("Keep it among sandbox-ai's presets"))]
        folders = all(os.path.isdir(p) for p in paths)
        choices = []
        if node is not None and len(paths) == 1 and (node.kind == "mount" or (node.kind == "workspace" and folders)):
            choices.append(("use", tr("Use it for {name}", name=node.title())))
        if len(paths) == 1 and folders and os.path.isfile(os.path.join(paths[0], ".sandbox-ai.json")):
            choices.append(("project", tr("Open the project {path}", path=printable(paths[0]))))
        if folders:
            choices.append(("workspace", tr("Add as workspace")))
        return choices + [("mount-ro", tr("Add as read-only mount")), ("mount-rw", tr("Add as writable mount"))]

    def keep_sandbox_ai_preset(self, path):
        """Copy the sandbox-ai preset file PATH into sandbox-ai's own presets of this computer (a free name, never over
        another) and say so; True if kept."""
        import shutil
        from pathlib import Path
        folder = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "presets"
        stem, suffix = os.path.splitext(os.path.basename(path))
        target, number = folder / (stem + suffix), 2
        try:
            folder.mkdir(parents=True, exist_ok=True)
            while target.exists():
                if target.read_bytes() == Path(path).read_bytes():
                    break  # (this very preset is kept already)
                target, number = folder / f"{stem}-{number}{suffix}", number + 1
            else:
                shutil.copyfile(path, target)
        except OSError as error:
            warn(self, tr("Board"), tr("{path} could not be kept among sandbox-ai's presets: {error}",
                                       path=printable(path), error=error_words(error, named=False)))
            return False
        short_notice(self, tr("Board"), tr("{name} is kept among sandbox-ai's presets: the gallery lists it.",
                                           name=printable(target.name)))
        return True

    def choose_drop(self, choices, global_point=None):
        """The human's choice of CHOICES, in a menu at the drop (None: none)."""
        menu = QMenu(self)
        for key, text in choices:
            menu.addAction(text).setData(key)
        chosen = widgets.exec_dropped(menu, global_point or self.view.viewport().mapToGlobal(self.view.viewport().rect().center()))
        return chosen.data() if chosen is not None else None

    def mount_dest(self, path):
        """/mnt/NAME for a dropped PATH, not yet used by a mount of the board."""
        name = re.sub(r"[^A-Za-z0-9._-]+", "-", os.path.basename(path.rstrip("/"))).strip("-.") or "data"
        taken = {n.props.get("dest") for n in self.board.of_kind("mount")}
        dest, number = f"/mnt/{name}", 2
        while dest in taken:
            dest, number = f"/mnt/{name}-{number}", number + 1
        return dest

    def drop_paths(self, paths, point, global_point=None):
        """Files or folders dropped at the scene POINT: a folder becomes a workspace or a mount, a file a mount, a
        .sandbox-ai.json (or a folder with one) opens its project, a preset file of this app is imported. The
        board's own changes are one step of Undo. Returns what was done (a key of drop_choices) or None."""
        paths = [os.path.abspath(os.path.expanduser(p)) for p in paths if p and os.path.exists(p)]
        if not paths:
            return None
        node = self.node_at(point)
        choices = self.drop_choices(paths, node)
        if choices[0][0] == "sandbox-ai-preset":
            # (asked in the menu at the drop, then copied into sandbox-ai's own presets of this computer)
            if self.choose_drop(choices, global_point) != "sandbox-ai-preset":
                return None
            return "sandbox-ai-preset" if self.keep_sandbox_ai_preset(paths[0]) else None
        key = choices[0][0] if len(choices) == 1 else self.choose_drop(choices, global_point)
        if key is None:
            return None
        if key == "project" and self.host() != LOCAL:
            # (this computer's project: the board starts on that host - opened here on a yes, the Board on this
            # computer; dead-end round R26: "Open project folder… lists {host}'s folders" was all it said)
            if widgets.choose(self, tr("Board"), tr(
                    "{path} is this computer's, but the board starts on {host}: its folders and files are {host}'s.",
                    path=printable(paths[0]), host=printable(self.host())),
                    [("here", tr("Open it on this computer"))]) != "here" or not self.choose_host_by_hand(LOCAL):
                return None
            directory = os.path.dirname(paths[0]) if os.path.isfile(paths[0]) else paths[0]
            (self.project_request or self.open_project)(directory)
            return key
        if key in ("use", "workspace", "mount-ro", "mount-rw") and self.host() != LOCAL:
            # (what was dropped is this computer's: no folder of the host the board starts on)
            warn(self, tr("Board"), tr("{path} is this computer's, but the board starts on {host}: its folders and "
                                       "files are {host}'s. Choose one with … in the part's properties (it lists "
                                       "{host}'s folders).", path=printable(paths[0]), host=printable(self.host())))
            return None
        if key == "project":
            directory = os.path.dirname(paths[0]) if os.path.isfile(paths[0]) else paths[0]
            (self.project_request or self.open_project)(directory)
        elif key in ("preset", "preset-board"):
            from . import presets
            try:
                preset = presets.import_file(self.sai, paths[0])
                presets.add_mine(self.sai, preset)
            except (OSError, ValueError) as exc:
                warn(self, tr("Not imported"), printable_text(exc))
                return None
            if key == "preset-board":
                self.new_from_preset(preset)
            else:
                short_notice(self, tr("Board"), tr("Imported as your preset {name}: it is under My presets in the "
                                                   "gallery.", name=printable(preset.title)))
        elif key == "use":
            self.set_prop(node.id, "path" if node.kind == "workspace" else "source", paths[0])
        else:
            self.add_paths(key, paths, point)
        return key

    def add_paths(self, key, paths, point):
        """PATHS as workspaces (KEY "workspace") or mounts ("mount-ro", "mount-rw"), from POINT downwards."""
        kind = "workspace" if key == "workspace" else "mount"

        def add():
            readonly = any(n.props.get("readonly") for n in self.board.of_kind("workspace"))
            for index, path in enumerate(paths):
                if kind == "workspace":
                    node = self.board.add("workspace", path=path, readonly=readonly)
                else:
                    node = self.board.add("mount", source=path, dest=self.mount_dest(path),
                                          mode="ro" if key == "mount-ro" else "rw")
                node.x = B.snap(point.x() - NODE_W / 2, self.grid())
                node.y = B.snap(point.y() - NODE_H / 2 + index * (NODE_H + 24), self.grid())
                self.inspected = node.id
        self.change(tr("Add {name}", name=tr(B.KINDS[kind].title)), add)

    def delete_selected(self):
        nodes = [i.node_id for i in self.scene.selectedItems() if isinstance(i, NodeItem)
                 and not B.KINDS[self.board.node(i.node_id).kind].required]
        edges = [e.ids for e in self.scene.selectedItems() if isinstance(e, EdgeItem)]
        if not nodes and not edges:
            return

        def delete():
            for source, target in edges:
                self.board.disconnect(source, target)
            for node_id in nodes:
                self.board.remove(node_id)
        self.change(tr("Delete"), delete)

    def remove_node(self, node_id):
        """Remove the part NODE_ID (and its connections) as one step of Undo; the agent, the proxy and the network
        stay."""
        node = self.board.node(node_id)
        if node is None or B.KINDS[node.kind].required:
            return False
        if self.edit_node == node_id:
            self.edit_node = None
        self.change(tr("Remove"), lambda: self.board.remove(node_id))
        return self.board.node(node_id) is None

    def ask_remove(self, node_id):
        """The [x] of a part: asked first (Remove / Keep, Keep the default) unless the setting board_confirm_remove
        is off; then removed."""
        node = self.board.node(node_id)
        if node is None or B.KINDS[node.kind].required:
            return False
        ask = self.settings().get("board_confirm_remove", True) is not False
        if not ask_first(self, "board-remove-part", tr("Remove the part"),
                         tr("Remove {title} from the board? Undo brings it back.", title=printable(node.title())),
                         tr("Remove"), detail={"ask": ask}, reject=tr("Keep")):
            return False
        return self.remove_node(node_id)

    def arrange(self):
        self.change(tr("Arrange"), lambda: self.board.layout(self.grid()))
        self.fit()

    def showEvent(self, event):  # noqa: N802
        """Shown (switched to): arranged and centred (arrange_quietly); the window only coming back from the taskbar
        keeps where its parts are. The hosts are read again (one added on the Hosts page meanwhile)."""
        self.host_choice.reload()
        super().showEvent(event)
        self.look_at_agent_image()
        if getattr(self, "restyle_pending", False):
            self.restyle()
        if getattr(self.window(), "picture_restore", False):  # back after a picture of another page (the Help's,
            return  # MainWindow.showing; nothing painted between): arranged and checked already - no dry run again
        if not event.spontaneous():  # switched to (not the window coming back from the taskbar): arranged and centred
            self.fitted = True
            self.arrange_quietly()
            self.look_up_live_agents()  # (what runs the project now: its agents marked on their parts)
        elif not getattr(self, "fitted", False):
            self.fitted = True
            widgets.single_shot(0, self, self.fit)  # (with the page as its context: not run once it went)

    def canvas_menu(self, point):
        """The context menu at the scene point POINT: a node's (Properties, Wizard…, What is this?, Cut,
        Copy, Paste, Remove), an edge's (Delete), else the canvas's (add a part there, paste there, select all, fit,
        zoom 100 %, arrange, undo, redo, what the board is). A node or edge right-clicked is selected first (alone,
        unless it already was)."""
        menu = QMenu(self.view)
        hit = None
        for item in self.scene.items(point):
            item = item.parentItem() if isinstance(item, (PortItem, NodeHelpMark, NodeCloseMark)) else item
            if isinstance(item, NodeItem) or (isinstance(item, EdgeItem) and item.near(point) and item.flags()
                                              & QGraphicsItem.GraphicsItemFlag.ItemIsSelectable):
                hit = item
                break
        if hit is not None:
            if not hit.isSelected():
                self.scene.clearSelection()
                hit.setSelected(True)
            if isinstance(hit, EdgeItem):
                menu.addAction(tr("Delete"), self.delete_selected)
                return menu
            from . import guide
            node_id, kind = hit.node_id, hit.kind
            menu.setToolTipsVisible(True)
            menu.addAction(board_icons.icon(kind), tr("Properties"), lambda: self.show_properties(node_id))
            server = self.board.node(node_id).props if kind == "mcp" else {}
            if server.get("name") and not server.get("project"):  # the server's own (every start), on the MCP page
                action = menu.addAction(tr("The server's defaults (every start)…"),
                                        lambda name=str(server["name"]): self.server_properties.emit(name, self.host()))
                action.setToolTip(tr("The server's own limits, network, folders and variables for every start (the "
                                     "MCP page's Properties…)"))
            if kind == "agent":  # the sandbox that runs this board's project: a window of its own (operator mode)
                folders = [w.props.get("path") for w in self.board.of_kind("workspace")]
                action = QAction(tr("Operator mode"), menu)
                action.setToolTip(tr("The sandbox that runs this project now, in a window of its own"))
                action.setEnabled(bool(folders and folders[0]))
                action.triggered.connect(lambda _=False, path=(folders or [""])[0]: self.operator_wanted.emit(
                    self.host(), str(path or "")))
                menu.addAction(action)
            if kind == "browser":  # the browser the board's start runs now: Open, Reconnect, Other browser…, Stop
                for text, enabled, why, callback in self.browser_actions():
                    action = QAction(text, menu)
                    action.setEnabled(enabled)
                    action.setToolTip(widgets.safe_tooltip(why) if why else "")
                    action.triggered.connect(lambda _=False, c=callback: c())
                    menu.addAction(action)
            if guide.questions(kind):
                menu.addAction(tr("Wizard…"), lambda: self.guide_node(node_id))
            menu.addAction(tr("What is this?"), lambda: hit.help_mark.explain())
            # What a drag from its port does, for the keyboard too (the menu key opens this menu on the part chosen).
            connect, disconnect = self.connection_choices(node_id)
            for title, choices, act in ((tr("Connect with"), connect, self.connect_nodes),
                                        (tr("Disconnect from"), disconnect, self.disconnect_nodes)):
                if choices:
                    sub = menu.addMenu(title)
                    for other, edge in choices:
                        sub.addAction(board_icons.icon(other.kind), elide(other.title(), 60).replace("&", "&&"),
                                      lambda e=edge, a=act: a(*e))
            menu.addSeparator()
            removable = self.removable_selected()
            cut = menu.addAction(tr("Cut"), self.cut_selected)
            cut.setEnabled(bool(removable))
            menu.addAction(tr("Copy"), self.copy_selected)
            paste = menu.addAction(tr("Paste"), lambda: self.paste(point))
            paste.setEnabled(self.clipboard_parts() is not None)
            menu.addSeparator()
            remove = menu.addAction(tr("Remove"), self.delete_selected)
            remove.setEnabled(bool(removable))
            if not removable:
                for action in (cut, remove):
                    action.setToolTip(tr("The agent, the proxy and the network are always on the board"))
            return menu
        parts = menu.addMenu(tr("Add a part here"))
        for row in range(self.palette.count()):
            entry = self.palette.item(row)
            kind = entry.data(Qt.ItemDataRole.UserRole)
            action = parts.addAction(board_icons.icon(kind), entry.text(),
                                     lambda k=kind: self.add_node(k, guided=True, at=point))
            action.setEnabled(bool(entry.flags() & Qt.ItemFlag.ItemIsEnabled))
            action.setToolTip(safe_tooltip(tr(B.KINDS[kind].help)) if kind in B.KINDS else "")
        paste = menu.addAction(tr("Paste"), lambda: self.paste(point))
        paste.setEnabled(self.clipboard_parts() is not None)
        menu.addSeparator()
        menu.addAction(tr("New project…"), lambda: self.new_project())
        # (the page's other buttons, each as it is: what is not possible is greyed with the button's own reason)
        for button in (self.open_button, self.gallery_button, self.save_button, self.change_folder_button,
                       self.apply_button, self.dry_button):
            action = menu.addAction(button.text(), button.click)
            action.setEnabled(button.isEnabled())
            action.setToolTip(safe_tooltip(button.toolTip()))
        clone = menu.addMenu(self.clone_button.text())
        clone.addAction(tr("As a new project…"), lambda: self.clone_to_project())
        clone.addAction(tr("As a new session"), lambda: self.clone_to_session())
        menu.addSeparator()
        menu.addAction(tr("Select all"), self.select_all)
        menu.addAction(tr("Fit the board"), self.fit)
        menu.addAction(tr("Zoom 100 %"), self.view.zoom_reset)
        menu.addAction(tr("Arrange"), self.arrange)
        menu.addSeparator()
        menu.addAction(tr("Save as preset…"), lambda: self.save_as_preset())
        menu.addAction(tr("Export…"), lambda: self.export_board())
        menu.addAction(tr("Import…"), lambda: self.import_board())
        state = menu.addAction(tr("Import a session with its state…"), lambda: self.import_session_state())
        state.setToolTip(tr("Import a session's archive (Export with state…, sandbox-ai session export) as a session "
                            "here that Resume continues (sandbox-ai session import)"))
        discard = menu.addAction(tr("Discard the changes not applied"), lambda: self.discard_changes())
        discard.setEnabled(self.dirty())  # (the board of no project folder too: it is kept like a project's now)
        # The board of no project folder (a new one, another host's) kept with changes while a project's is shown:
        # the way back to it (there was none).
        if self.unnamed_kept():
            menu.addAction(tr("Show the board without a project folder"), lambda: self.show_unnamed())
        undo = menu.addAction(tr("Undo"), self.undo_group.undo)
        undo.setEnabled(self.undo_group.canUndo())
        redo = menu.addAction(tr("Redo"), self.undo_group.redo)
        redo.setEnabled(self.undo_group.canRedo())
        menu.addSeparator()
        global_point = self.view.viewport().mapToGlobal(self.view.mapFromScene(point))
        menu.addAction(tr("What is this?"), lambda: help_view.show_tip("board.canvas", self.view, global_point))
        return menu

    def show_properties(self, node_id):
        """Properties (a part's menu): that part alone selected, its inspector out (the strip or its window)."""
        item = self.items.get(node_id)
        if item is None:
            return
        self.scene.clearSelection()
        item.setSelected(True)
        self.show_inspector()

    def removable_selected(self):
        return [i for i in self.scene.selectedItems() if isinstance(i, NodeItem) and not B.KINDS[i.kind].required]

    # -- the keyboard on the canvas (BoardView.keyPressEvent) --

    def select_towards(self, dx, dy):
        """An arrow key: the part next to the one chosen in the direction (DX, DY) is chosen instead (the nearest that
        way, one beside the line counting as farther); with none or several chosen, the agent. Brought into view.
        The part chosen, or None when there is none that way."""
        chosen = [i for i in self.scene.selectedItems() if isinstance(i, NodeItem)]
        if len(chosen) != 1:
            agent = self.board.first("agent")
            target = self.items.get(agent.id) if agent is not None else next(iter(self.items.values()), None)
        else:
            here, target, nearest = chosen[0].sceneBoundingRect().center(), None, None
            for item in self.items.values():
                there = item.sceneBoundingRect().center()
                along = (there.x() - here.x()) * dx + (there.y() - here.y()) * dy
                beside = abs((there.x() - here.x()) * dy) + abs((there.y() - here.y()) * dx)
                if item is chosen[0] or along <= 0:
                    continue
                distance = along + 2.0 * beside
                if nearest is None or distance < nearest:
                    target, nearest = item, distance
        if target is None:
            return None
        self.scene.clearSelection()
        target.setSelected(True)
        self.view.ensureVisible(target)
        return self.board.node(target.node_id)

    def nudge_selected(self, dx, dy):
        """Alt and an arrow key: the parts chosen move one step of the grid that way (one step of Undo). True if any
        moved."""
        chosen = [i for i in self.scene.selectedItems() if isinstance(i, NodeItem)]
        if not chosen:
            return False
        step = float(self.grid()) if self.grid() > 1 else 10.0
        before = self.board.state()
        for item in chosen:
            item.setPos(item.pos().x() + dx * step, item.pos().y() + dy * step)  # (node_moved: the model follows)
        self.moved(before)
        self.view.ensureVisible(chosen[0])
        return True

    def properties_by_keyboard(self):
        """Enter on the canvas: the one part chosen has its properties opened (as a double click does) and the
        keyboard put into their first field; OK or Cancel there bring it back to the canvas. False without one."""
        chosen = [i for i in self.scene.selectedItems() if isinstance(i, NodeItem)]
        if len(chosen) != 1:
            return False
        self.show_properties(chosen[0].node_id)

        def focus(left=40):
            if not alive(self) or self.inspect_timer.isActive():
                if alive(self) and left > 0:
                    widgets.single_shot(50, self, lambda: focus(left - 1))
                return
            fields = [w for w in self.inspector_holder.findChildren(QWidget)
                      if w.isEnabled() and w.focusPolicy() & Qt.FocusPolicy.TabFocus and not w.focusProxy()
                      and isinstance(w, (QLineEdit, QComboBox, QCheckBox, QPlainTextEdit, QPushButton, QToolButton))]
            shown = [w for w in fields if w.isVisible()]
            if shown:
                if shown[0].window() is not self.view.window():  # (the properties float: a window of their own)
                    shown[0].window().activateWindow()
                shown[0].setFocus(Qt.FocusReason.TabFocusReason)
            elif fields and left > 0:  # (its panel unfolds, its rows are shown with the next round of events)
                widgets.single_shot(50, self, lambda: focus(left - 1))
        widgets.single_shot(0, self, focus)
        return True

    def disconnect_nodes(self, source, target):
        if (source, target) in self.board.edges:
            self.change(tr("Disconnect"), lambda: self.board.disconnect(source, target))

    def connection_choices(self, node_id):
        """([(part, edge)] the part NODE_ID can be connected with, [(part, edge)] it is connected with): for its
        menu's Connect with and Disconnect from - what a drag from its port does, without the mouse."""
        connect, disconnect = [], []
        for node in self.board.nodes:
            edge = (node_id, node.id) if self.board.can_connect(node_id, node.id) else \
                (node.id, node_id) if self.board.can_connect(node.id, node_id) else None
            if node.id == node_id or edge is None:
                continue
            (disconnect if edge in self.board.edges else connect).append((node, edge))
        return connect, disconnect

    # -- Copy, Cut, Paste: parts with their settings and the connections among them, on the system clipboard --

    def copy_selected(self, items=None):
        """The selected parts (or ITEMS) on the clipboard: their kinds, settings and places, and the connections
        between them (one to a part not copied is left out). Agent arguments that may be secrets and values that
        look like a credential are left out (a part names a secret, never holds it). The number of parts copied."""
        items = items if items is not None else [i for i in self.scene.selectedItems() if isinstance(i, NodeItem)]
        ids = {i.node_id for i in items}
        if not ids:
            return 0
        state = scrub_board({"nodes": [n for n in self.board.state()["nodes"] if n["id"] in ids]})
        parts = [{"id": n["id"], "kind": n["kind"], "props": scrub_values(n["props"]), "x": n["x"], "y": n["y"]}
                 for n in state["nodes"]]
        edges = sorted([a, b] for a, b in self.board.edges if a in ids and b in ids)
        data = json.dumps({"format": PARTS_FORMAT, "version": 1, "parts": parts, "edges": edges}).encode()
        mime = QMimeData()
        mime.setData(MIME_PARTS, data)
        mime.setText(data.decode())
        QApplication.clipboard().setMimeData(mime)
        return len(parts)

    def cut_selected(self):
        """Copy the selected parts, then remove those that may go (one step of Undo)."""
        items = self.removable_selected()
        if not items or not self.copy_selected(items):
            return
        ids = [i.node_id for i in items]

        def cut():
            for node_id in ids:
                self.board.remove(node_id)
        self.change(tr("Cut"), cut)

    @staticmethod
    def clipboard_parts():
        """The parts on the clipboard ({"parts", "edges"}, checked: known kinds, settings as a JSON object), or
        None. It may hold anything (another program, another board): read as untrusted data."""
        mime = QApplication.clipboard().mimeData()
        if mime is None:
            return None
        raw = bytes(mime.data(MIME_PARTS)) if mime.hasFormat(MIME_PARTS) else \
            (mime.text().encode() if mime.hasText() and PARTS_FORMAT in mime.text()[:200] else b"")
        if not raw or len(raw) > CLIP_LIMIT:
            return None
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            return None
        if not isinstance(data, dict) or data.get("format") != PARTS_FORMAT or not isinstance(data.get("parts"), list):
            return None
        parts = []
        for part in data["parts"][:64]:
            if not isinstance(part, dict) or part.get("kind") not in B.KINDS or not isinstance(part.get("props"), dict):
                continue
            x, y = part.get("x", 0), part.get("y", 0)
            if not isinstance(x, (int, float)) or not isinstance(y, (int, float)) or abs(x) > 1e6 or abs(y) > 1e6:
                x, y = 0.0, 0.0
            # (its number among the copied parts, for the connections: anything else names no part)
            ident = part.get("id") if type(part.get("id")) in (int, str) else None
            parts.append({"id": ident, "kind": part["kind"], "props": part["props"], "x": float(x), "y": float(y)})
        edges = [tuple(e) for e in (data.get("edges") if isinstance(data.get("edges"), list) else [])
                 if isinstance(e, list) and len(e) == 2 and all(type(end) in (int, str) for end in e)]
        return {"parts": parts, "edges": edges} if parts else None

    def paste(self, point=None):
        """The parts on the clipboard added (one step of Undo) with new ids and their connections among them: at
        the scene point POINT (the group's top left corner there), else beside where they were copied. A part a
        board has only once is refused when the board has it already (a message says so); a connection to it goes
        to the board's own (a workspace copied with the agent is connected to this board's agent). The new parts
        are selected."""
        clip = self.clipboard_parts()
        if clip is None:
            return []
        grid, parts = self.grid(), clip["parts"]
        left, top = min(p["x"] for p in parts), min(p["y"] for p in parts)
        dx, dy = (point.x() - left, point.y() - top) if point is not None else (40.0, 40.0)
        added, ends, refused = [], {}, []  # ends: the node each copied part's connections go to now
        # What another program put there (or another version of this app) is pasted only when a board can show and
        # use it (B.Board.part_problem, and its text on the board): a part that cannot is left out and said - it
        # raised in the slot before, some of the parts added already, the scene and Undo knowing nothing of them.
        agent = self.board.first("agent")
        unread = []
        for part in parts:
            problem = B.Board.part_problem(part["kind"], part["props"], self.sai, self.policy())
            if problem is None:
                try:
                    summary(B.Node(0, part["kind"], json.loads(json.dumps(part["props"]))),
                            agent.props.get("agent") if agent is not None else None)
                except Exception as exc:  # noqa: BLE001 - whatever a foreign part makes fail: not pasted
                    problem = f"{type(exc).__name__}: {exc}"
            if problem is not None:
                unread.append(part)
                applog.log("WARNING", "board", f"Paste: a part ({part['kind']}) on the clipboard was left out: "
                                               f"{printable_text(problem)[:300]}")
        parts = [part for part in parts if part not in unread]

        def add():
            for part in parts:
                kind = B.KINDS[part["kind"]]
                existing = self.board.first(kind.key) if kind.single else None
                if existing is not None:
                    refused.append(tr(kind.title))
                    if part["id"] is not None:
                        ends[part["id"]] = existing.id
                    continue
                node = self.board.add(kind.key, connect=False)
                node.props = json.loads(json.dumps(part["props"]))  # (never as Board.add's own arguments)
                node.x, node.y = B.snap(part["x"] + dx, grid), B.snap(part["y"] + dy, grid)
                added.append(node.id)
                if part["id"] is not None:
                    ends[part["id"]] = node.id
            for a, b in clip["edges"]:
                if a in ends and b in ends and (ends[a] in added or ends[b] in added) and \
                        self.board.can_connect(ends[a], ends[b]):
                    self.board.connect(ends[a], ends[b])
        if parts:
            self.change(tr("Paste"), add)
        if unread:
            warn(self, tr("Paste"), tr("Not pasted: {count} of the parts on the clipboard cannot be read as parts of "
                                       "this app (their settings are not what a part keeps). The log names them.",
                                       count=len(unread)))
        if refused:
            inform(self, tr("Paste"), tr("Not pasted: a board has only one of each of these parts, and this one has "
                                         "it already: {parts}.", parts=", ".join(refused)))
        new = [self.items[i] for i in added if i in self.items]
        if new:
            self.scene.clearSelection()
            for item in new:
                item.setSelected(True)
        return [i.node_id for i in new]

    def select_all(self):
        for item in self.scene.items():
            if item.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsSelectable:
                item.setSelected(True)

    def fit(self):
        rect = self.scene.itemsBoundingRect()
        if not rect.isEmpty():
            self.view.fitInView(rect.adjusted(-40, -40, 40, 40), Qt.AspectRatioMode.KeepAspectRatio)

    def set_prop(self, node_id, key, value):
        node = self.board.node(node_id)
        if node is None or node.props.get(key) == value:
            return
        label = key if key.startswith("--") else tr("Property")

        def update():
            if value in (None, "", [], False) and key.startswith("--"):
                node.props.pop(key, None)
            else:
                node.props[key] = value
        self.change(tr("Change {name}", name=label), update)
