"""Settings › Updates, Update everything…: `sandbox-ai update --all` in one dialog.

It reads the plan (`update --all --dry-run --json`: sandbox-ai itself, the MCP servers and toolchains with an update,
the images the starts here use - never all of them -, what runs on an image that changes) and shows it; its Update
button is the one question. The run (`update --all --yes --no-restart --json`) shows each step as the command says it
and Cancel ends it; the end names what failed first, as an error, then what was updated and what was left. The running sessions
that still use an older image are asked about in the same dialog (Restart them / Not now: `sandbox-ai resume NAME
--restart` where each runs). Where `sandbox-ai hosts` has hosts, each has a tick: ticked, it gets its own update and
its own update --all. When sandbox-ai itself was updated, the window offers "Restart the app" (update_ended); nothing
restarts by itself. Every command runs in the background.
"""
from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QDialog, QGroupBox, QHBoxLayout, QPushButton, QVBoxLayout

from .files import printable, printable_text
from .i18n import N_, tr
from .widgets import Task, background, bounded, bounded_rows, plain_label, safe_tooltip, set_enabled

KINDS = {"mcp": N_("MCP server"), "toolchain": N_("toolchain"), "burp": N_("Burp extension")}
# update_all.py's reasons, as it words them (another one is shown as it came)
REASONS = (N_("current"), N_("not built here"), N_("sandbox-ai builds it from other files now"),
           N_("its base image was rebuilt"), N_("its extension changed"), N_("always the newest browser"),
           N_("built again (unchanged layers are reused)"), N_("the newest release (--newest)"),
           N_("the newest releases (--newest)"), N_("its patches or pinned build changed"),
           N_("its extension has errors (sandbox-ai images check)"), N_("no Podman here: no images"),
           N_("its sandbox-ai is updated first; what it runs is looked at after that"))


def plan_lines(plan, indent=""):
    """The plan in words: sandbox-ai, what the catalogs update, the images built and those left, what runs on them."""
    lines = [indent + tr("sandbox-ai: {what}", what=plan["self"]["what"])]
    for item in plan["catalogs"]["items"]:
        lines.append(indent + tr("{kind} {name} ({what})", kind=tr(KINDS.get(item["kind"], item["kind"])),
                                 name=item["name"], what=item["what"]))
    lines += [indent + tr("Not read: {problem}", problem=problem) for problem in plan["catalogs"]["problems"]]
    images = plan["images"]
    for item in images["build"]:
        lines.append(indent + tr("{label}: {why} (used by {names})", label=item["label"], why=tr(item["why"]),
                                 names=", ".join(item["used_by"][:6])))
    if images["note"]:
        lines.append(indent + tr(images["note"]))
    if images["left"]:
        lines.append(indent + tr("Not rebuilt: {list}", list=", ".join(
            f"{item['label']} ({tr(item['why'])})" for item in images["left"])))
    if plan["restart"]["names"]:
        lines.append(indent + tr("Running on an image that changes: {list}",
                                 list=", ".join(plan["restart"]["names"])))
    for host in plan["hosts"]:
        lines.append(indent + (f"{host['name']}: {tr(host['note'])}" if host["note"] else f"{host['name']}:"))
        if host["plan"]:
            lines += plan_lines(host["plan"], indent + "    ")
    return lines


def result_name(result):
    name = tr("image {name}", name=result["name"]) if result["step"] == "images" else result["name"]
    return f"{name} ({result['detail']})" if result["step"] == "self" and result["detail"] else name


def summary_lines(results):
    """(failed, [lines]) of the end in words: what failed (shown first, as an error), then what was updated and what
    was left."""
    failed = [f"{result_name(r)} ({r['detail']})" if r["step"] != "self" else result_name(r)
              for r in results if r["status"] == "failed"]
    updated = [result_name(r) for r in results if r["status"] == "updated"]
    left = [f"{result_name(r)} ({tr(r['detail'])})" if r["step"] != "self" else result_name(r)
            for r in results if r["status"] == "left"]
    return (tr("Failed: {list}", list="; ".join(failed)) if failed else "",
            [tr("Updated: {list}", list="; ".join(updated)) if updated else tr("Nothing needed an update."),
             *([tr("Left: {list}", list="; ".join(left))] if left else [])])


def start_name(entry):
    return f"{entry['host']}: {entry['name']}" if entry.get("host") else entry["name"]


