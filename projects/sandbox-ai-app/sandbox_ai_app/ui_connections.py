"""The Connections page: the connections of the proxy, their filters and the log of a start."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout, QWidget,
)
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu

from .widgets import append_rows, flow, MONO, plain_label, row_key, selected_rows, show_text, table
from . import backend, limits_text, remote_chooser as RC, widgets
from . import said_fix
from .state import choose_folder
from .files import printable, printable_text
from .i18n import N_, tr

from .conn_page_filters import (  # noqa: F401
    ConnectionFilters, FILTER_PAUSE, METHODS, OUTCOMES, pair, SEARCH_MARKS_MOST, utf16_offsets,
)
from .ui_common import alive, buddy, LOCAL, STATE_WAIT
from .ui_hooks import background, fill, warn
from .usage_view import UsageFeed


CONNECTIONS_LIMIT = 5000  # records the Connections page keeps (backend.read_connections reads as many)
REMOTE_LOG_SECONDS = 5  # between two reads of another host's connections while the Connections page follows


def record_seconds(record):
    """The time of a connection record or an activity entry as seconds since the epoch, None when it has none."""
    from datetime import datetime, timezone
    text = record.get("time") if isinstance(record, dict) else None
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return text / 1000 if text > 1e11 else float(text)
    try:
        at = datetime.fromisoformat(text.replace("Z", "+00:00")) if isinstance(text, str) else None
    except ValueError:
        return None
    if at is None:
        return None
    return (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).timestamp()  # (no zone: UTC, as sandbox-ai reads it)


def matching_record(entry, records):
    """The record of RECORDS (a host's connection log) the list entry ENTRY (its activity) was made of: the same
    event, method, URL, destination and status, the nearest in time within two seconds; None when none is."""
    at, best = record_seconds(entry), None
    for record in records:
        if any(key in entry and key in record and entry[key] != record[key]
               for key in ("event", "method", "url", "destination", "status")):
            continue
        if not any(key in entry and key in record for key in ("url", "destination")):
            continue
        when = record_seconds(record)
        apart = abs(when - at) if at is not None and when is not None else None
        if apart is None or apart > 2:
            continue
        if best is None or apart < best[0]:
            best = (apart, record)
    return best[1] if best else None



EXPORTS = (("curl", N_("Copy as curl command")), ("python", N_("Copy as Python script")),
           ("ruby", N_("Copy as Ruby script")), ("hex", N_("Copy as hex dump")))
CAPTURE_EXPORTS = ("python", "hex")  # what a connection that was no HTTP can be copied as (capture_view.py)
UDP_EXPORTS = ("python", "hex")  # and a UDP flow of the UDP relay (datagram_view.py)


def log_run(name):
    """The run id a connection log's file NAME is of (connections-TIME-RUN.jsonl, its rotated and compressed parts),
    or None."""
    match = backend.CONNECTION_PART.fullmatch(str(name))
    found = re.fullmatch(r"\d{8}-\d{6}-(.+)", match.group(1)) if match else None
    return found.group(1) if found else None


class PaneSplit(QSplitter):
    """The panes below the Connections table: the room they ask for is that of one text pane (HINT_HEIGHT), not of the
    tabs of the Response pane, so that the page fits a window of the usual size without a scroll bar (it asked 117 px
    more, and the page scrolled at the default window size); they take what the window has over."""
    HINT_HEIGHT = 192

    def sizeHint(self):  # noqa: N802
        hint = super().sizeHint()
        return QSize(hint.width(), min(hint.height(), self.HINT_HEIGHT))


class ConnectionsPage(ConnectionFilters, QWidget):
    """The connection proxy's log: every request, push and refusal. While "follow" is on and the page is
    shown, the log is read again when it changed (log_state: inode, size, time), never more often. Its filters and
    search: conn_page_filters.py."""

    def __init__(self, sai):
        super().__init__()
        self.sai = sai
        layout = QVBoxLayout(self)
        # Whose log: this machine's (its files, read here), or a host's (sandbox-ai activity and logs there, over SSH).
        from .host_choice import HostChooser
        self.hosts = HostChooser(sai, tr("The connection logs of this machine, or of a host's sandboxes (over SSH)"))
        self.hosts.changed.connect(lambda _host: self.host_changed())
        self.remote_sources, self.remote_token, self.remote_read_at = [], 0, 0.0
        self.remote_alive = set()  # the sources (as tuples) of the starts that run now: above the line of the picker
        self.directory = QComboBox()
        self.directory.currentIndexChanged.connect(lambda _=0: self.source_changed())
        browse = QPushButton(tr("Other folder…"))
        browse.clicked.connect(self.browse)
        self.summary_button = QPushButton(tr("Summary…"))
        self.summary_button.setToolTip(tr("Summarize the logs of the chosen folder: refusals, their targets, requests "
                                          "per host (sandbox-ai logs --json)"))
        self.summary_button.clicked.connect(lambda _=False: self.show_summary())
        self.file = QComboBox()
        self.file.setMinimumWidth(280)
        self.file.currentIndexChanged.connect(lambda _=0: self.load())
        self.follow = QCheckBox(tr("follow"))
        self.follow.setChecked(True)
        self.follow.setToolTip(tr("Read the log again while it grows, and keep its newest request in view"))
        # The request and its answer as they went over the wire (wire_view), unless Parsed is on: sandbox-ai's own
        # representation, and how it is shown (request_view): as recorded, only what the agent sent, or as it went upstream.
        self.parsed = QCheckBox(tr("Parsed"))
        self.parsed.setToolTip(tr("Show sandbox-ai's own representation of the request and its answer (the record as "
                                  "parsed: headers as a list, the body decoded and indented, sandbox-ai's own fields) "
                                  "instead of the bytes as they went over the wire"))
        self.view_box = widgets.request_view_box(self, lambda _=0: self.details())
        self.view_box.hide()  # (its views are of the parsed record: offered with Parsed on)
        self.parsed.toggled.connect(lambda _=False: self.parsed_changed())
        # Format JSON: a body that is JSON (JSON Lines, server-sent events with JSON data) indented, request and answer
        # alike; off by default - the wire as it went - and remembered (register_page_state)
        self.format_json = QCheckBox(tr("Format JSON"))
        self.format_json.setToolTip(tr("Show a JSON body indented, in the request and the answer; Save body as… keeps "
                                       "the bytes as they came"))
        self.format_json.toggled.connect(lambda _=False: self.details())
        # The panes beside the request: the server's answer (shown by default) and the TLS proxy's debug record (offered
        # only while the default tls_debug is on); each can be hidden, and stays as it was left (register_page_state).
        self.show_response = QCheckBox(tr("Response"))
        self.show_response.setChecked(True)
        self.show_response.setToolTip(tr("Show the server's answer to the chosen request beside it: status, headers, body"))
        self.show_proxy = QCheckBox(tr("TLS proxy"))
        self.show_proxy.setToolTip(tr("Show what the TLS proxy did for the chosen request: its TLS connections, its "
                                      "decisions, what it changed, the timings, its own answers (debugging)"))
        self.show_proxy.hide()
        self.show_response.toggled.connect(lambda _=False: self.panes_changed())
        self.show_proxy.toggled.connect(lambda _=False: self.panes_changed())
        self.run_label = QLabel(tr("Run"))
        layout.addWidget(self.hosts)
        self.run_label.setBuddy(self.file)
        widgets.compact_combo(self.directory, 30)  # long log folders: elided here, whole in the list
        # Where from (the source), then the filters and the search (conn_page_filters.py); the view's own boxes sit
        # where they act: follow beside the count above the table, Parsed and the panes' boxes above the panes.
        layout.addWidget(flow(pair(buddy(tr("Logs"), self.directory), self.directory), browse,
                              pair(self.run_label, self.file), self.summary_button))
        self.build_filters(layout)
        self.remote_note = widgets.explanation()  # (what another host's rows are: with the setting explanations on)
        self.remote_note.hide()
        layout.addWidget(self.remote_note)
        # What could not be read (a host's list of starts, its log, this machine's log): the page's error, with its
        # fix beside it (Unlock…, Update…, the host's SSH fix, Run in a terminal…) and the read again after it - never
        # an explanation hidden by default nor words in the detail pane (audit r8 A8-1, A8-3).
        self.read_error = plain_label(selectable=True)
        self.read_error.setAccessibleName(tr("Not read"))
        self.read_error.hide()
        layout.addWidget(self.read_error)
        # An --llm provider whose credits are used up (the proxy told the agent: HTTP 402): named here, not only a row
        self.credits_note = plain_label(selectable=True)
        self.credits_note.setAccessibleName(tr("Credits used up"))
        self.credits_note.hide()
        layout.addWidget(self.credits_note)
        self.build_status(layout, self.follow)
        split = self.split = QSplitter(Qt.Orientation.Vertical)
        # A ModelTable: thousands of records are shown in one step (a filter applied again, a new log).
        self.table = table([tr("Time"), tr("Event"), tr("Method"), tr("Status"), tr("Target"), tr("Bytes"),
                            tr("Limit / left")], many=True,
                           stretch=4, compact=(0, 1, 2, 3, 5), multi=True)  # several (Ctrl, Shift): to copy them
        self.table.setAccessibleName(tr("Connections"))
        # What the account or key has left, as the answer's headers said (the proxy's "limits" of the record)
        self.table.model().setHeaderData(6, Qt.Orientation.Horizontal, tr(
            "What the account or API key has left, as the model API's answer said: windows that reset (5h, weekly) "
            "with the share used, per-minute buckets with what is left, and when it resets (sandbox-ai llm limits)"),
            Qt.ItemDataRole.ToolTipRole)
        self.table.itemSelectionChanged.connect(self.details)
        # Copy as curl / Python / Ruby (the button's menu), a refused certificate's lifts, this host only or without it,
        # then Copy
        widgets.list_menu(self.table, lambda: [*self.copy_entries(), None, *self.certificate_menu_entries(),
                                               *self.host_menu_entries()])
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setFont(MONO)
        self.detail.setAccessibleName(tr("Details"))
        # Request | Response | TLS proxy, side by side below the table (the answer's panes: response_panes.py)
        from .response_panes import ProxyPane, ResponsePane
        request_pane = QWidget()
        request_layout = QVBoxLayout(request_pane)
        request_layout.setContentsMargins(0, 0, 0, 0)
        request_title = QLabel(tr("Request"))
        request_title.setObjectName("pane-title")
        request_layout.addWidget(request_title)
        # All (the request line, the headers and the body), Headers or Body of the request as it went over the wire
        self.request_part = widgets.ArrowTabBar()  # (the app's tab row: every one is the shared one)
        for text in (tr("message|All"), tr("Headers"), tr("Body")):
            self.request_part.addTab(text)
        self.request_part.setAccessibleName(tr("Part of the request"))
        self.request_part.currentChanged.connect(lambda _=0: self.details())
        # The request as a command or script that sends it again as it went over the wire (replay_export.py)
        self.copy_as = QPushButton(tr("Copy as…"))
        copy_menu = QMenu(self.copy_as)
        for kind, text in EXPORTS:
            action = QAction(tr(text), copy_menu)
            action.triggered.connect(lambda _=False, kind=kind: self.copy_export(kind))
            copy_menu.addAction(action)
        self.copy_as.setMenu(copy_menu)
        self.copy_state(False, tr("Choose one request."))
        part_row = QHBoxLayout()
        part_row.setContentsMargins(0, 0, 0, 0)
        part_row.addWidget(self.request_part, 1)
        part_row.addWidget(self.copy_as)
        request_layout.addLayout(part_row)
        # What happened on a connection that was no HTTP or a UDP flow (an ICMP error, why it ended, bytes not kept or
        # not readable): always shown; how the request is shown (not byte for byte, cut, rebuilt ...): an explanation
        self.request_facts = plain_label(role="secondary", selectable=True)
        self.request_facts.hide()
        self.request_notes = widgets.explanation(selectable=True)
        self.request_notes.hide()
        request_layout.addWidget(self.request_facts)
        request_layout.addWidget(self.request_notes)
        request_layout.addWidget(self.detail, 1)
        self.response = ResponsePane()
        self.proxy = ProxyPane()
        self.panes = PaneSplit(Qt.Orientation.Horizontal)
        for pane in (request_pane, self.response, self.proxy):
            self.panes.addWidget(pane)
            self.panes.setChildrenCollapsible(False)
        self.panes.setSizes([420, 420, 360])
        self.proxy.hide()
        split.addWidget(self.table)
        # Above the panes, what they show: Parsed (and its views) and Format JSON, the Response and TLS proxy panes
        lower = QWidget()
        lower_layout = QVBoxLayout(lower)
        lower_layout.setContentsMargins(0, 0, 0, 0)
        lower_layout.setSpacing(2)
        pane_bar = QHBoxLayout()
        pane_bar.setContentsMargins(0, 0, 0, 0)
        for widget in (self.parsed, self.view_box, self.format_json):
            pane_bar.addWidget(widget)
        pane_bar.addStretch(1)
        for widget in (self.show_response, self.show_proxy):
            pane_bar.addWidget(widget)
        lower_layout.addLayout(pane_bar)
        lower_layout.addWidget(self.panes, 1)
        split.addWidget(lower)
        split.setSizes([400, 220])
        layout.addWidget(split, 1)
        # base: the key of records[0]; keys stay with their records when old ones drop out of the window read.
        self.records, self.shown, self.state, self.base = [], [], None, 0
        self.row_cache = {}  # {key: (record, row, bad, its text in lower case)}: rows()
        self.row_show = "left"  # what the rows of row_cache say of a window (the setting of the host shown)
        # The usage_limits setting "show" of the host whose records are shown (left, or the share used): read from that
        # host (`sandbox-ai llm limits --json` there) when the page is shown, the host changes or the Settings saved it.
        self.limits = UsageFeed(sai, lambda: self.host(), parent=self)
        self.limits.changed.connect(self.limits_changed)
        self.position = None  # (path, (inode, offset)) where the last read ended: a follow reads only what came
        self.reading = None  # the path being looked at in a thread (log_state, then up to 16 MiB of log)
        self.read_token = 0  # the newest read (a host switch makes every older one late: its answer is dropped)
        self.listing = 0  # the newest listing of folders or logs (an older one that comes back late is dropped)
        self.wanted_log = None  # the end of the name of the log to choose once the logs are listed
        # A run's id: only its own logs are listed (an operator window's pane: one sandbox's, not those of the other
        # runs of its project); "\0": none known - nothing listed. None: every log of the folder.
        self.only_run = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.setInterval(backend.setting("connections_interval"))  # started while the page is shown
        self.refresh_directories()

    # -- another host: its sandboxes' connections through sandbox-ai there (activity --kind=network, logs --json) --

    def host(self):
        return self.hosts.host() or LOCAL

    def remote(self):
        return self.host() != LOCAL

    def host_changed(self):
        """Another host: its running starts and sessions (and folders typed in) are the sources, read over SSH;
        this machine: its log folders and files, as before."""
        remote = self.remote()
        self.file.setVisible(not remote)
        # (a host's request chosen is read there as its proxy recorded it: its views, its answer - host_record)
        self.view_box.setVisible(self.parsed.isChecked())
        self.host_records = {}
        self.read_well()  # (what the host before did not answer is not this one's)
        self.panes_changed()
        self.run_label.setVisible(not remote)
        self.remote_note.setVisible(remote)
        self.remote_note.setText(self.remote_text() if remote else "")
        self.limits.forget()  # (what the last host said of what is shown is not the new host's: left until it answers)
        if self.isVisible():
            self.limits.refresh()
        self.position, self.reading = None, None
        self.read_token += 1  # a read still on its way is the host's before: dropped when it comes back
        self.listing += 1  # so is a listing of this machine's folders or logs
        self.file.blockSignals(True)
        self.file.clear()  # this machine's logs are no source of another host (nor a host's of this one)
        self.file.blockSignals(False)
        self.apply(None, [])
        if remote:
            self.refresh_remote_sources()
        else:
            self.refresh_directories()

    def not_read(self, text, again):
        """TEXT (what could not be read, and why) as the page's error; AGAIN: the read once more after its fix."""
        widgets.set_notice(self.read_error, text, "error")
        self.read_error.fix_runs(again)
        self.read_error.show()

    def read_well(self):
        if self.read_error.text():
            widgets.set_notice(self.read_error, "")
        self.read_error.hide()

    def remote_text(self):
        return tr("The connections the proxy on {host} logged: refusals, pushes and the first request to each host, "
                  "repeats counted (sandbox-ai activity there); Summary… reads its logs in short (sandbox-ai logs).",
                  host=self.hosts.label())

    def open_remote(self, host, source):
        """The connection log of the start SOURCE (sandbox-ai activity's arguments) on HOST (the Sessions page's
        Connection log of a host's start)."""
        if self.host() != host:
            self.hosts.set_host(host)
        if self.host() == host and host != LOCAL:
            self.refresh_remote_sources(select=list(source))

    def refresh_remote_sources(self, select=None):
        """That host's running starts and sessions (`sandbox-ai list --json` there, in the background)."""
        host = self.host()
        self.remote_token += 1
        token = self.remote_token
        self.remote_note.setText(self.remote_text())
        background(lambda: self.sai.host_instances(host), timeout=90,  # a look, not work quitting would interrupt
                   done=lambda found, error: alive(self) and self.remote_listed(host, token, select, found, error))

    def remote_listed(self, host, token, select, found, error):
        if token != self.remote_token or host != self.host():
            return
        sources, self.remote_alive = [], set()
        for instance in found if error is None else []:
            project = instance.project if backend.valid_directory(instance.project) else None
            folder = ["--project", project] if project else None
            if instance.kind == "session" and backend.valid_run(instance.name):
                sources.append((tr("Session: {name} ({status})", name=printable(instance.name),
                                   status=printable(instance.state)), ["--session", instance.name], folder))
                if backend.runs_now(instance.state):
                    self.remote_alive.add(("--session", instance.name))
            elif instance.kind == "run" and backend.valid_run(instance.name):
                sources.append((tr("Running: {run} ({workspace})", run=printable(instance.name),
                                   workspace=printable(instance.project)), [instance.name], folder))
                self.remote_alive.add((instance.name,))
        typed = [entry for entry in self.remote_sources if entry[1][0] in ("--log-dir", "--project")]
        self.remote_sources = sources + [entry for entry in typed if entry[1] not in [e[1] for e in sources]]
        if select and select not in [entry[1] for entry in self.remote_sources]:
            self.remote_sources.append(self.typed_source(select))
        if error is not None:
            self.not_read(tr("{host}: no answer", host=self.hosts.label(host)) + said_fix.bracketed(error, 300),
                          lambda: self.refresh_remote_sources(select))
        else:
            self.read_well()
        self.fill_remote_sources(select)

    def typed_source(self, source):
        """(title, activity arguments, logs arguments) of a folder typed in, or of a start chosen elsewhere."""
        if source[0] in ("--log-dir", "--project"):
            return tr("Folder: {path}", path=printable(source[-1])), list(source), list(source)
        return printable(" ".join(source)), list(source), None

    def fill_remote_sources(self, select=None):
        current = select or self.directory.currentData()
        # What runs first, a line, the stopped sessions and the folders typed in (remote_listed: remote_alive).
        widgets.fill_session_combo(self.directory, [
            (title, source, True if tuple(source) in self.remote_alive else
             None if source[0] in ("--log-dir", "--project") else False, str(source[-1]))
            for title, source, _ in self.remote_sources], current=current)
        self.source_changed()

    def source_changed(self):
        if self.remote():
            self.position = None
            self.apply(None, [])
            self.load(force=True)
        else:
            self.list_files()

    def summary_source(self):
        """The arguments of `sandbox-ai logs` for the folder chosen (here: its log folder; a host's start: its
        project's), or None."""
        if not self.remote():
            directory = self.directory.currentData()
            return ["--log-dir", directory] if isinstance(directory, str) and backend.valid_directory(directory) \
                else None
        chosen = self.directory.currentData()
        return next((folder for _, source, folder in self.remote_sources if source == chosen), None)

    def show_summary(self):
        source, host = self.summary_source(), self.host()
        title = tr("Logs on {host}", host=self.hosts.label(host)) if host != LOCAL else tr("Logs")
        if source is None:
            # (no log folder for what is chosen - a start whose project is not known: the folder is chosen here, then
            # its summary - never "Choose a log folder first" with OK: audit r8 A8-13)
            source = self.choose_folder()
            if source is None:
                return
        background(self.sai.host_log_summary, host, source, owner=self, source=self.summary_button, timeout=150,
                   done=lambda data, error: self.summary_read(title, data, error))

    def summary_read(self, title, data, error):
        if error is not None:
            warn(self, title, printable_text(error)[:1500], modal=False)
            return
        show_text(self, title, "\n".join(log_summary_lines(data)), modal=False)

    def refresh_directories(self, select=None, log_suffix=None):
        """The log folders, listed in a thread (a slow disk must not hold up a tab switch); SELECT: the folder
        to choose, LOG_SUFFIX: the end of the name of the log to choose there (e.g. "-RUN.jsonl")."""
        if self.remote():  # this machine's folder (a project, a start of this machine): this machine's logs
            self.hosts.set_host(LOCAL)
            if self.remote():
                return
        self.wanted_log = log_suffix
        current = select or self.directory.currentData()
        self.listing += 1
        token = self.listing
        background(self.sai.log_directories, timeout=STATE_WAIT,  # a look, not work quitting would interrupt
                   done=lambda found, error: self.directories_listed(token, current, found or [], error))

    def directories_listed(self, token, current, found, error):
        if token != self.listing or self.remote():
            return
        self.directory.blockSignals(True)
        self.directory.clear()
        for path in found:
            self.directory.addItem(path.name, str(path))
        if current and self.directory.findData(str(current)) < 0:
            self.directory.addItem(Path(current).name, str(current))
        if current:
            self.directory.setCurrentIndex(self.directory.findData(str(current)))
        self.directory.blockSignals(False)
        self.list_files()

    def browse(self):
        self.choose_folder()

    def choose_folder(self):
        """A log folder chosen (this machine's from its folders; a host's from that host's - remote_chooser) and made
        the source: the arguments of `sandbox-ai logs` for it, or None (nothing chosen)."""
        if self.remote():  # a folder on that host: chosen from its folders (remote_chooser)
            path = RC.choose_folder(self, self.hosts.host(), tr("Log folder"), "logs", sai=self.sai)
            ok = bool(path)
            if ok and backend.valid_directory(path):
                kind = "--log-dir" if "/sandbox-ai/logs/" in path or path.rstrip("/").endswith("/logs") else "--project"
                entry = self.typed_source([kind, path])
                if entry[1] not in [e[1] for e in self.remote_sources]:
                    self.remote_sources.append(entry)
                self.fill_remote_sources(entry[1])
                return entry[2]
            if ok and path:
                warn(self, tr("Log folder"), tr("Not an absolute path: {path}", path=printable(path)), modal=False)
            return None
        path = choose_folder(self, tr("Log folder"), "logs")
        if path:
            self.refresh_directories(select=path)
            return ["--log-dir", str(path)] if backend.valid_directory(str(path)) else None
        return None

    def open_for_workspace(self, workspace):
        if workspace:
            self.refresh_directories(select=str(self.sai.launcher.default_log_dir(Path(workspace))))

    def list_files(self):
        """The logs of the chosen folder, listed in a thread."""
        if self.remote():
            return
        directory = self.directory.currentData()
        self.listing += 1
        token = self.listing

        def look():
            return backend.connection_logs(directory) if directory else []
        background(look, timeout=STATE_WAIT, done=lambda found, error: self.files_listed(token, found or [], error))

    def files_listed(self, token, found, error):
        if token != self.listing or self.remote():
            return
        self.file.blockSignals(True)
        self.file.clear()
        for path in found:
            if self.only_run is None or log_run(path.name) == self.only_run:
                self.file.addItem(path.name, str(path))
        wanted, self.wanted_log = self.wanted_log, None
        if wanted:
            index = next((i for i in range(self.file.count())  # (or compressed by gc: NAME.gz)
                          if self.file.itemText(i).endswith((wanted, wanted + ".gz"))), -1)
            if index >= 0:
                self.file.setCurrentIndex(index)
        self.file.blockSignals(False)
        self.load()

    def tick(self):
        if self.follow.isChecked() and widgets.on_screen(self):  # (not in a minimised window: read at the next tick)
            self.load()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if not self.timer.isActive():
            self.timer.start()  # it ticks only while the page is shown (tick() reads only then anyway)
        self.hosts.load()  # a host added on the Hosts page meanwhile (a small local file)
        if self.limits.data is None and not self.limits.reading:
            self.limits.refresh()
        self.panes_changed()  # (the default tls_debug may have been changed in the Settings meanwhile)
        self.load()

    def parsed_changed(self):
        """Parsed on: sandbox-ai's own representation (and the views of it); off: the wire. Shown again for the chosen
        record."""
        self.view_box.setVisible(self.parsed.isChecked())
        self.details()

    def wire_views(self):
        """sandbox-ai's wire_view module where the wire is shown (Parsed off, this machine's log), else None (an older
        sandbox-ai has none: the parsed record, as before)."""
        if self.parsed.isChecked():
            return None
        try:
            return self.sai.module("wire_view")
        except (OSError, ImportError, AttributeError):
            return None

    def panes_changed(self):
        """The Response pane follows its box, the TLS proxy pane its box too - which is offered only while the default
        tls_debug is on, and never for another host's records. Shown again for the chosen record."""
        if not hasattr(self, "proxy"):
            return  # (the page is still being made)
        remote = self.remote()
        try:
            debug = not remote and self.sai.tls_debug_here()
        except (OSError, ValueError, AttributeError):
            debug = False  # (an older sandbox-ai, or defaults that cannot be read: no debug panes)
        self.show_proxy.setVisible(debug)
        self.response.setVisible(self.show_response.isChecked())
        self.proxy.setVisible(debug and self.show_proxy.isChecked())
        if self.table.selectionModel() is not None and selected_rows(self.table):
            self.details()

    def hideEvent(self, event):  # noqa: N802
        super().hideEvent(event)
        self.timer.stop()

    def load(self, force=False):
        """Look at the chosen log in a thread - its state (inode, size, time: a stat may hang on a network file
        system, so not on the GUI thread) and, if that changed since it was last read, its records. At most
        one look at a time: while one has not come back (even a stuck one), no other starts. Another host's:
        load_remote."""
        if self.remote():
            self.load_remote(force)
            return
        if self.reading is not None:
            return
        path = self.file.currentData()
        if path is None:
            if self.state is not None or self.records:
                self.apply(None, [])
            return
        known = self.state
        since = self.position[1] if self.position and self.position[0] == path and self.records else None

        def look():
            state = (path, backend.log_state(path))
            if state == known:
                return state, None  # unchanged: nothing read
            return state, backend.read_connections(path, strict=True, since=since, track=True)
        self.reading = path
        self.read_token += 1
        token = self.read_token
        background(look, owner=self, timeout=60,
                   done=lambda result, error: alive(self) and self.loaded(path, result, error, token))

    def load_remote(self, force=False):
        """The chosen start's connections on that host (`sandbox-ai activity SOURCE --kind=network --json` there),
        at most every REMOTE_LOG_SECONDS while it follows, one read at a time; the table changes only when they
        did."""
        source, host = self.directory.currentData(), self.host()
        if self.reading is not None or not isinstance(source, list) or not source:
            return
        if not force and time.monotonic() - self.remote_read_at < REMOTE_LOG_SECONDS:
            return
        key = ("remote", host, tuple(source))
        self.reading, self.remote_read_at = key, time.monotonic()
        self.read_token += 1
        token = self.read_token
        background(lambda: self.sai.host_connections(host, source, tail=CONNECTIONS_LIMIT), timeout=150,
                   done=lambda records, error: alive(self) and self.remote_loaded(key, records, error, token))

    def remote_loaded(self, key, records, error, token=None):
        if token is not None and token != self.read_token:
            return  # a read of the host before (or of a source before): never shown, and no longer the one running
        self.reading = None
        if key != ("remote", self.host(), tuple(self.directory.currentData() or ())):
            self.load(force=True)  # another source or host was chosen meanwhile
            return
        if error is not None:
            self.not_read(tr("{host}: no answer", host=self.hosts.label(key[1])) + said_fix.bracketed(error, 500),
                          lambda: self.load(force=True))
            return
        self.read_well()
        if self.state is not None and self.state[0] == key and records == self.records:
            return
        self.apply((key, len(records)), records)

    def loaded(self, path, result, error, token=None):
        if token is not None and token != self.read_token:
            return  # a read of this machine's log from before a host switch: never shown under another host
        self.reading = None
        if self.remote():
            return
        if path != self.file.currentData():
            self.load()  # another log was chosen meanwhile
            return
        if error is not None:
            # Not recorded as read: the next tick (or load) tries again.
            self.not_read(tr("Cannot read {path}: {error}", path=printable(path), error=printable_text(error)),
                          lambda: self.load(force=True))
            return
        self.read_well()
        state, read = result
        if read is None:
            return
        records, position, appended = read
        self.position = (path, position) if position else None
        # What was appended meanwhile is read at the next tick (connections_interval), not at once: a log that
        # grows all the time would otherwise be read and shown again and again, on the GUI thread too.
        if appended:
            self.append(state, records)
        else:
            self.apply(state, records)

    def append(self, state, records):
        """RECORDS were appended to the log shown: added to the table, the oldest beyond LIMIT dropped."""
        self.state = state
        if not records:
            return
        start = self.base + len(self.records)
        self.records = self.records + records
        dropped = max(0, len(self.records) - CONNECTIONS_LIMIT)
        if dropped:
            self.records = self.records[dropped:]
            self.base += dropped
        self.show_credits()
        rows = self.rows(records, start)
        base = self.base
        if not append_rows(self.table, [row for row, _, _, _ in rows],
                           ["warn" if bad == "warn" else "bad" if bad else None for _, _, bad, _ in rows],
                           keys=[key for _, _, _, key in rows], drop=lambda key: key is None or key < base):
            self.show_records()
            return
        self.shown = [entry for entry in self.shown if entry[3] >= base] + rows
        self.filters_shown()
        if self.follow.isChecked() and rows:
            self.table.scrollToBottom()

    def apply(self, state, records):
        path = state[0] if state else None
        if self.state is not None and state is not None and self.state[0] == path and self.records:
            last = self.records[-1]
            at = next((i for i in range(len(records) - 1, -1, -1) if records[i] == last), None)
            self.base += len(self.records) if at is None else len(self.records) - 1 - at
        else:
            self.base += len(self.records)
        self.state, self.records = state, records
        self.show_records()

    def limits_show(self):
        """What the column Limit / left says of a window: the usage_limits setting "show" of the host shown, as that host
        said it ("left", the default, until it has - or when it cannot, an older sandbox-ai)."""
        data = self.limits.data
        return "used" if isinstance(data, dict) and data.get("show") == "used" else "left"

    def limits_changed(self):
        """The host's setting was read: the rows made with another one are made again."""
        if self.limits_show() != self.row_show and self.records:
            self.show_records()

    def rows(self, records, first):
        """[(row, record, bad, key)] of the RECORDS the filters let through; FIRST: the key of records[0]. Each record's
        row is made once (row_cache, by key): filtering again only compares texts. The filters: filter_plan
        (conn_page_filters.py)."""
        text, problems, methods, filters, outcome_of = self.filter_plan(self.records)
        narrowing, missing = self.search_narrowing(), []
        # (the search without only matching: a record come since is searched too - the requests found, Next reach it)
        looking = narrowing is None and self.search_hits_spec is not None and self.search_hits_spec == self.search_spec()
        show = self.limits_show()
        if show != self.row_show:  # (the rows kept say "left" or "used" of the setting they were made with)
            self.row_show, self.row_cache = show, {}
        cache = self.row_cache
        if len(cache) > 3 * CONNECTIONS_LIMIT:  # keys of records that dropped out of the window read
            self.row_cache = cache = {key: value for key, value in cache.items() if key >= self.base}
        shown, passed = [], {}
        for index, record in enumerate(records):
            key = first + index
            made = cache.get(key)
            if made is None or made[0] is not record:
                row = tuple(printable(value) for value in backend.summary(record)) + (
                    printable(limits_text.line(record.get("limits"), show=show)),)
                # "failed": the host could not reach an allowed destination - amber, not a refusal's red
                bad = "warn" if row[1] == "failed" or backend.credits_of(record) else \
                    row[1] in ("denied", "error", *backend.REFUSED_EVENTS)
                made = cache[key] = (record, row, bad, " ".join(row).lower())
            _, row, bad, lowered = made
            destination = record.get("destination")
            if not bad and row[1] and isinstance(destination, str) and isinstance(record.get("time"), str):
                passed.setdefault(destination, []).append(record["time"])  # (it went through then)
            # (the row's own colour, as "only refused and errors" was; an error the row does not colour: outcome_of)
            if problems and not bad and not (outcome_of is not None and outcome_of(record) in ("refused", "error")):
                continue
            if methods and row[2].upper() not in methods:  # (the Method column: a connection's protocol, too)
                continue
            if text is not None and not text.matches(lowered, record):
                continue
            if filters is not None and not filters.matches(record):
                continue
            if narrowing is not None:
                hit = self.search_hits.get(key)
                if hit is None:  # (being searched in a thread, or come since: searched, shown once it is known)
                    missing.append((key, record))
                    continue
                if not hit:
                    continue
            elif looking and key not in self.search_hits:
                missing.append((key, record))
            shown.append((row, record, bad, key))
        if missing:
            self.search_missing(missing)
        return self.allowed_later(shown, passed)

    @staticmethod
    def allowed_later(shown, passed):
        """SHOWN with a refusal before its destination was allowed saying so ("- before it was allowed at TIME"):
        PASSED ({destination: [times]}) says a later connection to it went through (allowed during the run), so the
        refusal is not what holds now."""
        if not passed:
            return shown
        found = []
        for row, record, bad, key in shown:
            at = str(record.get("time", ""))
            later = [when for when in passed.get(record.get("destination"), ()) if when > at] \
                if row[1] == "denied" else []
            if later:
                row = row[:4] + (row[4] + "  " + tr("- before it was allowed at {time}", time=printable(min(later))),) \
                    + row[5:]
            found.append((row, record, bad, key))
        return found

    def show_credits(self):
        """The providers whose credits the records say are used up, one line each above the table (hidden: none)."""
        lines = backend.credits_notices(self.records)
        self.credits_note.setVisible(bool(lines))
        widgets.set_notice(self.credits_note, "\n".join(lines), "warn" if lines else None)

    def show_records(self):
        self.show_credits()
        shown = self.shown = self.rows(self.records, self.base)
        fill(self.table, [row for row, _, _, _ in shown],
             ["warn" if bad == "warn" else "bad" if bad else None for _, _, bad, _ in shown],
             keys=[key for _, _, _, key in shown])
        self.filters_shown()
        if self.follow.isChecked() and shown:
            self.table.scrollToBottom()

    def record_of(self, row):
        """The log record shown in the visual ROW (found by its key: the table may be sorted), or None."""
        key = row_key(self.table, row)
        index = None if key is None else key - self.base
        return self.records[index] if index is not None and 0 <= index < len(self.records) else None

    def log_run_name(self):
        """The run the log shown is of (a log file connections-TIME-RUN.jsonl here; a host's start: its name), or None."""
        if self.remote():
            source = self.directory.currentData() or []
            return str(source[-1]) if source and source[0] not in ("--log-dir", "--project") and \
                backend.valid_run(str(source[-1])) else None
        path = self.file.currentData()
        return log_run(Path(path).name) if path else None

    def certificate_menu_entries(self):
        """The right-click menu of a record whose server certificate the proxy did not trust (tls-upstream-failed with a
        certificate failure, or a request on a connection to such a server): what lifts it for the run that made it, now and
        without a restart - each opens the window Certificates and TLS… on its tab, the host chosen. [] for any other."""
        rows = selected_rows(self.table)
        record = self.record_of(rows[0]) if rows else None
        if not isinstance(record, dict):
            return []
        shown = record.get("upstream_certificate") if isinstance(record.get("upstream_certificate"), dict) else None
        failed = record.get("event") == "tls-upstream-failed" and record.get("failure") == "certificate"
        host = str(record.get("host") or "").strip().lower()
        if not (failed or shown) or not host or not (shown or record.get("mirrored")):
            return []
        run, here = self.log_run_name(), self.host()

        def open_tab(tab, value=None, keep=False):
            from . import certificates_window
            certificates_window.open_window(self.window(), self.sai, here, run, title=run,
                                            preselect={"tab": tab, "host": host, "value": value, "keep": keep})
        ok, why = bool(run), None if run else tr("The run this log belongs to is not known here.")
        name = printable(host)
        return [(tr("Allow untrusted certificate for {host} (this run)", host=name), ok, why,
                 lambda: open_tab("certificates", "allow")),
                (tr("Allow untrusted certificate for {host} (this run and keep)", host=name), ok, why,
                 lambda: open_tab("certificates", "allow", True)),
                (tr("Trust a CA for {host}…", host=name), ok, why, lambda: open_tab("ca")),
                (tr("Pass {host} unopened…", host=name), ok, why, lambda: open_tab("unopened")), None]

    def details(self):
        """The chosen record in full; a body logged as a reference to one logged before ("same_as": sandbox-ai writes
        a repeated body once per part of the log) shown with that body - from the records read, else looked for in
        the log file in the background."""
        rows = selected_rows(self.table)
        record = self.record_of(rows[0]) if rows else None
        self.exported = None
        if record is None or len(rows) != 1:
            self.copy_state(False, tr("Choose one request."))
        if record is None:
            self.response.clear()
            self.proxy.clear()
            self.request_notes.hide()
            self.request_facts.hide()
            return
        shown, left = backend.with_bodies(record, self.records)
        if len(rows) == 1:
            self.exported = shown
            self.copy_as_state(shown)
        mode = self.view_box.currentData()
        self.show_details(shown, mode)
        path = self.file.currentData()
        self.detail_token = getattr(self, "detail_token", 0) + 1
        captured = isinstance(record, dict) and isinstance(record.get("capture"), dict)
        if self.remote():
            if len(rows) == 1:
                self.host_record(record, mode)
            return
        if not (left or captured) or not path:
            return
        token = self.detail_token
        reader = self.captured_reader()

        def found(result, error):
            if alive(self) and token == self.detail_token and error is None and result is not None:
                if len(rows) == 1:
                    self.exported = result
                    self.copy_as_state(result)
                self.show_details(result, mode)

        def read():  # (a body logged once before, and the bytes of a connection that was no HTTP: from the files)
            return reader(backend.with_bodies(record, (), path)[0] if left else record)
        background(read, owner=self, timeout=60, done=found)

    def host_record(self, entry, mode):
        """The request ENTRY of a host's list (its activity: a summary) as that host's proxy recorded it - its headers
        and body, its answer -, read there in the background (backend.host_connection_records, kept for
        REMOTE_LOG_SECONDS per source) and shown in its place; none found (an older log, an older sandbox-ai): the
        entry stays."""
        host, source = self.host(), self.directory.currentData()
        if not isinstance(source, list) or not source:
            return
        key, token = (host, tuple(source)), self.detail_token
        kept = getattr(self, "host_records", {}).get(key)

        def found(records, error):
            if not alive(self) or error is not None or records is None:
                return
            self.host_records = {key: (time.monotonic(), records)}
            full = matching_record(entry, records)
            if full is not None and token == self.detail_token and key == (self.host(), tuple(
                    self.directory.currentData() or ())):
                shown = backend.with_bodies(full, records)[0]
                self.exported = shown
                self.copy_as_state(shown)
                self.show_details(shown, mode)
        if kept is not None and time.monotonic() - kept[0] < REMOTE_LOG_SECONDS:
            found(kept[1], None)
            return
        background(lambda: self.sai.host_connection_records(host, source), owner=self, timeout=180, done=found)

    def captured_reader(self):
        """A function from a record to it with the bytes captured of its connection (a connection that was no HTTP:
        capture_view.attach, from the capture file beside this machine's log) - the record as it is for any other, for
        another host's log or where this sandbox-ai has no capture_view."""
        path = self.file.currentData()
        try:
            views = self.sai.module("capture_view") if path and not self.remote() else None
        except (OSError, ImportError, AttributeError):
            views = None
        if views is None:
            return lambda record: record
        folder = Path(path).parent
        return lambda record: views.attach(record, folder) if isinstance(record, dict) and "capture" in record \
            else record

    def captured_parsed(self, record):
        """The lines of the light reading of a connection that was no HTTP (capture_view.parsed), [] for any other."""
        if not isinstance(record, dict) or not isinstance(record.get("_capture"), list):
            return []
        try:
            return self.sai.module("capture_view").parsed(record.get("protocol"), record["_capture"])
        except (OSError, ImportError, AttributeError):
            return []

    def show_details(self, record, mode):
        """RECORD (its bodies in) in the three panes: the request as MODE shows it - without the parts that have a
        pane of their own, while it is shown -, the answer, the TLS proxy's debug record. A connection that was no HTTP:
        its conversation as it went (Parsed: the light reading of its protocol, then the record)."""
        from .response_panes import show_notes, wrapped
        parsed = self.captured_parsed(record) if self.parsed.isChecked() else []
        udp = isinstance(record, dict) and record.get("event") == "udp"  # (a flow of the UDP relay, --allow-udp)
        datagrams = self.datagrams_parsed(record) if udp and self.parsed.isChecked() else None
        if isinstance(record, dict) and ("_capture" in record or "_capture_error" in record):
            record = {key: value for key, value in record.items() if key not in ("_capture", "_capture_error")} \
                if self.parsed.isChecked() else record  # (bytes: never in the JSON of the record)
        wire = self.wire_views()
        view = wire.message(record, "request") if wire is not None else None
        # (a record that holds no request - a connection refused, a DNS answer, a relayed stream: the record as it is)
        self.request_part.setVisible(view is not None and view["source"] != "none")
        if view is not None and view["source"] != "none":
            text = self.wire_text(record, wire, view, wire.PARTS[max(0, self.request_part.currentIndex())])
            show_notes(self.request_notes, self.request_facts, view["notes"])
        else:
            self.request_notes.hide()
            self.request_facts.hide()
            own = [name for name, pane in (("response", self.response), ("tls_proxy", self.proxy))
                   if not pane.isHidden()]
            request = {key: value for key, value in self.viewed(record, mode).items() if key not in own} \
                if own and isinstance(record, dict) else self.viewed(record, mode)
            if datagrams is not None:  # (a UDP flow: each datagram read - SNMP, DNS -, then the record with them)
                parsed, request = datagrams
            text = self.record_text(request)
            if parsed:
                text = "\n".join(printable_text(line) for line in parsed) + "\n\n" + text
        wrapped(self.detail, text)  # (a body of one long line: not wrapped)
        self.detail.setPlainText(text)
        views = self.answer_views()
        if views is not None:
            if not self.response.isHidden():
                self.response.pretty = self.format_json.isChecked()
                self.response.show_record(record, views, wire)
            if not self.proxy.isHidden():
                self.proxy.show_record(record, views)
        self.mark_search()

    def wire_text(self, record, wire, view, part):
        """The text of PART (all, headers, body) of the request VIEW (wire_view.message of RECORD) as shown: with Format
        JSON its body indented when it is JSON (the body as the log keeps it: no chunk framing), a cut body ending in a
        line CUT_MARK."""
        from .response_panes import CUT_MARK, cut_of, formatted_json, head_type, payload_text, shown_text
        if part == "headers":
            return shown_text(view.get("head") or "")
        body = view.get("body") or {}
        pretty = formatted_json(payload_text(record, "request", self.answer_views()), head_type(view.get("head"))) \
            if self.format_json.isChecked() and body.get("kind") == "text" else None
        text = shown_text(wire.render(view, part)) if pretty is None else shown_text(
            pretty if part == "body" or not view.get("head") else view["head"] + "\n\n" + pretty)
        if body.get("kind") in ("text", "conversation") and cut_of(view.get("notes")):
            text += "\n" + CUT_MARK
        return text

    def record_text(self, request):
        """REQUEST (the record as the view box shows it) as indented JSON; with Format JSON a body of it whose text is
        JSON is in it as that JSON, indented, in place of the string."""
        from .response_panes import formatted_json, json_value, shown_text
        bodies = []
        if self.format_json.isChecked() and isinstance(request, dict):
            request = dict(request)
            for side in ("request", "response"):
                part = request.get(side)
                body = part.get("body") if isinstance(part, dict) else None
                text = body.get("text") if isinstance(body, dict) else None
                pretty = json_value(text) if isinstance(text, str) and formatted_json(text) is not None else None
                if pretty is not None:
                    bodies.append(pretty)
                    request[side] = {**part, "body": {**body, "text": f"\0format-{len(bodies) - 1}\0"}}
        text = json.dumps(request, indent=2, ensure_ascii=True)
        for number, pretty in enumerate(bodies):
            mark = json.dumps(f"\0format-{number}\0")
            at = text.find(mark)
            if at < 0:
                continue
            line = text[text.rfind("\n", 0, at) + 1:at]
            indent = " " * (len(line) - len(line.lstrip(" ")))
            text = text[:at] + shown_text(pretty).replace("\n", "\n" + indent) + text[at + len(mark):]
        return text

    def datagrams_parsed(self, record):
        """([line], record) of a UDP flow with Parsed on: the light reading of its datagrams (datagram_view.parsed:
        SNMP's community and OIDs, DNS's question and answers), and the record with each datagram as text and read in
        place of its base64; None where this sandbox-ai has no datagram_view (an older one: the record as it is)."""
        try:
            views = self.sai.module("datagram_view")
        except (OSError, ImportError, AttributeError):
            return None
        return views.parsed(record.get("protocol"), views.turns(record)), views.parsed_record(record)

    def replay(self):
        """sandbox-ai's replay_export module (Copy as curl / Python / Ruby), None where this sandbox-ai has none."""
        try:
            return self.sai.module("replay_export")
        except (OSError, ImportError, AttributeError):
            return None

    def copy_as_state(self, record):
        """Copy as… on for a record that holds a request to send again; off, with the reason, for any other."""
        exports = self.replay()
        if exports is None:
            self.copy_state(False, tr("This sandbox-ai cannot do it yet: update it."))
            return
        if isinstance(record, dict) and isinstance(record.get("capture"), dict):
            if not isinstance(record.get("_capture"), list):
                self.copy_state(False, printable_text(record.get("_capture_error") or "") or
                                tr("The bytes of this connection are not read (yet)."))
                return
            self.copy_state(True, kinds=CAPTURE_EXPORTS)
            return
        if isinstance(record, dict) and record.get("event") == "udp":  # (its datagrams: a Python script, a hex dump)
            self.copy_state(True, kinds=UDP_EXPORTS)
            return
        try:
            exports.request_of(record)
        except ValueError:
            self.copy_state(False, tr("This record holds no HTTP request."))
            return
        self.copy_state(True)

    def copy_state(self, enabled, why=None, kinds=None):
        """Copy as… and its entries on or off (WHY: the reason, its tooltip); KINDS: only those entries on (a
        connection that was no HTTP, a UDP flow: Python and hex dump)."""
        self.copy_why = None if enabled else why
        self.copy_kinds = kinds
        widgets.set_enabled(self.copy_as, enabled, why)
        for (kind, _), action in zip(EXPORTS, self.copy_as.menu().actions()):
            action.setEnabled(enabled and (kinds is None or kind in kinds))

    def copy_entries(self):
        """The right-click menu's Copy as curl command / Python script / Ruby script: the Copy as… button's own three,
        on and off as it is, with its reason."""
        on, kinds = self.copy_as.isEnabled(), getattr(self, "copy_kinds", None)
        return [(tr(text), on and (kinds is None or kind in kinds),
                 getattr(self, "copy_why", None) if not on else
                 None if kinds is None or kind in kinds else tr("This connection was no HTTP."),
                 lambda kind=kind: self.copy_export(kind)) for kind, text in EXPORTS]

    def copy_export(self, kind):
        """The chosen request as KIND (curl, python, ruby) on the clipboard: exactly as it went over the wire, the
        credentials the proxy put in still stars (a comment names the header to fill in) - never a real secret."""
        record, exports = getattr(self, "exported", None), self.replay()
        if record is None or exports is None:
            return
        try:
            text = exports.export(record, kind)
        except ValueError as exc:
            warn(self, tr("Copy as…"), str(exc))
            return
        from .copying import copy_text
        copy_text(text)

    def answer_views(self):
        """sandbox-ai's response_view module (the answer as the panes show it), None where this sandbox-ai has none."""
        try:
            return self.sai.module("response_view")
        except (OSError, ImportError, AttributeError):
            return None

    def viewed(self, record, mode):
        """RECORD as MODE shows it (request_view: recorded, sent, upstream); as it is when this sandbox-ai has no such
        view (an older one)."""
        if mode in (None, "recorded"):
            return record
        try:
            return self.sai.module("request_view").view(record, mode)
        except (OSError, ImportError, AttributeError):
            return record


def log_summary_lines(data):
    """`sandbox-ai logs --json` in lines (escaped): the folder, refusals and their targets, the requests per host,
    pushes, the newest refusals with why."""
    data = data if isinstance(data, dict) else {}

    def pairs(value):
        return [(printable(str(entry[0]))[:300], entry[1]) for entry in value or []
                if isinstance(entry, (list, tuple)) and len(entry) == 2 and isinstance(entry[1], int)][:20]
    telemetry = data.get("telemetry") if isinstance(data.get("telemetry"), dict) else {}
    lines = [tr("Logs in {path}", path=printable(str(data.get("directory") or "?")))]
    if isinstance(data.get("denied"), int):
        lines.append(tr("Dropped by the firewall: {count}", count=data["denied"]))
    lines += [f"  {count:>6}  {target}" for target, count in pairs(data.get("targets"))]
    if isinstance(telemetry.get("requests"), int):
        lines += ["", tr("Requests: {count}", count=telemetry["requests"])]
        lines += [f"  {count:>6}  {target}" for target, count in pairs(telemetry.get("hosts"))]
    refused = pairs(telemetry.get("refused"))
    if refused:
        lines += ["", tr("Refused by the proxy:")] + [f"  {count:>6}  {target}" for target, count in refused]
    pushes = telemetry.get("pushes") if isinstance(telemetry.get("pushes"), dict) else {}
    if pushes:
        lines += ["", tr("Pushes: {ok} checked, {refused} refused", ok=int(pushes.get("ok") or 0),
                         refused=int(pushes.get("refused") or 0))]
    newest = [entry for entry in data.get("refusals") or [] if isinstance(entry, dict)][-20:]
    if newest:
        lines += ["", tr("The newest refusals:")]
        for entry in newest:
            when, what = printable(str(entry.get("time") or ""))[:19], printable(str(entry.get("what") or ""))[:200]
            lines.append(f"  {when}  {what}")
            if entry.get("reason"):
                lines.append(f"      {printable(str(entry['reason']))[:300]}")
    return lines
