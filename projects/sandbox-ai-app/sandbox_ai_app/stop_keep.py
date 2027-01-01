"""What a start got during its run that its project file lacks, asked about when it is stopped (`sandbox-ai keep NAME
--json` on its host: its project file there). One code for every place of the app that ends a sandbox - Sessions'
Stop, Stop all, their menus, a terminal tab's Close, the operator window's Stop…, the Board's tile, the system
monitor, a new start's "stop the session there": read_lists() in the background first, then the Stop question
itself (widgets.ask_first with keep=: a tick per item, grouped by kind, under the file's path - Stop and save, Stop
without saving, Cancel), then save_first() in each stop's thread. The emergency stop asks nothing (it cuts the
network).

The host's keep_at_stop decides (the listing's "setting"): ask - the list in the Stop question; save - the ticked
items saved unasked before the stop, and a notice says what and how to take it back; off - nothing. Nothing to save
(or an older sandbox-ai there): the Stop question as before."""
from __future__ import annotations

import threading

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from . import applog, widgets
from .files import printable, printable_text
from .i18n import N_, tr
from .ui_hooks import short_notice

LOCAL = "local"
KIND_TITLES = {"host": N_("Hosts"), "wildcard": N_("Host wildcards"), "address": N_("Addresses"),
               "network": N_("Networks"), "dns": N_("DNS"), "host-port": N_("Host ports"), "device": N_("Devices"),
               "workspace": N_("Workspaces"), "mount": N_("Mounts"), "mcp": N_("MCP servers"),
               "helper": N_("Helpers"), "companion": N_("Companions"), "kit": N_("Kits"), "plugin": N_("Plugins"),
               "toolchain": N_("Toolchains"), "limit": N_("Limits"), "mode": N_("Security mode")}
KEPT_TITLES = {"host": N_("Host"), "domain": N_("Domain"), "address": N_("Address"), "network": N_("Network"),
               "host-port": N_("Host port"), "dns": N_("DNS"), "tls": N_("TLS exception"),
               "decision": N_("Decision"), "pentest": N_("Security test setting"), "preset": N_("Preset")}
KEPT_SOURCES = {"project file": N_("in the project file"), "approved always": N_("approved always")}
SOURCES = {"net allow": N_("allowed by you"), "auto-approval": N_("allowed by --ask allow"),
           "unrecorded": N_("no record who opened it"), "devices add": N_("added by you"),
           "workspace add": N_("added by you"), "mcp attach": N_("added by you"), "agents add": N_("added by you"),
           "kits attach": N_("added by you"), "toolchain attach": N_("added by you"), "limits": N_("set by you"),
           "mode": N_("set by you")}


class StopAnswer:
    """The answer of a Stop question with the lists: true (go ahead); CHOSEN {(host, name): [ids]} to save first
    ({}: Stop without saving)."""

    def __init__(self, chosen=None):
        self.chosen = dict(chosen or {})

    def __bool__(self):
        return True


def source_text(item):
    if item.get("source") == "approval":
        return {"once": tr("approved once"), "always": tr("approved always")}.get(item.get("scope"),
                                                                                  tr("approved for the run"))
    text = SOURCES.get(item.get("source"))
    return tr(text) if text else printable(item.get("source") or "")


def value_text(item):
    if item.get("kind") == "dns" and (item.get("option") or [None])[0] == "--dns":
        return tr("real DNS")
    return printable(item.get("value") or "")


def offered(listing):
    return [item for item in (listing or {}).get("items") or [] if item.get("offered")]


def asking(found):
    """{key: listing} of FOUND whose host asks (keep_at_stop ask) and that has something to save there."""
    return {key: listing for key, listing in (found or {}).items()
            if listing and listing.get("setting") == "ask" and listing.get("can_save") and offered(listing)}


def unsavable(found):
    """The lines saying why nothing of a start can be saved, where something would be offered (ask only)."""
    return [tr("Nothing of {name} can be saved: {why}", name=printable(key[1]), why=printable_text(listing.get("why")
                                                                                                    or "")[:300])
            for key, listing in (found or {}).items()
            if listing and listing.get("setting") == "ask" and not listing.get("can_save") and offered(listing)]


