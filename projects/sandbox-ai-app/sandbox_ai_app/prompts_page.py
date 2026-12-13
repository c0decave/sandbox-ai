"""The Prompts page (sandbox-ai prompts): the prompt library - saved prompts of two kinds, instructions (told to the agent for
every turn: appended to its built-in prompt, or replacing it where the agent has a way) and tasks (the first prompt of a start),
fixed text only. The built-in templates are read-only (Duplicate to adapt one); yours are files of your user.

Everything goes through sandbox-ai (`prompts list|show|save|delete|copy|export|import|agents`): the page holds no prompt of its
own. The list is `prompts list -j`, a prompt in full `prompts show NAME -j`, and the preview of what an agent gets from it
`prompts show NAME --agent AGENT -j`. Every button's command is also on the list's right-click menu."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QInputDialog, QLineEdit, QPlainTextEdit, QPushButton,
    QSplitter, QVBoxLayout, QWidget,
)

from . import state, widgets
from .files import printable, printable_text
from .i18n import N_, tr
from .name_fields import alive
from .widgets import background, explanation, fill, flow, list_menu, plain_label, safe_tooltip, selected_keys, table

KINDS = ("instructions", "task")
KIND_WORDS = {"instructions": N_("Instructions"), "task": N_("Task")}
MD_FILES = "Markdown (*.md)"   # (the file dialogs' filter: the same in every language)
FILE_LIMIT = 64 << 10          # bytes of a prompt file the app sends to sandbox-ai (its own limit)
TEXT_LIMIT = 32 << 10          # bytes of a prompt's text
LIST_SECONDS = 60
PREVIEW_AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot",
                  "letta", "pi", "omp")


def entry_key(entry):
    return entry["id"]


def kind_text(kind):
    return tr(KIND_WORDS[kind]) if kind in KIND_WORDS else printable(kind)


def effect_text(effect):
    """The preview line of `prompts show NAME --agent AGENT -j` ("agent"): where the agent reads it - appended or replacing -
    and what stays; sandbox-ai's own words, shown as text."""
    return printable_text((effect or {}).get("text") or "")


