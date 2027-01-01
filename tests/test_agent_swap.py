"""The session's own agent swapped (0.2.53, `sandbox-ai agents swap START AGENT`). The user 2026-11-29
(/work/new-todos.txt): "feature erreichbar ueber sessions/terminals -> (haupt-) agenten austauschen, macht dann sicher
neustart des projektes notwendig, aber wenn man mal claude durch codex ersetzen will". Everything but the agent stays
(name, workspaces, mounts, network rules, MCP servers, services, approvals); the new agent gets a HOME of its own, the
old one's is parked in the session's folder and comes back - with its conversation and its own options - when it is
swapped back."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from live_fakes import Host

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = load("sandbox_sessions_swap_test", "sessions.py")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))


def make(name="web", agent="claude", options=("--workspace", "/srv/w", "--backend", "podman"), **more):
    directory = m.session_dir(name)
    for path in (directory, directory / "home", directory / "tmux"):
        path.mkdir(parents=True, exist_ok=True)
    data = {"agent": agent, "options": list(options), "agent_args": [], "backend": "podman", "workspace": "/srv/w",
            "cwd": "/", "created": "2026-11-29T00:00:00Z", "pod": f"agent-session-{name}", "name": name,
            "ready": True, **more}
    m.save(name, data)
    return directory


@pytest.fixture
def started(monkeypatch):
    """The checks of a start and the start itself stood in for: what was checked, stopped and started."""
    found = {"checked": [], "stopped": [], "resumed": []}
    monkeypatch.setattr(m, "check_servers", lambda name, data, **kw: None)
    monkeypatch.setattr(m, "check_start", lambda name, data, **kw: found["checked"].append(dict(data)))
    monkeypatch.setattr(m, "space_problem_for_restart", lambda name, data: None)
    monkeypatch.setattr(m, "resume", lambda name, *a, **kw: found["resumed"].append(m.load(name)) or 0)
    monkeypatch.setattr(m, "stop", lambda name, timeout=30, by=None, canary=None: found["stopped"].append(by) or 0)
    return found


def test_the_old_agents_own_options_are_parked_and_it_leaves_with(monkeypatch):
    make(options=["--workspace", "/srv/w", "--model", "opus", "--effort", "high", "--with", "codex,qwen",
                  "--allow-host", "example.org", "--mcp", "demo", "--llm-for", "codex=x", "-D"])
    kept, own = m.swap_split(m.load("web"), "codex")
    assert own == ["--model", "opus", "--effort", "high"]
    assert kept == ["--workspace", "/srv/w", "--with", "qwen", "--allow-host", "example.org", "--mcp", "demo",
                    "--dangerously-skip-permissions"]
    # an image of its own that does not hold the new agent is the old agent's; a team image that does is kept
    make("img", options=["--image", "localhost/claude-sandbox:latest"])
    assert m.swap_split(m.load("img"), "codex") == ([], ["--image", "localhost/claude-sandbox:latest"])
    make("team", options=["--image", "localhost/team-sandbox:latest", "--with", "codex"])
    assert m.swap_split(m.load("team"), "codex")[0] == ["--image", "localhost/team-sandbox:latest"]


def test_swap_and_swap_back_keep_each_agents_home_and_conversation(started):
    directory = make(options=["--workspace", "/srv/w", "--model", "opus", "--allow-host", "example.org"],
                     agent_args=["--verbose"])
    (directory / "home" / ".claude").mkdir()
    (directory / "home" / ".claude" / "conversation.jsonl").write_text("claude's")
    (directory / "home-manifest.json").write_text("{}")
    m.swap("web", "codex", out=lambda line: None)
    data = m.load("web")
    assert data["agent"] == "codex" and data["options"] == ["--workspace", "/srv/w", "--allow-host", "example.org"]
    assert data["agent_args"] == [] and data["ready"] is False, "a fresh agent: nothing to continue"
    assert started["checked"][0]["agent"] == "codex", "its new start checked first"
    assert started["stopped"] == [], "a stopped session is not stopped again"
    parked = directory / "homes" / "claude"
    assert (parked / "home" / ".claude" / "conversation.jsonl").read_text() == "claude's"
    assert (parked / "home-manifest.json").exists() and not (directory / "home-manifest.json").exists()
    assert json.loads((parked / "swapped.json").read_text()) == {"agent_args": ["--verbose"], "ready": True,
                                                                  "options": ["--model", "opus"]}
    assert list((directory / "home").iterdir()) == [] and (directory / "home").stat().st_mode & 0o777 == 0o700
    (directory / "home" / ".codex").mkdir()
    # back: Claude Code's HOME, conversation, arguments and own options again; Codex's is parked
    plan = m.swap_plan("web", "claude")
    assert plan["back"] and plan["ready"] and plan["agent_args"] == ["--verbose"]
    m.swap("web", "claude", out=lambda line: None)
    data = m.load("web")
    assert data["agent"] == "claude" and data["ready"] is True and data["agent_args"] == ["--verbose"]
    assert data["options"] == ["--workspace", "/srv/w", "--allow-host", "example.org", "--model", "opus"]
    assert (directory / "home" / ".claude" / "conversation.jsonl").read_text() == "claude's"
    assert (directory / "home-manifest.json").exists() and not (directory / "homes" / "claude").exists()
    assert (directory / "homes" / "codex" / "home" / ".codex").is_dir()
    assert len(started["resumed"]) == 2


def test_a_running_session_is_stopped_first_and_said_so(started, monkeypatch):
    make()
    monkeypatch.setattr(m, "status", lambda name, data: "running")
    monkeypatch.setattr(m.starts().keep_module(), "remember_running", lambda name: None)
    said = []
    m.swap("web", "codex", out=said.append)
    assert started["stopped"] == ["sandbox-ai agents swap web codex (its agent replaced)"]
    assert said[0] == "web: stopping it to start it again with codex"


def test_a_start_that_would_be_refused_changes_nothing(started, monkeypatch):
    directory = make()
    (directory / "home" / "mine").write_text("x")

    def refuse(name, data, **kw):
        raise ValueError("a start with these options would be refused, so nothing was changed:\n  agent-sandbox: no")
    monkeypatch.setattr(m, "check_start", refuse)
    with pytest.raises(ValueError, match="web keeps claude \\(nothing was changed\\)"):
        m.swap("web", "codex", out=lambda line: None)
    assert m.load("web")["agent"] == "claude" and (directory / "home" / "mine").exists()
    assert not (directory / "homes").exists() and started["resumed"] == [] and started["stopped"] == []


def test_what_cannot_be_swapped_says_why():
    make()
    with pytest.raises(ValueError, match="Claude Code is the agent of web already"):
        m.swap_plan("web", "claude")
    with pytest.raises(ValueError, match="no agent nobody"):
        m.swap_plan("web", "nobody")
    make("gone", keep=False)
    with pytest.raises(ValueError, match="keeps no HOME"):
        m.swap_plan("gone", "codex")
    text = m.swap_text(m.swap_plan("web", "codex"))
    assert "Codex takes Claude Code's place - it starts with Codex" in text
    assert "sandbox-ai agents swap web claude" in text and "approvals" in text


# --- the command --------------------------------------------------------------------------------------------------------

def test_the_command_asks_first_and_its_help_says_it(tmp_path):
    host = Host(tmp_path / "h")
    directory = host.home / ".local/state/sandbox-ai/sessions/web"
    (directory / "home").mkdir(parents=True)
    (directory / "home").chmod(0o700)  # (a session HOME is the agent's alone: launcher-r1 F8)
    (directory / "session.json").write_text(json.dumps({
        "agent": "claude", "options": ["--backend", "podman"], "agent_args": [], "backend": "podman",
        "workspace": str(host.workspace), "cwd": str(host.workspace), "created": "2026-11-29T00:00:00Z",
        "pod": "agent-session-web", "name": "web", "ready": True}))
    helped = " ".join(host.run("agents", "swap", "--help").stdout.split())
    assert "Replace the agent of the kept start START by AGENT" in helped and "--yes" in helped
    dry = host.run("agents", "swap", "web", "codex", "--dry-run", "--json")
    assert dry.returncode == 0, dry.stderr
    plan = json.loads(dry.stdout)
    assert plan["dry_run"] and plan["from"] == "claude" and plan["agent"] == "codex" and plan["state"] == "stopped"
    asked = host.run("agents", "swap", "web", "codex")
    assert asked.returncode == 1 and "Not swapped without your word: add --yes" in asked.stderr
    assert json.loads((directory / "session.json").read_text())["agent"] == "claude"
    same = host.run("agents", "swap", "web", "claude", "--yes")
    assert same.returncode == 1 and "is the agent of web already" in same.stderr


def test_e2e_swap_through_sandbox_ai_parks_the_home_and_starts_the_new_agent(tmp_path):
    """Through ./sandbox-ai with Podman faked: the new start is checked (the launcher's own dry run), the HOME
    parked, the session started with Codex - which gets as far as making its pod (the fake Podman's end)."""
    host = Host(tmp_path / "h")
    host.add_image("localhost/codex-sandbox:latest")
    directory = host.home / ".local/state/sandbox-ai/sessions/web"
    (directory / "home" / ".claude").mkdir(parents=True)
    (directory / "home").chmod(0o700)  # (a session HOME is the agent's alone: launcher-r1 F8)
    (directory / "home" / ".claude" / "conversation.jsonl").write_text("claude's")
    (directory / "session.json").write_text(json.dumps({
        "agent": "claude", "options": ["--backend", "podman", "--no-provider-defaults", "--model", "opus"],
        "agent_args": [], "backend": "podman", "workspace": str(host.workspace), "cwd": str(host.workspace),
        "created": "2026-11-29T00:00:00Z", "pod": "agent-session-web", "name": "web", "ready": True}))
    done = host.run("agents", "swap", "web", "codex", "--yes", timeout=600)
    data = json.loads((directory / "session.json").read_text())
    assert data["agent"] == "codex" and data["options"] == ["--backend", "podman", "--no-provider-defaults"], \
        done.stderr
    assert (directory / "homes/claude/home/.claude/conversation.jsonl").read_text() == "claude's"
    assert json.loads((directory / "homes/claude/swapped.json").read_text())["options"] == ["--model", "opus"]
    assert host.stop_path.exists(), "Codex's start went as far as its pod: " + done.stderr[-2000:]
    assert "codex starts with a HOME of its own" in done.stdout
    assert "starting stopped session web with codex for the first time" in done.stderr
    # (the fake Podman ends every start at its pod: said, with both ways on)
    assert done.returncode == 1 and "now has codex as its agent, but its start failed" in done.stderr
    assert "Start it again: sandbox-ai resume web; or swap back: sandbox-ai agents swap web claude" in done.stderr


def test_a_teams_start_is_not_swapped(monkeypatch):
    make()
    al = load("agents_live_swap_test", "agents_live.py")
    monkeypatch.setattr(al, "team_of", lambda name: {"name": "app", "role": "lead", "members": ["claude"]})
    monkeypatch.setattr(al, "sessions", lambda: m)
    with pytest.raises(al.Refused, match="lead of the team app.*team add-member app codex"):
        al.swap_agent("web", "codex", yes=True, out=lambda line: None)
    assert m.load("web")["agent"] == "claude"


def test_the_old_agents_login_and_config_options_leave_with_it():
    """Review 2026-12-02 r3-5: --auth-file stayed and prepare_home copied Claude's credential JSON to Codex's auth
    path; --auth-from-session (the old agent's login) and --local-config (OpenCode only) stayed too."""
    make(options=["--workspace", "/srv/w", "--auth-file", "/srv/claude.json", "--local-config", "/srv/oc.json",
                  "--auth-from-session", "other", "--allow-host", "example.org"])
    kept, own = m.swap_split(m.load("web"), "codex")
    assert kept == ["--workspace", "/srv/w", "--allow-host", "example.org"]
    assert own == ["--auth-file", "/srv/claude.json", "--local-config", "/srv/oc.json", "--auth-from-session", "other"]


def swap_live(monkeypatch):
    al = load("agents_live_swap_dry_test", "agents_live.py")
    monkeypatch.setattr(al, "team_of", lambda name: None)
    monkeypatch.setattr(al, "sessions", lambda: m)
    return al


def test_the_dry_run_makes_the_checks_of_the_real_swap(started, monkeypatch):
    """Review 2026-12-02 r3-2: `agents swap --dry-run` promised a swap that --yes then refused (a trusted
    .sandbox-ai.json whose "agent" is the old agent). The dry run refuses with the same words, changing nothing."""
    make()
    al = swap_live(monkeypatch)

    def refuse(name, data, **kw):
        raise ValueError("/srv/w/.sandbox-ai.json is for claude (the project file's \"agent\"), and this start runs "
                         "codex: it would not apply")
    monkeypatch.setattr(m, "check_start", refuse)
    with pytest.raises(al.Refused, match="web keeps claude \\(nothing was changed\\).*the project file's \"agent\""):
        al.swap_agent("web", "codex", dry_run=True, out=lambda line: None)
    assert started["stopped"] == [] and started["resumed"] == [] and not (m.session_dir("web") / "homes").exists()
    # and it says what to change in that case
    with pytest.raises(al.Refused, match="set \"agent\" to \"codex\" in the project file"):
        al.swap_agent("web", "codex", dry_run=True, out=lambda line: None)
    # a clean dry run still says what it would do, after the same checks (new start checked as the real one)
    monkeypatch.setattr(m, "check_start", lambda name, data, **kw: started["checked"].append((dict(data), kw)))
    result = al.swap_agent("web", "codex", dry_run=True, out=lambda line: None)
    assert result["dry_run"] is True and started["checked"][0][0]["agent"] == "codex"
    assert started["checked"][0][1] == {"lookup": True}


def test_the_swap_text_says_the_companions_go_with_the_parked_home():
    """Review 2026-12-02 r3-10: the companions' conversations are in the HOME that is parked."""
    make()
    text = m.swap_text(m.swap_plan("web", "codex"))
    assert "companions' conversations go with the parked HOME" in text


def test_a_swap_that_fails_midway_puts_the_old_home_back(started, monkeypatch):
    """Review 2026-12-02 r3-8: park_home moved home/ first; a failure after it (no space for swapped.json, the saved
    record) left the old agent's HOME stranded in homes/. It is moved back, and nothing is changed."""
    directory = make()
    (directory / "home" / "mine").write_text("x")
    (directory / "home-manifest.json").write_text("{}")
    real_unpark = m.unpark_home

    def full(name, agent):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(m, "unpark_home", full)
    with pytest.raises(OSError):
        m.swap("web", "codex", out=lambda line: None)
    assert (directory / "home" / "mine").read_text() == "x" and (directory / "home-manifest.json").exists()
    assert not (directory / "homes" / "claude").exists() and m.load("web")["agent"] == "claude"
    # a failure when the new agent's record is saved: the new agent's HOME goes back to its parking place too
    monkeypatch.setattr(m, "unpark_home", real_unpark)
    real_save = m.save

    def save_fails(name, data):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(m, "save", save_fails)
    with pytest.raises(OSError):
        m.swap("web", "codex", out=lambda line: None)
    monkeypatch.setattr(m, "save", real_save)
    assert (directory / "home" / "mine").read_text() == "x" and (directory / "home-manifest.json").exists()
    assert m.load("web")["agent"] == "claude" and not (directory / "homes" / "claude").exists()
