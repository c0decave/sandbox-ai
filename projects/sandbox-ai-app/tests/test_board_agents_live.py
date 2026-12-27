"""Agents and team members while the Board's project runs (the user: "Sessions right-click + buttons, terminal tab
menu, Board, CLI + web"; board_agents_live.py). A companion part (--with) and a helper part (--helper) stand for one
agent each and go to and from the command line as the options do; while a start of the board's project runs, adding
one offers it on that start now (`sandbox-ai agents add`), removing one offers to take it out (`agents remove`, asked
first), a Team part's member checked or unchecked offers `team add-member` / `team remove-member`, a Team part on a
plain session's board offers `team from-session`; what cannot be done says why, with the restart where that is the
way; the agents that run are marked on their parts. Against a stand-in for sandbox-ai on this machine and the host ct1
(SandboxAI.host_run records what it was asked and answers from a table): nothing reaches a host, nothing starts."""
import json
import os
import types

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QCheckBox, QPushButton  # noqa: E402

from sandbox_ai_app import agents_live_view, backend, board as B, board_agents_live as BAL, i18n, widgets  # noqa: E402
from test_remote_parity import MADE, SESSION, answer, asked, cleaned, env, sai, synchronous  # noqa: E402,F401
from test_board_devices import board, no_cache  # noqa: E402,F401 - the fixtures

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")
RUN = "wild-dromouse"
PROJECT = "/srv/work/project"


def listed(companions=(), helpers=(), team=None, live=("codex", "opencode"), restart=("hermes",), state="running",
           can_team=None, why=None):
    """`agents list RUN --json`'s answer: the lead claude, COMPANIONS ((agent, how)), HELPERS, TEAM."""
    agents = [{"agent": "claude", "kind": "lead", "how": "start", "state": state, "terminal": ["attach", RUN]}]
    agents += [{"agent": agent, "kind": "companion", "how": how, "state": "in-image" if how == "start" else "running",
                "terminal": None} for agent, how in companions]
    agents += [{"agent": agent, "kind": "helper", "how": "attached", "state": "running", "server": f"helper-{agent}-1",
                "terminal": ["activity", "--session", RUN, "--follow", "--kind", "mcp"]} for agent in helpers]
    reasons = {agent: f"{agent}: needs its read-only configuration" for agent in restart}
    reasons.update(why or {})
    return {"ok": True, "start": RUN, "state": state, "host_agent": "claude", "agents": agents, "team": team,
            "can": {"companion_live": list(live) if state == "running" else [],
                    "companion_restart": list(restart) if state == "running" else [],
                    "helper": [a for a in ("codex", "qwen") if a not in helpers] if state == "running" else [],
                    "team": (team is None) if can_team is None else can_team, "why": reasons}}


def team(members=("claude", "codex"), live_members=True):
    return {"name": "rev", "role": "lead", "members": list(members),
            "sessions": {m: RUN if m == "claude" else f"rev-{m}" for m in members}, "live_members": live_members}


@pytest.fixture
def live(board, sai, monkeypatch):
    """The board of PROJECT on HOST (this machine by default) while RUN runs it; every question recorded, answered
    yes (questions[...]: (action, title, text)); the terminals opened recorded (board.started)."""
    questions, state = [], types.SimpleNamespace(yes=True)

    def ask_first(parent, action, title, text, accept, detail=None, details=None, reject=None):
        questions.append((action, title, text))
        return state.yes
    for module in (agents_live_view, BAL):
        monkeypatch.setattr(module, "background", synchronous)
    monkeypatch.setattr(agents_live_view, "ask_first", ask_first)
    board.started = []
    monkeypatch.setattr(board, "terminal", lambda argv, title, **kw: board.started.append((argv, title)))
    monkeypatch.setattr(sai, "run_for", lambda path: RUN if path == PROJECT else None)

    def on(host="local", data=None):
        assert board.host_choice.choose(host)
        if host != "local":
            answer(sai, ["list", "--json"], [SESSION], host=host)
        if data is not None:
            answer(sai, ["agents", "list", "--json", "--", RUN], data, host=host)
        if board.board.first("workspace") is None:
            board.add_node("workspace", path=PROJECT)
        return board
    state.on, state.questions = on, questions
    return state


