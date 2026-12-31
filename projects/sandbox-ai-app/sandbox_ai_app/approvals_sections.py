"""The Approvals page's parts besides the open questions: which sandbox it is about and how that one runs
(ContextHeader), what it refused and why, with what may be done about it (BlockedSection), and everything it may reach
now - what its start opened, each with its source, and what was allowed during the run (AllowedSection).

The page follows the active tab (its run, its session's run, or the newest run of its project); the header's box
chooses another running sandbox, or all of them. Everything is read in threads, bounded (sandbox-ai's
approvals.blocked reads the newest part of each log only); every change goes through sandbox-ai's own commands
(`sandbox-ai approvals allow|deny|ask-again`, `sandbox-ai net allow|revoke`), which keep to the run's security mode,
the administrator's policy, Tor and the kill switch - the supervisor checks again what reaches it."""
from __future__ import annotations

import functools
import json
import os
from pathlib import Path
import re
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from . import backend
from . import said_fix
from . import l10n
from . import tables
from . import applog
from . import theme
from .files import error_words, printable, printable_text
from .i18n import N_, tr
from .widgets import (
    ask_first, background, choose, compact_combo, confirm, explanation, fill, fill_session_combo, flow, list_menu, listing,
    on_screen, plain_label,
    row_key, safe_tooltip, selected_rows, set_enabled, table, warn,
)

FOLLOW, ALL = "follow", "all"
LOCAL = "local"  # this machine, as sandbox-ai hosts names it
BLOCKED_INTERVAL = 5000  # ms between two reads of the Blocked list while it is shown
REMOTE_BLOCKED_SECONDS = 30  # a start of another host: its list read over SSH at most this often (unless asked)
ACTION_WAIT = 150        # seconds the commands of one action may take together


def kind_label(kind):
    return {"network": tr("Not allowed by the network settings"), "rule": tr("Denied by a ruleset"),
            "unanswered": tr("Not answered in time"), "denied": tr("Denied by you"),
            "mode": tr("The security mode"), "policy": tr("The administrator's policy"),
            "cut": tr("The kill switch"), "blocked": tr("Blocked always"), "taint": tr("Untrusted content"),
            "proxy-request": tr("A proxy request"), "embedded-url": tr("A URL in a request"),
            "relay": tr("A relay service"), "exfil": tr("An exfiltration service"),
            "certificate": tr("An untrusted certificate"),
            "test-action": tr("A security test pattern"), "malformed": tr("A malformed request"),
            }.get(kind, tr("Other"))


# The Show box of the Blocked list: (kinds, label); None: every kind.
def blocked_filters():
    return [(None, tr("All reasons")), (("network",), tr("Not allowed by the network settings")),
            (("rule",), tr("Denied by a ruleset")), (("unanswered",), tr("Not answered in time")),
            (("denied",), tr("Denied by you")), (("mode", "policy"), tr("Security mode or policy")),
            (("cut",), tr("The kill switch")),
            (("proxy-request", "embedded-url", "relay", "exfil", "test-action"),
             tr("The URL guard (proxy requests, URLs, relays, exfiltration, security test patterns)")),
            (("certificate",), tr("Untrusted certificates")),
            (("malformed",), tr("Malformed requests")), (("blocked", "taint", "other"), tr("Other reasons"))]


def why_text(entry):
    """Why ENTRY (of sandbox-ai's approvals.blocked) was refused and what to do, in the app's language."""
    kind = entry.get("kind")
    rule, ruleset = printable(entry.get("rule") or "?"), printable(entry.get("ruleset") or "?")
    if kind == "network":
        return tr("The sandbox's network settings do not allow it. Allow it for this run, or always for this project.")
    if kind == "rule":
        return tr("Rule {rule} of the ruleset {ruleset} denies it. The network settings do not change what a ruleset "
                  "decides; “Allow always…” adds an exception to a ruleset of yours.", rule=rule,
                  ruleset=ruleset)
    if kind == "unanswered":
        if entry.get("ruleset"):
            return tr("Rule {rule} of the ruleset {ruleset} asks before it, and nobody answered in time. That try "
                      "failed; the question stays open, and its answer counts for the next try. Allowing its host in "
                      "the network settings does not change that: allow it here.", rule=rule, ruleset=ruleset)
        return tr("It was asked about, and nobody answered in time. That try failed; the question stays open, and its "
                  "answer counts for the next try.")
    if kind == "denied" and entry.get("detail"):  # an allow that closed it: the name does not exist
        return tr("Denied for this run: {detail}. “Ask again” asks again, e.g. once the name exists.",
                  detail=printable(entry["detail"]))
    if kind == "denied":
        return tr("You denied it for this run. “Ask again” takes that back; “Allow for this run” allows it for the "
                  "rest of the run.")
    if kind == "other" and str(entry.get("what") or "").startswith("lookup of ") and \
            "reserved name" in str(entry.get("reason") or ""):
        return tr("A reserved name (RFC 2606/6761): it never exists, so its lookup is refused without a question. "
                  "There is nothing to allow.")
    if kind == "mode":
        return tr("The run's security mode refuses it. Start again with a laxer mode if you mean it.")
    if kind == "policy":
        return tr("The administrator's policy refuses it. Only your administrator can change that.")
    if kind == "cut":
        return tr("The kill switch cuts it. What you allow meanwhile stays cut until the cut is lifted.")
    if kind == "blocked":
        return tr("You blocked it always for this project.")
    if kind == "taint":
        return tr("Untrusted content entered the run, and the rules for tainted runs hold. Untaint takes that back, "
                  "if you trust what entered.")
    guard = entry.get("guard") if isinstance(entry.get("guard"), dict) else None
    if kind in ("proxy-request", "embedded-url", "relay", "exfil", "test-action"):
        what = {"proxy-request": tr("A request that asks a server to forward it to another one hides where it really goes."),
                "embedded-url": tr("The request carries a URL to a host this run may not reach: the server it goes to "
                                   "could be made to fetch it."),
                "relay": tr("A relay service fetches any URL for its caller, so it reaches hosts the allow-list never "
                            "named."),
                "exfil": tr("An exfiltration or tunnel service hands what it gets to anyone."),
                "test-action": tr("The request carries a security test pattern (an XSS, SQL injection, path traversal or "
                                  "command injection payload, destructive SQL, a DELETE, PUT or PATCH request) that a "
                                  "decision of this run holds back.")}[kind]
        if guard:
            return what + " " + tr("It is yours to allow: Allow this… opens Security test allowances (--decide "
                                   "{decision}={setting}); no restart.", decision=printable(guard.get("key")),
                                   setting=printable(guard.get("value")))
        return what
    if kind == "certificate":
        why = printable(entry.get("certificate_why") or "?")
        if entry.get("mirrored"):
            return tr("The server's certificate is not trusted ({why}). The program was shown a certificate nothing "
                      "trusts, so it fails as it would on the server itself (curl -k goes on, inspected). It is yours to "
                      "lift, no restart: Allow this… (a certificate of the session CA, no -k needed), Trust a CA… "
                      "(verified for real) or Pass unopened…", why=why)
        return tr("The server's certificate is not trusted ({why}), and this host is always checked (the model provider, "
                  "an --llm server, a host the proxy holds a key for): give its CA with --upstream-ca HOST=FILE.", why=why)
    if kind == "malformed":
        return tr("The request or connection was not well formed (several Host headers, a broken request line, HTTP/2 "
                  "without TLS ...): refused, as a server could read it differently than the proxy did. There is "
                  "nothing to allow.")
    return printable(entry.get("reason") or tr("Refused."))


def run_for_tab(entry, runs):
    """The running sandbox the tab ENTRY (ui.project_entry, instance_entry) stands for, among RUNS ({run: record}):
    a run's tab its run, a session's tab its session's run, a project's tab the newest run of the project; else
    None."""
    if not isinstance(entry, dict):
        return None
    kind = entry.get("kind")
    if kind == "run" and entry.get("id") in runs:
        return entry["id"]
    if kind == "session":
        for name, record in runs.items():
            session_dir = str(record.get("session_dir") or "")
            if (entry.get("name") and record.get("session") == entry.get("name")) or \
                    (entry.get("id") and session_dir and Path(session_dir).name == entry.get("id")):
                return name
    path = entry.get("path")
    if path and not entry.get("host"):  # (a host's folder: no run of this machine)
        here = os.path.realpath(str(path))
        mine = [(str(record.get("started") or ""), name) for name, record in runs.items()
                if record.get("workspace") and os.path.realpath(str(record["workspace"])) == here]
        if mine:
            return max(mine)[1]
    return None


def run_label(name, record):
    workspace = Path(str(record.get("workspace") or "")).name
    label = printable(record.get("name") or record.get("session") or name)
    return f"{label} ({printable(workspace)})" if workspace else label


def state_text(record, seconds, cut=None):
    """How the sandbox RECORD runs, in one line: its security mode, VPN or Tor, the kill switch, how questions wait."""
    parts = []
    mode = record.get("mode") if isinstance(record.get("mode"), dict) else {}
    if mode.get("name"):
        parts.append(tr("security mode {mode}", mode=printable(mode["name"])))
    if record.get("vpn_type") == "tor":
        parts.append(tr("through Tor"))
    elif record.get("vpn_profile"):
        parts.append(tr("through the VPN {name}", name=printable(record["vpn_profile"])))
    if cut:
        parts.append(tr("kill switch: cut ({mode})", mode=printable(cut)))
    ask = record.get("ask")
    if ask == "off":
        parts.append(tr("asks nothing (--ask off): what is not allowed is refused"))
    elif ask == "allow":
        parts.append(tr("allows every question by itself (--ask allow)"))
    else:
        parts.append(tr("a question waits {seconds} s for your answer", seconds=seconds))
    return " · ".join(parts)


