"""Supply chain in the app: the Supply chain tab of the Approvals page, for the current project.

`sandbox-ai supply-chain check DIR` reads the project's lockfiles, manifests and CI files (on the project's host: this
machine, or a host of `sandbox-ai hosts` over SSH) and lists what is risky about the packages they name: a package
on the list of malicious ones, one installed from a URL, a version that is not pinned, an install script, no
checksum, a release or a package that is young, a known vulnerability, and what a CI file does unsafely (an action
that is not pinned, a download piped into a shell, pull_request_target, write-all permissions). Offline it reads
files only. Online (Check online…, asked first) the names and versions of the packages also go to their registries and
to osv.dev.

The view has a Check and a Check online… button, a filter by severity, a summary, a sortable table of the findings
(severity, kind, package, version, file and line, why) with the whole finding and its fix below, Copy and Export… as
text, and Show in the File manager (the project's folder, on its host). Every button is on the table's right-click
menu too. Everything shown comes from lockfiles and registries - names an author chose: plain text, control characters
escaped. The command runs in the background (backend.supply_chain_check); the answer is checked and bounded there."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSplitter, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
    QWidget,
)

from . import backend, tables, theme, widgets
from .files import printable, printable_text
from .i18n import N_, tr
from .widgets import MONO, ask_first, background, explanation, list_menu, plain_label, safe_tooltip, set_enabled

LOCAL = "local"
ROLE = Qt.ItemDataRole.UserRole + 51
COLUMNS = (N_("Severity"), N_("Kind"), N_("Package"), N_("Version"), N_("Where"), N_("Why"))
SEVERITY_TITLES = {"block": N_("severity|Block"), "warn": N_("severity|Warning"), "note": N_("severity|Note")}
# What each kind of finding is, in a few words (a kind this app does not know is shown as the command wrote it).
KINDS = {
    "malicious": N_("malicious package"), "url-source": N_("installed from a URL"), "unpinned": N_("not pinned"),
    "install-script": N_("install script"), "no-integrity": N_("no checksum"), "young": N_("young release"),
    "new": N_("new package"), "vulnerable": N_("known vulnerability"), "ci-unpinned": N_("CI action not pinned"),
    "ci-pipe-to-shell": N_("CI pipes a download into a shell"),
    "ci-pr-target-checkout": N_("CI: pull_request_target checks out the PR"),
    "ci-write-all": N_("CI: write-all permissions"), "no-lockfile": N_("no lockfile"),
    "offline-copy": N_("offline copy"),
}
# The Show box: (key, the severities it lists; None: all).
FILTERS = (("all", None, N_("All findings")), ("block", ("block",), N_("Blocking only")),
           ("warn", ("warn",), N_("Warnings only")), ("note", ("note",), N_("Notes only")))


def severity_text(severity):
    return tr(SEVERITY_TITLES[severity]) if severity in SEVERITY_TITLES else printable(severity)


def kind_text(kind):
    return tr(KINDS[kind]) if kind in KINDS else printable(kind)


def where_text(finding):
    """file:line of FINDING ("" when it names no file)."""
    if not finding.get("file"):
        return ""
    return f"{finding['file']}:{finding['line']}" if finding.get("line") else finding["file"]


def finding_text(finding):
    """Everything FINDING says, one field per line, plain text."""
    name = " ".join(part for part in (finding.get("package"), finding.get("version")) if part)
    rows = [(tr("Severity"), severity_text(finding.get("severity"))), (tr("Kind"), kind_text(finding.get("kind"))),
            (tr("Ecosystem"), finding.get("ecosystem")), (tr("Package"), name), (tr("Where"), where_text(finding)),
            (tr("Why"), finding.get("why")), (tr("Fix"), finding.get("fix")), ("id", finding.get("id"))]
    width = max(len(title) for title, _ in rows)
    return "\n".join(f"{title.ljust(width)}  {printable(value)}" for title, value in rows if value)


def summary_text(result, shown=None):
    """The summary line of RESULT (backend.parse_supply_chain): what was checked, the counts, offline or online."""
    counts = result["summary"]
    packages = sum(result["packages"].values())
    line = tr("{block} blocking, {warn} warnings, {note} notes in {packages} packages of {files} files",
              block=counts["block"], warn=counts["warn"], note=counts["note"], packages=packages,
              files=len(result["files"]))
    line += " - " + (tr("online: registries and osv.dev asked") if result["online"] else tr("offline: nothing left "
                                                                                           "this host"))
    if shown is not None and shown != len(result["findings"]):
        line += " - " + tr("{shown} of {count} listed", shown=shown, count=len(result["findings"]))
    if result["truncated"]:
        line += " - " + tr("the list is cut at {count} findings", count=backend.SUPPLY_CHAIN_FINDINGS)
    return line


def overview_text(result):
    """What the check read, as the table's detail shows it while no finding is chosen: files, packages, notes."""
    lines = [f"{tr('Checked')}: {printable(result['checked'])}"]
    if result["packages"]:
        lines.append(f"{tr('Packages')}: " + ", ".join(f"{printable(name)} {count}"
                                                       for name, count in sorted(result["packages"].items())))
    if result["files"]:
        lines += ["", tr("Files read:")] + [f"  {printable(name)}" for name in result["files"]]
    else:
        lines += ["", tr("No lockfile, manifest or CI file found in the project.")]
    if result["notes"]:
        lines += ["", tr("Notes:")] + [f"  {printable(note)}" for note in result["notes"]]
    return "\n".join(lines)


