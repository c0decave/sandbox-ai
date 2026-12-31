#!/usr/bin/env python3
"""The end of a copy or move whose last step did not happen (session_state.py, copy review 2026-12-29 R2):

- its start at the target failed after the import there kept it: the start offered again right there (a terminal,
  --fix), else one command that finishes it - `sandbox-ai session copy|move [HOST:]NAME TARGET --finish` starts it
  there (session resume) and, for a move, stops it where it was (and deletes it there with --delete-source). Before:
  "start it there: sandbox-ai hosts run HOST -- resume NAME" - a move done by hand that way left the session running
  on both hosts (C6).
- the connection ended while the state was on its way: the target is asked whether it kept the session (an import
  keeps a session only once every file of it is checked: kept is complete) - kept: the copy or move goes on with its
  start there; not kept: said for certain; not reached again: said, with how to tell (C7).

Standard library only."""
import time

SECONDS = 60
KEPT_WAIT = 90.0   # seconds a target that had the whole state is looked at for the session it may still be keeping
KEPT_STEP = 5.0    # seconds between two looks


def printable(s, text):
    return s.launcher().printable(text)


def session_there(s, host, name, run):
    """{"state", "id"} of the session NAME on HOST (`session status NAME --json`; this machine's own for "local"),
    {} when it has none of that name, None when that cannot be told (not reached, an older sandbox-ai)."""
    import json
    try:
        status, stdout, stderr = run(host, ["session", "status", name, "--json"], timeout=SECONDS)
    except (OSError, TypeError, ValueError):
        return None
    if status != 0:
        return {} if "No session named" in f"{stderr or ''}{stdout or ''}" else None
    try:
        found = json.loads(stdout)
    except (TypeError, ValueError, RecursionError):
        return None
    if not isinstance(found, dict) or not isinstance(found.get("state"), str):
        return None
    return {"state": found["state"], "id": found.get("id") if isinstance(found.get("id"), str) else None}


def kept_after_drop(s, host, name, run, before=None, whole=True, wait=None, step=None, sleep=time.sleep,
                    clock=time.monotonic):
    """After the connection to HOST ended while the state of a session was on its way, as NAME there: whether HOST
    kept it - True (a session NAME there that is not the one it had before: BEFORE, its id, for a --replace), False
    (none there, and none can come: the state did not arrive whole - WHOLE False -, or none came within WAIT seconds
    of an import that had it all), None (HOST does not answer, or does not say)."""
    wait = KEPT_WAIT if wait is None else wait
    step = KEPT_STEP if step is None else step
    end = clock() + (wait if whole else 0)
    while True:
        found = session_there(s, host, name, run)
        if found is None:
            return None
        if found and (before is None or found.get("id") != before):
            return True
        if clock() >= end:
            return False
        sleep(step)


def dropped_lines(s, command, there, name, kept, status=255, source=None):
    """What a copy or move says of a connection that ended while the state was on its way (KEPT: kept_after_drop's
    answer about NAME on THERE; SOURCE: where the session is, a relay's host)."""
    shown, ended = printable(s, name), f"the connection to {there} ended (exit status {status})"
    where = f"on {printable(s, source)}" if source else "here"
    if kept:
        return [f"sandbox-ai session {command}: {ended} while the state was on its way, but "
                f"{there} kept it, complete, as {shown} (an import keeps a session only once every file is checked): "
                "going on with its start there"]
    if kept is False:
        return [f"sandbox-ai session {command}: {ended} while the state was on its way: "
                f"{there} kept nothing of it (it has no session {shown} of it); {where} the session is as it was - "
                f"{command} it again"]
    return [f"sandbox-ai session {command}: {ended} while the state was on its way, and "
            f"{there} does not answer now: whether it kept {shown} cannot be told yet (an import keeps a session "
            f"only complete, or nothing); {where} the session is as it was",
            f"  once {there} answers: sandbox-ai hosts run {there} -- session status {shown} - there: finish it "
            f"with --finish; not there: {command} it again"]


def finish_words(s, name, host, target, move, source=None, delete_source=False):
    """`sandbox-ai session copy|move [SOURCE:]NAME HOST [--as TARGET] --finish [--delete-source]`."""
    return ["sandbox-ai", "session", "move" if move else "copy", f"{source}:{name}" if source else str(name),
            str(host), *(["--as", str(target)] if str(target) != str(name) else []), "--finish",
            *(["--delete-source"] if move and delete_source else [])]


def start_failed(s, out, command, shown, there, target, words, lines, status, first, move, where="here"):
    """The start at THERE of what was imported there as TARGET failed (STATUS, LINES: what that host said): said;
    on the FIRST failure the start is offered again right here (a terminal, --fix) - True: start it again. Else the
    command that finishes it (WORDS, finish_words) - False."""
    fixes = s.launcher().FIXES
    out(f"sandbox-ai session {command}: {shown} was imported on {there} as {printable(s, target)}, but its start "
        f"there failed (exit {status}):")
    for line in lines:
        out(f"  {line}")
    what = f"start {printable(s, target)} on {there} again" + (" and finish the move" if move else "")
    if first and fixes.step_asked(what, words):
        return True
    out(f"  start it there{' and finish the move' if move else ''}: {fixes.command_text(words)}"
        + (f" ({shown} stays {where} as it was until then)" if move else ""))
    return False


