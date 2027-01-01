"""The dialogs of the Sessions page: network, device, workspace, live MCP, limits and resume."""
from __future__ import annotations

import ipaddress
import json
import re
import shlex

from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPushButton, QVBoxLayout,
)
from PySide6.QtCore import Qt

from . import backend, device_picker as DP, drafts, mcp_fields as MF, remote_chooser as RC, widgets
from .widgets import explanation, plain_label, safe_tooltip, set_enabled
from .files import printable, printable_text
from .i18n import tr

from .ui_common import LOCAL
from .ui_options import ListField, MountRows


def given_network(text):
    """What a run may reach now, from `sandbox-ai net show RUN --json` (TEXT): {"hosts": names and wildcards, "tcp":
    ["ADDRESS:PORT"], "udp": ["ADDRESS:PORT"] (--allow-udp, relayed), "nets": [...], "host_ports": [...]}; None when TEXT is no such answer (an older sandbox-ai)."""
    try:
        shown = json.loads(text)
    except (TypeError, ValueError, RecursionError):
        return None
    if not isinstance(shown, dict):
        return None
    def items(key):
        value = shown.get(key)
        return value if isinstance(value, list) else []
    hosts = {str(n) for e in items("https") + items("tcp") if isinstance(e, dict)
             for n in (e.get("names") if isinstance(e.get("names"), list) else [])}
    hosts |= {str(w) for w in items("host_wildcards")}
    def pairs(key):
        return [f"[{e.get('address')}]:{e.get('port')}" if ":" in str(e.get("address")) else
                f"{e.get('address')}:{e.get('port')}" for e in items(key) if isinstance(e, dict)]
    nets = []
    for value in items("all_ports"):
        try:
            nets.append(ipaddress.ip_network(str(value), strict=False))
        except ValueError:
            continue

    def covered(address):  # (a port of an address a network of the run opens whole: no entry of its own - user
        try:               # 2026-12-21, ~480 IP:PORT of a scan listed after --allow-net)
            ip = ipaddress.ip_address(str(address).strip("[]"))
        except ValueError:
            return False
        return any(ip.version == net.version and ip in net for net in nets)
    tcp = [f"[{e.get('address')}]:{e.get('port')}" if ":" in str(e.get("address")) else
           f"{e.get('address')}:{e.get('port')}" for e in items("tcp")
           if isinstance(e, dict) and not covered(e.get("address"))]
    return {"hosts": hosts, "tcp": tcp, "udp": pairs("udp"), "nets": [str(n) for n in items("all_ports")],
            "host_ports": [str(p) for p in items("host_ports")]}


SHOWN_PER_KIND = 4


def by_address(pairs):
    """["ADDRESS:PORT"] as one entry per address: "ADDRESS:PORT" alone, "ADDRESS (N ports)" for several."""
    ports = {}
    for pair in pairs or ():
        address, _, port = str(pair).rpartition(":")
        ports.setdefault(address or str(pair), []).append(port)
    return [f"{address}:{found[0]}" if len(found) == 1 else tr("{address} ({count} ports)", address=address,
                                                                  count=len(found))
            for address, found in sorted(ports.items(), key=lambda item: (-len(item[1]), item[0]))]


def first_few(values, shown=SHOWN_PER_KIND):
    """The first SHOWN values, then "+N more"."""
    values = list(values)
    rest = len(values) - shown
    return ", ".join(values[:shown]) + (" " + tr("+{count} more", count=rest) if rest > 0 else "")