class UpdateAllDialog(QDialog):
    """Update everything…: the plan, one question, the progress, the end, the restart. WINDOW: the main window (its
    update_ended offers "Restart the app" once sandbox-ai itself was updated), or None."""

    def __init__(self, sai, window=None, parent=None):
        super().__init__(parent)
        self.sai, self.main_window = sai, window
        self.plan, self.result, self.pending, self.serial = None, None, [], 0
        self.setWindowTitle(tr("Update everything"))
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)
        self.hosts_box = QGroupBox(tr("Also on these hosts"))
        # (one host a row, a few shown: many hosts scroll - in a row beside each other they made the dialog wider
        # than the screen)
        hosts_list = bounded_rows(name=tr("Also on these hosts"))
        QVBoxLayout(self.hosts_box).addWidget(hosts_list)
        row = hosts_list.rows
        self.host_boxes = []
        try:
            hosts = list(sai.remote_hosts())
        except (OSError, ValueError):
            hosts = []
        for name in hosts:
            box = QCheckBox(printable(name))
            box.host = name
            box.toggled.connect(lambda _=False: self.read_plan())
            self.host_boxes.append(box)
            row.addWidget(box)
        layout.addWidget(self.hosts_box)  # (in its place first: shown before, it is a window of its own for a moment)
        self.hosts_box.setVisible(bool(hosts))
        self.newest = QCheckBox(tr("Newest agent releases"))
        self.newest.setToolTip(safe_tooltip(tr("Claude Code, Codex, OpenCode and team at the newest npm release "
                                               "instead of the one sandbox-ai reviewed (sandbox-ai build --newest)")))
        self.newest.toggled.connect(lambda _=False: self.read_plan())
        layout.addWidget(self.newest)
        self.plan_label = plain_label(tr("Reading what is here…"), selectable=True)
        layout.addWidget(bounded(self.plan_label, lines=12))  # (a long plan scrolls)
        self.task = Task(output=True)
        layout.addWidget(self.task)
        self.failed = plain_label(role="notice-error", selectable=True)  # what failed: first, as an error
        self.failed.hide()
        layout.addWidget(bounded(self.failed, lines=6))
        self.summary = plain_label(selectable=True)
        self.summary.hide()
        layout.addWidget(bounded(self.summary, lines=6))
        self.restart_label = plain_label(selectable=True)
        self.restart_label.hide()
        layout.addWidget(bounded(self.restart_label, lines=6))
        buttons = QHBoxLayout()
        self.restart_button = QPushButton(tr("Restart them"))
        self.restart_button.clicked.connect(lambda _=False: self.restart())
        self.later_button = QPushButton(tr("Not now"))
        self.later_button.clicked.connect(lambda _=False: self.restart_later())
        self.update_button = QPushButton(tr("Update"))
        self.update_button.setProperty("role", "primary")
        self.update_button.clicked.connect(lambda _=False: self.run())
        self.close_button = QPushButton(tr("Close"))
        self.close_button.clicked.connect(lambda _=False: self.close())
        buttons.addStretch()
        for button in (self.restart_button, self.later_button, self.update_button, self.close_button):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.restart_button.hide()
        self.later_button.hide()
        self.update_button.setDefault(True)  # (Enter: the dialog's one step - then Restart them, then Close)
        self.read_plan()

    def chosen_hosts(self):
        return [box.host for box in self.host_boxes if box.isChecked()]

    def choices(self):
        return [self.newest, *self.host_boxes]

    # -- the plan --

    def read_plan(self):
        self.serial += 1
        serial, hosts, newest = self.serial, self.chosen_hosts(), self.newest.isChecked()
        self.plan = None
        set_enabled(self.update_button, False, tr("The plan is being read."))
        self.plan_label.setText(tr("Reading what is here…"))
        background(lambda: self.sai.update_all_plan(hosts, newest), owner=self, timeout=1300,
                   what="update --all --dry-run --json",
                   done=lambda result, error: self.plan_read(serial, result, error))

    def plan_read(self, serial, result, error):
        if serial != self.serial or self.result is not None:
            return  # (the choice changed meanwhile: only the answer to the last one counts)
        if error is not None:
            self.plan_label.setText(printable_text(str(error))[-1500:])
            set_enabled(self.update_button, False, tr("The plan could not be read."))
            return
        self.plan = result
        self.plan_label.setText("\n".join(printable_text(line) for line in plan_lines(result)))
        set_enabled(self.update_button, not self.task.running, tr("An update is running."))
        self.fit()

    def fit(self):
        """The dialog as high as what it shows now needs (it was sized before the plan, the end or the question
        came; it never shrinks under the human's hands)."""
        self.layout().activate()
        need = self.sizeHint().height()
        if need > self.height():
            self.resize(self.width(), need)

    # -- the run --

    def run(self):
        if self.plan is None or self.task.running:
            return
        hosts, newest = self.chosen_hosts(), self.newest.isChecked()
        self.serial += 1  # (no plan read still under way changes what is shown now)
        self.task.call_watched(self.sai, lambda: self.sai.update_all_run(hosts, newest), self.ran,
                               tr("Updating everything…"), source=[self.update_button, self.close_button,
                                                                   *self.choices()], errors_only=True)

    def ran(self, result, error):
        if error is not None or not isinstance(result, tuple):
            if self.task.cancelled:
                self.summary.setText(tr("Cancelled."))
                self.summary.show()
            else:
                self.failed.setText(tr("Failed: {list}", list=printable_text(str(error))[-1500:]))
                self.failed.show()
            self.fit()
            return
        data, _status = result
        self.result = data
        for widget in (self.update_button, *self.choices()):
            widget.setEnabled(False)
        failed, lines = summary_lines(data["results"])
        self.failed.setText(printable_text(failed))
        self.failed.setVisible(bool(failed))
        self.summary.setText("\n".join(printable_text(line) for line in lines))
        self.summary.show()
        own = [r for r in data["results"] if r["step"] == "self" and r["status"] == "updated"]
        if own and self.main_window is not None and hasattr(self.main_window, "update_ended"):
            version = self.plan["self"]["available"] if self.plan else ""
            self.main_window.update_ended(version or data["plan"]["self"]["installed"], 0)
        self.pending = list(data["restart"]["pending"])
        if self.pending:
            self.restart_label.setText(tr("These still run an older image: {list}. Restart them now?",
                                          list=", ".join(printable(start_name(e)) for e in self.pending)))
            self.restart_label.show()
            self.restart_button.show()
            self.later_button.show()
        (self.restart_button if self.pending else self.close_button).setDefault(True)
        self.fit()

    # -- the restart --

    def restart_later(self):
        self.restart_button.hide()
        self.later_button.hide()
        self.close_button.setDefault(True)
        self.restart_label.setText(tr("Left on their older image: {list}",
                                      list=", ".join(printable(start_name(e)) for e in self.pending)))

    def restart(self):
        pending, self.pending = self.pending, []
        self.restart_button.hide()
        self.later_button.hide()
        self.close_button.setDefault(True)
        from . import update_restart
        update_restart.restart(self, self.sai, pending, self.restart_label, name_of=start_name,
                               source=[self.close_button])