class ContextHeader(QWidget):
    """Which sandbox the page is about (the active tab's, one chosen, or all) and how it runs, in one line."""
    changed = Signal()

    def __init__(self, sai, seconds):
        super().__init__()
        self.sai, self.seconds = sai, seconds
        self.runs, self.active = {}, None
        # The running starts of the hosts of sandbox-ai hosts (as the Sessions page last read them): {"HOST:NAME":
        # {"host", "name", "agent", "workspace"}} - chosen one at a time, read and changed there over SSH.
        self.remote = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.purpose = explanation(tr("What your sandboxes ask, what they were refused and why, and what they may "
                                      "reach. What you change here holds for the running sandbox at once."))
        layout.addWidget(self.purpose)
        row = QHBoxLayout()
        label = QLabel(tr("Sandbox"))
        self.choice = QComboBox()
        self.choice.setAccessibleName(tr("Sandbox shown"))
        self.choice.setToolTip(tr("Blocked and Allowed now show this sandbox: the active tab's (it follows the tabs), "
                                  "another one that runs, or all of them"))
        compact_combo(self.choice, 28)
        label.setBuddy(self.choice)
        self.choice.activated.connect(lambda _=0: self.changed.emit())
        self.state = plain_label(role="secondary", selectable=True)
        self.state.setAccessibleName(tr("How the sandbox runs"))
        row.addWidget(label)
        row.addWidget(self.choice)
        row.addStretch()
        layout.addLayout(row)
        layout.addWidget(self.state)
        self.fill()

    def fill(self):
        chosen = self.choice.currentData() if self.choice.count() else FOLLOW
        active = self.runs.get(self.active) if self.active else None
        # (all of them run: A-Z by name; the active tab's and "All running sandboxes" stay first and last)
        entries = [(run_label(name, record), name, True, name) for name, record in self.runs.items()]
        entries += [(tr("{sandbox} on {host}", sandbox=printable(record.get("name")), host=printable(record.get("host"))),
                     key, True, printable(record.get("name"))) for key, record in self.remote.items()]
        fill_session_combo(
            self.choice, entries, current=chosen,
            first=[(tr("The active tab's: {name}", name=run_label(self.active, active)) if active else
                    tr("The active tab's (none runs)"), FOLLOW)], last=[(tr("All running sandboxes"), ALL)])
        self.show_state()

    def set_runs(self, runs, active):
        """The running sandboxes ({run: record}) and the active tab's run (or None)."""
        if runs == self.runs and active == self.active:
            return False
        self.runs, self.active = dict(runs), active
        self.fill()
        return True

    def set_remote(self, starts):
        """The running starts of the other hosts ({host: [(name, record)]}): each one can be chosen (read there)."""
        remote = {f"{host}:{name}": {**dict(record or {}), "host": host, "name": name}
                  for host, found in (starts or {}).items() if host != LOCAL for name, record in found}
        if remote == self.remote:
            return False
        self.remote = remote
        self.fill()
        return True

    def choose(self, host, name):
        """Show NAME of HOST (Sessions › What it may reach…): this machine's run, or a start of another host (listed
        now when the last read of that host's starts did not have it yet)."""
        key = name if host == LOCAL else f"{host}:{name}"
        if host != LOCAL and key not in self.remote:
            self.remote[key] = {"host": host, "name": name}
            self.fill()
        index = self.choice.findData(key)
        if index < 0:
            return False
        self.choice.setCurrentIndex(index)
        self.show_state()
        return True

    def run(self):
        """The run shown: a run's name, a start of another host ("HOST:NAME"), ALL (this machine's), or None (the
        active tab has none running)."""
        chosen = self.choice.currentData()
        if chosen == FOLLOW:  # the active tab's; when it has none running, the only one that runs, or all of them
            if self.active in self.runs:
                return self.active
            return next(iter(self.runs)) if len(self.runs) == 1 else ALL if self.runs else None
        return chosen if chosen == ALL or chosen in self.runs or chosen in self.remote else None

    def remote_target(self):
        """(host, name) of the start of another host shown, or None (this machine's)."""
        record = self.remote.get(self.run())
        return (record["host"], record["name"]) if record else None

    def records(self):
        """[(run, record)] shown."""
        run = self.run()
        if run == ALL:
            return sorted(self.runs.items())
        if run in self.remote:
            return [(run, self.remote[run])]
        return [(run, self.runs[run])] if run else []

    def show_state(self):
        run = self.run()
        if run in self.remote:
            record = self.remote[run]
            self.state.setText(tr("{sandbox} on {host}", sandbox=printable(record.get("name")), host=printable(
                record.get("host"))) + " · " + tr("read there over SSH; what you change here is done there"))
            return
        if run == ALL:
            self.state.setText(tr("All running sandboxes ({count})", count=len(self.runs)) if
                               self.choice.currentData() == ALL else
                               tr("The active tab has no running sandbox: all running ones are shown ({count}).",
                                  count=len(self.runs)))
        elif run is None:
            self.state.setText(tr("No sandbox runs."))
        else:
            record = self.runs[run]
            prefix = "" if run == self.active or self.choice.currentData() != FOLLOW else \
                tr("The active tab has no running sandbox; the only one that runs:") + " " + run_label(run, record) + " · "
            cut = None
            try:
                cut = self.sai.module("net").cut_state(record["directory"])
            except Exception as _exc:  # noqa: BLE001 - an older sandbox-ai, an unreadable state: not said
                applog.swallowed("approvals_sections", "ContextHeader.show_state: an older sandbox-ai, an unrea…", _exc)
                cut = None
            self.state.setText(prefix + state_text(record, self.seconds, cut))


