"""Dead-end round R26 (app pages A, pass 3): what refused or stopped there now offers its way on in place.

- A Team part put on the board of a running start that cannot lead a team now (paused; a run of an older
  sandbox-ai): it said "paused, a member already, or started by an older sandbox-ai" with nothing to press. Now a
  paused one is resumed after one question and offered as a team again, an older run gets the one restart question
  (agents list's can.team_restart), anything else is said in the listing's own words (can.why_team).
- Sessions › Agents › Make it a team… refused by `team from-session --json` (a start paused meanwhile, an older run):
  the warning said "resume it (sandbox-ai resume NAME), then: sandbox-ai team from-session NAME". Now its refusal's
  resume or restart is offered and the team made after the resume.
Against the stand-in sandbox-ai of test_remote_parity (nothing starts, nothing reaches a host)."""
import os

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import agents_live_view, backend, i18n, restart_question, widgets  # noqa: E402
from test_board_agents_live import RUN, listed, live, ran, settle  # noqa: E402,F401 - the fixtures
from test_board_devices import board, no_cache  # noqa: E402,F401
from test_remote_parity import answer, asked, cleaned, env, sai, synchronous  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def restarts(monkeypatch):
    """The restart questions asked (restart_question's ask_first), answered yes."""
    asked_restart = []

    def ask_first(parent, action, title, text, accept, **_kw):
        asked_restart.append((action, title, text))
        return True
    monkeypatch.setattr(restart_question, "ask_first", ask_first)
    return asked_restart


def test_a_team_part_on_a_paused_start_resumes_it_and_offers_the_team(live, sai, qapp):
    page = live.on(data=listed(state="paused", can_team=False))
    widgets.SHOWN.clear()
    page.add_node("team")
    settle(qapp)
    asked_resume = [text for _title, text, _ in widgets.SHOWN if f"Resume {RUN}" in text]
    assert len(asked_resume) == 1 and f"{RUN} is paused: resume it first." in asked_resume[0], widgets.SHOWN
    assert ran(sai, "local", "resume") == [("resume", RUN)]
    assert len(ran(sai, "local", "agents", "list")) >= 2, "read again after the resume"
    # (still paused in this stand-in: said once, never asked in a loop)
    assert "cannot lead a team now" in page.notice.text() and len(ran(sai, "local", "resume")) == 1


def test_a_team_part_on_a_run_of_an_older_sandbox_ai_offers_its_restart(live, sai, qapp, restarts):
    data = listed(can_team=False)
    data["can"].update(why_team=f"{RUN} was started by an older sandbox-ai, which cannot lead a team while it runs",
                       team_restart=["resume", RUN, "--restart"])
    page = live.on(data=data)
    page.add_node("team")
    settle(qapp)
    assert [q[0] for q in restarts] == ["start-restart"] and "older sandbox-ai" in restarts[0][2], restarts
    assert page.started and page.started[-1][0][-3:] == ["resume", RUN, "--restart"], page.started
    assert not ran(sai, "local", "team")


def test_a_team_part_says_why_in_the_listings_words(live, sai, qapp):
    data = listed(can_team=False)
    data["can"]["why_team"] = f"{RUN} runs without a kept start, so nothing of it is kept for a team"
    page = live.on(data=data)
    page.add_node("team")
    settle(qapp)
    assert "runs without a kept start" in page.notice.text() and "for the next start" in page.notice.text()
    assert not ran(sai, "local", "team") and not page.started


def test_make_it_a_team_refused_as_paused_resumes_and_makes_it(live, sai, qapp):
    page = live.on(data=listed())
    answer(sai, ["team", "from-session", "--json", "--", RUN],
           {"ok": False, "code": "paused", "resume": RUN, "error": f"{RUN} is paused: a team is made of a running "
            f"start - resume it (sandbox-ai resume {RUN}), then: sandbox-ai team from-session {RUN}"}, host="local",
           status=1)
    widgets.SHOWN.clear()
    page.agents.make_team_now("local", RUN)
    settle(qapp)
    assert any(f"Resume {RUN}" in text for _title, text, _ in widgets.SHOWN), widgets.SHOWN
    assert ran(sai, "local", "resume") == [("resume", RUN)]
    assert len(ran(sai, "local", "team", "from-session")) == 2, "made again after the resume"
    assert [q[0] for q in live.questions] == ["team-from-session"], "asked once"


def test_make_it_a_team_refused_for_an_older_run_offers_the_restart(live, sai, qapp, restarts):
    page = live.on(data=listed())
    answer(sai, ["team", "from-session", "--json", "--", RUN],
           {"ok": False, "code": "too-old", "restart": ["resume", RUN, "--restart"],
            "error": f"{RUN} was started by an older sandbox-ai, which cannot lead a team while it runs"},
           host="local", status=1)
    page.agents.make_team_now("local", RUN)
    settle(qapp)
    assert [q[0] for q in restarts] == ["start-restart"], restarts
    assert page.started and page.started[-1][0][-3:] == ["resume", RUN, "--restart"], page.started


def test_the_new_texts_are_translated():
    for text in ("The Team part is for the next start: {start} cannot lead a team now: {why}",
                 "{start} cannot lead a team now: {why}", "Resume {start} and make it a team…",
                 "It is resumed on its host (asked first), then made the lead of a team",
                 "Only a restart lets it lead a team (asked first)",
                 "a member of a team already, or started by an older sandbox-ai.",
                 "{path} has a project file already: it is never overwritten.", "Open that project",
                 "{path} is this computer's, but the board starts on {host}: its folders and files are {host}'s.",
                 "Open it on this computer"):
        entry = i18n.TEXTS[text]
        assert entry["de"] and entry["de"] != text, text
        for language in ("fi", "pl"):
            assert i18n.table(language).get(text) not in (None, "", text), (text, language)

