"""The Files page's Properties dialog: name, path, type, size (a folder's - of several items the sum - counted at once
in a thread with its progress shown, bounded like a delete, links never followed; Stop, and closing the dialog, cancel
it), owner and group, the permission bits as checkboxes (changed where they may be: never on a link, no set-ID or
sticky bit below a sandbox's folder; Apply goes item by item as a job of the page - its Cancel, and closing the dialog,
stop it before the next one; one cancelled while the file system does not answer is waited for by the next Apply, and
what it set once it answered is known), the times and where a link points (shown, not followed).

Everything is read through the pane's files.Root (lstat relative to open directories) and changed through it
(Root.chmod_entry). The grid of checkboxes follows the idea of axross's ui/permissions_dialog.py
(github.com/c0decave/axross, Apache-2.0); the code here is this app's own.
"""
from __future__ import annotations

import stat
import threading

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from . import files, widgets
from .files import printable
from .i18n import N_, tr
from .widgets import background, button, number, plain_label, set_enabled

from shiboken6 import isValid

PROGRESS_INTERVAL = 250  # ms: how often a count's progress is shown
KINDS = {"dir": N_("folder"), "file": N_("file"), "link": N_("symbolic link"), "other": N_("special file")}
WHO = (N_("Owner"), N_("Group"), N_("Others"))
WHAT = (N_("Read"), N_("Write"), N_("Execute"))
BITS = (stat.S_IRUSR, stat.S_IWUSR, stat.S_IXUSR, stat.S_IRGRP, stat.S_IWGRP, stat.S_IXGRP,
        stat.S_IROTH, stat.S_IWOTH, stat.S_IXOTH)
SPECIAL = ((stat.S_ISUID, N_("Setuid")), (stat.S_ISGID, N_("Setgid")), (stat.S_ISVTX, N_("Sticky")))


def when(seconds):
    return files.time_text(seconds, exact=True)


def value_label(text):
    """A field's value: plain text (names come from the agent), selectable, wrapped."""
    label = plain_label(text)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


