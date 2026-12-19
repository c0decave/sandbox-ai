"""The Connections page: the connections of the proxy, their filters and the log of a start."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QMenu, QTextEdit

from .widgets import append_rows, flow, MONO, plain_label, row_key, selected_rows, show_text, table
from . import backend, limits_text, remote_chooser as RC, widgets
from .state import choose_folder
from .files import printable, printable_text
from .i18n import N_, tr

from .ui_common import alive, buddy, LOCAL, STATE_WAIT
from .ui_hooks import background, fill, inform, warn
from .usage_view import UsageFeed


CONNECTIONS_LIMIT = 5000  # records the Connections page keeps (backend.read_connections reads as many)
FILTER_PAUSE = 200  # ms after the last key before a filter of the Connections page is applied
REMOTE_LOG_SECONDS = 5  # between two reads of another host's connections while the Connections page follows
SEARCH_MARKS_MOST = 2000  # matches of the search marked in the panes of one record
EXPORTS = (("curl", N_("Copy as curl command")), ("python", N_("Copy as Python script")),
           ("ruby", N_("Copy as Ruby script")), ("hex", N_("Copy as hex dump")))
CAPTURE_EXPORTS = ("python", "hex")  # what a connection that was no HTTP can be copied as (capture_view.py)
UDP_EXPORTS = ("python", "hex")  # and a UDP flow of the UDP relay (datagram_view.py)
METHODS = ("", "GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "CONNECT")
OUTCOMES = (("", N_("any outcome")), ("allowed", N_("allowed")), ("refused", N_("refused")),
            ("asked", N_("asked")), ("pentest-all", N_("passed by pentest-all")), ("error", N_("error")))


def utf16_offsets(text):
    """A function from a position in TEXT (code points) to the text edit's (UTF-16 units): the same unless TEXT has a
    character beyond the BMP (an emoji counts two there)."""
    if all(ord(ch) < 0x10000 for ch in text):
        return lambda index: index
    return lambda index: len(text[:index].encode("utf-16-le")) // 2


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
        # The request and its answer as they went over the wire (wire_view), unless Parsed is on: sandbox-ai's own
        # representation, and how it is shown (request_view): as recorded, only what the agent sent, or as it went upstream.
        self.parsed = QCheckBox(tr("Parsed"))
        self.parsed.setToolTip(tr("Show sandbox-ai's own representation of the request and its answer (the record as "
                                  "parsed: headers as a list, the body decoded and indented, sandbox-ai's own fields) "
                                  "instead of the bytes as they went over the wire"))
        self.view_box = widgets.request_view_box(self, lambda _=0: self.details())
        self.view_box.hide()  # (its views are of the parsed record: offered with Parsed on)
        self.parsed.toggled.connect(lambda _=False: self.parsed_changed())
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
                              self.filter, self.refused, self.follow, self.parsed, self.view_box, self.show_response,
                              self.show_proxy,
                              self.summary_button))
        self.build_search(layout)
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
        # Copy as curl / Python / Ruby (the button's menu), a refused certificate's lifts, then Copy
        widgets.list_menu(self.table, lambda: [*self.copy_entries(), None, *self.certificate_menu_entries()])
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
        self.request_notes = plain_label(role="secondary", selectable=True)  # (what is not shown byte for byte, and why)
        self.request_notes.hide()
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

    # -- the filters and the search (conn_filter.py) --

    def build_search(self, layout):
        """The row of filters (host, method, status, outcome, content type, size, time; combinable, applied after
        FILTER_PAUSE as the text filter, cleared with one button) and the row of the search: over the wire message of
        request and answer, case and regular expression on request, its matches marked in the panes (next, previous, a
        count), the table narrowed to the records that hold it - those searched in a thread."""
        def line(placeholder, tip, width=110):
            edit = QLineEdit()
            edit.setPlaceholderText(placeholder)
            edit.setToolTip(tip)
            edit.setAccessibleName(placeholder)
            edit.setMaximumWidth(width * 2)
            edit.setMinimumWidth(width)
            edit.textChanged.connect(lambda _="": self.filter_timer.start())
            return edit
        self.f_host = line(tr("host"), tr("Only requests to this host; *.example.org: it and every name below it"), 140)
        self.f_method = QComboBox()
        self.f_method.setEditable(True)
        self.f_method.addItems(list(METHODS))
        self.f_method.lineEdit().setPlaceholderText(tr("method"))
        self.f_method.setAccessibleName(tr("Method"))
        self.f_method.setToolTip(tr("Only requests of this method"))
        self.f_method.editTextChanged.connect(lambda _="": self.filter_timer.start())
        self.f_status = line(tr("status"), tr("Only answers of this status: 404, a class like 4xx, none (no answer) or "
                                              "refused; several with commas"), 90)
        self.f_outcome = QComboBox()
        for data, text in OUTCOMES:
            self.f_outcome.addItem(tr(text), data)
        self.f_outcome.setAccessibleName(tr("Outcome"))
        self.f_outcome.setToolTip(tr("Only requests the proxy let through, refused, asked a human about, let through "
                                     "because of pentest-all, or that ended in an error"))
        self.f_outcome.currentIndexChanged.connect(lambda _=0: self.show_records())
        self.f_type = line(tr("content type"), tr("Only answers whose media type holds this (image, json …)"), 100)
        self.f_min = line(tr("min. size"), tr("Only requests of at least this many bytes in and out (10k, 2M)"), 70)
        self.f_max = line(tr("max. size"), tr("Only requests of at most this many bytes in and out (10k, 2M)"), 70)
        self.f_protocol = line(tr("protocol"), tr("Only connections that spoke this protocol: http, tls, postgres, mysql, "
                                                  "redis, smtp, ssh, tcp …; several with commas"), 90)
        self.f_since = line(tr("from"), tr("Only requests from this time on: 10:15, 2026-12-19, 2026-12-19T10:15"), 80)
        self.f_until = line(tr("to"), tr("Only requests up to this time: 10:15, 2026-12-19, 2026-12-19T10:15"), 80)
        self.clear_filters = QPushButton(tr("Clear filters"))
        self.clear_filters.setToolTip(tr("Show every request again: all filters emptied"))
        self.clear_filters.clicked.connect(lambda _=False: self.clear_all_filters())
        self.filter_widgets = (self.f_host, self.f_status, self.f_type, self.f_min, self.f_max, self.f_since,
                               self.f_until, self.f_protocol)
        layout.addWidget(flow(self.f_host, self.f_method, self.f_status, self.f_outcome, self.f_protocol, self.f_type,
                              self.f_min, self.f_max, self.f_since, self.f_until, self.clear_filters))
        self.filter_note = plain_label(selectable=True)
        self.filter_note.hide()
        layout.addWidget(self.filter_note)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("search in requests and answers"))
        self.search.setAccessibleName(tr("Search in requests and answers"))
        self.search.setToolTip(tr("Search the whole message of each request and its answer as it went over the wire: "
                                  "the request line, the headers, the bodies as logged"))
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(220)
        self.search_case = QCheckBox(tr("Aa"))
        self.search_case.setToolTip(tr("Upper and lower case differ"))
        self.search_case.setAccessibleName(tr("Match case"))
        self.search_regex = QCheckBox(tr(".*"))
        self.search_regex.setToolTip(tr("The search is a regular expression"))
        self.search_regex.setAccessibleName(tr("Regular expression"))
        self.search_only = QCheckBox(tr("only matching"))
        self.search_only.setToolTip(tr("Show only the requests whose request or answer holds the search"))
        self.search_previous = QPushButton(tr("Previous"))
        self.search_next = QPushButton(tr("Next"))
        self.search_previous.clicked.connect(lambda _=False: self.step_search(-1))
        self.search_next.clicked.connect(lambda _=False: self.step_search(1))
        self.search_count = QLabel("")
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(FILTER_PAUSE)
        self.search_timer.timeout.connect(self.apply_search)
        self.search.textChanged.connect(lambda _="": self.search_timer.start())
        self.search.returnPressed.connect(lambda: self.step_search(1))
        for box in (self.search_case, self.search_regex, self.search_only):
            box.toggled.connect(lambda _=False: self.apply_search())
        layout.addWidget(flow(self.search, self.search_case, self.search_regex, self.search_only, self.search_previous,
                              self.search_next, self.search_count))
        self.search_hits, self.search_hits_spec, self.search_job, self.search_token = {}, None, None, 0
        self.search_found, self.search_at = [], -1

    def keep_search_state(self, s):
        """The filters and the search, kept in the app's state S (register_page_state)."""
        for name, edit in (("host", self.f_host), ("status", self.f_status), ("type", self.f_type),
                           ("min", self.f_min), ("max", self.f_max), ("since", self.f_since), ("until", self.f_until),
                           ("protocol", self.f_protocol), ("method", self.f_method.lineEdit()), ("search", self.search)):
            s.text(f"connections-f-{name}", edit)
        s.choice("connections-f-outcome", self.f_outcome)
        for name, box in (("case", self.search_case), ("regex", self.search_regex), ("only", self.search_only)):
            s.check(f"connections-search-{name}", box)

    def clear_all_filters(self):
        for edit in self.filter_widgets:
            edit.blockSignals(True)
            edit.clear()
            edit.blockSignals(False)
        self.f_method.blockSignals(True)
        self.f_method.setEditText("")
        self.f_method.blockSignals(False)
        self.f_outcome.blockSignals(True)
        self.f_outcome.setCurrentIndex(0)
        self.f_outcome.blockSignals(False)
        self.filter.clear()
        self.show_records()

    def finder(self):
        """sandbox-ai's conn_filter module, None where this sandbox-ai has none (an older one: no filters)."""
        try:
            return self.sai.module("conn_filter")
        except (OSError, ImportError, AttributeError):
            return None

    def current_filters(self):
        """The filters as given (conn_filter.Filters), None when none is: a wrong one is said and left out."""
        found = self.finder()
        if found is None:
            return None
        given = {"host": self.f_host.text(), "method": self.f_method.currentText(), "status": self.f_status.text(),
                 "outcome": self.f_outcome.currentData() or "", "content_type": self.f_type.text(),
                 "min_size": self.f_min.text(), "max_size": self.f_max.text(), "since": self.f_since.text(),
                 "until": self.f_until.text(), "protocol": self.f_protocol.text()}
        good, wrong = {}, []
        for key, value in given.items():
            if not str(value).strip():
                continue
            try:
                found.Filters(**{key: value})
            except ValueError as exc:
                wrong.append(str(exc))
                continue
            except TypeError:  # (an older sandbox-ai: no such filter)
                wrong.append(tr("This sandbox-ai cannot filter by {what} yet: update it.", what=key))
                continue
            good[key] = value
        widgets.set_notice(self.filter_note, "\n".join(printable(text) for text in wrong), "warn" if wrong else None)
        self.filter_note.setVisible(bool(wrong))
        filters = found.Filters(**good)
        return None if filters.empty else filters

    def active_search(self):
        """(conn_filter.Search or None, the error of a wrong regular expression or None)."""
        found = self.finder()
        if found is None or not self.search.text():
            return None, None
        try:
            return found.Search(self.search.text(), regex=self.search_regex.isChecked(),
                                case=self.search_case.isChecked()), None
        except ValueError as exc:
            return None, str(exc)

    def apply_search(self):
        """The search as given now: its matches marked in the chosen record's panes, and - with only matching - the
        records that hold it looked for in a thread (the table then shows those)."""
        self.search_timer.stop()
        search, error = self.active_search()
        spec = (self.search.text(), self.search_regex.isChecked(), self.search_case.isChecked())
        narrowing = search is not None and self.search_only.isChecked()
        if narrowing and spec != self.search_hits_spec:
            self.search_hits, self.search_hits_spec = {}, spec
            self.search_token += 1
            token, snapshot = self.search_token, list(enumerate(self.records, self.base))
            self.search_job = token

            captured = self.captured_reader()

            def look():  # (a connection that was no HTTP: its captured bytes are searched too)
                return {key: search.hits(captured(record)) for key, record in snapshot}
            background(look, owner=self, timeout=600,
                       done=lambda found, failed: alive(self) and self.searched(token, spec, found, failed))
        elif not narrowing:
            self.search_job = None
            self.search_token += 1
        self.show_records()
        self.mark_search(search, error)

    def searched(self, token, spec, found, error):
        if token != self.search_token:
            return  # (another search began meanwhile)
        self.search_job = None
        if error is None and isinstance(found, dict) and spec == self.search_hits_spec:
            self.search_hits.update(found)
        self.show_records()

    def search_narrowing(self):
        search, _ = self.active_search()
        return search if search is not None and self.search_only.isChecked() else None

    def search_edits(self):
        """The text panes the search marks in: the request, and the answer's All, Headers and Body (Body not while the
        Response pane's own search is used)."""
        edits = [self.detail]
        if not self.response.isHidden():
            edits += [self.response.all, self.response.headers]
            if not self.response.search.text():
                edits.append(self.response.text)
        return edits

    def mark_search(self, search=None, error=None):
        """Every match of the search marked in the panes of the chosen record; the first one chosen."""
        if search is None and error is None:
            search, error = self.active_search()
        self.search_found, self.search_at = [], -1
        colour = QColor(255, 140, 0, 110)
        for edit in self.search_edits():
            selections = []
            if search is not None:
                text = edit.toPlainText()
                place = utf16_offsets(text)
                for start, end in search.spans(text, SEARCH_MARKS_MOST - len(self.search_found)):
                    cursor = QTextCursor(edit.document())
                    cursor.setPosition(place(start))
                    cursor.setPosition(place(end), QTextCursor.MoveMode.KeepAnchor)
                    selection = QTextEdit.ExtraSelection()
                    selection.cursor, selection.format = cursor, QTextCharFormat()
                    selection.format.setBackground(colour)
                    selections.append(selection)
                    self.search_found.append((edit, cursor))
            edit.setExtraSelections(selections)
        self.search_count.setToolTip(widgets.safe_tooltip(printable_text(error)) if error else "")
        if error:
            self.search_count.setText(tr("not a regular expression"))
        elif search is None:
            self.search_count.setText("")
        elif not self.search_found:
            self.search_count.setText(tr("none found"))
        else:
            self.step_search(0)

    def step_search(self, step):
        """The next (STEP 1), previous (-1) or first (0) match of the search, shown in its pane (round at the ends)."""
        if not self.search_found:
            return
        self.search_at = 0 if step == 0 or self.search_at < 0 else (self.search_at + step) % len(self.search_found)
        edit, cursor = self.search_found[self.search_at]
        if edit is not self.detail:
            index = self.response.tabs.indexOf(edit)
            self.response.tabs.setCurrentIndex(index if index >= 0 else self.response.body_tab)
        edit.setTextCursor(cursor)
        edit.ensureCursorVisible()
        self.search_count.setText(tr("{at} of {count}", at=self.search_at + 1, count=len(self.search_found)) +
                                  ("+" if len(self.search_found) >= SEARCH_MARKS_MOST else ""))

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
        self.parsed.setVisible(not remote)  # (a host's events hold no request to show)
        self.view_box.setVisible(not remote and self.parsed.isChecked())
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

    def parsed_changed(self):
        """Parsed on: sandbox-ai's own representation (and the views of it); off: the wire. Shown again for the chosen
        record."""
        self.view_box.setVisible(self.parsed.isChecked() and not self.remote())
        self.details()

    def wire_views(self):
        """sandbox-ai's wire_view module where the wire is shown (Parsed off, this machine's log), else None (an older
        sandbox-ai has none: the parsed record, as before)."""
        if self.parsed.isChecked() or self.remote():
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
        filters, narrowing = self.current_filters(), self.search_narrowing()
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
            if filters is not None and not filters.matches(record):
                continue
            if narrowing is not None:
                hit = self.search_hits.get(key)
                if hit is None:
                    if self.search_job is not None:
                        continue  # (being searched in a thread: shown once it is known)
                    hit = self.search_hits[key] = narrowing.hits(record)  # (a record appended since: one at a time)
                if not hit:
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
        self.exported = None
        if record is None or len(rows) != 1:
            self.copy_state(False, tr("Choose one request."))
        if record is None:
            self.response.clear()
            self.proxy.clear()
            self.request_notes.hide()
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
        if not (left or captured) or not path or self.remote():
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
        from .response_panes import note_text, shown_text, wrapped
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
            text = shown_text(wire.render(view, wire.PARTS[max(0, self.request_part.currentIndex())]))
            notes = [note_text(note) for note in view["notes"]]
            self.request_notes.setText("\n".join(notes))
            self.request_notes.setVisible(bool(notes))
        else:
            self.request_notes.hide()
            own = [name for name, pane in (("response", self.response), ("tls_proxy", self.proxy))
                   if not pane.isHidden()]
            request = {key: value for key, value in self.viewed(record, mode).items() if key not in own} \
                if own and isinstance(record, dict) else self.viewed(record, mode)
            if datagrams is not None:  # (a UDP flow: each datagram read - SNMP, DNS -, then the record with them)
                parsed, request = datagrams
            text = json.dumps(request, indent=2, ensure_ascii=True)
            if parsed:
                text = "\n".join(printable_text(line) for line in parsed) + "\n\n" + text
        wrapped(self.detail, text)  # (a body of one long line: not wrapped)
        self.detail.setPlainText(text)
        views = self.answer_views()
        if views is not None:
            if not self.response.isHidden():
                self.response.show_record(record, views, wire)
            if not self.proxy.isHidden():
                self.proxy.show_record(record, views)
        self.mark_search()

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
