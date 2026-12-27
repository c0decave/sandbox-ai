"""A restart with another agent builds the team image first when its host lacks it (user 2026-12-21, three times:
"agents add rosy-bear-tomato opencode" -> "localhost/team-sandbox:latest: image not known -> sandbox-ai build claude",
nothing restarted; "so etwas muss spätestens dann von der App ausgeführt werden, wenn es gebraucht wird: soll Team
gebaut werden -> bauen").

Every way the app restarts a session with another agent - Agents › Add agent… (agents add … --restart), the
Operator's restart offer, the Board's live parts (resume … --restart --with) - looks at the team image of the lead and
all its agents on the session's host (as that host's own launcher names it: its fix plan) first. Missing: one short
question, and on yes the build and then the restart in the same terminal tab, the restart only after a build that
ended well (so hosts on 0.2.85, whose CLI does not build it, are covered too); a failed build leaves the session
running and says so. There: no question about it."""
import json
from types import SimpleNamespace

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import agents_live_view, backend, operator_window, restart_question, secret_copy, team_build  # noqa: E402

from test_agents_live_app import answer, chosen, listed, opened, session  # noqa: E402
from test_live_mcp_ui import at_once, page_on, sai, ui  # noqa: E402,F401 - shared fixtures

TEAM = "localhost/team-hermes-sandbox:latest"
MISSING = {"id": f"image:{TEAM}", "kind": "image", "name": TEAM,
           "missing": f"the image of claude ({TEAM}) is not built on this host", "title": "build it",
           "commands": [["sandbox-ai", "build", "team", "--with", "hermes"]], "command": "sandbox-ai build team --with hermes",
           "duration": "some minutes", "unsigned": False, "security": "", "terminal": False, "needed": True,
           "verdict": "offered", "why": ""}


@pytest.fixture(autouse=True)
def answered_here(request, monkeypatch):
    if "ui" in request.fixturenames:
        module = request.getfixturevalue("ui")
        monkeypatch.setattr(agents_live_view, "ask_first", module.ask_first)
        monkeypatch.setattr(agents_live_view, "background", at_once)
        monkeypatch.setattr(team_build, "ask_first", module.ask_first)
    monkeypatch.setattr(team_build, "background", at_once)


def plan(sai, fixes):
    """The host's `claude ... --fix-plan`: FIXES (the team image missing, or nothing)."""
    sai.answers[("claude",)] = lambda host, args: (0, json.dumps({"fixes": fixes, "questions": "all",
                                                                  "mode": "medium"}), "")


def script(argv):
    assert argv[:2] == ["sh", "-c"], argv
    return argv[2]


def test_add_agent_with_a_restart_builds_the_missing_team_image_first_in_the_same_tab(ui, sai, monkeypatch):
    page = page_on(ui, sai, monkeypatch, session())
    terminals = opened(page, monkeypatch)
    sai.answers[("agents", "list")] = answer(listed(restart=("hermes",)))
    plan(sai, [MISSING])
    chosen(monkeypatch, agents_live_view.AddAgentDialog,
           lambda dialog: dialog.agent.setCurrentIndex(dialog.agent.findData("hermes")))
    page.agents.add_agent(session())
    asked = [text for action, text, _ in ui.asked if action == "start-restart"]
    assert len(asked) == 2 and "team image" in asked[1] and TEAM in asked[1], ui.asked
    (argv, _title), = terminals
    text = script(argv)
    assert text.index("build team --with hermes") < text.index("agents add --restart -- api hermes"), text
    assert "||" in text and "exit" in text, "the restart only after a build that ended well"
    fix_plan = next(asked for asked in sai.asked if asked[-1] == "--fix-plan")
    assert fix_plan[1] == "claude" and "--with" in fix_plan and fix_plan[fix_plan.index("--with") + 1] == "hermes"


def test_add_agent_with_a_restart_asks_nothing_more_when_the_team_image_is_there(ui, sai, monkeypatch):
    page = page_on(ui, sai, monkeypatch, session())
    terminals = opened(page, monkeypatch)
    sai.answers[("agents", "list")] = answer(listed(restart=("hermes",)))
    plan(sai, [])
    chosen(monkeypatch, agents_live_view.AddAgentDialog,
           lambda dialog: dialog.agent.setCurrentIndex(dialog.agent.findData("hermes")))
    page.agents.add_agent(session())
    assert [action for action, *_ in ui.asked] == ["start-restart"]
    assert terminals[0][0][-6:] == ["agents", "add", "--restart", "--", "api", "hermes"]