class PropertiesDialog(QDialog):
    """ITEMS: [(name, relative path below ROOT)] of one folder (FOLDER_TEXT: where they are, shown), or [("", RELATIVE)]
    for the folder itself. UNTRUSTED: an agent may have written there (no set-ID or sticky bits). CHANGED() after a
    change (the page lists its panes again). OWNER(ROOT, ITEMS, FOLDERS?): Owner… for the items shown here (never the
    pane's folder of the moment: it may show another one by then)."""

    def __init__(self, parent, root, items, folder_text, untrusted, changed=None, owner=None, infos=None,
                 agents=frozenset(), busy=None, job=None):
        super().__init__(parent)
        self.root, self.items, self.untrusted, self.on_changed, self.owner_dialog = root, items, untrusted, changed, owner
        # BUSY(): a job of the page runs (a copy, move or delete) - Apply waits for it, as the page's own Permissions
        # (it changed the bits in the middle of a copy: this window's button is never greyed out)
        self.busy = busy
        # JOB(root, work(cancelled), done, text): Apply as a job of the page (FilesPage.root_job - its busy bar, its
        # buttons and keys greyed out, Cancel): on a file system that hangs, or a remote system, it went on in a thread
        # of its own, and a copy, move or delete started meanwhile worked on what it changed
        self.job = job
        self.agents = frozenset(agents or ())  # (st_dev, st_ino) of the sandboxes' folders: Root.chmod_entry's AGENTS
        self.cancel_event = threading.Event()  # set when the dialog closes: every count ends
        self.stop_event = threading.Event()  # the count running now (Stop)
        self.counting, self.progress, self.applying = False, None, False
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(480)
        # INFOS: what files.entry_infos found (read before: a remote root's in a thread; else here, for a local root,
        # relative to open folders - never a remote one on the GUI thread)
        from .files_page import on_root
        if infos is None and not getattr(root, "remote", False):
            infos = on_root(root, lambda: files.entry_infos(root, items),
                            lambda found, error: found if error is None else ([], [printable(error)]))
        if not isinstance(infos, tuple):  # (a remote root; or a local file system slower than a moment: on_root
            # gave True - still reading - and the dialog took it for what was read, a TypeError)
            infos = ([], [tr("Not read yet: open Properties again in a moment.")])
        self.infos, problems = list(infos[0]), list(infos[1])
        # (a sandbox's folder itself among the items - ~/projects/ws seen from ~/projects: the agent's, as what is in it)
        untrusted = self.untrusted = untrusted or any(
            (getattr(info, "st_dev", None), getattr(info, "st_ino", None)) in self.agents for _, _, info, _ in self.infos)
        single = len(self.infos) == 1
        first = self.infos[0] if self.infos else None
        title = printable(first[0] or folder_text) if single else tr("{count} items", count=len(self.infos))
        self.setWindowTitle(tr("Properties of {name}", name=title))
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        kinds = [files.kind_of(info.st_mode) for _, _, info, _ in self.infos]
        if single:
            name, relative, info, target = first
            form.addRow(tr("Name"), value_label(printable(name or folder_text.rstrip("/").rsplit("/", 1)[-1] or "/")))
            form.addRow(tr("Folder") if name else tr("Path"), value_label(printable(folder_text)))
            form.addRow(tr("Type"), value_label(tr(KINDS[kinds[0]])))
            if target is not None:
                form.addRow(tr("Points to (not followed)"), value_label(printable(target)))
        else:
            form.addRow(tr("Folder"), value_label(printable(folder_text)))
            counted = {kind: kinds.count(kind) for kind in KINDS if kinds.count(kind)}
            form.addRow(tr("Type"), value_label(", ".join(f"{count} × {tr(KINDS[kind])}"
                                                          for kind, count in counted.items())))
        size_row = QHBoxLayout()
        plain = self.plain_size()
        self.folders = [relative for _, relative, info, _ in self.infos if stat.S_ISDIR(info.st_mode)]
        self.size = value_label(self.size_text(plain, None))
        size_row.addWidget(self.size, 1)
        self.count_button = button(tr("Compute size"), tr("Count what the folders hold (links are not followed; at "
                                                           "most {count} entries)", count=files.WALK_ENTRIES),
                                   lambda: self.count())
        self.count_button.hide()  # (after a count was stopped or cut short)
        size_row.addWidget(self.count_button)
        self.stop_button = button(tr("Stop"), tr("Stop counting (what was counted so far is shown)"),
                                  lambda: self.stop())
        self.stop_button.hide()
        size_row.addWidget(self.stop_button)
        self.timer = QTimer(self)
        self.timer.setInterval(PROGRESS_INTERVAL)
        self.timer.timeout.connect(self.show_progress)
        self.late_timer = QTimer(self)  # (an Apply cancelled while the file system did not answer: late())
        self.late_timer.setInterval(PROGRESS_INTERVAL)
        self.late_timer.timeout.connect(self.late)
        form.addRow(tr("Size"), size_row)
        if self.infos:
            info = first[2]
            owners = sorted({(i.st_uid, i.st_gid) for _, _, i, _ in self.infos})
            from .files_page import group_name, user_name
            remote = getattr(root, "remote", False)
            if remote:  # (a remote system's IDs: this machine's names for them would name other users)
                form.addRow(tr("Owner"), value_label(", ".join(sorted({str(uid) for uid, _ in owners}))))
                form.addRow(tr("Group"), value_label(", ".join(sorted({str(gid) for _, gid in owners}))))
            else:
                form.addRow(tr("Owner"), value_label(", ".join(sorted({f"{printable(user_name(uid))} ({uid})"
                                                                         for uid, _ in owners}))))
                form.addRow(tr("Group"), value_label(", ".join(sorted({f"{printable(group_name(gid))} ({gid})"
                                                                         for _, gid in owners}))))
            if single:
                form.addRow(tr("Modified"), value_label(when(info.st_mtime)))
                form.addRow(tr("Accessed"), value_label(when(info.st_atime)))
                if not remote:  # (SFTP tells no status change time)
                    form.addRow(tr("Status changed"), value_label(when(info.st_ctime)))
        # The permission bits: of the first item; Apply sets them on all.
        self.mode = stat.S_IMODE(first[2].st_mode) if first else 0
        group = QGroupBox(tr("Permissions"))
        grid = QGridLayout(group)
        for column, what in enumerate(WHAT):
            grid.addWidget(QLabel(tr(what)), 0, column + 1, alignment=Qt.AlignmentFlag.AlignCenter)
        self.checks = []
        for row, who in enumerate(WHO):
            grid.addWidget(QLabel(tr(who)), row + 1, 0)
            for column, what in enumerate(WHAT):
                check = QCheckBox()
                check.setAccessibleName(tr("{who}: {what}", who=tr(who), what=tr(what)))
                check.setChecked(bool(self.mode & BITS[row * 3 + column]))
                check.toggled.connect(self.update_mode)
                grid.addWidget(check, row + 1, column + 1, alignment=Qt.AlignmentFlag.AlignCenter)
                self.checks.append(check)
        specials = QWidget()
        line = QHBoxLayout(specials)
        line.setContentsMargins(0, 0, 0, 0)
        self.specials = []
        for bit, text in SPECIAL:
            check = QCheckBox(tr(text))
            check.setChecked(bool(self.mode & bit))
            check.toggled.connect(self.update_mode)
            line.addWidget(check)
            self.specials.append((bit, check))
        grid.addWidget(specials, 4, 0, 1, 4)
        self.octal = value_label("")
        grid.addWidget(self.octal, 5, 0, 1, 4)
        layout.addWidget(group)
        # Changeable: not a link (it has no bits of its own; what it points to is not changed), not the root of a
        # sandbox's folder (only what is below it); set-ID and sticky bits never below a sandbox's folder.
        links = any(kind == "link" for kind in kinds)
        root_itself = any(not files.parts(relative) for _, relative, _, _ in self.infos)
        self.changeable = bool(self.infos) and not links and not root_itself
        for check in self.checks:
            check.setEnabled(self.changeable)
        for _, check in self.specials:  # (one set already may go in a sandbox's folder too, or stay)
            check.setEnabled(self.changeable and (not untrusted or check.isChecked()))
        why = []
        if links:
            why.append(tr("A symbolic link has no permissions of its own; what it points to is not changed here."))
        if root_itself:
            why.append(tr("The folder shown at the top of a pane is changed from the folder above it."))
        if untrusted:
            why.append(tr("Set-user-ID, set-group-ID and sticky bits are never set in a sandbox's folder."))
        self.note = plain_label("\n".join(why + problems), role="secondary")
        layout.addWidget(widgets.bounded(self.note, lines=widgets.BOUNDED_LINES))  # (a long list of lines scrolls)
        self.note.setVisible(bool(why or problems))  # (in the dialog first: no window of its own for a moment)
        self.message = plain_label(selectable=True, log="files")
        layout.addWidget(widgets.bounded(self.message, lines=widgets.BOUNDED_LINES))  # (a long list of lines scrolls)
        buttons = QHBoxLayout()
        buttons.addStretch()
        if owner is not None and self.infos and not root_itself:
            buttons.addWidget(button(tr("Owner…"), tr("Give the items to you or one of your groups"),
                                     lambda: owner(self.root, [(name, relative) for name, relative, _, _ in self.infos],
                                                   bool(self.folders))))
        self.apply_button = button(tr("Apply"), tr("Set these permission bits"), lambda: self.apply())
        self.apply_button.setDefault(True)  # (Enter applies the bits changed; Esc closes)
        buttons.addWidget(self.apply_button)
        buttons.addWidget(button(tr("Close"), tr("Close the window"), self.close))
        layout.addLayout(buttons)
        self.update_mode()
        if self.folders:  # a folder's size: counted at once, in a thread (Stop, or closing the dialog, ends it)
            self.count()

    def first_names(self):
        """{(st_dev, st_ino)} of the files chosen that have other names (hard links): a count of the folders chosen
        counts their bytes no second time."""
        return {(info.st_dev, info.st_ino) for _, _, info, _ in self.infos
                if stat.S_ISREG(info.st_mode) and getattr(info, "st_nlink", 1) > 1}

    def plain_size(self):
        """The bytes of the files chosen, each file once (two names of one file chosen: once)."""
        seen, total = set(), 0
        for _, _, info, _ in self.infos:
            if not stat.S_ISREG(info.st_mode):
                continue
            if getattr(info, "st_nlink", 1) > 1:
                if (info.st_dev, info.st_ino) in seen:
                    continue
                seen.add((info.st_dev, info.st_ino))
            total += info.st_size
        return total

    def size_text(self, plain, counted, partial=False):
        if counted is None:
            text = tr("{size} ({bytes} bytes)", size=files.size_text(plain), bytes=number(plain))
            if self.folders:
                text += "; " + tr("folders: not counted yet")
            return text
        bytes_ = plain + counted.bytes
        others = sum(1 for _, _, info, _ in self.infos if not stat.S_ISDIR(info.st_mode))
        text = tr("{size} ({bytes} bytes); files: {files}, folders: {folders}", size=files.size_text(bytes_),
                  bytes=number(bytes_), files=counted.files + others, folders=counted.directories)
        return tr("at least {text}", text=text) if partial else text

    def chosen_mode(self):
        mode = sum(bit for bit, check in zip(BITS, self.checks) if check.isChecked())
        return mode | sum(bit for bit, check in self.specials if check.isChecked())

    def update_mode(self, *_):
        mode = self.chosen_mode()
        self.octal.setText(tr("Mode {octal} ({text})", octal=f"{mode:04o}", text=stat.filemode(stat.S_IFREG | mode)[1:]))
        set_enabled(self.apply_button, self.changeable and mode != self.mode and not self.applying)

    def apply(self):
        """Set the bits changed in the boxes on every item (Root.chmod_entry: never a link, no set-ID or sticky bit below
        a sandbox's folder). The boxes show the first item's bits: each item keeps its own others (every item was given
        the first one's whole mode - a tick for the group's write on a file and a folder made the folder 0664, which
        nobody could enter any more)."""
        if not self.changeable or self.applying:  # (one at a time: on a slow file system it goes on in a thread)
            return False
        if self.busy is not None and self.busy():
            self.message.setText(tr("Wait until the copy, move or delete running now has finished (or cancel it)."))
            return False
        if self.late_timer.isActive() and self.late() and (self.pending["done"] or self.chosen_mode() == self.mode):
            # (the Apply before has ended since and late() had not come yet: what it set is known first - this one took
            # the items' bits for unchanged, and late() then said its own result was the one before's. One that changed
            # nothing goes on to this Apply: it returned, unsaid - the click was lost)
            return False
        before = getattr(self, "pending", None)
        if before is not None and not before["ended"].is_set():
            # (cancelled on a file system that hangs: the page was given back, the change still waits - each Apply again
            # left one more thread waiting for good, and set the bits beside the one before once it answered)
            self.message.setText(tr("The change of the permissions before still waits for the file system (one that "
                                    "hangs?): Apply again once it has answered."))
            return False
        self.applying = True
        set_enabled(self.apply_button, False)
        # (a remote system whose files count as an agent's by now - its box ticked while the dialog was open: as one)
        mode, root, items, agents = self.chosen_mode(), self.root, list(self.infos), self.agents
        special = not self.untrusted and not getattr(root, "agents", False)
        changed = mode ^ self.mode  # the bits whose boxes were changed
        modes = dict(getattr(self, "modes", None) or {relative: stat.S_IMODE(info.st_mode)
                                                       for _, relative, info, _ in self.infos})
        closed = self.cancel_event  # (closing the dialog stops it before the next item: it has no time limit)
        self.message.setText(tr("Changing the permissions of {count} item(s)…", count=len(items)))

        # What this Apply set, as it goes (PENDING["set"]; ENDED once it is over): one cancelled while the file system
        # did not answer may still take effect - the dialog learns it then (late), and the next Apply waits for it.
        # STARTED: the change began (one refused before it - LOCAL_STUCK steps waiting, a job begun meanwhile - never
        # does: it was taken for one that still waits, and every Apply after it was refused for good).
        pending = self.pending = {"ended": threading.Event(), "set": {}, "done": 0, "mode": mode, "started": False}

        def work(cancelled=lambda: False):
            pending["started"] = True
            problems, set_ = [], pending["set"]
            try:
                for name, relative, _, _ in items:
                    if closed.is_set() or cancelled():
                        problems.append(tr("Cancelled."))
                        break
                    wanted = (modes[relative] & ~changed) | (mode & changed)
                    try:
                        root.chmod_entry(relative, wanted, special=special, **({"agents": agents} if agents else {}))
                        set_[relative] = wanted
                        pending["done"] += 1
                    except (OSError, ValueError) as exc:
                        problems.append(f"{printable(name)}: {printable(exc)}")
                return pending["done"], problems, dict(set_)
            finally:
                pending["ended"].set()

        def applied(result, error):
            answered["done"] = True
            done, problems, set_ = result if error is None else (0, [printable(error)], {})
            if not isValid(self):
                return False  # (closed meanwhile: a remote root's bits are set in a thread)
            if not pending["started"]:
                pending["ended"].set()  # (refused before it began: nothing waits)
            if error is not None and not pending["ended"].is_set():
                self.late_timer.start()  # (it still waits for the file system: late() once it has ended)
            elif error is not None:  # (ended right after it was given up: what it set is known all the same)
                done, set_ = pending["done"], dict(pending["set"])
            self.applying = False
            self.modes = {**modes, **set_}
            if done:
                self.mode = mode
            self.message.setText("\n".join([tr("Permissions of {count} item(s) changed.", count=done)] + problems))
            self.update_mode()
            if self.on_changed is not None:
                self.on_changed()
            return not problems
        answered = {"done": False}
        if self.job is not None:
            started = self.job(root, work, applied, tr("Changing the permissions of {count} item(s)…", count=len(items)))
            if started is False and not answered["done"]:  # (a job of the page began meanwhile: it said so)
                if not pending["started"]:
                    pending["ended"].set()
                self.applying = False
                self.message.setText(tr("Wait until the copy, move or delete running now has finished (or cancel it)."))
                self.update_mode()
            return started
        # (a remote root's in a thread: on_root - without a time limit: many items far away took longer than 120 s, and
        # "No answer" gave Apply back while the changes went on; a request without an answer ends its connection itself)
        from .files_page import on_root
        return on_root(root, work, applied, owner=self, timeout=None)

    def late(self):
        """An Apply given back while the file system did not answer (Cancel) has ended: what it set after all is known
        (the boxes' bits, the items' own) and said - the dialog took the items' bits for unchanged, and a later Apply
        set them back, or stayed greyed out where the boxes were turned back."""
        pending = getattr(self, "pending", None)
        if pending is None or not pending["ended"].is_set():
            return False
        self.late_timer.stop()
        base = getattr(self, "modes", None) or {relative: stat.S_IMODE(info.st_mode)
                                                for _, relative, info, _ in self.infos}
        self.modes = {**base, **pending["set"]}
        if pending["done"]:
            self.mode = pending["mode"]
            self.message.setText(tr("The change of the permissions before took effect once the file system answered: "
                                    "{count} item(s) changed.", count=pending["done"]))
            if self.on_changed is not None:
                self.on_changed()
        self.update_mode()
        return True

    def count(self):
        """Count the folders' contents in a thread (Root.measure: bounded, links not followed), its progress shown
        while it counts; Stop or closing the dialog cancels it (what was counted is shown as "at least")."""
        if self.counting or not self.folders or self.cancel_event.is_set():
            return False
        self.counting, self.progress = True, files.Progress()
        self.stop_event = threading.Event()
        self.count_button.hide()
        set_enabled(self.stop_button, True)
        self.stop_button.show()
        self.size.setText(tr("Counting…"))
        self.timer.start()
        root, folders, progress = self.root, list(self.folders), self.progress
        stop, closed = self.stop_event, self.cancel_event

        def cancelled():
            return stop.is_set() or closed.is_set()
        plain, seen = self.plain_size(), self.first_names()

        def work():
            total, partial = files.Result(), False
            for relative in folders:
                try:
                    done = root.measure(relative, cancelled=cancelled, progress=progress, seen=seen)
                except (OSError, ValueError) as exc:
                    done, partial = getattr(exc, "partial", files.Result()), files.error_words(exc)
                total.bytes += done.bytes
                total.files += done.files
                total.directories += done.directories
                total.skipped += done.skipped
                if partial:
                    break
            return total, partial
        # (no time limit: Stop and closing the dialog end it - after 600 s it said "No answer" and offered Compute size
        # again while it went on, and a second count ran beside it)
        background(work, owner=self, done=lambda result, error: self.counted(plain, result, error))
        return True

    def show_progress(self):
        progress = self.progress
        if not self.counting or progress is None:
            return
        self.size.setText(tr("Counting… {count} file(s) and folder(s), {size} so far", count=progress.count,
                             size=files.size_text(progress.bytes)))

    def stop(self):
        """Stop the count running now (what it counted so far is shown)."""
        if not self.counting:
            return False
        self.stop_event.set()
        set_enabled(self.stop_button, False)
        return True

    def counted(self, plain, result, error):
        self.counting = False
        self.timer.stop()
        self.stop_button.hide()
        if error is not None:
            self.size.setText(printable(error))
            self.count_button.show()
            return
        total, partial = result
        self.size.setText(self.size_text(plain, total, bool(partial)))
        self.count_button.setVisible(bool(partial))  # stopped or cut short: it may be counted again
        lines = [printable(partial)] if partial else []
        if total.skipped:  # (a file system mounted in a folder: not counted, as du -x)
            lines.append(tr("Not counted: {list}", list=", ".join(f"{printable(path)} ({printable(why)})"
                                                                 for path, why in total.skipped[:10])))
        if lines:
            self.message.setText("\n".join(lines))

    def done(self, code):
        self.cancel_event.set()
        super().done(code)

    def closeEvent(self, event):  # noqa: N802
        self.cancel_event.set()
        super().closeEvent(event)
