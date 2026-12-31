"""The Images page: the agent images and your variants of them (sandbox-ai images), what is in them, and an
editor for their extensions - package lists, files and a Containerfile fragment with syntax highlighting,
line numbers and the validator's findings inline, and a preview of the final Containerfile.

Reading and validating use sandbox-ai's own images module (loaded from its installation); every change goes
through `sandbox-ai images extend|new|remove|recipe`, every build through `sandbox-ai build` in a terminal. The app
never writes an extension itself.

The host chooser at the top shows and changes the images of this machine or of a host of `sandbox-ai hosts` (over
SSH: `sandbox-ai hosts run HOST -- images ...`, the fragment on standard input there too; a build in a terminal tab
with ssh -tt). A file added to an extension is then a path on that host."""
from __future__ import annotations

import json
import os
import re

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout,
    QLineEdit, QListWidget, QListWidgetItem, QMenu, QPushButton, QSplitter, QTabWidget,
    QVBoxLayout, QWidget,
)

from . import l10n
from . import applog, image_changes, said_fix
from . import code_editor, package_search, registry_browser, theme, widgets
from .files import printable, printable_text
from .host_choice import on_host
from .i18n import tr
from .short_notices import short_notice
from .widgets import (
    AsyncCommand, Task, ask_first, button, confirm, explanation, fill, inform, plain_label, safe_tooltip,
    select_keys, selected_keys, set_enabled, show_text, table, warn,
)

KINDS = ("apt", "npm", "pip")
# Every Containerfile instruction (the validator decides which an extension may use).
LOCAL = "local"
PIN_EXAMPLE = "2.1.0"  # the same in every language
UV_EXAMPLE = "0.9.5"
MEDIA = "media"  # the recipes of sandbox-ai images recipe offered here (Tor needs none: its container carries it)
ANDROID, ANDROID_DEV = "android", "android-dev"  # (android-dev: the image of the preset android-development)
INSTRUCTIONS = ("ADD", "ARG", "CMD", "COPY", "ENTRYPOINT", "ENV", "EXPOSE", "FROM", "HEALTHCHECK", "LABEL",
                "MAINTAINER", "ONBUILD", "RUN", "SHELL", "STOPSIGNAL", "USER", "VOLUME", "WORKDIR")


# The page looks again by itself (LIVE-2: it showed the images of two hours before): each time it is shown, once a
# command of the app that changes images ended (image_changes), and while it is shown every TICK_SECONDS (this
# machine; another host over SSH: every HOST_TICK_SECONDS) - a build by the CLI outside the app says nothing.
TICK_SECONDS, HOST_TICK_SECONDS = 60, 300


def outdated_count(entries):
    """How many of ENTRIES are built and want a rebuild (changed, a new base, this sandbox-ai's version)."""
    return sum(1 for e in entries if e.get("present") and e.get("status") in ("outdated", "base-changed", "rebuild"))


def rebuild_text(count):
    return tr("Rebuild outdated ({count})…", count=count)


def status_text(entry):
    """The extension column of an image: whether it is current with its extension."""
    if not entry.get("extended") and entry.get("status") in (None, "current"):
        return tr("no extension")
    return {"current": tr("current"), "outdated": tr("changed: rebuild"), "base-changed": tr("new base: rebuild"),
            "rebuild": tr("sandbox-ai's Containerfile changed: rebuild"),
            "invalid": tr("has errors"), "not-built": tr("not built")}.get(entry.get("status"),
                                                                         printable(entry.get("status") or ""))


def status_color(entry):
    return {"current": None, "outdated": "warn", "base-changed": "warn", "rebuild": "warn", "invalid": "bad",
            "not-built": "warn"}.get(entry.get("status"), None)


def image_entries(document):
    """The rows of `sandbox-ai images --json` as dicts with printable texts; an older sandbox-ai without
    variants or extensions gives one row per agent."""
    entries = []
    for image in document if isinstance(document, list) else []:
        if not isinstance(image, dict):
            continue
        size = image.get("size") or 0
        agent = printable(image.get("agent", ""))
        entries.append({
            "target": printable(image.get("target") or agent), "agent": agent, "variant": bool(image.get("variant")),
            "present": bool(image.get("present")), "version": printable(image.get("agent_version") or ""),
            "created": printable(str(image.get("created") or "").replace("T", " ")),
            "size": f"{l10n.decimal(size / 1e9, 2)} GB" if isinstance(size, (int, float)) and size else "",
            "image": printable(image.get("image", "")), "extended": bool(image.get("extended")),
            "base_image": printable(image["base_image"]) if isinstance(image.get("base_image"), str) else None,
            "status": image.get("status") if isinstance(image.get("status"), str) else None})
    return entries


# -- the editor's parts --


def said_end(err, out, limit=300):
    """The end of what a failed command said (ERR, else OUT: its last LIMIT characters) for a status line - with its
    fix block whole after it, never cut off (dead-end round R08: a block longer than LIMIT lost its head, and the line
    said "not done for you - it needs root" with nothing to press); the line shows the block as its button."""
    text = (err or out or "").strip()
    return said_fix.inside(text, -limit) + said_fix.block_after(text)

class ContainerfileHighlighter(QSyntaxHighlighter):
    """Containerfile syntax: instructions, comments, strings, variables, options and line continuations, in
    the theme's colours (refreshed when the theme changes)."""

    KEYWORD = re.compile(r"^\s*([A-Za-z]+)\b")
    STRING = re.compile(r"\"(?:[^\"\\]|\\.)*\"?|'[^']*'?")
    VARIABLE = re.compile(r"\$(?:\{[A-Za-z_][A-Za-z0-9_]*(?::?[-+?][^}]*)?\}|[A-Za-z_][A-Za-z0-9_]*)")
    OPTION = re.compile(r"(?<=\s)--[a-z][a-z-]*(?:=\S*)?")

    def __init__(self, document):
        super().__init__(document)
        self.restyle(rehighlight=False)

    def restyle(self, rehighlight=True):
        c = theme.colors()

        def form(color, bold=False, italic=False):
            result = QTextCharFormat()
            result.setForeground(QColor(color))
            if bold:
                result.setFontWeight(QFont.Weight.Bold)
            result.setFontItalic(italic)
            return result
        self.formats = {"keyword": form(c["accent"], bold=True), "comment": form(c["secondary"], italic=True),
                        "string": form(theme.color("ok")), "variable": form(theme.color("warn")),
                        "option": form(c["title"], italic=True), "continuation": form(c["secondary"], bold=True)}
        if rehighlight:
            self.rehighlight()

    def highlightBlock(self, text):  # noqa: N802
        continued = self.previousBlockState() == 1
        stripped = text.strip()
        if stripped.startswith("#"):
            self.setFormat(0, len(text), self.formats["comment"])
            self.setCurrentBlockState(1 if continued else 0)
            return
        if not continued:
            match = self.KEYWORD.match(text)
            if match and match.group(1).upper() in INSTRUCTIONS:
                self.setFormat(match.start(1), len(match.group(1)), self.formats["keyword"])
        for name, pattern in (("option", self.OPTION), ("variable", self.VARIABLE), ("string", self.STRING)):
            for match in pattern.finditer(text):
                self.setFormat(match.start(), match.end() - match.start(), self.formats[name])
        for match in self.STRING.finditer(text):  # variables inside double quotes stay visible
            if match.group(0).startswith('"'):
                for inner in self.VARIABLE.finditer(match.group(0)):
                    self.setFormat(match.start() + inner.start(), len(inner.group(0)), self.formats["variable"])
        if text.rstrip().endswith("\\"):
            self.setFormat(len(text.rstrip()) - 1, 1, self.formats["continuation"])
            self.setCurrentBlockState(1)
        else:
            self.setCurrentBlockState(1 if continued and not stripped else 0)


class CodeEditor(code_editor.CodeEditor):
    """The Containerfile fragment's editor: highlighted as a Containerfile, a finding in sandbox-ai's words."""

    HIGHLIGHTER = ContainerfileHighlighter

    def finding_tip(self, item):
        return finding_text(item)


def severity_text(item):
    return tr("error") if item.get("severity") == "error" else tr("warning")


def finding_text(item):
    """One finding in plain words (sandbox-ai's message, in English, escaped)."""
    where = {"apt": tr("Debian packages"), "npm": tr("npm packages"), "pip": tr("Python tools"),
             "files": tr("Files")}.get(item.get("where"))
    place = tr("line {line}", line=item["line"]) if item.get("line") else where or ""
    text = f" ({printable(item['text'])})" if item.get("text") else ""
    return f"{place} · {severity_text(item)}{text}: {printable(item.get('message', ''))}"


class PackageList(QWidget):
    """One package list of an extension: search, add with validation, remove."""
    changed = Signal()

    def __init__(self, kind, page):
        super().__init__()
        self.kind, self.page = kind, page
        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("search the list"))
        self.search.setAccessibleName(tr("search the list"))
        self.search.textChanged.connect(self.apply_filter)
        layout.addWidget(self.search)
        self.list = QListWidget()
        self.list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.list.setAccessibleName({"apt": tr("Debian packages"), "npm": tr("npm packages"),
                                     "pip": tr("Python tools")}[kind])
        layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.entry = QLineEdit()
        self.entry.setPlaceholderText({"apt": tr("Debian package, e.g. build-essential or jq=1.6-2.1"),
                                       "npm": tr("npm package, e.g. typescript or @scope/name@1.2"),
                                       "pip": tr("Python tool, e.g. ruff or ruff==0.6.9")}[kind])
        self.entry.setAccessibleName(tr("Package to add"))
        self.entry.textChanged.connect(self.check_entry)
        self.entry.returnPressed.connect(self.add)
        self.add_button = button(tr("Add"), tr("Add it to the list (saved with Save)"), self.add)
        self.remove_button = button(tr("Remove"), tr("Remove the selected packages from the list"), self.remove)
        row.addWidget(self.entry, 1)
        row.addWidget(self.add_button)
        row.addWidget(self.remove_button)
        layout.addLayout(row)
        widgets.list_menu(self.list, lambda: [self.remove_button])
        self.problem = plain_label(role="notice-error", selectable=True)
        self.problem.hide()
        layout.addWidget(self.problem)
        self.add_button.setEnabled(False)
        self.browser = package_search.browser_for(self)  # find packages: search, results, Add (package_search.py)
        layout.addWidget(self.browser, 1)

    def add_value(self, value):
        """VALUE (a name the search found) added as typed in, checked the same way."""
        self.entry.setText(value)
        self.add()

    def values(self):
        return [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]

    def set_values(self, values):
        self.list.clear()
        for value in values:
            item = QListWidgetItem(printable(value))
            item.setData(Qt.ItemDataRole.UserRole, value)
            self.list.addItem(item)
        self.apply_filter()

    def apply_filter(self):
        text = self.search.text().strip().lower()
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(bool(text) and text not in item.text().lower())

    def check_entry(self):
        """The reason the typed package would be refused, shown at once; None if it is fine."""
        value = self.entry.text().strip()
        module = self.page.module()
        reason = module.check_package(self.kind, value, self.page.agent_name) if value and module else None
        self.problem.setText(printable_text(reason) if reason else "")
        self.problem.setVisible(bool(reason))
        self.add_button.setEnabled(bool(value) and not reason)
        return reason

    def add(self):
        value = self.entry.text().strip()
        module = self.page.module()
        if not value or module is None or self.check_entry():
            return
        name = module.package_name(self.kind, value)
        kept = [v for v in self.values() if module.package_name(self.kind, v) != name]
        self.set_values(kept + [value])
        self.entry.clear()
        self.changed.emit()

    def remove(self):
        chosen = {item.data(Qt.ItemDataRole.UserRole) for item in self.list.selectedItems()}
        if chosen:
            self.set_values([v for v in self.values() if v not in chosen])
            self.changed.emit()


