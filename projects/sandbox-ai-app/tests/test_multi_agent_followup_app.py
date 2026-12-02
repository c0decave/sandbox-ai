"""Several agents, the follow-up of the two checks of 2026-11-28 in the app: an agent that cannot help now is greyed
with sandbox-ai's why (agents list's can.why_helper) in Add agent… and on the Board, the Operator's restart offer
follows its reason, a member's dry-run notes are the question's words."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import agents_live_view, board_agents_live, i18n  # noqa: E402

from test_multi_agent_matrix_app import WHY_IMAGE, offer  # noqa: E402

GOOSE = ("--helper goose: Goose has no login, so as a helper it reaches a model only with this start's --api-key "
         "HOST=NAME[=SECRET] (it gets this start's keys); add one, or take a helper with a login (claude, codex)")
LISTED = {"agents": [{"agent": "claude", "kind": "lead"}],
          "can": {"companion_live": ["opencode"], "companion_restart": ["codex"], "helper": ["codex", "opencode"],
                  "why": {"codex": WHY_IMAGE}, "why_helper": {"goose": GOOSE}}}


@pytest.fixture(params=["en", "de"])
def language(request):
    i18n.set_language(request.param)
    yield request.param
    i18n.set_language("en")


def test_add_agent_greys_a_helper_sandbox_ai_refuses_and_says_why(qapp, language):
    dialog = agents_live_view.AddAgentDialog(None, "p1", LISTED)
    dialog.helper.setChecked(True)
    dialog.agent.setCurrentIndex(dialog.agent.findData("goose"))
    assert not dialog.add.isEnabled() and "Goose has no login" in dialog.note.text()
    dialog.agent.setCurrentIndex(dialog.agent.findData("codex"))
    assert dialog.add.isEnabled() and "Goose" not in dialog.note.text()


def test_an_older_sandbox_ai_without_why_helper_offers_every_helper(qapp):
    listed = {**LISTED, "can": {key: value for key, value in LISTED["can"].items() if key != "why_helper"}}
    dialog = agents_live_view.AddAgentDialog(None, "p1", listed)
    dialog.helper.setChecked(True)
    dialog.agent.setCurrentIndex(dialog.agent.findData("goose"))
    assert dialog.add.isEnabled()  # (its add's dry run says it, before anything is asked)


def test_the_board_says_why_an_agent_cannot_help():
    listed = {"state": "running", "can": LISTED["can"]}
    assert "Goose has no login" in board_agents_live.why_not(listed, "p1", "goose", "helper")
    assert board_agents_live.why_not(listed, "p1", "codex", "helper") is None


@pytest.mark.parametrize("why", ["Codex cannot join p1 while it runs: rules hold for the agent's own tools in this "
                                 "run: Codex's rule hooks are read-only mounts, which only a start mounts. A new "
                                 "start gives it: sandbox-ai resume p1 --restart --with codex"])
def test_the_operators_restart_offer_for_rule_hooks_restarts_with_the_agent(monkeypatch, why):
    seen = offer(monkeypatch, why)
    assert "team image" not in seen["text"] + seen["accept"] and seen["accept"] == "Restart with it"
    assert "Restart it now with codex? The agent continues its conversation." in seen["text"]


def test_a_members_notes_are_said_without_the_launchers_would_start():
    notes = ["sandbox-ai team: the members' security modes differ on one workspace (claude: medium, codex: lax)",
             "sandbox-ai team: crew-codex would start", "note: --with goose: Goose has no login"]
    assert agents_live_view.member_notes(notes) == [
        "the members' security modes differ on one workspace (claude: medium, codex: lax)",
        "--with goose: Goose has no login"]
