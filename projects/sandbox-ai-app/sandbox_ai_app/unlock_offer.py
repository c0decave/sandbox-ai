"""Unlock... wherever the app meets a locked store of secrets (user 2026-12-14: "when the secrets are still locked you
cannot say 'unlock' in the app").

A command that needs a secret while the primary password's key is not held ends with `the secrets are locked
(encrypted with the primary password): sandbox-ai secrets unlock` (or the same sentence in the LLM endpoint's or the SSH
key's words: backend.SandboxAI.locked_words). On a terminal the launcher asks for the password itself - also in the app's
terminal tabs, which are real pseudo-terminals with a controlling terminal (pty_bridge) - but the app's background calls
(a dry run, "Preparing the start", an LLM server's check, a Git login, a session copy ...) have no terminal: there the
failure is shown, and this module is what offers the unlock right there.

- locked(thing): whether a command's result, an error or a text says the secrets are locked.
- offer(parent, sai, host, then): the primary password asked hidden, at once - never a message with OK and Unlock…
  first (user 2026-12-25) - in one question that names the system (title(host), question(host): "Unlock secrets -
  this computer" or the host's name; widgets.ask_password), `secrets unlock --password-stdin` on HOST
  (sai.unlock_for_store: the password on standard input only), a wrong password said in the next question - its
  error line, first and highlighted, in the app's language (failure_words) -, the human tries again or cancels -,
  THEN once it is unlocked.
- retry_if_locked(parent, sai, host, result, again): the one call a place makes with what failed: when RESULT is the
  locked refusal the offer is made and AGAIN (what failed) runs once after the unlock - True (the caller shows nothing
  yet); else False (the caller shows its result as before). A store locked again right after an unlock (a key that
  cannot be held) is not asked twice.
- sai_of(widget), host_of(widget): the SandboxAI and the host a widget works on, found up its parents (a warning that
  says the secrets are locked is this question in its place: widgets.unlock_at_once).
- store_host(text, host): the host whose store a refusal is about - HOST (where its command ran) unless the refusal
  names another: `secrets send` passes on the refusal of the host it sent to ("ct1 did not keep it: ... locked ...").
- send_unlocking(sai, name, host): `secrets send` from this machine, a locked store asked about where it is.
- UnlockButton: a button a page keeps beside its notice, shown while its text is the locked refusal.

The password never leaves this module but for the unlock's standard input: it is not logged, not kept and not part of
any message."""
from __future__ import annotations

import functools
import re
import time

from PySide6.QtWidgets import QPushButton

from . import applog, backend
from .files import printable, printable_text
from .i18n import tr

LOCAL = "local"
default_sai = None  # the window's SandboxAI (set by it): for a widget that finds none up its parents
# Whose store a locked refusal is about when it says so: the app's own words for a question nobody answered
# (backend.set_secret, send_secret: "the secrets are locked on this machine: ...", "... on ct1 (encrypted ...") and
# what `sandbox-ai secrets send NAME HOST` says of the host it sent to (secret_store.send: "HOST did not keep it: ...").
LOCKED_ON = re.compile(r"the secrets are locked on (this machine|[A-Za-z0-9][A-Za-z0-9_.-]{0,63})(?=[ :(]|$)")
NOT_KEPT = re.compile(r"(?:^|[\s:])([A-Za-z0-9][A-Za-z0-9_.-]{0,63}) did not keep it: ")


def locked(thing):
    """Whether THING says the encrypted secrets are locked: a command's (status, out, err), a dry run's (plan, message)
    or any other pair whose last text does, an exception or a text."""
    if isinstance(thing, BaseException):
        thing = str(thing)
    if isinstance(thing, str):
        return backend.SandboxAI.locked_words(thing)
    if isinstance(thing, tuple) and len(thing) == 3 and isinstance(thing[0], int):
        return backend.SandboxAI.secrets_locked(thing)
    if isinstance(thing, tuple):
        return any(isinstance(part, (str, BaseException)) and locked(part) for part in thing)
    return False


