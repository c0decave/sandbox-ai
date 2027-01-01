"""The Sessions page (SandboxesPage): its tree, the reading of the starts of every host and the rows."""
from __future__ import annotations

import inspect
import time

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QMenu, QPushButton, QSizePolicy, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtCore import Qt, QTimer, Signal

from . import agents_live_view, applog, ask_choice as AC, backend, bridges as BR, button_icons, canary_pause, widgets
from . import load_marks as LM, restart_question, row_work, said_fix, why_view
from .start_tree import ID_ROLE, KEY_ROLE, KIND_ROLE, orphans, ORPHANS, owners, related, row_id, SearchEdit, StartTree
from .session_components import SessionComponents
from .widgets import ago, find_row, fit_columns, flow, key_text, local_time, plain_label, safe_tooltip
from .files import printable, printable_text
from .i18n import tr

from .ui_common import alive, LOCAL, same_folder
from .ui_sessions_data import (
    ACTIVE_STATES, BELONGS_HELP, CUT_CHOICES, CUT_STATES, ENDED_BY, ENDED_COLUMN, ENDED_STATES, HIDDEN_EVERY,
    KIND_TITLES, log_instance_changes, NO_AGENT, ORPHANS_HELP, PART_TITLES, REMOTE_BACKOFF, REMOTE_SECONDS,
    REMOTE_WAIT, SESSION_ACTIONS, STATE_TITLES, STOP_WAIT, storage_cell, storage_of, storage_tip, terminal_of,
)
from .ui_sessions_actions import SessionActionsMixin
from .ui_sessions_live import SessionLiveMixin
from .ui_sessions_tools import SessionToolsMixin
from .ui_shell import STATUS_ABOUT
from .ui_hooks import background, late


