"""Sessions: a session whose supervisor died while its pod runs on (orphaned) - dead-end round R12 (0.2.90). Before:
Stop said "The session does not run.", Resume "Not while the session is orphaned.", Restart "It does not run: Resume
starts it." (and Resume was greyed), Attach and Shell greyed - on this machine and on a host; several selected: Stop
"None of the selected can". Only Stop all… reached it. `sandbox-ai stop|resume|attach|shell NAME` all take an
orphaned session (the stop ends its pod, the resume ends it and starts it again, attach and shell reach its
terminal)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, widgets  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the isolated home and window of the UI tests


def orphan(host="local", name="lost", keep=True):
    # (kept: the hotfix 0.2.90 resumes an orphaned session only when it keeps its HOME - NO_KEEP_ORPHAN)
    return backend.Instance("session", f"session:{name}", name, run=f"codex-{name}", session=name, agent="codex",
                            state="orphaned", host=host,
                            record={"kind": "session", "state": "orphaned", "attachable": True, "keep": keep})


@pytest.fixture
def page(window, monkeypatch):  # noqa: F811
    one = window.sandboxes
    window.show_page("sandboxes", raise_window=False)
    monkeypatch.setattr(one, "stale", lambda instance: None, raising=False)
    return one


@pytest.mark.parametrize("host", ["local", "h1"])
def test_an_orphaned_session_is_stopped_resumed_and_attached_from_its_row(page, monkeypatch, host):
    monkeypatch.setattr(page, "several", lambda: False)
    monkeypatch.setattr(page, "current", lambda: orphan(host))
    page.update_buttons()
    assert page.stop_button.isEnabled(), page.stop_button.toolTip()
    for action in ("resume", "attach", "attach-app", "shell"):
        button = page.session_buttons[action]
        assert button.isEnabled() and widgets.fix_of(button) is None, (action, button.toolTip())
    assert not page.session_buttons["pause"].isEnabled(), "its supervisor is gone: nothing pauses it"
    # (it still runs: stopped first - since dead-end round R26 offered so in one question, then deleted)
    assert widgets.fix_of(page.session_buttons["delete"]) is not None, "it still runs: stopped first"
    assert page.resume_with_button.isEnabled(), page.resume_with_button.toolTip()
    monkeypatch.setattr(page, "current", lambda: orphan(host, keep=False))  # (--no-keep: its resume would discard it)
    page.update_buttons()
    assert page.stop_button.isEnabled(), page.stop_button.toolTip()
    for button in (page.session_buttons["resume"], page.resume_with_button):
        assert not button.isEnabled() and "keeps no HOME" in button.toolTip(), button.toolTip()


def test_an_orphaned_sessions_resume_is_the_stopped_ones(page, monkeypatch):
    """Its resume starts it anew (its pod ended first): its HOME's review and what its last run released are asked as
    for a stopped one - not the thaw of a paused one."""
    lost = orphan()
    checked = []
    monkeypatch.setattr(page, "resume_checked", lambda instance, go: checked.append(instance.name))
    page.session("resume", lost)
    assert checked == ["lost"]


def test_several_with_an_orphaned_session_stop_it_too(page, monkeypatch):
    monkeypatch.setattr(page, "several", lambda: True)
    assert page.bulk_why(orphan(), "stop") is None
    assert page.bulk_why(orphan("h1"), "stop") is None
    assert page.bulk_why(orphan(), "resume") is not None, "resumed alone (its HOME is reviewed first)"


# --- a damaged session (its session.json cannot be read): deleted from its row, as the web's Delete… does ------------

def damaged(host="local", name="broken"):
    return backend.Instance("session", f"session:{name}", name, session=name, agent="?", state="damaged", host=host,
                            record={"kind": "session", "state": "damaged"})


@pytest.mark.parametrize("host", ["local", "h1"])
def test_a_damaged_session_is_deleted_from_its_row(page, monkeypatch, host):
    """Before: Delete said "Not while the session is damaged." - only Clean up… on the whole host reached it."""
    from sandbox_ai_app import ui_sessions_live
    monkeypatch.setattr(page, "several", lambda: False)
    monkeypatch.setattr(page, "current", lambda: damaged(host))
    page.update_buttons()
    assert page.session_buttons["delete"].isEnabled(), page.session_buttons["delete"].toolTip()
    assert not page.session_buttons["resume"].isEnabled()
    ran = []
    monkeypatch.setattr(ui_sessions_live, "ask_first", lambda *a, **k: True)
    monkeypatch.setattr(page.sai, "call", lambda *args, **kw: ran.append(("local", *args)) or (0, "", ""))
    monkeypatch.setattr(page.sai, "host_run", lambda h, *args, **kw: ran.append((h, *args)) or (0, "", ""))
    monkeypatch.setattr(ui_sessions_live, "background", lambda function, *args, done=None, **kw:
                        done(function(*args), None) if done else function(*args))
    import sandbox_ai_app.ui_sessions_actions as actions
    monkeypatch.setattr(actions, "background", lambda function, *args, done=None, **kw:
                        done(function(*args), None) if done else function(*args))
    page.session("delete", damaged(host))
    assert ran and ran[0][0] == host and list(ran[0][1:5]) == ["delete", "broken", "--damaged", "--yes"], ran


@pytest.mark.parametrize("host", ["local", "h1"])
def test_what_asks_its_supervisor_offers_its_restart_on_an_orphaned_row(page, monkeypatch, host):
    """Dead-end round R16: Allow…, Revoke…, Add workspace… and the other buttons that ask the start's supervisor were
    enabled on an orphaned row - its supervisor is gone, so sandbox-ai refused each with "stop it, then resume it" to
    copy. Now each says so and its click offers the one restart (its pod ended, started again: resume --restart)."""
    from sandbox_ai_app import restart_question
    from sandbox_ai_app.ui_sessions_data import ASKS_SUPERVISOR
    monkeypatch.setattr(page, "several", lambda: False)
    monkeypatch.setattr(page, "current", lambda: orphan(host))
    page.update_buttons()
    restarted = []
    monkeypatch.setattr(restart_question, "restart_now", lambda parent, sai, where, name, *a, **kw: restarted.append(
        (where, name)))
    asking = [key for key in ASKS_SUPERVISOR if key in page.run_named]
    assert asking, "the page has them"
    for key in asking:
        button = page.run_named[key]
        assert not button.isEnabled() or widgets.fix_of(button) is not None, (key, button.toolTip())
        assert widgets.fix_of(button) is not None, (key, "greyed with nothing to press: " + button.toolTip())
    widgets.press(page.run_named[asking[0]])
    QtWidgets.QApplication.processEvents()  # (the fix runs after the click's own event)
    assert restarted == [(host, "lost")]