def alive(widget):
    """Whether WIDGET is a Qt object that still lives. Anything else (None, a parent that is no QObject: a page's
    part that only holds what its menu needs) is not one - asked for its host or its window it has none, and the
    message it wanted shown is shown (a warning's parent was asked for objectName() and the warning was lost)."""
    try:
        widget.objectName()
    except RuntimeError:  # its C++ object is deleted
        return False
    except AttributeError:  # no QObject (None too)
        return False
    return True


def sai_of(widget):
    """The SandboxAI of the page or window WIDGET is on (their attribute sai), else the window's."""
    while widget is not None and alive(widget):
        found = getattr(widget, "sai", None)
        if found is not None and hasattr(found, "secrets_unlock"):
            return found
        widget = widget.parentWidget()
    return default_sai


def page_unlocks(widget):
    """Whether the page WIDGET is on (the nearest ancestor with a sandbox-ai: sai_of's) has an Unlock… of its own
    (UnlockButton) for what its notices say: a status line there offers no second one."""
    while widget is not None and alive(widget):
        found = getattr(widget, "sai", None)
        if found is not None and hasattr(found, "secrets_unlock"):
            # (one that is shown now: a page's own Unlock… for another of its lines leaves this one without a fix -
            # audit r6 F8: the LLM servers' list line, whose page has Unlock… for `llm status`)
            return any(not button.isHidden() for button in widget.findChildren(UnlockButton))
        widget = widget.parentWidget()
    return False


def page_button_shown(page):
    """The page's own Unlock… is shown now: its status lines' own Unlock… (widgets.NoticeLabel) go - one is enough."""
    from PySide6.QtWidgets import QLabel
    for label in page.findChildren(QLabel) if page is not None and alive(page) else ():
        if getattr(label, "own_words", None) == "locked":
            label.own_words = None
            label.__dict__["own_entry"] = None
            own = label.__dict__.get("own_fix")
            if own is not None:
                own.hide()


HOST_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


def own_host(widget):
    """The host WIDGET itself works on, or None: its host() (a page with a chooser), its plain host (a dialog or a
    window of one host's session: Allowances, Checkpoints, the Operator window …) or that of the start it is of (its
    instance) - audit r5 S1: only host() was read, so those dialogs unlocked and updated this machine."""
    found = getattr(widget, "host", None)
    if callable(found):
        try:
            found = found()
        except Exception as _exc:  # noqa: BLE001 - a page without a host chosen yet
            applog.swallowed("unlock_offer", "host_of: a page without a host chosen yet", _exc)
            found = None
    if found is None:
        found = getattr(getattr(widget, "instance", None), "host", None)
    return found if isinstance(found, str) and HOST_NAME.fullmatch(found) else None


def host_of(widget, text=None):
    """The host a fix of what WIDGET shows runs on - one rule for every fix (the unlock, the update, the commands of
    a block): the host the command whose words WIDGET shows ran on (a status line keeps it: ran_on; TEXT: the words,
    asked of ran.py - the result being handled), else the host WIDGET's page, dialog or window works on (own_host,
    up its parents), else the host that lately said those words, else this machine."""
    from . import ran
    said = getattr(widget, "__dict__", {}).get("ran_on") if widget is not None and alive(widget) else None
    said = said or (ran.handled(text) if text else None)
    if isinstance(said, str) and said:
        return said
    seen = widget
    while seen is not None and alive(seen):
        name = own_host(seen)
        if name:
            return name
        seen = seen.parentWidget()
    lately = getattr(widget, "__dict__", {}).get("ran_lately") if widget is not None and alive(widget) else None
    return lately or (ran.lately(text) if text else None) or LOCAL


def store_host(text, host):
    """The host whose secrets the locked refusal TEXT is about: HOST - the host its command ran on (a page's) - unless
    the refusal names the store itself: this machine sent a secret to a host that did not keep it (that host's store,
    not the one the secret was just read from), or the app's own words say where (LOCKED_ON). Unlocking the page's host
    for another one's refusal sent the password typed to the wrong store, and what failed kept failing."""
    said = str(text or "")
    found = LOCKED_ON.search(said)
    if found:
        return LOCAL if found[1] == "this machine" else found[1]
    found = NOT_KEPT.search(said)
    if found:
        return found[1]
    return host or LOCAL


