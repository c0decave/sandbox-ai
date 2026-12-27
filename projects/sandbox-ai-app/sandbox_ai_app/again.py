"""What to run again once a fix is done, known without each place saying so (live audit 2026-12-25, R12: the host
key was trusted, the store unlocked, the host updated - and then "do it again", because 354 of 371 warnings named no
continuation).

A warning that turns into a fix's question (widgets.inform: the locked store, a host's SSH failure, a too-old
sandbox-ai) asks here what led to it, and that runs once the fix is done:

- the background call whose result is being handled (widgets.background keeps it while its DONE runs): when the call
  itself failed, that one call runs again with the same DONE - the step that failed, not the whole action;
- else the action a human started and that is still running: the slot of a widgets.button or of a context menu's
  entry (acting), handed on to the background calls it starts and to theirs;
- else the button or menu action whose signal is being delivered to a method of the warning's page or dialog
  (QObject.sender(): known only while that slot runs, so never some click before).

Only on the GUI thread. Nothing is found for a warning nobody's action led to (a timer's read): the fix is then done
and said, never some other action run."""
from __future__ import annotations

import contextlib

from . import applog

STACK = []  # the continuations of what runs now, innermost last (None: nothing to run again)
# What runs now goes on after a start was resumed for it ("Resume NAME on HOST and go on?" - live_fixes): (name,
# host), innermost last. A background call started meanwhile keeps it (widgets.background), and when that call fails
# its failure is shown with Try again unless its own handler showed it (SAID counts the boxes; live audit r6 G9: the
# continued `net show` failed and nothing was said).
AFTER = []
SAID = [0]  # how many warnings and questions were shown so far (widgets.inform, choose)
FAILED = []  # of the background results being handled now, innermost last: the call again when it failed, else None


@contextlib.contextmanager
def handling(rerun):
    """While the block runs, a background call's result is handled; RERUN: that call once more when it failed, else
    None. What a status line keeps for the words it is given meanwhile (failed_call)."""
    FAILED.append(rerun)
    try:
        yield
    finally:
        FAILED.pop()


def failed_call():
    """The background call whose failure is being handled now, to run once more (a callable), or None: what a status
    line that says the failure runs after its fix where its dialog has no read of its own (audit r5 S7)."""
    return FAILED[-1] if FAILED else None


@contextlib.contextmanager
def acting(action):
    """While the block runs, ACTION (a callable without arguments, or None) is what a fix runs again."""
    STACK.append(action)
    try:
        yield
    finally:
        STACK.pop()


@contextlib.contextmanager
def continuing(name, host):
    """While the block runs, what is done goes on after the start NAME on HOST was resumed for it."""
    AFTER.append((name, host))
    try:
        yield
    finally:
        AFTER.pop()


def continued():
    """(name, host) of the start that was resumed for what runs now, or None."""
    return AFTER[-1] if AFTER else None


def after_resume(name, host, then):
    """THEN as what goes on after the resume of NAME on HOST: a callable that runs it so (continuing)."""
    def go(*args):
        with continuing(name, host):
            return then(*args)
    return go


@contextlib.contextmanager
def beside():
    """While the block runs, what is started is NOT what goes on after a resume: the page's read after the action
    (its lists and what they read in turn) - a read of the page that fails says so on the page, never as "what was
    asked for then did not work"."""
    AFTER.append(None)
    try:
        yield
    finally:
        AFTER.pop()


def said():
    """A warning or a question was shown (a failure its handler showed is not shown a second time)."""
    SAID[0] += 1


def run(slot, *args):
    """SLOT(*ARGS) as a human's action: it is what runs again after a fix met while it runs (and in the background
    calls it starts)."""
    with acting(lambda: run(slot, *args)):
        return slot(*args)


def alive(widget):
    if widget is None:
        return False
    try:
        widget.objectName()
    except RuntimeError:
        return False
    return True


def of_sender(widget):
    """The click or trigger again of the button or menu action whose signal is being delivered to a method of
    WIDGET or of a widget it is in, else None. A checkable one is left (a second click would undo it)."""
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QAbstractButton
    seen = 0
    while alive(widget) and seen < 12:
        seen += 1
        try:
            sender = widget.sender()
        except RuntimeError:
            sender = None
        if isinstance(sender, QAbstractButton) and not sender.isCheckable():
            return lambda: sender.click() if alive(sender) and sender.isEnabled() else None
        if isinstance(sender, QAction) and not sender.isCheckable():
            return lambda: sender.trigger() if alive(sender) and sender.isEnabled() else None
        widget = widget.parentWidget() if callable(getattr(widget, "parentWidget", None)) else None
    return None


def current(widget=None):
    """What a fix met now runs again (a callable), or None: the innermost of what runs now (acting), else WIDGET's
    button or menu action (of_sender)."""
    if STACK:
        return STACK[-1]
    try:
        return of_sender(widget)
    except Exception as _exc:  # noqa: BLE001 - nothing known then: the fix is done and said
        applog.swallowed("again", "current: the sender is not read", _exc)
        return None


def failed(result, error):
    """Whether a background call's outcome is a failure of the call itself (so the call is what runs again): an
    exception (not a timeout: its thread still runs), a (status, out, err) with a status other than 0, a mapping with
    an error (or ok false), and - whatever its shape (a pair, a text, a list of results:
    audit r8 A8-6) - a result that holds a refusal with a fix from here (a locked store, a too-old sandbox-ai, the lines
    to copy, a canary's pause)."""
    if error is not None:
        return not isinstance(error, TimeoutError)
    if isinstance(result, tuple) and len(result) == 3 and isinstance(result[0], int) and not isinstance(result[0], bool):
        return result[0] != 0
    if isinstance(result, dict):
        if result.get("error") or result.get("ok") is False:
            return True
        if result.get("ok") is True:
            return False
    words = said_in(result)
    if not words:
        return False
    try:
        from . import widgets
        return widgets.refusal_said(words)
    except Exception as _exc:  # noqa: BLE001 - not read: no failure known
        applog.swallowed("again", "failed: the result's words are not read", _exc)
        from . import unlock_offer
        return unlock_offer.locked(words)


def said_in(result, depth=0):
    """The words a result of any shape holds (its texts, those of its parts), at most a few levels deep."""
    if isinstance(result, str):
        return result
    if isinstance(result, BaseException):
        return str(result)
    if depth > 3:
        return ""
    if isinstance(result, (tuple, list)):
        return "\n".join(filter(None, (said_in(part, depth + 1) for part in list(result)[:16])))
    if isinstance(result, dict):
        return "\n".join(filter(None, (said_in(part, depth + 1) for part in list(result.values())[:16])))
    return ""