class NetworkDialog(QDialog):
    def __init__(self, parent, presets, title, supported=None, current=None, op="allow", draft=None, prefill=None):
        """CURRENT (given_network): what the run may reach now - shown above; to allow (OP), its host sets ticked and
        greyed, so a second Erlauben… never looks as if the first was lost, and only what is new is sent; to revoke,
        the host sets it does not have greyed. DRAFT: the key of what was typed and not sent (drafts.py), filled in
        again. A Git login or an API key is given from Credentials (one place for them, 2026-11-24): Git login or API
        key… closes this dialog (what was typed is kept) with WANTS_CREDENTIALS set. PREFILL (Add a release… of a
        question): {"hosts": [...], "tcp": [...]} typed in already, over a draft; the domains field stays empty."""
        super().__init__(parent)
        self.setWindowTitle(title)
        self.supported = set(supported or ())
        form = QFormLayout(self)
        self.given = QLabel()
        self.given.setWordWrap(True)
        self.given.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.given.setProperty("role", "notice")
        parts = []
        if current:
            for label, values in ((tr("names"), sorted(current.get("hosts") or ())),
                                  ("IP:PORT", by_address(current.get("tcp"))),
                                  (tr("IP:PORT (UDP)"), by_address(current.get("udp"))),
                                  (tr("networks"), current.get("nets")),
                                  (tr("ports on this computer"), current.get("host_ports"))):
                if values:
                    parts.append(f"{label}: {first_few(values)}")
        # One short line (user 2026-12-21: after a port scan it listed ~480 IP:PORT, "vollgemüllt"): a few of each,
        # the ports of an address counted; the whole list is What it may reach….
        self.given.setText(tr("Allowed already during this run: {what}", what="; ".join(parts)) if parts else "")
        self.given.setToolTip(safe_tooltip(tr("What it may reach… lists everything.")) if parts else "")
        form.addRow(self.given)
        self.given.setVisible(bool(parts))
        self.hosts = QLineEdit()
        self.hosts.setPlaceholderText("api.example.org *.example.net pypi.org")
        self.hosts.setToolTip(safe_tooltip(tr("Names separated by commas or spaces. *.DOMAIN opens every name below "
                                              "DOMAIN, each as it is looked up; below a shared service such as "
                                              "*.blob.core.windows.net, where anyone can rent a name, only after you "
                                              "confirm that risk (never a public suffix such as *.co.uk).")))
        self.tcp = QLineEdit()
        self.tcp.setPlaceholderText("192.0.2.10:5432 192.0.2.11:22")
        self.tcp.setToolTip(safe_tooltip(tr("One or more, separated by commas or spaces")))
        self.udp = QLineEdit()  # --allow-udp: relayed and recorded (Connections), where the installed one takes it
        self.udp.setPlaceholderText("192.0.2.10:161 192.0.2.10:53")
        self.udp.setToolTip(safe_tooltip(tr("UDP targets: each datagram goes through sandbox-ai's relay, which records "
                                            "it (Connections); separated by commas or spaces")))
        self.nets = QLineEdit()
        self.nets.setPlaceholderText("192.0.2.0/24 198.51.100.0/24")
        self.nets.setToolTip(safe_tooltip(tr("One or more, separated by commas or spaces")))
        form.addRow(tr("Host names (TCP/443)"), self.hosts)
        form.addRow(tr("IP:PORT (TCP)"), self.tcp)
        if "--allow-udp" in self.supported:
            form.addRow(tr("IP:PORT (UDP)"), self.udp)
        form.addRow(tr("Addresses or networks, every port (--allow-net)"), self.nets)
        # What later versions of sandbox-ai can change during the run: shown only where the installed one can.
        self.domains = QLineEdit()
        self.domains.setPlaceholderText("example.org example.net")
        self.domains.setToolTip(safe_tooltip(tr("Domains separated by commas or spaces: each one and every name below it "
                                                "(--allow-domain: the name and *.DOMAIN in one; not for shared "
                                                "hosting such as github.io, nor public suffixes such as co.uk).")))
        if "--allow-domain" in self.supported:
            form.addRow(tr("Domains with every name below (TCP/443)"), self.domains)
        self.host_ports = QLineEdit()
        self.host_ports.setPlaceholderText("3000 11434")
        self.host_ports.setToolTip(safe_tooltip(tr("Ports on this computer's loopback (a local Git server, an LLM "
                                                   "server), reached through a relay that only you start; separated "
                                                   "by commas or spaces")))
        self.dns = QCheckBox(tr("Real DNS lookups (each one logged; addresses stay closed)"))
        self.dns.setToolTip(safe_tooltip(DNS_ONLY_NOTE()))
        self.nameservers = QLineEdit()
        self.nameservers.setPlaceholderText("192.0.2.53 192.0.2.54")
        self.nameservers.setToolTip(safe_tooltip(tr("Resolvers instead of the defaults (--nameserver; implies real "
                                                    "DNS), separated by commas or spaces")))
        self.keep = QCheckBox(tr("Keep it for later starts (into the project's .sandbox-ai.json)"))
        self.keep.setToolTip(safe_tooltip(tr("Also keep them for later starts: the options go into the project's "
                                             ".sandbox-ai.json, only while that file is exactly what you trusted "
                                             "(the new file is trusted at once); logins are kept as references, "
                                             "never as tokens (net allow --keep)")))
        if "--allow-host-port" in self.supported:
            form.addRow(tr("Ports on this computer"), self.host_ports)
        if "--dns" in self.supported:
            form.addRow(tr("DNS"), self.dns)
        if "--nameserver" in self.supported:
            form.addRow(tr("Nameservers"), self.nameservers)
        self.presets = {}
        if presets:  # --allow-github ...: a fixed set of names each (TCP/443); "preset" is a start template
            form.addRow(plain_label(tr("Host sets (TCP/443)")))
        have = set((current or {}).get("hosts") or ())
        for name, hosts in presets.items():
            box = QCheckBox(", ".join(hosts)[:80])
            if op == "allow" and hosts and have.issuperset(hosts):  # given already: shown so, never sent again
                box.setChecked(True)
                box.setEnabled(False)
                box.setToolTip(safe_tooltip(tr("allowed already during this run")))
            elif op != "allow" and current is not None and not have.intersection(hosts):  # nothing of it to take back
                box.setEnabled(False)
                box.setToolTip(safe_tooltip(tr("not allowed during this run")))
            form.addRow(f"--allow-{name}", box)
            self.presets[name] = box
        if "--keep" in self.supported:  # net allow only (a revoke keeps nothing)
            form.addRow(tr("Later starts"), self.keep)
        # A Git login or an API key for this run: Credentials › Give to a running sandbox… (the one place for them).
        self.wants_credentials = False
        self.credentials_link = QPushButton(tr("Git login or API key…"))
        self.credentials_link.setToolTip(safe_tooltip(tr(
            "Given from Credentials: Git logins › Give to a running sandbox… (a stored login, or one from a variable, "
            "a secret or a file) and Secrets › Give to a running sandbox… (as an API key). Closes this dialog; what you "
            "typed here is kept.")))
        self.credentials_link.clicked.connect(lambda _=False: self.to_credentials())
        if op == "allow":
            form.addRow(tr("Logins"), self.credentials_link)
        # OK with nothing to send, or half a Git login: said here, the dialog stays (it closed without a word, and a
        # Git login without its token's place was dropped from what was sent)
        self.op = op
        self.problem = plain_label("", role="notice-error")
        self.problem.hide()
        form.addRow(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.checked_accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.draft = None if draft is None else drafts.Draft(self, draft, {
            "hosts": self.hosts, "tcp": self.tcp, "udp": self.udp, "nets": self.nets, "domains": self.domains,
            "host_ports": self.host_ports, "dns": self.dns, "nameservers": self.nameservers, "keep": self.keep,
            **{f"preset:{name}": box for name, box in self.presets.items()}})
        if prefill:  # what the question asks for, over what a draft had (the human chose this question now)
            self.hosts.setText(" ".join(str(value) for value in prefill.get("hosts") or []))
            self.tcp.setText(" ".join(str(value) for value in prefill.get("tcp") or []))
            self.domains.clear()

    def to_credentials(self):
        """Git login or API key…: closed (not sent), the window opens Credentials for this host."""
        self.wants_credentials = True
        self.reject()

    def arguments(self):
        """The options of what was typed: each field's items (separated by commas or spaces, each once) an option
        of their own, which every sandbox-ai version takes."""
        def each(option, field):
            return [t for item in backend.list_items(field.text()) for t in (option, item)]
        args = each("--allow-host", self.hosts)
        if "--allow-domain" in self.supported:
            args += each("--allow-domain", self.domains)
        args += each("--allow-tcp", self.tcp) + each("--allow", self.nets)
        if "--allow-udp" in self.supported:
            args += each("--allow-udp", self.udp)
        args += [f"--allow-{name}" for name, box in self.presets.items() if box.isChecked() and box.isEnabled()]
        if "--allow-host-port" in self.supported:
            args += each("--allow-host-port", self.host_ports)
        if "--dns" in self.supported and self.dns.isChecked():
            args.append("--dns")
        if "--nameserver" in self.supported:
            args += each("--nameserver", self.nameservers)
        return args

    def why_not(self):
        """Why OK cannot send this yet ("": it can): nothing typed or chosen."""
        if not self.arguments():
            return tr("Type or tick what to allow first.") if self.op == "allow" else \
                tr("Type or tick what to take back first.")
        return ""

    def checked_accept(self):
        why = self.why_not()
        if why:
            self.problem.setText(why)
            self.problem.show()
            return
        self.accept()

    def kept(self):
        """Whether what is allowed is also kept for later starts (net allow --keep)."""
        return "--keep" in self.supported and self.keep.isChecked()


def metadata_risks(arguments):
    """The warnings of ARGUMENTS (net allow's: --allow-net/--allow NETWORK, --allow-tcp ADDRESS:PORT, each one or
    more items) that name a cloud's metadata service or a network that holds one: sandbox-ai opens it as you name it
    and says what it hands the sandbox (the user, 2026-12-28: the human decides) - so does this question."""
    found = []
    for option, value in zip(arguments, arguments[1:]):
        for item in backend.list_items(value) if option in ("--allow", "--allow-net", "--allow-tcp") else []:
            if option == "--allow-tcp" and backend.metadata_target(item):
                found.append(tr("Warning: {target} is a cloud's metadata service: the sandbox can take this host's "
                                "cloud credentials there (its instance role, tokens).", target=printable(item)))
            elif option != "--allow-tcp" and backend.metadata_held(item):
                found.append(tr("Warning: {target} holds a cloud's metadata service: the sandbox can take this host's "
                                "cloud credentials there (its instance role, tokens).", target=printable(item)))
    return found


def DNS_ONLY_NOTE():  # noqa: N802 - a text, translated when said
    """What allowing real DNS does and does not open (user 2026-12-10: "Auflösen freigeben", yet the agent said it did
    not work): names resolve, nothing else opens."""
    return tr("Real DNS lookups only: the agent's lookups of any name are answered. The addresses they give stay closed: "
              "its connection to one is asked about on the Approvals page like any other, or allow the name itself "
              "under Host names (HTTPS, port 443).")


DEVICE_EXAMPLE = "/dev/..."  # the same in every language


class DeviceDialog(QDialog):
    """A device for a running sandbox: the devices its host has (SCANNED: `devices scan` there, device_picker) grouped
    by kind with readable names - those the run has (LISTING: `devices list` of the run), refused ones and a GPU kind
    (--gpu cannot change while it runs) greyed out with why -, then this machine's other devices under /dev
    (CANDIDATES), refused ones greyed out with the launcher's reason, warned ones with what they expose; those ADDED
    during the run already greyed out and listed above (`devices list` of the run's host, read as the dialog opens); or
    a path typed in (DRAFT: kept until sent, drafts.py). PROBLEM: why the host's devices could not be read (said in a
    line: a path may still be typed)."""

    GPU_ROLE = Qt.ItemDataRole.UserRole + 1

    def __init__(self, parent, candidates, title=None, added=None, draft=None, scanned=None, listing=None,
                 problem=None, host="local", restart=False):
        """RESTART: the start is a session that can be restarted with an option - a GPU kind can then be chosen
        (gpu(): the caller asks the one restart question, restart_question; audit r4 P8: it was greyed "set it on the
        part and start again")."""
        super().__init__(parent)
        self.setWindowTitle(title or tr("Add device"))
        layout = QVBoxLayout(self)
        self.list = QListWidget()
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(DEVICE_EXAMPLE)
        added = [str(path) for path in added or ()]
        self.given = plain_label(tr("Added during this run already: {list}", list=", ".join(map(printable, added)))
                                 if added else "", role="notice", selectable=True)
        self.given.setVisible(bool(added))
        scanned = list(scanned or [])
        values, nodes = DP.held(listing or [])
        detected = set()
        for kind in DP.KINDS:
            entries = [entry for entry in scanned if entry["kind"] == kind]
            if entries:
                self.header(tr(DP.TITLES[kind]))
            for entry in entries:
                detected.update(entry["nodes"])
                have = DP.has(entry, values, nodes)
                gpu = entry["option"] == "--gpu" and not entry["refused"] and not have
                why = entry["refused"] and tr("sandbox-ai refuses it: {why}", why=entry["refused"]) or \
                    (have and tr("added already during this run")) or \
                    (gpu and not restart and tr("--gpu cannot change while it runs: set it on the part and "
                                                "start again"))
                shown = entry["label"] + (f"  ({tr('refused')})" if entry["refused"] else
                                          f"  ({tr('added already')})" if have else
                                          f"  ({tr('restart needed')})" if entry["option"] == "--gpu" else
                                          f"  ({entry['note']})" if entry.get("note") else "")
                item = QListWidgetItem(shown)
                item.setData(Qt.ItemDataRole.UserRole, entry["value"])
                item.setToolTip(safe_tooltip(why or (tr(
                    "--gpu cannot change while it runs: choosing it restarts the session with it (asked first)")
                    if gpu else entry["value"])))
                if gpu and not why:
                    item.setData(self.GPU_ROLE, entry["value"])
                if why:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled & ~Qt.ItemFlag.ItemIsSelectable)
                self.list.addItem(item)
        candidates = [c for c in candidates if c[0] not in detected and c[0] not in values]
        if candidates and scanned:
            self.header(tr("Other devices under /dev"))
        self.problem = plain_label(DP.note(host, scanned, problem) if problem is not None or (scanned == [] and
                                                                                               not candidates) else "",
                                   role="secondary", selectable=True)
        self.problem.setVisible(bool(self.problem.text()))
        for path, why, note in candidates:
            have = path in added
            item = QListWidgetItem(path + (f"  ({tr('refused')}: {why})" if why else
                                           f"  ({tr('added already')})" if have else f"  ({note})" if note else ""))
            item.setData(Qt.ItemDataRole.UserRole, path)
            if why or have:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled & ~Qt.ItemFlag.ItemIsSelectable)
                item.setToolTip(safe_tooltip(tr("sandbox-ai refuses it: {why}", why=why) if why else
                                             tr("added already during this run")))
            self.list.addItem(item)
        self.list.itemSelectionChanged.connect(lambda: self.edit.setText(
            self.list.currentItem().data(Qt.ItemDataRole.UserRole) if self.list.currentItem() else self.edit.text()))
        layout.addWidget(plain_label(tr("Devices weaken the isolation: a service on the host reached through a host "
                                        "port is safer. Refused devices are greyed out.")))
        layout.addWidget(self.given)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.problem)
        self.list.setVisible(self.list.count() > 0)  # (nothing detected, the host not read: typed in)
        layout.addWidget(self.edit)
        # OK with nothing chosen or typed: said here, the dialog stays (it closed without a word)
        self.missing = plain_label(tr("Choose a device in the list or type its path first (a path under /dev/, or "
                                      "usb:VENDOR:PRODUCT[:SERIAL])."), role="notice-error")
        self.missing.hide()
        layout.addWidget(self.missing)
        self.edit.textChanged.connect(lambda _="": self.missing.hide())
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(lambda: self.accept() if self.path() else self.missing.show())
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(560, 480)
        self.draft = None if draft is None else drafts.Draft(self, draft, {"path": self.edit})

    def header(self, text):
        """A group's name in the list: a line that cannot be chosen."""
        item = QListWidgetItem(text)
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        font = item.font()
        font.setBold(True)
        item.setFont(font)
        self.list.addItem(item)

    def path(self):
        return self.edit.text().strip()

    def gpu(self):
        """The GPU kind chosen in the list (nvidia, rocm), or None: not a device to add - the session restarts with
        --gpu KIND."""
        item = self.list.currentItem()
        kind = item.data(self.GPU_ROLE) if item is not None else None
        return kind if isinstance(kind, str) and kind and self.path() == kind else None


