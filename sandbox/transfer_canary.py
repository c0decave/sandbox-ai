#!/usr/bin/env python3
"""A session a canary paused, and its copies (session_state.py: export, duplicate, copy, move, import).

The rule (fixes.canary_gate): what a canary paused runs on only after the human's explicit canary answer - in this
start or in any copy of it. So a copy, a duplicate, an export or a move of a session that is paused by a canary, or
was stopped with the canary unanswered (fixes.CANARY_MARK), is asked about on a terminal with the canary named and
refused everywhere else (code canary-paused) - and so is the start of a fresh run from its settings (fresh: new-from
--start, copy --config-only), which is said wherever it is only planned; and the mark travels in the archive (the manifest's part "canary",
and the archive's version MARKED_VERSION): the import keeps the mark on the new session, whose resume is gated
there as it is here. A sandbox-ai that does not know the mark refuses such an archive by its version ("made by a
newer sandbox-ai ... update this one") - it never keeps an unmarked copy. Standard library only."""

import functools

MARKED_VERSION = 3  # the manifest's version of an archive with a canary's mark (session_inspect.ARCHIVE_VERSION: 2)
ANSWERED = set()    # the sessions whose copy the human said yes to in this command, on this terminal


def fixes_of(s):
    return s.launcher().FIXES


def copies(function):
    """FUNCTION(s, ...) copies a session (export, duplicate, copy, move): nothing in it resumes the session it
    reads (fixes.copying) - the canary's question of a copy is the gate's one, below."""
    @functools.wraps(function)
    def run(s, *args, **kwargs):
        with fixes_of(s).copying():
            return function(s, *args, **kwargs)
    return run


def kept(s, key):
    """KEY is a kept session of this machine (a run without one has no state to copy as a session)."""
    try:
        return (s.root() / str(key) / "session.json").is_file()
    except (OSError, TypeError, ValueError):
        return False


def gate(s, key, move=False):
    """fixes.canary_gate before the session KEY is copied, duplicated, exported or moved (MOVE). True: a canary's
    mark is on it and the human said yes here; False: none. Else the gate's refusal. One answer per command."""
    if not kept(s, key):
        return False
    if key in ANSWERED:
        return True
    action = ("move it (it stays marked: it starts at the other end only after your canary answer there)" if move
              else "copy it (the copy stays marked: it starts only after your canary answer)")
    if s.canary_gate(key, action):
        ANSWERED.add(key)
        return True
    return False


FRESH = "start a new run with its settings"  # (the gate's question: "... : start a new run with its settings now?")


def fresh(s, key, start):
    """A fresh run from the settings of the session KEY - `session new-from`, `session copy --config-only`: no
    conversation and no HOME go along, so it is not the paused agent going on, and it is allowed; but its workspace,
    rules and options would run again while the canary is unanswered, so it is said (live round 7, H4). What the
    canary met (the caller says note()'s one line, and its JSON carries it), None without a mark. START - the run
    is started now: the gate's one question first, on a terminal, with the canary named; no --yes and no --fix
    answers it, and without a terminal it is the gate's refusal (canary-paused: the web's and the app's own canary
    question, then `sandbox-ai canaries resume NAME`) - or the same without the start."""
    if not kept(s, key) or not fixes_of(s).paused_by_canary(s.session_dir(key)):
        return None
    if start:
        s.canary_gate(key, FRESH)
    return fixes_of(s).canary_said(s.session_dir(key))


def note(shown, said):
    """The one line of a fresh run from a marked session's settings (never the refusal's words: nothing is refused)."""
    return (f"a canary had paused {shown} ({said or 'a planted credential was read or sent'}): only its settings are "
            f"used - {shown} itself stays as it is")


def marked(s, key, parts):
    """PARTS of the archive of the session KEY, with the canary's mark when one is on it: {"canary": {"said"}}."""
    fixes = fixes_of(s)
    if kept(s, key) and fixes.paused_by_canary(s.session_dir(key)):
        parts["canary"] = {"said": fixes.canary_said(s.session_dir(key))}
    return parts


def said_of(parts):
    """What the canary met, from an archive's PARTS (untrusted: one printable line); None without a mark."""
    part = parts.get("canary") if isinstance(parts, dict) else None
    if not isinstance(part, dict):
        return None
    text = part.get("said") if isinstance(part.get("said"), str) else ""
    return "".join(char for char in " ".join(text.split()) if char.isprintable())[:300]


def arrive(s, key, parts, result):
    """The import kept the session KEY: an archive with a canary's mark leaves the mark on it (RESULT's "canary":
    what it met) - its resume asks the gate here."""
    said = said_of(parts)
    if said is None:
        return
    fixes_of(s).canary_keep(s.session_dir(key), said)
    result["canary"] = said


def replaced(s, existing, result):
    """An import with --replace deletes the session EXISTING first: one with a canary's mark on it is said in
    RESULT ("replaced_canary": what the canary met) - a delete is allowed, but not without a word that the mark
    went with it (live round 7, low 5)."""
    if kept(s, existing) and fixes_of(s).paused_by_canary(s.session_dir(existing)):
        result["replaced_canary"] = fixes_of(s).canary_said(s.session_dir(existing))


def replaced_line(shown, said):
    return (f"note: the session {shown} that was here before had been paused by a canary"
            f"{' (' + said + ')' if said else ''}: it was replaced, and its mark went with it")


def line(shown, said, imported=True, where=""):
    """The last line of an import of a marked archive, in place of "continue it: sandbox-ai resume NAME"."""
    what = f": {said}" if said else ""
    if not imported:
        return f"a canary had paused it (a planted credential was read or sent{what}): it would be kept marked here"
    return (f"a canary had paused it (a planted credential was read or sent{what}): it is kept stopped and starts "
            f"only after your answer: sandbox-ai {where}canaries resume {shown}, then sandbox-ai {where}resume {shown}")


def not_started(s, key, out, command, shown, there, target, where, move=False, said=None):
    """After the import at the other end: a marked session is never started there by the copy or move. True: said by
    OUT (it is kept there, stopped and marked; here it stays as it was), and the transfer ends well."""
    if said is None:
        if not kept(s, key) or not fixes_of(s).paused_by_canary(s.session_dir(key)):
            return False
        said = fixes_of(s).canary_said(s.session_dir(key))
    out(f"sandbox-ai session {command}: {shown} was imported on {there} as {target}, not started: "
        + line(target, said, True, where)
        + (f"; {shown} stays where it was, as it was (delete it once the other runs)" if move else ""))
    return True


def too_old(said):
    """The other end's refusal of a marked archive by its version (an import that does not know the mark)."""
    return "made by a newer sandbox-ai" in said and f"archive version {MARKED_VERSION}" in said
