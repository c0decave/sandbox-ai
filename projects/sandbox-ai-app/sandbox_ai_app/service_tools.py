"""A service of a running start, from the Sessions page (its part row's right click) and the Board's live service
part: its logs in a window of their own (Follow), Restart service, and the files it wrote - the pcap service's
captures: listed, their folder opened (the Files page; a host's over SFTP), Save as…, Open in Wireshark when it is
installed here. A start on another host: everything through sandbox-ai there (`sandbox-ai logs START --service NAME
--json`, `service restart|files|get --json`), a file fetched piece by piece (`service get --json --offset`, base64)
before it is saved or opened here. A sandbox-ai there without these commands: the message offers its update
(backend.HostTooOld)."""
from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import sys
import tempfile

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QPlainTextEdit, QPushButton, QVBoxLayout

from . import applog, backend, l10n, widgets
from .files import error_words, printable, printable_text
from .i18n import tr
from .name_fields import alive
from .widgets import MONO, background, plain_label, set_enabled

LOCAL = "local"
SERVICE_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,23}")
FILE_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,23}-\d{8}-\d{6}/[A-Za-z0-9][A-Za-z0-9._-]{0,200}")
LOG_LINES = 500  # the newest lines a look at a service's logs shows
FOLLOW_MS = {True: 3000, False: 6000}  # how often Follow looks: this machine, a host (over SSH)
NEW_KEYS = ("cap", "files", "filter", "cmd", "entrypoint")  # the --service keys of sandbox-ai 0.2.89
WINDOWS = {}  # (host, start, service, kind): its open window


def start_of(instance):
    """(host, the start as sandbox-ai there names it) of INSTANCE: a session of this machine by its key."""
    host = getattr(instance, "host", LOCAL) or LOCAL
    session = getattr(instance, "session", None)
    return host, session if host == LOCAL and session else instance.name


def cap_meanings(sai, caps):
    """What the capabilities CAPS allow, one clause each (sandbox-ai's services.cap_meaning), as one warning line;
    "" for none (or a sandbox-ai here that cannot say it)."""
    caps = [str(cap).strip().upper() for cap in caps or [] if str(cap).strip()]
    if not caps:
        return ""
    module = None
    try:
        module = sai.module("services") if sai is not None else None
    except Exception as exc:  # noqa: BLE001 - an older or unreadable installation: the names alone
        applog.swallowed("services", "cap_meanings: services.py not readable", exc)
    said = []
    for cap in caps:
        meaning = ""
        if module is not None and hasattr(module, "cap_meaning"):
            try:
                meaning = str(module.cap_meaning(cap) or "")
            except (KeyError, ValueError):
                meaning = ""
        said.append(f"{printable(cap)}: {printable(meaning)}" if meaning else printable(cap))
    return tr("Capabilities for this service alone (the agent gets none): {list}", list="; ".join(said))


def spec_caps(spec):
    """The capabilities a --service value SPEC names (cap=A+B), upper-cased."""
    _name, _, keys = str(spec or "").partition(":")
    found = []
    for item in keys.split(","):
        key, _, value = item.partition("=")
        if key.strip() == "cap":
            found += [part.strip().upper() for part in value.split("+") if part.strip()]
    return list(dict.fromkeys(found))


def too_old_refusal(host, error, spec):
    """ERROR (a refusal of `service add` on HOST) as backend.HostTooOld when its sandbox-ai does not know a key of
    SPEC that 0.2.89 brought (cap= files= filter= cmd= entrypoint=, the template pcap); else ERROR."""
    text = str(error or "")
    _name, _, keys = str(spec or "").partition(":")
    used = [key for key in NEW_KEYS if re.search(rf"(?:^|,){key}=", keys)]
    if host != LOCAL and used and "KEY one of" in text and not all(f" {key}" in text or f"{key}," in text
                                                                   for key in used):
        return backend.HostTooOld(host, ("service", "add"), [f"{key}=" for key in used])
    return error


def entries(page, sai, instance, name, detail=None):
    """The right-click entries ((text, enabled, why, callback)) of INSTANCE's service NAME (DETAIL: its part's
    detail of session parts): Logs…, Restart service, Captures… (a service with files=)."""
    detail = detail if isinstance(detail, dict) else {}
    running = getattr(instance, "state", "running") in ("running", "paused")
    why_running = None if running else tr("Only while the session runs.")
    has_files = bool(detail.get("files"))
    return [(tr("Logs…"), True, None, lambda: open_logs(page, sai, instance, name)),
            (tr("Restart service"), running, why_running, lambda: restart(page, sai, instance, name)),
            (tr("Captures…"), has_files, None if has_files else tr("This service keeps no files (files=)."),
             lambda: open_files(page, sai, instance, name))]


