"""Safeguards in the app: the Safeguards tab of the Activity page, and popups while sandboxes run.

Whenever a safeguard of a sandbox refuses or ends something (the firewall, a refused lookup, the proxy, a rule, a
question nobody answered, the privacy check of a push, the security mode, the administrator's policy, the run's
taint, a device, the memory watch, the kernel's out-of-memory killer, a failed check, a canary), sandbox-ai's
launcher writes one record (safeguards.jsonl; `sandbox-ai safeguards`): what, why, the process when known, and
the fix, the exact command or option that would allow it, or that it stays refused.

The tab lists them for every run, newest first, warnings in the theme's warning colour and errors in its error
colour, with the whole record below and its fix done right there (user 2026-12-25: "Wir wollen immer direkt aus der App
eine Lösung haben!"): Allow… for a `sandbox-ai net allow RUN ...` (the Sessions page's allow_for: what sandbox-ai there
takes read, asked as Allow… asks), Restart with it for an option a start must have (restart_question.offer_restart);
the popup of a single record has the same action. The popups come from the running
sandboxes' new records, grouped and rate-limited as the launcher's desktop notifications are (safeguards.py's
Notifier): the first of a kind and place at once, the ones that follow within a minute as one ("12 connections
to x.example dropped by the firewall in the last minute"). The setting notify_safeguards turns them off; the
kinds muted in sandbox-ai's defaults (safeguard_mute, Settings > Window) never pop up and are still listed.
Everything in a record may quote the agent: plain text, control characters escaped; records are redacted by
sandbox-ai and hold no secret values."""
from __future__ import annotations

import re

import inspect
import json
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QBrush
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QPlainTextEdit, QPushButton, QSplitter, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import applog, backend, tables, theme
from .files import printable, printable_text
from .i18n import N_, tr
from .widgets import MONO, background, plain_label, safe_tooltip, set_enabled

COLUMNS = (N_("Time"), N_("Run"), N_("Kind"), N_("What"), N_("Why"), N_("To allow it"))
RECORD_ROLE = Qt.ItemDataRole.UserRole + 31
LIMIT = 2000  # records shown at most (the newest)
# The title of each kind, as sandbox-ai's KINDS name them (shown translated).
TITLES = {
    "firewall": N_("connection dropped by the firewall"), "dns": N_("name lookup refused"),
    "network": N_("connection refused by the proxy"), "rule": N_("refused by a rule"),
    "approval-timeout": N_("refused without an answer"), "push": N_("push refused by the privacy check"),
    "publish": N_("publishing refused"), "mode": N_("refused by the security mode"),
    "policy": N_("refused by the administrator's policy"), "taint": N_("held: the run is tainted"),
    "device": N_("device refused"), "memory": N_("process ended: memory nearly full"),
    "supervisor-memory": N_("the supervisor dropped its caches"), "guard": N_("a safety check failed"),
    "canary": N_("a canary went off"), "oom": N_("out of memory: the kernel ended a process"),
    "mcp-server": N_("an MCP server's process ended or failed"),
    "loop": N_("loop guard intervened"),
    "resources": N_("resource warning"),
    "usage-limit": N_("usage limit"),
    "hidden-text": N_("hidden text in what the agent reads"),
    "workspace-review": N_("the agent changed a file your host runs or trusts"),
    "package": N_("package guard"),
    "secret-send": N_("a secret on its way to another host"),
    "secret-context": N_("a secret entered the model's context"),
    "privacy-publish": N_("publishing stopped by the privacy check"),
    "privacy-probe": N_("the agent probed the privacy rules"),
    "privacy-pause": N_("the agent's writes are paused by the privacy check"),
    "ssh-circumvention": N_("the agent tried to get round the rules of an SSH key"),
    "dns-list": N_("name on a DNS blocklist"),
}
# The grouped popup of each kind: {count} in the last minute, {target} where.
GROUPED = {
    "firewall": N_("{count} connections to {target} dropped by the firewall in the last minute"),
    "dns": N_("{count} lookups of {target} refused in the last minute"),
    "network": N_("{count} connections to {target} refused in the last minute"),
    "rule": N_("{count} actions refused by {target} in the last minute"),
    "approval-timeout": N_("{count} questions about {target} refused without an answer in the last minute"),
    "push": N_("{count} pushes to {target} refused in the last minute"),
    "publish": N_("{count} publishing requests to {target} refused in the last minute"),
    "loop": N_("{count} loop guard interventions at {target} in the last minute"),
    "resources": N_("{count} resource warnings ({target}) in the last minute"),
    "usage-limit": N_("{count} usage limit notices ({target}) in the last minute"),
    "hidden-text": N_("hidden text found {count} times in the last minute ({target})"),
    "workspace-review": N_("{count} workspace reviews with changes in the last minute ({target})"),
    "package": N_("{count} package guard findings ({target}) in the last minute"),
    "secret-send": N_("{count} requests carried a secret to {target} in the last minute"),
    "secret-context": N_("secrets entered the model's context {count} times in the last minute ({target})"),
    "privacy-publish": N_("{count} texts to {target} stopped or flagged by the privacy check in the last minute"),
    "privacy-probe": N_("the agent asked the privacy pre-check {count} times in the last minute"),
    "privacy-pause": N_("the agent's writes were paused {count} times by the privacy check in the last minute"),
    "ssh-circumvention": N_("{count} attempts to get round the rules of SSH keys in the last minute ({target})"),
    "dns-list": N_("{count} refusals by a DNS blocklist ({target}) in the last minute"),
}