def keep_draft(dialog, key, names):
    """What was typed in DIALOG's fields NAMES and not sent (Cancel, a refusal) filled in again when it opens for the
    same KEY (drafts.py); KEY, for drafts.drop once sandbox-ai took it. A box that replaces an image, lets a build
    reach the network or vouches for an agent-written file is never among NAMES: chosen anew each time."""
    from . import drafts
    dialog.draft = drafts.Draft(dialog, key, {name: getattr(dialog, name) for name in names})
    return key


def drop_draft(key, status):
    if key is not None and status == 0:
        from . import drafts
        drafts.drop(key)


class FileTargetDialog(QDialog):
    """Where a file goes in the image, and its mode."""

    def __init__(self, parent, source):
        super().__init__(parent)
        self.setWindowTitle(tr("Add a file to the image"))
        layout = QFormLayout(self)
        layout.addRow(tr("File"), plain_label(printable(source)))
        self.target = QLineEdit("/usr/local/bin/" + os.path.basename(source))
        self.mode = QComboBox()
        self.mode.addItems(["0644", "0755", "0600", "0700"])
        self.mode.setEditable(True)
        layout.addRow(tr("Path in the image"), self.target)
        layout.addRow(tr("Mode"), self.mode)
        buttons = QDialogButtonBox()
        buttons.addButton(tr("Add"), QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)


class BuildDialog(QDialog):
    """`sandbox-ai build` with its options: only the extension layer, a pinned agent version, uv and Node.js."""

    def __init__(self, parent, target):
        super().__init__(parent)
        self.setWindowTitle(tr("Build {name}", name=printable(target)))
        layout = QFormLayout(self)
        self.extension_only = QCheckBox(tr("Only the extension layers, on the existing base image"))
        self.pin = QLineEdit()
        self.pin.setPlaceholderText(tr("newest; e.g. {example}", example=PIN_EXAMPLE))
        self.pin.setToolTip(tr("Install exactly this agent version (one agent only)"))
        self.uv = QLineEdit()
        self.uv.setPlaceholderText(tr("newest; e.g. {example}", example=UV_EXAMPLE))
        self.node = QLineEdit()
        self.node.setPlaceholderText(tr("the current LTS; a tag or an @sha256 digest"))
        layout.addRow("", self.extension_only)
        layout.addRow(tr("Agent version"), self.pin)
        layout.addRow(tr("uv image tag"), self.uv)
        layout.addRow(tr("Node.js image"), self.node)
        buttons = QDialogButtonBox()
        buttons.addButton(tr("Build"), QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def options(self):
        return {"extension_only": self.extension_only.isChecked(), "pin": self.pin.text().strip() or None,
                "uv": self.uv.text().strip() or None, "node": self.node.text().strip() or None}


class RecipeDialog(QDialog):
    """`sandbox-ai images recipe RECIPE --from AGENT [--as NAME]` (media, android, android-dev): a variant with a
    ready extension."""

    def __init__(self, parent, agents, agent):
        super().__init__(parent)
        self.setWindowTitle(tr("Variant from a recipe"))
        layout = QFormLayout(self)
        self.recipe = QComboBox()
        for key, label in ((MEDIA, tr("media: sound, video and speech (ffmpeg, PulseAudio, SoX, espeak-ng, Piper)")),
                           (ANDROID, tr("android: Android debugging (adb, apktool, smali, jadx, Frida)")),
                           (ANDROID_DEV, tr("android-dev: Android development (everything of android, the SDK for "
                                            "API 37, 36 and 35, NDK, emulator, Gradle, Kotlin; about 4.1 GB; building "
                                            "it accepts Google's Android SDK licence)"))):
            self.recipe.addItem(label, key)
        self.agent = QComboBox()
        for name in agents:
            self.agent.addItem(name, name)
        self.agent.setCurrentIndex(max(0, self.agent.findData(agent)))
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr("the recipe's name"))
        layout.addRow(tr("Recipe"), self.recipe)
        layout.addRow(tr("Agent"), self.agent)
        layout.addRow(tr("Variant's name"), self.name)
        buttons = QDialogButtonBox()
        buttons.addButton(tr("Create"), QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)


class NewVariantDialog(QDialog):
    def __init__(self, parent, agents, agent, valid, bases=()):
        super().__init__(parent)
        self.setWindowTitle(tr("New variant"))
        self.valid = valid
        layout = QFormLayout(self)
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr("e.g. gpu or web"))
        self.agent = QComboBox()
        for name in agents:
            self.agent.addItem(name, name)
        self.agent.setCurrentIndex(max(0, self.agent.findData(agent)))
        self.copy = QCheckBox(tr("Start from the agent's extension"))
        self.copy.setChecked(True)
        layout.addRow(tr("Name"), self.name)
        layout.addRow(tr("Agent"), self.agent)
        layout.addRow("", self.copy)
        # A base image of yours (sandbox-ai images new NAME --base IMAGE): those that can be one (Debian 12) to choose,
        # any other name typed (sandbox-ai says why it cannot be one); none yet: where one is added.
        self.base = QComboBox()
        self.base.setEditable(True)
        self.base.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.base.lineEdit().setPlaceholderText(tr("the agent's own base, or one of your images"))
        self.base.setCompleter(None)  # (never completed to an entry's words: "None yet", "(your image, UNCHECKED)")
        self.base.setAccessibleName(tr("Base image"))
        self.base.addItem(tr("the agent's own base (sandbox-ai's image)"), "")
        for entry in bases:
            index = self.base.count()
            if entry.get("base_problem"):
                self.base.addItem(tr("{name} (cannot be a base)", name=entry["name"]), "")
                widgets.set_row_enabled(self.base, index, False)
                # (the reason names the image's own os-release, which whoever built the image chose)
                self.base.setItemData(index, safe_tooltip(entry["base_problem"]), Qt.ItemDataRole.ToolTipRole)
            else:
                self.base.addItem(tr("{name} (your image, UNCHECKED)", name=entry["name"]), entry["name"])
                self.base.setItemData(index, unchecked_text(), Qt.ItemDataRole.ToolTipRole)
        if not bases:  # none yet: where one is added (greyed)
            self.base.addItem(tr("None yet - Your images (this page) adds one"), "")
            widgets.set_row_enabled(self.base, self.base.count() - 1, False)
        self.base.setCurrentIndex(0)
        self.base_note = plain_label(role="notice-error")
        self.base.currentIndexChanged.connect(self.check)
        self.base.editTextChanged.connect(self.check)
        layout.addRow(tr("Base image"), self.base)
        layout.addRow(self.base_note)
        self.problem = plain_label(role="notice-error", selectable=True)
        layout.addRow(self.problem)
        buttons = QDialogButtonBox()
        self.ok = buttons.addButton(tr("Create"), QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)
        self.name.textChanged.connect(self.check)
        self.check()

    def check(self):
        name = self.name.text().strip()
        good = self.valid(name)
        self.problem.setText("" if good or not name else
                             tr("Lower-case letters, digits, '.', '_' and '-', up to 30 characters; not an agent's name."))
        self.base_note.setText(tr("The sandbox's own supervisor (firewall, connection proxy, approvals) runs from this "
                                  "image's programs: choose only an image you trust as much as sandbox-ai's own. The "
                                  "security modes high and paranoid refuse it.") if self.base_name() else "")
        # (what is missing on the button itself: greyed with nothing said - audit r6 F14)
        set_enabled(self.ok, good, self.problem.text() or tr("Choose a name first."))

    def base_name(self):
        """The base chosen: one of your images by its entry, a name typed, or "" (the agent's own base)."""
        index = self.base.currentIndex()
        if index >= 0 and self.base.currentText() == self.base.itemText(index):
            return self.base.itemData(index) or ""
        return self.base.currentText().strip()


# -- your own images: from a registry or your own Containerfile (sandbox-ai images pull|build-image|list|remove) --

# As sandbox-ai images takes a name (images.taggable): part of an image name Podman can tag, up to 30 characters.
IMAGE_NAME = re.compile(r"(?=.{1,30}$)[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*")
IMAGE_REFERENCE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:@-]{0,510}")


def user_image_entries(document):
    """The rows of `sandbox-ai images list --json` (your images) with printable texts."""
    entries = []
    for row in document if isinstance(document, list) else []:
        if not isinstance(row, dict) or not isinstance(row.get("name"), str):
            continue
        release = row.get("os") if isinstance(row.get("os"), dict) else {}
        ports = [str(p) for p in row.get("ports") or [] if isinstance(p, int)]
        entries.append({
            "name": printable(row["name"]), "kind": "pulled" if row.get("kind") == "pulled" else "built",
            "image": printable(row.get("image") or ""), "source": printable(row.get("ref") or row.get("containerfile")
                                                                              or ""),
            "id": printable(str(row.get("id") or "").removeprefix("sha256:")[:12]),
            "user": printable(row.get("user") or ""), "ports": ", ".join(ports),
            "system": printable(release.get("PRETTY_NAME") or release.get("ID") or ""),
            "used_by": [printable(v) for v in row.get("used_by") or [] if isinstance(v, str)],
            "unchecked": row.get("unchecked", True) is not False, "present": row.get("present"),
            "base_problem": printable(row["base_problem"]) if isinstance(row.get("base_problem"), str) else None})
    return entries


def unchecked_text():
    return tr("UNCHECKED: nobody reviewed this image. It is pinned to what was pulled or built when it was added, "
              "nothing more. A service of it runs behind the sandbox's firewall and proxy like the agent; as a "
              "variant's base it runs the sandbox's own supervisor (firewall, proxy, approvals).")


def default_image_name(reference):
    """A name for the image of REFERENCE: its repository's last part (as sandbox-ai images pull names it)."""
    path = str(reference).partition("@")[0]
    last = path.rsplit("/", 1)[-1]
    last = last.rpartition(":")[0] if ":" in last else last
    name = re.sub(r"[^a-z0-9_.-]", "-", last.lower())[:30].strip("._-")
    return name if IMAGE_NAME.fullmatch(name or "") else ""


class PullDialog(QDialog):
    """`sandbox-ai images pull REFERENCE --as NAME [--replace]`: one of your images from a registry (Docker Hub,
    quay.io, ghcr.io ...), pulled once and pinned by its digest."""

    def __init__(self, parent, taken=()):
        super().__init__(parent)
        self.setWindowTitle(tr("Add an image from a registry"))
        self.taken = set(taken)
        layout = QFormLayout(self)
        self.reference = QLineEdit()
        self.reference.setPlaceholderText(tr("e.g. docker.io/library/redis:7-alpine or quay.io/org/app@sha256:…"))
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr("the repository's last part"))
        self.replace = QCheckBox(tr("Replace an image of this name (pin it anew)"))
        layout.addRow(tr("Image reference"), self.reference)
        layout.addRow(tr("Name"), self.name)
        layout.addRow("", self.replace)
        layout.addRow(plain_label(unchecked_text(), role="notice-error"))
        self.problem = plain_label(role="notice-error", selectable=True)
        layout.addRow(self.problem)
        buttons = QDialogButtonBox()
        self.ok = buttons.addButton(tr("Pull and pin"), QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)
        for widget in (self.reference, self.name):
            widget.textChanged.connect(self.check)
        self.replace.toggled.connect(self.check)
        self.check()

    def chosen_name(self):
        return self.name.text().strip() or default_image_name(self.reference.text().strip())

    def check(self):
        reference, name = self.reference.text().strip(), self.chosen_name()
        problem = ""
        if reference and not IMAGE_REFERENCE.fullmatch(reference):
            problem = tr("Not an image reference.")
        elif name and not IMAGE_NAME.fullmatch(name):
            problem = tr("Lower-case letters, digits, '.', '_' and '-', up to 30 characters; not an agent's name.")
        elif name in self.taken and not self.replace.isChecked():
            problem = tr("You have an image {name} already: choose another name, or replace it.", name=name)
        self.problem.setText(problem)
        set_enabled(self.ok, bool(reference and name) and not problem,
                    problem or (tr("Give the image's reference first.") if not reference else tr("Choose a name first.")))

    def argv(self):
        return ["images", "pull", self.reference.text().strip(), "--as", self.chosen_name(),
                *(["--replace"] if self.replace.isChecked() else []), "--json"]


