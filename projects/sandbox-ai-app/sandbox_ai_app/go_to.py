"""Open page P and start action A (for host H): the ONE helper behind every text that used to point somewhere
("on the Hosts page …", "see Settings › Storage", "sandbox-ai secrets set NAME") - dead-end audits r5 S15/S16 and r6
F15: about thirty lines told the human where to go and what to press there, with nothing to press here.

    go_to.open(widget, "hosts", "add_button")                the Hosts page, its Add… dialog opened
    go_to.open(widget, "credentials", "new_secret", host=h, tab="secrets")
    go_to.offer(label, tr("Add a host…"), "hosts", "add_button")      the same as a button beside a status line
    go_to.entry(tr("Open the Images page"), widget, "images", host=h) (words, callable) for a list of choices
    go_to.said(parent, title, text, tr("Review and trust…"), "launch", "trust_review")   a warning with that button

PAGE is the window's page key (ui_window: "hosts", "sandboxes", "credentials", "images", "mcp", "launch", …). HOST:
the host chosen there first where the page has a chooser (the Hosts page: its row selected). TAB: the page's tab (its
tab_of(key), or the tab's own attribute). ACTION: the name of a button of the page (clicked once it can be - a page
that reads first enables it a moment later) or of a method (called with ARGS), or a callable taking the page. The
window is the one WIDGET is in, else the app's main window (update_offer.window_of: a dialog, the Operator window).
Returns True when the page was opened: a text that names a place always has the place behind its button.
"""
from __future__ import annotations

from . import applog
from .files import printable

LOCAL = "local"
TRIES, STEP = 20, 250  # looks at a button that cannot act yet (its page reads first), ms between two
SETTINGS = "settings"  # not a page of the window: its Settings dialog, TAB the tab's title, HOST whose defaults


def alive(widget):
    if widget is None:
        return False
    try:
        widget.objectName()
    except RuntimeError:
        return False
    return True


def window_of(widget):
    from . import update_offer
    return update_offer.window_of(widget)


def choose_host(page, key, host):
    """HOST chosen on PAGE (page KEY): the Hosts page's row, else the page's own chooser. True when it is."""
    if host in (None, ""):
        return True
    if key == "hosts":
        select = getattr(page, "select_host", None)
        return bool(select(host)) if callable(select) and host != LOCAL else host == LOCAL
    for name in ("show_host", "choose_host"):
        chosen = getattr(page, name, None)
        if callable(chosen):
            chosen(host)
            return True
    for name in ("hosts", "host_choice", "host_filter"):
        chooser = getattr(page, name, None)
        setter = getattr(chooser, "set_host", None)
        if callable(setter):
            setter(host)
            return True
        if chooser is not None and callable(getattr(chooser, "findData", None)):
            index = chooser.findData(host)
            if index >= 0:
                chooser.setCurrentIndex(index)
                return True
    return host == LOCAL


def show_tab(page, tab):
    """PAGE's tab TAB: by its key (tab_of), else the widget PAGE names so. True when shown."""
    if not tab:
        return True
    tabs = getattr(page, "tabs", None)
    if tabs is None or not callable(getattr(tabs, "setCurrentIndex", None)):
        return False
    index = page.tab_of(tab) if callable(getattr(page, "tab_of", None)) else -1
    if index < 0:
        inner = getattr(page, tab, None)
        index = tabs.indexOf(inner) if inner is not None and callable(getattr(tabs, "indexOf", None)) else -1
    if index < 0:
        return False
    tabs.setCurrentIndex(index)
    return True


def start(page, action, args=(), tries=TRIES):
    """ACTION of PAGE started: a button of that name clicked (once it is enabled and offers no other fix: a page
    that reads first enables it a moment later), a method called with ARGS, a callable given the page."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QAbstractButton
    if action is None or not alive(page):
        return
    target = getattr(page, action, None) if isinstance(action, str) else action
    if isinstance(target, QAbstractButton):
        if target.isEnabled():
            target.click()  # (a button that offers a fix instead runs that fix: the same one way on)
        elif tries > 0:
            QTimer.singleShot(STEP, lambda: start(page, action, args, tries - 1))
        else:
            applog.log("INFO", "go_to", f"{printable(str(action))}: the page's button cannot act now (shown, not "
                                        "pressed)")
        return
    if callable(target):
        target(*args) if isinstance(action, str) else target(page, *args)
        return
    applog.log("WARNING", "go_to", f"the page has no action {printable(str(action))}")


def open(widget, page, action=None, host=None, tab=None, args=()):  # noqa: A001 - go_to.open reads as it is meant
    """Page PAGE of WIDGET's window shown - HOST chosen there, its tab TAB - and ACTION started (see the module).
    True when the page is shown."""
    from PySide6.QtCore import QTimer
    window = window_of(widget)
    if window is None:
        applog.log("WARNING", "go_to", f"no window to show the page {printable(str(page))} in")
        return False
    if page == SETTINGS:
        shown = getattr(window, "open_settings", None)
        if not callable(shown):
            return False
        shown(tab=tab, host=host if host not in (None, "", LOCAL) else None)  # (TAB: the tab's title)
        return True
    show = getattr(window, "show_page", None)
    if not callable(show):
        return False
    try:
        show(page)
        found = getattr(window, page, None)
    except (KeyError, AttributeError) as exc:
        applog.log("WARNING", "go_to", f"no page {printable(str(page))}: {applog.error_text(exc)}")
        return False
    if found is None:
        return True
    applog.log("INFO", "go_to", f"page {printable(str(page))}"
               + (f", host {printable(str(host))}" if host else "") + (f", tab {printable(str(tab))}" if tab else "")
               + (f", action {printable(str(action))}" if isinstance(action, str) else ""))
    choose_host(found, page, host)
    show_tab(found, tab)
    if action is not None:
        # (after the page's own show: its lists are asked for by then, its buttons follow them)
        QTimer.singleShot(0, lambda: start(found, action, args))
    return True


def entry(words, widget, page, action=None, host=None, tab=None, args=()):
    """(WORDS, what does it) for a list of things to press (a panel's buttons, a menu): open(...) behind WORDS."""
    return str(words), lambda: open(widget, page, action, host, tab, args)


def offer(label, words, page, action=None, host=None, tab=None, args=()):
    """A button WORDS beside LABEL (a status line of the app's own: widgets.NoticeLabel) that opens the place its
    words name, with the action started. The button, or None (a plain label, or one not placed yet)."""
    make = getattr(label, "offer", None)
    if not callable(make):
        return None
    return make(str(words), lambda: open(label, page, action, host, tab, args))


def button(words, widget, page, action=None, host=None, tab=None, args=(), tip=None):
    """A push button WORDS of its own (for a form row or a dialog) that opens the place, the action started."""
    from PySide6.QtWidgets import QPushButton
    made = QPushButton(str(words))
    made.setObjectName("go_to_button")
    if tip:
        from .widgets import safe_tooltip
        made.setToolTip(safe_tooltip(tip))
    made.clicked.connect(lambda *_: open(widget if alive(widget) else made, page, action, host, tab, args))
    return made


def said(parent, title, text, words, page, action=None, host=None, tab=None, args=(), warning=True):
    """TEXT said with one button WORDS beside Cancel that opens the place it is about (a refusal whose way on is on
    another page): asked once; True when the page was opened."""
    from . import widgets
    if widgets.choose(parent if alive(parent) else None, title, text, [("go", str(words))]) != "go":
        return False
    return open(parent, page, action, host, tab, args)