def raised(key):
    window = WINDOWS.get(key)
    if window is not None and alive(window):
        if window.isMinimized():
            window.showNormal()
        window.raise_()
        window.activateWindow()
        return window
    return None


def kept(key, window):
    WINDOWS[key] = window
    window.destroyed.connect(lambda _=None, k=key: WINDOWS.pop(k, None))
    widgets.show_modeless(window)
    return window


def open_logs(page, sai, instance, name):
    host, start = start_of(instance)
    key = (host, start, name, "logs")
    return raised(key) or kept(key, ServiceLogs(page.window() if hasattr(page, "window") else page, sai, host, start,
                                                name, title=instance.name, owner=page))


def open_files(page, sai, instance, name=None):
    host, start = start_of(instance)
    key = (host, start, name, "files")
    return raised(key) or kept(key, ServiceFiles(page.window() if hasattr(page, "window") else page, sai, host,
                                                 start, name, title=instance.name, owner=page,
                                                 folder_request=getattr(page, "folder_request", None)))


def restart(page, sai, instance, name, after=None):
    """`sandbox-ai service restart START NAME --json` on the start's host: the same container started again, waited
    for until it is ready; what it said shown, the page read again."""
    host, start = start_of(instance)
    applog.log("INFO", "services", f"service restart {printable(start)} {printable(name)} on {host}")

    def done(result, error):
        if error is None:
            # (it only says that it is done: a short notice, no box with OK - weekly review R2-C)
            from .short_notices import short_notice
            short_notice(page, tr("Services"), printable_text(str(result.get("message") or "")) or tr(
                "The service {name} was restarted", name=printable(name)))
        else:
            # (a failure: a warning with the fixes in its place - Unlock, the SSH offer, Update, Resume - after which
            # the restart runs again; it was an information box without them)
            widgets.warn(page, tr("Services"), tr("Could not restart the service {name}: {error}",
                                                  name=printable(name), error=printable_text(str(error))),
                         unlock=lambda: restart(page, sai, instance, name, after), unlock_host=host)
        if after is not None:
            after()
        elif hasattr(page, "refresh_soon"):
            page.refresh_soon(again=True)
    return background(sai.agents_json, host, ["service", "restart", "--json", "--", start, name], 300, owner=page,
                      work=True, what=f"service restart {start} {name}", done=done)


def logs_look(sai, host, start, name, lines=LOG_LINES):
    """The newest LINES of what the service NAME of START wrote ({"lines", "state", "exit", "source"})."""
    if not SERVICE_NAME.fullmatch(str(name)) or not backend.valid_run(start):
        raise ValueError("invalid start or service")
    return sai.agents_json(host, ["logs", "--service", name, "--lines", str(int(lines)), "--json", "--", start],
                           timeout=90)


def state_text(look):
    """What a look at a service's logs says of its state, in one line."""
    state, code = look.get("state"), look.get("exit")
    if state == "exited":
        return tr("It ended (exit {code}).", code=printable(code if code is not None else "?"))
    return {"ready": tr("It runs (ready)."), "starting": tr("It starts."), "restarting": tr("It restarts."),
            "gone": tr("Its container is gone: what it wrote is kept.")}.get(state, "")