class AddedList(QListWidget):
    """What a run got already, one line each: read-only, at most ADDED_ROWS rows high (then it scrolls)."""
    ADDED_ROWS = 4.5

    def __init__(self, lines=()):
        super().__init__()
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.addItems([str(line) for line in lines])
        row = self.sizeHintForRow(0) if self.count() else 0
        row = max(row, self.fontMetrics().height() + 4)
        shown = min(float(self.count()), self.ADDED_ROWS)
        self.setFixedHeight(int(row * max(shown, 1)) + 2 * self.frameWidth() + 2)

    def text(self):
        return "\n".join(self.item(index).text() for index in range(self.count()))


class WorkspaceDialog(QDialog):
    """A host folder or a single file for a running sandbox (sandbox-ai workspace add): the path, a name under
    /workspaces (optional; checked as sandbox-ai checks --name), read-only or not. For a sandbox on another HOST the
    path is that host's: chosen from its folders (remote_chooser), never from this computer's. ADDED: the workspaces
    added during the run already (`workspace list` of its host, read as the dialog opens: listed above). DRAFT: what
    was typed and not sent is kept until sent (drafts.py)."""

    def __init__(self, parent, run, host="local", added=None, draft=None):
        super().__init__(parent)
        self.host = host
        remote = host != "local"
        self.setWindowTitle(tr("Add workspace to {run} on {host}", run=printable(run), host=printable(host)) if remote
                            else tr("Add workspace to {run}", run=printable(run)))
        form = QFormLayout(self)
        added = [entry for entry in added or () if isinstance(entry, dict)]
        # What it got during this run: a list of its own under a heading, at most ADDED_ROWS rows high - it scrolls,
        # the window never grows with it (user 2026-12-28: "das Fenster zu klein wenn man schon mehrere Ordner
        # hinzugefügt hat").
        self.given = AddedList([workspace_label(entry) for entry in added])
        self.given.setAccessibleName(tr("Already added"))
        self.given_heading = plain_label(tr("Already added"), role="secondary")
        form.addRow(self.given_heading)
        form.addRow(self.given)
        for widget in (self.given_heading, self.given):
            widget.setVisible(bool(added))
        self.added_paths = {str(entry.get(key)) for entry in added for key in ("host", "remote") if entry.get(key)}
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(tr("/path/to/a/folder or /path/to/a/file or sshfs://user@machine/path"))
        self.edit.setAccessibleName(tr("Folder or file"))
        row = QHBoxLayout()
        row.addWidget(self.edit, 1)
        self.browse_buttons = []
        for text, slot in ((tr("Folder…"), self.browse), (tr("File…"), self.browse_file)):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, s=slot: s())
            if remote:
                button.setToolTip(safe_tooltip(tr("Lists the folders of {host}", host=printable(host))))
            row.addWidget(button)
            self.browse_buttons.append(button)
        # A folder of another machine (sshfs://...), built from its parts: the start's host mounts it with sshfs.
        self.remote_button = QPushButton(tr("Other machine…"))
        self.remote_button.setToolTip(tr("A folder of another machine (sshfs://user@machine/path): the start's host "
                                         "mounts it with sshfs, the agent gets only the files"))
        self.remote_button.clicked.connect(lambda _=False: self.choose_remote())
        row.addWidget(self.remote_button)
        form.addRow(tr("Folder or file on {host}", host=printable(host)) if remote else tr("Folder or file"), row)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(tr("its own name"))
        self.name_edit.setToolTip(tr("At /workspaces/NAME: 1-64 letters, digits, _ . -, starting with a letter or "
                                     "digit (sandbox-ai workspace add --name); empty: the folder's or file's name"))
        self.name_edit.setAccessibleName(tr("Name under /workspaces"))
        self.name_edit.textChanged.connect(lambda _="": self.check())
        form.addRow(tr("Name under /workspaces"), self.name_edit)
        self.read_only = QCheckBox(tr("Read-only (the agent cannot change it)"))
        form.addRow("", self.read_only)
        self.problem = plain_label(role="notice-warn", selectable=True)
        self.problem.hide()
        form.addRow(self.problem)
        # A folder of another machine (sshfs://): what it means, under the field (its host mounts it with sshfs).
        self.remote_note = plain_label(role="notice-warn", selectable=True)
        self.remote_note.hide()
        form.addRow(self.remote_note)
        self.edit.textChanged.connect(lambda _="": self.check())
        self.read_only.toggled.connect(lambda _=False: self.check())
        form.addRow(explanation(tr("It appears at /workspaces/NAME until the sandbox ends; a session keeps a folder "
                                   "for its next start (unless read-only), a file only for this run. It is checked "
                                   "as at a start: private places, package stores and what the policy forbids are "
                                   "refused.")))
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.checked_accept)
        self.buttons.rejected.connect(self.reject)
        form.addRow(self.buttons)
        self.resize(560, 0)
        self.draft = None if draft is None else drafts.Draft(self, draft, {
            "path": self.edit, "name": self.name_edit, "read_only": self.read_only})
        if self.directory() in self.added_paths:
            # (a draft that holds a folder the run has by now - added since, from here or elsewhere: no draft of it)
            self.edit.clear()
            self.name_edit.clear()
            if self.draft is not None:
                self.draft.empty()

    def browse(self):
        path = RC.choose_folder(self, self.host, tr("Folder for the sandbox"), key="workspace",
                                start=self.directory())
        if path:
            self.edit.setText(path)

    def browse_file(self):
        path = RC.choose_file(self, self.host, tr("File for the sandbox"), key="workspace-file",
                              start=self.directory())
        if path:
            self.edit.setText(path)

    def choose_remote(self):
        """A folder of another machine (sshfs://...), built from its parts (remote_source.RemoteSourceDialog)."""
        from . import remote_source
        dialog = remote_source.RemoteSourceDialog(self, self.directory())
        if widgets.exec_dropped(dialog) == QDialog.DialogCode.Accepted:
            self.edit.setText(dialog.source())

    def check(self):
        """A name sandbox-ai would refuse is said at once, and OK waits for a good one; a folder of another machine
        is said with what it means (and a source sandbox-ai would refuse with why)."""
        from . import remote_source
        name = self.name()
        bad = bool(name) and not backend.valid_workspace_name(name)
        problem = tr("A name is 1-64 letters, digits, _ . -, starting with a letter or digit.") if bad else ""
        value = self.directory()
        note = ""
        if remote_source.is_remote(value):
            try:
                remote_source.parse(value)
                note = remote_source.warning(value, self.read_only.isChecked())
            except ValueError as exc:
                problem, bad = str(exc), True
        self.problem.setText(problem)
        self.problem.setVisible(bool(problem))
        self.remote_note.setText(note)
        self.remote_note.setVisible(bool(note))
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(not bad)

    def checked_accept(self):
        """OK: with the folder left empty it says what to choose and stays (it closed without a word)."""
        if not self.directory():
            self.problem.setText(tr("Choose or type a folder or file first (Folder…, File… or Other machine…)."))
            self.problem.show()
            return
        self.accept()

    def directory(self):
        return self.edit.text().strip()

    def name(self):
        return self.name_edit.text().strip()


