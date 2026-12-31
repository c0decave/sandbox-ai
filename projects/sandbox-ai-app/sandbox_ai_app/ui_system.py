"""The System page, the privacy dialogs and the Spotlight of the Help's Show me."""
from __future__ import annotations

import sys

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QSpinBox, QVBoxLayout, QWidget,
)
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal

from .board_view import HostCombo
from .i18n import N_, tr
from . import applog, backend, i18n, labels, theme, widgets
from .widgets import explanation, flow, outcome, plain_label, safe_tooltip, show_text, table
from .files import printable, printable_text

from .ui_common import LOCAL
from .ui_options import ListField, PathField
from .ui_sessions_data import DEMO_PORT
from .ui_hooks import background, fill, short_notice, warn


class PrivacyDialog(QDialog):
    """Privacy check…: what the next push of repositories would publish that should stay private (sandbox-ai
    privacy-check), on this machine or a host: the repositories (that host's paths), your own rules directory, the
    project's rule file, and whether every file counts (--all), not only the changed ones."""

    def __init__(self, parent, sai):
        super().__init__(parent)
        self.setWindowTitle(tr("Privacy check"))
        form = QFormLayout(self)
        self.host_choice = HostCombo(sai)
        self.host_choice.chosen.connect(lambda host: self.host_changed())
        form.addRow(tr("Host"), self.host_choice)
        self.paths = ListField(path=True)
        self.paths.setToolTip(tr("Git repositories, one per line (absolute paths on the host chosen)"))
        form.addRow(tr("Repositories"), self.paths)
        self.rules = PathField()
        self.rules.setToolTip(tr("Your own rules (default: the project's --privacy-rules, else "
                                 "~/.config/sandbox-ai/privacy if it exists)"))
        form.addRow(tr("Rules folder"), self.rules)
        self.project = QLineEdit()
        self.project.setPlaceholderText(tr("the repository folder's name"))
        self.project.setToolTip(tr("The name of the project rule file (--project)"))
        form.addRow(tr("Project rules"), self.project)
        self.every = QCheckBox(labels.shown(tr("Every tracked and untracked file, also unchanged ones (--all)")))
        form.addRow(self.every)
        self.note = explanation()
        form.addRow(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.host_changed()

    def host_changed(self):
        host = self.host_choice.current()
        for field in (self.paths, self.rules):
            field.set_host(host)
        self.note.setText(tr("Paths on {host}: chosen from {host}'s folders (over SSH).", host=printable(host))
                          if host != LOCAL else "")

    def values(self):
        """(host, repositories, rules directory, project, every file)."""
        return (self.host_choice.current(), self.paths.value(), self.rules.value().strip(), self.project.text().strip(),
                self.every.isChecked())


PRIVACY_COLUMNS = (N_("Repository"), N_("Where"), N_("File"), N_("Rule"), N_("Severity"), N_("Reason"), N_("Line"))


def privacy_rows(results):
    """[[repository, where, file, rule, severity, reason, line]] of privacy-check --json: every finding, and a row
    for a repository without any."""
    rows = []
    for result in results:
        repository = printable(str(result.get("repository") or ""))
        findings = [f for f in result.get("findings") or [] if isinstance(f, dict)]
        if not findings:
            rows.append([repository, "", "", "", "", tr("nothing found ({count} files checked)",
                                                         count=result.get("scanned", 0)), ""])
        for finding in findings:
            rows.append([repository, *(printable(str(finding.get(key) if finding.get(key) is not None else ""))[:400]
                                       for key in ("where", "path", "id", "severity", "reason", "line"))])
    return rows


class PrivacyResults(QDialog):
    """The findings of a privacy check as a table (not modal); the repositories' notes and what was refused below."""

    def __init__(self, parent, title, results, problems):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(980, 520)
        layout = QVBoxLayout(self)
        rows = privacy_rows(results)
        self.table = table([tr(column) for column in PRIVACY_COLUMNS], stretch=5, compact=(3, 4, 6))
        widgets.tables.keep(self.table, "dialog-privacy")
        fill(self.table, rows, ["bad" if row[4] == "block" else "warn" if row[4] else "ok" for row in rows])
        layout.addWidget(self.table, 1)
        notes = [printable(str(note)) for result in results for note in result.get("notes") or []][:20] + \
            [printable(line) for line in problems]
        self.notes = plain_label("\n".join(notes), role="secondary")
        layout.addWidget(widgets.bounded(self.notes, lines=widgets.BOUNDED_LINES))  # (a long list of lines scrolls)
        self.notes.setVisible(bool(notes))  # (in the dialog first: else a window of its own for a moment)
        close = QDialogButtonBox()
        close.addButton(tr("Close"), QDialogButtonBox.ButtonRole.RejectRole)
        close.rejected.connect(self.reject)
        layout.addWidget(close)


class SystemPage(QWidget):
    theme_changed = Signal(str)

    def __init__(self, sai, terminal):
        super().__init__()
        self.sai, self.terminal = sai, terminal
        layout = QVBoxLayout(self)
        about = QGroupBox(tr("sandbox-ai"))
        about_layout = QHBoxLayout(about)
        self.version = plain_label(tr("Version {version}, from {path}", version=sai.version(), path=sai.directory))
        self.update_text = plain_label(tr("Update check not run yet."))
        self.update_button = QPushButton(tr("Check for updates"))
        self.details_button = QPushButton(tr("Details…"))
        self.details_button.setToolTip(tr("Show where this sandbox-ai is installed, the keys its updates must be "
                                          "signed by and whether the policy demands it (sandbox-ai version --verbose)"))
        self.details_button.clicked.connect(lambda _=False: self.version_details())
        about_layout.addWidget(self.version, 1)
        about_layout.addWidget(self.update_text, 1)
        about_layout.addWidget(self.details_button)
        about_layout.addWidget(self.update_button)
        layout.addWidget(about)
        # The administrator's policy, in one line; the Settings dialog shows it in full.
        policy_box = QGroupBox(tr("Administrator policy"))
        policy_layout = QHBoxLayout(policy_box)
        self.policy_text = plain_label()
        self.policy_button = QPushButton(tr("Show…"))
        self.settings_button = QPushButton(tr("All settings…"))
        policy_layout.addWidget(self.policy_text, 1)
        policy_layout.addWidget(self.policy_button)
        policy_layout.addWidget(self.settings_button)
        layout.addWidget(policy_box)
        self.show_policy_state()
        doctor = QGroupBox(tr("Host check (sandbox-ai doctor)"))
        doctor_layout = QVBoxLayout(doctor)
        row = QHBoxLayout()
        self.backend = QComboBox()
        self.backend.addItems(["podman", "bwrap", "both"])
        self.backend.setAccessibleName(tr("Backend"))
        run = QPushButton(tr("Check"))
        run.clicked.connect(self.check)
        self.check_button = run
        row.addWidget(QLabel(tr("Backend")))
        row.addWidget(self.backend)
        row.addWidget(run)
        row.addStretch()
        doctor_layout.addLayout(row)
        from .doctor_view import DoctorView
        self.checks = DoctorView()  # by area, status icons in the theme's colours, Fix does what fixes a check
        self.checks.recheck = self.check
        doctor_layout.addWidget(self.checks)
        layout.addWidget(doctor, 1)
        tools = QGroupBox(tr("Images, updates, privacy"))
        tools_layout = QHBoxLayout(tools)
        build = QPushButton(tr("Build images"))
        build.clicked.connect(lambda _=False: self.tool(("build", "all")))
        update = self.update_sai_button = QPushButton(tr("Update sandbox-ai"))
        update.setToolTip(tr("Update to the newest signed release, or the version given, in a terminal (sandbox-ai "
                             "update)"))
        update.clicked.connect(lambda _=False: self.update_sandbox_ai())
        self.update_version = QLineEdit()
        self.update_version.setPlaceholderText(tr("X.Y.Z (empty: the newest)"))
        self.update_version.setToolTip(tr("Update to this version (sandbox-ai update --version), e.g. to go back"))
        self.update_version.setAccessibleName(tr("Version to update to"))
        widgets.fit_placeholder(self.update_version, 150)
        privacy = QPushButton(tr("Privacy check of a repository…"))
        privacy.clicked.connect(self.privacy)
        self.privacy_button = privacy
        # A row that wraps when the window is narrow (a page never needs more room than the window has).
        tools_layout.addWidget(flow(build, update, self.update_version, privacy), 1)
        layout.addWidget(tools)
        # The emulated serial device the hardware-analysis preset practises on (sandbox-ai demo-device), on a host too.
        demo = QGroupBox(tr("Emulated device (sandbox-ai demo-device)"))
        demo_layout = QHBoxLayout(demo)
        self.demo_host = HostCombo(sai)
        self.demo_port = QSpinBox()
        self.demo_port.setRange(1024, 65535)
        self.demo_port.setValue(DEMO_PORT)
        self.demo_port.setAccessibleName(tr("Port"))
        self.demo_buttons = {}
        for action, text, tip in (("start", tr("Start"), tr("Start the emulated serial device (on the port given)")),
                                  ("status", tr("Status"), tr("Whether it runs, and where")),
                                  ("stop", tr("Stop"), tr("Stop the emulated device"))):
            button = QPushButton(text)
            button.setToolTip(safe_tooltip(tip))
            button.setAccessibleName(tr("Emulated device: {action}", action=text))
            button.clicked.connect(lambda _=False, a=action: self.demo_device(a))
            self.demo_buttons[action] = button
        self.demo_text = plain_label(role="secondary")
        demo_layout.addWidget(self.demo_host)
        demo_layout.addWidget(QLabel(tr("Port")))
        demo_layout.addWidget(self.demo_port)
        for button in self.demo_buttons.values():
            demo_layout.addWidget(button)
        demo_layout.addWidget(self.demo_text, 1)
        layout.addWidget(demo)
        settings = QGroupBox(tr("Settings of the app"))
        form = QFormLayout(settings)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)  # a long label above its field
        current = sai.settings()
        self.theme = QComboBox()
        for key, text in theme.choices():
            self.theme.addItem(tr(text), key)
        self.theme.setCurrentIndex(max(0, self.theme.findData(current.get("theme", "system"))))
        self.theme.currentIndexChanged.connect(self.choose_theme)
        self.language = QComboBox()
        for key, text in (("system", tr("as the system")), *((code, i18n.NAMES[code]) for code in i18n.LANGUAGES)):
            self.language.addItem(text, key)
        self.language.setCurrentIndex(max(0, self.language.findData(current.get("language", "system"))))
        self.language.currentIndexChanged.connect(self.choose_language)
        self.terminal_mode = QComboBox()
        for key, text in (("app", tr("in a tab of the app (when available)")), ("window", tr("in a terminal window"))):
            self.terminal_mode.addItem(text, key)
        self.terminal_mode.setCurrentIndex(max(0, self.terminal_mode.findData(current.get("terminal", "app"))))
        self.terminal_mode.currentIndexChanged.connect(
            lambda: self.sai.save_setting("terminal", self.terminal_mode.currentData()))
        form.addRow(tr("Theme"), self.theme)
        form.addRow(tr("Language"), self.language)
        form.addRow(tr("Commands such as builds and logins run"), self.terminal_mode)
        from .settings import WrapCheckBox  # (wraps at the room it has: a long translation is never cut)
        self.tray_box = WrapCheckBox(tr("Keep answering in the tray when the window is closed"))
        self.tray_box.setChecked(bool(current.get("tray", True)))
        self.tray_box.toggled.connect(lambda on: self.sai.save_setting("tray", bool(on)))
        form.addRow(tr("Window"), self.tray_box)
        self.autostart_box = WrapCheckBox(tr("Start at login, in the tray"))
        self.autostart_box.setToolTip(  # macOS: a LaunchAgent (backend.autostart_file)
            tr("Writes ~/Library/LaunchAgents/org.sandbox-ai.app.plist (a login item); unticked, it is removed")
            if sys.platform == "darwin" else
            tr("Writes ~/.config/autostart/sandbox-ai-app.desktop; unticked, it is removed"))
        self.autostart_box.setChecked(backend.autostart_enabled())
        self.autostart_box.toggled.connect(self.choose_autostart)
        form.addRow(tr("Login"), self.autostart_box)
        layout.addWidget(settings)

    def choose_autostart(self, on):
        """Written or removed only here, when the human ticks the box. Before it is written, the folders sandboxes
        can write are read in the background (sandbox-ai's registry may ask Podman)."""
        if not on:
            return self.write_autostart(False, ())
        background(self.sai.sandbox_folders, owner=self, source=self.autostart_box, timeout=60,
                   done=lambda folders, error: self.write_autostart(True, folders, error))

    def write_autostart(self, on, forbidden, error=None):
        try:
            if error is not None:
                raise OSError(tr("Which folders sandboxes can write is not known ({error}): nothing is written.",
                                 error=printable_text(error)))
            backend.set_autostart(bool(on), forbidden=forbidden, also=[str(self.sai.directory)])
        except backend.InsideSandbox as exc:
            warn(self, tr("Start at login"), tr("Not written: the app runs from {path}, inside {folder}, which a "
                                                "sandbox can write (it could change what starts at your next "
                                                "login). Install the app outside sandbox folders.",
                                                path=printable(exc.path), folder=printable(exc.root)))
            on = None
        except (OSError, ValueError) as exc:
            warn(self, tr("Start at login"), printable_text(exc))
            on = None
        if on is None:
            self.autostart_box.blockSignals(True)
            self.autostart_box.setChecked(backend.autostart_enabled())
            self.autostart_box.blockSignals(False)

    def show_policy_state(self):
        try:
            policy, problem, text, _ = self.sai.policy()
        except Exception as exc:  # noqa: BLE001
            policy, problem, text = {}, str(exc), ""
        if problem:
            self.policy_text.setText(tr("The administrator's policy stops every start: {problem}",
                                        problem=printable_text(problem)))
            self.policy_text.setProperty("role", "notice-error")
        elif text is None:
            self.policy_text.setText(tr("No administrator policy on this machine."))
        else:
            self.policy_text.setText(tr("Forbidden: {list}; widest answer: {scope}.",
                                        list=printable(", ".join(policy.get("forbid", []))) or tr("nothing"),
                                        scope=printable(policy.get("max_approval_scope", "always"))))

    def choose_theme(self):
        mode = self.theme.currentData()
        self.sai.save_setting("theme", mode)
        applog.debug("theme", mode=mode)
        # After the combo box's own event: apply() may replace the style that event is still using.
        theme.apply_soon(mode, after=self.theme_changed.emit)

    def choose_language(self):
        self.sai.save_setting("language", self.language.currentData())
        short_notice(self, tr("Language"), tr("The language changes when the app is started again."))

    def check(self):
        background(self.sai.doctor, self.backend.currentText(), owner=self, work=True, source=self.check_button,
                   timeout=300, done=self.checked)

    def checked(self, results, error):
        if error is not None:
            warn(self, tr("Host check (sandbox-ai doctor)"), printable_text(error))
            return
        try:
            module = self.sai.module("doctor")
            groups, fixes = getattr(module, "group_of", None), getattr(module, "fix_of", None)
        except Exception as _exc:  # noqa: BLE001 - the view's own table of areas
            applog.swallowed("ui", "SystemPage.checked: the view's own table of areas", _exc)
            groups = fixes = None
        self.checks.set_results(results, groups, fixes=fixes)

    def tool(self, args):
        self.terminal(self.sai.command(*args), "sandbox-ai " + " ".join(args))

    def showEvent(self, event):  # noqa: N802
        self.demo_host.reload()  # a host added on the Hosts page meanwhile
        super().showEvent(event)

    def version_details(self):
        """sandbox-ai version --verbose: where it is installed, its release keys, the policy on signed updates."""
        background(self.sai.version_details, LOCAL, owner=self, source=self.details_button, timeout=90,
                   done=lambda result, error: show_text(self, tr("sandbox-ai version"),
                                                        printable_text("\n".join(outcome(result, error)[1:]).strip()),
                                                        modal=False))

    def update_sandbox_ai(self):
        """sandbox-ai update [--version X.Y.Z] in a terminal (its signed release; install.sh's installation)."""
        try:
            args = backend.update_args(self.update_version.text().strip() or None)
        except ValueError:
            warn(self, tr("Update sandbox-ai"), tr("A version is X.Y.Z, e.g. 0.1.76."))
            return
        self.tool(tuple(args))

    def demo_device(self, action):
        """sandbox-ai demo-device start|status|stop on the host chosen, in the background."""
        host, port = self.demo_host.current(), self.demo_port.value()
        background(self.sai.demo_device, host, action, port if action == "start" and port != DEMO_PORT else None,
                   owner=self, work=True, source=list(self.demo_buttons.values()), timeout=90,
                   done=lambda result, error: self.demo_done(host, result, error))

    def demo_done(self, host, result, error):
        status, out, err = outcome(result, error)
        said = printable_text((out + err).strip())[-300:]
        self.demo_text.setText(tr("{host}: {said}", host=printable(host), said=said) if host != LOCAL else said)

    def privacy(self):
        """Privacy check…: the repositories, rules and options asked for, checked on the host chosen (sandbox-ai
        privacy-check --json, in the background), the findings shown as a table."""
        dialog = PrivacyDialog(self, self.sai)
        if widgets.exec_dropped(dialog) != QDialog.DialogCode.Accepted:
            return
        host, paths, rules, project, every = dialog.values()
        try:
            backend.privacy_check_args(paths, rules or None, project or None, every)
        except ValueError as exc:
            warn(self, tr("Privacy check"), printable_text(exc))
            return
        title = tr("Privacy check: {path}", path=printable(", ".join(paths))[:200]) if host == LOCAL else \
            tr("Privacy check on {host}: {path}", host=printable(host), path=printable(", ".join(paths))[:200])
        background(self.sai.privacy_check, host, paths, rules or None, project or None, every, owner=self, work=True,
                   timeout=660, source=self.privacy_button,
                   done=lambda result, error: self.privacy_checked(title, result, error))

    def privacy_checked(self, title, result, error):
        from . import widgets
        if error is not None:
            show_text(self, title, printable_text(str(error)), modal=False)
            return
        results, problems = result
        self.privacy_dialog = PrivacyResults(self, title, results, problems)
        if widgets.AUTO_ANSWER is not None:  # tests: what would be shown is collected
            widgets.SHOWN.append((title, "\n".join("  ".join(row) for row in privacy_rows(results)), None))
            return
        widgets.show_modeless(self.privacy_dialog)