def settle(qapp):
    for _ in range(3):
        qapp.processEvents()


def ran(sai, host, *words):
    return [args for args in asked(sai, host) if args[:len(words)] == words]


def inspect_part(page, node):
    page.inspect_timer.stop()
    page.inspected = node.id
    page.inspect(page.board.node(node.id))


def buttons(page):
    return {b.text(): b for b in page.inspector_holder.findChildren(QPushButton) if b.isVisibleTo(page) or True}


def labels(page):
    return [label.text() for label in page.inspector_holder.findChildren(QtWidgets.QLabel)]


# -- the parts: --with and --helper, one part per agent, as the command line has them --

def test_companion_and_helper_parts_are_the_options_with_and_helper(sai):
    board = B.from_argv(sai, "claude", ["--with", "codex,hermes", "--helper", "qwen", "--with", "pi"])
    assert [(n.kind, n.props["agent"]) for n in board.nodes if n.kind in ("companion", "helper")] == [
        ("companion", "codex"), ("companion", "hermes"), ("companion", "pi"), ("helper", "qwen")]
    assert all(board.connected(n) for n in board.nodes), "connected to the agent: they count"
    argv = B.to_argv(sai, board)
    assert argv == ["--helper", "qwen", "--with", "codex", "--with", "hermes", "--with", "pi"]
    assert B.to_argv(sai, B.from_argv(sai, "claude", argv)) == argv, "a second trip changes nothing"
    assert B.project_document(sai, board)[0]["options"] == argv, "the project file holds them as options"
    assert board.first("companion").title() == "Companion agent: codex" and board.first("helper").key() == "helper:qwen"
    # One the board does not know stays an option of Other options, never dropped.
    odd = B.from_argv(sai, "claude", ["--with", "codex,nosuch"])
    assert odd.extra == ["--with", "nosuch"] and B.agent_parts(odd, "companion") == ["codex"]
    # Not connected: not part of the start.
    agent = board.first("agent")
    board.disconnect(agent.id, board.first("helper").id)
    assert "--helper" not in B.to_argv(sai, board)


def test_a_line_typed_keeps_the_parts_that_it_still_names(sai):
    board = B.from_argv(sai, "claude", ["--with", "codex", "--helper", "qwen"])
    codex = board.first("companion")
    changed = B.with_start(sai, board, "claude", ["--with", "codex", "--with", "opencode"])
    assert changed.node(codex.id).props == {"agent": "codex"}, "the same agent: the same part"
    assert B.agent_parts(changed, "companion") == ["codex", "opencode"] and not changed.of_kind("helper")
    assert B.to_argv(sai, changed) == ["--with", "codex", "--with", "opencode"]


def test_the_new_parts_are_added_with_an_agent_the_board_has_no_part_of(board):
    assert board.host_choice.choose("local")
    board.add_node("companion")
    board.add_node("companion")
    board.add_node("helper")
    assert B.agent_parts(board.board, "companion") == ["codex", "opencode"]
    assert B.agent_parts(board.board, "helper") == ["codex"]


# -- a companion part while the project runs --

