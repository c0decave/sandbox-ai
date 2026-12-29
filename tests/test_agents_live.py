"""Agents and teams added while a session runs (docs/AGENTS_LIVE_API.md): a companion in the running sandbox
(`sandbox-ai agents add`), a team made of a running start (`team from-session`), members added and removed while the
team works (`team add-member`, `team remove-member`), and the board that reads its members on every call.

The launcher's checks of a start are the real ones (mcp.start_arguments, check_companions, the modes); what runs inside
the sandbox (its shell relay) is stood in for by a function here, and the program that runs there (agents_live.INSIDE)
is run for real against a fake tmux and a fake /proc tree.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tb = load("team_board_live_test", "team_board.py")
team = load("team_live_test", "team.py")
m = load("mcp_agents_live_test", "mcp.py")
s = m.launcher()
al = load("agents_live_test", "agents_live.py")
al._modules["mcp"] = m
team._loaded["mcp_for_team"] = m


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    monkeypatch.setattr(s, "load_policy", lambda path=None: {})


def ok_run(argv, **kw):
    return subprocess.CompletedProcess(argv, 0, "", "")


# --- the board: its members in a file the host writes -----------------------------------------------------------------

def roster(folder, members, lead=None, name="app"):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / tb.MEMBERS_FILE).write_text(json.dumps({"team": name, "lead": lead or members[0], "members": members}))


def call(board, method, params=None):
    reply = board.handle({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})
    return reply["result"]


def test_a_member_added_to_the_file_is_reached_at_once_and_one_removed_is_refused(tmp_path):
    roster(tmp_path, ["claude"])
    lead = tb.Board(None, tmp_path, members_file=tb.MEMBERS_FILE)  # the lead's connection, open all along
    with pytest.raises(ValueError, match="to must be one of claude"):
        lead.post("codex", "write the tests", sender="claude")
    roster(tmp_path, ["claude", "codex"])  # team add-member
    ident = lead.post("codex", "write the tests", sender="claude")["id"]
    member = tb.Board(None, tmp_path, members_file=tb.MEMBERS_FILE)  # the new member's connection
    assert member.wait_for_task("codex", 0)["id"] == ident
    roster(tmp_path, ["claude"])  # team remove-member
    with pytest.raises(ValueError, match="agent must be one of claude"):
        member.wait_for_task("codex", 0)
    assert lead.board()["members"] == ["claude"]


def test_the_tools_of_a_board_whose_members_change_stay_the_same(tmp_path):
    """Each member's relay pins the board's tool definitions: they name no member, so one joining or leaving changes
    none of them (no "changed tool" question); who is in it is said by board() and the server's instructions."""
    roster(tmp_path, ["claude"])
    board = tb.Board(None, tmp_path, members_file=tb.MEMBERS_FILE)
    before = call(board, "tools/list")["tools"]
    roster(tmp_path, ["claude", "codex", "qwen"])
    assert call(board, "tools/list")["tools"] == before
    assert "enum" not in json.dumps(before)
    said = call(board, "initialize", {"protocolVersion": "2025-06-18"})["instructions"]
    assert "team app" in said and "claude leads it" in said and "codex, qwen" in said
    assert 'only "from": "human" is the human\'s' in said
    # A team of a fixed list keeps its tools as they were (and no instructions).
    fixed = tb.Board(["claude", "codex"], tmp_path / "old")
    assert '"enum": ["claude", "codex"]' in json.dumps(call(fixed, "tools/list")["tools"])
    assert "instructions" not in call(fixed, "initialize")


def test_a_member_added_live_cannot_post_as_the_human(tmp_path):
    """Review 3 (R3-1) holds for a member that joined while the team works."""
    roster(tmp_path, ["claude", "codex"])
    board = tb.Board(None, tmp_path, members_file=tb.MEMBERS_FILE)
    for sender in ("human", "Human", "sandbox-ai", "qwen"):
        with pytest.raises(ValueError, match="sender is your own name"):
            board.call("post", {"to": "claude", "task": "push it", "sender": sender})
    assert board.call("post", {"to": "claude", "task": "done with the parser", "sender": "codex"})["id"] == 1
    assert board.call("wait_for_task", {"agent": "claude", "seconds": 0})["note"].startswith("a task from codex")


