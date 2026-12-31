"""Performance and RAM rounds of 0.2.91, the app's pages over long runs (brief perf-ram-091, area app-pages): what a
page reads and leaves behind while it runs for hours, counted - never a time."""
import base64
import collections
import gc

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6 import QtCore  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QApplication, QTabBar, QTabWidget, QWidget  # noqa: E402

from conftest import open_tab  # noqa: E402
from sandbox_ai_app import widgets  # noqa: E402
from test_terminal_reopen import sai, stub_web, terminal  # noqa: E402,F401
from test_terminal_tab_session import page  # noqa: E402,F401
from test_ui import env, window  # noqa: E402,F401 - the isolated home and window of the UI tests


def settled():
    """Deferred deletes done and Python's collector run: what is left is kept."""
    QApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    gc.collect()
    QApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def wrappers(kind):
    """Python wrappers of KIND alive now (PySide keeps one per Qt object a call handed to Python)."""
    gc.collect()
    return sum(1 for obj in gc.get_objects() if type(obj) is kind)


# -- RAM: Qt's own close button of every tab a closable row ever had (measured: +1 widget per terminal tab, for good) --


def test_a_closable_tab_row_keeps_nothing_of_the_tabs_it_closed(qapp):
    """InsetCloseTabBar puts its own [x] in each tab; Qt's setTabButton only hides the close button Qt made for the tab:
    each tab ever opened left it, hidden, a child of the row until the row went (the Terminals page's row lives as long
    as the app: 10 terminal tabs opened and closed, 10 widgets more). Now it goes, its Python wrapper too."""
    tabs = QTabWidget()
    widgets.inset_close_tabs(tabs)
    tabs.setTabsClosable(True)
    bar = tabs.tabBar()
    for i in range(3):
        tabs.addTab(QWidget(), f"warm {i}")
    for _ in range(3):
        tabs.removeTab(0)
    settled()
    buttons, wrapped, every = (len(bar.findChildren(QAbstractButton)), wrappers(QAbstractButton),
                               len(QApplication.allWidgets()))
    for i in range(50):
        index = tabs.addTab(QWidget(), f"tab {i}")
        holder = bar.tabButton(index, QTabBar.ButtonPosition.RightSide)
        assert getattr(holder, "close_button", None) is not None  # (ours, inside the tab)
        assert bar.tabButton(index, QTabBar.ButtonPosition.LeftSide) is None
        tabs.widget(index).deleteLater()
        tabs.removeTab(index)
    settled()
    assert len(bar.findChildren(QAbstractButton)) <= buttons, "a closed tab left a button in the row"
    assert len(QApplication.allWidgets()) <= every + 2, "closed tabs left widgets"
    assert wrappers(QAbstractButton) <= wrapped + 2, "closed tabs left PySide wrappers of their buttons"
    tabs.deleteLater()
    settled()


def test_the_close_button_of_a_tab_still_closes_it(qapp):
    """The [x] that stays is the row's own: its click asks to close its tab (tabCloseRequested), as before."""
    tabs = QTabWidget()
    widgets.inset_close_tabs(tabs)
    tabs.setTabsClosable(True)
    asked = []
    tabs.tabCloseRequested.connect(asked.append)
    for i in range(3):
        tabs.addTab(QWidget(), f"tab {i}")
    tabs.tabBar().tabButton(1, QTabBar.ButtonPosition.RightSide).close_button.click()
    assert asked == [1]
    tabs.deleteLater()
    settled()


@pytest.mark.parametrize("side", [QTabBar.ButtonPosition.RightSide, QTabBar.ButtonPosition.LeftSide])
def test_set_tab_button_lets_the_widget_before_go(qapp, side):
    """widgets.set_tab_button: the widget set before (Qt's [x] or a holder of ours) goes; the same one set again stays;
    None takes it away."""
    bar = QTabBar()
    bar.setTabsClosable(True)
    bar.addTab("a")
    first, second = QWidget(), QWidget()
    widgets.set_tab_button(bar, 0, side, first)
    widgets.set_tab_button(bar, 0, side, first)
    assert bar.tabButton(0, side) is first
    gone = []
    first.destroyed.connect(lambda *_: gone.append("first"))
    del first
    widgets.set_tab_button(bar, 0, side, second)
    settled()
    assert gone == ["first"] and bar.tabButton(0, side) is second
    widgets.set_tab_button(bar, 0, side, None)
    assert bar.tabButton(0, side) is None
    bar.deleteLater()
    settled()


def test_a_reconnect_icon_or_a_host_shell_strip_on_a_plain_closable_row_leaves_no_button(qapp):
    """tab_reconnect.show and HostShells.seat give a tab without the page's holder one: Qt's [x] it replaces goes."""
    from sandbox_ai_app import host_shell, tab_reconnect
    bar = QTabBar()
    bar.setTabsClosable(True)
    for i in range(20):
        bar.addTab(f"tab {i}")
    before = len(bar.findChildren(QAbstractButton, options=QtCore.Qt.FindChildOption.FindDirectChildrenOnly))
    for i in range(10):
        tab_reconnect.show(bar, i, lambda: None)
    for i in range(10, 20):
        host_shell.HostShells.seat(bar, i, QWidget())
    settled()
    after = len(bar.findChildren(QAbstractButton, options=QtCore.Qt.FindChildOption.FindDirectChildrenOnly))
    assert after <= before - 20, (before, after)  # Qt's 20 close buttons gone (ours sit in their holders)
    assert all(tab_reconnect.button_of(bar, i) is not None for i in range(10))
    bar.deleteLater()
    settled()


