"""The two shell buttons on an agent's tab (user 2026-12-15: "ach jetzt sehe ich wofuer das >_ logo war ... dann aber so,
dass das rechts neben dem namen erscheint und einmal shell in der sandbox und daneben shell auf dem host"): right of the
tab's name, before its [x], a ">_" in the theme's text colour that opens `sandbox-ai shell` for the start inside the
tab, and beside it a red ">_" that opens a shell on the host (outside the sandbox) inside the tab. Each says in its
tooltip what it opens and where, is greyed out with its reason, and is touched only when its state changes. Real
terminal tabs (offscreen QtWebEngine, a stand-in xterm.js); the host shell's own tests: test_host_shell_in_tab.py."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QProxyStyle, QStyle, QTabBar, QToolButton  # noqa: E402
from sandbox_ai_app import host_shell as H, tab_icons, theme  # noqa: E402
from test_host_shell import host_shell_view, page, session  # noqa: E402,F401
from test_host_shell_in_tab import _instance, agent_tab, buttons_of, strip_of  # noqa: E402
from test_terminal_reopen import sai, stub_web, terminal  # noqa: E402,F401


def inside_sandbox(page, wait, view):
    """The sandbox button clicked: the shell that came into VIEW."""
    before = len(view.inside)
    strip_of(view).sandbox_opener.click()
    assert wait(lambda: len(view.inside) == before + 1, 30), "no shell inside the tab"
    return view.inside[-1]


def inside_host(page, wait, view):
    before = len(view.inside)
    strip_of(view).opener.click()
    assert wait(lambda: len(view.inside) == before + 1, 30), "no host shell inside the tab"
    return view.inside[-1]


def dominant(button):
    """The colour of the strongest pixel of BUTTON's icon (the drawing is one colour)."""
    image = button.icon().pixmap(H.BUTTON_ICON).toImage()
    best = max(((image.pixelColor(x, y) for x in range(image.width()) for y in range(image.height()))),
               key=lambda color: color.alpha())
    return QColor(best.red(), best.green(), best.blue())


def near(one, other, spread=40):
    return all(abs(a - b) <= spread for a, b in ((one.red(), other.red()), (one.green(), other.green()),
                                                 (one.blue(), other.blue())))


def test_both_buttons_sit_right_of_the_name_before_the_close_button(page, qapp, sai):
    view = agent_tab(page, sai)
    page.resize(1100, 600)
    page.show()
    qapp.processEvents()
    bar, index = page.tabs.tabBar(), page.tabs.indexOf(view)
    strip = strip_of(view)
    assert bar.tabButton(index, QTabBar.ButtonPosition.LeftSide) is None, "nothing left of the name any more"
    holder = bar.tabButton(index, QTabBar.ButtonPosition.RightSide)
    assert holder is not None and holder.close_button is not None, "the [x] stays"
    assert strip.parentWidget() is holder
    one, two, close = strip.sandbox_opener, strip.opener, holder.close_button
    spots = [widget.mapTo(bar, widget.rect().topLeft()).x() for widget in (one, two, close)]
    assert spots == sorted(spots) and len(set(spots)) == 3, "sandbox shell, host shell, then the [x]"
    name = bar.fontMetrics().horizontalAdvance(bar.tabText(index))
    assert spots[0] >= bar.tabRect(index).left() + name, "right of the name's text"
    assert spots[2] + close.width() <= bar.tabRect(index).right() + 1, "the [x] inside the tab"
    assert not bar.tabIcon(index).isNull(), "the tab's own icon stays at the left"
    assert one.isVisibleTo(strip) and two.isVisibleTo(strip)
    seen = []
    bar.tabCloseRequested.connect(seen.append)
    close.click()
    assert seen == [index], "the [x] still closes its tab"


