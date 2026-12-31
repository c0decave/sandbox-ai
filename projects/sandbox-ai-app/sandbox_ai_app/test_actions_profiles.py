"""The Pentest profile tab of Security test allowances… (user 2026-12-11): a profile is a named set of decisions per category,
a scope (names, wildcards, addresses, networks, ranges), a rate limit per target host and an engagement window. Here the human
chooses one, sees what applying it changes (the diff is information, not a hurdle: one Apply button, nothing to tick, also for
"everything"), applies it to the running sandbox now, changes its scope, rate or window while it runs, takes it off, keeps it
for later starts, saves what the run holds as a profile of their own, exports and imports one as a JSON file, deletes one of
their own - and sees the decisions per host (the run's own and the profile's) with a way to take one back.

Everything goes through sandbox-ai on the run's host (`approvals profile RUN ...`, `approvals profiles ...`): the app holds no
profile of its own, and shows an older host that it needs 0.2.77."""
from __future__ import annotations

import json
import re
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, QTimer, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QInputDialog, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from . import l10n, widgets
from .files import error_words, printable, printable_text
from .i18n import N_, tr
from .name_fields import alive
from .widgets import background, explanation, plain_label, set_enabled

# (sandbox-ai's refusal of `approvals all RUN on` without a scope: approvals ALL_NO_SCOPE)
NO_SCOPE_SAID = "pentest-all not turned on: no scope"

JSON_FILES = "JSON (*.json)"  # (the file dialogs' filter: the same in every language)
FILE_LIMIT = 256 << 10  # bytes of a profile file the app sends to a host (sandbox-ai's own limit)
PREVIEW_MS = 450        # how long after the last change the diff is asked for
# What a line of the diff is about, in words (a kind is its own name: the rows' titles are the window's).
DIFF_WHAT = {"profile": N_("Profile"), "scope": N_("Hosts it applies to"), "rate": N_("Rate limit"), "window": N_("Window"),
             "dropped": N_("Your own decisions replaced"), "all": N_("No request filtering (--pentest-all)")}
KIND_WORDS = {"embedded-urls": N_("URLs in requests (SSRF)"), "proxy-requests": N_("Proxy requests"),
              "relays": N_("Relay services"), "exfil": N_("Exfiltration and tunnel services"),
              "xss": N_("Cross-site scripting payloads"), "sqli": N_("SQL injection payloads"),
              "path-traversal": N_("Path traversal"), "command-injection": N_("Command injection payloads"),
              "destructive-http": N_("Destructive HTTP requests (DELETE, PUT, PATCH)"),
              "destructive-sql": N_("Destructive SQL (DROP, DELETE, TRUNCATE, UPDATE ...)")}
STATE_WORDS = {"active": N_("open now"), "before": N_("not open yet: its allowances are off until it opens"),
               "after": N_("closed: its allowances are off")}


def window_text(window):
    """A profile's window in one line (its times as sandbox-ai wrote them), or the words for none."""
    if not window:
        return tr("no window")
    return " - ".join(printable(window[label]) if label in window else "…" for label in ("from", "until"))


def rate_text(rate):
    return tr("no limit") if not rate else tr("{rate} requests a second per target host",
                                              rate=l10n.decimal(rate, 2, trim=True))


def diff_text(plan):
    """What a plan of `approvals profile ... --json` ({"diff", "held"}) changes, one line each, in words."""
    lines = []
    for item in plan.get("diff") or []:
        what = DIFF_WHAT.get(item.get("what"))
        what = tr(what) if what else tr(KIND_WORDS[item["what"]]) if item.get("what") in KIND_WORDS else printable(item.get("what"))
        after = printable(item.get("after") or "") or tr("(taken off)")
        lines.append(f"• {what}: {printable(item.get('before') or '')} → {after}")
    for kind, held in sorted((plan.get("held") or {}).items()):
        lines.append("• " + (tr("{kind}: held back - the administrator's policy approves at most once, so nothing is "
                                "loosened for the run.", kind=printable(kind)) if held == "max_approval_scope" else
                            tr("{kind}: held back - the administrator's policy forbids loosening {held} (forbid_decide): "
                               "only the administrator can change that.", kind=printable(kind), held=printable(held))))
    return "\n".join(lines) if lines else tr("Nothing changes.")


