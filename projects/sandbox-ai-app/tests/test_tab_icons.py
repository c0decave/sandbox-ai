"""Icons on the terminal tabs (user 2026-12-15): what the tab is (an agent: a robot face; a shell in a sandbox: ">_"; a
host shell: ">_" in red; a browser: a globe; a login helper: a key; Preparing the start: a cog; any other command: a
window) and where it runs (nothing behind it on this machine; a server or a cloud behind it on another host, host_places
decides). The icon is set only when it is another one (no flicker), in the theme's text colour (a host shell's red),
the tooltip begins with the kind, the accessible description says kind and place. Real terminal tabs (offscreen
QtWebEngine, a stand-in xterm.js)."""
import threading

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from conftest import open_tab  # noqa: E402
from sandbox_ai_app import button_icons, host_places, tab_icons, theme, widgets  # noqa: E402
from test_terminal_reopen import sai, stub_web, terminal  # noqa: E402,F401

REMOTE = ["sandbox-ai", "attach", "web"]


@pytest.fixture
def page(terminal, stub_web, sai, monkeypatch):
    monkeypatch.setattr(widgets, "SHOWN", [])
    found = terminal.TerminalsPage(stub_web, sai=sai)
    yield found
    found.close_all()
    found.deleteLater()


def fake_ssh(tmp_path, *words):
    tool = tmp_path / "sshbin" / "ssh"
    tool.parent.mkdir(exist_ok=True)
    tool.write_text("#!/bin/sh\nexec sleep 60\n")
    tool.chmod(0o755)
    return [str(tool), "-tt", "ct1", "exec " + " ".join(words or REMOTE)]  # (hosts.remote_command: exec sandbox-ai ARGS)


def hosts(sai, monkeypatch, **targets):
    """The hosts of sandbox-ai hosts: NAME=SSH TARGET."""
    monkeypatch.setattr(sai, "hosts_supported", lambda: True, raising=False)
    monkeypatch.setattr(sai, "host_entries", lambda: [{"name": "local", "kind": "local"}] + [
        {"name": name, "kind": "ssh", "ssh": ssh} for name, ssh in targets.items()], raising=False)


def remote_tab(page, tmp_path, monkeypatch, *words, host="ct1", title="ct1: web"):
    monkeypatch.setattr(page, "host_of", lambda argv: host)
    return open_tab(page, fake_ssh(tmp_path, *words), title)


def shown(page, view):
    return page.tabs.tabIcon(page.tabs.indexOf(view))


def same_icon(icon, key, kind="agent"):
    """Whether the QIcon ICON is KEY's drawing in the colour of KIND (as the tab bar draws it: pixel by pixel)."""
    made = button_icons.icon(key, tab_icons.tint(kind), tab_icons.SIZE)
    return icon.pixmap(16, 16).toImage() == made.pixmap(16, 16).toImage() and not icon.isNull()


# -- which key for which tab --

@pytest.mark.parametrize("kind, place, expected", [
    ("agent", "here", "tab-agent"), ("agent", "server", "tab-agent-server"), ("agent", "cloud", "tab-agent-cloud"),
    ("shell", "here", "tab-shell"), ("shell", "server", "tab-shell-server"), ("shell", "cloud", "tab-shell-cloud"),
    ("host_shell", "here", "tab-host-shell"), ("host_shell", "server", "tab-host-shell-server"),
    ("host_shell", "cloud", "tab-host-shell-cloud"),
    ("browser", "here", "tab-browser"), ("browser", "cloud", "tab-browser-cloud"),
    ("login", "here", "tab-login"), ("login", "server", "tab-login-server"),
    ("prepare", "here", "tab-prepare"), ("prepare", "cloud", "tab-prepare-cloud"),
    ("window", "here", "tab-window"), ("window", "server", "tab-window-server"),
])
def test_the_key_of_a_kind_at_a_place(kind, place, expected):
    assert tab_icons.key(kind, place) == expected
    assert expected in button_icons.SVGS


def test_every_kind_at_every_place_has_a_drawing_of_its_own():
    keys = [tab_icons.key(kind, place) for kind in tab_icons.KINDS for place in tab_icons.PLACES]
    assert len(keys) == len(set(keys)) == 21
    assert all(key in button_icons.SVGS and button_icons.SVGS[key].startswith("<svg") for key in keys)


