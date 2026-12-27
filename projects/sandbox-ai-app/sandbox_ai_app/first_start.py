"""The app without a usable sandbox-ai, fixed at its start (dead-end audit r2 A1, S3; the user: "Wir wollen immer
direkt aus der App eine Lösung haben!").

Before, a box "sandbox-ai not found" with OK and the app ended: with a wrong or vanished "sandbox-ai folder" in the
Settings there was no way back in but editing the settings file by hand, and without sandbox-ai only "install it
(install.sh, pip or pipx)". Now one question, right there: use the installed sandbox-ai instead (the setting is taken
back), choose its folder, use the checkout the app itself lies in, or install sandbox-ai - the project's own installer
(install.sh of the newest release, which checks the release's signature), its output shown while it runs - and the
start goes on. Quit ends it.

recover(exc, override)   the SandboxAI to go on with, or None (Quit)
"""
from __future__ import annotations

import os
from pathlib import Path

from . import applog, backend
from .files import printable, printable_text
from .i18n import tr

INSTALLER = "https://github.com/c0decave/sandbox-ai/releases/latest/download/install.sh"
# The installer as the README says it (curl ... | bash), the script kept in a file until it ran: HTTPS only.
INSTALL = ["bash", "-c", 'set -euo pipefail; f=$(mktemp); trap \'rm -f "$f"\' EXIT; '
                         'curl -fsSL --proto "=https" --max-filesize 8000000 -o "$f" "$1"; bash "$f"', "install",
           INSTALLER]
INSTALL_WAIT = 1800  # s
ROUNDS = 12  # questions before the start gives up (each answer is tried once)
BIN_DIRS = ("~/.local/bin", "~/.bin")  # where install.sh links the command for a user


def holds(folder):
    """Whether FOLDER holds sandbox-ai's modules (there or in its sandbox/ folder), as backend.locate looks."""
    try:
        home = Path(folder).expanduser()
        return any((place / "agent_sandbox.py").is_file() and (place / "main.py").is_file()
                   for place in (home / "sandbox", home))
    except (OSError, ValueError):
        return False


def nearby(package=None):
    """The checkout the app itself lies in (projects/sandbox-ai-app/sandbox_ai_app in it), or None."""
    try:
        tree = Path(backend.PACKAGE_DIR if package is None else package).resolve().parents[2]
    except (OSError, IndexError):
        return None
    return str(tree) if holds(tree) and (tree / "sandbox").is_dir() else None


def keep_folder(folder):
    """FOLDER ("": none) as the Settings' sandbox-ai folder, and for this start. False: the settings were not
    written (it holds for this start all the same)."""
    if folder:
        os.environ["SANDBOX_AI_HOME"] = folder
    else:
        os.environ.pop("SANDBOX_AI_HOME", None)
    try:
        data = backend.json_for_change(backend.settings_file())
        data["sandbox_ai_home"] = folder
        backend.write_private_json(backend.settings_file(), data)
    except (OSError, ValueError) as exc:
        applog.log("WARNING", "first_start", f"the sandbox-ai folder was not kept in the settings: "
                                             f"{applog.error_text(exc)}")
        return False
    applog.log("INFO", "first_start", f"the settings' sandbox-ai folder is {folder!r} now")
    return True


def pick_folder():
    from PySide6.QtWidgets import QFileDialog
    return QFileDialog.getExistingDirectory(None, tr("The folder of sandbox-ai"), str(Path.home())) or ""


def install():
    """The installer run with its output shown (InstallDialog). (True, "") when it ended well, else (False, why)."""
    dialog = InstallDialog(INSTALL)
    dialog.exec()
    outcome = dialog.outcome
    dialog.deleteLater()  # (made for this one use: freed, not kept until the app ends)
    return outcome


def on_path():
    """The folders install.sh links the command into, on this process's PATH (a shell started later has them from
    its rc file; this app was started before)."""
    have = os.environ.get("PATH", "").split(os.pathsep)
    more = [found for found in (os.path.expanduser(folder) for folder in BIN_DIRS)
            if found not in have and os.path.isdir(found)]
    if more:
        os.environ["PATH"] = os.pathsep.join([*have, *more])


def said(exc, override, environment):
    """What is wrong, in a line (the error first)."""
    if isinstance(exc, backend.UnsafeInstallation):
        return printable_text(str(exc))
    if override:
        return tr("The sandbox-ai folder of the Settings holds no sandbox-ai: {path}", path=printable(override))
    if environment:
        return tr("SANDBOX_AI_HOME holds no sandbox-ai: {path}", path=printable(environment))
    return tr("sandbox-ai is not installed.")


def installed():
    """Whether a sandbox-ai command is installed for this user (on PATH, or where install.sh links it)."""
    import shutil
    return bool(shutil.which("sandbox-ai", path=os.pathsep.join(
        [os.environ.get("PATH", ""), *(os.path.expanduser(folder) for folder in BIN_DIRS)])))


def gave_up(title, text):
    """ROUNDS questions and no sandbox-ai that loads: asked whether to go on (it ended without a word - audit r6
    F13). True: once more."""
    from .widgets import choose
    return choose(None, title, text, [("again", tr("Try again"))], cancel=tr("Quit")) == "again"