class ProfilePanel(QWidget):
    """The tab. OWNER: the window (its sai, host, run_name, say(text) and read()); it calls show_state(document) with what
    `approvals kinds RUN --json` said."""

    def __init__(self, owner):
        super().__init__(owner)
        self.owner, self.entries, self.now, self.state = owner, [], None, "active"
        self.busy, self.preview_job, self.edited = False, None, False
        self.too_old = None     # the words: that host's sandbox-ai has no `approvals profiles` (older than 0.2.77)
        self.unread = None      # the words: the list could not be read (no answer, another failure): asked again with the next read
        self.asking = False
        self.shown_rows = None  # (the rows of the table of decisions per host as last made)
        layout = QVBoxLayout(self)
        layout.addWidget(explanation(tr(
            "A pentest profile is a named set of choices for the test actions, with the hosts it applies to, a rate limit "
            "per target host and a time window. Outside its hosts the strict defaults stay; outside the window its "
            "allowances are off. Your own choices for a kind or a host win over it.")))
        # --pentest-all: the one switch beside the fine-grained profiles (sandbox-ai approvals all RUN on|off)
        self.all_box = QCheckBox(tr("Pentest: no request filtering (everything allowed)"))
        self.all_box.setToolTip(tr(
            "One switch, no question: every restriction of the connection proxy is lifted; each request still goes through "
            "it and is logged. Which targets the run reaches stays as it is. The same as --pentest-all; off takes the "
            "profile off, your own choices stay."))
        layout.addWidget(self.all_box)
        # the chooser and what it does
        row = QHBoxLayout()
        self.chooser = QComboBox()
        self.chooser.setAccessibleName(tr("Pentest profile"))
        self.chooser.setMinimumContentsLength(24)
        self.apply_button = QPushButton(tr("Apply profile"))
        self.apply_button.setToolTip(tr("Apply the chosen profile to the running sandbox now, with the scope, rate and window "
                                        "below. Nothing to tick: what it changes is shown below."))
        self.keep_box = QCheckBox(tr("Also keep it for later starts"))
        self.keep_box.setToolTip(tr("Write it into the project file as --pentest-profile, so that every later start of the "
                                    "project applies it"))
        row.addWidget(self.chooser, 1)
        row.addWidget(self.apply_button)
        row.addWidget(self.keep_box)
        layout.addLayout(row)
        self.description = plain_label("", role=None)
        layout.addWidget(self.description)
        # scope, rate, window: the values of the next Apply, and what Change sets on the profile that is applied
        form = QFormLayout()
        self.scope = QLineEdit()
        self.scope.setPlaceholderText(tr("every host - or: example.org, *.example.org, 192.0.2.0/24, 2001:db8::/32, "
                                         "192.0.2.5-192.0.2.9"))
        self.scope.setAccessibleName(tr("Hosts it applies to"))
        self.rate = QLineEdit()
        self.rate.setPlaceholderText(tr("no limit - or a number of requests a second per target host"))
        self.rate.setAccessibleName(tr("Rate limit"))
        self.since = QLineEdit()
        self.since.setPlaceholderText(tr("from: 2026-12-12T09:00:00+01:00 (date, time and timezone; empty: no start)"))
        self.since.setAccessibleName(tr("Window from"))
        self.until = QLineEdit()
        self.until.setPlaceholderText(tr("until: 2026-12-14T18:00:00+01:00 (empty: no end)"))
        self.until.setAccessibleName(tr("Window until"))
        form.addRow(tr("Hosts it applies to"), self.scope)
        form.addRow(tr("Rate limit"), self.rate)
        form.addRow(tr("Window from"), self.since)
        form.addRow(tr("Window until"), self.until)
        layout.addLayout(form)
        row = QHBoxLayout()
        self.change_button = QPushButton(tr("Change scope, rate and window"))
        self.change_button.setToolTip(tr("Change these three of the profile that is applied now - the choices per category "
                                         "stay as they are"))
        self.off_button = QPushButton(tr("Take the profile off"))
        self.off_button.setToolTip(tr("Remove the profile from the run; your own choices stay"))
        row.addWidget(self.change_button)
        row.addWidget(self.off_button)
        row.addStretch(1)
        layout.addLayout(row)
        self.status = plain_label("", selectable=True)
        self.status.setAccessibleName(tr("The profile of the run"))
        layout.addWidget(self.status)
        self.diff = plain_label("", selectable=True)
        self.diff.setAccessibleName(tr("What applying it changes"))
        layout.addWidget(self.diff)
        # saving, exchanging
        row = QHBoxLayout()
        self.save_button = QPushButton(tr("Save as…"))
        self.save_button.setToolTip(tr("Keep what the run holds now - its profile's scope, rate and window and each choice per "
                                       "category - as a profile of your own, for every project"))
        self.export_button = QPushButton(tr("Export…"))
        self.export_button.setToolTip(tr("Write the chosen profile to a JSON file"))
        self.import_button = QPushButton(tr("Import…"))
        self.import_button.setToolTip(tr("Read a profile from a JSON file; it is checked strictly and never executed"))
        self.delete_button = QPushButton(tr("Delete"))
        self.delete_button.setToolTip(tr("Delete the chosen profile of your own (the built-in ones are read-only)"))
        for button in (self.save_button, self.export_button, self.import_button, self.delete_button):
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)
        # the decisions per host
        layout.addWidget(plain_label(tr("Decisions per host")))
        self.hosts = QTableWidget(0, 4)
        self.hosts.setHorizontalHeaderLabels([tr("Host"), tr("Kind"), tr("Value"), tr("Set by")])
        self.hosts.setAccessibleName(tr("Decisions per host"))
        self.hosts.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.hosts.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.hosts.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.hosts.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.hosts.horizontalHeader().setStretchLastSection(True)
        self.hosts.setMinimumHeight(110)
        layout.addWidget(self.hosts, 1)
        self.hosts_empty = plain_label(tr("No decision for one host: the choices hold for the whole run."))
        layout.addWidget(self.hosts_empty)
        row = QHBoxLayout()
        self.reset_button = QPushButton(tr("Take the decision back"))
        self.reset_button.setToolTip(tr("Remove your own decision for this host and kind (a profile's choice is changed "
                                        "with the profile)"))
        row.addWidget(self.reset_button)
        row.addStretch(1)
        layout.addLayout(row)
        widgets.list_menu(self.hosts, lambda: [self.reset_button])
        self.hosts.itemSelectionChanged.connect(self.update_buttons)
        # wiring
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.preview)
        self.chooser.currentIndexChanged.connect(lambda _=0: self.chosen())
        for field in (self.scope, self.rate, self.since, self.until):
            field.textEdited.connect(lambda _="": self.fields_edited())
        self.all_box.clicked.connect(lambda on=False: self.switch_all(on))
        self.apply_button.clicked.connect(lambda _=False: self.apply())
        self.change_button.clicked.connect(lambda _=False: self.change())
        self.off_button.clicked.connect(lambda _=False: self.off())
        self.save_button.clicked.connect(lambda _=False: self.save_as())
        self.export_button.clicked.connect(lambda _=False: self.export())
        self.import_button.clicked.connect(lambda _=False: self.import_())
        self.delete_button.clicked.connect(lambda _=False: self.delete())
        self.reset_button.clicked.connect(lambda _=False: self.reset())
        self.update_buttons()

    # -- the sandbox-ai on the run's host --

    def run_command(self, *args, timeout=120, done, work=True):
        background(self.owner.sai.host_run, self.owner.host, *args, timeout=timeout, work=work, owner=self, done=done)

    def entry(self):
        """The profile the chooser shows: {"id", "name", "builtin", "description", "profile"} or None."""
        index = self.chooser.currentIndex()
        return self.entries[index] if 0 <= index < len(self.entries) else None

    def fields(self):
        """(scope, rate, window) as sandbox-ai's options take them: "none" for an empty field."""
        scope = ",".join(self.scope.text().replace(",", " ").split()) or "none"
        rate = self.rate.text().strip().replace(",", ".") or "none"  # (a German 2,5 is 2.5)
        since, until = self.since.text().strip(), self.until.text().strip()
        return scope, rate, f"{since},{until}" if since or until else "none"

    def fill(self, profile):
        """The scope, rate and window fields show PROFILE's (None: empty)."""
        for field in (self.scope, self.rate, self.since, self.until):
            field.blockSignals(True)
        window = (profile or {}).get("window") or {}
        self.scope.setText(", ".join((profile or {}).get("scope") or []))
        self.rate.setText(f"{profile['rate']:g}" if (profile or {}).get("rate") else "")
        self.since.setText(window.get("from", ""))
        self.until.setText(window.get("until", ""))
        for field in (self.scope, self.rate, self.since, self.until):
            field.blockSignals(False)
        self.edited = False

    # -- reading --

    def refresh(self):
        """The profiles there are (`approvals profiles list --json`), in the chooser; the chosen one stays chosen."""
        if not self.asking:
            self.asking = True
            self.run_command("approvals", "profiles", "list", "--json", timeout=60, work=False, done=self.listed)

    def blocked(self):
        """The words why nothing of the tab can be done (an older host, a list not read), or None."""
        return self.too_old or self.unread

    def listed(self, result, error):
        self.asking = False
        if not alive(self):
            return
        if error is not None or not result or result[0] != 0:
            text = printable_text((error if error is not None else (result[2] or result[1] if result else "")) or "?").strip()
            # (only the usage of a sandbox-ai that does not know the command says it is too old: a host that did not
            # answer is not - the next read of the run asks again)
            old = result and result[0] == 2 and error is None and re.search(
                r"invalid choice|unrecognized arguments|the following arguments are required", text)
            self.too_old = tr("The sandbox-ai on {host} cannot list pentest profiles (it needs 0.2.77 or later): update the "
                              "host. {error}", host=printable(self.owner.host),
                              error=text[-200:]) if old else None
            self.unread = None if old else tr("Cannot read the pentest profiles on {host}: {error}",
                                              host=printable(self.owner.host), error=text[-200:])
            self.status.setText(self.blocked())
            self.update_buttons()
            return
        self.unread = None
        try:
            found = [item for item in json.loads(result[1]).get("profiles") or [] if isinstance(item, dict) and item.get("id")]
        except (ValueError, AttributeError, RecursionError):
            self.status.setText(tr("Cannot read the profiles: {error}", error=printable_text(result[1][-200:])))
            return
        self.too_old = None
        before = (self.entry() or {}).get("id")
        self.entries = found
        self.chooser.blockSignals(True)
        self.chooser.clear()
        for item in found:
            self.chooser.addItem(printable(item["name"]) + ("" if item.get("builtin") else " " + tr("(yours)")), item["id"])
        index = next((i for i, item in enumerate(found) if item["id"] == before), 0)
        self.chooser.setCurrentIndex(index)
        self.chooser.blockSignals(False)
        self.chosen(first=before is None)

    def show_state(self, document):
        """What `approvals kinds RUN --json` says: the run's profile and decisions, and the table per host."""
        profile = document.get("profile") if isinstance(document.get("profile"), dict) else None
        self.now, self.state = profile, str(document.get("profile_state") or "active")
        if self.blocked():
            self.status.setText(self.blocked())
            if self.unread:
                self.refresh()
        elif profile is None:
            self.status.setText(tr("No profile is applied to this run."))
        else:
            self.status.setText(tr("Applied: {name} - scope: {scope}; {rate}; window: {window} ({state}).",
                                   name=printable(profile.get("name")),
                                   scope=printable(", ".join(profile.get("scope") or [])) or tr("every host"),
                                   rate=rate_text(profile.get("rate")), window=window_text(profile.get("window")),
                                   state=tr(STATE_WORDS.get(self.state, STATE_WORDS["active"])))
                                + (" " + tr("With it: no request filtering (--pentest-all).") if profile.get("all") is True
                                   else ""))
        if not self.busy:
            self.all_box.setChecked(bool((profile or {}).get("all") is True))
            if not self.edited and self.owner.profile_fields_follow:
                self.fill(profile)
        decide = {str(k): str(v) for k, v in (document.get("decide") or {}).items()}
        effective = {str(k): str(v) for k, v in (document.get("effective") or {}).items()}
        rows = []
        for key, value in {**effective, **decide}.items():
            kind, at, host = key.partition("@")
            if at and kind in (*KIND_WORDS, "test-actions"):
                rows.append((host, kind, value, tr("Your decision") if key in decide else
                             tr("Profile {name}", name=printable((profile or {}).get("name")))))
        rows.sort()
        if rows != self.shown_rows:  # (the window reads the run every few seconds: a table not changed is left as it is)
            self.fill_hosts(rows)
        self.hosts_empty.setVisible(not rows)
        self.hosts.setVisible(bool(rows))
        self.update_buttons()

    def fill_hosts(self, rows):
        """The table of decisions per host made again from ROWS, the chosen rows chosen again (by their KIND@HOST) and the
        scroll bar where it was."""
        chosen = {key for key, _ in self.selected_decisions()}
        bar = self.hosts.verticalScrollBar()
        position = bar.value()
        self.shown_rows = rows
        self.hosts.setRowCount(0)
        for host, kind, value, source in rows:
            self.hosts.insertRow(self.hosts.rowCount())
            for column, text in enumerate((host, kind, value, source)):
                item = QTableWidgetItem(printable(text))
                item.setData(Qt.ItemDataRole.UserRole, (f"{kind}@{host}", source == tr("Your decision")))
                self.hosts.setItem(self.hosts.rowCount() - 1, column, item)
        for row, (host, kind, _, _) in enumerate(rows):
            if f"{kind}@{host}" in chosen:
                self.hosts.selectionModel().select(self.hosts.model().index(row, 0), QItemSelectionModel.SelectionFlag.Select
                                                   | QItemSelectionModel.SelectionFlag.Rows)
        bar.setValue(position)

    def chosen(self, first=False):
        entry = self.entry()
        self.description.setText(printable((entry or {}).get("description") or ""))
        if entry is not None and (first or not self.edited or self.now is None):
            self.fill(entry["profile"])
        self.update_buttons()
        self.timer.start(PREVIEW_MS)

    def fields_edited(self):
        self.edited = True
        self.timer.start(PREVIEW_MS)

    def preview(self):
        """What applying the chosen profile with the fields' scope, rate and window changes (--dry-run): shown below."""
        entry = self.entry()
        if entry is None or self.blocked() or not alive(self):
            return
        scope, rate, window = self.fields()
        if not self.diff.text():  # (the earlier diff stays until the new one is there: the rows below do not jump)
            self.diff.setText(tr("Looking at what it changes…"))
        self.preview_job = (entry["id"], scope, rate, window)
        job = self.preview_job
        self.run_command("approvals", "profile", self.owner.run_name, entry["id"], "--scope", scope, "--rate", rate,
                         "--window", window, "--dry-run", "--json", timeout=60, work=False,
                         done=lambda result, error: self.previewed(job, result, error))

    def previewed(self, job, result, error):
        if not alive(self) or job != self.preview_job:
            return
        if error is not None or not result or result[0] != 0:
            text = printable_text((error if error is not None else (result[2] or result[1] if result else "")) or "?").strip()
            self.diff.setText(tr("Not possible: {error}", error=text[-300:]))
            return
        try:
            self.diff.setText(tr("Applying it would change:") + "\n" + diff_text(json.loads(result[1])))
        except (ValueError, AttributeError, RecursionError):
            self.diff.setText(tr("Cannot read what it changes: {error}", error=printable_text(result[1][-200:])))

    # -- doing --

    def update_buttons(self):
        ended, entry = self.owner.ended, self.entry()
        why = tr("The run has ended.") if ended else self.blocked() or (tr("Working…") if self.busy else None)
        set_enabled(self.apply_button, why is None and entry is not None, why or tr("Choose a profile."))
        set_enabled(self.all_box, why is None, why)
        applied = self.now is not None
        for button in (self.change_button, self.off_button):
            set_enabled(button, why is None and applied, why or tr("No profile is applied to this run: apply one first."))
        set_enabled(self.save_button, why is None, why)
        set_enabled(self.export_button, not self.blocked() and entry is not None, self.blocked() or tr("Choose a profile."))
        set_enabled(self.import_button, why is None, why)
        set_enabled(self.delete_button, why is None and entry is not None and not entry.get("builtin"),
                    why or tr("The built-in profiles are read-only."))
        rows = self.selected_decisions()
        set_enabled(self.reset_button, why is None and bool(rows) and all(own for _, own in rows),
                    why or (tr("Select a decision of your own first.") if not rows else
                            tr("A profile's choice is changed with the profile, not here.")))

    def selected_decisions(self):
        """[(KIND@HOST, it is the human's own)] of the selected rows of the table."""
        found = []
        for index in self.hosts.selectionModel().selectedRows() if self.hosts.selectionModel() else []:
            item = self.hosts.item(index.row(), 0)
            if item is not None and item.data(Qt.ItemDataRole.UserRole):
                found.append(item.data(Qt.ItemDataRole.UserRole))
        return found

    def send(self, args, done, work=True, refused=None):
        """Run `sandbox-ai ARGS` on the run's host; DONE(stdout) on success, else the error is said - unless
        REFUSED(text) deals with it (True: asked about and done here)."""
        self.busy = True
        self.owner.say(tr("Working…"))
        self.update_buttons()

        def finished(result, error):
            self.busy = False
            if not alive(self):
                return
            if error is not None or not result or result[0] != 0:
                text = printable_text((error if error is not None else (result[2] or result[1] if result else "")) or "?").strip()
                if refused is not None and refused(text):
                    self.update_buttons()
                    return
                self.owner.say(tr("Not done: {error}", error=text[-400:]))
            else:
                done(result[1])
            self.update_buttons()
        self.run_command(*args, timeout=150, done=finished, work=work)

    def done_text(self, out, kept=False):
        """The words after an apply or a change: what was held back by the administrator's policy, or that it is done."""
        try:
            plan = json.loads(out)
        except (ValueError, RecursionError):
            plan = {}
        held = plan.get("held") or {}
        text = tr("Done: the running sandbox uses it now.") + (" " + tr("It is kept in the project file for later starts.")
                                                              if kept else "")
        if held:
            text += " " + tr("Held back by the administrator's policy: {kinds}.", kinds=", ".join(printable(k) for k in sorted(held)))
        return text

    def apply(self):
        entry = self.entry()
        if entry is None:
            return
        scope, rate, window = self.fields()
        keep = self.keep_box.isChecked()
        self.send(["approvals", "profile", self.owner.run_name, entry["id"], "--scope", scope, "--rate", rate, "--window",
                   window, *(["--keep"] if keep else []), "--json"],
                  lambda out: self.applied(out, keep))

    def switch_all(self, on):
        """--pentest-all on or off in the running sandbox: `approvals all RUN on|off`."""
        self.all_box.setChecked(not on)  # (the run's answer sets it: show_state)
        self.send(["approvals", "all", self.owner.run_name, "on" if on else "off", "--json"],
                  lambda out: self.all_switched(out, on), refused=self.all_unscoped if on else None)

    def all_unscoped(self, text):
        """`approvals all RUN on` refused for want of a scope (the run has no target of its own): every host is the
        human's word - asked here, then sent with --scope all; never a command to type (dead-end round R06). True when
        it was asked."""
        if NO_SCOPE_SAID not in text:
            return False
        if widgets.confirm(self, tr("Pentest: no request filtering (everything allowed)"), tr(
                "{run} has no target of its own. Lift every restriction of the connection proxy for every host? "
                "Which targets it reaches stays as it is; each request is logged.", run=printable(self.owner.run_name)),
                tr("For every host")):
            self.send(["approvals", "all", self.owner.run_name, "on", "--scope", "all", "--json"],
                      lambda out: self.all_switched(out, True))
        else:
            self.owner.say(tr("Not done: no scope was chosen."))
        return True

    def all_switched(self, out, on):
        try:
            said = json.loads(out)
        except (ValueError, RecursionError):
            said = {}
        held = said.get("held") if isinstance(said, dict) else None
        if on and held:
            self.owner.say(tr("Held back by the administrator's policy: {kinds}.", kinds=", ".join(
                printable(k) for k in sorted(held))) + " " + tr("The profile is applied without lifting the proxy's "
                                                                 "restrictions."))
        elif on:
            scope = said.get("scope") if isinstance(said, dict) and isinstance(said.get("scope"), list) else None
            self.owner.say(tr("Done: no request filtering for {scope} - every restriction of the connection proxy is "
                              "lifted there; each request is logged. Which targets the run reaches stays as it is.",
                              scope=", ".join(printable(str(item)) for item in scope) or tr("every host"))
                           if scope is not None else
                           tr("Done: no request filtering - every restriction of the connection proxy is lifted; each "
                              "request is logged. Which targets the run reaches stays as it is."))
        else:
            self.owner.say(tr("Done: the profile is off; your own choices stay."))
        self.owner.profile_fields_follow = True
        self.owner.read()

    def applied(self, out, keep):
        self.edited = False
        self.owner.say(self.done_text(out, keep))
        self.owner.profile_fields_follow = True
        self.owner.read()
        self.timer.start(PREVIEW_MS)

    def change(self):
        scope, rate, window = self.fields()
        self.send(["approvals", "profile", self.owner.run_name, "--scope", scope, "--rate", rate, "--window", window, "--json"],
                  lambda out: self.applied(out, False))

    def off(self):
        self.send(["approvals", "profile", self.owner.run_name, "--off", "--json"], lambda out: self.taken_off())

    def taken_off(self):
        self.owner.say(tr("Done: the profile is off; your own choices stay."))
        self.owner.read()

    def save_as(self):
        name, ok = QInputDialog.getText(self, tr("Save as…").rstrip("…"), tr(
            "Name of the new profile (letters, digits, spaces and . _ : ( ) + -; up to 60). It keeps what this run holds now."))
        if not ok or not name.strip():
            return
        self.send(["approvals", "profiles", "save", name.strip(), "--from-run", self.owner.run_name],
                  lambda out: (self.owner.say(tr("Kept as a profile of your own: {name}.", name=printable(name.strip()))),
                               self.refresh()))

    def export(self):
        entry = self.entry()
        if entry is None:
            return
        target, _ = QFileDialog.getSaveFileName(self, tr("Export…").rstrip("…"), f"{entry['id']}.json", JSON_FILES)
        if not target:
            return

        def written(out):
            try:
                Path(target).write_text(out if out.endswith("\n") else out + "\n", encoding="utf-8")
            except OSError as exc:
                self.owner.say(tr("Not done: {error}", error=error_words(exc, named=False)))
                return
            self.owner.say(tr("Written: {file}", file=printable(target)))
        self.send(["approvals", "profiles", "export", entry["id"]], written)

    def import_(self):
        source, _ = QFileDialog.getOpenFileName(self, tr("Import…").rstrip("…"), "", JSON_FILES)
        if not source:
            return
        try:
            with open(source, "rb") as stream:
                data = stream.read(FILE_LIMIT + 1)
            if len(data) > FILE_LIMIT:
                raise OSError(tr("larger than {size} KiB: no profile", size=FILE_LIMIT >> 10))
            text = data.decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            self.owner.say(tr("Not done: {error}", error=error_words(exc, named=False)))
            return
        self.busy = True
        self.owner.say(tr("Working…"))
        self.update_buttons()

        def finished(result, error):
            self.busy = False
            if not alive(self):
                return
            if error is None and result and result[0] != 0 and "kept already" in (result[2] or result[1]) and widgets.confirm(
                    self, tr("Import…").rstrip("…"), tr("A profile of that name is kept already. Replace it?"), tr("Replace")):
                self.again(text)
                return
            if error is not None or not result or result[0] != 0:
                said = printable_text((error if error is not None else (result[2] or result[1] if result else "")) or "?").strip()
                self.owner.say(tr("Not done: {error}", error=said[-400:]))
            else:
                self.owner.say(tr("Imported: {what}", what=printable_text(result[1].strip())[-200:]))
                self.refresh()
            self.update_buttons()
        self.import_text(text, finished)

    def import_text(self, text, finished, replace=False):
        background(lambda: self.owner.sai.host_run(self.owner.host, "approvals", "profiles", "import", "-",
                                                   *(["--replace"] if replace else []), timeout=60, input=text),
                   timeout=90, work=True, owner=self, done=finished)

    def again(self, text):
        self.busy = True

        def finished(result, error):
            self.busy = False
            if alive(self):
                if error is not None or not result or result[0] != 0:
                    self.owner.say(tr("Not done: {error}", error=printable_text((error or result[2] or result[1] or "?"))[-400:]))
                else:
                    self.owner.say(tr("Imported: {what}", what=printable_text(result[1].strip())[-200:]))
                    self.refresh()
                self.update_buttons()
        self.import_text(text, finished, replace=True)

    def delete(self):
        entry = self.entry()
        if entry is None or entry.get("builtin"):
            return
        if not widgets.ask_first(self, "pentest-profile-delete", tr("Delete"),
                                 tr("Delete the profile {name}? Starts that name it will not find it.",
                                    name=printable(entry["name"])), tr("Delete")):
            return
        self.send(["approvals", "profiles", "delete", entry["id"]],
                  lambda out: (self.owner.say(tr("Deleted: {name}.", name=printable(entry["name"]))), self.refresh()))

    def reset(self):
        keys = [key for key, own in self.selected_decisions() if own]
        if not keys:
            return
        words = [f"{key}={'none' if key.startswith('test-actions') else 'default'}" for key in keys]
        self.send(["approvals", "kinds", self.owner.run_name, *words, "--json"],
                  lambda out: (self.owner.say(tr("Done: the running sandbox decides it as before.")), self.owner.read()))
