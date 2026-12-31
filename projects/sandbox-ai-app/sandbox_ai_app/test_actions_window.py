"""Security test allowances… (user 2026-12-10): the window that lifts the URL guard's protections for a RUNNING sandbox -
a pentest must never be stopped by one with no way to unblock it, and never needs a restart for it.

Terminals › While it runs › Network › Security test allowances… (the Sessions page's Network group, Network allowances' own
button, and a refusal in the Blocked list: Allow this…) open it. What it shows, per kind of test action (the model of
sandbox-ai's test_actions.py; a test keeps them alike):

- a top switch, Allow all test actions (test-actions=all: URLs in requests, proxy requests as allow-inner, relays, the
  callback services, and the four injection categories as report - not exfiltration and not the two destructive ones,
  which are named on purpose);
- a row per action with its values: URLs in requests (default, block, ask, report, allow), proxy requests (default,
  deny, ask, allow-inner, allow), relay services (default, ask, allow), exfiltration services (default, allow) and the
  callback services (interactsh, Burp Collaborator ...) as a switch of their own - the per-kind choice is more specific
  than the switch above it and wins; then the security test patterns (xss, sqli, path-traversal, command-injection,
  destructive-http, destructive-sql: default = not looked for, allow, report, ask, block), each with its sub-rule tick
  where it has one ("but block destructive SQL" = +except=destructive-sql);
- the scope: this run (every host) or these hosts (the run's allowed hosts as a checklist, and others typed);
- what each choice opens, in plain words, and a confirmation inside the window before anything loosens;
- Apply (changes the running sandbox now: `sandbox-ai approvals kinds RUN KIND@HOST=VALUE`, on its host, logged by the
  supervisor) and Keep for later starts (the same, written into the project file as --decide), and Pentest preset (URLs in
  requests allowed on the run's hosts, proxy requests allow-inner, SQL injection allowed but not destructive SQL, XSS and
  path traversal allowed, command injection allowed but not destructive commands, DELETE/PUT/PATCH asked; the callback
  services stay off until ticked).

What the administrator's policy forbids loosening (forbid_decide) is greyed with why; what it caps (max_approval_scope)
too. The window follows the run: when it ends, it says so."""
from __future__ import annotations

import json

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
    QRadioButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget,
)

from . import decide_field, widgets
from .files import printable, printable_text
from .i18n import N_, tr
from .test_actions_profiles import ProfilePanel
from .name_fields import alive
from .widgets import background, enter_goes_nowhere, explanation, plain_label, set_enabled, show_modeless

LOCAL = "local"
WINDOWS = {}  # (host, run): its open window
FOLLOW_MS = 6000  # how often it reads the run's decisions again while nothing is being edited
# The actions the proxy detects, as sandbox-ai's test_actions.py describes them (a test keeps them alike): (id, title,
# kind it loosens, [(value, label)] its choices, the value that loosens it for a pentest, what that opens).
ATTACK_VALUES = (("default", N_("Default (not looked for)")), ("allow", N_("Allow (not looked for)")),
                 ("report", N_("Report")), ("ask", N_("Ask")), ("block", N_("Block")))
