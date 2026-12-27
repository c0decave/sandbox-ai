"""The window of one run's network allowances (user 2026-12-10: "wenn wir firewall-regeln entfernen wollen, wäre es
schöner wenn wir in terminals -> während sie läuft -> entfernen -> ein fenster mit allen aktuellen freigaben angezeigt
wird die man dann durch buttons wie löschen, keep... manipulieren kann").

Terminals › While it runs › Remove… › Network allowances… (the Sessions page's Remove… too) and Network › Revoke… open
it: everything the run may reach now, the Approvals page's Allowed now list (approvals_sections.AllowedSection - its
rows, its tree, its commands; nothing is built a second time) in a window of its own, not modal. What it adds:

- Revoke (take back what was allowed during the run: `sandbox-ai net revoke`, a variable `secrets revoke`) of the
  selection or, with Revoke everything allowed during this run…, of all of it; Keep for later starts (`net show --keep`),
  Untaint, Copy as text - each also in the right-click menu. Each asks inside the window (a strip above the list), not in
  a message box.
- What the run's start opened (its options, its project file, its provider ...) cannot be taken back from a running
  sandbox: Revoke is greyed out with why, and Remove at the next start… says where it comes from and what to do (the
  Board for the project file, the start's options otherwise). Nothing here edits a project file by itself.
- A revoke is only called done when sandbox-ai said so AND the list read again no longer has it: a command the sandbox
  refused, or one that exited clean but left the rule in place, is shown as not (applied).
- The list follows the run (read again every few seconds, built anew only when it changed); when the run ends the window
  says so and its actions are off.
- Revoke by typing… is the older form (names, ports, networks typed in) for what the list does not show.

A run of another host is read and changed there (AllowedSection's target: `sandbox-ai hosts run HOST -- net ...`)."""
from __future__ import annotations

import copy
import difflib
import json
import os
import re

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QPushButton, QVBoxLayout

from . import allowances_next as nxt
from . import approvals_sections as sections
from . import applog, widgets
from .approvals_sections import ALL, LOCAL, REACH_SOURCES, AllowedSection, row_identity, selection_rows
from .files import printable, printable_text
from .i18n import tr
from .name_fields import alive
from .widgets import background, listing, outcome, plain_label, set_enabled, show_modeless

WINDOWS = {}  # (host, run): its open window
FOLLOW_MS = {True: 5000, False: 30000}  # how often it reads the list again: this machine, another host (over SSH)
# What `sandbox-ai net show` says of a run that does not run (net.not_running): the window ends with it.
ENDED = re.compile(r"is stopped|does not run now|has ended|no start named|no sandbox is running|was renamed|is damaged",
                   re.IGNORECASE)


class RunHeader:
    """What AllowedSection asks of its header (ContextHeader), for the one run of the window - never another one."""

    def __init__(self, host, run, record=None):
        self.host, self.name = host or LOCAL, run
        record = dict(record) if isinstance(record, dict) else {}
        self.runs = {run: record} if self.host == LOCAL else {}
        self.remote = {} if self.host == LOCAL else {self.key(): {**record, "host": self.host, "name": run}}

    def key(self):
        return self.name if self.host == LOCAL else f"{self.host}:{self.name}"

    def run(self):
        return self.key()

    def remote_target(self):
        return None if self.host == LOCAL else (self.host, self.name)


