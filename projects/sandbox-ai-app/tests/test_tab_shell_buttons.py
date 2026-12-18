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
from conftest import open_tab  # noqa: E402
from test_host_shell_in_tab import _instance, agent_tab, buttons_of, choose, strip_of, wand_entry  # noqa: E402
from test_terminal_reopen import sai, stub_web, terminal  # noqa: E402,F401


def inside_sandbox(page, wait, view):
    """The sandbox button clicked: the shell that came into VIEW."""
    before = len(view.inside)
    choose(page, view, "Shell in the sandbox")
    assert wait(lambda: len(view.inside) == before + 1, 30), "no shell inside the tab"
    return view.inside[-1]


def inside_host(page, wait, view):
    before = len(view.inside)
    choose(page, view, "Shell on the host")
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


def test_the_wand_sits_right_of_the_name_before_the_close_button(page, qapp, sai):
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
    one, close = strip.wand, holder.close_button
    spots = [widget.mapTo(bar, widget.rect().topLeft()).x() for widget in (one, close)]
    assert spots == sorted(spots) and len(set(spots)) == 2, "the wand, then the [x]"
    name = bar.fontMetrics().horizontalAdvance(bar.tabText(index))
    assert spots[0] >= bar.tabRect(index).left() + name, "right of the name's text"
    assert spots[1] + close.width() <= bar.tabRect(index).right() + 1, "the [x] inside the tab"
    assert not bar.tabIcon(index).isNull(), "the tab's own icon stays at the left"
    assert one.isVisibleTo(strip) and not hasattr(strip, "opener") and not hasattr(strip, "sandbox_opener")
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
    assert view.inside_strip.wand.isVisibleTo(view.inside_strip)


def entry_colour(entry):
    """The colour of the strongest pixel of a menu entry's icon."""
    image = entry[5].pixmap(16).toImage()
    best = max((image.pixelColor(x, y) for x in range(image.width()) for y in range(image.height())),
               key=lambda color: color.alpha())
    return QColor(best.red(), best.green(), best.blue())


def test_the_wand_is_in_the_text_colour_and_the_host_shell_entry_has_its_red_prompt(page, qapp, sai):
    view = agent_tab(page, sai)
    strip = strip_of(view)
    assert near(dominant(strip.wand), QColor(theme.colors()["text"]))
    assert not strip.wand.text(), "only the small drawing"
    assert near(entry_colour(wand_entry(page, view, "Shell on the host")), QColor(theme.color("bad")))
    assert near(entry_colour(wand_entry(page, view, "Shell in the sandbox")), QColor(theme.colors()["text"]))


def test_the_wand_says_what_it_offers_and_each_entry_what_it_opens_and_where(page, qapp, sai):
    view = agent_tab(page, sai)
    strip = strip_of(view)
    tip = strip.wand.toolTip()
    assert "of work" in tip and "under the agent's rules" in tip and "outside it" in tip and "all your rights" in tip
    assert "Ctrl+Shift+S" in tip and "Ctrl+Shift+T" in tip
    assert strip.wand.accessibleName() == "Shells, file managers and panes"
    assert "under the agent's rules" in wand_entry(page, view, "Shell in the sandbox")[4]
    assert "all your rights" in wand_entry(page, view, "Shell on the host")[4]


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
    assert len(buttons_of(view)) == 1 and strip_of(view).wand.isVisibleTo(strip_of(view)), \
        "the wand stays, the shell's icon after it"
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
    assert strip_of(view).wand.isVisibleTo(strip_of(view)), "the wand stays for the next shell"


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


def test_a_click_and_a_right_click_on_the_wand_open_the_same_menu(page, qapp, sai, monkeypatch):
    view = agent_tab(page, sai)
    seen = []
    monkeypatch.setattr(H, "exec_dropped", lambda menu, position: seen.append([a.text() for a in menu.actions()
                                                                                if not a.isSeparator()]))
    strip = strip_of(view)
    strip.wand.click()
    strip.wand.customContextMenuRequested.emit(strip.wand.rect().center())
    assert seen[0] == seen[1] == ["Shell in the sandbox", "Shell on the host", "File manager: /work",
                                  "File manager: ~/", "Split right", "Split right with a shell on the host",
                                  "Split down", "Split down with a shell on the host"]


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
def test_both_shell_entries_are_greyed_out_with_their_reason_while_the_session_does_not_run(page, sai, state, reason):
    view = agent_tab(page, sai, state=state)
    strip = strip_of(view)
    assert reason in strip.wand.toolTip() and "the host" in strip.wand.toolTip(), "the wand says why, and what it offers"
    for text in ("Shell in the sandbox", "Shell on the host"):
        _text, enabled, why, _act, _tip, _icon = wand_entry(page, view, text)
        assert not enabled and reason in why
    page.known["session:work"] = _instance("work", "running")
    page.host_shells.refresh_tabs()
    assert wand_entry(page, view, "Shell in the sandbox")[1] and wand_entry(page, view, "Shell on the host")[1]
    assert reason not in strip.wand.toolTip()


