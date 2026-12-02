"""The operator window's agents (operator_agents.py): the one adapter over sandbox-ai's live-agents API (agents-live)
and its stand-in - who works in one sandbox, how a task reaches each, and the backend calls that add a companion or a
helper, make the session a team and add or remove a member. No Qt."""
import json
import sys
from pathlib import Path

import pytest

from sandbox_ai_app import backend, operator_agents as OA

ROOT = Path(__file__).resolve().parents[3]


def instance(name="web", run="claude-abc", host="local", agent="claude", kind="session", state="running", **record):
    return backend.Instance(kind, f"{host}:{name}", name, run=run, session=name if kind == "session" else None,
                            agent=agent, state=state, host=host, record=record)


class FakeSai:
    """host_run answers from ANSWERS: {words tuple prefix: (status, out, err)}; every call recorded."""

    def __init__(self, answers=None):
        self.answers, self.calls = dict(answers or {}), []

    def host_run(self, host, *args, timeout=120, input=None):
        self.calls.append((host, list(args), input))
        for prefix, answer in sorted(self.answers.items(), key=lambda item: -len(item[0])):
            if tuple(args[:len(prefix)]) == prefix:
                return answer
        return 2, "", "sandbox-ai: error: argument COMMAND: invalid choice: 'companion'"


def test_the_agents_are_backends():
    assert OA.AGENTS == backend.AGENTS


def test_the_stand_in_lists_the_lead_its_companions_helpers_and_members():
    lead = instance(companions=["codex", "qwen"], teams=["crew"])
    helper = instance("helper-goose-1a2b3c4d", run="goose-h1", agent="goose", kind="run", helper_of="claude-abc")
    member = instance("crew-codex", run="codex-m1", agent="codex", lead="web")
    other = instance("elsewhere", run="pi-x", agent="pi")
    remote_twin = instance("crew-pi", run="pi-r", agent="pi", host="lab", lead="web")
    found = OA.stand_in(lead, [lead, helper, member, other, remote_twin])
    assert [(a.kind, a.agent, a.name) for a in found] == [
        ("lead", "claude", "web"), ("companion", "codex", "web"), ("companion", "qwen", "web"),
        ("helper", "goose", "helper-goose-1a2b3c4d"), ("member", "codex", "crew-codex")]
    assert [a.key for a in found] == ["lead", "companion:codex", "companion:qwen", "helper:helper-goose-1a2b3c4d",
                                      "member:crew-codex"]
    assert found[0].task == "terminal" and found[1].task == "oneshot" and found[4].task == "board"
    assert found[4].team == "crew"
    assert found[3].task is None and found[3].why, "a helper answers its lead's ask: no task from here"
    assert all(a.host == "local" for a in found), "nothing of another host"


def test_the_api_listing_is_taken_when_sandbox_ai_has_it():
    lead = instance(companions=["codex"])
    answer = {"ok": True, "start": "web", "agents": [
        {"agent": "claude", "kind": "lead", "how": "start", "state": "running", "terminal": ["attach", "web"]},
        {"agent": "codex", "kind": "companion", "how": "start", "state": "in-image", "terminal": None},
        {"agent": "opencode", "kind": "companion", "how": "live", "state": "running",
         "terminal": ["attach", "web", "--agent", "opencode"]},
        {"agent": "qwen", "kind": "helper", "how": "attached", "state": "running",
         "terminal": ["activity", "--session", "web", "--follow", "--kind", "mcp"]},
        {"agent": "goose", "kind": "companion", "how": "live", "state": "ended", "terminal": None},
        {"kind": "bogus", "agent": "claude"}, {"kind": "companion", "agent": "rm -rf"}, "junk"],
        "team": {"name": "crew", "role": "lead", "members": ["claude", "pi"],
                 "sessions": {"claude": "web", "pi": "crew-pi"}},
        "can": {"companion_live": ["dsh"], "companion_restart": ["hermes"], "helper": ["pi"], "team": False,
                "why": {"hermes": "needs /etc/hermes"}}}
    sai = FakeSai({("agents", "list"): (0, json.dumps(answer), "")})
    found, source, note = OA.read(sai, lead, [lead])
    assert source == "api" and note is None
    assert [(a.kind, a.agent) for a in found] == [("lead", "claude"), ("companion", "codex"), ("companion", "opencode"),
                                                  ("helper", "qwen"), ("companion", "goose"), ("member", "pi")]
    by = {a.agent: a for a in found}
    assert by["opencode"].attach == ["attach", "web", "--agent", "opencode"] and by["opencode"].task == "terminal"
    assert by["codex"].task == "oneshot" and by["codex"].attach is None, "in the image: its one-shot run"
    assert by["goose"].task is None and by["goose"].why, "ended: no task"
    assert by["qwen"].attach[0] == "activity" and by["qwen"].task is None
    assert by["pi"].name == "crew-pi" and by["pi"].team == "crew" and by["pi"].task == "board"
    assert by["claude"].can["companion_restart"] == ["hermes"] and by["claude"].can["why"]["hermes"]
    assert sai.calls[0][:2] == ("local", ["agents", "list", "web", "--json"])