def read_lists(sai, targets):
    """{(host, name): listing} of TARGETS [(host, name)] - slow (a command on each host): only in the background.
    A start whose host has no such command, that does not run, or whose list cannot be read is left out (its stop
    asks as before)."""
    found = {}
    if not hasattr(sai, "keep_list"):
        return found
    for host, name in targets:
        if host == LOCAL and getattr(sai, "keep_at_stop", lambda: "ask")() == "off":
            continue  # (this machine's setting: nothing to read)
        try:
            listing = sai.keep_list(host, name)
        except Exception as exc:  # noqa: BLE001 - its stop goes on without the list
            applog.swallowed("stop_keep", f"the list of {name} on {host} was not read: its stop asks as before", exc)
            continue
        if listing is not None:
            found[(host, name)] = listing
    return found


def with_lists(owner, sai, targets, then, source=None, runner=None):
    """THEN(found) on the GUI thread once the lists of TARGETS were read in the background (read_lists; RUNNER: the
    page's own background, widgets.background by default)."""
    targets = [(host, name) for host, name in targets if name]
    if not targets or not hasattr(sai, "keep_list"):
        then({})
        return
    (runner or widgets.background)(read_lists, sai, targets, owner=owner, source=source, timeout=60 + 30 * len(targets),
                       what=f"what {len(targets)} start(s) got during their run (sandbox-ai keep --json)",
                       done=lambda found, error: then(found if error is None and isinstance(found, dict) else {}))


def read_team_lists(sai, host, teams):
    """({(host, member's start): listing}, the teams whose host answered) of TEAMS on HOST - slow (a command there):
    only in the background. An older host, a team that does not run: left out (its stop asks as before)."""
    found, answered = {}, set()
    if not hasattr(sai, "keep_team_list"):
        return found, answered
    if host == LOCAL and getattr(sai, "keep_at_stop", lambda: "ask")() == "off":
        return found, answered
    for team in teams:
        try:
            lists = sai.keep_team_list(host, team)
        except Exception as exc:  # noqa: BLE001 - its stop goes on without the list
            applog.swallowed("stop_keep", f"the lists of team {team} on {host} were not read", exc)
            continue
        if lists is not None:
            for listing in lists.values():
                listing["team"] = team
            found.update(lists)
            answered.add(team)
    return found, answered


def with_team_lists(owner, sai, host, teams, then, source=None, runner=None):
    """THEN(found, answered) on the GUI thread once the members' lists of TEAMS on HOST were read in the background
    (read_team_lists)."""
    if not teams or not hasattr(sai, "keep_team_list"):
        then({}, set())
        return
    (runner or widgets.background)(read_team_lists, sai, host, list(teams), owner=owner, source=source,
                                   timeout=90 + 60 * len(teams),
                                   what=f"what the members of {len(teams)} team(s) got during their run "
                                        "(sandbox-ai keep --team --json)",
                                   done=lambda result, error: then(*(result if error is None and isinstance(
                                       result, tuple) else ({}, set()))))


def to_save(answer, found, key):
    """The ids of KEY to save before its stop: what the Stop question's ANSWER ticked; where its host saves unasked
    (keep_at_stop save), its ticked items."""
    if isinstance(answer, StopAnswer) and key in asking(found):
        return list(answer.chosen.get(key) or [])
    listing = (found or {}).get(key)
    if listing and listing.get("setting") == "save" and listing.get("can_save"):
        return [item["id"] for item in offered(listing) if item.get("ticked")]
    return []


def save_first(sai, answer, found, key):
    """Before the stop of KEY (in its background thread: slow, a command on its host): the items to save (to_save)
    saved into its project file - refused: ValueError, and the stop does not go on. What was saved is kept for
    said()."""
    ids = to_save(answer, found, key)
    if ids:
        # (one at a time: the stops of several starts run side by side - row_work - and two of one project write
        # the same project file)
        with SAVING:
            result = sai.keep_save(key[0], key[1], ids)
        if result.get("saved"):
            SAID.append((key, result))


