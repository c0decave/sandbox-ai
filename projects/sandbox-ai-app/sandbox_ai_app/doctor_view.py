"""`sandbox-ai doctor` for a human: the checks grouped by area (System, Engine, Agents, Project), each with a status
icon in the theme's colours, what was found in plain words and how to fix it - and Fix, which does it.

The results come from sandbox-ai's doctor module in this process ((status, check, detail, hint) tuples), from
`sandbox-ai doctor --json` (another host: a list of {status, check, detail, hint, group}), or, from an older
sandbox-ai, as its text output (parse_text). A check's fix is the doctor's own (--json "fix", doctor.fix_of: its
commands, whether it talks to you, whether it needs root), else the command its hint names (hint_fix). Fix (the row's,
or Fix all) asks once and runs it on the host checked (user 2026-12-25: "Wir wollen immer direkt aus der App eine
Lösung haben!"): in a terminal tab there (a build, a login, the plugin installer; root's commands with sudo, which asks
there - root_fix), an unlock as the primary password's question; then the host is checked again. Above the checks:
which sandbox-ai answered (the doctor's first check, id "sandbox-ai-version": its version, where it is installed, its
Python), or for an older one without it, the version the hosts list knows (version_header).
"""
from __future__ import annotations

import re
import shlex

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox, QHeaderView, QMenu, QPlainTextEdit, QPushButton, QSplitter, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from . import applog
from . import theme, widgets
from .files import printable, printable_text
from .copying import copy_entries
from .i18n import N_, tr
from .widgets import plain_label, safe_tooltip, shown_as_text

STATUSES = ("fail", "warn", "ok", "skip")
SYMBOLS = {"ok": "✔", "warn": "!", "fail": "✘", "skip": "–"}
COLOURS = {"ok": "ok", "warn": "warn", "fail": "bad", "skip": "muted"}
WORDS = {"ok": N_("Passed"), "warn": N_("Warning"), "fail": N_("Problem"), "skip": N_("Not checked")}
# The doctor's own areas (doctor.GROUPS), in its order; a check that fits none is in the last.
GROUPS = (("System", N_("System")), ("Engine", N_("Engine (Podman, Bubblewrap, images)")),
          ("Agents", N_("Agents (logins, kits, plugins)")), ("Project", N_("Project and security mode")))
# The doctor's titles by area, for results without a group (an older sandbox-ai's --json or text).
PREFIXES = {"System": ("Ordinary user", "Python", "sandbox-ai", "User namespaces", "systemd user session",
                       "Connection proxy"),
            "Engine": ("Podman", "podman machine", "pasta", "Delegated UID/GID ranges", "newuidmap", "Image ", "VPN",
                       "Bubblewrap", "TIOCSTI", "Firejail", "nft", "setpriv", "slirp"),
            "Agents": ("Login ", "Kit ", "Kits", "Plugins")}
LOCAL = "local"
VERSION_ID = "sandbox-ai-version"  # doctor --json: the first check, sandbox-ai itself (with "version", "kind", ...)
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:[.+-][0-9A-Za-z.+-]+)?")
# Where a sandbox-ai is installed, by the kind the doctor and the hosts list give (hosts.installation).
WHERE = {"system": N_("system installation in {prefix}"), "user": N_("the user's own installation"),
         "checkout": N_("a checkout"), "pip": N_("a pip installation"), "package": N_("a package ({package})")}
COMMAND_WORDS = ("sandbox-ai", "sudo", "podman", "systemctl", "loginctl", "modprobe", "sysctl", "apt", "apt-get", "dnf",
                 "pacman", "zypper", "brew", "usermod", "git", "echo", "chmod", "mkdir")


def group_of(check, groups=None):
    """The area of the check titled CHECK (the doctor module's group_of when given as GROUPS)."""
    if groups is not None:
        try:
            return groups(check)
        except Exception as _exc:  # noqa: BLE001 - the app's own table below
            applog.swallowed("doctor_view", "group_of: the app's own table below", _exc)
    for name, prefixes in PREFIXES.items():
        if any(check == p or check.startswith(p) for p in prefixes):
            return name
    return "Project"


