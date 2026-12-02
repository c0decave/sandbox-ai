"""Settings › Updates: this machine's update mode (`sandbox-ai update mode`) and what it found.

The mode (off, notify - the default -, download, auto) with auto's window, set with Set… (asked first: update-mode);
the last check and its result, the next check, a release downloaded and checked, an install waiting for its window;
Check now (`sandbox-ai update --check`), Install now… (a downloaded release: `sandbox-ai update --apply`; else
`sandbox-ai update --install`: the newest signed release downloaded, checked and installed in the background, for
every copy that replaces itself - install.sh's installation, the AppImage, the macOS app, the .pyz, a pip
installation; a system installation this user cannot write: the window's Update now…, sudo in a terminal) and Roll
back… (`sandbox-ai update --rollback`): both asked first, and when something of this installation runs, its names are
shown and asked about once more (it goes on with the version it started with: --while-running). After an install or a
rollback the window offers "Restart the app" and never restarts by itself. A copy that cannot replace itself (a
checkout, a package or a pip installation in a folder this user cannot write, a system installation) has notify only:
the modes it cannot have are greyed, the command that updates it is shown. Every command runs in the background; the
GUI thread never waits for the network.
"""
from __future__ import annotations


from PySide6.QtWidgets import QComboBox, QFormLayout, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from . import l10n
from . import backend
from .files import printable, printable_text
from .i18n import N_, tr
from .widgets import ask_first, background, plain_label, safe_tooltip, set_row_enabled, set_row_tip, warn

MODES = (("off", N_("off - nothing is checked unless asked")),
         ("notify", N_("notify - a newer signed release is announced (the default)")),
         ("download", N_("download - also downloaded and checked; installed when you say")),
         ("auto", N_("auto - also installed in its window while nothing runs")))


def when_of(seconds):
    return (l10n.date_time(seconds) or "-") if isinstance(seconds, (int, float)) else \
        tr("never")


def result_text(result):
    """What the last check found, in words."""
    if not isinstance(result, dict):
        return tr("not checked yet")
    if result.get("error"):
        return tr("failed: {error}", error=printable(result["error"]))
    if result.get("newer"):
        return tr("{available} is available (installed: {installed}), signed by a trusted key",
                  available=printable(result.get("available")), installed=printable(result.get("installed")))
    available = printable(result.get("available"))
    if backend.newer(result.get("available"), result.get("installed")):
        if result.get("signature") == "bad":
            return tr("{available} is there, but its signature is BAD: not offered", available=available)
        if result.get("signature") == "none":
            return tr("{available} is there, but it is not signed (no SHA256SUMS.sig): not offered",
                      available=available)
        return tr("{available} is there, but not signed by a trusted key: not offered", available=available)
    if backend.newer(result.get("installed"), result.get("available")):
        return tr("{installed} is newer than the newest release {available}: nothing to update",
                  installed=printable(result.get("installed")), available=available)
    if result.get("available"):
        return tr("up to date ({installed}; the newest release is {available})",
                  installed=printable(result.get("installed")), available=available)
    return tr("up to date ({installed})", installed=printable(result.get("installed")))


