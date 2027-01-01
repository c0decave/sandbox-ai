"""An MCP server's limits (memory, CPUs, processes) and folders as fields that say at once what is wrong, and the
Properties dialog of a server defined here (sandbox-ai mcp set). The values are checked by sandbox-ai's own rules -
mcp.py's checked_memory, checked_cpus, checked_pids and mount_host, the rules of `mcp add`, `mcp set` and
--mcp-limits - never by a copy of them: a field shows the reason next to it while it is typed, and OK takes nothing
that is not valid (a dialog stays open until it is, or until sandbox-ai took it)."""
from __future__ import annotations

import contextlib
import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QWidget,
)

from . import applog
from . import backend
from .files import printable, printable_text
from .i18n import N_, tr
from .widgets import background, explanation, plain_label, safe_tooltip, set_enabled

# How the app names an MCP server's network (sandbox-ai mcp add|set --network; what each reaches is held in the
# server's own network namespace, behind a VPN too): what the session of the agent that uses it may reach, with a
# question for anything else (egress-all), the whole internet without your local network (internet: a warning), only
# the hosts its catalog entry declares, the internet and your local network (a warning; asked first), nothing.
# In the agents' words (offline, egress-all, internet, allowlist, lan), each with what it means; the data: what
# --network takes on every host (backend.MCP_NETWORKS).
NETWORK_LABELS = {"full": N_("egress-all (what its session may reach, asks for the rest)"),
                  "session": N_("session (what its session may reach, whatever your default says)"),
                  "internet": N_("internet (the whole internet, not your LAN)"),
                  "allowlist": N_("allowlist (only its hosts)"),
                  "lan": N_("lan (the internet and your LAN; a warning)"),
                  "targets": N_("targets (only what you release)"), "none": N_("offline")}


def network_choice(current, hosts=()):
    """A combo box of the networks (its text: NETWORK_LABELS, its data: the value of --network), CURRENT (in either
    words) chosen; "allowlist" where the entry declares HOSTS or CURRENT is it already."""
    current = backend.mcp_network(current)
    box = QComboBox()
    for kind in backend.MCP_NETWORKS:
        if kind != "allowlist" or hosts or current == "allowlist":
            box.addItem(tr(NETWORK_LABELS[kind]), kind)
    index = box.findData(current if current in backend.MCP_NETWORKS else "none")
    box.setCurrentIndex(index if index >= 0 else box.findData("full"))
    box.setToolTip(safe_tooltip(tr("egress-all: what the session may reach, the rest asked - or the internet where "
                                   "your default says so; session: the session's, always; internet: every public "
                                   "address (a warning); allowlist: its entry's hosts{hosts}; lan: your network too (a "
                                   "warning); targets: what you release; offline: no network",
                                   hosts=f" ({printable(', '.join(hosts))})" if hosts else "")))
    box.setAccessibleName(tr("Network"))
    return box


TLS_CHECK_LABELS = {"default": N_("your default (Settings)"), "on": N_("on"), "off": N_("off")}


def tls_check_choice(current="default", network=None):
    """A combo box of the TLS name check of a server's connections (--tls-check: default, on, off; its data), CURRENT
    chosen. NETWORK (a network_choice): the check is a choice only while that says egress-all or session - with
    another network it is back at the default and disabled (sandbox-ai refuses --tls-check there)."""
    box = QComboBox()
    for kind in backend.MCP_TLS_CHECKS:
        box.addItem(tr(TLS_CHECK_LABELS[kind]), kind)
    box.setCurrentIndex(max(0, box.findData(current)))
    box.setToolTip(safe_tooltip(tr("On: its TLS connections must name a host its session allows (SNI, or Host); "
                                   "others are refused and asked. Nothing is decrypted.")))
    box.setAccessibleName(tr("TLS name check"))
    if network is not None:
        def follow(_index=None):
            checked = network.currentData() in ("full", "session")
            if not checked:
                box.setCurrentIndex(box.findData("default"))
            set_enabled(box, checked, tr("Only for a server of the network egress-all or session"))
        network.currentIndexChanged.connect(follow)
        follow()
    return box


def lan_warning(box):
    """The warning beneath a network choice BOX, shown while "lan" is chosen."""
    label = plain_label(tr("lan: the server reaches your local network and this host (your router, "
                           "printers, other machines' services), not only the internet; only the clouds' metadata "
                           "service stays closed."), role="notice-warn")
    label.setVisible(box.currentData() == "lan")
    box.currentIndexChanged.connect(lambda _index: label.setVisible(box.currentData() == "lan"))
    return label

def internet_warning(box):
    """The warning beneath a network choice BOX, shown while "internet" is chosen."""
    label = plain_label(tr("internet: the server reaches the whole public internet, whatever the allow-list of the "
                           "session that uses it says - an agent that may reach one host can make it send anything "
                           "anywhere. session keeps it to what the session may reach."), role="notice-warn")
    # The box's until a layout takes it: shown without a parent it was a window of its own (CI 0.2.82)
    label.setParent(box)
    label.setVisible(box.currentData() == "internet")
    box.currentIndexChanged.connect(lambda _index: label.setVisible(box.currentData() == "internet"))
    return label


class GivenTargets(QCheckBox):
    """"Release HOST:PORT, the address you gave it" beneath an MCP server's variables (sandbox-ai's propose_given): the
    targets the plain values typed name (mcp.given_targets for its catalog entry's or sandbox-ai's own "from"), shown
    while its network is targets and nothing else is released; checked by default - OK then adds --allow-given. MCP:
    sandbox-ai's module (None: an older one, nothing shown); SOURCE: the definition's or the entry's id; ENTRY: the
    catalog entry when known."""

    def __init__(self, mcp, source, entry=None, released=False):
        super().__init__()
        self.mcp, self.source, self.entry, self.released = mcp, source, entry, released
        self.setChecked(True)
        self.setVisible(False)
        self.found = []

    def update_from(self, specs, network):
        """SPECS: the --env values (NAME=VALUE ...); NETWORK: the one chosen."""
        self.found = []
        if self.mcp is not None and hasattr(self.mcp, "given_targets") and network == "targets" and not self.released:
            values = dict(spec.split("=", 1) for spec in specs if "=" in spec)
            with contextlib.suppress(Exception):
                found = self.mcp.target_specs({"source": self.source}, self.entry)
                self.found = self.mcp.given_targets({"network": "targets", "env_values": values}, found or [])[0]
        if self.found:
            targets = ", ".join(t["value"] for t in self.found)
            self.setText(tr("Release {targets}, the address you gave it", targets=targets) if len(self.found) == 1
                         else tr("Release {targets}, the addresses you gave it", targets=targets))
            self.setToolTip(tr("It reaches only what you release; a private address reaches that address and port of "
                               "your network, nothing else of it (--allow-given)"))
        self.setVisible(bool(self.found))

    def wanted(self):
        return bool(self.found) and self.isChecked()