def test_an_older_sandbox_ai_falls_back_to_the_stand_in_and_says_so():
    lead = instance(companions=["codex"])
    sai = FakeSai()  # "invalid choice: 'companion'"
    found, source, note = OA.read(sai, lead, [lead])
    assert source == "stand-in" and [(a.kind, a.agent) for a in found] == [("lead", "claude"), ("companion", "codex")]
    assert "update" in note.lower()


def test_an_api_attach_is_only_taken_when_it_is_a_command_of_sandbox_ai():
    assert OA.clean_attach(["attach", "web", "--agent", "codex"]) == ["attach", "web", "--agent", "codex"]
    assert OA.clean_attach(["attach", "web"]) == ["attach", "web"]
    assert OA.clean_attach(["activity", "--session", "web", "--follow", "--kind", "mcp"])
    for bad in (["sh", "-c", "x"], ["attach", "web;rm"], "attach web", [], ["attach", 3], None,
                ["activity", "--exec", "x"], ["attach"], ["shell", "web", "--", "rm"],
                ["session", "attach", "web"]):  # (no shape of the API: review 3 of 2026-11-26)
        assert OA.clean_attach(bad) is None, bad


def test_each_backend_call_runs_on_the_starts_host_with_json():
    sai = FakeSai({("agents",): (0, '{"ok": true}', ""), ("team",): (0, '{"ok": true, "team": "web"}', "")})
    OA.add_companion(sai, "lab", "web", "codex")
    OA.remove_companion(sai, "lab", "web", "codex")
    OA.add_helper(sai, "lab", "web", "goose")
    OA.remove_helper(sai, "lab", "web", "goose")
    OA.make_team(sai, "lab", "web", "crew")
    OA.make_team(sai, "local", "web")
    OA.add_member(sai, "lab", "crew", "pi")
    OA.remove_member(sai, "lab", "crew", "crew-pi")
    assert [(host, words) for host, words, _ in sai.calls] == [
        ("lab", ["agents", "add", "web", "codex", "--json"]),
        ("lab", ["agents", "remove", "web", "codex", "--json"]),
        ("lab", ["agents", "add", "web", "goose", "--helper", "--json"]),
        ("lab", ["agents", "remove", "web", "goose", "--helper", "--json"]),
        ("lab", ["team", "from-session", "web", "--name", "crew", "--json"]),
        ("local", ["team", "from-session", "web", "--json"]),
        ("lab", ["team", "add-member", "crew", "pi", "--json"]),
        ("lab", ["team", "remove-member", "crew", "crew-pi", "--json"])]


def test_a_helper_is_attached_as_before_by_a_sandbox_ai_without_agents():
    sai = FakeSai({("mcp", "attach"): (0, '{"attached": true}', "")})
    assert OA.add_helper(sai, "lab", "web", "goose") == {"attached": True}
    assert [words for _host, words, _ in sai.calls] == [["agents", "add", "web", "goose", "--helper", "--json"],
                                                       ["mcp", "attach", "--helper", "goose", "web", "--live",
                                                        "--json"]]


def test_names_are_checked_before_anything_runs():
    sai = FakeSai()
    for call in (lambda: OA.add_companion(sai, "local", "web", "bash"),
                 lambda: OA.add_companion(sai, "local", "-rf", "codex"),
                 lambda: OA.add_helper(sai, "local", "web", "x y"),
                 lambda: OA.make_team(sai, "local", "web", "Bad Name"),
                 lambda: OA.add_member(sai, "local", "-x", "pi"),
                 lambda: OA.remove_member(sai, "local", "crew", "--all")):
        with pytest.raises(ValueError):
            call()
    assert sai.calls == []


def test_a_refusal_and_a_sandbox_ai_too_old_are_told_apart():
    old = FakeSai()
    with pytest.raises(OA.TooOld) as found:
        OA.add_companion(old, "lab", "web", "codex")
    assert "lab" in str(found.value) and "update" in str(found.value).lower()
    refused = FakeSai({("agents",): (1, '{"ok": false, "error": "hermes needs /etc/hermes", "code": "restart", '
                                     '"restart": ["sh", "-c", "evil"]}', "")})
    with pytest.raises(OA.Refused) as said:
        OA.add_companion(refused, "local", "web", "codex")
    assert "/etc/hermes" in str(said.value) and said.value.code == "restart"
    plain = FakeSai({("agents",): (1, "", "agent-sandbox: the start web does not run")})
    with pytest.raises(OA.Refused) as said:
        OA.add_companion(plain, "local", "web", "codex")
    assert "does not run" in str(said.value)


