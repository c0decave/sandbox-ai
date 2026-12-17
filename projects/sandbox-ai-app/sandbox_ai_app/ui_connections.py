"""The Connections page: the connections of the proxy, their filters and the log of a start."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout, QWidget,
)
from PySide6.QtCore import QSize, Qt, QTimer

from .widgets import append_rows, flow, MONO, plain_label, row_key, selected_rows, show_text, table
from . import backend, limits_text, remote_chooser as RC, widgets
from .state import choose_folder
from .files import printable, printable_text
from .i18n import tr

from .ui_common import alive, buddy, LOCAL, STATE_WAIT
from .ui_hooks import background, fill, inform, warn
from .usage_view import UsageFeed


CONNECTIONS_LIMIT = 5000  # records the Connections page keeps (backend.read_connections reads as many)
FILTER_PAUSE = 200  # ms after the last key before a filter of the Connections page is applied
REMOTE_LOG_SECONDS = 5  # between two reads of another host's connections while the Connections page follows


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


class ConnectionsPage(QWidget):
    """The connection proxy's log: every request, push and refusal. While "follow" is on and the page is
    shown, the log is read again when it changed (log_state: inode, size, time), never more often."""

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
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr("filter (host, URL, event)"))
        self.filter.setMinimumWidth(220)
        # Typing filters after a pause (FILTER_PAUSE ms), not at every key: up to CONNECTIONS_LIMIT records each time.
        self.filter_timer = QTimer(self)
        self.filter_timer.setSingleShot(True)
        self.filter_timer.setInterval(FILTER_PAUSE)
        self.filter_timer.timeout.connect(self.show_records)
        self.filter.textChanged.connect(lambda _="": self.filter_timer.start())
        self.refused = QCheckBox(tr("only refused and errors"))
        self.refused.toggled.connect(lambda _=False: self.show_records())
        self.follow = QCheckBox(tr("follow"))
        self.follow.setChecked(True)
        # How the chosen record is shown (request_view): as recorded, only what the agent sent, or as it went upstream.
        self.view_box = widgets.request_view_box(self, lambda _=0: self.details())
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
        self.filter.setAccessibleName(tr("Filter"))
        widgets.compact_combo(self.directory, 30)  # long log folders: elided here, whole in the list
        layout.addWidget(flow(buddy(tr("Logs"), self.directory), self.directory, browse, self.run_label, self.file,
                              self.filter, self.refused, self.follow, self.view_box, self.show_response, self.show_proxy,
                              self.summary_button))
        self.remote_note = plain_label(role="secondary")
        self.remote_note.hide()
        layout.addWidget(self.remote_note)
        # An --llm provider whose credits are used up (the proxy told the agent: HTTP 402): named here, not only a row
        self.credits_note = plain_label(selectable=True)
        self.credits_note.setAccessibleName(tr("Credits used up"))
        self.credits_note.hide()
        layout.addWidget(self.credits_note)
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
        widgets.list_menu(self.table, self.certificate_menu_entries)  # (a refused certificate: the lifts, then Copy)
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
        split.addWidget(self.panes)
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
        self.view_box.setVisible(not remote)  # (a host's events hold no request to show)
        self.show_response.setVisible(not remote)  # (nor an answer)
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
        self.remote_note.setText(tr("Asking {host}…", host=self.hosts.label(host)))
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
        self.remote_note.setText(tr("{host}: no answer", host=self.hosts.label(host)) + f" ({printable_text(error)[:300]})"
                                 if error is not None else self.remote_text())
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
            inform(self, title, tr("Choose a log folder first (a start whose project is not known has none here)."),
                   modal=False)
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
        if self.remote():  # a folder on that host: chosen from its folders (remote_chooser)
            path = RC.choose_folder(self, self.hosts.host(), tr("Log folder"), "logs", sai=self.sai)
            ok = bool(path)
            if ok and backend.valid_directory(path):
                kind = "--log-dir" if "/sandbox-ai/logs/" in path or path.rstrip("/").endswith("/logs") else "--project"
                entry = self.typed_source([kind, path])
                if entry[1] not in [e[1] for e in self.remote_sources]:
                    self.remote_sources.append(entry)
                self.fill_remote_sources(entry[1])
            elif ok and path:
                warn(self, tr("Log folder"), tr("Not an absolute path: {path}", path=printable(path)), modal=False)
            return
        path = choose_folder(self, tr("Log folder"), "logs")
        if path:
            self.refresh_directories(select=path)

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
        self.response.setVisible(self.show_response.isChecked() and not remote)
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
            self.detail.setPlainText(tr("{host}: no answer", host=self.hosts.label(key[1])) +
                                     f" ({printable_text(error)[:500]})")
            return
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
            self.detail.setPlainText(tr("Cannot read {path}: {error}", path=printable(path), error=printable_text(error)))
            return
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
        row is made once (row_cache, by key): filtering again only compares texts."""
        text = self.filter.text().lower()
        refused = self.refused.isChecked()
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
            if refused and not bad:
                continue
            if text and text not in lowered:
                continue
            shown.append((row, record, bad, key))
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
        if record is None:
            self.response.clear()
            self.proxy.clear()
            return
        shown, left = backend.with_bodies(record, self.records)
        mode = self.view_box.currentData()
        self.show_details(shown, mode)
        path = self.file.currentData()
        self.detail_token = getattr(self, "detail_token", 0) + 1
        if not left or not path or self.remote():
            return
        token = self.detail_token

        def found(result, error):
            if alive(self) and token == self.detail_token and error is None and result is not None:
                self.show_details(result[0], mode)
        background(lambda: backend.with_bodies(record, (), path), owner=self, timeout=60, done=found)

    def show_details(self, record, mode):
        """RECORD (its bodies in) in the three panes: the request as MODE shows it - without the parts that have a
        pane of their own, while it is shown -, the answer, the TLS proxy's debug record."""
        own = [name for name, pane in (("response", self.response), ("tls_proxy", self.proxy))
               if not pane.isHidden()]
        request = {key: value for key, value in self.viewed(record, mode).items() if key not in own} \
            if own and isinstance(record, dict) else self.viewed(record, mode)
        text = json.dumps(request, indent=2, ensure_ascii=True)
        from .response_panes import wrapped
        wrapped(self.detail, text)  # (a body of one long line: not wrapped)
        self.detail.setPlainText(text)
        views = self.answer_views()
        if views is not None:
            if not self.response.isHidden():
                self.response.show_record(record, views)
            if not self.proxy.isHidden():
                self.proxy.show_record(record, views)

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