HELPER_TITLES = {"claude": "Claude Code", "codex": "Codex", "opencode": "OpenCode", "hermes": "Hermes Agent",
                 "dsh": "DeepSeek Harness", "qwen": "Qwen Code", "goose": "Goose", "openhands": "OpenHands", "nanobot": "nanobot", "letta": "Letta Code",
                 "opencode2": "OpenCode 2",
                 "pi": "Pi", "omp": "oh-my-pi", "vibe": "Mistral Vibe", "zcode": "ZCode"}


COPY_CHOICE = "copy:"  # LiveMcpDialog's choice of a server of another host (its data)
CATALOG_CHOICE = "catalog:"  # LiveMcpDialog's choice of a server of the host's catalogs, added there first (audit 5 F12)


def blocked_copy(result):
    """Whether `mcp copy --json` RESULT says something stood in the way (nothing was copied then)."""
    return any(isinstance(plan, dict) and plan.get("problems") for plan in (result or {}).get("servers") or [])


class LiveMcpDialog(QDialog):
    """Add MCP server…: a server defined on the start's HOST (SERVERS: [(name, status)] of `sandbox-ai mcp list`
    there) or another agent as a helper (any agent sandbox-ai starts), into the running sandbox of START now (sandbox-ai
    mcp attach … --live) and kept for its later starts. PROBLEM: why the servers could not be read. ATTACHED: the
    servers the start reaches now (its rows' mcp_servers / mcp_running): listed above, greyed in the choice - opened
    again, the dialog shows what was attached before."""

    def __init__(self, parent, start, host=LOCAL, servers=(), agent="", problem=None, attached=()):
        super().__init__(parent)
        self.setWindowTitle(tr("Add MCP server to {start} on {host}", start=printable(start), host=printable(host))
                            if host != LOCAL else tr("Add MCP server to {start}", start=printable(start)))
        form = QFormLayout(self)
        attached = [str(name) for name in attached or ()]
        self.given = plain_label(tr("It reaches these already: {list}", list=", ".join(
            tr("{agent} as a helper ({name})", agent=HELPER_TITLES[backend.helper_of(name)], name=printable(name))
            if backend.helper_of(name) in HELPER_TITLES else printable(name) for name in attached))
            if attached else "", role="notice", selectable=True)
        form.addRow(self.given)
        self.given.setVisible(bool(attached))
        self.choice = QComboBox()
        self.choice.setAccessibleName(tr("MCP server"))
        for name, status in servers:
            if re.fullmatch(backend.MCP_NAME, str(name)) and not backend.helper_of(name):
                have = name in attached
                self.choice.addItem(printable(f"{name} ({tr('attached already')})" if have else
                                              f"{name} ({status})" if status else name), "server:" + name)
                if have:  # never offered as new
                    widgets.set_row_enabled(self.choice, self.choice.count() - 1, False)
                    widgets.set_row_tip(self.choice, self.choice.count() - 1,
                                        tr("It reaches it already: Remove MCP server… takes it back"))
        # A server of the host's catalogs not added there yet: chosen next, added, then attached (audit 5 F12: the list
        # had only the servers added already)
        self.choice.addItem(tr("From the catalog…"), CATALOG_CHOICE)
        self.choice.setItemData(self.choice.count() - 1, tr("A server of the catalogs there, added first, then "
                                                            "attached"), Qt.ItemDataRole.ToolTipRole)
        # A server of another host, copied here first (sandbox-ai mcp copy: checked, then asked) - what a host without
        # servers of its own offers (reported on coding-101)
        self.choice.addItem(tr("From another host…"), COPY_CHOICE)
        self.choice.setItemData(self.choice.count() - 1, tr("A server of another host, copied to this one first: what "
                                                            "it takes is checked and shown before anything is copied"),
                                Qt.ItemDataRole.ToolTipRole)
        for helper in backend.LIVE_HELPERS:
            self.choice.addItem(tr("{agent} as a helper", agent=HELPER_TITLES[helper]), "helper:" + helper)
        first = next((index for index in range(self.choice.count()) if widgets.row_enabled(self.choice, index)), 0)
        self.choice.setCurrentIndex(first)
        self.choice.setToolTip(tr("A server of sandbox-ai mcp list there, or another agent as a helper (an MCP "
                                  "server in a sandbox of its own on the same main workspace)"))
        form.addRow(tr("MCP server"), self.choice)
        # What the server has as /work for this start (--mcp-mount NAME:/work=...): the server's own (the exchange
        # folder), the exchange folder, an empty one only it sees, the project, or a folder of yours - for a server only
        self.folder = MF.WorkFolderRow("")
        self.folder.set_host(host)  # (… lists the folders of the start's host)
        self.folder.setToolTip(safe_tooltip(tr("What the server has as /work in this start: its own (by default the "
                                               "exchange folder: empty, you have it as /mcp/NAME in the sandbox), an "
                                               "empty folder only it sees, the project, or a folder of yours")))
        form.addRow(tr("Its /work"), self.folder)
        self.choice.currentIndexChanged.connect(self.show_folder)
        self.show_folder()
        if problem:
            form.addRow(plain_label(tr("The servers there could not be read: {error}", error=printable_text(problem)[:300]),
                                    role="notice-warn"))
        how = {"claude": tr("Claude Code finds it in /mcp; if it is not listed there, restart the agent."),
               "codex": tr("Codex reads its MCP servers when it starts: restart the agent to use it."),
               "opencode": tr("OpenCode reads its MCP servers when it starts: restart the agent to use it.")}
        form.addRow(explanation(tr("It is opened in the running sandbox now, without a restart, and kept for its "
                                   "later starts.")))
        if agent in how:  # (what to do for the agent to use it: always shown)
            form.addRow(plain_label(how[agent], role="secondary"))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.resize(520, 0)

    def value(self):
        """("server", NAME), ("helper", AGENT), ("catalog", ""): a server of the catalogs there, or ("copy", ""): a
        server of another host."""
        kind, _, value = str(self.choice.currentData() or "").partition(":")
        return kind, value

    def show_folder(self, _index=0):
        """The /work row is for a server of the list (a helper is an agent, a copy is chosen on its own)."""
        shown = self.value()[0] == "server"
        self.folder.setVisible(shown)
        form = self.layout()
        label = form.labelForField(self.folder) if hasattr(form, "labelForField") else None
        if label is not None:
            label.setVisible(shown)

    def folder_value(self):
        """The server's /work as chosen (WorkFolderRow.value: "" its own, exchange, empty, workspace:ro, /folder:rw); ""
        for what is no server."""
        return self.folder.value() if self.value()[0] == "server" else ""


