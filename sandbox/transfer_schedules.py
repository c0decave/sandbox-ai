#!/usr/bin/env python3
"""The schedules of a session's workspace, carried along by a copy or move (session_state.py).

A schedule (schedule.py) names no session: it starts an agent in a folder, its workdir. The ones whose workdir is the
session's workspace or lies below it belong to what is moved: left behind, they went on starting agents in the folder
the session had left, and nothing ran where it went (review 2026-12-25). So, once the session runs at the target:

- each is added there (`sandbox-ai schedule add` on that host, its words made by schedule.add_arguments - checked as
  the command checks them), its workdir and the folders its options name as they lie there (the copy's maps);
- a move pauses it where the session was (never two machines running one schedule: its --commit/--push would run
  twice); a copy adds it paused at the target (`schedule resume` there starts it);
- never replaced: a schedule of that name at the target stays, and this one is named as left out;
- what cannot go is named with why and what adds it: one that starts a board or a preset of the source (the target
  has its own), one that waits for pushes to a repository outside the workspace, one the target refuses;
- a timer that is off at the target (`schedule enable`: a systemd user timer, a LaunchAgent) is turned on when
  asked - a yes on a terminal, --fix - and said otherwise.

What a host says of its schedules (a relay reads them from `session plan --json` there) is data: rows of another
shape are dropped, every word is checked again by add_arguments before it is given to the target. Standard library
only."""
import importlib.util
import os
from pathlib import Path
import shlex
import sys

HERE = Path(__file__).resolve().parent
SECONDS = 120
LIMIT = 50  # schedules of one workspace carried, at most
FIELDS = ("name", "timing", "on_push", "agent", "board", "preset", "preset_values", "prompt", "options",
          "agent_args", "workdir", "ask", "limit", "missed", "keep_starts", "commit", "push", "notify", "paused")


def schedule():
    """schedule.py, loaded once."""
    loaded = sys.modules.get("sandbox_ai_schedule_for_transfer")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_schedule_for_transfer", HERE / "schedule.py")
        loaded = importlib.util.module_from_spec(spec)
        sys.modules["sandbox_ai_schedule_for_transfer"] = loaded
        try:
            spec.loader.exec_module(loaded)
        except BaseException:
            sys.modules.pop("sandbox_ai_schedule_for_transfer", None)
            raise
    return loaded


def printable(text, limit=300):
    return "".join(ch if ch.isprintable() else " " for ch in str(text))[:limit]


def below(path, folder):
    folder = folder.rstrip("/") or "/"
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def real(path):
    try:
        return os.path.realpath(path)
    except (OSError, ValueError):
        return path


def row_of(document):
    """What of a schedule DOCUMENT travels."""
    return {key: document.get(key) for key in FIELDS}


def of_workspace(workspace):
    """The schedules of this machine whose workdir is WORKSPACE or lies below it, by name: [row_of()]. [] without a
    workspace; a schedule that cannot be read is none."""
    if not isinstance(workspace, str) or not workspace.startswith("/"):
        return []
    module, found = schedule(), []
    spellings = {workspace.rstrip("/") or "/", real(workspace)}
    try:
        names = module.names()
    except (OSError, ValueError):
        return []
    for name in names:
        try:
            document = module.load(name)
        except (OSError, ValueError):
            continue
        workdir = document.get("workdir")
        if isinstance(workdir, str) and any(below(spelling, folder) for folder in spellings
                                             for spelling in (workdir, real(workdir))):
            found.append(row_of(document))
    return sorted(found, key=lambda row: row["name"])[:LIMIT]


def read_rows(rows):
    """ROWS as another host said them, as this machine reads them: dicts with a schedule's name; anything else is
    dropped (each word is checked again when its `schedule add` is made)."""
    module, found = schedule(), []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        try:
            module.checked_name(row.get("name"))
        except (ValueError, TypeError):
            continue
        found.append({key: row.get(key) for key in FIELDS})
    return found[:LIMIT]


def moved(path, pairs):
    for local, remote in pairs:
        if below(path, local):
            return remote.rstrip("/") + path[len(local.rstrip("/")):] if local != "/" else remote.rstrip("/") + path
    return path