SAVING = threading.Lock()  # save_first: one write of a project file at a time


SAID = []  # [(key, keep_save result)] saved before a stop, said by said() on the GUI thread


def said(parent):
    """The notice of what was saved before the stops that ended (SAID), with how to take it back."""
    from .short_notices import short_notice
    while SAID:
        (host, name), result = SAID.pop(0)
        what = ", ".join(printable(ident.partition(":")[2]) for ident in result["saved"][:12]) + (
            " …" if len(result["saved"]) > 12 else "")
        # (audit r4 P18: it named the wizard's trust command to type; the Board does both)
        text = tr("{name}: saved into {path}: {what}. To take it back: take it off the Board and press Apply there.",
                  name=printable(name), what=what, path=printable(result.get("project") or ""))
        short_notice(parent, tr("Saved for later starts"), text if host == LOCAL else
                     tr("On {host}: {text}", host=printable(host), text=text))


class StopKeepDialog(QDialog):
    """The Stop question with the lists FOUND ({(host, name): listing}): TEXT, then per start the project file's path
    and its items, a tick box each, grouped by kind (ticked as the list says), what is never saved below with why;
    Stop and save / Stop without saving / Cancel (the default). chosen(): {key: [ids]} of the ticked ones."""

    def __init__(self, parent, title_text, text, found):
        super().__init__(parent)
        self.setWindowTitle(str(title_text))
        self.setObjectName("stop_keep_dialog")
        self.boxes = {}
        self.answer = None
        layout = QVBoxLayout(self)
        layout.addWidget(widgets.wrapping_text(text))
        body = QWidget()
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 0, 0)
        several = len(found) > 1
        # one project file for all of them (a team's members share its workspace): named once, the items per start
        shared = several and len({(key[0], listing.get("project")) for key, listing in found.items()}) == 1
        if shared:
            host, listing = next(iter(found)), next(iter(found.values()))
            heading = tr("Save into {path}?", path=printable(listing.get("project") or ""))
            column.addWidget(widgets.plain_label(heading if host[0] == LOCAL else
                                                 tr("On {host}: {text}", host=printable(host[0]), text=heading),
                                                 selectable=True))
        for key, listing in found.items():
            host, name = key
            where = printable(listing.get("project") or "")
            if shared:
                heading = printable(name)
            else:
                heading = tr("{name}: save into {path}?", name=printable(name), path=where) if several else \
                    tr("Save into {path}?", path=where)
                if host != LOCAL:
                    heading = tr("On {host}: {text}", host=printable(host), text=heading)
            label = widgets.plain_label(heading, selectable=True)
            if shared:
                label.setProperty("role", "heading")
            column.addWidget(label)
            items = offered(listing)
            for kind, title in KIND_TITLES.items():
                of = [item for item in items if item.get("kind") == kind]
                if not of:
                    continue
                label = QLabel(tr(title))
                label.setProperty("role", "heading")
                column.addWidget(label)
                for item in of:
                    box = QCheckBox(f"{value_text(item)} ({source_text(item)}"
                                    + (f"; {tr('also kept in the session')}" if item.get("session") else "") + ")")
                    box.setChecked(bool(item.get("ticked")))
                    box.setAccessibleName(value_text(item))
                    box.setToolTip(widgets.safe_tooltip(" ".join(printable(o) for o in item.get("option") or [])))
                    self.boxes.setdefault(key, []).append((item["id"], box))
                    column.addWidget(box)
            never = [item for item in listing.get("items") or [] if not item.get("offered")]
            for item in never:
                column.addWidget(widgets.plain_label(tr("Never saved: {what} ({why})", what=value_text(item),
                                                        why=printable_text(item.get("why") or "")[:300]),
                                                     role="notice"))
        column.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)
        layout.addWidget(widgets.explanation(tr("Ticked: what you gave for the run or longer. Not ticked: approved "
                                                "once, or not by you. What is saved, every later start of the "
                                                "project gets.")))
        row = QHBoxLayout()
        row.addStretch(1)
        self.save_button = QPushButton(tr("Stop and save"))
        self.save_button.setProperty("role", "danger")
        self.plain_button = QPushButton(tr("Stop without saving"))
        self.cancel_button = QPushButton(tr("Cancel"))
        self.cancel_button.setDefault(True)
        self.cancel_button.setAutoDefault(True)
        for button in (self.save_button, self.plain_button, self.cancel_button):
            row.addWidget(button)
        layout.addLayout(row)
        self.save_button.clicked.connect(lambda _=False: self.done_with("save"))
        self.plain_button.clicked.connect(lambda _=False: self.done_with("plain"))
        self.cancel_button.clicked.connect(lambda _=False: self.reject())
        self.setMinimumWidth(520)

    def done_with(self, answer):
        self.answer = answer
        self.accept()

    def chosen(self):
        return {key: [ident for ident, box in pairs if box.isChecked()] for key, pairs in self.boxes.items()}


