"""The Agent logins tab's list "Every login" (the Credentials page): every login of every agent on the host chosen -
or, with "Every host" ticked, on this machine and every host of sandbox-ai hosts - as `sandbox-ai login --status
--json` (--all-hosts) says them, read in the background and never on the GUI thread.

Each row: the host (every host only), the agent, where the login lives (the central one, this computer's own, the
setup token, a secret, a variable of the environment, a session's HOME), its account as its file says, its kind, how
long it lasts, its fingerprint (never a token) and its use: in use (what a new start gets, or what the session
uses), shadowed (and by what: the central login over this computer's, a token over a session's login file) or on
request (a setup token, a secret, a variable: with the start option named). A host that did not answer is said with
why; an older sandbox-ai there gets "Update sandbox-ai on HOST" beside what it says (NoticeLabel).

Everything a login file says was written by the agent that wrote it: shown through printable() as plain text."""
from __future__ import annotations

import time

from PySide6.QtWidgets import QCheckBox, QPushButton, QVBoxLayout, QWidget

from . import l10n
from .files import printable, printable_text
from .i18n import N_, tr
from .name_fields import alive
from .widgets import background, fill, flow, list_menu, plain_label, table

LOCAL = "local"
REFRESH_WAIT = 300  # seconds every host together may take (asked at once, over SSH)
WHERE = {"central": N_("central"), "host": N_("this computer"), "setup-token": N_("setup token"),
         "secret": N_("secret {name}"), "env": N_("variable {name}"), "session": N_("session {name}")}
KINDS = {"subscription": N_("subscription"), "api-key": N_("API key"), "subscription+api-key": N_("subscription and API key"),
         "setup-token": N_("setup token"), "token": N_("OAuth token"), "cloud": N_("cloud provider")}
USES = {"in use": N_("in use"), "shadowed": N_("shadowed"), "on request": N_("on request")}
PROBLEMS = {"missing": N_("no login"), "expired": N_("expired"), "locked": N_("locked"), "unreadable": N_("unreadable"),
            "keychain": N_("in the Keychain")}


def text(value):
    return printable(str(value or ""))