class ServiceLogs(QDialog):
    """What the service NAME of START on HOST wrote (podman logs there; once its container is gone, its output kept
    in the start's log folder), the newest LOG_LINES: Follow (on: read again every few seconds, the view at its end),
    Copy, Save a copy…, Reload, Restart service."""

    def __init__(self, parent, sai, host, start, name, title=None, owner=None):
        super().__init__(parent)
        self.sai, self.host, self.start, self.name, self.owner = sai, host or LOCAL, start, name, owner
        self.reading = False
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        where = "" if self.host == LOCAL else " " + tr("on {host}", host=printable(self.host))
        # (short words around the three names - service, start, host: the title is read whole within 90 % of a
        # 1280 px screen with the large font, also in German and Finnish)
        self.setWindowTitle(tr("Logs: {name} ({start})", name=printable(name), start=printable(title or start))
                            + where)
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.follow = QCheckBox(tr("Follow"))
        self.follow.setChecked(True)
        self.follow.toggled.connect(lambda _on: self.follow_changed())
        row.addWidget(self.follow)
        row.addStretch(1)
        layout.addLayout(row)
        self.text = QPlainTextEdit()  # plain text: what the service wrote is never read as markup
        self.text.setReadOnly(True)
        self.text.setFont(MONO)
        self.text.setAccessibleName(tr("Text of the log"))
        layout.addWidget(self.text, 1)
        self.status = plain_label("", role="secondary", selectable=True)
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        self.copy_button = widgets.button(tr("Copy"), tr("Copy the selected text, else all of it"), lambda: self.copy())
        self.save_button = widgets.button(tr("Save a copy…"), tr("Write the text shown into a file of this machine"),
                                          lambda: self.save_copy())
        self.reload_button = widgets.button(tr("Reload"), tr("Read the log anew"), lambda: self.load())
        self.restart_button = widgets.button(tr("Restart service"), tr("Start its container again"),
                                             lambda: self.restart())
        close = QPushButton(tr("Close"))
        close.clicked.connect(lambda _=False: self.close())
        for widget in (self.copy_button, self.save_button, self.reload_button, self.restart_button):
            buttons.addWidget(widget)
        buttons.addStretch(1)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.load)
        self.resize(960, 600)
        self.load()
        self.follow_changed()

    def follow_changed(self):
        if self.follow.isChecked():
            self.timer.start(FOLLOW_MS[self.host == LOCAL])
        else:
            self.timer.stop()

    def load(self):
        if self.reading or not alive(self):
            return
        self.reading = True
        set_enabled(self.reload_button, False, tr("A read runs."))
        background(logs_look, self.sai, self.host, self.start, self.name, owner=self.owner, timeout=120,
                   what=f"sandbox-ai logs {self.start} --service {self.name}", done=self.loaded)

    def loaded(self, look, error):
        if not alive(self):
            return
        self.reading = False
        set_enabled(self.reload_button, True, None)
        if error is not None:
            self.status.setText(tr("Could not read the logs of {name}: {error}", name=printable(self.name),
                                   error=printable_text(str(error))))
            if isinstance(error, backend.HostTooOld):
                self.follow.setChecked(False)
            return
        lines = [printable_text(line) for line in look.get("lines") or [] if isinstance(line, str)]
        bar = self.text.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 2
        text = "\n".join(lines)
        if text != self.text.toPlainText():
            self.text.setPlainText(text)
        if self.follow.isChecked() or at_end:
            bar.setValue(bar.maximum())
        said = state_text(look)
        self.status.setText(" ".join(part for part in (said, tr("The newest {count} lines.", count=len(lines)))
                                     if part))
        if look.get("state") == "gone":
            self.follow.setChecked(False)

    def copy(self):
        selected = self.text.textCursor().selectedText().replace("\u2029", "\n")
        from .widgets import copy_to_clipboard, not_copied
        self.status.setText(tr("Copied.") if copy_to_clipboard(selected or self.text.toPlainText()) else not_copied())

    def save_copy(self):
        from .state import choose_save
        path = choose_save(self, tr("Save a copy of the log"), f"{self.name}-service.log", key="log-copy")
        if not path:
            return
        text = self.text.toPlainText()

        def write():
            with open(path, "w", encoding="utf-8") as stream:
                stream.write(text + ("\n" if text and not text.endswith("\n") else ""))
            return path
        background(write, owner=self.owner, work=True, what="a copy of a service's log written",
                   done=lambda result, error: alive(self) and self.status.setText(
                       tr("Not saved: {error}", error=printable_text(error)) if error is not None else
                       tr("Saved: {path}", path=printable(result))))

    def restart(self):
        set_enabled(self.restart_button, False, tr("A restart runs."))

        def done(result, error):
            if not alive(self):
                return
            set_enabled(self.restart_button, True, None)
            self.status.setText(tr("Could not restart the service {name}: {error}", name=printable(self.name),
                                   error=printable_text(str(error))) if error is not None else
                                tr("The service {name} was restarted", name=printable(self.name)))
            self.load()
        background(self.sai.agents_json, self.host, ["service", "restart", "--json", "--", self.start, self.name],
                   300, owner=self.owner, work=True, what=f"service restart {self.start} {self.name}", done=done)