def fix_command(hint):
    """The command in a doctor's hint, to copy (`podman info`, "sandbox-ai build claude", "sudo modprobe tun ..."),
    or "" when the hint is advice in words."""
    hint = (hint or "").strip()
    quoted = re.search(r"`([^`]+)`", hint)
    if quoted:
        return quoted.group(1).strip()
    text = re.sub(r"^(?:run|try|then run)\s*:\s+", "", hint, flags=re.IGNORECASE)
    if text.split(" ", 1)[0] not in COMMAND_WORDS:
        return ""
    return re.split(r"\s+\(|;\s|,\s+(?:or|then|and)\s", text)[0].strip().rstrip(".")


def fix_commands(hint):
    """The commands a doctor's hint names, one after the other ("podman machine stop NAME; podman machine set
    --memory 12288", "podman machine init --rootful=false && podman machine start", "sandbox-ai needs rootless
    Podman: podman machine stop m; ..."): [[word, ...]], [] for advice."""
    hint = (hint or "").strip()
    if re.search(r"`([^`]+)`", hint):
        first = fix_command(hint)
        return [shlex.split(first)] if first else []
    text = re.sub(r"^(?:run|try|then run)\s*:\s+", "", hint, flags=re.IGNORECASE)
    if ": " in text and text.split(": ", 1)[1].split(" ", 1)[0] in COMMAND_WORDS:
        text = text.split(": ", 1)[1]  # (words before a colon that leads to the commands)
    commands = []
    for part in re.split(r"\s*(?:;|&&)\s+", text):
        part = re.split(r"\s+\(|,\s+(?:or|then|and)\s", part)[0].strip()
        if part.endswith(("...", "…")):
            break  # (a value left to the human, "git config --global user.name ...": no command to run as it is)
        part = part.rstrip(".")
        try:
            words = shlex.split(part)
        except ValueError:
            break
        if not words or words[0] not in COMMAND_WORDS:
            break
        commands.append(words)
    return commands


GIT_IDENTITY = "Git identity"  # the doctor's check of the global user.name/user.email (--git-identity)


def ask_identity(parent, host):
    """(name, e-mail address) typed for Git's global identity on HOST, or None: cancelled or not both given."""
    from PySide6.QtWidgets import QInputDialog
    local = host in (None, "", LOCAL)  # (this computer: a whole text of its own, never slotted into "on {host}")
    name, ok = QInputDialog.getText(parent, tr("Git identity"), shown_as_text(
        tr("Your name for Git commits on this computer:") if local else
        tr("Your name for Git commits on {host}:", host=printable(host))))
    if not ok or not name.strip():
        return None
    mail, ok = QInputDialog.getText(parent, tr("Git identity"), shown_as_text(
        tr("Your e-mail address for Git commits on this computer:") if local else
        tr("Your e-mail address for Git commits on {host}:", host=printable(host))))
    if not ok or not mail.strip() or re.search(r"[\0\n\r]", name + mail):
        return None
    return name.strip()[:200], mail.strip()[:200]


def installs(fix):
    """Whether FIX installs a host tool (the doctor's kind "tool", or a package manager's install): done before the
    fixes that use the tool."""
    return fix.get("kind") == "tool" or any(
        "install" in command[1:4] and command[0] in ("brew", "sudo", "apt", "apt-get", "dnf", "pacman", "zypper")
        for command in fix.get("commands") or [])


def hint_fix(check, hint):
    """A fix of the doctor's form for a check whose doctor gave none but whose HINT names commands (an older doctor,
    or a hint such as `sandbox-ai dns-lists sync`, `podman machine start NAME`), else None."""
    try:
        commands = fix_commands(hint)
    except ValueError:
        return None
    if not commands:
        return None
    own = all(command[0] == "sandbox-ai" for command in commands)
    return {"id": f"hint:{check}", "kind": "hint", "name": check, "missing": check, "title": hint,
            "commands": commands, "terminal": True, "verdict": "offered" if own else "manual", "why": ""}


def checked_fix(fix):
    """FIX (the doctor's, from its JSON: another host's words) as the view runs it: its commands plain word lists,
    its texts printable lines; None when it has nothing to run."""
    if not isinstance(fix, dict):
        return None
    commands = [[str(word) for word in command] for command in fix.get("commands") or []
                if isinstance(command, list) and command and all(isinstance(word, str) and word and
                                                                  not re.search(r"[\0\n\r]", word)
                                                                  for word in command)][:8]
    if not commands or fix.get("verdict") == "refused":
        return None
    line = lambda value: printable(" ".join(str(value or "").split()))[:600]  # noqa: E731
    return {"id": line(fix.get("id")), "kind": line(fix.get("kind")), "name": line(fix.get("name")),
            "missing": line(fix.get("missing")), "title": line(fix.get("title")), "commands": commands,
            "terminal": fix.get("terminal") is True, "verdict": line(fix.get("verdict")), "why": line(fix.get("why"))}


