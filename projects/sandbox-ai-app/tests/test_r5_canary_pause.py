"""A start a canary paused (0.2.87): the lists' entry says whose pause it is (`paused_by` "canary", or `canary`
true - read tolerantly: the field is new) and the launcher refuses its plain resume (`canary-paused`). The row
says so, and every Resume - the Sessions button, several at once, the tab's menu, a greyed button's "resume it
first", a live action's - asks with a confirmation of its own that names the canary and then runs `sandbox-ai
canaries resume -- RUN` on the start's host; never the plain resume. Faked entries, offscreen."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import backend, canary_pause, live_fixes, widgets  # noqa: E402
from test_ui import env, window  # noqa: E402,F401 - the isolated home and window of the UI tests

REFUSED = (1, "", "sandbox-ai: canary-paused: a canary paused codex-one (credentials/aws opened); "
                  "sandbox-ai canaries resume codex-one")
REFUSED_JSON = (1, json.dumps({"error": "a canary paused codex-one", "code": "canary-paused"}), "")


def session(name, state, host="local", kind="session", **record):
    return backend.Instance(kind, f"{kind}:{name}", name, run=f"codex-{name}" if state != "stopped" else None,
                            session=name if kind == "session" else None, agent="codex", state=state, host=host,
                            record={"kind": kind, "state": state, **record})


@pytest.mark.parametrize("record", [
    {"paused_by": "canary"}, {"paused_by": "Canary"}, {"canary": True}, {"paused_by": {"kind": "canary", "id": "aws"}},
    {"paused_by": ["canary"]}, {"canary": {"id": "aws", "path": "~/.aws/credentials"}}, {"canary": "aws"},
    {"pause": {"by": "canary"}}, {"canary_paused": True},
])
def test_the_entry_is_read_tolerantly(record):
    assert canary_pause.by_canary(session("one", "paused", **record))
    assert canary_pause.by_canary({"state": "paused", **record})


@pytest.mark.parametrize("record", [
    {}, {"paused_by": "human"}, {"canary": False}, {"canary": None}, {"paused_by": None}, {"canaries": ["home"]},
    {"canary": "", "paused_by": ""}, {"paused_by": 7}, {"canary": 0},
])
def test_a_plain_pause_is_none_and_nothing_odd_breaks_it(record):
    assert not canary_pause.by_canary(session("one", "paused", **record))
    assert not canary_pause.by_canary(None) and not canary_pause.by_canary("paused")


def test_a_start_that_runs_is_not_a_canarys_pause():
    assert not canary_pause.by_canary(session("one", "running", paused_by="canary"))  # (a stale field)


@pytest.mark.parametrize("answer", [REFUSED, REFUSED_JSON])
def test_the_launchers_refusal_is_known(answer):
    assert canary_pause.refused(answer)
    assert not canary_pause.refused((1, "", "sandbox-ai: one is not paused"))
    assert not canary_pause.refused((0, "resumed", ""))
    refused = backend.AgentsRefused("a canary paused it", "canary-paused")
    assert canary_pause.refused(None, refused)


@pytest.fixture
def page(window, monkeypatch):  # noqa: F811
    one = window.sandboxes
    window.show_page("sandboxes", raise_window=False)
    monkeypatch.setattr(one, "several", lambda: False)
    monkeypatch.setattr(one, "stale", lambda instance: None, raising=False)
    one.ran, one.asked, one.says = [], [], {}

    def host_run(host, *args, **kw):
        one.ran.append((host, *args))
        return one.says.get(args[0], (0, "", ""))

    def call(*args, **kw):
        if args[:2] == ("hosts", "run"):
            return host_run(args[2], *args[4:])
        return host_run("local", *args)
    monkeypatch.setattr(one.sai, "host_run", host_run)
    monkeypatch.setattr(one.sai, "call", call)

    def ask_first(parent, action, title, text, accept, *more, **named):
        one.asked.append((action, text))
        return one.yes
    one.yes = True
    monkeypatch.setattr(widgets, "ask_first", ask_first)
    now = lambda function, *args, done=None, **kw: done(function(*args), None)  # noqa: E731
    monkeypatch.setattr(live_fixes, "background", now)
    monkeypatch.setattr(canary_pause, "background", now)
    from sandbox_ai_app import ui_sessions_actions, ui_sessions_live
    monkeypatch.setattr(ui_sessions_live, "background", now)
    monkeypatch.setattr(ui_sessions_actions, "background", now)
    return one


def shown(page, instance, monkeypatch):
    monkeypatch.setattr(page, "current", lambda: instance)
    page.update_buttons()


def resumes(page):
    return [ran for ran in page.ran if "resume" in ran[1:3]]


def test_the_row_says_whose_pause_it_is(page):
    assert "paused by a canary" in page.start_row(session("one", "paused", paused_by="canary"))["cells"]
    cells = page.start_row(session("two", "paused"))["cells"]
    assert "paused" in cells and "paused by a canary" not in cells


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("record", [{"paused_by": "canary"}, {"canary": True}])
def test_resume_asks_about_the_canary_and_resumes_through_the_canaries_command(page, qapp, monkeypatch, host, record):
    shown(page, session("one", "paused", host, **record), monkeypatch)
    button = page.session_buttons["resume"]
    assert button.isEnabled()
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    for _ in range(4):
        qapp.processEvents()
    assert [action for action, _ in page.asked] == ["canary-resume"]
    assert "canary" in page.asked[0][1] and "one" in page.asked[0][1]
    assert resumes(page) == [(host, "canaries", "resume", "--", "codex-one")], "never the plain resume"


def test_the_question_names_the_canary_the_entry_names(page, qapp, monkeypatch):
    shown(page, session("one", "paused", canary={"id": "aws", "path": "~/.aws/credentials"}), monkeypatch)
    QTest.mouseClick(page.session_buttons["resume"], Qt.MouseButton.LeftButton)
    assert "~/.aws/credentials" in page.asked[0][1] or "aws" in page.asked[0][1]


def test_a_no_resumes_nothing(page, qapp, monkeypatch):
    page.yes = False
    shown(page, session("one", "paused", "h1", paused_by="canary"), monkeypatch)
    QTest.mouseClick(page.session_buttons["resume"], Qt.MouseButton.LeftButton)
    assert len(page.asked) == 1 and resumes(page) == []


def test_a_run_a_canary_paused_is_asked_about_too(page, qapp, monkeypatch):
    shown(page, session("one", "paused", kind="run", paused_by="canary"), monkeypatch)
    page.session("resume")
    assert [action for action, _ in page.asked] == ["canary-resume"]
    assert resumes(page) == [("local", "canaries", "resume", "--", "codex-one")]


def test_several_at_once_leave_the_canarys_out_with_the_reason(page):
    why = page.bulk_why(session("one", "paused", paused_by="canary"), "resume")
    assert why and "canary" in why
    assert page.bulk_why(session("two", "paused"), "resume") is None


@pytest.mark.parametrize("host", ["local", "h1"])
def test_a_greyed_buttons_resume_it_first_asks_about_the_canary(page, qapp, monkeypatch, host):
    session("one", "paused", host, paused_by="canary")  # (listed: every entry read is noted)
    went = []
    assert live_fixes.resume_then(page, page.sai, host, "one", lambda: went.append(1), "Add", "It is paused.")
    assert [action for action, _ in page.asked] == ["canary-resume"]
    assert resumes(page) == [(host, "canaries", "resume", "--", "codex-one")] and went == [1]


def test_a_start_listed_as_resumed_is_resumed_plainly_again(page, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    session("one", "paused", "h1", paused_by="canary")
    session("one", "paused", "h1")  # (read again: no longer the canary's)
    live_fixes.resume_then(page, page.sai, "h1", "one", lambda: None, "Add", "It is paused.")
    assert page.asked == [] and resumes(page) == [("h1", "resume", "one")]


@pytest.mark.parametrize("host", ["local", "h1"])
@pytest.mark.parametrize("answer", [REFUSED, REFUSED_JSON])
def test_a_plain_resume_the_launcher_refuses_becomes_the_canarys_question(page, qapp, monkeypatch, host, answer):
    """The entry said nothing (an older list, a pause since the last read): the launcher's refusal says it."""
    page.says["resume"] = page.says["session"] = answer
    shown(page, session("one", "paused", host), monkeypatch)
    QTest.mouseClick(page.session_buttons["resume"], Qt.MouseButton.LeftButton)
    for _ in range(4):
        qapp.processEvents()
    assert [action for action, _ in page.asked] == ["canary-resume"]
    assert resumes(page)[-1] == (host, "canaries", "resume", "--", "codex-one")
    assert not [shown_ for shown_ in widgets.SHOWN if "canary-paused" in str(shown_)], "no box with the refusal"


def test_a_live_actions_resume_refused_for_a_canary_asks_about_it(page, monkeypatch):
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    page.says["resume"] = REFUSED
    went = []
    live_fixes.resume_then(page, page.sai, "h1", "one", lambda: went.append(1), "Add", "It is paused.")
    assert [action for action, _ in page.asked] == ["canary-resume"]
    assert resumes(page) == [("h1", "resume", "one"), ("h1", "canaries", "resume", "--", "codex-one")] and went == [1]