def test_a_failed_build_leaves_the_session_running_and_says_so(sai):
    argv = team_build.chained(["sandbox-ai", "build", "team"], ["sandbox-ai", "agents", "add", "--restart"], "api")
    import subprocess
    done = subprocess.run(["sh", "-c", script(argv).replace("sandbox-ai build team", "false")
                           .replace("sandbox-ai agents add --restart", "echo RESTART-RAN")],
                          capture_output=True, text=True)
    assert done.returncode != 0 and "RESTART-RAN" not in done.stdout
    assert "api was not restarted" in done.stdout and "runs on" in done.stdout, done.stdout
    done = subprocess.run(["sh", "-c", script(argv).replace("sandbox-ai build team", "true")
                           .replace("sandbox-ai agents add --restart", "echo RESTART-RAN")],
                          capture_output=True, text=True)
    assert done.returncode == 0 and "RESTART-RAN" in done.stdout, "a build that ended well: the restart follows"


def test_the_operators_restart_offer_builds_the_team_image_first(sai, monkeypatch):
    plan(sai, [MISSING])
    tabs, asked = [], []
    monkeypatch.setattr(operator_window.widgets, "ask_first", lambda parent, action, title, text, accept, **kw:
                        asked.append(text) or True)
    monkeypatch.setattr(team_build, "ask_first", lambda parent, action, title, text, accept, **kw:
                        asked.append(text) or True)
    window = SimpleNamespace(instance=backend.Instance("session", "session:p1", "p1", run="claude-1", session="p1",
                                                       state="running", agent="claude"),
                             agents_source="api", sai=sai, host="local",
                             main=SimpleNamespace(in_terminal=lambda argv, title: tabs.append(argv)))
    why = ("Hermes cannot join p1 while it runs: the sandbox's image holds claude, not Hermes (a team image has it). "
           "A new start gives it: sandbox-ai resume p1 --restart --with hermes")
    operator_window.OperatorWindow.offer_restart(window, "hermes", why)
    assert len(asked) == 2 and TEAM in asked[1], asked
    text = script(tabs[0])
    assert text.index("build team --with hermes") < text.index("agents add p1 hermes --restart"), text


def test_the_boards_restart_with_another_agent_builds_the_team_image_first(sai, monkeypatch):
    plan(sai, [MISSING])
    sai.answers[("agents", "list")] = answer(listed())
    monkeypatch.setattr(secret_copy, "gate", lambda *args, **kwargs: False)
    asked, tabs = [], []
    ask = lambda parent, action, title, text, accept, **kw: asked.append(text) or True  # noqa: E731
    monkeypatch.setattr(team_build, "ask_first", ask)
    page = SimpleNamespace(terminal=lambda argv, title, **kw: tabs.append(argv))
    assert restart_question.offer_restart(page, sai, "local", "api", ["resume", "api", "--restart", "--with", "hermes"],
                                          ask=ask)
    assert len(asked) == 2 and TEAM in asked[1], asked
    text = script(tabs[0])
    assert text.index("build team --with hermes") < text.index("resume api --restart --with hermes"), text


def test_a_plain_restart_of_a_session_started_with_other_agents_builds_their_missing_team_image_first(sai,
                                                                                                       monkeypatch):
    """Restart (no agent added) of a session whose saved options hold --with: its start runs the team image too - the
    same check, the same one question, the build first in the same tab; there: nothing more is asked."""
    plan(sai, [MISSING])
    sai.answers[("agents", "list")] = answer(listed())
    sai.answers[("session", "options")] = (0, json.dumps({"session": "api", "state": "running",
                                                          "options": ["--workspace", "/srv/w", "--with", "hermes"]}), "")
    monkeypatch.setattr(secret_copy, "gate", lambda *args, **kwargs: False)
    asked, tabs = [], []
    ask = lambda parent, action, title, text, accept, **kw: asked.append(text) or True  # noqa: E731
    monkeypatch.setattr(team_build, "ask_first", ask)
    page = SimpleNamespace(terminal=lambda argv, title, **kw: tabs.append(argv))
    assert restart_question.restart_now(page, sai, "local", "api", ask=ask)
    assert len(asked) == 2 and TEAM in asked[1], asked
    text = script(tabs[0])
    assert text.index("build team --with hermes") < text.index("resume api --restart"), text
    fix_plan = next(asked for asked in sai.asked if asked[-1] == "--fix-plan")
    assert fix_plan[fix_plan.index("--with") + 1] == "hermes"
    # The image there: the restart as it was, one question.
    plan(sai, [])
    asked.clear()
    tabs.clear()
    assert restart_question.restart_now(page, sai, "local", "api", ask=ask)
    assert len(asked) == 1 and tabs[0][-3:] == ["resume", "api", "--restart"], (asked, tabs)
