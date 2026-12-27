"""Other agents in a run with its own LLM server, in the app (agents_live_view.py), offscreen against a stand-in for
sandbox-ai: a team's new member says what it takes from its lead (the way past Tor to the same server)."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import agents_live_view, backend, i18n  # noqa: E402

from test_agents_live_app import answered_here, chosen, listed, session  # noqa: E402,F401 - shared fixtures
from test_live_mcp_ui import ran, sai, ui, page_on  # noqa: E402,F401 - shared fixtures


def test_a_new_member_says_what_it_takes_from_its_lead(ui, sai, monkeypatch):  # noqa: F811
    page = page_on(ui, sai, monkeypatch, session())
    team = {"name": "trr", "role": "lead", "members": ["opencode"], "sessions": {"opencode": "api"},
            "live_members": True}
    sai.answers[("agents", "list")] = lambda host, args: (0, json.dumps(listed(team)), "")
    inherited = ["--llm", "macbook", "--vpn-bypass-tcp", "192.168.50.20:1234"]
    sai.answers[("team", "add-member")] = lambda host, args: (0, json.dumps(
        {"ok": True, "dry_run": True, "session": "trr-codex", "logins": [], "inherited": inherited, "notes": []}
        if "--dry-run" in args else {"ok": True, "started": True, "session": "trr-codex"}), "")
    chosen(monkeypatch, agents_live_view.MemberDialog,
           lambda dialog: dialog.agent.setCurrentIndex(dialog.agent.findData("codex")))
    page.agents.add_member(session())
    details = ui.details_of["team-member-add"]  # (behind the question's Show Details: 2026-12-21, a wall of text)
    assert "It takes from its lead: --llm macbook --vpn-bypass-tcp 192.168.50.20:1234." in details
    assert "one more sandbox that can use it" in details
    assert ran(sai, "local", "team", "add-member")[-2:] == ("trr", "codex")


def test_codex_joining_a_team_with_sixty_mcp_servers_is_asked_in_one_short_line(ui, sai, monkeypatch):  # noqa: F811
    """User: the app's question for codex joining rosy-bear-tomato (its lead with ~60 MCP servers) was a wall of text -
    "Es übernimmt von seinem Leiter: --mcp hub-binwalk --mcp hub-capa ... --no-config. Sein Modell: its provider:
    api.openai.com, chatgpt.com, auth.openai.com. ..." - German with sandbox-ai's English in it. The question says in
    one short line what happens (and what it lacks: a login); what it takes from its lead and where its model runs
    are its details, all of it in the app's language."""
    page = page_on(ui, sai, monkeypatch, session())
    team = {"name": "rosy-bear-tomato", "role": "lead", "members": ["claude"], "sessions": {"claude": "api"},
            "live_members": True}
    sai.answers[("agents", "list")] = lambda host, args: (0, json.dumps(listed(team)), "")
    inherited = [word for index in range(60) for word in ("--mcp", f"server-{index:02d}")] + ["--no-config"]
    sai.answers[("team", "add-member")] = lambda host, args: (0, json.dumps(
        {"ok": True, "dry_run": True, "session": "rosy-bear-tomato-codex",
         "logins": [{"agent": "codex", "problem": "missing", "where": "host"}], "inherited": inherited,
         "where": "its provider: api.openai.com, chatgpt.com, auth.openai.com",
         "notes": ["sandbox-ai team: rosy-bear-tomato-codex takes from its lead api: " + " ".join(inherited),
                   "sandbox-ai team: rosy-bear-tomato-codex would start"]}
        if "--dry-run" in args else {"ok": True, "started": True, "session": "rosy-bear-tomato-codex"}), "")
    chosen(monkeypatch, agents_live_view.MemberDialog,
           lambda dialog: dialog.agent.setCurrentIndex(dialog.agent.findData("codex")))
    i18n.set_language("de")
    try:
        page.agents.add_member(session())
    finally:
        i18n.set_language("en")
    action, text, _accept = [entry for entry in ui.asked if entry[0] == "team-member-add"][-1]
    details = ui.details_of["team-member-add"] or ""
    assert "--mcp" not in text and "takes from its lead" not in text and len(text) < 300, text
    assert text.startswith("Codex kommt in das Team rosy-bear-tomato"), text
    assert "Er hat hier keine Anmeldung" in text, text
    assert "Es übernimmt von seinem Leiter: --mcp server-00" in details, details
    assert "its provider" not in details and "its provider" not in text, details
    assert "Sein Modell: sein eigener Anbieter (api.openai.com, chatgpt.com, auth.openai.com)." in details, details
    assert ran(sai, "local", "team", "add-member")[-2:] == ("rosy-bear-tomato", "codex")


def test_the_new_texts_are_in_every_language():
    for key in ("It takes from its lead: {options}.",
                "The same way past Tor to the same LLM server: no new destination, but one more sandbox that can use "
                "it."):
        assert set(i18n.TEXTS[key]) == {"en", "de"}
        for language in ("pl", "fi"):
            assert key in i18n.table(language), (language, key)


OFFER = {"server": "lm", "kind": "lmstudio", "model": "qwen3-coder", "models": ["qwen3-coder", "gemma-3"],
         "one_model": True, "helper": ["codex", "opencode", "qwen"], "vpn": "tor",
         "why": {"claude": "Claude Code cannot use lm: it speaks only the Anthropic Messages API"}}


def with_offer(offer=OFFER):
    found = listed()
    found["can"]["llm"] = dict(offer)
    found["can"]["helper"] = ["codex", "qwen", "claude"]
    return found


