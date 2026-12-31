"""Nothing runs that a page's action could act on (Add to a running session…, Give to a running sandbox…, Attach to…,
Give to a running sandbox of a kit): its start offered right there - the Board's Start on that host, with what the
action gives put onto the board's start line first when a start takes it (--mcp NAME, --vpn PROFILE, --identity NAME,
--publish KIND) - and, where the action needs a session that runs, the action again once one runs there (dead-end
round R27: "No sandbox runs on this machine now." with only OK, "start one", "right click, Give to a sandbox on another
host…"). The Board's own Start asks what it asks (its checks, its fixes); nothing starts unasked."""
from __future__ import annotations

from . import applog, live_fixes, widgets
from .files import printable
from .i18n import tr

LOCAL = "local"
START_SECONDS = 300  # how long the action waits for the session it started to run (as Operator mode does)
RUNNING_KINDS = ("run", "session")


def window_of(page):
    """The main window PAGE is in - one with a Board and a Sessions page - else None (a page alone, in a test)."""
    def main(widget):
        return widget is not None and hasattr(widget, "show_page") and hasattr(widget, "built")
    window = page.window() if page is not None and hasattr(page, "window") else None
    if main(window):
        return window
    if page is None:
        return None
    from PySide6.QtWidgets import QApplication  # (a page in a window of its own, a dialog: the app's main window)
    return next((top for top in QApplication.topLevelWidgets() if main(top)), None)


def running_keys(window, host):
    """The keys of what runs on HOST now, as the Sessions page of WINDOW lists it (this machine and the hosts)."""
    page = window.built("sandboxes") if window is not None else None
    found = getattr(page, "instances", None) or {}
    return {key for key, instance in found.items()
            if (getattr(instance, "host", LOCAL) or LOCAL) == (host or LOCAL)
            and getattr(instance, "kind", "") in RUNNING_KINDS and getattr(instance, "state", "") == "running"}


def start_label(host, given=False):
    if given:
        return tr("Start a session with it") if host in (None, LOCAL) else \
            tr("Start a session with it on {host}", host=printable(host))
    return tr("Start a session") if host in (None, LOCAL) else tr("Start a session on {host}", host=printable(host))


def offer(page, host, said, title, then=None, options=None, more=(), ask=True):
    """SAID (nothing runs on HOST for PAGE's action TITLE) asked once with the Board's Start on HOST - and MORE's
    [(key, label, action)] beside it. OPTIONS ([words], [options it replaces]): put onto the board's start line first
    (prerequisite_apply_options); a board that does not take them starts as it is and THEN runs after all. THEN(): once a
    session runs there (the Sessions page lists one that did not run before), the action again. ASK False: the human
    chose the start already (a dialog's own button) - not asked again. True: started (or MORE's action done); False:
    declined, or no Board to start with (SAID said as before)."""
    window = window_of(page)
    board = window.built("board") if window is not None else None
    if board is None or not hasattr(board, "start"):
        widgets.warn(page, title, said)
        return False
    answer = "start" if not ask else widgets.choose(page, title, said, [
        ("start", start_label(host, given=bool(options))), *[(key, label) for key, label, _action in more]])
    for key, _label, action in more:
        if answer == key:
            action()
            return True
    if answer != "start":
        return False
    host = host or LOCAL
    if board.host() != host and not (hasattr(board, "choose_host_by_hand") and board.choose_host_by_hand(host)):
        widgets.warn(page, title, tr("{host} is not among the Board's hosts.", host=printable(host)))
        return False
    if options:
        add, remove = options
        taken = bool(board.prerequisite_apply_options(list(add), list(remove)))
        applog.log("INFO", "start_offer", f"{title}: {' '.join(map(str, add))} put onto the board's start"
                   if taken else f"{title}: the board did not take {' '.join(map(str, add))}: started as it is, "
                   "the action goes on once it runs")
        if taken:
            then = None  # (the start has it: nothing to give it afterwards)
    before = running_keys(window, host)
    applog.log("INFO", "start_offer", f"{title}: nothing ran on {printable(host)}: the Board's start, asked there")
    window.show_page("board")
    board.start()
    if then is not None:
        live_fixes.wait_then(page, lambda: running_keys(window, host) - before, then, seconds=START_SECONDS)
    return True