def cannot(row, workspaces):
    """Why the schedule ROW cannot be added on another host as it is, None when it can."""
    if row.get("board"):
        return (f"it starts the board {printable(row['board'], 80)} of the machine it is on (the target's boards are "
                "its own)")
    if row.get("preset"):
        return (f"it starts with the preset {printable(row['preset'], 80)} of the machine it is on (the target's "
                "presets are its own)")
    on_push = row.get("on_push")
    if isinstance(on_push, str) and not any(below(on_push, folder) for folder in workspaces):
        return f"it waits for pushes to {printable(on_push, 200)}, a repository outside the workspace"
    if row.get("push"):
        return "it pushes to a remote of the repository as this machine has it (--push): add it there once you checked it"
    return None


def add_words(s, row, pairs):
    """The words of `sandbox-ai schedule add` for ROW on another host, its folders moved by PAIRS [(here, there)].
    ValueError: not a schedule the command takes."""
    module = schedule()
    timing = row.get("timing") if isinstance(row.get("timing"), dict) else {}
    options = row.get("options") if isinstance(row.get("options"), list) else []
    if not all(isinstance(value, str) for value in options):
        raise ValueError("options: a list of texts")
    workdir = row.get("workdir")
    if not isinstance(workdir, str) or not workdir.startswith("/"):
        raise ValueError("workdir: an absolute path")
    limit = row.get("limit")
    fields = {"name": row.get("name"), "agent": row.get("agent"), "options": s.map_options(list(options), pairs),
              "agent_args": row.get("agent_args") or [], "prompt": row.get("prompt"), "workdir": moved(workdir, pairs),
              "ask": row.get("ask"), "missed": row.get("missed"), "keep_starts": row.get("keep_starts"),
              "commit": row.get("commit"), "notify": row.get("notify") is not False,
              "limit": f"{limit}s" if isinstance(limit, int) and not isinstance(limit, bool) else None}
    if timing.get("kind") in ("every", "at", "cron"):
        fields[timing["kind"]] = timing.get("value")
    if isinstance(row.get("on_push"), str):
        fields["on_push"] = moved(row["on_push"], pairs)
    return module.add_arguments(fields)


def last_line(stdout, stderr):
    lines = [line.strip() for line in f"{stderr or ''}\n{stdout or ''}".splitlines() if line.strip()]
    text = next((line for line in lines if line.startswith("sandbox-ai")), lines[-1] if lines else "no answer")
    said = text.startswith(("sandbox-ai schedule: ", "sandbox-ai schedule add: "))
    return printable(text.split(": ", 1)[-1] if said else text)


def planned_lines(rows, command, there):
    """What a check says of the schedules ROWS that would go along."""
    if not rows:
        return []
    names = ", ".join(printable(row["name"], 60) for row in rows[:8]) + (f" and {len(rows) - 8} more"
                                                                         if len(rows) > 8 else "")
    return [f"sandbox-ai session {command}: {len(rows)} schedule{'s' if len(rows) != 1 else ''} of its workspace "
            f"would be added on {there}: {names}"]


