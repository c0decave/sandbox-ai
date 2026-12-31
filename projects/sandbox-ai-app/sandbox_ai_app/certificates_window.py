"""Certificates and TLS… (user 2026-12-12: curl -k in a sandbox gave "Connection reset by peer" for a server whose certificate the
system does not trust, and nothing lifted it while the run went on): the window that lifts it for a RUNNING sandbox, no restart.

Terminals › While it runs › Network › Certificates and TLS… (the Sessions page's Network group, Network allowances' own button, a
refused certificate in the Blocked list, and the right-click menu of a record on the Connections page) open it. Three tabs, each
the command a person could type (`sandbox-ai ...`, on the run's host):

- Untrusted certificates: per host (or the whole run), what the proxy does with a server whose certificate the system does not
  trust - Deny (the default: the program is shown a certificate nothing trusts, so it fails as on the server itself, and curl -k
  goes on, inspected), Ask, Allow (a certificate of the session CA: programs without -k work too), or Allow, with logins and
  keys (allow-logins: the proxy also adds the host's logins and keys - asked first, the run's warning shown; the model
  provider or an --llm server only where its very host is named):
  `sandbox-ai approvals kinds RUN untrusted-certs@HOST=VALUE` (--keep: also into the project file as --decide);
- Trust a CA: a CA file of yours for a host, so that its certificate is verified for real: `sandbox-ai net allow RUN --upstream-ca
  HOST=FILE` (taken back by `net revoke RUN --upstream-ca HOST`; --keep: into the project file);
- Pass unopened: the host's TLS passes the proxy unopened from the next connection on: `sandbox-ai net allow RUN --no-inspect HOST`
  (taken back by `net revoke RUN --no-inspect HOST`);
- Revocation: per host (or the whole run), whether the proxy asks the CA (OCSP, then the CRL) if a certificate it verified was
  withdrawn - Soft (the default: a revoked certificate is mirrored like an untrusted one, so every program sees its own
  certificate error and decides; where nobody can say, the connection passes, recorded), Hard (where nobody can say, it fails
  too) or Off (the CA is not asked): `sandbox-ai approvals kinds RUN revocation@HOST=VALUE`.

What the administrator's policy forbids loosening (forbid_decide, --no-inspect, --upstream-ca) is greyed with why. The window
follows the run: when it ends, it says so."""
from __future__ import annotations

import json

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QHBoxLayout, QLineEdit, QPushButton, QTabWidget, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import widgets
from .files import printable, printable_text
from .i18n import N_, tr
from .name_fields import alive
from .widgets import ask_first, background, enter_goes_nowhere, explanation, plain_label, show_modeless

LOCAL = "local"
WINDOWS = {}  # (host, run): its open window
FOLLOW_MS = 6000  # how often it reads the run again while nothing is being done
KIND = "untrusted-certs"  # sandbox-ai's runtime.GUARD_VALUES (a test keeps them alike)
REVOCATION = "revocation"  # the same: the kind of the revocation check
REVOCATION_VALUES = (("soft", N_("Soft (unknown passes, recorded)")), ("hard", N_("Hard (unknown fails)")),
                     ("off", N_("Off (the CA is not asked)")))
REVOCATION_LAX = ("off",)  # runtime.GUARD_LAX
VALUES = (("deny", N_("Deny (mirror the failure)")), ("ask", N_("Ask")), ("allow", N_("Allow")),
          ("allow-logins", N_("Allow, with logins and keys")))
LAX = ("ask", "allow", "allow-logins")  # the values that loosen the default (runtime.GUARD_LAX)
LOGINS = "allow-logins"  # runtime.UNTRUSTED_LOGINS: the proxy also adds the host's logins and keys
TABS = ("certificates", "ca", "unopened", "revocation")  # the preselect's "tab" (in the order of the tabs)
POLICY_FORBIDS = N_("The administrator's policy forbids loosening this (forbid_decide).")
POLICY_ONCE = N_("The administrator's policy approves at most once: nothing is allowed for the rest of the run.")
EXPLAIN_CERTIFICATES = N_(
    "A server with an untrusted certificate (self-signed, expired, private CA) is not reset. Deny: checking "
    "programs fail as on the server, curl -k works. Allow: a session CA certificate, no -k. Allow, with logins "
    "and keys: plus the host's. Model provider, --llm server: only where its own host is named.")