class BuildImageDialog(QDialog):
    """`sandbox-ai images build-image NAME --file CONTAINERFILE [--context DIR] [--replace] [--build-network]
    [--trust-agent-written]`: one of your images from your own Containerfile, every FROM pulled once and pinned by
    digest. Its RUN steps get no network unless the box for it is ticked (this computer's own, outside the sandbox's
    firewall, VPN and Tor). A Containerfile or context where a sandbox can write (an agent could have changed it - and
    its build runs on this computer) is built only after "I reviewed it" is ticked; that box is shown only then (on
    this machine: WRITABLE(path, what) - sandbox-ai's images.check_location - says so; another host's build says it)."""

    def __init__(self, parent, taken=(), local=True, writable=None, host=LOCAL):
        super().__init__(parent)
        self.setWindowTitle(tr("Add an image from a Containerfile"))
        self.taken, self.local, self.writable = set(taken), local, writable
        self.host = LOCAL if local else host  # whose files: Choose… lists that host's folders (remote_chooser)
        layout = QFormLayout(self)
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr("e.g. tools"))
        self.file = QLineEdit()
        self.file.setPlaceholderText(tr("the Containerfile (a path on the host chosen)"))
        self.context = QLineEdit()
        self.context.setPlaceholderText(tr("the Containerfile's folder"))
        file_row, context_row = QHBoxLayout(), QHBoxLayout()
        file_row.addWidget(self.file, 1)
        context_row.addWidget(self.context, 1)
        if local or host != LOCAL:  # (another host's, unnamed: typed)
            file_row.addWidget(button(tr("Choose…"), tr("Choose the Containerfile"), self.choose_file))
            context_row.addWidget(button(tr("Choose…"), tr("Choose the build context"), self.choose_context))
        self.replace = QCheckBox(tr("Replace an image of this name (build it anew)"))
        self.network = QCheckBox(tr("RUN steps may use this computer's network (outside the sandbox's firewall, VPN "
                                    "and Tor)"))
        self.network.setToolTip(safe_tooltip(build_network_warning()))
        self.network_note = plain_label(build_network_warning(), role="secondary")
        self.agent_note = plain_label(role="notice-error", selectable=True)
        self.trust = QCheckBox(tr("I reviewed this agent-written Containerfile and every file it copies: build it "
                                  "anyway"))
        layout.addRow(tr("Name"), self.name)
        layout.addRow(tr("Containerfile"), file_row)
        layout.addRow(tr("Build context"), context_row)
        layout.addRow("", self.replace)
        layout.addRow("", self.network)
        layout.addRow("", self.network_note)
        layout.addRow(self.agent_note)
        layout.addRow("", self.trust)
        self.form = layout
        layout.addRow(plain_label(unchecked_text(), role="notice-error"))
        self.problem = plain_label(role="notice-error", selectable=True)
        layout.addRow(self.problem)
        buttons = QDialogButtonBox()
        self.ok = buttons.addButton(tr("Build and pin"), QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)
        for widget in (self.name, self.file, self.context):
            widget.textChanged.connect(self.check)
        for box in (self.replace, self.trust):
            box.toggled.connect(self.check)
        self.check()

    def choose_file(self):
        from . import remote_chooser as RC
        path = RC.choose_file(self, self.host, tr("Containerfile"), key="containerfile", start=self.file.text().strip())
        if path:
            self.file.setText(path)

    def choose_context(self):
        from . import remote_chooser as RC
        path = RC.choose_folder(self, self.host, tr("Build context"), key="containerfile-context",
                                start=self.context.text().strip() or self.file.text().strip().rpartition("/")[0])
        if path:
            self.context.setText(path)

    def agent_written(self):
        """Why the Containerfile or the context chosen lies where a sandbox can write ("" when neither does, or when
        it is not known here: another host's)."""
        if self.writable is None or not self.local:
            return ""
        file = self.file.text().strip()
        context = self.context.text().strip() or (os.path.dirname(os.path.abspath(os.path.expanduser(file)))
                                                  if file else "")
        for path, what in ((file, "the Containerfile"), (context, "the build context")):
            if not path:
                continue
            try:
                self.writable(path, what)
            except ValueError as exc:
                return printable_text(str(exc))
            except OSError:
                continue
        return ""

    def check(self):
        name = self.name.text().strip()
        problem = ""
        written = self.agent_written()
        self.agent_note.setText(tr("Written where a sandbox can write: {why}. An agent could have changed it, and its "
                                   "build runs on this computer. Review the Containerfile and every file it copies - "
                                   "or copy them to a folder of your own.", why=written) if written else "")
        for widget in (self.agent_note, self.trust):
            self.form.setRowVisible(widget, bool(written))
        if not written and self.trust.isChecked():
            self.trust.setChecked(False)  # (a review is of the file it was given for)
        if name and not IMAGE_NAME.fullmatch(name):
            problem = tr("Lower-case letters, digits, '.', '_' and '-', up to 30 characters; not an agent's name.")
        elif name in self.taken and not self.replace.isChecked():
            problem = tr("You have an image {name} already: choose another name, or replace it.", name=name)
        self.problem.setText(problem)
        set_enabled(self.ok, bool(name and self.file.text().strip()) and not problem
                    and (not written or self.trust.isChecked()),
                    problem or (tr("Choose a name first.") if not name else tr("Choose the Containerfile first.")
                                if not self.file.text().strip() else tr("Review and trust the file first.")))

    def argv(self):
        context = self.context.text().strip()
        return ["images", "build-image", self.name.text().strip(), "--file", self.file.text().strip(),
                *(["--context", context] if context else []), *(["--replace"] if self.replace.isChecked() else []),
                *(["--build-network"] if self.network.isChecked() else []),
                *(["--trust-agent-written"] if self.trust.isChecked() and self.agent_written() else []),
                "--json"]


def build_network_warning():
    return tr("Off (the default): its RUN steps have no network. On: they reach the network from this computer "
              "directly - not through the sandbox's firewall, proxy, VPN or Tor; a Containerfile written by an agent "
              "could send out what it reads.")


def build_failed_hint(argv, said):
    """What to do about a build-image (ARGV) that failed with SAID: the dialog's box that would have let it."""
    hints = []
    if "--build-network" not in argv and ("had no network" in said or "--build-network" in said):
        hints.append(tr("Its RUN steps had no network: if they need it (packages downloaded), tick “RUN steps may use "
                        "this computer's network” and build again."))
    if "--trust-agent-written" not in argv and "--trust-agent-written" in said:
        hints.append(tr("The Containerfile or its context lies where a sandbox can write: review them, then tick “I "
                        "reviewed this agent-written Containerfile” (shown for such a file) - or copy them to a "
                        "folder of your own."))
    return " ".join(hints)


# -- the page --