def normalize(results, groups=None, fixes=None):
    """[{status, check, detail, hint, group, command, fix}] of RESULTS: tuples of the doctor module (FIXES: its fix_of,
    which gives each check's fix) or dicts of --json (their "fix")."""
    found = []
    for result in results or []:
        fix = None
        if isinstance(result, dict):
            status, check, detail, hint = (result.get(k, "") for k in ("status", "check", "detail", "hint"))
            group, fix = result.get("group"), result.get("fix")
        else:
            status, check, detail, hint = (list(result) + ["", "", "", ""])[:4]
            group = None
            if fixes is not None:
                try:
                    fix = fixes(*(list(result) + ["", "", "", ""])[:4])
                except Exception as _exc:  # noqa: BLE001 - its hint's command then
                    applog.swallowed("doctor_view", "normalize: the doctor's fix_of failed", _exc)
        status = str(status) if str(status) in STATUSES else "skip"
        check, detail, hint = (printable(str(v or "")) for v in (check, detail, hint))
        group = group if group in dict(GROUPS) else group_of(check, groups)
        fix = checked_fix(fix) if status in ("fail", "warn") else None
        if fix is None and status in ("fail", "warn"):
            fix = hint_fix(check, hint)
        if fix is None and status in ("fail", "warn") and check == GIT_IDENTITY:
            # (its hint names no value - "git config --global user.name ...": Fix asks the name and the address)
            fix = {"id": "git-identity", "kind": "git-identity", "name": check, "missing": detail,
                   "title": tr("set your Git name and e-mail address"), "terminal": True, "verdict": "offered",
                   "why": "", "commands": [["git", "config", "--global", "user.name"],
                                           ["git", "config", "--global", "user.email"]]}
        found.append({"status": status, "check": check, "detail": detail, "hint": hint, "group": group,
                      "command": fix_command(hint), "fix": fix})
    return found


def version_entry(results):
    """The doctor's check of sandbox-ai itself in RESULTS (tuples, --json dicts or parse_text's dicts), or None."""
    for result in results or []:
        if isinstance(result, dict) and (result.get("id") == VERSION_ID or result.get("check") == "sandbox-ai"):
            return result
        if isinstance(result, (list, tuple)) and len(result) >= 3 and result[1] == "sandbox-ai":
            return {"status": result[0], "check": result[1], "detail": result[2]}
    return None


def where_words(info):
    """Where INFO (the doctor's entry or the hosts list's status of a host) says sandbox-ai is installed, or ""."""
    kind = info.get("kind") if isinstance(info, dict) else None
    if kind not in WHERE:
        return ""
    return tr(WHERE[kind], prefix=printable(str(info.get("prefix") or "?")),
              package=printable(str(info.get("package") or "?")))


def version_header(results, host=None, known=None):
    """The line above a doctor's checks: "sandbox-ai 0.1.80 on HOST — system installation in /usr/local (PATH),
    Python 3.12.3" from the doctor's first check; from an older doctor that only says "0.1.70 (PATH)", that; without
    such a check, KNOWN (the hosts list's {version, kind, ...} of HOST) marked "(from the hosts list)"; "" when no
    version is known."""
    entry, where, source, version = version_entry(results), "", "", None
    if entry is not None:
        detail = str(entry.get("detail") or "")
        found = VERSION.search(detail)
        version = entry.get("version") or (found.group(0) if found else None)
        if entry.get("version") and entry.get("kind"):
            where = where_words(entry) or ""
            if entry.get("path"):
                where = f"{where} ({entry['path']})" if where else str(entry["path"])
            if entry.get("python"):
                where += f", Python {entry['python']}"
        elif found and found.start() == 0:
            where = detail[found.end():].lstrip(" ,;")
    if not version and isinstance(known, dict) and known.get("version"):
        version, where, source = known["version"], where_words(known), tr("(from the hosts list)")
    if not version:
        return ""
    head = tr("sandbox-ai {version} on {host}", version=version, host=host) if host else f"sandbox-ai {version}"
    return printable(head + (f" — {where}" if where else "") + (f" {source}" if source else ""))