ROWS = (
    ("ssrf", N_("URLs in requests (SSRF)"), "embedded-urls",
     (("default", N_("Default")), ("block", N_("Block")), ("ask", N_("Ask")), ("report", N_("Report")),
      ("allow", N_("Allow"))), "allow",
     N_("URLs to hosts this run may not reach can be sent to the target: it could be made to fetch them. By default one "
        "to a host the run may reach passes, one to another is asked about (blocked in the modes high and paranoid).")),
    ("proxy-requests", N_("Proxy requests"), "proxy-requests",
     (("default", N_("Default (deny)")), ("deny", N_("Deny")), ("ask", N_("Ask")), ("allow-inner", N_("Allow inner")),
      ("allow", N_("Allow"))), "allow-inner",
     N_("A request that asks the server it reaches to forward it (an absolute URL, CONNECT). Allow inner passes it only "
        "where the inner host is one the run may reach anyway; Allow passes any host: the proxy then cannot see where "
        "things go.")),
    ("relays", N_("Relay services"), "relays",
     (("default", N_("Default (deny)")), ("deny", N_("Deny")), ("ask", N_("Ask")), ("allow", N_("Allow"))), "allow",
     N_("Services that fetch any URL for their caller (r.jina.ai, the Internet Archive's save, translation proxies, "
        "screenshot services): they reach what the allow-list never named.")),
    ("exfil", N_("Exfiltration and tunnel services"), "exfil",
     (("default", N_("Default (deny)")), ("deny", N_("Deny")), ("allow", N_("Allow"))), "allow",
     N_("Paste sites, anonymous file transfer, request catchers, public tunnels, mining pools: what the agent sends "
        "there leaves the sandbox for anyone. Never part of Allow all: named on purpose.")),
    ("xss", N_("Cross-site scripting payloads"), "xss", ATTACK_VALUES, "allow",
     N_("Script tags, event handlers, javascript: URLs, svg/onload and polyglots in what the agent sends (any encoding). "
        "Looked for only where you choose Report, Ask or Block; Allow passes them unread.")),
    ("sqli", N_("SQL injection payloads"), "sqli", ATTACK_VALUES, "allow",
     N_("' OR 1=1, UNION SELECT, SLEEP/BENCHMARK/WAITFOR, error-based and blind patterns. Allow passes them; tick the "
        "rule below to keep DROP, DELETE ... out.")),
    ("path-traversal", N_("Path traversal"), "path-traversal", ATTACK_VALUES, "allow",
     N_("../ in any encoding, absolute paths to sensitive files (/etc/passwd, win.ini ...), file wrappers, NUL bytes.")),
    ("command-injection", N_("Command injection payloads"), "command-injection", ATTACK_VALUES, "allow",
     N_("A shell separator and a command (;id, |whoami, && curl), reverse shells; rm -rf, mkfs, dd if=, shutdown and a "
        "fork bomb are a rule of their own.")),
    ("destructive-http", N_("Destructive HTTP requests (DELETE, PUT, PATCH)"), "destructive-http", ATTACK_VALUES, "allow",
     N_("DELETE, PUT, PATCH and WebDAV requests, also through a method override, and a POST to a delete path. Never part "
        "of Allow all: named on purpose.")),
    ("destructive-sql", N_("Destructive SQL (DROP, DELETE, TRUNCATE, UPDATE ...)"), "destructive-sql", ATTACK_VALUES, "allow",
     N_("SQL that changes or destroys data or the database: DROP, TRUNCATE, DELETE FROM, ALTER, GRANT, UPDATE, INSERT, "
        "xp_cmdshell, INTO OUTFILE, SHUTDOWN. Never part of Allow all: named on purpose.")),
)
OOB = ("oob-callback", N_("Callback services (interactsh, Burp Collaborator, ...)"),
       N_("Out-of-band callback services: what blind SSRF, XXE and RCE tests need. Only they: no paste site, tunnel or "
          "mining pool. Off until you tick it."))
# The security test patterns (runtime.ATTACK_CATEGORIES; a test keeps them alike): each a row of ROWS below. TICKS: the
# sub-rule a row may add to its value - (modifier, ids, label, the bases it goes with): "except" holds a sub-rule back
# where the base lets the category pass (+except=destructive-sql), "allow" lets labels pass where the base would ask or
# block (+allow=update-with-where).
CHOICE_WORDS = {"allow": N_("Allow"), "report": N_("Report"), "ask": N_("Ask"), "block": N_("Block")}  # (as the choices say it)
TICKS = {
    "sqli": ("except", "destructive-sql", N_("but block destructive SQL (DROP, DELETE, UPDATE, INSERT ...)"),
             ("allow", "report", "ask")),
    "command-injection": ("except", "destructive-commands", N_("but block destructive commands (rm -rf, mkfs, dd if= ...)"),
                          ("allow", "report", "ask")),
    "destructive-sql": ("allow", "update-with-where", N_("but let UPDATE ... WHERE pass"), ("report", "ask", "block")),
    "destructive-http": ("allow", "put,patch", N_("but let PUT and PATCH pass (DELETE and WebDAV still count)"),
                         ("report", "ask", "block")),
}
# The kinds "all" loosens (runtime.TEST_ACTION_ALL's decisions): not the exfiltration services and not the two destructive
# ones, but the callback services (exfil=allow-oob) are. A policy that forbids one of these holds the switch back.
ALL_KINDS = ("embedded-urls", "proxy-requests", "relays", "exfil", "xss", "sqli", "path-traversal", "command-injection")
PENTEST_VALUES = {"sqli": "allow+except=destructive-sql", "xss": "allow", "path-traversal": "allow",
                  "command-injection": "allow+except=destructive-commands", "destructive-http": "ask",
                  "destructive-sql": "block"}
