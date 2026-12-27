"""The active board: going to the Board from a running (or paused) session shows what that session runs with NOW - the
options its start recorded (run.json "start_options", `sandbox-ai session parts NAME --json` on its host) with what
was added or taken out while it runs -, never the project folder's saved board silently (the user 2026-11-28: "wenn
man auf board wechselt von einem aktiven board, dann sollte dort auch das aktive board mit allen einstellungen wie es
gerade ist zu sehen sein. mit der info dass das das aktive board ist").

- A banner above the board says it: "Active board of NAME: what this session runs with now (started HH:MM, N changes
  since)"; when the saved board differs, one line says what differs, and "Show the saved board" / "Show the active
  board" switch between them.
- Two boards, two lineages (Board.lineage's rule: another context is another start): the active board is made from
  the run's facts; the saved board stays as it was left (its draft, its Undo) and is never overwritten. Edits on the
  active board are what the live parts make of them (Add now / Remove now / waits for a restart); nothing is written
  to the project's file unless the human saves - and Save says that the active board is what is saved, and where.
- When the session ends, the banner says it ended; the board stays readable as what it ran with.
- A run of an older sandbox-ai recorded no start options: its session's saved options stand for them, said so.

active_options and differences are plain functions (no Qt); BoardActive is BoardPage's part of it."""
from __future__ import annotations

import time

from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QVBoxLayout

from . import applog, backend, board as B, live_parts as LP
from . import said_fix
from .files import printable, printable_text
from .i18n import tr
from .widgets import background, plain_label, safe_tooltip, single_shot

LOCAL = "local"
SECRET_VALUED = ("--env", "--mcp-env")  # recorded by NAME only (a value may be a secret): taken from the saved options
OLDER = "recorded no start options"  # (session_parts' note of a run of an older sandbox-ai)
PER_VALUE = ("workspace", "mount", "mcp", "service", "companion", "helper")  # parts named with their value


def env_values(saved):
    """{(option, NAME)}: VALUE of --env NAME=VALUE / --mcp-env SERVER:NAME=VALUE in the session's saved options
    SAVED (launcher words)."""
    found, index, words = {}, 0, [str(word) for word in saved or ()]
    while index < len(words):
        word = words[index]
        index += 1
        name, separator, value = word.partition("=")
        if name not in SECRET_VALUED:
            continue
        if not separator:
            if index >= len(words):
                break
            value = words[index]
            index += 1
        found[(name, value.partition("=")[0])] = value
    return found


def active_options(data, saved=()):
    """(launcher options, [option left out]) of the active board: every part of DATA (session parts' "parts") as the
    start option it is. --env and --mcp-env are recorded by NAME only: their value comes from the session's saved
    options SAVED where those name them, else the option is left out (named in the second list)."""
    values, words, left = env_values(saved), [], []
    for part in data.get("parts") or []:
        option = [str(word) for word in part.get("option") or []]
        if not option or not option[0].startswith("--"):
            continue
        if option[0] in SECRET_VALUED and len(option) == 2:
            value = values.get((option[0], option[1]))
            if value is None:
                left.append(" ".join(option))
                continue
            option = [option[0], value]
        words += option
    return words, left


def changes(data):
    """How many parts were added or taken out since its start."""
    added = sum(1 for part in data.get("parts") or [] if part.get("how") == "added")
    return added + len(data.get("removed") or [])


def label(option, value):
    """A part in a few words: its kind's title, with its value for a kind of one part per value."""
    kind = LP.kind_of(option)
    title = tr(B.KINDS[kind].title) if kind in B.KINDS else option
    if kind in PER_VALUE and value is not None:
        return f"{title} {printable(str(value).rstrip('/').rsplit('/', 1)[-1] or value)}"
    return title


def differences(active, saved, local=True):
    """([label] only on the active board, [label] only on the saved board) of the values ACTIVE and SAVED
    ({long option: value}, board.values)."""
    def keyed(found):
        return {(LP.family(pair[0]), LP.key_of(pair[0], pair[1], local) if len(pair) == 2 else None): pair
                for pair in LP.board_pairs(found)}
    mine, theirs = keyed(active), keyed(saved)

    def names(keys, pairs):
        shown = []
        for key in keys:
            pair = pairs[key]
            text = label(pair[0], pair[1] if len(pair) == 2 else None)
            if text not in shown:
                shown.append(text)
        return shown
    only_active = [key for key in mine if key not in theirs]
    only_saved = [key for key in theirs if key not in mine]
    return names(only_active, mine), names(only_saved, theirs)


