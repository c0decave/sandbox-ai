"""Update sandbox-ai where it is too old, right where that is met (user 2026-12-25: "Wir wollen immer direkt aus der App
eine Lösung haben!"): no "update it (Hosts › Update sandbox-ai / sandbox-ai hosts update HOST)" to copy.

- A warning whose text says a host's sandbox-ai is too old (backend.HostTooOld, or words a page noted with
  backend.too_old) has a button "Update sandbox-ai on HOST" beside OK (box_button, from widgets.inform - as the locked
  store is asked at once there): that is the one question; pressed, the update runs and what failed runs again.
- run(parent, sai, host, then, from_here): the update itself, built on what the Board's start does
  (update_host_then_start): another host by `sandbox-ai hosts update HOST --json` in the background (FROM_HERE: with
  this machine's copy, which has what the host lacks), an update with sudo that must ask in a terminal tab of the app
  (prerequisites.update_in_tab's command, hosts update_terminal); this machine by `sandbox-ai update` in a terminal tab
  (`sudo sandbox-ai update` for a system installation, as the window's Update now… does). THEN once it is done.
- UpdateButton: "Update sandbox-ai on HOST" beside a page's notice (show_for(host): shown, hidden with None).
"""
from __future__ import annotations

import re
import shlex

from PySide6.QtWidgets import QMessageBox, QPushButton

from . import applog, backend
from .files import printable, printable_text
from .i18n import tr

LOCAL = "local"
default_window = None  # the app's main window (set by it): its terminal tabs, for a window that has none of its own


def label(host):
    """The button's words: "Update sandbox-ai on HOST" (this machine: "Update sandbox-ai")."""
    if host in (None, "", LOCAL):
        return tr("Update sandbox-ai")
    return tr("Update sandbox-ai on {host}", host=printable(host))


def alive(widget):
    if widget is None:
        return False
    try:
        widget.objectName()
    except RuntimeError:
        return False
    return True


def window_of(parent):
    """The window whose terminal tabs a fix of PARENT runs in (its in_terminal): the main window PARENT is in - also
    from a dialog of it (the app's dialogs block nothing: the tab runs behind them) or a dialog of a dialog - else
    the app's main window (default_window): a window of its own - the Operator window, a window without a parent -
    has no terminal, and its update ended in "No terminal to run it in" (audit r5 S8). None: no window at all."""
    widget = parent if alive(parent) else None
    for _depth in range(8):
        window = widget.window() if widget is not None else None
        if not alive(window):
            break
        if callable(getattr(window, "in_terminal", None)):
            return window
        widget = window.parentWidget()
        if not alive(widget):
            break
    return default_window if alive(default_window) and callable(getattr(default_window, "in_terminal", None)) \
        else None


def said(parent, title_text, text, warning=False):
    from . import widgets
    from .short_notices import short_notice
    over = parent if alive(parent) else None
    if warning:
        widgets.warn(over, title_text, text, modal=False)
    else:
        short_notice(over, title_text, text)


def finished(parent, host, then):
    """The update of HOST is done: THEN (what failed, once), else said."""
    applog.log("INFO", "update_offer", f"sandbox-ai on {printable(host)} is updated")
    backend.forget_too_old(host)  # (what said it is too old no longer offers its update)
    if then is not None and (parent is None or alive(parent)):
        then()
    else:
        said(parent, label(host), tr("sandbox-ai is updated."))


