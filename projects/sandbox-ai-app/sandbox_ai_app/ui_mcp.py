"""The MCP page and its dialogs: add, start and attach a server."""
from __future__ import annotations

import contextlib
import json
import re
import time

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout, QLineEdit, QPlainTextEdit,
    QPushButton, QVBoxLayout, QWidget,
)
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtCore import Qt

from .board_view import HostCombo
from . import (
    applog, backend, l10n, labels, live_fixes, mcp_fields as MF, mcp_remote_view, prerequisites as PREREQ,
    remote_chooser as RC,
    said_fix, stop_keep, theme, widgets,
)
from .widgets import (
    explanation, flow, MessageText, outcome, plain_label, report_each, run_each, safe_tooltip, selected,
    set_enabled, several, table,
)
from .name_fields import NameField
from .host_choice import follow_note, on_host
from .files import printable, printable_text
from .i18n import tr
from .lazy import lazy

from .ui_common import alive, LOCAL
from .ui_dialogs import blocked_copy
from .ui_options import PathField
from .ui_hooks import ask_first, background, confirm, fill, inform, report, short_notice, warn

lazy(globals(), "McpCopyDialog", ".mcp_copy_view")
lazy(globals(), "copy_question", ".mcp_copy_view")


class AddServerDialog(QDialog):
    """Add a catalog entry (sandbox-ai mcp add): its name for --mcp, folders, variables, network, limits, and how it
    is taken - an extra catalog, without pulling, its backend, unsigned, behind a VPN. An entry this machine's catalog
    module read names its mounts and variables; one listed by another host's `mcp catalog` gets them typed in (paths
    of that HOST)."""

    def __init__(self, parent, entry, host=LOCAL, catalog=""):
        super().__init__(parent)
        self.entry, self.host, self.catalog = entry, host, catalog
        self.setWindowTitle(tr("Add {name}", name=entry.get("name")) if host == LOCAL else
                            tr("Add {name} on {host}", name=entry.get("name"), host=printable(host)))
        form = QFormLayout(self)
        description = plain_label(entry.get("description", "") or entry.get("title", ""))
        form.addRow(description)
        if (entry.get("terms") or {}).get("build_only"):
            # (no image is published, by its license: Add builds it here after the terms are accepted - said before)
            fill = {"name": printable(entry.get("name")), "terms": printable(entry["terms"].get("name")),
                    "url": printable(entry["terms"].get("url"))}
            form.addRow(plain_label(tr(
                "No image of {name} is published (its license forbids it): Add builds it on this computer from its "
                "source after you accept the {terms} ({url}). That takes minutes and several GB of disk; its "
                "output is in a terminal tab.", **fill) if host == LOCAL else tr(
                "No image of {name} is published (its license forbids it): Add builds it on {host} from its "
                "source after you accept the {terms} ({url}). That takes minutes and several GB of disk; its "
                "output is in a terminal tab.", host=printable(host), **fill),
                role="notice-warn", selectable=True))
        self.local = QLineEdit(entry.get("name", ""))
        form.addRow(tr("Name for --mcp"), self.local)
        self.mounts, self.mount_lines, self.env_line = {}, None, None
        # Another host's entry comes whole (`mcp catalog --json` there): the same fields as this machine's below. Only
        # a host older than 0.1.95 gives its line alone: then the folders are typed in - said plainly, a folder alone
        # taken for the one folder this machine's catalog names for the entry (KNOWN), if it names exactly one.
        self.known_targets = [str(m.get("target")) for m in entry.get("_known_mounts", []) if isinstance(m, dict)
                              and isinstance(m.get("target"), str)]
        if entry.get("_listed"):
            note = tr("The sandbox-ai on {host} is older than 0.1.95: it does not say which folders and variables "
                      "this entry takes. Type each folder as TARGET=FOLDER - TARGET the path inside the server's "
                      "container, FOLDER one of {host} (read-only; FOLDER:rw writable). Update {host} (Hosts › "
                      "Update sandbox-ai) to get the fields instead.", host=printable(host))
            if self.known_targets:
                note += " " + tr("This machine's catalog names its folders: {list}.", list=", ".join(
                    f"{m.get('target')}" + (f" ({tr('required')})" if m.get("required") else "")
                    for m in entry["_known_mounts"]))
            if len(self.known_targets) == 1:
                note += " " + tr("A folder alone is taken for {target}.", target=self.known_targets[0])
            form.addRow(plain_label(note, role="notice-warn", selectable=True))
            self.mount_lines = QPlainTextEdit()
            self.mount_lines.setFixedHeight(52)
            self.mount_lines.setPlaceholderText(tr("one per line: TARGET=FOLDER or TARGET=FOLDER:rw (a folder of "
                                                   "{host})", host=printable(host)))
            form.addRow(tr("Folders"), self.mount_lines)
            self.env_line = QLineEdit()
            self.env_line.setPlaceholderText(tr("variables of the environment there, separated by spaces"))
            form.addRow(tr("Variables"), self.env_line)
        self.mcp = MF.mcp_module(getattr(parent, "sai", None))
        self.mount_reasons = {}
        # Each folder's default (sandbox-ai 0.1.212: `mcp add` needs no --mount): this machine's sandbox-ai says them,
        # another host's in its `mcp catalog --json` ("default", "mode"); an older one has none (a required folder is
        # asked for then, as before).
        self.declared = MF.folder_defaults(self.mcp, entry, host) if not entry.get("_listed") else {}
        if entry.get("mounts") and not entry.get("_listed"):
            form.addRow(explanation((tr("Each row: the server's container sees the folder of this machine in the field "
                                        "at the path its label names (read-only unless writable). Empty: /work is an "
                                        "exchange folder of the session (you have it as /mcp/NAME; copies take disk "
                                        "space), any other path a folder of its own.")
                                     if host == LOCAL else
                                     tr("Each row: the server's container sees the folder of {host} in the field "
                                        "(… chooses one there) at the path its label names (read-only unless "
                                        "writable). Empty: /work is an exchange folder of the session (/mcp/NAME for "
                                        "the agent), any other path a folder of its own.",
                                        host=printable(host)))
                                    if self.declared else
                                    tr("Each folder: on the left the path inside the server's container, in the field "
                                       "the folder on this machine (read-only unless writable; a writable one that is "
                                       "not there yet is created).") if host == LOCAL else
                                    tr("Each folder: on the left the path inside the server's container, in the field "
                                       "a folder of {host} (… chooses one there; read-only unless writable; a writable "
                                       "one that is not there yet is created).", host=printable(host))))
        for mount in entry.get("mounts", []) if not entry.get("_listed") else []:
            field = PathField()
            field.set_host(host)
            target = mount.get("target")
            field.edit.setPlaceholderText(tr("a folder on this machine") if host == LOCAL else
                                          tr("a folder on {host}", host=printable(host)))
            writable = QCheckBox(tr("writable"))
            writable.setChecked((self.declared.get(target) or {}).get("mode") == "rw")
            row = QHBoxLayout()
            if target == "/work" and (self.declared.get(target) or {}).get("default") == "exchange":
                # (the server's /work: the exchange folder, empty, the project or a folder of yours - chosen here)
                self.work = MF.work_chooser(field.edit, writable, controls=[field])
                row.addWidget(self.work)
            row.addWidget(field)
            row.addWidget(writable)
            holder = QWidget()
            holder.setLayout(row)
            form.addRow(MF.folder_label(target, host) + (f" ({tr('required')})" if mount.get("required") else ""),
                        holder)
            if mount.get("description"):  # what the folder is for, as its catalog entry says
                form.addRow("", plain_label(printable(str(mount["description"]))[:300], role="secondary"))
            reason = plain_label(role="notice-error")
            reason.setVisible(False)
            form.addRow("", reason)
            self.mounts[target], self.mount_reasons[target] = (field, writable), reason
            field.changed.connect(lambda t=target: self.check_mount(t))
            writable.toggled.connect(lambda _on, t=target: self.check_mount(t))
            if mount.get("required"):  # (asked for: OK waits for it)
                self.check_mount(target)
        self.show_defaults()
        self.local.textChanged.connect(lambda _text: self.show_defaults())
        # Its variables as its entry declares them (required, a secret, what for): a value that is no secret, your
        # environment or its secret, or a secret chosen - each one not required left out unless given (every one used
        # to be passed, and required: a flag like ALLOW_PRIVATE_TARGETS failed every start where it was not set).
        rows = MF.variable_rows(entry, {}) if not entry.get("_listed") else []
        self.env = MF.VariablesFields(rows, self.mcp) if rows else None
        if self.env is not None:
            self.env.changed.connect(self.update_state)
            form.addRow(tr("Variables"), self.env)
            sai = getattr(parent, "sai", None)
            if sai is not None:
                background(lambda: [name for name, _where in sai.host_secrets(host)[1]], timeout=60,
                           done=lambda names, failed: alive(self.env) and failed is None and
                           self.env.set_secrets(names))
        # Where it reaches: as its entry says (an entry that declares its hosts: only them), or what you choose.
        wanted = entry.get("network", "none")
        if backend.mcp_network(wanted) == "full" and self.mcp is not None and hasattr(self.mcp, "own_target_entry"):
            with contextlib.suppress(Exception):  # (its target is yours: only what you release, as mcp add gives it)
                wanted = "targets" if self.mcp.own_target_entry(entry) else wanted
        hosts = [str(h) for h in entry.get("hosts", []) if isinstance(h, str)] if wanted == "allowlist" else []
        self.network = MF.network_choice(wanted, hosts)
        form.addRow(tr("Network") + (" " + tr("(needs {hosts})", hosts=", ".join(hosts)) if hosts else ""),
                    self.network)
        form.addRow("", MF.lan_warning(self.network))
        form.addRow("", MF.internet_warning(self.network))
        self.tls = MF.tls_check_choice("default", self.network)
        form.addRow(tr("TLS name check"), self.tls)
        # The target named by a variable typed above (GITEA_HOST=...): "Release HOST:PORT, the address you gave it".
        self.given = MF.GivenTargets(self.mcp, str(entry.get("id") or entry.get("name") or ""), entry)
        form.addRow("", self.given)
        self.network.currentIndexChanged.connect(lambda _index: self.update_state())
        # Empty: what the catalog entry recommends, else the defaults (shown in the fields as such).
        recommended = {}
        if self.mcp is not None and isinstance(entry.get("limits"), dict):
            with contextlib.suppress(Exception):
                recommended = self.mcp.recommended_limits(entry)
        defaults = None
        if self.mcp is not None and host == LOCAL and hasattr(self.mcp, "default_limits"):
            with contextlib.suppress(Exception):
                defaults = self.mcp.default_limits({"image": "", **recommended})
        self.limits = MF.LimitsFields(MF.limit_checks(self.mcp), defaults,
                                      default_text=tr("the entry's, else the default"))
        self.limits.changed.connect(self.update_state)
        form.addRow(tr("Limits") + (" " + tr("(its catalog recommends {limits})", limits=", ".join(
            f"{key} {value}" for key, value in recommended.items())) if recommended else ""), self.limits)
        self.engine = QComboBox()
        for text, key in ((tr("default (Podman when it is there)"), ""), ("podman", "podman"), ("bwrap", "bwrap"),
                          ("both", "both")):
            self.engine.addItem(text, key)
        self.engine.setToolTip(tr("Podman (the image), Bubblewrap (the image's rootfs, checked and unpacked) or both"))
        form.addRow(tr("Backend"), self.engine)
        # that host's VPN profiles to choose from, any other name typed
        self.vpn = NameField("vpn", getattr(parent, "sai", None), host,
                             placeholder=tr("a VPN profile (sandbox-ai vpn list); needs the full network"))
        self.vpn.setAccessibleName(tr("VPN"))
        form.addRow(tr("VPN"), self.vpn)
        self.no_pull = QCheckBox(tr("Do not pull the image (it is there already)"))
        form.addRow(self.no_pull)
        signature = (entry.get("_signature") or {}).get("state", "unsigned")
        self.unsigned = QCheckBox(labels.shown(tr("Take it although its catalog is not signed by a trusted key "
                                                  "(--unsigned)")))
        if signature == "bad":
            set_enabled(self.unsigned, False, tr("Its catalog's signature does not verify: sandbox-ai refuses it "
                                                 "anyway."))
        if signature != "good":
            form.addRow(plain_label(tr("Its catalog is not signed by a trusted key (sandbox/mcp-signers): sandbox-ai "
                                       "adds it only with --unsigned.") if signature != "bad" else
                                    tr("Its catalog's signature does not verify: sandbox-ai refuses it."),
                                    role="notice-warn"))
        form.addRow(self.unsigned)
        self.unsigned.setVisible(signature != "good")  # (in the form first: else a window of its own for a moment)
        if catalog:
            form.addRow(tr("Catalog"), plain_label(printable(catalog)))
        self.error = plain_label(role="notice-error", selectable=True)
        self.error.setVisible(False)
        form.addRow(widgets.bounded(self.error, lines=widgets.BOUNDED_LINES))  # (a long list of lines scrolls)
        buttons = self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                                  QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.prefix_name = None
        self.update_state()

    def show_defaults(self):
        """Each empty folder field shows its default (the start's workspace, the folder of the server's own under the
        name for --mcp), as sandbox-ai makes it where it is added."""
        name = self.local.text().strip() or str(self.entry.get("name") or "")
        for target, (field, _writable) in self.mounts.items():
            shown = MF.default_text(self.mcp, self.declared.get(target), name, target, self.host)
            if shown:
                field.edit.setPlaceholderText(shown)

    def check_mount(self, target):
        """The folder of TARGET checked at once (this machine's: mcp.mount_host's rules; another host's at add, there);
        a folder the entry requires and has no default for is asked for - none is filled in for it (never one of this
        machine on a host)."""
        field, writable = self.mounts[target]
        value = field.value().strip()
        required = any(m.get("target") == target and m.get("required") for m in self.entry.get("mounts", [])
                       if isinstance(m, dict)) and target not in self.declared
        if not value:
            reason = (tr("{target} needs a folder of this machine.", target=target) if self.host == LOCAL else
                      tr("{target} needs a folder of {host} (… chooses one there).", target=target,
                         host=printable(self.host))) if required else None
        elif value in backend.MCP_WORK_WORDS:
            reason = None  # (the exchange folder, the empty one, the project: no folder of a machine)
        elif self.host != LOCAL and not (value.startswith("/") or value == "~" or value.startswith("~/")):
            reason = tr("A folder of {host} is an absolute path (/… or ~/…).", host=printable(self.host))
        else:
            reason = MF.mount_reason(self.mcp, target, value, "rw" if writable.isChecked() else "ro") \
                if self.host == LOCAL else None
        self.mount_reasons[target].setText(reason or "")
        self.mount_reasons[target].setVisible(bool(reason))
        MF.mark(field.edit, reason)
        self.update_state()

    def problems(self):
        """Why OK takes nothing yet: a limit or a folder that is not valid."""
        return list(self.limits.problems().values()) + [r.text() for r in self.mount_reasons.values() if r.text()] \
            + (list(self.env.problems().values()) if getattr(self, "env", None) is not None else [])

    def update_state(self):
        if hasattr(self, "buttons"):
            self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(not self.problems())
        if getattr(self, "given", None) is not None:
            self.given.update_from(self.env.specs() if getattr(self, "env", None) is not None else [],
                                   self.network.currentData())

    def accept(self):
        """OK only with valid values: what is wrong is said here, and the dialog stays open to correct it."""
        problems = self.problems()
        if problems:
            self.error.setText("\n".join(problems))
            self.error.setVisible(True)
            self.limits.focus_first_problem()
            return
        super().accept()

    def mount_values(self):
        """[(target, host folder, "ro"|"rw")]. ValueError: a line that is not TARGET=HOST_FOLDER[:ro|rw]."""
        found = [(target, field.value(), "rw" if writable.isChecked() else "ro")
                 for target, (field, writable) in self.mounts.items() if field.value()]
        # An empty field is its default: named (TARGET=default) only where its mode is not the declared one.
        found += [(target, backend.MCP_DEFAULT_FOLDER, "rw" if writable.isChecked() else "ro")
                  for target, (field, writable) in self.mounts.items() if not field.value() and target in self.declared
                  and ("rw" if writable.isChecked() else "ro") != self.declared[target].get("mode", "ro")]
        for line in (self.mount_lines.toPlainText().splitlines() if self.mount_lines is not None else []):
            line = line.strip()
            if not line:
                continue
            target, equals, rest = line.partition("=")
            if not equals and line.startswith("/") and len(self.known_targets) == 1:
                target, rest = self.known_targets[0], line  # a folder alone: the entry's one folder
            elif not equals:
                raise ValueError(tr("{line}: which folder inside the server's container is it? Give it as "
                                    "TARGET=FOLDER, such as /work={line}.", line=printable(line)))
            source, _, mode = rest.partition(":")
            if mode not in ("", "ro", "rw") or not source.startswith("/") or not target.startswith("/"):
                raise ValueError(tr("{line}: TARGET and FOLDER are absolute paths, and after FOLDER only :ro or :rw "
                                    "may follow.", line=printable(line)))
            found.append((target, source, mode or "ro"))
        return found

    def values(self, name):
        """The keywords of backend.mcp_add_args for the catalog entry NAME (a limit left empty: none given, so the
        entry's recommended one or the default)."""
        limits = self.limits.values()
        env = (self.env.specs() if self.env is not None else []) + \
            (self.env_line.text().split() if self.env_line is not None else [])
        return {"entry": name, "name_as": self.local.text().strip() or name.split(":")[-1],
                "mounts": self.mount_values(), "env": env, "network": self.network.currentData(),
                "memory": limits.get("memory"), "cpus": limits.get("cpus"), "pids": limits.get("pids"),
                "tmp": limits.get("tmp"),
                "catalogs": [self.catalog] if self.catalog else [], "no_pull": self.no_pull.isChecked(),
                "engine": self.engine.currentData() or None, "unsigned": self.unsigned.isChecked(),
                "vpn": self.vpn.text().strip() or None, **({"allow_given": True} if self.given_wanted(env) else {}),
                "tls_check": self.tls.currentData()}

    def given_wanted(self, env):
        """Whether OK releases the target its variables name (the box shown and checked)."""
        if getattr(self, "given", None) is None:
            return False
        self.given.update_from(env, self.network.currentData())
        return self.given.wanted()

    def arguments(self, name):
        """The words after `sandbox-ai mcp add` (checked: backend.mcp_add_args)."""
        return backend.mcp_add_args(**self.values(name))[0][2:]