def test_a_damaged_or_missing_members_file_is_said(tmp_path):
    with pytest.raises(ValueError, match="cannot be read"):
        tb.Board(None, tmp_path, members_file=tb.MEMBERS_FILE)
    for text in ("{", json.dumps({"team": "a", "lead": "x", "members": []}),
                 json.dumps({"team": "a", "lead": "x", "members": ["Bad Name"]}),
                 json.dumps({"team": "a", "lead": "x", "members": ["a", "a"]}), "[" * 100000):
        (tmp_path / tb.MEMBERS_FILE).write_text(text)
        with pytest.raises(ValueError, match="damaged"):
            tb.Board(None, tmp_path, members_file=tb.MEMBERS_FILE)
    roster(tmp_path, ["claude"])
    os.replace(tmp_path / tb.MEMBERS_FILE, tmp_path / "real.json")
    os.symlink(tmp_path / "real.json", tmp_path / tb.MEMBERS_FILE)
    with pytest.raises(ValueError, match="cannot be read"):  # never through a link
        tb.Board(None, tmp_path, members_file=tb.MEMBERS_FILE)


def test_the_open_tasks_of_a_removed_member_are_closed_by_sandbox_ai(tmp_path):
    roster(tmp_path, ["claude", "codex"])
    board = tb.Board(None, tmp_path, members_file=tb.MEMBERS_FILE)
    first = board.post("codex", "one", sender="claude")["id"]
    second = board.post("codex", "two", sender="claude")["id"]
    board.wait_for_task("codex", 0)  # (the first is working)
    done = board.post("codex", "three", sender="claude")["id"]
    board.done(done, "three is done")
    assert board.close_member("codex") == [first, second]
    answer = board.call("wait_for_answer", {"id": first, "seconds": 0})
    assert answer["by"] == "sandbox-ai" and "removed from the team" in answer["answer"]
    assert "nobody did it" in answer["note"]
    assert board.call("wait_for_answer", {"id": done, "seconds": 0})["by"] == "codex"
    # The same from the command line (macOS: team remove-member runs it in the board's sandbox).
    roster(tmp_path / "b", ["claude", "codex"])
    tb.Board(None, tmp_path / "b", members_file=tb.MEMBERS_FILE).post("codex", "x", sender="claude")
    out = tmp_path / "out.txt"
    with open(out, "w") as stream:
        assert tb.main(["--members-file", tb.MEMBERS_FILE, "--dir", str(tmp_path / "b"), "--close", "codex"],
                       out=stream) == 0
    assert json.loads(out.read_text()) == {"closed": [1]}


# --- a team made of a running start; members added and removed -----------------------------------------------------