def left(value, now=None):
    """How long from now to the ISO time VALUE ("5.5 h", "27 d"), or "" when it is past or none."""
    try:
        then = time.mktime(time.strptime(str(value)[:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
    except (ValueError, OverflowError):
        return ""
    rest = then - (time.time() if now is None else now)
    if rest <= 0:
        return ""
    if rest < 3600:
        return tr("{n} min", n=max(1, int(rest // 60)))
    if rest < 2 * 86400:
        return tr("{n} h", n=l10n.decimal(rest / 3600, 1))
    return tr("{n} d", n=round(rest / 86400))


def valid_text(row):
    """How long the login lasts, or what is wrong with it."""
    problem = row.get("problem")
    if problem:
        return tr(PROBLEMS[problem]) if problem in PROBLEMS else text(problem)
    if row.get("ends_about"):
        rest = left(row["ends_about"])
        return tr("about {left}", left=rest) if rest else tr("expired")
    parts = []
    if row.get("expires"):
        parts.append(left(row["expires"]) or tr("refreshes on use"))
    if row.get("refresh_expires"):
        rest = left(row["refresh_expires"])
        parts.append(tr("renew {left}", left=rest) if rest else tr("expired"))
    return ", ".join(parts) or "-"


def where_text(row):
    where = row.get("where")
    return tr(WHERE[where], name=text(row.get("name") or "?")) if where in WHERE else text(where)


def use_text(row):
    use = row.get("use") or "-"
    detail = " · ".join(text(part) for part in (row.get("how"), row.get("by")) if part)
    return (tr(USES[use]) if use in USES else text(use)) + (f": {detail}" if detail else "")


def cells(row):
    kind = row.get("kind")
    return [text(row.get("host") or LOCAL),
        text(row.get("agent")), text(row.get("login")) or "default", where_text(row), text(row.get("account")) or "-",
        (tr(KINDS[kind]) if kind in KINDS else text(kind)) or "-", valid_text(row), text(row.get("fingerprint")) or "-",
        use_text(row)]


def colour(row):
    if row.get("problem"):
        return "warn"
    return {"in use": "ok", "shadowed": "warn"}.get(row.get("use"))


def notes(answer, every=False):
    """What to say of the hosts of ANSWER that did not answer, or answered as an older sandbox-ai."""
    said = []
    hosts = answer.get("hosts") if every and isinstance(answer.get("hosts"), list) else \
        ([{"host": answer.get("host") or "", "older": True}] if answer.get("older") else [])
    for entry in hosts:
        if not isinstance(entry, dict):
            continue
        name = text(entry.get("host"))
        if entry.get("error"):
            said.append(tr("{host} did not answer: {error}", host=name, error=text(entry["error"])[:300]))
        elif entry.get("older") and name and name != LOCAL:
            said.append(tr("{host}: its sandbox-ai does not list every login yet (sandbox-ai hosts update {host})",
                           host=name))
    return said


class EveryLoginBox(QWidget):
    """The list "Every login" with its Every host box and Refresh (also on the right-click menu)."""

    def __init__(self, sai, parent=None):
        super().__init__(parent)
        self.sai, self.host, self.token, self.rows = sai, LOCAL, 0, []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(plain_label(tr("Every login"), role="section"))
        self.every = QCheckBox(tr("Every host"))
        self.every.setToolTip(tr("This machine's logins and those of every host of sandbox-ai hosts, asked at once "
                                 "(sandbox-ai login --status --all-hosts)"))
        self.every.toggled.connect(lambda _on: self.refresh())
        self.list = table([tr("Host"), tr("Agent"), tr("Login"), tr("Where"), tr("Account (as the file says)"),
                           tr("Kind"), tr("Valid"), tr("Fingerprint"), tr("Use")], stretch=8, compact=(0, 1, 2, 5, 7))
        self.list.setColumnHidden(0, True)  # (the host: with Every host only)
        self.list.setColumnHidden(2, True)  # (the login's name: once a named one is kept - login AGENT --name NAME)
        self.list.setAccessibleName(tr("Every login"))
        layout.addWidget(self.list, 1)
        self.refresh_button = QPushButton(tr("Refresh"))
        self.refresh_button.setToolTip(tr("Read every login again (sandbox-ai login --status)"))
        self.refresh_button.clicked.connect(lambda _=False: self.refresh())
        layout.addWidget(flow(self.every, self.refresh_button))
        self.message = plain_label("", role="secondary")
        layout.addWidget(self.message)
        list_menu(self.list, lambda: [self.refresh_button])

    def set_host(self, host):
        self.host = host or LOCAL
        self.rows = []
        fill(self.list, [])
        self.refresh()

    def refresh(self):
        """`sandbox-ai login --status --json` on the host chosen (--all-hosts here), in the background."""
        self.token += 1
        token, host, every = self.token, self.host, self.every.isChecked()
        self.message.setText(tr("Reading every login…"))
        background(lambda: self.sai.every_login(LOCAL if every else host, all_hosts=every), owner=self,
                   timeout=REFRESH_WAIT, done=lambda result, error: self.read(token, host, every, result, error))

    def read(self, token, host, every, result, error):
        if not alive(self) or token != self.token or host != self.host:
            return
        if error is not None:
            self.message.setText(tr("Could not read the logins: {error}", error=printable_text(str(error))[:300]))
            return
        self.rows = [row for row in result.get("logins") or [] if isinstance(row, dict)]
        self.list.setColumnHidden(0, not every)
        self.list.setColumnHidden(2, not any((row.get("login") or "default") != "default" for row in self.rows))
        fill(self.list, [cells(row) for row in self.rows], [colour(row) for row in self.rows],
             keys=[index for index, _ in enumerate(self.rows)])
        said = notes({**result, "host": host}, every)
        self.message.setText("\n".join(said) if said else (tr("No logins.") if not self.rows else ""))
