"""The file manager's offer for a refusal of permissions (dead-end audit r6 F7): Permissions…, Owner… and Take
ownership… right below the line that says "[Errno 13] Permission denied" - for the folder or the file that refused -,
and once the fix is done the operation runs again.

Before, a delete, copy, move, rename or new folder in a folder that refuses, a folder that cannot be opened and a file
the editor cannot read ended in the status line with nothing to press, although the page has all three: one had to
go one folder up, select the folder, find the button and repeat the operation by hand.

- An operation says where it works and how it is run again (FilesPageDeniedMixin.acting: the folder its items are in,
  or the one it writes to) right before its job starts; the job that starts takes it (taken) - a job that said
  nothing has none, so the offer is never for some earlier operation's folder.
- What a button of the row starts carries what it is a fix of (Chosen.fix, through the question it may ask first):
  only that very job's good end runs the operation again - never a Permissions… pressed elsewhere later.
- The page's status line tells the row every text it gets (NoticeLabel.on_text): a refusal of permissions with a
  folder at hand shows the row, any other text hides it.
- A button runs the page's own action on that one folder or file - chmod_items, owner_of, the ownership of a
  sandbox's folder (this machine: podman unshare chown; a host of sandbox-ai's: `sandbox-ai folder own` there) - and
  when it changed something the operation again. A fix that does not help says so in the same line: the row stays.

The same for this machine and a system over SFTP: the root decides how a mode or an owner is set."""
from __future__ import annotations

import errno
import posixpath
import re

from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QLineEdit, QPushButton, QWidget

from . import widgets
from .files import printable
from .i18n import tr
from .widgets import safe_tooltip, set_enabled, shown_as_text

DENIED = re.compile(r"\[Errno (?:13|1)\]|[Pp]ermission denied|Operation not permitted")


def denied(thing):
    """Whether THING (an error, or the words of one) is a refusal for permissions (EACCES, EPERM)."""
    if isinstance(thing, OSError) and thing.errno in (errno.EACCES, errno.EPERM):
        return True
    return DENIED.search(str(thing or "")) is not None


class Where:
    """What refused: the folder or file RELATIVE of ROOT, SHOWN as its path; UNTRUSTED (an agent may have written
    there) and SANDBOX (below a sandbox's folder) as the pane it was met in says."""

    def __init__(self, root, relative, shown, untrusted=True, sandbox=False, kind="dir"):
        self.root, self.relative, self.shown = root, str(relative or "").strip("/"), str(shown or "")
        self.untrusted, self.sandbox, self.kind = untrusted, sandbox, kind

    @classmethod
    def folder_of(cls, chosen):
        """The folder the items of CHOSEN (files_page.Chosen) are in - what refuses a delete, a rename or a new
        entry there."""
        return cls(chosen.root, chosen.relative, chosen.folder_text, chosen.untrusted, chosen.sandbox)

    def name(self):
        return posixpath.basename(self.relative) or posixpath.basename(self.shown.rstrip("/")) or self.shown

    def chosen(self, make, local=None):
        """It as the one item of a files_page.Chosen (MAKE: that class), in the folder that holds it. A sandbox's
        folder itself (its root has nothing above it): as an entry of this machine's root LOCAL."""
        root, relative = self.root, self.relative
        if not relative and local is not None and not getattr(root, "remote", False) and getattr(root, "path", ""):
            root, relative = local, str(self.root.path).strip("/")
        return make(root, [(posixpath.basename(relative) or self.name(), relative)], posixpath.dirname(relative),
                    posixpath.dirname(self.shown.rstrip("/")) or "/", self.untrusted, self.sandbox,
                    self.kind == "dir", [self.kind])