def test_on_a_style_that_puts_the_close_button_left_nothing_is_left_of_the_name_either(page, qapp, sai):
    """macOS' tab bars put Qt's own close button at the LeftSide (SH_TabBar_CloseButtonPosition): the page's own [x]
    sits right and the strip with it, and no second [x] stays at the left."""
    class Mac(QProxyStyle):
        def styleHint(self, hint, option=None, widget=None, data=None):  # noqa: N802 - Qt's name
            if hint == QStyle.StyleHint.SH_TabBar_CloseButtonPosition:
                return int(QTabBar.ButtonPosition.LeftSide.value)
            return super().styleHint(hint, option, widget, data)
    style = Mac()
    page.tabs.tabBar().setStyle(style)
    view = agent_tab(page, sai)
    other = agent_tab(page, sai, "play")
    bar = page.tabs.tabBar()
    for tab in (view, other):
        index = page.tabs.indexOf(tab)
        assert bar.tabButton(index, QTabBar.ButtonPosition.LeftSide) is None
        holder = bar.tabButton(index, QTabBar.ButtonPosition.RightSide)
        assert tab.inside_strip.parentWidget() is holder and holder.close_button is not None
    page.show()
    qapp.processEvents()
    assert view.inside_strip.sandbox_opener.isVisibleTo(view.inside_strip)


def test_the_sandbox_button_is_in_the_text_colour_and_the_host_button_red(page, qapp, sai):
    view = agent_tab(page, sai)
    strip = strip_of(view)
    assert near(dominant(strip.sandbox_opener), QColor(theme.colors()["text"]))
    assert near(dominant(strip.opener), QColor(theme.color("bad")))
    assert not near(dominant(strip.sandbox_opener), QColor(theme.color("bad")))
    assert not strip.sandbox_opener.text() and not strip.opener.text(), "only the small logos"


def test_each_button_says_what_it_opens_and_where(page, qapp, sai):
    view = agent_tab(page, sai)
    strip = strip_of(view)
    sandbox, host = strip.sandbox_opener.toolTip(), strip.opener.toolTip()
    assert "shell in the sandbox of work" in sandbox and "under the agent's rules" in sandbox
    assert "Ctrl+Shift+S" in sandbox
    assert "shell on the host of work" in host and "outside the sandbox" in host and "all your rights" in host
    assert strip.sandbox_opener.accessibleName() == "Shell in the sandbox"
    assert strip.opener.accessibleName() == "Shell on the host"