def ask(parent, title_text, text, found):
    """The Stop question with the lists FOUND (asking()): a StopAnswer, or False (Cancel)."""
    if widgets.AUTO_ANSWER is not None:  # tests: the ticked ones, or Cancel
        widgets.SHOWN.append((title_text, text, None))
        widgets.log_answer(parent, title_text, text, tr("Stop and save") if widgets.AUTO_ANSWER else tr("Cancel"))
        return StopAnswer({key: [i["id"] for i in offered(listing) if i.get("ticked")]
                           for key, listing in found.items()}) if widgets.AUTO_ANSWER else False
    dialog = StopKeepDialog(parent, title_text, text, found)
    widgets.exec_dropped(dialog)
    answer, chosen = dialog.answer, dialog.chosen()
    widgets.log_answer(parent, title_text, text, {"save": tr("Stop and save"), "plain": tr("Stop without saving")}
                       .get(answer, tr("Cancel")))
    if answer == "save":
        return StopAnswer(chosen)
    if answer == "plain":
        return StopAnswer({})
    return False


# --- a resumed session is offered what its last run released for the run (sandbox-ai keep NAME --last-run) --------

def read_again(sai, targets):
    """{(host, name): listing} of the stopped sessions TARGETS whose last run released something for the run that
    their resume offers again - slow (a command on each host): only in the background. Left out: an older host, one
    whose list cannot be read (its resume says it in its output), one whose again_at_resume is off or yes."""
    found = {}
    if not hasattr(sai, "again_list"):
        return found
    for host, name in targets:
        try:
            listing = sai.again_list(host, name)
        except Exception as exc:  # noqa: BLE001 - its resume goes on and says what it did not release again
            applog.swallowed("stop_keep", f"the last run's releases of {name} on {host} were not read", exc)
            continue
        if listing is not None and listing.get("setting") == "ask" and offered(listing):
            found[(host, name)] = listing
    return found


def with_again(owner, sai, targets, then, source=None, runner=None):
    """THEN(found) on the GUI thread once read_again of TARGETS is done."""
    targets = [(host, name) for host, name in targets if name]
    if not targets or not hasattr(sai, "again_list"):
        then({})
        return
    (runner or widgets.background)(read_again, sai, targets, owner=owner, source=source, timeout=60 + 30 * len(targets),
                                   what=f"what {len(targets)} session(s) released for their last run",
                                   done=lambda found, error: then(found if error is None and isinstance(found, dict)
                                                                  else {}))


def again_words(answer, key):
    """The words a resume of KEY (host, name) gets from ANSWER (ask_again's): --again, --again-only=ID ...,
    --no-again, or none (nothing was asked about it); and --take-kept or --no-take-kept where it was asked about what
    you kept 'always' (ask_kept's answer, in the same dict under (host, name, "kept"))."""
    kept = kept_words(answer, key)
    if not answer or key not in answer:
        return kept
    ids, every = answer[key]
    if not ids:
        return ["--no-again", *kept]
    # Exactly the ids the dialog showed and ticked, never a bare --again (all ticked too): what an end of the run
    # added after the list was read is not released unseen (review 2026-12-21 r5 M1).
    return [*(f"--again-only={ident}" for ident in ids), *kept]