def workspace_label(entry):
    """An added workspace in one line: where it is in the sandbox, from where on its host, a file or a folder, named
    with --name, read-only (`sandbox-ai workspace list --json`'s kind, named, mode)."""
    marks = [tr("file") if entry.get("kind") == "file" else tr("folder")]
    if entry.get("named"):
        marks.append(tr("named"))
    if entry.get("mode") == "ro":
        marks.append(tr("read-only"))
    if entry.get("remote"):
        marks.append(tr("sshfs"))
    return f"{printable(entry.get('sandbox'))} ← {printable(entry.get('remote') or entry.get('host'))} " \
           f"({', '.join(marks)})"


def size_text(size):
    """A size in bytes as sandbox-ai's --memory takes it (8g, 512m, ...)."""
    for suffix, shift in (("t", 40), ("g", 30), ("m", 20), ("k", 10)):
        if size >= 1 << shift and size % (1 << shift) == 0:
            return f"{size >> shift}{suffix}"
    return str(size)


def limit_texts(current):
    """{"memory", "swap", "cpus", "pids"} as the limits dialog shows them ("" for none; swap "0": no swap allowed)
    from limits_shown()."""
    current = current or {}
    cpus, swap = current.get("cpus"), current.get("swap")
    return {"memory": size_text(current["memory"]) if current.get("memory") else "",
            "swap": size_text(swap) if isinstance(swap, int) and not isinstance(swap, bool) and swap >= 0 else "",
            "cpus": "" if not cpus else str(int(cpus)) if float(cpus).is_integer() else f"{cpus:g}",
            "pids": str(current["pids"]) if current.get("pids") else ""}