@pytest.mark.parametrize("words, prepare, kind", [
    (["sandbox-ai", "claude"], False, "agent"),
    (["/home/u/.local/bin/sandbox-ai", "codex", "--session", "x"], False, "agent"),
    (["sandbox-ai", "opencode2", "--", "-p", "hi"], False, "agent"),
    (["sandbox-ai", "attach", "web"], False, "agent"),
    (["sandbox-ai", "attach", "--agent", "codex", "--", "web"], False, "agent"),
    (["sandbox-ai", "session", "attach", "web"], False, "agent"),
    (["python3", "/opt/sandbox-ai/main.py", "attach", "web"], False, "agent"),
    (["sandbox-ai", "shell", "web"], False, "shell"),
    (["sandbox-ai", "shell", "-n", "web", "--", "tmux"], False, "shell"),
    (["sandbox-ai", "login", "claude"], False, "login"),
    (["sandbox-ai", "login", "claude", "--logout"], False, "login"),
    (["sandbox-ai", "login", "--status"], False, "login"),
    (["sandbox-ai", "claude", "--dry-run"], False, "window"),
    (["sandbox-ai", "images", "build-image", "x"], False, "window"),
    (["sandbox-ai", "update"], False, "window"),
    (["sandbox-ai", "operator"], False, "window"),
    (["sh", "-c", "sleep 30"], False, "window"),
    (["sandbox-ai"], False, "window"),
    ([], False, "window"),
    (None, False, "window"),
    (["sh", "-c", "anything"], True, "prepare"),
    (["sandbox-ai", "claude"], True, "prepare"),
])
def test_the_kind_of_a_command(words, prepare, kind):
    assert tab_icons.kind_of(words, prepare=prepare) == kind


def test_a_word_that_only_looks_like_a_command_is_not_one():
    """`attach` or `shell` as an argument of another program, an agent's name in a path."""
    assert tab_icons.kind_of(["vim", "attach"]) == "window"
    assert tab_icons.kind_of(["sh", "-c", "echo sandbox-ai attach web"]) == "window"
    assert tab_icons.kind_of(["sandbox-ai", "images", "shell"]) == "window"


# -- the drawings --

LIGHT, DARK = theme.THEMES_DATA["light"], theme.THEMES_DATA["dark"]


def pixels(key, size, color, ratio=1.0):
    return button_icons.pixmap(key, size, color, ratio).toImage()


def opaque(image, box=None):
    x0, y0, x1, y1 = box or (0, 0, image.width(), image.height())
    return sum(1 for x in range(x0, x1) for y in range(y0, y1) if QColor.fromRgba(image.pixel(x, y)).alpha() > 40)


@pytest.mark.parametrize("size", [16, 24])
@pytest.mark.parametrize("data", [LIGHT, DARK], ids=["light", "dark"])
def test_every_tab_drawing_renders_in_both_sizes_and_both_themes(qapp, size, data):
    """Not empty, not full, inside its square, the host behind it in the upper right and the drawing of the tab in
    the lower left; a server and a cloud are two drawings."""
    colour = data["colors"]["text"]
    seen = {}
    for kind in tab_icons.KINDS:
        for place in tab_icons.PLACES:
            key = tab_icons.key(kind, place)
            image = pixels(key, size, colour)
            assert (image.width(), image.height()) == (size, size)
            lit = opaque(image)
            assert size * size // 14 < lit < size * size * 0.7, f"{key}: {lit} of {size * size} px"
            seen[key] = image
        plain, server, cloud = (seen[tab_icons.key(kind, place)] for place in tab_icons.PLACES)
        assert server != plain and cloud != plain and server != cloud, kind
        half = size // 2

        def corner(image):
            return image.copy(half, 0, size - half, half)
        assert corner(server) != corner(plain) and corner(cloud) != corner(plain), \
            f"{kind}: the host behind it, upper right"
        assert opaque(server, (0, half, half, size)) > size, f"{kind}: its own drawing stays in front, lower left"


def test_the_drawing_in_front_is_never_run_into_by_the_host_behind_it():
    """The room of the drawing in front is cut out of the host's: where the front drawing has no line, within its
    reach, the host's lines do not come through (the gap)."""
    colour = LIGHT["colors"]["text"]
    front = pixels("tab-agent", 48, colour)
    with_server = pixels("tab-agent-server", 48, colour)
    # the host alone, where the front drawing's own drawing is cut away of it
    alone = pixels("server", 48, colour)
    assert opaque(with_server) != opaque(front) + opaque(alone), "the two overlap: the cut took something away"
    assert opaque(with_server) > opaque(front) * 1.2, "the host is there"