def test_without_sandbox_ai_to_ask_both_are_greyed_out_and_a_menu_click_opens_nothing(page, sai, monkeypatch):
    view = agent_tab(page, sai)
    page.sai = None
    strip = strip_of(view)
    strip.sync()
    assert "Not a session the app knows" in strip.wand.toolTip()
    for text in ("Shell in the sandbox", "Shell on the host"):
        entry = wand_entry(page, view, text)
        assert not entry[1] and "Not a session the app knows" in entry[2]
    from sandbox_ai_app import widgets
    menu = widgets.context_menu(page, page.host_shells.wand_entries(view))
    for action in menu.actions():
        if action.text() in ("Shell in the sandbox", "Shell on the host"):
            assert not action.isEnabled()
            action.trigger()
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
    assert strip.wand.isVisibleTo(strip)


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
            for button in (strip.wand, *buttons_of(view)):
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


# -- the wand's file managers, its keys and the tab's right click (user 2026-12-17) --

class FakeSessions:
    """The Sessions page as far as the wand needs it: the folders it has read, and the file manager's request."""
    FOLDER_WHY = {"home-packed": "Its HOME is packed to save space: Resume unpacks it."}

    def __init__(self, instances, found):
        self.instances, self.found, self.opened, self.reads = instances, found, [], []
        self.folders_known, self.folders_waiting = {}, {}
        self.folder_request = object()

    def has_folders(self, instance):
        return instance.kind == "session"

    def read_folders(self, instance):
        self.reads.append(instance.key)

        def arrive():
            self.folders_known[instance.key] = (0, self.found, None)
            for fill in self.folders_waiting.pop(instance.key, []):
                fill()
        self.arrive = arrive

    def open_folder(self, instance, path):
        self.opened.append(path)


def fake_sessions(page, found):
    sessions = FakeSessions(page.known, found)
    page.sessions_page = lambda: sessions
    return sessions


def test_the_file_manager_entries_open_the_sessions_work_folder_and_its_home(page, sai):
    view = agent_tab(page, sai)
    sessions = fake_sessions(page, [{"kind": "workspace", "path": "/p/work", "why": None},
                                    {"kind": "home", "path": "/p/home", "why": None}])
    sessions.folders_known["session:work"] = (0, sessions.found, None)
    choose(page, view, "File manager: /work")
    choose(page, view, "File manager: ~/")
    assert sessions.opened == ["/p/work", "/p/home"]


def test_a_file_manager_entry_reads_the_folders_first_when_they_are_not_known_yet(page, sai):
    view = agent_tab(page, sai)
    said = []
    page.status_line = said.append
    sessions = fake_sessions(page, [{"kind": "workspace", "path": "/p/work", "why": None}])
    choose(page, view, "File manager: /work")
    assert sessions.reads == ["session:work"] and sessions.opened == [] and said == ["Reading its folders…"]
    sessions.arrive()
    assert sessions.opened == ["/p/work"]


def test_a_home_that_is_not_there_says_so_with_the_reason_first(page, sai):
    view = agent_tab(page, sai)
    said = []
    page.status_line = said.append
    sessions = fake_sessions(page, [{"kind": "home", "path": None, "why": "home-packed"}])
    sessions.folders_known["session:work"] = (0, sessions.found, None)
    choose(page, view, "File manager: ~/")
    assert sessions.opened == [] and said == ["No file manager: Its HOME is packed to save space: Resume unpacks it."]


def test_the_file_manager_entries_are_greyed_out_where_the_app_has_no_sessions_page(page, sai):
    view = agent_tab(page, sai)
    for text in ("File manager: /work", "File manager: ~/"):
        _text, enabled, why, _act, _tip, _icon = wand_entry(page, view, text)
        assert not enabled and why == "Not available here"


def test_the_wand_key_opens_the_menu_of_the_current_tab_and_the_key_is_free(page, qapp, sai, monkeypatch):
    from PySide6.QtGui import QKeySequence
    from sandbox_ai_app import shell_menu
    view = agent_tab(page, sai)
    seen = []
    monkeypatch.setattr(H, "exec_dropped", lambda menu, position: seen.append([a.text() for a in menu.actions()
                                                                                if not a.isSeparator()]))
    assert page.wand_key.key() == QKeySequence(shell_menu.WAND_KEY)
    page.wand_key.activated.emit()
    assert seen and seen[0][0] == "Shell in the sandbox"


def test_the_tab_s_and_the_terminal_s_right_click_menus_have_the_wand_entries(page, qapp, sai):
    from sandbox_ai_app import widgets
    view = agent_tab(page, sai)
    groups = [entry for entry in page.tab_menu_entries(page.tabs.indexOf(view)) if isinstance(entry, widgets.MenuGroup)]
    mine = [group for group in groups if group.title == "Shells, file managers and panes"]
    assert len(mine) == 1
    first = ["Shell in the sandbox", "Shell on the host", "File manager: /work", "File manager: ~/"]
    assert [entry[0] for entry in mine[0].entries if entry][:4] == first
    submenus = [callback for text, _enabled, callback in view.menu_actions({}) if isinstance(callback, list)]
    assert len(submenus) == 1 and [entry[0] for entry in submenus[0] if entry][:4] == first
    menu = view.show_menu("{}", view.mapToGlobal(view.rect().center()))
    assert "Shells, file managers and panes" in [action.text() for action in menu.actions()]
    menu.close()
    build = open_tab(page, ["sh", "-c", "sleep 60"], "build")
    assert not [entry for entry in page.tab_menu_entries(page.tabs.indexOf(build))
                if isinstance(entry, widgets.MenuGroup) and entry.title == "Shells, file managers and panes"]
