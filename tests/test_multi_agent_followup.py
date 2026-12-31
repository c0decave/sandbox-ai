"""Several agents, the follow-up of the two checks of 2026-11-28 (docs/reviews/multi-agent-2026-11-28): what the
checks' own tests (test_multi_agent_matrix.py, test_web_multi_agent.py) do not hold already - every way an agent is
refused for a start that cannot take it now (in the words of agents, the start's real state, what works), the way out
of a security mode for a running start, a team in the mode paranoid, the logins of the agents a start adds, the
refusals said before any fix is offered, and what `agents list` says each agent can."""
import contextlib
import io
import json

import pytest

from test_agents_live import al, isolated, m, running, s, team  # noqa: F401  (fixtures and the modules they use)


def refusal(*argv):
    out = []
    assert al.main([*argv, "--json"], out=out.append) == 1
    return json.loads(out[-1])


# --- 17 / F5 / F6: the agents' refusals for a start that cannot take an agent now ----------------------------------

def entry(state="running", agent="claude"):
    return {"name": "web", "state": state, "agent": agent, "run": "session-web"}


@pytest.mark.parametrize("reason, state, way, wanted, code", [
    ("paused", "paused", "companion", "web is paused: Codex joins a running start - resume it (sandbox-ai resume web), "
                                      "then: sandbox-ai agents add web codex", "paused"),
    ("paused", "paused", "helper", "then: sandbox-ai agents add web codex --helper", "paused"),
    ("not-running", "stopped", "companion", "web is stopped: start it with Codex (its conversation continues): "
                                            "sandbox-ai resume web --with codex", "not-running"),
    ("not-running", "stopped", "helper", "sandbox-ai resume web --helper codex", "not-running"),
    ("not-running", "orphaned", "companion", "stop it (sandbox-ai stop web), then start it with Codex: sandbox-ai "
                                             "resume web --with codex", "not-running"),
    ("not-running", "stopped", "remove", "web is stopped: an agent added while it ran went with its run",
     "not-running"),
    ("too-old", "running", "companion", "sandbox-ai agents add web codex --restart", "too-old"),
    ("too-old", "running", "helper", "sandbox-ai resume web --restart --helper codex", "too-old"),
    ("remote", "running", "companion", "runs on another machine (--podman-url): Codex joins it only with a restart",
     "restart"),
    ("no-kept-start", "running", "companion", "start anew with --with codex (in its sandbox) or --helper codex",
     "refused"),
    ("server", "running", "companion", "web is an MCP server's sandbox: agents are added to an agent's start",
     "refused"),
])
def test_every_way_a_start_cannot_take_an_agent_is_said_in_the_words_of_agents(reason, state, way, wanted, code):
    text, given, restart = al.agent_words(m.NotLive("an attach's words", reason, state), entry(state), "codex", way)
    assert wanted in text and given == code, text
    assert "MCP server " not in text.replace("an MCP server's sandbox", "") and "--live" not in text, text
    if code in ("too-old", "restart"):
        assert restart == ["resume", "web", "--restart", "--helper" if way == "helper" else "--with", "codex"]


@pytest.mark.parametrize("mode", ["high", "paranoid"])
def test_a_run_without_a_kept_start_in_a_strict_mode_is_offered_a_team(running, mode):  # noqa: F811
    """A run in high or paranoid takes no other agent in a start: "start anew with --with codex" would be refused
    again - a team in high works."""
    running.make(record={"mode": {"name": mode, "refuses": []}})
    text, _, _ = al.agent_words(m.NotLive("x", "no-kept-start", "running"), entry(), "codex")
    assert "sandbox-ai team start NAME --agents claude,codex -- --mode high" in text, text
    assert ("the security mode paranoid keeps none" in text) == (mode == "paranoid"), text