def test_the_colour_is_the_themes_text_colour_a_host_shells_is_red(qapp):
    for data in (LIGHT, DARK):
        theme.apply("light" if data is LIGHT else "dark")
        text = QColor(theme.colors()["text"])
        for kind in ("agent", "shell", "browser", "login", "prepare", "window"):
            assert QColor(tab_icons.tint(kind)) == text, kind
        assert QColor(tab_icons.tint("host_shell")) == QColor(theme.color("bad"))
        assert QColor(tab_icons.tint("host_shell")).red() > QColor(tab_icons.tint("host_shell")).green()
    theme.apply("system")


def test_a_theme_changes_the_icon_but_not_its_cache_between_looks(qapp):
    theme.apply("light")
    light = tab_icons.icon("agent", "cloud")
    assert tab_icons.icon("agent", "cloud") is light, "kept: the same object while nothing changes"
    theme.apply("dark")
    dark = tab_icons.icon("agent", "cloud")
    assert dark is not light and dark.pixmap(16, 16).toImage() != light.pixmap(16, 16).toImage()
    theme.apply("system")


def test_the_two_hosts_alone_are_drawings_too():
    assert button_icons.SVGS["server"].startswith("<svg") and button_icons.SVGS["cloud"].startswith("<svg")
    assert pixels("server", 24, "#000000") != pixels("cloud", 24, "#000000")


def test_the_old_remote_globe_stays_for_the_pages_that_use_it():
    assert "remote" in button_icons.SVGS


# -- on the tabs --

def test_a_tab_of_this_machine_has_the_icon_of_its_kind_and_no_host_behind_it(page, sai):
    agent = open_tab(page, sai.command("attach", "web"), "web")
    assert same_icon(shown(page, agent), "tab-agent") and agent.tab_kind == "agent"
    shell = open_tab(page, sai.command("shell", "web"), "shell: web")
    assert same_icon(shown(page, shell), "tab-shell", "shell") and shell.tab_kind == "shell"
    login = open_tab(page, sai.command("login", "claude"), "login claude")
    assert same_icon(shown(page, login), "tab-login", "login")
    started = open_tab(page, sai.command("claude"), "claude")
    assert same_icon(shown(page, started), "tab-agent")
    build = open_tab(page, ["sh", "-c", "sleep 30"], "build")
    assert same_icon(shown(page, build), "tab-window", "window")
    prepare = open_tab(page, ["sh", "-c", "sleep 30"], "Preparing the start")
    assert same_icon(shown(page, prepare), "tab-prepare", "prepare")


def test_the_tab_preparing_the_start_is_found_by_its_title_in_every_language(page, monkeypatch):
    from sandbox_ai_app import i18n
    i18n.set_language("de")
    try:
        view = open_tab(page, ["sh", "-c", "sleep 30"], i18n.tr("Preparing the start"))
    finally:
        i18n.set_language("en")
    assert view.tab_kind == "prepare"


@pytest.mark.parametrize("ssh, key", [("u@192.168.1.5", "tab-agent-server"), ("u@203.0.113.9", "tab-agent-cloud"),
                                      ("u@pi.local", "tab-agent-server"), ("u@100.101.102.103", "tab-agent-server"),
                                      ("u@[fd00::5]", "tab-agent-server"), ("u@2606:4700::1111", "tab-agent-cloud"),
                                      ("ct1", "tab-agent-server")])
def test_a_tab_of_another_host_has_the_host_behind_it(page, sai, tmp_path, monkeypatch, ssh, key):
    hosts(sai, monkeypatch, ct1=ssh)
    view = remote_tab(page, tmp_path, monkeypatch)
    assert view.start_host == "ct1"
    assert same_icon(shown(page, view), key)
    assert page.tabs.tabToolTip(page.tabs.indexOf(view)).startswith("On ct1: ")


def test_every_kind_on_another_host(page, sai, tmp_path, monkeypatch):
    hosts(sai, monkeypatch, ct1="u@203.0.113.9")
    for words, kind in ((["sandbox-ai", "shell", "web"], "shell"), (["sandbox-ai", "login", "claude"], "login"),
                        (["sandbox-ai", "claude"], "agent"), (["sandbox-ai", "images", "list"], "window")):
        view = remote_tab(page, tmp_path, monkeypatch, *words, title="ct1: " + kind)
        assert view.tab_kind == kind, words
        assert same_icon(shown(page, view), tab_icons.key(kind, "cloud"), kind), words


