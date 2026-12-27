"""Restart on the Sessions page (user 2026-11-30: "in Sitzung auch rechte Maustaste Option, eine bestimmte Sitzung neu
zu starten, sodass alles neu initialisiert wird"): a running or paused session started again as it is - its sandbox,
proxy, privacy check, MCP servers and services set up anew - `sandbox-ai resume NAME --restart` in a terminal tab on
its host, asked once; a button beside Resume with…, and in the right click."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")

from sandbox_ai_app import backend, button_icons, restart_question as RQ  # noqa: E402
from test_remote_parity import MADE, SESSION, answer, cleaned, env, sai, sandboxes, synchronous  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
RUN = "wild-dromouse"


@pytest.fixture
def asked(monkeypatch):
    questions, answers = [], []

    def ask_first(parent, action, title, text, accept, detail=None, details=None, reject=None):
        questions.append((action, text))
        return answers.pop(0) if answers else True
    monkeypatch.setattr(RQ, "ask_first", ask_first)
    # (a restart reads whether the host has the team image of its agents first: team_build, in the background; tested
    # in test_team_image_restart_app - at once here, and this session names no other agent)
    monkeypatch.setattr(RQ.team_build, "background", synchronous)
    return questions, answers


def test_restart_asks_once_and_restarts_the_session_as_it_is(sandboxes, asked, monkeypatch):
    page, _instance = sandboxes
    opened = []
    monkeypatch.setattr(page, "terminal", lambda argv, title, **kw: opened.append((argv, title)))
    page.update_buttons()
    assert page.restart_button.isEnabled(), page.restart_button.toolTip()
    assert page.restart_start() is True
    questions, _ = asked
    assert len(questions) == 1 and questions[0][0] == "start-restart"
    assert questions[0][1].startswith(f"Restart {RUN} now?") and "set up anew" in questions[0][1]
    assert "the agent continues its conversation" in questions[0][1]
    assert opened == [(["ssh", "-tt", "ct1", "sandbox-ai", "resume", RUN, "--restart"], f"restart: {RUN}")]


def test_restart_declined_does_nothing(sandboxes, asked, monkeypatch):
    page, _instance = sandboxes
    opened = []
    monkeypatch.setattr(page, "terminal", lambda argv, title, **kw: opened.append(argv))
    asked[1].append(False)
    page.update_buttons()
    assert page.restart_start() is False and opened == []


def test_restart_is_in_the_right_click_beside_resume_with(sandboxes):
    page, _instance = sandboxes
    entries = page.table_menu_entries()
    assert page.restart_button in entries
    assert entries.index(page.restart_button) == entries.index(page.resume_with_button) + 1


@pytest.mark.parametrize("state", ["stopped", "ended"])
def test_a_session_that_does_not_run_cannot_be_restarted(sandboxes, state):
    page, instance = sandboxes
    instance.state = state
    page.update_buttons()
    assert not page.restart_button.isEnabled() and page.restart_button.toolTip()


def test_restart_has_a_drawing_of_its_own():
    assert "restart" in button_icons.SVGS and button_icons.SVGS["restart"] != button_icons.SVGS["restart-with"]