@pytest.mark.parametrize("reason, state, wanted", [
    ("paused", "paused", "web is paused: a team is made of a running start - resume it (sandbox-ai resume web), then: "
                         "sandbox-ai team from-session web"),
    ("not-running", "stopped", "web is stopped: a team is made of a running start - start it again (sandbox-ai "
                               "resume web), then: sandbox-ai team from-session web"),
    ("no-kept-start", "running", "a team comes only with a new start - end it (sandbox-ai stop web) and start a team: "
                                 "sandbox-ai team start NAME --agents LEAD,MEMBER"),
    ("too-old", "running", "start it again (sandbox-ai resume web --restart; its conversation continues), then: "
                           "sandbox-ai team from-session web"),
])
def test_team_from_session_says_why_in_the_words_of_a_team(running, monkeypatch, reason, state, wanted):  # noqa: F811
    running.make()
    found = team.team_words(m.NotLive("an attach's words", reason, state), "web")
    assert wanted in str(found) and "MCP server" not in str(found) and "--live" not in str(found), found
    assert isinstance(found, team.TooOld) == (reason == "too-old")


def test_agents_add_restart_gives_a_run_of_an_older_sandbox_ai_its_agent(running, monkeypatch):  # noqa: F811
    """Its refusal says "sandbox-ai agents add web codex --restart": that command does it."""
    running.make(record={"mcp_live": False})
    started = []
    monkeypatch.setattr(al, "restart_with", lambda start, agent, words, out, answers=(): started.append(
        (words, list(answers))) or {"ok": True})
    assert al.main(["add", "web", "codex", "--restart", "--json"], out=lambda line: None) == 0
    assert al.main(["add", "web", "codex", "--restart", "--no-again", "--json"], out=lambda line: None) == 0
    assert started == [(["resume", "web", "--restart", "--with", "codex"], []),
                       (["resume", "web", "--restart", "--with", "codex"], ["--no-again"])], started
    answer = refusal("add", "web", "codex", "--helper")
    assert answer["code"] == "too-old" and "sandbox-ai resume web --restart --helper codex" in answer["error"]



def test_agents_add_restart_yes_releases_again_what_the_run_released(running, monkeypatch):  # noqa: F811
    """User 2026-12-21/24: --restart --yes also answers "Release these again for this run? [Y/n/choose]" with yes
    (--again); --again-only, --no-again choose finer and stay as given, --take-kept rides along."""
    running.make(record={"mcp_live": False})
    started = []
    monkeypatch.setattr(al, "restart_with", lambda start, agent, words, out, answers=(): started.append(
        list(answers)) or {"ok": True})
    for extra in ([], ["--take-kept"], ["--again-only", "host:a.example"], ["--no-again"]):
        assert al.main(["add", "web", "codex", "--restart", "--yes", *extra, "--json"], out=lambda line: None) == 0
    assert started == [["--again"], ["--again", "--take-kept"], ["--again-only", "host:a.example"], ["--no-again"]]
    started.clear()
    assert al.main(["add", "web", "codex", "--restart", "--json"], out=lambda line: None) == 0
    assert started == [[]], "without --yes: the resume's own way (no terminal: nobody asked)"

# --- F7: a live add refused by a strict mode names the running start's way -----------------------------------------

def test_a_live_helper_in_mode_high_names_the_restart_in_a_laxer_mode(running):  # noqa: F811
    running.make(options=("--backend", "podman", "--mode", "high"), record={"mode": {"name": "high", "refuses": []}})
    answer = refusal("add", "web", "codex", "--helper", "--dry-run")
    assert "widens the security mode high" in answer["error"], answer
    assert "sandbox-ai resume web --restart --mode medium --helper codex" in answer["error"], answer
    assert "or set \"mode\" in the project file" not in answer["error"], answer
    assert s.MODE_WAY_OUT is None  # (the way out is the add's while it checks, never left behind)


def test_a_floor_is_said_as_the_floor_and_its_way_out_is_the_mode_chosen(tmp_path):
    a = s.parse_args(["claude", "--with", "codex", "--mode", "high"])
    a.mode, a.mode_origin, a.mode_floor = "high", "--mode-at-least high", "--mode-at-least high"
    with pytest.raises(ValueError) as refused:
        s.MODES.check(s.launcher_namespace(), a, {})
    assert "(--mode-at-least high)" in str(refused.value)
    assert "choose a laxer mode yourself: --mode medium (in place of --mode-at-least high" in str(refused.value)


# --- F4: a team in paranoid ---------------------------------------------------------------------------------------