def test_a_companion_dropped_while_the_project_runs_joins_it_now(live, sai, qapp):
    page = live.on(data=listed())

    def add(host, args):
        return 0, json.dumps({"ok": True, "added": "live", "agent": "codex", "message": "Codex joined.",
                              "terminal": ["attach", RUN, "--agent", "codex"]}), ""
    answer(sai, ["agents", "add", "--dry-run", "--json", "--", RUN, "codex"],
           {"ok": True, "dry_run": True, "would": "live", "opened": ["api.openai.com"]}, host="local")
    sai.answers[("local", ("agents", "add", "--json", "--", RUN, "codex"))] = add("local", ())
    widgets.SHOWN.clear()
    page.add_node("companion", agent="codex")
    settle(qapp)
    offer = next(text for title, text, _ in widgets.SHOWN if title == "Add agent")
    assert f"{RUN} runs this project now: add Codex to it too?" in offer
    assert ran(sai, "local", "agents", "add", "--json", "--", RUN, "codex"), "it joined"
    assert [q[0] for q in live.questions] == ["agents-add"] and "api.openai.com" in live.questions[0][2]
    assert page.started[0][0][-5:] == ["attach", "--agent", "codex", "--", RUN], "its terminal, as sandbox-ai said"
    assert "--with" in B.to_argv(page.sai, page.board), "Now and for the next start: the part stays"


def test_only_now_takes_the_part_off_the_board_again(live, sai, qapp, monkeypatch):
    page = live.on(data=listed())
    answer(sai, ["agents", "add", "--dry-run", "--json", "--", RUN, "codex"], {"ok": True, "opened": []},
           host="local")
    answer(sai, ["agents", "add", "--json", "--", RUN, "codex"], {"ok": True, "message": "joined"}, host="local")
    before = B.to_argv(page.sai, page.board)
    monkeypatch.setattr(widgets, "AUTO_CHOICE", "only")
    page.add_node("companion", agent="codex")
    settle(qapp)
    assert ran(sai, "local", "agents", "add", "--json")
    assert B.to_argv(page.sai, page.board) == before, "what Apply writes is as it was"


def test_only_for_the_next_start_asks_nothing_of_the_running_start(live, sai, qapp, monkeypatch):
    page = live.on(data=listed())
    monkeypatch.setattr(widgets, "AUTO_ANSWER", False)  # (the offer's Cancel: Only for the next start)
    page.add_node("companion", agent="codex")
    settle(qapp)
    assert not ran(sai, "local", "agents", "add") and not live.questions
    assert B.agent_parts(page.board, "companion") == ["codex"]


def test_nothing_is_offered_while_nothing_runs_the_project(live, sai, qapp, monkeypatch):
    page = live.on()
    monkeypatch.setattr(sai, "run_for", lambda path: None)
    widgets.SHOWN.clear()
    page.add_node("companion", agent="codex")
    settle(qapp)
    assert not ran(sai, "local", "agents") and not widgets.SHOWN


def test_a_companion_that_needs_a_restart_is_offered_with_it(live, sai, qapp):
    page = live.on(data=listed())
    widgets.SHOWN.clear()
    page.add_node("companion", agent="hermes")
    settle(qapp)
    offer = next(text for title, text, _ in widgets.SHOWN if title == "Add agent")
    assert "only with a restart" in offer and "needs its read-only configuration" in offer
    assert [q[0] for q in live.questions] == ["start-restart"]
    assert page.started[0][0][-6:] == ["agents", "add", "--restart", "--", RUN, "hermes"]
    assert not ran(sai, "local", "agents", "add"), "nothing joins live"


@pytest.mark.parametrize("data, said", [
    (listed(live=(), restart=(), why={"codex": "wild-dromouse is not a kept start: give it a name"}),
     "is not a kept start"),
])
def test_what_cannot_be_done_now_says_why(live, sai, qapp, data, said):
    page = live.on(data=data)
    page.add_node("companion", agent="codex")
    settle(qapp)
    assert said in page.notice.text() and "for the next start" in page.notice.text()
    assert not ran(sai, "local", "agents", "add") and not live.questions