class ReleaseTargetDialog(QDialog):
    """Release a target for the MCP server NAME (`sandbox-ai mcp allow NAME`): an address and port, a name and port or
    a network, now for its running instances and, with Keep, in its definition for every start. Each value checked
    while it is typed (backend.mcp_allow_option); OK runs it through SUBMIT(kind, value, keep, done) with the dialog
    open, and closes it only once sandbox-ai took it - a refusal is shown here."""

    KINDS = (("tcp", N_("Address and TCP port"), "192.168.1.33:27042"),
             ("host", N_("Name and TCP port"), "gitea.example.org:443"),
             ("network", N_("Network"), "192.168.1.0/24"))
    # What a value of each kind must look like (backend.mcp_allow_option checks it; sandbox-ai the rest)
    FORMS = {"tcp": N_("An address and TCP port, like 192.168.1.33:27042 ([fd00::7]:8080 for IPv6)."),
             "host": N_("A name with a dot and a TCP port, like gitea.example.org:443."),
             "network": N_("A network, like 192.168.1.0/24 (one address: 192.168.1.33/32); never every address.")}

    def __init__(self, parent, name, host="local", running=True, submit=None, value=""):
        super().__init__(parent)
        self.submit = submit
        self.setWindowTitle(tr("Release a target for {name}", name=printable(name)) if host == "local" else
                            tr("Release a target for {name} on {host}", name=printable(name), host=printable(host)))
        form = QFormLayout(self)
        form.addRow(explanation(tr("The server reaches only what you release (a cloud's metadata service only as you "
                                   "name it, with a warning). A running server reaches it within a second, until it "
                                   "stops; Keep puts it into its definition for every start.")))
        self.kind = QComboBox()
        for kind, label, _example in self.KINDS:
            self.kind.addItem(tr(label), kind)
        self.kind.setAccessibleName(tr("Kind"))
        form.addRow(tr("Kind"), self.kind)
        self.value = QLineEdit(str(value or ""))
        self.value.setAccessibleName(tr("Target"))
        form.addRow(tr("Target"), self.value)
        self.keep = QCheckBox(tr("Keep it for every start (--keep)"))
        if not running:
            self.keep.setChecked(True)
            self.keep.setEnabled(False)
            self.keep.setToolTip(tr("It does not run: what you release is kept in its definition."))
        form.addRow("", self.keep)
        self.reason = plain_label(role="notice-warn")
        form.addRow(self.reason)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Release"))
        self.buttons.accepted.connect(self.release)
        self.buttons.rejected.connect(self.reject)
        form.addRow(self.buttons)
        self.failed = ""  # what sandbox-ai said when it refused the last one (until the value changes)
        self.kind.currentIndexChanged.connect(lambda _index: self.changed())
        self.value.textChanged.connect(lambda _text: self.changed())
        self.update_state()

    def changed(self):
        self.failed = ""
        self.update_state()

    def problem(self):
        try:
            backend.mcp_allow_option(self.kind.currentData(), self.value.text())
        except ValueError:
            return tr(self.FORMS[self.kind.currentData()])
        return None

    def risk(self):
        """The warning of a cloud's metadata service named as ADDRESS:PORT or in a network that holds one (sandbox-ai
        opens it so, as you name it: the user, 2026-12-28): it hands the server this host's cloud credentials. None for
        anything else."""
        if self.kind.currentData() not in ("tcp", "network") or self.problem():
            return None
        text = self.value.text().strip()
        if self.kind.currentData() == "network":
            if not backend.metadata_held(text):
                return None
            return tr("Warning: {target} holds a cloud's metadata service: the server can take this host's cloud "
                      "credentials there (its instance role, tokens).", target=printable(text))
        if not backend.metadata_target(text):
            return None
        return tr("Warning: {target} is a cloud's metadata service: the server can take this host's cloud "
                  "credentials there (its instance role, tokens).", target=printable(text))

    def update_state(self):
        example = next(e for k, _label, e in self.KINDS if k == self.kind.currentData())
        self.value.setPlaceholderText(example)
        why = (self.problem() if self.value.text().strip() else "") or self.failed
        shown = why or self.risk()  # (a risk is said, the human decides: Release stays)
        self.reason.setText(shown or "")
        self.reason.setVisible(bool(shown))
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(bool(self.value.text().strip()) and not why)

    def release(self):
        if self.problem() or self.submit is None:
            return
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self.submit(self.kind.currentData(), self.value.text().strip(), self.keep.isChecked(), self.done_with)

    def done_with(self, result, error):
        if error is not None:
            self.failed = tr("Not released: {reason}", reason=printable_text(str(error))[:1500])
            self.update_state()
            return
        self.accept()


LIMIT_FIELDS = (
    ("memory", N_("Memory"), N_("a whole number with m or g, like 512m or 2g"), "--memory"),
    ("cpus", N_("CPUs"), N_("a number of CPUs from 0.01 to 1024, like 2 or 1.5"), "--cpus"),
    ("pids", N_("Processes"), N_("a whole number from 16 to 4096 (processes and threads)"), "--pids"),
    ("tmp", N_("/tmp"), N_("a whole number with m or g, like 64m or 1g (memory: at most the memory limit)"), "--tmp"),
)
CHECKS = {"memory": "checked_memory", "cpus": "checked_cpus", "pids": "checked_pids", "tmp": "checked_tmp"}
FITS = "check_tmp_fits"  # /tmp (a tmpfs) at most the memory limit


def limit_checks(mcp):
    """{key: check(value) -> the value in its usual form, ValueError when it is not valid} of sandbox-ai's MCP module
    MCP; {} for one without them (an older sandbox-ai: nothing is checked here, the command has the last word)."""
    found = {}
    for key, name in CHECKS.items():
        function = getattr(mcp, name, None) if mcp is not None else None
        if callable(function):
            found[key] = function
    fits = getattr(mcp, FITS, None) if mcp is not None else None
    if callable(fits):
        found["_fits"] = fits
    return found


def mcp_module(sai):
    """sandbox-ai's MCP module of SAI (the app's own installation), or None."""
    try:
        return sai.module("mcp") if sai is not None else None
    except Exception as _exc:  # noqa: BLE001 - a sandbox-ai that does not load: nothing checked here
        applog.swallowed("mcp_fields", "mcp_module: a sandbox-ai that does not load: nothing checked here", _exc)
        return None


def mark(widget, bad):
    """WIDGET drawn as holding a value that is not valid (the theme's QLineEdit[invalid="true"])."""
    if widget.property("invalid") != bool(bad):
        widget.setProperty("invalid", bool(bad))
        widget.style().unpolish(widget)
        widget.style().polish(widget)