def wireshark():
    """The argv prefix that opens a file in Wireshark on this computer, or None when it is not installed."""
    found = shutil.which("wireshark")
    if found:
        return [found]
    if sys.platform == "darwin" and os.path.isdir("/Applications/Wireshark.app"):
        return ["open", "-a", "Wireshark"]
    return None


# Wireshark's package where its name is not "wireshark" (hostinit's package manager names; Homebrew: its cask, the app).
WIRESHARK_PACKAGES = {"pacman": "wireshark-qt"}


def wireshark_install(sai, platform=None, which=shutil.which):
    """The commands that install Wireshark on this computer - Homebrew's cask on a Mac, the distribution's package
    elsewhere (sandbox-ai's hostinit: its package manager, with sudo) - or [] when no package manager is known."""
    if (platform or sys.platform) == "darwin":
        return [["brew", "install", "--cask", "wireshark"]] if which("brew") or os.path.exists(
            "/opt/homebrew/bin/brew") else []
    try:
        name, words = sai.module("hostinit").package_manager()
    except Exception as _exc:  # noqa: BLE001 - an installation that cannot be read: no command to offer
        applog.swallowed("service_tools", "wireshark_install: no package manager known", _exc)
        return []
    return [[*words, WIRESHARK_PACKAGES.get(name, "wireshark")]] if words else []


def fetch(sai, host, start, name, target):
    """The file NAME (FOLDER/FILE, as `service files` names it) of START on HOST written to TARGET (a new file):
    this machine's copied, a host's fetched piece by piece (`service get --json --offset`). Returns TARGET."""
    if not FILE_NAME.fullmatch(str(name)) or not backend.valid_run(start):
        raise ValueError("invalid start or file")
    offset = 0
    with open(target, "wb") as stream:
        while True:
            piece = sai.agents_json(host, ["service", "get", "--json", "--offset", str(offset), "--", start, name],
                                    timeout=300)
            data = base64.b64decode(str(piece.get("data") or ""), validate=True)
            stream.write(data)
            offset += len(data)
            if not piece.get("more") or not data:
                break
    return target


def size_text(value):
    return l10n.size(float(value or 0))