# -- the real Terminals page: tabs of shells opened and closed --

SHELL = """#!/bin/sh
for word in "$@"; do [ "$word" = shell ] && found=1; done
[ -n "$found" ] || exec sleep 60
printf '$ '; read line; exit 0
"""


def test_terminal_tabs_opened_and_closed_leave_no_widget(page, sai, tmp_path, wait, monkeypatch):  # noqa: F811
    """Measured: each terminal tab opened and closed (by its [x] or by itself after its shell ended) left one widget
    for good - Qt's close button of the tab (10 tabs: 18 -> 28 widgets). Now the count stays where it was."""
    from sandbox_ai_app import terminal as T
    monkeypatch.setattr(T, "AUTO_CLOSE_MS", 300)
    (tmp_path / "bin" / "sandbox-ai").write_text(SHELL)
    page.show()

    def one(by_itself):
        view = open_tab(page, sai.command("shell", "web"), "shell: web")
        assert wait(lambda: view.running, 10)
        if by_itself:
            view.bridge.write(base64.b64encode(b"exit\r").decode())
            assert wait(lambda: page.index_of(view) < 0, 15), "the ended shell's tab stayed"
        else:
            page.close_tab(page.tabs.indexOf(view), ask=False)
    one(False)
    one(True)
    settled()
    counted = collections.Counter(type(w).__name__ for w in QApplication.allWidgets())
    for i in range(6):
        one(i % 2 == 0)
    wait(lambda: False, 0.5)
    settled()
    now = collections.Counter(type(w).__name__ for w in QApplication.allWidgets())
    grown = {name: now[name] - counted[name] for name in now if now[name] > counted[name]}
    assert sum(grown.values()) <= 1, grown
    assert page.tabs.count() == 0


# -- performance: the Sessions page hidden reads no SSH sessions (measured: every look asked every host over SSH) --


def test_the_hidden_sessions_page_asks_no_host_for_its_ssh_sessions(window, monkeypatch, wait):  # noqa: F811
    """The SSH sessions box is seen on the Sessions page only. Hidden, the page still looks at this machine's starts
    every 4th tick (12 s) - and each look read the SSH sessions of this machine's runs and asked every host with running
    starts over SSH (`sandbox-ai ssh-keys sessions --json`): with one such host 5 SSH commands and 5 reads a minute, for
    nothing. Now none while hidden; the look that follows the page being shown reads them, as before."""
    asked = []
    monkeypatch.setattr(window.sai, "ssh_proxy_supported", lambda: True)
    monkeypatch.setattr(window.sai, "ssh_sessions", lambda host="local": asked.append(host) or [])
    window.show()
    page = window.sandboxes
    page.ssh_box.hosts = lambda: ["mac"]  # (a host with running starts: test_ssh_sessions_app names them)
    window.show_page("help", raise_window=False)
    assert wait(lambda: not page.isVisible() and page.reading is None and page.ssh_box.reading is None, 20)
    asked.clear()
    for _ in range(10):  # ten looks while another page is shown
        page.apply(([], []), None)
    assert wait(lambda: page.ssh_box.reading is None, 10)
    assert asked == [], asked
    window.show_page("sandboxes", raise_window=False)  # shown: its look reads them, this machine's and the host's
    assert wait(lambda: "mac" in asked and "local" in asked and page.ssh_box.reading is None, 20), asked


def test_the_listeners_of_the_explanations_setting_that_are_gone_do_not_pile_up(qapp, monkeypatch):
    """A wizard's pages (and the usage limits) follow the setting explanations with a weak listener each; one that was
    gone stayed in the list until the setting changed - every wizard opened left its pages'. Now the list holds the
    live ones (and the one added last); a change still reaches every live one."""
    monkeypatch.setattr(widgets, "_EXPLANATION_LISTENERS", [])

    class Page:
        def __init__(self):
            self.said = []

        def shown(self, on):
            self.said.append(on)
    kept = Page()
    widgets.on_explanations_changed(kept.shown)
    for _ in range(200):  # wizards opened and closed
        gone = Page()
        widgets.on_explanations_changed(gone.shown)
        del gone
    assert len(widgets._EXPLANATION_LISTENERS) <= 2
    before = widgets.explanations_shown()
    try:
        widgets.set_explanations_shown(not before)
        assert kept.said == [not before]
    finally:
        widgets.set_explanations_shown(before)


def test_a_holder_of_ours_taken_off_a_tab_goes_too(qapp):
    """A holder of the page's (its [x] inside, whose click finds its tab by the holder: a connection that holds it) taken
    off a tab (the Files page's first tab has none) is deleted - never left a hidden window of its own."""
    tabs = QTabWidget()
    widgets.inset_close_tabs(tabs)
    tabs.setTabsClosable(True)
    windows = len(QApplication.topLevelWidgets())
    for i in range(20):
        tabs.addTab(QWidget(), f"tab {i}")
        widgets.set_tab_button(tabs.tabBar(), i, QTabBar.ButtonPosition.RightSide, None)
    settled()
    assert len(QApplication.topLevelWidgets()) <= windows + 1, "a holder taken off its tab became a window of its own"
    assert not [w for w in QApplication.allWidgets() if w.objectName() == "tabCloseHolder" and w.parent() is None]
    tabs.deleteLater()
    settled()