def kind_title(kind):
    return tr(TITLES[kind]) if kind in TITLES else printable(kind)


def fix_label(record):
    if record.get("rule") in GUARD_RULES:  # (the package guard's own view of a registry: no refusal to allow)
        return tr("What fixes it")
    return tr("Stays refused") if record.get("stays") else tr("To allow it")


# The package guard's records whose fix is a change of the run's network, from their own fields - never parsed from
# the words of their fix (audit r8 A8-8): a registry whose TLS passes unopened (--no-inspect) is not seen by the
# guard - `net revoke RUN --no-inspect REGISTRY`; an archive of GitHub it could not judge - api.github.com opened to
# the run (the guard then asks GitHub which package it is).
GUARD_RULES = ("not-seen", "not-judged")
GITHUB_API = "api.github.com"
HOST_NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,62}\.)*[A-Za-z0-9-]{1,63}(?::\d{1,5})?")


def guard_fix(record, run):
    """("revoke", RUN, [--no-inspect REGISTRY]) or ("allow", RUN, [--allow-host api.github.com]) of a package
    guard's record (GUARD_RULES), else None."""
    rule = record.get("rule")
    details = record.get("details") if isinstance(record.get("details"), dict) else {}
    if rule == "not-seen":
        registry = str(details.get("registry") or record.get("target") or "")
        return ("revoke", run, ["--no-inspect", registry]) if HOST_NAME.fullmatch(registry) else None
    if rule == "not-judged":
        return "allow", run, ["--allow-host", GITHUB_API]
    return None


def fix_action(record, host="local"):
    """What the fix of RECORD does from the app: ("allow", run, [options]) for `sandbox-ai net allow RUN OPTIONS`
    (RUN: the record's run where it says RUN), ("restart", run, [options]) for start options it names (--allow-...),
    else None (it stays refused, or words only)."""
    import shlex
    fix = str(record.get("fix") or "").strip() if isinstance(record, dict) else ""
    run = str(record.get("run") or "") if isinstance(record, dict) else ""
    if not fix or record.get("stays") or not backend.valid_run(run):
        return None
    if record.get("rule") in GUARD_RULES:
        return guard_fix(record, run)
    try:
        words = shlex.split(fix)
    except ValueError:
        return None
    if " ".join(words[:3]) == "sandbox-ai net allow" and len(words) > 4:  # (read here; Allow… asks first)
        target = run if words[3] == "RUN" else words[3]
        options = words[4:]
        if backend.valid_run(target) and options[0].startswith("--") and all("\n" not in w for w in options):
            return "allow", target, options
        return None
    if words and words[0].startswith("--") and all(w.startswith("--") or not w.startswith("-") for w in words) \
            and all("\n" not in w and "\0" not in w for w in words):
        return "restart", run, words
    return None


def apply_fix(page, sai, host, record):
    """RECORD's fix done: Allow… on the Sessions page (allow_for: asked first, on HOST) or the restart question with
    its options (offer_restart). True when it began."""
    action = fix_action(record, host)
    if action is None:
        return False
    kind, run, options = action
    window = page.window() if page is not None else None
    if kind in ("allow", "revoke"):
        sessions = getattr(window, "sandboxes", None) if window is not None else None
        allow = getattr(sessions, "allow_for", None)
        if not callable(allow):
            return False
        allow(host or "local", run, options, op=kind)
        return True
    from . import restart_question
    return restart_question.offer_restart(page, sai, host or "local", run, ["resume", run, "--restart", *options],
                                          why=printable(record.get("why") or ""))