class Strip(QFrame):
    """The question or the note inside the window, above the list: its text and its buttons - Revoke (the question's
    accept, in the danger colour) and Cancel, or Close (a note) and, if the note has one, a button of its own."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("role", "notice")
        self.setObjectName("allowances_strip")
        layout = QVBoxLayout(self)
        self.label = plain_label("", selectable=True)
        self.label.setAccessibleName(tr("Question"))
        layout.addWidget(self.label)
        row = QHBoxLayout()
        self.accept_button = QPushButton("")
        self.accept_button.setProperty("role", "danger")
        self.extra_button = QPushButton("")
        self.cancel_button = QPushButton(tr("Cancel"))
        for button in (self.accept_button, self.extra_button, self.cancel_button):
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)
        self.proceed, self.refused, self.extra = None, None, None
        self.accept_button.clicked.connect(lambda _=False: self.answer(True))
        self.cancel_button.clicked.connect(lambda _=False: self.answer(False))
        self.extra_button.clicked.connect(lambda _=False: self.extra and self.extra())
        self.hide()

    def text(self):
        return self.label.text()

    def ask(self, text, accept, proceed, refused=None):
        """A question: TEXT, ACCEPT (the verb) and Cancel; PROCEED() on the accept, REFUSED() on Cancel."""
        self.proceed, self.refused, self.extra = proceed, refused, None
        self.label.setText(text)
        self.accept_button.setText(str(accept))
        self.cancel_button.setText(tr("Cancel"))
        self.accept_button.show()
        self.extra_button.hide()
        self.show()
        self.cancel_button.setFocus()  # (the safe answer is the default)

    def note(self, text, extra=None):
        """A note: TEXT, Close, and EXTRA (label, call) when there is one."""
        self.proceed, self.refused, self.extra = None, None, extra[1] if extra else None
        self.label.setText(text)
        self.accept_button.hide()
        self.extra_button.setVisible(bool(extra))
        if extra:
            self.extra_button.setText(str(extra[0]))
        self.cancel_button.setText(tr("Close"))
        self.show()

    def answer(self, yes):
        proceed, refused = self.proceed, self.refused
        self.close_strip()
        call = proceed if yes else refused
        if call is not None:
            call()

    def close_strip(self):
        self.proceed = self.refused = self.extra = None
        self.hide()

    def keyPressEvent(self, event):  # noqa: N802
        """Esc answers the question No (a note: closes it) - the window it sits in stays open (as the secrets question's)."""
        if event.key() == Qt.Key.Key_Escape and self.isVisible():
            self.answer(False)
            event.accept()
            return
        super().keyPressEvent(event)


def start_hint(row):
    """What to do about ROW (a row Revoke cannot take back) so that it is not open from the next start."""
    where = printable(row.get("destination") or "")
    if row.get("by_name"):
        return tr("{what}: not released by you - its released name proved itself there. Revoke the name instead: every "
                  "connection there proves it again.", what=where)
    source = row.get("source") or ""
    if row.get("start") and source == "project":
        return tr("{what}: it comes from the project file (.sandbox-ai.json). Take it out of it - Show on the Board, "
                  "remove the part, Apply - and it is closed from the next start.", what=where)
    if row.get("start") and source == "approved":
        return tr("{what}: it is approved always for the project. Approvals › Inspection › Remembered › Forget… takes "
                  "it back for the next start.", what=where)
    if row.get("start") and source == "again":
        return tr("{what}: released again at its resume, for this run only. Untick it at the next Release again (or "
                  "Resume without them) and it is closed from the next start.", what=where)
    if row.get("start") and source == "policy":
        return tr("{what}: the administrator's policy opens it. Only your administrator changes that.", what=where)
    if row.get("start"):
        label = tr(REACH_SOURCES[source]) if source in REACH_SOURCES else source or tr("unknown")
        return tr("{what}: it was opened by {source}; a running sandbox cannot take it back. Start it again without "
                  "it (Show on the Board, or the start's options) and it is closed from the next start.",
                  what=where, source=label)
    return tr("{what}: it was opened at its start (a wildcard of its options); a running sandbox cannot take it back. "
              "Start it again without it and it is closed from the next start.", what=where)


def why_not_revoked(row):
    """Why ROW cannot be taken back from a running sandbox, and what is possible instead (a tooltip)."""
    if row.get("by_name"):
        return tr("Passed by name, not released by you: revoke its name instead (every connection there proves it "
                  "again).")
    if row.get("start") and row.get("source") == "again":
        return tr("Released again at its resume: a running sandbox cannot take it back. Untick it at the next Release "
                  "again.")
    if row.get("start"):
        source = row.get("source") or ""
        label = tr(REACH_SOURCES[source]) if source in REACH_SOURCES else source or tr("unknown")
        return tr("It was opened by its start ({source}): a running sandbox cannot take it back. Remove at the next "
                  "start… says what to do.", source=label)
    return tr("It was opened at its start (a wildcard of its options): a running sandbox cannot take it back. Remove "
              "at the next start… says what to do.")


class AllowancesPanel(AllowedSection):
    """AllowedSection in a window: its list, its commands, its reading of net show - with the buttons of the window
    (Revoke by selection or everything, Remove at the next start…, Keep, Untaint, Copy as text), its questions asked in a
    strip above the list, an honest word on what a revoke did, and the run's end. OWNER: the window."""

    def __init__(self, sai, header, owner):
        self.owner = owner
        self.ended = False
        self.pending, self.working, self.last_read = None, False, None
        super().__init__(sai, header)
        layout = self.layout()
        self.strip = Strip()
        self.problem = plain_label("", role="notice-error", selectable=True)
        self.problem.setAccessibleName(tr("What went wrong"))
        self.problem.hide()
        layout.insertWidget(2, self.strip)
        layout.insertWidget(3, self.problem)
        self.tree.setAccessibleName(tr("Network allowances"))
        self.update_buttons()

    # -- the buttons

    def make_buttons(self):
        if hasattr(self, "revoke_all"):
            return
        self.revoke_all = QPushButton(tr("Revoke everything allowed during this run…"))
        self.revoke_all.setAccessibleName(tr("Revoke everything allowed during this run"))
        self.revoke_all.setProperty("role", "danger")
        self.revoke_all.clicked.connect(lambda _=False: self.revoke_everything())
        self.remove_next = QPushButton(tr("Remove at the next start…"))
        self.remove_next.setAccessibleName(tr("Remove at the next start"))
        self.remove_next.setToolTip(tr("What its start opened cannot be taken back while it runs. This takes it out of "
                                       "where it comes from, so that it is not open from the next start: the project "
                                       "file or the saved options of a kept session (shown first, asked first); for "
                                       "the rest it says where it comes from and what to do"))
        # Keep acts on the selection (Keep everything is the older whole-run button): sandbox-ai keep NAME --yes --only
        self.keep.setText(tr("Keep selection for later starts…"))
        self.keep.setToolTip(tr("Keep what you selected for later starts: its names, addresses, networks, DNS servers and "
                                "ports go into the project's trusted .sandbox-ai.json (sandbox-ai keep NAME --only ID); "
                                "no Git logins, keys or variables. A row that cannot be kept says why."))
        self.remove_next.clicked.connect(lambda _=False: self.show_next_start())
        self.typed = QPushButton(tr("Revoke by typing…"))
        self.typed.setAccessibleName(tr("Revoke by typing"))
        self.typed.setToolTip(tr("The older form: type the names, ports or networks to revoke (sandbox-ai net revoke), "
                                 "also what this list does not show"))
        self.typed.clicked.connect(lambda _=False: self.owner.type_revoke())

    def bar_buttons(self):
        self.make_buttons()
        return [self.revoke, self.remove_next, self.revoke_all, self.keep, self.keep_all, self.untaint, self.copy,
                self.typed, self.expand, self.collapse, self.refresh_button]

    def menu_buttons(self):
        self.make_buttons()
        # (Security test allowances… is the window's own button, below the list: its command is here too)
        tests = getattr(self.owner, "test_actions_button", None)
        certificates = getattr(self.owner, "certificates_button", None)
        return [self.revoke, self.remove_next, self.revoke_all, None, self.keep, self.keep_all, self.untaint, None,
                self.copy, self.typed, *([tests] if tests is not None else []),
                *([certificates] if certificates is not None else []), self.expand, self.collapse,
                self.refresh_button]

    def action_buttons(self):
        """The buttons that change or ask something of the run (greyed out when it ended)."""
        return [self.revoke, self.remove_next, self.revoke_all, self.keep, self.keep_all, self.untaint, self.copy,
                self.typed, self.refresh_button]

    def selection(self):
        """Every row the selection stands for (what Revoke takes and what it cannot), each once."""
        found, seen = [], set()
        for item in self.tree.selectedItems():
            node = self.node_of(item)
            for row in selection_rows(node, self.items) if node is not None else ():
                if id(row) not in seen:
                    seen.add(id(row))
                    found.append(row)
        return found

    def all_revocable(self):
        """Every row of the list that can be taken back (what was allowed during the run), shown or filtered away."""
        found = []

        def walk(rows):
            for row in rows:
                if row.get("container"):
                    walk(row.get("children") or [])
                elif row.get("revoke") and not row.get("child"):
                    found.append(row)
        for group in self.groups:
            walk(group["rows"])
        return found

    def update_buttons(self):
        super().update_buttons()
        if not hasattr(self, "remove_next") or not hasattr(self, "strip"):
            return
        ended = tr("It ended: nothing can be changed any more.")
        chosen, rows = self.selected(), self.selection()
        rest = [row for row in rows if not row.get("revoke")]
        if chosen and rest:
            set_enabled(self.revoke, True)
            self.revoke.setToolTip(widgets.safe_tooltip(tr(
                "{count} of {total} selected can be revoked; the rest stays (it was opened by its start): Remove at "
                "the next start… says what to do.", count=len(chosen), total=len(chosen) + len(rest))))
        elif rest:
            set_enabled(self.revoke, False, why_not_revoked(rest[0]))
        elif not rows:
            set_enabled(self.revoke, False, tr("Choose what to revoke first."))
        set_enabled(self.remove_next, bool(rest),
                    tr("Choose a row that comes from its start first.") if not rows else
                    tr("Everything chosen can be revoked now."))
        if self.rows_run not in (None, ALL):  # (Keep acts on the selection: what can never be kept says why)
            reasons = [nxt.not_kept_why(row) for row in rows]
            set_enabled(self.keep, bool(rows) and not all(reasons),
                        tr("Choose what to keep first.") if not rows else reasons[0])
        if self.rows_run in (None, ALL):
            why = tr("Nothing is read yet.")
        elif not self.all_revocable():
            why = tr("Nothing was allowed during this run (what its start opened stays).")
        else:
            why = None
        set_enabled(self.revoke_all, why is None, why)
        if why is None:
            self.revoke_all.setToolTip(tr("Take back everything this run was given since its start (all of it, "
                                          "whatever the filter shows): names, addresses, ports, networks, DNS, Git "
                                          "logins, API keys, variables. What its start opened stays."))
        set_enabled(self.typed, self.owner.typed is not None, tr("Not available here."))
        if self.ended:
            for button in self.action_buttons():
                set_enabled(button, False, ended)

    # -- asking inside the window

    def ask_first(self, parent, action, title, text, accept, proceed, **kwargs):
        if self.ended:
            return
        from . import backend
        if backend.needs_confirm(action, kwargs.get("detail")) is None:
            applog.log("INFO", "allowances", f"{title}: goes ahead without a question (the setting of "
                                                     f"{action} needs none)")
            proceed()
            return
        self.problem.hide()
        self.message.setText("")

        def yes():
            widgets.log_answer(self, title, text, accept)
            proceed()

        def no():
            widgets.log_answer(self, title, text, tr("Cancel"))
        self.strip.ask(text, accept, yes, no)
        self.update_buttons()

    def said(self, text):
        self.problem.hide()
        self.message.setText(text)

    def fail(self, text):
        self.message.setText("")
        self.problem.setText(text)
        self.problem.show()

    # -- revoke

    def revoke_selected(self):
        if self.ended:
            return
        chosen = self.selected()
        rest = [row for row in self.selection() if not row.get("revoke")]
        lead = tr("{count} of {total} selected can be revoked; the rest stays (it was opened by its start): Remove at "
                  "the next start… says what to do.", count=len(chosen), total=len(chosen) + len(rest)) \
            if chosen and rest else None
        self.revoke_rows(chosen, lead=lead)

    def revoke_everything(self):
        if self.ended:
            return
        self.revoke_rows(self.all_revocable(), title=tr("Revoke everything allowed during this run?"),
                         lead=tr("This takes back everything the run was given since its start (a connection open "
                                 "to it now ends too). What its start opened stays."))

    def send_revoke(self, chosen, target):
        self.pending = [(row_identity(row), printable(row["destination"])) for row in chosen]
        super().send_revoke(chosen, target)

    def revoked(self, result, error):
        status, out, err = outcome(result, error)
        if status != 0:
            self.pending = None
            self.fail(tr("Not revoked: {error}", error=printable_text((err or out).strip())))
        else:
            self.said(tr("Revoked; reading what it may reach now…"))
        self.working = True
        self.refresh()

    def done(self, result, error):
        status, out, err = outcome(result, error)
        if status == 0:
            self.said(printable_text((out or "").strip())[-400:] or tr("Done."))
        else:
            self.fail(tr("Not done: {error}", error=printable_text((err or out).strip())[-400:]))
        self.working = True
        self.refresh()

    # -- keep what is selected

    def left_lines(self, left):
        return listing([f"{printable(row['destination'])}: {why}" for row, why in left])

    def keep_run(self, every):
        """Keep for later starts…: the SELECTED rows only - each row matched with its item of `sandbox-ai keep NAME
        --json` (kind and value), then `keep NAME --yes --only ID` of exactly those, asked first. What has no item
        is left out, with why. EVERY (Keep everything…): the whole run, as before (net show --keep-all)."""
        if every:
            super().keep_run(True)
            return
        rows, target = self.selection(), self.target()
        if self.ended or target is None or not rows:
            return
        if all(nxt.not_kept_why(row) for row in rows):
            self.strip.note(tr("Nothing of what you chose can be kept:") + "\n" + self.left_lines(
                [(row, nxt.not_kept_why(row)) for row in rows]))
            return
        self.said(tr("Reading what the project file lacks…"))
        self.working = True
        background(self.sai.keep_selection, target[0], target[1], timeout=120,
                   done=lambda result, error: self.keep_read(rows, target, result, error))

    def keep_read(self, rows, target, result, error):
        """What `sandbox-ai keep` lists was read: ask which of the selected rows are kept."""
        self.working = False
        if self.ended:
            return
        host, run = target
        if error is not None:  # (also an old host: told to update it)
            self.fail(printable_text(error))
            return
        if result is None:
            self.fail(tr("{run} does not run any more: there is nothing to keep.", run=printable(run)))
            return
        self.said("")
        wanted, left = nxt.keep_match(rows, result)
        if not result["can_save"]:
            self.strip.note(tr("Nothing can be kept: {why}", why=printable(result.get("why") or "?")))
            return
        if not wanted:
            self.strip.note(tr("Nothing of what you chose can be kept:") + "\n" + self.left_lines(left))
            return
        text = tr("Keep what you chose for later starts in {project}? Every later start of that project gets it:",
                  project=printable(result.get("project") or "?")) + "\n" + listing(
            [f"{printable(row['destination'])} ({row['kind']})" for row, _ in wanted])
        if any(not item["ticked"] for _, item in wanted):
            text += "\n\n" + tr("Some of it was allowed once or by --ask allow: sandbox-ai keep does not tick it, and "
                                "keeps it because you chose it.")
        if left:
            text += "\n\n" + tr("Left out:") + "\n" + self.left_lines(left)
        ids = [item["id"] for _, item in wanted]
        names = {item["id"]: printable(row["destination"]) for row, item in wanted}

        def go():
            self.said(tr("Working…"))
            self.working = True
            background(self.sai.keep_save, host, run, ids, timeout=120, work=True,
                       done=lambda saved, failed: self.keep_saved(names, saved, failed))
        self.ask_first(self, "net-keep", tr("Keep for later starts: {run}", run=printable(run)), self.on_host(text),
                       tr("Keep"), go)

    def keep_saved(self, names, result, error):
        self.working = False
        if error is not None:
            self.fail(tr("Not kept: {error}", error=printable_text(error)[-400:]))
            return
        missing = [name for ident, name in names.items() if ident not in result["saved"]]
        said = tr("Kept in {project}: {what}", project=printable(result["project"] or "?"),
                  what=printable(" ".join(result["added"])) or tr("nothing new"))
        if missing:
            self.fail(tr("{what}: not saved (it is not listed any more, or sandbox-ai keep never saves it).",
                         what=", ".join(missing)) + ("\n" + said if result["saved"] else ""))
        else:
            self.said(said[-400:])
        self.refresh()

    # -- remove at the next start

    def is_project_row(self, row):
        return bool(row.get("start")) and row.get("source") == "project" and isinstance(row.get("reach"), dict)

    def is_option_row(self, row):
        return bool(row.get("start")) and row.get("source") == "option" and isinstance(row.get("reach"), dict)

    def show_next_start(self):
        """Remove at the next start…: what the start opened comes from its project file or, for a kept session, its saved
        options - taken out of there (shown, asked first, then written as the Board's Apply writes a project file) so
        that a later start does not have it. The running one keeps it until it ends. What comes from elsewhere (its
        provider, the policy, an approval, a start's own command line) says where it comes from and what to do."""
        rows = [row for row in self.selection() if not row.get("revoke")]
        target = self.target()
        if self.ended or not rows or target is None:
            return
        host, session = target[0], self.owner.session
        paths = sorted({row["reach"]["detail"] for row in rows if self.is_project_row(row) and
                        row["reach"].get("detail")})
        saved = bool(session) and any(self.is_option_row(row) for row in rows)
        if not paths and not saved:
            self.next_read(rows, target, {}, None)
            return
        self.said(tr("Reading where it comes from…"))
        self.working = True
        background(self.read_next, paths, host, session if saved else None, timeout=90,
                   done=lambda result, error: self.next_read(rows, target, result, error))

    def read_next(self, paths, host, session):
        """In a thread: the project files of PATHS (this machine's: the app's own review, no link followed; a host's: as
        its sandbox-ai reads it, host_project.review) and the saved options of SESSION on HOST."""
        found = {"files": {}, "options": None, "error": None}
        for path in paths:
            try:
                found["files"][path] = ("ok", self.review_file(host, path))
            except (OSError, ValueError) as exc:
                found["files"][path] = ("error", printable_text(exc))
        if session:
            try:
                found["options"] = self.sai.session_saved_options(host, session)
            except ValueError as exc:
                found["error"] = printable_text(exc)
        return found

    def review_file(self, host, path):
        if host == LOCAL:
            return self.sai.review_project(os.path.dirname(path))
        from . import host_project
        return host_project.review(self.sai, host, os.path.dirname(path))

    def next_read(self, rows, target, result, error):
        """Where the rows come from is read: ask what can be taken out, say what cannot."""
        self.working = False
        if self.ended:
            return
        if error is not None:
            self.fail(printable_text(error))
            return
        self.said("")
        host, run = target
        launcher = getattr(self.sai, "launcher", None)
        files, saved = result.get("files") or {}, result.get("options")
        projects, session, left = {}, [], []
        if result.get("error"):
            left.append(tr("The saved options of the session {name} cannot be read: {error}",
                           name=printable(self.owner.session), error=result["error"]))
        for row in rows:
            what, reach = printable(row["destination"]), row.get("reach") or {}
            if self.is_project_row(row):
                path = reach.get("detail")
                state, review = files.get(path, ("error", tr("not read")))
                if not path:
                    left.append(start_hint(row))
                elif state != "ok":
                    left.append(tr("{what}: the project file {path} cannot be read: {error}", what=what,
                                   path=printable(path), error=printable_text(review)))
                elif review.problems:
                    left.append(tr("{what}: {path} cannot be used as it is ({problems}): look at it on the Board.",
                                   what=what, path=printable(path), problems=printable("; ".join(review.problems))))
                elif not review.trusted or review.changed:
                    left.append(tr("{what}: {path} is not the version you trusted last (it was changed since - by the "
                                   "agent or another window): look at it on the Board first; Apply there writes and "
                                   "trusts what you see.", what=what, path=printable(path)))
                else:
                    found = nxt.removals(reach, review.document.get("options") or [], launcher)
                    if not found:
                        left.append(tr("{what}: the project file {path} has not got it any more (the start read an "
                                       "older version): there is nothing to remove there.", what=what,
                                       path=printable(path)))
                        continue
                    entry = projects.setdefault(path, {"review": review, "found": []})
                    entry["found"] += [one for one in found if one not in entry["found"]]
            elif self.is_option_row(row) and saved is not None:
                found = nxt.removals(reach, saved["options"], launcher)
                if found:
                    session += [one for one in found if one not in session]
                else:
                    left.append(start_hint(row))
            else:
                left.append(start_hint(row))
        left = list(dict.fromkeys(left))
        board = any(self.is_project_row(row) for row in rows) and callable(self.owner.board)
        extra = (tr("Show on the Board"), self.owner.board) if board else None
        if not projects and not session:
            self.strip.note("\n\n".join(left), extra)
            return
        steps, parts = [], []
        for path, entry in projects.items():
            review = entry["review"]
            document = copy.deepcopy(review.document)
            document["options"] = nxt.without(document.get("options") or [], entry["found"], launcher)
            new_text = json.dumps(document, indent=2) + "\n"
            diff = "\n".join(list(difflib.unified_diff(
                review.data.decode("utf-8", "replace").splitlines(), new_text.splitlines(), tr("the project file now"),
                tr("without it"), lineterm=""))[:60])
            entry.update(path=path, directory=os.path.dirname(path), document=document, diff=diff)
            steps.append(entry)
            parts.append("- " + tr("the project file {path}: {what}", path=printable(path),
                                   what=", ".join(nxt.words(o, v) for o, v in entry["found"])))
        if session:
            parts.append("- " + tr("the saved options of the session {name}: {what}", name=printable(self.owner.session),
                                   what=", ".join(nxt.words(o, v) for o, v in session)))
        text = tr("Take this out for the next start?") + "\n" + "\n".join(parts)
        if any(o == "--allow-domain" for entry in steps for o, _ in entry["found"]) or \
                any(o == "--allow-domain" for o, _ in session):
            text += "\n" + tr("(--allow-domain also opens every name below the domain: they go with it.)")
        text += "\n\n" + tr("{run} keeps what its start opened until it ends: a running sandbox cannot take it back. "
                            "A start after it goes without.", run=printable(run))
        if steps:
            text += "\n\n" + tr("The project file is written again without it and trusted as it is then, as Apply on "
                                "the Board does (what it holds now is kept as a copy). The changes:") + "\n" + "\n".join(
                printable_text(entry["diff"]) for entry in steps)
        if session:
            text += "\n\n" + tr("The session is not started: its saved options are changed, and its later starts "
                                "(resume) go without it.")
        if left:
            text += "\n\n" + tr("Not removable here:") + "\n" + "\n\n".join(left)
        plan = {"projects": steps, "session": session, "name": self.owner.session, "host": host, "left": left,
                "extra": extra}
        self.ask_first(self, "session-options-drop" if session else "project-trust", tr("Remove at the next start"),
                       self.on_host(text), tr("Remove at the next start"), lambda: self.write_next_start(plan))

    def write_next_start(self, plan):
        self.said(tr("Working…"))
        self.working = True
        background(self.write_next, plan, timeout=150, work=True,
                   done=lambda result, error: self.next_written(plan, result, error))

    def write_next(self, plan):
        """In a thread: each project file written as the Board's Apply writes it (the file read again first: one that
        changed since the question is never written over; write_project keeps a copy of what it replaces and trusts
        exactly what it wrote), then the session's saved options changed. -> (lines done, errors)."""
        done, errors = [], []
        for entry in plan["projects"]:
            what = ", ".join(nxt.words(o, v) for o, v in entry["found"])
            try:
                if self.review_file(plan["host"], entry["path"]).digest != entry["review"].digest:
                    raise ValueError(tr("{path} changed meanwhile: look at it again.", path=printable(entry["path"])))
                if plan["host"] == LOCAL:
                    self.sai.write_project(entry["directory"], entry["document"])
                else:  # written over that host's SFTP and trusted by its sandbox-ai
                    from . import host_project
                    host_project.write(self.sai, plan["host"], entry["directory"], entry["document"])
                done.append(tr("Removed from {path}: {what}", path=printable(entry["path"]), what=what))
            except (OSError, ValueError) as exc:
                errors.append(tr("Not removed from {path}: {error}", path=printable(entry["path"]),
                                 error=printable_text(exc)[-300:]))
        if plan["session"]:
            try:
                self.sai.session_drop_options(plan["host"], plan["name"], [nxt.spec_of(o, v) for o, v in plan["session"]])
                done.append(tr("Removed from the saved options of the session {name}: {what}",
                               name=printable(plan["name"]), what=", ".join(nxt.words(o, v) for o, v in plan["session"])))
            except ValueError as exc:
                errors.append(tr("Not removed from the saved options of the session {name}: {error}",
                                 name=printable(plan["name"]), error=printable_text(exc)[-300:]))
        return done, errors

    def next_written(self, plan, result, error):
        self.working = False
        if error is not None:
            self.fail(tr("Not removed: {error}", error=printable_text(error)[-400:]))
            return
        done, errors = result
        if errors:
            self.fail("\n".join(errors))
        if done:
            self.said("\n".join(done)[-400:])
            self.strip.note("\n".join(done) + "\n\n" + tr(
                "The running sandbox keeps it until it ends: a running sandbox cannot take back what its start "
                "opened. A start after it goes without."), plan["extra"])

    # -- reading

    def apply(self, token, result, error, run=None, target=None):
        if token != self.generation:
            return
        ok = error is None and result is not None and result[0] == 0
        text = result[1] if ok else None
        if ok and text == self.last_read and self.rows_run is not None:
            self.reading = None  # (what it says is what is shown: nothing is built again)
        else:
            super().apply(token, result, error, run, target)
            self.last_read = text
        why = printable_text(str(error) if error is not None else
                             ((result[2] or result[1]).strip() if result else ""))
        if self.pending is not None:
            kept, self.pending = self.pending, None
            if not ok:
                self.said(tr("Revoked; the list cannot be read again to check it: {error}", error=why))
            else:
                present = {row_identity(row) for row in self.rows}
                left = [name for key, name in kept if key in present]
                if left:
                    self.fail(tr("Not applied: still allowed: {what}", what=", ".join(left)))
                else:
                    self.said(tr("Revoked."))
        self.working = False
        self.owner.after_read(ok, "" if ok else why)
        self.update_buttons()

    def set_ended(self):
        self.ended = True
        self.strip.close_strip()
        self.update_buttons()


class AllowancesWindow(QDialog):
    """Network allowances of RUN (on HOST): the window. TITLE: the name the app shows it by (default RUN); RECORD: its
    run record (its security mode); ALIVE() - False once the run no longer runs (the Sessions page's state), None when
    not known; BOARD(): shows its project on the Board; TYPED(): the older typed form of Revoke… (Network ▸ Revoke…
    before this window); SESSION: the name of its kept session (whose saved options Remove at the next start… changes),
    None for a run without one."""

    def __init__(self, parent, sai, host, run, title=None, record=None, alive=None, board=None, typed=None,
                 session=None):
        super().__init__(parent)
        self.host, self.run_name, self.session = host or LOCAL, run, session or None
        self.alive_check, self.board, self.typed = alive, board, typed
        self.ended, self.refresh_on_activate = False, False
        where = "" if self.host == LOCAL else " " + tr("on {host}", host=printable(self.host))
        self.name = printable(title or run)
        self.setWindowTitle(tr("Network allowances of {run}", run=self.name) + where)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        layout = QVBoxLayout(self)
        self.notice = plain_label("", role="notice-error", selectable=True)
        self.notice.setAccessibleName(tr("State of the run"))
        self.notice.hide()
        layout.addWidget(self.notice)
        self.header = RunHeader(self.host, run, record)
        self.panel = AllowancesPanel(sai, self.header, self)
        layout.addWidget(self.panel, 1)
        row = QHBoxLayout()
        # The URL guard's protections (URLs in requests, proxy requests, relays ...) are lifted in a window of their own.
        self.test_actions_button = QPushButton(tr("Security test allowances…"))
        self.test_actions_button.setToolTip(tr("Lift the URL guard's protections for this run now: URLs in requests, "
                                               "proxy requests, relay services, callback services"))
        self.test_actions_button.clicked.connect(lambda _=False: self.open_test_actions())
        row.addWidget(self.test_actions_button)
        # A server whose certificate the system does not trust (allow it for a host, trust its CA, pass it unopened).
        self.certificates_button = QPushButton(tr("Certificates and TLS…"))
        self.certificates_button.setToolTip(tr("A server whose certificate the system does not trust, for this run now: "
                                               "allow or deny it per host, trust a CA file for a host, pass a host's TLS "
                                               "unopened"))
        self.certificates_button.clicked.connect(lambda _=False: self.open_certificates())
        row.addWidget(self.certificates_button)
        row.addStretch(1)
        close = QPushButton(tr("Close"))
        close.clicked.connect(lambda _=False: self.close())
        row.addWidget(close)
        layout.addLayout(row)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(FOLLOW_MS[self.host == LOCAL])
        self.resize(980, 640)
        self.panel.refresh()

    def open_test_actions(self):
        """Security test allowances…: the window of this run's URL guard decisions (test_actions_window)."""
        from . import test_actions_window
        test_actions_window.open_window(self.parent() or self, self.panel.sai, self.host, self.run_name, title=self.name,
                                        alive=self.alive_check)

    def open_certificates(self):
        """Certificates and TLS…: the window of this run's untrusted-certificate settings (certificates_window)."""
        from . import certificates_window
        certificates_window.open_window(self.parent() or self, self.panel.sai, self.host, self.run_name, title=self.name,
                                        alive=self.alive_check)

    def type_revoke(self):
        """Revoke by typing…: the older form, opened by the page (the list is read again when this window is active
        again)."""
        if callable(self.typed) and not self.ended:
            self.refresh_on_activate = True
            self.typed()

    def tick(self):
        """Follow the run: read the list again unless a read or a command is under way; end when the run ended."""
        if self.ended or not alive(self):
            return
        if self.alive_check is not None and self.alive_check() is False:
            self.end()
            return
        panel = self.panel
        if panel.reading is None and not panel.working and not panel.strip.isVisibleTo(self):
            panel.refresh()

    def after_read(self, ok, error):
        """The panel read the list (OK) or could not (ERROR: what it said): a run that no longer runs ends the
        window."""
        if self.ended or not alive(self):
            return
        if self.alive_check is not None and self.alive_check() is False or (not ok and ENDED.search(error or "")):
            self.end()

    def end(self):
        """The run ended: said in the window, its actions off; what it had stays listed."""
        if self.ended:
            return
        self.ended = True
        self.timer.stop()
        self.notice.setText(tr("{run} has ended: nothing can be changed any more. The list is what it had last.",
                               run=self.name))
        self.notice.show()
        self.panel.set_ended()

    def event(self, event):
        if event.type() == QEvent.Type.WindowActivate and self.refresh_on_activate and not self.ended:
            self.refresh_on_activate = False
            if self.panel.reading is None:
                self.panel.refresh()
        return super().event(event)

    def closeEvent(self, event):  # noqa: N802
        self.timer.stop()
        super().closeEvent(event)


def open_window(parent, sai, host, run, **kwargs):
    """The window of RUN's allowances (on HOST): the one open raised, else a new one shown (not modal)."""
    key = (host or LOCAL, run)
    window = WINDOWS.get(key)
    if window is not None and alive(window):
        if window.isMinimized():
            window.showNormal()
        window.raise_()
        window.activateWindow()
        window.panel.refresh()
        return window
    window = AllowancesWindow(parent, sai, host or LOCAL, run, **kwargs)
    WINDOWS[key] = window
    window.destroyed.connect(lambda _=None, k=key: WINDOWS.pop(k, None))
    show_modeless(window)
    return window


# (what the page of net show gives the section: the rows are the section's own)
allowed_rows = sections.allowed_rows