def test_a_paused_start_is_resumed_after_one_question_and_what_it_can_take_is_read_again(live, sai, qapp):
    """Round 3 (audit A4): "{start} is paused: resume it first." was all the notice said (this test's first case
    codified it). Now the resume is asked once and done on its host, and the listing is read again; a start that is
    still paused then is said as before - never asked in a loop."""
    page = live.on(data=listed(state="paused"))
    page.add_node("companion", agent="codex")
    settle(qapp)
    asked_resume = [text for title, text, _ in widgets.SHOWN if "Resume wild-dromouse" in text]
    assert len(asked_resume) == 1 and f"{RUN} is paused: resume it first." in asked_resume[0]
    assert ran(sai, "local", "resume") == [("resume", RUN)]
    assert len(ran(sai, "local", "agents", "list")) >= 2, "read again after the resume"
    assert f"{RUN} is paused: resume it first." in page.notice.text(), "still paused there: said, not asked again"
    assert not ran(sai, "local", "agents", "add")


def test_removing_a_live_companion_is_asked_first(live, sai, qapp):
    page = live.on(data=listed(companions=[("codex", "live")]))
    part = page.board.add("companion", agent="codex")
    answer(sai, ["agents", "remove", "--json", "--", RUN, "codex"], {"ok": True, "message": "codex left"},
           host="local")
    live.yes = False
    page.remove_node(part.id)
    settle(qapp)
    assert [q[0] for q in live.questions] == ["agents-remove"], "asked first"
    assert "off the Board" in live.questions[0][2] and "its terminal ends" in live.questions[0][2]
    assert not ran(sai, "local", "agents", "remove"), "declined: it runs on"
    page.undo.undo()
    live.yes, live.questions[:] = True, []
    page.remove_node(page.board.first("companion").id)
    settle(qapp)
    assert ran(sai, "local", "agents", "remove", "--json", "--", RUN, "codex")


def test_a_companion_given_at_the_start_goes_only_with_a_restart(live, sai, qapp):
    page = live.on(data=listed(companions=[("codex", "start")]))
    part = page.board.add("companion", agent="codex")
    page.remove_node(part.id)
    settle(qapp)
    assert [q[0] for q in live.questions] == ["start-restart"] and "only a restart takes it out" in \
        live.questions[0][2]
    assert page.started[0][0][-6:] == ["resume", "--restart", "--drop-option", "with=codex", "--", RUN]
    assert not ran(sai, "local", "agents", "remove")


# -- a helper part --

def test_a_helper_part_added_and_removed_on_the_running_start(live, sai, qapp):
    page = live.on(data=listed())
    answer(sai, ["agents", "add", "--helper", "--dry-run", "--json", "--", RUN, "qwen"],
           {"ok": True, "dry_run": True, "would": "live", "kind": "helper"}, host="local")  # (its checks first)
    answer(sai, ["agents", "add", "--helper", "--json", "--", RUN, "qwen"],
           {"ok": True, "kind": "helper", "message": "the helper runs"}, host="local")
    page.add_node("helper", agent="qwen")
    settle(qapp)
    assert ran(sai, "local", "agents", "add", "--helper", "--json", "--", RUN, "qwen")
    assert [q[0] for q in live.questions] == ["agents-add"]
    answer(sai, ["agents", "list", "--json", "--", RUN], listed(helpers=["qwen"]), host="local")
    answer(sai, ["agents", "remove", "--helper", "--json", "--", RUN, "qwen"], {"ok": True, "message": "gone"},
           host="local")
    live.questions[:] = []
    page.remove_node(page.board.first("helper").id)
    settle(qapp)
    assert [q[0] for q in live.questions] == ["agents-remove"] and "its sandbox ends" in live.questions[0][2]
    assert ran(sai, "local", "agents", "remove", "--helper", "--json", "--", RUN, "qwen")


# -- what runs, on its parts --

def test_the_agents_that_run_are_marked_and_one_without_a_part_is_offered(live, sai, qapp):
    page = live.on(data=listed(companions=[("codex", "live"), ("opencode", "live")]))
    codex = page.board.add("companion", agent="codex")
    page.rebuild()
    page.look_up_live_agents()
    assert "● live" in page.items[codex.id].toolTip()
    agent = page.board.first("agent")
    assert "+1 live, not on the Board" in page.items[agent.id].toolTip()
    inspect_part(page, agent)
    assert any("OpenCode runs in wild-dromouse now and has no part on the Board." in t for t in labels(page))
    before = len(live.questions)
    buttons(page)["On the Board too"].click()
    assert B.agent_parts(page.board, "companion") == ["codex", "opencode"], "put there on the human's word"
    settle(qapp)
    assert len(live.questions) == before and not ran(sai, "local", "agents", "add"), "and nothing done live"