class LimitsFields(QWidget):
    """Memory, CPUs, processes and /tmp: each field empty for the default (DEFAULTS, shown in it as such: "default:
    512m"), a value typed in checked at once (its reason next to it, the field marked), "Use the built-in limits" (a
    board's: "Use the server's limits") empties them all.
    changed: the text changed (valid or not); committed: a field was left or reset, and everything is valid."""
    changed = Signal()
    committed = Signal()

    def __init__(self, checks, defaults=None, values=None, default_text=None, parent=None, reset_text=None,
                 reset_tip=None):
        super().__init__(parent)
        self.checks, self.default_text = dict(checks or {}), default_text
        self.fits = self.checks.pop("_fits", None)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        self.fields, self.reasons = {}, {}
        for row, (key, label, _rule, _option) in enumerate(LIMIT_FIELDS):
            edit = QLineEdit(str((values or {}).get(key, "") or ""))
            edit.setAccessibleName(tr(label))
            edit.textChanged.connect(lambda _text, k=key: self.check(k))
            edit.editingFinished.connect(self.commit)
            reason = plain_label(role="notice-error")
            reason.setVisible(False)
            caption = QLabel(tr(label))
            caption.setBuddy(edit)
            grid.addWidget(caption, row * 2, 0)
            grid.addWidget(edit, row * 2, 1)
            grid.addWidget(reason, row * 2 + 1, 1)
            self.fields[key], self.reasons[key] = edit, reason
        # A button of its own size, not as wide as the fields (it was, and looked like the dialog's main action); its
        # words say what it does (RESET_TEXT, RESET_TIP: a board's "the server's limits", the server's "built-in").
        self.reset_button = QPushButton(reset_text or tr("Use the built-in limits"))
        self.reset_button.setToolTip(safe_tooltip(reset_tip or tr("Empties every field: the built-in limits hold")))
        self.reset_button.clicked.connect(self.reset)
        holder = QHBoxLayout()
        holder.setContentsMargins(0, 0, 0, 0)
        holder.addWidget(self.reset_button)
        holder.addStretch(1)
        grid.addLayout(holder, len(LIMIT_FIELDS) * 2, 1)
        self.set_defaults(defaults)
        for key in self.fields:
            self.check(key)

    def set_defaults(self, defaults):
        """DEFAULTS ({memory, cpus, pids}, or None: not known) shown in the empty fields."""
        self.defaults = defaults if isinstance(defaults, dict) else None
        for key, edit in self.fields.items():
            value = (self.defaults or {}).get(key)
            edit.setPlaceholderText(tr("default: {value}", value=tr("no limit") if value == "none" else printable(value))
                                    if value not in (None, "") else self.default_text or tr("default"))

    def reason(self, key):
        """Why the value of field KEY is not valid (None: it is, or it is empty)."""
        text = self.fields[key].text().strip()
        if not text or key not in self.checks:
            return None
        try:
            self.checks[key](text)
        except ValueError:
            rule = next(rule for k, _label, rule, _option in LIMIT_FIELDS if k == key)
            return tr("Not valid: {rule}", rule=tr(rule))
        if key == "tmp" and self.fits is not None:
            memory = self.fields["memory"].text().strip() or (self.defaults or {}).get("memory")
            try:
                self.fits({"tmp": text.lower(), "memory": str(memory or "").lower()})
            except ValueError:
                return tr("Not valid: /tmp is memory (a tmpfs) and may not be more than the memory limit {memory}",
                          memory=printable(memory))
        return None

    def check(self, key):
        if key == "memory" and "tmp" in self.fields and key != "tmp":
            self.check("tmp")  # the memory limit decides how large /tmp may be
        reason = self.reason(key)
        self.reasons[key].setText(reason or "")
        self.reasons[key].setVisible(bool(reason))
        mark(self.fields[key], reason)
        self.changed.emit()

    def problems(self):
        """{key: reason} of the fields whose values are not valid."""
        return {key: reason for key in self.fields if (reason := self.reason(key))}

    def valid(self):
        return not self.problems()

    def values(self):
        """{memory, cpus, pids} of the fields with a valid value, in their usual form ("2g", "1.5", 512); empty ones
        (the defaults) left out."""
        found = {}
        for key, edit in self.fields.items():
            text = edit.text().strip()
            if text and self.reason(key) is None:
                found[key] = self.checks[key](text) if key in self.checks else text
        return found

    def set_values(self, values):
        for key, edit in self.fields.items():
            edit.setText(str((values or {}).get(key, "") or ""))

    def reset(self):
        self.set_values({})
        self.commit()

    def commit(self):
        if self.valid():
            self.committed.emit()

    def focus_first_problem(self):
        for key in self.problems():
            self.fields[key].setFocus()
            return True
        return False


def folder_label(target, host="local"):
    """"Folder on this machine for the container's /work": the label of a folder field - which side is which, so that
    the container's folder is never typed as the one of the machine (user 2026-11-22: "--mount /work=/app:rw ... es
    geht doch um container und nicht die maschine???")."""
    if host == "local":
        return tr("Folder on this machine for the container's {target}", target=printable(str(target)))
    return tr("Folder on {host} for the container's {target}", host=printable(host), target=printable(str(target)))


def folder_defaults(mcp, entry, host="local"):
    """{target: {"default": "exchange"|"workspace"|"own", "mode": "ro"|"rw"}} of catalog ENTRY's folders: on this machine
    as its sandbox-ai (MCP module MCP) makes them, on another host as its `mcp catalog --json` said them; {} where they
    are not known (another host older than 0.1.212, a sandbox-ai that does not load). /work is the exchange folder
    (writable) since the security report M1 (2026-12-13); a host older than that says "workspace" and is shown so."""
    found = {}
    for mount in entry.get("mounts", []) if isinstance(entry.get("mounts"), list) else []:
        if not isinstance(mount, dict) or not isinstance(mount.get("target"), str):
            continue
        target = mount["target"]
        if host == "local" and mcp is not None and hasattr(mcp, "declared_mode"):
            try:
                exchange = target == mcp.WORKSPACE_TARGET and hasattr(mcp, "EXCHANGE_HOST")
                found[target] = {"default": "exchange" if exchange else
                                 "workspace" if target == mcp.WORKSPACE_TARGET else "own",
                                 "mode": "rw" if exchange else mcp.declared_mode(entry, mount)}
            except Exception as _exc:  # noqa: BLE001 - an entry it cannot read: no default shown for it
                applog.swallowed("mcp_fields", "folder_defaults", _exc)
        elif host != "local" and mount.get("default") in ("exchange", "workspace", "own"):
            found[target] = {"default": mount["default"], "mode": "rw" if mount.get("mode") == "rw" else "ro"}
    return found


def default_text(mcp, declared, name, target, host="local"):
    """What an empty folder field of server NAME's TARGET shows: its default (DECLARED: folder_defaults' for it), "" for
    none."""
    if not declared:
        return ""
    if declared.get("default") == "exchange":
        return tr("default: an exchange folder of the session (the agent has it as /mcp/{name})",
                  name=printable(str(name or "NAME")))
    if declared.get("default") == "workspace":
        return tr("default: the start's workspace (the first workspace of the start that uses it)")
    if host == "local" and mcp is not None and hasattr(mcp, "own_folder") and name:
        try:
            return tr("default: its own folder {path}", path=printable(str(mcp.own_folder(name, target))))
        except Exception as _exc:  # noqa: BLE001 - a name it does not take: said without the path
            applog.swallowed("mcp_fields", "default_text", _exc)
    if host == "local":
        return tr("default: its own folder, made by sandbox-ai")
    return tr("default: its own folder on {host}, made there by sandbox-ai", host=printable(host))


WORK_CHOICES = (("exchange", N_("Exchange folder (default)")), ("empty", N_("Empty, only for the server")),
                ("workspace", N_("The project")), ("folder", N_("A folder...")))
WORK_TIPS = {
    "exchange": N_("An empty folder made for this session: the server has it as /work, you as /mcp/NAME. Copy there "
                   "what the server shall work on; what it writes appears there. It sees nothing else of the project "
                   "or the disk. Copies take space on the host's disk."),
    "empty": N_("An empty folder made for this session that only the server sees (not in your sandbox)."),
    "workspace": N_("The project: the start's first workspace is the server's /work."),
    "folder": N_("A folder of yours: you decide - the server sees it and nothing below it that is another file "
                 "system (never /proc, /sys or another disk)."),
}


def work_word(text):
    """The choice (WORK_CHOICES) a /work field's TEXT is: empty - the default - is the exchange folder, the words are
    themselves, anything else a folder."""
    text = str(text or "").strip()
    return "exchange" if text in ("", "exchange") else text if text in ("empty", "workspace") else "folder"


