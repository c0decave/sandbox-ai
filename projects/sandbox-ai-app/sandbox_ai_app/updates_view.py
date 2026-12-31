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


import re
import time

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from . import l10n
from . import backend
from .files import printable, printable_text
from .i18n import N_, tr
from .widgets import (
    Task, ask_first, background, plain_label, safe_tooltip, set_enabled, set_row_enabled, set_row_tip, warn,
)

MODES = (("off", N_("off - nothing is checked unless asked")),
         ("notify", N_("notify - a newer signed release is announced (the default)")),
         ("download", N_("download - also downloaded and checked; installed when you say")),
         ("auto", N_("auto - also installed in its window while nothing runs")))


# The images in use rebuilt by the update timer when outdated (sandbox-ai defaults images_refresh)
IMAGES = (("daily", N_("daily - rebuilt in the background when outdated (the default)")),
          ("off", N_("off - rebuilt only when you say")))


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
        self.images = QComboBox()
        self.images.setAccessibleName(tr("Images in use"))
        for value, text in IMAGES:
            self.images.addItem(tr(text), value)
        self.images_button = QPushButton(tr("Set…"))
        self.images_button.setAccessibleName(tr("Set the images in use"))
        self.images_button.clicked.connect(lambda _=False: self.set_images())
        row = QHBoxLayout()
        row.addWidget(self.images, 1)
        row.addWidget(self.images_button)
        form.addRow(tr("Images in use"), row)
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
        # sandbox-ai, the MCP servers and toolchains, the images in use and the restart in one go (update --all)
        self.all_button = QPushButton(tr("Update everything…"))
        self.all_button.clicked.connect(lambda _=False: self.update_everything())
        for button in (self.check_button, self.install_button, self.rollback_button, self.all_button):
            buttons.addWidget(button)
        buttons.addStretch()
        layout.addLayout(buttons)
        # (in its place first: shown before it has a parent, it is a window of its own for a moment - a flash)
        self.all_button.setVisible(bool(getattr(sai, "has_update_all", lambda: False)()))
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
            from . import backend
            why = backend.too_old(tr("This sandbox-ai has no update mode yet (0.1.122 or later): update it."), "local")
            self.state.setText(why)
            for button in self.buttons():
                set_enabled(button, False, why)  # (each says it, and a click offers the update - audit r6 F14)
            self.was_unsupported = True
            return
        if getattr(self, "was_unsupported", False):  # (updated since: the buttons are their own again)
            self.was_unsupported = False
            for button in self.buttons():
                set_enabled(button, True)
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
            lines = self.images_lines(data.get("images")) + lines
        self.state.setText("\n".join(lines) or tr("Reading…"))
        newer = bool((data.get("result") or {}).get("newer"))
        set_enabled(self.install_button, bool(data.get("downloaded")) or (
            newer and (self.installs_here(data) or self.window_offers())),
            tr("No newer release is known: a click checks now.") if not newer else
            tr("This copy updates with: {command}", command=printable(data.get("manual") or "sandbox-ai update")),
            fix=(lambda: self.check_button.click()) if not newer else False)  # (False: the command is the reason)
        # (a system installation this user cannot write: only root goes back - sudo in a terminal tab, where it asks)
        own = data.get("rollback_now", True) is not False
        self.rollback_button.setEnabled(bool(data.get("rollback")) and (own or callable(getattr(self.main_window, "in_terminal", None))))
        self.rollback_button.setToolTip(safe_tooltip(
            tr("No other version is kept") if not data.get("rollback") else
            tr("Back to {version}, the version kept before", version=printable(data["rollback"])) if own else
            tr("Back to {version} as root: it runs in a terminal, where sudo asks for your password",
               version=printable(data["rollback"]))))

    def images_lines(self, images):
        """IMAGES (update mode --json "images") in the combo, the failed builds first (error first), then the
        setting; an older sandbox-ai without it: greyed, its update offered."""
        if not isinstance(images, dict) or images.get("setting") not in [value for value, _ in IMAGES]:
            set_enabled(self.images_button, False, backend.too_old(
                tr("This sandbox-ai does not rebuild the images in use by itself yet: update it."), "local"))
            return []
        set_enabled(self.images_button, True)
        self.images.setCurrentIndex(max(0, self.images.findData(images["setting"])))
        failed = images.get("failed") if isinstance(images.get("failed"), dict) else {}
        lines = [tr("{image} could not be built in the background: {error} (the old one is kept)",
                    image=printable(image), error=printable(str((last or {}).get("error") or "?"))[:200])
                 for image, last in sorted(failed.items())]
        lines.append(tr("Images in use: rebuilt daily when outdated") if images["setting"] == "daily" else
                     tr("Images in use: rebuilt only when you say"))
        return lines

    def set_images(self):
        value = self.images.currentData()
        text = tr("The update timer builds the images your sessions use again when they are outdated, at most once "
                  "a day each; a running session takes the new one at its next restart.") if value == "daily" else \
            tr("The images are built only when you say (Update everything…, sandbox-ai outdated --update).")
        if not ask_first(self, "update-mode", tr("Images in use"), tr("Set the images in use to {value}?",
                                                                       value=value) + " " + text, tr("Set")):
            return
        from . import defaults_on_host
        self.status.setText(tr("Working…"))
        background(lambda: defaults_on_host.send(self.sai, "local", "images_refresh", value), owner=self, work=True,
                   source=[*self.buttons(), self.images_button], timeout=90, what=f"defaults set images_refresh {value}",
                   done=lambda result, error: self.images_set(error))

    def images_set(self, error):
        if error is not None:
            warn(self, tr("Images in use"), printable_text(error))
            self.status.setText(tr("Not done."))
            return
        self.status.setText(tr("Saved."))
        self.refresh()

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

    def update_everything(self):
        from .update_all_view import UpdateAllDialog
        self.all_dialog = UpdateAllDialog(self.sai, self.main_window, self)
        self.all_dialog.finished.connect(lambda _=0: self.refresh())
        self.all_dialog.show()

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
        if (self.data or {}).get("rollback_now", True) is False:
            self.roll_back_as_root(target)
            return
        self.run_change("rollback", False, target)

    def roll_back_as_root(self, target):
        """A system installation this user cannot write: `sudo sandbox-ai update --rollback` in a terminal tab of the
        window (sudo asks there; the app never sees the password), then "Restart the app" as after an update."""
        window = self.main_window
        try:
            argv = backend.self_update_command(self.sai, "root", rollback=True)
        except ValueError as exc:  # (NoSudo: neither sudo nor su here - what root runs)
            warn(self, tr("Roll back"), printable_text(exc))
            return
        ended = getattr(window, "update_ended", None)
        if window is None or not window.in_terminal(
                argv, tr("Roll back to {version}", version=target),
                ended=lambda status: (ended(target, status) if callable(ended) else None, self.refresh())):
            warn(self, tr("Roll back"), tr("No terminal to run it in: {command}", command=printable(" ".join(argv))))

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