LINE = re.compile(r"^\s*(ok|WARN|FAIL|--)\s+(.+?)\s{2,}(.*)$")


def parse_text(text):
    """The checks of doctor's text output (the table or --plain): [{status, check, detail, hint}]; a "-> hint" line
    belongs to the check above it."""
    found = []
    for line in (text or "").splitlines():
        match = LINE.match(line)
        if match:
            status = {"ok": "ok", "WARN": "warn", "FAIL": "fail", "--": "skip"}[match.group(1)]
            found.append({"status": status, "check": match.group(2).strip(), "detail": match.group(3).strip(),
                          "hint": ""})
        elif found and line.strip().startswith("->"):
            found[-1]["hint"] = line.strip()[2:].strip()
        elif found and found[-1]["hint"] and line.startswith("   ") and line.strip():
            found[-1]["hint"] += " " + line.strip()
    return found


def summary(checks):
    failed = sum(c["status"] == "fail" for c in checks)
    warned = sum(c["status"] == "warn" for c in checks)
    if not checks:
        return tr("The doctor found nothing to check."), "muted"
    if failed or warned:
        return tr("Problems: {failed}, warnings: {warned}. Each says how to fix it.", failed=failed,
                  warned=warned), "bad" if failed else "warn"
    return tr("Everything needed is in place."), "ok"


CHECK_COLUMN = 240  # px the check's title gets at most; what was found and how to fix it share the rest, wrapped