def report_text(result, findings, project, host=None):
    """The text of Copy and Export…: the project, the summary, then each of FINDINGS (the ones shown) as finding_text
    writes it, separated by an empty line."""
    where = tr("{path} on {host}", path=printable(project), host=printable(host)) if host and host != LOCAL else \
        printable(project)
    head = [f"{tr('Supply chain')}: {where}", summary_text(result), f"{tr('Checked')}: {printable(result['checked'])}"]
    blocks = ["\n".join(head)] + [finding_text(finding) for finding in findings]
    if result["notes"]:
        blocks.append("\n".join([tr("Notes:")] + [f"  {printable(note)}" for note in result["notes"]]))
    return "\n\n".join(blocks) + "\n"


class FindingItem(QTreeWidgetItem):
    """A row of the table: sorts severity worst first, file and line as a file and a number, the rest as the language's
    alphabet (Qt's own would sort "12" before "2")."""

    def key(self, column):
        finding = self.data(0, ROLE) or {}
        if column == 0:
            return (backend.SUPPLY_CHAIN_SEVERITIES.index(finding["severity"])
                    if finding.get("severity") in backend.SUPPLY_CHAIN_SEVERITIES else 9,)
        if column == 4:
            return (widgets.text_order(finding.get("file") or ""), finding.get("line") or 0)
        return (widgets.text_order(self.text(column)),)

    def __lt__(self, other):
        # (never super().__lt__(): see widgets.SortItem)
        column = self.treeWidget().sortColumn() if self.treeWidget() is not None else 0
        return self.key(column) < other.key(column)