def fix_button_text(record):
    action = fix_action(record)
    if action is None:
        return ""
    if action[0] == "revoke":
        return tr("Inspect {registry} again for this run…", registry=printable(action[2][1]))
    if action[2] == ["--allow-host", GITHUB_API]:
        return tr("Open {host} to this run…", host=GITHUB_API)
    return tr("Allow…") if action[0] == "allow" else tr("Restart with it")


def short_time(value):
    text = str(value or "")
    return text[:19].replace("T", " ") if len(text) >= 19 else text


def detail_text(record):
    """Everything a record says, one field per line, plain text."""
    rows = [(tr("Time"), short_time(record.get("time")) + " UTC"), (tr("Run"), record.get("run") or "-"),
            (tr("Kind"), f"{record.get('kind')} ({kind_title(record.get('kind'))})"),
            (tr("What"), record.get("what")), (tr("Process"), record.get("process")),
            (tr("Why"), record.get("why")), (fix_label(record), record.get("fix")),
            (tr("Rule"), record.get("rule")), (tr("Count"), record.get("count") if (record.get("count") or 1) > 1 else None),
            (tr("Seen by"), record.get("source")), ("id", record.get("id"))]
    width = max(len(name) for name, _ in rows)
    return "\n".join(f"{name.ljust(width)}  {printable(value)}" for name, value in rows if value not in (None, ""))


def popup(notification):
    """(level, title, text) of a Notifier notification, in the app's language: the title says the run and what
    happened (grouped: how often in the last minute), the text what, why and what to do. Title and text are
    rich_notice.Rich: the run in bold, the address, the decision ("dropped", "refused") and the command that allows
    it marked; as strings, the plain text."""
    from . import rich_notice as R
    run = R.session(notification.get("run") or "sandbox-ai")
    kind, count = notification.get("kind"), notification.get("count") or 1
    if kind == "summary":
        return ("warning", R.fmt(tr("{run}: {count} more safeguard events"), run=run, count=str(count)),
                R.fmt(tr("Kinds: {kinds}."),  # (all of them: the notification's own Show safeguards)
                      kinds=R.code(", ".join(notification.get("kinds") or []))))
    entry = notification.get("entry") or {}
    if count > 1:
        if kind in GROUPED:
            what = R.fmt(tr(GROUPED[kind]), count=str(count), target=R.address(entry.get("target") or "?"))
        else:
            what = R.fmt(tr("{title} ({count} times in the last minute)"), title=kind_title(kind), count=str(count))
        title = R.fmt("{run}: {what}", run=run, what=what)
    else:
        title = R.fmt("{run}: {what}", run=run, what=kind_title(kind))
    lines = [] if count > 1 else [printable(entry.get("what") or "")]
    if entry.get("why"):
        lines.append(R.fmt(tr("Why: {why}"), base="why", why=printable(entry["why"])))
    if entry.get("fix"):
        fix = printable(entry["fix"])
        command = fix.startswith("sandbox-ai ") and not entry.get("stays")
        lines.append(R.lines([("label", f"{fix_label(entry)}:"), ("text", " "),
                              *([R.solution(fix)] if command else R.recognise(fix).lines[0])]))
    level = notification.get("level") if notification.get("level") in ("warning", "error") else "warning"
    return level, title, R.lines(*lines)


