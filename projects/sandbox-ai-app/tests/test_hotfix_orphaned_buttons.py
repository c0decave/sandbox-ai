"""Sessions: a session whose supervisor died while its pod runs on (orphaned) - hotfix 0.2.90 (the user, after
0.2.89). Before: Stop said "The session does not run.", Resume "Not while the session is orphaned.", Restart "It does not run: Resume
starts it." (and Resume was greyed), Attach and Shell greyed - on this machine and on a host; several selected: Stop
"None of the selected can". Only Stop all… reached it. `sandbox-ai stop|resume|attach|shell NAME` all take an
orphaned session (the stop ends its pod, the resume ends it and starts it again, attach and shell reach its
terminal)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, widgets  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the isolated home and window of the UI tests


def orphan(host="local", name="lost", keep=True):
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


@pytest.mark.parametrize("host", ["local", "h1"])
def test_an_orphaned_session_that_keeps_no_home_is_not_resumed(page, monkeypatch, host):
    """Its resume ended its pod and then discarded it (--no-keep): one click ended and removed it. Resume is greyed
    with why, as the web page's row has none for it; Stop ends it (0.2.90 review M1)."""
    monkeypatch.setattr(page, "several", lambda: False)
    monkeypatch.setattr(page, "current", lambda: orphan(host, keep=False))
    page.update_buttons()
    resume = page.session_buttons["resume"]
    assert not resume.isEnabled() and "keeps no HOME" in resume.toolTip(), resume.toolTip()
    assert not page.resume_with_button.isEnabled() and "keeps no HOME" in page.resume_with_button.toolTip()
    assert page.stop_button.isEnabled()


@pytest.mark.parametrize("answer", [False, True])
def test_an_orphaned_sessions_resume_is_the_stopped_ones(page, monkeypatch, answer):
    """Its resume starts it anew (its pod ended first): asked first as its Stop is (what runs in it now ends), then its
    HOME's review and what its last run released are asked as for a stopped one - not the thaw of a paused one."""
    from sandbox_ai_app import ui_sessions_live
    lost = orphan()
    checked, asked = [], []
    monkeypatch.setattr(ui_sessions_live, "ask_first", lambda parent, key, title, text, yes, **kw: asked.append(
        (key, text)) or answer)
    monkeypatch.setattr(page, "resume_checked", lambda instance, go: checked.append(instance.name))
    page.session("resume", lost)
    assert [key for key, _ in asked] == ["start-stop"] and "what runs in it now ends first" in asked[0][1]
    assert checked == (["lost"] if answer else [])


def test_several_with_an_orphaned_session_stop_it_too(page, monkeypatch):
    monkeypatch.setattr(page, "several", lambda: True)
    assert page.bulk_why(orphan(), "stop") is None
    assert page.bulk_why(orphan("h1"), "stop") is None
    assert page.bulk_why(orphan(), "resume") is not None, "resumed alone (its HOME is reviewed first)"