def started_text(stamp):
    moment = backend.parse_time(stamp) if stamp else None
    from . import l10n
    return l10n.clock(moment) if moment is not None else "?"


class BoardActive:
    """BoardPage's part of it (self: the page - sai, board, host(), stash, set_board, show_notice, ...)."""

    def active_init(self, layout):
        # The active board shown now: {"host", "start", "name", "folder", "kind", "data", "ended", "saved_differs"}, or
        # None (a saved board, a preset, a new board). active_kept: {(host, start): the active board as it was left
        # (board, Undo, zoom)} while the saved one is shown; active_saved: (host, start) of the session whose saved board
        # is shown after "Show the saved board" (the banner offers the active one again).
        self.active, self.active_kept, self.active_saved, self.active_token = None, {}, None, 0
        self.active_setting = False
        banner = self.active_banner = QFrame()
        banner.setObjectName("activeBoardBanner")
        banner.setProperty("role", "notice-warn")
        box = QVBoxLayout(banner)
        box.setContentsMargins(8, 4, 8, 4)
        self.active_title = plain_label(role="notice-warn", selectable=True)
        self.active_title.setObjectName("activeBoardTitle")
        self.active_differs = plain_label(role="secondary", selectable=True)
        self.active_differs.setObjectName("activeBoardDiffers")
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.active_title, 1)
        self.active_saved_button = QPushButton(tr("Show the saved board"))
        self.active_saved_button.setObjectName("activeShowSaved")
        self.active_saved_button.setToolTip(safe_tooltip(tr(
            "The project's own board, as it was saved or left; the session runs on as it is")))
        self.active_saved_button.clicked.connect(lambda _=False: self.show_saved_board())
        self.active_again_button = QPushButton(tr("Show the active board"))
        self.active_again_button.setObjectName("activeShowActive")
        self.active_again_button.setToolTip(safe_tooltip(tr("What the session runs with now")))
        self.active_again_button.clicked.connect(lambda _=False: self.show_active_again())
        row.addWidget(self.active_saved_button)
        row.addWidget(self.active_again_button)
        box.addLayout(row)
        box.addWidget(self.active_differs)
        banner.hide()
        layout.addWidget(banner)

    # -- reading what it runs with --

    def show_active(self, instance, part=None):
        """The active board of the running session INSTANCE (read in the background; the banner says it is read).
        PART: (kind, name or None) of the part to select once it is shown. True when it is being read."""
        host = getattr(instance, "host", LOCAL) or LOCAL
        start = (getattr(instance, "run", None) or instance.name) if host == LOCAL else instance.name
        if not backend.valid_run(str(start or "")):
            return False
        from .board_follow import folder_of
        target = {"host": host, "start": str(start), "name": str(instance.name), "folder": folder_of(instance),
                  "kind": instance.kind, "ident": getattr(instance, "ident", None) or instance.name}
        active = self.active
        if active is not None and (active["host"], active["start"]) == (host, target["start"]) and \
                not active["ended"]:  # (shown already: as it is, with what it runs with read again for the banner)
            self.active_changed()
            if part is not None:
                from .board_follow import select_part
                select_part(self, part[0], part[1]) or select_part(self)
            return True
        self.active_token += 1
        token, sai = self.active_token, self.sai
        self.show_banner(tr("Reading what {name} runs with now…", name=printable(target["name"])), "", False, False)
        applog.log("INFO", "board", f"the active board of {printable(target['name'])} is read")

        def done(data, error):
            if token != self.active_token:
                return
            if error is not None:
                why = tr("sandbox-ai on {host} does not report what a session runs with (an older version): the "
                         "saved board is shown.", host=printable(host)) if isinstance(error, backend.HostTooOld) \
                    else tr("What {name} runs with could not be read ({error}): the saved board is shown.",
                            name=printable(target["name"]), error=said_fix.inside(error, 300)) + said_fix.block_after(error)
                applog.log("INFO", "board", f"the active board of {printable(target['name'])} not read: "
                                            f"{applog.error_text(error)}")
                self.active = None
                self.show_banner(why, "", False, False)
                return
            self.take_when_read(target, data, part, token)
        background(sai.session_parts, host, target["start"], owner=self, timeout=180, work=False,
                   what="session parts (the active board)", done=done)
        return True

    def show_own(self, instance, part=None):
        """The board of the stopped session INSTANCE (of this machine): the options it starts with, kept in the session
        itself (session_start) - a board of its own, shown beside the project's saved one, which stays as it was left
        (its draft, its Undo). Two sessions of one folder - a duplicate and its original - each have theirs: a change
        on the one is never a change of the other. True when it is shown."""
        from .board_follow import folder_of
        ident = str(getattr(instance, "ident", None) or instance.name)
        start = self.sai.session_start(ident) if hasattr(self.sai, "session_start") else None
        if start is None or not backend.valid_run(ident):
            return False
        target = {"host": LOCAL, "start": f"session:{ident}", "name": str(instance.name), "folder": folder_of(instance),
                  "kind": "session", "ident": ident, "own": True}
        active = self.active
        if active is not None and (active["host"], active["start"]) == (LOCAL, target["start"]):
            return True  # (shown already)
        self.active_token += 1
        data = {"own": True, "agent": start[0], "options": [str(word) for word in start[1]],
                "agent_args": [str(word) for word in (start[2] if len(start) > 2 else ()) or ()], "parts": [],
                "notes": []}
        applog.log("INFO", "board", f"the board of the stopped session {printable(target['name'])} (its own saved "
                                    "options) is shown")
        return self.take_active(target, data, part)

    REMOTE_WAIT = 20.0  # seconds the board of another host's folder may take to be read before the active one is shown

    def take_when_read(self, target, data, part, token, since=None):
        """take_active once the board of another host's folder is read (open_remote_project): shown before it, the
        active board would be replaced by it when it comes."""
        since = time.monotonic() if since is None else since
        if token != self.active_token:
            return
        if target["host"] != LOCAL and self.remote_project != (target["host"], target["folder"]) and \
                time.monotonic() - since < self.REMOTE_WAIT:
            single_shot(200, self, lambda: self.take_when_read(target, data, part, token, since))
            return
        if target["host"] == LOCAL and self.key_of(self.directory) != self.key_of(target["folder"]):
            self.show_banner("", "", False, False)  # (another project shown meanwhile: the human went elsewhere)
            return
        self.take_active(target, data, part)

    def active_board_of(self, target, data):
        """The board of what TARGET runs with (DATA: session parts), laid out; None when this app cannot show it."""
        agent = str(data.get("agent") or "")
        start = self.sai.session_start(target["ident"]) if target["host"] == LOCAL and target["kind"] == "session" \
            and hasattr(self.sai, "session_start") else None
        saved = start[1] if start else ()
        arguments = start[2] if start and start[0] == agent else ()
        if data.get("own"):  # (a stopped session: the options it starts with are its board, nothing was recorded)
            words, left = [str(word) for word in data.get("options") or ()], []
            arguments = [str(word) for word in data.get("agent_args") or ()]
        else:
            words, left = active_options(data, saved)
        try:
            board = B.from_argv(self.sai, agent, words, list(arguments),
                                workspaces=[target["folder"]] if target["folder"] else [])
        except Exception as exc:  # noqa: BLE001 - a run this app cannot show: said, the saved board stays
            applog.log("WARNING", "board", f"the active board of {printable(target['name'])} is not shown: "
                                           f"{applog.error_text(exc)}")
            return None, left
        board.layout(self.grid())
        if target["host"] == LOCAL and target["folder"]:
            # The MCP servers its project file defines are the project's own on this board too: its Start reads that
            # file for them (never --no-config with a server only the file knows).
            adopted = B.adopt_project_servers(self.sai, board, target["folder"])
            if adopted:
                applog.log("INFO", "board", f"the active board of {printable(target['name'])}: the MCP servers "
                                            f"{printable(', '.join(adopted))} are its project file's own")
            board.place(B.read_layout(target["folder"]))
        return board, left

    def take_active(self, target, data, part=None):
        """Show the active board of TARGET (DATA: what it runs with); the saved board is kept as it was left."""
        key = (target["host"], target["start"])
        kept = self.active_kept.pop(key, None)
        if kept is not None and kept["stack"].isClean():
            self.drop_active_stack(kept["stack"])
            kept = None  # (unchanged: made again from what it runs with now)
        board, left = (kept["board"], []) if kept is not None else self.active_board_of(target, data)
        if board is None:
            self.show_banner(tr("What {name} runs with cannot be shown on the Board: the saved board is shown.",
                                name=printable(target["name"])), "", False, False)
            return False
        saved = self.board if self.active is None else None
        saved_values = B.values(saved, self.sai)[1] if saved is not None else \
            (self.active or {}).get("saved_values", {})
        self.stash()  # (the board shown until now is kept: the saved one for its project, an active one by its start)
        self.active_setting = True
        try:
            if kept is not None:
                self.undo = kept["stack"]
                self.undo_group.setActiveStack(self.undo)
                self.board = kept["board"]
                self.directory = target["folder"] if target["host"] == LOCAL else None
                self.remote_project = None
                self.show_folder()
                self.rebuild()
            else:
                self.new_stack()
                self.set_board(board, target["folder"] if target["host"] == LOCAL else None)
        finally:
            self.active_setting = False
        if target["host"] != LOCAL:
            self.remote_project = (target["host"], target["folder"])
            self.show_folder()
        self.active = {**target, "data": data, "ended": False, "left": left, "saved_values": saved_values,
                       "when": time.monotonic()}
        self.active_saved = None
        self.show_active_banner()
        self.live_parts = None  # (the rows read anew for this board)
        if part is not None:
            from .board_follow import select_part
            single_shot(0, self, lambda: select_part(self, part[0], part[1]) or select_part(self))
        applog.log("INFO", "board", f"the active board of {printable(target['name'])} is shown "
                                    f"({changes(data)} changes since its start)")
        return True

    # -- the banner --

    def show_banner(self, title, differs, saved_button, again_button):
        self.active_title.setText(title)
        self.active_differs.setText(differs)
        self.active_differs.setVisible(bool(differs))
        self.active_saved_button.setVisible(saved_button)
        self.active_again_button.setVisible(again_button)
        self.active_banner.setVisible(bool(title))

    def active_differences(self):
        active = self.active or {}
        local = active.get("host", LOCAL) == LOCAL
        return differences(B.values(self.board, self.sai)[1], active.get("saved_values") or {}, local)

    def show_active_banner(self):
        active = self.active
        if active is None:
            self.show_banner("", "", False, False)
            return
        data, name = active["data"], printable(active["name"])
        if active.get("own"):
            title = tr("Board of {name}: the options this session starts with (kept in the session itself - the "
                       "project's board is another one).", name=name)
        elif active["ended"]:
            title = tr("{name} ended: this board shows what it ran with.", name=name)
        elif active["kind"] == "session":
            title = tr("Active board of {name}: what this session runs with now (started {time}, {count} changes "
                       "since)", name=name, time=started_text(data.get("started")), count=changes(data))
        else:
            title = tr("Active board of {name}: what this sandbox runs with now (started {time}, {count} changes "
                       "since)", name=name, time=started_text(data.get("started")), count=changes(data))
        lines = []
        if active.get("own"):
            lines.append(tr("A change here is the board's own until Apply writes it into the project file; the "
                            "session keeps the options it has saved."))
        if any(OLDER in str(note) for note in data.get("notes") or []):
            lines.append(tr("Its run recorded no start options (an older sandbox-ai): its session's saved options "
                            "stand for them."))
        if active.get("left"):
            lines.append(tr("Not shown (their values are never recorded): {options}",
                            options=printable(", ".join(active["left"]))))
        only_active, only_saved = self.active_differences()
        if only_active or only_saved:
            lines.append(tr("Differs from the saved board - only in the session: {session}; only on the saved board: "
                            "{saved}", session=", ".join(only_active) or "-", saved=", ".join(only_saved) or "-"))
        self.show_banner(title, "\n".join(lines), True, False)

    def active_seen(self, instances):
        """The Sessions page's look ({key: Instance} of this machine): an active board whose session ended says so."""
        active = self.active
        if active is None or active["ended"] or active["host"] != LOCAL or active.get("own"):
            return
        values = instances.values() if isinstance(instances, dict) else instances
        running = any(getattr(i, "state", None) in ("running", "paused", "starting") and
                      active["start"] in (getattr(i, "run", None), getattr(i, "name", None)) for i in values)
        if not running:
            active["ended"] = True
            applog.log("INFO", "board", f"{printable(active['name'])} ended: its active board stays as what it ran "
                                        f"with")
            self.show_active_banner()

    def active_changed(self):
        """What it runs with changed (Add now, Remove now): read again for the banner's count; the board stays."""
        active = self.active
        if active is None or active["ended"] or active.get("own"):
            return
        token, target = self.active_token, dict(active)

        def done(data, error):
            if error is None and token == self.active_token and self.active is not None and \
                    self.active.get("start") == target["start"]:
                self.active["data"] = data
                self.show_active_banner()
        background(self.sai.session_parts, target["host"], target["start"], owner=self, timeout=180, work=False,
                   what="session parts (the active board)", done=done)

    # -- the switch --

    def keep_active(self):
        """The active board shown now kept by its start (stash): its saved board stays the project's kept one."""
        active = self.active
        center = self.view.mapToScene(self.view.viewport().rect().center())
        before = self.active_kept.get((active["host"], active["start"]))
        self.active_kept[(active["host"], active["start"])] = {
            "board": self.board, "stack": self.undo, "transform": self.view.transform(), "center": center,
            "target": {k: active[k] for k in ("host", "start", "name", "folder", "kind", "ident", "own") if k in active},
            "data": active["data"]}
        if before is not None:
            self.drop_active_stack(before["stack"])  # (the one kept before under this start: replaced)

    def drop_active_stack(self, stack):
        """The Undo of an active board that is no longer kept goes with it (as drop_kept's of a project's board),
        unless the board shown or a kept one uses that very stack: every switch between the boards of two sessions
        of one folder - a click on a tab - left one more behind, in the page and in its Undo group."""
        from .board_view import alive
        if stack is self.undo or not alive(stack) or \
                any(kept["stack"] is stack for kept in (*self.sessions.values(), *self.active_kept.values())):
            return
        self.undo_group.removeStack(stack)
        stack.deleteLater()

    def active_left(self):
        """Another board is shown (another project, a preset, the folder read again): no active board any more."""
        if self.active_setting:
            return
        self.active = self.active_saved = None
        self.show_banner("", "", False, False)

    def show_saved_board(self):
        """Show the saved board: the project's board as it was left (its draft and Undo), else read from its file."""
        active = self.active
        if active is None:
            return False
        self.active_token += 1
        target = {k: active[k] for k in ("host", "start", "name", "folder", "kind", "ident", "own") if k in active}
        saved_key = "" if active["host"] != LOCAL else self.key_of(active["folder"])
        self.stash()  # (the active board kept by its start)
        self.active = None
        session = self.sessions.get(saved_key)
        from .board_view import alive
        if active.get("saved_now"):  # (Save wrote the active board into the project file: that is the saved one now)
            self.drop_kept(saved_key)
            session = None
        if session is not None and alive(session["stack"]):
            self.board, self.undo, self.directory = session["board"], session["stack"], session["directory"]
            self.remote_project = session.get("remote")
            self.undo_group.setActiveStack(self.undo)
            self.inspected = session["inspected"]
            self.show_folder()
            self.rebuild()
            self.view.setTransform(session["transform"])
            self.view.centerOn(session["center"])
        elif active["host"] == LOCAL:
            self.new_stack()  # (the active board keeps its own Undo)
            self.open_project(active["folder"], quiet=True)
        self.active_saved = target
        self.live_parts = None
        self.show_banner(tr("The saved board of {folder}: {name} has a board of its own.", folder=printable(
            active["folder"]), name=printable(active["name"])) if active.get("own") else
                         tr("The saved board of {folder}: {name} runs with its active board.",
                            folder=printable(active["folder"]), name=printable(active["name"])), "", False, True)
        applog.log("INFO", "board", f"the saved board of {printable(active['folder'])} is shown")
        return True

    def show_active_again(self):
        """Show the active board again (the one kept, if it was changed; else read anew)."""
        target = self.active_saved
        if target is None:
            return False
        kept = self.active_kept.get((target["host"], target["start"]))
        if kept is not None and not kept["stack"].isClean():  # (changed on the Board: shown as it was left)
            return self.take_active(target, kept["data"])
        instance = type("Start", (), {"host": target["host"], "run": target["start"], "name": target["name"],
                                      "kind": target["kind"], "ident": target["ident"], "project": target["folder"],
                                      "record": {}})()
        if target.get("own"):
            return self.show_own(instance)
        return self.show_active(instance)

    def save_lead(self):
        """What Save says first while the active board is shown: that it is the active board that is saved, where."""
        active = self.active
        if active is None:
            return ""
        if active.get("own"):
            return tr("This is the board of {name}: Save writes it into the project file of {folder} - the saved "
                      "board is replaced; every session keeps the options it has saved.", name=printable(
                          active["name"]), folder=printable(active["folder"]))
        return tr("This is the active board of {name}: Save writes what it runs with into the project file of "
                  "{folder} - the saved board is replaced.", name=printable(active["name"]),
                  folder=printable(active["folder"]))