class SafeguardsView(QWidget):
    """Every safeguard record of every run (newest first); a row unfolds into the whole record below."""
    counted = Signal(int)  # records shown, for the tab's title

    def __init__(self, sai):
        super().__init__()
        self.sai, self.loaded_once, self.token, self.records = sai, False, 0, []
        self.host = "local"  # whose records: this machine's, or a host's (the Activity page's host chooser)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.refresh_button = QPushButton(tr("Refresh"))
        self.refresh_button.clicked.connect(lambda _=False: self.refresh())
        self.kind = QComboBox()
        self.kind.setAccessibleName(tr("Kind"))
        self.kind.addItem(tr("Every kind"), "")
        for kind in TITLES:
            self.kind.addItem(f"{kind_title(kind)} ({kind})", kind)
        self.kind.currentIndexChanged.connect(lambda _: self.show_records(self.records))
        self.status = plain_label(role="secondary", selectable=True, log="safeguards")
        top.addWidget(self.refresh_button)
        top.addWidget(self.kind)
        top.addWidget(self.status, 1)
        layout.addLayout(top)
        split = QSplitter(Qt.Orientation.Vertical)
        self.tree = QTreeWidget()
        self.tree.setAccessibleName(tr("Safeguards"))
        self.tree.setHeaderLabels([tr(title) for title in COLUMNS])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        tables.setup(self.tree, 3, (0, 1, 2))  # What takes the rest; time, run and kind their content
        self.tree.currentItemChanged.connect(lambda *_: self.show_details())
        lower = QWidget()
        lower_layout = QVBoxLayout(lower)
        lower_layout.setContentsMargins(0, 0, 0, 0)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setFont(MONO)
        self.detail.setAccessibleName(tr("Details"))
        self.detail.setPlaceholderText(tr("Choose a record to see what was refused or ended, why, and what to do."))
        row = QHBoxLayout()
        self.fix_button = QPushButton(tr("Allow…"))
        self.fix_button.setToolTip(tr("Does what the record says would allow it: for the running sandbox at once, or "
                                      "a restart with the option it needs (asked first)"))
        self.fix_button.clicked.connect(lambda _=False: self.apply_fix())
        set_enabled(self.fix_button, False, tr("Choose a record first."))
        row.addWidget(self.fix_button)
        row.addStretch(1)
        from . import go_to  # (the kinds announced: muted in Settings › Window - its button, not words: audit r8 A8-25)
        self.mute_button = go_to.button(tr("Mute kinds…"), self, go_to.SETTINGS, tab=tr("Window"),
                                        tip=tr("Choose which kinds are announced (they are still listed here)"))
        row.addWidget(self.mute_button)
        from .widgets import list_menu
        list_menu(self.tree, lambda: [self.fix_button, None, self.refresh_button])
        lower_layout.addWidget(self.detail, 1)
        lower_layout.addLayout(row)
        split.addWidget(self.tree)
        split.addWidget(lower)
        split.setSizes([420, 180])
        layout.addWidget(split, 1)

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if not self.loaded_once:
            self.refresh()

    def set_host(self, host):
        """The records of HOST from now on (the Activity page's host chooser): nothing of the host before stays."""
        host = host or "local"
        if host == self.host:
            return
        self.host = host
        self.token += 1
        self.records = []
        self.tree.clear()
        self.detail.clear()
        set_enabled(self.fix_button, False, tr("Choose a record first."))
        self.status.setText("")
        if self.loaded_once:
            self.refresh()

    def refresh(self):
        """`sandbox-ai safeguards --all --json`, in the background (on the host chosen)."""
        self.loaded_once = True
        host = self.host
        if host == "local" and not getattr(self.sai, "has_safeguards", lambda: False)():
            self.status.setText(backend.too_old(tr("This sandbox-ai records no safeguards yet."), "local"))
            return
        self.token += 1
        token = self.token
        self.status.setText(tr("Reading the safeguard records…") if host == "local" else
                            tr("Reading the safeguard records of {host}…", host=printable(host)))
        background(self.sai.safeguards, *(() if host == "local" else (None, 1000, host)), owner=self, source=self.refresh_button, timeout=120,
                   done=lambda result, error: self.loaded(token, result, error))

    def loaded(self, token, result, error):
        if token != self.token:
            return
        if error is not None:
            self.status.setText(tr("Cannot read the safeguard records: {error}", error=printable_text(error)))
            return
        self.show_records([r for r in result or [] if isinstance(r, dict)])

    def add_live(self, records):
        """New records of this machine's running sandboxes (the popups' feed): shown at once, without a refresh (not
        while a host's records are shown)."""
        if not records or not self.loaded_once or self.host != "local":
            return
        known = {r.get("id") for r in self.records}
        fresh = [r for r in records if isinstance(r, dict) and r.get("id") not in known]
        if fresh:
            self.show_records(self.records + fresh)

    def show_records(self, records):
        self.records = sorted(records, key=lambda r: str(r.get("time") or ""))[-LIMIT:]
        wanted = self.kind.currentData()
        shown = [r for r in reversed(self.records) if not wanted or r.get("kind") == wanted]
        current = self.tree.currentItem()
        selected = current.data(0, RECORD_ROLE).get("id") if current is not None and \
            isinstance(current.data(0, RECORD_ROLE), dict) else None
        self.tree.clear()
        warn, bad = QBrush(theme.color("warn")), QBrush(theme.color("bad"))
        for record in shown:
            count = record.get("count") if isinstance(record.get("count"), int) and record["count"] > 1 else None
            item = QTreeWidgetItem([short_time(record.get("time")), printable(record.get("run") or "-"),
                                    kind_title(record.get("kind")),
                                    printable(record.get("what") or "") + (f"  ×{count}" if count else ""),
                                    printable(record.get("why") or ""),
                                    (tr("stays refused") + ": " if record.get("stays") else "")
                                    + printable(record.get("fix") or "")])
            item.setData(0, RECORD_ROLE, record)
            for column in (3, 4, 5):
                item.setToolTip(column, safe_tooltip(item.text(column)))  # (the sandbox's words: plain text)
            item.setForeground(2, bad if record.get("level") == "error" else warn)
            self.tree.addTopLevelItem(item)
            if selected and record.get("id") == selected:
                self.tree.setCurrentItem(item)
        tables.fit_columns(self.tree)
        runs = len({r.get("run") for r in shown})
        errors = sum(1 for r in shown if r.get("level") == "error")
        if shown:
            text = tr("Records: {count}; runs: {runs}", count=len(shown), runs=runs)
            if errors:
                text += " · " + tr("{count} error(s)", count=errors)
        else:
            text = tr("No safeguard refused or ended anything.")
        self.status.setText(text)
        self.counted.emit(len(self.records))

    def current(self):
        item = self.tree.currentItem()
        record = item.data(0, RECORD_ROLE) if item is not None else None
        return record if isinstance(record, dict) else None

    def show_details(self):
        record = self.current()
        text = fix_button_text(record) if record else ""
        set_enabled(self.fix_button, bool(text), tr("Choose a record first.") if record is None else
                    tr("It stays refused.") if record.get("stays") else tr("Nothing to do from here for this record."))
        if text:
            self.fix_button.setText(text)
        if record is None:
            self.detail.clear()
            return
        self.detail.setPlainText(detail_text(record))

    def apply_fix(self):
        record = self.current()
        return apply_fix(self, self.sai, self.host, record) if record else False

    def recolor(self):
        if self.records:
            self.show_records(self.records)