def run(parent, sai, host, then=None, from_here=False):
    """Update sandbox-ai on HOST (LOCAL: this machine) and run THEN once it is done; what fails is said. Returns at
    once (the update runs in the background or in a terminal tab)."""
    from . import widgets
    host = host or LOCAL
    if host == LOCAL:
        return run_here(parent, sai, then)
    from_here = bool(from_here) and callable(getattr(sai, "host_update_from_here_supported", None)) \
        and sai.host_update_from_here_supported()
    applog.log("INFO", "update_offer", f"sandbox-ai on {printable(host)} is updated (asked)"
                                       + (" with this machine's copy" if from_here else ""))

    def done(result, error):
        problem = printable_text(error) if error is not None else \
            printable(str((result or {}).get("error") or "")) if isinstance(result, dict) else ""
        if problem and isinstance(result, dict) and (result.get("needs_password") or result.get("needs_sudo")):
            # sudo on the host wants its password: only a terminal can answer it - the update in a tab of the app.
            if in_tab(parent, sai, host, then):
                return
        if problem and UNASKED.search(problem):
            # A git checkout there too old to update itself unasked (`sandbox-ai update --yes`): its own `sandbox-ai
            # update` asks - in a terminal tab on that host, one click; then THEN (live audit r6 G10: the two lines
            # to type there were the last word).
            if own_update(parent, sai, host, then, problem):
                return
        if problem:
            said(parent, tr("Not updated"), problem, warning=True)
            return
        getattr(sai, "forget_host_options", lambda name: None)(host)
        finished(parent, host, then)
    widgets.background(lambda: sai.host_update(host, from_here=from_here), timeout=1800, work=True,
                       what=f"updating sandbox-ai on {host}", done=done)
    return True


# hosts.update's words for a checkout whose `sandbox-ai update` does not take --yes yet (hosts_01: "… there is a git
# checkout (PATH) too old to update its checkout by itself: nothing was changed there (in that folder there: git
# pull --ff-only, then ./install.sh --from .)")
UNASKED = re.compile(r"too old to update its checkout by itself")
UNASKED_HINT = re.compile(r":? ?nothing was changed there \(in that folder there: [^)]*\)")


def own_update(parent, sai, host, then, problem):
    """HOST's sandbox-ai is a checkout too old to update itself unasked (PROBLEM: hosts.update's words): asked once
    - the problem first, without the lines to type - and its own `sandbox-ai update` run in a terminal tab on that
    host, where it asks; THEN once it ended well. True when it was dealt with here (asked: done or declined); False
    when no terminal tab can be opened here (the caller says the problem as it is)."""
    from . import widgets
    window = window_of(parent)
    if window is None or not callable(getattr(sai, "host_terminal", None)):
        return False
    over = parent if alive(parent) else None
    words = printable_text(UNASKED_HINT.sub("", problem)).strip()
    words += "\n\n" + tr("Its own update asks there: run it in a terminal on {host} now?", host=printable(host))
    if widgets.choose(over, tr("Not updated"), words,
                      [("terminal", tr("Update in a terminal on {host}", host=printable(host)))]) != "terminal":
        return True
    try:
        argv = sai.host_terminal(host, "update")
    except (OSError, ValueError) as exc:
        said(parent, tr("Not updated"), printable_text(exc), warning=True)
        return True

    def ended(status):
        if status == 0:
            getattr(sai, "forget_host_options", lambda name: None)(host)
            finished(parent, host, then)
        else:
            said(parent, tr("Not updated"), tr("{host}: update", host=printable(host)) + ": "
                 + tr("exit status {status}", status=status), warning=True)
    applog.log("INFO", "update_offer", f"sandbox-ai on {printable(host)}: its own update in a terminal tab (asked)")
    if not window.in_terminal(argv, tr("{host}: update", host=printable(host)), embedded=True, ended=ended):
        said(parent, tr("Not updated"), tr("The terminal did not start."), warning=True)
    return True


