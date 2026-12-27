"""`sandbox-ai team start NAME --agents A,B -w DIR --fix-plan -- OPTIONS`: what the members' starts lack, as one start's
--fix-plan (direct-fix round 0.2.87, audit G2: the app's Teams page opened the terminal and the first member's refusal
said "What fixes it (copy these lines), then start again"; now the app reads this plan first and makes it there, as
for a single start). Each member's start is the launcher's --fix-plan (without the team's board, which the start
makes); a fix several members need is listed once, naming them."""
import importlib.util
import json
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


team = load("team_for_fix_plan_tests", "team.py")
IMAGE = {"id": "image:claude", "kind": "image", "name": "claude", "title": "Build the image of claude",
         "commands": [["sandbox-ai", "build", "claude"]], "verdict": "offered"}
MCP = {"id": "mcp:radare2", "kind": "mcp", "name": "radare2", "title": "Add the MCP server radare2",
       "commands": [["sandbox-ai", "mcp", "add", "radare2"]], "verdict": "offered"}


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setattr(team, "login_missing", lambda data, agents=None: [])
    return tmp_path


def plans(monkeypatch, by_agent):
    asked = []

    def member_fix_plan(data, agent, run=None):
        asked.append(agent)
        found = by_agent[agent]
        if isinstance(found, Exception):
            raise found
        return {"fixes": found, "questions": "all", "mode": "medium"}
    monkeypatch.setattr(team, "member_fix_plan", member_fix_plan)
    return asked


def test_the_plan_lists_what_each_member_lacks_once(tmp_path, monkeypatch):
    asked = plans(monkeypatch, {"claude": [dict(IMAGE), dict(MCP)], "codex": [dict(MCP)]})
    out = []
    assert team.main(["start", "app", "--agents", "claude,codex", "-w", str(tmp_path), "--fix-plan",
                      "--", "--mcp", "radare2"], out.append) == 0
    plan = json.loads(out[-1])
    assert asked == ["claude", "codex"] and plan["questions"] == "all" and plan["mode"] == "medium"
    assert [(item["id"], item["members"]) for item in plan["fixes"]] == [
        ("image:claude", ["claude"]), ("mcp:radare2", ["claude", "codex"])]
    assert not (team.teams_dir() / "app").exists(), "nothing is made"


def test_a_member_refused_with_nothing_to_fix_says_it_and_a_name_in_use_lacks_nothing(tmp_path, monkeypatch):
    plans(monkeypatch, {"claude": [], "codex": ValueError("app-codex: --dns is not allowed")})
    out = []
    assert team.main(["start", "app", "--agents", "claude,codex", "-w", str(tmp_path), "--fix-plan"], out.append) == 1
    assert json.loads(out[-1]) == {"fixes": [], "error": "app-codex: --dns is not allowed"}
    data = team.prepare("app", ["claude", "codex"], tmp_path, [], lambda line: None, taken=[])
    (team.teams_dir() / "app" / "board").mkdir(parents=True)
    team.write_record("app", data)
    monkeypatch.setattr(team, "member_seen", lambda session: {"name": session, "id": session, "state": "running",
                                                              "agent": session.rsplit("-", 1)[1], "attachable": True,
                                                              "terminal": "ready", "seen": "runs", "login": False,
                                                              "foreground": False})
    out.clear()
    assert team.main(["start", "app", "--agents", "claude,codex", "-w", str(tmp_path), "--fix-plan"], out.append) == 0
    assert json.loads(out[-1])["fixes"] == [], "it runs: the start attaches, nothing is lacking"


def test_a_members_plan_is_the_launchers_fix_plan_of_its_start_without_the_board(tmp_path):
    data = team.prepare("app", ["claude", "codex"], tmp_path, ["--mcp", "radare2"], lambda line: None, taken=[])
    argv = team.fix_plan_argv(data, "codex")
    assert argv[-1] == "--fix-plan" and "--" not in argv and "--dry-run" not in argv
    assert team.server_name("app") not in argv and argv[argv.index("--session") + 1] == "app-codex"
    seen = []

    def run(argv, **kw):
        seen.append(argv)
        return subprocess.CompletedProcess(argv, 0, json.dumps({"fixes": [IMAGE], "questions": "all"}), "")
    assert team.member_fix_plan(data, "codex", run)["fixes"] == [IMAGE] and seen == [argv]
    refused = lambda argv, **kw: subprocess.CompletedProcess(argv, 1, "", "agent-sandbox: --dns is not allowed\n")  # noqa: E731
    with pytest.raises(ValueError, match="app-codex: --dns is not allowed"):
        team.member_fix_plan(data, "codex", refused)


def test_fix_plan_goes_without_dry_run_and_json(tmp_path):
    for extra in ("--dry-run", "--json"):
        with pytest.raises(ValueError, match="--fix-plan goes without --dry-run and --json"):
            team.main(["start", "app", "--agents", "claude", "-w", str(tmp_path), "--fix-plan", extra], print)