def recover(exc, override=None, choose=None, pick=pick_folder, installer=install, load=None, tell=gave_up):
    """The SandboxAI to start with after EXC (backend.Unavailable; OVERRIDE: the Settings' folder this start used) -
    asked until one loads - or None: Quit (after ROUNDS questions TELL asks whether to go on). CHOOSE, PICK, INSTALLER,
    LOAD: the question, the folder dialog, the installer and backend.SandboxAI (tests give their own)."""
    if choose is None:
        from .widgets import choose
    load = load or backend.SandboxAI
    note = ""
    while True:
        for _round in range(ROUNDS):
            environment = "" if override else os.environ.get("SANDBOX_AI_HOME", "")
            unsafe = isinstance(exc, backend.UnsafeInstallation)
            near = None if unsafe else nearby()
            choices = []
            if override or environment:
                choices.append(("installed", tr("Use the installed sandbox-ai")))
            if near and near not in (override, environment):
                choices.append(("near", tr("Use {path}", path=printable(near))))
            if not unsafe and (not (override or environment) or not installed()):
                # (also with a folder set that holds none while none is installed: it came back one box later - r6 F13)
                choices.append(("install", tr("Install sandbox-ai")))
            choices.append(("choose", tr("Choose folder…")))
            text = "\n\n".join(part for part in (note, said(exc, override, environment), "" if override or environment
                                                 else tr("Install gets the newest signed release ({url}).",
                                                         url=INSTALLER)) if part)
            title = tr("sandbox-ai in a sandbox folder") if unsafe else tr("sandbox-ai not found")
            answer = choose(None, title, text, choices, cancel=tr("Quit"))
            applog.log("INFO", "first_start", f"{title}: {applog.redact(text)[:400]} -> {answer or 'quit'}")
            note = ""
            if answer is None:
                return None
            if answer == "installed":
                keep_folder("") if override else os.environ.pop("SANDBOX_AI_HOME", None)
                override = None
            elif answer in ("near", "choose"):
                folder = near if answer == "near" else pick()
                if not folder:
                    continue
                if not holds(folder):
                    note = tr("{path} holds no sandbox-ai.", path=printable(folder))
                    continue
                keep_folder(folder)
                override = folder
            elif answer == "install":
                done, why = installer()
                if not done:
                    note = tr("Not installed: {error}", error=printable_text(why)[-600:])
                    continue
                on_path()
                if override or environment:  # (the folder that holds none is taken back: the installed one is used)
                    keep_folder("") if override else os.environ.pop("SANDBOX_AI_HOME", None)
                    override = None
            try:
                return load()
            except backend.Unavailable as again:
                exc = again
        environment = "" if override else os.environ.get("SANDBOX_AI_HOME", "")
        applog.log("ERROR", "first_start", f"no sandbox-ai after {ROUNDS} questions: {applog.error_text(exc)}")
        if not tell(tr("sandbox-ai not found"), said(exc, override, environment)):
            return None


class InstallDialog:
    """The installer's run: its output as it comes, Cancel ends it; closed by itself when it ended well."""

    def __init__(self, argv):
        from PySide6.QtCore import QProcess, QTimer
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QPlainTextEdit, QVBoxLayout
        from .widgets import plain_label
        self.outcome = (False, tr("cancelled"))
        self.dialog = QDialog()
        self.dialog.setWindowTitle(tr("Install sandbox-ai"))
        layout = QVBoxLayout(self.dialog)
        self.status = plain_label(tr("Installing sandbox-ai…"))
        layout.addWidget(self.status)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setAccessibleName(tr("The installer's output"))
        layout.addWidget(self.output, 1)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.buttons.rejected.connect(self.dialog.reject)
        layout.addWidget(self.buttons)
        self.dialog.resize(640, 360)
        self.process = QProcess(self.dialog)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.setStandardInputFile(QProcess.nullDevice())
        self.process.readyReadStandardOutput.connect(self.read)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.failed)
        self.dialog.finished.connect(lambda *_: self.stop())
        self.timer = QTimer(self.dialog)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.dialog.reject)
        self.timer.start(INSTALL_WAIT * 1000)
        applog.log("INFO", "first_start", f"the installer runs: {applog.argv_text(argv, 600)}")
        self.process.start(argv[0], argv[1:])

    def exec(self):
        return self.dialog.exec()

    def text(self):
        return self.output.toPlainText()

    def read(self):
        chunk = bytes(self.process.readAllStandardOutput()).decode("utf-8", "replace")
        if chunk:
            self.output.moveCursor(self.output.textCursor().MoveOperation.End)
            self.output.insertPlainText(printable_text(chunk.replace("\r\n", "\n").replace("\r", "\n")))

    def failed(self, _error):
        from PySide6.QtCore import QProcess
        if self.process.state() == QProcess.ProcessState.NotRunning and self.outcome[0] is False:
            self.outcome = (False, self.process.errorString())
            self.status.setText(tr("Not installed: {error}", error=printable(self.process.errorString())))

    def finished(self, status, _how):
        self.read()
        applog.log("INFO" if status == 0 else "ERROR", "first_start", f"the installer ended with {status}\n"
                   + applog.redact(self.text()[-3000:]))
        if status == 0:
            self.outcome = (True, "")
            self.dialog.accept()
            return
        last = [line for line in self.text().splitlines() if line.strip()][-3:]
        self.outcome = (False, "\n".join(last) or tr("exit status {status}", status=status))
        self.status.setText(tr("Not installed: {error}", error=tr("exit status {status}", status=status)))

    def stop(self):
        from PySide6.QtCore import QProcess, QTimer
        self.timer.stop()
        if self.process.state() != QProcess.ProcessState.NotRunning:
            # (never a wait on the GUI thread: asked to end, killed a moment later - and with the dialog at the latest)
            process = self.process
            process.terminate()
            # (a timer of the process's own, gone with it: QTimer.singleShot(ms, context, callable) keeps its callable
            # for good when the context goes first - PySide6 6.12, tests/test_single_shot_guard.py)
            kill = QTimer(process)
            kill.setSingleShot(True)
            kill.timeout.connect(process.kill)
            kill.start(3000)
