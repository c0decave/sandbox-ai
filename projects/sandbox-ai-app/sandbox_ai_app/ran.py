"""The host a command ran on travels with what it said (dead-end audit r5 S1; the user: the fix "on the host where
the problem is").

Before, a warning or a status line knew the host of its fix only when its caller passed it (ran_on, unlock_host) or
its page had a host chooser: the Sessions page (every host's rows), the dialogs of a host's session and the Operator
window unlocked this machine's store and updated this machine's sandbox-ai for what host h1 had said. Now nothing has
to be passed:

- SandboxAI.call notes every command that failed with the host it ran on (note; `hosts run HOST -- …` is HOST's) and
  returns a Result - the (status, out, err) tuple it always was, with ran_on.
- widgets.background collects what its call noted (begin, taken) - an exception gets it as ran_on - and hands it to
  whatever handles the result (handling): while DONE runs, the words of that call's commands are known as that
  host's, also when another host said the very same words meanwhile.
- said_on(thing): the host THING is from - a Result, an exception, or a text that holds words a failed command said
  (the result being handled first, then what was said lately) - or None. What widgets.inform, a status line
  (NoticeLabel) and unlock_offer.host_of ask; an explicit host a caller passes still wins.

No Qt; the notes are short lines of what commands said (never their input), kept a few minutes."""
from __future__ import annotations

import collections
import contextlib
import re
import threading
import time

LOCAL = "local"
RECENT_KEPT, RECENT_SECONDS, THREAD_KEPT = 64, 900, 32
LINES_KEPT, LINE_MIN, PART = 6, 12, 48
RECENT = collections.deque(maxlen=RECENT_KEPT)  # (when, host, lines): the failed commands of every thread, newest last
HANDLED = []  # the notes of the results being handled now, innermost last (the GUI thread)
_thread = threading.local()
_lock = threading.Lock()


class Result(tuple):
    """(status, out, err) of a command, with the host it ran on (ran_on)."""
    ran_on = None

    def __new__(cls, result, host=None):
        made = super().__new__(cls, result)
        made.ran_on = host
        return made

    def __reduce__(self):
        return tuple, (tuple(self),)


def host_of_args(args):
    """The host `sandbox-ai ARGS` of this machine runs its command on: HOST of `hosts run HOST -- …`, else here."""
    if len(args) > 2 and tuple(args[:2]) == ("hosts", "run") and isinstance(args[2], str) and args[2]:
        return args[2]
    return LOCAL


def lines_of(result):
    """The lines of RESULT's words a text is known by: the last few of what it said (stderr, else stdout)."""
    said = str(result[2] or "").strip() or str(result[1] or "").strip()
    found = [line.strip() for line in said.splitlines() if len(line.strip()) >= LINE_MIN]
    return tuple(found[-LINES_KEPT:])


def note(host, result):
    """RESULT ((status, out, err)) of a command that ran on HOST: a Result; a failure's words are noted."""
    host = host or LOCAL
    try:
        if result[0] != 0:
            lines = lines_of(result)
            if lines:
                entry = (time.monotonic(), host, lines)
                with _lock:
                    RECENT.append(entry)
                mine = getattr(_thread, "noted", None)
                if mine is not None:
                    mine.append(entry)
                    del mine[:-THREAD_KEPT]
    except Exception:  # noqa: BLE001 - a note never changes a command's outcome
        pass
    return Result(result, host)


def begin():
    """This thread's notes from now on are those of one call (widgets.background's worker)."""
    _thread.noted = []


def taken(error=None):
    """What this thread noted since begin (and no more after); ERROR (what the call raised) carries the host of the
    last of it as ran_on, unless it names its own."""
    mine, _thread.noted = getattr(_thread, "noted", None) or [], None
    if error is not None and mine and getattr(error, "ran_on", None) is None:
        with contextlib.suppress(Exception):
            error.ran_on = mine[-1][1]
    return list(mine)


@contextlib.contextmanager
def handling(notes):
    """While the block runs (the GUI thread: a call's result is handled), NOTES are what the words shown come from."""
    HANDLED.append(list(notes or ()))
    try:
        yield
    finally:
        HANDLED.pop()


def held(line, text):
    """Whether TEXT holds LINE, whole or - a text cut by its page - its beginning or end."""
    return line in text or len(line) > PART and (line[:PART] in text or line[-PART:] in text)


def named(host, text):
    return re.search(r"(?<![\w.-])" + re.escape("this machine" if host == LOCAL else host) + r"(?![\w.-])", text) \
        is not None


def among(notes, text):
    """The host whose noted words TEXT holds: the only one, else the one TEXT names, else the newest."""
    hosts = []
    for _when, host, lines in reversed(notes):
        if host not in hosts and any(held(line, text) for line in lines):
            hosts.append(host)
    if len(hosts) > 1:
        return next((host for host in hosts if host != LOCAL and named(host, text)), hosts[0])
    return hosts[0] if hosts else None


def handled(text):
    """The host of the result being handled now whose words TEXT holds, or None."""
    text = str(text or "")
    if not text.strip():
        return None
    for notes in reversed(HANDLED):
        found = among(notes, text) if notes else None
        if found:
            return found
    return None


def lately(text):
    """The host that lately said words TEXT holds, or None."""
    text = str(text or "")
    if not text.strip() or not RECENT:
        return None
    since = time.monotonic() - RECENT_SECONDS
    with _lock:
        notes = [entry for entry in RECENT if entry[0] >= since]
    return among(notes, text) if notes else None


def said_on(thing):
    """The host THING is from: a Result's or an exception's own, else that of the words (handled, lately); None."""
    own = getattr(thing, "ran_on", None)
    if isinstance(own, str) and own:
        return own
    if isinstance(thing, BaseException):
        host = getattr(thing, "host", None)
        if isinstance(host, str) and host:
            return host
    if isinstance(thing, tuple):
        thing = "\n".join(str(part) for part in thing if isinstance(part, (str, BaseException)))
    text = str(thing or "")
    return handled(text) or lately(text)