class ServiceFiles(QDialog):
    """The files the services of START on HOST wrote (SERVICE: only its own), newest first: Open folder (the Files
    page), Save as…, Open in Wireshark (installed here), Refresh."""

    def __init__(self, parent, sai, host, start, service=None, title=None, owner=None, folder_request=None):
        super().__init__(parent)
        self.sai, self.host, self.start, self.service, self.owner = sai, host or LOCAL, start, service, owner
        self.folder_request, self.rows = folder_request, []
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        where = "" if self.host == LOCAL else " " + tr("on {host}", host=printable(self.host))
        shown = printable(title or start)
        self.setWindowTitle((tr("Captures: {name} ({start})", name=printable(service), start=shown) if service else
                             tr("Captures ({start})", start=shown)) + where)
        layout = QVBoxLayout(self)
        self.table = widgets.table([tr("File"), tr("Size"), tr("Changed")], stretch=0, numeric=(1,))
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.doubleClicked.connect(lambda _index: self.open_wireshark() if wireshark() else self.save_as())
        layout.addWidget(self.table, 1)
        self.status = plain_label("", role="secondary", selectable=True)
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        self.folder_button = widgets.button(tr("Open folder"), tr("Its folder on the Files page"),
                                            lambda: self.open_folder())
        self.save_button = widgets.button(tr("Save as…"), tr("Copy the file to this computer"), lambda: self.save_as())
        self.wireshark_button = widgets.button(tr("Open in Wireshark"), tr("Open the file in Wireshark here"),
                                               lambda: self.open_wireshark())
        self.refresh_button = widgets.button(tr("Refresh"), tr("List its files anew"), lambda: self.load())
        close = QPushButton(tr("Close"))
        close.clicked.connect(lambda _=False: self.close())
        for widget in (self.folder_button, self.save_button, self.wireshark_button, self.refresh_button):
            buttons.addWidget(widget)
        buttons.addStretch(1)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self.resize(820, 460)
        self.update_buttons()
        self.load()

    def selected(self):
        keys = widgets.selected_keys(self.table)
        return next((row for row in self.rows if keys and row["name"] == keys[0]), None)

    def update_buttons(self):
        if not alive(self):
            return
        row = self.selected()
        none = tr("Select a file first.")
        set_enabled(self.save_button, row is not None, none)
        # (not installed: a click offers its installation, in a terminal tab - then the file opens; dead-end R10)
        missing = row is not None and wireshark() is None
        set_enabled(self.wireshark_button, row is not None and not missing,
                    none if row is None else tr("Wireshark is not installed on this computer."),
                    fix=self.install_wireshark if missing and wireshark_install(self.sai) else None)
        set_enabled(self.folder_button, row is not None and self.folder_request is not None,
                    none if row is None else tr("The file manager is not here."))

    def load(self):
        self.status.setText(tr("Reading…"))
        background(self.sai.agents_json, self.host, ["service", "files", "--json", "--", self.start], 120,
                   owner=self.owner, what=f"service files {self.start}", done=self.loaded)

    def loaded(self, result, error):
        if not alive(self):
            return
        if error is not None:
            self.status.setText(printable_text(str(error)))
            return
        rows = [row for row in result.get("files") or [] if isinstance(row, dict)
                and FILE_NAME.fullmatch(str(row.get("name") or ""))
                and (self.service is None or row.get("service") == self.service)]
        self.rows = rows
        widgets.fill(self.table, [[printable(row["name"]), size_text(row.get("size")),
                                   printable(str(row.get("modified") or ""))] for row in rows],
                     keys=[row["name"] for row in rows], sort=[[row["name"], int(row.get("size") or 0),
                                                                str(row.get("modified") or "")] for row in rows])
        if rows and not widgets.selected_keys(self.table):
            self.table.selectRow(0)
        self.status.setText(tr("{count} files.", count=len(rows)) if rows else
                            tr("Its services wrote no files yet."))
        self.update_buttons()

    def open_folder(self):
        row = self.selected()
        if row is None or self.folder_request is None:
            return
        folder = os.path.dirname(str(row.get("path") or ""))
        if self.host != LOCAL:
            self.folder_request(folder, self.host, True)
        else:
            self.folder_request(folder)

    def save_as(self):
        row = self.selected()
        if row is None:
            return
        from .state import choose_save
        path = choose_save(self, tr("Save as…"), os.path.basename(row["name"]), key="service-file")
        if not path:
            return
        self.status.setText(tr("Copying {name}…", name=printable(row["name"])))
        if os.path.exists(path):
            os.remove(path)  # (the file dialog asked whether to replace it)
        background(fetch, self.sai, self.host, self.start, row["name"], path, owner=self.owner, work=True,
                   timeout=3600, what=f"service get {self.start} {row['name']}",
                   done=lambda result, error: alive(self) and self.status.setText(
                       tr("Not saved: {error}", error=printable_text(str(error))) if error is not None else
                       tr("Saved: {path}", path=printable(result))))

    def install_wireshark(self):
        """Wireshark installed on this computer in a terminal tab of the app (asked first: sudo or Homebrew there), and
        the file chosen opened in it once that ended well."""
        from . import root_fix
        commands = wireshark_install(self.sai)
        if not commands:
            return

        def ended(status):
            if not alive(self):
                return
            self.update_buttons()
            if status == 0 and wireshark() is not None:
                self.open_wireshark()
        root_fix.run(self, self.sai, LOCAL, commands, tr("Install Wireshark"), ended=ended,
                     what=tr("Wireshark is not installed on this computer."))

    def open_wireshark(self):
        row, argv = self.selected(), wireshark()
        if row is None or argv is None:
            return
        if self.host == LOCAL and row.get("path"):
            return self.launch(argv, row["path"])
        folder = tempfile.mkdtemp(prefix="sandbox-ai-pcap-")
        target = os.path.join(folder, os.path.basename(row["name"]))
        self.status.setText(tr("Copying {name}…", name=printable(row["name"])))
        background(fetch, self.sai, self.host, self.start, row["name"], target, owner=self.owner, timeout=3600,
                   what=f"service get {self.start} {row['name']} (Wireshark)",
                   done=lambda result, error: alive(self) and (
                       self.status.setText(tr("Not copied: {error}", error=printable_text(str(error))))
                       if error is not None else self.launch(argv, result)))
        return None

    def launch(self, argv, path):
        try:
            subprocess.Popen([*argv, path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,  # noqa: S603
                             stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError as exc:
            self.status.setText(tr("Wireshark did not start: {error}", error=error_words(exc)))
            return False
        self.status.setText(tr("Opened in Wireshark: {path}", path=printable(path)))
        return True