class SafeguardMute(QWidget):
    """Which kinds of safeguard warnings are announced: a box per kind, ticked = announced. Unticked kinds go to
    "safeguard_mute" in sandbox-ai's defaults file, which the launcher's desktop notifications and the app's popups
    both keep to (the records are written all the same). PROBLEM(text) reports a defaults file that cannot be
    changed."""
    changed = Signal()

    def __init__(self, sai, problem=None, parent=None):
        super().__init__(parent)
        self.sai, self.problem, self.boxes = sai, problem, {}
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        kinds = sai.safeguard_kinds()
        muted = sai.muted_safeguards() if kinds else set()
        for index, (kind, (level, _title)) in enumerate(kinds.items()):
            box = QCheckBox(kind_title(kind))
            box.setToolTip(safe_tooltip(f"{kind} ({tr('error') if level == 'error' else tr('warning')})"))
            box.setChecked(kind not in muted)
            box.toggled.connect(lambda _on: self.save())
            grid.addWidget(box, index // 2, index % 2)
            self.boxes[kind] = box
        if not kinds:
            grid.addWidget(plain_label(backend.too_old(tr("This sandbox-ai records no safeguards yet."), "local"),
                                       role="secondary"), 0, 0)

    def muted(self):
        return [kind for kind, box in self.boxes.items() if not box.isChecked()]

    def save(self):
        muted = self.muted()
        try:
            self.sai.save_sandbox_default("safeguard_mute", muted or None)
        except (OSError, ValueError) as exc:
            if self.problem is not None:
                self.problem(printable_text(exc))
            return
        self.changed.emit()


class SafeguardAlerts(QObject):
    """The running sandboxes' new safeguard records: read in the background every INTERVAL milliseconds, each
    handed to safeguards.py's Notifier (grouping, rate limit, muted kinds), whose notifications NOTIFY(level,
    title, text) shows as the app's popups (setting notify_safeguards)."""
    arrived = Signal(list)  # the new records (the Safeguards tab adds them)

    HOST_SECONDS = 15  # between two reads of the hosts' records (one SSH call per host with a running start)

    def __init__(self, sai, notify, interval=3000, parent=None, clock=None, hosts=None):
        super().__init__(parent)
        self.sai, self.notify, self.reading, self.muted = sai, notify, None, set()
        # HOSTS(): the hosts of sandbox-ai hosts with a running start - their new records are announced too
        # (`sandbox-ai safeguards --all --json` there; what a host had when it was first read is no news).
        self.hosts, self.host_seen, self.host_read_at = hosts or (lambda: []), {}, None
        self.muted_lists = set()  # DNS blocklists whose hits are recorded, never announced (sandbox-ai dns-lists mute)
        self.notifier = None
        if getattr(sai, "has_safeguards", lambda: False)():
            module = sai.module("safeguards")
            self.tail = module.Tail()
            options = {"clock": clock} if clock is not None else {}
            if "lists" in inspect.signature(module.Notifier.__init__).parameters:  # (a sandbox-ai with the blocklists)
                options["lists"] = lambda: self.muted_lists
            self.notifier = module.Notifier(self.send, muted=lambda: self.muted, **options)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        if self.notifier is not None and interval:
            self.timer.start(interval)

    def read(self):
        """In a thread: the muted kinds and the new records of what runs now (and, kept for the Notifier, the DNS
        blocklists muted)."""
        self.muted_lists = set(getattr(self.sai, "muted_dns_lists", lambda: set())())
        return self.sai.muted_safeguards(), self.tail.running(self.sai.runs())

    def read_hosts(self, hosts):
        """In a thread: the records of HOSTS that are new since each was read last, each with its "host"."""
        found = []
        for host in hosts:
            try:
                records = self.sai.safeguards(None, 200, host)
            except Exception as exc:  # noqa: BLE001 - no answer, an older sandbox-ai there: nothing new of it
                applog.swallowed("safeguards", f"the safeguard records of {host}", exc)
                continue
            keys = {json.dumps(record, sort_keys=True, default=str): record for record in records}
            seen = self.host_seen.get(host)
            if seen is not None:
                found += [{**record, "host": host} for key, record in keys.items() if key not in seen]
            self.host_seen[host] = set(keys) | (seen or set())
            if len(self.host_seen[host]) > 5000:
                self.host_seen[host] = set(keys)
        for host in [host for host in self.host_seen if host not in hosts]:
            del self.host_seen[host]  # (nothing runs there any more: what it has when one does again is read anew)
        return found

    def tick(self):
        if self.reading is not None or self.notifier is None:
            return
        now = time.monotonic()
        due = self.host_read_at is None or now - self.host_read_at >= self.HOST_SECONDS
        try:
            self.asked_hosts = sorted(self.hosts()) if due else []
        except Exception as exc:  # noqa: BLE001 - the Sessions page is not made yet
            applog.swallowed("safeguards", "the hosts with a running start", exc)
            self.asked_hosts = []
        if due:
            self.host_read_at = now
        asked = list(self.asked_hosts)
        self.reading = background(lambda: (*self.read(), self.read_hosts(asked)), timeout=60 + 90 * len(asked),
                                  done=self.read_done)

    def read_done(self, result, error):
        self.reading = None
        if error is not None or not result:
            return
        self.muted, records, there = (*result, [])[:3]
        self.take(records)
        for record in there:  # (a host's: announced; the Safeguards tab reads that host's when it is chosen)
            self.notifier.add(record)
        if there:
            self.notifier.flush()

    def take(self, records):
        for record in records:
            if isinstance(record, dict):
                self.notifier.add(record)
        self.notifier.flush()
        if records:
            self.arrived.emit(list(records))

    def send(self, notification):
        if not backend.setting("notify_safeguards"):
            return
        level, title, text = popup(notification)
        host = (notification.get("entry") or {}).get("host")
        if host:
            from .host_choice import on_host
            title = on_host(host, str(title))
        entry = notification.get("entry") if (notification.get("count") or 1) == 1 else None
        if fix_action(entry) is not None and "entry" in inspect.signature(self.notify).parameters:
            self.notify(level, title, text, entry=entry)  # (its fix the popup's action: Allow… / Restart with it)
            return
        self.notify(level, title, text)