class UpdatesPanel(QWidget):
    """The Updates tab of the settings. WINDOW: the main window (its update_ended offers "Restart the app", its
    update_now runs `sandbox-ai update` in a terminal), or None."""

    def __init__(self, sai, window=None, parent=None):
        super().__init__(parent)
        # (main_window, never "window": that name would hide QWidget.window(), which every question and message asks
        # of its parent - Set… raised TypeError once its question was answered)
        self.sai, self.main_window, self.data = sai, window, None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        form = QFormLayout()
        self.mode = QComboBox()
        self.mode.setAccessibleName(tr("Update mode"))
        for value, text in MODES:
            self.mode.addItem(tr(text), value)
        self.window_field = QLineEdit()
        self.window_field.setPlaceholderText("03:00-05:00")
        self.window_field.setAccessibleName(tr("Window of mode auto"))
        self.window_field.setToolTip(safe_tooltip(tr("auto installs only in this window, local time (HH:MM-HH:MM; "
                                                     "HH:MM alone: that hour)")))
        self.set_button = QPushButton(tr("Set…"))
        self.set_button.clicked.connect(lambda _=False: self.set_mode())
        row = QHBoxLayout()
        row.addWidget(self.mode, 1)
        row.addWidget(self.set_button)
        form.addRow(tr("Update mode"), row)
        form.addRow(tr("Window of mode auto"), self.window_field)
        self.state = plain_label(tr("Reading…"), selectable=True)
        fit_in_form(self.state)
        form.addRow(tr("State"), self.state)
        layout.addLayout(form)
        buttons = QHBoxLayout()
        self.check_button = QPushButton(tr("Check now"))
        self.check_button.clicked.connect(lambda _=False: self.check_now())
        self.install_button = QPushButton(tr("Install now…"))
        self.install_button.clicked.connect(lambda _=False: self.install_now())
        self.rollback_button = QPushButton(tr("Roll back…"))
        self.rollback_button.clicked.connect(lambda _=False: self.roll_back())
        for button in (self.check_button, self.install_button, self.rollback_button):
            buttons.addWidget(button)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.status = plain_label(role="secondary", selectable=True)
        layout.addWidget(self.status)
        # What runs here and has an update (sandbox-ai outdated): MCP servers, toolchains, images, the Burp jar
        self.outdated = OutdatedPanel(sai, window) if getattr(sai, "has_outdated", lambda: False)() else None
        if self.outdated is not None:
            layout.addWidget(self.outdated)
        layout.addStretch()
        self.show_data(None)
        self.refresh()

    def buttons(self):
        return [self.set_button, self.check_button, self.install_button, self.rollback_button]

    # -- reading --

    def refresh(self):
        if not self.sai.has_update_mode():
            self.state.setText(tr("This sandbox-ai has no update mode yet (0.1.122 or later): update it."))
            for button in self.buttons():
                button.setEnabled(False)
            return
        background(self.sai.update_status, owner=self, timeout=90, what="update mode --json",
                   done=lambda result, error: self.read(result, error))

    def read(self, result, error):
        if error is not None:
            self.state.setText(tr("Could not read the update mode: {error}", error=printable_text(error)))
            return
        self.show_data(result)

    def show_data(self, data):
        self.data = data if isinstance(data, dict) else None
        data = self.data or {}
        refused = data.get("refused") or {}
        for index, (value, _) in enumerate(MODES):
            set_row_enabled(self.mode, index, value not in refused)
            set_row_tip(self.mode, index, refused.get(value) or "")
        if data.get("mode"):
            self.mode.setCurrentIndex(max(0, self.mode.findData(data["mode"])))
            self.window_field.setText(str(data.get("window") or ""))
        lines = []
        if data:
            lines.append(tr("Mode {mode}", mode=data["mode"]) + ("" if data.get("chosen") else
                                                                   " " + tr("(the default)")))
            lines.append(tr("Last check: {when}: {result}", when=when_of(data.get("last_check")),
                            result=result_text(data.get("result"))))
            lines.append(tr("Next check: none (mode off)") if data["mode"] == "off" else
                         tr("Next check: after {when}", when=when_of(data.get("next_check"))))
            if data.get("downloaded"):
                lines.append(tr("Downloaded and checked: {version} (Install now… installs it)",
                                version=printable(data["downloaded"])))
            if isinstance(data.get("waiting"), dict) and data["waiting"].get("text"):
                lines.append(printable(data["waiting"]["text"]))
            if isinstance(data.get("last_install"), dict):
                last = data["last_install"]
                lines.append(tr("Last change: {old} → {new} at {when}", old=printable(last.get("from")),
                                new=printable(last.get("to")), when=when_of(last.get("time"))))
            if data.get("manual"):
                lines.append(tr("This copy updates with: {command}", command=printable(data["manual"])))
        self.state.setText("\n".join(lines) or tr("Reading…"))
        newer = bool((data.get("result") or {}).get("newer"))
        self.install_button.setEnabled(bool(data.get("downloaded")) or (newer and (self.installs_here(data)
                                                                                   or self.window_offers())))
        # (a system installation this user cannot write: only root goes back - said, not offered)
        own = data.get("rollback_now", True) is not False
        self.rollback_button.setEnabled(bool(data.get("rollback")) and own)
        self.rollback_button.setToolTip(safe_tooltip(
            tr("No other version is kept") if not data.get("rollback") else
            tr("Back to {version}, the version kept before", version=printable(data["rollback"])) if own else
            tr("Back to {version} only as root: sudo sandbox-ai update --rollback",
               version=printable(data["rollback"]))))

    def installs_here(self, data):
        """Whether Install now… can install a release into this copy in the background (`update --install`): a copy
        that replaces itself, or a system installation this user may write (an older sandbox-ai: what updates
        itself)."""
        return bool(data.get("install_now", data.get("self_updating"))) and self.has_install()

    def has_install(self):
        return bool(getattr(self.sai, "has_update_install", lambda: False)())

    def window_offers(self):
        """The window's Update now… (a terminal; a system installation: sudo there) is there for this copy."""
        return self.main_window is not None and getattr(self.main_window, "update_offer", None) is not None

    # -- changing --

    def set_mode(self):
        mode = self.mode.currentData()
        window = self.window_field.text().strip() if mode == "auto" else ""
        text = {"off": tr("Nothing is checked unless asked; the update timer is removed."),
                "notify": tr("A check once a day; a newer signed release is announced."),
                "download": tr("A check once a day; a newer signed release is also downloaded and checked, and "
                               "installed when you say."),
                "auto": tr("A check once a day; a newer signed release is also installed in the window {window} "
                           "while nothing of this installation runs.", window=window or "03:00-05:00")}[mode]
        if not ask_first(self, "update-mode", tr("Update mode"), tr("Set the update mode to {mode}?", mode=mode) +
                         " " + text, tr("Set")):
            return
        self.status.setText(tr("Working…"))
        background(lambda: self.sai.set_update_mode(mode, window or None), owner=self, work=True,
                   source=self.buttons(), timeout=240, what=f"update mode {mode}",
                   done=lambda result, error: self.mode_set(result, error))

    def mode_set(self, result, error):
        if error is not None:
            warn(self, tr("Update mode"), printable_text(error))
            self.status.setText(tr("Not done."))
            return
        self.status.setText(tr("Saved."))
        self.show_data(result)

    def check_now(self):
        self.status.setText(tr("Checking for a newer sandbox-ai…"))
        background(self.sai.update_check_now, owner=self, source=self.buttons(), timeout=240,
                   what="update --check", done=lambda result, error: self.checked(result, error))

    def checked(self, result, error):
        status, out, err = result if error is None else (1, "", printable_text(error))
        self.status.setText(tr("Checked.") if status == 0 else
                            printable_text(((err or out).strip().splitlines() or [tr("Failed.")])[-1])[-300:])
        if error is None and self.main_window is not None and hasattr(self.main_window, "update_checked"):
            self.main_window.update_checked(status, out, err)  # (the window's status line follows: Update now…)
        self.refresh()

    def install_now(self):
        data = self.data or {}
        if not data.get("downloaded") and self.installs_here(data):
            # Nothing fetched yet: downloaded, checked and installed in one go, in the background.
            version = printable((data.get("result") or {}).get("available") or "")
            if not ask_first(self, "update-apply", tr("Install now"),
                             tr("Download sandbox-ai {version} now, check it (SHA256SUMS and its signature by a "
                                "trusted key) and install it? The version before is kept for Roll back…; a running "
                                "app or sandbox goes on with the version it started with.", version=version),
                             tr("Install")):
                return
            self.run_change("install", False, version)
            return
        if not data.get("downloaded"):  # a system installation of root's: the window's update in a terminal (sudo)
            if self.window_offers():
                self.main_window.update_now()
            else:
                warn(self, tr("Install now"), tr("This copy does not replace itself: {command}",
                                                 command=printable(data.get("manual") or "sandbox-ai update")))
            return
        version = printable(data["downloaded"])
        if not ask_first(self, "update-apply", tr("Install now"),
                         tr("Install sandbox-ai {version} now (downloaded and checked; it is checked once more)? A "
                            "running app or sandbox goes on with the version it started with.", version=version),
                         tr("Install")):
            return
        self.run_change("apply", False, version)

    def roll_back(self):
        target = printable((self.data or {}).get("rollback") or "")
        if not target or not ask_first(self, "update-rollback", tr("Roll back"),
                                       tr("Go back to sandbox-ai {version} (the version kept before)? From then "
                                          "on, the update modes download and auto skip the version you leave.",
                                          version=target),
                                       tr("Roll back")):
            return
        self.run_change("rollback", False, target)

    def run_change(self, what, while_running, version):
        call = {"apply": self.sai.update_apply, "rollback": self.sai.update_rollback,
                "install": getattr(self.sai, "update_install", None)}[what]
        self.status.setText(tr("Downloading, checking and installing…") if what == "install" else tr("Working…"))
        background(lambda: call(while_running), owner=self, work=True, source=self.buttons(), timeout=1900,
                   what=f"update --{what}", done=lambda result, error: self.changed(what, version, result, error))

    def changed(self, what, version, result, error):
        status, out, err = result if error is None else (1, "", printable_text(error))
        running = backend.update_busy_reasons(status, err)
        if running:  # what of this installation runs: named, and asked once more
            text = tr("These run now: {list}. They go on with the version they started with; the change applies to "
                      "what starts afterwards. Go ahead?", list="; ".join(printable(r) for r in running[:12]))
            if what in ("apply", "install"):
                yes = ask_first(self, "update-apply", tr("Install now"), text, tr("Go ahead"))
            else:
                yes = ask_first(self, "update-rollback", tr("Roll back"), text, tr("Go ahead"))
            if yes:
                self.run_change(what, True, version)
            else:
                self.status.setText(tr("Not done."))
            return
        if status != 0:
            warn(self, tr("Updates"), printable_text((err or out).strip())[-1500:] or
                 tr("Failed (exit status {status}).", status=status))
            self.status.setText(tr("Not done."))
            self.refresh()
            return
        self.status.setText(printable_text(out.strip())[-500:])
        if what == "install" and "is already installed and up to date" in out:
            self.refresh()  # (nothing changed: nothing to restart for)
            return
        if self.main_window is not None and hasattr(self.main_window, "update_ended"):
            self.main_window.update_ended(version, 0)  # "Restart the app" offered; never restarted by itself
        self.refresh()


