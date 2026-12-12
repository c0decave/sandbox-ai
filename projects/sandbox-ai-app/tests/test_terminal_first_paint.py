"""No flash when a terminal tab is shown for the first time (user 2026-12-11, hacker_neon: "the first time a white
flash, then a short grey one - avoid that in all modes"). Chromium paints its page background colour (white unless set)
until the page's first frame, and terminal.html's own CSS showed a fixed dark grey (#1e1e1e) until terminal.js chose the
theme's colours: the very first frame must already have the theme's terminal background, in every theme."""
import re
import shutil
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "sandbox_ai_app" / "web"


@pytest.fixture
def terminal(qapp):
    from sandbox_ai_app import terminal
    if terminal.MISSING:
        pytest.skip(f"QtWebEngine is not installed: {terminal.MISSING}")
    return terminal


@pytest.fixture
def stub_web(tmp_path):
    web = tmp_path / "web"
    (web / "vendor").mkdir(parents=True)
    for name in ("terminal.html", "terminal.js"):
        shutil.copy(WEB / name, web / name)
    for name in ("xterm.js", "addon-fit.js", "xterm.css"):
        shutil.copy(HERE / "fake_xterm" / name, web / "vendor" / name)
    return web


@pytest.fixture
def restore_theme(qapp):
    from sandbox_ai_app import theme
    before = theme.current()
    yield theme
    theme.apply(before)


def wanted(theme):
    return theme.data()["terminal"]["background"].lower()


def test_the_page_has_no_colour_of_its_own_before_the_theme_is_chosen():
    """The CSS of terminal.html names no background colour for the page (a fixed grey, or white for body.light, shows
    until terminal.js has run): the page's own background (set from the theme) shows through."""
    html = (WEB / "terminal.html").read_text()
    for selector, body in re.findall(r"([^{}<>]+)\{([^{}]*)\}", html.split("<style>")[1].split("</style>")[0]):
        if "hover" in selector:
            continue  # (the link's status box: only shown on a link)
        for value in re.findall(r"background(?:-color)?\s*:\s*([^;]+)", body):
            assert value.strip() in ("transparent", "none", "inherit"), (selector.strip(), value)


def test_the_page_background_is_the_themes_terminal_background_in_every_theme(terminal, stub_web, restore_theme):
    theme = restore_theme
    for name in theme.THEMES:
        theme.apply(name)
        view = terminal.TerminalView(["sh", "-c", "sleep 30"], web=stub_web)
        try:
            assert view.page.backgroundColor().name().lower() == wanted(theme), name
            assert view.view.palette().window().color().name().lower() == wanted(theme), name
            assert view.view.autoFillBackground(), name
        finally:
            view.close_terminal()


def test_a_theme_change_changes_the_page_background(terminal, stub_web, restore_theme, wait):
    theme = restore_theme
    theme.apply("light")
    view = terminal.TerminalView(["sh", "-c", "sleep 30"], web=stub_web)
    view.show()
    try:
        assert view.page.backgroundColor().name().lower() == wanted(theme)
        theme.apply("hacker_neon")
        assert wait(lambda: view.page.backgroundColor().name().lower() == wanted(theme), 5), \
            (view.page.backgroundColor().name(), wanted(theme))
        assert view.view.palette().window().color().name().lower() == wanted(theme)
    finally:
        view.close_terminal()


def test_the_page_is_told_the_theme_before_it_loads(terminal, stub_web, restore_theme):
    """The first frame needs no script: the colour is in the page's background before load() is called."""
    theme = restore_theme
    theme.apply("hacker_neon")
    order = []
    original = terminal.TerminalPage.setBackgroundColor
    loads = terminal.TerminalPage.load

    def set_color(self, color):
        order.append("color")
        return original(self, color)

    def load(self, url):
        order.append("load")
        return loads(self, url)
    terminal.TerminalPage.setBackgroundColor = set_color
    terminal.TerminalPage.load = load
    try:
        view = terminal.TerminalView(["sh", "-c", "sleep 30"], web=stub_web)
        try:
            assert "color" in order and order.index("color") < order.index("load"), order
        finally:
            view.close_terminal()
    finally:
        terminal.TerminalPage.setBackgroundColor = original
        terminal.TerminalPage.load = loads


def test_the_browser_pages_start_in_the_window_colour_and_turn_white_with_their_first_page(qapp, restore_theme):
    """The login browser's and the web browser's pages: until a web page is there, the theme's window colour, not
    Chromium's white; a page that names no background is white again once its navigation is committed."""
    from PySide6.QtCore import QUrl
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QWidget
    from sandbox_ai_app import login_browser
    if login_browser.MISSING:
        pytest.skip("QtWebEngine is not installed")
    theme = restore_theme
    owner = QWidget()
    for name in ("hacker_neon", "light", "dark"):
        theme.apply(name)
        view = QWebEngineView(owner)
        page = login_browser.LoginPage(owner, view)
        view.setPage(page)
        assert page.backgroundColor().name().lower() == theme.colors()["window"].lower(), name
        page.urlChanged.emit(QUrl("about:blank"))
        assert page.backgroundColor().name().lower() == theme.colors()["window"].lower(), name
        page.urlChanged.emit(QUrl("https://example.org/"))
        assert page.backgroundColor().name().lower() == "#ffffff", name


def xvfb_display():
    """(process, DISPLAY) of an Xvfb of its own, or None."""
    import random
    import subprocess
    import time
    exe = shutil.which("Xvfb")
    if not exe:
        return None
    for _ in range(5):
        number = random.randint(300, 900)
        process = subprocess.Popen([exe, f":{number}", "-screen", "0", "1024x700x24", "-nolisten", "tcp"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.2)
        if process.poll() is None:
            return process, f":{number}"
    return None


@pytest.mark.parametrize("name", ["hacker_neon", "light", "dark", "win311"])
def test_the_first_frames_of_a_new_tab_on_a_real_x_server_have_only_the_themes_background(name, qapp):
    """Pixels, under Xvfb (skipped without it or QtWebEngine): the screen under a new tab's view, grabbed as fast as
    possible while the tab is made and shown - before the fix Chromium's white and then #1e1e1e were seen."""
    import json
    import os
    import subprocess
    import sys
    from sandbox_ai_app import terminal
    if terminal.MISSING:
        pytest.skip("QtWebEngine is not installed")
    server = xvfb_display()
    if server is None:
        pytest.skip("no Xvfb")
    process, display = server
    try:
        env = {**os.environ, "DISPLAY": display, "QT_QPA_PLATFORM": "xcb", "PYTHONPATH": str(HERE.parent)}
        done = subprocess.run([sys.executable, str(HERE / "terminal_first_paint_probe.py"), name], env=env,
                              capture_output=True, text=True, timeout=180)
    finally:
        process.terminate()
        process.wait(10)
    lines = [line for line in done.stdout.splitlines() if line.startswith("{")]
    if not lines:
        pytest.skip(f"no xcb platform here: {done.stderr[-300:]}")
    seen = json.loads(lines[-1])
    assert sum(seen["colours"].values()) > 50, seen
    assert set(seen["colours"]) == {seen["background"]}, seen