class LimitsDialog(QDialog):
    """The limits of a running sandbox for the rest of its run, filled with what they are now (CURRENT, from
    `sandbox-ai limits RUN --show --json`; None: not known, NOTE says why)."""

    def __init__(self, parent, run, host="local", current=None, note=None, suggested=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Limits of {run} on {host}", run=printable(run), host=printable(host)) if host != "local"
                            else tr("Limits of {run}", run=printable(run)))
        form = QFormLayout(self)
        form.addRow(explanation(tr("For the rest of the run; empty: unchanged, none: no limit.")))
        self.memory, self.swap, self.cpus, self.pids = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        for label, edit in ((tr("Memory (e.g. 8g)"), self.memory), (tr("Swap (e.g. 2g; 0: none)"), self.swap),
                            (tr("CPUs (e.g. 2 or 1.5)"), self.cpus), (tr("Processes"), self.pids)):
            form.addRow(label, edit)
        self.swap.setToolTip(tr("The swap it may use beside its memory (sandbox-ai limits --swap). Left empty, a new "
                                "memory limit brings as much swap, unless it has a swap of its own."))
        self.initial = limit_texts(current) if current is not None else {"memory": "", "swap": "", "cpus": "",
                                                                          "pids": ""}
        if current is not None and current.get("swap_used"):
            form.addRow(plain_label(tr("Swap in use now: {size}.", size=size_text(current["swap_used"])),
                                    role="secondary"))
        for key, edit in (("memory", self.memory), ("swap", self.swap), ("cpus", self.cpus), ("pids", self.pids)):
            edit.setText(self.initial[key])
            # A field emptied keeps its limit: the field says so ("none" removes it, asked first).
            edit.setPlaceholderText(tr("none") if current is not None and not self.initial[key] else
                                    tr("unchanged (none: no limit)"))
            edit.textChanged.connect(lambda _="": self.show_unchanged())
            if (suggested or {}).get(key):  # (Raise limit… of a start at its limits: the suggestion, yours to change)
                edit.setText(str(suggested[key]))
        self.unchanged = plain_label(role="secondary")
        form.addRow(self.unchanged)
        if current is not None and current.get("memory_high"):
            form.addRow(plain_label(tr("Memory pressure from {size} on (memory.high): set at the start.",
                                       size=size_text(current["memory_high"])), role="secondary"))
        if note:
            form.addRow(plain_label(note, role="secondary"))
        # Kept for its later starts (limits --keep, 0.2.92): checked by default - new limits are meant to stay; only
        # where it has a kept start (its sandbox-ai says so: "keep"), else greyed out with why.
        self.keep = QCheckBox(tr("Keep for later starts"))
        known = bool((current or {}).get("keep"))
        keepable = known or current is None and host == "local"
        # (its limits not read: whether it has a kept start is not known either - offered, not ticked: a run without
        # one refuses the whole change with --keep, "nothing to keep them in", and nothing was changed; review 092 app1)
        self.keep.setChecked(known)
        set_enabled(self.keep, keepable, tr("It has no kept start to keep them in (a task, or started with --no-keep), "
                                            "or its sandbox-ai is older") if not keepable else None,
                    tr("Its next start, restart and resume get these limits too (sandbox-ai limits --keep)"))
        form.addRow(self.keep)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def keep_value(self):
        """Whether the change is kept for its later starts too (--keep)."""
        return self.keep.isEnabled() and self.keep.isChecked()

    def edits(self):
        return (("memory", tr("memory"), self.memory), ("cpus", tr("CPUs"), self.cpus), ("pids", tr("processes"),
                                                                                           self.pids))

    def values(self):
        """What to change of memory, CPUs and processes: a value as it was shown is left out (empty: unchanged).
        The swap: swap_value."""
        return tuple("" if edit.text().strip() == self.initial[key] else edit.text().strip()
                     for key, _, edit in self.edits())

    def swap_value(self):
        """The swap to set ("" unchanged; 0: no swap; none: no limit), as values() says the others."""
        text = self.swap.text().strip()
        return "" if text == self.initial["swap"] else text

    def cleared(self):
        """The limits whose field was emptied: they stay as they are (only "none" removes one)."""
        return [label for key, label, edit in (*self.edits(), ("swap", tr("swap"), self.swap))
                if self.initial[key] and not edit.text().strip()]

    def show_unchanged(self):
        cleared = self.cleared()
        self.unchanged.setText(tr("Unchanged: {limits} (an empty field keeps its limit; none removes it).",
                                  limits=", ".join(cleared)) if cleared else "")