ALL_TEXT = N_("Allow all test actions: URLs in requests, proxy requests (allow inner), relay services, callback "
              "services, and SQL injection, XSS, path traversal and command injection payloads (recorded). Not "
              "part of it: exfiltration services and the destructive operations. A choice per action below wins.")
TARGET_NOTE = N_("What the target itself connects to - what an SSRF makes it do - leaves the target, not this sandbox: "
                 "sandbox-ai neither sees nor limits it. Only the agent's own request that carries the URL is judged.")
POLICY_FORBIDS = N_("The administrator's policy forbids loosening this (forbid_decide).")
POLICY_ONCE = N_("The administrator's policy approves at most once: nothing is allowed for the rest of the run.")
POLICY_NO_KEEP = N_("The administrator's policy approves at most for the run: nothing is kept for later starts.")


def decision_words(preset_hosts=None):
    """The --decide words the Pentest preset stands for, for HOSTS (else the run): ["embedded-urls@H=allow", ...], then the
    security test patterns' defaults (SQL injection allowed but not destructive SQL ...)."""
    hosts = list(preset_hosts or []) or [None]
    return [f"{kind}@{host}={value}" if host else f"{kind}={value}"
            for host in hosts for kind, value in (("embedded-urls", "allow"), ("proxy-requests", "allow-inner"),
                                                  *PENTEST_VALUES.items())]


def split_value(value):
    """(base, {"except": ids, "allow": ids}) of a decision VALUE: allow+except=destructive-sql is ("allow", {"except":
    "destructive-sql"})."""
    base, *modifiers = str(value).split("+")
    found = {}
    for modifier in modifiers:
        word, _, ids = modifier.partition("=")
        found[word] = ",".join(item.partition(":")[0] for item in ids.split(",") if item)
    return base, found