class PromptsPage(QWidget):
    """The library: the list, one prompt's editor and the preview of what each agent gets."""

    def __init__(self, sai):
        super().__init__()
        self.sai = sai
        self.entries, self.current, self.token, self.busy = [], None, 0, False
        layout = QVBoxLayout(self)
        layout.addWidget(explanation(tr(
            "Saved prompts for your agents. Instructions are told to the agent every turn, appended to its built-in "
            "prompt or replacing it where it can; a task is its first prompt. Templates are read-only: duplicate one "
            "to adapt it. Start with --instructions NAME and --prompt NAME, or choose them on the Board.")))
        split = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(split, 1)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.list = table([tr("Name"), tr("Kind"), tr("Replaces"), tr("From"), tr("Description")], stretch=4,
                          compact=(0, 1, 2, 3))
        self.list.setAccessibleName(tr("Prompts"))
        left_layout.addWidget(self.list)
        self.new_button, self.duplicate_button = QPushButton(tr("New")), QPushButton(tr("Duplicate…"))
        self.delete_button, self.import_button = QPushButton(tr("Delete…")), QPushButton(tr("Import…"))
        self.export_button = QPushButton(tr("Export…"))
        # (a row that wraps: at the smallest window five buttons of a long language were wider than the pane)
        left_layout.addWidget(flow(self.new_button, self.duplicate_button, self.delete_button, self.import_button,
                                   self.export_button))
        split.addWidget(left)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        form = QFormLayout()
        self.name = QLineEdit()
        self.name.setMaxLength(60)
        self.name.setAccessibleName(tr("Name"))
        self.kind = QComboBox()
        self.kind.setAccessibleName(tr("Kind"))
        for kind in KINDS:
            self.kind.addItem(kind_text(kind), kind)
        self.replace = QCheckBox(tr("Replaces the built-in prompt"))
        self.replace.setToolTip(safe_tooltip(tr(
            "Instructions only. Where the agent can replace its built-in prompt (Claude Code, Codex, OpenCode, Qwen "
            "Code, Pi, oh-my-pi, Letta Code for a new agent, DeepSeek Harness its persona) these take its place; "
            "elsewhere they are appended, and the start says so. sandbox-ai's own note is always added.")))
        self.description = QLineEdit()
        self.description.setMaxLength(300)
        self.description.setAccessibleName(tr("Description"))
        form.addRow(tr("Name"), self.name)
        form.addRow(tr("Kind"), self.kind)
        form.addRow("", self.replace)
        form.addRow(tr("Description"), self.description)
        right_layout.addLayout(form)
        self.text = QPlainTextEdit()
        self.text.setAccessibleName(tr("Text"))
        self.text.setPlaceholderText(tr("The text: what the agent is told (fixed text, no variables)"))
        right_layout.addWidget(self.text, 1)
        actions = QHBoxLayout()
        self.save_button = QPushButton(tr("Save"))
        self.preview_agent = QComboBox()
        self.preview_agent.setAccessibleName(tr("Preview for"))
        for agent in PREVIEW_AGENTS:
            self.preview_agent.addItem(agent, agent)
        actions.addWidget(self.save_button)
        actions.addStretch(1)
        actions.addWidget(plain_label(tr("Preview for")))
        actions.addWidget(self.preview_agent)
        right_layout.addLayout(actions)
        self.preview = plain_label(role="secondary", selectable=True)
        right_layout.addWidget(self.preview)
        split.addWidget(right)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        self.message = plain_label(selectable=True)
        layout.addWidget(self.message)
        self.new_button.clicked.connect(lambda _=False: self.new())
        self.duplicate_button.clicked.connect(lambda _=False: self.duplicate())
        self.delete_button.clicked.connect(lambda _=False: self.delete())
        self.import_button.clicked.connect(lambda _=False: self.import_())
        self.export_button.clicked.connect(lambda _=False: self.export())
        self.save_button.clicked.connect(lambda _=False: self.save())
        self.list.itemSelectionChanged.connect(self.chosen)
        self.kind.currentIndexChanged.connect(lambda _index: self.update_buttons())
        self.preview_agent.currentIndexChanged.connect(lambda _index: self.show_preview())
        for edit in (self.name, self.description):
            edit.textChanged.connect(lambda _text: self.update_buttons())
        self.text.textChanged.connect(self.update_buttons)
        list_menu(self.list, self.menu_entries)
        widgets.delete_key(self.list, self.delete)
        self.refresh()

    # -- what the buttons are, for the list's right-click menu (the buttons stay the one place of each rule) --

    def menu_entries(self):
        return [self.new_button, self.duplicate_button, None, self.export_button, self.import_button, None,
                self.delete_button]

    def entry(self):
        keys = selected_keys(self.list)
        return next((e for e in self.entries if entry_key(e) == keys[0]), None) if keys else None

    def say(self, text):
        self.message.setText(text)

    def update_buttons(self):
        entry = self.entry()
        builtin = bool(entry and entry.get("builtin"))
        own = entry is not None and not builtin
        free = not self.busy
        instructions = self.kind.currentData() == "instructions"
        self.replace.setEnabled(instructions and not builtin)
        if not instructions:
            self.replace.setChecked(False)
        for edit in (self.name, self.description):
            edit.setReadOnly(builtin)
        self.text.setReadOnly(builtin)
        self.kind.setEnabled(not builtin and (entry is None or not own))
        self.save_button.setEnabled(free and not builtin and bool(self.name.text().strip())
                                    and bool(self.text.toPlainText().strip()))
        self.save_button.setToolTip(safe_tooltip(
            tr("The built-in templates are read-only: Duplicate… keeps a copy under your own name to adapt.") if builtin
            else tr("Keep this prompt as one of your own (a file of your user in ~/.config/sandbox-ai/prompts)")))
        self.duplicate_button.setEnabled(free and entry is not None)
        self.delete_button.setEnabled(free and own)
        self.delete_button.setToolTip(safe_tooltip(
            tr("The built-in templates cannot be deleted.") if builtin else tr("Delete the prompt of your own")))
        self.export_button.setEnabled(free and entry is not None)
        self.import_button.setEnabled(free)
        self.new_button.setEnabled(free)

    # -- reading --

    def refresh(self):
        self.token += 1
        token = self.token

        def read():
            return self.sai.call("prompts", "list", "-j", timeout=LIST_SECONDS)
        background(read, owner=self, timeout=LIST_SECONDS + 30, done=lambda result, error: self.listed(result, error, token))

    def listed(self, result, error, token):
        if token != self.token or not alive(self):
            return
        if error is not None or not result or result[0] != 0:
            self.entries = []
            fill(self.list, [])
            self.say(tr("This sandbox-ai has no prompt library yet (sandbox-ai prompts): update it.") if result and
                     "invalid choice" in (result[2] or "") else printable_text(error or (result[2] if result else "") or "?")[-400:])
            self.update_buttons()
            return
        try:
            data = json.loads(result[1])
        except (ValueError, RecursionError):
            data = []
        self.entries = [e for e in data if isinstance(e, dict) and isinstance(e.get("id"), str)] \
            if isinstance(data, list) else []
        fill(self.list, [[printable(e.get("name")), kind_text(e.get("kind")),
                          tr("yes") if e.get("replace") else "-", tr("built-in") if e.get("builtin") else tr("yours"),
                          printable(e.get("description") or "")] for e in self.entries],
             keys=[entry_key(e) for e in self.entries])
        self.update_buttons()

    def chosen(self):
        entry = self.entry()
        self.update_buttons()
        if entry is None:
            return
        name = entry["id"]

        def read():
            return self.sai.call("prompts", "show", name, "-j", timeout=60)

        def done(result, error):
            if not alive(self) or self.entry() is None or entry_key(self.entry()) != name:
                return
            if error is not None or not result or result[0] != 0:
                self.say(printable_text(error or (result[2] if result else "") or "?")[-400:])
                return
            try:
                full = json.loads(result[1])
            except (ValueError, RecursionError):
                return
            self.load(full)
        background(read, owner=self, timeout=90, done=done)

    def load(self, entry):
        """The prompt ENTRY (`prompts show -j`) in the editor."""
        self.current = entry
        self.name.setText(entry.get("name", ""))
        self.kind.setCurrentIndex(max(0, self.kind.findData(entry.get("kind"))))
        self.replace.setChecked(bool(entry.get("replace")))
        self.description.setText(entry.get("description", ""))
        self.text.setPlainText(entry.get("text", ""))
        self.update_buttons()
        self.show_preview()

    def show_preview(self):
        """What the agent chosen gets from the prompt in the editor (kept, so that it is the library's own words)."""
        entry = self.entry()
        if entry is None:
            self.preview.setText("")
            return
        agent, name = self.preview_agent.currentData(), entry["id"]

        def read():
            return self.sai.call("prompts", "show", name, "--agent", agent, "-j", timeout=60)

        def done(result, error):
            if not alive(self) or self.entry() is None or entry_key(self.entry()) != name \
                    or self.preview_agent.currentData() != agent:
                return
            if error is not None or not result or result[0] != 0:
                self.preview.setText("")
                return
            try:
                self.preview.setText(printable(agent) + ": " + effect_text(json.loads(result[1]).get("agent")))
            except (ValueError, RecursionError, AttributeError):
                self.preview.setText("")
        background(read, owner=self, timeout=90, done=done)

    # -- changing --

    def new(self):
        self.list.clearSelection()
        self.current = None
        self.name.clear()
        self.description.clear()
        self.text.clear()
        self.kind.setCurrentIndex(0)
        self.replace.setChecked(False)
        self.preview.setText("")
        self.update_buttons()
        self.name.setFocus()

    def arguments(self):
        """The `prompts save` arguments of the editor."""
        kind = self.kind.currentData()
        return ["prompts", "save", self.name.text().strip(), "--kind", kind, "--description", self.description.text().strip(),
                "--replaces-builtin" if kind == "instructions" and self.replace.isChecked() else "--appends",
                "--text", self.text.toPlainText()]

    def save(self):
        if len(self.text.toPlainText().encode("utf-8")) > TEXT_LIMIT:
            self.say(tr("A prompt's text is at most {size} KiB.", size=TEXT_LIMIT >> 10))
            return
        own = self.entry() is not None and not self.entry().get("builtin") \
            and self.name.text().strip().lower() == str(self.entry().get("name", "")).lower()
        words = self.arguments() + (["--force"] if own else [])
        self.run(words, lambda out: (self.say(tr("Kept: {name}.", name=printable(self.name.text().strip()))), self.refresh()),
                 refreshed=False)

    def duplicate(self):
        entry = self.entry()
        if entry is None:
            return
        name, ok = QInputDialog.getText(self, tr("Duplicate…").rstrip("…"), tr(
            "Name of the copy (letters, digits, spaces and . _ : ( ) + -; up to 60). It is one of your own, which you can edit."),
            text=f"{entry.get('name', '')} copy"[:60])
        if not ok or not name.strip():
            return
        self.run(["prompts", "copy", entry["id"], name.strip()],
                 lambda out: (self.say(tr("Kept as a prompt of your own: {name}.", name=printable(name.strip()))),
                              self.refresh()))

    def delete(self):
        entry = self.entry()
        if entry is None or entry.get("builtin"):
            return
        if not widgets.ask_first(self, "prompt-delete", tr("Delete"), tr(
                "Delete the prompt {name}? A start that names it will not find it.", name=printable(entry["name"])),
                tr("Delete")):
            return
        self.run(["prompts", "delete", entry["id"]],
                 lambda out: (self.say(tr("Deleted: {name}.", name=printable(entry["name"]))), self.new(), self.refresh()))

    def export(self):
        entry = self.entry()
        if entry is None:
            return
        target = state.choose_save(self, tr("Export…").rstrip("…"), f"{entry['id']}.md", MD_FILES, key="prompts")
        if not target:
            return

        def written(out):
            try:
                Path(target).write_text(out, encoding="utf-8")
            except OSError as exc:
                self.say(tr("Not done: {error}", error=printable_text(exc.strerror or str(exc))))
                return
            self.say(tr("Written: {file}", file=printable(target)))
        self.run(["prompts", "export", entry["id"]], written, refreshed=False)

    def import_(self):
        source = state.choose_file(self, tr("Import…").rstrip("…"), key="prompts", name_filter=MD_FILES)
        if not source:
            return
        try:
            with open(source, "rb") as stream:
                data = stream.read(FILE_LIMIT + 1)
            if len(data) > FILE_LIMIT:
                raise OSError(tr("larger than {size} KiB: no prompt", size=FILE_LIMIT >> 10))
            text = data.decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            self.say(tr("Not done: {error}", error=printable_text(getattr(exc, "strerror", None) or str(exc))))
            return
        self.import_text(text, replace=False)

    def import_text(self, text, replace):
        def finished(result, error):
            self.busy = False
            if not alive(self):
                return
            said = printable_text((error if error is not None else (result[2] or result[1] if result else "")) or "?").strip()
            if error is None and result and result[0] != 0 and "is kept already" in said and not replace and widgets.confirm(
                    self, tr("Import…").rstrip("…"), tr("A prompt of that name is kept already. Replace it?"), tr("Replace")):
                self.import_text(text, replace=True)
                return
            if error is not None or not result or result[0] != 0:
                self.say(tr("Not done: {error}", error=said[-400:]))
            else:
                self.say(tr("Imported: {what}", what=printable_text(result[1].strip())[-200:]))
                self.refresh()
            self.update_buttons()
        self.busy = True
        self.say(tr("Working…"))
        self.update_buttons()
        background(lambda: self.sai.call("prompts", "import", "-", *(["--force"] if replace else []), timeout=60, input=text),
                   timeout=90, work=True, owner=self, done=finished)

    def run(self, words, done, refreshed=True):
        """A `sandbox-ai` command that changes the library: said while it runs, its answer to DONE(output) when it worked."""
        self.busy = True
        self.say(tr("Working…"))
        self.update_buttons()

        def finished(result, error):
            self.busy = False
            if not alive(self):
                return
            if error is not None or not result or result[0] != 0:
                self.say(tr("Not done: {error}", error=printable_text((error or (result[2] or result[1] if result else "") or "?"))
                            [-400:]))
            else:
                done(result[1])
            self.update_buttons()
        background(lambda: self.sai.call(*words, timeout=60), timeout=90, work=True, owner=self, done=finished)
