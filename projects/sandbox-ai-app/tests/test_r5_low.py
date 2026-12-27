"""The low findings of dead-end audit round 5 (S17, S18).

S17: the Operator window's Network pane after a failed read greyed its buttons with "Choose one running sandbox
above first." - the window has no chooser; the read failed, and that is what is said, with the read again.
S18: a running session of a host whose list has no "attachable" yet (an older sandbox-ai) had Attach, Attach in the
app and Shell greyed with "It does not run." - a running session is attached as it always was."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import approvals_sections as A, backend, operator_window as OW, widgets  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the isolated home and window of the UI tests


def session(name, state, host="local", **record):
    return backend.Instance("session", f"session:{name}", name, run=f"codex-{name}" if state != "stopped" else None,
                            session=name, agent="codex", state=state, host=host,
                            record={"kind": "session", "state": state, **record})


# -- S17 -----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("host", ["local", "h1"])
def test_the_one_sandboxs_network_buttons_say_the_failed_read_not_a_chooser(window, qapp, monkeypatch, host):  # noqa: F811
    now = lambda function, *args, done=None, **kw: done(function(*args), None)  # noqa: E731
    monkeypatch.setattr(A, "background", now)
    sai, reads = window.sai, []
    answer = {"now": (1, "", "sandbox-ai: no answer from the supervisor")}

    def said(*args, **kw):
        reads.append(args)
        return answer["now"]
    monkeypatch.setattr(sai, "host_run", said)
    monkeypatch.setattr(sai, "call", said)
    section = A.AllowedSection(sai, OW.OneRun(session("web", "running", host)))
    section.refresh()
    assert len(reads) == 1 and "Cannot read it" in section.summary.text()
    for button in (section.keep, section.keep_all, section.copy, section.everything):
        why = button.toolTip()
        assert "above" not in why and "could not be read" in why, why
    fix = widgets.fix_of(section.keep)
    assert fix is not None, "a click reads it again"
    answer["now"] = (0, '{"allow": []}', "")
    fix()
    assert len(reads) == 2 and "Cannot read it" not in section.summary.text()
    assert "could not be read" not in section.keep.toolTip()
    section.deleteLater()


def test_a_page_with_a_chooser_still_asks_for_the_choice(window, qapp):  # noqa: F811
    section = window.approvals.allowed if hasattr(window.approvals, "allowed") else None
    if section is None:
        pytest.skip("the Approvals page has no allowed section here")
    section.rows_run, section.unread = None, None
    section.update_buttons()
    assert "above" in section.keep.toolTip()


# -- S18 -----------------------------------------------------------------------------------------------------------------

@pytest.fixture
def page(window, monkeypatch):  # noqa: F811
    one = window.sandboxes
    window.show_page("sandboxes", raise_window=False)
    monkeypatch.setattr(one, "several", lambda: False)
    monkeypatch.setattr(one, "stale", lambda instance: None, raising=False)
    return one


def test_an_older_hosts_running_session_without_attachable_is_attached_as_ever(page, monkeypatch):
    monkeypatch.setattr(page, "current", lambda: session("old", "running", "h1"))
    page.update_buttons()
    for action in ("attach", "attach-app", "shell"):
        button = page.session_buttons[action]
        assert button.isEnabled() and widgets.fix_of(button) is None, (action, button.toolTip())
        assert "does not run" not in button.toolTip()


def test_a_host_that_says_not_attachable_is_believed(page, monkeypatch):
    monkeypatch.setattr(page, "current", lambda: session("fg", "running", "h1", attachable=False,
                                                         attach_why="foreground"))
    page.update_buttons()
    assert not page.session_buttons["attach"].isEnabled() or widgets.fix_of(page.session_buttons["attach"])


# -- S13 -----------------------------------------------------------------------------------------------------------------

UNKNOWN = "sandbox-ai: unknown command '{}'; see sandbox-ai --help"


def test_this_machines_older_launcher_is_not_called_a_host_to_update_on_the_hosts_page(window, qapp):  # noqa: F811
    from sandbox_ai_app import monitor_page, notify_view, schedules_view
    schedules = schedules_view.SchedulesBox(window.sai)
    schedules.token = 1
    schedules.loaded(1, "local", None, ValueError(UNKNOWN.format("schedule")))
    channels = notify_view.PhoneChannels(window.sai)
    channels.token = 1
    channels.loaded(1, "local", None, ValueError(UNKNOWN.format("notify")))
    monitor = monitor_page.MonitorPage(window.sai)
    monitor.reading = monitor.asked = 7
    monitor.read_done("local", 7, (2, "", UNKNOWN.format("top")), None)
    for view in (schedules, channels, monitor):
        said = view.status.text()
        assert "Hosts page" not in said and "hosts update" not in said and "there" not in said, said
        assert "local" not in said and "This" in said and "update" in said.lower(), said
        view.deleteLater()


def test_a_hosts_older_launcher_is_still_named(window, qapp):  # noqa: F811
    from sandbox_ai_app import schedules_view
    schedules = schedules_view.SchedulesBox(window.sai)
    schedules.token = 1
    schedules.loaded(1, "h1", None, ValueError(UNKNOWN.format("schedule")))
    assert "h1" in schedules.status.text() and "update" in schedules.status.text()
    schedules.deleteLater()


# -- S12 -----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("host", ["local", "h1"])
def test_a_running_session_without_a_browser_is_offered_the_restart_with_one(page, qapp, monkeypatch, host):
    """Its launcher cannot add one while it runs (no components_live): the button was plainly greyed, the Operator's
    pane had Try again only - on a host always (wants_browser looked at this machine)."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from sandbox_ai_app import browser_start, restart_question
    instance = session("web", "running", host, attachable=True)
    monkeypatch.setattr(page, "current", lambda: instance)
    page.update_buttons()
    button = page.run_named["browser"]
    assert button.isEnabled() and "restart" in button.toolTip().lower(), button.toolTip()
    offered = []
    monkeypatch.setattr(restart_question, "offer_restart", lambda page_, sai, host_, name, words, **kw:
                        offered.append((host_, name, list(words))))
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert len(offered) == 1 and offered[0][:2] == (host, "web")
    assert offered[0][2][:3] == ["resume", "web", "--restart"] and "--browser" in offered[0][2]
    assert browser_start.restartable(instance)
    assert not browser_start.restartable(session("web", "stopped", host))
    assert not browser_start.restartable(session("web", "running", host, browser={"kind": "chromium"}))