def test_a_live_action_from_the_properties_leaves_the_board_as_it_is(live, sai, qapp):
    page = live.on(data=listed())
    part = page.board.add("companion", agent="opencode")
    state = page.board.state()
    answer(sai, ["agents", "add", "--dry-run", "--json", "--", RUN, "opencode"], {"ok": True, "opened": []},
           host="local")
    answer(sai, ["agents", "add", "--json", "--", RUN, "opencode"], {"ok": True, "message": "joined"}, host="local")
    inspect_part(page, part)
    assert any(f"Live: {RUN} runs this project now." in t for t in labels(page))
    buttons(page)[f"Add to {RUN} now…"].click()
    assert ran(sai, "local", "agents", "add", "--json", "--", RUN, "opencode")
    assert page.board.state() == state, "what Apply writes did not change"


# -- the Team part --

def team_on(page, members=("claude", "codex"), **props):
    return page.board.add("team", name="rev", lead="claude", members=list(members), **props)


def test_a_member_checked_on_a_running_team_joins_it(live, sai, qapp):
    page = live.on(data=listed(team=team()))
    node = team_on(page, roles={"qwen": "writes the tests"}, modes={"qwen": "high"})
    answer(sai, ["team", "add-member", "--role", "writes the tests", "--mode", "high", "--dry-run",
                 "--no-login-question", "--json", "--", "rev", "qwen"],
           {"ok": True, "dry_run": True, "session": "rev-qwen", "logins": []}, host="local")
    answer(sai, ["team", "add-member", "--role", "writes the tests", "--mode", "high", "--no-login-question",
                 "--json", "--", "rev", "qwen"],
           {"ok": True, "session": "rev-qwen", "terminal": ["attach", "rev-qwen"]}, host="local")
    page.set_prop(node.id, "members", ["claude", "codex", "qwen"])
    settle(qapp)
    assert [q[0] for q in live.questions] == ["team-member-add"]
    assert ran(sai, "local", "team", "add-member", "--role", "writes the tests", "--mode", "high",
               "--no-login-question")
    assert page.started[-1][0][-3:] == ["attach", "--", "rev-qwen"]


def test_a_member_unchecked_leaves_the_running_team_asked_first(live, sai, qapp):
    page = live.on(data=listed(team=team()))
    node = team_on(page)
    answer(sai, ["team", "remove-member", "--json", "--", "rev", "codex"], {"ok": True, "message": "left"},
           host="local")
    page.set_prop(node.id, "members", ["claude"])
    settle(qapp)
    action, _, text = live.questions[-1]
    assert action == "team-member-remove"
    # (round 4: no command to copy in the question - where it is deleted, by name)
    assert "Its session rev-codex and its HOME are kept, stopped: Delete… on the Sessions page deletes them." in text
    assert "sandbox-ai delete" not in text
    assert ran(sai, "local", "team", "remove-member", "--json", "--", "rev", "codex")


def test_a_team_started_by_an_older_sandbox_ai_keeps_its_members(live, sai, qapp):
    page = live.on(data=listed(team=team(live_members=False)))
    node = team_on(page)
    page.set_prop(node.id, "members", ["claude", "codex", "qwen"])
    settle(qapp)
    assert "its members are fixed" in page.notice.text() and not ran(sai, "local", "team")