class McpStartDialog(QDialog):
    """Start an MCP server (sandbox-ai mcp start): its backend, a VPN in front, and for an agent start - started as
    that start starts it and attached to it, a running one restarted now if wanted."""

    def __init__(self, parent, name, targets, host=LOCAL):
        super().__init__(parent)
        self.setWindowTitle(tr("Start {name}", name=printable(name)) if host == LOCAL else
                            tr("Start {name} on {host}", name=printable(name), host=printable(host)))
        form = QFormLayout(self)
        self.engine = QComboBox()
        for text, key in ((tr("as defined"), ""), ("podman", "podman"), ("bwrap", "bwrap")):
            self.engine.addItem(text, key)
        form.addRow(tr("Backend"), self.engine)
        self.vpn = NameField("vpn", getattr(parent, "sai", None), host,
                             placeholder=tr("a VPN profile in front (sandbox-ai vpn list)"))
        self.vpn.setAccessibleName(tr("VPN"))
        form.addRow(tr("VPN"), self.vpn)
        self.start = QComboBox()
        widgets.fill_session_combo(
            self.start, [(printable(f"{entry['name']} ({entry.get('agent') or '?'}, {entry.get('state')})"),
                          entry["name"], entry.get("state") in ("running", "paused"), entry["name"])
                         for entry in targets], first=[(tr("no start: only the server"), "")])
        self.start.setToolTip(tr("For this agent start: started as it starts it (its backend and rules) and attached "
                                 "to it (--for)"))
        form.addRow(tr("For the start"), self.start)
        self.restart = QCheckBox(tr("Restart it now if it runs (the agent continues its conversation)"))
        self.start.currentIndexChanged.connect(lambda _i: self.restart.setEnabled(bool(self.start.currentData())))
        self.restart.setEnabled(False)
        form.addRow(self.restart)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self):
        """The keywords of backend.mcp_start_args (without the server's name)."""
        start = self.start.currentData() or None
        return {"engine": self.engine.currentData() or None, "vpn": self.vpn.text().strip() or None,
                "for_start": start, "restart": bool(start) and self.restart.isChecked()}


def running(targets, start):
    """Whether the start named START among TARGETS (dicts with "name" and "state") runs: a restart ends its run."""
    return any(entry.get("name") == start and entry.get("state") in ("running", "paused") for entry in targets)


class AttachServerDialog(QDialog):
    """Attach to…: the agent start that gets an MCP server (sandbox-ai mcp attach), and whether a running one is
    restarted for it now."""

    def __init__(self, parent, name, targets):
        super().__init__(parent)
        self.setWindowTitle(tr("Attach {name} to…", name=name))
        form = QFormLayout(self)
        self.start = QComboBox()
        widgets.fill_session_combo(self.start, [
            (printable(f"{entry['name']} ({entry.get('agent') or '?'}, {entry.get('state')})"
                       + (f" - {tr('uses it')}" if name in (entry.get("mcp") or []) else "")), entry["name"],
             entry.get("state") in ("running", "paused"), entry["name"]) for entry in targets])
        form.addRow(tr("Agent start"), self.start)
        self.restart = QCheckBox(tr("Restart it now if it runs (the agent continues its conversation)"))
        form.addRow(self.restart)
        form.addRow(explanation(tr("A running sandbox cannot take a new MCP server while it runs: its agent reads its "
                                   "servers when it starts, and the server's socket is mounted at the start. The "
                                   "server is kept in the start's options: without a restart it is there from its "
                                   "next start on.")))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self):
        return self.start.currentData(), self.restart.isChecked()


def table_menu(view, entries):
    """A context menu on the table VIEW: ENTRIES() (widgets.list_menu), then Copy and Copy cell."""
    widgets.list_menu(view, entries)


# sandbox-ai's words for an endpoint server whose token is not kept: the server, its secret.
TOKEN_NOT_SET = re.compile(r"MCP server ([A-Za-z0-9][A-Za-z0-9_.-]{0,63}): its token is not set: sandbox-ai secrets set "
                           r"([A-Za-z_][A-Za-z0-9_.-]{0,127})")