class DoctorView(QWidget):
    """The checks as a list by area: problems first in each area, an area where all is fine folded; a click on a row
    shows it whole below (wrapped, the fix command selectable) and selects its fix command for copying. A narrow pane
    (the Hosts page) stays readable: the columns wrap, the rows grow when the columns change. An answer it cannot
    read (an older or unknown sandbox-ai's text) is shown as it came."""
    copied = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        # Which sandbox-ai answered: its version, where it is installed, its Python (version_header).
        self.version_line = plain_label()
        self.version_line.setAccessibleName(tr("The sandbox-ai that was checked"))
        self.version_line.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        font = QFont(self.version_line.font())
        font.setBold(True)
        self.version_line.setFont(font)
        self.version_line.setVisible(False)
        layout.addWidget(self.version_line)
        self.summary = plain_label(tr("Not checked yet: press Check."), role="secondary")
        self.only_problems = QCheckBox(tr("Only problems and warnings"))
        self.only_problems.toggled.connect(lambda _=False: self.show_checks())
        self.fix_button = QPushButton(tr("Fix"))
        self.fix_button.setToolTip(tr("Does what fixes the selected check, on the host checked, then checks again"))
        self.fix_button.setEnabled(False)
        self.fix_button.clicked.connect(lambda _=False: self.fix_selected())
        self.fix_all_button = QPushButton(tr("Fix all"))
        self.fix_all_button.setToolTip(tr("Does what fixes every problem and warning that has a fix, on the host "
                                          "checked, then checks again"))
        self.fix_all_button.setEnabled(False)
        self.fix_all_button.clicked.connect(lambda _=False: self.fix_all())
        layout.addWidget(widgets.flow(self.summary, self.only_problems, self.fix_button, self.fix_all_button))  # (rows that wrap: the status
        # line squeezed beside the two others was cut in German at the smallest window, 2026-12-12)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("column|Check"), tr("What was found"), tr("How to fix")])
        self.tree.setAccessibleName(tr("The doctor's checks"))
        self.tree.setWordWrap(True)
        self.tree.setUniformRowHeights(False)
        self.tree.setRootIsDecorated(True)
        self.tree.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        # Wrapped rows take their height from the column widths: laid out again when a column changes.
        self.relayout = QTimer(self)
        self.relayout.setSingleShot(True)
        self.relayout.setInterval(50)
        self.relayout.timeout.connect(self.tree.doItemsLayout)
        header.sectionResized.connect(lambda *_: self.relayout.start())
        self.tree.itemSelectionChanged.connect(self.selection_changed)
        self.tree.itemDoubleClicked.connect(lambda item, _c: self.copy_item(item))
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.menu)
        # The selected check whole (status, what was found, how to fix, the command), or a text that could not be
        # read as checks: selectable, wrapped, never cut.
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setAccessibleName(tr("The check chosen, whole"))
        self.detail.setPlaceholderText(tr("Select a check to read it whole here."))
        self.detail.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(self.tree)
        split.addWidget(self.detail)
        split.setStretchFactor(0, 4)
        split.setStretchFactor(1, 1)
        layout.addWidget(split, 1)
        self.checks, self.raw, self.host, self.recheck = [], "", None, None

    def set_results(self, results, groups=None, host=None, known=None, fixes=None):
        """Show RESULTS (doctor tuples or --json dicts); GROUPS: the doctor module's group_of, if any; HOST: whose
        doctor it is (its fixes run there); KNOWN: the hosts list's status of HOST, for the version above when the
        doctor does not say it; FIXES: the doctor module's fix_of (tuples: this machine's doctor)."""
        self.checks, self.raw, self.host = normalize(results, groups, fixes), "", host
        header = version_header(results, host, known)
        self.version_line.setText(header)
        self.version_line.setVisible(bool(header))
        self.show_checks()

    def set_text(self, text, host=None, known=None):
        """Show doctor's text output (an older sandbox-ai without --json); a text that holds no check it can read
        is shown as it came (escaped)."""
        self.set_results(parse_text(text), host=host, known=known)
        if not self.checks and (text or "").strip():
            self.raw = "\n".join(printable(line) for line in str(text).strip().splitlines())
            self.summary.setText(tr("The doctor answered in a form this app does not read: its text is below, as it "
                                    "came."))
            widgets.set_sheet(self.summary, "")
            self.detail.setPlainText(self.raw)

    def count(self):
        return len(self.checks)

    def rowCount(self):  # noqa: N802 - as the table it replaces
        return self.count()

    def show_checks(self):
        text, kind = summary(self.checks)
        self.summary.setText(text)
        widgets.set_sheet(self.summary, f"color: {theme.color(kind)}; font-weight: 600;" if kind != "muted" else "")
        self.tree.clear()
        only = self.only_problems.isChecked()
        order = {s: i for i, s in enumerate(STATUSES)}
        bold = QFont(self.tree.font())
        bold.setBold(True)
        for key, title in GROUPS:
            rows = sorted((c for c in self.checks if c["group"] == key and (not only or c["status"] in ("fail", "warn"))),
                          key=lambda c: order[c["status"]])
            if not rows:
                continue
            failed = sum(c["status"] == "fail" for c in rows)
            warned = sum(c["status"] == "warn" for c in rows)
            worst = "fail" if failed else "warn" if warned else "ok"
            label = tr(title) + ("  " + tr("problems: {failed}, warnings: {warned}", failed=failed, warned=warned)
                                 if failed or warned else "  " + tr("all fine"))
            group = QTreeWidgetItem([label, "", ""])
            group.setFont(0, bold)
            group.setIcon(0, theme.dot(COLOURS[worst], 12))
            group.setFirstColumnSpanned(True)
            group.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.tree.addTopLevelItem(group)
            for check in rows:
                fix = check["hint"] if check["status"] in ("fail", "warn") else ""
                item = QTreeWidgetItem([f"{SYMBOLS[check['status']]}  {check['check']}", check["detail"], fix])
                item.setIcon(0, theme.dot(COLOURS[check["status"]], 12))
                item.setForeground(0, theme_brush(check["status"]))
                item.setToolTip(0, tr(WORDS[check["status"]]))
                for column, value in ((1, check["detail"]), (2, fix)):
                    if value:
                        item.setToolTip(column, safe_tooltip(value))
                if fix and check["command"]:
                    item.setToolTip(2, safe_tooltip(tr("Command: {command} (double-click copies it)",
                                                       command=check["command"])))
                if fix and check.get("fix"):
                    item.setToolTip(2, safe_tooltip(tr("Fix does it: {command}", command=" && ".join(
                        shlex.join(command) for command in check["fix"]["commands"]))))
                item.setData(0, Qt.ItemDataRole.UserRole, check["command"] if fix else "")
                item.setData(1, Qt.ItemDataRole.UserRole, check)
                group.addChild(item)
            group.setExpanded(worst != "ok")  # an area where all is fine is folded: the problems stand out
        # The check's title gets what it needs up to CHECK_COLUMN; the rest is for what was found and the fix.
        self.tree.resizeColumnToContents(0)
        self.tree.setColumnWidth(0, min(self.tree.columnWidth(0), CHECK_COLUMN))
        self.detail.setPlainText("")
        self.selection_changed()

    def items(self):
        return [self.tree.topLevelItem(i).child(j) for i in range(self.tree.topLevelItemCount())
                for j in range(self.tree.topLevelItem(i).childCount())]

    def selected_command(self):
        items = self.tree.selectedItems()
        return (items[0].data(0, Qt.ItemDataRole.UserRole) or "") if items else ""

    def selected_check(self):
        items = self.tree.selectedItems()
        check = items[0].data(1, Qt.ItemDataRole.UserRole) if items else None
        return check if isinstance(check, dict) else None

    def fixable(self):
        return [c for c in self.checks if c["status"] in ("fail", "warn") and c.get("fix")]

    def select_first_fixable(self):
        """The first check with a fix chosen (the Fix button's click while none is: audit r8 A8-24)."""
        wanted = [(check.get("area"), check.get("check")) for check in self.fixable()[:1]]
        for item in self.items():
            check = item.data(1, Qt.ItemDataRole.UserRole)
            if wanted and isinstance(check, dict) and (check.get("area"), check.get("check")) == wanted[0]:
                self.tree.setCurrentItem(item)
                self.tree.scrollToItem(item)
                return

    def selection_changed(self):
        check = self.selected_check()
        fixable = self.fixable()
        if check is None:
            widgets.set_enabled(self.fix_button, False, tr("Choose a check that has a fix: a click chooses the first.")
                                if fixable else tr("No check found something to fix from here."),
                                fix=self.select_first_fixable if fixable else False)
        else:
            widgets.set_enabled(self.fix_button, bool(check.get("fix")), None if check.get("fix") else
                                tr("This check has nothing to run from here."), fix=False)
        widgets.set_enabled(self.fix_all_button, bool(fixable), tr("No check found something to fix from here."),
                            fix=False)
        items = self.tree.selectedItems()
        check = items[0].data(1, Qt.ItemDataRole.UserRole) if items else None
        if isinstance(check, dict):
            lines = [f"{tr(WORDS[check['status']])}: {check['check']}"]
            if check["detail"]:
                lines.append(tr("What was found: {detail}", detail=check["detail"]))
            if check["status"] in ("fail", "warn") and check["hint"]:
                lines.append(tr("How to fix: {hint}", hint=check["hint"]))
            if check["status"] in ("fail", "warn") and check.get("fix"):
                lines.append(tr("Fix does it: {command}", command=" && ".join(
                    shlex.join(command) for command in check["fix"]["commands"])))
            self.detail.setPlainText("\n".join(lines))
        elif not self.raw:
            self.detail.setPlainText("")

    def copy_item(self, item):
        command = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else ""
        if command:
            from .widgets import copy_to_clipboard
            if copy_to_clipboard(command):  # (said as copied only when the clipboard holds it)
                self.copied.emit(command)
        return command

    def copy_selected(self):
        items = self.tree.selectedItems()
        return self.copy_item(items[0]) if items else ""

    def menu(self, point):
        item = self.tree.itemAt(point)
        command = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else ""
        check = item.data(1, Qt.ItemDataRole.UserRole) if item is not None else None
        menu = QMenu(self)
        if isinstance(check, dict) and check.get("fix"):
            menu.addAction(tr("Fix"), lambda: self.fix([check]))
        if command:
            menu.addAction(tr("Copy the fix command"), lambda: self.copy_item(item))
        copy_entries(menu, self.tree, point)
        if menu.actions():
            widgets.exec_dropped(menu, self.tree.viewport().mapToGlobal(point))


    # -- Fix: what fixes a check, done on the host checked --

    def fix_selected(self):
        check = self.selected_check()
        return self.fix([check]) if check and check.get("fix") else False

    def fix_all(self):
        return self.fix(self.fixable())

    def fix(self, checks):
        """Ask once (what is fixed, its commands), then run each check's fix on the host checked - one after the
        other, each in a terminal tab there (sudo asks there), an unlock as the password's question - and check again
        (RECHECK) once the last has ended. True when it began."""
        from . import unlock_offer
        checks = [check for check in checks if check and check.get("fix")]
        sai = unlock_offer.sai_of(self)
        if not checks or sai is None:
            return False
        host = self.host or LOCAL
        if any(check["fix"].get("kind") == "git-identity" for check in checks):
            typed = ask_identity(self, host)  # (asked first: the values its two commands set)
            checks = [check if check["fix"].get("kind") != "git-identity" else {**check, "fix": {
                **check["fix"], "commands": [["git", "config", "--global", "user.name", typed[0]],
                                             ["git", "config", "--global", "user.email", typed[1]]]}}
                      for check in checks if typed is not None or check["fix"].get("kind") != "git-identity"]
            if not checks:
                return False
        # (what installs a tool first: `podman machine init` of one check ran before `brew install podman` of the
        # next, in the doctor's order - live audit 2026-12-25, R27)
        checks = [c for c in checks if installs(c["fix"])] + [c for c in checks if not installs(c["fix"])]
        steps = [command for check in checks for command in check["fix"]["commands"]]
        unlock = [check for check in checks if check["fix"]["commands"][0][:3] == ["sandbox-ai", "secrets", "unlock"]]
        if unlock and len(checks) == 1:  # (the primary password asked at once: no question in front of it)
            unlock_offer.offer(self, sai, host, self.checked_again)
            return True
        rooted = any(command[0] == "sudo" for command in steps)
        lead = tr("Fix on this computer:") if host == LOCAL else tr("Fix on {host}:", host=printable(host))
        text = "\n".join([lead, *[f"• {check['check']}: {check['fix']['title'] or check['hint']}" for check in checks]]
                         + ([tr("sudo asks for your password in the terminal.")] if rooted else []))
        if not widgets.confirm(self, tr("Fix"), text, tr("Fix"), details="\n".join(shlex.join(c) for c in steps)):
            return False
        applog.log("INFO", "doctor_view", f"fixes on {host}: " + "; ".join(shlex.join(c) for c in steps)[:800])
        self.summary.setText(tr("Fixing on this computer…") if host == LOCAL else
                             tr("Fixing on {host}…", host=printable(host)))
        self.run_steps(sai, host, [c for c in steps if c[:3] != ["sandbox-ai", "secrets", "unlock"]],
                       unlock=bool(unlock))
        return True

    def run_steps(self, sai, host, steps, unlock=False):
        """STEPS one after the other in terminal tabs on HOST: a run of sandbox-ai's own commands as `sandbox-ai ...`
        there (sai.host_terminal), the others together in one (root_fix: sudo asks there); the next once one ended
        well, the check again after the last (an unlock first when UNLOCK)."""
        from . import root_fix, unlock_offer
        if unlock:
            return unlock_offer.offer(self, sai, host, lambda: self.run_steps(sai, host, steps))
        if not steps:
            return self.checked_again()
        own = steps[0][0] == "sandbox-ai"
        count = next((i for i, command in enumerate(steps) if (command[0] == "sandbox-ai") != own), len(steps))
        now, rest = (steps[:1], steps[1:]) if own else (steps[:count], steps[count:])

        def ended(status):
            if not alive(self):
                return
            if status == 0:
                self.run_steps(sai, host, rest)
            else:
                self.summary.setText(tr("The fix ended with exit status {status}: its terminal says why.",
                                        status=status))
                self.checked_again()
        title = tr("Fix: {command}", command=shlex.join(now[0])[:80])
        if own:
            window = self.window()
            in_terminal = getattr(window, "in_terminal", None)
            try:
                argv = sai.host_terminal(host, *now[0][1:])
            except (OSError, ValueError) as exc:
                widgets.warn(self, tr("Fix"), printable_text(exc))
                return False
            if not callable(in_terminal) or not in_terminal(argv, title, embedded=True, ended=ended):
                widgets.warn(self, tr("Fix"), tr("No terminal to run it in: {command}", command=shlex.join(now[0])))
                return False
            return True
        return root_fix.run(self, sai, host, now, title, ended=ended, ask=False)

    def checked_again(self):
        if alive(self) and callable(self.recheck):
            self.recheck()


def alive(widget):
    try:
        widget.objectName()
    except RuntimeError:
        return False
    return True


def theme_brush(status):
    from PySide6.QtGui import QBrush, QColor
    return QBrush(QColor(theme.color(COLOURS[status])))
