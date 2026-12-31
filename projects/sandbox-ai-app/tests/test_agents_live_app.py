"""Agents ▸ on the Sessions page and in a terminal tab's menu, offscreen (agents_live_view.py): Add agent… (in this
sandbox, with a restart, as a helper), Make it a team…, Add member…, Remove member… against a stand-in for sandbox-ai
that records what it was asked (backend.host_run): every widening asked first, every terminal opened with the words
sandbox-ai gave, its refusals shown as it said them. Nothing reaches a host, nothing starts."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import agents_live_view, backend, widgets  # noqa: E402

from test_live_mcp_ui import at_once, page_on, ran, sai, ui  # noqa: E402,F401 - shared fixtures
from test_projects import env, project, window  # noqa: E402,F401 - shared fixtures

AGENT_KEYS = ["agents-add", "agents-team", "agents-member-add", "agents-member-remove"]
TEXTS = ["Add agent…", "Make it a team…", "Add member…", "Remove member…", "Swap agent…"]


@pytest.fixture(autouse=True)
def answered_here(request, monkeypatch):
    """agents_live_view's questions and background calls as the ui fixture has the page's (asked recorded, at once)."""
    if "ui" in request.fixturenames:
        module = request.getfixturevalue("ui")
        monkeypatch.setattr(agents_live_view, "ask_first", module.ask_first)
        monkeypatch.setattr(agents_live_view, "background", at_once)


def session(state="running"):
    return backend.Instance("session", "session:api", "api", run="claude-1", session="api", state=state,
                            agent="claude", record={"mcp_servers": []})


def listed(team=None, live=("codex", "opencode"), restart=("hermes", "qwen")):
    return {"ok": True, "start": "api", "state": "running", "host_agent": "claude",
            "agents": [{"agent": "claude", "kind": "lead", "how": "start", "state": "running",
                        "terminal": ["attach", "api"]}],
            "team": team, "can": {"companion_live": list(live), "companion_restart": list(restart),
                                  "helper": ["codex", "qwen"], "team": team is None,
                                  "why": {agent: f"{agent}: a read-only configuration of its own" for agent in restart}}}


def answer(data, status=0):
    return lambda host, args: (status, json.dumps(data), "")


def opened(page, monkeypatch):
    found = []
    monkeypatch.setattr(page, "terminal", lambda argv, title, **kw: found.append((argv, title)))
    return found


def chosen(monkeypatch, cls, setup):
    def run(dialog):
        setup(dialog)
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(cls, "exec", run)


def test_one_submenu_agents_on_the_page_and_in_the_tabs_menu(window):  # noqa: F811
    instance = backend.Instance("session", "local:web", "web", run="claude-abc", state="running", agent="claude",
                                session="web")
    window.sandboxes.instances[instance.key] = instance
    window.sandboxes.show_instances()
    groups = [entry for entry in window.sandboxes.table_menu_entries() if isinstance(entry, widgets.MenuGroup)]
    agents = [group for group in groups if group.title == "Agents"]
    assert len(agents) == 1 and [widgets.button_text(b) for b in agents[0].entries] == TEXTS
    menu = window.run_menu_for(window, instance)  # a terminal tab's "While it runs"
    sub = {action.text(): action.menu() for action in menu.actions() if action.menu() is not None}
    assert [action.text() for action in sub["Agents"].actions()] == TEXTS


def test_the_buttons_follow_a_running_session(ui, sai, monkeypatch):
    page = page_on(ui, sai, monkeypatch, session())
    page.update_buttons()
    assert all(page.run_named[key].isEnabled() for key in AGENT_KEYS)
    page = page_on(ui, sai, monkeypatch, session("stopped"))
    page.update_buttons()
    # (round 3, A5: a stopped session's buttons stay pressable - marked, a click asks once, resumes it and goes on;
    # before: greyed with "Not while its state is stopped.")
    assert all(page.run_named[key].isEnabled() and page.run_named[key].property("fix") == "true"
               for key in AGENT_KEYS)
    assert widgets.fix_of(page.run_named["agents-add"]) is not None
    assert "Not while its state is stopped." in page.run_named["agents-add"].toolTip()


def test_add_a_companion_said_first_then_its_terminal(ui, sai, monkeypatch):
    page = page_on(ui, sai, monkeypatch, session())
    terminals = opened(page, monkeypatch)
    sai.answers[("agents", "list")] = answer(listed())

    def add(host, args):
        if "--dry-run" in args:
            return 0, json.dumps({"ok": True, "dry_run": True, "would": "live", "opened": ["api.openai.com"]}), ""
        return 0, json.dumps({"ok": True, "added": "live", "agent": "codex", "message": "Codex joined api.",
                              "terminal": ["attach", "api", "--agent", "codex"]}), ""
    sai.answers[("agents", "add")] = add
    seen = []

    def pick(dialog):
        seen.append({dialog.agent.itemData(i) for i in range(dialog.agent.count())})
        dialog.agent.setCurrentIndex(dialog.agent.findData("codex"))
        seen.append(dialog.note.text())
    chosen(monkeypatch, agents_live_view.AddAgentDialog, pick)
    page.agents.add_agent(session())
    assert "claude" not in seen[0] and "codex" in seen[0] and "joins this sandbox now" in seen[1]
    assert ran(sai, "local", "agents", "add") == ("local", "agents", "add", "--json", "--", "api", "codex")
    assert ("local", "agents", "add", "--dry-run", "--json", "--", "api", "codex") in sai.asked
    assert [action for action, *_ in ui.asked] == ["agents-add"]
    assert "api.openai.com" in ui.asked[0][1], "the hosts it opens are said before"
    assert terminals[0][0][-5:] == ["attach", "--agent", "codex", "--", "api"]
    # Declined: it does not join.
    sai.asked.clear()
    ui.answer_yes = False
    page.agents.add_agent(session())
    assert ran(sai, "local", "agents", "add", "--json") is None


def test_one_that_needs_a_restart_is_restarted_only_on_your_word(ui, sai, monkeypatch):
    page = page_on(ui, sai, monkeypatch, session())
    terminals = opened(page, monkeypatch)
    sai.answers[("agents", "list")] = answer(listed())
    seen = []

    def pick(dialog):
        dialog.agent.setCurrentIndex(dialog.agent.findData("hermes"))
        seen.append(dialog.note.text())
    chosen(monkeypatch, agents_live_view.AddAgentDialog, pick)
    page.agents.add_agent(session())
    assert "only with a restart" in seen[0] and "read-only configuration" in seen[0]
    assert [action for action, *_ in ui.asked] == ["start-restart"]
    assert terminals[0][0][-6:] == ["agents", "add", "--restart", "--", "api", "hermes"]
    assert ran(sai, "local", "agents", "add") is None, "nothing joins live"


def test_a_helper_in_a_sandbox_of_its_own(ui, sai, monkeypatch):
    page = page_on(ui, sai, monkeypatch, session())
    terminals = opened(page, monkeypatch)
    sai.answers[("agents", "list")] = answer(listed())
    sai.answers[("agents", "add")] = answer({"ok": True, "kind": "helper", "message": "api reaches the helper.",
                                             "terminal": ["activity", "--session", "api", "--follow", "--kind",
                                                          "mcp"]})

    def pick(dialog):
        dialog.agent.setCurrentIndex(dialog.agent.findData("qwen"))
        dialog.helper.setChecked(True)
    chosen(monkeypatch, agents_live_view.AddAgentDialog, pick)
    page.agents.add_agent(session())
    assert ran(sai, "local", "agents", "add") == ("local", "agents", "add", "--helper", "--json", "--", "api", "qwen")
    assert terminals[0][0][-6:] == ["activity", "--session", "api", "--follow", "--kind", "mcp"]


def test_a_refusal_is_said_as_sandbox_ai_said_it(ui, sai, monkeypatch):
    page = page_on(ui, sai, monkeypatch, session())
    sai.answers[("agents", "list")] = answer({"ok": False, "code": "too-old",
                                              "error": "api was started by a version that cannot ..."}, 1)
    page.agents.add_agent(session())
    assert any("cannot ..." in text for _, text, _ in widgets.SHOWN)
    with pytest.raises(backend.AgentsRefused) as caught:
        sai.agents_list("local", "api")
    assert caught.value.code == "too-old"
    # A host whose sandbox-ai has no such command: "update it".
    sai.answers[("agents", "list")] = lambda host, args: (2, "", "sandbox-ai: unknown command 'agents'; see ...")
    with pytest.raises(backend.HostTooOld):
        sai.agents_list("ct1", "api")


def test_make_it_a_team_then_add_and_remove_a_member(ui, sai, monkeypatch):
    page = page_on(ui, sai, monkeypatch, session())
    terminals = opened(page, monkeypatch)
    sai.answers[("team", "from-session")] = answer({"ok": True, "team": "api", "prompt": "You lead the team api of "
                                                                                      "sandbox-ai now."})
    page.agents.make_team(session())
    assert ran(sai, "local", "team", "from-session") == ("local", "team", "from-session", "--json", "--", "api")
    assert any("You lead the team api" in text for _, text, _ in widgets.SHOWN)  # (in the message's text: 0.2.40)
    team = {"name": "api", "role": "lead", "members": ["claude"], "sessions": {"claude": "api"},
            "live_members": True}
    sai.answers[("agents", "list")] = answer(listed(team))

    def add(host, args):
        if "--dry-run" in args:
            return 0, json.dumps({"ok": True, "dry_run": True, "session": "api-codex", "logins": [],
                                  "notes": ["note: the members' security modes differ (claude: high, codex: lax)"]}), ""
        return 0, json.dumps({"ok": True, "started": True, "session": "api-codex",
                              "terminal": ["attach", "api-codex"]}), ""
    sai.answers[("team", "add-member")] = add

    def pick(dialog):
        dialog.agent.setCurrentIndex(dialog.agent.findData("codex"))
        dialog.role.setText("writes the tests")
        dialog.mode.setCurrentIndex(dialog.mode.findData("lax"))
    chosen(monkeypatch, agents_live_view.MemberDialog, pick)
    page.agents.add_member(session())
    assert ran(sai, "local", "team", "add-member") == (
        "local", "team", "add-member", "--role", "writes the tests", "--mode", "lax", "--no-login-question", "--json",
        "--", "api", "codex")
    assert [action for action, *_ in ui.asked][-1] == "team-member-add"
    assert terminals[-1][0][-3:] == ["attach", "--", "api-codex"]
    team["members"] = ["claude", "codex"]
    sai.answers[("agents", "list")] = answer(listed(team))
    sai.answers[("team", "remove-member")] = answer({"ok": True, "message": "api-codex left team api"})
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "codex")
    page.agents.remove_member(session())
    assert ran(sai, "local", "team", "remove-member") == ("local", "team", "remove-member", "--json", "--", "api",
                                                          "codex")
    assert [action for action, *_ in ui.asked][-1] == "team-member-remove"


def test_add_member_makes_the_session_a_team_first_and_goes_on(ui, sai, monkeypatch):
    """Dead-end audit r2, A16: "{start} leads no team: Agents › Make it a team… first." [OK] - now Make it a team is
    asked and done here, then the member is chosen. Remove member… of a start without a team still says so."""
    page = page_on(ui, sai, monkeypatch, session())
    team = {"name": "api", "role": "lead", "members": ["claude"], "sessions": {"claude": "api"}, "live_members": True}
    sai.answers[("agents", "list")] = answer(listed())

    def made(host, args):
        sai.answers[("agents", "list")] = answer(listed(team))
        return 0, json.dumps({"ok": True, "team": "api", "prompt": "You lead the team api."}), ""
    sai.answers[("team", "from-session")] = made
    chosen_for = []
    monkeypatch.setattr(page.agents, "choose_member", lambda host, start, team: chosen_for.append((host, start,
                                                                                                    team["name"])))
    page.agents.add_member(session())
    assert ran(sai, "local", "team", "from-session") is not None
    assert [action for action, *_ in ui.asked][-1] == "team-from-session"
    assert chosen_for == [("local", "api", "api")], "the member is chosen right after"
    assert not any("leads no team" in text for _, text, _ in widgets.SHOWN)
    sai.answers[("agents", "list")] = answer(listed())
    page.agents.remove_member(session())
    assert any("leads no team" in text for _, text, _ in widgets.SHOWN)


def test_swap_agent_asks_once_then_restarts_in_a_terminal(ui, sai, monkeypatch):
    """The user 2026-11-29: "feature erreichbar ueber sessions/terminals -> (haupt-) agenten austauschen, macht dann
    sicher neustart des projektes notwendig, aber wenn man mal claude durch codex ersetzen will": Swap agent… - its
    dry run said as one question (the restart first), then `agents swap START AGENT --yes` in a terminal tab."""
    page = page_on(ui, sai, monkeypatch, session())
    terminals = opened(page, monkeypatch)
    sai.answers[("agents", "swap")] = answer({"ok": True, "dry_run": True, "start": "api", "from": "claude",
                                              "agent": "codex", "state": "running", "back": False,
                                              "parked_options": ["--model", "opus"], "message": "x"})
    seen = []

    def pick(dialog):
        seen.append({dialog.agent.itemData(i) for i in range(dialog.agent.count())})
        dialog.agent.setCurrentIndex(dialog.agent.findData("codex"))
    chosen(monkeypatch, agents_live_view.SwapDialog, pick)
    page.agents.swap_agent(session())
    assert "claude" not in seen[0] and "codex" in seen[0], "every other agent"
    assert ("local", "agents", "swap", "--dry-run", "--json", "--", "api", "codex") in sai.asked
    ((action, text, accept),) = ui.asked
    assert action == "start-restart" and accept == "Swap to Codex"
    assert text.startswith("Codex takes the place of Claude Code in api: the session is stopped and started again")
    assert "gets a HOME of its own" in text and "Kept for Claude Code, not given to Codex: --model opus" in text
    assert terminals[0][0][-6:] == ["agents", "swap", "--yes", "--", "api", "codex"]
    assert terminals[0][1] == "Codex in api"
    # Declined: nothing runs.
    ui.asked.clear()
    ui.answer_yes = False
    terminals.clear()
    page.agents.swap_agent(session())
    assert terminals == []


def test_swap_agent_is_offered_for_a_stopped_session_too(ui, sai, monkeypatch):
    page = page_on(ui, sai, monkeypatch, session("stopped"))
    page.update_buttons()
    assert page.run_named["agents-swap"].isEnabled()
    # (round 3, A5: Add agent on a stopped session is no greyed button - marked, its click resumes and goes on)
    assert page.run_named["agents-add"].property("fix") == "true"


def test_a_companion_with_a_terminal_of_its_own_opens_it_from_its_row(ui, sai, monkeypatch):
    """The user 2026-11-29: several agents in one session, each used in a terminal of its own - on the Sessions page
    the agent's row below its start opens its terminal ("api: Codex")."""
    instance = backend.Instance("session", "session:api", "api", run="claude-1", session="api", state="running",
                                agent="claude", record={"mcp_servers": [], "companions": ["codex", "qwen"],
                                                        "agent_tabs": ["codex"]})
    page = page_on(ui, sai, monkeypatch, instance)
    terminals = opened(page, monkeypatch)
    monkeypatch.setattr(page, "start_host", lambda i: ("local", "api"))
    assert page.companion_terminal_why(instance, "codex") is None
    assert "no terminal of its own" in page.companion_terminal_why(instance, "qwen")
    page.open_companion_terminal(instance, "codex")
    assert terminals[0][0][-5:] == ["attach", "--agent", "codex", "--", "api"] and terminals[0][1] == "api: Codex"