def test_a_member_in_paranoid_is_told_what_a_team_can_be_in():
    a = s.parse_args(["codex", *s.MODES.defaults("paranoid", {"session", "team_member"}), "--session", "t-codex",
                      "--team-member", "t", "--mode", "paranoid"])
    a.mode, a.mode_origin = "paranoid", "--mode"
    with pytest.raises(ValueError) as refused:
        s.MODES.check(s.launcher_namespace(), a, {})
    text = str(refused.value)
    assert text.startswith("team t: every member of a team is a session") and "with --mode high" in text, text
    assert "leave it out" not in text and "--session t-codex widens" not in text, text


# --- F8: the logins of the agents a start adds ----------------------------------------------------------------------

@pytest.fixture
def no_logins(monkeypatch):
    monkeypatch.setattr(s, "login_state", lambda agent: ("host", "missing"))


@pytest.mark.parametrize("options, wanted", [
    (["--with", "codex"], [("codex", "--with")]),
    (["--helper", "qwen"], [("qwen", "--helper")]),
    (["--with", "codex", "--helper", "codex"], [("codex", "--with")]),  # (one login, said once)
    (["--helper", "opencode"], []),  # (the lead's own kind: login_fix says it)
    (["--with", "goose"], []),  # (no login of its own)
    (["--with", "codex", "--no-auth"], []),
    (["--with", "codex", "--api-key", "api.openai.com=OPENAI_API_KEY"], []),
    (["--helper", "codex", "--offline"], []),
])
def test_the_logins_of_the_added_agents(no_logins, tmp_path, options, wanted):
    a = s.parse_args(["opencode", "--workspace", str(tmp_path), *options])
    assert [(agent, way) for agent, way, _, _ in s.added_login_problems(a)] == wanted
    assert [item["id"] for item in s.added_login_fixes(a)] == [f"login:{agent}" for agent, _ in wanted]


def test_a_helper_on_the_runs_model_server_needs_no_login_one_with_its_provider_does(no_logins, tmp_path):
    a = s.parse_args(["opencode", "--workspace", str(tmp_path), "--helper", "codex", "--helper", "claude"])
    a.llm = "loc"
    a.other_agents_llm = {"codex": {"on": "server"}, "claude": {"on": "provider"}}
    assert [agent for agent, *_ in s.added_login_problems(a)] == ["claude"]


def test_a_start_says_the_missing_login_of_an_added_agent(no_logins, tmp_path, monkeypatch):
    a = s.parse_args(["opencode", "--workspace", str(tmp_path), "--with", "codex"])
    said = io.StringIO()
    with contextlib.redirect_stderr(said):
        s.check_login(a)
    assert "the host has no codex login (--with codex); log in with `sandbox-ai login codex`" in said.getvalue()


# --- F13: refusals before fixes --------------------------------------------------------------------------------------

def test_a_refusal_no_fix_lifts_comes_before_the_fixes(tmp_path):
    """Whatever refusal carries fixes (a toolchain, an MCP server, an image): the other agents' refusals are said
    first (refusal_ahead), never a plan of minutes for a start refused once it is there."""
    a = s.parse_args(["opencode", "--workspace", str(tmp_path), "--with", "opencode2"])
    assert "one of them per sandbox" in str(s.refusal_ahead(a))
    # (a helper in an --offline run carries its ways on since dead-end R02 - without --offline, without the helper:
    # fixes of the plan, no refusal ahead of it)
    a = s.parse_args(["claude", "--workspace", str(tmp_path), "--helper", "codex", "--offline"])
    assert s.refusal_ahead(a) is None
    with pytest.raises(ValueError, match="--helper codex: this run is --offline") as caught:
        s.add_helpers(a)
    assert {item["name"] for item in caught.value.fixes} == {"without---offline", "without---helper"}, caught.value.fixes
    assert s.refusal_ahead(s.parse_args(["claude", "--workspace", str(tmp_path), "--with", "codex"])) is None


def test_the_launch_says_that_refusal_instead_of_its_fixes(tmp_path, monkeypatch, capsys):
    """A refusal with fixes (as a missing image's is) for a start that check_companions refuses: the plan is not
    printed, the companion's refusal is raised."""
    calls = []

    def launch_once(argv, floor_by=None, preset_bridge=None, state=None, preset_catalogs=None):
        a = s.parse_args(argv)
        a.fix_plan, a.dry_run = True, True
        state["a"] = a
        calls.append(argv)
        raise s.FIXES.Missing("the image of opencode is not built on this host",
                              [s.FIXES.fix("image", "opencode", "not built", "build it", [["sandbox-ai", "build"]])])
    monkeypatch.setattr(s, "launch_once", launch_once)
    with pytest.raises(ValueError, match="one of them per sandbox"):
        s.launch(["opencode", "--workspace", str(tmp_path), "--with", "opencode2", "--fix-plan"])
    assert '"fixes"' not in capsys.readouterr().out and len(calls) == 1