# what an item says, by its code (outdated.py WHAT_CODES; the web UI's OUTDATED_WHAT has the same sentences)
OUTDATED_WHAT = {
    "mcp-older-instance": N_("{instances} run {runs}, the definition names {defined}"),
    "burp-jar": N_("the jar written for your Burp is of {written}, the server's image now {source}"),
    "toolchain-rebuilt": N_("{version} rebuilt in the catalog"),
    "image-rebuild": N_("built from other files of sandbox-ai than this version's (its base, pinned tools or guards "
                        "changed)"),
    "image-base-changed": N_("its base image was rebuilt since"),
    "image-outdated": N_("its extension changed since it was built"),
    "artex-rebuild": N_("built from other files than this version's (ARTEX's security patches or its pinned build "
                        "changed): --artex refuses it until it is built again"),
}


def what_text(item):
    """What ITEM (one of backend.outdated_data's) has, in the app's language: its code's sentence filled with its
    params; a code this app does not know (a newer sandbox-ai on a host): the words sandbox-ai gave."""
    code, params = item.get("code"), item.get("params") or {}

    def word(key):
        value = params.get(key)
        return ", ".join(value) if isinstance(value, list) else str(value or "")
    if code == "mcp-newer" and isinstance(params.get("parts"), list) and params["parts"]:
        text = "; ".join(params["parts"])
    elif code == "toolchain-newer" and params.get("version") and params.get("to"):
        text = f"{word('version')} -> {word('to')}"
    elif code in OUTDATED_WHAT:
        text = tr(OUTDATED_WHAT[code], **{key: word(key) for key in ("instances", "runs", "defined", "written",
                                                                     "source", "version")})
    else:
        return item["what"]
    if isinstance(item.get("build_failed"), str) and item["build_failed"]:  # (the update timer's build of it failed)
        text += "; " + tr("its background build failed: {error}", error=printable(item["build_failed"])[:200])
    return text if item.get("signed", True) else f"{text} {tr('(UNSIGNED catalog)')}"