class DeniedRow(QWidget):
    """Permissions…, Owner…, Take ownership… for what refused (offer), below the line that says so. PAGE: the file
    manager's page, whose own actions the buttons run."""

    def __init__(self, page, parent=None):
        super().__init__(parent)
        self.page, self.where, self.again, self.failed = page, None, None, None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.buttons = {}
        for key, words, slot in (("chmod", tr("Permissions…"), self.permissions), ("chown", tr("Owner…"), self.owner),
                                 ("own", tr("Take ownership…"), self.ownership)):
            button = self.buttons[key] = QPushButton(words)
            button.setObjectName(f"denied_{key}")
            button.clicked.connect(lambda _=False, run=slot: run())
            layout.addWidget(button)
        layout.addStretch(1)
        self.hide()

    def offer(self, where, again, failed=None):
        """Shown for WHERE (a Where); AGAIN(): the operation that was refused, run once a fix changed something;
        FAILED(text): what a fix that changed nothing said (a window of its own shows it; the page's line has it)."""
        self.where, self.again, self.failed = where, again, failed
        what = printable(where.shown or where.name())
        self.buttons["chmod"].setToolTip(safe_tooltip(tr("Change the permission bits of {path}, then try again",
                                                         path=what)))
        self.buttons["chown"].setToolTip(safe_tooltip(tr("Give {path} to you or one of your groups, then try again",
                                                         path=what)))
        can_own = where.sandbox or self.own_host() is not None
        set_enabled(self.buttons["own"], can_own, tr("Taking ownership works only below a sandbox's folder."))
        if can_own:
            self.buttons["own"].setToolTip(safe_tooltip(tr(
                "Take back what a sandbox wrote as another user in {path}, then try again", path=what)))
        self.show()

    def clear(self):
        self.where = self.again = self.failed = None
        self.hide()

    def own_host(self):
        """The host of sandbox-ai's whose files WHERE is among (its `folder own` runs there), else None."""
        root = self.where.root if self.where is not None else None
        name_of = getattr(self.page, "sandbox_host_name", None)
        return name_of(root) if callable(name_of) and getattr(root, "remote", False) else None

    def chosen(self):
        """What refused as the page's actions take it, with what it is a fix of (Chosen.fix)."""
        if self.where is None:
            return None
        chosen = self.where.chosen(self.page.chosen_class(), getattr(self.page, "local", None))
        chosen.fix = (self.where, self.again, self.failed)
        return chosen

    def permissions(self):
        chosen = self.chosen()
        if chosen is None:
            return False
        text, ok = QInputDialog.getText(self, tr("Permissions"), shown_as_text(tr(
            "Mode (octal, e.g. 700 or 755) for {path}:", path=printable(self.where.shown or self.where.name()))),
            QLineEdit.EchoMode.Normal, "700" if self.where.kind == "dir" else "600")
        if not ok or not text.strip():
            return False
        try:
            mode = int(text.strip(), 8)
        except ValueError:
            self.page.message.setText(tr("Not a permission mode: {mode}", mode=printable(text)))
            return False
        return self.page.chmod_items(chosen, mode)

    def owner(self):
        chosen = self.chosen()
        return chosen is not None and self.page.owner_of(chosen)

    def ownership(self):
        chosen = self.chosen()
        return chosen is not None and self.page.own_items(chosen, self.own_host())


class FilesPageDeniedMixin:
    """What the file manager's page does for a refusal of permissions: see the module."""

    def denied_init(self, layout):
        """The row below the status line; the line tells it every text it gets."""
        self.denied_next = self.denied_taken = self.denied_for = self.denied_fix = None
        self.denied_row = DeniedRow(self)
        layout.addWidget(self.denied_row)
        self.message.on_text = self.denied_said

    def chosen_class(self):
        from . import files_page
        return files_page.Chosen

    def acting(self, where, again):
        """The operation about to start works in WHERE (a Where, or a files_page.Chosen: its folder) and is run
        again by AGAIN(): what its job takes when it starts (taken)."""
        if not isinstance(where, Where):
            where = Where.folder_of(where)
        self.denied_next = (where, again, None)

    def fixing(self, chosen):
        """The job about to start (permissions, owner, ownership) for CHOSEN: when a button of the row asked for it
        (Chosen.fix), a fix of that refusal - it stays offered while the fix runs, and its good end runs the
        operation again (fixed). Any other: nobody's fix."""
        fix = getattr(chosen, "fix", None)
        self.denied_next = (fix[0], fix[1], fix) if fix is not None else None

    def taken(self, started=True):
        """A job STARTED: the folder it said it works in (acting) is the one a refusal it meets is about - none for
        a job that said nothing. Not started: what it said is nobody's."""
        taken, self.denied_next = self.denied_next, None
        if started:
            self.denied_taken = taken
            self.denied_for = taken[:2] if taken is not None else None
            self.denied_fix = taken[2] if taken is not None else None

    def denied_at(self, where, again):
        """Not a job's: WHERE refused just now (a folder that cannot be opened) - the text that says so next offers
        its fix."""
        self.denied_for = (where, again)

    def denied_listing(self, pane, relative, problem):
        """PANE could not list its folder RELATIVE (PROBLEM): for a refusal of permissions, that folder's fix, then
        the pane goes there again."""
        if denied(problem) and pane.root is not None:
            self.denied_at(Where(pane.root, relative, pane.path_at(relative), True, pane.mode() == "sandbox"),
                           lambda: pane.go(relative))

    def denied_said(self, text):
        """The status line got TEXT: a refusal of permissions with a folder at hand shows the row; anything else -
        but a line of progress ("…") - hides it, and what it was for is forgotten."""
        row = getattr(self, "denied_row", None)
        if row is None or not text:
            return
        if denied(text) and self.denied_for is not None:
            row.offer(*self.denied_for)
        elif self.denied_for is not None and widgets.no_room(text):
            # No room there: the line's own Free space… (the storage clean-up) runs this very operation again when
            # its window closes - before, the pane was read again and the copy left to the human (round 7).
            self.message.fix_runs(self.denied_for[1])
            row.clear()
        elif not str(text).rstrip().endswith(("…", "...")):
            self.denied_for = None
            row.clear()

    def fixed(self, changed):
        """The job of permissions, an owner or ownership ended: when it was a fix of the row (fixing) and CHANGED
        something, what was refused runs again; when it changed nothing, the window that asked hears what was said."""
        fix, self.denied_fix = self.denied_fix, None
        if fix is None:
            return False
        if not changed:
            if fix[2] is not None:
                fix[2](self.message.text())
            return False
        self.denied_for = None
        self.denied_row.clear()
        if fix[1] is not None:
            fix[1]()
        return True