def in_tab(parent, sai, host, then):
    """HOST's update in a terminal tab of the app, where sudo there asks for its password; THEN when it ends well.
    False when no tab opens."""
    window = window_of(parent)
    if window is None:
        return False
    try:
        argv = sai.host_update_terminal(host)
    except (OSError, ValueError) as exc:
        applog.log("WARNING", "update_offer", f"the update of {printable(host)} in a terminal tab: "
                                              f"{applog.error_text(exc)}")
        return False

    def ended(status):
        if status == 0:
            getattr(sai, "forget_host_options", lambda name: None)(host)
            finished(parent, host, then)
        else:
            said(parent, tr("Not updated"), tr("{host}: update", host=printable(host)) + ": "
                 + tr("exit status {status}", status=status), warning=True)
    return bool(window.in_terminal(argv, tr("{host}: update", host=printable(host)), embedded=True, ended=ended))


def run_here(parent, sai, then=None):
    """This machine's sandbox-ai updated in a terminal tab (`sandbox-ai update`; a system installation's with sudo,
    which asks there), THEN once it ended well."""
    from . import widgets
    route, where = backend.update_route(sai.directory)
    window = window_of(parent)
    if route == "package" and callable(getattr(window, "open_release_page", None)):
        window.open_release_page()  # (a package that cannot replace itself: its new file)
        return True
    try:
        argv = backend.self_update_command(sai, route, where=where)
    except backend.NoSudo as exc:
        said(parent, tr("Not updated"), tr("Only root updates this installation ({path}), and there is no sudo here: "
                                           "{command}", path=printable(where), command=printable_text(exc)),
             warning=True)
        return False
    except ValueError as exc:
        said(parent, tr("Not updated"), printable_text(exc), warning=True)
        return False
    if window is None:
        said(parent, tr("Not updated"), tr("No terminal to run it in: {command}", command=shlex.join(argv)),
             warning=True)
        return False
    applog.log("INFO", "update_offer", f"this machine's sandbox-ai is updated (asked): {shlex.join(argv)}")

    def ended(status):
        if status == 0:
            finished(parent, LOCAL, then)
        else:
            said(parent, tr("Not updated"), tr("exit status {status}", status=status), warning=True)
    started = window.in_terminal(argv, tr("Update sandbox-ai"), embedded=True, ended=ended)
    if not started:
        widgets.warn(parent if alive(parent) else None, tr("Not updated"), tr("The terminal did not start."))
    return bool(started)


def host_for(found, widget, text=None, ran_on=None):
    """The host to update for FOUND (backend.too_old_said(TEXT)) - one rule for every place that offers the update:
    a host FOUND names wins; this machine only when it is named as such (no TEXT given, or TEXT has words a page
    noted with backend.too_old) - words that name it only by the update's command ("... (sandbox-ai update)": what a
    sandbox-ai says of itself) are those of the sandbox-ai the command ran on, and words that name none ("the
    sandbox-ai there") too: RAN_ON, else the host the page WIDGET is on works on (live audit 2026-12-25, R3: a host's
    own hint updated this machine)."""
    host = found[0]
    if host and host != LOCAL:
        return host
    if host == LOCAL and (text is None or any(words in str(text) for words in backend.TOO_OLD_SAID)):
        return LOCAL
    from . import unlock_offer
    return ran_on or unlock_offer.host_of(widget if alive(widget) else None, text) or LOCAL


def said_on(text, found, parent=None, ran_on=None):
    """host_for with the text first (the R3 callers and their tests)."""
    return host_for(found, parent, str(text or ""), ran_on)


def box_button(box, parent, text, then=None, ran_on=None):
    """When TEXT (a warning's) says a host's sandbox-ai is too old (backend.too_old_said): a button "Update sandbox-ai
    on HOST" in BOX that updates it and runs THEN (what failed). RAN_ON: the host the command that failed ran on (None:
    the page's - said_on). The button, or None."""
    found = backend.too_old_said(text)
    if found is None:
        return None
    from . import unlock_offer
    sai = unlock_offer.sai_of(parent)
    if sai is None:
        return None
    host, from_here = host_for(found, parent, str(text or ""), ran_on), found[1]
    button = box.addButton(label(host), QMessageBox.ButtonRole.AcceptRole)
    button.setObjectName("update_offer_button")
    button.clicked.connect(lambda *_: run(parent, sai, host, then, from_here))
    return button