def work_chooser(edit, writable, controls=None):
    """A combo box of the four ways to give a server its /work (WORK_CHOICES) that drives the folder field EDIT and its
    WRITABLE box: exchange is the empty field (its default), empty and workspace their word, a folder the field opened
    for typing; exchange and empty are always writable. CONTROLS: what is disabled while a word is chosen (default:
    EDIT). The field changed by hand moves the choice. The choice, a QComboBox, has .apply() to bring the field to
    it."""
    box = QComboBox()
    for key, text in WORK_CHOICES:
        box.addItem(tr(text), key)
        box.setItemData(box.count() - 1, safe_tooltip(tr(WORK_TIPS[key])), Qt.ItemDataRole.ToolTipRole)
    box.setAccessibleName(tr("The server's /work"))
    controls = list(controls or [edit])
    state = {"busy": False, "before": work_word(edit.text())}

    def apply(_index=0):
        key = box.currentData()
        if key in ("workspace", "folder") and state["before"] in ("exchange", "empty"):
            writable.setChecked(False)  # (the session's folders are writable; the project and a folder of yours are read-only until it is ticked)
        state["before"] = key
        state["busy"] = True
        try:
            if key in ("exchange", "empty"):
                edit.setText("" if key == "exchange" else "empty")
                writable.setChecked(True)
            elif key == "workspace":
                edit.setText(key)  # (the word the launcher takes, not a text for people)
            elif work_word(edit.text()) != "folder":
                edit.setText("")
        finally:
            state["busy"] = False
        for control in controls:
            control.setEnabled(key == "folder")
        writable.setEnabled(key in ("workspace", "folder"))
        if key == "folder" and box.hasFocus():
            edit.setFocus()
    box.apply = apply

    def follow(_text=""):
        if state["busy"]:
            return
        word = work_word(edit.text())
        if word in ("workspace", "folder") and state["before"] in ("exchange", "empty"):
            writable.setChecked(False)  # (typed over the exchange folder: read-only until it is ticked)
        state["before"] = word if word != "folder" or box.currentData() != "folder" else state["before"]
        if word == "folder" or box.currentData() != "folder":
            state["busy"] = True
            try:
                box.setCurrentIndex(max(0, box.findData(word)))
            finally:
                state["busy"] = False
            for control in controls:
                control.setEnabled(word == "folder")
            writable.setEnabled(word in ("workspace", "folder"))
    box.currentIndexChanged.connect(apply)
    edit.textChanged.connect(follow)
    follow()
    return box


class WorkFolderRow(QWidget):
    """The server's /work for this board's starts (--mcp-mount NAME:/work=...): the server's own (what its definition says,
    by default the exchange folder), the exchange folder, an empty one only the server sees, the project, or a folder of
    yours (read-only unless writable). VALUE is what the part keeps: "" for the server's own, "exchange", "empty",
    "workspace[:ro|rw]" or "/folder[:ro|rw]"; `committed` is emitted when a choice is made or a typed folder is done."""
    committed = Signal()

    def __init__(self, value="", parent=None, folders=True):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.choice = QComboBox()
        self.choice.setAccessibleName(tr("The server's /work"))
        self.choice.addItem(tr("The server's own"), "")
        for key, text in WORK_CHOICES:
            if key == "folder" and not folders:  # (the Board keeps a folder of yours among its Other options)
                continue
            self.choice.addItem(tr(text), key)
            self.choice.setItemData(self.choice.count() - 1, safe_tooltip(tr(WORK_TIPS[key])), Qt.ItemDataRole.ToolTipRole)
        self.edit = QLineEdit()
        self.edit.setAccessibleName(tr("Folder for the server's /work"))
        self.edit.setPlaceholderText(tr("a folder on the machine the start runs on"))
        # (… chooses it from that machine's folders: this one's file dialog, a host's over SSH - remote_chooser)
        self.host = "local"
        self.browse_button = QPushButton("…")
        self.browse_button.setAccessibleName(tr("Choose…"))
        self.browse_button.setToolTip(tr("Choose a folder on the machine the start runs on"))
        self.browse_button.clicked.connect(lambda _=False: self.browse())
        self.writable = QCheckBox(tr("writable"))
        for widget, stretch in ((self.choice, 0), (self.edit, 1), (self.browse_button, 0), (self.writable, 0)):
            row.addWidget(widget, stretch)
        self.set_value(value)
        self.choice.currentIndexChanged.connect(self.chosen)
        self.edit.editingFinished.connect(self.committed.emit)
        self.writable.toggled.connect(lambda _on: self.committed.emit())

    def set_value(self, value):
        value = str(value or "").strip()
        head, _, mode = value.rpartition(":")
        word, mode = (head, mode) if mode in ("ro", "rw") else (value, "")
        key = "" if not value else word if word in ("exchange", "empty", "workspace") else "folder"
        self.choice.setCurrentIndex(max(0, self.choice.findData(key)))
        self.edit.setText(word if key == "folder" else "")
        self.writable.setChecked(mode == "rw")
        self.show_state()

    def set_host(self, host):
        """The machine the start runs on: … lists its folders."""
        self.host = host or "local"

    def browse(self):
        from . import remote_chooser as RC
        path = RC.choose_folder(self, self.host, tr("Folder for the server's /work"), "mcp-folder",
                                start=self.edit.text().strip())
        if path:
            self.edit.setText(path)
            self.committed.emit()
        return path

    def show_state(self):
        key = self.choice.currentData()
        self.edit.setEnabled(key == "folder")
        self.edit.setVisible(key == "folder")
        self.browse_button.setVisible(key == "folder")
        self.writable.setVisible(key in ("workspace", "folder"))

    def chosen(self, _index=0):
        self.show_state()
        if self.choice.currentData() == "folder" and self.choice.hasFocus():
            self.edit.setFocus()
        if self.choice.currentData() != "folder" or self.edit.text().strip():
            self.committed.emit()

    def value(self):
        key = self.choice.currentData()
        if key in ("", "exchange", "empty"):
            return key or ""
        mode = ":rw" if self.writable.isChecked() else ":ro"
        return key + mode if key == "workspace" else (self.edit.text().strip() + mode if self.edit.text().strip() else "")


def open_local(path):
    """Open the folder PATH with the program the desktop has for folders (tests replace this)."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def size_words(count):
    """'1.5 GiB', '12 KiB' of COUNT bytes, with the language's decimal mark (l10n.size)."""
    from . import l10n
    return l10n.size(max(int(count or 0), 0))


class ExchangeFolder(QWidget):
    """The session folder of an MCP server of a running start - its exchange folder (the agent's /mcp/NAME) or the empty one
    (only the server's): where it is, what it takes and what is free on its disk (`sandbox-ai mcp exchange`, read in the
    background), with Open (this machine's: the file manager) and Empty it (asked first; the folder stays). Hidden
    where the start has no such folder."""
    changed = Signal()

    def __init__(self, sai, host, start, server, parent=None, opener=None, confirm=None):
        super().__init__(parent)
        self.sai, self.host, self.start, self.server = sai, host, start, server
        self.opener = opener or open_local
        self.confirm = confirm
        self.rows = []
        column = QHBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        self.label = plain_label("", role="secondary", selectable=True)
        self.label.setWordWrap(True)
        self.open_button = QPushButton(tr("Open"))
        self.empty_button = QPushButton(tr("Empty it"))
        column.addWidget(self.label, 1)
        column.addWidget(self.open_button)
        column.addWidget(self.empty_button)
        self.open_button.clicked.connect(self.open_it)
        self.empty_button.clicked.connect(self.empty_it)
        self.setVisible(False)
        self.load()

    def load(self):
        background(lambda: self.sai.mcp_exchange(self.host, self.start), owner=self, timeout=150,
                   done=lambda rows, error: self.loaded(rows if error is None else []))

    def loaded(self, rows):
        self.rows = [row for row in rows or [] if row.get("server") == self.server]
        self.setVisible(bool(self.rows))
        if not self.rows:
            return
        row = self.rows[0]
        where = tr("the agent's {path}", path=row["agent"]) if row.get("agent") else tr("only the server sees it")
        free = tr(", {size} free on its disk", size=size_words(row["free"])) if row.get("free") is not None else ""
        size = ("" if row.get("complete") else tr("at least ")) + size_words(row.get("bytes") or 0)
        title = tr("Exchange folder") if row["kind"] == "exchange" else tr("Empty folder")
        self.label.setText(f"{title}: {row['path']} - {size} ({where}{free})")
        self.open_button.setVisible(self.host == "local" or self.host_opener() is not None)
        self.open_button.setToolTip(safe_tooltip(tr("Opens the folder in the file manager")))
        self.empty_button.setToolTip(safe_tooltip(tr("Removes what is in the folder (the server's and your copies); the "
                                                     "folder itself stays")))

    def host_opener(self):
        """The window's way to the Files page on a folder of another host (show_local_folder), None without one."""
        return getattr(self.window(), "show_local_folder", None)

    def open_it(self):
        if self.rows and self.host == "local":
            self.opener(self.rows[0]["path"])
        elif self.rows and self.host_opener() is not None:  # a host's: the Files page, over that host's SFTP
            self.host_opener()(self.rows[0]["path"], self.host, True)

    def empty_it(self):
        if not self.rows:
            return
        ask = self.confirm
        if ask is None:
            from .widgets import confirm as ask  # noqa: F811
        if not ask(self, tr("Empty it"), tr("Remove everything in {path}? The folder stays; what the server or you put "
                                            "there is gone.", path=self.rows[0]["path"]), tr("Empty it"),
                   destructive=True):
            return
        self.empty_button.setEnabled(False)

        def done(result, error):
            self.empty_button.setEnabled(True)
            if error is not None:
                from .widgets import warn
                warn(self, tr("Empty it"), printable_text(str(error)))
            self.load()
            self.changed.emit()
        background(lambda: self.sai.mcp_exchange_empty(self.host, self.start, self.server), owner=self, work=True,
                   timeout=330, done=done)