class ResumeDialog(QDialog):
    """Resume with…: a kept start started again with workspaces, mounts and MCP servers added (kept for its later
    starts), a running one restarted (`sandbox-ai resume --workspace … --mount … --mcp … [--restart] NAME`). The paths
    are those of the start's HOST: typed in there, chosen from this computer's only for this machine."""

    def __init__(self, parent, name, host=LOCAL, running=False, servers=(), draft=None, start=None):
        super().__init__(parent)
        # START: (agent, launcher options, agent arguments) the session was created with, when they are known - "On the
        # Start page…" shows them there with what is added here (to_start: chosen instead of OK).
        self.start, self.to_start = start, False
        self.setWindowTitle(tr("Resume {name} with…", name=printable(name)) if host == LOCAL else
                            tr("Resume {name} on {host} with…", name=printable(name), host=printable(host)))
        form = QFormLayout(self)
        if host != LOCAL:
            form.addRow(explanation(tr("Paths on {host}: chosen from {host}'s folders (over SSH).",
                                       host=printable(host))))
        self.workspaces = ListField(path=True)
        self.workspaces.set_host(host)
        self.workspaces.setToolTip(tr("Folders added at /workspaces/<name>, one per line (--workspace)"))
        form.addRow(tr("Workspaces"), self.workspaces)
        # Each folder a row (the folder of the start's host, where the sandbox sees it, writable or not): never a
        # line of SOURCE:DESTINATION:MODE to type, and a folder of another machine (sshfs://...) as well.
        self.mounts = MountRows(host)
        self.mounts.setToolTip(tr("Folders the sandbox gets besides its workspaces (--mount), read-only unless the "
                                  "agent may change them; a folder of another machine is typed as sshfs://..."))
        form.addRow(tr("Mounts"), self.mounts)
        self.servers = QLineEdit()
        self.servers.setPlaceholderText(tr("names, separated by spaces (sandbox-ai mcp list)"))
        form.addRow(tr("MCP servers"), self.servers)
        if servers:
            form.addRow("", plain_label(tr("Defined: {list}", list=printable(", ".join(servers))), role="secondary"))
        self.options = QLineEdit()
        self.options.setPlaceholderText(tr("launcher options, e.g. --gui --cpus 4 --allow-host docs.example.org"))
        self.options.setToolTip(tr("An option with one value (--cpus, --memory, --gui, --mode …) replaces the saved "
                                   "one, a list option (--allow-host, --env, --rules …) adds its value; checked as a "
                                   "new start (sandbox-ai resume NAME OPTIONS)"))
        form.addRow(tr("Other options"), self.options)
        self.dropped = QLineEdit()
        self.dropped.setPlaceholderText(tr("options to take out, e.g. gui allow-host=example.org"))
        self.dropped.setToolTip(tr("Every value of an option, or one with =VALUE, taken out of its saved options "
                                   "(--drop-option)"))
        form.addRow(tr("Take out"), self.dropped)
        self.restart = QCheckBox(tr("Restart it now if it runs (the agent continues its conversation)"))
        self.restart.setChecked(running)
        form.addRow(self.restart)
        form.addRow(explanation(tr("What is added or changed here is kept for its later starts.")))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        # The whole start on the Board page - as a board, or as fields and its command line: every option of the
        # session with what is added here, to look at, change and start as a new start (the session itself is not
        # changed: that is this dialog's OK).
        self.start_button = buttons.addButton(tr("On the Board page…"), QDialogButtonBox.ButtonRole.ActionRole)
        self.start_button.setAutoDefault(False)
        set_enabled(self.start_button, start is not None, tr(
            "The options this session was created with are not known here (its host did not say them, or it was "
            "made by an older sandbox-ai)"), tr(
            "Show this session's whole start on the Board page, with what is added here: as a board or as fields "
            "and its command line, to look at, change and start as a new start. The session itself is not changed "
            "(only OK does that); Take out is not applied there."))
        self.start_button.clicked.connect(lambda _=False: self.show_on_start())
        form.addRow(buttons)
        # What was typed and not sent (Cancel, a "no", a refusal): filled in again for this start (drafts.py); the
        # restart is chosen anew each time (it follows whether the start runs).
        self.draft = None if draft is None else drafts.Draft(self, draft, {
            "workspaces": self.workspaces.edit, "mounts": self.mounts, "servers": self.servers,
            "options": self.options, "dropped": self.dropped})

    def show_on_start(self):
        """On the Board page…: the dialog closes without resuming; its caller shows start_line() on the Board page."""
        self.to_start = True
        self.reject()

    def start_line(self):
        """(agent, launcher options, agent arguments) of the session's start with what is added here: its options,
        then the workspaces, mounts, MCP servers and other options of the dialog. ValueError: as values() and
        changed_options()."""
        agent, options, arguments = self.start
        workspaces, mounts, servers, _ = self.values()
        added, _ = self.changed_options()
        argv = [str(option) for option in options]
        argv += [token for folder in workspaces for token in ("--workspace", folder)]
        argv += [token for source, destination, mode in mounts for token in ("--mount", f"{source}:{destination}:{mode}")]
        argv += [token for server in servers for token in ("--mcp", server)]
        return agent, argv + added, [str(argument) for argument in arguments]

    def changed_options(self):
        """(options, options taken out) as typed (words as a shell splits them). ValueError: quotes not closed."""
        try:
            return shlex.split(self.options.text()), shlex.split(self.dropped.text())
        except ValueError as exc:
            raise ValueError(tr("Other options: {error}", error=printable_text(exc))) from None

    def values(self):
        """(workspaces, [(source, destination, mode)], servers, restart). ValueError: a folder row half filled
        (MountRows). The other options: changed_options()."""
        return self.workspaces.value(), self.mounts.value(), self.servers.text().split(), self.restart.isChecked()