def test_a_companion_needs_the_agent_in_the_image_else_the_restart_is_offered(monkeypatch):
    lead = instance(companions=["codex"])
    monkeypatch.setattr(OA, "image_agents", lambda sai, inst: ["claude", "codex", "opencode"])
    assert OA.companion_refusal(None, lead, "opencode") is None
    assert OA.companion_refusal(None, lead, "claude")[0] == "lead"
    assert OA.companion_refusal(None, lead, "codex")[0] == "there"
    kind, text = OA.companion_refusal(None, lead, "hermes")
    assert kind == "image" and "team image" in text
    assert OA.restart_words(lead, "hermes") == ["resume", "web", "--restart", "--with", "hermes"]
    assert OA.restart_words(lead, "hermes", api=True) == ["agents", "add", "web", "hermes", "--restart"], \
        "the core's own restart, never words of an answer"
    can = {"companion_live": ["opencode"], "companion_restart": ["goose"], "why": {"goose": "needs /etc/goose"}}
    assert OA.companion_refusal(None, lead, "opencode", can) is None
    kind, text = OA.companion_refusal(None, lead, "goose", can)
    assert kind == "restart" and "/etc/goose" in text
    run = instance(kind="run", name="claude-abc")
    assert OA.restart_words(run, "hermes") is None, "only a kept start (a session) can be started again"
    both = instance(agent="opencode")
    assert OA.companion_refusal(None, both, "opencode2")[0] == "conflict"
    monkeypatch.setattr(OA, "image_agents", lambda sai, inst: None)
    assert OA.companion_refusal(None, lead, "hermes") is None, "not known here: the core decides"


def test_the_image_agents_come_from_the_runs_record(monkeypatch):
    class Sai:
        def live_runs(self):
            return {"claude-abc": {"image": "localhost/team-hermes-qwen-sandbox:latest"}}

        def module(self, name):
            assert name == "team_image"
            sys.path.insert(0, str(ROOT / "sandbox"))
            try:
                import team_image
            finally:
                sys.path.remove(str(ROOT / "sandbox"))
            return team_image
    found = OA.image_agents(Sai(), instance())
    assert set(found) == {"claude", "codex", "opencode", "hermes", "qwen"}
    assert OA.image_agents(Sai(), instance(host="lab")) is None, "another host's image is not known here"


def test_a_task_reaches_each_kind_its_own_way():
    lead, companion, helper, member = OA.stand_in(
        instance(companions=["hermes"], teams=["crew"]),
        [instance(companions=["hermes"], teams=["crew"]), instance("crew-pi", run="pi-1", agent="pi", lead="web"),
         instance("helper-goose-00000000", run="goose-1", agent="goose", kind="run", helper_of="claude-abc")])
    assert OA.task_words(companion, "fix it") == (["shell", "-n", "web", "--", "hermes", "--oneshot=fix it"], None)
    assert OA.task_words(member, "fix it") == (["team", "post", "--", "crew", "pi", "fix it"], None)
    with pytest.raises(ValueError):
        OA.task_words(lead, "x")  # (the lead's terminal gets it typed)
    with pytest.raises(ValueError):
        OA.task_words(helper, "x")
    with pytest.raises(ValueError):
        OA.task_words(companion, "  ")


def test_the_one_shot_commands_are_the_launchers_and_a_task_stays_one_argument():
    sys.path.insert(0, str(ROOT / "sandbox"))
    try:
        source = (ROOT / "sandbox" / "agent_sandbox.py").read_text()
    finally:
        sys.path.remove(str(ROOT / "sandbox"))
    start = source.index("COMPANION_COMMANDS = {")
    table = eval(source[start + len("COMPANION_COMMANDS = "):source.index("}", start) + 1])  # noqa: S307 - our own
    assert table == OA.COMPANION_COMMANDS, "a test keeps both the same"
    task = '-rf "$(whoami)"; echo x'
    for agent in table:
        words, stdin = OA.oneshot(agent, task)
        assert words[0] == agent and ";" not in words[:-1]
        assert (stdin == task) if agent == "dsh" else (task in words[-1] and stdin is None), (agent, words)
        assert all(word != "TASK" for word in words)
    assert OA.oneshot("claude", "-x")[0][-2:] == ["--", "-x"], "a task starting with - is no option"


def test_claudes_answer_is_its_result_the_others_their_output():
    assert OA.answer_text("claude", json.dumps({"result": "done: 3 files"})) == "done: 3 files"
    assert OA.answer_text("claude", "not json") == "not json"
    assert OA.answer_text("codex", "\x1b[31mred\x1b[0m answer\n") == "red answer"


def test_the_target_of_the_command_line_is_name_at_host():
    assert OA.parse_target("web") == ("web", "local")
    assert OA.parse_target("web@lab") == ("web", "lab")
    for bad in ("", "@lab", "web@", "a b", "web@lab@x", "-x", "web@-lab"):
        with pytest.raises(ValueError):
            OA.parse_target(bad)


def test_the_target_finds_a_start_by_name_session_or_run():
    one, two = instance("web", run="claude-abc"), instance("api", run="codex-1", host="lab", agent="codex")
    gone = instance("old", run="claude-old", state="stopped")
    found = {i.key: i for i in (one, two, gone)}
    assert OA.find_start(found, "web", "local") is one
    assert OA.find_start(found, "claude-abc", "local") is one
    assert OA.find_start(found, "api", "lab") is two
    assert OA.find_start(found, "api", "local") is None, "only on its own host"
    assert OA.find_start(found, "old", "local") is gone, "a stopped one too: its window says it does not run"