def mount_reason(mcp, target, host, mode):
    """Why the folder HOST (of this machine) cannot be the server's TARGET with MODE (mcp.mount_host: a read-only one
    must be there, a writable one is created at OK), or None. Nothing to check without that rule."""
    function = getattr(mcp, "mount_host", None) if mcp is not None else None
    if not callable(function) or not host or host in backend.MCP_WORK_WORDS:
        return None
    try:
        function(f"{target}={host}:{mode}", host, mode, create=False)
    except ValueError as exc:
        return printable_text(str(exc))
    return None


# -- an MCP server's variables: what its catalog entry declares, where each value comes from --

VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
SOURCES = {  # source key: (label, what it means) - the definition's forms (mcp.py: env, env_optional, ...)
    "": (N_("not passed"), N_("The server does not get this variable")),
    "pass": (N_("your environment or its secret"), N_("Your environment's {name} when sandbox-ai starts, else the "
                                                      "secret {name} (sandbox-ai secrets)")),
    "value": (N_("this value"), N_("A value that is no secret, kept in the definition (never a token or password)")),
    "secret": (N_("a secret"), N_("The secret chosen here (sandbox-ai secrets): its value is never in the "
                                  "definition")),
    "own": (N_("the server's own"), N_("What the server's Properties say (every start)")),
}


def variable_rows(entry=None, definition=None):
    """[{"name", "description", "secret", "required", "source", "detail"}] of an MCP server's variables: those its
    catalog ENTRY declares ({name, description, secret, required}), then any other its DEFINITION names; each with
    what the definition says of it (source "pass" - env or env_optional -, "value" with the value, "secret" with the
    secret's name, "" none)."""
    definition = definition if isinstance(definition, dict) else {}
    said = {}
    for name in [*definition.get("env", []), *definition.get("env_optional", [])]:
        said[str(name)] = ("pass", "")
    for name, value in (definition.get("env_values") or {}).items():
        said[str(name)] = ("value", str(value))
    for name, secret in (definition.get("env_secrets") or {}).items():
        said[str(name)] = ("secret", str(secret))
    rows, seen = [], set()
    for declared in (entry or {}).get("env", []) if isinstance((entry or {}).get("env"), list) else []:
        name = declared.get("name") if isinstance(declared, dict) else None
        if not isinstance(name, str) or not VARIABLE.fullmatch(name) or name in seen:
            continue
        seen.add(name)
        source, detail = said.get(name, ("", ""))
        rows.append({"name": name, "description": printable(str(declared.get("description") or ""))[:500],
                     "secret": bool(declared.get("secret")), "required": bool(declared.get("required")),
                     "source": source, "detail": detail})
    for name, (source, detail) in said.items():
        if name not in seen and VARIABLE.fullmatch(name):
            rows.append({"name": name, "description": "", "secret": None, "required": name in definition.get("env", []),
                         "source": source, "detail": detail})
    return rows


def spec_of(name, source, detail):
    """The --env value (mcp add/set) of variable NAME from SOURCE and DETAIL: NAME, NAME=VALUE, NAME@SECRET; None for
    none."""
    if source == "pass":
        return name
    if source == "value":
        return f"{name}={detail}"
    if source == "secret":
        return f"{name}@{detail}"
    return None


def definition_specs(definition):
    """The --env values that say what DEFINITION says of its variables (to compare with the dialog's)."""
    return sorted(spec for row in variable_rows(None, definition)
                  if (spec := spec_of(row["name"], row["source"], row["detail"])))


def board_rows(rows, specs):
    """ROWS (variable_rows) with a board's own variables SPECS (["VAR=VALUE", "VAR@SECRET"]: --mcp-env) as their
    source; a variable it does not give: "own" (the server's); one it gives that ROWS do not name is added."""
    given = {}
    for spec in specs or []:
        name, kind, detail = re.match(r"([A-Za-z_][A-Za-z0-9_]{0,63})([=@]?)(.*)", str(spec), re.S).groups()
        given[name] = ("value" if kind == "=" else "secret", detail)
    found = [{**row, "source": given.get(row["name"], ("own", ""))[0], "detail": given.get(row["name"], ("", ""))[1],
              "own": (row["source"], row["detail"])} for row in rows]
    known = {row["name"] for row in rows}
    found += [{"name": name, "description": "", "secret": None, "required": False, "source": source,
               "detail": detail, "own": ("", "")} for name, (source, detail) in given.items() if name not in known]
    return found


