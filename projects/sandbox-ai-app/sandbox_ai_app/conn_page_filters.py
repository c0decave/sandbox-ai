"""The filters and the search of the Connections page (ConnectionsPage takes them as ConnectionFilters).

One bar (0.2.86): a text - words that must all be in the row, -word or !word hides the rows with it, a pattern with *
matches the host (*.example.org), host:NAME is that host - then Outcome (with Problems: the red and amber rows, which
replaced "only refused and errors"), Method, Status, Kind; More filters folds out protocol, content type, size and time
(each a range in one field). A line above the table says how many of the records are shown, names each active filter as
a chip that removes it, and has Reset filters; the follow box sits at its end. The search in requests and answers is a
row of its own: it marks its matches in the panes, names its scope (this request, the requests found), steps across the
requests (Next, F3), and with only matching narrows the table - searched in a thread.

Text edits filter after FILTER_PAUSE, a combo at once; each record's row is made once (ConnectionsPage.rows: its row
cache), so filtering again compares texts. The record filters are sandbox-ai's conn_filter module (the CLI's and the
web's too); what is the app's own here: the text, Problems (the rows' own colour) and the method (the Method column).
"""
from __future__ import annotations

import fnmatch
import re

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QShortcut, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextEdit, QToolButton, QWidget,
)

from . import widgets
from .files import printable, printable_text
from .host_choice import LOCAL
from .i18n import N_, tr
from .ui_common import alive
from .ui_hooks import background
from .widgets import flow, row_key, selected_rows