def test_a_click_on_the_sandbox_button_opens_sandbox_ai_shell_inside_the_tab(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    count = page.tabs.count()
    shell = inside_sandbox(page, wait, view)
    assert page.tabs.count() == count, "no new tab"
    assert shell.parentWidget() is view and view.inside == [shell] and view.inside_shown is shell
    assert shell.argv == sai.command("shell", "work"), "what the Sessions page's Shell opens"
    assert H.of(shell).sandboxed and shell.running
    assert wait(lambda: "shell work" in sai.log.read_text() if sai.log.exists() else False, 20)
    assert shell.host_header.title.property("role") != "notice-error", "it is under the agent's rules: no warning"
    assert len(buttons_of(view)) == 1 and strip_of(view).sandbox_opener.isVisibleTo(strip_of(view)), \
        "both openers stay, the shell's icon after them"
    icon = buttons_of(view)[-1]
    assert icon.isChecked() and "Shell in the sandbox 1 of work" in icon.toolTip()
    assert near(dominant(icon), QColor(theme.colors()["text"])) or near(dominant(icon), QColor(theme.colors()["window"]))
    assert not near(dominant(icon), QColor(theme.color("bad")))


def test_a_click_on_the_host_button_opens_a_shell_on_the_host_inside_the_tab(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    count = page.tabs.count()
    shell = inside_host(page, wait, view)
    assert page.tabs.count() == count and shell.parentWidget() is view and view.inside == [shell]
    assert not H.of(shell).sandboxed and shell.argv == H.local_argv()
    assert shell.host_header.title.property("role") == "notice-error"
    icon = buttons_of(view)[-1]
    assert near(dominant(icon), QColor(theme.color("bad"))) or near(dominant(icon), QColor(theme.colors()["window"]))
    assert strip_of(view).opener.isVisibleTo(strip_of(view)), "the host button stays for the next shell"


def test_both_kinds_open_in_one_tab_with_their_own_numbers_and_switch_with_one_key(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    first = inside_sandbox(page, wait, view)
    second = inside_host(page, wait, view)
    assert view.inside == [first, second] and [H.of(v).number for v in view.inside] == [1, 2]
    assert view.inside_shown is second
    page.cycle_shell()
    assert view.inside_shown is None
    page.cycle_shell()
    assert view.inside_shown is first
    sandbox_icon, host_icon = buttons_of(view)[-2:]
    assert "Shell in the sandbox 1" in sandbox_icon.toolTip() and "Host shell 2" in host_icon.toolTip()
    assert "not sandboxed" in host_icon.toolTip() and "not sandboxed" not in sandbox_icon.toolTip()
    sandbox_icon.click()
    assert view.inside_shown is first
    host_icon.click()
    assert view.inside_shown is second


def test_a_sandbox_shell_can_be_a_tab_of_its_own_and_is_no_host_shell_there(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    shell = inside_sandbox(page, wait, view)
    page.host_shells.own_tab(shell)
    index = page.tabs.indexOf(shell)
    assert index >= 0 and view.inside == [] and shell.running
    assert page.tabs.tabText(index) == "shell: work"
    assert "outside the sandbox" not in page.tabs.tabToolTip(index)
    assert page.tabs.tabIcon(index).cacheKey() == tab_icons.icon("shell").cacheKey(), "the shell's icon, not the red one"
    assert page.tabs.tabBar().tabTextColor(index) != QColor(theme.color("bad"))


def test_the_right_click_on_each_button_has_its_click_and_the_tab_of_its_own(page, qapp, sai, monkeypatch):
    view = agent_tab(page, sai)
    seen = []
    monkeypatch.setattr(H, "exec_dropped", lambda menu, position: seen.append([a.text() for a in menu.actions()]))
    strip = strip_of(view)
    strip.sandbox_opener.customContextMenuRequested.emit(strip.sandbox_opener.rect().center())
    strip.opener.customContextMenuRequested.emit(strip.opener.rect().center())
    assert seen == [["Shell in the sandbox", "Shell in the sandbox in a tab of its own"],
                    ["Session HOST Shell", "Session HOST Shell in a tab of its own"]]


def test_the_sandbox_shell_is_also_offered_by_the_menu_of_an_open_shell(page, qapp, wait, sai, monkeypatch):
    view = agent_tab(page, sai)
    inside_host(page, wait, view)
    seen = []
    monkeypatch.setattr(H, "exec_dropped", lambda menu, position: seen.append([a.text() for a in menu.actions()]))
    button = buttons_of(view)[-1]
    button.customContextMenuRequested.emit(button.rect().center())
    assert "Shell in the sandbox" in seen[0] and "Session HOST Shell" in seen[0]


@pytest.mark.parametrize("state, reason", [("paused", "Only while the session runs"),
                                           ("stopped", "Only while the session runs")])
def test_both_buttons_are_greyed_out_with_their_reason_while_the_session_does_not_run(page, sai, state, reason):
    view = agent_tab(page, sai, state=state)
    strip = strip_of(view)
    for button in (strip.sandbox_opener, strip.opener):
        assert not button.isEnabled() and reason in button.toolTip()
        assert "the sandbox" in button.toolTip() or "the host" in button.toolTip(), "still says what it would open"
    page.known["session:work"] = _instance("work", "running")
    page.host_shells.refresh_tabs()
    assert strip.sandbox_opener.isEnabled() and strip.opener.isEnabled()
    assert reason not in strip.sandbox_opener.toolTip() and reason not in strip.opener.toolTip()


def test_without_sandbox_ai_to_ask_both_are_greyed_out_and_a_disabled_click_opens_nothing(page, sai):
    view = agent_tab(page, sai)
    page.sai = None
    strip = strip_of(view)
    strip.sync()
    for button in (strip.sandbox_opener, strip.opener):
        assert not button.isEnabled() and "Not a session the app knows" in button.toolTip()
    strip.sandbox_opener.click()
    strip.opener.click()
    assert view.inside == []
    page.sai = sai


def test_a_host_whose_sandbox_ai_is_too_old_for_shell_says_so_and_opens_nothing(page, qapp, sai, monkeypatch):
    view = agent_tab(page, sai)
    instance = page.instance_of(view)
    instance.host = "ct1"
    said = []
    page.status_line = said.append
    monkeypatch.setattr(sai, "module", lambda name: type("H", (), {"older_than": staticmethod(
        lambda host, version: "0.1.90")})())
    page.host_shells.open_sandbox(instance, into=view)
    assert said and "0.1.97" in said[0] and "0.1.90" in said[0] and view.inside == []


def test_unchanged_polls_touch_nothing_and_the_tab_keeps_its_width(page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.resize(1100, 600)
    page.show()
    qapp.processEvents()
    bar, index = page.tabs.tabBar(), page.tabs.indexOf(view)
    strip = strip_of(view)
    holder = bar.tabButton(index, QTabBar.ButtonPosition.RightSide)
    inside_sandbox(page, wait, view)
    inside_host(page, wait, view)
    qapp.processEvents()
    buttons = list(strip.findChildren(QToolButton))
    width, last = bar.tabRect(index).width(), strip.last
    calls = []
    for button in buttons:
        for name in ("setIcon", "setToolTip", "setEnabled", "setAccessibleName", "setChecked"):
            original = getattr(button, name)
            setattr(button, name, lambda *args, n=name, o=original: calls.append(n) or o(*args))
    for _ in range(5):
        page.host_shells.refresh_tabs()
        qapp.processEvents()
    assert calls == [], "polls that change nothing touch no button"
    assert strip_of(view) is strip and strip.last == last and list(strip.findChildren(QToolButton)) == buttons
    assert bar.tabButton(index, QTabBar.ButtonPosition.RightSide) is holder and strip.parentWidget() is holder
    assert bar.tabRect(index).width() == width


def test_the_strip_follows_the_holder_when_the_tab_is_inserted_again(page, qapp, sai):
    """A tab put in again gets a new [x] holder: the strip is seated in it on the next look."""
    view = agent_tab(page, sai)
    bar, index = page.tabs.tabBar(), page.tabs.indexOf(view)
    old = bar.tabButton(index, QTabBar.ButtonPosition.RightSide)
    from sandbox_ai_app import widgets
    holder, _close = widgets.tab_close_button(bar)
    bar.setTabButton(index, QTabBar.ButtonPosition.RightSide, holder)  # (the old holder and its strip are gone)
    page.host_shells.refresh_tabs()
    strip = strip_of(view)
    assert old is not holder and strip.parentWidget() is holder
    assert bar.tabButton(index, QTabBar.ButtonPosition.RightSide) is holder
    assert strip.sandbox_opener.isVisibleTo(strip) and strip.opener.isVisibleTo(strip)


def test_every_button_paints_its_logo_under_every_theme_s_style_sheet(page, qapp, wait, sai):
    """The theme's style sheet gives a tool button 8 px of padding on each side unless it says otherwise: a 17 px
    button without its own rule (the sandbox's logo had none) is left with no room for its icon and shows nothing."""
    before = theme.current()
    view = agent_tab(page, sai)
    inside_sandbox(page, wait, view)
    inside_host(page, wait, view)
    page.resize(900, 300)
    page.show()
    strip = strip_of(view)
    try:
        for name in [name for name in theme.THEMES if name != "system"]:
            theme.apply(name)
            qapp.processEvents()
            for button in (strip.sandbox_opener, strip.opener, *buttons_of(view)):
                image = button.grab().toImage()
                colours = {image.pixelColor(x, y).rgb() for x in range(image.width()) for y in range(image.height())}
                assert len(colours) > 3, f"{button.objectName()} paints no logo in {name}"
    finally:
        theme.apply(before)


def test_the_sandbox_shell_as_a_tab_of_its_own_is_what_the_sessions_page_opens_and_no_host_shell(page, qapp, wait, sai):
    """The right click's second entry (a tab of its own) goes the other way through the page (a tab, not inside one):
    still `sandbox-ai shell NAME`, still no host shell, no red anywhere."""
    view = agent_tab(page, sai)
    page.show()
    count = page.tabs.count()
    _text, enabled, _why, act = page.host_shells.sandbox_entry(page.instance_of(view), view, own=True)
    assert enabled
    act()
    assert wait(lambda: page.tabs.count() == count + 1, 30), "no tab of its own"
    shell = page.tabs.widget(count)
    kind = H.of(shell)
    assert kind is not None and kind.sandboxed and not view.inside
    assert shell.argv == sai.command("shell", "work")
    assert page.tabs.tabText(count) == "shell: work"
    assert shell.host_header.title.property("role") != "notice-error"
    assert page.tabs.tabBar().tabTextColor(count) != QColor(theme.color("bad"))
    assert "outside the sandbox" not in page.tabs.tabToolTip(count)
    assert page.tabs.tabIcon(count).cacheKey() == tab_icons.icon("shell").cacheKey()


def test_a_sandbox_shell_in_a_window_and_back_keeps_its_kind_and_a_host_shell_beside_it_keeps_its_warning(
        page, qapp, wait, sai):
    view = agent_tab(page, sai)
    page.show()
    sandbox = inside_sandbox(page, wait, view)
    host = inside_host(page, wait, view)
    frame = page.host_shells.to_window(sandbox)
    assert frame is not None and sandbox.host_header.title.property("role") != "notice-error"
    assert "Shell in the sandbox" in frame.windowTitle() and "outside" not in frame.windowTitle()
    assert host.host_header.title.property("role") == "notice-error", "the host shell keeps its warning"
    assert "all your rights" in host.host_header.title.toolTip()
    assert "under the agent's rules" in sandbox.host_header.title.toolTip()
    page.host_shells.to_tabs(sandbox)
    assert H.of(sandbox).sandboxed and sandbox in view.inside and not page.host_shells.frames
    assert sorted(H.of(v).sandboxed for v in view.inside) == [False, True]
    frame = page.host_shells.to_window(host)
    assert frame is not None and host.host_header.title.property("role") == "notice-error"
    page.host_shells.to_tabs(host)
    assert sorted(H.of(v).sandboxed for v in view.inside) == [False, True]


def test_the_sandbox_button_on_a_host_opens_the_hosts_own_sandbox_ai_shell_over_ssh(page, qapp, wait, sai,
                                                                                    monkeypatch):
    """A start on another host: the argv is the one the Sessions page's Shell builds (host_terminal HOST shell NAME), the
    shell is a sandbox shell of that host, titled with the host - never the host-shell argv (ssh to a login shell)."""
    view = agent_tab(page, sai)
    page.show()
    instance = page.instance_of(view)
    instance.host = "ct1"
    script = sai.command("x")[0]
    asked = []
    monkeypatch.setattr(sai, "host_terminal", lambda host, *args, env=None: asked.append((host, args)) or
                        [script, "remote", host, *args])
    monkeypatch.setattr(sai, "module", lambda name: type("H", (), {"older_than": staticmethod(
        lambda host, version: None)})())
    page.host_shells.open_sandbox(instance, into=view)
    assert wait(lambda: len(view.inside) == 1, 30)
    shell = view.inside[0]
    assert asked == [("ct1", ("shell", "work"))]
    assert shell.argv == [script, "remote", "ct1", "shell", "work"]
    assert H.of(shell).sandboxed and H.of(shell).host == "ct1"
    assert H.of(shell).tab_text() == "ct1: shell: work" and "ct1" in H.of(shell).title()
    assert shell.host_header.title.property("role") != "notice-error"


def test_a_host_that_is_too_old_opens_no_shell_of_its_own_tab_either(page, qapp, sai, monkeypatch):
    view = agent_tab(page, sai)
    instance = page.instance_of(view)
    instance.host = "ct1"
    said, opened = [], []
    page.status_line = said.append
    page.open = lambda *args, **kwargs: opened.append(args)
    monkeypatch.setattr(sai, "module", lambda name: type("H", (), {"older_than": staticmethod(
        lambda host, version: "0.1.90")})())
    page.host_shells.open_sandbox(instance, into=None)
    assert said and "0.1.97" in said[0] and opened == []


def test_closing_a_tab_whose_only_open_shell_is_a_sandbox_shell_does_not_call_it_a_host_shell(page, qapp, wait, sai,
                                                                                              monkeypatch):
    view = agent_tab(page, sai)
    inside_sandbox(page, wait, view)
    page.known["session:work"] = _instance("work", "stopped")  # (its session ended: only the shell is left to ask about)
    asked = []
    from sandbox_ai_app import terminal
    monkeypatch.setattr(terminal, "ask_first", lambda *args, **kwargs: asked.append(args[3]) or False)
    page.close_tab(page.tabs.indexOf(view))
    assert page.tabs.indexOf(view) >= 0, "asked, not closed"
    assert asked and "host" not in asked[0].lower(), asked