def test_add_agent_offers_the_servers_models_the_leads_first_and_says_why_one_cannot(ui):  # noqa: F811
    dialog = agents_live_view.AddAgentDialog(None, "api", with_offer())
    dialog.helper.setChecked(True)
    dialog.agent.setCurrentIndex(dialog.agent.findData("codex"))
    assert [dialog.model.itemData(i) for i in range(dialog.model.count())] == ["qwen3-coder", "gemma-3"]
    assert dialog.on_server.isChecked() and dialog.model_choice() == (None, False)
    assert "on the run's LLM server lm with qwen3-coder: no login, no provider's host" in dialog.note.text()
    dialog.model.setCurrentIndex(1)
    assert dialog.model_choice() == ("gemma-3", False)
    assert "LM Studio unloads qwen3-coder when gemma-3 loads" in dialog.note.text()
    dialog.agent.setCurrentIndex(dialog.agent.findData("claude"))
    assert not dialog.on_server.isEnabled() and dialog.own.isChecked() and dialog.model_choice() == (None, True)
    assert "Anthropic Messages API" in dialog.note.text() and "would use its own provider" in dialog.note.text()
    assert "Behind tor the provider is reached with your account's login" in dialog.note.text()


@pytest.mark.parametrize("model, provider, words", [
    ("gemma-3", False, ("--helper", "--model", "gemma-3", "--yes")),
    (None, True, ("--helper", "--provider", "--yes")),
    (None, False, ("--helper",))])
def test_a_helper_is_added_where_you_chose_its_model_to_run(ui, sai, monkeypatch, model, provider, words):  # noqa: F811
    page = page_on(ui, sai, monkeypatch, session())
    sai.answers[("agents", "add")] = lambda host, args: (0, json.dumps({"ok": True, "kind": "helper", "start": "api",
                                                                        "terminal": ["activity"]}), "")
    page.agents.join("local", "api", "codex", "helper", with_offer(), model=model, provider=provider,
                     said="the dialog's words")
    asked = ran(sai, "local", "agents", "add")
    assert asked[3:3 + len(words)] == words and asked[-2:] == ("api", "codex"), asked
    action, text, accept = [entry for entry in ui.asked if entry[0] == "agents-add"][-1]
    assert text == "the dialog's words"


def test_add_member_takes_what_team_add_member_takes(ui, sai, monkeypatch):  # noqa: F811
    page = page_on(ui, sai, monkeypatch, session())
    team = {"name": "trr", "role": "lead", "members": ["opencode"], "sessions": {"opencode": "api"},
            "live_members": True}
    sai.answers[("agents", "list")] = lambda host, args: (0, json.dumps(listed(team)), "")
    sai.answers[("team", "add-member")] = lambda host, args: (0, json.dumps(
        {"ok": True, "dry_run": True, "session": "trr-codex", "logins": [], "inherited": [],
         "where": "its provider: api.openai.com", "notes": []} if "--dry-run" in args else
        {"ok": True, "started": True, "session": "trr-codex"}), "")

    def pick(dialog):
        dialog.agent.setCurrentIndex(dialog.agent.findData("codex"))
        dialog.model.setText("gpt-x")
        dialog.vpn.setText("wg2")
        dialog.provider.setChecked(True)
    chosen(monkeypatch, agents_live_view.MemberDialog, pick)
    page.agents.add_member(session())
    asked = ran(sai, "local", "team", "add-member")
    assert "--model" in asked and "gpt-x" in asked and "--provider" in asked and "wg2" in asked, asked
    action, text, _accept = [entry for entry in ui.asked if entry[0] == "team-member-add"][-1]
    assert "Its model: its own provider (api.openai.com)." in ui.details_of["team-member-add"]
    assert "Your choice: it uses its own provider" in text


@pytest.mark.parametrize("asks", [True, False], ids=["its-dry-run-asks", "nothing-to-ask"])
def test_a_member_whose_dry_run_names_a_question_is_added_with_yes_after_the_apps_question(ui, sai, monkeypatch,  # noqa
                                                                                           asks):
    """team add-member's dry run says what the add asks first ("asks": another model on the lead's LM Studio, which
    unloads the lead's); the app's question shows it with the dry run's notes, and only then the add gets --yes."""
    page = page_on(ui, sai, monkeypatch, session())
    team = {"name": "trr", "role": "lead", "members": ["opencode"], "sessions": {"opencode": "api"},
            "live_members": True}
    sai.answers[("agents", "list")] = lambda host, args: (0, json.dumps(listed(team)), "")
    question = "Codex would use gemma-3 on lm (LM Studio), which holds qwen3-coder for opencode: LM Studio unloads"
    sai.answers[("team", "add-member")] = lambda host, args: (0, json.dumps(
        {"ok": True, "dry_run": True, "session": "trr-codex", "logins": [], "inherited": [],
         "asks": [{"text": question, "yes": "--yes"}] if asks else [],
         "notes": [f"sandbox-ai team: {question}. The add asks first (--yes answers yes)"] if asks else []}
        if "--dry-run" in args else {"ok": True, "started": True, "session": "trr-codex"}), "")
    chosen(monkeypatch, agents_live_view.MemberDialog,
           lambda dialog: dialog.agent.setCurrentIndex(dialog.agent.findData("codex")))
    page.agents.add_member(session())
    action, text, _accept = [entry for entry in ui.asked if entry[0] == "team-member-add"][-1]
    assert (question in text) == asks
    added = ran(sai, "local", "team", "add-member")
    assert ("--yes" in added) == asks and "--dry-run" not in added, added