def test_the_backend_takes_only_an_agents_own_terminal_words(sai):
    assert sai.agent_terminal_argv("local", ["attach", "api"])[-2:] == ["--", "api"]
    for words in (["shell", "api"], ["attach", "--rm", "api"], ["attach", "api", "--agent", "evil"],
                  ["activity", "--session", "-x", "--follow", "--kind", "mcp"], ["resume", "api"]):
        with pytest.raises(ValueError):
            sai.agent_terminal_argv("local", words)
    with pytest.raises(ValueError):
        sai.agents_add("local", "--all", "codex")
    with pytest.raises(ValueError):
        sai.team_add_member("local", "api", "codex", own={"--allow-host": "x"})


def test_the_swap_question_says_the_companions_conversations_go_with_the_parked_home():
    """Review 2026-12-02 r3-10: the conversations of the companions are in the HOME that is parked: said in the one
    question before a swap, in every language of the catalog."""
    from sandbox_ai_app import i18n
    sentence = "The conversations of its companions are in that HOME and go with it."
    plan = {"state": "stopped", "back": False, "parked_options": []}
    assert sentence in agents_live_view.swap_question("api", "claude", "codex", plan)
    for language in ("de", "pl", "fi"):
        assert i18n.text_in(language, sentence) != sentence


RELEASED = {"start": "api", "setting": "ask", "items": [
    {"id": "host:cdn.example.net", "kind": "host", "value": "cdn.example.net", "source": "approval", "scope": "run",
     "option": ["--allow-host", "cdn.example.net"], "offered": True, "why": None}]}