class VariablesFields(QWidget):
    """An MCP server's variables as a table: each with its description and whether it is required or a secret (from
    its catalog entry), where its value comes from (SOURCES; a secret one never from a value), a value field for one
    that is no secret, a secret chooser (sandbox-ai secrets) for a secret. BOARD: a board's own values for its starts
    (--mcp-env): "the server's own" is the default, a value or a secret in its place. Each value is checked while it is
    typed by sandbox-ai's own rule (mcp.checked_env_value: one line, nothing of a secret's shape or name), its reason
    shown next to it.
    changed: something changed; committed: an editor was left, and everything is valid."""
    changed = Signal()
    committed = Signal()

    def __init__(self, rows, mcp=None, secrets=(), board=False, parent=None):
        super().__init__(parent)
        self.mcp, self.board = mcp, board
        grid = self.grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        self.rows, self.widgets = [], {}
        for column, title in enumerate((tr("Variable"), tr("From"), tr("Value or secret"))):
            header = plain_label(title, role="secondary")
            grid.addWidget(header, 0, column)
        if not rows:
            grid.addWidget(plain_label(tr("This server takes no variables."), role="secondary"), 1, 0, 1, 3)
        for row in rows:
            self.add_row(row, secrets)

    def add_row(self, row, secrets=()):
        index = 1 + len(self.rows) * 3
        name = row["name"]
        flags = [tr("required") if row.get("required") else tr("optional")]
        if row.get("secret"):
            flags.append(tr("a secret"))
        caption = QLabel(f"{name}")
        caption.setToolTip(safe_tooltip(row.get("description") or name))
        source = QComboBox()
        source.setAccessibleName(tr("Where {name} comes from", name=name))
        keys = ["own"] if self.board else ([] if row.get("required") else [""]) + ["pass"]
        if not row.get("secret"):
            keys.append("value")
        keys.append("secret")
        for key in keys:
            label, meaning = SOURCES[key]
            source.addItem(tr(label), key)
            source.setItemData(source.count() - 1, safe_tooltip(tr(meaning, name=name)), Qt.ItemDataRole.ToolTipRole)
        value = QLineEdit()
        value.setAccessibleName(tr("Value of {name}", name=name))
        value.setPlaceholderText(tr("a value that is no secret"))
        secret = QComboBox()
        secret.setEditable(True)
        secret.setAccessibleName(tr("Secret for {name}", name=name))
        secret.lineEdit().setPlaceholderText(tr("a secret's name (sandbox-ai secrets)"))
        for known in secrets:
            secret.addItem(known)
        current = row.get("source") if row.get("source") in keys else keys[0]
        source.setCurrentIndex(max(0, source.findData(current)))
        if current == "value":
            value.setText(row.get("detail") or "")
        elif current == "secret":
            secret.setEditText(row.get("detail") or "")
        else:
            secret.setEditText(name if row.get("secret") else "")
        note = plain_label(" · ".join(flags) + (f" — {row['description']}" if row.get("description") else ""),
                           role="secondary")
        note.setWordWrap(True)
        if self.board and row.get("own"):
            own_source, own_detail = row["own"]
            own = {"": tr("not passed"), "pass": tr("your environment or its secret"),
                   "value": tr("the value {value}", value=own_detail), "secret": tr("the secret {secret}",
                                                                                 secret=own_detail)}[own_source]
            note.setText(note.text() + " " + tr("(the server's own: {own})", own=printable(own)))
        reason = plain_label(role="notice-error")
        reason.setVisible(False)
        holder = QWidget()
        editors = QHBoxLayout(holder)
        editors.setContentsMargins(0, 0, 0, 0)
        editors.addWidget(value)
        editors.addWidget(secret)
        self.grid.addWidget(caption, index, 0)
        self.grid.addWidget(source, index, 1)
        self.grid.addWidget(holder, index, 2)
        self.grid.addWidget(note, index + 1, 0, 1, 3)
        self.grid.addWidget(reason, index + 2, 1, 1, 2)
        self.rows.append(row)
        self.widgets[name] = {"source": source, "value": value, "secret": secret, "reason": reason, "note": note}
        source.currentIndexChanged.connect(lambda _i, n=name: self.update_row(n))
        value.textChanged.connect(lambda _t, n=name: self.update_row(n))
        secret.editTextChanged.connect(lambda _t, n=name: self.update_row(n))
        value.editingFinished.connect(self.commit)
        secret.lineEdit().editingFinished.connect(self.commit)
        source.activated.connect(lambda _i: self.commit())
        self.update_row(name, quiet=True)

    def set_secrets(self, names):
        """The secrets' NAMES (sandbox-ai secrets list, read in the background) in each chooser."""
        for parts in self.widgets.values():
            chooser, text = parts["secret"], parts["secret"].currentText()
            chooser.blockSignals(True)
            chooser.clear()
            chooser.addItems([str(n) for n in names])
            chooser.setEditText(text)
            chooser.blockSignals(False)

    def choice(self, name):
        """(source, detail) of variable NAME as the table says now."""
        parts = self.widgets[name]
        source = parts["source"].currentData() or ""
        detail = parts["value"].text() if source == "value" else parts["secret"].currentText().strip() \
            if source == "secret" else ""
        return source, detail

    def reason(self, name):
        """Why what variable NAME is given is not valid (None: it is)."""
        source, detail = self.choice(name)
        row = next(r for r in self.rows if r["name"] == name)
        if source == "secret" and not VARIABLE.fullmatch(detail):
            return tr("Choose a secret: letters, digits and _ (sandbox-ai secrets)")
        if source == "value":
            if row.get("secret"):
                return tr("{name} is a secret: its value is never kept in the definition; choose a secret",
                          name=name)
            check = getattr(self.mcp, "checked_env_value", None) if self.mcp is not None else None
            try:
                if callable(check):
                    check(name, detail, name)
                elif len(detail) > 1024 or any(ord(c) < 32 or ord(c) == 127 for c in detail):
                    raise ValueError(tr("a value is one line of at most 1024 characters"))
            except ValueError as exc:
                return printable_text(str(exc))[:400]
        return None

    def update_row(self, name, quiet=False):
        parts = self.widgets[name]
        source = parts["source"].currentData() or ""
        parts["value"].setVisible(source == "value")
        parts["secret"].setVisible(source == "secret")
        reason = self.reason(name)
        parts["reason"].setText(reason or "")
        parts["reason"].setVisible(bool(reason))
        mark(parts["value"] if source == "value" else parts["secret"].lineEdit(), reason)
        if not quiet:
            self.changed.emit()

    def problems(self):
        """{name: reason} of the variables whose values are not valid."""
        return {name: reason for name in self.widgets if (reason := self.reason(name))}

    def valid(self):
        return not self.problems()

    def specs(self):
        """The --env values of the table (mcp add/set: NAME, NAME=VALUE, NAME@SECRET; on a board the --mcp-env parts
        VAR=VALUE and VAR@SECRET of the variables it gives); those not valid left out."""
        found = []
        for name in self.widgets:
            source, detail = self.choice(name)
            if source in ("", "own") or self.reason(name):
                continue
            spec = spec_of(name, source, detail)
            if spec and not (self.board and source == "pass"):
                found.append(spec)
        return found

    def commit(self):
        if self.valid():
            self.committed.emit()