def click_again(widget, said_title=None, said_text=None):
    """WIDGET's own action now that what blocked it is fixed (its click: widgets.button's slot is what `again` runs
    once more after a further fix); a page that has not read yet reads first (page_read) and the click follows
    once the widget can; nothing is left for the human to repeat. SAID_TITLE, SAID_TEXT: said when it still
    cannot after a while."""
    from PySide6.QtCore import QTimer
    from . import widgets

    def click(tries=0):
        if not alive(widget):
            return
        if widget.isEnabled() and widgets.fix_of(widget) is None:
            widget.click()
        elif tries < 10:
            QTimer.singleShot(500, lambda: click(tries + 1))
        elif said_title:
            said(widget, said_title, said_text or "")
    if alive(widget) and not (widget.isEnabled() and widgets.fix_of(widget) is None):
        read = widgets.page_read(widget)
        if read is not None:
            read()
    click()


def click_fix(widget, why, again=None, title=None):
    """What a click on WIDGET does while it cannot do its own (widgets.set_enabled's FIX) because a sandbox-ai is too
    old for it (WHY says so: backend.too_old_said) - the one question with WHY and "Update sandbox-ai on HOST", the
    update, then WIDGET's own action when it can by then. AGAIN: what runs after the update instead of WIDGET's click
    (a menu entry's own action; WIDGET is then the page it is on). None: WHY is no such reason."""
    found = backend.too_old_said(why)
    if found is None:
        return None

    def then():
        if again is not None:
            again()
        else:
            click_again(widget, label(host_for(found, widget, str(why))), tr("sandbox-ai is updated."))

    def fix():
        from . import unlock_offer, widgets
        sai = unlock_offer.sai_of(widget)
        host = host_for(found, widget, str(why))
        if sai is not None and widgets.choose(widget, title or label(host), printable_text(str(why)),
                                              [("update", label(host))]) == "update":
            run(widget, sai, host, then, found[1])
    return fix


class UpdateButton(QPushButton):
    """"Update sandbox-ai on HOST" beside a page's notice that says HOST's sandbox-ai is too old: show_for(HOST) shows
    it (None hides it); pressed, the update runs and THEN (the page's read again) after it."""

    def __init__(self, page, then=None, parent=None):
        super().__init__(tr("Update sandbox-ai"), parent)
        self.page, self.then, self.target, self.from_here = page, then, None, False
        self.setObjectName("update_button")
        self.hide()
        self.clicked.connect(lambda *_: self.update_now())

    def show_found(self, found, text=None):
        """show_for what backend.too_old_said(TEXT) FOUND (None: hidden; no host named, or this machine named only
        by the update's command - host_for: the page's, read again when it is pressed - a label is given its text
        before its page has it)."""
        self.unnamed = bool(found) and (not found[0] or host_for(found, None, text) != found[0]
                                        or found[0] == LOCAL and text is not None
                                        and not any(words in str(text) for words in backend.TOO_OLD_SAID))
        return self.show_for(host_for(found, self.page, text), found[1]) if found else self.show_for(None)

    def show_for(self, host, from_here=False):
        self.target, self.from_here = host, from_here
        if host:
            self.setText(label(host))
        self.setVisible(bool(host))
        return bool(host)

    def showEvent(self, event):  # noqa: N802 - on its page by now: the host that page works on
        super().showEvent(event)
        if getattr(self, "unnamed", False):
            self.show_for(host_for((None, self.from_here), self.page), self.from_here)

    def update_now(self):
        from . import unlock_offer
        sai = unlock_offer.sai_of(self.page)
        if getattr(self, "unnamed", False):
            self.target = host_for((None, self.from_here), self.page)
        if sai is not None and self.target:
            run(self.page, sai, self.target, self.then, self.from_here)