class TestActionsWindow(QDialog):
    """Security test allowances of RUN (on HOST). TITLE: the name the app shows it by; ALIVE(): False once the run no
    longer runs (None: not known). PRESELECT: {"category", "host", "value"} (a refusal's Allow this…): that row and host
    chosen."""

    def __init__(self, parent, sai, host, run, title=None, alive=None, preselect=None):
        super().__init__(parent)
        self.sai, self.host, self.run_name = sai, host or LOCAL, run
        self.alive_check, self.ended, self.reading, self.working = alive, False, None, False
        self.forbidden, self.max_scope, self.current, self.allowed_hosts = [], "always", {}, []
        self.custom_set = False  # the run's test-actions is a list of ids (not all, not none): no switch shows it
        self.too_old = None  # the words, once a host's sandbox-ai is seen to be older than 0.2.76 (it has no URL guard)
        name = printable(title or run)
        where = "" if self.host == LOCAL else " " + tr("on {host}", host=printable(self.host))
        self.setWindowTitle(tr("Security test allowances of {run}", run=name) + where)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        layout = QVBoxLayout(self)
        self.notice = plain_label("", role="notice-error", selectable=True)
        self.notice.setAccessibleName(tr("State of the run"))
        self.notice.hide()
        layout.addWidget(self.notice)
        layout.addWidget(explanation(tr("What a security test does that the URL guard would stop: URLs sent to the target, "
                                        "requests through a proxy, relay services, callback services. Each is refused "
                                        "by default and never a dead end: allow it here, for this run, now - no restart.")
                                     + " " + tr("The security test patterns (SQL injection, XSS ...) are looked for only "
                                                "where you choose Report, Ask or Block; a block is lifted here the same way.")))
        # Two tabs: the pentest profile (a named set of these choices with a scope, a rate limit and a window, and the
        # decisions per host), and the test actions' own choices.
        self.tabs = QTabWidget()
        self.profile_fields_follow = True  # the profile's scope, rate and window fields show the applied profile's
        self.profiles = ProfilePanel(self)
        self.tabs.addTab(self.profiles, tr("Pentest profile"))
        actions = QWidget()
        page = QVBoxLayout(actions)
        page.setContentsMargins(0, 0, 0, 0)
        self.all_switch = QCheckBox(tr("Allow all test actions"))
        self.all_switch.setToolTip(tr(ALL_TEXT))
        page.addWidget(self.all_switch)
        page.addWidget(explanation(tr(ALL_TEXT)))
        grid = QGridLayout()
        self.boxes, self.rows, self.ticks = {}, {}, {}
        line = 0
        for ident, label, kind, values, loosen, opens in ROWS:
            box = QComboBox()
            box.setAccessibleName(tr(label))
            for value, words in values:
                box.addItem(tr(words), value)
            text = plain_label(tr(label))
            text.setBuddy(box)
            note = plain_label(tr(opens), role="secondary")
            grid.addWidget(text, line, 0)
            grid.addWidget(box, line, 1)
            grid.addWidget(note, line, 2)
            self.boxes[kind], self.rows[ident] = box, (text, box, note)
            box.currentIndexChanged.connect(lambda _=0: self.edited())
            line += 1
            if kind in TICKS:  # (a rule of the row's own: ticked, it goes into the value after a +)
                tick = QCheckBox(tr(TICKS[kind][2]))
                tick.setAccessibleName(f"{tr(label)}: {tr(TICKS[kind][2])}")
                grid.addWidget(tick, line, 1, 1, 2)
                self.ticks[kind] = tick
                tick.toggled.connect(lambda _=False: self.edited())
                line += 1
        self.oob = QCheckBox(tr(OOB[1]))
        self.oob.setToolTip(tr(OOB[2]))
        grid.addWidget(self.oob, line, 0, 1, 2)
        grid.addWidget(plain_label(tr(OOB[2]), role="secondary"), line, 2)
        grid.setColumnStretch(2, 1)
        # (ten rows and their rules: they scroll where the screen is small, the buttons below stay in sight)
        rows_box = QWidget()
        rows_box.setLayout(grid)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(rows_box)
        scroll.setAccessibleName(tr("The test actions and their choices"))
        page.addWidget(scroll, 1)
        self.all_switch.toggled.connect(lambda _=False: self.edited())
        self.oob.toggled.connect(lambda _=False: self.edited())
        # The scope: the whole run, or these hosts (the run's allowed hosts, and others typed).
        scope = QHBoxLayout()
        self.scope_run = QRadioButton(tr("For this run"))
        self.scope_hosts = QRadioButton(tr("For these hosts"))
        self.scope_run.setChecked(True)
        scope.addWidget(self.scope_run)
        scope.addWidget(self.scope_hosts)
        scope.addStretch(1)
        page.addLayout(scope)
        self.host_list = QListWidget()
        self.host_list.setAccessibleName(tr("The hosts the choices hold for"))
        self.host_list.setMaximumHeight(110)
        page.addWidget(self.host_list)
        self.extra = QLineEdit()
        self.extra.setPlaceholderText(tr("other hosts, separated by spaces (names in lower case; the names below them too)"))
        self.extra.setAccessibleName(tr("More hosts"))
        page.addWidget(self.extra)
        self.scope_run.toggled.connect(lambda _=False: self.edited())
        self.host_list.itemChanged.connect(lambda _=None: self.edited())
        self.extra.textChanged.connect(lambda _=None: self.edited())
        # What the choices open, said before anything is applied, and the confirmation.
        self.opens = plain_label("", selectable=True)
        self.opens.setAccessibleName(tr("What this opens"))
        page.addWidget(widgets.bounded(self.opens, lines=widgets.BOUNDED_LINES))  # (a long list of lines scrolls)
        page.addWidget(plain_label(tr(TARGET_NOTE), role="secondary"))
        self.understood = QCheckBox(tr("I understand what this opens, for the hosts and the run named above"))
        page.addWidget(self.understood)
        self.understood.toggled.connect(lambda _=False: self.update_buttons())
        buttons = QHBoxLayout()
        self.preset = QPushButton(tr("Pentest preset"))
        self.preset.setToolTip(tr("URLs in requests allowed and proxy requests allow-inner for the run's hosts, SQL injection "
                                  "allowed but not destructive SQL, XSS and path traversal allowed, command injection "
                                  "allowed but not destructive commands, DELETE/PUT/PATCH asked; the callback services stay "
                                  "off until you tick them"))
        self.apply_button = QPushButton(tr("Apply now"))
        self.apply_button.setToolTip(tr("Change the running sandbox now (sandbox-ai approvals kinds)"))
        self.keep_button = QPushButton(tr("Keep for later starts"))
        self.keep_button.setToolTip(tr("Apply now and write it into the project file as --decide, so that every later start "
                                       "of the project has it"))
        for button in (self.preset, self.apply_button, self.keep_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        page.addLayout(buttons)
        self.tabs.addTab(actions, tr("Test actions"))
        layout.addWidget(self.tabs, 1)
        self.message = plain_label("", selectable=True, log="test-actions")
        layout.addWidget(self.message)
        bottom = QHBoxLayout()
        close = QPushButton(tr("Close"))
        bottom.addStretch(1)
        bottom.addWidget(close)
        layout.addLayout(bottom)
        close.clicked.connect(lambda _=False: self.close())
        self.preset.clicked.connect(lambda _=False: self.pentest_preset())
        self.apply_button.clicked.connect(lambda _=False: self.send(keep=False))
        self.keep_button.clicked.connect(lambda _=False: self.send(keep=True))
        close.clicked.connect(lambda _=False: self.close())
        self.preselect = preselect if isinstance(preselect, dict) else None
        if self.preselect:  # (a refusal's Allow this…: its row is on the other tab)
            self.tabs.setCurrentWidget(actions)
        self.profiles.refresh()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(FOLLOW_MS)
        self.resize(900, 760)
        self.read()

    # -- what is chosen --

    def hosts(self):
        """The hosts the choices are for: [] for this run, else the ticked ones and the typed ones."""
        if self.scope_run.isChecked():
            return []
        ticked = [self.host_list.item(i).text() for i in range(self.host_list.count())
                  if self.host_list.item(i).checkState() == Qt.CheckState.Checked]
        typed = [word for word in self.extra.text().replace(",", " ").split() if word]
        return list(dict.fromkeys(host.lower() for host in [*ticked, *typed]))

    def words(self, keep=False):
        """The --decide words the window stands for ("KIND[@HOST]=VALUE"), for the scope chosen. KEEP: only what is not a
        kind's default (a default is no setting to keep)."""
        out = []
        for host in self.hosts() or [None]:
            def key(kind):
                return f"{kind}@{host}" if host else kind
            covered = self.all_switch.isChecked()
            if covered or not self.custom_set:  # (a list the switch cannot show - ssrf,relays - is left as it is, not ended)
                out.append(f"{key('test-actions')}={'all' if covered else 'none'}")
            for _, _, kind, _, _, _ in ROWS:
                value = self.row_value(kind)
                if kind == "exfil" and value in ("default", "deny") and self.oob.isChecked():
                    value = "allow-oob"
                out.append(f"{key(kind)}={value}")
        if keep:
            out = [word for word in out if not word.endswith(("=default", "=none", "=deny"))]
        return out

    def row_value(self, kind):
        """The value of KIND's row: its choice, and its tick (+except=... or +allow=...) where that goes with the choice."""
        base = self.boxes[kind].currentData()
        tick = self.ticks.get(kind)
        if tick is not None and tick.isChecked() and base in TICKS[kind][3]:
            return f"{base}+{TICKS[kind][0]}={TICKS[kind][1]}"
        return base

    def loosening(self):
        """[(word, what it opens)] of the choices that loosen what the guard refuses."""
        found = []
        opens = {kind: tr(text) for _, _, kind, _, _, text in ROWS}
        for word in self.words():
            kind, _, value = word.partition("=")
            base = kind.partition("@")[0]
            where = kind.partition("@")[2]
            if decide_field.loosens(kind, value):
                what = tr("every test action") if base == "test-actions" else opens.get(base, "")
                found.append((word, f"{printable(where) + ': ' if where else ''}{what}"))
        return found

    def edited(self):
        self.host_list.setEnabled(self.scope_hosts.isChecked())
        self.extra.setEnabled(self.scope_hosts.isChecked())
        exfil = self.boxes["exfil"]
        self.oob.setEnabled(not self.forbids("exfil") and exfil.currentData() not in ("allow",))
        for kind, tick in self.ticks.items():  # (a rule goes with some choices only: the others grey it)
            fits = self.boxes[kind].currentData() in TICKS[kind][3]
            loosens = TICKS[kind][0] == "allow" and self.forbids(kind)
            tick.setEnabled(fits and not loosens)
            if loosens:
                tip = tr(POLICY_FORBIDS)
            elif fits:
                tip = tr("Part of the value: {value}", value=f"+{TICKS[kind][0]}={TICKS[kind][1]}")
            else:
                tip = tr("This choice does not go with the rule: choose {values}.",
                         values=", ".join(tr(CHOICE_WORDS[value]) for value in TICKS[kind][3]))
            tick.setToolTip(tip)
        found = self.loosening()
        self.opens.setText("\n".join(f"• {printable(word)}: {what}" for word, what in found) if found else
                           tr("Nothing is loosened: the choices leave the guard as it is by default."))
        if not found:
            self.understood.setChecked(False)
        self.update_buttons()

    def forbids(self, kind):
        """The administrator's policy holds back loosening KIND."""
        return kind in self.forbidden

    def update_buttons(self):
        found = self.loosening()
        why = None
        if self.ended:
            why = tr("The run has ended.")
        elif self.too_old:
            why = self.too_old
        elif self.working:
            why = tr("Working…")
        elif self.scope_hosts.isChecked() and not self.hosts():
            why = tr("Choose the hosts, or this run.")
        else:
            held = [word for word, _ in found if self.held_back(word.partition("=")[0], word.partition("=")[2])]
            if held:
                why = tr(POLICY_FORBIDS) + " " + ", ".join(printable(word) for word in held)
            elif found and self.max_scope == "once":
                why = tr(POLICY_ONCE)
            elif found and not self.understood.isChecked():
                why = tr("Tick that you understand what this opens first.")
            elif not self.dirty():
                why = tr("Nothing is changed yet.")
        set_enabled(self.apply_button, why is None, why)
        keep_why = why or (tr(POLICY_NO_KEEP) if self.max_scope != "always" else None)
        set_enabled(self.keep_button, keep_why is None, keep_why)
        set_enabled(self.preset, not self.ended and not self.working, tr("The run has ended.") if self.ended else None)

    def held_back(self, key, value):
        """Whether the policy's forbid_decide holds back the decision KEY=VALUE (runtime.decide_forbidden)."""
        base = key.partition("@")[0]
        if not decide_field.loosens(key, value):
            return False
        if base != "test-actions":
            return base in self.forbidden
        return "test-actions" in self.forbidden or (value == "all" and any(kind in self.forbidden for kind in ALL_KINDS))

    # -- the preset, the preselection, the policy --

    def pentest_preset(self):
        """Pentest preset: URLs in requests allow, proxy requests allow-inner, for the run's hosts (every allowed host
        ticked); relays and the exfiltration services as they are; the callback services off."""
        self.all_switch.setChecked(False)
        self.oob.setChecked(False)
        self.boxes["embedded-urls"].setCurrentIndex(self.boxes["embedded-urls"].findData("allow"))
        self.boxes["proxy-requests"].setCurrentIndex(self.boxes["proxy-requests"].findData("allow-inner"))
        for kind in ("relays", "exfil"):
            self.boxes[kind].setCurrentIndex(self.boxes[kind].findData("default"))
        for kind, value in PENTEST_VALUES.items():  # (SQL injection allowed but not destructive SQL, ...)
            self.show_row(kind, value)
        if self.host_list.count() or self.extra.text().strip():
            self.scope_hosts.setChecked(True)
            for index in range(self.host_list.count()):
                self.host_list.item(index).setCheckState(Qt.CheckState.Checked)
        self.message.setText(tr("The Pentest preset is chosen: apply it, or change it first."))
        self.edited()

    def apply_preselect(self):
        """A refusal's Allow this…: its row's choice, its host."""
        found = self.preselect
        self.preselect = None
        if not found:
            return
        kind, host, value = str(found.get("category")), str(found.get("host") or ""), str(found.get("value") or "")
        box = self.boxes.get(kind)
        if box is not None and box.findData(value) >= 0:
            box.setCurrentIndex(box.findData(value))
            if kind in self.ticks:  # (what lifts a refusal is the plain value: the rule of the row goes)
                self.ticks[kind].setChecked(False)
        elif kind == "exfil" and value == "allow-oob":
            self.oob.setChecked(True)
        if host:
            self.scope_hosts.setChecked(True)
            self.extra.setText(host)
        self.edited()

    def set_policy(self, forbidden, scope):
        self.forbidden, self.max_scope = [kind for kind in forbidden if isinstance(kind, str)], scope
        held = []
        for ident, label, kind, values, _, _ in ROWS:
            box = self.boxes[kind]
            lax = decide_field.GUARD_LAX.get(kind, ())
            for index, (value, _) in enumerate(values):
                blocked = self.forbids(kind) and value in lax
                widgets.set_row_enabled(box, index, not blocked)
                widgets.set_row_tip(box, index, tr(POLICY_FORBIDS) if blocked else "")
            if self.forbids(kind):
                held.append(tr(label))
                if box.currentData() in lax:
                    box.setCurrentIndex(box.findData("default"))
        blocked_all = "test-actions" in self.forbidden or any(self.forbids(kind) for kind in ALL_KINDS)
        self.all_switch.setEnabled(not blocked_all)
        if blocked_all:
            self.all_switch.setChecked(False)
            self.all_switch.setToolTip(tr(POLICY_FORBIDS))
        if self.forbids("exfil"):
            self.oob.setChecked(False)
            self.oob.setToolTip(tr(POLICY_FORBIDS))
        if held:
            self.notice.setText(tr("The administrator's policy forbids loosening: {kinds}.", kinds=", ".join(held)))
            self.notice.setProperty("role", "notice-warn")
            self.notice.show()

    # -- reading and applying --

    def read(self):
        """What the run decides now and what the policy holds back (approvals kinds RUN --json), and its allowed hosts
        (net show --json), in a thread."""
        if self.reading is not None or self.ended:
            return
        host, run = self.host, self.run_name
        self.reading = background(self.fetch, host, run, timeout=90, done=self.read_done)

    def fetch(self, host, run):
        kinds = self.sai.host_run(host, "approvals", "kinds", run, "--json", timeout=60)
        shown = self.sai.host_run(host, "net", "show", run, "--json", timeout=60)
        return kinds, shown

    def read_done(self, result, error):
        self.reading = None
        if not alive(self):
            return
        if error is not None or not result:
            self.message.setText(tr("Cannot read what the run decides: {error}", error=printable_text(error or "?")))
            return
        (status, out, err), (shown_status, shown_out, shown_err) = result
        if status != 0:
            text = (err or out or "").strip()
            if "does not run" in text or "is stopped" in text or "no sandbox" in text:
                self.end()
            self.message.setText(tr("Cannot read what the run decides: {error}", error=printable_text(text[-300:])))
            return
        try:
            document = json.loads(out)
            decided = {str(k): str(v) for k, v in (document.get("decide") or {}).items()}
            self.profiles.show_state(document)
            self.show_profile_in_rows(document.get("profile") if isinstance(document.get("profile"), dict) else None)
            self.set_policy(document.get("forbidden") or [], document.get("max_scope") or "always")
            # (the answer of 0.2.76 and later always names what the policy holds back: one of a host before it does
            # not, and knows no URL guard - its Apply would end in the usage of the old command)
            older = self.host != LOCAL and "forbidden" not in document and "max_scope" not in document
        except (ValueError, AttributeError, RecursionError):
            self.message.setText(tr("Cannot read what the run decides: {error}", error=printable_text(out[-200:])))
            return
        if older:
            from . import backend
            self.too_old = backend.too_old(tr("The sandbox-ai on {host} is older than 0.2.76: it does not know the URL "
                                              "guard's decisions (security test allowances).",
                                              host=printable(self.host)), self.host)
            self.notice.setText(self.too_old)
            self.notice.setProperty("role", "notice-warn")
            self.notice.show()
        elif self.too_old:
            self.too_old = None
            self.notice.hide()
        first = not self.current
        self.current = decided
        names = []
        if shown_status == 0:
            try:
                data = json.loads(shown_out)
                names = sorted({name for entry in (data.get("https") or []) + (data.get("tcp") or [])
                                if isinstance(entry, dict) for name in entry.get("names") or [] if isinstance(name, str)})
            except (ValueError, AttributeError, RecursionError):
                names = []
        if names != self.allowed_hosts:
            self.allowed_hosts = names
            ticked = {self.host_list.item(i).text() for i in range(self.host_list.count())
                      if self.host_list.item(i).checkState() == Qt.CheckState.Checked}
            self.host_list.blockSignals(True)
            self.host_list.clear()
            for name in names:
                item = QListWidgetItem(printable(name))
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if name in ticked else Qt.CheckState.Unchecked)
                self.host_list.addItem(item)
            self.host_list.blockSignals(False)
        if first or not self.dirty():
            self.show_current()
        if self.preselect:
            self.apply_preselect()
        self.edited()

    def show_profile_in_rows(self, profile):
        """Each row's title says what the run's pentest profile sets for it (the row itself shows the run's own choice: the
        profile sits under it)."""
        for ident, label, kind, _, _, _ in ROWS:
            value = (profile or {}).get("decide", {}).get(kind)
            self.rows[ident][0].setText(tr(label) + (f"  [{tr('profile')}: {printable(value)}]" if value else ""))

    def say(self, text):
        """A line in the window's message (the profile tab says what it did here too)."""
        self.message.setText(text)

    def dirty(self):
        """What is chosen differs from what was shown of the run's decisions last (so a read must not overwrite it)."""
        return self.words() != getattr(self, "baseline", None)

    def show_row(self, kind, value):
        """KIND's row shows VALUE (a decision's value, with its +except= or +allow=): its choice and its tick."""
        base, modifiers = split_value(value)
        box = self.boxes[kind]
        box.setCurrentIndex(max(0, box.findData(base)))
        tick = self.ticks.get(kind)
        if tick is not None:
            word, ids = TICKS[kind][0], TICKS[kind][1]
            tick.setChecked(modifiers.get(word) == ids)

    def show_in_widgets(self, decided):
        widgets_ = (self.all_switch, self.oob, *self.boxes.values(), *self.ticks.values(), self.scope_run, self.scope_hosts)
        for widget in widgets_:
            widget.blockSignals(True)
        try:
            self.scope_run.setChecked(True)
            self.custom_set = decided.get("test-actions") not in (None, "all", "none")
            self.all_switch.setChecked(decided.get("test-actions") == "all")
            for kind, box in self.boxes.items():
                value = decided.get(kind, "default")
                if kind == "exfil" and value == "allow-oob":
                    value = "default"
                self.show_row(kind, value)
            self.oob.setChecked(decided.get("exfil") == "allow-oob")
        finally:
            for widget in widgets_:
                widget.blockSignals(False)

    def show_current(self):
        self.show_in_widgets(self.current)
        self.baseline = self.words()

    def send(self, keep=False):
        """Apply: `sandbox-ai approvals kinds RUN WORDS...` (--keep: also into the project file), on the run's host."""
        words = self.words(keep=keep)
        if not words or self.working or self.ended or self.too_old:
            return
        self.working = True
        self.message.setText(tr("Working…"))
        self.update_buttons()
        args = ["approvals", "kinds", self.run_name, *words, *(["--keep"] if keep else []), "--json"]
        background(self.sai.host_run, self.host, *args, timeout=150, work=True, owner=self,
                   done=lambda result, error: self.sent(keep, words, result, error))

    def sent(self, keep, words, result, error):
        self.working = False
        if not alive(self):
            return
        if error is not None:
            self.message.setText(tr("Not done: {error}", error=printable_text(error)))
        else:
            status, out, err = result
            if status != 0:
                self.message.setText(tr("Not done: {error}", error=printable_text((err or out).strip()[-400:])))
            else:
                self.message.setText(tr("Done: the running sandbox decides it now.") + (
                    " " + tr("It is kept in the project file for later starts.") if keep else ""))
                self.current = {}
                self.read()
        self.update_buttons()

    # -- following the run --

    def tick(self):
        if self.ended or not alive(self):
            return
        if self.alive_check is not None and self.alive_check() is False:
            self.end()
            return
        if not self.working:
            self.read()

    def end(self):
        if self.ended:
            return
        self.ended = True
        self.profiles.update_buttons()
        self.timer.stop()
        self.notice.setText(tr("{run} has ended: nothing can be changed any more.", run=printable(self.run_name)))
        self.notice.show()
        self.update_buttons()

    def keyPressEvent(self, event):  # noqa: N802
        if enter_goes_nowhere(event):  # (not the first button of the row: see widgets.enter_goes_nowhere)
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):  # noqa: N802
        self.timer.stop()
        super().closeEvent(event)


def open_window(parent, sai, host, run, **kwargs):
    """The window of RUN's test allowances (on HOST): the one open raised (and preselected, if asked), else a new one."""
    key = (host or LOCAL, run)
    window = WINDOWS.get(key)
    if window is not None and alive(window):
        if kwargs.get("preselect"):
            window.preselect = kwargs["preselect"]
            window.apply_preselect()
        if window.isMinimized():
            window.showNormal()
        window.raise_()
        window.activateWindow()
        window.read()
        return window
    window = TestActionsWindow(parent, sai, host or LOCAL, run, **kwargs)
    WINDOWS[key] = window
    window.destroyed.connect(lambda _=None, k=key: WINDOWS.pop(k, None))
    show_modeless(window)
    return window