KEPT = {"start": "api", "items": [{"id": "host:api.example.org", "kind": "host", "value": "api.example.org",
                                   "source": "approval", "option": ["--allow-host", "api.example.org"],
                                   "applied": False, "offered": True, "why": "started with --no-config"}]}


def asked_again_and_kept(sai, monkeypatch, again=(["host:cdn.example.net"], True), kept=True):
    """The restart's two questions (stop_keep.ask_again, ask_kept) answered so; what each was asked about."""
    from sandbox_ai_app import stop_keep
    sai.answers[("keep", "api", "--last-run")] = (0, json.dumps(RELEASED), "")
    sai.answers[("keep", "api", "--kept-always")] = (0, json.dumps(KEPT), "")
    seen = []
    monkeypatch.setattr(stop_keep, "ask_again", lambda parent, found, run=None, restart=False: seen.append(
        ("again", sorted(found), restart)) or (None if again is None else {key: again for key in found}))
    monkeypatch.setattr(stop_keep, "ask_kept", lambda parent, found, run=None, restart=False: seen.append(
        ("kept", sorted(found), restart)) or {(*key, "kept"): kept for key in found})
    return seen


def test_a_restart_with_an_agent_asks_what_was_released_and_kept_first(ui, sai, monkeypatch):
    """Review 2026-12-21 R2-2: as every restart, Add agent with a restart asks first (what the run released for the
    run, what you kept 'always' its start does not read) and hands the answers to `agents add --restart`."""
    page = page_on(ui, sai, monkeypatch, session())
    terminals = opened(page, monkeypatch)
    sai.answers[("agents", "list")] = answer(listed())
    seen = asked_again_and_kept(sai, monkeypatch)
    chosen(monkeypatch, agents_live_view.AddAgentDialog,
           lambda dialog: dialog.agent.setCurrentIndex(dialog.agent.findData("hermes")))
    page.agents.add_agent(session())
    assert seen == [("again", [("local", "api")], True), ("kept", [("local", "api")], True)]
    # exactly what the question showed (review r5 M1: "--again" released what the dialog never listed)
    assert terminals[0][0][-8:] == ["agents", "add", "--restart", "--again-only=host:cdn.example.net", "--take-kept",
                                    "--", "api", "hermes"]
    # Cancel at the question: nothing restarts.
    terminals.clear()
    asked_again_and_kept(sai, monkeypatch, again=None)
    page.agents.add_agent(session())
    assert terminals == []


