#!/usr/bin/env python3
"""What keeps two things done to one session at once from breaking it (session_state.py; copy/move review round 3,
2026-12-29: concurrency and atomicity):

- not_held(S, KEY): a session a relayed move holds paused on this machine (`session export NAME - --hold`: its state
  is on its way to another host, which then starts it; the relay stops or resumes it here at its end) is not taken
  by a second copy, move, export or duplicate meanwhile - two moves of one session would each start it at their
  target. Its resume here takes the hold back (the human's answer), its stop ends it (sessions.hold_released).
- keep_new(S, KEY, DATA, EXISTING, RESULT, BEFORE): an import that replaces the session EXISTING (--replace) keeps
  the old one until everything of the new one is written: its record waits beside it (not listed yet), the old one
  is deleted, then the new record takes its place in one rename - a full disk, an I/O error or a cancel in between
  never leaves neither of them.

Standard library only."""
import contextlib
import json
import os
from pathlib import Path
import tempfile
import time

PENDING = ".session-pending.json"  # the new record, written in full before the old session is deleted


def printable(s, text):
    return s.launcher().printable(str(text))


def held_text(s, key, record):
    """The refusal of a transfer of the session KEY that a relayed move holds (RECORD: its marker)."""
    shown = printable(s, s.display(key, s.load(key)))
    since = ""
    with contextlib.suppress(TypeError, ValueError, OverflowError, OSError):
        since = time.strftime(" since %H:%M", time.localtime(float(record.get("at"))))
    return (f"{shown} is held paused for a move to another host{since} (its state went out with session export "
            f"--hold): that move stops or resumes it here once it ends - wait for it; to take it back now: "
            f"sandbox-ai resume {shown}")


def not_held(s, key):
    """ValueError (held_text) when a relayed move holds the session KEY paused here (transfer_guard.held)."""
    guard = s.session_state().module("transfer_guard")
    record = guard.held(s.root(), key)
    if record is not None:
        raise guard.Busy(held_text(s, key, record))


def hold_marker(guard, key, keep):
    """What the marker of a pause says (GUARD.claim: transfer_guard): the session to thaw - and, KEEP (export --hold),
    that a relayed move holds it until its stop or resume here, at most GUARD.HOLD_SECONDS."""
    return {"thaw": key, **({"hold": True, "until": time.time() + guard.HOLD_SECONDS} if keep else {})}


def resumed_meanwhile(s, source, name, wanted, target, held, run, out, here, there, words):
    """A relayed move's session runs at its target now (as WANTED): whether its source SOURCE resumed it while its
    state was on its way (HELD: the export held it paused - its hold given back there by the human's resume) - then
    what it did since is only there: it is not stopped or deleted there, said by OUT with the one command that finishes
    the move once that is taken (WORDS: transfer_finish.finish_words). False: still held - the move goes on."""
    if not held.get("paused"):
        return False
    state = s.session_state().module("transfer_folders").session_there(source, name, run)
    if state != "running":
        return False
    shown = printable(s, name)
    out(f"sandbox-ai session move: {shown} runs on {there} as {printable(s, wanted)}, but {shown} was resumed on "
        f"{here} while its state was on its way: what it did since then is only there, so it was not stopped or "
        f"deleted there; once you have it (or need it no more), finish the move: "
        f"{s.launcher().FIXES.command_text(words)}")
    held["stopped"] = True  # (it runs there as the human resumed it: never resumed or paused again by the clean-up)
    return True


def write_pending(directory, data):
    """DATA written in full as DIRECTORY/PENDING (a temporary file renamed: never half a record)."""
    fd, temporary = tempfile.mkstemp(prefix=".session-", dir=directory)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(data, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, Path(directory) / PENDING)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def keep_new(s, key, data, existing, result, before):
    """The import's session KEY (its record DATA) kept - under the names' lock, as its last step. BEFORE(): what is
    written into its folder with it (what its last run released, a canary's mark). EXISTING: the session it replaces
    (--replace), else None: then the record is saved, then BEFORE. With EXISTING: the record waits beside it, BEFORE
    runs, the old session is deleted, and the record is renamed into place - whatever fails before the delete keeps
    the old one as it was (the new one is removed by the import's clean-up); a delete that failed after the old one
    was gone keeps the new one, said in RESULT's warnings."""
    if existing is None:
        s.save(key, data)
        before()
        return
    directory = s.session_dir(key)
    write_pending(directory, data)
    try:
        before()
        try:
            s.delete(existing, yes=True)
        except BaseException as exc:
            if (s.session_dir(existing) / "session.json").exists():
                raise  # (the old one is there as it was: nothing was replaced)
            result.setdefault("warnings", []).append(
                f"the session that was here before was deleted, but its delete did not end well: "
                f"{printable(s, exc)[:300]}")
        os.replace(directory / PENDING, directory / "session.json")
    finally:
        with contextlib.suppress(OSError):
            (directory / PENDING).unlink()