OUTDATED_MODES = (("off", N_("off - nothing by itself")), ("notify", N_("notify - a notice (the default)")),
                  ("ask", N_("ask - also the question: update now?")),
                  ("auto", N_("auto - taken in the update window when nothing uses it")))
KIND_TITLES = {"mcp": N_("MCP server"), "mcp-instance": N_("older instance"), "toolchain": N_("toolchain"),
               "image": N_("kind|image"), "burp": N_("Burp extension")}


def outdated_lines(data):
    """The lines of what `sandbox-ai outdated` found, in words: one per item (its kind, name, what, the command)."""
    lines = [tr("{kind} {name}: {what} - {command}", kind=tr(KIND_TITLES.get(item["kind"], item["kind"])),
                name=item["name"], what=item["what"], command=item["command"]) for item in data["items"]]
    read = tr("as the catalogs were read {when}", when=when_of(data["read"])) if data.get("read") else \
        tr("the catalogs were not read yet: Check now reads them")
    return [tr("Nothing outdated; {read}.", read=read) if not lines else
            tr("{count} outdated; {read}:", count=len(lines), read=read), *lines]


class OutdatedPanel(QWidget):
    """Settings › Updates, below the update mode: what runs here and has an update (`sandbox-ai outdated --json`) -
    MCP servers whose catalog pins a newer image, instances still on the old one, toolchain lines with a newer
    version, images a rebuild is advised for, the Burp jar; Check now (--refresh: the catalogs read now), Update all…
    (asked first: outdated-update) and the modes mcp_update_mode / toolchain_update_mode with Set… (asked first:
    outdated-mode). Every command in the background."""

    def __init__(self, sai, window=None, parent=None):
        super().__init__(parent)
        self.sai, self.main_window, self.data = sai, window, None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.addWidget(plain_label(tr("What runs here: MCP servers, toolchains, images"), role="section"))
        form = QFormLayout()
        self.modes = {}
        for category, label in (("mcp", tr("MCP servers")), ("toolchain", tr("Toolchains"))):
            combo = QComboBox()
            combo.setAccessibleName(tr("Update mode of {what}", what=label))
            for value, text in OUTDATED_MODES:
                combo.addItem(tr(text), value)
            self.modes[category] = combo
            form.addRow(label, combo)
        self.set_button = QPushButton(tr("Set…"))
        self.set_button.clicked.connect(lambda _=False: self.set_modes())
        form.addRow("", self.set_button)
        layout.addLayout(form)
        self.state = plain_label(tr("Reading…"), selectable=True)
        self.state.setWordWrap(True)
        layout.addWidget(self.state)
        buttons = QHBoxLayout()
        self.check_button = QPushButton(tr("Check now"))
        self.check_button.setToolTip(safe_tooltip(tr("Read the catalogs now (each signature checked): sandbox-ai "
                                                     "outdated --refresh")))
        self.check_button.clicked.connect(lambda _=False: self.check_now())
        self.update_button = QPushButton(tr("Update all…"))
        self.update_button.setToolTip(safe_tooltip(tr("Take what can be taken now: MCP servers, toolchains, the Burp "
                                                      "jar (sandbox-ai outdated --update); images are only named")))
        self.update_button.clicked.connect(lambda _=False: self.update_all())
        for button in (self.check_button, self.update_button):
            buttons.addWidget(button)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.status = plain_label(role="secondary", selectable=True)
        layout.addWidget(self.status)
        self.show_data(None)
        self.refresh()

    def buttons(self):
        return [self.set_button, self.check_button, self.update_button]

    def refresh(self):
        background(self.sai.outdated, owner=self, timeout=200, what="outdated --json",
                   done=lambda result, error: self.read(result, error))

    def read(self, result, error):
        if error is not None:
            self.state.setText(tr("Could not read what is outdated: {error}", error=printable_text(error)))
            return
        self.show_data(result)

    def show_data(self, data):
        self.data = data if isinstance(data, dict) else None
        if self.data is None:
            self.update_button.setEnabled(False)
            return
        for category, combo in self.modes.items():
            combo.setCurrentIndex(max(0, combo.findData(self.data["modes"].get(category))))
        self.state.setText("\n".join(printable_text(line) for line in outdated_lines(self.data)))
        self.update_button.setEnabled(any(item["kind"] != "image" for item in self.data["items"]))

    def check_now(self):
        self.status.setText(tr("Reading the catalogs…"))
        background(lambda: self.sai.outdated(refresh=True), owner=self, source=self.buttons(), timeout=950,
                   what="outdated --refresh", done=lambda result, error: self.checked(result, error))

    def checked(self, result, error):
        if error is not None:
            self.status.setText(printable_text(error)[-500:])
            return
        self.status.setText(tr("Checked."))
        self.show_data(result)
        if self.main_window is not None and hasattr(self.main_window, "outdated_found"):
            self.main_window.outdated_found(result)

    def update_all(self):
        items = [item for item in (self.data or {}).get("items") or [] if item["kind"] != "image"]
        if not items:
            return
        if not ask_first(self, "outdated-update", tr("Update all"),
                         tr("Take these updates now: {list}? MCP servers get the newer image their catalog pins, "
                            "toolchains the newest version of their line (each signature checked again); a running "
                            "instance keeps its old image until it is restarted (the MCP page's Restart).",
                            list="; ".join(f"{item['name']} ({item['what']})" for item in items[:12])),
                         tr("Update")):
            return
        self.status.setText(tr("Updating…"))
        background(self.sai.outdated_update, owner=self, work=True, source=self.buttons(), timeout=3700,
                   what="outdated --update", done=lambda result, error: self.updated(result, error))

    def updated(self, result, error):
        if error is not None:
            warn(self, tr("Update all"), printable_text(error)[-1500:])
            self.status.setText(tr("Not done."))
            return
        data, errors = result
        self.status.setText("; ".join(errors) if errors else tr("Done."))
        self.show_data(data)
        self.refresh()
        if self.main_window is not None and hasattr(self.main_window, "outdated_found"):
            self.main_window.outdated_found(data)

    def set_modes(self):
        wanted = {category: combo.currentData() for category, combo in self.modes.items()}
        now = (self.data or {}).get("modes") or {}
        changed = {category: mode for category, mode in wanted.items() if mode != now.get(category)}
        if not changed:
            self.status.setText(tr("Nothing changed."))
            return
        text = "; ".join(tr("{what}: {mode}", what=tr("MCP servers") if category == "mcp" else tr("Toolchains"),
                            mode=mode) for category, mode in changed.items())
        if not ask_first(self, "outdated-mode", tr("Update mode"),
                         tr("Set the update mode of what runs here: {list}? auto takes a signed update in the update "
                            "window when nothing uses it (never in the security modes high and paranoid).",
                            list=text), tr("Set")):
            return

        def work():
            for category, mode in changed.items():
                self.sai.set_outdated_mode(category, mode)
            return self.sai.outdated()
        background(work, owner=self, work=True, source=self.buttons(), timeout=300, what="defaults set",
                   done=lambda result, error: self.modes_set(result, error))

    def modes_set(self, result, error):
        if error is not None:
            warn(self, tr("Update mode"), printable_text(error))
            self.status.setText(tr("Not done."))
            return
        self.status.setText(tr("Saved."))
        self.show_data(result)


def fit_in_form(label):
    """LABEL (a wrapped label in a QFormLayout's row) at least as high as its text at its width: the form gave it the
    height of its size hint - its lines at another width - and the state of several lines was cut to one (the German
    "Modus notify (die Voreinstellung)" + "Letzte Prüfung: ..." at the smallest window: 14 px of 56)."""
    label.setWordWrap(True)
    resize = label.resizeEvent

    def resized(event):
        resize(event)
        need = label.heightForWidth(label.width())
        if need > 0 and need != label.minimumHeight():
            label.setMinimumHeight(need)
    label.resizeEvent = resized

