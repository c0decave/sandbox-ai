"""Agents and teams added while a session runs, end to end through ./sandbox-ai (live_fakes.Host: Podman and tmux
faked on PATH). The running session's supervisor is a process of the test with the real control server
(runtime.control_server) on its run's control socket, and its sandbox's shell relay is the real one
(runtime.shell_relay) in a thread here - with a fake tmux on its PATH and a fake /proc tree in place of the
sandbox's (the one thing a host without the sandbox cannot give: a process under Firejail's filter and without
capabilities to compare).
"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import pytest

from live_fakes import Host, ROOT


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("agent_sandbox_agents_e2e", "agent_sandbox.py")
rt = s.RUNTIME

FAKE_TMUX = r'''#!/bin/sh
echo "$*" >> "$FAKE_INSIDE_DIR/tmux.log"
case "$1" in
  has-session) [ -f "$FAKE_INSIDE_DIR/agent-codex" ] && exit 0; exit 1 ;;
  new-session) touch "$FAKE_INSIDE_DIR/agent-codex"; exit 0 ;;
  kill-session) rm -f "$FAKE_INSIDE_DIR/agent-codex"; exit 0 ;;
  display-message) case "$4" in sandbox:agent) echo 100 ;; *) echo 200 ;; esac; exit 0 ;;
  list-sessions) echo sandbox; [ -f "$FAKE_INSIDE_DIR/agent-codex" ] && echo agent-codex; exit 0 ;;
esac
exit 1
'''

STATUS = ("Uid:\t1000\t1000\t1000\t1000\nGid:\t1000\t1000\t1000\t1000\n" + "".join(
    f"{cap}:\t0000000000000000\n" for cap in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"))
    + "NoNewPrivs:\t1\nSeccomp:\t2\nSeccomp_filters:\t1\n")


def fake_proc(root, pid):
    folder = root / str(pid)
    (folder / "ns").mkdir(parents=True)
    (folder / "attr").mkdir()
    (folder / "status").write_text(STATUS)
    (folder / "attr" / "current").write_text("unconfined\n")
    for name in ("mnt", "pid", "net", "ipc", "uts", "user", "cgroup"):
        os.symlink(f"{name}:[4026532000]", folder / "ns" / name)


@pytest.fixture
def web(monkeypatch):
    """A running session "web" (Claude Code in a team image) of HOST's user: its supervisor, its run with the real
    control server, its shell relay."""
    short = Path(tempfile.mkdtemp(prefix="ale-", dir="/tmp"))
    host = Host(short)
    state = host.home / ".local/state/sandbox-ai/sessions/web"
    tmux = state / "tmux"
    session = state / "session"
    agent_home = state / "home"
    for folder in (agent_home, tmux, session):
        folder.mkdir(parents=True)
    supervisor = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)", "agent_sandbox.py",
                                   "--tmux-socket-dir", str(tmux)])
    (state / "session.json").write_text(json.dumps({
        "agent": "claude", "options": ["--backend", "podman", "--no-provider-defaults"], "agent_args": [],
        "backend": "podman", "workspace": str(host.workspace), "cwd": str(host.workspace),
        "created": "2026-11-25T01:00:00Z", "pod": "agent-session-web", "name": "web", "pid": supervisor.pid,
        "started": "2026-11-25T01:00:01Z"}))
    run = host.runtime / "sandbox-ai/runs/session-web"
    run.mkdir(parents=True)
    (run / "run.json").write_text(json.dumps({
        "run": "session-web", "agent": "claude", "kind": "agent", "backend": "podman", "name": "web",
        "pid": supervisor.pid, "start": "web", "workspace": str(host.workspace), "session": "agent-session-web",
        "session_dir": str(session), "agent_home": str(agent_home), "mcp_live": True, "mcp_servers": [],
        "mode": {"name": "medium", "refuses": []}, "companions": [], "image_agents": ["claude", "codex", "opencode"],
        "rule_hooks": False}))
    stop = threading.Event()
    relays = rt.McpRelays(run_dir=short / "relays", log=short / "calls.jsonl", live=True)
    control = threading.Thread(target=rt.control_server, args=(run / "control.sock", rt.RuntimeNetwork(
        {}, None, lambda script: None), stop, [], None, None, relays), daemon=True)
    control.start()
    # The sandbox's shell relay: the real one, its commands run with a fake tmux and a fake /proc.
    inside = short / "inside"
    (inside / "bin").mkdir(parents=True)
    (inside / "bin" / "tmux").write_text(FAKE_TMUX)
    (inside / "bin" / "tmux").chmod(0o755)
    for pid in (100, 200):
        fake_proc(inside / "proc", pid)
    monkeypatch.setenv("PATH", f"{inside / 'bin'}:{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_INSIDE_DIR", str(inside))
    real_request = rt.shell_request

    def request(payload):
        argv, tty, term = real_request(payload)
        return [str(inside / "proc") if word == "/proc" else word for word in argv], tty, term
    monkeypatch.setattr(rt, "shell_request", request)
    relay = threading.Thread(target=rt.shell_relay, args=(str(tmux / "shell.sock"), str(host.workspace)),
                             daemon=True)
    relay.start()
    deadline = time.monotonic() + 10
    while not ((tmux / "shell.sock").exists() and (run / "control.sock").exists()) and time.monotonic() < deadline:
        time.sleep(0.05)
    host.session, host.run_dir, host.inside, host.agent_home = session, run, inside, agent_home
    yield host
    stop.set()
    supervisor.kill()
    supervisor.wait()
    shutil.rmtree(short, ignore_errors=True)


def as_json(done):
    assert "Traceback" not in done.stderr, done.stderr
    return json.loads(done.stdout)


def test_a_companion_joins_a_running_session_through_sandbox_ai(web):
    dry = as_json(web.run("agents", "add", "web", "codex", "--dry-run", "--json"))
    assert dry["ok"] and dry["would"] == "live" and dry["opened"] == []
    added = web.run("agents", "add", "web", "codex", "--json")
    result = as_json(added)
    assert added.returncode == 0 and result["added"] == "live" and result["verified"]["ok"], result
    assert result["verified"]["checks"]["reference"] == "the agent"
    assert result["terminal"] == ["attach", "web", "--agent", "codex"]
    log = (web.inside / "tmux.log").read_text()
    assert "new-session -d -s agent-codex -n codex -c /work sh /sandbox/session/companion-codex.sh" in log
    script = (web.session / "companion-codex.sh").read_text()
    assert script.rstrip().endswith("exec codex")
    assert 'sandbox_mode = "danger-full-access"' in (web.agent_home / ".codex/config.toml").read_text()
    listed = as_json(web.run("agents", "list", "web", "--json"))
    rows = {(row["agent"], row["kind"]): row for row in listed["agents"]}
    assert rows[("codex", "companion")]["state"] == "running" and listed["can"]["team"] is True
    assert "opencode" in listed["can"]["companion_live"] and "hermes" in listed["can"]["companion_restart"]
    removed = as_json(web.run("agents", "remove", "web", "codex", "--json"))
    assert removed["removed"] == "live" and not (web.session / "companion-codex.sh").exists()
    assert "kill-session -t =agent-codex" in (web.inside / "tmux.log").read_text()


def test_a_companion_of_the_start_is_listed_with_its_own_terminal(web):
    """0.2.53, the user 2026-11-29 ("mehrere unterschiedliche agents ... in einer session ... alle seperat in terminal
    bedienen"): the start's --with codex runs in the tmux session agent-codex the guard started - `agents list`
    through ./sandbox-ai names its terminal (asked inside the sandbox), `list --json` its tab."""
    record = json.loads((web.run_dir / "run.json").read_text())
    record.update(companions=["codex"], companion_tabs=["codex"])
    (web.run_dir / "run.json").write_text(json.dumps(record))
    (web.inside / "agent-codex").touch()  # (the fake tmux: its session is there)
    listed = as_json(web.run("agents", "list", "web", "--json"))
    rows = {(row["agent"], row["kind"]): row for row in listed["agents"]}
    assert rows[("codex", "companion")]["state"] == "running"
    assert rows[("codex", "companion")]["terminal"] == ["attach", "web", "--agent", "codex"]
    assert "list-sessions" in (web.inside / "tmux.log").read_text(), "asked inside the sandbox"
    entry = next(e for e in as_json(web.run("list", "--json")) if e["name"] == "web")
    assert entry["agent_tabs"] == ["codex"] and entry["companions"] == ["codex"]
    again = web.run("agents", "add", "web", "codex")
    assert again.returncode == 1 and "its terminal is sandbox-ai attach web --agent codex" in again.stderr


def test_what_needs_a_restart_is_refused_with_it(web):
    done = web.run("agents", "add", "web", "hermes", "--json")
    refusal = as_json(done)
    assert done.returncode == 1 and refusal["code"] == "restart"
    assert refusal["restart"] == ["resume", "web", "--restart", "--with", "hermes"]
    assert "read-only configuration" in refusal["error"]
    plain = web.run("agents", "add", "web", "hermes")
    assert plain.returncode == 1 and "sandbox-ai resume web --restart --with hermes" in plain.stderr
    assert not (web.inside / "tmux.log").exists(), "nothing ran in the sandbox"


def test_a_team_whose_board_cannot_start_leaves_nothing(web):
    """team from-session through ./sandbox-ai: the board's server cannot start here (the fake Podman stops at its
    pod): refused, and nothing of the team is left - the session runs on as it was."""
    done = web.run("team", "from-session", "web", "--json", timeout=600)
    refusal = as_json(done)
    assert done.returncode == 1 and refusal["ok"] is False, refusal
    assert web.run("team", "list").stdout.strip() == ""
    assert not (web.home / ".local/state/sandbox-ai/teams/web").exists()
    run = json.loads((web.run_dir / "run.json").read_text())
    assert run["mcp_servers"] == []