def test_a_name_is_a_server_until_it_is_resolved_and_never_resolved_on_the_gui_thread(page, sai, tmp_path, monkeypatch,
                                                                                      wait):
    import socket
    hosts(sai, monkeypatch, ct1="u@build.example.com")
    calls = []

    def getaddrinfo(host, port, *args, **kwargs):
        calls.append((host, threading.current_thread() is threading.main_thread()))
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    view = remote_tab(page, tmp_path, monkeypatch)
    assert same_icon(shown(page, view), "tab-agent-server"), "a server until it is known"
    assert wait(lambda: same_icon(shown(page, view), "tab-agent-cloud"), 10), "the icon follows the answer"
    assert calls == [("build.example.com", False)], "one lookup, in a thread"
    assert "cloud" in view.accessibleDescription()


def test_a_name_that_resolves_to_a_private_address_stays_a_server(page, sai, tmp_path, monkeypatch, wait):
    import socket
    hosts(sai, monkeypatch, ct1="u@git.corp.example.com")
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "",
                                                                ("10.20.30.40", 0))])
    view = remote_tab(page, tmp_path, monkeypatch)
    assert wait(lambda: not page.places.pending and page.places.answers, 10)
    assert same_icon(shown(page, view), "tab-agent-server")


def test_the_choice_of_a_host_beats_its_address_and_a_change_is_seen_at_once(page, sai, tmp_path, monkeypatch):
    hosts(sai, monkeypatch, ct1="u@192.168.1.5")
    view = remote_tab(page, tmp_path, monkeypatch)
    assert same_icon(shown(page, view), "tab-agent-server")
    sai.save_setting("host_places", {"ct1": "cloud"})
    host_places.notify()  # (the Hosts page's Edit saved it)
    assert same_icon(shown(page, view), "tab-agent-cloud")
    assert "cloud" in view.accessibleDescription()
    sai.save_setting("host_places", {"ct1": "auto"})
    host_places.notify()
    assert same_icon(shown(page, view), "tab-agent-server")


def test_a_choice_for_a_public_host_makes_it_a_server_without_asking_a_resolver(page, sai, tmp_path, monkeypatch):
    import socket
    hosts(sai, monkeypatch, ct1="u@build.example.com")
    sai.save_setting("host_places", {"ct1": "server"})
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: pytest.fail("a lookup"))
    view = remote_tab(page, tmp_path, monkeypatch)
    assert same_icon(shown(page, view), "tab-agent-server")


def test_the_icon_is_set_only_when_it_changes(page, sai, tmp_path, monkeypatch):
    hosts(sai, monkeypatch, ct1="u@192.168.1.5")
    view = remote_tab(page, tmp_path, monkeypatch)
    sets = []
    real = page.tabs.setTabIcon
    monkeypatch.setattr(page.tabs, "setTabIcon", lambda index, icon: sets.append(index) or real(index, icon))
    for _ in range(5):
        page.mark_where(view)
    page.changeEvent(__import__("PySide6.QtCore", fromlist=["QEvent"]).QEvent(
        __import__("PySide6.QtCore", fromlist=["QEvent"]).QEvent.Type.PaletteChange))
    host_places.notify()
    assert sets == [], "the same icon: no call at all (a flicker of the tab bar otherwise)"
    sai.save_setting("host_places", {"ct1": "cloud"})
    host_places.notify()
    page.mark_where(view)
    assert len(sets) == 1, "another icon: set once"


def test_the_icon_follows_a_change_of_theme(page, sai, qapp):
    theme.apply("light")
    view = open_tab(page, sai.command("attach", "web"), "web")
    light = shown(page, view).pixmap(16, 16).toImage()
    theme.apply("dark")
    page.mark_where(view)
    assert shown(page, view).pixmap(16, 16).toImage() != light, "drawn again in the dark theme's text colour"
    assert same_icon(shown(page, view), "tab-agent")
    theme.apply("system")


def test_the_icon_survives_a_tab_moved_in_the_bar(page, sai):
    first = open_tab(page, sai.command("attach", "web"), "web")
    second = open_tab(page, ["sh", "-c", "sleep 30"], "build")
    page.tabs.tabBar().moveTab(1, 0)
    assert same_icon(shown(page, second), "tab-window", "window") and same_icon(shown(page, first), "tab-agent")


