"""Reconnect on the tab (user 2026-12-25): a terminal tab whose SSH connection dropped - an attach of a session on another
host that ended while the session runs on - carries a small reconnect icon (a turning arrow) in the tab bar, right of its
name. One click reconnects that tab (the tab's own Attach again: the same attach in its place, no second path); the icon
goes once the tab is connected again and with the tab. It has an accessible name and a tooltip, no text; the tab's right
click has the same command as Reconnect while the tab is disconnected (every button's command also on right click)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6 import QtCore, QtGui  # noqa: E402
from conftest import open_tab  # noqa: E402
from sandbox_ai_app import button_icons, i18n, theme  # noqa: E402
from test_attach_again import broken_attach, page  # noqa: E402,F401
from test_terminal_reopen import attached, running, sai, stub_web, terminal  # noqa: E402,F401


def reconnects(page):
    """Every reconnect button on the page's tab bar (deleted ones gone first)."""
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    return page.tabs.tabBar().findChildren(QtWidgets.QToolButton, "tabReconnect")


def actions(page, index):
    return {text: (enabled, why, act) for text, enabled, why, act in filter(None, page.tab_actions(index))}


def dropped(page, tmp_path, wait):
    view = open_tab(page, broken_attach(tmp_path), "web")
    assert wait(lambda: not view.running, 10)
    return view


def test_a_dropped_attach_shows_the_reconnect_icon_on_its_tab(page, tmp_path, wait):
    view = dropped(page, tmp_path, wait)
    button = page.reconnect_button(view)
    assert button is not None and reconnects(page) == [button]
    bar = page.tabs.tabBar()
    holder = bar.tabButton(page.index_of(view), QtWidgets.QTabBar.ButtonPosition.RightSide)
    assert holder is not None and holder.isAncestorOf(button), "in the tab, beside its [x]"
    assert button.isVisibleTo(bar) and not button.icon().isNull()
    assert button.accessibleName() == "Reconnect" and "Reconnect" in button.toolTip()
    assert not button.text(), "an icon only, no text"


def test_no_icon_while_attached(page, sai, wait):
    view = open_tab(page, sai.command("attach", "web"), "web")
    assert view.running and page.reconnect_button(view) is None and not reconnects(page)


def test_a_click_reconnects_the_tab_and_the_icon_goes(page, tmp_path, wait):
    view = dropped(page, tmp_path, wait)
    page.reconnect_button(view).click()
    assert page.tabs.count() == 1 and page.tabs.widget(0) is not view, "the same attach, in the tab's place"
    new = page.tabs.widget(0)
    assert new.argv == view.argv
    assert wait(lambda: not new.running, 10)  # (the stub's connection drops again: its icon comes back)
    assert reconnects(page) == [page.reconnect_button(new)]


def test_the_icon_goes_when_connected_again(page, tmp_path, wait):
    view = dropped(page, tmp_path, wait)
    assert page.reconnect_button(view) is not None
    tool = tmp_path / "bin" / "sandbox-ai"
    tool.write_text("#!/bin/sh\nsleep 30\n")  # (connected: the attach runs on)
    page.reconnect_button(view).click()
    new = page.tabs.widget(0)
    assert new is not view and new.running
    assert page.reconnect_button(new) is None and not reconnects(page), "connected: no icon"


def test_the_icon_goes_with_its_tab(page, tmp_path, wait):
    view = dropped(page, tmp_path, wait)
    assert page.reconnect_button(view) is not None
    page.close_tab(page.index_of(view), ask=False)
    assert page.tabs.count() == 0 and not reconnects(page)


def test_the_icon_goes_when_its_session_stops(page, tmp_path, wait):
    view = dropped(page, tmp_path, wait)
    page.sessions.instances["session:web"].state = "stopped"
    page.sync_tabs()  # (the page looks at every tick)
    assert page.reconnect_button(view) is None and not reconnects(page)
    entry = actions(page, page.index_of(view))["Reconnect"]
    assert entry[0] is False and "does not run" in entry[1], "said why, in the menu"


def test_the_right_click_has_reconnect_while_disconnected(page, tmp_path, wait):
    view = dropped(page, tmp_path, wait)
    shown = actions(page, page.index_of(view))
    assert "Reconnect" in shown and shown["Reconnect"][0] is True
    assert "Attach again" not in shown, "one command, one name: the icon's"
    texts = [text for text, *_ in filter(None, page.tab_actions(page.index_of(view)))]
    assert texts.index("Reconnect") < texts.index("Restart")
    shown["Reconnect"][2]()
    assert page.tabs.widget(0) is not view and page.tabs.widget(0).argv == view.argv