def named(items, most=12):
    """ITEMS as one line of a question or notice: each name with what it has."""
    return "; ".join(f"{item['name']} ({what_text(item)})" for item in items[:most])


def outdated_lines(data):
    """The lines of what `sandbox-ai outdated` found, in words: the count, then one line per item (its kind, name and
    what it has - never a command to copy: Update all… takes each of them)."""
    lines = [tr("{kind} {name}: {what}", kind=tr(KIND_TITLES.get(item["kind"], item["kind"])),
                name=item["name"], what=what_text(item)) for item in data["items"]]
    read = tr("as the catalogs were read {when}", when=when_of(data["read"])) if data.get("read") else \
        tr("the catalogs were not read yet: Check now reads them")
    return [tr("Nothing outdated; {read}.", read=read) if not lines else
            tr("{count} outdated; {read}:", count=len(lines), read=read), *lines]


def update_question(items):
    """The one question before ITEMS are taken (outdated-update): what happens to each kind that is among them."""
    kinds = {item["kind"] for item in items}
    text = tr("Take these updates now: {list}? MCP servers get the newer image their catalog pins, toolchains the "
              "newest version of their line (each signature checked again); a running instance keeps its old image "
              "until it is restarted (the MCP page's Restart).", list=named(items)) if kinds - {"image"} else \
        tr("Take these updates now: {list}?", list=named(items))
    return text if "image" not in kinds else text + " " + tr(
        "Each image listed is built again (it takes a while); a session that runs keeps its image until it is "
        "restarted.")


# What `sandbox-ai outdated --update` says of each image as it goes (on another host: "HOST: " before it)
PROGRESS = re.compile(r"sandbox-ai outdated: image (\d+) of (\d+): (?:building (\S+)|(\S+) built)")


def progress_of(line):
    """(number, total, name, built) of one line outdated --update wrote, else None."""
    found = PROGRESS.search(str(line or ""))
    if found is None:
        return None
    return int(found.group(1)), int(found.group(2)), found.group(3) or found.group(4), found.group(4) is not None