def carry(s, rows, source, target, maps, move, run, out, command, here, there, fix=False, ask=None, terminal=None,
          workspaces=()):
    """The schedules ROWS (of_workspace here, read_rows of a host's) added on TARGET, as the module's text says; SOURCE:
    where they are ("local", or a host: paused there by a move through RUN). HERE, THERE: how the two are said
    ("here"/"on NAME", the target's name). The names added. Never ends the copy: what could not go is said."""
    if not rows:
        return []
    hosts = s.hosts()
    pairs = s.parse_maps([value for value in maps if "=" in str(value)])
    prefix = "" if target == hosts.LOCAL else f"hosts run {there} -- "
    added, timer_off = [], False
    for row in rows:
        name = printable(row.get("name"), 80)
        try:
            why = cannot(row, [folder for folder in workspaces if isinstance(folder, str)])
            words = None if why else add_words(s, row, pairs)
        except (ValueError, TypeError) as exc:
            why, words = printable(exc), None
        manual = f"sandbox-ai {prefix}schedule add {name} ... (sandbox-ai schedule show {name} says it here)"
        if words is None:
            out(f"sandbox-ai session {command}: warning: not taken along: the schedule {name}: {why} - add it "
                f"there: {manual}")
            continue
        try:
            status, stdout, stderr = run(target, words, timeout=SECONDS)
        except (OSError, ValueError) as exc:
            status, stdout, stderr = 1, "", str(exc)
        if status != 0:
            said = last_line(stdout, stderr)
            if said.startswith(f"there is a schedule {name} already"):  # schedule.py's refusal: an earlier run's
                out(f"sandbox-ai session {command}: {there} has a schedule {name} already: it stays as it is there")
                continue
            out(f"sandbox-ai session {command}: warning: not taken along: the schedule {name}: "
                f"{said} - add it there: sandbox-ai {prefix}{shlex.join(words)}")
            continue
        added.append(row["name"])
        timer_off = timer_off or "schedule enable" in f"{stdout or ''}"
        if move:
            paused = pause(s, source, row["name"], run)
            if row.get("paused") is True:  # it did not run: it does not begin to by moving
                try:
                    held = run(target, ["schedule", "pause", row["name"]], timeout=SECONDS)[0] == 0
                except (OSError, ValueError):
                    held = False
                out(f"sandbox-ai session {command}: the schedule {name} was added on {there}"
                    + (", paused there as it was " + here if held else "; it was paused " + here + " and could not "
                       f"be paused there: sandbox-ai {prefix}schedule pause {name}"))
                continue
            out(f"sandbox-ai session {command}: the schedule {name} was added on {there}"
                + (f" and paused {here}" if paused else f"; it could not be paused {here}: it runs on both until "
                   f"sandbox-ai {'' if source == hosts.LOCAL else f'hosts run {printable(source)} -- '}schedule "
                   f"pause {name}"))
        else:
            try:
                held = run(target, ["schedule", "pause", row["name"]], timeout=SECONDS)[0] == 0
            except (OSError, ValueError):
                held = False
            out(f"sandbox-ai session {command}: the schedule {name} was added on {there}"
                + (f", paused there (it goes on running {here}; start it there: sandbox-ai {prefix}schedule resume "
                   f"{name})" if held else f"; it could not be paused there: it runs on both machines until "
                   f"sandbox-ai {prefix}schedule pause {name}"))
    if added and timer_off:
        timer_on(s, target, run, out, command, there, prefix, fix, ask, terminal)
    return added


def pause(s, source, name, run):
    """The schedule NAME paused where the session was: this machine's directly, a host's through RUN."""
    if source == s.hosts().LOCAL:
        try:
            schedule().set_paused(name, True, lambda line: None)
            return True
        except (OSError, ValueError):
            return False
    try:
        return run(source, ["schedule", "pause", name], timeout=SECONDS)[0] == 0
    except (OSError, ValueError):
        return False


def timer_on(s, target, run, out, command, there, prefix, fix, ask=None, terminal=None):
    """The timer of the schedules on TARGET, which is off: turned on with FIX or after a yes on a terminal (asked
    once, Yes first), else said with the option that does it."""
    if not fix:
        if terminal is None:
            terminal = ask is not None or s.launcher().FIXES.on_terminal()
        if terminal:
            question = (f"sandbox-ai session {command}: the schedules' timer is off on {there} (nothing of them runs "
                        "there). Turn it on now? [Y/n] ")
            if ask is None:
                sys.stderr.write(question)
                sys.stderr.flush()
                said = sys.stdin.readline()
            else:
                said = ask(question)
            fix = str(said or "").strip().lower() in ("", "y", "yes", "j", "ja")
            if not fix:
                out(f"sandbox-ai session {command}: the schedules' timer stays off on {there}: sandbox-ai {prefix}"
                    "schedule enable")
                return False
    if not fix:
        out(f"sandbox-ai session {command}: warning: its timer is off on {there}, so its schedules do not run there "
            f"yet: --fix turns it on (sandbox-ai {prefix}schedule enable)")
        return False
    try:
        status, stdout, stderr = run(target, ["schedule", "enable"], timeout=SECONDS)
    except (OSError, ValueError) as exc:
        status, stdout, stderr = 1, "", str(exc)
    if status == 0:
        out(f"sandbox-ai session {command}: the schedules' timer was turned on on {there}")
        return True
    out(f"sandbox-ai session {command}: warning: the schedules' timer could not be turned on on {there}: "
        f"{last_line(stdout, stderr)} (sandbox-ai {prefix}schedule enable)")
    return False