class SupplyChainView(QWidget):
    """The supply-chain check of one project (set_project: its folder, and its host when it is not this machine's)."""
    counted = Signal(int)  # blocking findings and warnings of the last check, for the tab's title
    show_files = Signal(str, str)  # (host, folder): the project's folder in the File manager

    def __init__(self, sai):
        super().__init__()
        self.sai, self.project, self.host, self.result = sai, None, LOCAL, None
        self.token, self.running, self.shown = 0, False, []
        layout = QVBoxLayout(self)
        self.where = plain_label(selectable=True, log="supply-chain")
        self.where.setAccessibleName(tr("Project checked"))
        layout.addWidget(self.where)
        layout.addWidget(explanation(tr("Reads the project's lockfiles and CI files for risky packages. Offline, no "
                                        "file leaves the host.")))
        top = QHBoxLayout()
        self.check_button = QPushButton(tr("Check"))
        self.check_button.setToolTip(tr("Read the project's lockfiles, manifests and CI files (offline: nothing is "
                                        "sent anywhere)"))
        self.check_button.clicked.connect(lambda _=False: self.check())
        self.online_button = QPushButton(tr("Check online…"))
        self.online_button.setToolTip(tr("As Check, and ask the registries and osv.dev about each package (asked "
                                         "first: they learn the names and versions)"))
        self.online_button.clicked.connect(lambda _=False: self.check_online())
        self.filter = QComboBox()
        self.filter.setAccessibleName(tr("Show findings"))
        for key, _severities, title in FILTERS:
            self.filter.addItem(tr(title), key)
        self.filter.currentIndexChanged.connect(lambda _=0: self.show_findings())
        shown_label = QLabel(tr("Show:"))
        shown_label.setBuddy(self.filter)
        top.addWidget(self.check_button)
        top.addWidget(self.online_button)
        top.addSpacing(12)
        top.addWidget(shown_label)
        top.addWidget(self.filter)
        top.addStretch(1)
        layout.addLayout(top)
        self.summary = plain_label(selectable=True, log="supply-chain")
        self.summary.setAccessibleName(tr("Summary"))
        layout.addWidget(self.summary)
        split = QSplitter(Qt.Orientation.Vertical)
        self.tree = QTreeWidget()
        self.tree.setAccessibleName(tr("Supply chain findings"))
        self.tree.setHeaderLabels([tr(title) for title in COLUMNS])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setSortingEnabled(True)
        self.tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        tables.setup(self.tree, 5, (0, 1, 3))
        self.tree.currentItemChanged.connect(lambda *_: self.show_details())
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setFont(MONO)
        self.detail.setAccessibleName(tr("Details"))
        self.detail.setPlaceholderText(tr("Choose a finding to see why it matters and how to fix it."))
        split.addWidget(self.tree)
        split.addWidget(self.detail)
        split.setSizes([320, 200])
        layout.addWidget(split, 1)
        bottom = QHBoxLayout()
        self.copy_button = QPushButton(tr("Copy as text"))
        self.copy_button.setToolTip(tr("The findings shown, as text, to the clipboard"))
        self.copy_button.clicked.connect(lambda _=False: self.copy())
        self.export_button = QPushButton(tr("Export…"))
        self.export_button.setToolTip(tr("The findings shown, as a text file"))
        self.export_button.clicked.connect(lambda _=False: self.export())
        self.files_button = QPushButton(tr("Show in the File manager"))
        self.files_button.setToolTip(tr("The project's folder in the File manager"))
        self.files_button.clicked.connect(lambda _=False: self.show_in_files())
        for button in (self.copy_button, self.export_button, self.files_button):
            bottom.addWidget(button)
        bottom.addStretch(1)
        layout.addLayout(bottom)
        self.status = plain_label(role="secondary", selectable=True, log="supply-chain")
        self.status.setAccessibleName(tr("Status"))
        layout.addWidget(self.status)
        list_menu(self.tree, lambda: [self.check_button, self.online_button, None, self.copy_button,
                                      self.export_button, self.files_button])
        self.reset()

    # -- which project --

    def set_project(self, path, host=None):
        """The project PATH of HOST (None: this machine) from now on: the check of the project before goes."""
        host = host or LOCAL
        path = str(path) if path else None
        if (path, host) == (self.project, self.host):
            return
        self.project, self.host = path, host
        self.token += 1
        self.running = False
        self.reset()

    def reset(self):
        """No check yet for the project shown."""
        self.result, self.shown = None, []
        self.tree.clear()
        self.detail.clear()
        self.summary.setText("")
        if not self.project:
            self.where.setText(tr("No project chosen."))
            # (the project chosen here, then checked - never "open a project" in words: audit r8 A8-9)
            if self.can_choose():
                self.where.fix_runs(self.check)  # (what runs after the project is chosen)
                self.where.offer(tr("Open a project…"), lambda: self.choose_project(self.check))
            self.status.setText("")
        else:
            self.where.setText(tr("Project: {path} on {host}", path=printable(self.project), host=printable(self.host))
                               if self.host != LOCAL else tr("Project: {path}", path=printable(self.project)))
            self.status.setText(tr("Not checked yet: press Check."))
        self.counted.emit(0)
        self.update_buttons()

    # -- the check --

    def check(self):
        self.run(False)

    def check_online(self):
        """Check online…: asked first - the names and versions of every package go to their registries and to osv.dev."""
        if not self.project:
            return
        text = tr("Package names and versions of {path} are sent to their registries (npm, PyPI, crates.io, the Go "
                  "proxy) and to osv.dev, to ask about young releases and known vulnerabilities. They learn what "
                  "the project uses. Nothing else leaves the host.", path=printable(self.project))
        if self.host != LOCAL:
            text += " " + tr("The check runs on {host}: the requests come from there.", host=printable(self.host))
        if not ask_first(self, "supply-chain-online", tr("Check online"), text, tr("Check online")):
            return
        self.run(True)

    def run(self, online):
        if not self.project or self.running:
            return
        self.token += 1
        token, self.running = self.token, True
        self.update_buttons()
        self.status.setText(tr("Checking {path}…", path=printable(self.project)))
        background(self.sai.supply_chain_check, self.project, online, None if self.host == LOCAL else self.host,
                   owner=self, source=[self.check_button, self.online_button],
                   timeout=(backend.SUPPLY_CHAIN_ONLINE_SECONDS if online else backend.SUPPLY_CHAIN_SECONDS) + 30,
                   done=lambda result, error: self.checked(token, result, error))

    def checked(self, token, result, error):
        if token != self.token:  # another project was chosen meanwhile
            return
        self.running = False
        if error is not None:
            self.reset_result()
            self.status.setText(tr("Not checked: {error}", error=printable_text(error)))
            self.update_buttons()
            return
        self.result = result
        self.show_findings()
        counts = result["summary"]
        self.counted.emit(counts["block"] + counts["warn"])
        self.status.setText(tr("Nothing found: no risky package or CI step.") if not result["findings"] else
                            tr("{count} findings. Choose one to see why and how to fix it.",
                               count=len(result["findings"])))
        self.update_buttons()

    def reset_result(self):
        self.result, self.shown = None, []
        self.tree.clear()
        self.detail.clear()
        self.summary.setText("")
        self.counted.emit(0)

    # -- the table --

    def chosen_severities(self):
        key = self.filter.currentData()
        return next((severities for name, severities, _title in FILTERS if name == key), None)

    def show_findings(self):
        """The findings of the last check the filter lets through, in the table (the one chosen stays chosen)."""
        if self.result is None:
            return
        item = self.tree.currentItem()
        chosen = (item.data(0, ROLE) or {}).get("id") if item is not None else None
        severities = self.chosen_severities()
        self.shown = [f for f in self.result["findings"] if severities is None or f["severity"] in severities]
        self.tree.setSortingEnabled(False)
        self.tree.clear()
        colours = {"block": QBrush(theme.color("bad")), "warn": QBrush(theme.color("warn"))}
        for finding in self.shown:
            version = finding["version"]
            row = FindingItem([severity_text(finding["severity"]), kind_text(finding["kind"]),
                               printable(finding["package"]), printable(version), printable(where_text(finding)),
                               printable(finding["why"])])
            row.setData(0, ROLE, finding)
            if finding["severity"] in colours:
                row.setForeground(0, colours[finding["severity"]])
            tip = finding["why"] + (f"\n{tr('Fix')}: {finding['fix']}" if finding["fix"] else "")
            for column in (2, 4, 5):
                row.setToolTip(column, safe_tooltip(printable_text(tip) if column == 5 else row.text(column)))
            self.tree.addTopLevelItem(row)
            if chosen and finding["id"] == chosen:
                self.tree.setCurrentItem(row)
        self.tree.setSortingEnabled(True)
        tables.fit_columns(self.tree)
        self.summary.setText(summary_text(self.result, len(self.shown)))
        self.show_details()
        self.update_buttons()

    def current(self):
        item = self.tree.currentItem()
        data = item.data(0, ROLE) if item is not None else None
        return data if isinstance(data, dict) else None

    def show_details(self):
        finding = self.current()
        if finding is not None:
            self.detail.setPlainText(finding_text(finding))
        elif self.result is not None:
            self.detail.setPlainText(overview_text(self.result))
        else:
            self.detail.clear()
        self.update_buttons()

    def choose_project(self, then=None):
        """A project folder chosen (the window's Open project folder…); once it is this tab's project, THEN."""
        choose = getattr(self.window(), "choose_project_folder", None)
        if not callable(choose):
            return
        choose()
        if self.project and then is not None:
            then()

    def showEvent(self, event):  # noqa: N802 - in its window by now: Open a project… can be offered
        super().showEvent(event)
        if not self.project and self.result is None:
            self.reset()

    def can_choose(self):
        """Whether a project can be chosen from here (the window's Open project folder…)."""
        return callable(getattr(self.window(), "choose_project_folder", None))

    def update_buttons(self):
        busy = tr("Checking…")
        choose = self.can_choose()
        for button in (self.check_button, self.online_button):
            if not self.project:
                action = self.check if button is self.check_button else self.check_online
                set_enabled(button, False, tr("Open a project first"),
                            fix=(lambda action=action: self.choose_project(action)) if choose else False)
            elif self.running:
                set_enabled(button, False, busy)
            else:
                set_enabled(button, True)
        for button in (self.copy_button, self.export_button):
            set_enabled(button, bool(self.shown), tr("No finding is shown: check the project first")
                        if self.result is None else tr("No finding is shown"))
        set_enabled(self.files_button, bool(self.project), tr("Open a project first"),
                    fix=None if self.project else (lambda: self.choose_project(self.show_in_files)) if choose else False)

    # -- Copy, Export, the File manager --

    def text(self):
        """The text of the findings shown (None: nothing to give)."""
        if self.result is None or not self.shown:
            return None
        return report_text(self.result, self.shown, self.project, self.host)

    def copy(self):
        text = self.text()
        if text is None:
            return None
        from .widgets import copy_to_clipboard, not_copied
        self.status.setText(tr("Copied {count} findings.", count=len(self.shown)) if copy_to_clipboard(text)
                            else not_copied())
        return text

    def export(self):
        text = self.text()
        if text is None:
            return None
        from .state import choose_save
        path = choose_save(self, tr("Export the findings"), "supply-chain.txt", tr("Text (*.txt)"), "export")
        if not path:
            return None
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(text)
        except OSError as exc:
            widgets.warn(self, tr("Not exported"), tr("Cannot write {path}: {error}", path=printable(path),
                                                      error=printable_text(exc)))
            return None
        self.status.setText(tr("{count} findings exported to {path}", count=len(self.shown), path=printable(path)))
        return path

    def show_in_files(self):
        if self.project:
            self.show_files.emit(self.host, self.project)