def title(host):
    """The password question's title: the system whose secrets it unlocks, this computer or the host's name."""
    if host in (None, "", LOCAL):
        return tr("Unlock secrets - this computer")
    return tr("Unlock secrets - {host}", host=printable(host))


def question(host, note=""):
    """The words of the password question (every place that unlocks: this module, the Secrets tab, the wizard): the
    system and the password, short; NOTE (why the last try did not unlock) first."""
    from .widgets import error_first
    text = tr("Primary password of the secrets on this computer:") if host in (None, "", LOCAL) else tr(
        "Primary password of the secrets on {host}:", host=printable(host))
    return error_first(note, text)  # (the dialog shows NOTE as its error line, highlighted)


THROTTLED = re.compile(r"too many wrong passwords: wait (\d+) s before the next attempt")


def failure_words(words):
    """Why the unlock failed, in the app's language: the launcher's own sentences for it (secret_store: "wrong primary
    password", "too many wrong passwords: wait N s before the next attempt", joined with "; ") translated; anything
    else as it was said."""
    said = []
    for part in str(words or "").split("; "):
        wait = THROTTLED.fullmatch(part.strip())
        if part.strip() == "wrong primary password":
            said.append(tr("wrong primary password"))
        elif wait:
            said.append(tr("too many wrong passwords: wait {seconds} s before the next attempt", seconds=wait[1]))
        else:
            said.append(part)
    return "; ".join(said)


def unlock_words(sai, host):
    """The unlock to try with a password typed: PASSWORD -> (words of a failure or None when the secrets are unlocked
    now, whether trying again is pointless) - SandboxAI.unlock_for_store; a stand-in without it: the command's status."""
    own = getattr(sai, "unlock_for_store", None)
    if callable(own):
        return own(host)

    def plain(password):
        status, out, err = sai.secrets_unlock(password, host)
        if status == 0:
            return None, False
        lines = printable_text(f"{err or ''}{out or ''}".strip()).splitlines()
        return (lines[-1] if lines else f"exit status {status}")[:300], False
    return plain


def offer(parent, sai, host, then=None, note=""):
    """Ask for the primary password of HOST's secrets, unlock them there and run THEN (a callable, or None: only said
    that they are unlocked). A wrong password is said in the next question; Cancel (or nothing typed) ends it. Runs on
    the GUI thread; the unlock itself in a thread of its own (a host answers over SSH). Returns at once."""
    from . import widgets
    from .short_notices import short_notice
    host = host or LOCAL
    if parent is not None and not alive(parent):
        parent = None
    password = widgets.ask_password(parent, title(host), question(host, note), tr("Unlock"))
    if not password:
        applog.log("INFO", "unlock_offer", f"the primary password for {host} was not typed: nothing unlocked")
        return

    def done(result, error):
        # (the dialog or page that asked may be gone by now - closed while the host was asked: what it wanted to run
        # again is gone with it, and what is said has no parent)
        gone = parent is not None and not alive(parent)
        over = None if gone else parent
        words, final = result if error is None and isinstance(result, tuple) else (
            printable_text(str(error))[:300] or tr("The unlock failed."), False)
        if words is None:
            backend.SandboxAI.UNLOCKED_AT[host] = time.monotonic()
            applog.log("INFO", "unlock_offer", f"the secrets on {host} are unlocked" + (
                " (what asked for it is closed: nothing is run again)" if gone and then is not None else ""))
            if then is not None and not gone:
                then()
            elif then is None:
                short_notice(over, tr("Secrets"), tr("The secrets are unlocked."))
            return
        if final:
            widgets.warn(over, title(host), tr("Not unlocked: {error}", error=failure_words(printable_text(words))))
            return
        offer(over, sai, host, None if gone else then,
              note=tr("Not unlocked: {error}", error=failure_words(printable_text(words))))
    # (the password is held by the partial alone, until the call has reported; what= keeps it out of the log line)
    widgets.background(functools.partial(unlock_words(sai, host), password), done=done, timeout=300, work=True,
                       what=f"sandbox-ai secrets: the primary password (unlock) on {host}")