class SandboxesPage(SessionActionsMixin, SessionToolsMixin, SessionLiveMixin, SessionComponents, QWidget):
    """Every sandbox-ai instance of this account in one table: one-off runs (started here, in a terminal, by a
    script or another copy of the app), sessions (also paused and stopped ones), MCP server sandboxes, and
    launchers that have not registered yet. The actions follow the kind of the selected row; what does not
    apply is greyed out with the reason in its tooltip. Read again every few seconds in the background."""
    open_log = Signal(str)
    open_remote_log = Signal(str, object)  # (host, sandbox-ai activity's arguments) of a host's start
    counted = Signal(int, int)  # instances that run, of them in the current project
    updated = Signal(object)  # {key: Instance} after each read (the window's tabs follow it)
    fleet_changed = Signal(object)  # {host: {"running", "active", "seen", "problem"}} after each look at a host
    started_on = Signal(str)  # the page started something on that host (Resume): its questions are asked for at once
    notice = Signal(str, str, str)  # level, title, text: a notification (what the kill switch cut)
    # title, text, (host, name): the notification of starts that ended (why_view.EndNotices), its Why… for that start
    # (name None: the host's last hour; "--hosts": every host's)
    ended_notice = Signal(str, str, object)
    # title, text, (host, name, key): a start seen orphaned (why_view.orphan_notice), its Stop, Resume and log at hand
    orphan_notice = Signal(str, str, object)
    host_shell_wanted = Signal(str)  # a host's row: "Shell on HOST" - a tab of the Terminals page (host_shell.open_host)
    open_credentials = Signal(str)  # the secrets and logins of that host (the Credentials page with it chosen)
    open_given = Signal(str, str)  # (host, run): what that running start was given during its run, each with Revoke…
    # (host, run): everything it may reach and why - Approvals › Inspection › Allowed now for it (Revoke…, Untaint…,
    # Keep for later starts…, Copy as text): one view of it in the app (2026-11-24, proposal E)
    show_reach = Signal(str, str)
    # Resume with…'s "On the Start page…": (agent, launcher options, agent arguments, host) of a session's start to
    # show on the Start page (the window: show_start_line)
    start_wanted = Signal(str, object, object, str)

    def __init__(self, sai, terminal):
        super().__init__()
        self.sai, self.terminal = sai, terminal
        # Where a start's browser opens (the window sets it: a tab of Terminals); None: a window of its own.
        self.browser_opener = None
        self.browser_closer = None  # the window's: the tab of a browser that was stopped closes (open_start_browser's)
        self.project, self.instances, self.problems, self.stoppable = None, {}, [], None
        self.components_init()  # what runs for each running start, below its row (session_components)
        self.cuttable = None  # this sandbox-ai has the kill switch (sandbox-ai net cut); None: not known yet
        # The cuts on their way ({(host, run): instance}) and the one chosen meanwhile for each (sent once the first
        # is done).
        self.cut_flights, self.cut_waiting = {}, {}
        self.reading, self.read_again, self.added, self.devices_token = None, False, [], 0
        self.fresh = False  # the next read asks Podman afresh (refresh_soon(again=True): after an action)
        self.loaded = False  # the first read has come back (until then the summary says it reads)
        self.added_workspaces = []
        # (host, run) of the starts with an open question (the Approvals page's poller): marked "asking".
        self.asking = set()
        # The starts that ended, when "Ended" is on: {host: [Instance]} from `sandbox-ai list --all --json`.
        self.ended, self.ended_token = {}, 0
        # Two tabs (user 2026-11-19): the starts with their actions, and the scheduled runs; the one shown is kept
        # (State.tab). A start shown from elsewhere (show_instance, Hosts › Show starts, a row selected) brings the
        # first to the front: show_sessions.
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)  # (the tab's own margins: the page no wider than before its tabs)
        self.tabs = QTabWidget()
        widgets.arrow_tabs(self.tabs)  # (the app's tab row)
        self.sessions_tab, self.schedules_tab = QWidget(), QWidget()
        layout = QVBoxLayout(self.sessions_tab)
        top = QHBoxLayout()
        # What runs, in one line beside the search above the list (the counts, and each host that does not answer with
        # its reason): as wide as its text, at most half the row, cut with "…" there, whole in its tooltip and on a
        # double click. It stood in this row and wrapped: beside the check boxes and buttons it had a word's width in
        # a 1100 px window - "0 / laufen / in / diesem / Konto", one word per line - and the row asked for more than
        # the page has (a scroll bar sideways in German, Polish and Finnish, Refresh and Stop cut at its edge).
        self.summary = widgets.ElidedLabel(about=STATUS_ABOUT, role="secondary")
        self.summary.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        self.only_project = QCheckBox(tr("Only the current project"))
        self.only_project.toggled.connect(lambda _=False: self.show_instances())
        # Which machine's starts are listed: all, this machine's, or one host's (shown once there are hosts).
        self.host_filter = QComboBox()
        self.host_filter.setToolTip(tr("Whose sandboxes are listed: this machine's, a host's, or all of them"))
        self.host_filter.setAccessibleName(tr("Host"))
        self.host_filter.addItem(tr("All hosts"), None)
        self.host_filter.addItem(tr("This machine"), LOCAL)
        self.host_filter.currentIndexChanged.connect(lambda _=0: self.show_instances())
        self.host_filter.hide()
        self.show_ended = QCheckBox(tr("Ended"))
        self.show_ended.setToolTip(tr("Also the starts that ended: stopped sessions (to resume or delete them), stopped "
                                      "MCP servers and what else sandbox-ai list --all keeps, on this machine and every "
                                      "host. A session that stops while it is selected stays listed until another row "
                                      "is selected."))
        self.show_ended.toggled.connect(lambda _=False: self.ended_toggled())
        refresh = QPushButton(tr("Refresh"))
        refresh.setAccessibleName(tr("Refresh the sandboxes"))
        refresh.setToolTip(tr("Read again now (it is read every few seconds anyway)"))
        refresh.clicked.connect(lambda _=False: (self.refresh_soon(again=True), self.refresh_remote()))
        self.refresh_button = refresh  # (also on the list's right-click menu)
        top.addStretch(1)
        top.addWidget(self.host_filter)
        top.addWidget(self.only_project)
        top.addWidget(self.show_ended)
        top.addWidget(refresh)
        layout.addLayout(top)
        # Above the tree, the actions on the selected start in two rows of icon buttons (button_icons.py; their texts
        # in the tooltips, beside the icons with Settings › Show button texts): the session's own, and below them
        # what changes a start while it runs. Each row wraps when the page is narrow.
        self.session_row, self.run_row = QWidget(), QWidget()
        for row in (self.session_row, self.run_row):
            row_layout = QVBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(row)
        self.session_label = plain_label(tr("Session"), word_wrap=False, role="section")
        self.session_label.setToolTip(tr("What a session can do: attach, pause, resume, delete, move, export"))
        self.run_label = plain_label(tr("While it runs"), word_wrap=False, role="section")
        self.run_label.setToolTip(tr("What a running start may reach and use, changed until it ends"))
        # A tree: each host, under it its starts, under each start what belongs to it (start_tree.py); the buttons
        # act on the start rows only. Which groups are open is kept per host and start (open_groups).
        self.table = StartTree([tr("Kind"), tr("Name"), tr("Project"), tr("Agent"), tr("Backend"), tr("Started"),
                                tr("State"), tr("Proxy"), tr("Host"), tr("Memory"), tr("Size"), tr("column|Ended")],
                               stretch=2, compact=(0, 3, 4, 5, 6, 7, 9, 10, ENDED_COLUMN))
        self.table.setColumnHidden(ENDED_COLUMN, True)  # (the starts that ended only: ended_toggled)
        self.table.setAccessibleName(tr("Sandboxes and sessions"))
        self.table.itemSelectionChanged.connect(self.selection_changed)
        self.table.itemExpanded.connect(lambda item: self.group_toggled(item, True))
        self.table.itemCollapsed.connect(lambda item: self.group_toggled(item, False))
        self.table.itemDoubleClicked.connect(lambda item, _column: self.open_part(item))
        self.table.folded.connect(self.all_folded)
        self.table.row_chosen.connect(self.show_sessions)  # (a row selected from elsewhere: its tab in front)
        # {row_id: open} of the groups the human opened or closed; new ones: a host open, a start closed.
        self.open_groups, self.hosts_open, self.starts_open = {}, True, False
        # The search above the tree (user 2026-12-01): the starts whose name, session, run id, project or workspace
        # folders hold what is typed; the others are hidden, not gone (Escape empties it, Ctrl+F gets here).
        search_row = QHBoxLayout()
        search_row.setContentsMargins(0, 0, 0, 0)
        self.search = SearchEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(tr("Search name, session, folder…"))
        self.search.setAccessibleName(tr("Search the starts"))
        self.search.setToolTip(safe_tooltip(tr(
            "Only the starts whose name, session, run id, project or workspace folder hold this text (every word of "
            "it; capitals and accents do not matter; {shortcut}; Escape empties it)",
            shortcut=key_text("Ctrl+F"))))
        self.search.textChanged.connect(self.search_changed)
        search_row.addWidget(self.search, 1)
        self.search_count = plain_label(role="secondary", word_wrap=False)
        self.search_count.hide()
        search_row.addWidget(self.search_count)
        search_row.addWidget(self.summary, 1)
        layout.addLayout(search_row)
        self.search_shortcut = QShortcut(QKeySequence("Ctrl+F"), self.sessions_tab,
                                         context=Qt.ShortcutContext.WidgetWithChildrenShortcut,
                                         activated=self.focus_search)
        self.searching = False  # the tree holds rows hidden by the search (undone when it is emptied)
        self.ended_times = {}  # {(host, id or name): when it ended} of the starts list --all gave (ended_time)
        self.table.hidden_chosen.connect(self.search.clear)  # (Show in Sessions: the row is shown)
        layout.addWidget(self.table, 1)
        below = QHBoxLayout()
        # (one line too, as the line above the list: beside the row's buttons it was a column of five lines; its text
        # is copied with its right click or Ctrl+C after a click)
        self.detail = widgets.ElidedLabel(about=STATUS_ABOUT, role="secondary")
        # Stop as an icon in the session's row, beside Restart (the user 2026-12-31: "where is the icon to stop a
        # session?" - it was a text button at the far right of the row below the list).
        self.stop_button = button_icons.IconButton("stop", tr("Stop…"), tr("Stop"), role="danger")
        self.stop_button.clicked.connect(lambda _=False: self.stop())
        # Every start that runs, is paused or orphaned (sandbox-ai stop --all), here and on the host chosen above.
        self.stop_all_button = button_icons.IconButton("stop-all", tr("Stop all…"), tr("Stop all"), role="danger")
        self.stop_all_button.setToolTip(safe_tooltip(tr(
            "Stop every start that runs, is paused or orphaned - sessions, runs, tasks; not the MCP servers - on "
            "this machine, or on the host chosen above (sandbox-ai stop --all); the list is shown first")))
        self.stop_all_button.clicked.connect(lambda _=False: self.stop_all())
        # sandbox-ai stop --wait: how long it waits for a session or kept start to end (30 s unless said otherwise).
        self.stop_wait = QSpinBox()
        self.stop_wait.setRange(1, 600)
        self.stop_wait.setValue(STOP_WAIT)
        self.stop_wait.setSuffix(" s")
        self.stop_wait.setAccessibleName(tr("Wait for it to end"))
        self.stop_wait.setToolTip(tr("How long Stop waits for a session or kept start to end (sandbox-ai stop --wait)"))
        # A start's name and history, and what is left over (sandbox-ai rename, list --history, gc): on its host.
        self.manage_buttons = {}
        for key, text, tip, slot in (
                ("rename", tr("Rename…"), tr("Another name for the selected start; its run id stays (sandbox-ai "
                                             "rename)"), self.rename),
                ("history", tr("History…"), tr("What happened to the selected start: starts, ends, pauses, renames "
                                               "(sandbox-ai list --history)"), self.history),
                ("why", tr("Why…"), tr("Why the selected start ended: by what, its last lines, what to do - asked on "
                                       "its host (sandbox-ai why)"), self.why),
                ("report", tr("Report…"), tr("One report of the selected starts, running or stopped, with their MCP "
                                             "servers, helpers and team: statistics, every destination and why it "
                                             "was allowed or refused, and a security report of what was not allowed "
                                             "- as PDF, HTML or Markdown (sandbox-ai report)"), self.report),
                ("usage", tr("Disk usage…"), tr("How much space what sandbox-ai keeps takes - the starts with their "
                                                "HOMEs, the logs of each project, Podman's images - and what a "
                                                "clean-up would free, on this machine or the host chosen above "
                                                "(sandbox-ai gc --usage)"), self.disk_usage),
                ("clean", tr("Clean up…"), tr("Remove leftovers and the kept starts unused for longer than its "
                                              "keep_days, and compress the logs of ended runs, on this machine or "
                                              "the host chosen above (sandbox-ai gc; shown first)"), self.clean_up),
                ("optimize", tr("Optimize…"), tr("What could be freed on this machine or the host chosen above - each "
                                                 "with how much, its command and whether it is safe while starts run; "
                                                 "tick and apply, asked first (sandbox-ai gc --check)"),
                 self.optimize)):
            # (Optimize… and Why… as icons above the list, beside Disk usage… and Report…: the row has no room for one
            # more text in German - test_layout; its text on hover, and with the setting button_texts)
            button = button_icons.IconButton(key, text) if key in ("optimize", "why") else QPushButton(text)
            button.setToolTip(safe_tooltip(tip))
            button.setAccessibleName(text.rstrip("…"))
            button.clicked.connect(lambda _=False, s=slot: s())
            self.manage_buttons[key] = button
        # By name too: the (?) and the area tour point at them.
        self.rename_button, self.history_button, self.clean_button, self.optimize_button = (
            self.manage_buttons[key] for key in ("rename", "history", "clean", "optimize"))
        # The kill switch (sandbox-ai net cut): the selected starts' network cut down at once (also several), with
        # their MCP servers, helpers and team; Lift the cut gives back what they may reach.
        self.cut_button = QPushButton(tr("Kill switch"))
        self.cut_button.setAccessibleName(tr("Kill switch"))
        self.cut_button.setProperty("role", "danger")
        self.cut_menu = QMenu(self.cut_button)
        self.cut_menu.setToolTipsVisible(True)
        self.cut_actions = {}
        for mode, text, tip in CUT_CHOICES:
            if mode == "off":
                self.cut_menu.addSeparator()
            item = self.cut_menu.addAction(tr(text))
            item.setToolTip(tr(tip))
            item.setCheckable(mode != "off")  # the cut that holds is ticked (show_cut_now)
            item.triggered.connect(lambda _=False, m=mode: self.cut(m))
            self.cut_actions[mode] = item
        self.cut_menu.aboutToShow.connect(self.show_cut_now)
        self.cut_button.setMenu(self.cut_menu)
        below.addWidget(self.detail, 1)
        for key, button in self.manage_buttons.items():
            if key not in ("report", "usage", "optimize", "why"):
                below.addWidget(button)
        # Report… above the list, beside Refresh (the row below is full): for the rows selected, running or ended;
        # Disk usage… there too - it is about the whole machine, not the row selected (the row below would need 979 px
        # in German, wider than a small laptop's page).
        top.insertWidget(top.indexOf(refresh), self.manage_buttons["why"])  # (about the row selected, as Report…)
        top.insertWidget(top.indexOf(refresh), self.manage_buttons["report"])
        top.insertWidget(top.indexOf(refresh), self.manage_buttons["usage"])
        top.insertWidget(top.indexOf(refresh), self.manage_buttons["optimize"])
        below.addWidget(self.cut_button)
        below.addWidget(self.stop_wait)  # (how long Stop waits; Stop itself is in the session's row)
        layout.addLayout(below)
        # The LLM server the selected start works with (--llm NAME): what it has loaded and uses now (llm status on
        # the start's host), read in the background while it is shown.
        from .llm_page import ServerStatusLine
        self.llm_status = ServerStatusLine(sai)
        layout.addWidget(self.llm_status)
        # The sessions' own actions (sandbox-ai session ...).
        self.session_buttons = {}
        for action, text in SESSION_ACTIONS:
            button = button_icons.IconButton(action, tr(text))
            button.clicked.connect(lambda _=False, a=action: self.session(a))
            self.session_buttons[action] = button
        self.session_buttons["shell"].setToolTip(tr(
            "Open a shell of yours in the selected running start, in a terminal tab: under exactly the agent's rules "
            "(its network, proxy, mounts and limits), noted in its activity ({command})",
            command="sandbox-ai shell NAME"))
        self.resume_with_button = button_icons.IconButton("resume-with", tr("Resume with…"), tr("Resume with"))
        self.resume_with_button.setToolTip(tr("Start the selected kept start again with workspaces, mounts or MCP "
                                              "servers added (kept for its later starts), or restart it now "
                                              "(sandbox-ai resume)"))
        self.resume_with_button.clicked.connect(lambda _=False: self.resume_with())
        # Restart (user 2026-11-30): a running or paused session started again as it is - its sandbox, proxy, privacy
        # check, MCP servers and services set up anew (sandbox-ai resume NAME --restart); the agent continues.
        self.restart_button = button_icons.IconButton("restart", tr("Restart"))
        self.restart_button.setToolTip(tr("Start the selected running session again as it is: its sandbox, network, "
                                          "proxy, privacy check, MCP servers and services are set up anew; its state "
                                          "is kept and the agent continues its conversation (sandbox-ai resume NAME "
                                          "--restart)"))
        self.restart_button.clicked.connect(lambda _=False: self.restart_start())
        # A session of this machine to a host of sandbox-ai hosts: its configuration started again there (session
        # copy), or then stopped here too (session move).
        self.transfer_buttons = {}
        for move, text, name, tip in (
                (False, tr("Copy to host…"), tr("Copy to host"),
                 tr("Start the selected session's configuration again on a host as a session of its own, checked "
                    "there first; logins and HOME are not copied ({command})", command="sandbox-ai session copy")),
                (True, tr("Move to host…"), tr("Move to host"),
                 tr("As Copy to host…, then stop the session here; its HOME stays until it is deleted ({command})",
                    command="sandbox-ai session move"))):
            button = button_icons.IconButton("move" if move else "copy", text, name)
            button.setToolTip(safe_tooltip(tip))
            button.clicked.connect(lambda _=False, m=move: self.transfer(m))
            self.transfer_buttons["move" if move else "copy"] = button
        # A session's state - its HOME with the agent's conversation, memory, checkpoints, approvals: as a second
        # session here (session duplicate), as one archive (session export), and an archive taken as a session here
        # (session import: checked first) - session_state_dialogs.
        if self.sai_state_supported():
            for key, text, name, tip in (
                    ("duplicate", tr("Duplicate…"), tr("Duplicate the session"),
                     tr("A second session here from the selected session's state: its own HOME (the agent's "
                        "conversation continued on its own), memory and checkpoints; the workspace shared or copied "
                        "({command})", command="sandbox-ai session duplicate")),
                    ("export-state", tr("Export with state…"), tr("Export the session with its state"),
                     tr("The selected session with its state as one archive another machine imports: configuration, "
                        "HOME with the agent's conversation, memory, checkpoints, approvals ({command})",
                        command="sandbox-ai session export")),
                    ("import", tr("Import…"), tr("Import a session"),
                     tr("Import a session's archive (Export with state…) as a session here that Resume continues; the "
                        "archive is checked as untrusted input first ({command})",
                        command="sandbox-ai session import"))):
                button = button_icons.IconButton(key, text, name)
                button.setToolTip(safe_tooltip(tip))
                button.clicked.connect(lambda _=False, k=key: self.session_state(k))
                self.transfer_buttons[key] = button
        # The session as one self-sufficient file (sandbox-ai board export --session NAME): of this machine or a host,
        # running or not; the file is written here.
        export = button_icons.IconButton("export", tr("Export…"), tr("Export the session"))
        export.setToolTip(safe_tooltip(tr(
            "Write the selected session as one file another machine imports: its options, MCP and LLM servers, "
            "rulesets, kits, presets and image recipes - folders as placeholders, secrets by name only ({command})",
            command="sandbox-ai board export")))
        export.clicked.connect(lambda _=False: self.export_session())
        self.transfer_buttons["export"] = export
        # Its workspaces as they were (sandbox-ai checkpoint): one taken when it began, others every few minutes or
        # by hand; what changed since, put back after a preview (CheckpointsDialog). Of this machine or a host, any
        # start of an agent - also one that ended without keeping its HOME (its checkpoints stay).
        checkpoints = button_icons.IconButton("checkpoints", tr("Checkpoints…"), tr("Checkpoints"))
        checkpoints.setToolTip(safe_tooltip(tr(
            "See the selected start's workspaces as they were when it began (and "
            "later), and put them back after a preview - undo what its agent did "
            "({command})", command="sandbox-ai checkpoint")))
        checkpoints.clicked.connect(lambda _=False: self.open_checkpoints())
        self.transfer_buttons["checkpoints"] = checkpoints
        # Its agent's memory and the agents' own session files, read only (sandbox-ai session memory|files): a list
        # and the chosen file's text, its folder exported as one archive (SessionInspectDialog).
        for key, text, name, tip in (
                ("memory", tr("Memory…"), tr("Agent memory"),
                 tr("The selected start's agent memory: its memory file and auto memory - the live copy while it runs, "
                    "else what went back to the project's memory store ({command})", command="sandbox-ai session memory")),
                ("files", tr("Session files…"), tr("Session files"),
                 tr("The agents' own session files in the selected start's HOME, one shown as a conversation; its "
                    "folder exported as one archive ({command})", command="sandbox-ai session files"))):
            button = button_icons.IconButton(key, text, name)
            button.setToolTip(safe_tooltip(tip))
            button.clicked.connect(lambda _=False, k=key: self.open_inspect(k))
            self.transfer_buttons[key] = button
        # Its storage (sandbox-ai gc --check --home NAME on its host): its HOME by kind, its project's logs and
        # checkpoints, its growth, and what can be done with it, each with its saving and command (storage_view).
        storage = button_icons.IconButton("storage", tr("Storage…"), tr("Storage"))
        storage.setToolTip(safe_tooltip(tr(
            "The selected start's storage: its HOME by kind, the logs and checkpoints of its project, its growth since "
            "the last check, and what can be freed - empty caches, compact or remove transcripts, pack - each with "
            "its saving and command ({command})", command="sandbox-ai gc --check --home NAME")))
        storage.clicked.connect(lambda _=False: self.open_storage())
        self.transfer_buttons["storage"] = storage
        self.copy_to_host_button, self.move_to_host_button = self.transfer_buttons["copy"], self.transfer_buttons["move"]
        # Show on the Board (user 2026-11-24): the Board with the selected session's project - its tab, its board, its
        # Agent part selected (the window: board_request; board_follow.show). A button here and the first entry of
        # the right-click menu.
        self.board_request = None
        # A folder of this machine on the Files page (the window sets it): the log viewer's Open in the file manager.
        self.folder_request = None
        self.folders_known, self.folders_flight = {}, set()  # (folders_group: {key: (when, folders, error)})
        self.folders_scan = backend.FoldersScan()  # (one scan of this machine's start folders for every start asked)
        self.folders_listed = None  # (the starts of the last look: when they change the scan is forgotten)
        self.folders_waiting = {}  # (folders_group: {key: [fill]} of the menus open while their folders are read)
        self.board_button = button_icons.IconButton("board", tr("Show on the Board"))
        self.board_button.setToolTip(tr("Show the Board with this session's project: its tab, its board, its Agent "
                                        "part selected"))
        self.board_button.clicked.connect(lambda _=False: self.show_on_board())
        # Operator mode (user 2026-11-24): a window of its own for the selected sandbox alone (operator_window.py);
        # the window sets operator_request.
        self.operator_request = None
        self.notes_request = None  # (the window's: notes.open_notes - Look inside › Notes…)
        self.project_file_request = None  # (the window's: open_project_editor - Look inside › Edit project file…)
        self.operator_button = button_icons.IconButton("operator", tr("Operator mode"))
        self.operator_button.setToolTip(tr("Open a window for this sandbox alone: its agents, shell, browser, files, "
                                           "network, questions and kill switch in panes you arrange"))
        self.operator_button.clicked.connect(lambda _=False: self.open_operator())
        self.session_row.layout().addWidget(flow(self.session_label, *self.session_buttons.values(),
                                                 self.resume_with_button, self.restart_button, self.stop_button,
                                                 *self.transfer_buttons.values(),
                                                 self.board_button, self.operator_button))
        # What a running sandbox may reach (sandbox-ai net), its devices and limits (until it ends).
        self.run_buttons, self.run_named = [], {}
        self.agents = agents_live_view.Agents(self)  # Agents ▸: more agents while it runs
        for key, text, tip, slot in (
                ("allow", tr("Allow…"), tr("Allow more destinations until the sandbox ends (sandbox-ai net allow)"),
                 lambda: self.network("allow")),
                ("revoke", tr("Revoke…"), tr("Take back what was allowed during the run (sandbox-ai net revoke): a "
                                             "window with everything the selected sandbox may reach now, to revoke "
                                             "the selection or all of it, keep it for later starts and more"),
                 self.show_allowances),
                ("allowed", tr("What it may reach…"), tr("What the selected sandbox may reach and why: what its start "
                                                          "opened, each with its source, and what was allowed during "
                                                          "the run (sandbox-ai net show)"),
                 self.show_allowed),
                ("log", tr("Connection log"), tr("The connection proxy's log of its project"), self.log),
                ("test-actions", tr("Security test allowances…"),
                 tr("Lift the URL guard's protections for the selected running sandbox, now and without a restart: URLs "
                    "in requests (SSRF), proxy requests, relay services, callback services - all, per kind, for this run "
                    "or for chosen hosts; a Pentest preset in one click (sandbox-ai approvals kinds)"),
                 self.show_test_actions),
                ("certificates", tr("Certificates and TLS…"),
                 tr("A server whose certificate the system does not trust, for the selected running sandbox, now and "
                    "without a restart: allow it for a host (a certificate of the session CA: no -k needed) or deny it "
                    "(the failure is mirrored), trust a CA file of yours for a host, pass a host's TLS unopened "
                    "(sandbox-ai approvals kinds, net allow --upstream-ca, net allow --no-inspect)"),
                 self.show_certificates),
                ("add-device", tr("Add device…"), tr("Hand a host device to the selected sandbox until it ends"),
                 self.add_device),
                ("allowances", tr("Network allowances…"), tr("A window with everything the selected sandbox may reach "
                                                              "now - names, addresses, ports, networks, DNS - each "
                                                              "with its source and how long it holds: revoke the "
                                                              "selection or all of it, keep it for later starts, "
                                                              "untaint, copy (sandbox-ai net show, net revoke)"),
                 self.show_allowances),
                ("remove-device", tr("Remove device"), tr("Take back a device added during the run"), self.remove_device),
                ("add-workspace", tr("Add workspace…"), tr("Mount a folder or a file of its host into the selected "
                                                          "sandbox until it ends (sandbox-ai workspace add)"),
                 self.add_workspace),
                ("remove-workspace", tr("Remove workspace…"), tr("Take back a workspace added during the run "
                                                                "(sandbox-ai workspace remove)"), self.remove_workspace),
                ("add-toolchain", tr("Add toolchain…"), tr("Mount a build toolchain of its host's store (Go, Rust, "
                                                           "a JDK, Node, Python ...) read-only into the selected "
                                                           "sandbox, its commands on the agent's PATH (sandbox-ai "
                                                           "toolchain attach)"), self.add_toolchain),
                ("remove-toolchain", tr("Remove toolchain…"), tr("Take a toolchain added during the run out again "
                                                                 "(sandbox-ai toolchain detach)"),
                 self.remove_toolchain),
                ("add-mcp", tr("Add MCP server…"), tr("Give the selected kept start an MCP server or a helper agent "
                                                      "now, without a restart, and at its later starts (sandbox-ai "
                                                      "mcp attach --live)"), self.add_mcp),
                ("remove-mcp", tr("Remove MCP server…"), tr("Take an MCP server from the selected start now and from "
                                                            "its later starts (sandbox-ai mcp detach --live)"),
                 self.remove_mcp),
                ("add-service", tr("Add a service…"), tr("Start a service (--service) beside the selected running "
                                                         "session now: one of its own options, or one you name "
                                                         "(sandbox-ai service add)"), self.add_service),
                ("remove-service", tr("Remove a service…"), tr("End a service of the selected session: one added while it runs "
                                                               "at once, one of its start with a restart (sandbox-ai "
                                                               "service remove)"), self.remove_service),
                ("add-kits", tr("Add skills/plugins…"), tr("Give the selected running start a kit, a skill, a command, "
                                                           "a subagent or a plugin now, read-only (sandbox-ai kits "
                                                           "attach, plugins attach)"), self.add_kits),
                ("remove-kits", tr("Remove skills/plugins…"), tr("Take what Add skills/plugins… gave the selected start "
                                                                 "out again (sandbox-ai kits detach, plugins detach)"),
                 self.remove_kits),
                ("limits", tr("Limits…"), tr("Change memory, CPUs and processes of the selected sandbox"), self.limits),
                ("rules", tr("Reload rules"), tr("The selected sandbox reads its HTTP rules anew: your rules.json, its "
                                                 "ruleset files and its project's rules as they are now; the "
                                                 "administrator's and the security mode's stay (sandbox-ai rules "
                                                 "reload)"), self.reload_rules),
                ("browser", tr("Browser"), tr("Show the selected sandbox's own browser (--browser) as a tab in "
                                              "Terminals, beside its terminal: its display, your mouse and keyboard; "
                                              "it takes the sandbox's exit. A running session without one: start "
                                              "it now"),
                 self.open_browser),
                ("restart-with", tr("Restart with…"), tr("What only a restart gives the selected running session - a "
                                                          "display, sound, a GPU, a VPN or Tor, Cairn, ARTEX, a larger "
                                                          "/tmp, nested containers, an identity, publish logins: asked "
                                                          "once, with why (sandbox-ai resume NAME --restart OPTION); its "
                                                          "state is kept, the agent continues"),
                 self.restart_with),
                *[(key, tr(text), tr(tip), lambda method=method: getattr(self.agents, method)(self.current()))
                  for (key, text, tip), method in zip(agents_live_view.ACTIONS, (
                      "add_agent", "make_team", "add_member", "remove_member", "swap_agent"))]):
            button = button_icons.IconButton(key, text)
            button.setToolTip(safe_tooltip(tip))
            button.clicked.connect(lambda _=False, s=slot: s())
            self.run_buttons.append(button)
            self.run_named[key] = button
        self.toolchain_button = self.run_named["add-toolchain"]  # (the tours and the Help point at it: tours.py)
        # The secrets and Git logins of the selected start's host: the Credentials page with that host chosen (its
        # Give to a running sandbox… gives one to this start there).
        self.credentials_button = button_icons.IconButton("credentials", tr("Secrets and logins…"),
                                                          tr("Secrets and logins"))
        self.credentials_button.clicked.connect(lambda _=False: self.credentials_of())
        self.run_row.layout().addWidget(flow(self.run_label, *self.run_buttons, self.credentials_button,
                                             self.stop_all_button))  # (it wraps)
        # The two rows' labels as wide as each other: their icons start on one line.
        wide = max(self.session_label.sizeHint().width(), self.run_label.sizeHint().width())
        for label in (self.session_label, self.run_label):
            label.setMinimumWidth(wide)
        # What was given to the selected start during the run (below the tree, under its detail line).
        self.devices_label = plain_label(role="secondary")
        layout.addWidget(self.devices_label)
        self.workspaces_label = plain_label(role="secondary")
        layout.addWidget(self.workspaces_label)
        self.devices_label.hide()  # (only while something was added: show_added)
        self.workspaces_label.hide()
        # The session bridges between running sessions of this machine (sandbox-ai bridge): listed below, marked on
        # both sessions' rows (State), made, shown, revoked and resumed in the background.
        from .bridges_view import BridgesBox
        self.bridges_box = BridgesBox(sai, self.bridge_sessions, self.bridge_selected,
                                      remote_of=self.bridge_remote_sessions,
                                      hosts_of=lambda: list(getattr(self, "remote_names", None) or []),
                                      loaded_of=lambda: bool(getattr(self, "loaded", True)),
                                      seen_of=lambda host: getattr(self, "remote_seen", {}).get(host))
        self.bridges_box.changed.connect(lambda: self.show_instances())
        supported = getattr(sai, "bridge_supported", None)
        layout.addWidget(self.bridges_box)  # (before it is shown: a widget shown without a parent is a window of its own)
        self.bridges_box.setVisible(bool(callable(supported) and supported()))
        # The SSH sessions of the running sandboxes that have an SSH proxy (a key of mode proxy): watched live, typed into,
        # ended and replayed in terminal tabs (sandbox-ai ssh-keys sessions|watch|inject|kill|replay); shown while one runs.
        from .ssh_sessions_view import SshSessionsBox
        self.ssh_box = SshSessionsBox(sai, lambda argv, title: self.terminal(argv, title, embedded=True),
                                      hosts=lambda: sorted(name for name, found in self.remote.items()
                                                           if any(i.state in ("running", "paused") for i in found)))
        layout.addWidget(self.ssh_box)
        self.ssh_box.setVisible(False)  # (before it is shown: a widget shown without a parent is a window of its own)
        # The scheduled runs of this machine or a host (sandbox-ai schedule): an agent started on a timetable or a
        # trigger, with a report of each run; listed, added, run, paused and removed in the background.
        from .schedules_view import SchedulesBox
        self.schedules_box = SchedulesBox(sai)
        self.schedules_box.setTitle("")  # (the tab says it; no frame in the tab's frame)
        self.schedules_box.setFlat(True)
        self.schedules_box.setStyleSheet("QGroupBox { border: none; margin-top: 0px; padding-top: 0px; }")
        self.schedules_box.layout().setContentsMargins(0, 0, 0, 0)
        QVBoxLayout(self.schedules_tab).addWidget(self.schedules_box)
        self.tabs.addTab(self.sessions_tab, tr("Sessions").replace("&", "&&"))  # (no mnemonic)
        self.tabs.addTab(self.schedules_tab, tr("Schedules"))
        outer.addWidget(self.tabs)
        # A right click on a start: every command of the buttons around the list, as they are enabled for the
        # selected start(s) - the same rules, a disabled one with its reason.
        widgets.list_menu(self.table, self.table_menu_entries)
        # This account's starts every sandboxes_interval while the page is shown; hidden, every HIDDEN_EVERY-th time
        # (the window's tabs and counts follow them); with the window in the tray or minimised, not at all (read again
        # when it is shown).
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(backend.setting("sandboxes_interval"))
        self.ticks = 0
        # The other hosts' starts (sandbox-ai hosts), over SSH: read now and then in the background, never on the
        # GUI thread, each host apart (a slow one holds up no other); a host that does not answer is said in the
        # summary and keeps its last rows, greyed out with when it was seen last, their buttons off.
        # One read per host at a time (as the web interface's FanOut): every look asks each host that has no read
        # open; a host that hangs (it takes its whole timeout) delays no other and is not asked again on top.
        # remote_flight: {host: token of its read running}; remote_again: hosts to read once more when their read is
        # done (after an action there); ended_flight: the same for "Ended" (sandbox-ai list --all there, apart).
        self.remote, self.remote_problems, self.remote_flight, self.remote_again = {}, {}, {}, set()
        self.remote_fixes = {}  # {host: what fixes why it does not answer} (host_problem_fix; none: not in it)
        self.too_old_noted = {}  # {host: words unanswered() noted as its too old sandbox-ai's} (forget_unanswered)
        self.remote_seen, self.hosts_problem, self.remote_names = {}, None, []
        self.hosts_reading, self.hosts_again, self.ended_flight, self.flights = False, False, {}, 0
        self.hosts_polled = False
        self.remote_timer = QTimer(self)
        self.remote_timer.timeout.connect(self.remote_tick)
        self.remote_timer.start(REMOTE_SECONDS * 1000)
        self.remote_failures, self.remote_next = {}, {}  # a host that does not answer is asked less often (backoff)
        # The first look too runs in the background: what runs here may ask Podman (a run whose launcher is gone, a
        # stopped Podman session), which can take its whole timeout - the window shows at once, "Reading…" until then.
        self.show_instances()
        self.refresh_soon()
        QTimer.singleShot(0, self.refresh_remote)

    # -- reading --

    def window_shown(self):
        """False while the window is in the tray or minimised (its polls pause; the page alone: always True)."""
        window = self.window()
        return window is self or (window.isVisible() and not window.isMinimized())

    def remote_tick(self):
        """The hosts' starts, every REMOTE_SECONDS (shown: REMOTE_SHOWN_SECONDS). With the window in the tray or
        minimised only those of the hosts where nothing ran at the last look: they are not asked for questions
        (ApprovalsPage.set_fleet) until a start shows up here."""
        if self.window_shown():
            self.refresh_remote(polled=True)
            return
        now = time.monotonic()
        for name in self.remote_names:
            if self.fleet_entry(name)["active"] == 0 and name not in self.remote_flight and \
                    now >= self.remote_next.get(name, 0):
                self.read_host(name)

    def tick(self):
        self.ticks += 1
        if self.window_shown() and (self.isVisible() or self.ticks % HIDDEN_EVERY == 0):
            self.refresh_soon()

    def stopped_meanwhile(self):
        """A call found a start stopped meanwhile (widgets.on_stopped_meanwhile): the list is read again."""
        self.refresh_soon(again=True)

    def refresh_soon(self, again=False):
        """Read in a thread, one read at a time (the timer's way, the first look too): sandbox-ai's registry read also
        prunes what ended (it removes files), may ask Podman, and a disk that hangs must not hang the window. AGAIN
        (after an action, the Refresh button): when a read runs already, one more once it is done - what the action
        changed is shown."""
        self.fresh = self.fresh or again  # after an action: Podman asked afresh, not the listing kept a while
        if again:
            self.folders_scan.forget()  # (an action may add a workspace, pack a HOME: the folders are scanned anew)
            for known in getattr(self, "components", {}).values():
                known["when"] = 0  # (what runs for each start: read anew too)
        if self.reading is not None:
            self.read_again = self.read_again or again
            return
        self.read_again = False
        self.reading = background(self.read_instances, timeout=60, done=self.read_done)

    def read_instances(self):
        """In the reading thread: (instances, problems), and once whether `sandbox-ai net stop` exists."""
        if self.fresh:
            self.fresh = False
            forget = getattr(self.sai, "forget_pods", None)
            if callable(forget):
                forget()
        if self.stoppable is None:
            self.read_net_commands()
        return self.sai.instances()

    def read_net_commands(self):
        """Once: whether this sandbox-ai has `sandbox-ai net stop` and the kill switch (`net cut`)."""
        try:
            commands = self.sai.net_commands()
        except Exception as _exc:  # noqa: BLE001
            applog.swallowed("ui", "SandboxesPage.read_net_commands failed (went on without it)", _exc)
            commands = set()
        self.stoppable, self.cuttable = "stop" in commands, "cut" in commands

    def read_done(self, result, error):
        self.reading = None
        self.apply(result, error)
        if self.read_again:
            self.refresh_soon()

    def showEvent(self, event):  # noqa: N802
        """Shown: the hosts are looked at every REMOTE_SHOWN_SECONDS (hidden: every REMOTE_SECONDS)."""
        super().showEvent(event)
        self.refresh_soon()  # hidden, it was read less often
        if self.remote_timer.interval() != late("REMOTE_SHOWN_SECONDS") * 1000:
            self.remote_timer.start(late("REMOTE_SHOWN_SECONDS") * 1000)
            self.refresh_remote()

    def hideEvent(self, event):  # noqa: N802
        super().hideEvent(event)
        self.remote_timer.start(REMOTE_SECONDS * 1000)

    @property
    def remote_reading(self):
        """The hosts whose read runs ("" for the list of hosts), or None when no read runs."""
        reading = set(self.remote_flight) | ({""} if self.hosts_reading else set())
        return reading or None

    def refresh_remote(self, hosts=None, polled=False):
        """Read the other hosts' starts in the background: the list of hosts, then every host that has no read open,
        each in its own thread with its own timeout; each host's rows are shown as soon as it answered. HOSTS (after
        an action there): those hosts now, or once more when their read is done - what the action changed is shown,
        not only what was read before it. A list of hosts that cannot be read: the hosts known are read again."""
        if hosts is not None:
            for name in hosts:
                if name == LOCAL:
                    continue
                if name in self.remote_flight:
                    self.remote_again.add(name)
                else:
                    self.read_host(name)
            return
        if self.hosts_reading:
            self.hosts_again = True
            return
        self.hosts_reading, self.hosts_polled = True, polled  # POLLED (the timer): hosts that did not answer wait
        # Reads, not work: no owner, so they neither grey out the buttons (busy()) nor hold up closing the window.
        background(self.sai.remote_hosts, timeout=30,
                   done=lambda hosts_, error: alive(self) and self.hosts_listed(hosts_, error))

    def hosts_listed(self, hosts, error):
        self.hosts_reading = False
        if error is None:
            hosts, self.hosts_problem = list(hosts or []), None
            for gone in set(self.remote) | set(self.remote_seen) | set(self.remote_problems) | set(self.ended) | \
                    set(self.remote_flight):
                if gone not in hosts and gone != LOCAL:
                    self.drop_host(gone)
            self.remote_names = list(hosts)
            self.fill_host_filter()
        else:
            self.hosts_problem = printable_text(error)[:200]
            hosts = list(self.remote_names)
        now = time.monotonic()
        for name in hosts:
            # One that still answers the last look is not asked on top; one that did not answer waits (remote_next).
            if name not in self.remote_flight and (not self.hosts_polled or now >= self.remote_next.get(name, 0)):
                self.read_host(name)
        self.merge_remote()
        if self.hosts_again:
            self.hosts_again = False
            self.refresh_remote()

    def read_host(self, name, wait=False):
        """[Instance] of host NAME in a thread; with "Ended" its starts that ended too, in a read of their own (each
        with its own time: both are sandbox-ai list there, one may take as long as the other)."""
        self.flights += 1
        token = self.remote_flight[name] = self.flights
        # A host that knows `list --json --watch` is read by the long poll (WAIT: after a read that gave a stamp, it
        # waits there for a change, at most WATCH_SECONDS): ~2 SSH commands a minute when nothing changes, the change
        # shown within a second; one that does not is read as before, by the timer.
        extra = backend.WATCH_SECONDS + backend.REMOTE_QUESTION_WAIT if wait else 0
        if "watch" in inspect.signature(self.sai.host_instances).parameters:  # (a stand-in without the long poll:
            args = (name, REMOTE_WAIT + extra, True, wait)  # the plain read)
        else:
            args = (name, REMOTE_WAIT)
        background(self.sai.host_instances, *args, timeout=REMOTE_WAIT + 15 + extra,
                   done=lambda result, error, n=name, t=token: alive(self) and self.host_read(n, result, error, t))
        if self.show_ended.isChecked() and not wait:
            self.read_ended(name)

    def read_ended(self, name):
        if name in self.ended_flight:
            return
        self.flights += 1
        token = self.ended_flight[name] = self.flights
        background(self.sai.ended_starts, name, timeout=REMOTE_WAIT + 15,
                   done=lambda found, error, n=name, t=token: alive(self) and self.host_ended(n, found, error, t))

    def host_read(self, name, result, error, token=None):
        if self.remote_flight.get(name) != token:
            return  # removed (Hosts › Remove) or dropped from the list meanwhile: its late answer counts no more
        del self.remote_flight[name]
        if name in self.remote_names:
            if error is None:
                self.remote[name] = list(result)
                log_instance_changes(self, name, self.remote[name])
                applog.changed(("host answers", name), "INFO", "hosts", f"{printable(name)} answers (its sandboxes "
                               "are listed)", quiet=None)
                self.remote_seen[name] = time.time()
                self.remote_problems.pop(name, None)
                self.remote_fixes.pop(name, None)
                self.forget_unanswered(name)
                self.remote_failures.pop(name, None)
                self.remote_next.pop(name, None)
            else:
                self.remote_problems[name] = printable_text(error)[:300]
                self.remote_fixes.pop(name, None)
                fix = self.host_problem_fix(name, error)
                if fix is not None:
                    self.remote_fixes[name] = fix
                if fix is None or fix[0] != "too-old":
                    self.forget_unanswered(name)
                applog.changed(("host answers", name), "WARNING", "hosts", f"{printable(name)} does not answer "
                               f"(its sandboxes are not listed): {applog.error_text(error)}", quiet="DEBUG")
                # Not asked again by the timer before REMOTE_SHOWN_SECONDS * 2^failures (at most REMOTE_BACKOFF): a
                # host that does not answer costs a Python process and an ssh that waits for its timeout each time.
                failures = self.remote_failures[name] = self.remote_failures.get(name, 0) + 1
                self.remote_next[name] = time.monotonic() + min(REMOTE_BACKOFF, late("REMOTE_SHOWN_SECONDS") * 2 ** failures)
        if name in self.remote_again:  # asked again meanwhile (an action there): a fresh read
            self.remote_again.discard(name)
            self.read_host(name)
        elif error is None and self.list_watching(name):
            self.read_host(name, wait=True)  # (the long poll: the next read waits there for a change)
            if self.show_ended.isChecked() and self.sai_list_changed(name):
                self.read_ended(name)
        self.merge_remote()

    def sai_list_changed(self, name):
        changed = getattr(self.sai, "list_changed", None)
        return True if changed is None else bool(changed(name))

    def list_watching(self, name):
        """HOST is read by the long poll: its last read was a `list --json --watch` that gave a stamp, the window is
        shown (in the tray or minimised the timer reads only what is quiet) and the host is still known."""
        watching = getattr(self.sai, "list_watching", None)
        return bool(watching and watching(name) is True and self.window_shown() and name in self.remote_names)

    def host_ended(self, name, found, error, token):
        if self.ended_flight.get(name) != token:
            return
        del self.ended_flight[name]
        if name in self.remote_names and error is None and self.show_ended.isChecked():
            self.ended[name] = list(found or [])
            self.show_instances()

    def merge_remote(self):
        self.instances = {**{k: i for k, i in self.instances.items() if i.host == LOCAL},
                          **{i.key: i for found in self.remote.values() for i in found}}
        self.show_instances()
        self.fleet_changed.emit(self.fleet())
        self.browser_waited()  # (a browser asked for while it came up: opened once it is there)

    def fleet(self):
        """{host: {"running": starts running or paused, "seen": time.time() of the last answer or None, "problem":
        why it did not answer or None}} of this machine and every host (what the Hosts page lists)."""
        found = {LOCAL: {"running": sum(1 for i in self.instances.values() if i.host == LOCAL
                                        and i.state in ("running", "paused")),
                         "active": sum(1 for i in self.instances.values() if i.host == LOCAL
                                       and i.state in ACTIVE_STATES), "seen": time.time(), "problem": None}}
        for name in self.remote_names:
            found[name] = self.fleet_entry(name)
        return found

    def remote_running(self):
        """{host: [(name, {"agent", "workspace"})]} of the starts that run on the other hosts as last read (not of a
        host that did not answer): what the Approvals page's Blocked and Allowed now may show, read there."""
        found = {}
        for instance in self.instances.values():
            host = getattr(instance, "host", LOCAL)
            if host == LOCAL or instance.state != "running" or instance.kind not in ("run", "session") or \
                    host in self.remote_problems or not backend.valid_run(instance.name):
                continue
            found.setdefault(host, []).append((instance.name, {"agent": instance.agent, "workspace": instance.project}))
        return found

    def fleet_entry(self, name):
        """fleet() of host NAME; "active": its starts running, paused or starting at its last look (None: not known -
        not read yet, or its last look got no answer)."""
        seen = name in self.remote_seen
        return {"running": sum(1 for i in self.remote.get(name, []) if i.state in ("running", "paused"))
                if seen else None,
                "active": sum(1 for i in self.remote.get(name, []) if i.state in ACTIVE_STATES)
                if seen and name not in self.remote_problems else None,
                "seen": self.remote_seen.get(name), "problem": self.remote_problems.get(name)}

    def drop_host(self, name):
        """Everything of host NAME goes, its reads running too (their answers, when they come, are ignored)."""
        for store in (self.remote, self.remote_seen, self.remote_problems, self.ended, self.remote_flight,
                      self.ended_flight, self.remote_failures, self.remote_next):
            store.pop(name, None)
        self.remote_again.discard(name)

    def forget_host(self, name):
        """Host NAME was removed from the list (the Hosts page): its rows go at once, not at the next look."""
        self.drop_host(name)
        self.remote_names = [n for n in self.remote_names if n != name]
        self.fill_host_filter()
        self.merge_remote()

    def show_sessions(self):
        """The tab of the starts (the tree and its actions) in front."""
        self.tabs.setCurrentWidget(self.sessions_tab)

    def show_schedules(self):
        """The tab of the scheduled runs in front."""
        self.tabs.setCurrentWidget(self.schedules_tab)

    def show_host(self, host):
        """List only HOST's starts (Hosts › Show starts)."""
        self.show_sessions()
        index = self.host_filter.findData(host)
        if index < 0 and host not in (None, LOCAL):
            self.remote_names.append(host)
            self.fill_host_filter()
            index = self.host_filter.findData(host)
        self.host_filter.setCurrentIndex(max(0, index))
        self.only_project.setChecked(False)
        self.show_instances()

    def set_asking(self, asking):
        """ASKING: {(host, run)} of the starts with an open question; they are marked in the State column."""
        asking = set(asking)
        if asking != self.asking:
            self.asking = asking
            self.show_instances()

    def is_asking(self, instance):
        if instance.host == LOCAL:
            return bool(instance.run) and (LOCAL, instance.run) in self.asking
        record = instance.record or {}
        return any((instance.host, run) in self.asking for run in (record.get("run"), record.get("id"), instance.name)
                   if isinstance(run, str) and run)

    def stale(self, instance):
        """Seconds since INSTANCE's host answered last when it does not answer now, else None."""
        if instance.host == LOCAL or instance.host not in self.remote_problems:
            return None
        seen = self.remote_seen.get(instance.host)
        return int(time.time() - seen) if seen else 0

    @staticmethod
    def host_problem_fix(host, error):
        """What fixes from here why HOST does not answer (ERROR: its read's failure, whole): ("too-old", from_here)
        - its sandbox-ai's update -, ("ssh", problem) - a changed host key, a refused key, no sandbox-ai there, a
        host that is not reached (tested again, its Hosts page: ssh_offer.reach) -, or None."""
        from . import ssh_offer
        said = str(error)
        old = backend.too_old_said(said)
        if isinstance(error, getattr(backend, "HostTooOld", ())) or old is not None and old[0] in (None, host):
            return "too-old", bool(old[1]) if old else False
        ssh = ssh_offer.problem_of(said, ran_on=host)
        return ("ssh", ssh[1]) if ssh is not None and ssh[0] == host else None

    def unanswered(self, host, text):
        """TEXT - words of this page that say HOST does not answer (a button's reason, the summary's part) - noted
        with what fixes that from here (remote_fixes), so that whatever shows it offers the fix by itself: a button
        greyed with it stays enabled and asks it on a click, its menu entry too (widgets.set_enabled), the summary
        has the fix's button beside it (widgets.ElidedLabel). Audit r3 A3: "{host} does not answer" had nothing to
        press; the fix was on the Hosts page. Returns TEXT."""
        fix = getattr(self, "remote_fixes", {}).get(host)
        if fix is not None and fix[0] == "too-old":
            backend.too_old(text, host, fix[1])
            getattr(self, "too_old_noted", {}).setdefault(host, set()).add(text)
        elif fix is not None:
            backend.ssh_noted(text, host, fix[1])
        return text

    def forget_unanswered(self, host):
        """HOST answers now, or fails for another reason: the words unanswered() noted as its too old sandbox-ai's
        ("{host}: no answer") no longer offer the update - another page's "h1: no answer (the secrets are locked)"
        offers Unlock."""
        noted = getattr(self, "too_old_noted", {}).pop(host, None)
        if noted:
            backend.forget_too_old(host, noted)

    def host_fix_entry(self, host):
        """The menu entry (context_menu's tuple) that fixes why HOST does not answer, then reads it again; None
        when nothing here fixes it."""
        from . import ssh_offer, update_offer
        fix = getattr(self, "remote_fixes", {}).get(host)
        if fix is None:
            return None
        again = lambda: self.refresh_remote([host])  # noqa: E731
        if fix[0] == "too-old":
            return (update_offer.label(host), True, None,
                    lambda: update_offer.run(self, self.sai, host, again, fix[1]))
        return ssh_offer.fix_label(host, fix[1]), True, None, ssh_offer.host_fix(self, host, fix[1], again)

    def refresh(self):
        """The page's read again (widgets.page_read: what a fix done from one of its lines or buttons runs)."""
        self.refresh_soon(again=True)
        self.refresh_remote(list(getattr(self, "remote_problems", {})))

    # -- the starts that ended --

    def ended_toggled(self):
        shown = self.show_ended.isChecked()
        self.table.setColumnHidden(ENDED_COLUMN, not shown)
        if not shown and self.table.header().sortIndicatorSection() == ENDED_COLUMN:
            self.table.header().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)  # not sorted by what nobody sees
        if shown:
            fit_columns(self.table)
        self.load_ended()
        if self.show_ended.isChecked():
            for name in self.remote_names:  # each host's own read, whether a read of its starts runs or not
                self.read_ended(name)
        self.show_instances()

    def load_ended(self):
        """This machine's starts that ended (`sandbox-ai list --all --json`), in the background."""
        self.ended_token += 1
        token = self.ended_token
        if not self.show_ended.isChecked():
            self.ended = {}
            return
        background(self.sai.ended_starts, LOCAL, timeout=60,
                   done=lambda found, error: alive(self) and self.ended_loaded(token, found, error))

    def ended_loaded(self, token, found, error):
        if token != self.ended_token:
            return
        self.ended[LOCAL] = list(found or []) if error is None else []
        self.show_instances()

    def fill_host_filter(self):
        """All hosts, this machine, and each host of `sandbox-ai hosts`; the choice stays while its host does. Filled
        again only when the hosts changed (an open list must not close under the mouse at every look)."""
        if self.host_filter.count() == len(self.remote_names) + 2 and \
                [self.host_filter.itemData(i) for i in range(2, self.host_filter.count())] == list(self.remote_names):
            self.host_filter.setVisible(bool(self.remote_names))
            return
        chosen = self.host_filter.currentData()
        self.host_filter.blockSignals(True)
        self.host_filter.clear()
        self.host_filter.addItem(tr("All hosts"), None)
        self.host_filter.addItem(tr("This machine"), LOCAL)
        for name in self.remote_names:
            self.host_filter.addItem(printable(name), name)
        index = self.host_filter.findData(chosen)
        self.host_filter.setCurrentIndex(index if index >= 0 else 0)
        self.host_filter.blockSignals(False)
        self.host_filter.setVisible(bool(self.remote_names))

    def apply(self, result, error):
        self.loaded = True
        self.read_failed = error is not None  # (an operator window then never takes a start missing for ended)
        if self.stoppable is None:
            self.read_net_commands()
        if error is not None:
            found, self.problems = [], [str(error)]
        else:
            found, self.problems = result
            log_instance_changes(self, LOCAL, found)
        applog.changed(("sandboxes", "problems"), "WARNING" if error is not None else "INFO", "sandboxes",
                       ("this machine's sandboxes could not be read: " if error is not None else
                        "reading this machine's sandboxes: ") + applog.redact("; ".join(map(str, self.problems)))[:600]
                       if self.problems else "this machine's sandboxes are read", quiet=None)
        local = {instance.key: instance for instance in found}
        listed = frozenset((key, instance.state) for key, instance in local.items())
        if listed != self.folders_listed:  # (a start came, went or changed its state: its folders may have)
            self.folders_listed = listed
            self.folders_scan.forget()
        self.instances = {**local, **{i.key: i for found_ in getattr(self, "remote", {}).values() for i in found_}}
        self.show_instances()
        if self.bridges_box.isVisibleTo(self):  # the bridges after each look (their marks follow when they change)
            self.bridges_box.refresh()
        self.bridges_box.update_buttons()  # (New bridge… follows the sessions that run)
        self.refresh_ssh()  # the SSH sessions of a run with an SSH proxy
        self.updated.emit(local)  # the other pages act on this account's own
        self.fleet_changed.emit(self.fleet())
        self.browser_waited()  # (a browser asked for while it came up: opened once it is there)

    def refresh_ssh(self):
        """The SSH sessions box after each look: read in the background, shown while a running sandbox has an SSH proxy -
        only while the page is shown (the box is seen nowhere else; the look that follows the page being shown reads
        it). Hidden, each look (every 4th tick) read the SSH sessions of this machine's runs and asked every host with
        running starts over SSH (`sandbox-ai ssh-keys sessions --json`) for nothing (performance round 0.2.91)."""
        if not self.isVisible():
            return
        self.ssh_box.refresh()

    def set_project(self, path):
        self.project = path
        self.show_instances()

    def attach_state(self, state):
        """The row selected last is selected again once it is there (kept for the next start)."""
        self.state = state
        self.wanted = state.get("sandboxes-selected", "")
        self.load_groups(state)
        self.show_instances()

    def mine(self, instance):
        return same_folder(instance.project, self.project)

    def listed(self):
        """{key: Instance} the table may show: what runs, is paused, starts or needs a look (orphaned, damaged), and
        with "Ended" also what ended: the kept sessions that are stopped and the starts that ended (those that a host
        lists already as kept are not listed twice)."""
        if not self.show_ended.isChecked():
            # A start that stops while it is selected stays listed (and selected) until another row is selected: it
            # does not vanish under the mouse, its Resume and Delete stay at hand.
            held = self.selected_keys()
            return {key: i for key, i in self.instances.items() if i.state not in ENDED_STATES or key in held}
        found = dict(self.instances)
        names = {(i.host, i.name) for i in self.instances.values()} | \
            {(i.host, getattr(i, "ident", i.name)) for i in self.instances.values()}
        for host, ended in self.ended.items():
            if host == LOCAL or host in self.remote_names:
                found.update({i.key: i for i in ended if (i.host, i.name) not in names
                              and (i.host, getattr(i, "ident", i.name)) not in names})
        return found

    def selected_keys(self):
        """The keys of the starts whose rows are selected now."""
        return {item.data(0, KEY_ROLE) for item in self.table.selectedItems() if item.data(0, KIND_ROLE) == "start"}

    def start_row(self, i, belongs=None):
        """{cells, color, tip, sort} of the row of the start I. BELONGS: (the start it is shown below, how:
        start_tree.owners), "orphan" (an MCP server that belongs to no start), or None (a start of its own)."""
        memory = backend.memory_share(i) if i.state in ("running", "paused") else None
        state = canary_pause.title(i, tr(STATE_TITLES.get(i.state, i.state))) if i.state else ""
        terminal = terminal_of(i)
        if terminal == "starting":  # running, its terminal not there yet: its start goes on (and where it is)
            step = str((i.record or {}).get("terminal_step") or "")
            state = tr("starting") + (f": {printable(step)[:60]}" if step else "")
        elif terminal == "missing":
            state = tr("no terminal (see log)")
        elif terminal == "ended":  # its tmux session is gone (the agent and its shell window), its sandbox not
            state = tr("no agent: its tmux session ended (see log)")
        ended_by = (i.record or {}).get("ended_by") if i.state == "stopped" else None
        if ended_by in ENDED_BY:  # why it ended, in a few words (its tooltip: the evidence and sandbox-ai why)
            state = tr("{state}: {why}", state=state or "?", why=tr(ENDED_BY[ended_by]))
        orphaned = why_view.orphan_words(i.record) if i.state == "orphaned" else None
        if orphaned:  # why it runs without its supervisor (its tooltip: the evidence, when, what to do)
            state = tr("{state}: {why}", state=state or "?", why=orphaned)
        ended = self.ended_time(i)
        stale, asking = self.stale(i), self.is_asking(i)
        if stale is not None:  # its host did not answer: what was seen then, not what is now
            state = tr("{state}, last seen {ago}", state=state or "?", ago=ago(stale)) \
                if i.host in self.remote_seen else tr("{state}, not seen", state=state or "?")
        elif asking:
            state = tr("{state}, asking", state=state or "?")
        allows_all = AC.allows_all(i.record) and i.state in ("running", "paused")  # --ask allow: nobody is asked
        if allows_all:
            state = f"{state}, {AC.WARN} {tr(AC.BADGE)}"
        # The decisions per kind it was started with (--decide): what passes or is refused without a question.
        from .approvals_sections import decide_words
        decided = decide_words((i.record or {}).get("decide")) if i.state in ("running", "paused") else ""
        if decided:
            state = tr("{state}, decided at its start: {what}", state=state or "?", what=decided)
        # Its security mode was changed while it runs (sandbox-ai mode): said, with what it started as.
        mode_now, mode_started, mode_pending = backend.mode_of_record(i.record) \
            if i.state in ("running", "paused") else (None, None, [])
        if mode_now and mode_started and mode_now != mode_started:
            state = tr("{state}, mode {mode}", state=state or "?", mode=mode_now)
        # Pentest Mode (sandbox-ai pentest): every restriction lifted - the row's mark
        pentest = (i.record or {}).get("pentest") is True and i.state in ("running", "paused")
        if pentest:
            state = f"{state}, {AC.WARN} {tr('Pentest Mode')}"
        # The kill switch holds (sandbox-ai net cut): what is cut, at a glance.
        cut = backend.cut_name((i.record or {}).get("cut")) if i.state in ("running", "paused") else None
        if cut:  # several at once (a shared server): each said
            state = tr("{state}, {cut}", state=state or "?",
                       cut=" + ".join(tr(CUT_STATES[part]) for part in cut.split("+")))
        # A session bridge joins it to another running session (sandbox-ai bridge): said on both sessions' rows.
        bridges = getattr(self, "bridges_box", None)
        bridged = BR.marker(bridges.rows, i.run) if bridges is not None and getattr(i, "host", LOCAL) == LOCAL and \
            i.state in ("running", "paused") else ""
        if bridged:
            state = tr("{state}, {bridged}", state=state or "?", bridged=bridged)
        # An MCP server started for a start that has ended, which no start uses (sandbox-ai list: "leftover"): said.
        leftover = (i.record or {}).get("leftover") if i.kind == "mcp" and i.state == "running" else None
        leftover = leftover if isinstance(leftover, str) and leftover else None
        if leftover:
            state = tr("{state}, leftover: no start uses it", state=state or "?")
        newer = restart_question.newer_image(i)  # (sandbox-ai list: its image was built anew since it started - never restarted unasked)
        if newer:
            state = tr("{state}, newer image", state=state or "?")
        # It keeps working at a limit (sandbox-ai list: "load" - 80 % or more for most of the last 10 minutes)
        load = LM.load_of(i.record) if i.state in ("running", "paused") else []
        if load:
            state = tr("{state}, at limit: {what}", state=state or "?", what=LM.state_words(load))
        doing = row_work.doing(self, i)  # (a command acts on it now: said first - "stopping… (running)")
        if doing:
            state = tr("{doing} ({state})", doing=doing, state=state) if state else doing
        cells = [tr(KIND_TITLES.get(i.kind, i.kind)), printable(i.name), printable(i.project), printable(i.agent),
                 printable(i.backend), local_time(i.started), state,
                 "" if i.proxy is None else tr("on") if i.proxy else tr("off"),
                 tr("this machine") if getattr(i, "host", "local") == "local" else printable(i.host),
                 "" if memory is None else f"{memory[0]:.0f} %", storage_cell(i), local_time(ended or "")]
        color = {"running": "ok", "paused": "warn", "damaged": "bad", "starting": "warn", "orphaned": "bad"}.get(i.state)
        if terminal in ("starting", "missing", "ended"):
            color = "warn" if terminal == "starting" else "bad"
        if memory is not None and memory[0] >= 95:
            color = "bad"  # the watch is about to end a process in it
        elif memory is not None and memory[0] >= 85 and color != "bad":
            color = "warn"
        if (asking or allows_all or pentest) and color != "bad":
            color = "warn"
        if load and color != "bad":
            color = LM.level(load)
        if cut:
            color = "bad" if cut == "all" else "warn" if color != "bad" else color
        if doing and color != "bad":
            color = "warn"
        if stale is not None or i.state in ENDED_STATES and i.key.startswith("ended:"):
            color = "muted"
        tip = [tr("Current project")] if self.mine(i) else []
        if mode_now:
            from . import security_mode
            tip.append(tr("Security mode: {mode}", mode=security_mode.mode_text(i.record, long=True))
                       + (" " + tr("A restart still sets: {what}", what="; ".join(printable(p) for p in mode_pending))
                          if mode_pending else ""))
        if cut:
            tip.append(tr("Its network is cut by the kill switch ({mode}): {what}. Kill switch › Lift the cut gives it "
                          "back.", mode=cut, what="; ".join(tr(next(text for key, _, text in CUT_CHOICES if key == part))
                                                            for part in cut.split("+"))))
        if newer:
            color = "warn" if color != "bad" else color
            tip.append(tr("A newer image of it is there: Restart with it takes it (sandbox-ai resume NAME --restart; "
                          "its state is kept, the agent continues). Until then it runs on the one it started with."))
        if load:
            tip.append(LM.tip(load, i.name))
        if leftover:
            color = "warn" if color != "bad" else color
            tip.append(tr("A leftover: {why}. Stop it (sandbox-ai gc ends all of them): it serves nobody.",
                          why=printable(leftover)))
        if belongs == "orphan":
            tip.append(tr(ORPHANS_HELP))
        elif belongs is not None:
            tip.append(tr(BELONGS_HELP.get(belongs[1], BELONGS_HELP["uses"]), name=printable(belongs[0].name)))
        if allows_all:
            tip.append(tr(AC.ALLOW_HELP))
        if bridged:
            tip.append(BR.tooltip(bridges.rows, i.run))
        if terminal == "starting":
            tip.append(tr("It still starts: its terminal is not there yet (an image, MCP servers or a VPN coming "
                          "up). Attach waits for it."))
        elif terminal == "missing":
            tip.append(tr("It runs without its terminal: its start did not make one. The end of its supervisor.log:")
                       + "\n" + printable_text((i.record or {}).get("terminal_log") or tr("(empty)")))
        elif terminal == "ended":
            tip.append(tr(NO_AGENT) + "\n" + printable_text((i.record or {}).get("terminal_log") or tr("(empty)")))
        if asking:
            tip.append(tr("It waits for an answer on the Approvals page."))
        if i.state == "orphaned":  # the error notice's text: what ended its supervisor, when, what to do
            notice = why_view.orphan_notice(i.host, i.name, i.record)
            tip.append(f"{notice['title']}\n{notice['text']}".strip())
        if ended_by and (i.record or {}).get("ended_evidence"):
            tip.append(tr("Why it ended: {evidence}. More: Why…",
                          evidence=printable(str(i.record["ended_evidence"]))[:300], name=printable(i.name)))
        if stale is not None:
            tip.append(tr("{host} does not answer: {problem}", host=printable(i.host),
                          problem=printable(self.remote_problems.get(i.host, ""))[:200]))
        size = storage_of(i)
        if size is not None:
            tip.append(storage_tip(size))
        folder = self.folder_of(i)
        if folder:  # (a renamed session's folder is named for its id: shown nowhere else)
            tip.append(tr("Session folder: {path}", path=printable(folder)))
        # By the moment (a start's and an end's, not their texts: "01.12.2026" < "30.11.2026"), by the share ("9 %" >
        # "10 %") and the size by its bytes; no end (a start that runs) before every end.
        return {"cells": cells, "color": color, "tip": "\n".join(tip) or None,
                "sort": [None] * 5 + [backend.parse_time(i.started) or -1] + [None] * 3
                + [memory[0] if memory else -1.0, size["bytes"] if size else -1, backend.parse_time(ended) or -1]}

    def ended_time(self, i):
        """When the start I ended (as sandbox-ai writes it, UTC), or "": its own record's (list --all --json), else
        that of the same start in the list of the starts that ended (a stopped session of this machine is listed
        by backend.instances, whose record does not have it). Only a start that ended has one."""
        if i.state not in ENDED_STATES:
            return ""
        record = i.record if isinstance(i.record, dict) else {}
        found = record.get("ended") or self.ended_times.get((i.host, getattr(i, "ident", i.name))) or \
            self.ended_times.get((i.host, i.name))
        return found if isinstance(found, str) else ""

    def host_row(self, host, starts):
        """{cells, color, tip, sort} of the row of HOST, above its STARTS: how many, how many run, whether it answers."""
        # Running and paused counted apart: a paused start does not run ("running: 3" with 2 running, 1 paused before).
        running = sum(1 for i in starts if i.state in ("running", "starting"))
        paused = sum(1 for i in starts if i.state == "paused")
        where = tr("this machine") if host == LOCAL else printable(host)
        problem = getattr(self, "remote_problems", {}).get(host)
        seen = getattr(self, "remote_seen", {}).get(host)
        color, tip = None, None
        if host == LOCAL:
            state = ""
        elif problem is not None:
            state = tr("no answer, last seen {ago}", ago=ago(time.time() - seen)) if seen else \
                tr("no answer, not seen yet")
            color, tip = "muted", tr("{host} does not answer: {problem}", host=printable(host),
                                     problem=printable_text(problem)[:200])
        elif seen:
            state = tr("answers, seen {ago}", ago=ago(time.time() - seen))
        else:
            state = tr("not read yet")
        if host != LOCAL and tip is None:
            tip = tr("Its starts, read over SSH (sandbox-ai hosts)")
        cells = [tr("This machine") if host == LOCAL else printable(host),
                 tr("Starts: {count}, running: {running}, paused: {paused}", count=len(starts), running=running,
                    paused=paused) if paused else
                 tr("Starts: {count}, running: {running}", count=len(starts), running=running),
                 "", "", "", "", state, "", where, ""]
        order = ("0" if host == LOCAL else "1") + str(host).lower()  # this machine first, by the header too
        return {"cells": cells, "color": color, "tip": tip, "sort": [order] * len(cells)}

    def part_row(self, host, start, part):
        """{cells, color, tip} of the row of PART (start_tree.related), below the start (or MCP server) START."""
        target = self.rows.get(part["key"]) if part["key"] else None
        kind = part["kind"]
        state = tr(STATE_TITLES.get(target.state, target.state)) if target is not None and target.state else ""
        color = None if target is None or target.state in ACTIVE_STATES else "muted"
        backend_name = ""
        if kind in ("mcp", "helper"):
            if target is None:
                state, color = tr("not running"), "muted"
            tip = tr("It reaches this MCP server while it runs.") if part["now"] else \
                tr("It reaches this MCP server at its next start (its --mcp).")
            if kind == "helper":
                tip += "\n" + tr("A helper: another agent in a sandbox of its own, which it asks (--helper).")
        elif kind == "serves":
            tip = tr("This MCP server serves {name}: it reaches it while it runs or at its next start.",
                     name=printable(part["name"]))
        elif kind == "pod":
            state, backend_name = tr(STATE_TITLES.get(start.state, start.state)) if start.state else "", "podman"
            tip = tr("Its Podman pod: Pause and Resume freeze and thaw it.")
        elif kind == "companion":
            tip = tr("Another agent in the same sandbox (--with).")
            record = start.record if isinstance(start.record, dict) else {}
            if part["name"] in (record.get("agent_tabs") or []):  # (0.2.53: each in a terminal of its own)
                state = tr("its own terminal") if start.state == "running" else state
                tip += "\n" + tr("It has a terminal of its own: double-click (or right-click, Open its terminal) "
                                 "opens it in a tab.")
        else:
            tip = tr("The team it works in (sandbox-ai team).")
        if target is not None:
            tip += "\n" + tr("Double-click goes to its own row, whose buttons act on it.")
        cells = [tr(PART_TITLES.get(kind, kind)), printable(part["name"]), "", "", backend_name, "", state, "",
                 tr("this machine") if host == LOCAL else printable(host), ""]
        return {"cells": cells, "color": color, "tip": tip}

    def host_plan(self, host, starts):
        """The rows of HOST (StartTree.fill's plan) for its STARTS (in the order shown): the host, below it each start
        that belongs to no other one, below that start the starts that belong to it (start_tree.owners: its MCP
        servers and helpers, the members of a team it leads) and what else belongs to it (related), then the MCP
        servers that belong to no start, together below a row that says so. "Only the current project" keeps a
        start with what belongs to it, by the start at its top."""
        owned = owners(starts)
        alone = set(orphans(starts, owned))
        parts = related(starts)
        by_key = {i.key: i for i in starts}

        def top(key):
            return owned[key][0] if key in owned else key
        only = self.only_project.isChecked()
        tops = [i for i in starts if i.key not in owned and i.key not in alone and (not only or self.mine(i))]
        below = {}
        for i in starts:
            if i.key in owned:
                below.setdefault(owned[i.key][0], []).append(i)
        lonely = [i for i in starts if i.key in alone and (not only or self.mine(i))]
        listed = [*tops, *(i for t in tops for i in below.get(t.key, [])), *lonely]
        host_id = row_id(host)
        plan = [(None, host_id, "host", None, self.host_row(host, listed))]

        def add(parent, i):
            start_id = row_id(host, i.key)
            belongs = (by_key[owned[i.key][0]], owned[i.key][1]) if i.key in owned else \
                "orphan" if i.key in alone else None
            plan.append((parent, start_id, "start", i.key, {**self.start_row(i, belongs), "bold": self.mine(i),
                                                            "expandable": self.has_components(i)}))
            return start_id

        def add_parts(start_id, i):
            for part in parts.get(i.key, []):
                if part["key"] and part["key"] in by_key and top(part["key"]) == top(i.key):
                    continue  # its own row is in this group already
                plan.append((start_id, row_id(host, f"{i.key}\n{part['kind']}\n{part['name']}"), "part",
                             part["key"], self.part_row(host, i, part)))
            # what runs for it (its proxy, VPN, browser, Cairn, services, ...): session_components
            plan.extend(self.component_plan(host, i, start_id, lambda suffix: row_id(host, f"{i.key}\n{suffix}")))
        for i in tops:
            start_id = add(host_id, i)
            for child in below.get(i.key, []):
                add_parts(add(start_id, child), child)
            add_parts(start_id, i)
        if lonely:
            group_id = row_id(host, ORPHANS)
            plan.append((host_id, group_id, "group", None, self.orphans_row(host, lonely)))
            for i in lonely:
                add_parts(add(group_id, i), i)
        return plan

    def orphans_row(self, host, servers):
        """{cells, color, tip, sort} of the row above the MCP servers of HOST that belong to no start."""
        cells = [tr("Belongs to no start"), tr("MCP servers: {count}", count=len(servers)), "", "", "", "", "", "",
                 tr("this machine") if host == LOCAL else printable(host), ""]
        return {"cells": cells, "color": "muted", "tip": tr(ORPHANS_HELP), "sort": ["\uffff"] * len(cells)}

    def show_instances(self):
        """The tree: each host (the one chosen above, or all), under it its starts, under each what belongs to it.
        The row selected stays selected (by host and id), the groups stay open or closed as they were left."""
        chosen = self.host_filter.currentData()
        self.rows = self.listed()
        self.ended_times = {(host, ident): i.record["ended"] for host, found in self.ended.items() for i in found
                            if isinstance(i.record, dict) and i.record.get("ended")
                            for ident in (getattr(i, "ident", i.name), i.name)}
        self.component_of = {}  # (filled again by the plan: the part rows' right-click)
        order = {"run": 0, "session": 1, "mcp": 2, "unregistered": 3}

        def sort_key(i):
            return (getattr(i, "host", "local") != "local", not self.mine(i), order.get(i.kind, 9),
                    str(getattr(i, "host", "")), str(i.name))
        every = sorted((i for i in self.rows.values() if chosen is None or getattr(i, "host", "local") == chosen),
                       key=sort_key)
        names = list(getattr(self, "remote_names", []))
        hosts = [LOCAL, *names, *sorted({i.host for i in every} - {LOCAL} - set(names))] if chosen is None else [chosen]
        tree = self.table
        plan = []  # (parent row id, row id, kind, key, cells...): StartTree.fill
        for host in hosts:
            plan += self.host_plan(host, [i for i in every if i.host == host])
        expanded = (lambda ident, item: self.open_groups.get(
            ident, self.hosts_open if item.data(0, KIND_ROLE) in ("host", "group") else self.starts_open))
        same_rows, changed = tree.same_rows(plan), not tree.shows(plan)
        if same_rows and changed:  # the same rows, some cells changed (a state, "seen 12 s ago"): set in place
            tree.blockSignals(True)
            try:
                tree.fill(plan, expanded)
            finally:
                tree.blockSignals(False)
        elif changed:  # other rows: the tree is built again, the selection, folds and scroll kept
            previous = [item.data(0, ID_ROLE) for item in tree.selectedItems()]  # (several: Ctrl, Shift)
            scroll = tree.verticalScrollBar().value()
            tree.blockSignals(True)  # rebuilt: no selection or fold changes are said (selection_changed() below)
            try:
                tree.setSortingEnabled(False)
                tree.fill(plan, expanded)
                tree.setSortingEnabled(True)  # the order the human chose by a header, if any
                again = [item for item in (tree.find_item(ident) for ident in previous) if item is not None]
                for number, item in enumerate(again):
                    if number == 0:
                        tree.select_item(item, open_groups=False)
                    else:
                        item.setSelected(True)
            finally:
                tree.blockSignals(False)
            tree.verticalScrollBar().setValue(scroll)
        if self.searching or self.search.text().strip():
            self.apply_search()  # (the rows built again or changed: the search holds still)
        wanted = find_row(tree, self.wanted) if getattr(self, "wanted", "") and tree.selected_item() is None else -1
        if wanted >= 0 and not tree.start_items()[wanted].isHidden():
            tree.select_item(tree.start_items()[wanted])  # (not selectRow: the tab stays)
        if changed:
            fit_columns(tree)  # bold text is wider
        active = [i for i in self.instances.values() if i.state in ("running", "paused", "starting")]
        running = [i for i in active if getattr(i, "host", "local") == "local"]
        here = [i for i in running if self.mine(i)]
        text = tr("{count} running on this account", count=len(running))
        elsewhere = len(active) - len(running)
        if getattr(self, "remote", None):
            text += " · " + tr("{count} on other hosts", count=elsewhere)
        for name, problem in sorted(getattr(self, "remote_problems", {}).items()):
            # (noted with what fixes it: the fix's button stands beside the line - unanswered)
            text += " · " + self.unanswered(name, tr("{host}: no answer", host=printable(name))) + \
                said_fix.bracketed(problem, 120)
        if getattr(self, "hosts_problem", None):
            text += " · " + tr("the list of hosts could not be read: {error}", error=self.hosts_problem)
        if self.project:
            text += " · " + tr("{count} in the current project", count=len(here))
        if self.problems:
            text += " · " + tr("not all could be read: {problems}", problems=printable("; ".join(self.problems))[:300])
        if not self.loaded:
            text = tr("Reading what runs on this account…")
        self.summary.setText(text)
        loads = getattr(self, "terminal_loads", None)  # (the Terminals page's tabs of the starts at a limit)
        if callable(loads):
            marks = {}
            for i in active:
                load = LM.load_of(i.record)
                if load:
                    marks[(getattr(i, "host", "local"), i.name)] = (LM.tip(load, i.name), LM.level(load))
            loads(marks)
        self.counted.emit(len(running), len(here))
        self.selection_changed()
        self.read_components()  # (for the starts whose group is open: at most once per FRESH seconds each)