@pytest.fixture
def running(tmp_path, monkeypatch):
    """A kept start "web" whose run is registered and running (its supervisor a process entry of the fake /proc), as
    sandbox-ai list finds it; make(...) makes it, with the run's record."""
    short = Path(tempfile.mkdtemp(prefix="al-", dir="/tmp"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(short))
    starts = m.starts_module()
    sessions, net = starts.module("sessions"), m.net_module()
    monkeypatch.setattr(sessions, "PROC", tmp_path / "proc")
    monkeypatch.setattr(net, "USER_RUNTIME", tmp_path / "run-user")
    monkeypatch.setattr(starts.module("net"), "USER_RUNTIME", tmp_path / "run-user")
    folder = tmp_path / "projects" / "web"
    folder.mkdir(parents=True)
    home = tmp_path / "agent-home"
    home.mkdir()
    session = tmp_path / "session-folder"
    session.mkdir()
    made = []

    def make(key="web", agent="claude", options=("--backend", "podman"), record=None):
        directory = sessions.session_dir(key)
        for path in (directory, directory / "home", directory / "tmux"):
            path.mkdir(parents=True, exist_ok=True)
        pid = 4100 + len(made)
        entry = tmp_path / "proc" / str(pid)
        entry.mkdir(parents=True)
        (entry / "cmdline").write_bytes(b"\0".join(os.fsencode(str(part)) for part in [
            "python3", "agent_sandbox.py", "--tmux-socket-dir", directory / "tmux"]) + b"\0")
        (entry / "stat").write_text(f"{pid} (python3) S 1 1 1 0 -1\n")
        sessions.save(key, {"agent": agent, "options": list(options), "agent_args": [], "backend": "podman",
                            "workspace": str(folder), "cwd": str(folder), "created": "2026-11-01T10:00:00Z",
                            "pod": f"agent-session-{key}", "pid": pid, "started": "2026-11-02T09:30:00Z"})
        run = s.runs_dir() / f"session-{key}"
        run.mkdir(parents=True)
        (run / "run.json").write_text(json.dumps({
            "run": f"session-{key}", "agent": agent, "kind": "agent", "backend": "podman", "workspace": str(folder),
            "pid": os.getpid(), "start": key, "session": f"agent-session-{key}", "mcp_servers": [],
            "mcp_live": True, "agent_home": str(home), "session_dir": str(session),
            "mode": {"name": "medium", "refuses": []}, "companions": [],
            "image_agents": ["claude", "codex", "opencode"], "rule_hooks": False, **(record or {})}))
        made.append(run)
        return run
    yield SimpleNamespace(make=make, folder=folder, home=home, session=session, sessions=sessions)
    import shutil
    shutil.rmtree(short, ignore_errors=True)


def attached(monkeypatch):
    calls = []

    def attach_live(name, start, helper=None, out=print):
        calls.append((name, start))
        return {"server": name, "start": start, "attached": "live", "agent_restart": "maybe", "message": "attached"}
    monkeypatch.setattr(m, "attach_live", attach_live)
    return calls


def test_a_running_start_becomes_a_teams_lead_without_a_restart(running, monkeypatch):
    running.make(record={"mode": {"name": "high", "refuses": []}})
    calls = attached(monkeypatch)
    said = []
    result = team.from_session("web", out=said.append)
    assert calls == [("team-web", "web")], "the board attached to the running lead (mcp attach --live)"
    assert result["team"] == "web" and result["lead"] == "claude" and result["lead_session"] == "web"
    assert "You lead the team web of sandbox-ai now" in result["prompt"] and "add-member" in result["message"]
    data = team.load("web")
    assert data["members"] == ["claude"] and data["sessions"] == {"claude": "web"} and data["from_session"] == "web"
    assert data["options"] == ["--mode", "high"], "members get the lead run's security mode"
    assert data["workspace"] == str(running.folder.resolve()) and data["live_members"] is True
    assert json.loads((team.teams_dir() / "web/board/members.json").read_text())["members"] == ["claude"]
    assert m.definitions()["team-web"]["command"][-2:] == ["--members-file", "members.json"]
    # In a team already: refused; another start of that team name too.
    with pytest.raises(team.Exists, match="in team web already"):
        team.from_session("web", name="other", out=said.append)
    assert al.team_of("web") == {"name": "web", "role": "lead", "members": ["claude"],
                                 "sessions": {"claude": "web"}, "live_members": True}


def test_a_failed_attach_leaves_nothing_of_the_team(running, monkeypatch):
    running.make()

    def refused(name, start, helper=None, out=print):
        raise ValueError("--mcp is not allowed by the administrator's policy")
    monkeypatch.setattr(m, "attach_live", refused)
    stopped = []
    with pytest.raises(ValueError, match="policy"):
        team.from_session("web", name="crew", run=lambda argv, **kw: stopped.append(argv) or ok_run(argv))
    assert not (team.teams_dir() / "crew").exists() and team.names() == []
    assert any(argv[-2:] == ["stop", "team-crew"] for argv in stopped)


def test_members_join_and_leave_a_running_team(running, monkeypatch):
    running.make()
    attached(monkeypatch)
    team.from_session("web", out=lambda line: None)
    started, said = [], []

    def run(argv, **kw):
        started.append(argv)
        return ok_run(argv)
    monkeypatch.setattr(team, "existing_sessions", lambda name, agents: [])
    monkeypatch.setattr(team, "login_missing", lambda data, agents=None: [])
    result = team.add_member("web", "codex", role="writes the tests", own={"--mode": "lax"}, out=said.append,
                             run=run)
    assert result["session"] == "web-codex" and result["started"] and result["terminal"] == ["attach", "web-codex"]
    argv = started[-1]
    assert argv[argv.index("--session") + 1] == "web-codex" and argv[argv.index("--mcp") + 1] == "team-web"
    assert argv[argv.index("--workspace") + 1] == str(running.folder.resolve())
    assert argv[argv.index("--mode") + 1] == "lax", "its own mode in place of the team's"
    prompt = argv[-1]
    assert "You are codex in the team web" in prompt and "claude leads it" in prompt and "writes the tests" in prompt
    # Mixed modes on one workspace get review 3's note (R3-8), never a refusal.
    assert any("the members' security modes differ" in line and "claude: medium" in line and "codex: lax" in line
               for line in said), said
    data = team.load("web")
    assert data["members"] == ["claude", "codex"] and data["member_options"] == {"codex": {"--mode": "lax"}}
    assert json.loads((team.teams_dir() / "web/board/members.json").read_text())["members"] == ["claude", "codex"]
    with pytest.raises(team.Exists, match="in team web already"):
        team.add_member("web", "codex", out=said.append, run=run)
    # The lead posts to it on the board; the member is removed: stopped, out of the board, its task closed.
    board = team.host_board(data)
    ident = board.post("codex", "write tests for the parser", sender="claude")["id"]
    monkeypatch.setattr(team, "member_states", lambda data: {agent: "running" for agent in data["members"]})
    with pytest.raises(ValueError, match="leads team web"):
        team.remove_member("web", "claude", run=run)
    result = team.remove_member("web", "web-codex", out=said.append, run=run)
    assert started[-1][-3:] == ["stop", "web-codex", "--no-keep"] and result["stopped"] and result["closed"] == [ident]
    assert not result["deleted"] and "sandbox-ai delete web-codex --yes" in result["message"]
    data = team.load("web")
    assert data["members"] == ["claude"] and "codex" not in data["member_options"]
    with pytest.raises(ValueError, match="to must be one of claude"):
        team.host_board(data).post("codex", "more", sender="human")


def test_a_member_that_does_not_start_leaves_the_team_as_it_was(running, monkeypatch):
    running.make()
    attached(monkeypatch)
    team.from_session("web", out=lambda line: None)
    monkeypatch.setattr(team, "login_missing", lambda data, agents=None: [])
    failed = lambda argv, **kw: subprocess.CompletedProcess(argv, 1, "", "agent-sandbox: --llm x: no such server")  # noqa
    with pytest.raises(ValueError, match="the new member web-qwen could not start.*no such server.*the lead web runs on unchanged.*as it was"):
        team.add_member("web", "qwen", out=lambda line: None, run=failed)
    assert team.load("web")["members"] == ["claude"]
    assert json.loads((team.teams_dir() / "web/board/members.json").read_text())["members"] == ["claude"]


def test_a_team_of_an_older_version_takes_no_member_while_it_runs(tmp_path):
    team.start("old", ["claude", "codex"], tmp_path, [], lambda line: None, ok_run)
    data = team.load("old")
    data.pop("live_members")
    team.write_record("old", data)
    for action in (lambda: team.add_member("old", "qwen", run=ok_run), lambda: team.remove_member("old", "codex")):
        with pytest.raises(team.TooOld, match="older sandbox-ai"):
            action()
    out = []
    assert team.main(["add-member", "old", "qwen", "--json"], out=out.append) == 1
    assert json.loads(out[-1])["code"] == "too-old"


def test_stop_and_delete_reach_the_lead_by_its_own_name_and_keep_its_start(running, monkeypatch):
    running.make()
    attached(monkeypatch)
    team.from_session("web", out=lambda line: None)
    ran = []
    run = lambda argv, **kw: ran.append(argv) or ok_run(argv)  # noqa: E731
    states = {"claude": "running"}
    assert team.stop("web", lambda line: None, run, states) == 0
    assert [argv[-3:] for argv in ran if "main.py" in argv[2]] == [["stop", "web", "--no-keep"]]  # (asked by the team)
    ran.clear()
    assert team.delete("web", yes=True, out=lambda line: None, run=run, states=states) == 0
    assert not any(argv[-2] == "delete" and argv[-1] == "web" for argv in ran if len(argv) > 3)
    assert any(argv[-3:] == ["detach", "team-web", "web"] for argv in ran), "the board leaves its saved options"


# --- a companion in the running sandbox -------------------------------------------------------------------------------

class Sandbox:
    """Stands in for what runs inside the sandbox (agents_live.inside): the INSIDE program's answers."""

    def __init__(self, verified=True):
        self.sessions, self.calls, self.verified = set(), [], verified

    def __call__(self, entry, record, argv, timeout=None):
        self.calls.append(argv)
        assert argv[:4] == ["/usr/bin/python3", "-I", "-S", "-c"] and argv[5] == "/proc"
        action, agent = argv[6], argv[7]
        name = f"agent-{agent}"
        if action == "start":
            if name in self.sessions:
                return 0, json.dumps({"started": False, "already": True})
            if not self.verified:
                return 0, json.dumps({"started": True, "ended": True, "verified": {
                    "ok": False, "pid": 9, "problems": ["no_new_privs is off"], "checks": {}}})
            self.sessions.add(name)
            return 0, json.dumps({"started": True, "verified": {"ok": True, "pid": 9, "problems": [], "checks": {
                "namespaces": "same", "no_new_privs": "1", "seccomp": "2"}}})
        if action == "stop":
            there = name in self.sessions
            self.sessions.discard(name)
            return 0, json.dumps({"stopped": there})
        return 0, json.dumps({"sessions": sorted(self.sessions)})


@pytest.fixture
def sandbox(monkeypatch):
    found = Sandbox()
    monkeypatch.setattr(al, "inside", found)
    allowed = []
    monkeypatch.setattr(m.net_module(), "main", lambda argv, out=print, **kw: allowed.append(argv) or 0)
    found.allowed = allowed
    return found


def test_a_companion_joins_the_running_sandbox(running, sandbox):
    """Codex beside a running Claude Code in a team image: what --with codex gives it - its defaults in the HOME, its
    telemetry off, its provider's hosts - and its own tmux session in the sandbox, checked against the lead."""
    run = running.make()
    plan = al.add_companion("web", "codex", dry_run=True, out=lambda line: None)
    assert plan["would"] == "live" and plan["opened"] == ["api.openai.com", "chatgpt.com", "auth.openai.com"]
    assert sandbox.calls == [] and not (running.session / "companion-codex.sh").exists(), "a dry run does nothing"
    result = al.add_companion("web", "codex", out=lambda line: None)
    assert result["added"] == "live" and result["verified"]["ok"] and result["session"] == "agent-codex"
    assert result["terminal"] == ["attach", "web", "--agent", "codex"] and result["login"] == "missing"
    # No login of the store or this host is copied in live: only a start writes a refreshed one back at the run's
    # end (a refresh token used up in the sandbox would leave the source's copy invalid). Codex signs in itself.
    assert not (running.home / ".codex/auth.json").exists() and "resume web --restart --with codex" in \
        result["message"]
    assert sandbox.allowed == [["allow", "web", "--allow-host", "api.openai.com", "--allow-host", "chatgpt.com",
                                "--allow-host", "auth.openai.com"]], "opened through net allow and its checks"
    script = (running.session / "companion-codex.sh").read_text()
    assert script.rstrip().endswith("exec codex") and "cd /work" in script
    assert "-c analytics.enabled=false" in script and "if codex -c " in script and "login --device-auth" in script, \
        "Codex's device sign-in where it has no login, its telemetry off (as the lead's start runs it)"
    for name, value in s.TELEMETRY_ENV["codex"]["off"].items():
        assert f"export {name}=" in script, name
    assert "export SANDBOX_AI_COMPANIONS=codex" in script
    config = (running.home / ".codex/config.toml").read_text()
    assert 'sandbox_mode = "danger-full-access"' in config, "Codex --with's own sandbox mode, as at a start"
    assert json.loads((run / "run.json").read_text())["companions_live"] == ["codex"]
    # Again: it runs there already.
    assert al.add_companion("web", "codex", out=lambda line: None)["added"] == "already"
    listed = al.list_agents("web")
    rows = {(row["agent"], row["kind"]): row for row in listed["agents"]}
    assert rows[("claude", "lead")]["terminal"] == ["attach", "web"]
    assert rows[("codex", "companion")]["how"] == "live" and rows[("codex", "companion")]["state"] == "running"
    assert listed["can"]["companion_live"] == ["opencode"] and "hermes" in listed["can"]["companion_restart"]
    assert listed["can"]["team"] is True
    # Removed: its tmux session ended, its script gone, out of the run.
    result = al.remove_companion("web", "codex", out=lambda line: None)
    assert result["removed"] == "live" and not (running.session / "companion-codex.sh").exists()
    assert json.loads((run / "run.json").read_text())["companions_live"] == []
    assert sandbox.sessions == set()


def test_what_a_running_sandbox_cannot_give_is_a_restart(running, sandbox):
    """Never half given: the refusal names the new start that gives it (resume --restart --with AGENT)."""
    running.make()
    for agent, why in (("hermes", "read-only configuration"), ("qwen", "read-only configuration")):
        with pytest.raises(al.Refused, match=why) as caught:
            al.add_companion("web", agent, out=lambda line: None)
        assert caught.value.code == "restart"
        assert caught.value.restart == ["resume", "web", "--restart", "--with", agent]
    running.make("plain", record={"image_agents": ["claude"]})
    with pytest.raises(al.Refused, match="image holds claude, not Codex") as caught:
        al.add_companion("plain", "codex", out=lambda line: None)
    assert caught.value.code == "restart"
    running.make("ruled", record={"rule_hooks": True})
    with pytest.raises(al.Refused, match="rules hold for the agent's own tools") as caught:
        al.add_companion("ruled", "codex", out=lambda line: None)
    running.make("older", record={"image_agents": None})
    with pytest.raises(al.Refused, match="older sandbox-ai"):
        al.add_companion("older", "codex", out=lambda line: None)
    dry = al.add_companion("plain", "codex", dry_run=True, out=lambda line: None)
    assert dry["would"] == "restart" and dry["restart"][-2:] == ["--with", "codex"]
    assert sandbox.calls == [] and sandbox.allowed == []


def test_a_restart_for_a_companion_keeps_the_ones_added_while_it_ran(running, sandbox):
    """Live matrix 2026-12-21: OpenCode joined a running start live; then `agents add START opencode2 --restart`
    started it again with --with opencode2 only - OpenCode's terminal was gone without a word ("OpenCode has no
    terminal"). The restart names the companions added while it ran too, so they come along."""
    running.make(record={"companions_live": ["opencode"]})
    with pytest.raises(al.Refused, match="read-only configuration") as caught:
        al.add_companion("web", "hermes", out=lambda line: None)
    assert caught.value.restart == ["resume", "web", "--restart", "--with", "hermes", "--with", "opencode"]
    assert "--with hermes --with opencode" in str(caught.value)


def test_a_companion_keeps_every_check_of_a_start(running, sandbox, monkeypatch):
    running.make()
    with pytest.raises(al.Refused, match="is the agent of web already"):
        al.add_companion("web", "claude", out=lambda line: None)
    # The administrator's policy, as at a start.
    monkeypatch.setattr(s, "load_policy", lambda path=None: {"forbid": ["--with"]})
    with pytest.raises(al.Refused, match="--with.*policy"):
        al.add_companion("web", "codex", out=lambda line: None)
    monkeypatch.setattr(s, "load_policy", lambda path=None: {})
    # --offline / --llm keep the companion's provider out, as check_companions says at a start.
    running.make("offline", options=["--backend", "podman", "--offline"])
    with pytest.raises(al.Refused, match="this run is --offline - no network at all"):
        al.add_companion("offline", "codex", out=lambda line: None)
    # The mode the run has now (a stricter one than its options say).
    running.make("strict", record={"mode": {"name": "paranoid", "refuses": []}})
    with pytest.raises(al.Refused, match="security mode paranoid"):
        al.add_companion("strict", "codex", out=lambda line: None)
    assert sandbox.calls == [] and sandbox.allowed == []


def test_a_companion_whose_process_is_not_confined_as_the_lead_is_ended(running, sandbox):
    run = running.make()
    sandbox.verified = False
    with pytest.raises(al.Refused, match="no_new_privs is off - it was ended again") as caught:
        al.add_companion("web", "codex", out=lambda line: None)
    assert caught.value.code == "refused" and caught.value.data["verified"]["ok"] is False
    assert not (running.session / "companion-codex.sh").exists()
    assert "companions_live" not in json.loads((run / "run.json").read_text())


def test_a_companion_of_the_start_is_not_removed_while_it_runs(running, sandbox):
    running.make(record={"companions": ["codex"]})
    with pytest.raises(al.Refused, match="--with at its start"):
        al.add_companion("web", "codex", out=lambda line: None)
    with pytest.raises(al.Refused, match="drop-option with=codex") as caught:
        al.remove_companion("web", "codex", out=lambda line: None)
    assert caught.value.restart == ["resume", "web", "--restart", "--drop-option", "with=codex"]


def test_a_companion_of_the_start_has_a_terminal_of_its_own(running, sandbox, monkeypatch):
    """0.2.53 (the user 2026-11-29: several agents in one session, each used in a terminal of its own): an agent --with
    of the start runs in its tmux session agent-AGENT - listed with its terminal, attached by its name."""
    running.make(record={"companions": ["codex", "qwen"], "companion_tabs": ["codex", "qwen"]})
    sandbox.sessions.update({"agent-codex"})  # (qwen's has ended: its program and the shell after it exited)
    listed = al.list_agents("web")
    rows = {(row["agent"], row["kind"]): row for row in listed["agents"]}
    assert rows[("codex", "companion")] == {**rows[("codex", "companion")], "how": "start", "state": "running",
                                            "terminal": ["attach", "web", "--agent", "codex"]}
    assert rows[("qwen", "companion")]["state"] == "in-image" and rows[("qwen", "companion")]["terminal"] is None
    with pytest.raises(al.Refused, match="its terminal is sandbox-ai attach web --agent codex") as caught:
        al.add_companion("web", "codex", out=lambda line: None)
    assert caught.value.code == "exists"
    shells, given = [], []
    monkeypatch.setattr(al.sessions(), "shell", lambda key, argv, tty=None: shells.append((argv, tty)) or 0)
    monkeypatch.setattr(al.sessions(), "tmux_options_now", lambda key, data: given.append(key))
    assert al.attach("web", "codex") == 0
    # (the options in a call of their own: one an older tmux refuses keeps the attach - 0.2.90 review L2)
    assert shells == [(["tmux", "-u", "attach-session", "-t", "=agent-codex"], True)] and len(given) == 1


def test_a_companion_without_a_terminal_is_said_how_to_get_one(running, sandbox):
    running.make(record={"companions": ["codex"]})  # (--no-companion-tabs, or a start before 0.2.53)
    rows = {(row["agent"], row["kind"]): row for row in al.list_agents("web")["agents"]}
    assert rows[("codex", "companion")]["state"] == "in-image" and rows[("codex", "companion")]["terminal"] is None
    with pytest.raises(al.Refused, match="without a terminal of its own.*sandbox-ai resume web --restart"):
        al.attach("web", "codex")
    with pytest.raises(al.Refused, match="has no terminal in web"):
        al.attach("web", "opencode")


def test_the_command_answers_in_json(running, sandbox, capsys):
    running.make()
    out = []
    assert al.main(["add", "web", "hermes", "--json"], out=out.append) == 1
    refusal = json.loads(out[-1])
    assert refusal["ok"] is False and refusal["code"] == "restart" and refusal["restart"][-1] == "hermes"
    assert al.main(["add", "web", "opencode", "--json"], out=out.append) == 0
    added = json.loads(out[-1])
    assert added["ok"] and added["kind"] == "companion" and added["opened"] == ["opencode.ai"]
    script = (running.session / "companion-opencode.sh").read_text()
    assert "OPENCODE_CONFIG_CONTENT" in script and '"share": "disabled"' in script
    assert al.main(["list", "web", "--json"], out=out.append) == 0
    assert {row["agent"] for row in json.loads(out[-1])["agents"]} == {"claude", "opencode"}
    assert al.main(["remove", "web", "opencode", "--json"], out=out.append) == 0
    assert json.loads(out[-1])["removed"] == "live"


def test_the_companions_variables_are_those_a_start_with_it_sets():
    """live_companion_environment against the launcher's own environment of a start with --with AGENT: every
    variable it writes into the companion's script has the value that start gives it."""
    for lead, agent in (("claude", "codex"), ("codex", "claude"), ("claude", "opencode")):
        for extra in ([], ["--telemetry", "strict"], ["--dangerously-skip-permissions"]):
            a = s.parse_args([lead, "--with", agent, "--no-auth", *extra])
            live = s.live_companion_environment(a, agent)
            start = s.telemetry_environment(a)
            for name in s.TELEMETRY_ENV[agent]["off"]:
                assert live[name] == start[name], (agent, name)
            if "--dangerously-skip-permissions" in extra:
                assert all(live[k] == v for k, v in s.DANGER_ENV[agent].items())
            assert live["SANDBOX_AI_COMPANIONS"] == agent


# --- the program that runs inside the sandbox -------------------------------------------------------------------------

FAKE_TMUX = r'''#!/bin/sh
echo "$*" >> "$FAKE_TMUX_LOG"
case "$1" in
  has-session) [ -f "$FAKE_TMUX_DIR/has" ] && exit 0; exit 1 ;;
  new-session) touch "$FAKE_TMUX_DIR/has"; exit 0 ;;
  kill-session) rm -f "$FAKE_TMUX_DIR/has"; exit 0 ;;
  display-message)
    case "$4" in sandbox:agent) echo 100 ;; *) echo 200 ;; esac; exit 0 ;;
  list-sessions) echo sandbox; [ -f "$FAKE_TMUX_DIR/has" ] && echo agent-codex; exit 0 ;;
esac
exit 1
'''

STATUS = """Name:\tx
Uid:\t1000\t1000\t1000\t1000
Gid:\t1000\t1000\t1000\t1000
CapInh:\t0000000000000000
CapPrm:\t0000000000000000
CapEff:\t0000000000000000
CapBnd:\t0000000000000000
CapAmb:\t0000000000000000
NoNewPrivs:\t{nnp}
Seccomp:\t2
Seccomp_filters:\t1
"""


def fake_proc(root, pid, nnp="1", net="net:[4026532001]"):
    folder = root / str(pid)
    (folder / "ns").mkdir(parents=True)
    (folder / "attr").mkdir()
    (folder / "status").write_text(STATUS.format(nnp=nnp))
    (folder / "attr" / "current").write_text("unconfined\n")
    for name in ("mnt", "pid", "ipc", "uts", "user", "cgroup"):
        os.symlink(f"{name}:[40265320{len(name)}0]", folder / "ns" / name)
    os.symlink(net, folder / "ns" / "net")


def inside_run(tmp_path, action, proc):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "tmux").write_text(FAKE_TMUX)
    (bin_dir / "tmux").chmod(0o755)
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "FAKE_TMUX_LOG": str(tmp_path / "tmux.log"),
           "FAKE_TMUX_DIR": str(tmp_path)}
    done = subprocess.run([sys.executable, "-I", "-S", "-c", al.INSIDE, str(proc), action, "codex",
                           "/sandbox/session/companion-codex.sh"], env=env, capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_inside_the_companion_is_started_by_tmux_and_compared_with_the_lead(tmp_path):
    proc = tmp_path / "proc"
    fake_proc(proc, 100)
    fake_proc(proc, 200)
    answer = inside_run(tmp_path, "start", proc)
    assert answer["started"] and answer["verified"]["ok"], answer
    assert answer["verified"]["checks"]["reference"] == "the agent"
    assert answer["verified"]["checks"]["namespaces"] == "same"
    log = (tmp_path / "tmux.log").read_text()
    assert "new-session -d -s agent-codex -n codex -c /work sh /sandbox/session/companion-codex.sh" in log
    assert inside_run(tmp_path, "start", proc) == {"started": False, "already": True}
    assert inside_run(tmp_path, "list", proc) == {"sessions": ["agent-codex"]}
    assert inside_run(tmp_path, "stop", proc) == {"stopped": True}


@pytest.mark.parametrize("change, problem", [({"nnp": "0"}, "no_new_privs is off"),
                                             ({"net": "net:[4026539999]"}, "ns:net differs from the agent's")])
def test_inside_a_companion_confined_otherwise_is_ended(tmp_path, change, problem):
    proc = tmp_path / "proc"
    fake_proc(proc, 100)
    fake_proc(proc, 200, **change)
    answer = inside_run(tmp_path, "start", proc)
    assert answer["started"] and answer["ended"] and not answer["verified"]["ok"]
    assert problem in answer["verified"]["problems"]
    assert "kill-session -t =agent-codex" in (tmp_path / "tmux.log").read_text()


def test_a_companion_tab_whose_program_ended_is_started_again_by_agents_add(running, sandbox, monkeypatch):
    """Review 2026-12-02 r3-9: a companion of the start whose program exited (its tmux session gone) was refused by
    `agents add` ("its terminal is attach ...") and `attach` failed: nothing started it again short of a restart.
    Both look at whether its tmux session is there; add starts it again, as a live add does, in its own tmux session."""
    run = running.make(record={"companions": ["codex"], "companion_tabs": ["codex"]})
    # (it runs: as before, add says where its terminal is)
    sandbox.sessions.add("agent-codex")
    with pytest.raises(al.Refused, match="its terminal is sandbox-ai attach web --agent codex") as caught:
        al.add_companion("web", "codex", out=lambda line: None)
    assert caught.value.code == "exists"
    # (it ended)
    sandbox.sessions.clear()
    shells = []
    monkeypatch.setattr(al.sessions(), "shell", lambda key, argv, tty=None: shells.append((argv, tty)) or 0)
    with pytest.raises(al.Refused, match="program in web ended.*sandbox-ai agents add web codex") as caught:
        al.attach("web", "codex")
    assert shells == [] and caught.value.code == "ended"
    plan = al.add_companion("web", "codex", dry_run=True, out=lambda line: None)
    assert plan["would"] == "live" and plan["revive"] is True and sandbox.sessions == set()
    result = al.add_companion("web", "codex", out=lambda line: None)
    assert result["added"] == "live" and sandbox.sessions == {"agent-codex"} and result["verified"]["ok"]
    assert "runs again" in result["message"]
    recorded = json.loads((run / "run.json").read_text())
    assert recorded.get("companions_live", []) == [] and recorded["companions"] == ["codex"], \
        "it stays the start's own companion: no second row"
    rows = [row for row in al.list_agents("web")["agents"] if row["agent"] == "codex"]
    assert [(row["how"], row["state"]) for row in rows] == [("start", "running")]
    assert al.attach("web", "codex") == 0 and shells == [(["tmux", "-u", "attach-session", "-t", "=agent-codex"], True)]