# --- what you kept 'always' that its start does not read (sandbox-ai keep NAME --kept-always) --------------------

def kept_offered(listing):
    """The items of a kept_list that the next start lacks and taking in can add."""
    return [item for item in (listing or {}).get("items") or [] if item.get("offered") and not item.get("applied")]


def read_kept(sai, targets):
    """{(host, name): listing} of the sessions TARGETS whose next start does not read the project file and so lacks
    what you kept 'always' in it - slow (a command on each host): only in the background. Left out: an older host, one
    whose list cannot be read (its resume says what is lacking, in its output), one that lacks nothing."""
    found = {}
    if not hasattr(sai, "kept_list"):
        return found
    for host, name in targets:
        try:
            listing = sai.kept_list(host, name)
        except Exception as exc:  # noqa: BLE001 - its resume goes on and says what it did not take in
            applog.swallowed("stop_keep", f"what was kept always for {name} on {host} was not read", exc)
            continue
        if listing is not None and kept_offered(listing):
            found[(host, name)] = listing
    return found


def with_kept(owner, sai, targets, then, source=None, runner=None):
    """THEN(found) on the GUI thread once read_kept of TARGETS is done."""
    targets = [(host, name) for host, name in targets if name]
    if not targets or not hasattr(sai, "kept_list"):
        then({})
        return
    (runner or widgets.background)(read_kept, sai, targets, owner=owner, source=source, timeout=60 + 30 * len(targets),
                                   what=f"what was kept always for {len(targets)} session(s)",
                                   done=lambda found, error: then(found if error is None and isinstance(found, dict)
                                                                  else {}))


def kept_words(answer, key):
    """--take-kept or --no-take-kept for KEY (host, name) from ANSWER, or none (it was not asked)."""
    value = (answer or {}).get((*key, "kept"))
    return [] if value is None else ["--take-kept"] if value else ["--no-take-kept"]


def kept_why(found):
    """The reason the start lacks its kept allowances, from the first item's why (one start: one reason)."""
    for listing in found.values():
        for item in kept_offered(listing):
            if item.get("why"):
                return printable(item["why"])
    return ""


def ask_kept(parent, found, run=None, restart=False):
    """One question for FOUND {(host, name): listing}: "These N allowances you chose 'always' for are not part of this
    start (why): take them in now?" with the allowances listed under each start's name - Take them in (for this start),
    Start without (the next start asks again), Cancel. {(host, name, "kept"): True or False} or None on Cancel.
    RUN: a test's stand-in for exec(). RESTART: the buttons say Restart (the session is started again)."""
    dialog = QDialog(parent)
    dialog.setWindowTitle(tr("Take in what you kept always?"))
    layout = QVBoxLayout(dialog)
    holder = QWidget()
    rows = QVBoxLayout(holder)
    total = 0
    for key, listing in found.items():
        host, name = key
        items = kept_offered(listing)
        total += len(items)
        rows.addWidget(QLabel(printable(name) if host == LOCAL else tr("{name} on {host}", name=printable(name),
                                                                       host=printable(host))))
        for item in items:
            rows.addWidget(widgets.plain_label(f"{tr(KEPT_TITLES.get(item['kind'], item['kind']))}: "
                                               f"{value_text(item)} ({tr(KEPT_SOURCES.get(item['source'], item['source']))})"))
    layout.addWidget(widgets.plain_label(
        tr("These {count} allowances you chose 'always' for are not part of this start ({why}): take them in now?",
           count=total, why=kept_why(found) or tr("it does not read the project file")))
        if total != 1 else widgets.plain_label(
        tr("This allowance you chose 'always' for is not part of this start ({why}): take it in now?",
           why=kept_why(found) or tr("it does not read the project file"))))
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(holder)
    layout.addWidget(scroll, 1)
    layout.addWidget(widgets.explanation(tr("Taken in, they hold for this start only; the project file is not "
                                            "changed.")))
    chosen = {"value": None}
    buttons = QHBoxLayout()
    yes = QPushButton(tr("Take them in"))
    yes.setProperty("role", "primary")
    no = QPushButton(tr("Restart without them") if restart else tr("Start without"))
    no.setToolTip(tr("This start does not have them; the next start asks again"))
    cancel = QPushButton(tr("Cancel"))
    for button in (yes, no, cancel):
        button.setAutoDefault(False)
        buttons.addWidget(button)

    def answer(take):
        chosen["value"] = {(*key, "kept"): take for key in found}
        dialog.accept()
    yes.clicked.connect(lambda _=False: answer(True))
    no.clicked.connect(lambda _=False: answer(False))
    cancel.clicked.connect(dialog.reject)
    layout.addLayout(buttons)
    (run or (lambda d: d.exec()))(dialog)
    return chosen["value"]