def older_here(sai, monkeypatch):
    """This machine's sandbox-ai as 0.2.85: no answers of a restart with agents add|swap (bug class B2)."""
    monkeypatch.delattr(sai.module("hosts"), "RESTART_ANSWERS_SINCE", raising=False)
    monkeypatch.setattr(sai, "version", lambda: "0.2.85")


def test_on_an_older_sandbox_ai_the_restart_and_the_swap_run_as_before_and_its_terminal_asks(ui, sai, monkeypatch):
    """Coordinator 2026-12-21 (B2): `agents add --restart` and `agents swap` of 0.2.85 know none of the answer words -
    sent there, sandbox-ai refused the restart. Such a host gets the command as before, in its terminal tab, where
    that sandbox-ai asks its own questions; the app asks nothing and says briefly that the host is older."""
    from sandbox_ai_app import stop_keep
    page = page_on(ui, sai, monkeypatch, session())
    terminals = opened(page, monkeypatch)
    older_here(sai, monkeypatch)
    said = []
    monkeypatch.setattr(stop_keep, "short_notice", lambda parent, title, text, **kw: said.append(text))
    sai.answers[("agents", "list")] = answer(listed())
    seen = asked_again_and_kept(sai, monkeypatch)
    chosen(monkeypatch, agents_live_view.AddAgentDialog,
           lambda dialog: dialog.agent.setCurrentIndex(dialog.agent.findData("hermes")))
    page.agents.add_agent(session())
    assert seen == [] and terminals[0][0][-6:] == ["agents", "add", "--restart", "--", "api", "hermes"]
    sai.answers[("agents", "swap")] = answer({"ok": True, "dry_run": True, "start": "api", "from": "claude",
                                              "agent": "codex", "state": "running", "back": False,
                                              "parked_options": [], "message": "x"})
    chosen(monkeypatch, agents_live_view.SwapDialog,
           lambda dialog: dialog.agent.setCurrentIndex(dialog.agent.findData("codex")))
    page.agents.swap_agent(session())
    assert seen == [] and terminals[1][0][-6:] == ["agents", "swap", "--yes", "--", "api", "codex"]
    assert len(said) == 2 and all("0.2.85" in text for text in said), said


