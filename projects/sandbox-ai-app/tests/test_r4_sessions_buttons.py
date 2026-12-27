"""Sessions: Attach, Attach in the app and Shell of a paused or stopped session, and of a host's running start without
a terminal, offer the fix their neighbours carry (dead-end audit r4 P2). Before: "Not while the session is paused." /
"Not while its state on h1 is paused." plainly greyed beside buttons that resume first, and for a host's start
that runs without its terminal "Not while its state on h1 is running." - the wrong reason, and no restart."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import backend, live_fixes, restart_question, widgets  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the isolated home and window of the UI tests

TERMINAL = ("attach", "attach-app", "shell")


def session(name, state, host="local", **record):
    return backend.Instance("session", f"session:{name}", name, run=f"codex-{name}" if state != "stopped" else None,
                            session=name, agent="codex", state=state, host=host,
                            record={"kind": "session", "state": state, **record})


@pytest.fixture
def page(window, monkeypatch):  # noqa: F811
    one = window.sandboxes
    window.show_page("sandboxes", raise_window=False)
    monkeypatch.setattr(one, "several", lambda: False)
    monkeypatch.setattr(one, "stale", lambda instance: None, raising=False)
    one.ran = []
    monkeypatch.setattr(one.sai, "host_run", lambda host, *args, **kw: one.ran.append((host, *args)) or (0, "", ""))
    monkeypatch.setattr(live_fixes, "background", lambda function, *args, done=None, **kw: done(function(*args), None))
    return one


def shown(page, instance, monkeypatch):
    monkeypatch.setattr(page, "current", lambda: instance)
    page.update_buttons()


@pytest.mark.parametrize("host", ["local", "h1"])
def test_a_paused_sessions_terminal_buttons_resume_it_and_go_on(page, qapp, monkeypatch, host):
    shown(page, session("one", "paused", host), monkeypatch)
    did = []
    monkeypatch.setattr(page, "session", lambda action, *args, **kw: did.append(action))
    for action in TERMINAL:
        button = page.session_buttons[action]
        assert button.isEnabled() and widgets.fix_of(button) is not None, action
        assert widgets.FIX_HINT() in button.toolTip()
    QTest.mouseClick(page.session_buttons["attach"], Qt.MouseButton.LeftButton)
    for _ in range(4):
        qapp.processEvents()
    assert [ran for ran in page.ran if ran[1] == "resume"] == [(host, "resume", "one")], \
        "resumed on its host after the one question"
    assert "Resume one" in widgets.SHOWN[-1][1]
    assert not page.session_buttons["pause"].isEnabled(), "a paused session is not paused again"


@pytest.mark.parametrize("host", ["local", "h1"])
def test_a_stopped_sessions_terminal_buttons_offer_the_resume(page, monkeypatch, host):
    shown(page, session("old", "stopped", host), monkeypatch)
    for action in TERMINAL:
        button = page.session_buttons[action]
        assert button.isEnabled() and widgets.fix_of(button) is not None, action
    resumed = []
    monkeypatch.setattr(page, "session", lambda action, *args, **kw: resumed.append(action))
    monkeypatch.setattr(live_fixes, "wait_then", lambda *args, **kw: None)
    widgets.fix_of(page.session_buttons["shell"])()
    assert resumed == ["resume"], "the page's own resume"


def test_a_hosts_running_start_without_its_terminal_says_so_and_offers_the_restart(page, monkeypatch):
    shown(page, session("lost", "running", "h1", attachable=False, attach_why="no-terminal"), monkeypatch)
    asked = []
    monkeypatch.setattr(restart_question, "restart_now", lambda page_, sai, host, name, ask=None:
                        asked.append((host, name)))
    for action in TERMINAL:
        button = page.session_buttons[action]
        assert "Runs without its terminal" in button.toolTip() and "is running" not in button.toolTip(), action
        assert widgets.fix_of(button) is not None, action
    widgets.fix_of(page.session_buttons["attach"])()
    assert asked == [("h1", "lost")]


def test_a_start_that_can_be_attached_and_one_that_never_can_are_as_before(page, monkeypatch):
    shown(page, session("fine", "running", "h1", attachable=True), monkeypatch)
    assert all(page.session_buttons[action].isEnabled() and widgets.fix_of(page.session_buttons[action]) is None
               for action in TERMINAL)
    mcp = backend.Instance("mcp", "mcp:web", "web", run="mcp-web", state="running", host="h1",
                           record={"kind": "mcp", "state": "running"})
    shown(page, mcp, monkeypatch)
    assert not any(page.session_buttons[action].isEnabled() for action in TERMINAL)