# --- F11 / F14: what agents list says each agent can --------------------------------------------------------------

def test_agents_list_offers_a_helper_that_its_add_takes_and_says_why_not_for_the_others(running, capfd):  # noqa: F811
    running.make()
    out = []
    assert al.main(["list", "web", "--json"], out=out.append) == 0
    can = json.loads(out[-1])["can"]
    assert "codex" in can["helper"] and "claude" in can["helper"]
    assert "goose" not in can["helper"] and "Goose has no login" in can["why_helper"]["goose"]
    assert can["team"] is True and "why_team" not in can
    assert "has no login" not in capfd.readouterr().err  # (a listing's checks print nothing)


def test_agents_list_offers_no_team_for_a_run_without_a_kept_start(running, monkeypatch):  # noqa: F811
    running.make()
    real = m.live_target

    def no_kept(start):
        found = m.starts_module().find(start)
        raise m.NotLive("x", "no-kept-start", found["state"])
    monkeypatch.setattr(m, "live_target", no_kept)
    out = []
    assert al.main(["list", "web", "--json"], out=out.append) == 0
    can = json.loads(out[-1])["can"]
    monkeypatch.setattr(m, "live_target", real)
    assert can["team"] is False and "sandbox-ai team start NAME" in can["why_team"]
    assert can["helper"] == [] and "start anew with --with" in can["why_helper"]["codex"]


def test_the_helpers_dry_run_runs_its_own_start_checks(running, monkeypatch):  # noqa: F811
    """agents add --helper --dry-run said "would" for a helper whose own start (its image, its folders) its add then
    refused after the yes."""
    running.make()
    monkeypatch.setattr(m, "start_problems", lambda a, names, servers=None, **kw: (
        ["the image of codex (localhost/codex-sandbox:latest) is not built on this host"], {}, []))
    answer = refusal("add", "web", "codex", "--helper", "--dry-run")
    assert answer["error"].startswith("Codex cannot help web now: the image of codex"), answer


# --- dead-end round R26: a team refused for a paused start or a run of an older sandbox-ai carries its way on ------

@pytest.mark.parametrize("reason, state, code, way", [
    ("paused", "paused", "paused", {"resume": "web"}),
    ("too-old", "running", "too-old", {"restart": ["resume", "web", "--restart"]}),
])
def test_team_from_session_json_refusal_names_what_gives_it(running, monkeypatch, reason, state, code, way):  # noqa: F811
    """`team from-session --json` said "resume it (sandbox-ai resume web), then: sandbox-ai team from-session web" -
    lines to copy for the app and the web. Its refusal now carries the resume or the restart, as `agents add` and
    `net allow` do: the app and the web offer it in place (live_fixes, liveFixes)."""
    running.make(record={"mcp_live": reason != "too-old"})
    monkeypatch.setattr(m, "live_target", lambda start: (_ for _ in ()).throw(m.NotLive("x", reason, state)))
    out = []
    assert team.main(["from-session", "web", "--json"], out=out.append) == 1
    answer = json.loads(out[-1])
    assert answer["ok"] is False and answer["code"] == code, answer
    for key, value in way.items():
        assert answer[key] == value, answer


def test_agents_list_names_the_restart_that_lets_an_older_run_lead_a_team(running, monkeypatch):  # noqa: F811
    """A run of an older sandbox-ai (no live MCP): `agents list` says why it cannot lead a team now and - new - the
    restart's words after which it can (can.team_restart): the Board's Team part offers that restart (R26)."""
    running.make()
    monkeypatch.setattr(m, "live_target", lambda start: (_ for _ in ()).throw(m.NotLive("x", "too-old", "running")))
    out = []
    assert al.main(["list", "web", "--json"], out=out.append) == 0
    can = json.loads(out[-1])["can"]
    assert can["team"] is False and "older sandbox-ai" in can["why_team"], can
    assert can["team_restart"] == ["resume", "web", "--restart"], can