class OutdatedPanel(QWidget):
    """Settings › Updates, below the update mode: what runs here and has an update (`sandbox-ai outdated --json`) -
    MCP servers whose catalog pins a newer image, instances still on the old one, toolchain lines with a newer
    version, images a rebuild is advised for, the Burp jar; Check now (--refresh: the catalogs read now), Update all…
    (asked first, once: outdated-update - everything listed is taken, each image built again with what the build says
    shown as it comes; then what failed first, each image's result, the starts still on their older image with
    Restart them, and the list read again) and the modes mcp_update_mode / toolchain_update_mode with Set… (asked
    first: outdated-mode). Every command in the background. HOST: the host it starts on - this machine or a host of
    sandbox-ai hosts, chosen above it (CHOOSER), each command run there (`hosts run HOST -- outdated ...`); ONLY:
    those kinds only (--only, e.g. ["image"]: the Images page's Rebuild outdated). While Update all runs: which image
    of how many is built, and the ones that failed so far."""

    def __init__(self, sai, window=None, parent=None, host="local", only=None, chooser=True):
        super().__init__(parent)
        self.sai, self.main_window, self.data, self.only, self.fixed = sai, window, None, list(only or []), host
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.addWidget(plain_label(tr("What runs here: MCP servers, toolchains, images"), role="section"))
        self.hosts = None
        if chooser:
            from .host_choice import HostChooser
            self.hosts = HostChooser(sai, tooltip=tr("Whose: this machine, or a host of sandbox-ai hosts"))
            self.hosts.set_host(host)
            self.hosts.changed.connect(lambda _host: self.host_changed())
            layout.addWidget(self.hosts)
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
        self.update_button.setToolTip(safe_tooltip(tr("Take everything listed now: MCP servers, toolchains, the Burp "
                                                      "jar, and each image built again (sandbox-ai outdated "
                                                      "--update)")))
        self.update_button.clicked.connect(lambda _=False: self.update_all())
        for button in (self.check_button, self.update_button):
            buttons.addWidget(button)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.task = Task(output=True)  # what the builds say, as it comes; Cancel
        self.task._fed.connect(self.fed)
        self.progress = plain_label(selectable=True)  # image i of n: which one; the ones failed so far
        self.progress.setWordWrap(True)
        self.progress.hide()
        layout.addWidget(self.progress)
        layout.addWidget(self.task)
        self.failed = plain_label(role="notice-error", selectable=True)  # what failed: first, as an error
        self.failed.setWordWrap(True)
        self.failed.hide()
        layout.addWidget(self.failed)
        from .update_offer import UpdateButton
        self.update_offer = UpdateButton(self, then=self.refresh)  # its sandbox-ai too old for this: updated here
        layout.addWidget(self.update_offer)
        self.status = plain_label(role="secondary", selectable=True)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.pending, self.take_asked = [], False
        self.restart_label = plain_label(selectable=True)
        self.restart_label.setWordWrap(True)
        self.restart_label.hide()
        layout.addWidget(self.restart_label)
        restart = QHBoxLayout()
        self.restart_button = QPushButton(tr("Restart them"))
        self.restart_button.clicked.connect(lambda _=False: self.restart())
        self.restart_button.hide()
        restart.addWidget(self.restart_button)
        restart.addStretch()
        layout.addLayout(restart)
        self.show_data(None)
        self.refresh()

    def buttons(self):
        return [self.set_button, self.check_button, self.update_button, *([self.hosts.box] if self.hosts else [])]

    def host(self):
        return (self.hosts.host() if self.hosts is not None else self.fixed) or "local"

    def where(self):
        """The host and kinds each command is given (only= only when there are: an older SandboxAI has none)."""
        return {"host": self.host(), **({"only": list(self.only)} if self.only else {})}

    def host_changed(self):
        if self.task.running:
            return
        self.show_data(None)
        self.state.setText(tr("Reading…"))
        for label in (self.failed, self.restart_label, self.restart_button, self.progress):
            label.hide()
        self.status.setText("")
        self.refresh()

    def refresh(self):
        host, where = self.host(), self.where()
        background(lambda: self.sai.outdated(**where), owner=self, timeout=200 if host == "local" else 400,
                   what="outdated --json", done=lambda result, error: self.read(result, error, host))

    def too_old_there(self, error, host):
        """ERROR as HostTooOld when HOST's sandbox-ai has no `outdated` at all (its usage said "invalid choice")."""
        if error is not None and host not in (None, "local") and "invalid choice" in str(error):
            return backend.HostTooOld(host, ("outdated",), ["--json"])
        return error

    def read(self, result, error, host=None):
        if host is not None and host != self.host():
            return  # another host is chosen by now: its own read comes
        error = self.too_old_there(error, host)
        self.update_offer.show_found(backend.too_old_said(str(error)) if error is not None else None,
                                     str(error) if error is not None else None)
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
        self.update_button.setEnabled(bool(self.data["items"]) and not self.task.running)
        if self.data.get("running") and runs().running(self.host()) is None and not self.task.running:
            # an update runs there that no window of this app runs (a terminal's, the web page's, this app's before
            # it was started again): followed here, with its progress and its result
            self.follow_running()
        elif self.take_asked:  # the window's question was answered with yes (take_when_read): taken now, not asked twice
            self.take_asked = False
            self.update_all(asked=True)
        elif getattr(self, "ask_when_read", False):  # opened to take them (open_outdated ASK): the one question now
            self.ask_when_read = False
            if self.data["items"]:
                self.update_all()
            else:
                self.status.setText(tr("Nothing to take."))

    def check_now(self):
        self.status.setText(tr("Reading the catalogs…"))
        where = self.where()
        background(lambda: self.sai.outdated(refresh=True, **where), owner=self, source=self.buttons(), timeout=1200,
                   what="outdated --refresh", done=lambda result, error: self.checked(result, error))

    def checked(self, result, error):
        if error is not None:
            self.status.setText(printable_text(error)[-500:])
            return
        self.status.setText(tr("Checked."))
        self.show_data(result)
        if self.main_window is not None and hasattr(self.main_window, "outdated_found") and self.host() == "local":
            self.main_window.outdated_found(result)

    def take_when_read(self):
        """Take everything listed once it is read, without the question: the window asked it already (mode ask)."""
        if self.data is None:
            self.take_asked = True
        else:
            self.update_all(asked=True)

    def update_all(self, asked=False):
        items = list((self.data or {}).get("items") or [])
        if not items or self.task.running:
            return
        host, where = self.host(), self.where()
        other = runs().running(host)
        if other is not None and other is not self:
            # (one Update all per host: the Hosts page's and the Images page's Rebuild outdated alike - never two
            # runs side by side; the one that runs is shown instead)
            self.status.setText(tr("An update of what runs on this machine is running already: its window is shown.")
                                if host == "local" else
                                tr("An update of what runs on {host} is running already: its window is shown.",
                                   host=printable(host)))
            show_window(other)
            return
        question = update_question(items) if host == "local" else \
            tr("On {host}:", host=printable(host)) + " " + update_question(items)
        if not asked and not ask_first(self, "outdated-update", tr("Update all"), question, tr("Update")):
            return
        self.failed.hide()
        self.restart_label.hide()
        self.restart_button.hide()
        self.status.setText("")
        self.steps, self.failed_so_far = {}, []
        self.progress.setText("")
        self.progress.hide()
        if self.task.call_watched(self.sai, lambda: self.sai.outdated_update(**where),
                                  lambda result, error: self.updated(result, error, host), tr("Updating…"),
                                  source=self.buttons(), errors_only=True):
            runs().begin(host, self)

    def follow_running(self):
        follow = getattr(self.sai, "outdated_follow", None)
        if follow is None:
            return
        host, where = self.host(), self.where()
        self.ask_when_read = self.take_asked = False
        self.failed.hide()
        self.status.setText("")
        self.steps, self.failed_so_far = {}, []
        self.progress.setText(printable_text(self.data["running"].get("line") or ""))
        self.progress.setVisible(bool(self.progress.text()))
        if self.task.call_watched(self.sai, lambda: follow(**where),
                                  lambda result, error: self.updated(result, error, host), tr("Updating…"),
                                  source=self.buttons(), errors_only=True):
            runs().begin(host, self)

    def fed(self, text):
        """What the update says, as it comes: "Image 3 of 14: codex" and the ones that failed so far."""
        steps = getattr(self, "steps", None)
        if steps is None:
            return
        for line in str(text).splitlines():
            found = progress_of(line)
            if found is None:
                continue
            number, total, name, built = found
            for before in [n for n, (_name, done) in steps.items() if n < number and not done]:
                self.failed_so_far.append(steps.pop(before)[0])  # the next one began: that one did not build
            steps[number] = (name, built)
            text = tr("Image {number} of {total}: {name}", number=number, total=total, name=printable(name)) + (
                " - " + tr("built") if built else "")
            if self.failed_so_far:
                text = tr("Failed so far: {list}", list=", ".join(printable(n) for n in self.failed_so_far)) + \
                    "\n" + text
            self.progress.setText(text)
            self.progress.show()
            runs().say(self.host(), tr("Updating… image {number} of {total}: {name}", number=number, total=total,
                                       name=printable(name)))

    def updated(self, result, error, host="local"):
        self.steps = None
        self.progress.hide()
        error = self.too_old_there(error, host)
        if error is not None or not isinstance(result, tuple):
            self.update_offer.show_found(backend.too_old_said(str(error)), str(error))
            if self.task.cancelled:
                self.status.setText(tr("Cancelled."))
                runs().end(host, self, tr("Cancelled."))
                knows = getattr(self.sai, "knows_outdated_follow", None)
                if knows is not None:  # (it ran in the background there: Cancel ends it, not only its following)
                    background(lambda: knows(host) and self.sai.outdated_stop(host), owner=self,
                               what="outdated --stop", done=lambda _result, stop_error: self.stop_failed(stop_error))
            else:
                self.failed.setText(tr("Failed: {list}", list=printable_text(str(error))[-1500:]))
                self.failed.show()
                runs().end(host, self, self.failed.text(), failed=True)
            self.refresh()
            return
        data, errors = result
        if errors:
            self.failed.setText(tr("Failed: {list}", list=printable_text("; ".join(errors))[-1500:]))
            self.failed.show()
        done = data.get("done") or {"images": [], "running": []}
        built = [row["name"] for row in done["images"] if row["status"] == "updated"]
        self.status.setText(tr("Built again: {list}", list=", ".join(printable(name) for name in built)) if built
                            else "" if errors else tr("Done."))
        runs().end(host, self, self.failed.text() if errors else self.status.text(), failed=bool(errors))
        self.pending = [{"name": row["name"], "kind": row["kind"], "host": host} for row in done["running"]
                        if row["restartable"]]
        fixed = [row["name"] for row in done["running"] if not row["restartable"]]
        lines = [*([tr("Still on their older image until restarted: {list}",
                       list=", ".join(printable(e["name"]) for e in self.pending))] if self.pending else []),
                 *([tr("On their older image until they end: {list}",
                       list=", ".join(printable(name) for name in fixed))] if fixed else [])]
        self.restart_label.setText("\n".join(lines))
        self.restart_label.setVisible(bool(lines))
        self.restart_button.setVisible(bool(self.pending))
        self.show_data(data)
        self.refresh()
        if self.main_window is not None and hasattr(self.main_window, "outdated_found") and host == "local":
            self.main_window.outdated_found(data)

    def stop_failed(self, error):
        if error is not None:
            self.failed.setText(tr("Failed: {list}", list=printable_text(str(error))[-1500:]))
            self.failed.show()

    def restart(self):
        pending, self.pending = self.pending, []
        self.restart_button.hide()
        from . import update_restart
        update_restart.restart(self, self.sai, pending, self.restart_label, source=self.buttons())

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

        host, where = self.host(), self.where()

        def work():
            for category, mode in changed.items():
                self.sai.set_outdated_mode(category, mode, **({"host": host} if host != "local" else {}))
            return self.sai.outdated(**where)
        background(work, owner=self, work=True, source=self.buttons(), timeout=300, what="defaults set",
                   done=lambda result, error: self.modes_set(result, error))

    def modes_set(self, result, error):
        if error is not None:
            warn(self, tr("Update mode"), printable_text(error))
            self.status.setText(tr("Not done."))
            return
        self.status.setText(tr("Saved."))
        self.show_data(result)