class ImagesPage(QWidget):
    """The agent images and variants (sandbox-ai images), their packages, and the editor of their extensions;
    builds run in a terminal."""

    def __init__(self, sai, terminal):
        super().__init__()
        self.sai, self.terminal, self.loaded = sai, terminal, False
        from .host_choice import HostChooser
        self.hosts = HostChooser(sai, tr("The images of this machine, or of a host (over SSH)"))
        self.hosts.changed.connect(lambda _host: self.host_changed())
        self.entries, self.rows, self.package_list, self.packages_for = [], [], [], None
        self.description, self.target, self.agent_name, self.pending_files, self.files_shown = None, None, None, [], []
        self._module, self.document, self.restyle_queued = False, None, False
        # First: the editor built below calls edited() on its first change, which can come while it is built (a
        # theme's re-highlighting); edited() starts this timer.
        self.check_timer = QTimer(self)
        self.check_timer.setSingleShot(True)
        self.check_timer.setInterval(200)
        self.tick_timer = QTimer(self)
        self.tick_timer.setInterval(TICK_SECONDS * 1000)
        self.tick_timer.timeout.connect(self.tick)
        self.quiet_read, self.building = False, {}
        image_changes.follow(self, self.images_changed)
        layout = QVBoxLayout(self)
        layout.addWidget(self.hosts)
        splitter = QSplitter(Qt.Orientation.Vertical)
        layout.addWidget(splitter)

        # (a part of the splitter whose rows of buttons and status line wrap: its least height follows its width)
        images = widgets.WrappedBox(tr("Images and variants"))
        images_layout = QVBoxLayout(images)
        self.images = table([tr("Image"), tr("Agent"), tr("Built"), tr("Extension"), tr("Agent version"),
                             tr("Created"), tr("Size"), tr("Name")], stretch=0, compact=(1, 2, 4, 5, 6))
        self.images.setAccessibleName(tr("Images"))
        # several at once (Ctrl, Shift): Delete variant… (and the Delete key) takes the variants among them; the
        # extension shown and the builds are the first one's
        widgets.multi_select(self.images)
        widgets.delete_key(self.images, lambda: self.delete_variant(), tr("Delete variant…"))
        self.images.itemSelectionChanged.connect(self.selection_changed)
        self.asking = False  # selection_changed's question is open
        images_layout.addWidget(self.images)
        self.refresh_button = button(tr("Refresh"), tr("Read the images from Podman again"), self.refresh)
        self.build_button = button(tr("Build"), tr("Build the base image, then the extension layer "
                                                   "(sandbox-ai build; where commands run is set on the "
                                                   "System page)"), self.build)
        self.more_builds = QPushButton(tr("Other builds"))
        self.more_builds.setToolTip(safe_tooltip(tr("Build in the app or in a window, only the extension layer, "
                                                    "or every image")))
        menu = QMenu(self.more_builds)
        menu.addAction(tr("Build in the app's terminal"), lambda: self.build(embedded=True))
        menu.addAction(tr("Build in a terminal window"), lambda: self.build(embedded=False))
        menu.addAction(tr("Build only the extension layer"), lambda: self.build(extension_only=True))
        menu.addAction(tr("Build with options…"), self.build_with_options)
        self.more_builds.setMenu(menu)
        # Several at once (user 2026-12-09): Build builds every image selected, one after the other; these two are the
        # ways to the ones not built yet and to every image.
        self.build_missing_button = button(tr("Build missing"), tr(
            "Build every image that is not built yet, one after the other (sandbox-ai build NAME NAME ...)"),
            self.build_missing)
        self.build_all_button = button(tr("Build all"), tr(
            "Build every image sandbox-ai builds - the agents, the team image, the others and your variants - one "
            "after the other, each a build of its own (sandbox-ai build all)"), self.ask_build_all)
        # This host's outdated images, as `outdated --update --only image` takes them (asked once with the plan;
        # no older image over a newer one, the team image as its rules say; the restart of those still on their older
        # image offered at the end): shown while there are some
        self.rebuild_outdated_button = button(rebuild_text(0), tr(
            "Build again every image of this host that is outdated, one after the other, asked once with the list "
            "(sandbox-ai outdated --update --only image)"), self.rebuild_outdated)
        self.rebuild_outdated_button.hide()
        self.build_queue, self.build_running, self.build_total, self.build_results = [], None, 0, []
        self.build_stopped = []  # the images a stop left unbuilt
        self.stop_builds_button = button(tr("Stop builds"), tr(
            "The build that runs now goes on; the images still waiting are not built"), self.stop_builds)
        self.stop_builds_button.hide()
        self.build_embedded = None
        self.new_button = button(tr("New variant…"), tr("Make a variant of an agent's image with "
                                                        "its own extension (sandbox-ai images new)"), self.new_variant)
        self.delete_button = button(tr("Delete variant…"), tr("Remove the selected variant and its image: "
                                                               "sandbox-ai images remove"), self.delete_variant,
                                    role="danger")
        self.more_button = QPushButton(tr("More"))
        self.more_button.setToolTip(safe_tooltip(tr("More for variants: make one from a recipe, see the extensions' "
                                                    "history, have sandbox-ai check the extension, drop an extension")))
        more = QMenu(self.more_button)
        more.addAction(tr("Variant from a recipe…"), self.new_from_recipe)
        more.addAction(tr("History of the extensions"), self.show_history)
        more.addAction(tr("Check the extension with sandbox-ai"), self.check_with_sandbox_ai)
        more.addAction(tr("Delete the variant, keep its image…"), lambda: self.delete_variant(keep_image=True))
        more.addAction(tr("Drop the extension of the agent's image…"), self.drop_extension)
        self.more_button.setMenu(more)
        widgets.list_menu(self.images, lambda: [self.build_button, self.build_missing_button, self.build_all_button,
                                                self.rebuild_outdated_button, self.more_builds, None, self.new_button,
                                                self.delete_button, self.more_button, None, self.refresh_button])
        images_layout.addWidget(widgets.flow(self.refresh_button, self.build_button, self.build_missing_button,
                                             self.build_all_button, self.rebuild_outdated_button,
                                             self.stop_builds_button, self.more_builds, self.new_button,
                                             self.delete_button, self.more_button))  # (wraps)
        widgets.set_enabled(self.delete_button, False, tr(
            "Select a variant first: an agent's own image is not deleted here."))  # (until a variant is selected)
        self.status = plain_label(selectable=True, log="images")
        images_layout.addWidget(self.status)
        splitter.addWidget(images)

        # Below: what the image selected above has (its packages) and gets (its extension) - the header names it, so
        # that the two parts read as one; the first row is selected when nothing is (show_images).
        lower = QWidget()
        lower_layout = QVBoxLayout(lower)
        lower_layout.setContentsMargins(0, 0, 0, 0)
        lower_layout.setSpacing(4)
        self.shown_for = plain_label(selectable=True)
        self.shown_for.setObjectName("imagesShownFor")
        bold = QFont(self.shown_for.font())
        bold.setBold(True)
        self.shown_for.setFont(bold)
        lower_layout.addWidget(self.shown_for)
        self.tabs = QTabWidget()
        widgets.arrow_tabs(self.tabs)  # (the app's tab row: arrows at its end when the tabs do not fit)
        packages = QWidget()
        packages_layout = QVBoxLayout(packages)
        # What each tab is for, one line at its top (user: what are they for?).
        self.tab_notes = [explanation(tr("What the selected image has installed: its Debian, npm and Python packages "
                                         "with their versions, read from the built image.")),
                          explanation(tr("What sandbox-ai adds to the selected image when it builds it: your packages, "
                                         "files and Containerfile lines, a layer on top (Save, then Build)."))]
        packages_layout.addWidget(self.tab_notes[0])
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr("filter (name or version)"))
        self.filter.setAccessibleName(tr("Filter"))
        self.filter.textChanged.connect(self.show_packages)
        packages_layout.addWidget(self.filter)
        self.packages = table([tr("Kind"), tr("Name"), tr("Version")], stretch=1, compact=(0, 2))
        self.packages.setAccessibleName(tr("Installed packages"))
        packages_layout.addWidget(self.packages)
        self.tabs.addTab(packages, tr("Installed packages"))
        self.tabs.addTab(self.build_editor(), tr("Extension"))
        self.tabs.addTab(self.build_user_images(), tr("Your images"))
        self.tabs.currentChanged.connect(lambda _index: self.show_shown_for())
        lower_layout.addWidget(self.tabs, 1)
        splitter.addWidget(lower)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)
        self.images.setMinimumHeight(150)
        splitter.setSizes([330, 520])

        self.list_command = AsyncCommand(timeout=200, parent=self)
        self.list_command.finished.connect(self.images_listed)
        self.package_command = AsyncCommand(timeout=330, parent=self)
        self.package_command.finished.connect(self.packages_listed)
        self.show_command = AsyncCommand(timeout=60, parent=self)
        self.show_command.finished.connect(self.extension_shown)
        self.check_timer.timeout.connect(self.revalidate)
        self.set_editing(False)
        self.show_shown_for()

    def build_editor(self):
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.addWidget(self.tab_notes[1])
        self.editor_title = plain_label(tr("Select an image or a variant to edit its extension."), role="secondary")
        layout.addWidget(self.editor_title)
        self.editor_tabs = QTabWidget()
        widgets.arrow_tabs(self.editor_tabs)  # (the app's tab row: arrows at its end when the tabs do not fit)
        self.lists = {}
        for kind, label in (("apt", tr("Debian packages")), ("npm", tr("npm packages")), ("pip", tr("Python tools"))):
            self.lists[kind] = PackageList(kind, self)
            self.lists[kind].changed.connect(self.edited)
            self.editor_tabs.addTab(self.lists[kind], label)
        files = QWidget()
        files_layout = QVBoxLayout(files)
        self.files = table([tr("File"), tr("Path in the image"), tr("Mode"), tr("State")], stretch=1,
                           compact=(2, 3))
        self.files.setAccessibleName(tr("Files"))
        files_layout.addWidget(self.files)
        row = QHBoxLayout()
        file_buttons = [button(tr("Add file…"), tr("Copy a host file into the extension (from a folder no sandbox "
                                                   "can write)"), self.add_file),
                        button(tr("Remove"), tr("Take the selected file out of the image"), self.remove_file)]
        for widget in file_buttons:
            row.addWidget(widget)
        widgets.list_menu(self.files, lambda: list(reversed(file_buttons)))
        row.addStretch()
        files_layout.addLayout(row)
        self.editor_tabs.addTab(files, tr("Files"))
        fragment = QSplitter(Qt.Orientation.Vertical)
        self.fragment = CodeEditor()
        self.fragment.setPlaceholderText(tr("RUN, ENV, COPY files/NAME … lines, added after the packages"))
        self.fragment.setAccessibleName(tr("Containerfile fragment"))
        self.fragment.textChanged.connect(self.edited)
        fragment.addWidget(self.fragment)
        self.findings = QListWidget()
        self.findings.setAccessibleName(tr("Findings of the check"))
        self.findings.setWordWrap(True)
        self.findings.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.findings.itemActivated.connect(self.jump)
        self.findings.itemClicked.connect(self.jump)
        fragment.addWidget(self.findings)
        fragment.setStretchFactor(0, 4)
        fragment.setStretchFactor(1, 1)
        self.editor_tabs.addTab(fragment, tr("Containerfile fragment"))
        self.preview = CodeEditor(read_only=True)
        self.editor_tabs.addTab(self.preview, tr("Final Containerfile"))
        layout.addWidget(self.editor_tabs, 1)
        row = QHBoxLayout()
        self.save_button = button(tr("Save"), tr("Save the extension through sandbox-ai images extend"), self.save,
                                  role="primary")
        self.revert_button = button(tr("Revert"), tr("Drop the changes not saved yet"), self.revert)
        self.task = Task()
        self.verdict = plain_label(role="secondary", selectable=True)
        # (an extension saved: built from here, in a terminal tab on the page's host - never a command to copy)
        self.build_now_button = button(tr("Build now"), tr("Build the image with its saved extension"),
                                       self.build_saved)
        self.build_now_button.hide()
        row.addWidget(self.save_button)
        row.addWidget(self.revert_button)
        row.addWidget(self.verdict, 1)
        row.addWidget(self.build_now_button)
        layout.addLayout(row)
        layout.addWidget(self.task)
        return box

    # -- sandbox-ai's images module --

    def module(self):
        """sandbox-ai's images module when it knows extensions, else None (an older sandbox-ai)."""
        if self._module is False:
            try:
                module = self.sai.module("images")
                self._module = module if hasattr(module, "check_fragment") and hasattr(module, "containerfile") \
                    else None
            except Exception as _exc:  # noqa: BLE001 - an installation that cannot be read has no editor
                applog.swallowed("images_page", "ImagesPage.module: an installation that cannot be read has no …", _exc)
                self._module = None
        return self._module

    # -- the list of images --

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange, QEvent.Type.PaletteChange) and \
                not self.restyle_queued:
            self.restyle_queued = True  # a new theme: its status colours and font, once for all three events
            QTimer.singleShot(0, self.restyle)

    def restyle(self):
        self.restyle_queued = False
        if self.document is not None:
            self.show_images(self.document)
        self.revalidate()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self.tick_timer.setInterval((TICK_SECONDS if self.host() == LOCAL else HOST_TICK_SECONDS) * 1000)
        self.tick_timer.start()
        if not self.loaded:
            self.loaded = True
            self.refresh()
        else:
            # Shown again (another page was in front, the window was in the tray): what changed meanwhile - a
            # build of two hours ago was still shown as not built. Quietly: the list as it is stays until the answer.
            self.look_again()

    def hideEvent(self, event):  # noqa: N802
        super().hideEvent(event)
        self.tick_timer.stop()  # (nobody looks: shown again, it reads at once)

    def tick(self):
        """The regular look while the page is shown."""
        if self.loaded and self.isVisible():
            self.look_again()

    def look_again(self):
        """The list read again without a word in the status line; shown anew only where it changed. Not over a read
        under way (its answer is as new)."""
        if self.list_command.running:
            return False
        self.quiet_read = True
        if not self.list_command.start(self.run_argv("images", "--json")):
            self.quiet_read = False
            return False
        return True

    def images_changed(self, host):
        """image_changes: a command of the app that changes images ended on HOST (None: on a host nobody named) -
        Update all…, a start's fix plan, a build in a terminal tab, the Board's."""
        if host is not None and host != self.host():
            return
        if not self.loaded:
            return
        if self.isVisible():
            self.look_again()
            self.refresh_user_images()
        # (hidden: read when it is shown - showEvent looks again every time)

    def host(self):
        return self.hosts.host() or LOCAL

    def show_your_images(self):
        """The tab Your images, read again (a start was refused for a service's image that is none of yours)."""
        for index in range(self.tabs.count()):
            if self.tabs.tabText(index) == tr("Your images"):
                self.tabs.setCurrentIndex(index)
        self.refresh_user_images()

    def run_argv(self, *args, host=None):
        """argv of `sandbox-ai ARGS` on HOST (default: the one chosen; one taken before a question or dialog: the
        chooser may show another by the answer), without a terminal."""
        return self.sai.host_command(self.host() if host is None else host, *args)

    def host_changed(self):
        """Another host: nothing of the last one stays (its lists, its extension in the editor)."""
        for command in (self.list_command, self.package_command, self.show_command, self.user_command):
            command.stop()
        self.show_user_images([])
        self.entries, self.rows, self.package_list, self.packages_for, self.document = [], [], [], None, None
        self.description, self.target = None, None
        fill(self.images, [])
        self.show_shown_for()
        self.show_packages()
        self.set_editing(False, tr("Select an image or a variant to edit its extension."))
        self.update_buttons()
        if self.loaded:
            self.refresh()

    def refresh(self):
        self.refresh_user_images()
        self.quiet_read = False
        if self.list_command.start(self.run_argv("images", "--json")):
            widgets.set_notice(self.status, tr("Asking Podman…") if self.host() == LOCAL else
                               tr("Asking {host}…", host=self.hosts.label()))

    def images_listed(self, status, out, err):
        quiet, self.quiet_read = self.quiet_read, False
        try:
            document = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            document = None
        if quiet:  # (a look by itself: nothing said, and nothing filled anew that did not change)
            if document is not None and document != self.document:
                applog.log("INFO", "images", "the images changed since the page read them: shown anew")
                self.show_images(document)
            return
        if document is None:
            widgets.set_notice(self.status, tr("Cannot list the images: {error}",
                                               error=said_end(err, out)), "error")
            return
        widgets.set_notice(self.status, self.status.text())  # the usual colour again
        self.show_images(document)

    def show_images(self, document):
        self.document = document
        before = self.agent()
        self.entries = image_entries(document)
        self.rows = [(e["target"], e["present"]) for e in self.entries]
        # Filled without selection signals (a refresh may come back while a question of selection_changed is
        # open); what the refill changed about the selection is handled once, afterwards.
        self.images.blockSignals(True)
        try:
            fill(self.images, [[e["target"], e["agent"], self.building_text(e["target"]) or
                                (tr("yes") if e["present"] else tr("not built")),
                                status_text(e), e["version"], e["created"], e["size"],
                                e["image"] + (" · " + tr("based on your image {name} (UNCHECKED)", name=e["base_image"])
                                              if e.get("base_image") else "")]
                               for e in self.entries],
                 ["warn" if self.building_text(e["target"]) else
                  "bad" if e.get("base_image") else status_color(e) if e["present"] else "warn" for e in self.entries],
                 keys=[e["target"] for e in self.entries])
            # Nothing selected (the page's first look, a refresh after the row selected was removed, another host):
            # the top row, so that the packages and the extension below show something and belong to it at once.
            # Never over an extension being edited (its question would come from a refresh).
            if not selected_keys(self.images) and self.images.rowCount() and not self.dirty():
                self.images.selectRow(0)
        finally:
            self.images.blockSignals(False)
        if self.agent() != before:
            self.selection_changed()
        self.show_shown_for()
        built = sum(1 for e in self.entries if e["present"])
        stale = sum(1 for e in self.entries if e["present"] and e["status"] in ("outdated", "base-changed"))
        own = sum(1 for e in self.entries if e["present"] and e["status"] == "rebuild")
        text = tr("{count} of {total} images built", count=built, total=len(self.entries))
        if stale:
            text += " · " + tr("{count} to rebuild for their extension", count=stale)
        if own:
            text += " · " + tr("{count} to rebuild for this sandbox-ai version", count=own)
        self.status.setText(text)
        outdated = outdated_count(self.entries)
        self.rebuild_outdated_button.setText(rebuild_text(outdated))
        self.rebuild_outdated_button.setVisible(outdated > 0 and getattr(self.sai, "has_outdated", lambda: False)())
        self.update_buttons()

    def building_text(self, target):
        """What the row of TARGET says while the page builds it ("building…", with its place in a queue of several;
        "queued" for those that wait), or "" - the result takes its place by itself when its build ended."""
        state = self.building.get((self.host(), target))
        if not state:
            return ""
        if state == "queued":
            return tr("queued")
        return tr("building…") if state is True else tr("building… ({number} of {total})", number=state[0],
                                                        total=state[1])

    def mark_building(self, names, state, host=None):
        """STATE (True, (number, total), "queued"; None: no more) for the rows of NAMES on HOST, shown at once."""
        host = self.host() if host is None else host
        for name in names:
            if state is None:
                self.building.pop((host, name), None)
            else:
                self.building[(host, name)] = state
        if self.document is not None and host == self.host():
            self.show_images(self.document)

    def entry(self):
        keys = selected_keys(self.images)
        return next((e for e in self.entries if keys and e["target"] == keys[0]), None)

    def agent(self):
        entry = self.entry()
        return entry["target"] if entry else None

    def chosen_entries(self):
        """The images and variants selected, top to bottom."""
        keys = selected_keys(self.images)
        by_target = {e["target"]: e for e in self.entries}
        return [by_target[key] for key in keys if key in by_target]

    def rebuild_outdated(self):
        """Rebuild outdated (N)…: updates_view.OutdatedDialog of this host's images (--only image), asked once."""
        from . import updates_view
        updates_view.open_outdated(self, self.sai, self.host(), only=["image"], ask=True)

    def update_buttons(self):
        entry = self.entry()
        chosen = self.chosen_entries()
        several = len(chosen) > 1
        widgets.set_enabled(self.build_button, entry is not None, tr("Select an image first."))
        widgets.set_enabled(self.more_builds, entry is not None and not several,
                            tr("Acts on one row: {count} are selected.", count=len(chosen)) if several else None)
        variant = any(e["variant"] for e in chosen) if several else bool(entry and entry["variant"])
        widgets.set_enabled(self.delete_button, variant, None if variant else tr(
            "Select a variant first: an agent's own image is not deleted here."))

    def show_shown_for(self):
        """The header above the tabs: which image the packages and the extension below are of (hidden on Your
        images, which is about the images you added, not the row selected)."""
        entry = self.entry()
        if entry is None:
            text = tr("Select an image or a variant above: its installed packages and its extension show here.")
        elif entry["image"] and entry["image"] != entry["target"]:
            text = tr("Installed packages and extension of {name} (image {image})", name=entry["target"],
                      image=entry["image"])
        else:
            text = tr("Installed packages and extension of {name}", name=entry["target"])
        if self.shown_for.text() != text:
            self.shown_for.setText(text)
        self.shown_for.setVisible(self.tabs.currentIndex() != 2)

    def selection_changed(self):
        self.show_shown_for()
        if self.asking:  # the question below is open: its answer decides where the selection goes
            return
        self.update_buttons()
        self.load_packages()
        entry = self.entry()
        if entry and entry["target"] != self.target:
            if self.dirty():
                self.asking = True
                try:
                    discard = confirm(self, tr("Images"), tr("Discard the changes to the extension of {name}?",
                                                             name=self.target), tr("Discard"))
                finally:
                    self.asking = False
                if not discard:
                    self.images.blockSignals(True)
                    select_keys(self.images, [self.target])
                    self.images.blockSignals(False)
                    return
            self.load_extension(entry["target"])

    def build(self, embedded=None, extension_only=False):
        chosen = self.chosen_entries()
        if len(chosen) > 1 and not extension_only:
            self.build_selected(chosen, embedded)
            return
        target = self.agent()
        if not target:
            warn(self, tr("Images"), tr("Select an image first."))
            return
        if self.dirty() and target == self.target:
            return self.save_then(lambda: self.build(embedded, extension_only))
        self.start_build(target, {"extension_only": extension_only}, embedded)

    rebuild = build

    def build_job(self, target, options, host):
        """(argv, title) of `sandbox-ai build [OPTIONS] TARGET` on HOST; ValueError when it cannot be made."""
        # A variant is built as one (--variant): `build tor` would build the Tor VPN's image, not the variant tor.
        variant = any(e["target"] == target and e["variant"] for e in getattr(self, "entries", []) or [])
        argv = self.sai.command("build", *(["--extension-only"] if options.get("extension_only") else []),
                                *(["--variant"] if variant else []), target) if host == LOCAL and not any(
            options.get(k) for k in ("pin", "uv", "node")) else \
            self.sai.image_build_argv(host, target, variant=variant, **options)
        title = "sandbox-ai build " + ("--extension-only " if options.get("extension_only") else "") + target
        title += "" if host == LOCAL else f" ({host})"
        return argv, title

    def start_build(self, target, options, embedded=None, host=None):
        """`sandbox-ai build [OPTIONS] TARGET` in a terminal on HOST (default: the one chosen; ssh -tt for another
        host)."""
        host = self.host() if host is None else host
        try:
            argv, title = self.build_job(target, options, host)
        except ValueError as exc:
            warn(self, tr("Images"), printable_text(exc))
            return
        def ended(status, target=target, host=host):
            self.mark_building([target], None, host)  # (the row's result: read by image_changes, the tab ended)
            if self.isVisible() and host == self.host():
                self.look_again()
        extra = {} if embedded is None else {"embedded": embedded}
        if self.terminal(argv, title, ended=ended, **extra) is not False:
            self.mark_building([target], True, host)

    # -- several images: one after the other --

    def build_plan(self, entries, host):
        """The builds of ENTRIES in order: [(names, title, argv)]. The agents and other plain images in one command
        (`sandbox-ai build A B C`: each a build of its own, its progress per image and a summary at its end), each
        variant after them as a build of its own (the command takes no variant among several)."""
        plain = [e["target"] for e in entries if not e["variant"]]
        jobs = []
        if len(plain) > 1:
            argv = self.sai.command("build", *plain) if host == LOCAL else self.sai.host_terminal(host, "build", *plain)
            jobs.append((plain, "sandbox-ai build " + " ".join(plain) + ("" if host == LOCAL else f" ({host})"), argv))
        elif plain:
            argv, title = self.build_job(plain[0], {}, host)
            jobs.append((plain, title, argv))
        for entry in entries:
            if entry["variant"]:
                argv, title = self.build_job(entry["target"], {}, host)
                jobs.append(([entry["target"]], title, argv))
        return jobs

    def build_selected(self, entries, embedded=None):
        """Build every one of ENTRIES (asked first: it takes a while), one after the other."""
        if self.dirty() and self.target in [e["target"] for e in entries]:
            return self.save_then(lambda: self.build_selected(entries, embedded))
        if not confirm(self, tr("Build images"), widgets.several(tr(
                "Build these {count} images, one after the other? This can take a long time; each build is its own, "
                "so one that fails stops none of the others.", count=len(entries)), [e["target"] for e in entries]),
                tr("Build")):
            return
        self.run_builds(entries, embedded)

    def build_missing(self):
        """Build the images that are not built yet."""
        missing = [e for e in getattr(self, "entries", []) or [] if not e["present"]]
        if not missing:
            inform(self, tr("Images"), tr("Every image is built already. Select images and click Build to build "
                                          "them again."))
            return
        if not confirm(self, tr("Build missing images"), widgets.several(tr(
                "Build the {count} images that are not built yet, one after the other? This can take a long time.",
                count=len(missing)), [e["target"] for e in missing]), tr("Build")):
            return
        self.run_builds(missing)

    def ask_build_all(self):
        """The button Build all: asked first (every image: hours on a slow line), then sandbox-ai build all."""
        if not confirm(self, tr("Build all images"), tr(
                "Build every image sandbox-ai builds - the agents, the team image, the browser, VPN and Tor images "
                "and your variants - one after the other? This can take a long time; each build is its own, so one "
                "that fails stops none of the others, and a summary follows at the end."), tr("Build all")):
            return
        self.build_all()

    def run_builds(self, entries, embedded=None, host=None):
        """The builds of ENTRIES in terminals, one after the other (the next starts when the one before ended, as
        built or failed); the status line says which one runs, a summary names what was built and what failed.
        HOST: where (None: the host shown) - "Build again" of a queue that ran on another host than the one shown."""
        if self.build_queue or self.build_running:
            warn(self, tr("Images"), tr("Builds are running: wait until they end."))
            return
        try:
            jobs = self.build_plan(entries, host or self.host())
        except ValueError as exc:
            warn(self, tr("Images"), printable_text(exc))
            return
        self.build_queue, self.build_total, self.build_results, self.build_stopped = list(jobs), len(jobs), [], []
        self.build_embedded = embedded
        self.build_host = host or self.host()
        self.next_build()

    def next_build(self):
        if not self.build_queue:
            self.builds_ended()
            return
        names, title, argv = self.build_queue.pop(0)
        number = self.build_total - len(self.build_queue)
        self.build_running = names
        self.build_host = getattr(self, "build_host", None) or self.host()
        for waiting, _title, _argv in self.build_queue:
            self.mark_building(waiting, "queued", self.build_host)
        self.mark_building(names, (number, self.build_total) if self.build_total > 1 else True, self.build_host)
        self.stop_builds_button.setVisible(bool(self.build_queue))
        widgets.set_notice(self.status, tr("Building {number} of {total}: {title}", number=number,
                                           total=self.build_total, title=title))
        extra = {} if self.build_embedded is None else {"embedded": self.build_embedded}
        if self.terminal(argv, title, ended=lambda status, names=names: self.build_finished(names, status),
                         **extra) is False:
            self.build_stopped += [name for waiting, _title, _argv in self.build_queue for name in waiting] + names
            self.build_queue, self.build_running = [], None
            warn(self, tr("Images"), tr("The build could not be started: {title}", title=title))
            self.builds_ended()

    def build_finished(self, names, status):
        self.build_results.append((names, status))
        self.build_running = None
        self.mark_building(names, None, getattr(self, "build_host", None))
        if status < 0 and self.build_queue:  # its terminal was closed (the command ended by a signal): the human
            self.stop_builds()  # ended it - the images after it are not built, no tab opens that was not asked for
        self.next_build()

    def stop_builds(self):
        """The build that runs goes on; the images still waiting are left (named in the summary)."""
        self.build_stopped += [name for names, _title, _argv in self.build_queue for name in names]
        self.build_queue = []
        self.stop_builds_button.hide()

    def builds_ended(self):
        """All the builds of the queue ended: what was built and what failed, and the list read again."""
        built = [name for names, status in self.build_results if status == 0 for name in names]
        failed = [name for names, status in self.build_results if status != 0 for name in names]
        text = tr("Built: {names}", names=", ".join(built)) if built and not failed else \
            tr("Built: {built}. Failed: {failed} (see its terminal)", built=", ".join(built) or "-",
               failed=", ".join(failed)) if failed else ""
        stopped, self.build_stopped = self.build_stopped, []
        ran_on = getattr(self, "build_host", None) or self.host()
        self.mark_building(stopped, None, getattr(self, "build_host", None))
        self.build_host = None
        if stopped:
            text = (text + "\n" if text else "") + tr("Stopped, not built: {names}", names=", ".join(stopped))
        self.build_results = []
        self.stop_builds_button.hide()
        if text:
            widgets.set_notice(self.status, text, "error" if failed or stopped else None)
            # What failed or was stopped is built again from the line that says it, on the host the queue ran on -
            # not "see its terminal", select them again and press Build (round 7; asked about once already).
            names = failed + [name for name in stopped if name not in failed]
            entries = [entry for entry in getattr(self, "entries", []) or [] if entry["target"] in names]
            if entries:
                self.status.offer(tr("Build again: {names}", names=", ".join(entry["target"] for entry in entries)),
                                  lambda: self.run_builds(entries, host=ran_on))
            (warn if failed or stopped else inform)(self, tr("Images"), text, modal=False)
        self.refresh()

    def build_with_options(self):
        target = self.agent()
        if not target:
            warn(self, tr("Images"), tr("Select an image first."))
            return
        if self.dirty() and target == self.target:
            return self.save_then(self.build_with_options)
        host = self.host()
        dialog = BuildDialog(self, target)
        if widgets.exec_dropped(dialog):
            self.start_build(target, dialog.options(), host=host)

    def build_all(self):
        host = self.host()
        argv = self.sai.command("build", "all") if host == LOCAL else self.sai.host_terminal(host, "build", "all")
        self.terminal(argv, "sandbox-ai build all" + ("" if host == LOCAL else f" ({host})"))

    # -- installed packages --

    def load_packages(self):
        target = self.agent()
        if not target or target == self.packages_for:
            return
        present = any(name == target and built for name, built in self.rows)
        self.packages_for, self.package_list = target, []
        self.show_packages()
        if not present:
            self.status.setText(tr("The {agent} image is not built.", agent=target))
            return
        self.package_command.stop()
        if self.package_command.start(self.run_argv("images", "packages", target, "--json")):
            self.status.setText(tr("Reading the packages of {agent}…", agent=target))

    def packages_listed(self, status, out, err):
        try:
            document = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            document = None
        if document is None:
            self.status.setText(tr("Cannot read the packages: {error}", error=said_end(err, out)))
            return
        self.package_list = [(str(p.get("kind", "")), str(p.get("name", "")), str(p.get("version", "")))
                             for p in (document if isinstance(document, list) else []) if isinstance(p, dict)]
        self.status.setText(tr("{count} packages in {agent}", count=len(self.package_list), agent=self.packages_for))
        self.show_packages()

    def show_packages(self):
        text = self.filter.text().lower()
        fill(self.packages, [[printable(v) for v in row] for row in self.package_list
                             if not text or text in " ".join(row).lower()])

    # -- the extension editor --

    def set_editing(self, enabled, why=None):
        for widget in (self.editor_tabs, self.save_button, self.revert_button):
            widget.setEnabled(enabled)
        if why:
            self.editor_title.setText(why)

    def load_extension(self, target):
        if self.module() is None:
            self.set_editing(False, tr("This sandbox-ai cannot extend images yet; update it (sandbox-ai update)."))
            return
        self.show_command.stop()
        self.target, self.description = target, None
        self.set_editing(False, tr("Reading the extension of {name}…", name=target))
        self.show_command.start(self.run_argv("images", "extend", target, "--show", "--json"))

    def extension_shown(self, status, out, err):
        try:
            document = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            document = None
        if not isinstance(document, dict) or "agent" not in document:
            self.set_editing(False, tr("Cannot read the extension: {error}", error=said_end(err, out)))
            return
        self.show_description(document)

    def show_description(self, document):
        self.description, self.target, self.agent_name = document, document.get("target"), document.get("agent")
        self.pending_files = []
        for kind in KINDS:
            self.lists[kind].set_values([v for v in document.get(kind, []) if isinstance(v, str)])
        self.files_shown = [dict(e) for e in document.get("files", []) if isinstance(e, dict)]
        self.fragment.blockSignals(True)
        self.fragment.setPlainText(document.get("fragment") or "")
        self.fragment.blockSignals(False)
        what = tr("Variant {name} of {agent}", name=printable(self.target), agent=printable(self.agent_name)) \
            if document.get("variant") else tr("Extension of the {agent} image", agent=printable(self.agent_name))
        self.set_editing(True, f"{what} → {printable(document.get('image', ''))}")
        self.show_files()
        self.revalidate()

    def show_files(self):
        rows = [[printable(e.get("source", "")), printable(e.get("target", "")), printable(e.get("mode", "")), ""]
                for e in self.files_shown]
        rows += [[printable(os.path.basename(source)), printable(target), mode, tr("new")]
                 for source, target, mode in self.pending_files]
        fill(self.files, rows, keys=[e.get("target") for e in self.files_shown] + [t for _, t, _ in self.pending_files])

    def add_file(self):
        if self.description is None:
            return
        editing = (self.host(), self.target)
        if self.host() != LOCAL:
            # A file of that host: chosen from its folders (remote_chooser), its path there.
            from . import remote_chooser as RC
            source = RC.choose_file(self, self.host(), tr("File to copy into the image"), "image-file", sai=self.sai)
            if source and (not source.startswith("/") or ":" in source or not source.isprintable()):
                warn(self, tr("Images"), tr("Not an absolute path without ':': {path}", path=printable(source)))
                return
        else:
            from .state import choose_file
            source = choose_file(self, tr("File to copy into the image"), "image-file")
        if not source:
            return
        dialog = FileTargetDialog(self, source)
        if widgets.exec_dropped(dialog):
            if (self.host(), self.target) != editing or self.description is None:
                warn(self, tr("Images"), tr("Another extension is edited now: {path} was not added.",
                                            path=printable(source)))
                return
            self.add_file_entry(source, dialog.target.text().strip(), dialog.mode.currentText().strip())

    def add_file_entry(self, source, target, mode):
        if not target.startswith("/") or not re.fullmatch(r"0?[0-7]{3}|[0-7]{4}", mode):
            warn(self, tr("Images"), tr("The path in the image is absolute, the mode an octal number such as 0644."))
            return False
        self.pending_files = [p for p in self.pending_files if p[1] != target] + [(source, target, mode.zfill(4))]
        self.files_shown = [e for e in self.files_shown if e.get("target") != target]
        self.show_files()
        self.edited()
        return True

    def remove_file(self):
        chosen = set(selected_keys(self.files))
        if chosen:
            self.files_shown = [e for e in self.files_shown if e.get("target") not in chosen]
            self.pending_files = [p for p in self.pending_files if p[1] not in chosen]
            self.show_files()
            self.edited()

    def state(self):
        """(document, fragment, file names) as edited, in the form sandbox-ai's images module checks."""
        files = list(self.files_shown) + [
            {"source": re.sub(r"[^A-Za-z0-9._+-]", "_", os.path.basename(s)).lstrip("._-+") or "file",
             "target": t, "mode": m} for s, t, m in self.pending_files]
        document = {"version": 1, "agent": self.agent_name, **{k: self.lists[k].values() for k in KINDS},
                    "files": files}
        fragment = self.fragment.toPlainText()
        used = re.findall(r"(?<![\w./-])files/([A-Za-z0-9._+-]+)", fragment)
        available = set((self.description or {}).get("available", [])) | {e["source"] for e in files} | \
            ({u for u in used if u in (self.description or {}).get("available", [])})
        return document, fragment, available

    def dirty(self):
        if self.description is None:
            return False
        d = self.description
        return any(self.lists[k].values() != d.get(k, []) for k in KINDS) or bool(self.pending_files) or \
            [e.get("target") for e in self.files_shown] != [e.get("target") for e in d.get("files", [])] or \
            self.fragment.toPlainText() != (d.get("fragment") or "")

    def edited(self):
        self.check_timer.start()

    def revalidate(self):
        """Check what is in the editor now (sandbox-ai's own validator, no command) and update the findings,
        the underlines and the preview."""
        module = self.module()
        if module is None or self.description is None:
            return
        document, fragment, available = self.state()
        fragment_findings = module.check_fragment(fragment, available)
        findings = module.check_document(document, available) + fragment_findings
        self.fragment.set_findings(fragment_findings)
        self.findings.clear()
        for item in findings:
            entry = QListWidgetItem(theme.dot("bad" if item["severity"] == "error" else "warn"), finding_text(item))
            entry.setToolTip(safe_tooltip(finding_text(item)))
            entry.setData(Qt.ItemDataRole.UserRole, item)
            self.findings.addItem(entry)
        if not findings:
            self.findings.addItem(QListWidgetItem(theme.dot("ok"), tr("No findings.")))
        self.preview.setPlainText(module.containerfile(self.target, document, fragment))
        errors = sum(1 for f in findings if f["severity"] == "error")
        dirty = self.dirty()
        self.save_button.setEnabled(dirty and not errors)
        self.revert_button.setEnabled(dirty)
        verdict = tr("Errors: {errors}, warnings: {warnings}", errors=errors, warnings=len(findings) - errors)
        if dirty:
            verdict += " · " + (tr("errors must be fixed before saving") if errors else tr("not saved"))
        self.verdict.setText(verdict)
        if dirty or self.target != getattr(self, "built_target", None):  # (Build uses what is saved, of this one)
            self.built_target = None
            self.build_now_button.setVisible(False)
        self.verdict.setProperty("role", "notice-error" if errors else "secondary")
        self.verdict.style().unpolish(self.verdict)
        self.verdict.style().polish(self.verdict)
        self.editor_tabs.setTabText(4, tr("Containerfile fragment") + (f" ({errors})" if errors else ""))

    def jump(self, item):
        finding = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(finding, dict) and finding.get("line"):
            self.editor_tabs.setCurrentIndex(4)
            self.fragment.go_to(finding["line"], finding.get("column") or 0)
        elif isinstance(finding, dict) and finding.get("where") in KINDS + ("files",):
            self.editor_tabs.setCurrentIndex((*KINDS, "files").index(finding["where"]))

    def save_argv(self):
        """(argv, standard input) of the sandbox-ai command that saves what is in the editor."""
        d, args = self.description, []
        for kind in KINDS:
            old, new = d.get(kind, []), self.lists[kind].values()
            args += [a for value in old if value not in new for a in (f"--remove-{kind}", value)]
            args += [a for value in new if value not in old for a in (f"--add-{kind}", value)]
        kept = {e.get("target") for e in self.files_shown}
        args += [a for e in d.get("files", []) if e.get("target") not in kept for a in ("--remove-file", e["target"])]
        args += [a for s, t, m in self.pending_files for a in ("--add-file", f"{s}:{t}:{m}")]
        fragment = self.fragment.toPlainText()
        stdin = None
        if fragment != (d.get("fragment") or ""):
            args += ["--fragment", "-"] if fragment.strip() else ["--clear-fragment"]
            stdin = fragment.encode() if fragment.strip() else None
        return self.run_argv("images", "extend", self.target, *args, "--json"), stdin

    def save_then(self, build):
        """The extension has changes that are not saved, and a build uses what is saved: asked once, saved, then
        BUILD() by itself (audit r3 A7: "Save the extension first…" with only OK)."""
        if widgets.choose(self, tr("Images"), tr("The extension of {name} has changes that are not saved: a build "
                                                 "uses what is saved.", name=self.target),
                          [("do", tr("Save and build"))]) == "do":
            self.save(then=build)

    def save(self, then=None):
        self.after_save = None
        if self.description is None or not self.dirty():
            return
        argv, stdin, host = *self.save_argv(), self.host()
        # A host file built into the image reaches every later start of it: asked first (image-file).
        if self.pending_files and not ask_first(self, "image-file", tr("Save the extension"), on_host(host, tr(
                "Build {files} into the image {name}? Every later start of it can read them.",
                files=", ".join(printable(f"{s} -> {t}") for s, t, _m in self.pending_files), name=self.target)),
                tr("Save")):
            return
        self.after_save = then if callable(then) else None  # (the Save button's click passes its checked state)
        self.task.run(argv, lambda status, out, err: self.saved(status, out, err, host),
                      tr("Saving the extension of {name}…", name=self.target), self.save_button, input=stdin)

    def saved(self, status, out, err, host=None):
        then, self.after_save = getattr(self, "after_save", None), None
        if host is not None and host != self.host():
            return  # saved on the host before: its extension is never shown under this one (the lists were read again)
        try:
            document = json.loads(out) if out.strip() else None
        except (ValueError, RecursionError):
            document = None
        if status == 0 and isinstance(document, dict) and "agent" in document:
            self.show_description(document)
            self.refresh()
            self.verdict.setText(tr("Saved: not built yet."))
            self.built_target = self.target
            if then is not None:
                return then()  # (Save and build: the build that asked for the save)
            self.build_now_button.show()
            return
        if status == -2:
            return
        if isinstance(document, dict) and isinstance(document.get("findings"), list):
            self.fragment.set_findings(document["findings"])
        warn(self, tr("Images"), tr("sandbox-ai did not save the extension."),
             details=printable_text((err or out).strip()[-3000:]))
        self.revalidate()

    def build_saved(self):
        """Build now: the image whose extension was just saved, built on the page's host."""
        self.build_now_button.hide()
        target, self.built_target = getattr(self, "built_target", None) or self.target, None
        if target:
            self.start_build(target, {}, None)

    def revert(self):
        if self.description is not None:
            self.show_description(self.description)

    # -- your own images (sandbox-ai images pull|build-image|list|remove) --

    def build_user_images(self):
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.addWidget(explanation(tr("Images from a registry (Docker Hub, quay.io, ghcr.io …) or your own "
                                        "Containerfile: for services beside the agent (Service on the board, "
                                        "--service) and as the base of a variant. Each is pinned when it is added "
                                        "and never pulled at a start; nobody reviewed them (UNCHECKED).")))
        self.user_table = table([tr("Name"), tr("column|Review"), tr("From"), tr("Pinned as"), tr("ID"), tr("User"),
                                 tr("Ports"), tr("System"), tr("Used by")], stretch=3, compact=(1, 4, 5, 6))
        self.user_table.setAccessibleName(tr("Your images"))
        self.user_table.itemSelectionChanged.connect(self.update_user_buttons)
        layout.addWidget(self.user_table)
        self.pull_button = button(tr("Add from a registry…"), tr("Pull an image once and pin it by its digest: "
                                                                 "sandbox-ai images pull"), self.pull_image)
        self.build_image_button = button(tr("Add from a Containerfile…"),
                                         tr("Build your Containerfile, every FROM pulled once and pinned by digest: "
                                            "sandbox-ai images build-image"), self.build_user_image)
        self.remove_image_button = button(tr("Remove…"), tr("Forget the selected image and remove it from Podman: "
                                                            "sandbox-ai images remove"), self.remove_user_image,
                                          role="danger")
        user_refresh = button(tr("Refresh"), tr("Read your images again"), self.refresh_user_images)
        self.browse_button = button(tr("Browse registries…"), tr("Search Docker Hub, GitHub, "
                                                                 "Quay, Google, Amazon, "
                                                                 "Microsoft, GitLab, Red Hat "
                                                                 "or your own registry, "
                                                                 "choose a tag, then pull it "
                                                                 "pinned"), self.browse_registries)
        self.derive_button = button(tr("Add OS packages…"), tr("Make a new image of yours: the "
                                                               "selected one with packages of its "
                                                               "own distribution - apk, dnf, "
                                                               "apt-get … (sandbox-ai images "
                                                               "derive)"), self.derive_image)
        widgets.list_menu(self.user_table, lambda: [self.remove_image_button, self.derive_button, None,
                                                    self.pull_button, self.browse_button, self.build_image_button,
                                                    None, user_refresh])
        # six buttons (wider in German): a row that wraps, so that the page lets the window shrink back
        layout.addWidget(widgets.flow(self.pull_button, self.browse_button, self.build_image_button,
                                      self.derive_button, self.remove_image_button, user_refresh))
        self.user_status = plain_label(selectable=True)
        layout.addWidget(self.user_status)
        self.user_entries = []
        self.user_command = AsyncCommand(timeout=200, parent=self)
        self.user_command.finished.connect(self.user_images_listed)
        self.update_user_buttons()
        return box

    def refresh_user_images(self):
        self.user_command.start(self.run_argv("images", "list", "--json"))

    def user_images_listed(self, status, out, err):
        try:
            document = json.loads(out) if status == 0 else None
        except (ValueError, RecursionError):
            document = None
        if not isinstance(document, list):
            text = (err or out).strip()
            self.show_user_images([])
            self.user_status.setText(
                tr("This sandbox-ai has no images of your own yet; update it (sandbox-ai update).")
                if "invalid choice" in text else tr("Cannot list your images: {error}", error=said_end(err, out)))
            return
        self.show_user_images(document, listed=True)

    def show_user_images(self, document, listed=False):
        self.user_entries = user_image_entries(document)
        if listed:  # every field that offers your images (a service's image, a preset's) offers these now
            from . import name_fields
            name_fields.publish(self.sai, "image", self.host(), [e["name"] for e in self.user_entries])
        fill(self.user_table, [[e["name"], tr("UNCHECKED") if e["unchecked"] else tr("reviewed"),
                                e["source"] or (tr("registry") if e["kind"] == "pulled" else tr("Containerfile")),
                                e["image"], e["id"], e["user"] or tr("unknown"), e["ports"], e["system"],
                                ", ".join(e["used_by"])] for e in self.user_entries],
             ["bad" if e["present"] is False else "warn" if e["unchecked"] else None for e in self.user_entries],
             tooltips=[unchecked_text() + ("\n" + tr("Missing from Podman: add it again (replace).")
                                           if e["present"] is False else "")
                       + ("\n" + tr("Not usable as a variant's base: {why}", why=e["base_problem"])
                          if e["base_problem"] else "") for e in self.user_entries],
             keys=[e["name"] for e in self.user_entries])
        missing = sum(1 for e in self.user_entries if e["present"] is False)
        text = tr("{count} images of yours, each UNCHECKED", count=len(self.user_entries)) if self.user_entries \
            else tr("No images of yours yet: add one from a registry or a Containerfile.")
        if missing:
            text += " · " + tr("{count} missing from Podman", count=missing)
        self.user_status.setText(text)
        self.update_user_buttons()

    def user_entry(self):
        keys = selected_keys(self.user_table)
        return next((e for e in self.user_entries if keys and e["name"] == keys[0]), None)

    def update_user_buttons(self):
        entry = self.user_entry() if hasattr(self, "user_entries") else None
        self.remove_image_button.setEnabled(entry is not None)
        self.derive_button.setEnabled(entry is not None and entry["present"] is not False)

    def browse_registries(self):
        """The registry picker (registry_browser.py); its choice goes to the pull below, prefilled."""
        browser = registry_browser.RegistryBrowser(self)
        if widgets.exec_dropped(browser) and browser.reference():
            self.pull_image(browser.reference())

    def derive_image(self):
        entry, host = self.user_entry(), self.host()
        if entry is None:
            return
        dialog = package_search.DeriveDialog(self, self, entry["name"], entry["system"],
                                             [e["name"] for e in self.user_entries])
        if widgets.exec_dropped(dialog):
            name, argv = dialog.name.text().strip(), dialog.argv()
            self.task.run(self.run_argv(*argv, host=host),
                          lambda status, out, err: self.user_image_added(status, out, err, name, host, argv),
                          tr("Building {name} (every FROM pulled once and pinned)…", name=name), self.derive_button,
                          timeout=7200)

    def pull_image(self, reference=""):
        host = self.host()
        dialog = PullDialog(self, [e["name"] for e in self.user_entries])
        dialog.reference.setText(reference or "")
        draft = keep_draft(dialog, ("image-pull", host, reference or ""), ("reference", "name"))
        if widgets.exec_dropped(dialog):
            name = dialog.chosen_name()
            self.task.run(self.run_argv(*dialog.argv(), host=host),
                          lambda status, out, err: self.user_image_added(status, out, err, name, host, draft=draft),
                          tr("Pulling {name} (once; it is pinned by its digest)…", name=name), self.pull_button,
                          timeout=3600)

    def build_user_image(self):
        host = self.host()
        dialog = BuildImageDialog(self, [e["name"] for e in self.user_entries], local=host == LOCAL,
                                  writable=self.location_check() if host == LOCAL else None, host=host)
        draft = keep_draft(dialog, ("image-build", host), ("name", "file", "context"))
        if widgets.exec_dropped(dialog):
            name, argv = dialog.name.text().strip(), dialog.argv()
            self.task.run(self.run_argv(*argv, host=host),
                          lambda status, out, err: self.user_image_added(status, out, err, name, host, argv, draft),
                          tr("Building {name} (every FROM pulled once and pinned)…", name=name),
                          self.build_image_button, timeout=7200)

    def location_check(self):
        """sandbox-ai's images.check_location(path, what) of this machine (ValueError: a sandbox can write there), or
        None for a sandbox-ai without it."""
        try:
            return getattr(self.sai.module("images"), "check_location", None)
        except Exception as _exc:  # noqa: BLE001 - a sandbox-ai that does not load: its build says it
            applog.swallowed("images_page", "ImagesPage.location_check: a sandbox-ai that does not load: its bu…", _exc)
            return None

    def user_image_added(self, status, out, err, name, host=None, argv=(), draft=None):
        drop_draft(draft, status)  # added: what was typed is done with (refused: kept)
        if status == -2 or (host is not None and host != self.host()):
            return
        if status != 0:
            hint = build_failed_hint(list(argv), f"{out}\n{err}")
            warn(self, tr("Images"), tr("sandbox-ai did not add the image {name}.", name=name) + (
                "\n\n" + hint if hint else ""), details=printable_text((err or out).strip()[-3000:]))
            return
        short_notice(self, tr("Images"), tr("{name} is added, pinned (UNCHECKED).", name=name))
        self.refresh_user_images()

    def remove_user_image(self):
        entry, host = self.user_entry(), self.host()
        if entry is None:
            return
        if entry["used_by"]:
            warn(self, tr("Images"), tr("{name} is the base of the variants {variants}: give them another base or "
                                        "delete them first.", name=entry["name"], variants=", ".join(entry["used_by"])))
            return
        if not ask_first(self, "image-remove", tr("Remove your image"), on_host(host, tr(
                "Forget your image {name} and remove {image} from Podman? Boards and projects whose services use it "
                "stop working.", name=entry["name"], image=entry["image"])), tr("Remove")):
            return
        self.task.run(self.run_argv("images", "remove", entry["name"], host=host),
                      lambda status, out, err: self.user_image_removed(status, out, err, entry["name"], host),
                      tr("Removing {name}…", name=entry["name"]), self.remove_image_button)

    def user_image_removed(self, status, out, err, name, host=None):
        if host is not None and host != self.host():
            return
        if status not in (0, -2):
            warn(self, tr("Images"), tr("sandbox-ai did not remove the image {name}.", name=name),
                 details=printable_text((err or out).strip()[-3000:]))
        self.refresh_user_images()

    # -- variants --

    def new_variant(self):
        module = self.module()
        if module is None:
            warn(self, tr("Images"), tr("This sandbox-ai cannot extend images yet; update it (sandbox-ai update)."))
            return
        entry, host = self.entry(), self.host()
        dialog = NewVariantDialog(self, self.sai.agents, entry["agent"] if entry else self.sai.agents[0],
                                  getattr(module, "taggable", module.valid_name), getattr(self, "user_entries", []))
        draft = keep_draft(dialog, ("image-variant", host), ("name", "agent", "copy", "base"))
        if widgets.exec_dropped(dialog):
            self.create_variant(dialog.name.text().strip(), dialog.agent.currentData(), not dialog.copy.isChecked(),
                                host=host, base=dialog.base_name() or None, draft=draft)

    def create_variant(self, name, agent, empty=False, host=None, base=None, draft=None):
        host = self.host() if host is None else host
        argv = self.run_argv("images", "new", name, "--from", agent, *(["--empty"] if empty else []),
                             *(["--base", base] if base else []), "--json", host=host)
        self.task.run(argv, lambda status, out, err: self.variant_done(status, out, err, name, host, draft),
                      tr("Creating the variant {name}…", name=name), self.new_button)

    def variant_done(self, status, out, err, name, host=None, draft=None):
        drop_draft(draft, status)
        if status == -2 or (host is not None and host != self.host()):
            return
        if status != 0:
            warn(self, tr("Images"), tr("sandbox-ai did not create the variant {name}.", name=name),
                 details=printable_text((err or out).strip()[-3000:]))
            return
        self.refresh()
        try:
            self.show_description(json.loads(out))
        except (ValueError, TypeError, AttributeError, RecursionError):
            pass

    def delete_variant(self, keep_image=False):
        chosen = self.chosen_entries()
        if len(chosen) > 1:
            self.delete_variants([e for e in chosen if e["variant"]], keep_image)
            return
        entry = self.entry()
        if not entry or not entry["variant"]:  # (the Delete key on an agent's own image, or nothing selected)
            warn(self, tr("Images"), tr("Select a variant first."))
            return
        text = tr("Delete the variant {name}? Its image {image} stays; projects that start it with --image-variant "
                  "stop working.", name=entry["target"], image=entry["image"]) if keep_image else \
            tr("Delete the variant {name} and its image {image}? Projects that start it with --image-variant stop "
               "working.", name=entry["target"], image=entry["image"])
        host = self.host()
        if not ask_first(self, "image-remove", tr("Delete variant"), on_host(host, text), tr("Delete")):
            return
        self.task.run(self.run_argv("images", "remove", entry["target"], *(["--keep-image"] if keep_image else []),
                                    host=host),
                      lambda status, out, err: self.deleted(status, out, err, entry["target"], host),
                      tr("Deleting the variant {name}…", name=entry["target"]), self.delete_button)

    def delete_variants(self, entries, keep_image=False):
        """Delete variant… with several selected: the variants among them (an agent's own image stays), after one
        question naming them, one after the other; what failed is said together at the end."""
        if not entries:
            warn(self, tr("Images"), tr("Select a variant first."))
            return
        names = [e["target"] for e in entries]
        text = widgets.several(tr("Delete these {count} variants? Their images stay; projects that start one with "
                                  "--image-variant stop working.", count=len(names)) if keep_image else
                               tr("Delete these {count} variants and their images? Projects that start one with "
                                  "--image-variant stop working.", count=len(names)), names)
        host = self.host()
        if not ask_first(self, "image-remove", tr("Delete variant"), on_host(host, text), tr("Delete")):
            return
        outcomes = []

        def step(index):
            if index == len(names) or host != self.host():
                if host == self.host():
                    widgets.report_each(self, tr("Delete variant"), outcomes)
                    if self.target in names:
                        self.description, self.target = None, None
                        self.set_editing(False, tr("Select an image or a variant to edit its extension."))
                    self.refresh()
                return
            name = names[index]

            def done(status, out, err):
                if status == -2:  # cancelled: the rest are not deleted
                    step(len(names))
                    return
                outcomes.append((name, (status, out, err), None))
                step(index + 1)
            self.task.run(self.run_argv("images", "remove", name, *(["--keep-image"] if keep_image else []),
                                        host=host), done,
                          tr("Deleting the variant {name}…", name=name), self.delete_button)
        step(0)

    def deleted(self, status, out, err, name, host=None):
        if host is not None and host != self.host():
            return  # removed on the host before: this host's lists are read already
        if status not in (0, -2):
            warn(self, tr("Images"), tr("sandbox-ai did not delete the variant {name}.", name=name),
                 details=printable_text((err or out).strip()[-3000:]))
        if self.target == name:
            self.description, self.target = None, None
            self.set_editing(False, tr("Select an image or a variant to edit its extension."))
        self.refresh()

    # -- more: recipes, history, sandbox-ai's own check, dropping an extension --

    def new_from_recipe(self):
        entry, host = self.entry(), self.host()
        dialog = RecipeDialog(self, self.sai.agents, entry["agent"] if entry else self.sai.agents[0])
        draft = keep_draft(dialog, ("image-recipe", host), ("recipe", "agent", "name"))
        if not widgets.exec_dropped(dialog):
            return
        name = dialog.name.text().strip()
        module = self.module()
        if name and module is not None and not module.valid_name(name):
            warn(self, tr("Images"), tr("Lower-case letters, digits, '.', '_' and '-', up to 30 characters; not an "
                                        "agent's name."))
            return
        recipe, agent = dialog.recipe.currentData(), dialog.agent.currentData()
        argv = self.run_argv("images", "recipe", recipe, "--from", agent, *([f"--as={name}"] if name else []),
                             host=host)
        self.task.run(argv, lambda status, out, err: self.recipe_done(status, out, err, recipe, draft),
                      tr("Creating the variant {name}…", name=name or recipe), self.more_button)

    def recipe_done(self, status, out, err, recipe, draft=None):
        drop_draft(draft, status)
        if status == -2:
            return
        if status != 0:
            warn(self, tr("Images"), tr("sandbox-ai did not create the variant {name}.", name=recipe),
                 details=printable_text((err or out).strip()[-3000:]))
            return
        short_notice(self, tr("Images"), printable_text(out.strip()[-3000:]) or tr("Created."))
        self.refresh()

    def show_history(self):
        """`sandbox-ai images history [TARGET]`: changes and builds of the extensions (the selected one's, or all)."""
        target = self.agent()
        self.task.run(self.run_argv("images", "history", *([target] if target else [])),
                      lambda status, out, err: self.history_shown(status, out, err, target),
                      tr("Reading the history…"), self.more_button, work=False)

    def history_shown(self, status, out, err, target):
        if status == -2:
            return
        text = "\n".join(printable(line) for line in (out if status == 0 else err or out).strip()[-20000:]
                         .splitlines())
        show_text(self, tr("History of {name}", name=target) if target else tr("History of the extensions"),
                  text or tr("Nothing recorded yet."), modal=False)

    def check_with_sandbox_ai(self):
        """`sandbox-ai images check TARGET [--fragment -] --json` on the host chosen: its own verdict and final
        Containerfile (the fragment in the editor on standard input)."""
        if self.description is None or not self.target:
            warn(self, tr("Images"), tr("Select an image first."))
            return
        fragment = self.fragment.toPlainText()
        stdin = fragment.encode() if fragment.strip() else None
        argv = self.run_argv("images", "check", self.target, *(["--fragment", "-"] if stdin else []), "--json")
        self.task.run(argv, self.checked, tr("Checking the extension of {name}…", name=self.target),
                      self.more_button, input=stdin, work=False)

    def checked(self, status, out, err):
        if status == -2:
            return
        try:
            document = json.loads(out) if out.strip() else None
        except (ValueError, RecursionError):
            document = None
        if not isinstance(document, dict):
            warn(self, tr("Images"), tr("sandbox-ai did not check the extension."),
                 details=printable_text((err or out).strip()[-3000:]))
            return
        findings = [f for f in document.get("findings") or [] if isinstance(f, dict)]
        lines = [finding_text(f) for f in findings] or [tr("No findings.")]
        if isinstance(document.get("containerfile"), str):
            lines += ["", printable(document["containerfile"])]
        show_text(self, tr("Check of {name}", name=self.target), "\n".join(lines), modal=False)

    def drop_extension(self):
        """`sandbox-ai images remove AGENT`: the agent's image goes back to its base at the next build."""
        entry = self.entry()
        if not entry or entry["variant"] or not entry.get("extended"):
            warn(self, tr("Images"), tr("Select an agent's image with an extension first."))
            return
        host = self.host()
        if not ask_first(self, "image-remove", tr("Drop the extension"), on_host(host, tr(
                "Drop the extension of {name}? Its packages, files and fragment are removed; the next build is the "
                "base image.", name=entry["target"])), tr("Drop")):
            return
        self.task.run(self.run_argv("images", "remove", entry["target"], host=host),
                      lambda status, out, err: self.deleted(status, out, err, entry["target"], host),
                      tr("Dropping the extension of {name}…", name=entry["target"]), self.more_button)