class ServerPropertiesDialog(QDialog):
    """Properties of an MCP server defined here (`sandbox-ai mcp set NAME`): its limits for every start (empty: the
    built-in default), its network, VPN, folders (the targets its catalog entry takes) and variables. Each value is
    checked while it is typed (limit_checks, mount_reason; another host's folders by that host at OK); OK runs `mcp
    set` with the dialog open and closes it only once sandbox-ai took the change - a refusal is shown here, to be
    corrected. INFO: the server as `mcp list --json` lists it; ENTRY: its catalog entry, if loaded (the folders and
    variables it takes); SUBMIT(arguments, done): runs `sandbox-ai ARGUMENTS` and calls done(status, out, err)."""

    def __init__(self, parent, sai, info, entry=None, host="local", submit=None, values=None, secrets=None):
        super().__init__(parent)
        self.sai, self.info, self.entry, self.host, self.submit = sai, dict(info), entry, host, submit
        self.mcp = mcp_module(sai)
        name = str(info.get("name", ""))
        self.setWindowTitle(tr("Properties of {name}", name=printable(name)) if host == "local" else
                            tr("Properties of {name} on {host}", name=printable(name), host=printable(host)))
        form = self.form = QFormLayout(self)
        own, kind = info.get("own", True), info.get("kind", "image")
        form.addRow(explanation(tr("The defaults of every start that uses it; a board can set other limits and "
                                   "variables for its own starts (its MCP part). Use the built-in limits empties the "
                                   "limits: sandbox-ai's own hold.")))
        if values:
            form.addRow(plain_label(tr("Filled in with the values of the board: OK makes them this server's defaults "
                                       "for every start."), role="notice-warn"))
        definition = info.get("definition") if isinstance(info.get("definition"), dict) else {}
        current = {key: definition.get(key) for key in ("memory", "cpus", "pids", "tmp")
                   if definition.get(key) not in (None, "")}
        if kind == "command":
            current = {key: value for key, value in (info.get("limits") or {}).items()
                       if value not in (None, "") and option_given(definition, key)}
        builtin = info.get("builtin_defaults") if isinstance(info.get("builtin_defaults"), dict) else None
        self.limits = LimitsFields(limit_checks(self.mcp), builtin, current, default_text=tr("default"))
        self.limits.changed.connect(self.update_state)
        form.addRow(tr("Limits"), self.limits)
        # Reached at its endpoint (a remote server of a URL, Burp's host mode, x64dbg in your VM): no container of it
        # runs here - `mcp set` refuses its limits, folders, variables and VPN, so none of them is offered (review
        # 0.2.92 app2 r1: OK sent --memory=2g and got the refusal)
        self.endpoint = bool(definition.get("endpoint") or info.get("endpoint") is True)
        below = info.get("below_recommended") if isinstance(info.get("below_recommended"), dict) else {}
        if below and own and not self.endpoint:
            form.addRow(plain_label(tr("Below the limits its catalog recommends: {limits}.", limits=printable(", ".join(
                f"{key} {value}" for key, value in below.items()))), role="notice-warn"))
            recommended = QPushButton(tr("Use the recommended limits"))
            recommended.setToolTip(tr("Fill in what its catalog entry recommends (sandbox-ai mcp set NAME --recommended)"))
            recommended.clicked.connect(lambda _=False: self.limits.set_values(
                {**self.limits.values(), **{key: str(value) for key, value in below.items()}}))
            form.addRow("", recommended)
            self.recommended_button = recommended
        problem = info.get("last_problem") if isinstance(info.get("last_problem"), dict) else None
        if problem:
            form.addRow(tr("Last problem"), plain_label(printable(
                f"{problem.get('time', '')}: {problem.get('what', '')}. {problem.get('why', '')}. "
                + tr("Fix: {fix}", fix=problem.get("fix", ""))), role="notice-error", selectable=True))
        hosts = [str(h) for h in (definition.get("hosts") or ((entry or {}).get("hosts") if (entry or {}).get(
            "network") == "allowlist" else None) or []) if isinstance(h, str)]
        self.network = network_choice(backend.mcp_network_of(definition), hosts)
        form.addRow(tr("Network"), self.network)
        form.addRow("", lan_warning(self.network))
        form.addRow("", internet_warning(self.network))
        self.tls = tls_check_choice(backend.mcp_tls_check_word(definition), self.network)
        form.addRow(tr("TLS name check"), self.tls)
        self.tls.currentIndexChanged.connect(lambda _index: self.update_state())
        # The target named by a variable typed here (GITEA_HOST=...): released with it, checked by default.
        if definition.get("endpoint"):  # (Burp's host mode, x64dbg: reached at its endpoint, no container here)
            set_enabled(self.network, False, tr("Reached at its endpoint: no container of it runs here, so it has no "
                                                "network of its own; the relay reaches exactly that address and port."))
        released = bool(definition.get("allow_tcp") or definition.get("allow_hosts") or definition.get("allow_private"))
        self.given = GivenTargets(self.mcp, str(definition.get("source") or ""), entry, released=released)
        form.addRow("", self.given)
        self.network.currentIndexChanged.connect(lambda _index: self.update_state())
        for text in [w for w in info.get("folder_warnings") or [] if isinstance(w, str)][:5]:
            # (what the launcher says of a folder of yours it mounts: `/`, your HOME, sandbox-ai's own folders, sockets)
            form.addRow("", plain_label(printable_text(text), role="notice-error", selectable=True))
        if isinstance(info.get("egress_note"), str) and info["egress_note"]:
            # (sandbox-ai's own words: a full server whose entry needs only its hosts, one that reaches your network)
            form.addRow("", plain_label(printable(info["egress_note"]), role="notice-warn", selectable=True))
        released = [value for values in (info.get("released") or {}).values() if isinstance(values, dict)
                    for items in values.values() if isinstance(items, list) for value in items]
        if released:
            form.addRow(tr("Released while it runs"), plain_label(printable(", ".join(map(str, released))),
                                                                  selectable=True))
        refused = [r for r in info.get("refused") or [] if isinstance(r, dict)]
        if refused:
            # What its network rules refused last (sandbox-ai logs; mcp show NAME has more), each with its command.
            form.addRow(tr("Refused connections"), plain_label("\n".join(printable(
                f"{r.get('time', '')} {r.get('address', '')}:{r.get('port', '')}/{r.get('protocol', '')}: "
                f"{r.get('why', '')}" + (f" - {r['release']}" if r.get("release") else "")) for r in refused[-5:]),
                role="notice-warn", selectable=True))
        from .name_fields import NameField
        self.vpn = NameField("vpn", sai, host, placeholder=tr("a VPN profile (sandbox-ai vpn list); needs the full "
                                                              "network"))
        self.vpn.setAccessibleName(tr("VPN"))
        self.vpn.setText(str(definition.get("vpn") or ""))
        form.addRow(tr("VPN"), self.vpn)
        self.mounts, self.mount_reasons = {}, {}
        given = {m.get("target"): m for m in definition.get("mounts", []) if isinstance(m, dict)}
        targets = [m.get("target") for m in (entry or {}).get("mounts", []) if isinstance(m, dict)] or list(given)
        required = {m.get("target") for m in (entry or {}).get("mounts", []) if isinstance(m, dict) and m.get("required")}
        # A folder that is its default (the start's workspace, the server's own folder: `mcp list --json`'s "folders")
        # is an empty field that shows it; emptied, a field goes back to its default (TARGET=default).
        defaults = {f.get("target"): f.get("default") for f in info.get("folders") or [] if isinstance(f, dict)
                    and f.get("default") in ("exchange", "workspace", "own", "empty")}
        self.declared = {target: {"default": "exchange" if target == "/work" else "own"} for target in targets} \
            if "folders" in info else {}
        for target in targets:
            # (the exchange folder and the server's own folder are the empty field; the empty one and the project's the
            # word: what the field shows is what `mcp set --mount` takes)
            shown = defaults.get(target)
            edit = QLineEdit("" if shown in ("exchange", "own") else shown if shown in ("empty", "workspace") else
                             str((given.get(target) or {}).get("host", "")))
            edit.setPlaceholderText(default_text(self.mcp, self.declared.get(target), name, target, host)
                                    or (tr("a folder on this machine") if host == "local" else
                                        tr("a folder on {host}", host=printable(host))))
            edit.setAccessibleName(folder_label(target, host))
            writable = QCheckBox(tr("writable"))
            writable.setChecked((given.get(target) or {}).get("mode") == "rw")
            reason = plain_label(role="notice-error")
            reason.setVisible(False)
            row = QHBoxLayout()
            if target == "/work" and "folders" in info and own:  # (the server's /work: the four ways, one chosen)
                self.work = work_chooser(edit, writable)
                row.addWidget(self.work)
            row.addWidget(edit, 1)
            row.addWidget(writable)
            holder = QWidget()
            holder.setLayout(row)
            label = folder_label(target, host) + (f" ({tr('required')})" if target in required else "")
            form.addRow(label, holder)
            form.addRow("", reason)
            edit.textChanged.connect(lambda _t, t=target: self.check_mount(t))
            writable.toggled.connect(lambda _on, t=target: self.check_mount(t))
            self.mounts[target], self.mount_reasons[target] = (edit, writable), reason
        if entry is None and kind != "command":
            form.addRow(explanation(tr("Reload catalogs offers the folders its catalog entry takes besides these.")))
        rows = variable_rows(entry, definition)
        if values and values.get("variables") and not self.endpoint:  # the board's own: a value or a secret in place
            given = {row["name"]: row for row in board_rows(rows, values["variables"]) if row["source"] != "own"}
            rows = [given.get(row["name"], row) for row in rows] + [row for name, row in given.items()
                                                                     if name not in {r["name"] for r in rows}]
        self.env = VariablesFields(rows, self.mcp, secrets or ())
        self.env.changed.connect(self.update_state)
        form.addRow(tr("Variables"), self.env)
        if entry is None and kind != "command" and not rows:
            form.addRow(explanation(tr("Reload catalogs shows the variables its catalog entry takes.")))
        if kind == "command":
            for widget in (self.network, self.vpn, self.env):
                widget.setEnabled(False)
            form.addRow(explanation(tr("A server that runs a command: its network, folders, VPN and variables are its "
                                       "options in mcp.json; here only its limits.")))
        self.stop = QCheckBox(tr("Stop it now: its next start uses the change (agents that use it lose it until "
                                 "then)"))
        running = info.get("status") == "running"
        if not running:  # (shown only once it is in the form: a widget shown without a parent is a window of its own)
            self.stop.setVisible(False)
        else:
            form.addRow(plain_label(tr("It runs: the change holds from its next start; a start meanwhile gets an "
                                       "instance of its own with the change."), role="notice-warn"))
            form.addRow(self.stop)
        self.error = plain_label(role="notice-error", selectable=True)
        self.error.setVisible(False)
        form.addRow(self.error)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.try_accept)
        self.buttons.rejected.connect(self.reject)
        form.addRow(self.buttons)
        self.mounts_before = self.mount_state()  # (what the folder fields show now: a change of them is sent)
        if not own:
            for widget in (self.limits, self.network, self.vpn, self.env, *[w for pair in self.mounts.values()
                                                                             for w in pair]):
                widget.setEnabled(False)
            self.show_error(tr("{name} is not a server of yours (built in, a team's task board or a project's): it is not "
                               "changed here.", name=printable(name)))
        if self.endpoint and own:
            why = tr("Reached at its endpoint: no container of it runs here, so limits, folders, variables and a VPN "
                     "do not apply.")
            for widget in (self.limits, self.vpn, self.env, *[w for pair in self.mounts.values() for w in pair],
                           *([self.work] if getattr(self, "work", None) is not None else [])):
                set_enabled(widget, False, why)
        if values and values.get("limits") and not self.endpoint:
            self.limits.set_values({**self.limits.values(), **values["limits"]})
        self.update_state()

    def mount_state(self):
        """[(target, host folder or "default", mode)] of the folder fields: an empty one is its default where it has
        one, else left out."""
        return [(target, edit.text().strip() or backend.MCP_DEFAULT_FOLDER, "rw" if writable.isChecked() else "ro")
                for target, (edit, writable) in self.mounts.items()
                if edit.text().strip() or target in self.declared]

    def check_mount(self, target):
        edit, writable = self.mounts[target]
        reason = mount_reason(self.mcp, target, edit.text().strip(), "rw" if writable.isChecked() else "ro") \
            if self.host == "local" and edit.text().strip() else None
        self.mount_reasons[target].setText(reason or "")
        self.mount_reasons[target].setVisible(bool(reason))
        mark(edit, reason)
        self.update_state()

    def problems(self):
        found = list(self.limits.problems().values())
        found += [reason.text() for reason in self.mount_reasons.values() if reason.text()]
        found += list(self.env.problems().values()) if self.info.get("kind", "image") != "command" and not \
            getattr(self, "endpoint", False) else []
        return found

    def update_state(self):
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok) if hasattr(self, "buttons") else None
        if ok is not None:
            ok.setEnabled(self.info.get("own", True) and not self.problems())
        if getattr(self, "given", None) is not None and getattr(self, "env", None) is not None:
            self.given.update_from(self.env.specs(), self.network.currentData())

    def show_error(self, text):
        self.error.setText(str(text or ""))
        self.error.setVisible(bool(text))

    def changes(self):
        """The keywords of backend.mcp_set_args for what differs from the definition (ValueError: not valid)."""
        if self.problems():
            raise ValueError("; ".join(self.problems()))
        definition = self.info.get("definition") if isinstance(self.info.get("definition"), dict) else {}
        kind = self.info.get("kind", "image")
        values = self.limits.values()
        changes = {}
        for key in ("memory", "cpus", "pids", "tmp"):
            before = definition.get(key) if kind != "command" else \
                ((self.info.get("limits") or {}).get(key) if option_given(definition, key) else None)
            now = values.get(key)
            if str(now if now is not None else "") != str(before if before is not None else ""):
                changes[key] = now if now is not None else "default"
        if kind != "command":
            if self.network.currentData() != backend.mcp_network_of(definition):
                changes["network"] = self.network.currentData()
            if self.tls.currentData() != backend.mcp_tls_check_word(definition):
                changes["tls_check"] = self.tls.currentData()
            vpn = self.vpn.text().strip()
            if vpn != (definition.get("vpn") or ""):
                changes["vpn"] = vpn or None
            mounts = self.mount_state()
            if self.declared:  # (with defaults: what the fields showed at first is what the definition is)
                if sorted(mounts) != sorted(self.mounts_before):
                    changes["mounts"] = mounts
            else:
                before = [(m.get("target"), m.get("host"), m.get("mode", "ro")) for m in definition.get("mounts", [])
                          if isinstance(m, dict)]
                if sorted(mounts) != sorted(before):
                    changes["mounts"] = mounts
            env = self.env.specs()
            if sorted(env) != definition_specs(definition):
                changes["env"] = env
            self.given.update_from(env, self.network.currentData())
            if self.given.wanted() and ("env" in changes or "network" in changes):
                changes["allow_given"] = True
        return changes

    def arguments(self):
        """The words after `sandbox-ai` of the `mcp set` this dialog asks for (None: nothing changed)."""
        changes = self.changes()
        if not changes:
            return None
        return backend.mcp_set_args(self.info.get("name"), stop=self.stop.isChecked() and self.stop.isVisible(),
                                    **changes)

    def try_accept(self):
        """OK: nothing that is not valid is taken (the dialog stays open with the reason); a change runs `mcp set`
        with the dialog open, and only its success closes it."""
        try:
            arguments = self.arguments()
        except ValueError as exc:
            self.show_error(printable_text(str(exc)))
            self.limits.focus_first_problem()
            return
        if arguments is None:
            self.accept()
            return
        if self.submit is None:
            self.accepted_arguments = arguments
            self.accept()
            return
        self.show_error("")
        self.buttons.setEnabled(False)
        self.submitting = True
        self.submit(arguments, self.submitted)

    def reject(self):
        """Cancel, Esc, the [x] - not while sandbox-ai takes the change: its answer (a refusal to correct) comes here,
        and the page lists the servers again only after it."""
        if getattr(self, "submitting", False):
            return
        super().reject()

    def submitted(self, status, out, err):
        self.submitting = False
        self.buttons.setEnabled(True)
        if status != 0:
            self.show_error((printable_text((err or out).strip()) or tr("exit status {status}", status=status)))
            self.update_state()
            return
        self.result_text = printable_text((out or err).strip())
        self.accept()


def option_given(definition, key):
    """Whether a command server's options set limit KEY themselves (--memory, --cpus, --pids)."""
    option = {"tmp": "--tmp-size"}.get(key, f"--{key}")
    return any(token == option or str(token).startswith(option + "=") for token in definition.get("options", []))


def run_submit(sai, host, owner=None):
    """SUBMIT for ServerPropertiesDialog: `sandbox-ai ARGUMENTS` on HOST in the background (sai.host_run)."""
    def submit(arguments, done):
        background(lambda: sai.host_run(host, *arguments, timeout=300), owner=owner, work=True, timeout=330,
                   done=lambda result, error: done(*(result if error is None else (1, "", str(error)))))
    return submit
