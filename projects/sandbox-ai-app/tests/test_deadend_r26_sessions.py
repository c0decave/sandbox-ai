"""Dead-end round R26, the Sessions page: Delete of a session that runs (or is paused, or orphaned) was greyed "Not
while the session is running." - where `sandbox-ai delete` on a terminal asks "stop it now, then delete it" (R03). Now
the button offers it: one question, then `sandbox-ai stop NAME` and `sandbox-ai delete NAME --yes` there - on this
machine and on another host alike. Against the stand-in sandbox-ai of test_live_mcp_ui: nothing is stopped."""
import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, widgets  # noqa: E402
from test_live_mcp_ui import page_on, sai, ui  # noqa: E402,F401 - the fixtures


def session(host, state):
    return backend.Instance("session", "session:api" if host == "local" else f"{host}:session:api", "api",
                            run="claude-1", session="api", state=state, agent="claude", host=host,
                            record={"mcp_servers": []})


@pytest.mark.parametrize("host, state", [("local", "running"), ("local", "paused"), ("local", "orphaned"),
                                         ("ct1", "running")])
def test_delete_of_a_session_that_runs_stops_and_deletes_it_after_one_question(ui, sai, monkeypatch, qapp, host,
                                                                               state):
    instance = session(host, state)
    page = page_on(ui, sai, monkeypatch, instance)
    monkeypatch.setattr(page, "refresh_remote", lambda hosts: None, raising=False)
    monkeypatch.setattr(page, "stale", lambda i: None, raising=False)
    page.update_buttons()
    button = page.session_buttons["delete"]
    assert widgets.fix_of(button) is not None, button.toolTip()
    asked = []
    monkeypatch.setattr(widgets, "choose", lambda parent, title, text, choices, **kw: asked.append(text) or "do")
    widgets.run_fix_of(button)
    qapp.processEvents()
    assert len(asked) == 1 and "stop it now and delete it with its HOME" in asked[0], asked
    commands = [entry for entry in sai.asked if entry[1:2] in (("stop",), ("delete",))]
    assert commands == [(host, "stop", "api"), (host, "delete", "api", "--yes")], sai.asked


def test_delete_declined_stops_nothing(ui, sai, monkeypatch, qapp):
    instance = session("local", "running")
    page = page_on(ui, sai, monkeypatch, instance)
    page.update_buttons()
    monkeypatch.setattr(widgets, "choose", lambda *a, **k: None)
    widgets.run_fix_of(page.session_buttons["delete"])
    qapp.processEvents()
    assert not [entry for entry in sai.asked if entry[1:2] in (("stop",), ("delete",))], sai.asked


def test_the_new_texts_are_translated():
    from sandbox_ai_app import i18n
    for text in ("{name} runs: stop it now and delete it with its HOME? This cannot be undone.", "Stop and delete"):
        assert i18n.TEXTS[text]["de"] not in ("", text), text
        for language in ("fi", "pl"):
            assert i18n.table(language).get(text) not in (None, "", text), (text, language)
