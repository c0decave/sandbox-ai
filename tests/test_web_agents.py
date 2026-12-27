"""The web interface's agents for a running start (docs/AGENTS_LIVE_API.md): its agents listed, one added (a dry run
is a read; the add and a restart asked first: agents-add) and ended, the start made a team's lead (team-from-session),
members added (team-member-add) and removed (team-member-remove) - each the command's own words on that host, every
value checked before it becomes an argument, a host whose sandbox-ai has no such command said ("update it")."""
import json

import test_web as tw  # noqa: F401
from test_web import home, logged_in  # noqa: F401  (fixtures)

LISTED = {"ok": True, "start": "web", "agents": [{"agent": "claude", "kind": "lead", "how": "start", "state": "running"}],
          "team": None, "can": {"companion_live": ["codex"], "companion_restart": ["hermes"], "helper": ["qwen"],
                                "team": True, "why": {}}}


def test_agents_are_listed_added_only_confirmed_and_ended(logged_in):
    logged_in.runner.answers[("agents", "list")] = (0, json.dumps(LISTED), "")
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/agents")
    assert status == 200 and out["can"]["companion_live"] == ["codex"], out
    assert logged_in.runner.calls[-1][1][-5:] == ["agents", "list", "--json", "--", "web"]
    logged_in.runner.answers[("agents", "add")] = (0, json.dumps({"ok": True, "dry_run": True, "would": "live",
                                                                   "opened": ["api.openai.com"]}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/agents", {"agent": "codex", "dry_run": True})
    assert status == 200 and out["opened"] == ["api.openai.com"], "a dry run is a read: no confirmation"
    assert logged_in.runner.calls[-1][1][-7:] == ["agents", "add", "--dry-run", "--json", "--", "web", "codex"]
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/agents", {"agent": "codex"})
    assert status == 400 and "agents-add" in json.dumps(out)
    logged_in.runner.answers[("agents", "add")] = (0, json.dumps({"ok": True, "added": "live"}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/agents", {"agent": "qwen", "helper": True,
                                                                          "confirm": True})
    assert status == 200 and logged_in.runner.calls[-1][1][-7:] == ["agents", "add", "--helper", "--json", "--",
                                                                    "web", "qwen"]
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/agents", {"agent": "hermes", "restart": True,
                                                                          "confirm": True})
    assert status == 200 and "--restart" in logged_in.runner.calls[-1][1]
    # A refusal is the command's own answer (the page offers what it names).
    logged_in.runner.answers[("agents", "add")] = (1, json.dumps({"ok": False, "code": "restart", "error": "only "
                                                                   "with a restart", "restart": ["resume", "web"]}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/agents", {"agent": "hermes", "confirm": True})
    assert status == 200 and out["code"] == "restart"
    for bad in ({"agent": "gemini", "confirm": True}, {"agent": "codex", "helper": "yes", "confirm": True}):
        assert logged_in("POST", "/api/hosts/ct1/starts/web/agents", bad)[0] == 400
    assert logged_in("POST", "/api/hosts/ct1/starts/-x/agents", {"agent": "codex", "confirm": True})[0] == 400
    logged_in.runner.answers[("agents", "remove")] = (0, json.dumps({"ok": True, "removed": "live"}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/agents/remove", {"agent": "codex"})
    assert status == 200 and logged_in.runner.calls[-1][1][-6:] == ["agents", "remove", "--json", "--", "web", "codex"]


def test_a_team_made_of_the_start_and_its_members_only_confirmed(logged_in):
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/team", {})
    assert status == 400 and "team-from-session" in json.dumps(out)
    logged_in.runner.answers[("team", "from-session")] = (0, json.dumps({"ok": True, "team": "web", "prompt": "p"}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/starts/web/team", {"name": "crew", "confirm": True})
    assert status == 200 and logged_in.runner.calls[-1][1][-7:] == ["team", "from-session", "--name", "crew",
                                                                    "--json", "--", "web"]
    assert logged_in("POST", "/api/hosts/ct1/starts/web/team", {"name": "Bad Name", "confirm": True})[0] == 400
    logged_in.runner.answers[("team", "add-member")] = (0, json.dumps({"ok": True, "session": "crew-codex"}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/teams/crew/members", {"agent": "codex", "role": "tests",
                                                                           "mode": "high", "dry_run": True})
    assert status == 200 and logged_in.runner.calls[-1][1][-12:] == [
        "team", "add-member", "--role", "tests", "--mode", "high", "--dry-run", "--no-login-question", "--json", "--",
        "crew", "codex"]
    status, out = logged_in("POST", "/api/hosts/ct1/teams/crew/members", {"agent": "codex"})
    assert status == 400 and "team-member-add" in json.dumps(out)
    status, out = logged_in("POST", "/api/hosts/ct1/teams/crew/members", {"agent": "codex", "confirm": True})
    assert status == 200 and "--dry-run" not in logged_in.runner.calls[-1][1]
    for bad in ({"agent": "codex", "model": "-x", "confirm": True}, {"agent": "codex", "role": "a\nb", "confirm": True},
                {"agent": "codex", "vpn": "../x", "confirm": True}):
        assert logged_in("POST", "/api/hosts/ct1/teams/crew/members", bad)[0] == 400
    status, out = logged_in("POST", "/api/hosts/ct1/teams/crew/members/remove", {"member": "codex"})
    assert status == 400 and "team-member-remove" in json.dumps(out)
    logged_in.runner.answers[("team", "remove-member")] = (0, json.dumps({"ok": True, "closed": [3]}), "")
    status, out = logged_in("POST", "/api/hosts/ct1/teams/crew/members/remove", {"member": "codex", "confirm": True})
    assert status == 200 and logged_in.runner.calls[-1][1][-6:] == ["team", "remove-member", "--json", "--", "crew",
                                                                    "codex"]


def test_a_host_without_these_commands_is_said_to_need_an_update(logged_in):
    logged_in.runner.answers[("agents", "list")] = (2, "", "sandbox-ai: error: argument command: invalid choice: "
                                                           "'agents'")
    status, out = logged_in("GET", "/api/hosts/ct1/starts/web/agents")
    assert status in (409, 502) and out.get("code") == "host-too-old", out  # (the page offers its update)


def test_a_helper_on_the_runs_llm_server_another_model_or_its_own_provider(logged_in):
    """A run with --llm (agents list's can.llm): the page adds a helper with another model of the server or, your
    choice asked on the page, with its own provider - --model, --provider and --yes, each checked first."""
    logged_in.runner.answers[("agents", "add")] = (0, json.dumps({"ok": True, "kind": "helper"}), "")
    status, _out = logged_in("POST", "/api/hosts/ct1/starts/web/agents", {"agent": "qwen", "helper": True,
                                                                           "model": "gemma-3", "yes": True,
                                                                           "confirm": True})
    assert status == 200 and logged_in.runner.calls[-1][1][-10:] == [
        "agents", "add", "--helper", "--yes", "--model", "gemma-3", "--json", "--", "web", "qwen"], \
        logged_in.runner.calls[-1][1]
    status, _out = logged_in("POST", "/api/hosts/ct1/starts/web/agents", {"agent": "codex", "helper": True,
                                                                           "provider": True, "yes": True})
    assert status == 400, "its own provider is asked on the page first (agents-add)"
    status, _out = logged_in("POST", "/api/hosts/ct1/starts/web/agents", {"agent": "codex", "helper": True,
                                                                           "provider": True, "yes": True,
                                                                           "confirm": True})
    assert status == 200 and "--provider" in logged_in.runner.calls[-1][1]
    for bad in ({"agent": "codex", "model": "x", "confirm": True}, {"agent": "codex", "helper": True,
                                                                     "model": "a b", "confirm": True}):
        assert logged_in("POST", "/api/hosts/ct1/starts/web/agents", bad)[0] == 400