EXPLAIN_REVOCATION = N_(
    "A trusted certificate can still be revoked by its CA, and most programs never check. The proxy asks the CA "
    "(OCSP, else the CRL) and shows a revoked one like an untrusted one. Soft: where nobody can say, the connection "
    "passes and the log says so. Hard: that fails too. Off: no question.")
EXPLAIN_CA = N_(
    "Give the CA file (PEM) that signed the server's certificate: the proxy checks the host against it as well as against "
    "the system's CAs, so the traffic is verified for real. The file is read on the computer of the sandbox, copied into "
    "the proxy's directory and never into the sandbox.")
EXPLAIN_UNOPENED = N_(
    "The host's TLS passes the proxy unopened from the next connection on, for programs that do not accept the session "
    "CA: only its name is logged - no rule, no URL guard, no secret guard, no push check sees what goes there.")


class CertificatesWindow(QDialog):
    """Certificates and TLS of RUN (on HOST). TITLE: the name the app shows it by (default RUN); ALIVE() - False once the
    run no longer runs; PRESELECT: {"tab": one of TABS, "host": HOST, "value": a decision's value} - what a refusal's
    action asks for."""

    def __init__(self, parent, sai, host, run, title=None, alive=None, preselect=None):
        super().__init__(parent)
        self.sai, self.host, self.run_name = sai, host or LOCAL, run
        self.alive_check, self.preselect = alive, preselect
        self.reading, self.working, self.ended = None, False, False
        self.forbidden, self.max_scope = [], "always"
        self.decided, self.tls = {}, {"no_inspect": [], "upstream_ca": []}
        self.revocation_decided = {}
        self.name = printable(title or run)
        where = "" if self.host == LOCAL else " " + tr("on {host}", host=printable(self.host))
        self.setWindowTitle(tr("Certificates and TLS of {run}", run=self.name) + where)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        layout = QVBoxLayout(self)
        self.notice = plain_label("", role="notice-error", selectable=True)
        self.notice.hide()
        layout.addWidget(self.notice)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.certificates_tab(), tr("Untrusted certificates"))
        self.tabs.addTab(self.ca_tab(), tr("Trust a CA"))
        self.tabs.addTab(self.unopened_tab(), tr("Pass unopened"))
        self.tabs.addTab(self.revocation_tab(), tr("Revocation"))
        layout.addWidget(self.tabs, 1)
        self.message = plain_label("", selectable=True)
        self.message.setAccessibleName(tr("Result"))
        layout.addWidget(widgets.bounded(self.message, lines=widgets.BOUNDED_LINES))  # (a long list of lines scrolls)
        row = QHBoxLayout()
        row.addStretch(1)
        close = QPushButton(tr("Close"))
        close.clicked.connect(lambda _=False: self.close())
        row.addWidget(close)
        layout.addLayout(row)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(FOLLOW_MS)
        self.resize(760, 560)
        self.update_buttons()
        self.read()
        self.apply_preselect()

    # -- the tabs --

    def certificates_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(explanation(tr(EXPLAIN_CERTIFICATES)))
        self.cert_tree = QTreeWidget()
        self.cert_tree.setHeaderLabels([tr("Host"), tr("What the proxy does")])
        self.cert_tree.setRootIsDecorated(False)
        self.cert_tree.setAccessibleName(tr("Untrusted certificates by host"))
        self.cert_tree.itemSelectionChanged.connect(self.update_buttons)
        widgets.list_menu(self.cert_tree, lambda: [self.cert_remove])
        layout.addWidget(self.cert_tree, 1)
        row = QHBoxLayout()
        self.cert_host = QLineEdit()
        self.cert_host.setPlaceholderText(tr("Host, such as lab.example.test (empty: every host of this run)"))
        self.cert_host.setAccessibleName(tr("Host"))
        self.cert_host.textChanged.connect(lambda _=None: self.update_buttons())
        self.cert_value = QComboBox()
        for value, words in VALUES:
            self.cert_value.addItem(tr(words), value)
        self.cert_value.setCurrentIndex(self.cert_value.findData("allow"))
        self.cert_value.setAccessibleName(tr("What the proxy does"))
        self.cert_value.currentIndexChanged.connect(lambda _=0: self.update_buttons())
        self.cert_keep = QCheckBox(tr("Keep for later starts"))
        self.cert_keep.setToolTip(tr("Also write it into the project file (--decide untrusted-certs@HOST=VALUE): every "
                                     "later start of this project decides it without asking"))
        self.cert_apply = QPushButton(tr("Apply now"))
        self.cert_apply.clicked.connect(lambda _=False: self.apply_certificate())
        self.cert_remove = QPushButton(tr("Back to the default"))
        self.cert_remove.setToolTip(tr("Take the selected setting away: Deny (the failure is mirrored)"))
        self.cert_remove.clicked.connect(lambda _=False: self.remove_certificate())
        for widget in (self.cert_host, self.cert_value):
            row.addWidget(widget, 1 if widget is self.cert_host else 0)
        layout.addLayout(row)
        layout.addWidget(widgets.flow(self.cert_keep, self.cert_apply, self.cert_remove))  # (wraps: a narrow window)
        return page

    def ca_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(explanation(tr(EXPLAIN_CA)))
        self.ca_tree = QTreeWidget()
        self.ca_tree.setHeaderLabels([tr("Host")])
        self.ca_tree.setRootIsDecorated(False)
        self.ca_tree.setAccessibleName(tr("Hosts with a CA of yours"))
        self.ca_tree.itemSelectionChanged.connect(self.update_buttons)
        widgets.list_menu(self.ca_tree, lambda: [self.ca_remove])
        layout.addWidget(self.ca_tree, 1)
        row = QHBoxLayout()
        self.ca_host = QLineEdit()
        self.ca_host.setPlaceholderText(tr("Host or *.domain"))
        self.ca_host.setAccessibleName(tr("Host"))
        self.ca_host.textChanged.connect(lambda _=None: self.update_buttons())
        self.ca_file = QLineEdit()
        self.ca_file.setPlaceholderText(tr("The CA's PEM file") if self.host == LOCAL else
                                        tr("The CA's PEM file on {host}", host=printable(self.host)))
        self.ca_file.setAccessibleName(tr("CA file"))
        self.ca_file.textChanged.connect(lambda _=None: self.update_buttons())
        browse = QPushButton(tr("Browse…"))
        browse.clicked.connect(lambda _=False: self.browse())
        self.ca_keep = QCheckBox(tr("Keep for later starts"))
        self.ca_keep.setToolTip(tr("Also write it into the project file (--upstream-ca HOST=FILE)"))
        self.ca_apply = QPushButton(tr("Trust it now"))
        self.ca_apply.clicked.connect(lambda _=False: self.trust_ca())
        self.ca_remove = QPushButton(tr("Take back"))
        self.ca_remove.clicked.connect(lambda _=False: self.revoke("--upstream-ca", self.ca_tree))
        for widget in (self.ca_host, self.ca_file, browse):
            row.addWidget(widget, 1 if widget in (self.ca_host, self.ca_file) else 0)
        layout.addLayout(row)
        layout.addWidget(widgets.flow(self.ca_keep, self.ca_apply, self.ca_remove))
        return page

    def unopened_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(explanation(tr(EXPLAIN_UNOPENED)))
        self.open_tree = QTreeWidget()
        self.open_tree.setHeaderLabels([tr("Host")])
        self.open_tree.setRootIsDecorated(False)
        self.open_tree.setAccessibleName(tr("Hosts passed unopened"))
        self.open_tree.itemSelectionChanged.connect(self.update_buttons)
        widgets.list_menu(self.open_tree, lambda: [self.open_remove])
        layout.addWidget(self.open_tree, 1)
        row = QHBoxLayout()
        self.open_host = QLineEdit()
        self.open_host.setPlaceholderText(tr("Host or *.domain"))
        self.open_host.setAccessibleName(tr("Host"))
        self.open_host.textChanged.connect(lambda _=None: self.update_buttons())
        self.open_keep = QCheckBox(tr("Keep for later starts"))
        self.open_keep.setToolTip(tr("Also write it into the project file (--no-inspect HOST)"))
        self.open_apply = QPushButton(tr("Pass it unopened"))
        self.open_apply.clicked.connect(lambda _=False: self.pass_unopened())
        self.open_remove = QPushButton(tr("Open it again"))
        self.open_remove.clicked.connect(lambda _=False: self.revoke("--no-inspect", self.open_tree))
        row.addWidget(self.open_host, 1)
        layout.addLayout(row)
        layout.addWidget(widgets.flow(self.open_keep, self.open_apply, self.open_remove))
        return page

    def revocation_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(explanation(tr(EXPLAIN_REVOCATION)))
        self.rev_tree = QTreeWidget()
        self.rev_tree.setHeaderLabels([tr("Host"), tr("What the proxy does")])
        self.rev_tree.setRootIsDecorated(False)
        self.rev_tree.setAccessibleName(tr("Revocation checks by host"))
        self.rev_tree.itemSelectionChanged.connect(self.update_buttons)
        widgets.list_menu(self.rev_tree, lambda: [self.rev_remove])
        layout.addWidget(self.rev_tree, 1)
        row = QHBoxLayout()
        self.rev_host = QLineEdit()
        self.rev_host.setPlaceholderText(tr("Host, such as lab.example.test (empty: every host of this run)"))
        self.rev_host.setAccessibleName(tr("Host"))
        self.rev_host.textChanged.connect(lambda _=None: self.update_buttons())
        self.rev_value = QComboBox()
        for value, words in REVOCATION_VALUES:
            self.rev_value.addItem(tr(words), value)
        self.rev_value.setCurrentIndex(self.rev_value.findData("hard"))
        self.rev_value.setAccessibleName(tr("What the proxy does"))
        self.rev_value.currentIndexChanged.connect(lambda _=0: self.update_buttons())
        self.rev_keep = QCheckBox(tr("Keep for later starts"))
        self.rev_keep.setToolTip(tr("Also write it into the project file (--decide revocation@HOST=VALUE)"))
        self.rev_apply = QPushButton(tr("Apply now"))
        self.rev_apply.clicked.connect(lambda _=False: self.apply_revocation())
        self.rev_remove = QPushButton(tr("Back to the default"))
        self.rev_remove.setToolTip(tr("Take the selected setting away: Soft (an unknown status passes, recorded)"))
        self.rev_remove.clicked.connect(lambda _=False: self.remove_revocation())
        for widget in (self.rev_host, self.rev_value):
            row.addWidget(widget, 1 if widget is self.rev_host else 0)
        layout.addLayout(row)
        layout.addWidget(widgets.flow(self.rev_keep, self.rev_apply, self.rev_remove))
        return page

    def browse(self):
        """The CA's file on the run's host: the proxy there reads it (--upstream-ca HOST=PATH) - this machine's file
        dialog only for a run here, that host's folders (remote_chooser) for one elsewhere (class review round 2,
        R2A-2: this machine's path went to the host)."""
        from . import remote_chooser as RC
        path = RC.choose_file(self, self.host, self.ca_file.placeholderText(), "ca", start=self.ca_file.text().strip(),
                              sai=self.sai, name_filter=tr("Certificates (*.pem *.crt *.cer);;All files (*)"))
        if path:
            self.ca_file.setText(path)

    # -- what is chosen, what the policy holds back --

    def cert_key(self):
        host = self.cert_host.text().strip().lower()
        return f"{KIND}@{host}" if host else KIND

    def forbids(self, kind=KIND):
        return kind in self.forbidden

    def rev_key(self):
        host = self.rev_host.text().strip().lower()
        return f"{REVOCATION}@{host}" if host else REVOCATION

    def set_policy(self, forbidden, scope):
        self.forbidden, self.max_scope = [kind for kind in forbidden if isinstance(kind, str)], scope
        held = self.forbids()
        for index, (value, _) in enumerate(VALUES):
            blocked = (held or scope == "once") and value in LAX
            widgets.set_row_enabled(self.cert_value, index, not blocked)
            widgets.set_row_tip(self.cert_value, index, tr(POLICY_FORBIDS if held else POLICY_ONCE) if blocked else "")
        if held or scope == "once":
            self.cert_value.setCurrentIndex(self.cert_value.findData("deny"))
        if scope != "always":
            self.cert_keep.setChecked(False)
            self.rev_keep.setChecked(False)
        self.cert_keep.setEnabled(scope == "always")
        self.rev_keep.setEnabled(scope == "always")
        held = self.forbids(REVOCATION)
        for index, (value, _) in enumerate(REVOCATION_VALUES):
            blocked = (held or scope == "once") and value in REVOCATION_LAX
            widgets.set_row_enabled(self.rev_value, index, not blocked)
            widgets.set_row_tip(self.rev_value, index, tr(POLICY_FORBIDS if held else POLICY_ONCE) if blocked else "")
        if (held or scope == "once") and self.rev_value.currentData() in REVOCATION_LAX:
            self.rev_value.setCurrentIndex(self.rev_value.findData("soft"))

    def update_buttons(self):
        idle = not (self.working or self.ended)
        host = self.cert_host.text().strip()
        value = self.cert_value.currentData()
        lax_held = (self.forbids() or self.max_scope == "once") and value in LAX
        widgets.set_enabled(self.cert_apply, idle and not lax_held and (not host or self.valid_host(host)),
                            None if idle else tr("Working…"))
        widgets.set_enabled(self.cert_remove, idle and bool(self.cert_tree.selectedItems()), None)
        rev_host = self.rev_host.text().strip()
        rev_held = (self.forbids(REVOCATION) or self.max_scope == "once") and self.rev_value.currentData() in REVOCATION_LAX
        widgets.set_enabled(self.rev_apply, idle and not rev_held and (not rev_host or self.valid_host(rev_host)),
                            None if idle else tr("Working…"))
        widgets.set_enabled(self.rev_remove, idle and bool(self.rev_tree.selectedItems()), None)
        widgets.set_enabled(self.ca_apply, idle and self.valid_host(self.ca_host.text().strip(), True)
                            and bool(self.ca_file.text().strip()), None)
        widgets.set_enabled(self.ca_remove, idle and bool(self.ca_tree.selectedItems()), None)
        widgets.set_enabled(self.open_apply, idle and self.valid_host(self.open_host.text().strip(), True), None)
        widgets.set_enabled(self.open_remove, idle and bool(self.open_tree.selectedItems()), None)

    @staticmethod
    def valid_host(text, wildcard=False):
        """TEXT is a host name as the launcher takes it (a *.domain only where WILDCARD)."""
        name = text[2:] if wildcard and text.startswith("*.") else text
        return bool(name) and len(name) <= 253 and all(
            part and len(part) <= 63 and all(c.isalnum() or c in "-_" for c in part) and not part.startswith("-")
            for part in name.split("."))

    # -- reading --

    def read(self):
        """What the run decides (approvals kinds RUN --json) and the TLS settings it was given (net show RUN --json), in a
        thread."""
        if self.reading is not None or self.ended:
            return
        self.reading = background(self.fetch, self.host, self.run_name, timeout=90, done=self.read_done)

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
        (status, out, err), (shown_status, shown_out, _) = result
        if status != 0:
            text = (err or out or "").strip()
            if "does not run" in text or "is stopped" in text or "no sandbox" in text:
                self.end()
            self.message.setText(tr("Cannot read what the run decides: {error}", error=printable_text(text[-300:])))
            return
        try:
            document = json.loads(out)
            self.decided = {str(k): str(v) for k, v in (document.get("decide") or {}).items()
                            if str(k).partition("@")[0] == KIND}
            self.revocation_decided = {str(k): str(v) for k, v in (document.get("decide") or {}).items()
                                       if str(k).partition("@")[0] == REVOCATION}
            self.set_policy(document.get("forbidden") or [], document.get("max_scope") or "always")
        except (ValueError, AttributeError, RecursionError):
            self.message.setText(tr("Cannot read what the run decides: {error}", error=printable_text(out[-200:])))
            return
        if shown_status == 0:
            try:
                tls = json.loads(shown_out).get("tls") or {}
                self.tls = {"no_inspect": [str(h) for h in tls.get("no_inspect") or []],
                            "upstream_ca": [str(h) for h in tls.get("upstream_ca") or []]}
            except (ValueError, AttributeError, RecursionError):
                pass
        self.show_lists()

    def show_lists(self):
        self.cert_tree.clear()
        for key, value in sorted(self.decided.items()):
            host = key.partition("@")[2]
            item = QTreeWidgetItem([printable(host) if host else tr("every host of this run"),
                                    next((tr(words) for v, words in VALUES if v == value), printable(value))])
            item.setData(0, Qt.ItemDataRole.UserRole, key)
            self.cert_tree.addTopLevelItem(item)
        self.rev_tree.clear()
        for key, value in sorted(self.revocation_decided.items()):
            host = key.partition("@")[2]
            item = QTreeWidgetItem([printable(host) if host else tr("every host of this run"),
                                    next((tr(words) for v, words in REVOCATION_VALUES if v == value), printable(value))])
            item.setData(0, Qt.ItemDataRole.UserRole, key)
            self.rev_tree.addTopLevelItem(item)
        for tree, hosts in ((self.ca_tree, self.tls["upstream_ca"]), (self.open_tree, self.tls["no_inspect"])):
            tree.clear()
            for host in hosts:
                item = QTreeWidgetItem([printable(host)])
                item.setData(0, Qt.ItemDataRole.UserRole, host)
                tree.addTopLevelItem(item)
        self.update_buttons()

    def apply_preselect(self):
        """A refusal's action: its tab, its host, its value."""
        found, self.preselect = self.preselect, None
        if not found:
            return
        tab = found.get("tab") if found.get("tab") in TABS else "certificates"
        self.tabs.setCurrentIndex(TABS.index(tab))
        host = str(found.get("host") or "")
        for edit in (self.cert_host, self.ca_host, self.open_host, self.rev_host):
            edit.setText(host)
        box = self.rev_value if tab == "revocation" else self.cert_value
        if found.get("value") and box.findData(found["value"]) >= 0:
            box.setCurrentIndex(box.findData(found["value"]))
        if found.get("keep") and self.cert_keep.isEnabled():
            self.cert_keep.setChecked(True)
            self.rev_keep.setChecked(True)
            self.ca_keep.setChecked(True)
            self.open_keep.setChecked(True)
        self.update_buttons()

    # -- the commands --

    def send(self, args, done_text, then=None):
        """`sandbox-ai ARGS...` on the run's host, in a thread; DONE_TEXT is said when it worked."""
        if self.working or self.ended:
            return
        self.working = True
        self.message.setText(tr("Working…"))
        self.update_buttons()
        background(self.sai.host_run, self.host, *args, timeout=150, work=True, owner=self,
                   done=lambda result, error: self.sent(done_text, result, error))

    def sent(self, done_text, result, error):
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
                self.message.setText("\n".join([done_text, *(tr("Warning: {text}", text=printable_text(line))
                                                             for line in said_warnings(out))]))
                self.read()
        self.update_buttons()

    def apply_certificate(self):
        key, value = self.cert_key(), self.cert_value.currentData()
        keep = self.cert_keep.isChecked() and self.cert_keep.isEnabled()
        host = key.partition("@")[2]
        if value == LOGINS and not ask_first(self, "net-allow", tr("Send logins and keys to an unverified server?"), tr(
                "The proxy adds the logins and keys it holds for {hosts} though nobody verified the server's "
                "certificate: whoever answers there gets them.",
                hosts=printable(host) if host else tr("every host of this run")), tr("Send them")):
            return
        self.send(["approvals", "kinds", self.run_name, f"{key}={value}", *(["--keep"] if keep else []), "--json"],
                  tr("Done: the running sandbox decides it now.") + (" " + tr("It is kept in the project file for later "
                                                                              "starts.") if keep else ""))

    def remove_certificate(self):
        items = self.cert_tree.selectedItems()
        if items:
            self.send(["approvals", "kinds", self.run_name, f"{items[0].data(0, Qt.ItemDataRole.UserRole)}=default",
                       "--json"], tr("Done: the default holds again (the failure is mirrored)."))

    def apply_revocation(self):
        key, value = self.rev_key(), self.rev_value.currentData()
        keep = self.rev_keep.isChecked() and self.rev_keep.isEnabled()
        self.send(["approvals", "kinds", self.run_name, f"{key}={value}", *(["--keep"] if keep else []), "--json"],
                  tr("Done: the running sandbox decides it now.") + (" " + tr("It is kept in the project file for later "
                                                                              "starts.") if keep else ""))

    def remove_revocation(self):
        items = self.rev_tree.selectedItems()
        if items:
            self.send(["approvals", "kinds", self.run_name, f"{items[0].data(0, Qt.ItemDataRole.UserRole)}=default",
                       "--json"], tr("Done: the default holds again (an unknown status passes, recorded)."))

    def trust_ca(self):
        host, path = self.ca_host.text().strip().lower(), self.ca_file.text().strip()
        keep = self.ca_keep.isChecked()
        if not ask_first(self, "net-allow", tr("Trust a CA for this host?"), tr(
                "The proxy accepts {host}'s certificate when this CA signed it.", host=printable(host)), tr("Trust")):
            return
        self.send(["net", "allow", self.run_name, "--upstream-ca", f"{host}={path}", *(["--keep"] if keep else [])],
                  tr("Done: {host} is checked against that CA from the next connection on.", host=printable(host)))

    def pass_unopened(self):
        host = self.open_host.text().strip().lower()
        keep = self.open_keep.isChecked()
        if not ask_first(self, "net-allow", tr("Pass this host unopened?"), tr(
                "The proxy no longer sees inside the TLS of {host}: no rules, no secret guard, no pentest rules for it.",
                host=printable(host)), tr("Pass unopened")):
            return
        self.send(["net", "allow", self.run_name, "--no-inspect", host, *(["--keep"] if keep else [])],
                  tr("Done: the TLS of {host} passes unopened from the next connection on.", host=printable(host)))

    def revoke(self, option, tree):
        items = tree.selectedItems()
        if items:
            host = str(items[0].data(0, Qt.ItemDataRole.UserRole))
            self.send(["net", "revoke", self.run_name, option, host],
                      tr("Done: taken back from the next connection on."))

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
        self.timer.stop()
        self.notice.setText(tr("{run} has ended: nothing can be changed any more.", run=printable(self.run_name)))
        self.notice.show()
        self.update_buttons()

    def keyPressEvent(self, event):  # noqa: N802
        if enter_goes_nowhere(event):
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):  # noqa: N802
        self.timer.stop()
        super().closeEvent(event)


def said_warnings(out):
    """The warnings `approvals kinds ... --json` gave in OUT (what now goes to a server nobody verified), [] for none."""
    try:
        document = json.loads(out or "")
    except (ValueError, RecursionError):
        return []
    found = document.get("warnings") if isinstance(document, dict) else None
    return [str(line) for line in found if isinstance(line, str)][:5] if isinstance(found, list) else []


def open_window(parent, sai, host, run, **kwargs):
    """The window of RUN's certificates (on HOST): the one open raised (and preselected, if asked), else a new one."""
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
    window = CertificatesWindow(parent, sai, host or LOCAL, run, **kwargs)
    WINDOWS[key] = window
    window.destroyed.connect(lambda _=None, k=key: WINDOWS.pop(k, None))
    show_modeless(window)
    return window
