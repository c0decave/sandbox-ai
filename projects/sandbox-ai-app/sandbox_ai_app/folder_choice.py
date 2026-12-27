"""The working folder of a second session, chosen in the dialog itself (Duplicate…): the same folder, shared (the
default); a copy of its files in a folder of your choice - made when it is not there; or another folder, nothing
copied - made too when it is not there. What the command line does with `--with-workspace --folder DIR`, `--folder
DIR` and neither."""
from __future__ import annotations

import os

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QLineEdit, QRadioButton, QVBoxLayout, QWidget

from .files import printable
from .i18n import tr
from .widgets import explanation, plain_label, safe_tooltip

SHARED, COPY, OTHER = "shared", "copy", "other"
PATH_SHOWN = 64  # characters of the folder's path in the choice's own line: a longer one is shortened in its middle


def shortened(path, limit=PATH_SHOWN):
    """PATH with its middle left out beyond LIMIT characters: its start and its end (what tells two folders apart)."""
    path = str(path)
    return path if len(path) <= limit else path[:limit // 2 - 1] + "…" + path[-(limit // 2):]


class FolderChoice(QWidget):
    """WORKSPACE: the session's folder ("" where it is not known: the copy then goes beside it, as the command
    line's default, and no other folder is offered). NEW_NAME: the copy's default place WORKSPACE-NEW follows it."""
    changed = Signal()

    def __init__(self, workspace="", new_name=""):
        super().__init__()
        from .ui import PathField
        self.workspace, self.edited = str(workspace or ""), False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(plain_label(tr("Working folder of the new session")))
        # (a radio button's text is one line: a long path cut at the dialog's edge made the dialog as wide as the
        # screen and never showed the path's end - shortened in its middle, whole in the tooltip)
        self.shared = QRadioButton(tr("The same folder, shared: {path}", path=printable(shortened(self.workspace)))
                                   if self.workspace else tr("The same folder, shared"))
        self.shared.setToolTip(safe_tooltip((printable(self.workspace) + "\n\n" if self.workspace else "") + tr(
            "Both agents then change the same files, and the project's .sandbox-ai.json is shared.")))
        self.shared.setChecked(True)
        self.note = explanation(tr("Both agents then change the same files, and the project's .sandbox-ai.json is "
                                   "shared."))
        self.copy = QRadioButton(tr("A copy of its files in this folder:"))
        self.copy.setToolTip(safe_tooltip(tr("The files are copied into the folder, which is made if it is not there "
                                             "(--with-workspace --folder)")))
        self.copy_path = QLineEdit()
        self.copy_path.setAccessibleName(tr("Folder of the copy"))
        self.other = QRadioButton(tr("Another folder, nothing is copied:"))
        self.other.setToolTip(safe_tooltip(tr("The new session works in that folder as it is; it is made if it is not "
                                              "there (--folder)")))
        self.other_path = PathField()
        self.other_path.edit.setAccessibleName(tr("The other folder"))
        self.status = plain_label("", role="secondary")
        self.group = QButtonGroup(self)
        for button in (self.shared, self.copy, self.other):
            self.group.addButton(button)
            layout.addWidget(button)
            if button is self.shared:
                layout.addWidget(self.note)
            if button is self.copy:
                layout.addWidget(self.copy_path)
            if button is self.other:
                layout.addWidget(self.other_path)
        layout.addWidget(self.status)
        self.group.buttonToggled.connect(lambda *_: self.refresh())
        self.copy_path.textEdited.connect(self.typed)
        self.copy_path.textChanged.connect(lambda _t: self.refresh())
        self.other_path.changed.connect(self.refresh)
        if not self.workspace:
            self.other.hide()
            self.other_path.hide()
        self.set_name(new_name)
        self.refresh()

    def typed(self, _text):
        self.edited = True

    def set_name(self, new_name):
        """The copy's default place follows the name until its path was typed."""
        if self.workspace and not self.edited:
            self.copy_path.setText(f"{self.workspace.rstrip('/')}-{new_name}" if new_name else self.workspace + "-NEW")
            self.edited = False

    def mode(self):
        return COPY if self.copy.isChecked() else OTHER if self.other.isChecked() else SHARED

    def folder(self):
        """The folder chosen for a copy or another folder ("" for the shared one)."""
        mode = self.mode()
        return (self.copy_path.text() if mode == COPY else self.other_path.value() if mode == OTHER else "").strip()

    def problem(self):
        """Why the choice cannot go on, or None."""
        mode, folder = self.mode(), self.folder()
        if self.workspace and mode != SHARED and (not folder or not folder.startswith("/") or "\n" in folder):
            return tr("Choose the folder the new session works in (an absolute path).")
        return None

    def refresh(self):
        mode, folder = self.mode(), self.folder()
        self.copy_path.setEnabled(mode == COPY)
        self.other_path.setEnabled(mode == OTHER)
        # (greyed with its reason - dead-end audit r5 S14: the field and its "…" belong to the choice above them)
        for field, choice, on in ((self.copy_path, self.copy, mode == COPY), (self.other_path, self.other,
                                                                               mode == OTHER)):
            field.setToolTip("" if on else safe_tooltip(tr(
                "For “{choice}”: choose that first.", choice=choice.text().rstrip(":"))))
        self.note.setVisible(mode == SHARED)
        # (a session of another host: its folders are not this machine's - nothing is said of them here)
        missing = getattr(self, "local", True) and mode != SHARED and folder.startswith("/") and \
            not os.path.exists(folder)
        self.status.setText(tr("This folder is not there: it is made first.") if missing else "")
        self.changed.emit()