def test_no_reconnect_entry_while_attached(page, sai):
    open_tab(page, sai.command("attach", "web"), "web")
    assert "Reconnect" not in actions(page, 0)


def test_its_last_line_points_at_the_icon_and_the_menu(page, tmp_path, wait):
    view = dropped(page, tmp_path, wait)
    line = page.attach_ended_line(view, 255)
    assert "web runs on" in line and "Reconnect" in line and "↻" in line


def test_the_icon_is_drawn_on_the_tab_in_light_and_dark(page, tmp_path, wait, qapp):
    """Drawn as the tab shows it (the button's own paint, the theme's style sheet applied): the arrow in the theme's
    text colour - the app's default QToolButton padding left no room for it in a button this small."""
    view = dropped(page, tmp_path, wait)
    page.resize(700, 240)
    page.show()
    try:
        for name in ("light", "dark"):
            theme.apply(name, qapp)
            page.restyle_reconnect()
            qapp.processEvents()
            button = page.reconnect_button(view)
            text = QtGui.QColor(theme.colors()["text"])
            image = button.grab().toImage()
            inked = [(x, y) for x in range(image.width()) for y in range(image.height())
                     if abs(image.pixelColor(x, y).lightness() - text.lightness()) < 40
                     and image.pixelColor(x, y).alpha() > 200]
            assert len(inked) >= 12, (name, len(inked))
    finally:
        page.hide()
        theme.apply("system", qapp)


def test_its_drawing_is_its_own():
    assert "reconnect" in button_icons.SVGS
    assert button_icons.SVGS["reconnect"] not in {d for k, d in button_icons.SVGS.items() if k != "reconnect"}


@pytest.mark.parametrize("language", ["de", "pl", "fi"])
def test_its_texts_are_translated(language):
    for key in ("Reconnect", "[sandbox-ai: {how}; {name} runs on: ↻ on the tab or right-click it › Reconnect]"):
        shown = i18n.text_in(language, key, how="x", name="y")
        assert shown and shown != key.format(how="x", name="y"), (language, key)
    assert i18n.text_in("de", "Reconnect") == "Neu verbinden"


def test_an_orphaned_session_s_tab_stops_and_reconnects_and_a_stopped_one_s_resumes_first(page, tmp_path, wait,
                                                                                         monkeypatch):
    """Dead-end round R16: the tab of an orphaned session (its supervisor gone, its pod on: sandbox-ai attach and
    stop take it - R12) greyed Stop session ("The session does not run") and Reconnect ("Resume starts it again" -
    the tab menu has no Resume); a stopped session's Reconnect was greyed the same. Now the orphaned one's both act;
    the stopped one's Reconnect asks once, resumes it with the Sessions page's own Resume, then attaches again."""
    from sandbox_ai_app import again, ui_sessions_actions, widgets
    view = dropped(page, tmp_path, wait)
    sessions = page.sessions
    sessions.instances["session:web"].state = "orphaned"
    shown = actions(page, page.index_of(view))
    assert shown["Stop session"][0] is True, shown["Stop session"]
    assert shown["Reconnect"][0] is True, shown["Reconnect"]
    resumed = []
    sessions.session = lambda action, instance: resumed.append((action, instance.name)) or setattr(
        sessions.instances["session:web"], "state", "running")
    sessions.runs_now = lambda instance: sessions.instances["session:web"].state == "running"
    sessions.stopped_why = lambda instance, text: ui_sessions_actions.SessionActionsMixin.stopped_why(
        sessions, instance, text)
    sessions.instances["session:web"].state = "stopped"
    enabled, why, callback = actions(page, page.index_of(view))["Reconnect"]
    assert enabled is False and "does not run" in why
    fix = widgets.entry_fix(page, "Reconnect", why, callback)
    assert fix is not None, "greyed with nothing to press: " + why
    monkeypatch.setattr(widgets, "choose", lambda parent, title, text, choices, **kw: "do")
    monkeypatch.setattr(again, "after_resume", lambda name, host, then: then)
    fix()
    assert resumed == [("resume", "web")], "the Sessions page's own Resume"
    assert wait(lambda: page.tabs.count() == 1 and page.tabs.widget(0) is not view, 10), "attached again in its place"
    assert page.tabs.widget(0).argv == view.argv