def local_time(stamp):
    """An ISO time of the logs (UTC, "...Z") as this computer's local time, "MM-DD HH:MM:SS"; as it came otherwise."""
    import calendar
    import time
    try:
        seconds = calendar.timegm(time.strptime(str(stamp)[:19], "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, OverflowError):
        return printable(str(stamp or ""))[:19]
    return l10n.day_time(seconds, seconds=True)


def remote_blocked(sai, host, result, error):
    """(entries, error) of `sandbox-ai approvals blocked NAME --json` on HOST (RESULT, ERROR as background gives
    them): each entry marked with its host; "Allow always" of a request or tool call is left out (its exception rule
    would go into a ruleset of this machine). An older sandbox-ai there: the update to do."""
    if error is not None:
        return None, error
    status, out, err = result
    if status != 0:
        return None, ValueError(sai.too_old_text(host, result, "approvals blocked") or (err or out).strip()[-500:]
                                or f"exit status {status}")
    try:
        data = json.loads(out)
    except (ValueError, RecursionError):
        return None, ValueError((err or out).strip()[-300:] or "no answer")
    entries = []
    for entry in data if isinstance(data, list) else []:
        if not isinstance(entry, dict):
            continue
        entry = {**entry, "host": host}
        dns = entry.get("question") and entry.get("question_kind") == "dns" and entry.get("kind") != "network"
        if not dns and not target_option(entry.get("target")):
            entry["actions"] = [a for a in entry.get("actions") or [] if a != "allow-always"]
        entries.append(entry)
    return entries, None


def target_option(target):
    """The `sandbox-ai net allow|revoke` option for a destination ({"host"}, {"tcp"} or {"address"})."""
    if not isinstance(target, dict):
        return None
    if target.get("host"):
        return ["--allow-host", target["host"]]
    if target.get("tcp"):
        return ["--allow-tcp", target["tcp"]]
    if target.get("address"):
        return ["--allow", target["address"]]
    return None


class BlockedSection(QWidget):
    """What the sandbox shown refused (sandbox-ai approvals.blocked), newest first, filtered by reason; Allow for this
    run, Allow always for this project, Ask again and Deny for this run on the selected entries."""
    counted = Signal(int)

    def __init__(self, sai, header):
        super().__init__()
        self.sai, self.header = sai, header
        self.entries, self.reading, self.acting, self.generation = [], None, None, 0
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        show = QLabel(tr("Show"))
        self.filter = QComboBox()
        self.filter.setAccessibleName(tr("Which refusals to show, by their reason"))
        compact_combo(self.filter, 24)
        for kinds, label in blocked_filters():
            self.filter.addItem(label, kinds)
        show.setBuddy(self.filter)
        self.filter.currentIndexChanged.connect(lambda _=0: self.show_entries())
        self.allow_run = QPushButton(tr("Allow for this run"))
        self.allow_run.setToolTip(tr("The sandbox may do it until it ends: a destination is opened, a request or tool "
                                     "call no longer asked"))
        # (the label of this scope everywhere: the questions' buttons, the notifications and the CLI say it so)
        self.allow_always = QPushButton(tr("Allow always…"))
        self.allow_always.setToolTip(tr("Kept for this project: a destination in its .sandbox-ai.json, a request as an "
                                        "exception in a ruleset of yours (shown before it is written)"))
        self.ask_again = QPushButton(tr("Ask again"))
        self.ask_again.setToolTip(tr("Forget what this run decided: its next try is asked again"))
        self.deny_run = QPushButton(tr("Deny for this run"))
        self.deny_run.setToolTip(tr("Refused until the sandbox ends, without a question"))
        self.trust_ca = QPushButton(tr("Trust a CA…"))
        self.trust_ca.setToolTip(tr("An untrusted certificate: give the CA file that signed it, so that the host is "
                                    "verified for real (net allow --upstream-ca HOST=FILE; no restart)"))
        self.pass_unopened = QPushButton(tr("Pass unopened…"))
        self.pass_unopened.setToolTip(tr("An untrusted certificate: pass the host's TLS through the proxy unopened (net "
                                         "allow --no-inspect HOST; no restart; nothing the proxy checks sees it)"))
        self.allow_guard = QPushButton(tr("Allow this…"))
        self.allow_guard.setToolTip(tr("A refusal of the URL guard (a proxy request, a URL in a request, a relay or "
                                       "exfiltration service): open Security test allowances for it, to allow it in this "
                                       "run now, or keep it for the project"))
        self.refresh_button = QPushButton(tr("Refresh"))
        self.refresh_button.setAccessibleName(tr("Refresh the blocked list"))
        self.refresh_button.clicked.connect(lambda: self.refresh(force=True))
        self.buttons = {"allow-run": self.allow_run, "allow-always": self.allow_always, "ask-again": self.ask_again,
                        "deny-run": self.deny_run, "allow-guard": self.allow_guard, "trust-ca": self.trust_ca,
                        "pass-unopened": self.pass_unopened}
        for action, button in self.buttons.items():
            button.setAccessibleName(button.text().rstrip("…"))
            button.clicked.connect(lambda _=False, a=action: self.act(a))
        top.addWidget(show)
        top.addWidget(self.filter)
        top.addStretch()
        layout.addLayout(top)
        # The actions above the list, in a row that wraps when the window is narrow.
        layout.addWidget(flow(*self.buttons.values(), self.refresh_button))
        self.note = explanation(tr("Opening a host in the network or VPN settings does not change what a ruleset "
                                   "decides: a request a ruleset asks about is asked even when its host is allowed."))
        layout.addWidget(self.note)
        self.table = table([tr("Time"), tr("Sandbox"), tr("Reason"), tr("What"), tr("Tried by"), tr("Count")],
                           multi=True, stretch=3, compact=(0, 1, 2, 5), numeric=(5,))
        self.table.setAccessibleName(tr("Blocked"))
        self.table.itemSelectionChanged.connect(self.selection_changed)
        list_menu(self.table, lambda: [*self.buttons.values(), None, self.refresh_button])
        layout.addWidget(self.table, 1)
        self.empty = plain_label(role="secondary")
        layout.addWidget(self.empty)
        self.detail = plain_label(selectable=True)
        self.detail.setAccessibleName(tr("Why it was refused"))
        layout.addWidget(self.detail)
        self.message = plain_label(selectable=True, log="approvals")
        layout.addWidget(self.message)
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: on_screen(self) and self.refresh())  # (not in a minimised window)
        self.timer.start(BLOCKED_INTERVAL)
        self.update_buttons()

    # -- reading --

    def refresh(self, force=False):
        """Read the list anew in a thread (one read at a time; FORCE: also when one runs, its result is dropped). A
        start of another host: `sandbox-ai approvals blocked NAME --json` there, at most every
        REMOTE_BLOCKED_SECONDS unless FORCE."""
        if self.reading is not None and not force:
            return
        target = self.header.remote_target()
        if target is not None and not force and (target, self.generation) == getattr(self, "remote_read", (None, -1)) \
                and time.monotonic() - getattr(self, "remote_at", 0) < REMOTE_BLOCKED_SECONDS:
            return
        records = self.header.records()
        runs = dict(self.header.runs)
        self.generation += 1
        token = self.generation
        if not records:
            self.reading = None
            self.apply(token, [], None)
            return
        if target is not None:
            self.remote_read, self.remote_at = (target, token), time.monotonic()
            self.reading = background(self.sai.host_run, target[0], "approvals", "blocked", target[1], "--json",
                                      timeout=90, done=lambda result, error: self.apply(
                                          token, *remote_blocked(self.sai, target[0], result, error)))
            return
        self.reading = background(self.read, records, runs, timeout=60,
                                  done=lambda result, error: self.apply(token, result, error))

    def read(self, records, runs):
        approvals = self.sai.module("approvals")
        if not hasattr(approvals, "blocked"):
            raise ValueError(tr("This sandbox-ai has no list of what was refused (an older version)."))
        found = []
        for _, record in records:
            found += approvals.blocked(record, runs)
        return sorted(found, key=lambda e: str(e.get("time")), reverse=True)

    def apply(self, token, result, error):
        if token != self.generation:
            return
        self.reading = None
        if error is not None:
            self.message.setText(tr("Cannot read what was refused: {error}", error=printable_text(error)))
            return
        self.entries = list(result or [])
        self.show_entries()

    def visible_entries(self):
        kinds = self.filter.currentData()
        return [entry for entry in self.entries if kinds is None or entry.get("kind") in kinds]

    def show_entries(self):
        entries = self.visible_entries()
        keys = [(e.get("run"), e.get("question") or (e.get("kind"), e.get("what"))) for e in entries]
        rows = [[local_time(e.get("time")), printable(e.get("run") or ""), kind_label(e.get("kind")),
                 printable(e.get("what") or ""), printable(e.get("process") or ""), int(e.get("count") or 1)]
                for e in entries]
        colors = ["muted" if e.get("kind") in ("mode", "policy", "cut") else "warn" for e in entries]
        # The read every BLOCKED_INTERVAL mostly finds what is shown: the table is filled again only when a row
        # differs (300 rows took ~20 ms of the window's time every 5 s, and the list under the mouse was rebuilt).
        # The entries themselves (their actions, why) are always the newest: by_key and the buttons below.
        filled = (rows, colors, keys, theme.color("warn"), theme.color("muted"))  # (another theme: its colours)
        if filled != getattr(self, "filled", None):
            fill(self.table, rows, colors=colors, keys=keys)
            self.filled = filled
        self.by_key = dict(zip(keys, entries))
        run = self.header.run()
        self.empty.setVisible(not entries)
        self.empty.setText(tr("Nothing was refused.") if self.entries or run is not None else
                           tr("No sandbox runs: nothing to show."))
        self.counted.emit(len(self.entries))
        self.selection_changed()

    # -- the selection and the actions --

    def selected(self):
        return [self.by_key[key] for key in (row_key(self.table, row) for row in selected_rows(self.table))
                if key in getattr(self, "by_key", {})]

    def selection_changed(self):
        chosen = self.selected()
        if len(chosen) == 1:
            entry = chosen[0]
            lines = [why_text(entry)]
            if entry.get("reason"):
                lines.append(tr("sandbox-ai said: {reason}", reason=printable(entry["reason"])))
            # sandbox-ai offers nothing for some (a packet of another protocol: --allow would open every port of
            # it; a name that carries a canary token: never looked up): said, not left to buttons that are off.
            if not entry.get("actions") and entry.get("kind") in ("network", "rule", "unanswered", "denied"):
                lines.append(tr("Nothing can be allowed here: sandbox-ai would have to open more than was refused "
                                "(or the name carries a canary token, which is never looked up)."))
            self.detail.setText("\n".join(lines))
            lift = self.lift_of(entry)
            if lift is not None:  # (what lifts it, right beside why it was refused - audit r4 P6)
                self.detail.offer(*lift)
        else:
            self.detail.setText(tr("{count} selected", count=len(chosen)) if chosen else "")
        self.update_buttons()

    def lift_of(self, entry):
        """(words, what does it) of what lifts the refusal ENTRY from here, on the host of the start shown - the kill
        switch's cut (Lift the cut: at once, it only gives back), a block kept always for the project (Forget…),
        the run's taint (Untaint…), both asked first - or None. Before: the reason named the Sessions page, the
        Inspection tab or `sandbox-ai net untaint`."""
        kind, run = entry.get("kind"), entry.get("run")
        target = self.header.remote_target()
        host = target[0] if target is not None else "local"
        if kind not in ("cut", "blocked", "taint", "mode") or not backend.valid_run(run or ""):
            return None
        if kind == "mode":  # (dead-end round R15: the reason said "start again with a laxer mode", no way from here)
            return tr("Security mode…"), lambda: self.laxer_mode(host, run)

        def done(result, error):
            self.acting = None
            status, out, err = result if error is None else (1, "", printable_text(error))
            if status != 0:
                self.message.setText(printable_text((err or out).strip()[-500:]) or tr("exit status {status}",
                                                                                      status=status))
            else:
                self.message.setText("")
            self.refresh(force=True)

        def send(*args):
            self.acting = "lift"
            self.update_buttons()
            self.message.setText(tr("Working…"))
            background(self.sai.host_run, host, *args, timeout=90, owner=self, work=True, done=done)

        def on_host(text):
            return text if host == "local" else tr("On {host}: {text}", host=printable(host), text=text)
        if kind == "cut":
            return tr("Lift the cut"), lambda: send("net", "cut", run, "off", "--json")
        if kind == "taint":
            return tr("Untaint…"), lambda: ask_first(
                self, "net-untaint", tr("Untaint {run}", run=printable(run)), on_host(tr(
                    "Lift the taint of {run}? Untrusted content entered it; the rules for tainted runs (what it may "
                    "reach, what is asked) no longer hold until such content enters it again. Only when you checked "
                    "what came in.", run=printable(run))), tr("Untaint")) and send("net", "untaint", run)
        records = dict(self.header.records())
        record = next(iter(records.values()), {}) if target is not None else records.get(run) or {}
        project = record.get("workspace") if isinstance(record, dict) else None
        where = entry.get("target") if isinstance(entry.get("target"), dict) else {}
        value = where.get("host") or where.get("tcp")
        if not (isinstance(project, str) and project and isinstance(value, str) and value):
            return None
        return tr("Forget…"), lambda: ask_first(self, "approval-forget", tr("Forget"), on_host(tr(
            "Forget the block of {entry} for {project}? The project's next sandboxes ask again. Sandboxes running now "
            "keep refusing it until they end (allow it there on the Blocked tab).", entry=printable(value),
            project=printable(project))), tr("Forget")) and send("approvals", "forget", project, value)

    def laxer_mode(self, host, run):
        """The run's security mode changed on its host after the human picked one (security_mode.change: its plan,
        its one question, a restart where one is needed) - the way on of a refusal of kind mode."""
        from types import SimpleNamespace
        from . import security_mode
        records = dict(self.header.records())
        record = next(iter(records.values()), {}) if host != LOCAL else records.get(run) or {}
        record = record if isinstance(record, dict) else {}
        now = (record.get("mode") or {}).get("name") if isinstance(record.get("mode"), dict) else None
        modes = [mode for mode in reversed(security_mode.MODES) if mode != now]
        mode = choose(self, tr("Security mode: {run}", run=printable(run)), tr(
            "The security mode {mode} of {run} refuses it. Change it to:", mode=printable(now or "?"),
            run=printable(run)), [(mode, security_mode.mode_label(mode)) for mode in modes], destructive=tuple(modes))
        if mode is None:
            return
        instance = SimpleNamespace(kind="session", state="running", host=host, name=record.get("name") or run,
                                   run=run if host == LOCAL else None, record={**record, "run": run})
        security_mode.change(self, self.sai, instance, mode, done=lambda result: self.refresh(force=True))

    def update_buttons(self):
        chosen = self.selected()
        busy = self.acting is not None
        for action, button in self.buttons.items():
            possible = bool(chosen) and all(action in (entry.get("actions") or []) for entry in chosen)
            why = None if possible else (tr("Choose what was refused first.") if not chosen else
                                         tr("Not possible for everything selected (the reason, the security mode or "
                                            "the administrator's policy)."))
            set_enabled(button, possible and not busy, why)

    def act(self, action, chosen=None):
        """ACTION on the entries CHOSEN (default: those selected here; the Approvals table hands its Refused rows)."""
        chosen = [entry for entry in (self.selected() if chosen is None else chosen)
                  if action in (entry.get("actions") or [])]
        if not chosen or self.acting is not None:
            return
        host = next((entry["host"] for entry in chosen if entry.get("host")), LOCAL)
        if action in ("trust-ca", "pass-unopened") or (
                action == "allow-guard" and (chosen[0].get("guard") or {}).get("category") == "untrusted-certs"):
            # (an untrusted certificate: the window Certificates and TLS, on the tab for what was asked, the host chosen)
            from . import certificates_window
            entry = chosen[0]
            guard = entry.get("guard") or {}
            certificates_window.open_window(self.window(), self.sai, host, str(entry.get("run") or ""),
                                            title=str(entry.get("run") or ""),
                                            preselect={"tab": {"trust-ca": "ca", "pass-unopened": "unopened"}.get(
                                                action, "certificates"), "host": entry.get("certificate_host") or guard.get("host"),
                                                "value": guard.get("value")})
            return
        if action == "allow-guard":  # (the URL guard's refusal: the window Security test allowances, preselected)
            from . import test_actions_window
            entry = chosen[0]
            guard = entry.get("guard") or {}
            test_actions_window.open_window(self.window(), self.sai, host, str(entry.get("run") or ""),
                                            title=str(entry.get("run") or ""),
                                            preselect={"category": guard.get("category"), "host": guard.get("host"),
                                                       "value": guard.get("value")})
            return
        where = (lambda text: text) if host == LOCAL else (lambda text: tr("On {host}: {text}", host=printable(host),
                                                                             text=text))
        # Every one it acts on is named, or counted past the first ones (it named 12 and allowed them all).
        what = listing([printable(entry.get("what") or "") for entry in chosen])
        if action == "allow-run":
            if not ask_first(self, "net-allow", tr("Allow for this run?"),
                             where(tr("The sandbox may do this until it ends:") + "\n" + what),
                             tr("Allow for this run")):
                return
        elif action == "allow-always":
            text = self.always_text(chosen)
            if text is None or not ask_first(self, "net-allow", tr("Allow always for this project?"), where(text),
                                             tr("Allow always")):
                return
        # sandbox-ai there (a start of another host: over SSH), as `sandbox-ai ARGS` here.
        call = self.sai.call if host == LOCAL else functools.partial(self.sai.host_run, host)

        # In the thread, after the question above (ask_first): what each entry needs.
        def run_actions(action, chosen, records):
            """Each entry's commands (in the thread): [(entry, (status, out, err))]."""
            done = []
            for entry in chosen:
                run, question = str(entry.get("run") or ""), entry.get("question")
                option = target_option(entry.get("target"))
                try:
                    if action == "ask-again":
                        result = call("approvals", "ask-again", question, timeout=60)
                    elif action == "deny-run":
                        result = call("approvals", "deny", question, "--scope", "run", timeout=60)
                    elif action in ("allow-run", "allow-always") and question and \
                            entry.get("question_kind") == "dns" and entry.get("kind") != "network":
                        # A lookup the agent asked about: as an answer to it, only the name's public addresses are
                        # opened (the agent chose the name; it may point at this host or the LAN), "always" kept as
                        # such an answer is (approvals allow ID: decide_again), never as the project's --allow-host.
                        scope = "always" if action == "allow-always" else "run"
                        result = call("approvals", "allow", question, "--scope", scope, timeout=90)
                    elif action == "allow-run" and question and entry.get("question_kind") != "dns" and not (
                            entry.get("kind") == "network" and option):
                        result = call("approvals", "allow", question, "--scope", "run", timeout=60)
                    elif option:  # a destination: as sandbox-ai net allow (resolved through the run's VPN or Tor)
                        keep = ["--keep"] if action == "allow-always" else []
                        # A name the agent looked up: only its public addresses (--keep: remembered as an approval).
                        public = ["--public-only"] if option[0] == "--allow-host" else []
                        result = call("net", "allow", run, *option, *public, *keep, timeout=90)
                        if question and result[0] == 0:
                            call("approvals", "ask-again", question, timeout=60)  # no remembered deny left
                    elif host != LOCAL:  # an exception rule is written into a ruleset of this machine: not for there
                        result = (1, "", tr("An exception rule is written into a ruleset of this machine: for a "
                                            "start of another host, allow it for the run, or add the rule there."))
                    else:  # allow-always for a request or tool call: an exception rule, then allowed for this run
                        plan = self.sai.module("approvals").rule_exception(records.get(run) or {}, entry, write=True)
                        result = (0, json.dumps(plan), "")
                        if question:
                            result = call("approvals", "allow", question, "--scope", "run", timeout=60)
                except (ValueError, OSError) as exc:
                    result = (1, "", error_words(exc))
                done.append((entry, result))
            return done

        records = dict(self.header.runs)
        self.acting = background(run_actions, action, chosen, records, timeout=ACTION_WAIT, work=True,
                                 done=lambda result, error: self.acted(action, result, error))
        self.message.setText(tr("Working…"))
        self.update_buttons()

    def always_text(self, chosen):
        """What "Allow always" changes for CHOSEN, said before it is done (None: refused, said)."""
        lines = []
        approvals = self.sai.module("approvals")
        for entry in chosen:
            option = target_option(entry.get("target"))
            if (entry.get("question") and entry.get("question_kind") == "dns" and entry.get("kind") != "network") or \
                    (option and option[0] == "--allow-host"):
                lines.append(tr("{what}: allowed always for this project as a name: only its public addresses are "
                                "opened, now and at every later start.",
                                what=printable(entry.get("what"))))
                continue
            if option:
                lines.append(tr("{what}: {option} goes into the project's .sandbox-ai.json (trusted at once); every "
                                "later start of the project may reach it.", what=printable(entry.get("what")),
                                option=" ".join(option)))
                continue
            record = self.header.runs.get(entry.get("run"))
            try:
                plan = approvals.rule_exception(record or {}, entry)
            except (ValueError, OSError, AttributeError) as exc:
                warn(self, tr("Allow always"), tr("{what}: {error}", what=printable(entry.get("what")),
                                                  error=printable_text(exc)), modal=False)
                return None
            rule = json.dumps(plan["rule"], ensure_ascii=False)
            if plan["where"] == "own":
                lines.append(tr("{what}: the rule {rule} goes first into your own ruleset {path}; the running sandbox "
                                "reads it again at once.", what=printable(entry.get("what")), rule=printable(rule),
                                path=printable(plan["path"])))
            elif plan["where"] == "project":
                lines.append(tr("{what}: the rule {rule} goes first into the project's own ruleset (its "
                                ".sandbox-ai.json, trusted at once); it holds from the next start, and this run "
                                "allows it now.", what=printable(entry.get("what")), rule=printable(rule)))
            else:
                lines.append(tr("{what}: {original} is a preset's or someone else's ruleset and stays as it is. A "
                                "copy of it with the rule {rule} first is written to {path}; a start uses it only in "
                                "place of the original (Board › Approvals and rules). This run allows it now.",
                                what=printable(entry.get("what")), original=printable(plan.get("original")),
                                rule=printable(rule), path=printable(plan["path"])))
        return "\n\n".join(lines)

    def acted(self, action, result, error):
        self.acting = None
        if error is not None:
            self.message.setText(tr("Not done: {error}", error=printable_text(error)))
        else:
            failed = [(entry, err or out) for entry, (status, out, err) in result if status != 0]
            if failed:
                self.message.setText("\n".join(tr("{what}: {error}", what=printable(entry.get("what")),
                                                  error=printable_text(said_fix.ending(why, "?"))) for entry, why in failed[:6]))
            else:
                cut = [entry for entry, _ in result if self.cut_of(entry.get("run"))]
                self.message.setText(tr("Done.") + ((" " + tr("The kill switch holds: what you allowed stays cut until "
                                                              "the cut is lifted.")) if cut and action.startswith(
                                                                  "allow") else ""))
        self.update_buttons()
        self.refresh(force=True)

    def cut_of(self, run):
        if self.header.remote_target() is not None:
            return False  # (another host's kill switch: not known here)
        record = self.header.runs.get(run)
        try:
            return bool(record) and bool(self.sai.module("net").cut_state(record["directory"]))
        except Exception as _exc:  # noqa: BLE001 - not known: not said
            applog.swallowed("approvals_sections", "BlockedSection.cut_of: not known: not said", _exc)
            return False


# What a start opened, by the source sandbox-ai names (net show --json "started": agent_sandbox.reach), and the kind.
REACH_SOURCES = {"provider": N_("the agent's provider"), "frontier": N_("--frontier"), "profile": N_("the profile"),
                 "project": N_("the project file"), "option": N_("the start's own options"),
                 "approved": N_("approved always"), "toolchain": N_("a toolchain's registries"),
                 "git-login": N_("a Git login"), "api-key": N_("an API key"), "publish": N_("a publish login"),
                 "llm": N_("--llm"), "feature": N_("an agent feature"), "policy": N_("the administrator's policy"),
                 "again": N_("released again at its resume (this run only)")}
REACH_KINDS = {"preset": N_("HTTPS (port 443)"), "https": N_("HTTPS (port 443)"), "wildcard": N_("host wildcard"),
               "tcp": N_("TCP port"), "network": N_("every port and protocol"), "host-port": N_("a port of this computer"),
               "dns": N_("DNS (lookups)"), "everything": N_("every destination (--egress-all-allow)"),
               "nothing": N_("no network (--offline)")}
REACH_HOLDS = {"every start of the project": N_("every start of the project")}


def unresolved_text(name, mark):
    """NAME marked as one that did not resolve at its start (MARK: {"error", "text"}): looked up when the agent asks
    for it, or (NXDOMAIN) a name that does not exist."""
    if isinstance(mark, dict) and mark.get("error") == "no_name":
        return tr("{name} (does not exist)", name=name)
    return tr("{name} (not resolved yet)", name=name)


def started_rows(shown):
    """The rows of what its start opened (SHOWN["started"], of runs whose sandbox-ai records it): destination, names,
    kind, why (its source) and how long it holds; never revoked from here (they are its start's: its options or its
    project file)."""
    rows = []
    for entry in shown.get("started") if isinstance(shown.get("started"), list) else []:
        if not isinstance(entry, dict):
            continue
        what = str(entry.get("what") or "")
        hosts = [str(h) for h in entry.get("hosts") or [] if isinstance(h, str)]
        source = entry.get("source")
        why = tr(REACH_SOURCES[source]) if source in REACH_SOURCES else str(source or "")
        if entry.get("detail"):
            why += f" ({entry['detail']})"
        holds = entry.get("scope")
        marks = entry.get("unresolved")  # a name that did not resolve at its start (net show drops it once pinned)
        if isinstance(marks, dict) and entry.get("kind") == "https" and "error" in marks:
            what = unresolved_text(what, marks)
        elif isinstance(marks, dict):
            hosts = [unresolved_text(host, marks[host]) if host in marks else host for host in hosts]
        kind = tr(REACH_KINDS[entry.get("kind")]) if entry.get("kind") in REACH_KINDS else str(entry.get("kind") or "")
        held = tr(REACH_HOLDS[holds]) if holds in REACH_HOLDS else str(holds) if holds else tr("this start")
        common = {"kind": kind, "why": why, "holds": held, "revoke": None, "start": True, "source": str(source or ""),
                  "origin": "start",
                  # (what net show said of it, untranslated: where a window of its own looks for the option that names it)
                  "reach": {"kind": str(entry.get("kind") or ""), "what": str(entry.get("what") or ""),
                            "detail": entry.get("detail") if isinstance(entry.get("detail"), str) else None}}
        if len(hosts) > 1:  # a preset or a list of names: one row for the entry, each name under it
            rows.append({**common, "destination": what, "names": tr("names: {count}", count=len(hosts)),
                         "children": [{**common, "destination": host, "names": "", "host_row": True, "child": True}
                                      for host in sorted(hosts, key=name_key)]})
            continue
        rows.append({**common, "destination": ", ".join(hosts) if hosts else what,
                     "names": "" if source == "provider" or not hosts else what, "host_row": bool(hosts)})
    return rows


def name_key(name):
    """The sort key of a host NAME: its labels from the right, so a domain's subdomains stand together
    (example.org, api.example.org, www.example.org, then example.net's)."""
    text = str(name).lower()
    return tuple(reversed(text.split("."))), text


def address_key(address):
    """The sort key of an ADDRESS (numbers first, in numeric order; IPv4 before IPv6; text last)."""
    import ipaddress
    try:
        value = ipaddress.ip_address(str(address).strip("[]"))
        return 0, value.version, int(value), str(address)
    except ValueError:
        return 1, 0, 0, str(address)


LISTED_NAMES = 25  # what a Revoke question lists (then how many more)


GROUP_TITLES = {"run": N_("Allowed during this run"), "answer": N_("Released from a question during this run"),
                "by_name": N_("Passed by name (not released by you)")}
GROUP_ORDER = ("run", "answer", "by_name")
EVERYTHING_NETS = ("0.0.0.0/0", "::/0")  # what "Allow everything" opens (as sandbox-ai mode's "everything": + --dns)
STRICT_MODES = ("high", "paranoid")  # modes.STRICT: they refuse what a running sandbox would open beyond its start


def group_of(row):
    """The key of the group ROW belongs to: where it comes from (this run: allowed by you, released from a question,
    passed by name; or its start, by source)."""
    origin = row.get("origin") or "run"
    return ("start", row.get("source") or "") if origin == "start" else (origin,)


def group_title(key):
    if key[0] == "start":
        label = tr(REACH_SOURCES[key[1]]) if key[1] in REACH_SOURCES else key[1] or tr("unknown")
        return tr("At its start: {source}", source=label)
    return tr(GROUP_TITLES[key[0]])


def group_rank(key):
    if key[0] in GROUP_ORDER:
        return GROUP_ORDER.index(key[0]), 0
    sources = list(REACH_SOURCES)
    return len(GROUP_ORDER), sources.index(key[1]) if key[1] in sources else len(sources)


def leaf_count(rows):
    """How many entries ROWS stand for (an Addresses container: the addresses in it)."""
    return sum(len(row["children"]) if row.get("container") else 1 for row in rows)


def allowed_groups(rows):
    """ROWS (allowed_rows + started_rows) in groups by where they come from, each [{"key", "title", "rows"}]: names
    first (a domain's subdomains together), then the addresses without a name under one "Addresses" row, then the
    rest (TCP ports, networks, DNS ...) as given. A row's "children" (a name's addresses, a preset's names) hang
    under it."""
    found = {}
    for row in rows:
        found.setdefault(group_of(row), []).append(row)
    groups = []
    for key in sorted(found, key=group_rank):
        members = found[key]
        names = sorted([r for r in members if r.get("name_row") or r.get("host_row")], key=lambda r: name_key(
            r["destination"]))
        bare = sorted([r for r in members if r.get("address_row")], key=lambda r: address_key(r["destination"]))
        rest = [r for r in members if r not in names and r not in bare]
        shown = names + ([{"destination": tr("Addresses"), "names": tr("addresses: {count}", count=len(bare)),
                           "kind": "", "revoke": None, "container": True, "children": bare, "origin": key[0],
                           "source": key[1] if key[0] == "start" else ""}] if bare else []) + rest
        groups.append({"key": key, "title": group_title(key), "rows": shown})
    return groups


def selection_rows(node, items):
    """The rows a selection of NODE (a group, an Addresses row, a row, an address under a name) stands for: those
    shown (not filtered away); an address stands for its name."""
    if node.get("group") or node.get("container"):
        for row in node.get("rows") or node.get("children") or []:
            item = items.get(id(row))
            if item is None or not item.isHidden():
                yield from selection_rows(row, items)
    elif node.get("parent") is not None:
        yield from selection_rows(node["parent"], items)
    else:
        yield node


def revocable(node, items):
    """The rows a selection of NODE takes back: those of selection_rows that Revoke can take."""
    for row in selection_rows(node, items):
        if row.get("revoke"):
            yield row


def revoke_options(chosen):
    """The options of one `net revoke` for the rows CHOSEN: each option once (a name of a released domain stands for
    its domain: several of them give it once)."""
    options, seen, tokens = [], set(), [token for r in chosen if not r.get("variable") for token in r["revoke"]]
    index = 0
    while index < len(tokens):
        pair = tuple(tokens[index:index + 2]) if tokens[index].startswith("--") and index + 1 < len(tokens) and \
            not tokens[index + 1].startswith("--") else (tokens[index],)
        index += len(pair)
        if pair not in seen:
            seen.add(pair)
            options.extend(pair)
    return options


def everything_refusal(record):
    """Why the run RECORD's security mode refuses opening everything (net allow --allow-net 0.0.0.0/0 --dns), or None.
    A mode refuses what its record's "refuses" lists; a strict mode whose record does not say refuses it as well."""
    mode = record.get("mode") if isinstance(record, dict) and isinstance(record.get("mode"), dict) else {}
    listed = mode.get("refuses")
    refused = [option for option in ("--allow", "--dns") if option in (listed or [])]
    if refused or (mode.get("name") in STRICT_MODES and not listed):
        return tr("The security mode {mode} of this sandbox refuses it: a running sandbox opens nothing its mode "
                  "refuses.", mode=printable(mode.get("name") or "?"))
    return None


class AllowedSection(QWidget):
    """Everything the sandbox shown may reach now, and why: what its start opened, each with its source and how long it
    holds (net show's "started"), and what was allowed during the run (sandbox-ai net allow, this page, answers for the
    run or always), from `sandbox-ai net show --json`; Revoke takes back what was allowed during the run.

    Shown as a tree: a group per source (this run: allowed by you, released from a question; its start: provider,
    options, project file ...), in it a row per name with its addresses folded under it, the addresses without a name
    under one Addresses row, then TCP ports, networks, DNS ... A filter narrows it to what holds its text (a name, an
    address, a port). Allow everything… opens the run's network to every address (asked first, and not where its
    security mode refuses it)."""
    counted = Signal(int)

    def __init__(self, sai, header):
        super().__init__()
        self.sai, self.header = sai, header
        self.rows, self.reading, self.generation = [], None, 0
        self.groups, self.nodes, self.items = [], [], {}
        self.opened, self.building = {}, False  # which rows the human folded open (by key), kept over a refresh
        self.rows_run = None  # the run the rows are of (the header may show another one while it is read)
        self.unread = None  # what a chosen run's failed read said (no_run_why)
        layout = QVBoxLayout(self)
        self.revoke = QPushButton(tr("Revoke…"))
        self.revoke.setAccessibleName(tr("Revoke"))
        self.revoke.setToolTip(tr("The sandbox may no longer reach it (a connection open to it now ends too). "
                                  "A name takes all its addresses back; a group, everything in it shown."))
        self.revoke.clicked.connect(self.revoke_selected)
        # Opens the run's network to every address for this run: asked first (what it does), refused by the strict
        # security modes (the button then says so), and taken back with Revoke (0.0.0.0/0 and ::/0 are rows then).
        self.everything = QPushButton(tr("Allow everything…"))
        self.everything.setAccessibleName(tr("Allow everything"))
        self.everything.setToolTip(tr("Open the sandbox's network to every address for this run (sandbox-ai net "
                                      "allow --allow-net 0.0.0.0/0 --allow-net ::/0 --dns)"))
        self.everything.clicked.connect(lambda _=False: self.allow_everything())
        # What Sessions › What it may reach… offered in a window of its own until 2026-11-24 (one view now, user's
        # proposal E): Untaint…, Keep for later starts… (everything: also what approvals opened once or for the run)
        # and the plain text of `sandbox-ai net show` to copy.
        self.untaint = QPushButton(tr("Untaint…"))
        self.untaint.setAccessibleName(tr("Untaint"))
        self.untaint.clicked.connect(lambda _=False: self.untaint_run())
        # The pause of its writes (repeated refusals by the privacy check: net show's privacy_pause), lifted early.
        self.resume_writes = QPushButton(tr("Resume writes…"))
        self.resume_writes.setAccessibleName(tr("Resume writes"))
        self.resume_writes.clicked.connect(lambda _=False: self.resume_writes_run())
        # Whose HTTPS and HTTP the proxy reads the name of before it asks (net show's "peek"; sandbox-ai net peek).
        self.peek = QPushButton(tr("Name before the question…"))
        self.peek.clicked.connect(lambda _=False: self.peek_run())
        self.keep = QPushButton(tr("Keep for later starts…"))
        self.keep.setToolTip(tr("Keep it for later starts: the names and addresses you allowed (or approved always), "
                                "wildcards, networks, DNS, host ports, devices and workspaces added go into the "
                                "project's trusted .sandbox-ai.json; no Git logins (sandbox-ai net show --keep)"))
        self.keep.clicked.connect(lambda _=False: self.keep_run(False))
        self.keep_all = QPushButton(tr("Keep everything for later starts…"))
        self.keep_all.setToolTip(tr("Keep for later starts also what approvals opened once or for the run (sandbox-ai "
                                    "net show --keep-all)"))
        self.keep_all.clicked.connect(lambda _=False: self.keep_run(True))
        self.copy = QPushButton(tr("Copy as text"))
        self.copy.setAccessibleName(tr("Copy what it may reach as text"))
        self.copy.setToolTip(tr("Copy the whole list, as sandbox-ai net show prints it, to the clipboard"))
        self.copy.clicked.connect(lambda _=False: self.copy_text())
        self.expand = QPushButton(tr("Unfold all"))
        self.expand.setToolTip(tr("Show the addresses of every name"))
        self.expand.clicked.connect(lambda _=False: self.fold(True))
        self.collapse = QPushButton(tr("Fold all"))
        self.collapse.setToolTip(tr("Show the names and groups only"))
        self.collapse.clicked.connect(lambda _=False: self.fold(False))
        refresh = self.refresh_button = QPushButton(tr("Refresh"))
        refresh.setAccessibleName(tr("Refresh what it may reach"))
        refresh.clicked.connect(lambda: self.refresh())
        self.summary = plain_label(role="secondary", selectable=True)
        layout.addWidget(flow(*self.bar_buttons()))
        # A button made here that a bar leaves out (AllowancesPanel has its own set: no Allow everything…, no Resume
        # writes…) is the section's, hidden: parentless it would live on, and the click it holds would keep the section
        # and its window after they closed.
        for button in (self.revoke, self.everything, self.untaint, self.resume_writes, self.peek, self.keep,
                       self.keep_all, self.copy, self.expand, self.collapse, self.refresh_button):
            if button.parent() is None:
                button.setParent(self)
                button.hide()
        layout.addWidget(self.summary)
        self.filter = QLineEdit()
        self.filter.setClearButtonEnabled(True)
        self.filter.setAccessibleName(tr("Filter what it may reach"))
        self.filter.setPlaceholderText(tr("Filter: a name, an address or a port"))
        self.filter.setToolTip(tr("Show only what holds this text: in a name, an address or a port"))
        self.filter.textChanged.connect(lambda _=None: self.apply_filter())
        layout.addWidget(self.filter)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(5)
        self.tree.setHeaderLabels([tr("Destination"), tr("Addresses or names"), tr("Kind"), tr("Why"),
                                   tr("Holds for")])
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setAccessibleName(tr("Allowed now"))
        tables.setup(self.tree, 0, (2,))
        self.tree.itemSelectionChanged.connect(self.update_buttons)
        self.tree.itemExpanded.connect(lambda item: self.folded(item, True))
        self.tree.itemCollapsed.connect(lambda item: self.folded(item, False))
        list_menu(self.tree, lambda: self.menu_buttons())
        layout.addWidget(self.tree, 1)
        layout.addWidget(explanation(tr("Everything it may reach now, grouped by source: this run (Allow…, an "
                                        "answer) or its start (provider, options, project file, kept approvals). "
                                        "Unfold a name to see its addresses. Revoke takes back what this run added; "
                                        "Keep for later starts writes it into the project file.")))
        self.message = plain_label(selectable=True, log="approvals")
        layout.addWidget(self.message)
        self.taint = None  # the run's taint as net show says it ({"tainted", "since", "source"}), None: not said
        self.pause = None  # the pause of its writes as net show says it ({"until", "pauses"}), None: not paused
        self.peek_parts = None  # whose names the proxy reads first, as net show says it ({part: bool}), None: not said
        self.update_buttons()

    def bar_buttons(self):
        """The buttons above the list, in order (a window of its own: AllowancesPanel has its own set)."""
        return [self.revoke, self.everything, self.untaint, self.resume_writes, self.peek, self.keep, self.keep_all,
                self.copy, self.expand, self.collapse, self.refresh_button]

    def menu_buttons(self):
        """The commands of the buttons in the list's right-click menu (None: a separator line)."""
        return [self.revoke, self.everything, None, self.untaint, self.resume_writes, self.peek, self.keep, self.keep_all,
                None,
                self.copy, self.expand, self.collapse, self.refresh_button]

    def ask_first(self, parent, action, title, text, accept, proceed, **kwargs):
        """PROCEED() once the human confirmed ACTION (widgets.ask_first: the app's one confirmation policy, PARENT and
        KWARGS as it takes them). A window of its own asks inside itself instead (AllowancesPanel); the name is the
        policy's, so that the walk over the app's mutating calls (tests/test_references.py) sees each asks first."""
        if ask_first(parent, action, title, text, accept, **kwargs):
            proceed()

    def refresh(self):
        run = self.header.run()
        self.generation += 1
        token = self.generation
        if run in (None, ALL):
            self.apply(token, None, None)
            return
        target = self.header.remote_target()
        if target is not None:  # a start of another host: what it may reach, read there
            self.reading = background(self.sai.host_run, target[0], "net", "show", target[1], "--json", timeout=90,
                                      done=lambda result, error: self.apply(token, result, error, run, target))
            return
        self.reading = background(self.sai.call, "net", "show", run, "--json", timeout=60,
                                  done=lambda result, error: self.apply(token, result, error, run, (LOCAL, run)))

    def apply(self, token, result, error, run=None, target=None):
        if token != self.generation:
            return
        self.reading = None
        self.rows_run = run if result is not None and error is None and result[0] == 0 else None
        # (a chosen run's read that failed: what the buttons say then - not "choose one above"; audit r5 S17)
        self.unread = None if self.rows_run is not None or run is None else \
            printable_text(error or result[2] or result[1] or "").strip()[-300:] or "?"
        # (where the rows were read: kept with them - a start that ended meanwhile leaves the header's list of other
        # hosts' starts, and "HOST:NAME" must never be taken for the name of a run of this machine)
        self.rows_target = target if self.rows_run is not None else None
        run_shown = self.header.run()
        self.taint, self.pause = None, None
        if result is None and error is None:
            self.rows = []
            self.summary.setText(tr("Choose one running sandbox above to see what it may reach.") if run_shown == ALL
                                 else tr("No sandbox runs: nothing to show."))
        elif error is not None or result[0] != 0:
            self.rows = []
            self.summary.setText(tr("Cannot read it: {error}", error=printable_text(error or result[2] or result[1])))
        else:
            try:
                shown = json.loads(result[1])
            except (ValueError, RecursionError):
                shown = {}
            self.rows = allowed_rows(shown)
            by_name = sum(1 for row in self.rows if row.get("by_name"))
            added = len(self.rows) - by_name
            self.rows += started_rows(shown)
            self.taint = shown.get("taint") if isinstance(shown.get("taint"), dict) else None
            self.pause = shown.get("privacy_pause") if isinstance(shown.get("privacy_pause"), dict) else None
            self.peek_parts = shown.get("peek") if isinstance(shown.get("peek"), dict) and shown["peek"] else None
            self.summary.setText(tr("{count} destinations allowed during this run", count=added) + (
                ", " + tr("{count} at its start", count=len(self.rows) - added - by_name)
                if len(self.rows) > added + by_name else "") + (
                ", " + tr("{count} passed by name", count=by_name) if by_name else "") + (
                "  " + tr("(the kill switch cuts them now: {mode})", mode=printable(shown["cut"]))
                if shown.get("cut") else "") + taint_line(self.taint) + decide_line(shown.get("decide")) +
                kept_line(shown.get("kept")) + (
                "  " + tr("Writes paused by the privacy check until {until}", until=printable(
                    self.pause.get("until") or "?")) if self.pause else ""))
        self.summary.setToolTip(safe_tooltip(self.summary.text()))  # (the whole of it where steady_text clips it)
        self.groups = allowed_groups(self.rows)
        self.populate()
        self.counted.emit(len(self.rows))
        self.update_buttons()

    def steady_text(self, lines=3):
        """The summary line asks for LINES lines at the most (the rest is in its tooltip): a long error read out of a
        sandbox that does not answer yet must not make this tab - and, in a tab row, the page - higher, which moved the
        list of questions when one arrived (tests/test_approvals_steady.py)."""
        self.summary.setMaximumHeight(self.summary.fontMetrics().lineSpacing() * lines + 4)

    # -- the tree

    def populate(self):
        """The tree from self.groups: what was selected or unfolded stays so (by key), a name's addresses are folded."""
        tree = self.tree
        previous = {node["key"] for node in self.nodes if node.get("item") is not None and node["item"].isSelected()}
        tree.setUpdatesEnabled(False)
        self.building = True
        tree.blockSignals(True)
        try:
            tree.clear()
            self.nodes, self.items = [], {}
            for group in self.groups:
                node = {"group": True, "key": ("group", group["key"]), "rows": group["rows"], "title": group["title"],
                        "destination": group["title"], "names": "", "kind": "", "revoke": None, "search": "",
                        "open": True}
                self.add(tree, node, bold=True)  # (the tree as parent: a top-level item)
                node["item"].setFirstColumnSpanned(True)  # (its title whole: no cell of its own to cut it short)
                for row in group["rows"]:
                    self.add_row(node["item"], group["key"], row)
        finally:
            tree.blockSignals(False)
            self.building = False
        for node in self.nodes:
            if node["key"] in previous:
                node["item"].setSelected(True)
        self.apply_filter()
        tables.fit_columns(tree)
        tree.setUpdatesEnabled(True)

    def add_row(self, parent, group, row, under=None):
        row["key"] = (group, "addresses") if row.get("container") else (group, row_identity(row)) if under is None \
            else (under["key"], "child", row["destination"])
        row["search"] = "" if row.get("container") else " ".join(
            [str(row["destination"]), "" if row.get("addresses") else str(row.get("names") or "")]).lower()
        row["open"] = False
        if row.get("child"):  # (an address under its name stands for the name: Revoke takes the name)
            row["parent"] = under
        self.add(parent, row)
        for child in row.get("children") or []:
            self.add_row(row["item"], group, child, under=row)
        if row.get("container"):
            row["rows"] = row["children"]

    def add(self, parent, node, bold=False):
        """One item under PARENT for NODE (a group, a row, an address); NODE keeps it as node["item"]."""
        title = node["destination"]
        item = QTreeWidgetItem(parent, [printable(title), printable(node.get("names") or ""),
                                        (node.get("kind") or "") + (
                                            f" [{printable(node['host_kind'])}]" if node.get("host_kind") else ""),
                                        printable(node.get("why") or (
                                            "" if node.get("group") or node.get("container") or node.get("child")
                                            else tr("allowed during this run"))),
                                        printable(node.get("holds") or (
                                            "" if node.get("group") or node.get("container") or node.get("child")
                                            else tr("until it ends")))])
        if bold:
            font = item.font(0)
            font.setBold(True)
            item.setFont(0, font)
        tip = printable(title)
        item.setToolTip(0, tip)
        item.setData(0, Qt.ItemDataRole.UserRole, len(self.nodes))
        node["item"] = item
        self.nodes.append(node)
        self.items[id(node)] = item
        return item

    def node_of(self, item):
        index = item.data(0, Qt.ItemDataRole.UserRole)
        return self.nodes[index] if isinstance(index, int) and 0 <= index < len(self.nodes) else None

    def folded(self, item, open_):
        if self.building:
            return
        node = self.node_of(item)
        if node is not None and not self.filter.text().strip():
            self.opened[node["key"]] = open_

    def fold(self, open_):
        """Unfold or fold every name and group (what the human did stays, by key, over a refresh)."""
        for node in self.nodes:
            if node.get("children") or node.get("rows"):
                self.opened[node["key"]] = open_ or bool(node.get("group"))
        self.apply_filter()

    def apply_filter(self):
        """Show what holds the filter's text (in a name, an address, a port): a name whose address matches is shown
        unfolded, a name that matches shows all its addresses; a group's count says how many of its entries remain."""
        needle = self.filter.text().strip().lower()
        self.building = True
        try:
            for node in self.nodes:
                if node.get("group"):
                    shown = sum(self.show(row, needle, False) for row in node["rows"])
                    total = leaf_count(node["rows"])
                    item = node["item"]
                    item.setHidden(bool(needle) and shown == 0)
                    item.setText(0, tr("{title} ({shown} of {count})", title=node["title"], shown=shown, count=total)
                                 if needle else tr("{title} ({count})", title=node["title"], count=total))
                    item.setExpanded(self.opened.get(node["key"], True))
        finally:
            self.building = False
        self.update_buttons()

    def show(self, node, needle, forced):
        """Show or hide NODE and below for NEEDLE; FORCED: its parent matched, so all that hangs under it is shown.
        How many entries of it are shown."""
        container = bool(node.get("container"))
        own = not needle or forced or (not container and needle in node["search"])
        seen = sum(self.show(kid, needle, own and not container) for kid in node.get("children") or [])
        visible = own or seen > 0
        item = node["item"]
        item.setHidden(not visible)
        if node.get("children"):
            item.setExpanded(True if needle and seen and not own else self.opened.get(node["key"], False))
        if container:
            item.setText(1, tr("addresses: {count}", count=seen))
            return seen
        return 1 if visible else 0

    def selected(self):
        """The rows Revoke would take back for the selection (a group: what it holds and is shown; a name: it; an
        address: its name), each once."""
        chosen, seen = [], set()
        for item in self.tree.selectedItems():
            node = self.node_of(item)
            for row in revocable(node, self.items) if node is not None else ():
                if id(row) not in seen:
                    seen.add(id(row))
                    chosen.append(row)
        return chosen

    def everything_why(self):
        """Why Allow everything is not possible now, or None."""
        if self.rows_run in (None, ALL):
            return self.no_run_why()
        for row in self.rows:
            if row.get("destination") in EVERYTHING_NETS and row.get("revoke") == ["--allow", row["destination"]] or \
                    row.get("kind") == tr(REACH_KINDS["everything"]):
                return tr("It may reach every address already (Revoke takes it back).")
        record = self.header.remote.get(self.rows_run) or self.header.runs.get(self.rows_run)
        return everything_refusal(record)

    def no_run_why(self):
        """Why the buttons that need one run's rows have none: its read failed (said, a click reads again), else
        none is chosen."""
        unread = getattr(self, "unread", None)
        return tr("What it may reach could not be read: {error}", error=unread) if unread else \
            tr("Choose one running sandbox above first.")

    def read_fix(self, button, why):
        """What a click on BUTTON does while the run's read failed: what WHY names (the update of a too-old
        sandbox-ai, a host's SSH fix: then the read), else the read again. None: nothing failed."""
        if not why or not getattr(self, "unread", None):
            return None
        from . import ssh_offer, update_offer
        return update_offer.click_fix(button, why, again=self.refresh) or \
            ssh_offer.click_fix(button, why, again=self.refresh) or self.refresh

    def update_buttons(self):
        set_enabled(self.revoke, bool(self.selected()), tr("Choose what to revoke first."))
        one = None if self.rows_run not in (None, ALL) else self.no_run_why()
        for button in (self.keep, self.keep_all, self.copy):
            set_enabled(button, one is None, one, fix=self.read_fix(button, one))
        why = self.everything_why()
        set_enabled(self.everything, why is None, why,
                    fix=self.read_fix(self.everything, why) if self.rows_run in (None, ALL) else self.laxer_fix(why))
        tainted = isinstance(self.taint, dict) and bool(self.taint.get("tainted"))
        why = one or (None if tainted else tr("It is not tainted: no untrusted content entered it (or its taint was "
                                               "taken back)."))
        set_enabled(self.untaint, why is None, why)
        if why is None:
            self.untaint.setToolTip(tr("Take back the run's taint (sandbox-ai net untaint): only once you checked "
                                       "the untrusted content that entered it"))
        why = one or (None if self.pause else tr("Its writes are not paused."))
        set_enabled(self.resume_writes, why is None, why)
        if why is None:
            self.resume_writes.setToolTip(tr("Let it write again now (sandbox-ai net resume-writes): its writes were "
                                             "paused after repeated refusals by the privacy check"))

        why = one or (None if self.peek_parts else tr("It reads no name first: every connection it was not allowed is "
                                                      "asked about by its address."))
        set_enabled(self.peek, why is None, why)
        if why is None:
            self.peek.setToolTip(safe_tooltip(tr(
                "The proxy reads the name an HTTPS or HTTP connection sends before it asks; off: it is asked about by "
                "its address, and a port scan sees what is really open (sandbox-ai net peek). Now: {parts}",
                parts=peek_text(self.peek_parts))))

    def peek_run(self):
        """`sandbox-ai net peek RUN --part PART on|off` (on its host): one part's setting switched, as chosen."""
        target = self.target()
        if target is None or not self.peek_parts:
            return
        run = target[1]
        choices = [(part, tr("{part}: turn off", part=peek_part(part)) if on else tr("{part}: turn on", part=peek_part(part)))
                   for part, on in self.peek_parts.items() if part in ("agent", "artex")]
        part = choose(self, tr("Name before the question: {run}", run=printable(run)), self.on_host(tr(
            "Now: {parts}. On, the proxy reads the name an HTTPS or HTTP connection sends before it asks; off, it is "
            "asked about by its address, and a port scan sees what is really open.", parts=peek_text(self.peek_parts))),
            choices)
        if part is None:
            return
        self.message.setText(tr("Working…"))
        self.run_command("net", "peek", run, "--part", part, "off" if self.peek_parts.get(part) else "on",
                         done=lambda result, error: self.done(result, error))

    def target(self):
        """(host, name) of the run the rows were read of, or None."""
        run = self.rows_run
        if run in (None, ALL):
            return None
        return getattr(self, "rows_target", None)

    def run_command(self, *argv, done, timeout=90):
        """`sandbox-ai ARGV` for the run shown, on its host (this machine: sandbox-ai's own call)."""
        target = self.target()
        if target is None:
            return
        if target[0] == LOCAL:
            background(self.sai.call, *argv, timeout=timeout, work=True, done=done)
        else:
            background(self.sai.host_run, target[0], *argv, timeout=timeout, work=True, done=done)

    def on_host(self, text):
        target = self.target()
        return tr("On {host}: {text}", host=printable(target[0]), text=text) if target and target[0] != LOCAL else text

    def allow_everything(self):
        """Open the network of the run shown to every address for this run (net allow RUN --allow-net 0.0.0.0/0
        --allow-net ::/0 --dns, as sandbox-ai mode does for "everything"): asked first, in a question of its own that
        says what it does; for this run only or kept for later starts (--keep). Not where the mode refuses it."""
        target = self.target()
        if target is None or self.everything_why() is not None:
            return
        run = target[1]
        text = tr("Let {run} reach every address for this run? The agent then connects to every server on the "
                  "internet and - unless the run excludes it - to your local network, and its DNS lookups go to "
                  "any name.\n\nWhat still holds: the connection proxy (its rules and its log), the approvals for "
                  "publishing, the privacy check of pushes and the kill switch.\n\nRevoke takes it back (the "
                  "networks 0.0.0.0/0 and ::/0 are rows of this list then).", run=printable(run))
        answer = choose(self, tr("Allow everything: {run}", run=printable(run)), self.on_host(text),
                        [("run", tr("Allow everything for this run")),
                         ("keep", tr("Allow everything and keep it for later starts"))],
                        destructive=("run", "keep"))
        if answer is None or not ask_first(self, "net-allow", tr("Allow everything: {run}", run=printable(run)),
                                           text, tr("Allow everything for this run"), detail={"asked": True}):
            return  # (the question above was the confirmation: ask_first goes ahead and logs it)
        self.message.setText(tr("Working…"))
        self.run_command("net", "allow", run, *[token for net in EVERYTHING_NETS for token in ("--allow-net", net)],
                         "--dns", *(["--keep"] if answer == "keep" else []),
                         done=lambda result, error: self.done(result, error))

    def run_record(self):
        """The record of the run shown (this machine's list or another host's start), or {}."""
        record = self.header.remote.get(self.rows_run) or self.header.runs.get(self.rows_run)
        return record if isinstance(record, dict) else {}

    def laxer_fix(self, why):
        """What a click on Allow everything… does while WHY is the run's strict security mode refusing it (dead-end
        round R08; audit A9 had left "start it again with a laxer mode"): the laxer mode asked, changed on the run's
        host as the Sessions page's menu changes it (security_mode.change: its plan and its one question, a restart
        where it needs one), and once the run's record says it no longer refuses, Allow everything asked as always.
        None: WHY is something else."""
        target = self.target()
        record = self.run_record()
        if why is None or target is None or everything_refusal(record) != why:
            return None
        return lambda: self.laxer_then_everything(target, record)

    def laxer_then_everything(self, target, record):
        from types import SimpleNamespace
        from . import live_fixes, security_mode
        host, run = target
        now = (record.get("mode") or {}).get("name") or "?"
        laxer = [mode for mode in reversed(security_mode.MODES) if mode not in STRICT_MODES]
        title = tr("Allow everything: {run}", run=printable(run))
        mode = choose(self, title, self.on_host(tr(
            "The security mode {mode} of {run} refuses opening everything. Change it to a laxer mode first? Allow "
            "everything is asked then.", mode=printable(now), run=printable(run))),
            [(mode, security_mode.mode_label(mode)) for mode in laxer], destructive=tuple(laxer))
        if mode is None:
            return
        instance = SimpleNamespace(kind="session", state="running", host=host, name=record.get("name") or run,
                                   run=run if host == LOCAL else None,
                                   record={**record, "run": run} if host == LOCAL else dict(record))

        def changed(result):
            if result is None:  # (declined, or not changed: said there)
                return
            self.refresh()
            live_fixes.wait_then(self, lambda: self.everything_why() is None, self.allow_everything, seconds=90)
        security_mode.change(self, self.sai, instance, mode, done=changed)

    def untaint_run(self):
        """`sandbox-ai net untaint RUN` (on its host): the rules for tainted runs no longer hold - asked first."""
        target = self.target()
        if target is None:
            return
        run = target[1]

        def go():
            self.message.setText(tr("Working…"))
            self.run_command("net", "untaint", run, done=lambda result, error: self.done(result, error))
        self.ask_first(self, "net-untaint", tr("Untaint {run}", run=printable(run)), self.on_host(tr(
            "Lift the taint of {run}? Untrusted content entered it; the rules for tainted runs (what it may "
            "reach, what is asked) no longer hold until such content enters it again. Only when you checked what "
            "came in.", run=printable(run))), tr("Untaint"), go)

    def resume_writes_run(self):
        """`sandbox-ai net resume-writes RUN` (on its host): the pause of its writes lifted - asked first."""
        target = self.target()
        if target is None:
            return
        run = target[1]
        if not ask_first(self, "net-resume-writes", tr("Resume the writes of {run}", run=printable(run)), self.on_host(
                tr("Let {run} write again now? Its writes were paused after repeated refusals by the privacy check; "
                   "they are checked again at once.", run=printable(run))), tr("Resume writes")):
            return
        self.message.setText(tr("Working…"))
        self.run_command("net", "resume-writes", run, done=lambda result, error: self.done(result, error))

    def keep_run(self, every):
        """`sandbox-ai net show RUN --keep` (EVERY: --keep-all) on its host: what the run was given goes into its
        project's .sandbox-ai.json, for every later start of that project - asked first."""
        target = self.target()
        if target is None:
            return
        host, run = target
        text = tr("Keep what you gave {run} (allowed names and addresses, networks, DNS, ports, devices, workspaces) "
                  "in its project's .sandbox-ai.json? Every later start of that project gets it.", run=printable(run))
        if every:
            text += " " + tr("Also what approvals opened once or for the run.")

        def go():
            self.message.setText(tr("Working…"))
            background(self.sai.net_keep, host, run, every, timeout=120, work=True,
                       done=lambda result, error: self.done(result, error))
        self.ask_first(self, "net-keep", tr("Keep for later starts: {run}", run=printable(run)), self.on_host(text),
                       tr("Keep"), go)

    def copy_text(self):
        """The plain text of `sandbox-ai net show RUN` (on its host) to the clipboard."""
        target = self.target()
        if target is None:
            return

        def copied(result, error):
            status, out, err = result if error is None else (1, "", str(error))
            if status != 0:
                self.message.setText(tr("Not copied: {error}", error=printable_text((err or out).strip())))
                return
            from .widgets import copy_to_clipboard, not_copied
            self.message.setText(tr("Copied: what {run} may reach, as sandbox-ai net show prints it.",
                                    run=printable(target[1])) if copy_to_clipboard(out) else not_copied())
        self.run_command("net", "show", target[1], done=copied, timeout=60)

    def done(self, result, error):
        status, out, err = result if error is None else (1, "", str(error))
        self.message.setText(printable_text((out or "").strip())[-400:] or tr("Done.") if status == 0 else
                             tr("Not done: {error}", error=printable_text((err or out).strip())[-400:]))
        self.refresh()

    def revoke_selected(self):
        # The run the rows were read of: another sandbox chosen above while its rows are read still shows these.
        self.revoke_rows(self.selected())

    def revoke_text(self, chosen, host=None):
        """The question for taking CHOSEN back (HOST: the host it is asked of, None: this machine)."""
        text = tr("The sandbox may no longer reach or use:") + "\n" + listing([
            printable(r["destination"]) + (f" ({r['kind']}: {printable(r['names'])})"
                                           if r["revoke"][0] in ("--api-key", "--git-token-secret", "--variable")
                                           else f" ({printable(r['names'])})" if r.get("addresses") and
                                           len(r["addresses"]) > 1 else "")
            for r in chosen], LISTED_NAMES)
        if any(r.get("variable") for r in chosen):
            text += "\n" + tr("A variable goes from the new shells only: a shell that has it keeps it until it ends, "
                              "and the logs go on redacting its value.")
        if host:
            text = tr("On {host}: {text}", host=printable(host), text=text)
        return text

    def revoke_rows(self, chosen, title=None, lead=None):
        """Take CHOSEN (rows of this list that carry a revoke) back, after asking: `net revoke` (and `secrets revoke`
        for a variable) on the host of the run the rows were read of. TITLE and LEAD: the question's title and what
        stands before its list."""
        run = self.rows_run
        target = self.target()
        if not chosen or run in (None, ALL) or target is None:
            return
        record = {"host": target[0], "name": target[1]} if target[0] != LOCAL else None
        text = self.revoke_text(chosen, record["host"] if record else None)
        if lead:
            text = lead + "\n\n" + text
        self.ask_first(self, "net-revoke", title or tr("Revoke?"), text, tr("Revoke"),
                       lambda: self.send_revoke(chosen, target))

    def send_revoke(self, chosen, target):
        """The commands of a confirmed revoke of CHOSEN for TARGET (host, run); REVOKED hears how they went."""
        record = {"host": target[0], "name": target[1]} if target[0] != LOCAL else None
        run = target[1]
        variables = [r["variable"] for r in chosen if r.get("variable")]
        options = revoke_options(chosen)
        self.message.setText(tr("Working…"))
        if variables:  # (a variable is `secrets revoke RUN NAME`: after the rest, each on its own)
            who = record["name"] if record else run
            commands = ([("net", "revoke", who, *options)] if options else []) + [
                ("secrets", "revoke", who, name) for name in variables]
            call = functools.partial(self.sai.host_run, record["host"]) if record else self.sai.call

            def revoke_all():
                """Each command, one after the other (in the thread): the first that failed, else the last."""
                result = (0, "", "")
                for words in commands:
                    result = call(*words, timeout=90)
                    if result[0] != 0:
                        break
                return result
            background(revoke_all, timeout=90 * len(commands), work=True, source=self.revoke,
                       done=lambda result, error: self.revoked(result, error))
            return
        if record:
            background(self.sai.host_run, record["host"], "net", "revoke", record["name"], *options, timeout=90,
                       work=True, source=self.revoke, done=lambda result, error: self.revoked(result, error))
            return
        background(self.sai.call, "net", "revoke", run, *options, timeout=90, work=True, source=self.revoke,
                   done=lambda result, error: self.revoked(result, error))

    def revoked(self, result, error):
        status, out, err = result if error is None else (1, "", str(error))
        self.message.setText(tr("Revoked.") if status == 0 else tr("Not revoked: {error}",
                                                                   error=printable_text((err or out).strip())))
        self.refresh()


def peek_part(part):
    """The name of a part net peek switches: ARTEX, or the agent."""
    return "ARTEX" if part == "artex" else tr("Agent")


def peek_text(parts):
    """PARTS ({part: bool}, net show's "peek") as one line: "Agent on, ARTEX off"."""
    return ", ".join(f"{peek_part(part)} {tr('on') if on else tr('off')}" for part, on in parts.items()
                     if part in ("agent", "artex"))


def taint_line(taint):
    """What net show says of the run's taint, for the summary ("" when not said or not tainted)."""
    if not isinstance(taint, dict) or not taint.get("tainted"):
        return ""
    source = taint.get("source") if isinstance(taint.get("source"), dict) else {}
    return "  " + tr("Untrusted content: tainted since {since} by {what}", since=printable(taint.get("since") or "?"),
                     what=printable(source.get("what") or "?"))


# The kinds of question the run can decide as a whole (--decide, approvals kinds), in the words of the summary line.
DECIDED_KINDS = {"young-packages": N_("young packages"), "new-packages": N_("new packages"), "pushes": N_("pushes")}


def decide_words(decide):
    """What the decisions per kind (net show's "decide", run.json's: {kind: allow|deny}, kind also pushes@HOST) do, in
    words: "young packages allowed, pushes refused, pushes to github.com allowed"; "" when none passes or is refused
    without a question."""
    if not isinstance(decide, dict):
        return ""
    words = [tr("{kind} allowed", kind=tr(DECIDED_KINDS[kind])) if value == "allow" else
             tr("{kind} refused", kind=tr(DECIDED_KINDS[kind]))
             for kind, value in decide.items() if kind in DECIDED_KINDS and value in ("allow", "deny")]
    # (pushes@HOST: the pushes to one host and the names below it)
    words += [tr("pushes to {host} allowed", host=key[7:]) if value == "allow" else
              tr("pushes to {host} refused", host=key[7:])
              for key, value in decide.items() if isinstance(key, str) and key.startswith("pushes@") and
              re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,252}", key[7:]) and value in ("allow", "deny")]
    return ", ".join(words)


def decide_line(decide):
    """What net show says of the run's decisions per kind, for the summary ("" when none)."""
    words = decide_words(decide)
    return "  " + tr("Decided without a question: {what}", what=words) if words else ""


def kept_line(kept):
    """What net show says of what was kept 'always' for the project (its "kept" list: {"kind", "value", "source",
    "has", "why"}) and whether this run has it, for the summary ("" when nothing was kept): the count, and the ones this
    run lacks - a start that reads its project file has them; --take-kept at a restart adds the others."""
    items = [item for item in kept if isinstance(item, dict)] if isinstance(kept, list) else []
    if not items:
        return ""
    lacking = [item for item in items if item.get("has") is False]
    text = "  " + tr("Kept always for this project: {count}", count=len(items))
    if lacking:
        text += ", " + tr("{count} not in this run: {what}", count=len(lacking), what=", ".join(
            printable(str(item.get("value"))) for item in lacking[:6]) + (" …" if len(lacking) > 6 else ""))
        why = printable(str(lacking[0].get("why") or ""))
        if why:
            text += " (" + why + ")"
    return text


def row_identity(row):
    """The key of a row of AllowedSection (allowed_rows, started_rows): its kind and its destination (marked for one of
    its start's)."""
    return ("start", row["kind"], row["destination"]) if row.get("start") else (row["kind"], row["destination"])


def kept_for_project(asked):
    """How long a row released from a question holds when it was released always (approvals' from_questions entry with
    "scope": "always": kept for the project's later starts too), else "" - the row then holds until the run ends."""
    if isinstance(asked, dict) and asked.get("scope") == "always":
        return tr("this run and every start of the project")
    return ""


HOST_KIND_WORDS = (N_("kind|telemetry"), N_("kind|analytics"), N_("kind|crash reporting"), N_("kind|ads"),
                   N_("kind|tracker"), N_("kind|model provider"), N_("kind|package registry"), N_("kind|code host"),
                   N_("kind|CDN"), N_("kind|OS update"), N_("kind|sign-in"), N_("kind|web search API"))  # (what a host is)


def kind_word(name):
    """The category NAME of a host (backend.HOST_KIND_NAMES) in the app's language."""
    return tr("kind|" + name)


def kind_of(kinds, name):
    """"telemetry (Sentry)", in the app's language, for NAME where net show's KINDS ({name: {"category", "service"}}) know
    what it is - a label beside the name; "" else."""
    return backend.host_kind_label({"host_kind": kinds.get(name)}, kind_word) \
        if isinstance(kinds.get(name), dict) else ""


def allowed_rows(shown):
    """The rows of AllowedSection for `sandbox-ai net show --json` SHOWN: destination, names, kind, and the options
    `net revoke` takes it back with (None: not from here)."""
    rows = []
    hosts = {}
    for entry in shown.get("https") or []:
        names = [n for n in entry.get("names") or [] if isinstance(n, str)]
        for name in names:  # (an address that serves several names is listed under each)
            hosts.setdefault(name, []).append(str(entry.get("address")))
        if not names:
            rows.append({"destination": str(entry.get("address")), "names": "", "kind": tr("HTTPS (port 443)"),
                         "revoke": ["--allow", str(entry.get("address"))], "address_row": True, "origin": "run"})
    asked = shown.get("from_questions") if isinstance(shown.get("from_questions"), dict) else {}
    kinds = shown.get("kinds") if isinstance(shown.get("kinds"), dict) else {}  # what a name is (net show: "kinds")
    for name in sorted(hosts, key=name_key):
        # A name released from a question's right-click menu (approvals allow ID --name, --domain): said so.
        domain = str((asked.get(name) or {}).get("domain") or "") if isinstance(asked.get(name), dict) else ""
        from_question = isinstance(asked.get(name), dict)
        held = kept_for_project(asked.get(name))
        addresses = sorted(dict.fromkeys(hosts[name]), key=address_key)
        rows.append({"destination": name, "addresses": addresses,
                     "names": addresses[0] if len(addresses) == 1 else tr("addresses: {count}", count=len(addresses)),
                     "kind": tr("HTTPS (port 443), released from a question") if from_question else
                     tr("HTTPS (port 443)"),
                     "revoke": ["--allow-domain", domain] if domain else ["--allow-host", name],
                     "name_row": True, "origin": "answer" if from_question else "run",
                     **({"host_kind": kind_of(kinds, name)} if kind_of(kinds, name) else {}),
                     **({"holds": held} if held else {}),
                     "children": [{"destination": a, "names": "", "kind": tr("address"), "revoke": None,
                                   "child": True, "origin": "run"} for a in addresses]})
    for entry in shown.get("tcp") or []:
        address, port = str(entry.get("address")), entry.get("port")
        target = f"[{address}]:{port}" if ":" in address else f"{address}:{port}"
        rows.append({"destination": target, "names": ", ".join(entry.get("names") or []), "kind": tr("TCP port"),
                     "revoke": ["--allow-tcp", target]})
    for entry in shown.get("udp") or []:  # --allow-udp: through the relay, each datagram recorded
        address, port = str(entry.get("address")), entry.get("port")
        target = f"[{address}]:{port}" if ":" in address else f"{address}:{port}"
        rows.append({"destination": target, "names": "", "kind": tr("UDP port (relayed, recorded)"),
                     "revoke": ["--allow-udp", target]})
    for network in shown.get("all_ports") or []:
        rows.append({"destination": str(network), "names": "", "kind": tr("every port and protocol"),
                     "revoke": ["--allow", str(network)]})
    for server in shown.get("dns") or []:
        rows.append({"destination": str(server), "names": "", "kind": tr("DNS (lookups)"), "revoke": ["--dns"]})
    for port in shown.get("host_ports") or []:
        rows.append({"destination": f"127.0.0.1:{port}", "names": "", "kind": tr("a port of this computer"),
                     "revoke": ["--allow-host-port", str(port)]})
    # Passed by name (address_by_name): an address nobody released, for a released name that proved to be served
    # there - listed apart, never revoked from here (revoke the name: every connection there proves it again).
    for entry in shown.get("by_name") or []:
        if isinstance(entry, dict) and entry.get("address") and isinstance(entry.get("port"), int):
            address = str(entry["address"])
            rows.append({"destination": f"[{address}]:{entry['port']}" if ":" in address else
                         f"{address}:{entry['port']}", "names": ", ".join(str(n) for n in entry.get("names") or []),
                         "kind": tr("passed by name"), "why": tr("not released by you: its released name proved "
                                                                 "itself there"), "revoke": None, "by_name": True, "origin": "by_name"})
    shared = shown.get("shared_wildcards") if isinstance(shown.get("shared_wildcards"), dict) else {}
    added = {str(w) for w in shown.get("added_wildcards") or []}  # (added during the run: net revoke takes them)
    for wildcard in shown.get("host_wildcards") or []:
        # Below a shared service (net show's shared_wildcards): marked as the risk you confirmed.
        kind = tr("host wildcard below the shared service {suffix} (anyone can rent a name there)",
                  suffix=str(shared[wildcard])) if wildcard in shared else tr("host wildcard")
        domain = (asked.get(wildcard) or {}).get("domain") if isinstance(asked.get(wildcard), dict) else None
        if domain:  # from a question's right-click menu: the domain and every name below it, taken back together
            kind = tr("{domain} and below, released from a question", domain=str(domain)) + (
                "; " + kind if wildcard in shared else "")
        held = kept_for_project(asked.get(wildcard))
        rows.append({"destination": str(wildcard), "names": "", "kind": kind, "origin": "answer" if domain else "run",
                     **({"host_kind": kind_of(kinds, wildcard)} if kind_of(kinds, wildcard) else {}),
                     **({"holds": held} if held else {}),
                     "revoke": ["--allow-domain", str(domain)] if domain and wildcard in added else
                     ["--allow-host", str(wildcard)] if wildcard in added else None})
    # What the run was given during the run beside destinations: taken back here too (git-logins revoke, secrets
    # revoke - the reference after "=" is not read by a revoke).
    for login in shown.get("git") or []:
        if isinstance(login, dict) and isinstance(login.get("url"), str):
            rows.append({"destination": login["url"], "names": str(login.get("user") or ""),
                         "kind": tr("Git login (token in the sandbox)") if login.get("in_sandbox") else
                         tr("Git login (given during the run)"),
                         "revoke": ["--git-token-secret", f"{login['url']}=REVOKE"]})
    for key in shown.get("api_keys") or []:
        if isinstance(key, dict) and isinstance(key.get("name"), str):
            rows.append({"destination": str(key.get("host") or ""), "names": key["name"],
                         "kind": tr("API key (given during the run)"), "revoke": ["--api-key", key["name"]]})
    # The secrets given as variables (secrets give --env; net show's "variables": names, never a value): taken back
    # with `secrets revoke RUN NAME`, not net revoke - "variable" marks the row, "revoke" only that it can be.
    for variable in shown.get("variables") or []:
        if isinstance(variable, dict) and isinstance(variable.get("name"), str):
            rows.append({"destination": variable["name"], "names": str(variable.get("secret") or ""),
                         "kind": tr("Variable (given during the run)"), "variable": variable["name"],
                         "why": tr("given with secrets give --env: the agent can read it"),
                         "holds": tr("until it ends (new shells only)"), "revoke": ["--variable", variable["name"]]})
    return rows