class McpPage(QWidget):
    """The MCP servers of this machine or a host of `sandbox-ai hosts` (chosen above): list, start (with a backend, a
    VPN, for an agent start), stop, attach to a start, and the catalogs to add from (sandbox-ai mcp there)."""

    def __init__(self, sai):
        super().__init__()
        self.sai = sai
        layout = QVBoxLayout(self)
        self.host_choice = HostCombo(sai)
        self.host_choice.chosen.connect(lambda _host: self.host_changed())
        self.host_note = widgets.explanation()  # (whose servers are shown: an explanation, off by default - A8-21)
        self.follow_note = follow_note()  # whose servers, when the window's pages follow the Sessions page's host
        layout.addWidget(flow(self.host_choice, self.follow_note, self.host_note))
        servers = QGroupBox(tr("Your MCP servers (use them with --mcp NAME)"))
        servers_layout = QVBoxLayout(servers)
        self.servers = table([tr("Name"), tr("Status"), tr("Serves"), tr("Runs"), tr("Catalog"), tr("column|Check")], stretch=2,
                             compact=(1, 5))
        self.servers.setAccessibleName(tr("MCP servers"))
        widgets.multi_select(self.servers)  # several at once (Ctrl, Shift): Stop takes them all
        # Why the servers could not be read (a host that does not answer), with its fix beside it (a NoticeLabel:
        # Trust the new key…, Fix the SSH login…, Update sandbox-ai on HOST), then the read again - audit r4 P12: it
        # was only a table row "(error)", its fix in that cell's right-click menu.
        self.servers_notice = plain_label(selectable=True, log="mcp", fit=True)
        self.servers_notice.hide()
        servers_layout.addWidget(self.servers_notice)
        servers_layout.addWidget(self.servers)
        self.server_buttons = []
        for action, text in (("start", tr("Start…")), ("stop", tr("Stop"))):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, a=action: self.server(a))
            self.server_buttons.append(button)
        self.server_buttons[0].setToolTip(tr("Start the server sandbox: its backend, a VPN in front, or for an agent "
                                             "start (sandbox-ai mcp start)"))
        self.attach_button = QPushButton(tr("Attach to…"))
        self.attach_button.setToolTip(tr("Connect the server to an agent start (sandbox-ai mcp attach)"))
        self.attach_button.clicked.connect(self.attach)
        set_enabled(self.attach_button, sai.mcp_attach_supported(),
                    tr("This sandbox-ai cannot attach an MCP server to a start yet: update it."))
        self.server_buttons.append(self.attach_button)
        self.properties_button = QPushButton(tr("Properties…"))
        self.properties_button.setToolTip(tr("Set its limits for every start, network, VPN, folders and variables "
                                             "(sandbox-ai mcp set); also a double click or Alt+Enter"))
        self.properties_button.clicked.connect(lambda _=False: self.properties())
        self.server_buttons.append(self.properties_button)
        self.copy_button = QPushButton(tr("From another host…"))
        self.copy_button.setToolTip(tr("Copy a server of another host here (sandbox-ai mcp copy): a catalog server is "
                                       "added from its catalog here, a server of your own checked as mcp.json is; "
                                       "what it takes is shown before anything is copied"))
        self.copy_button.clicked.connect(lambda _=False: self.copy_from_host())
        # The server selected to another host (reported live: "es sollte, wenn man einen MCP markiert hat, dann heißen:
        # zu einem anderen host"): its text names it; greyed out, saying why, without one selected.
        self.copy_to_button = QPushButton(tr("Copy to another host…"))
        self.copy_to_button.setToolTip(tr("Copy the server selected to another host (sandbox-ai mcp copy): checked "
                                          "there first, what it takes is shown before anything is copied"))
        self.copy_to_button.clicked.connect(lambda _=False: self.copy_to_host())
        # Update: the newer image the catalog of each server selected pins (sandbox-ai mcp update NAME...); Update all:
        # every server of yours from a catalog (the user, 2026-11-23: "add mcp update").
        self.update_button = QPushButton(tr("Update"))
        self.update_button.setToolTip(tr("Take the newer image the catalog of each server selected pins (sandbox-ai "
                                         "mcp update): the catalog read again and its signature checked; its folders, "
                                         "variables, limits and network stay"))
        self.update_button.clicked.connect(lambda _=False: self.update_servers())
        self.update_all_button = QPushButton(tr("Update all"))
        self.update_all_button.setToolTip(tr("Every server of yours from a catalog takes the newer image its catalog "
                                             "pins, where there is one (sandbox-ai mcp update)"))
        self.update_all_button.clicked.connect(lambda _=False: self.update_servers(every=True))
        self.server_buttons += [self.update_button, self.update_all_button]
        # Restart: the instances of the server selected that still run the image from before its update, stopped and
        # started again as they were started (sandbox-ai mcp restart NAME --older)
        self.restart_button = QPushButton(tr("Restart"))
        self.restart_button.setToolTip(tr("Restart the instances of the server selected that run an older image than "
                                          "its definition names (sandbox-ai mcp restart): their open MCP connections "
                                          "end, the starts reach the new image with their next connection"))
        self.restart_button.clicked.connect(lambda _=False: self.restart_server())
        # The catalog's Burp in host mode: the extension jar your own Burp loads (sandbox-ai mcp burp extension)
        self.burp_button = QPushButton(tr("Burp extension…"))
        self.burp_button.setToolTip(tr("Write the extension jar of the selected Burp server's signed image for your "
                                       "own Burp and show its path and SHA-256 (sandbox-ai mcp burp extension); in "
                                       "Burp: Extensions, Add, Java, that file, then its MCP tab"))
        self.burp_button.clicked.connect(lambda _=False: self.burp_extension())
        self.burp_button.setVisible(False)  # shown once the list has a Burp server (servers_read)
        # A remote server (hosted on the internet: sandbox-ai mcp add elevenlabs): its OAuth login in your browser, in
        # a terminal tab (sandbox-ai mcp login NAME; a host's: the login here, the tokens there - --host)
        self.login_button = QPushButton(tr("Log in…"))
        self.login_button.setToolTip(tr("Log in to the remote MCP server selected, in your browser (OAuth): its "
                                        "tokens stay in sandbox-ai's secrets on that host (sandbox-ai mcp login)"))
        self.login_button.clicked.connect(lambda _=False: self.remote_login())
        self.login_button.setVisible(False)  # shown once the list has a remote server (servers_read)
        # Release a target…: an address, a name or a network the server reaches now, while it runs (sandbox-ai mcp
        # allow NAME; Keep: for every start) - the user, 2026-11-27: only us and the targets you released.
        self.release_button = QPushButton(tr("Release a target…"))
        self.release_button.setToolTip(tr("Let the server reach an address, a name or a network you name: now, "
                                          "while it runs, and with Keep at every start (sandbox-ai mcp allow); what "
                                          "it was refused: Log…"))
        self.release_button.clicked.connect(lambda _=False: self.release_target())
        self.server_buttons.append(self.release_button)
        # Check / Check all: each server started as a start starts it, asked for its tools, stopped again (sandbox-ai
        # mcp check): its result in the Check column - ok, or why and the fix (the user, 2026-11-25: "Bitte auch
        # prüfen, ob wir mit anderen MCP-Servern solche Probleme haben").
        self.check_button = QPushButton(tr("Check"))
        self.check_button.setToolTip(tr("Start each server selected as a start would, ask it for its tools and stop it "
                                        "again (sandbox-ai mcp check): ok, or why it failed and the fix"))
        self.check_button.clicked.connect(lambda _=False: self.check_servers())
        self.check_all_button = QPushButton(tr("Check all"))
        self.check_all_button.setToolTip(tr("Check every server of the host shown (sandbox-ai mcp check --all): one "
                                            "after the other, a few seconds each"))
        self.check_all_button.clicked.connect(lambda _=False: self.check_servers(every=True))
        # Test / Test all…: the same for real (sandbox-ai mcp selftest, the user, 2026-12-03: "the MCPs fail all the
        # time"): each server really started on the host shown, spoken MCP to, stopped again - a window with ok, or
        # the reason and the fix, to copy.
        self.test_button = QPushButton(tr("Test"))
        self.test_button.setToolTip(tr("Really start the servers selected, speak MCP to them and stop them again "
                                       "(sandbox-ai mcp selftest): ok, or why it failed and the fix"))
        self.test_button.clicked.connect(lambda _=False: self.test_servers())
        self.test_all_button = QPushButton(tr("Test all…"))
        self.test_all_button.setToolTip(tr("Test every server of the host shown for real (sandbox-ai mcp selftest): "
                                           "each is started, asked for its tools and stopped again, up to 90 s each"))
        self.test_all_button.clicked.connect(lambda _=False: self.test_servers(every=True))
        self.server_buttons += [self.check_button, self.check_all_button, self.test_button, self.test_all_button,
                                self.restart_button]
        # Log…: what the server selected said and what went wrong, in one window (sandbox-ai mcp logs NAME on the
        # host shown) - the user, 2026-11-29: "weder in den mcp logs noch in anderen sieht man was das problem ist".
        self.log_button = QPushButton(tr("Log…"))
        self.log_button.setToolTip(tr("What the server selected said and what went wrong: its own error output, its "
                                      "failed tool calls with their error text, why it ended, what its rules refused "
                                      "(sandbox-ai mcp logs)"))
        self.log_button.clicked.connect(lambda _=False: self.show_server_log())
        self.server_buttons.append(self.log_button)
        # Remove…: the servers selected taken out of the host's mcp.json (sandbox-ai mcp remove NAME --yes): their
        # instances stop, the starts that use one go without it - dead-end round R01: there was no way but editing
        # the file. The built-in server and a team's board are in no mcp.json: greyed, saying so.
        self.remove_button = QPushButton(tr("Remove…"))
        self.remove_button.setToolTip(tr("Take the servers selected out of your MCP servers (sandbox-ai mcp remove): "
                                         "their instances stop, the starts that use one go without it"))
        self.remove_button.clicked.connect(lambda _=False: self.remove_servers())
        self.server_buttons.append(self.remove_button)
        self.notes, self.checks = {}, {}
        # Start…, Attach to…, Properties…, Burp extension… and Log…: one server
        widgets.one_only(self.servers, [self.server_buttons[0], self.burp_button, self.login_button])
        # ... and, like Update, Check and Test (one or several), greyed with the reason while no server is selected
        # (audit r4 P16: each answered a click with a box "Select a server first.")
        self.selection_updates = [
            widgets.one_only(self.servers, [self.attach_button, self.properties_button, self.restart_button,
                                            self.release_button, self.log_button], none=tr("Select a server first.")),
            widgets.some_only(self.servers, [self.update_button, self.check_button, self.test_button],
                              tr("Select a server first.")), self.update_remove]
        self.servers.itemSelectionChanged.connect(self.update_remove)
        self.servers.itemSelectionChanged.connect(self.update_login)
        self.update_remove()
        self.servers.itemSelectionChanged.connect(self.update_copy_to)
        self.servers.doubleClicked.connect(lambda _index: self.properties())
        for keys in ("Alt+Return", "Alt+Enter"):
            shortcut = QShortcut(QKeySequence(keys), self.servers)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda: self.properties())
        table_menu(self.servers, lambda: [*self.server_buttons, *([self.burp_button] if self.burp_selected() else []),
                                          *([self.login_button] if self.remote_selected() else []),
                                          None, self.copy_to_button, self.copy_button])
        # One row that wraps where the window is narrow: the copy buttons' texts are long in German, and Copy NAME to
        # another host… grows with the name selected (the page needed 996 px, more than a small laptop's 900)
        servers_layout.addWidget(flow(*self.server_buttons, self.burp_button, self.login_button, self.copy_to_button,
                                      self.copy_button))
        layout.addWidget(servers)
        catalog = QGroupBox(tr("Catalogs: sandbox-ai-mcp (mcp:) and axross-mcp-hub (hub:)"))
        catalog_layout = QVBoxLayout(catalog)
        self.catalog = table([tr("Entry"), tr("Network"), tr("Title"), tr("Published"), tr("Signature"),
                              tr("Catalog")], stretch=2, compact=(1, 3, 5))
        self.catalog.setAccessibleName(tr("Catalog"))
        widgets.multi_select(self.catalog)  # several at once (Ctrl, Shift): Add selected takes them all
        catalog_layout.addWidget(self.catalog)
        # An entry: Add… by a double click or Enter, and a menu with Add… and Details…
        self.catalog.doubleClicked.connect(lambda _index: self.add())
        for key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            shortcut = QShortcut(QKeySequence(key), self.catalog)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda: self.add())
        self.details_button = QPushButton(tr("Details…"))
        self.details_button.setToolTip(tr("Show what the entry is, needs and recommends: its notes, network, folders, "
                                          "variables, limits"))
        self.details_button.clicked.connect(lambda _=False: self.details())
        self.catalog_source = QLineEdit()
        self.catalog_source.setPlaceholderText(tr("another catalog instead: https://… or a file on the host "
                                                  "(--catalog)"))
        self.catalog_source.setAccessibleName(tr("Catalog"))
        row = QHBoxLayout()
        load = QPushButton(tr("Reload catalogs"))
        load.setToolTip(tr("The catalogs load by themselves when the page is first shown; this fetches them again"))
        load.clicked.connect(lambda: self.load_catalog())
        add = QPushButton(tr("Add…"))
        add.clicked.connect(self.add)
        self.load_button, self.add_button = load, add
        row.addWidget(self.catalog_source, 1)
        # (… chooses a catalog file of the host shown: remote_chooser, over SSH for a host)
        self.catalog_browse = QPushButton("…")
        self.catalog_browse.setAccessibleName(tr("Choose…"))
        self.catalog_browse.setToolTip(tr("Choose a catalog file on the host shown"))
        self.catalog_browse.clicked.connect(lambda _=False: self.choose_catalog())
        row.addWidget(self.catalog_browse)
        row.addWidget(load)
        row.addWidget(self.details_button)
        row.addWidget(add)
        catalog_layout.addLayout(row)
        # Several at once (user 2026-12-09: "in MCP-Server ... Option fuer alles installieren"): each server added with
        # its defaults, one after the other; one that needs a value of yours is skipped, with why, never guessed.
        self.add_selected_button = QPushButton(tr("Add selected"))
        self.add_selected_button.setToolTip(tr("Add every catalog entry selected with its defaults, one after the "
                                               "other (sandbox-ai mcp add); an entry that needs a folder or a "
                                               "variable of yours, has no signed image or sits in an unsigned catalog "
                                               "is skipped and named"))
        self.add_selected_button.clicked.connect(lambda _=False: self.add_selected())
        self.add_all_button = QPushButton(tr("Add all"))
        self.add_all_button.setToolTip(tr("Add every catalog entry that is not in your list yet with its defaults, one "
                                          "after the other (sandbox-ai mcp add); an entry that needs a folder or a "
                                          "variable of yours, has no signed image or sits in an unsigned catalog is "
                                          "skipped and named"))
        self.add_all_button.clicked.connect(lambda _=False: self.add_all())
        self.selection_updates += [
            widgets.one_only(self.catalog, [self.details_button, self.add_button],
                             none=tr("Load the catalogs and select an entry first.")),
            widgets.some_only(self.catalog, [self.add_selected_button],
                              tr("Load the catalogs and select an entry first."))]
        self.add_queue, self.add_total, self.add_results, self.add_stopped = [], 0, [], []
        self.add_stop_button = QPushButton(tr("Stop adding"))
        self.add_stop_button.setToolTip(tr("The server being added goes on; the ones still waiting are not added"))
        self.add_stop_button.clicked.connect(lambda _=False: self.stop_adding())
        self.add_stop_button.hide()
        # A remote server hosted on the internet (sandbox-ai mcp add NAME --url URL, a preset: elevenlabs), its login
        # right after (dead-end round R20: there was Log in… for one, but no way to add one)
        self.add_remote_button = QPushButton(tr("Add a remote server…"))
        self.add_remote_button.setToolTip(tr("A remote MCP server hosted on the internet, by its URL or a preset "
                                             "(elevenlabs): its relay reaches it from the host shown, nothing is "
                                             "pulled; its login in your browser follows (sandbox-ai mcp add --url)"))
        self.add_remote_button.clicked.connect(lambda _=False: mcp_remote_view.add_remote(self))
        catalog_layout.addWidget(flow(self.add_selected_button, self.add_all_button, self.add_stop_button,
                                      self.add_remote_button))
        widgets.one_only(self.catalog, [self.add_button, self.details_button])
        table_menu(self.catalog, lambda: [self.add_button, self.add_selected_button, self.add_all_button,
                                          self.details_button, None, self.load_button])
        # The page's message area: what loading the catalogs and adding said (a refusal of sandbox-ai with a URL in
        # it too), wrapped in the page, selectable, never widening the window.
        self.catalog_status = MessageText()
        self.catalog_status.setAccessibleName(tr("Message"))
        catalog_layout.addWidget(self.catalog_status)
        layout.addWidget(catalog)
        self.entries, self.catalog_requested, self.catalog_of, self.shown_before = {}, False, None, False
        # When another host was chosen while the page was hidden (time.monotonic; the window gives a hidden page the
        # Sessions page's host as it is about to be shown): its servers were asked for then, not again by that show.
        self.host_read_at = None
        self.update_copy_to()
        self.refresh()

    def update_copy_to(self):
        """Copy NAME to another host…: the one server selected named; greyed out (saying why) without one, with
        several, or while its copy runs."""
        button = self.copy_to_button
        if widgets.held(button):
            return
        rows = widgets.selected_rows(self.servers)
        name = selected(self.servers) if len(rows) == 1 else None
        name = name if name and re.fullmatch(backend.MCP_NAME, name) else None
        button.setText(tr("Copy {name} to another host…", name=printable(name)) if name else
                       tr("Copy to another host…"))
        widgets.set_enabled(button, name is not None, tr("Acts on one row: {count} are selected.", count=len(rows))
                            if len(rows) > 1 else tr("Select a server first: the one selected is copied to the "
                                                     "host chosen then."))

    def showEvent(self, event):  # noqa: N802
        """The catalogs load by themselves the first time the page is shown (in the background); the hosts are read
        again (one added on the Hosts page meanwhile), and so are the servers each time it is shown again (one added
        with sandbox-ai mcp add meanwhile)."""
        self.host_choice.reload()
        super().showEvent(event)
        just_read = self.host_read_at is not None and time.monotonic() - self.host_read_at < 2
        self.host_read_at = None
        if self.shown_before and not just_read:
            self.refresh()
        self.shown_before = True
        if not self.catalog_requested:
            self.load_catalog(auto=True)

    def choose_catalog(self):
        """…: a catalog file of the host shown, its path there into the field (--catalog)."""
        path = RC.choose_file(self, self.host(), tr("Catalog"), "mcp-catalog", start=self.catalog_source.text().strip(),
                              sai=getattr(self, "sai", None))
        if path:
            self.catalog_source.setText(path)
        return path

    def host(self):
        return self.host_choice.current()

    def host_changed(self):
        host = self.host()
        self.host_note.setText(tr("The MCP servers of {host} (sandbox-ai mcp there); paths are {host}'s.",
                                  host=printable(host)) if host != LOCAL else "")
        fill(self.servers, [])
        fill(self.catalog, [])
        self.entries, self.checks, self.notes, self.catalog_of = {}, {}, {}, None
        self.host_read_at = None if self.isVisible() else time.monotonic()
        self.refresh()
        if self.catalog_requested:
            self.load_catalog(auto=True)

    def refresh(self):
        """The servers, read in the background (the window is not held up by it)."""
        host = self.host()
        # A read, not work: no owner, so it never holds up closing the window (busy()).
        background(self.sai.host_mcp_servers, host, timeout=90,
                   done=lambda rows, error: alive(self) and host == self.host() and self.servers_read(rows, error))

    def servers_read(self, rows, error):
        said = "" if error is None else on_host(self.host(), tr("Could not read the MCP servers: {error}",
                                                                error=printable_text(str(error))[:1500]))
        if self.servers_notice.text() != said:
            self.servers_notice.setText(said)
        self.servers_notice.setVisible(bool(said))
        if error is not None:
            rows = [(tr("(error)"), "", "", str(error), "")]
        self.server_rows = list(rows)
        checked = [self.check_cell(r[0]) for r in rows]
        fill(self.servers, [(*r, cell[0]) for r, cell in zip(rows, checked)],
             ["ok" if r[1] == "running" else None for r in rows], tooltips=[cell[1] for cell in checked])
        self.burp_button.setVisible(any(self.is_burp_row(row) for row in self.server_rows))
        self.update_remove()
        self.login_button.setVisible(any(self.is_remote_row(row) for row in self.server_rows))
        self.update_login()
        if error is None:  # then what ended a server's processes, and limits below its catalog's (in the background)
            host = self.host()
            background(self.sai.host_mcp_notes, host, timeout=90,
                       done=lambda notes, failed: alive(self) and host == self.host() and failed is None
                       and self.notes_read(notes))

    def notes_read(self, notes):
        """The status of each server with what ended or failed its processes last (its tooltip: why and the fix) and
        whether its limits are below what its catalog recommends (Properties… applies them)."""
        self.notes = notes if isinstance(notes, dict) else {}  # (none left: nothing older, newer or wrong any more)
        if not notes:
            return
        rows, colors, tooltips = [], [], []
        for row in getattr(self, "server_rows", []):
            note = notes.get(row[0]) if isinstance(notes, dict) else None
            status, tips = row[1], []
            if note and note.get("problem"):
                problem = note["problem"]
                status = tr("{status}, a problem at {time}", status=row[1], time=printable(problem.get("time") or ""))
                tips.append(printable(f"{problem.get('what')}: {problem.get('why')}. ")
                            + tr("Fix: {fix}", fix=printable_text(problem.get("fix") or ""))
                            + (" " + tr("Its log: {path}", path=printable(problem["log"])) if problem.get("log") else ""))
            if note and note.get("below"):
                status += " · " + tr("below the catalog's limits")
                tips.append(tr("Below the limits its catalog recommends: {limits}. Properties… applies them (sandbox-ai "
                               "mcp set {name} --recommended).", limits=printable(", ".join(
                                   f"{k} {v}" for k, v in note["below"].items())), name=printable(row[0])))
            newer = note.get("newer") if note else None
            if newer:
                status += " · " + tr("a newer image")
                tips.append(tr("Its {signed} catalog pins a newer image: {change}. Update takes it (sandbox-ai mcp "
                               "update {name}); its folders, variables, limits and network stay.",
                               signed=tr("catalog|signed") if newer.get("signed") else tr("catalog|unsigned"),
                               change=", ".join(f"{key} {backend.short_digest(pair[0])} → "
                                                f"{backend.short_digest(pair[1])}"
                                                for key, pair in newer.items() if key in ("image", "rootfs")),
                               name=printable(row[0])))
            needs = note.get("needs") if note else None
            if needs:
                status += " · " + (tr("needs a device") if needs == "a device" else tr("needs Tor"))
            warnings = note.get("warnings") if note else None
            if warnings:
                status += " · " + tr("a risky folder")
                tips += [printable_text(text) for text in warnings]
            older = note.get("older") if note else None
            if older:
                status += " · " + tr("runs an older image")
                tips.append(tr("Still on the image from before its update: {instances} ({runs}; its definition "
                               "names {defined}). Restart takes the new one (sandbox-ai mcp restart {name}): its open "
                               "MCP connections end, the starts reach the new image with their next connection.",
                               instances=", ".join(printable(i["instance"]) for i in older),
                               runs=backend.short_digest(older[0]["runs"]),
                               defined=backend.short_digest(older[0]["defined"]), name=printable(row[0])))
            cell, tip = self.check_cell(row[0])
            if tip:
                tips.append(tip)
            rows.append((row[0], status, *row[2:5], cell))
            colors.append("bad" if note and (note.get("problem") or note.get("warnings")) else
                          "warn" if note and (note.get("below") or newer or older)
                          else "ok" if row[1] == "running" else None)
            tooltips.append("\n".join(tips) or None)
        fill(self.servers, rows, colors, tooltips=tooltips)

    @staticmethod
    def is_burp_row(row):
        """Whether a row of the list is a Burp server (its Runs column: backend.burp_text, in either language)."""
        return len(row) > 3 and str(row[3]).startswith("Burp Suite")

    @staticmethod
    def is_remote_row(row):
        """Whether a row of the list is a remote server (its Runs column: backend.remote_text, in any language)."""
        return len(row) > 3 and str(row[3]).split(" ", 1)[0] in {
            tr("remote {url}", url="").split(" ", 1)[0], "remote"} and "https://" in str(row[3])

    @staticmethod
    def is_key_row(row):
        """Whether a row is a remote server that takes an API key, not OAuth (backend.remote_text's words)."""
        before, _, after = tr("remote {url}, API key", url="\0").partition("\0")
        text = str(row[3]) if len(row) > 3 else ""
        return text.startswith(before) and text.endswith(after) and "https://" in text

    def key_selected(self):
        name = selected(self.servers)
        return any(row[0] == name and self.is_key_row(row) for row in getattr(self, "server_rows", []))

    def update_login(self):
        """Log in… for an OAuth login, API key… for a server that takes a key (as the web's button: dead-end R30b)."""
        if self.key_selected():
            self.login_button.setText(tr("API key…"))
            self.login_button.setToolTip(tr("Keep the API key of the remote MCP server selected: typed in a terminal, "
                                            "never shown; it stays in sandbox-ai's secrets on that host, only its "
                                            "relay sends it (sandbox-ai mcp login)"))
        else:
            self.login_button.setText(tr("Log in…"))
            self.login_button.setToolTip(tr("Log in to the remote MCP server selected, in your browser (OAuth): its "
                                            "tokens stay in sandbox-ai's secrets on that host (sandbox-ai mcp login)"))

    def remote_selected(self):
        name = selected(self.servers)
        return any(row[0] == name and self.is_remote_row(row) for row in getattr(self, "server_rows", []))

    def remote_login(self):
        """Log in…: `sandbox-ai mcp login NAME` in a terminal tab - your browser opens where you are; for a server
        of a host the login runs here and its tokens go to that host (--host). The list is read again after it."""
        name = selected(self.servers)
        if not name or not re.fullmatch(backend.MCP_NAME, name) or not self.remote_selected():
            return
        host = self.host()
        argv = self.sai.command("mcp", "login", name, *(["--host", host] if host != LOCAL else []))
        in_terminal = getattr(self.window(), "in_terminal", None)
        if callable(in_terminal):
            in_terminal(argv, tr("log in to {name}", name=printable(name)),
                        ended=lambda *_rest: alive(self) and self.refresh())
            return
        inform(self, self.login_button.text(), " ".join(argv))

    def burp_selected(self):
        name = selected(self.servers)
        return any(row[0] == name and self.is_burp_row(row) for row in getattr(self, "server_rows", []))

    def burp_extension(self):
        """Burp extension…: the extension jar of the Burp server selected, written on the host shown (sandbox-ai mcp
        burp extension) - its path and SHA-256 in a window to copy from, with how your Burp loads it."""
        name = selected(self.servers)
        if not name or not re.fullmatch(backend.MCP_NAME, name) or not self.burp_selected():
            # (never "Select the Burp server first (sandbox-ai mcp add burp)" with OK: the Burp server of the list is
            # chosen, else the catalog's Burp is added - audit r8 A8-10)
            burps = [row[0] for row in getattr(self, "server_rows", []) if self.is_burp_row(row)
                     and re.fullmatch(backend.MCP_NAME, str(row[0]))]
            if not burps:
                self.add_burp()
                return
            widgets.select_keys(self.servers, [burps[0]])
            name = burps[0]
        host = self.host()
        background(self.sai.host_burp_extension, host, name, source=self.burp_button, owner=self, timeout=600,
                   work=True, done=lambda found, error: alive(self) and self.burp_extension_shown(found, error))

    def add_burp(self):
        """The catalog's Burp server added on the host shown (its Add dialog; the catalog read first when it is not)."""
        key = next((key for key, entry in sorted((self.entries or {}).items()) if entry.get("name") == "burp"), None)
        if key is not None:
            self.add_entry(key, self.entries[key])
            return
        self.burp_wanted = True  # (catalog_loaded: its Burp is added once the catalog is read)
        self.load_catalog()

    def burp_extension_shown(self, found, error):
        if error is not None:
            inform(self, tr("Burp extension"), str(error), warning=True)
            return
        widgets.show_text_window(self, tr("Burp extension"), tr(
            "{path}\n\nSHA-256 {sha256}\nFrom {image}\n\nIn Burp: Extensions, Add, Extension type Java, this file; "
            "then its MCP tab: Enabled, Server host 127.0.0.1.", path=printable(str(found.get("path") or "")),
            sha256=printable(str(found.get("sha256") or "")), image=printable(str(found.get("image") or ""))))

    def check_cell(self, name):
        """(the Check column's text, its tooltip or None) of server NAME: what the last check of it here said."""
        row = self.checks.get(name)
        if not row:
            return "", None
        if row["result"] == "ok":
            needs = {"a device": tr("needs a device"), "Tor": tr("needs Tor")}.get(row.get("needs"))
            return tr("ok, {count} tools, {seconds} s", count=row.get("tools") or 0,
                      seconds=l10n.general(row.get('seconds') or 0)) + (" · " + needs if needs else ""), row.get("note")
        if row["result"] == "skipped":
            return tr("skipped"), row.get("reason")
        tip = tr("Why: {reason}", reason=row.get("reason") or "") + "\n" + tr("Fix: {fix}", fix=row.get("fix") or "")
        return tr("failed: {reason}", reason=printable(row.get("reason") or "")[:80]), tip

    def check_servers(self, every=False):
        """Check (the servers selected) or Check all (EVERY): `sandbox-ai mcp check` on the host shown, in the
        background - each server started as a start starts it, asked for its tools, stopped again; its result in the
        Check column (the reason and the fix in its tooltip). Nothing is changed, so nothing is asked first."""
        names = [] if every else [name for name in widgets.selected_keys(self.servers)
                                  if name and re.fullmatch(backend.MCP_NAME, name)]
        title = tr("Check all") if every else tr("Check")
        if not every and not names:
            inform(self, title, tr("Select a server first."))
            return
        host = self.host()
        applog.log("INFO", "mcp", f"mcp check: {', '.join(names) or 'all'} on {printable(host)}")
        self.catalog_status.setText(tr("Checking {names}…", names=", ".join(printable(n) for n in names)
                                       if names else tr("every server")))
        background(lambda: self.sai.host_mcp_check(host, names), owner=self, work=True, source=self.server_buttons,
                   timeout=3700, done=lambda rows, error: alive(self) and self.checked(host, title, rows, error))

    def test_servers(self, every=False):
        """Test (the servers selected) or Test all… (EVERY): `sandbox-ai mcp selftest` on the host shown, in the
        background; the result in a window of its own (ok, or the reason and the fix, to copy). It changes nothing
        that stays (a server it started is stopped again), so nothing is asked first."""
        names = [] if every else [name for name in widgets.selected_keys(self.servers)
                                  if name and re.fullmatch(backend.MCP_NAME, name)]
        title = tr("Test of the MCP servers")
        if not every and not names:
            inform(self, tr("Test"), tr("Select a server first."))
            return
        host = self.host()
        applog.log("INFO", "mcp", f"mcp selftest: {', '.join(names) or 'all'} on {printable(host)}")
        self.catalog_status.setText(tr("Testing {names}…", names=", ".join(printable(n) for n in names)
                                       if names else tr("every server")))
        background(lambda: self.sai.host_mcp_selftest(host, names), owner=self, work=True, source=self.server_buttons,
                   timeout=7300, done=lambda rows, error: alive(self) and self.tested(host, title, rows, error))

    def tested(self, host, title, rows, error):
        if isinstance(error, backend.OlderSandboxAI):
            error = tr("Update sandbox-ai on {host}: it does not know sandbox-ai mcp selftest yet", host=printable(host))
        if error is not None:
            self.catalog_status.setText(f"{title}: {printable_text(error)[:1500]}")
            widgets.show_text_window(self, title, printable_text(error)[:3000])
            return
        lines = []
        for row in rows or []:
            if row["ok"]:
                needs = {"a device": tr("needs a device"), "Tor": tr("needs Tor")}.get(row.get("needs"))
                lines.append(f"{row['name']}: " + tr("ok, {count} tools, {seconds} s", count=row.get("tools") or 0,
                                                       seconds=l10n.general(row.get("seconds") or 0))
                             + (" · " + needs if needs else ""))
            elif any(live_fixes.runnable(item) for item in row.get("fixes") or []):  # (offered below as a button)
                lines.append(f"{row['name']}: " + tr("failed: {reason}", reason=row.get("reason") or ""))
            else:
                lines.append(f"{row['name']}: " + tr("failed: {reason}", reason=row.get("reason") or "") + "\n    " +
                             tr("Fix: {fix}", fix=row.get("fix") or ""))
        failed = [row["name"] for row in rows or [] if not row["ok"]]
        summary = tr("{ok} of {count} ok", ok=len(rows or []) - len(failed), count=len(rows or [])) + (
            "; " + tr("failed: {names}", names=", ".join(printable(name) for name in failed)) if failed else "")
        self.catalog_status.setText(summary)
        if host != self.host():
            return
        self.test_window = widgets.show_text_window(self, title, "\n".join(lines + ["", summary]))
        fixable = [row for row in rows or [] if not row["ok"] and any(live_fixes.runnable(item)
                                                                       for item in row.get("fixes") or [])]
        if fixable:  # (the self-test's own fixes, done on that host - then those servers tested again)
            names = [row["name"] for row in fixable]
            said = "\n".join(f"{row['name']}: " + tr("failed: {reason}", reason=row.get("reason") or "")
                             for row in fixable)
            live_fixes.offer(self, self.sai, host, said, [item for row in fixable for item in row["fixes"]],
                             lambda: self.retest(host, names), title)

    def retest(self, host, names):
        """`mcp selftest NAMES` on HOST once more (after their fixes ran)."""
        title = tr("Test of the MCP servers")
        background(lambda: self.sai.host_mcp_selftest(host, names), owner=self, work=True, source=self.server_buttons,
                   timeout=7300, done=lambda rows, error: alive(self) and self.tested(host, title, rows, error))

    def checked(self, host, title, rows, error):
        if error is not None:
            self.catalog_status.setText(f"{title}: {printable_text(error)[:1500]}")
            return
        if host != self.host():
            return
        self.checks.update({row["server"]: row for row in rows or []})
        failed = [row["server"] for row in rows or [] if row["result"] == "failed"]
        ok = sum(1 for row in rows or [] if row["result"] == "ok")
        self.catalog_status.setText(tr("{ok} of {count} ok", ok=ok, count=len(rows or [])) + (
            "; " + tr("failed: {names}", names=", ".join(printable(name) for name in failed)) if failed else ""))
        self.refresh()
        # (what the failed ones lack - a login, an image, a secret - done on that host, then those checked again:
        # dead-end round R20, it was a "Fix: ..." line in the Check column's tooltip)
        fixable = [row for row in rows or [] if row["result"] == "failed" and any(
            live_fixes.runnable(item) for item in row.get("fixes") or [])]
        if fixable:
            names = [row["server"] for row in fixable]
            said = "\n".join(f"{row['server']}: " + tr("failed: {reason}", reason=row.get("reason") or "")
                             for row in fixable)
            live_fixes.offer(self, self.sai, host, said, [item for row in fixable for item in row["fixes"]],
                             lambda: self.recheck(host, names, title), title)

    def recheck(self, host, names, title):
        """`mcp check NAMES` on HOST once more (after their fixes ran)."""
        background(lambda: self.sai.host_mcp_check(host, names), owner=self, work=True, source=self.server_buttons,
                   timeout=3700, done=lambda rows, error: alive(self) and self.checked(host, title, rows, error))

    def update_servers(self, every=False):
        """Update (the servers selected) or Update all (EVERY: each server of yours from a catalog): asked first
        (mcp-update), then `sandbox-ai mcp update [NAME...] --yes` on the host shown - the catalogs read again there,
        each signature checked; a server of an unsigned catalog only when the human was told so here (--unsigned)."""
        names = [] if every else [name for name in widgets.selected_keys(self.servers)
                                  if name and re.fullmatch(backend.MCP_NAME, name)]
        title = tr("Update all") if every else tr("Update")
        if not every and not names:
            inform(self, title, tr("Select a server first."))
            return
        host = self.host()
        unsigned = [name for name in names if ((self.notes.get(name) or {}).get("newer") or {}).get("signed") is False]
        text = (tr("Update every MCP server of yours whose catalog pins a newer image? Each catalog is read again and "
                   "its signature checked; each new image is pulled by its digest. Folders, variables, limits and "
                   "network stay; a running one runs on with its old image until it is stopped.") if every else
                several(tr("Update these {count} MCP servers to the newer image their catalog pins? Each catalog is "
                           "read again and its signature checked. Folders, variables, limits and network stay; a "
                           "running one runs on with its old image until it is stopped.", count=len(names)),
                        [printable(name) for name in names]))
        if unsigned:
            text += " " + tr("The catalog of {names} is not signed: nobody vouched for its new image.",
                             names=", ".join(printable(name) for name in unsigned))
        if host != LOCAL:
            text = tr("On {host}: {text}", host=printable(host), text=text)
        if not ask_first(self, "mcp-update", title, text, tr("Update")):
            return
        applog.log("INFO", "mcp", f"mcp update: {', '.join(names) or 'all'} on {printable(host)} asked")
        self.catalog_status.setText(tr("Updating {names}…", names=", ".join(printable(n) for n in names)
                                       if names else tr("every server of yours")))
        background(lambda: self.sai.host_mcp_update(host, names, unsigned=bool(unsigned)), owner=self, work=True,
                   source=self.server_buttons, timeout=3700,
                   done=lambda result, error: self.updated(title, result, error))

    def release_target(self, value=""):
        """Release a target…: the dialog (ReleaseTargetDialog) for the server selected, which runs `sandbox-ai mcp allow
        NAME ... [--keep]` on the host shown; a server that does not run keeps it (--keep)."""
        name = selected(self.servers)
        title = tr("Release a target…").rstrip("…")
        if not name or not re.fullmatch(backend.MCP_NAME, name):
            inform(self, title, tr("Select a server first."))
            return
        host = self.host()
        row = next((r for r in getattr(self, "server_rows", []) if r and r[0] == name), None)
        running = bool(row) and row[1] == "running"

        def submit(kind, target, keep, done):
            # (mcp-allow: the dialog's own Release was the question - the app's one confirmation table knows it)
            if not ask_first(dialog, "mcp-allow", title, "", tr("Release"), detail={"asked": True}):
                return
            background(lambda: self.sai.host_mcp_allow(host, name, kind, target, keep), owner=self, work=True,
                       source=self.server_buttons, timeout=150,
                       done=lambda result, error: (alive(dialog) and done(result, error), self.released(result, error)))
        dialog = MF.ReleaseTargetDialog(self, name, host, running=running, submit=submit, value=value)
        dialog.open()

    def released(self, result, error):
        if error is None and isinstance(result, dict):
            self.catalog_status.setText(result.get("message") or tr("Released."))
            self.refresh()

    def restart_server(self):
        """Restart: the instances of the server selected that run an older image than its definition names, asked
        first (mcp-instance-restart), then `sandbox-ai mcp restart NAME --older` on the host shown."""
        name = selected(self.servers)
        title = tr("Restart")
        if not name or not re.fullmatch(backend.MCP_NAME, name):
            inform(self, title, tr("Select a server first."))
            return
        older = (self.notes.get(name) or {}).get("older") or []
        if not older:
            inform(self, title, tr("No instance of {name} runs an older image than its definition names.",
                                   name=printable(name)))
            return
        host = self.host()
        text = tr("Restart {instances} of {name} with the image its definition names? Their open MCP connections end "
                  "now (a tool call under way fails); the starts they serve reach the new image with their next "
                  "connection (Claude Code: /mcp, Reconnect).", instances=", ".join(printable(i["instance"])
                                                                                  for i in older),
                  name=printable(name))
        if host != LOCAL:
            text = tr("On {host}: {text}", host=printable(host), text=text)
        if not ask_first(self, "mcp-instance-restart", title, text, tr("Restart")):
            return
        self.catalog_status.setText(tr("Restarting {name}…", name=printable(name)))
        background(lambda: self.sai.host_mcp_restart(host, name), owner=self, work=True, source=self.server_buttons,
                   timeout=950, done=lambda result, error: self.restarted(title, result, error))

    def show_server_log(self):
        """Log… of the server selected: `sandbox-ai mcp logs NAME` of the host shown, in a window of its own."""
        name = selected(self.servers)
        title = tr("Log of {name}", name=printable(name or ""))
        if not name or not re.fullmatch(backend.MCP_NAME, name):
            inform(self, tr("Log…").rstrip("…"), tr("Select a server first."))
            return
        host = self.host()
        if host != LOCAL:
            title = tr("On {host}: {text}", host=printable(host), text=title)

        def shown(result, error):
            if error is not None:
                warn(self, title, tr("Its log cannot be read: {reason}", reason=printable_text(str(error))[:1500]),
                     modal=False)
                return
            widgets.show_text_window(self, title, result)
        background(lambda: self.sai.host_mcp_logs(host, name), owner=self, source=self.log_button, timeout=90,
                   done=shown)

    def restarted(self, title, result, error):
        self.refresh()
        if error is not None:
            self.catalog_status.setText(tr("Not restarted: {reason}", reason=printable_text(str(error))[:1500]))
            warn(self, title, tr("Not restarted: {reason}", reason=printable_text(str(error))[:1500]), modal=False)
            return
        text = tr("Restarted: {names}.", names=", ".join(result["restarted"])) if result["restarted"] else \
            tr("Nothing restarted.")
        if result["not_restarted"]:
            text += "\n" + tr("Not restarted: {reason}", reason="; ".join(
                f"{item['instance']}: {item['why']}" for item in result["not_restarted"]))
        self.catalog_status.setText(text)
        short_notice(self, title, text)

    def updated(self, title, result, error):
        """What `mcp update` said: the servers updated, those that were not (why), or its refusal."""
        self.refresh()
        if error is not None:
            self.catalog_status.setText(tr("Not updated: {reason}", reason=printable_text(str(error))[:1500]))
            warn(self, title, tr("Not updated: {reason}", reason=printable_text(str(error))[:1500]), modal=False)
            return
        updated = [printable(str(name)) for name in result.get("updated") or []]
        others = [f"{printable(str(row.get('server')))}: {printable_text(str(row.get('why') or ''))[:300]}"
                  for row in result.get("servers") or [] if isinstance(row, dict) and row.get("state") == "refused"]
        text = tr("Updated: {names}.", names=", ".join(updated)) if updated else \
            tr("Nothing to update: each runs the image its catalog pins.")
        if others:
            text += "\n" + tr("Not updated: {reason}", reason="; ".join(others))
        self.catalog_status.setText(text)
        short_notice(self, title, text)

    def properties(self, name=None, host=None, values=None):
        """Properties… of the server NAME of HOST, else the one selected (double click, Alt+Enter, its menu): what `mcp
        list --json` says of it read first (in the background), then the dialog (ServerPropertiesDialog), which runs
        `mcp set` itself. VALUES ({limits, variables}: a board's own, "Save as the server's defaults…") are filled in,
        for OK to make them the server's defaults."""
        name = name or selected(self.servers)
        if not name:
            inform(self, tr("Properties…").rstrip("…"), tr("Select a server first."))
            return
        host = host or self.host()
        background(self.sai.host_mcp_list, host, owner=self, source=self.server_buttons, timeout=90,
                   done=lambda servers, error: self.properties_read(host, name, servers, error, values))

    def properties_read(self, host, name, servers, error, values=None):
        title = tr("Properties of {name}", name=printable(name))
        if error is not None:
            warn(self, title, printable_text(str(error)))
            return
        info = next((entry for entry in servers or [] if entry.get("name") == name), None)
        if info is None:
            warn(self, title, tr("{name} is no longer defined (sandbox-ai mcp list).", name=printable(name)))
            return
        if "kind" not in info:
            warn(self, title, tr("The sandbox-ai of {host} cannot change a server's properties yet: update it there.",
                                 host=printable(host)))
            return
        dialog = MF.ServerPropertiesDialog(self, self.sai, info, self.catalog_entry(host, info), host,
                                           MF.run_submit(self.sai, host, owner=self), values=values)
        # The secrets' names for the variables' choosers (never their values), read meanwhile.
        background(lambda: [name for name, _where in self.sai.host_secrets(host)[1]], timeout=60,
                   done=lambda names, failed: alive(dialog) and failed is None and dialog.env.set_secrets(names))
        if widgets.exec_dropped(dialog) == QDialog.DialogCode.Accepted and getattr(dialog, "result_text", ""):
            short_notice(self, title, dialog.result_text)
        self.refresh()

    def catalog_entry(self, host, info):
        """The loaded catalog entry server INFO was added from (its definition's "source"), for the folders it takes;
        None when the catalogs of HOST are not loaded (or only listed: another host's lines name no folders)."""
        source = str((info.get("definition") or {}).get("source") or "")
        if not source or (self.catalog_of or (None, ""))[0] != host:
            return None
        for key, entry in self.entries.items():
            if not entry.get("_listed") and (entry.get("id") == source or key == source):
                return entry
        return None

    def details(self):
        """Details… of the catalog entry selected: its description, notes, network, folders, variables and the
        limits it recommends."""
        key = selected(self.catalog)
        entry = self.entries.get(key or "")
        if not entry:
            inform(self, tr("Details…").rstrip("…"), tr("Load the catalogs and select an entry first."))
            return
        lines = [str(entry.get("title") or key), "", str(entry.get("description") or "")]
        if entry.get("notes"):
            lines += ["", tr("Notes: {text}", text=entry["notes"])]
        network = str(backend.mcp_network_word(entry.get("network", "none"))) + (
            f" ({', '.join(map(str, entry.get('hosts', [])))})"
                                                       if entry.get("hosts") else "")
        lines += ["", tr("Network: {value}", value=network)]
        folders = [str(m.get("target")) + (f" ({tr('required')})" if m.get("required") else "")
                   for m in entry.get("mounts", []) if isinstance(m, dict)]
        if folders:
            lines.append(tr("Folders in the container: {list}", list=", ".join(folders)))
        variables = [str(v.get("name")) for v in entry.get("env", []) if isinstance(v, dict)]
        if variables:
            lines.append(tr("Variables: {list}", list=", ".join(variables)))
        if isinstance(entry.get("limits"), dict) and entry["limits"]:
            lines.append(tr("Recommended limits: {list}", list=", ".join(f"{k} {v}" for k, v in entry["limits"].items())))
        if entry.get("page"):
            lines.append(str(entry["page"]))
        widgets.show_text_window(self, printable(key), printable_text("\n".join(lines)))

    def copy_from_host(self):
        """From another host…: a server of another host copied to the host shown (checked first in the dialog, asked
        first here: mcp-copy, and mcp-replace where one of that name is replaced)."""
        host = self.host()
        dialog = McpCopyDialog(self, self.sai, host)
        if widgets.exec_dropped(dialog) != QDialog.DialogCode.Accepted:
            return
        source, name, choices = dialog.values()
        title = tr("MCP server from another host to {host}", host=printable(host)) if host != LOCAL else \
            tr("MCP server from another host to this machine")
        if not ask_first(self, "mcp-copy", title, copy_question(source, name, host, None, choices), tr("Copy")):
            return
        if choices.get("replace") and not ask_first(self, "mcp-replace", title, tr(
                "An MCP server {name} is there already: replace its definition for every start that uses it?",
                name=printable(choices.get("as_name") or name)), tr("Replace")):
            return
        self.catalog_status.setText(tr("Copying {name} from {source}…", name=printable(name), source=printable(source))
                                    if source != LOCAL else tr("Copying {name} from this machine…", name=printable(name)))
        background(lambda: self.sai.host_mcp_copy(source, host, [name], dry_run=False, **choices), owner=self,
                   work=True, source=self.copy_button, timeout=3700,
                   done=lambda result, error: self.copied(title, name, result, error))

    def copy_to_host(self):
        """Copy NAME to another host…: the server selected copied from the host shown to a host chosen in the dialog
        (checked there first, asked first here: mcp-copy, and mcp-replace where one of that name is replaced)."""
        name = selected(self.servers)
        if not name or not re.fullmatch(backend.MCP_NAME, name):
            inform(self, tr("Copy to another host…").rstrip("…"), tr("Select a server first."))
            return
        source = self.host()
        dialog = McpCopyDialog(self, self.sai, server=(source, name))
        if widgets.exec_dropped(dialog) != QDialog.DialogCode.Accepted:
            return
        source, name, choices = dialog.values()
        target = dialog.target
        title = tr("Copy {name} to another host", name=printable(name))
        if not ask_first(self, "mcp-copy", title, copy_question(source, name, target, None, choices), tr("Copy")):
            return
        if choices.get("replace") and not ask_first(self, "mcp-replace", title, tr(
                "An MCP server {name} is there already: replace its definition for every start that uses it?",
                name=printable(choices.get("as_name") or name)), tr("Replace")):
            return
        self.catalog_status.setText(tr("Copying {name} to {host}…", name=printable(name), host=printable(target))
                                    if target != LOCAL else tr("Copying {name} to this machine…", name=printable(name)))
        background(lambda: self.sai.host_mcp_copy(source, target, [name], dry_run=False, **choices), owner=self,
                   work=True, source=self.copy_to_button, timeout=3700,
                   done=lambda result, error: (self.copied(title, name, result, error, target), self.update_copy_to()))

    def copied(self, title, name, result, error, there=None):
        """What the copy said: here (THERE None: From another host…) or to the host THERE (Copy NAME to another
        host…)."""
        self.refresh()
        if error is not None or blocked_copy(result):
            from .mcp_copy_view import plan_lines
            reason = printable_text(error)[:1500] if error is not None else "\n".join(plan_lines(result))[:3000]
            self.catalog_status.setText(tr("{name} was not copied.", name=printable(name)) + "\n" + reason)
            warn(self, title, tr("Not copied: {reason}", reason=reason), modal=False)
            return
        servers = ", ".join(printable(str(plan.get("server"))) for plan in result.get("servers") or []
                            if isinstance(plan, dict))
        if there == LOCAL:
            self.catalog_status.setText(tr("{name} copied to this machine: use it with --mcp {there}.",
                                           name=printable(name), there=servers or printable(name)))
            return
        if there is not None:
            self.catalog_status.setText(tr("{name} copied to {host}: use it there with --mcp {there}.",
                                           name=printable(name), host=printable(there), there=servers or printable(name)))
            return
        self.catalog_status.setText(tr("{name} copied: it is in the list above; use it with --mcp {local}.",
                                       name=printable(name), local=servers or printable(name)))

    def attach(self):
        name = selected(self.servers)
        if not name:
            inform(self, tr("Attach to…"), tr("Select a server first."))
            return
        host = self.host()
        background(self.sai.host_mcp_targets, host, owner=self, source=self.server_buttons, timeout=90,
                   done=lambda targets, error: self.attach_targets_read(host, name, targets, error))

    def attach_targets_read(self, host, name, targets, error):
        if error is not None:
            warn(self, tr("Attach to…"), printable_text(str(error)))
            return
        if not targets:
            # (dead-end R27: "No kept agent start to attach it to: start one" with only OK - a start with it offered:
            # --mcp NAME put onto the Board's start on that host, then started there)
            from . import start_offer
            start_offer.offer(self, host, tr("No kept agent start to attach {name} to.", name=printable(name)),
                              tr("Attach to…").rstrip("…"), options=(["--mcp", name], []))
            return
        dialog = AttachServerDialog(self, name, targets)
        if widgets.exec_dropped(dialog) != QDialog.DialogCode.Accepted:
            return
        start, restart = dialog.values()
        applog.log("INFO", "mcp", f"Attach to…: the MCP server {printable(name)} on {printable(host)} for "
                   f"{printable(start)}" + (" (restarting it now)" if restart else ""))
        text = tr("Give {start} the tools of the MCP server {name}?", start=printable(start), name=printable(name))
        if restart:
            text += " " + tr("A running {start} is stopped and started again for it: what runs in it now ends.",
                             start=printable(start))
        if host != LOCAL:
            text = tr("On {host}: {text}", host=printable(host), text=text)
        if not ask_first(self, "mcp-restart" if restart else "mcp-attach", tr("Attach to…").rstrip("…"), text,
                         tr("Attach")):
            return

        def live():  # (kept for after a restart of a running start: Attach live now - asked above, as mcp-attach)
            background(lambda: self.sai.host_mcp_attach_live(host, start, name), owner=self, work=True,
                       source=self.server_buttons, timeout=630, done=lambda result, error: self.attached(
                           name, result, error, host=host, start=start, again=live))

        def attach(again=()):
            background(lambda: self.sai.host_mcp_attach(host, name, start, restart, again) if again else
                       self.sai.host_mcp_attach(host, name, start, restart), owner=self, source=self.server_buttons,
                       work=True, timeout=630, done=lambda result, error: self.attached(
                           name, result, error, host=host, start=start, again=lambda: attach(again), live=live))
        if restart and running(targets, start):  # (no terminal to ask on: what its run released for the run is
            # asked about before the restart; a start that does not run has no run to release anything)
            stop_keep.again_before(self, self.sai, host, start, attach, source=self.server_buttons,
                                   runner=background, kept=True, command="mcp")
        else:
            attach()

    def attached(self, name, result, error, host=LOCAL, start=None, again=None, live=None):
        """What Attach to… did. Refused with what fixes it (the server not defined on that host, the start paused,
        only a restart gives it): offered and done there, then attached again (live_fixes). Kept for after a
        restart of a running start: Attach live now and Restart now as buttons, never the lines to copy (audit 5
        F13)."""
        applog.log("INFO" if error is None else "WARNING", "mcp", f"Attach to…: {printable(name)} " + (
            "attached" if error is None else f"not attached: {applog.error_text(error)}"))
        title = tr("Attach to…")
        if error is not None and again is not None and live_fixes.handled(
                self, self.sai, host, live_fixes.refusal(error=error), again, title.rstrip("…"), start=start):
            self.refresh()
            return
        if error is not None:
            warn(self, title, printable_text(str(error)))
        elif result.get("attached") == "after a restart" and start and live is not None:
            self.after_a_restart(host, name, start, live)
        else:
            short_notice(self, title, printable(result.get("message") or ""))
        self.refresh()

    def after_a_restart(self, host, name, start, live):
        """The server is kept for START, which runs and reaches it only after a restart: the two ways on as buttons -
        LIVE() (mcp attach --live: asked already, with Attach to…), or the start restarted now with it (asked as
        Attach to… with Restart asks - its run ends - what its run released asked about first)."""
        title = tr("Attach to…").rstrip("…")
        text = tr("{start} reaches the MCP server {name} from its next start on, not now.", start=printable(start),
                  name=printable(name))
        answer = widgets.choose(self, title, text, [("live", tr("Attach live now")), ("restart", tr("Restart now"))],
                                cancel=tr("Later"))
        if answer == "live":
            live()
        elif answer == "restart" and ask_first(self, "mcp-restart", title, tr(
                "A running {start} is stopped and started again for it: what runs in it now ends.",
                start=printable(start)), tr("Restart now")):
            def attach(again=()):
                background(lambda: self.sai.host_mcp_attach(host, name, start, True, again) if again else
                           self.sai.host_mcp_attach(host, name, start, True), owner=self, source=self.server_buttons,
                           work=True, timeout=630, done=lambda result, error: self.attached(name, result, error,
                                                                                            host=host, start=start))
            stop_keep.again_before(self, self.sai, host, start, attach, source=self.server_buttons,
                                   runner=background, kept=True, command="mcp")

    def server(self, action):
        names = [name for name in widgets.selected_keys(self.servers) if name]
        if action == "stop" and len(names) > 1:
            self.stop_servers(names)
            return
        name = selected(self.servers)
        if not name:
            applog.log("DEBUG", "mcp", f"mcp {action}: no server selected")
            return
        host = self.host()
        applog.log("INFO", "mcp", f"mcp {action}: {printable(name)} on {printable(host)} asked")
        if action == "start":  # its options first: the starts it may be for are read in the background
            background(self.sai.host_mcp_targets, host, owner=self, source=self.server_buttons, timeout=90,
                       done=lambda targets, error: self.start_server(host, name, targets if error is None else []))
            return
        text = tr("Stop {what}? Agents that use it lose it until it is started again.",
                  what=tr("MCP server {name}", name=printable(name)))
        if host != LOCAL:
            text = tr("On {host}: {text}", host=printable(host), text=text)
        if action == "stop" and not ask_first(self, "start-stop", tr("Stop"), text, tr("Stop")):
            return
        background(lambda: self.sai.host_run(host, "mcp", action, name, timeout=300), owner=self, work=True,
                   source=self.server_buttons, timeout=330, done=lambda result, error: self.server_done(action, result,
                                                                                                       error))

    def keep_token(self, host, server, secret, again):
        """The token of SERVER that is not set (the secret SECRET): asked for hidden, kept on HOST (secrets set there,
        the value on standard input), then AGAIN (the start). True when asked and kept in the background."""
        where = "" if host == LOCAL else " " + tr("on {host}", host=printable(host))
        value = widgets.ask_secret_value(self, tr("Keep the key"), tr(
            "The MCP server {name} needs its token{where}. It is kept as the secret {secret} and never shown or "
            "logged.", name=printable(server), where=where, secret=printable(secret)), tr("Keep"))
        # (the launcher said it is not set: nothing is replaced - the policy's question for a secret that exists)
        if not value or not ask_first(self, "secret-replace", tr("Keep the key"), printable(secret), tr("Keep"),
                                      detail={"exists": False}):
            return False

        def kept(result, error):
            status, out, err = outcome(result, error)
            if status != 0:
                warn(self, tr("Keep the key"), printable_text((err or out).strip())[-600:], unlock_host=host)
                return
            again()
        import functools
        # (the value is held by the partial alone; what= keeps it out of the log)
        background(functools.partial(self.sai.set_secret, secret, value, host), owner=self, work=True, timeout=120,
                   source=self.server_buttons, done=kept, what=f"sandbox-ai secrets set {secret} on {host} (a token)")
        return True

    def removable(self, name):
        """Whether server NAME is in the host's mcp.json as far as the list says: not the built-in one, not a team's
        board (those are in no mcp.json)."""
        origin = next((str(row[4]) for row in getattr(self, "server_rows", []) if row and row[0] == name
                       and len(row) > 4), "")
        kind = origin.split(",", 1)[0].strip()
        return name != "demo" and kind not in (tr("built-in"), "built-in", tr("team"), "team")

    def update_remove(self):
        names = [name for name in widgets.selected_keys(self.servers) if name]
        set_enabled(self.remove_button, bool(names) and all(self.removable(name) for name in names),
                    tr("Select a server first.") if not names else
                    tr("Built in or a team's board: it is in no mcp.json, nothing to remove."))

    def remove_servers(self):
        """Remove…: one question naming the servers selected (mcp-remove), then `mcp remove NAME --yes --json` for
        each on the host shown; the list read again."""
        names = [name for name in widgets.selected_keys(self.servers) if name and self.removable(name)]
        if not names:
            return
        host = self.host()
        text = tr("Remove the MCP server {name}? Its instances stop; the starts that use it go without it.",
                  name=printable(names[0])) if len(names) == 1 else several(tr(
                    "Remove these MCP servers? Their instances stop; the starts that use one go without it."),
                    [printable(name) for name in names])
        if host != LOCAL:
            text = tr("On {host}: {text}", host=printable(host), text=text)
        if not ask_first(self, "mcp-remove", tr("Remove…").rstrip("…"), text, tr("Remove…").rstrip("…")):
            return

        def done(outcomes):
            report_each(self, tr("Remove…").rstrip("…"), outcomes, printable)
            self.refresh()
        run_each(lambda name: self.sai.host_run(host, "mcp", "remove", name, "--yes", "--json", timeout=300), names,
                 owner=self, source=self.server_buttons, timeout=330 * len(names), done=done)

    def stop_servers(self, names):
        """Stop with several servers selected: one question naming them, then each (mcp stop NAME)."""
        host = self.host()
        text = several(tr("Stop these {count} MCP servers? Agents that use one lose it until it is started again.",
                          count=len(names)), [printable(name) for name in names])
        if host != LOCAL:
            text = tr("On {host}: {text}", host=printable(host), text=text)
        if not ask_first(self, "start-stop", tr("Stop"), text, tr("Stop")):
            return

        def done(outcomes):
            report_each(self, tr("Stop"), outcomes, printable)
            self.server_done("stop", (0, "", ""), None)
        run_each(lambda name: self.sai.host_run(host, "mcp", "stop", name, timeout=300), names, owner=self,
                 source=self.server_buttons, timeout=330 * len(names), done=done)

    def start_server(self, host, name, targets):
        """`sandbox-ai mcp start` with the dialog's options; for a start it is attached to it too (asked first:
        mcp-attach, and start-restart where that start is restarted now)."""
        dialog = McpStartDialog(self, name, targets, host)
        if widgets.exec_dropped(dialog) != QDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        try:
            args = backend.mcp_start_args(name, **values)
        except ValueError as exc:
            warn(self, tr("Start {name}", name=printable(name)), printable_text(exc))
            return
        where = tr("On {host}: ", host=printable(host)) if host != LOCAL else ""
        start = values["for_start"]
        if values["restart"] and not ask_first(self, "start-restart", tr("Start {name}", name=printable(name)), where + tr(
                "Start {name} for {start} and restart {start} now? What runs in it ends; the agent continues its "
                "conversation.", name=printable(name), start=printable(start)), tr("Restart")):
            return
        if start and not values["restart"] and not ask_first(
                self, "mcp-attach", tr("Start {name}", name=printable(name)), where + tr(
                    "Give {start} the tools of the MCP server {name}?", start=printable(start), name=printable(name)),
                tr("Attach")):
            return

        def started(again=(), plain=False):
            words = backend.mcp_start_args(name, **values, again=again) if again else args
            words = [word for word in words if word != "--json"] if plain else words

            def done(result, error):
                if not plain and not start and error is None and isinstance(result, tuple) and len(result) == 3 \
                        and result[0] != 0 and backend.START_JSON_OLDER in str(result[2]):
                    started(again, plain=True)  # (a host before 0.2.91: --json only with --for)
                    return
                self.server_done("start", result, error, quiet=not start, host=host, again=started, start=start)
            background(lambda: self.sai.host_run(host, *words, timeout=300), owner=self, source=self.server_buttons,
                       work=True, timeout=330, done=done)
        if values["restart"] and running(targets, start):  # (no terminal to ask on: what its run released for the
            # run is asked about first)
            stop_keep.again_before(self, self.sai, host, start, started, source=self.server_buttons,
                                   runner=background, kept=True, command="mcp")
        else:
            started()

    def server_done(self, action, result, error, quiet=True, host=LOCAL, again=None, start=None):
        """What Start… or Stop did. A start refused with what fixes it - for a start: a paused session, only a restart
        gives it, something to add on its host (live_fixes, as Attach to…); a token that is not set: asked for and
        kept on that host - is fixed there and started AGAIN, never the launcher's lines in a box (dead-end audit
        r2, A7)."""
        status, out, err = outcome(result, error)
        applog.log("INFO" if status == 0 else "WARNING", "mcp", f"mcp {action}: exit status {status}")
        title = tr("Start…").rstrip("…") if action == "start" else tr("Stop")
        if status != 0 and again is not None and error is None and live_fixes.handled(
                self, self.sai, host, live_fixes.refusal(result=(status, out, err)), again, title, start=start):
            self.refresh()
            return
        token = TOKEN_NOT_SET.search(out + err) if status != 0 and again is not None else None
        if token and self.keep_token(host, token[1], token[2], again):
            return
        if status != 0:  # (a refusal printed as JSON, nothing to fix: its words, never the JSON - app2 r3)
            refused = live_fixes.refusal(result=(status, out, err))
            warn(self, title, printable_text(str(refused)) if refused is not None else (out + err).strip())
        elif not quiet:  # for a start: what it says (JSON: its message)
            try:
                said = json.loads(out).get("message") or out
            except (ValueError, AttributeError, RecursionError):
                said = out
            short_notice(self, f"mcp {action}", printable_text(str(said)).strip())
        self.refresh()

    def load_catalog(self, auto=False):
        """The catalogs come over the network: fetched in a thread (this machine's catalog module, or `sandbox-ai mcp
        catalog [--catalog SOURCE]` on the host chosen)."""
        self.catalog_requested = True
        host, source = self.host(), self.catalog_source.text().strip()
        try:
            backend.catalog_options([source] if source else [])
        except ValueError as exc:
            self.catalog_status.setText(printable_text(exc))
            return
        self.catalog_status.setText(tr("Loading the catalogs…"))
        background(self.sai.host_mcp_catalog, host, [source] if source else [], owner=self, source=self.load_button,
                   timeout=180, done=lambda result, error: self.catalog_loaded(result, error, auto, (host, source)))

    def catalog_loaded(self, result, error, auto=False, of=(LOCAL, "")):
        if of[0] != self.host():  # read for a host left meanwhile: never listed under (nor added on) this one's page
            return
        entries, problems = result if error is None else ([], [str(error)])
        self.catalog_of = of
        self.catalog_status.setText(tr("{count} entries", count=len(entries)) if not problems else
                                    "\n".join(printable_text(problem) for problem in problems))
        if auto:
            problems = []  # loaded by itself: said on the page, not in a dialog
        self.entries = {f"{prefix}:{e.get('name')}": e for prefix, e in entries}
        rows = sorted(self.entries.items())
        signatures = [(e.get("_signature") or {}).get("state", "unsigned") for _key, e in rows]
        fill(self.catalog, [[key, str(backend.mcp_network_word(e.get("network", ""))) + (
                                 " " + ",".join(e.get("hosts", [])) if e.get("hosts") else ""),
                             e.get("title", ""), tr("yes") if e.get("digest") else tr("build here") if (
                                 e.get("terms") or {}).get("build_only") else tr("not yet"),
                             tr("signed") if signature == "good" else tr("signature bad") if signature == "bad" else
                             tr("unsigned"), e.get("_catalog_name") or key.partition(":")[0]]
                            for (key, e), signature in zip(rows, signatures)],
             tooltips=[None if signature == "good" else tr(
                 "Its catalog is not signed by a trusted key (sandbox/mcp-signers): sandbox-ai adds it only with "
                 "--unsigned.") if signature != "bad" else tr("Its catalog's signature does not verify: sandbox-ai "
                                                              "refuses it.") for signature in signatures])
        # the signature as a badge: only its cell in the colour of its state
        colors = {tr("signature bad"): "bad", tr("unsigned"): "warn", tr("signed"): "ok"}
        for row in range(self.catalog.rowCount()):
            item = self.catalog.item(row, 4)
            if item is not None and item.text() in colors:
                item.setForeground(QColor(theme.color(colors[item.text()])))
        if problems:
            warn(self, tr("Catalogs"), "\n".join(printable_text(problem) for problem in problems))
        if self.__dict__.pop("burp_wanted", False) and not problems and any(
                entry.get("name") == "burp" for entry in self.entries.values()):
            self.add_burp()

    def add(self):
        key = selected(self.catalog)
        entry = self.entries.get(key or "")
        if not entry:
            widgets.inform(self, tr("Add"), tr("Load the catalogs and select an entry first."))
            return
        if entry.get("_listed") and "_known_mounts" not in entry:
            # A host older than 0.1.95 says the entry's line alone: which folders it takes, as this machine's own
            # read of the catalogs says (in the background; nothing known then: typed in all the same).
            background(lambda: self.sai.host_mcp_catalog(LOCAL), owner=self, source=self.add_button, timeout=180,
                       done=lambda result, error: self.add_known(key, entry, result, error))
            return
        self.add_entry(key, entry)

    # -- several catalog entries at once: Add selected, Add all --

    def add_skip_reason(self, key, entry, there):
        """Why KEY (its catalog ENTRY) is not added with its defaults - nothing is guessed: the words, or None when it
        is. THERE: the names of the servers the host has already."""
        if key.split(":")[-1] in there:
            return tr("is there already")
        if (entry.get("_signature") or {}).get("state", "unsigned") != "good":
            return tr("its catalog is not signed by a trusted key (Add… asks)")
        if entry.get("_listed"):
            return tr("its folders and variables are not known here (Add… asks)")
        if backend.mcp_entry_unpublished(entry):
            return tr("it has no signed image yet (Add… builds it from its source after a question)")
        needed = [printable(str(v.get("name"))) for v in entry.get("env") or []
                  if isinstance(v, dict) and v.get("required") is not False]
        if needed:
            return tr("it needs a value of yours: {names} (Add… asks for it)", names=", ".join(needed))
        folders = [printable(str(m.get("target"))) for m in entry.get("mounts") or []
                   if isinstance(m, dict) and m.get("required")]
        if folders:
            return tr("it needs a folder of yours: {names} (Add… asks for it)", names=", ".join(folders))
        if backend.mcp_network(entry.get("network", "")) == "lan":
            return tr("it asks to reach your local network (Add… asks first)")
        if any(k == key for _h, k in self.__dict__.get("adding", {})):
            return tr("is being added already")
        return None

    def add_selected(self):
        """Add selected: the catalog entries selected, each with its defaults."""
        keys = [self.catalog.item(row, 0).text() for row in widgets.selected_rows(self.catalog)]
        if not keys:
            widgets.inform(self, tr("Add"), tr("Load the catalogs and select an entry first."))
            return
        self.add_many(keys)

    def add_all(self):
        """Add all: every catalog entry that is not in the list yet, each with its defaults."""
        if not self.entries:
            widgets.inform(self, tr("Add"), tr("Load the catalogs first."))
            return
        self.add_many(sorted(self.entries), every=True)

    def add_many(self, keys, every=False):
        """The plan of KEYS first (what is added, what is skipped and why), asked once, then one `mcp add` after the
        other in the background with the progress in the page's message, a summary at the end."""
        if self.add_queue or self.__dict__.get("adding"):
            warn(self, tr("Add"), tr("Servers are being added: wait until they are."))
            return
        host, source = self.catalog_of or (self.host(), "")
        there = {self.servers.item(r, 0).text() for r in range(self.servers.rowCount())} if host == self.host() \
            else set()
        todo, skipped, present = [], [], 0
        for key in keys:
            entry = self.entries.get(key)
            if entry is None:
                continue
            why = self.add_skip_reason(key, entry, there)
            if why is None:
                todo.append(key)
            elif every and key.split(":")[-1] in there:
                present += 1  # (Add all: what is there is no news)
            else:
                skipped.append((key, why))
        listing = "\n".join(f"- {printable(key)}: {why}" for key, why in skipped)
        if not todo:
            self.explain_skipped(skipped)
            said = tr("Nothing to add.") + (" " + tr("{count} are there already.", count=present) if present else "")
            if skipped:  # (why each was skipped: read in a box)
                inform(self, tr("Add"), said + "\n\n" + tr("Skipped:") + "\n" + listing)
            else:
                short_notice(self, tr("Add"), said)
            return
        where = tr("On {host}: ", host=printable(host)) if host != LOCAL else ""
        question = where + tr("Add these {count} servers with their defaults, one after the other? Each image is pulled "
                              "by its digest after its catalog's signature was checked; this can take a while.",
                              count=len(todo)) + "\n\n" + widgets.listing([printable(key) for key in todo])
        if skipped:
            question += "\n\n" + tr("Skipped (they need something of yours):") + "\n" + listing
        if not confirm(self, tr("Add servers"), question, tr("Add")):
            return
        applog.log("INFO", "mcp", f"Add several: {', '.join(printable(key) for key in todo)} on {printable(host)}"
                   + (f"; skipped {', '.join(printable(key) for key, _ in skipped)}" if skipped else ""))
        self.add_queue, self.add_total, self.add_results, self.add_stopped = list(todo), len(todo), [], []
        self.add_skipped, self.add_present, self.add_host, self.add_source = skipped, present, host, source
        self.add_next()

    def add_next(self):
        if not self.add_queue:
            self.adds_ended()
            return
        key = self.add_queue.pop(0)
        number = self.add_total - len(self.add_queue)
        host = self.add_host
        self.add_stop_button.setVisible(bool(self.add_queue))
        try:
            args, _writable = backend.mcp_add_args(entry=key, catalogs=[self.add_source] if self.add_source else [])
        except ValueError as exc:
            self.add_results.append((key, 1, printable_text(exc)))
            self.add_next()
            return
        self.__dict__.setdefault("adding", {})[(host, key)] = True
        self.catalog_status.setText(tr("Adding {number} of {total}: {name}…", number=number, total=self.add_total,
                                       name=printable(key)))
        background(lambda: self.sai.host_run(host, *args, timeout=900), owner=self, work=True, timeout=930,
                   done=lambda result, error, key=key: self.add_one_done(key, result, error))

    def stop_adding(self):
        """The server being added goes on (its command runs to its end); the ones still waiting are left, named in the
        summary."""
        self.add_stopped += list(self.add_queue)
        self.add_queue = []
        self.add_stop_button.hide()

    def add_one_done(self, key, result, error):
        self.__dict__.setdefault("adding", {}).pop((self.add_host, key), None)
        status, out, err = outcome(result, error)
        said = printable_text((out + err).strip())
        applog.log("INFO" if status == 0 else "WARNING", "mcp", f"Add several: {printable(key)} on "
                   f"{printable(self.add_host)} " + ("added" if status == 0 else
                                                      f"not added (exit status {status})\n{applog.tail(out + err)}"))
        self.add_results.append((key, status, said_fix.ending(said)[:600] if said and status != 0 else ""))
        self.add_next()

    def adds_ended(self):
        """The servers of the plan were tried: what was added, what failed (with why), what was skipped."""
        added = [printable(key) for key, status, _why in self.add_results if status == 0]
        failed = [(printable(key), why) for key, status, why in self.add_results if status != 0]
        self.add_results = []
        lines = [tr("Added {count}: {names}", count=len(added), names=", ".join(added)) if added else
                 tr("Nothing was added.")]
        if failed:
            lines.append(tr("Failed: {names}", names=", ".join(key for key, _ in failed)))
        if self.add_skipped:
            lines.append(tr("Skipped: {names}", names=", ".join(printable(key) for key, _ in self.add_skipped)))
        stopped, self.add_stopped = self.add_stopped, []
        if stopped:
            lines.append(tr("Stopped, not added: {names}", names=", ".join(printable(key) for key in stopped)))
        self.add_stop_button.hide()
        self.catalog_status.setText("\n".join(lines))
        self.explain_skipped(self.add_skipped)
        self.refresh()
        details = [f"{key}: {why}" for key, why in failed] + [f"{printable(key)}: {why}" for key, why in
                                                                 self.add_skipped]
        (warn if failed or stopped else inform)(self, tr("Add servers"), "\n".join(lines),
                                                 details="\n".join(details) or None,
                                     modal=False)

    def explain_skipped(self, skipped):
        """What was skipped says why on its row of the catalog (its tooltip) and its first row is selected: Add… is
        then one click, asking for what the entry needs."""
        first = None
        for key, why in skipped:
            row = widgets.find_row(self.catalog, key)
            item = self.catalog.item(row, 0) if row is not None and row >= 0 else None
            if item is not None:
                item.setToolTip(safe_tooltip(tr("Not added with the others: {why}", why=why)))
                first = row if first is None else first
        if first is not None:
            self.catalog.selectRow(first)

    def add_known(self, key, entry, result, error):
        """The folders this machine's catalog names for KEY (another host's line alone), then Add… for it."""
        found = dict((f"{prefix}:{e.get('name')}", e) for prefix, e in (result[0] if error is None and result else []))
        known = found.get(key) or next((e for e in found.values() if e.get("name") == entry.get("name")), None)
        entry["_known_mounts"] = [m for m in (known or {}).get("mounts", []) if isinstance(m, dict)]
        self.add_entry(key, entry)

    def add_entry(self, key, entry):
        host, catalog = self.catalog_of or (self.host(), "")
        dialog = AddServerDialog(self, entry, host, catalog)
        if widgets.exec_dropped(dialog) != QDialog.DialogCode.Accepted:
            return
        # (the entry the dialog showed: run_add's "no published image, build it" reads it - not only self.entries,
        # which has no entry of another host's catalog: an empty one was taken as unpublished and built)
        self.__dict__.setdefault("entries_added", {})[(host, key)] = entry
        title = tr("Add {name}", name=printable(key)) if host == LOCAL else \
            tr("Add {name} on {host}", name=printable(key), host=printable(host))
        try:
            values = dialog.values(key)
            args, writable = backend.mcp_add_args(**values)
        except ValueError as exc:
            warn(self, title, printable_text(exc))
            return
        where = tr("On {host}: ", host=printable(host)) if host != LOCAL else ""
        applog.log("INFO", "mcp", f"Add: {printable(key)} from {printable(catalog or 'the default catalogs')} on "
                   f"{printable(host)} as {printable(values.get('name_as') or key)}"
                   + (", unsigned" if values.get("unsigned") else "")
                   + (f", writable folders {printable(', '.join(writable))}" if writable else ""))
        if values["unsigned"] and not ask_first(self, "mcp-unsigned", title, where + tr(
                "Add {name} although its catalog is not signed by a trusted key? Nothing checked that the catalog is "
                "the one its publisher wrote.", name=printable(key)), tr("Add unsigned")):
            return
        if values.get("network") == "lan" and not ask_first(self, "mcp-lan", title, where + tr(
                "Let the MCP server {name} reach your local network and this host, not only the internet (internet + "
                "LAN)?", name=printable(key)), tr("Allow the LAN")):
            return
        if values.get("network") == "internet" and not ask_first(self, "mcp-internet", title, where + tr(
                "Let the MCP server {name} reach the whole internet, whatever the allow-list of the session that uses "
                "it says (internet)?", name=printable(key)), tr("Allow the internet")):
            return
        if writable and not ask_first(self, "mcp-writable-mount", title, where + tr(
                "Let the MCP server {name} change these folders of its host: {list}?", name=printable(key),
                list=printable(", ".join(writable))), tr("Add")):
            return
        listed = [self.servers.item(r, 0).text() for r in range(self.servers.rowCount())] if host == self.host() else []
        if values["name_as"] in listed and not ask_first(self, "mcp-replace", title, where + tr(
                "An MCP server {name} is there already: replace its definition for every start that uses it?",
                name=printable(values["name_as"])), tr("Replace")):
            return
        if host != LOCAL and [m for m in values.get("mounts") or [] if m[1] != backend.MCP_DEFAULT_FOLDER]:
            # Another host's folders (a default is none: sandbox-ai there makes it): looked at there first (over SSH, as its folder chooser does) - one that is not a
            # folder said here, a read-only one that is not there offered to be made there. Before, `mcp add` there
            # refused it with its own words alone ("... is not there on this machine"; user report 2026-11-19).
            self.look_at_host_folders(host, key, values, args)
            return
        self.run_add(host, key, values, args)

    def look_at_host_folders(self, host, key, values, args):
        """The folders of VALUES looked at on HOST over SSH and SFTP in the background, then host_folders_read."""
        paths = list(dict.fromkeys(source for _target, source, _mode in values["mounts"]
                                   if source != backend.MCP_DEFAULT_FOLDER))
        try:
            target = RC.host_target(self.sai, host)
        except Exception as exc:  # noqa: BLE001 - no SSH host of sandbox-ai here: sandbox-ai there checks them
            self.host_folders_read(host, key, values, args, None, exc)
            return
        self.catalog_status.setText(tr("Looking at the folders on {host}…", host=printable(host)))

        def look():
            from . import remote
            root = remote.RemoteRoot(target, "/", ssh=RC.SSH, known_hosts=RC.KNOWN_HOSTS, config=RC.SSH_CONFIG)
            try:
                return remote.folder_states(root, paths)
            finally:
                root.close()
        background(look, owner=self, timeout=120,
                   done=lambda states, error: self.host_folders_read(host, key, values, args, states, error))

    def host_folders_read(self, host, key, values, args, states, error):
        """The folders of an MCP server added on HOST, as that host has them (remote.folder_states): all there - added;
        not a folder (a file, a link: never followed) or not absolute - said, nothing added; a read-only one that is
        not there - made there after a yes (a writable one `mcp add` makes itself), then added. Not looked at (no
        SSH connection of the app's own): added, and sandbox-ai there checks them."""
        title = tr("Add {name} on {host}", name=printable(key), host=printable(host))
        if error is not None:
            applog.log("INFO", "mcp", f"Add: the folders of {printable(key)} could not be looked at on "
                       f"{printable(host)} ({applog.error_text(error)}): sandbox-ai there checks them")
            self.run_add(host, key, values, args)
            return
        modes = {}
        for _target, source, mode in values["mounts"]:
            if source != backend.MCP_DEFAULT_FOLDER:  # (a default is made there by sandbox-ai, never over SSH)
                modes[source] = "rw" if mode == "rw" or modes.get(source) == "rw" else "ro"
        bad = [(path, state) for path, state in states.items() if state in ("file", "link", "relative")]
        if bad:
            words = {"file": tr("is not a folder"), "link": tr("is a symbolic link (not followed)"),
                     "relative": tr("is no absolute path")}
            text = "\n".join(f"{printable(path)} {words[state]}" for path, state in bad)
            self.catalog_status.setText(tr("{name} was not added.", name=printable(key)) + "\n" + text)
            warn(self, title, tr("These folders of {host} cannot be given to {name}:", host=printable(host),
                                 name=printable(key)) + "\n" + text + "\n\n" +
                 tr("Choose folders of {host} (… lists them there), then add it again.", host=printable(host)))
            return
        missing = [path for path, state in states.items() if state == "missing" and modes.get(path) != "rw"]
        if not missing:
            self.run_add(host, key, values, args)
            return
        if not confirm(self, title, tr(
                "Not there on {host}: {list}\n\nCreate these folders there (empty, only you can open them) and add "
                "{name} with them, read-only?", host=printable(host), list="\n".join(printable(p) for p in missing),
                name=printable(key)), tr("Create and add")):
            self.catalog_status.setText(tr("{name} was not added: its folders are not there on {host}.",
                                           name=printable(key), host=printable(host)))
            return
        applog.log("INFO", "mcp", f"Add: {printable(key)} on {printable(host)}: creating its folders there: "
                   + printable(", ".join(missing)))

        def made(result, failed):
            if failed is not None:
                said = printable_text(failed)
                self.catalog_status.setText(tr("{name} was not added.", name=printable(key)) + "\n" + said)
                warn(self, title, tr("The folders could not be created on {host}: {error}", host=printable(host),
                                     error=said))
                return
            self.run_add(host, key, values, args)
        try:
            target = RC.host_target(self.sai, host)
        except Exception as exc:  # noqa: BLE001 - (it was there a moment ago: said as the folders' failure)
            made(None, exc)
            return

        def make():
            from . import remote
            root = remote.RemoteRoot(target, "/", ssh=RC.SSH, known_hosts=RC.KNOWN_HOSTS, config=RC.SSH_CONFIG)
            try:
                return remote.make_folders(root, missing)
            finally:
                root.close()
        background(make, owner=self, work=True, timeout=120, done=made)

    def run_add(self, host, key, values, args):
        """`mcp add` for KEY in the background, each server its own (user 2026-11-19: another one can be added while
        one is: `mcp add` writes the server list under its file lock); the Add button stays usable, the same server
        is not added twice at once."""
        entry = self.__dict__.get("entries_added", {}).get((host, key)) or self.entries.get(key) or {}
        if entry and backend.mcp_entry_unpublished(entry) and \
                (host, key) not in self.__dict__.setdefault("published_ok", set()):
            # Its catalog has no image of it (CodeQL's license forbids one: build-only): built on that host from its
            # reviewed source - what would be built read first, its license terms (if it has them) and the build asked
            # in one question, the build itself in a terminal tab where its output goes (minutes).
            self.build_entry(host, key, values, args, entry)
            return
        adding = self.__dict__.setdefault("adding", {})
        if (host, key) in adding:
            self.catalog_status.setText(tr("{name} is already being added.", name=printable(key))
                                        + self.still_adding())
            return
        adding[(host, key)] = True
        self.catalog_status.setText(self.adding_text())
        background(lambda: self.sai.host_run(host, *args, timeout=900), owner=self, work=True,
                   timeout=930, done=lambda result, error: self.added(host, key, values, result, error))

    def build_entry(self, host, key, values, args, entry):
        """ARGS (`mcp add ... KEY`) for an entry with no published image: what building it would build is read first
        (`mcp add ... --build-plan` on HOST, nothing built, in the background), then build_planned asks."""
        building = self.__dict__.setdefault("building", {})
        if (host, key) in building:
            self.catalog_status.setText(tr("{name} is being built already.", name=printable(key)))
            return
        building[(host, key)] = True
        self.catalog_status.setText(tr("Reading what building {name} would build…", name=printable(key)))
        plan_args = PREREQ.build_plan_args(args, entry)
        background(lambda: self.sai.host_run(host, *plan_args, timeout=600), owner=self, timeout=630,
                   done=lambda result, error: self.build_planned(host, key, values, args, entry, result, error))

    def build_planned(self, host, key, values, args, entry, result, error):
        """The plan of the build read: its question - the license terms with Accept / Cancel where the entry has them
        and they are not accepted yet (kept once for the user: mcp-terms.json), else the build question - then the
        build in a terminal tab (`mcp add ... --build --commit --source-sha256 --yes [--accept-terms]`)."""
        self.__dict__.setdefault("building", {}).pop((host, key), None)
        status, out, err = outcome(result, error)
        title = tr("Build {name}", name=printable(key)) if host == LOCAL else \
            tr("Build {name} on {host}", name=printable(key), host=printable(host))
        said = printable_text((out + err).strip())
        if status != 0 and "has a published image" in said:  # (a host that listed it as not published: it is)
            self.__dict__.setdefault("published_ok", set()).add((host, key))
            self.run_add(host, key, values, args)
            return
        try:
            if status != 0:
                raise ValueError(said_fix.ending(said, f"exit status {status}"))
            plan = PREREQ.checked_plan(out)
        except ValueError as exc:
            applog.log("WARNING", "mcp", f"Build: {printable(key)} on {printable(host)}: no plan: {printable_text(exc)}")
            self.catalog_status.setText(tr("{name} was not built: what would be built could not be read: {error}",
                                           name=printable(key), error=printable_text(exc)[:300]))
            warn(self, title, tr("What building {name} would build could not be read: {error}", name=printable(key),
                                 error=printable_text(exc)[:600]), modal=False)
            return
        details = PREREQ.built_from_source(plan, host, tab=True)
        terms = PREREQ.plan_terms(plan)
        question = tr("{entry} has no signed image in its catalog yet. Build it on this computer from its reviewed "
                      "source and add it UNSIGNED?", entry=plan["entry"]) if host == LOCAL else tr(
            "{entry} has no signed image in its catalog yet. Build it on {host} from its reviewed source and add it "
            "UNSIGNED?", entry=plan["entry"], host=printable(host))
        yes = widgets.accept_terms(self, printable(key), terms, building=details) if terms else ask_first(
            self, "mcp-build", title, question + "\n\n" + details, tr("Build"))
        applog.log("INFO", "mcp", f"Build: {printable(key)} on {printable(host)} at {plan['commit']}"
                   + (f", license terms {'accepted' if yes else 'not accepted'}" if terms else "")
                   + ("" if terms else (": yes" if yes else ": no")))
        if not yes:
            self.catalog_status.setText(
                tr("{name} was not built: its license terms were not accepted.", name=printable(key)) if terms else
                tr("{name} was not built: not confirmed.", name=printable(key)))
            return
        build = [*args, *PREREQ.build_args(plan, entry)]
        in_terminal = getattr(self.window(), "in_terminal", None)
        if callable(in_terminal):
            argv = self.sai.command(*build) if host == LOCAL else self.sai.host_terminal(host, *build)
            self.catalog_status.setText(tr("Building {name}: its output is in the terminal tab; the list is read "
                                           "again when it ends.", name=printable(key)))
            in_terminal(argv, tr("build {name}", name=printable(key)),
                        ended=lambda status, *_rest: self.build_ended(host, key, values, status))
            return
        self.__dict__.setdefault("adding", {})[(host, key)] = True  # (no terminal: in the background, its output said)
        self.catalog_status.setText(self.adding_text())
        background(lambda: self.sai.host_run(host, *build, timeout=7200), owner=self, work=True, timeout=7230,
                   done=lambda result, error: self.added(host, key, values, result, error))

    def build_ended(self, host, key, values, status):
        """The build's terminal ended with STATUS: the servers read again; said whether it is in the list."""
        self.refresh()
        applog.log("INFO" if status == 0 else "WARNING", "mcp", f"Build: {printable(key)} on {printable(host)}: "
                   f"the terminal ended with exit status {status}")
        if status == 0:
            self.catalog_status.setText(tr("{name} built and added: it is in the list above; use it with --mcp "
                                           "{local}.", name=printable(key), local=printable(values["name_as"])))
        else:
            self.catalog_status.setText(tr("{name} was not built (exit status {status}): see the terminal tab.",
                                           name=printable(key), status=status))

    def adding_text(self):
        """"Adding NAME, NAME…": the servers `mcp add` runs for now."""
        names = [key for _host, key in self.__dict__.get("adding", {})]
        return tr("Adding {name}…", name=printable(", ".join(names))) if names else ""

    def still_adding(self):
        text = self.adding_text()
        return "\n" + text if text else ""

    def added(self, host, key, values, result, error):
        """What `mcp add` said: on success the servers are read again (it is in the list above then); a refusal says
        on the page that nothing was added, and one only for an unsigned catalog offers to add it anyway. Servers
        still being added stay named below."""
        self.__dict__.setdefault("adding", {}).pop((host, key), None)
        status, out, err = outcome(result, error)
        said = printable_text((out + err).strip())
        self.refresh()
        applog.log("INFO" if status == 0 else "WARNING", "mcp", f"Add: {printable(key)} on {printable(host)} "
                   + ("added" if status == 0 else f"not added (exit status {status})\n{applog.tail(out + err)}"))
        if status == 0:
            self.catalog_status.setText(tr("{name} added: it is in the list above; use it with --mcp {local}.",
                                           name=printable(key), local=printable(values["name_as"]))
                                        + self.still_adding())
            report(self, "mcp add", result, error)
            return
        refusal = None if values["unsigned"] else backend.mcp_unsigned_refusal(said)
        if refusal is None:
            self.catalog_status.setText(tr("{name} was not added.", name=printable(key)) + "\n" + said
                                        + self.still_adding())
            warn(self, tr("{name} was not added", name=printable(key)), said, modal=False)
            return
        self.offer_unsigned(host, key, values, refusal, said)

    def offer_unsigned(self, host, key, values, refusal, said):
        """`mcp add` refused KEY only because its catalog is not signed by a trusted key: asked first (mcp-unsigned),
        it is added anyway with --unsigned (the human knows the catalog: one of their own, say)."""
        title = tr("Add {name}", name=printable(key)) if host == LOCAL else \
            tr("Add {name} on {host}", name=printable(key), host=printable(host))
        catalog = refusal.get("catalog") or (self.catalog_of or ("", ""))[1]
        if not catalog and host == LOCAL:
            try:
                catalog = dict(self.sai.module("mcp").CATALOGS).get(key.partition(":")[0] if ":" in key else "", "")
            except Exception as _exc:  # noqa: BLE001 - only the address for the question
                applog.swallowed("ui", "McpPage.offer_unsigned: only the address for the question", _exc)
                catalog = ""
        where = tr("On {host}: ", host=printable(host)) if host != LOCAL else ""
        question = tr("{name} was not added: its catalog {catalog} is not signed by a trusted key.",
                      name=printable(key), catalog=printable(catalog)) if catalog else \
            tr("{name} was not added: its catalog is not signed by a trusted key.", name=printable(key))
        question += " " + tr("Unsigned means that nobody vouched that the server is built from its pinned sources and "
                             "works with sandbox-ai; it runs in a sandbox of its own all the same.") + " " + \
            tr("Add {name} anyway (--unsigned)?", name=printable(key))
        if not ask_first(self, "mcp-unsigned", title, where + question, tr("Add unsigned"), details=said):
            self.catalog_status.setText(tr("{name} was not added: its catalog is not signed by a trusted key "
                                           "(Add… with --unsigned takes it anyway).", name=printable(key)))
            return
        try:
            args, _writable = backend.mcp_add_args(**{**values, "unsigned": True})
        except ValueError as exc:
            warn(self, title, printable_text(exc))
            return
        self.run_add(host, key, {**values, "unsigned": True}, args)