class OutdatedRuns(QObject):
    """The runs of Update all (`outdated --update`), at most one per host, whoever started it (the Hosts page's
    window, the Images page's Rebuild outdated): which panel runs it, what it says now ("Updating… image 3 of 14:
    codex"), how it ended - so a window closed meanwhile is found again with its run (open_outdated), the Hosts page's
    row and the window's status bar show it, and a failure that ends while the window is closed is said as a warning
    (quiet on success: the row shows the result a while). CHANGED(host): one of it changed."""
    changed = Signal(str)
    SHOWN_FOR = 60.0  # seconds the row shows how a run ended

    def __init__(self):
        super().__init__()
        self.panels, self.lines, self.ended = {}, {}, {}

    def running(self, host):
        panel = self.panels.get(host or "local")
        return panel if panel is not None and alive(panel) and panel.task.running else None

    def any_running(self):
        return [host for host in list(self.panels) if self.running(host) is not None]

    def begin(self, host, panel):
        self.panels[host], self.lines[host] = panel, tr("Updating…")
        self.ended.pop(host, None)
        self.changed.emit(host)

    def say(self, host, text):
        if self.panels.get(host) is not None:
            self.lines[host] = str(text)
            self.changed.emit(host)

    def end(self, host, panel, line, failed=False):
        if self.panels.get(host) is not panel:
            return
        self.panels.pop(host, None)
        self.lines.pop(host, None)
        self.ended[host] = (time.monotonic(), str(line or tr("Done.")), failed)
        self.changed.emit(host)
        window = panel.window() if alive(panel) else None
        if failed and not (alive(window) and window.isVisible()):
            # (it ended while its window was closed: the problem is said all the same - errors always)
            owner = window.parentWidget() if alive(window) else None
            warn(owner, tr("Update all"), (tr("On {host}:", host=printable(host)) + " " if host != "local" else "")
                 + str(line), modal=False)
        QTimer.singleShot(int(self.SHOWN_FOR * 1000) + 50, lambda: self.changed.emit(host))

    def line(self, host):
        """What host HOST's row shows of a run: its progress while it runs, how it ended for SHOWN_FOR seconds; None."""
        if self.running(host) is not None:
            return self.lines.get(host) or tr("Updating…")
        ended = self.ended.get(host)
        if ended is not None and time.monotonic() - ended[0] < self.SHOWN_FOR:
            return ended[1]
        return None

    def failed(self, host):
        ended = self.ended.get(host)
        return bool(ended and ended[2] and self.line(host) is not None and self.running(host) is None)