def guide_module():
    from . import guide
    return guide


class Spotlight(QWidget):
    """A frame drawn around the control a tour explains; it lets every click through and follows the control
    when the window changes size."""

    def __init__(self, window):
        super().__init__(window)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.target = None
        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.place)
        self.hide()

    def follow(self, widget):
        self.target = widget
        if widget is None:
            self.timer.stop()
            self.hide()
            return
        self.place()
        self.timer.start()

    def place(self):
        widget = self.target
        try:
            visible = widget is not None and widget.isVisible()
        except RuntimeError:  # deleted with its page
            visible = False
        if not visible:
            self.hide()
            return
        corner = widget.mapTo(self.parentWidget(), QPoint(0, 0))
        frame = QRect(corner, widget.size()).adjusted(-4, -4, 4, 4)
        if self.geometry() != frame:
            self.setGeometry(frame)
        siblings = self.parentWidget().children()
        if not self.isVisible() or siblings[-1] is not self:  # (raised again only when something came above it: a
            self.raise_()  # raise asks the window to paint the frame's place, every 250 ms)
        if not self.isVisible():
            self.show()

    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(theme.colors().get("accent", "#e8590c")), 3)
        painter.setPen(pen)
        painter.drawRoundedRect(self.rect().adjusted(2, 2, -2, -2), 6, 6)


def risk_text(risk):
    return tr("Careful: {path} lies in {folder}, which a sandbox can write or could write in an earlier run: an "
              "agent may have changed this code. Install the app and sandbox-ai outside every sandbox folder.",
              path=printable(risk.path), folder=printable(risk.root))
