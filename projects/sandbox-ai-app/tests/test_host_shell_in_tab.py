"""The Session HOST Shell INSIDE the agent's tab (user 2026-12-13: "Session Host Shell tab direkt IN dem tab oeffnen mit
kleinem shell logo, man klickt rauf und bekommt die shell, ansonsten normales agent window, es koennen mehrere shells
aufgemacht werden, die verbreitern dann irgendwann das tab, aber vorerst platzsparend arbeiten"; and "bei terminals
bleibt die bar die wir aktuell haben erhalten, die ist mega gut"): the tab of a session carries a small shell logo; a
click opens the shell inside that tab (no new tab), each further shell adds one small numbered icon, a click on an icon
shows that shell, a click on the tab's title the agent again, Ctrl+Shift+S goes round; closing a shell takes its icon;
undocked into a window it docks back into its agent's tab; the old tab of its own stays a right click away. The tab
bar itself (its buttons, its height) stays as it was. Real terminal tabs (offscreen QtWebEngine, a stand-in xterm.js)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QTabBar, QToolButton  # noqa: E402
from conftest import open_tab  # noqa: E402
from sandbox_ai_app import host_shell as H  # noqa: E402
from test_host_shell import host_shell_view, page, session  # noqa: E402,F401
from test_terminal_reopen import sai, stub_web, terminal  # noqa: E402,F401


def agent_tab(page, sai, name="work", state="running"):
    """The tab of the session NAME attached in the page, known to the Sessions list (as it is while the app runs)."""
    view = open_tab(page, sai.command("attach", name), name)
    instances = getattr(page, "known", None)
    if instances is None:
        instances = page.known = {}
        page.sessions_page = lambda: type("S", (), {"instances": instances})()
    instances[f"session:{name}"] = _instance(name, state)
    view.instance_key = f"session:{name}"
    page.host_shells.refresh_tabs()
    return view


def _instance(name, state):
    from sandbox_ai_app import backend
    return backend.Instance("session", f"session:{name}", name, run="agent-1", session=name, project="/p",
                            agent="claude", state=state)


def strip_of(view):
    return view.inside_strip


def wand_entry(page, view, text):
    """The entry TEXT of the wand's menu of VIEW's tab: (text, enabled, why, callback, tip, icon)."""
    found = [entry for entry in page.host_shells.wand_entries(view) if entry and entry[0] == text]
    assert len(found) == 1, f"{text!r} is not in the wand's menu"
    return found[0]


def choose(page, view, text):
    """The wand's entry TEXT chosen (it must be enabled)."""
    entry = wand_entry(page, view, text)
    assert entry[1], entry[2]
    entry[3]()


def open_inside(page, qapp, wait, view, count=1):
    """The wand's host shell (the first shell) or the right click's entry (the others): COUNT shells are in VIEW."""
    before = len(view.inside)
    if not before:
        choose(page, view, "Shell on the host")
    else:
        _text, enabled, _why, act = page.host_shells.entry(page.instance_of(view), view)
        assert enabled
        act()
    assert wait(lambda: len(view.inside) == before + 1, 30), "no host shell inside the tab"
    if len(view.inside) < count:
        return open_inside(page, qapp, wait, view, count)
    return view.inside[-1]


def buttons_of(view):
    """The small numbered icons of the shells open in VIEW's tab (not the two buttons that open one)."""
    return [b for b in view.inside_strip.findChildren(QToolButton)
            if b.objectName() == "hostShellButton" and b.isVisibleTo(view.inside_strip)]


def test_a_session_tab_carries_the_small_shell_logo_and_nothing_else_does(page, sai, wait):
    view = agent_tab(page, sai)
    build = open_tab(page, ["sh", "-c", "sleep 60"], "build")
    page.host_shells.refresh_tabs()
    bar = page.tabs.tabBar()
    holder = bar.tabButton(page.tabs.indexOf(view), QTabBar.ButtonPosition.RightSide)
    strip = view.inside_strip
    assert strip.parentWidget() is holder, "right of the name (user 2026-12-15), in the holder of its [x]"
    assert strip.wand.isVisibleTo(strip) and strip.wand.isEnabled()
    assert not strip.wand.text() and not strip.wand.icon().isNull(), "no text on it, only the small logo"
    assert "outside it" in strip.wand.toolTip() and "Ctrl+Shift+S" in strip.wand.toolTip()
    assert bar.tabButton(page.tabs.indexOf(view), QTabBar.ButtonPosition.LeftSide) is None
    assert build.inside_strip is None and bar.tabButton(page.tabs.indexOf(build), QTabBar.ButtonPosition.LeftSide) is None
    assert getattr(bar.tabButton(page.tabs.indexOf(build), QTabBar.ButtonPosition.RightSide), "close_button", None), \
        "the other tabs have their [x] only"
    assert holder.close_button is not None, "its [x] stays"