def test_a_team_part_on_a_plain_sessions_board_makes_it_a_team(live, sai, qapp):
    page = live.on(data=listed())
    answer(sai, ["team", "from-session", "--json", "--", RUN], {"ok": True, "team": "wild-dromouse",
                                                               "prompt": "You lead the team."}, host="local")
    page.add_node("team")
    settle(qapp)
    assert [q[0] for q in live.questions] == ["team-from-session"]
    assert ran(sai, "local", "team", "from-session", "--json", "--", RUN)
    assert any("You lead the team." in text for _, text, _ in widgets.SHOWN)  # (in the message's text: 0.2.40)


def test_the_team_parts_properties_say_what_runs(live, sai, qapp):
    page = live.on(data=listed(team=team(("claude", "codex", "goose"))))
    node = team_on(page, members=("claude", "codex", "qwen"))
    inspect_part(page, node)
    assert any("● Team rev runs now: claude, codex, goose." in t for t in labels(page))
    found = buttons(page)
    assert "Add Qwen Code to the team now…" in found and "Goose: on the Board too" in found
    found["Goose: on the Board too"].click()
    assert "goose" in B.team_members(page.board.node(node.id).props)
    assert not ran(sai, "local", "team", "add-member") and not ran(sai, "local", "team", "remove-member")


# -- another host --

def test_the_board_of_a_project_on_a_host_acts_on_that_hosts_start(live, sai, qapp):
    page = live.on("ct1", data=listed())
    answer(sai, ["agents", "add", "--dry-run", "--json", "--", RUN, "codex"], {"ok": True, "opened": []}, host="ct1")
    answer(sai, ["agents", "add", "--json", "--", RUN, "codex"],
           {"ok": True, "message": "joined", "terminal": ["attach", RUN, "--agent", "codex"]}, host="ct1")
    widgets.SHOWN.clear()
    page.add_node("companion", agent="codex")
    settle(qapp)
    assert ran(sai, "ct1", "agents", "add", "--json", "--", RUN, "codex")
    assert next(text for title, text, _ in widgets.SHOWN if title == "Add agent").startswith("On ct1: ")
    assert page.started[0][1].startswith("ct1: ") and page.started[0][0][:2] == ["ssh", "-tt"]
    assert not [entry for entry in sai.asked if entry[0] == "local"], "never this machine's runs"


def test_an_older_sandbox_ai_on_the_host_is_said(live, sai, qapp):
    page = live.on("ct1")
    answer(sai, ["agents", "list", "--json", "--", RUN], "", host="ct1", status=2,
           err="sandbox-ai: unknown command 'agents'; see sandbox-ai --help")
    widgets.SHOWN.clear()
    page.add_node("companion", agent="codex")
    settle(qapp)
    # (0.2.87: the words name no update to copy any more - and the Board's note is in the log only: the same words are
    # a warning whose box has "Update sandbox-ai on ct1" beside OK - update_offer.box_button asks too_old_said)
    assert "ct1" in page.notice.text() and "newer version" in page.notice.text()
    shown = [text for _title, text, _details in widgets.SHOWN if "wild-dromouse was not asked" in text]
    assert len(shown) == 1 and backend.too_old_said(shown[0]) == ("ct1", True), widgets.SHOWN
    assert not ran(sai, "ct1", "agents", "add")


# -- nothing slow on the GUI thread; the texts --

def test_the_running_start_is_read_in_the_background_only(live, sai, monkeypatch):
    page = live.on(data=listed())
    handed = []
    monkeypatch.setattr(BAL, "background", lambda function, *a, done, **kw: handed.append(function))
    before = len(sai.asked)
    page.look_up_live_agents()
    assert len(handed) == 1 and len(sai.asked) == before, "nothing asked on the GUI thread"


def test_the_new_texts_are_german_too():
    for text in ("Companion agent", "Helper agent", "Now and for the next start", "Only now",
                 "Only for the next start", "{start} runs this project now: add {agent} to it too?",
                 "{start} is paused: resume it first.", "On the Board too", "● live",
                 "{agent} leaves {start} now: its terminal ends. The hosts opened for it stay open until the run ends.",
                 "Make it a team now…"):
        assert i18n.TEXTS[text]["de"] and i18n.TEXTS[text]["de"] != text, text
