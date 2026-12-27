"""Attach again (user report 2026-11-30): a session on another host whose SSH connection broke - its tab ended with
exit status 255 while the session ran on there. The tab offered only Restart, which for a running session is
`resume --restart` (everything started anew; refused then, as that host's DNS was down too). A tab whose attach ended
while its session still runs now says so in its last line and offers Attach again (the same attach in its place),
before Restart. Since 2026-12-25 its entry is named Reconnect, as the reconnect icon the tab then carries
(test_reconnect_tab.py) - the same command."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from conftest import open_tab  # noqa: E402
from sandbox_ai_app import widgets  # noqa: E402
from test_terminal_reopen import attached, running, sai, stub_web, terminal  # noqa: E402,F401
from test_terminal_tab_session import Sessions, session  # noqa: E402


@pytest.fixture
def page(terminal, stub_web, sai, monkeypatch):
    monkeypatch.setattr(widgets, "SHOWN", [])
    found = terminal.TerminalsPage(stub_web, sai=sai)
    found.sessions = Sessions(session("web"))
    found.sessions_page = lambda: found.sessions
    yield found
    found.close_all()
    found.deleteLater()


def broken_attach(tmp_path, status=255):
    """An attach whose connection breaks at once: `sandbox-ai attach web` that exits STATUS."""
    tool = tmp_path / "bin" / "sandbox-ai"
    tool.parent.mkdir(exist_ok=True)
    tool.write_text(f"#!/bin/sh\nexit {status}\n")
    os.chmod(tool, 0o755)
    return [str(tool), "attach", "web"]


def texts(page, index):
    return [(text, enabled) for text, enabled, *_ in filter(None, page.tab_actions(index))]


def test_an_ended_attach_of_a_running_session_offers_attach_again_before_restart(page, tmp_path, wait):
    view = open_tab(page, broken_attach(tmp_path), "web")
    assert wait(lambda: not view.running, 10)
    shown = texts(page, 0)
    assert shown[:4] == [("web", True), ("Rename…", True), ("Reconnect", True), ("Restart", True)], shown
    again = dict((text, f) for text, _, _, f in filter(None, page.tab_actions(0)))["Reconnect"]
    again()
    assert page.tabs.count() == 1 and page.tabs.widget(0) is not view
    assert page.tabs.widget(0).argv == view.argv, "the same attach, in its place"


def test_its_last_line_says_the_session_runs_on_and_how_to_attach(page, tmp_path, wait):
    view = open_tab(page, broken_attach(tmp_path), "web")
    assert wait(lambda: not view.running, 10)
    line = page.attach_ended_line(view, 255)
    assert "web runs on" in line and "Reconnect" in line and "connection" in line.lower()
    assert page.attach_ended_line(view, 0) is None, "a detach that ended well says nothing"


def test_no_attach_again_while_attached_or_when_the_session_ended(page, sai, tmp_path, wait):
    open_tab(page, sai.command("attach", "web"), "web")
    assert "Reconnect" not in [text for text, _ in texts(page, 0)], "attached: nothing to attach again"
    page.close_all()  # (one tab per start: the next attach of web gets a tab of its own only then)
    view = open_tab(page, broken_attach(tmp_path, 1), "web")
    assert wait(lambda: not view.running, 10)
    page.sessions.instances["session:web"].state = "stopped"
    actions = {text: (enabled, why) for text, enabled, why, _ in filter(None, page.tab_actions(page.tabs.indexOf(view)))}
    assert actions["Reconnect"][0] is False and "does not run" in actions["Reconnect"][1]
    assert page.attach_ended_line(view, 1) is None