def test_the_icon_comes_back_when_a_tab_is_put_back_into_the_bar_by_hand(page, sai):
    """A tab removed and added again (a shell docked back) has no icon: the cache must not say it has."""
    view = open_tab(page, sai.command("attach", "web"), "web")
    index = page.tabs.indexOf(view)
    page.tabs.removeTab(index)
    index = page.tabs.addTab(view, "web")
    assert shown(page, view).isNull()
    page.mark_where(view)
    assert same_icon(shown(page, view), "tab-agent")


def test_the_tooltip_begins_with_the_kind_and_the_description_says_kind_and_place(page, sai, tmp_path, monkeypatch):
    hosts(sai, monkeypatch, ct1="u@203.0.113.9", lab="u@192.168.1.5")
    local = open_tab(page, sai.command("attach", "web"), "web")
    assert page.tabs.tabToolTip(page.tabs.indexOf(local)).startswith("Agent: ")
    assert local.accessibleDescription() == "Agent, on this computer"
    cloud = remote_tab(page, tmp_path, monkeypatch)
    tip = page.tabs.tabToolTip(page.tabs.indexOf(cloud))
    assert tip.startswith("On ct1: Agent: "), tip
    assert cloud.accessibleDescription() == "Agent, on ct1 (a cloud)"
    server = remote_tab(page, tmp_path, monkeypatch, "sandbox-ai", "shell", "web", host="lab", title="lab: shell")
    assert page.tabs.tabToolTip(page.tabs.indexOf(server)).startswith("On lab: Shell in the sandbox: ")
    assert server.accessibleDescription() == "Shell in the sandbox, on lab (a server)"
    build = open_tab(page, ["sh", "-c", "sleep 30"], "build")
    assert page.tabs.tabToolTip(page.tabs.indexOf(build)).startswith("Command: ")


def test_a_remote_tooltip_is_made_once(page, sai, tmp_path, monkeypatch):
    hosts(sai, monkeypatch, ct1="u@203.0.113.9")
    view = remote_tab(page, tmp_path, monkeypatch)
    before = page.tabs.tabToolTip(page.tabs.indexOf(view))
    for _ in range(3):
        page.mark_where(view)
    assert page.tabs.tabToolTip(page.tabs.indexOf(view)) == before and before.count("On ct1: ") == 1


def test_the_question_mark_of_an_asking_agent_and_the_icon_do_not_touch_each_other(page, sai):
    view = open_tab(page, sai.command("attach", "web"), "web")
    before = shown(page, view).cacheKey()
    view.attention.emit("bell")
    assert page.tabs.tabText(page.tabs.indexOf(view)).endswith(" (?)")
    assert shown(page, view).cacheKey() == before, "the state shows in the text and the mark, not in the icon"
    page.set_asks(view, False)
    assert shown(page, view).cacheKey() == before


def test_the_page_tells_a_chosen_hosts_tabs_only(page, sai, tmp_path, monkeypatch):
    hosts(sai, monkeypatch, ct1="u@203.0.113.9", ct2="u@203.0.113.10")
    one = remote_tab(page, tmp_path, monkeypatch, host="ct1")
    two = remote_tab(page, tmp_path, monkeypatch, "sandbox-ai", "attach", "api", host="ct2", title="ct2: api")
    sai.save_setting("host_places", {"ct1": "server"})
    page.places_changed("ct1")
    assert same_icon(shown(page, one), "tab-agent-server") and same_icon(shown(page, two), "tab-agent-cloud")


def test_the_browser_tab_has_a_globe(page, sai, monkeypatch):
    """BrowserTabs.insert: a globe, on another host with the host behind it (the panel's start_host)."""
    from sandbox_ai_app import browser_tabs
    hosts(sai, monkeypatch, ct1="u@203.0.113.9")

    class Panel(QtWidgets.QWidget):
        title, control, name, tab_kind, start_host = "Browser: web", "human", "web", "browser", None
        place = None

        def set_in_window(self, on):
            pass

        def __init__(self, host):
            super().__init__()
            self.start_host = host
            self.back = QtWidgets.QPushButton()
            self.view = QtWidgets.QWidget(self)

    tabs = browser_tabs.BrowserTabs(page)
    here = Panel(None)
    index = tabs.insert(here, 0, activate=False)
    assert same_icon(page.tabs.tabIcon(index), "tab-browser", "browser")
    there = Panel("ct1")
    index = tabs.insert(there, 1, activate=False)
    assert same_icon(page.tabs.tabIcon(index), "tab-browser-cloud", "browser")
    assert page.tabs.tabToolTip(index).startswith("On ct1: ")
    page.tabs.removeTab(0)
    page.tabs.removeTab(0)