def test_the_host_shell_entry_is_greyed_out_with_its_reason_while_the_session_does_not_run(page, sai):
    view = agent_tab(page, sai, state="paused")
    _text, enabled, why, _act, _tip, _icon = wand_entry(page, view, "Shell on the host")
    assert not enabled and "Only while the session runs" in why
    page.known["session:work"] = _instance("work", "running")
    page.host_shells.refresh_tabs()
    assert wand_entry(page, view, "Shell on the host")[1]


def test_a_click_opens_the_shell_inside_the_same_tab_and_the_agent_stays_the_default_view(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    other = open_tab(page, ["sh", "-c", "sleep 60"], "build")
    page.show()
    page.tabs.setCurrentWidget(view)
    count = page.tabs.count()
    assert view.view.isVisibleTo(view) and not view.inside_shown
    shell = open_inside(page, qapp, wait, view)
    assert page.tabs.count() == count, "no new tab"
    assert page.tabs.indexOf(shell) < 0 and shell.parentWidget() is view and view.inside == [shell]
    assert view.inside_shown is shell and shell.isVisibleTo(view) and not view.view.isVisibleTo(view)
    assert H.of(shell) is not None and shell.host_header.title.property("role") == "notice-error", \
        "the not-sandboxed warning stays on the shell's view, in the theme's error colour"
    strip = view.inside_strip
    assert strip.wand.isVisibleTo(strip) and len(buttons_of(view)) == 1, "the wand stays for the next shell"
    only = buttons_of(view)[0]
    assert only.isChecked() and not only.text() and "Host shell 1 of work - not sandboxed" in only.toolTip()
    assert page.tabs.currentWidget() is view and other.inside_strip is None
    assert H.of(shell).where.host_dir and shell.running


def test_a_second_shell_adds_a_second_numbered_icon_and_the_buttons_switch_the_view(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    first = open_inside(page, qapp, wait, view)
    second = open_inside(page, qapp, wait, view)
    assert view.inside == [first, second] and view.inside_shown is second
    one, two = buttons_of(view)
    assert (H.of(first).number, H.of(second).number) == (1, 2)
    assert "Host shell 1 of work" in one.toolTip() and "Host shell 2 of work" in two.toolTip()
    assert two.isChecked() and not one.isChecked() and second.isVisibleTo(view) and not first.isVisibleTo(view)
    one.click()
    assert view.inside_shown is first and first.isVisibleTo(view) and not second.isVisibleTo(view)
    assert one.isChecked() and not two.isChecked() and not view.view.isVisibleTo(view)
    two.click()
    assert view.inside_shown is second
    # the title of the tab shows the agent's window again
    bar = page.tabs.tabBar()
    spot = bar.tabRect(page.tabs.indexOf(view)).center()
    press = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(spot), QPointF(bar.mapToGlobal(spot)),
                        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QtWidgets.QApplication.sendEvent(bar, press)
    assert view.inside_shown is None and view.view.isVisibleTo(view)
    assert not second.isVisibleTo(view) and not first.isVisibleTo(view) and not one.isChecked() and not two.isChecked()
    assert len(view.inside) == 2, "the shells run on"


def test_the_shells_of_two_agents_are_apart_and_a_tab_keeps_its_own_view(page, qapp, wait, sai):
    first = agent_tab(page, sai, "work")
    second = agent_tab(page, sai, "play")
    page.show()
    shell = open_inside(page, qapp, wait, second)
    assert first.inside == [] and second.inside == [shell] and page.tabs.currentWidget() is second
    page.tabs.setCurrentWidget(first)
    assert first.view.isVisibleTo(first) and second.inside_shown is shell, "the other tab still shows its shell"
    page.tabs.setCurrentWidget(second)
    assert second.inside_shown is shell and shell.isVisibleTo(second)


def test_closing_a_shell_takes_its_icon_and_shows_the_agent(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    first = open_inside(page, qapp, wait, view)
    second = open_inside(page, qapp, wait, view)
    bridge = second.bridge
    page.host_shells.close(second, ask=False)
    assert wait(lambda: len(buttons_of(view)) == 1, 5) and view.inside == [first]
    assert view.inside_shown is None and view.view.isVisibleTo(view), "the agent's window is shown again"
    assert wait(lambda: not bridge.running, 20), "the shell ended"
    page.host_shells.close(first, ask=False)
    assert view.inside == [] and view.inside_strip.wand.isVisibleTo(view.inside_strip), "the wand is back"
    assert view.inside_serial == 0


def test_a_right_click_on_an_icon_offers_close_shell_and_the_others(page, qapp, wait, sai, monkeypatch):
    view = agent_tab(page, sai)
    shell = open_inside(page, qapp, wait, view)
    seen = []
    monkeypatch.setattr(H, "exec_dropped", lambda menu, position: seen.append([a.text() for a in menu.actions()]))
    button = buttons_of(view)[0]
    button.customContextMenuRequested.emit(button.rect().center())
    assert seen and seen[0][:2] == ["Show this shell", "Session HOST Shell"]
    for text in ("Open in its own window", "Open as a tab of its own", "Show the agent", "Close the shell"):
        assert text in seen[0]
    # the wand's right click is its menu
    seen.clear()
    page.host_shells.close(shell, ask=False)
    wand = view.inside_strip.wand
    wand.customContextMenuRequested.emit(wand.rect().center())
    assert seen[0][:2] == ["Shell in the sandbox", "Shell on the host"]


def test_the_menus_open_it_inside_and_as_a_tab_of_its_own(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    names = [entry[0] for entry in page.tab_actions(page.tabs.indexOf(view)) if isinstance(entry, tuple)]
    assert names.index("Open shell") + 1 == names.index("Session HOST Shell")
    assert "Session HOST Shell in a tab of its own" not in names, "the tab's menu stays as it was"
    menu = {text: enabled for text, enabled, callback in view.menu_actions({}) if callback is not None}
    assert menu["Session HOST Shell"] and menu["Session HOST Shell in a tab of its own"]
    # "Session HOST Shell" of the right click is the in-tab one
    _text, enabled, _why, act = page.host_shell_entry(page.instance_of(view), view)
    act()
    assert wait(lambda: view.inside, 30) and page.tabs.count() == 1, "inside the tab, no new one"
    count = page.tabs.count()
    _text, enabled, _why, act = page.host_shell_entry(page.instance_of(view), view, own=True)
    act()
    assert wait(lambda: page.tabs.count() == count + 1, 30), "the old way: a tab of its own"
    assert H.of(page.tabs.widget(page.tabs.count() - 1)) is not None and len(view.inside) == 1


def test_a_shell_in_a_tab_goes_to_its_own_window_and_back_into_its_agents_tab(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    first = open_inside(page, qapp, wait, view)
    second = open_inside(page, qapp, wait, view)
    frame = page.host_shells.to_window(second)
    assert frame is not None and second.window() is frame and view.inside == [first] and len(buttons_of(view)) == 1
    assert view.inside_shown is None and view.view.isVisibleTo(view)
    assert second.host_header.button.text() == "Back into the tabs" and second.running
    assert H.of(second).number == 2
    page.host_shells.to_tabs(second)
    assert view.inside == [first, second] and second.parentWidget() is view and not page.host_shells.frames
    assert page.tabs.count() == 1 and view.inside_shown is second and len(buttons_of(view)) == 2
    assert second.host_header.button.text() == "Open in its own window"
    assert [H.of(v).number for v in view.inside] == [1, 2]
    # the header's button does the same
    second.host_header.button.click()
    assert page.host_shells.frame_of(second) is not None
    second.host_header.button.click()
    assert second in view.inside and view.inside_shown is second


def test_a_shell_in_a_window_whose_tab_is_gone_comes_back_as_a_tab_of_its_own(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    shell = open_inside(page, qapp, wait, view)
    page.host_shells.to_window(shell)
    page.close_tab(page.tabs.indexOf(view), ask=False)
    assert page.host_shells.frame_of(shell) is not None and shell.running, "the window's shell runs on"
    page.host_shells.to_tabs(shell)
    assert page.tabs.indexOf(shell) >= 0 and H.of(page.tabs.widget(page.tabs.indexOf(shell))) is shell.host_shell


def test_open_as_a_tab_of_its_own_moves_it_out_of_the_agents_tab(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    shell = open_inside(page, qapp, wait, view)
    page.host_shells.own_tab(shell)
    assert view.inside == [] and page.tabs.indexOf(shell) >= 0 and shell.running
    assert view.view.isVisibleTo(view) and view.inside_strip.wand.isVisibleTo(view.inside_strip)
    assert "outside the sandbox" in page.tabs.tabToolTip(page.tabs.indexOf(shell))


def test_ctrl_shift_s_goes_round_the_agent_and_its_shells(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    assert page.shell_key.key().toString() == "Ctrl+Shift+S" == H.SWITCH_KEY
    page.cycle_shell()
    assert view.inside_shown is None, "a tab without a shell stays as it is"
    first = open_inside(page, qapp, wait, view)
    second = open_inside(page, qapp, wait, view)
    assert view.inside_shown is second
    page.cycle_shell()
    assert view.inside_shown is None and view.view.isVisibleTo(view)
    page.cycle_shell()
    assert view.inside_shown is first
    page.cycle_shell()
    assert view.inside_shown is second
    page.cycle_shell()
    assert view.inside_shown is None


def test_the_focus_goes_to_the_shown_shells_terminal(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    shell = open_inside(page, qapp, wait, view)
    seen = []
    shell.view.setFocus = lambda *args: seen.append("shell")
    view.view.setFocus = lambda *args: seen.append("agent")
    page.focus_current(later=False)
    assert seen == ["shell"]
    seen.clear()
    page.host_shells.show_inside(view, None)
    assert seen and seen[0] == "agent"


def test_the_tab_grows_only_by_the_icons_and_its_bar_stays_as_it_was(page, qapp, wait, sai):
    """"bei terminals bleibt die bar die wir aktuell haben erhalten": its buttons and its height are the same with and
    without the icons; the tab is wider by the icons' width and nothing else."""
    view = agent_tab(page, sai)
    other = open_tab(page, ["sh", "-c", "sleep 60"], "build")
    page.resize(1100, 600)
    page.show()
    qapp.processEvents()
    bar = page.tabs.tabBar()
    height = bar.height()
    index, build_index = page.tabs.indexOf(view), page.tabs.indexOf(other)
    build_width = bar.tabRect(build_index).width()
    with_logo = bar.tabRect(index).width()
    closes = [bar.tabButton(i, QTabBar.ButtonPosition.RightSide).close_button.size() for i in range(bar.count())]
    # without the logo (a session the list does not know): the tab as it was
    page.known.clear()
    page.host_shells.refresh_tabs()
    qapp.processEvents()
    plain = bar.tabRect(index).width()
    assert view.inside_strip is None and with_logo - plain <= 2 * H.BUTTON_WIDTH + 8 and with_logo > plain
    assert bar.height() == height and bar.tabRect(page.tabs.indexOf(other)).width() == build_width
    page.known["session:work"] = _instance("work", "running")
    page.host_shells.refresh_tabs()
    qapp.processEvents()
    widths = [bar.tabRect(page.tabs.indexOf(view)).width()]
    for _ in range(3):
        open_inside(page, qapp, wait, view)
        qapp.processEvents()
        widths.append(bar.tabRect(page.tabs.indexOf(view)).width())
    step = H.BUTTON_WIDTH + 1
    assert widths[0] == with_logo
    assert all(later - earlier in range(step - 1, step + 3) for earlier, later in zip(widths, widths[1:])), \
        "the two buttons stay, each shell adds one icon's width"
    assert bar.height() == height, "the bar's height does not change with the icons"
    assert [bar.tabButton(i, QTabBar.ButtonPosition.RightSide).close_button.size() for i in range(bar.count())] == closes
    assert bar.tabRect(page.tabs.indexOf(other)).width() == build_width, "the other tabs stay as they were"
    assert bar.tabRect(index).height() == bar.tabRect(build_index).height()


def luminance(color):
    def channel(value):
        value /= 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    return 0.2126 * channel(color.red()) + 0.7152 * channel(color.green()) + 0.0722 * channel(color.blue())


def contrast(one, other):
    high, low = sorted((luminance(one), luminance(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_the_icons_are_drawn_in_every_theme_in_a_colour_that_shows_on_the_tab(page, qapp, wait, sai):
    """Every theme, win311 and win2000 dark ones too: the icons are not blank, follow the theme at once (the page's
    palette change), and their colour differs from the tab's ground (the bar's own, hovered or selected: the window's
    and the base colour)."""
    from PySide6.QtGui import QColor
    from sandbox_ai_app import theme
    before = theme.current()
    view = agent_tab(page, sai)
    open_inside(page, qapp, wait, view)
    open_inside(page, qapp, wait, view)
    names = [name for name in theme.THEMES if name != "system"]
    assert {"win311", "win2000"} <= set(names)
    try:
        for name in names:
            theme.apply(name)
            qapp.processEvents()
            colors = theme.colors()
            for button in buttons_of(view):
                icon = button.icon()
                image = icon.pixmap(H.BUTTON_ICON, mode=icon.Mode.Normal,
                                    state=icon.State.On if button.isChecked() else icon.State.Off).toImage()
                alphas = {image.pixelColor(x, y).alpha() for x in range(image.width()) for y in range(image.height())}
                assert max(alphas) > 100, f"the icon is blank in {name}"
            bad = QColor(theme.color("bad"))
            for ground in ("window", "base", "button", "nav"):
                assert contrast(bad, QColor(colors[ground])) >= 2.0, f"the shell colour hardly shows on {ground} in {name}"
            assert contrast(QColor(colors["text"]), QColor(colors["window"])) >= 4.0, name
            assert view.inside_strip.wand is not None
    finally:
        theme.apply(before)


def test_closing_the_agents_tab_ends_its_shells_and_a_running_one_is_asked_about(page, qapp, wait, sai, monkeypatch):
    from sandbox_ai_app import terminal
    view = agent_tab(page, sai)
    shell = open_inside(page, qapp, wait, view)
    bridge = shell.bridge
    assert page.host_shells.running_inside(view) == [H.of(shell).title()] and H.of(shell).title() in page.ending()
    page.known["session:work"] = _instance("work", "stopped")  # (its session ended: only the shell is left to ask about)
    asked = []
    monkeypatch.setattr(terminal, "ask_first", lambda *a, **k: asked.append(a[2:4]) or False)
    page.close_tab(page.tabs.indexOf(view))
    assert page.tabs.indexOf(view) >= 0 and bridge.running
    assert asked == [("Close terminal", "A shell in this tab still runs. End it?")]
    monkeypatch.setattr(terminal, "ask_first", lambda *a, **k: True)
    page.close_tab(page.tabs.indexOf(view))
    assert page.tabs.indexOf(view) < 0 and wait(lambda: not bridge.running, 20), "the shell ended with its tab"


def test_the_shells_follow_their_agent_when_it_is_attached_again(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    first = open_inside(page, qapp, wait, view)
    second = open_inside(page, qapp, wait, view)
    page.host_shells.show_inside(view, first)
    new = page.replace_view(view, view.argv)
    assert new is not None and new is not view and page.tabs.count() == 1
    assert new.inside == [first, second] and new.inside_shown is first and first.parentWidget() is new
    assert first.running and second.running and not new.view.isVisibleTo(new)
    page.known["session:work"] = _instance("work", "running")
    page.host_shells.refresh_tabs()
    assert len(buttons_of(new)) == 2


def test_a_shell_that_ended_well_closes_its_icon_and_one_that_failed_stays(page, qapp, wait, sai, monkeypatch):
    monkeypatch.setattr(H, "CLOSE_MS", 50)
    view = agent_tab(page, sai)
    shell = open_inside(page, qapp, wait, view)
    page.host_shells.ended(shell, 1)
    assert wait(lambda: False, 0.3) is False and view.inside == [shell]
    page.host_shells.ended(shell, 0)
    assert wait(lambda: not view.inside, 10) and view.view.isVisibleTo(view)
    assert view.inside_strip.wand.isVisibleTo(view.inside_strip)


def test_at_most_nine_shells_in_one_tab(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    view.inside = [type("Shell", (), {})() for _ in range(H.INSIDE_MAX)]  # (stand-ins: only the count matters)
    said = []
    page.status_line = said.append
    page.host_shells.open(_instance("work", "running"), None, view)
    assert said and "Nine shells are open in this tab" in said[0] and not page.host_shells.finding
    view.inside = []


def test_the_agents_of_the_tab_stay_as_they_were_for_the_session_commands(page, qapp, wait, sai):
    """The tab's menu keeps its session commands; a host shell's own tab menu has only the shell's (as before)."""
    view = agent_tab(page, sai)
    shell = open_inside(page, qapp, wait, view)
    names = [entry[0] for entry in page.tab_actions(page.tabs.indexOf(view)) if isinstance(entry, tuple)]
    assert "Restart" in names and "Stop session" in names and "Close tab" in names
    assert [e[0] for e in page.host_shells.actions(shell) if e and not e[0].startswith("Split")] == [
        "Open in its own window", "Open as a tab of its own", "Show the agent", "Close the shell"]
    inside = [text for text, _e, callback in shell.menu_actions({}) if callback is not None]
    assert "Close the shell" in inside and "Open as a tab of its own" in inside


def test_the_session_ending_while_a_shell_is_open_keeps_the_tab_until_the_last_shell_goes(page, qapp, wait, sai,
                                                                                         monkeypatch):
    view = agent_tab(page, sai)
    shell = open_inside(page, qapp, wait, view)
    page.close_ended(view)
    assert page.tabs.indexOf(view) >= 0, "the tab of an ended session does not take the user's shell with it"
    page.host_shells.close(shell, ask=False)
    assert view.inside == []