def retry_if_locked(parent, sai, host, result, again):
    """True when RESULT (a command's (status, out, err), an error or the words of a refusal) is the locked refusal and
    the unlock is offered now (AGAIN runs after it, once); False: not locked (or locked again right after an unlock
    here: no second question) - the caller shows what failed as it did."""
    if not locked(result) or sai is None:
        return False
    host = host or LOCAL
    if backend.SandboxAI.unlocked_recently(host):
        return False
    offer(parent, sai, host, again)
    return True


class UnlockButton(QPushButton):
    """Unlock… beside a page's notice, shown (show_for) while the notice is the locked refusal; pressed it asks for
    the primary password on the page's host (offer) and runs THEN once the secrets are unlocked (the page's check)."""

    def __init__(self, page, then, host=None, parent=None):
        """HOST: the host whose secrets it unlocks - a name or a callable that gives one; None: the page's (host_of);
        the refusal it is shown for has the last word when it names another host's store (store_host)."""
        super().__init__(tr("Unlock…"), parent)
        self.page, self.then, self.host, self.said = page, then, host, ""
        self.setObjectName("unlock_button")
        self.setToolTip(tr("Type the primary password: the secrets stay unlocked for 8 hours, or until Lock "
                           "(sandbox-ai secrets unlock)"))
        self.hide()
        self.clicked.connect(lambda *_: self.ask())

    def ask(self):
        sai = sai_of(self.page)
        if sai is not None:
            host = self.host() if callable(self.host) else self.host
            offer(self.page, sai, store_host(self.said, host or host_of(self.page)), self.then)

    def show_for(self, message):
        """Shown when MESSAGE (a refusal, an error) says the secrets are locked, else hidden. Returns whether shown."""
        shown = locked(message) and sai_of(self.page) is not None
        self.said = str(message) if shown and isinstance(message, (str, BaseException)) else ""
        self.setVisible(shown)
        if shown:
            page_button_shown(self.page)
        return shown


def run_unlocking(sai, host, *args, **kwargs):
    """sai.host_run(HOST, *ARGS) of a command a human started that may read a secret, from a worker thread: when it
    ends locked, the unlock is asked in the dialog that is open (SandboxAI.retry_unlocked) and it runs once more. A
    SandboxAI without that (a stand-in): host_run as it is."""
    own = getattr(sai, "host_run_unlocking", None)
    return own(host, *args, **kwargs) if callable(own) else sai.host_run(host, *args, **kwargs)


def send_unlocking(sai, name, host, replace=False, source=None):
    """`sandbox-ai secrets send NAME HOST --yes` of this machine, from a worker thread: SandboxAI.send_secret - a store
    that is locked or has no primary password, this machine's or HOST's, is asked about where it is (never the host of
    the page that sends) and it is sent once more. SOURCE: the host that keeps the secret (--from SOURCE), not this
    machine. A SandboxAI without it (a stand-in): the command as it is."""
    far = ["--from", source] if source not in (None, LOCAL) else []
    own = getattr(sai, "send_secret", None)
    if callable(own):
        return own(name, host, replace=replace, source=source) if far else own(name, host, replace=replace)
    return sai.call("secrets", "send", name, host, "--yes", *(["--replace"] if replace else []), *far, timeout=180)


def retry_unlocking(sai, host, run):
    """RUN() - any command of a worker thread that returns (status, out, err) - with the unlock asked when it ends locked
    (SandboxAI.retry_unlocked), as run_unlocking does for host_run."""
    own = getattr(sai, "retry_unlocked", None)
    return own(host, run) if callable(own) else run()