def test_a_swap_asks_what_was_released_and_kept_first(ui, sai, monkeypatch):
    page = page_on(ui, sai, monkeypatch, session())
    terminals = opened(page, monkeypatch)
    sai.answers[("agents", "swap")] = answer({"ok": True, "dry_run": True, "start": "api", "from": "claude",
                                              "agent": "codex", "state": "running", "back": False,
                                              "parked_options": [], "message": "x"})
    seen = asked_again_and_kept(sai, monkeypatch, again=([], False), kept=False)
    chosen(monkeypatch, agents_live_view.SwapDialog,
           lambda dialog: dialog.agent.setCurrentIndex(dialog.agent.findData("codex")))
    page.agents.swap_agent(session())
    assert [what for what, *_ in seen] == ["again", "kept"]
    assert terminals[0][0][-8:] == ["agents", "swap", "--yes", "--no-again", "--no-take-kept", "--", "api", "codex"]


@pytest.mark.parametrize("state", ["orphaned", "stopped"])
def test_a_companions_terminal_of_a_session_that_does_not_run_offers_its_way_on(ui, sai, monkeypatch, state):
    """Dead-end round R26: the agent's row below an orphaned (its supervisor gone) or a stopped session said "Only
    while the session runs." with nothing to press. Now an orphaned one offers its restart (the one restart
    question), a stopped kept one its resume (this page's Resume) - then its terminal."""
    from sandbox_ai_app import live_fixes, restart_question
    instance = backend.Instance("session", "session:api", "api", run="claude-1", session="api", state=state,
                                agent="claude", record={"mcp_servers": [], "companions": ["codex"],
                                                        "agent_tabs": ["codex"]})
    page = page_on(ui, sai, monkeypatch, instance)
    terminals = opened(page, monkeypatch)
    why = page.companion_terminal_why(instance, "codex")
    assert why and live_fixes.fix_for(page, why) is not None, why
    if state == "orphaned":
        monkeypatch.setattr(restart_question, "ask_first", lambda *a, **k: True)
        page.open_companion_terminal(instance, "codex")
        assert terminals and terminals[-1][0][-3:] == ["resume", "api", "--restart"], terminals
    else:
        resumed = []
        monkeypatch.setattr(page, "session", lambda action, i: resumed.append((action, i.name)))
        monkeypatch.setattr(widgets, "choose", lambda *a, **k: "do")
        page.open_companion_terminal(instance, "codex")
        assert resumed == [("resume", "api")], resumed