FILTER_PAUSE = 200  # ms after the last key before a text filter (or the search) is applied
SEARCH_MARKS_MOST = 2000  # matches of the search marked in the panes of one record
METHODS = ("", "GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "CONNECT")
STATUSES = ("", "2xx", "3xx", "4xx", "5xx", "none")
STATUS_WORD = re.compile(r"^(?:[1-5][0-9]{2}|[1-5]xx|none)$", re.I)
OUTCOMES = (("", N_("any outcome")), ("problems", N_("problems (refused, errors, failed)")),
            ("allowed", N_("allowed")), ("refused", N_("refused")), ("asked", N_("asked")),
            ("pentest-all", N_("passed by pentest-all")), ("error", N_("error")))
KINDS = (("", N_("any kind")), ("http", N_("HTTP requests")), ("connection", N_("connections")),
         ("tcp", N_("TCP captures (no HTTP)")), ("udp", N_("UDP flows")), ("dns", N_("DNS")))
FIELD_NAMES = {"status": N_("Status"), "outcome": N_("Outcome"), "kind": N_("Kind"), "protocol": N_("Protocol"),
               "content_type": N_("Content type"), "size": N_("Size"), "time": N_("Time")}  # (as their labels say)
TERM = re.compile(r'([-!]?)(?:"([^"]*)"|(\S+))')
WRONG = {  # what a wrong value of each field is told with (its tooltip, the field red)
    "status": N_("Not a status: a number (404), a class (4xx) or none, several with commas. Refusals: Outcome."),
    "size": N_("Not a size range: 10k-2M, 10k-, -2M, >10k, <2M."),
    "time": N_("Not a time range: 10:15-11:00, 10:15-, -11:00, 2026-12-19, 2026-12-19T10:00-2026-12-19T12:00."),
    "protocol": N_("Not a protocol: http, tls, postgres, redis, smtp, ssh, tcp …; several with commas."),
    "content_type": N_("Not a content type: image, json, text/html …"),
    "kind": N_("This kind is not known to this sandbox-ai: update it."),
    "outcome": N_("This outcome is not known to this sandbox-ai: update it."),
}
UPDATE_SAYS = ("kind", "outcome")  # (the wrong values an update of sandbox-ai fixes: Update beside the filters)


def parse_terms(text):
    """[(hide, kind, value)] of the filter text: kind "text" (a part of the row, lower case), "glob" (a pattern with * or
    ?: the host, or the row), "host" (host:NAME: that host, or a pattern); HIDE: -word or !word."""
    terms = []
    for sign, quoted, word in TERM.findall(str(text)):
        value = quoted if quoted else word
        if not value:
            continue
        lowered = value.lower()
        if not quoted and lowered.startswith("host:") and len(lowered) > 5:
            terms.append((bool(sign), "host", lowered[5:]))
        elif not quoted and ("*" in lowered or "?" in lowered):
            terms.append((bool(sign), "glob", lowered))
        else:
            terms.append((bool(sign), "text", lowered))
    return terms


def host_pattern_matches(pattern, host):
    """HOST is PATTERN: the name itself, or with * a pattern (*.example.org: it and every name below it)."""
    if "*" in pattern or "?" in pattern:
        return (pattern.startswith("*.") and host == pattern[2:]) or fnmatch.fnmatchcase(host, pattern)
    return host == pattern


class TextPlan:
    """The filter text, prepared once per fill: matches(lowered row text, record)."""

    def __init__(self, text, host_of):
        self.terms = parse_terms(text)
        self.host_of = host_of
        self.globs = {value: re.compile(fnmatch.translate(f"*{value}*"), re.S) for _, kind, value in self.terms
                      if kind == "glob"}

    def matches(self, lowered, record):
        host = None
        for hide, kind, value in self.terms:
            if kind == "text":
                found = value in lowered
            else:
                if host is None:
                    host = self.host_of(record)
                found = host_pattern_matches(value, host) if kind == "host" else \
                    host_pattern_matches(value, host) or bool(self.globs[value].match(lowered))
            if found == hide:
                return False
        return True


class EscapeClears(QObject):
    """Esc in a field of the filters or the search empties it (and nothing else); in an empty one it goes on."""

    def eventFilter(self, watched, event):  # noqa: N802
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape and \
                event.modifiers() == Qt.KeyboardModifier.NoModifier and isinstance(watched, QLineEdit) and watched.text():
            watched.clear()
            return True
        return False


def pair(label, field):
    """LABEL and FIELD as one item of a row that wraps: they stay together."""
    holder = QWidget()
    row = QHBoxLayout(holder)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(4)
    row.addWidget(label)
    row.addWidget(field, 1)
    return holder


def labelled(text, field):
    """TEXT (a buddy label: a screen reader names FIELD by it) and FIELD, kept together (pair)."""
    label = QLabel(text)
    label.setBuddy(field)
    if not field.accessibleName():
        field.setAccessibleName(text)
    return pair(label, field)


class ConnectionFilters:
    """The filters and the search of ConnectionsPage (see the module's text)."""

    # -- made --

    def build_filters(self, layout):
        """The filter bar, More filters (folded) and the search row into LAYOUT; build_status gives the line above the
        table (the count, the chips, Reset filters)."""
        self.filter_timer = QTimer(self)
        self.filter_timer.setSingleShot(True)
        self.filter_timer.setInterval(FILTER_PAUSE)
        self.filter_timer.timeout.connect(self.show_records)
        self.escape = EscapeClears(self)

        def edit(placeholder, tip, width):
            field = QLineEdit()
            field.setPlaceholderText(placeholder)
            field.setToolTip(tip)
            field.setProperty("plain_tip", tip)
            field.setClearButtonEnabled(True)
            field.setMinimumWidth(width)
            field.setMaximumWidth(width * 2)
            field.textChanged.connect(lambda _="": self.filter_timer.start())
            field.installEventFilter(self.escape)
            return field

        def combo(entries, name, tip):
            box = QComboBox()
            for data, text in entries:
                box.addItem(tr(text), data)
            box.setAccessibleName(name)
            box.setToolTip(tip)
            box.setProperty("plain_tip", tip)  # (mark_field: the tooltip again once its value is right)
            widgets.compact_combo(box, 14)  # (the popup shows each entry whole)
            box.currentIndexChanged.connect(lambda _=0: self.refilter())
            return box

        def editable(items, placeholder, name, tip, width):
            box = QComboBox()
            box.setEditable(True)
            box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            box.addItems(list(items))
            box.lineEdit().setPlaceholderText(placeholder)
            box.lineEdit().setClearButtonEnabled(True)
            box.lineEdit().installEventFilter(self.escape)
            box.setAccessibleName(name)
            box.setToolTip(tip)
            box.setProperty("plain_tip", tip)
            box.setMinimumWidth(width)
            box.editTextChanged.connect(lambda _="": self.filter_timer.start())
            return box

        self.filter = edit(tr("host, URL or text"), tr(
            "Only the rows that hold every word (in any column); -word or !word: without the rows that hold it; "
            "*.example.org: that host and every name below it; host:NAME: that host; \"two words\" together. "
            "Ctrl+L"), 260)
        self.filter.setMaximumWidth(16777215)
        self.f_outcome = combo(OUTCOMES, tr("Outcome"), tr(
            "Only requests the proxy let through, refused, asked a human about, let through because of pentest-all, "
            "or that ended in an error"))
        self.f_method = editable(METHODS, tr("any"), tr("Method"), tr(
            "Only requests of this method; a connection that was no HTTP: its protocol (as the Method column shows "
            "it); several with commas"), 100)
        self.f_status = editable(STATUSES, tr("any"), tr("Status"), tr(
            "Only answers of this status: 404, a class like 4xx, none (no answer); several with commas"), 90)
        self.f_kind = combo(KINDS, tr("Kind"), tr(
            "Only HTTP requests, connections (TLS, TCP, their refusals), connections that were no HTTP (their bytes "
            "captured), UDP flows (QUIC too) or DNS"))
        self.more_filters = widgets.disclosure(QToolButton())  # (an arrow, never stuck pressed)
        self.more_filters.setToolTip(tr("Protocol, content type, size and time"))
        self.more_filters.toggled.connect(lambda on: self.more_toggled(on))
        self.f_protocol = edit(tr("http, redis …"), tr(
            "Only connections that spoke this protocol: http, tls, postgres, mysql, redis, smtp, ssh, tcp …; several "
            "with commas"), 90)
        self.f_type = edit(tr("image, json …"), tr("Only answers whose media type holds this (image, json …)"), 90)
        self.f_size = edit(tr("10k-2M"), tr(
            "Only requests of this many bytes in and out together: 10k-2M, 10k-, -2M, >10k, <2M"), 90)
        self.f_time = edit("10:15-11:00", tr(
            "Only requests of this time: 10:15-11:00, 10:15-, -11:00, 2026-12-19, 2026-12-19T10:00-2026-12-19T12:00 "
            "(a time of day: the first such time from the log's start on, also past midnight)"), 110)
        self.size_tip = self.f_size.toolTip()
        self.more_fields = {"protocol": self.f_protocol, "content_type": self.f_type, "size": self.f_size,
                            "time": self.f_time}
        self.filter_label = QLabel(tr("Filter"))
        self.filter_label.setBuddy(self.filter)
        self.filter.setAccessibleName(tr("Filter"))
        self.filter_bar = flow(pair(self.filter_label, self.filter), self.f_outcome, labelled(tr("Method"), self.f_method),
                               labelled(tr("Status"), self.f_status), self.f_kind, self.more_filters)
        layout.addWidget(self.filter_bar)
        self.more_row = flow(labelled(tr("Protocol"), self.f_protocol), labelled(tr("Content type"), self.f_type),
                             labelled(tr("Size"), self.f_size), labelled(tr("Time"), self.f_time))
        self.more_row.hide()
        layout.addWidget(self.more_row)
        self.build_search(layout)
        self.more_toggled(False)

    def build_search(self, layout):
        """The search row: over the wire message of request and answer, case and regular expression on request, its
        matches marked in the panes (next, previous, across the requests), with only matching the table narrowed to
        the records that hold it - those searched in a thread."""
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("search in requests and answers"))
        self.search.setAccessibleName(tr("Search in requests and answers"))
        self.search.setToolTip(tr("Search the whole message of each request and its answer as it went over the wire: "
                                  "the request line, the headers, the bodies as logged"))
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(220)
        self.search.installEventFilter(self.escape)

        def toggle(text, name, tip):
            button = QCheckBox(text)  # (a check box: on or off at a glance, never a button stuck pressed)
            button.setAccessibleName(name)
            button.setToolTip(tip)
            button.toggled.connect(lambda _=False: self.apply_search())
            return button
        self.search_case = toggle(tr("Aa"), tr("Match case"), tr("Upper and lower case differ"))
        self.search_regex = toggle(tr(".*"), tr("Regular expression"), tr("The search is a regular expression"))
        self.search_only = QCheckBox(tr("only matching"))
        self.search_only.setToolTip(tr("Show only the requests whose request or answer holds the search"))
        self.search_only.toggled.connect(lambda _=False: self.apply_search())
        self.search_previous = QPushButton(tr("Previous"))
        self.search_previous.setToolTip(tr("The match before, in this request or the requests above (Shift+F3)"))
        self.search_next = QPushButton(tr("Next"))
        self.search_next.setToolTip(tr("The next match, in this request or the requests below (F3)"))
        self.search_previous.clicked.connect(lambda _=False: self.step_search(-1))
        self.search_next.clicked.connect(lambda _=False: self.step_search(1))
        self.search_count = QLabel("")
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(FILTER_PAUSE)
        self.search_timer.timeout.connect(self.apply_search)
        self.search.textChanged.connect(lambda _="": self.search_timer.start())
        self.search.returnPressed.connect(lambda: self.step_search(1))
        self.search_label = QLabel(tr("Search"))
        self.search_label.setBuddy(self.search)
        self.search_row = flow(self.search_label, self.search, self.search_case, self.search_regex, self.search_only,
                               self.search_previous, self.search_next, self.search_count)
        layout.addWidget(self.search_row)
        self.search_hits, self.search_hits_spec, self.search_job, self.search_token = {}, None, None, 0
        self.search_found, self.search_at, self.search_from_end = [], -1, False
        self.shown_chips = None

    def build_status(self, layout, follow):
        """The line above the table: "N of M shown", a chip per active filter, Reset filters; FOLLOW at its end."""
        self.count_label = QLabel("")
        self.count_label.setAccessibleName(tr("Connections shown"))
        self.chip_flow = flow()
        self.clear_filters = QPushButton(tr("Reset filters"))
        self.clear_filters.setToolTip(tr("Show every connection again: every filter emptied, only matching off"))
        self.clear_filters.clicked.connect(lambda _=False: self.clear_all_filters())
        self.clear_filters.setEnabled(False)
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(self.count_label)
        line.addWidget(self.chip_flow, 1)
        # (a filter this sandbox-ai cannot apply yet: its update here, then the filters again - audit r8 A8-12)
        from . import update_offer
        self.filter_update = update_offer.UpdateButton(self, then=self.filters_updated, parent=row)
        line.addWidget(self.filter_update)
        line.addWidget(self.clear_filters)
        line.addWidget(follow)
        self.status_row = row
        layout.addWidget(row)
        self.shortcuts()

    def shortcuts(self):
        """Ctrl+F the search, Ctrl+L and Ctrl+Shift+F the filter, F3 and Shift+F3 the next and previous match - while
        the page (or a field of it) has the focus."""
        def focus(field):
            field.setFocus(Qt.FocusReason.ShortcutFocusReason)
            field.selectAll()
        for keys, action in ((QKeySequence.StandardKey.Find, lambda: focus(self.search)),
                             ("Ctrl+L", lambda: focus(self.filter)), ("Ctrl+Shift+F", lambda: focus(self.filter)),
                             ("F3", lambda: self.step_search(1)), ("Shift+F3", lambda: self.step_search(-1))):
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(action)

    def filter_controls(self):
        """Every control of the filter bar, More filters, the search row and the status line (the layout tests)."""
        rows = (self.filter_bar, self.more_row, self.search_row, self.status_row)
        found = []
        for row in rows:
            found += [child for child in row.findChildren(QWidget)
                      if isinstance(child, (QLineEdit, QComboBox, QToolButton, QPushButton, QCheckBox, QLabel))
                      and not isinstance(child.parent(), (QComboBox, QLineEdit))]  # (not a field's own parts)
        return found

    def more_toggled(self, on):
        self.more_row.setVisible(bool(on))  # (the arrow: widgets.disclosure)
        self.more_count()

    def more_count(self):
        count = sum(1 for field in self.more_fields.values() if field.text().strip())
        self.more_filters.setText(tr("More filters") + (f" ({count})" if count else ""))

    # -- remembered --

    def keep_search_state(self, s):
        """The filters and the search, kept in the app's state S (register_page_state); 0.2.85's keys taken over: "only
        refused and errors" as Outcome › Problems, the host field into the text (host:NAME), the sizes and times into
        one range each, the status "refused" as Outcome › refused."""
        texts, checks = s.section("texts"), s.section("checks")
        old = {name: texts.pop(f"connections-f-{name}", "") for name in ("host", "min", "max", "since", "until")}
        refused = checks.pop("connections-refused", None)
        old = {name: value.strip() if isinstance(value, str) and len(value) < 1000 else "" for name, value in old.items()}
        # (0.2.84/0.2.85's Status took "refused": a refusal is an Outcome now)
        status_refused = str(texts.get("connections-f-status") or "").strip().lower() == "refused"
        if status_refused:
            texts["connections-f-status"] = ""
        s.text("connections-filter", self.filter)
        for name, edit in (("status", self.f_status.lineEdit()), ("method", self.f_method.lineEdit()),
                           ("protocol", self.f_protocol), ("type", self.f_type), ("size", self.f_size),
                           ("time", self.f_time), ("search", self.search)):
            s.text(f"connections-f-{name}" if name != "search" else "connections-f-search", edit)
        s.choice("connections-f-outcome", self.f_outcome)
        s.choice("connections-f-kind", self.f_kind)
        for name, box in (("case", self.search_case), ("regex", self.search_regex), ("only", self.search_only)):
            s.check(f"connections-search-{name}", box)
        if old["host"] and f"host:{old['host'].lower()}" not in self.filter.text().lower():
            self.filter.setText(" ".join(part for part in (self.filter.text().strip(), f"host:{old['host']}") if part))
        if (old["min"] or old["max"]) and not self.f_size.text():
            self.f_size.setText(f"{old['min']}-{old['max']}")
        if (old["since"] or old["until"]) and not self.f_time.text():
            self.f_time.setText(f"{old['since']}-{old['until']}")
        if refused is True and not self.f_outcome.currentData():
            self.f_outcome.setCurrentIndex(self.f_outcome.findData("problems"))
        if status_refused and not self.f_outcome.currentData():
            self.f_outcome.setCurrentIndex(self.f_outcome.findData("refused"))
        s.check("connections-more-filters", self.more_filters)
        if any(field.text().strip() for field in self.more_fields.values()):
            self.more_filters.setChecked(True)  # (a filter that narrows is never folded away unseen)
        if refused is not None or any(old.values()) or status_refused:
            s.schedule()

    # -- chips, the count, Reset --

    def active_filters(self):
        """[(key, name, value)] of every filter that narrows the table now."""
        found = []
        if self.filter.text().strip():
            found.append(("filter", tr("Text"), self.filter.text().strip()))
        if self.f_outcome.currentData():
            found.append(("outcome", tr("Outcome"), self.f_outcome.currentText()))
        for key, name, box in (("method", tr("Method"), self.f_method), ("status", tr("Status"), self.f_status)):
            if box.currentText().strip():
                found.append((key, name, box.currentText().strip()))
        if self.f_kind.currentData():
            found.append(("kind", tr("Kind"), self.f_kind.currentText()))
        for key, name in (("protocol", tr("Protocol")), ("content_type", tr("Content type")), ("size", tr("Size")),
                          ("time", tr("Time"))):
            if self.more_fields[key].text().strip():
                found.append((key, name, self.more_fields[key].text().strip()))
        if self.search_only.isChecked() and self.search.text():
            found.append(("only", tr("Search"), tr("{text} (only matching)", text=self.search.text())))
        return found

    def chip_texts(self):
        return [button.text().rsplit("  ", 1)[0] for button in self.chip_buttons()]

    def chip_buttons(self):
        layout = self.chip_flow.layout()
        return [layout.itemAt(i).widget() for i in range(layout.count()) if layout.itemAt(i).widget() is not None]

    def show_chips(self, active):
        """A chip per active filter (rebuilt only when they changed), Reset filters on while any narrows."""
        self.clear_filters.setEnabled(bool(active))
        if active == self.shown_chips:
            return
        self.shown_chips = active
        layout = self.chip_flow.layout()
        while layout.count():
            item = layout.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()  # (gone at once, not when deleted later)
                item.widget().deleteLater()
        for key, name, value in active:
            chip = QToolButton()
            shown = printable(f"{name}: {value}")
            chip.setText(f"{shown[:60]}{'…' if len(shown) > 60 else ''}  ×")
            chip.setObjectName("filterChip")  # (a rounded chip: theme.py)
            chip.setAccessibleName(tr("Remove the filter {filter}", filter=shown))
            chip.setToolTip(widgets.safe_tooltip(tr("Remove the filter {filter}", filter=shown)))
            chip.clicked.connect(lambda _=False, key=key: self.clear_filter(key))
            layout.addWidget(chip)
        self.chip_flow.updateGeometry()

    def show_count(self, active=None):
        """"N of M shown" (all: "All M shown"; none: what hides them), "searching…" while the search narrows."""
        active = self.active_filters() if active is None else active
        total, shown = len(self.records), len(self.shown)
        if not total:
            text = ""
        elif not active:
            text = tr("All {count} shown", count=total)
        elif shown:
            text = tr("{shown} of {count} shown", shown=shown, count=total)
        else:
            text = tr("None of {count} shown – hidden by: {filters}", count=total,
                      filters=", ".join(name for _, name, _ in active))
        if self.search_job is not None and self.search_only.isChecked():
            text = (text + " · " if text else "") + tr("searching…")
        self.count_label.setText(text)

    def filters_shown(self):
        """After a fill: the chips, the count, More filters' count."""
        active = self.active_filters()
        self.show_chips(active)
        self.show_count(active)
        self.more_count()
        if self.search.text():
            self.say_search()  # (the requests found: those in the table)

    def refilter(self):
        """The filters applied now (a combo: at once), unless several are being changed in one step (holding)."""
        if not getattr(self, "holding", False):
            self.filter_timer.stop()
            self.show_records()

    def clear_filter(self, key):
        """Empty the filter KEY (a chip's ×), at once."""
        self.holding = True
        try:
            self.clear_one(key)
        finally:
            self.holding = False
        self.filter_timer.stop()
        self.apply_search() if key == "only" else self.show_records()

    def clear_one(self, key):
        if key == "filter":
            self.filter.clear()
        elif key == "outcome":
            self.f_outcome.setCurrentIndex(0)
        elif key == "kind":
            self.f_kind.setCurrentIndex(0)
        elif key in ("method", "status"):
            (self.f_method if key == "method" else self.f_status).setEditText("")
        elif key in self.more_fields:
            self.more_fields[key].clear()
        elif key == "only":
            self.search_only.setChecked(False)

    def clear_all_filters(self):
        """Every filter emptied and only matching off - all that narrows the table (the search text stays: it marks);
        the table filled once."""
        self.holding = True
        try:
            for key in ("filter", "outcome", "kind", "method", "status", *self.more_fields, "only"):
                self.clear_one(key)
        finally:
            self.holding = False
        self.filter_timer.stop()
        self.apply_search()

    # -- the filters applied (ConnectionsPage.rows) --

    def filters_updated(self):
        """sandbox-ai is updated: its filters loaded afresh, then applied again."""
        forget = getattr(self.sai, "forget_module", None)
        if callable(forget):
            forget("conn_filter")
        self.refilter()

    def finder(self):
        """sandbox-ai's conn_filter module, None where this sandbox-ai has none (an older one: no filters)."""
        try:
            return self.sai.module("conn_filter")
        except (OSError, ImportError, AttributeError):
            return None

    def mark_field(self, field, wrong):
        """FIELD red with WRONG (translated) as its tooltip, or as it was."""
        target = field.lineEdit() if isinstance(field, QComboBox) and field.isEditable() else field
        if target.property("invalid") is not bool(wrong):
            target.setProperty("invalid", bool(wrong))
            target.style().unpolish(target)
            target.style().polish(target)
        # (plain_tip: the field's own tooltip, a translation without placeholders, as set in build_filters)
        tip = widgets.safe_tooltip(wrong) if wrong else field.property("plain_tip") or ""
        field.setToolTip(tip)

    def current_filters(self, start=None):
        """The record filters as given (conn_filter.Filters), None when none is; a wrong one is marked on its field (red,
        what is wrong in its tooltip) and left out, the others still apply. START: the log's first time stamp."""
        found = self.finder()
        outcome = self.f_outcome.currentData() or ""
        given = {"status": (self.f_status, self.f_status.currentText()),
                 "outcome": (self.f_outcome, "" if outcome == "problems" else outcome),
                 "kind": (self.f_kind, self.f_kind.currentData() or ""),
                 **{key: (field, field.text()) for key, field in self.more_fields.items()}}
        good, update = {}, False
        for key, (field, value) in given.items():
            wrong = None
            older = tr("This sandbox-ai cannot filter by {what} yet: update it.", what=tr(FIELD_NAMES[key]))
            if str(value).strip():
                if found is None:
                    wrong = older
                elif key == "status" and not all(STATUS_WORD.match(word.strip()) for word in value.split(",")
                                                 if word.strip()):
                    wrong = tr(WRONG["status"])
                else:
                    try:
                        found.Filters(**{key: value})
                        good[key] = value
                    except ValueError:
                        wrong = tr(WRONG[key]) if key in WRONG else older
                        update = update or key in UPDATE_SAYS or key not in WRONG
                    except TypeError:  # (an older sandbox-ai: no such filter)
                        wrong = older
                if wrong == older:
                    update = True
            if field is not None:
                self.mark_field(field, wrong)
        offer = getattr(self, "filter_update", None)
        if offer is not None:
            offer.show_for(LOCAL if update else None)  # (the filters are this machine's sandbox-ai's: conn_filter)
        if not good:
            return None
        if "time" in good and start:
            try:
                return found.Filters(**good, start=start)
            except TypeError:
                pass
        return found.Filters(**good)

    def filter_plan(self, records):
        """What rows() asks of each record, prepared once per fill: (text plan or None, problems, methods, record
        filters or None, outcome_of or None)."""
        found = self.finder()
        if found is not None and hasattr(found, "host_of"):
            host_of = found.host_of
        else:
            from . import backend
            host_of = backend.record_host
        text = TextPlan(self.filter.text(), host_of) if self.filter.text().strip() else None
        problems = self.f_outcome.currentData() == "problems"
        methods = {word.strip().upper() for word in self.f_method.currentText().split(",") if word.strip()}
        # (the log's start: its first record with a time - one of an older sandbox-ai may have none)
        start = next((record["time"] for record in records if isinstance(record, dict)
                      and isinstance(record.get("time"), str)), None)
        outcome_of = getattr(found, "outcome_of", None) if problems else None
        return text, problems, methods, self.current_filters(start), outcome_of

    # -- the search --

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

    def search_spec(self):
        return self.search.text(), self.search_regex.isChecked(), self.search_case.isChecked()

    def apply_search(self):
        """The search as given now: the records that hold it looked for in a thread (the requests found, Next across
        them; with only matching the table shows those), its matches marked in the chosen record's panes."""
        if getattr(self, "holding", False):
            return
        self.search_timer.stop()
        search, error = self.active_search()
        spec = self.search_spec()
        if search is not None and spec != self.search_hits_spec:
            self.search_hits, self.search_hits_spec = {}, spec
            self.search_records(search, list(enumerate(self.records, self.base)))
        elif search is None:
            self.search_hits, self.search_hits_spec, self.search_job = {}, None, None
            self.search_token += 1
        self.show_records()
        self.mark_search(search, error)

    def search_records(self, search, snapshot):
        """Look for SEARCH in the records of SNAPSHOT ([(key, record)]) in a thread - each as the reader gives it (a
        connection that was no HTTP: with its captured bytes), the records that came while following too."""
        self.search_token += 1
        token, spec = self.search_token, self.search_hits_spec
        self.search_job = token
        captured = self.captured_reader()

        def look():
            return {key: search.hits(captured(record)) for key, record in snapshot}
        background(look, owner=self, timeout=600,
                   done=lambda found, failed: alive(self) and self.searched(token, spec, found, failed))

    def searched(self, token, spec, found, error):
        if token != self.search_token:
            return  # (another search began meanwhile)
        self.search_job = None
        if error is None and isinstance(found, dict) and spec == self.search_hits_spec:
            self.search_hits.update(found)
        self.show_records()
        self.mark_search()

    def search_narrowing(self):
        search, _ = self.active_search()
        return search if search is not None and self.search_only.isChecked() else None

    def search_missing(self, missing):
        """The records rows() met whose hit is not known yet (they came while following): searched in a thread."""
        search, _ = self.active_search()
        if missing and search is not None and self.search_job is None and self.search_spec() == self.search_hits_spec:
            self.search_records(search, missing)
            self.show_count()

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
        """Every match of the search marked in the panes of the chosen record; the first one chosen (the last one when
        Previous came from the request below)."""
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
        from_end, self.search_from_end = self.search_from_end, False
        if error:
            self.search_count.setText(tr("not a regular expression"))
        elif self.search_found:
            self.show_match(len(self.search_found) - 1 if from_end else 0)
        else:
            self.say_search()

    def say_search(self):
        """The search's count: in this request (at, of), the requests found, or searching…"""
        if self.search_count.toolTip() or not self.search.text():
            if not self.search.text():
                self.search_count.setText("")
            return
        parts = []
        if selected_rows(self.table):
            parts.append(tr("in this request: {at} of {count}", at=self.search_at + 1, count=len(self.search_found))
                         + ("+" if len(self.search_found) >= SEARCH_MARKS_MOST else "") if self.search_found
                         else tr("none in this request"))
        if self.search_job is not None:
            parts.append(tr("searching…"))
        elif self.search_hits_spec == self.search_spec():
            found = sum(1 for entry in self.shown if self.search_hits.get(entry[3]))  # (in the table: what Next reaches)
            parts.append(tr("requests found: {count}", count=found) if found or self.search_found
                         else tr("none found"))
            if not found and not self.search_found:
                parts = [tr("none found")]
        self.search_count.setText(" · ".join(parts))

    def show_match(self, index):
        self.search_at = index
        edit, cursor = self.search_found[index]
        if edit is not self.detail:
            tab = self.response.tabs.indexOf(edit)
            self.response.tabs.setCurrentIndex(tab if tab >= 0 else self.response.body_tab)
        edit.setTextCursor(cursor)
        edit.ensureCursorVisible()
        self.say_search()

    def step_search(self, step):
        """The next (STEP 1) or previous (-1) match: in this request, then in the next request (in the table's order)
        that holds the search, round at the ends; 0: the first in this request."""
        if not self.search.text():
            return
        if step == 0 or (self.search_found and 0 <= self.search_at + step < len(self.search_found)
                         and self.search_at >= 0):
            if self.search_found:
                self.show_match(0 if step == 0 else self.search_at + step)
            return
        if self.jump_request(step):
            return
        if self.search_found:  # (no other request holds it: round in this one)
            self.show_match(0 if step > 0 else len(self.search_found) - 1)

    def jump_request(self, step):
        """Choose the next (STEP 1) or previous (-1) row of the table whose record holds the search (round); its first
        (or last) match is then shown. False: no other row holds it (or it is not known yet)."""
        rows = self.table.rowCount()
        if not rows or not self.search_hits:
            return False
        chosen = selected_rows(self.table)
        here = chosen[0] if chosen else (-1 if step > 0 else rows)
        for offset in range(1, rows + 1):
            row = here + step * offset
            row %= rows
            if row == here:
                break
            if self.search_hits.get(row_key(self.table, row)):
                self.search_from_end = step < 0
                self.table.clearSelection()
                self.table.selectRow(row)
                self.table.scrollTo(self.table.model().index(row, 0))
                return True
        return False

    # -- the rows' menu: this host only, or without it --

    def host_menu_entries(self):
        """Show only HOST, Hide HOST: the chosen record's host into the filter text (host:HOST, -host:HOST)."""
        rows = selected_rows(self.table)
        record = self.record_of(rows[0]) if len(rows) == 1 else None
        if not isinstance(record, dict):
            return []
        found = self.finder()
        if found is not None and hasattr(found, "host_of"):
            host = found.host_of(record)
        else:
            from . import backend
            host = backend.record_host(record)
        if not host or any(char.isspace() for char in host):
            return []
        name = printable(host)

        def add(term):
            # (this host's own terms go; Show only also drops another host shown only: the two would hide each other)
            words = [word for word in self.filter.text().split() if word.lower() not in (
                f"host:{host}", f"-host:{host}", f"!host:{host}")
                and not (term.startswith("host:") and word.lower().startswith("host:"))]
            self.filter.setText(" ".join([*words, term]))
            self.filter_timer.stop()
            self.show_records()
        return [(tr("Show only {host}", host=name), True, None, lambda: add(f"host:{host}")),
                (tr("Hide {host}", host=name), True, None, lambda: add(f"-host:{host}")), None]


def utf16_offsets(text):
    """A function from a position in TEXT (code points) to the text edit's (UTF-16 units): the same unless TEXT has a
    character beyond the BMP (an emoji counts two there)."""
    if all(ord(ch) < 0x10000 for ch in text):
        return lambda index: index
    return lambda index: len(text[:index].encode("utf-16-le")) // 2