def kept_after(page, sai, host, name, words, then, restart=True, source=None, runner=None):
    """After the again question's WORDS: the question about what you kept 'always' that the start of the session NAME on
    HOST does not read (read in the background, then ask_kept); THEN(words + --take-kept / --no-take-kept) on the GUI
    thread, or the words as they are where nothing is lacking (an older host, a start that reads its project file).
    Cancel: THEN is not called."""
    def asked(found):
        if (host, name) not in found:
            then(words)
            return
        answer = ask_kept(page, found, restart=restart)
        if answer is not None:
            then([*words, *kept_words(answer, (host, name))])
    with_kept(page, sai, [(host, name)], asked, source=source, runner=runner)


def older_said(page, host, version):
    """A short notice: the sandbox-ai on HOST (VERSION) is older than the answers of this restart's questions."""
    from . import backend
    # (noted as too old: the notice is then the warning with "Update sandbox-ai on HOST" - no pointer to the page
    # Hosts in a toast that goes by itself, audit r3 A9)
    short_notice(page, tr("{host} is older", host=printable(host)),
                 backend.too_old(tr("sandbox-ai {version} there does not take the answers of this restart: it ran "
                                    "without them.", version=printable(version)), host))


def again_before(page, sai, host, name, then, restart=True, source=None, runner=None, kept=False, command=None):
    """The question of a restart or resume that runs without a terminal (a command in the background: no terminal to
    ask on, so sandbox-ai releases nothing again unasked - the user 2026-12-01: new approvals were lost at a restart):
    what the run of the session NAME on HOST released for the run (`keep NAME --last-run`: of a running session
    what its restart would offer, of a stopped one what its last run released), read in the background, then one
    question with it (ask_again). THEN(words) on the GUI thread with the words the command takes (again_words); []
    when there is nothing to ask about (an older host, again_at_resume yes or off, nothing released). Cancel: THEN is
    not called. RESTART: the question's buttons say Restart (False: Resume). The confirmation of the restart itself is
    the caller's, asked before. KEPT (every restart: resume, mode, mcp attach|start, agents add|swap): then the
    question about what you kept 'always' that its start does not read (kept_after), its answer --take-kept or
    --no-take-kept among the words. COMMAND (mode, mcp, agents): only what the sandbox-ai on HOST
    takes with it is asked (sai.restart_answers, bug class B2) - agents add|swap, run in a terminal tab, ask nothing
    there unless it takes both (that sandbox-ai asks on its terminal itself); a host known to be older is said."""
    if command is not None and hasattr(sai, "restart_answers"):
        known, version = sai.restart_answers(host, command)
        wanted = {"again", "kept"} if kept else {"again"}
        if version is not None and not wanted <= known and hasattr(sai, "restart_answers_checked"):
            # Its kept status says older - it may be days old (the host updated itself since): asked again in the
            # background first (sai.restart_answers_checked; class review R2B-2), then the same steps.
            def checked(found, error):
                taken = found if error is None and isinstance(found, tuple) and len(found) == 2 else (known, version)
                answers_for(page, sai, host, name, then, taken, wanted, restart, source, runner, kept, command)
            (runner or widgets.background)(sai.restart_answers_checked, host, command, owner=page, source=source,
                                           timeout=60, what=f"the sandbox-ai version on {host}", done=checked)
            return
        answers_for(page, sai, host, name, then, (known, version), wanted, restart, source, runner, kept, command)
        return
    ask_released(page, sai, host, name, then, restart, source, runner, kept)