_runs = []


def runs():
    if not _runs:
        _runs.append(OutdatedRuns())
    return _runs[0]


DIALOGS = {}  # (host, kinds): the OutdatedDialog of it - opened again, never made anew while it is there


def alive(widget):
    if widget is None:
        return False
    try:
        widget.objectName()
    except RuntimeError:
        return False
    return True


def show_window(panel):
    """The window PANEL is in, shown and raised (out of the status bar's indicator, where it went when closed)."""
    window = panel.window()
    from . import minimized
    if window in minimized.windows().minimized:
        minimized.windows().restore(window)
        return window
    window.show()
    window.raise_()
    window.activateWindow()
    return window


class OutdatedDialog(QDialog):
    """What runs on HOST and has an update, in a window of its own (OutdatedPanel for HOST, ONLY): the Hosts page's
    Update what runs there…, the Images page's Rebuild outdated (N)…. It blocks nothing; closed, a run goes on, and
    opened again it is the same window with that run (open_outdated)."""

    def __init__(self, sai, host, only=None, parent=None, ask=False):
        super().__init__(parent)
        self.host, self.base_title = host, (tr("What runs on {host}", host=printable(host)) if host != "local" else
                                            tr("What runs here"))
        self.setWindowTitle(self.base_title)
        self.setModal(False)
        # (its title carries what its run does now: the status bar's indicator lists it by it while it is closed)
        runs().changed.connect(self.run_changed)
        layout = QVBoxLayout(self)
        # (its host is the one it was opened for - the title names it, open_outdated finds it by it: no chooser)
        self.panel = OutdatedPanel(sai, window=None, parent=self, host=host, only=only, chooser=False)
        self.panel.ask_when_read = ask
        layout.addWidget(self.panel)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.close)
        layout.addWidget(close)
        self.resize(720, 520)

    # (a long-running window: closed - its [x], Close, Escape - while Update all runs, it goes into the indicator at
    # the right of the main window's status bar, quietly: the run goes on, a click there shows it again - minimized.py)
    MINIMIZABLE = True

    @property
    def running(self):
        return alive(self.panel) and self.panel.task.running

    def run_changed(self, host):
        if host != self.host or not alive(self.panel):
            return
        line = runs().line(host) if runs().running(host) is self.panel else None
        self.setWindowTitle(f"{self.base_title} – {line}" if line else self.base_title)

    def minimized(self):
        if not self.running:
            return False
        from . import minimized
        minimized.windows().minimize(self)
        return True

    def closeEvent(self, event):
        if self.minimized():
            event.ignore()
            return
        super().closeEvent(event)

    def reject(self):
        if not self.minimized():
            super().reject()


def open_outdated(parent, sai, host, only=None, ask=False, show=True):
    """OutdatedDialog for HOST (ASK: Update all's one question, with its plan, once it is read). The dialog: the one
    whose Update all runs on HOST now (whichever kinds it shows), else the one of HOST and ONLY opened before (read
    again), else a new one - closing a window never ends its run, and opening it again shows that run (user report
    2026-12-29: it looked as if no update had been started)."""
    host = host or "local"
    running = runs().running(host)
    if running is not None:
        dialog = running.window()
        if show:
            show_window(running)
        return dialog
    key = (host, tuple(only or ()))
    dialog = DIALOGS.get(key)
    if dialog is not None and alive(dialog):
        if ask:
            dialog.panel.ask_when_read = True
        dialog.panel.refresh()
    else:
        dialog = OutdatedDialog(sai, host, only=only, parent=parent, ask=ask)
        DIALOGS[key] = dialog
    if show:
        show_window(dialog.panel)
    return dialog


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