def finish(s, name, host, new_name=None, maps=(), move=False, delete_source=False, run=None, out=print,
           source_ask=None, fix=False):
    """finish_unlocked - for a session of this machine only while no copy or move of it runs: never beside the one it
    finishes, still running in another window (copy/move review round 3, R3-10)."""
    source, _, bare = str(name).rpartition(":")
    if source not in ("", s.hosts().LOCAL):
        return finish_unlocked(s, name, host, new_name, maps, move, delete_source, run, out, source_ask, fix)
    guard = s.session_state().module("transfer_guard")
    other = guard.holder(s.session_dir(s.resolve(bare)))
    if other is not None:
        raise guard.Busy(guard.busy_text(other))
    return finish_unlocked(s, name, host, new_name, maps, move, delete_source, run, out, source_ask, fix)


def finish_unlocked(s, name, host, new_name=None, maps=(), move=False, delete_source=False, run=None, out=print,
                    source_ask=None, fix=False):
    """`sandbox-ai session copy|move [SOURCE:]NAME HOST --finish`: what an earlier copy or move imported on HOST (as
    NEW_NAME, else NAME) and did not start there: started there now (session resume), its workspace's schedules taken
    along; a move then stops the session where it was (this machine, or SOURCE) and deletes it there with
    DELETE_SOURCE (a terminal is asked, No first) - one that ran on after that move had sent its state is never
    deleted without a yes: what it did since is only there. The exit status."""
    hosts = s.hosts()
    run = run or hosts.run_reached
    command = "move" if move else "copy"
    source, _, bare = str(name).rpartition(":")
    source = None if source in ("", hosts.LOCAL) else source
    parts = s.session_state().module("transfer_parts")
    if source is not None:
        if source not in hosts.load():
            raise ValueError(f"no host {printable(s, source)} (sandbox-ai hosts list)")
        if host == source:
            raise ValueError(f"{printable(s, source)} is where the session is: nothing to finish there")
        if host != hosts.LOCAL and host not in hosts.load():
            raise ValueError(f"no host {printable(s, host)} (sandbox-ai hosts list); this machine is: {hosts.LOCAL}")
        shown, key, data = printable(s, bare), None, None
    else:
        s.other_host(host)
        key = s.resolve(bare)
        data = s.load(key)
        shown = printable(s, s.display(key, data))
    target = new_name or (bare if source else s.display(key, data))
    there = "this machine" if host == hosts.LOCAL else printable(s, host)
    found = session_there(s, host, target, run)
    if found is None:
        out(f"sandbox-ai session {command}: {there} does not say whether it has a session {printable(s, target)} "
            "(not reached, or a sandbox-ai there that is older): nothing was started, nothing stopped")
        return 1
    if not found:
        out(f"sandbox-ai session {command}: {there} has no session {printable(s, target)}: nothing of {shown} was "
            f"kept there - {command} it without --finish")
        return 1
    # (a canary's mark on the session here came with it: never started by --finish either - the human's answer
    # alone, as in the copy itself; a SOURCE's mark is in the state there, and that host's resume gates it)
    if found["state"] != "running" and s.session_state().module("transfer_canary").not_started(
            s, key, out, command, shown, there, printable(s, target), f"hosts run {there} -- ", move):
        return 0
    if found["state"] != "running":
        for first in (True, False):
            status, stdout, stderr = parts.start_there(hosts, host, target, run, there, s.launcher().printable)
            if status == 0:
                break
            lines = [parts.for_here(line, there) for line in s.session_state().remote_text(stdout, stderr)]
            if not start_failed(s, out, command, shown, there, target, finish_words(
                    s, bare, host, target, move, source, delete_source), lines, status, first, move,
                    f"on {printable(s, source)}" if source else "here"):
                return status or 1
    out(f"sandbox-ai session {command}: {shown} runs on {there} as {printable(s, target)}")
    timed = s.session_state().module("transfer_schedules")
    if source is None:
        workspace = data.get("workspace")
        timed.carry(s, timed.of_workspace(workspace), hosts.LOCAL, host, list(maps), move, run, out, command, "here",
                    there, fix, workspaces=[workspace, s.session_state().here_path(workspace)])
    if not move:
        parts.attach_offered(s, host, target, there)
        return 0
    if source is None:
        state = s.status(key, s.load(key))
        ran_on = state in ("running", "orphaned")  # (one held paused by the move did nothing since)
        if ran_on or state == "paused":
            s.stop(key)
        delete = (lambda: s.delete(key, yes=True)), f"sandbox-ai session delete {shown}", "here"
    else:
        state = (session_there(s, source, bare, run) or {}).get("state")
        ran_on = state in ("running", "orphaned")
        if ran_on or state == "paused":
            stopped, stdout, stderr = run(source, ["session", "stop", bare], timeout=300)
            if stopped != 0 and not parts.again_on_source(s, run, source, bare, "stop", printable(s, source), shown):
                out(f"sandbox-ai session move: {shown} runs on {there} as {printable(s, target)}, but it could not be "
                    f"stopped on {printable(s, source)}: sandbox-ai hosts run {printable(s, source)} -- session stop "
                    f"{shown}")
                return 1

        def delete_there():
            gone, stdout, stderr = run(source, ["session", "delete", bare, "--yes"], timeout=300)
            return 0 if gone == 0 else (" ".join(s.session_state().remote_text(stdout, stderr, 2)) or f"exit {gone}")
        delete = delete_there, f"sandbox-ai hosts run {printable(s, source)} -- session delete {shown}", \
            f"on {printable(s, source)}"
    if ran_on:
        out(f"sandbox-ai session move: {shown} ran on {delete[2]} after the move had sent its state, and is stopped "
            f"now: what it did since then is only in its HOME {delete[2]}")
    parts.source_after_move(s, shown, there, delete_source, source_ask, out, delete[0], delete[1], where=delete[2],
                            lacking=1 if ran_on else 0, behind=f"its work since its state was sent is not on {there}"
                            if ran_on else None)
    parts.attach_offered(s, host, target, there)
    return 0