def answers_for(page, sai, host, name, then, taken, wanted, restart, source, runner, kept, command):
    """again_before's steps once it is known which answers the sandbox-ai on HOST takes (TAKEN: restart_answers')."""
    known, version = taken
    if version is not None and not wanted <= known:
        older_said(page, host, version)
    if command == "agents" and (known is None or not wanted <= known):
        then([])
        return
    if known is not None and "again" not in known:
        if kept and "kept" in known:
            kept_after(page, sai, host, name, [], then, restart=restart, source=source, runner=runner)
        else:
            then([])
        return
    ask_released(page, sai, host, name, then, restart, source, runner, kept and known is not None and "kept" in known)


def ask_released(page, sai, host, name, then, restart, source, runner, kept):
    """again_before's question about what the run released (and then about what you kept, with KEPT)."""

    def finish(words):
        if kept:
            kept_after(page, sai, host, name, words, then, restart=restart, source=source, runner=runner)
        else:
            then(words)

    def asked(found):
        if (host, name) not in found:
            finish([])
            return
        released = ask_again(page, found, restart=restart)
        if released is not None:
            finish(again_words(released, (host, name)))
    with_again(page, sai, [(host, name)], asked, source=source, runner=runner)


def ask_again(parent, found, run=None, restart=False):
    """One question for FOUND {(host, name): listing}: its items ticked, each start's under its name - Resume and
    release the ticked again for this run (the main button), Resume without them (they are forgotten), Cancel.
    {key: (ticked ids, all of them)} or None on Cancel. RUN: a test's stand-in for exec(). RESTART: the buttons say
    Restart (the session is started again: the run that ends is the one whose releases are asked about)."""
    dialog = QDialog(parent)
    dialog.setWindowTitle(tr("Release again for this run?"))
    layout = QVBoxLayout(dialog)
    layout.addWidget(widgets.plain_label(tr("What their last run released for the run, not saved at the stop. "
                                            "Released again, it holds for this run alone; an address may belong to "
                                            "someone else by now.")))
    holder = QWidget()
    rows = QVBoxLayout(holder)
    boxes = {}
    for key, listing in found.items():
        host, name = key
        rows.addWidget(QLabel(printable(name) if host == LOCAL else tr("{name} on {host}", name=printable(name),
                                                                       host=printable(host))))
        for item in offered(listing):
            box = QCheckBox(f"{tr(KIND_TITLES.get(item['kind'], item['kind']))}: {value_text(item)} "
                            f"({source_text(item)})")
            box.setChecked(True)
            boxes.setdefault(key, []).append((item["id"], box))
            rows.addWidget(box)
        for item in listing.get("items") or []:
            if not item.get("offered"):
                rows.addWidget(widgets.plain_label(tr("Not offered: {what}: {why}", what=value_text(item),
                                                      why=printable(item.get("why") or "")), role="secondary"))
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(holder)
    layout.addWidget(scroll, 1)
    chosen = {"value": None}
    buttons = QHBoxLayout()
    yes = QPushButton(tr("Restart and release the ticked again") if restart else
                      tr("Resume and release the ticked again"))
    yes.setProperty("role", "primary")
    no = QPushButton(tr("Restart without them") if restart else tr("Resume without them"))
    no.setToolTip(tr("They are forgotten: a later resume does not offer them"))
    cancel = QPushButton(tr("Cancel"))
    for button in (yes, no, cancel):
        button.setAutoDefault(False)
        buttons.addWidget(button)

    def answer(release):
        chosen["value"] = {key: ([ident for ident, box in pairs if release and box.isChecked()],
                                 release and all(box.isChecked() for _, box in pairs))
                           for key, pairs in boxes.items()}
        dialog.accept()
    yes.clicked.connect(lambda _=False: answer(True))
    no.clicked.connect(lambda _=False: answer(False))
    cancel.clicked.connect(dialog.reject)
    layout.addLayout(buttons)
    (run or (lambda d: d.exec()))(dialog)
    return chosen["value"]

