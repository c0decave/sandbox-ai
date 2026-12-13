"""A theme change recolours every OPEN terminal tab (user 2026-12-12): not only the page's background (paint_background)
but xterm.js's own colours, through the page's web channel, with no reload (so no flash)."""
import json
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


def js(view, wait, script, timeout=20):
    result = {}
    view.run_js(script, lambda value: result.setdefault("value", value))
    wait(lambda: "value" in result, timeout)
    return result.get("value")


def settle(qapp):
    from PySide6.QtTest import QTest
    qapp.processEvents()
    QTest.qWait(60)


def test_a_theme_change_sends_the_new_colours_to_each_open_view(terminal, stub_web, restore_theme, qapp, monkeypatch):
    theme = restore_theme
    theme.apply("light")
    views = [terminal.TerminalView(["sh", "-c", "sleep 30"], web=stub_web) for _ in range(2)]
    sent = {id(v): [] for v in views}
    for view in views:
        monkeypatch.setattr(view, "run_js", lambda script, callback, v=view: sent[id(v)].append(script))
    try:
        theme.apply("hacker_neon")
        settle(qapp)
        wanted = theme.terminal_theme()
        assert json.loads(wanted)["background"] == theme.data()["terminal"]["background"]
        for view in views:
            scripts = [s for s in sent[id(view)] if "setTheme" in s]
            assert scripts, sent[id(view)]
            assert scripts[-1] == f"window.sandboxTerminal && window.sandboxTerminal.setTheme({json.dumps(wanted)})"
    finally:
        for view in views:
            view.close_terminal()


def test_the_same_theme_again_sends_nothing(terminal, stub_web, restore_theme, qapp, monkeypatch):
    theme = restore_theme
    theme.apply("dark")
    view = terminal.TerminalView(["sh", "-c", "sleep 30"], web=stub_web)
    sent = []
    monkeypatch.setattr(view, "run_js", lambda script, callback: sent.append(script))
    try:
        theme.apply("dark")
        settle(qapp)
        assert not [s for s in sent if "setTheme" in s]
    finally:
        view.close_terminal()


def test_an_open_page_takes_the_colours_without_a_reload(terminal, stub_web, restore_theme, wait):
    theme = restore_theme
    theme.apply("light")
    view = terminal.TerminalView(["sh", "-c", "sleep 30"], web=stub_web)
    view.show()
    try:
        assert wait(lambda: view.bridge.ready_seen, 30)
        loads = []
        view.page.loadStarted.connect(lambda: loads.append(1))
        assert js(view, wait, "window.fakeTerminal.options.theme.background") == "#ffffff"
        assert js(view, wait, "document.body.className") == "light"
        theme.apply("hacker_neon")
        want = theme.data()["terminal"]
        assert wait(lambda: js(view, wait, "window.fakeTerminal.options.theme.background", 2) == want["background"], 10)
        assert js(view, wait, "window.fakeTerminal.options.theme.foreground") == want["foreground"]
        assert js(view, wait, "window.fakeTerminal.options.theme.cursor") == want["cursor"]
        assert js(view, wait, "document.body.style.background") != ""
        assert js(view, wait, "document.body.className") == ""  # (hacker_neon is dark)
        assert not loads  # no reload
        theme.apply("light")
        assert wait(lambda: js(view, wait, "document.body.className", 2) == "light", 10)
    finally:
        view.close_terminal()
