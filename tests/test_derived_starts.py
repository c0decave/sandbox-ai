"""Check 2 of "several agents" (2026-11-28, docs/reviews/multi-agent-2026-11-28/check-2-code.md): every start
sandbox-ai makes ON BEHALF OF another start - a team's members (team start, team from-session + add-member), a
lead's helper (--helper, agents add --helper, mcp attach --helper --live), a companion added while a sandbox runs
(agents add), Cairn's workers - checked against what its parent was given.

Each finding of the review has a test here marked xfail(strict=True, reason="finding N"): the file is green as the
code is, and a test turns red (XPASS) when its finding is fixed - then the marker goes. What works has a plain test:
the matrix is the regression suite. The reported cases another branch fixes (feature/agents-with-llm) are marked
"reported K1/K2/K3".

How: the launcher's own functions (mcp.start_arguments, add_helpers, server_network, helper_command; team.py's
from_session/add_member with only the board's live attach stood in for), and the real ./sandbox-ai entry point with
Podman and tmux faked (tests/live_fakes.py) for dry runs and for `agents add` against a running session whose shell
relay and control server are the real ones (as tests/test_agents_live_e2e.py does).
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
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from live_fakes import Host  # noqa: E402


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


team = load("team_derived_starts", "team.py")
m = load("mcp_derived_starts", "mcp.py")
s = m.launcher()
team._loaded["mcp_for_team"] = m

LAN_SERVER = "http://192.168.1.20:1234"
BYPASS = "192.168.1.20:1234"


# --- in-process: a running lead, as sandbox-ai list finds it ---------------------------------------------------------

@pytest.fixture
def isolated(tmp_path, monkeypatch):
    for name, sub in (("HOME", "home"), ("XDG_STATE_HOME", "state"), ("XDG_CONFIG_HOME", "cfg"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        (tmp_path / sub).mkdir(exist_ok=True)
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setattr(m, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir(exist_ok=True)
    monkeypatch.setattr(s, "load_policy", lambda path=None: {})
    return tmp_path


@pytest.fixture
def running(isolated, monkeypatch):
    """A kept start "web" whose run is registered and running; make(options, record) makes it - OPTIONS its saved
    options (session.json) and its run's start_options, RECORD more of its run.json."""
    tmp_path = isolated
    short = Path(tempfile.mkdtemp(prefix="ds-", dir="/tmp"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(short))
    starts = m.starts_module()
    sessions, net = starts.module("sessions"), m.net_module()
    monkeypatch.setattr(sessions, "PROC", tmp_path / "proc")
    monkeypatch.setattr(net, "USER_RUNTIME", tmp_path / "run-user")
    monkeypatch.setattr(starts.module("net"), "USER_RUNTIME", tmp_path / "run-user")
    folder = tmp_path / "projects" / "web"
    folder.mkdir(parents=True)
    (folder / ".env").write_text("TOKEN=not-for-the-agent\n")
    home = tmp_path / "agent-home"
    home.mkdir()
    session = tmp_path / "session-folder"
    session.mkdir()

    def make(options=("--backend", "podman"), agent="opencode", record=None):
        key = "web"
        directory = sessions.session_dir(key)
        for path in (directory, directory / "home", directory / "tmux"):
            path.mkdir(parents=True, exist_ok=True)
        pid = 4100
        entry = tmp_path / "proc" / str(pid)
        entry.mkdir(parents=True)
        (entry / "cmdline").write_bytes(b"\0".join(os.fsencode(str(part)) for part in [
            "python3", "agent_sandbox.py", "--tmux-socket-dir", directory / "tmux"]) + b"\0")
        (entry / "stat").write_text(f"{pid} (python3) S 1 1 1 0 -1\n")
        sessions.save(key, {"agent": agent, "options": list(options), "agent_args": [], "backend": "podman",
                            "workspace": str(folder), "cwd": str(folder), "created": "2026-11-28T10:00:00Z",
                            "pod": f"agent-session-{key}", "pid": pid, "started": "2026-11-28T10:00:01Z"})
        run = s.runs_dir() / f"session-{key}"
        run.mkdir(parents=True)
        (run / "run.json").write_text(json.dumps({
            "run": f"session-{key}", "agent": agent, "kind": "agent", "backend": "podman", "workspace": str(folder),
            "pid": os.getpid(), "start": key, "session": f"agent-session-{key}", "mcp_servers": [],
            "mcp_live": True, "agent_home": str(home), "session_dir": str(session),
            "mode": {"name": "medium", "refuses": []}, "companions": [], "start_options": list(options),
            "image_agents": ["claude", "codex", "opencode"], "rule_hooks": False, **(record or {})}))
        return run
    yield SimpleNamespace(make=make, folder=folder, home=home, session=session, sessions=sessions)
    shutil.rmtree(short, ignore_errors=True)


def member_argv(running, monkeypatch, options, record=None, agent="codex"):
    """The launcher command line team add-member gives AGENT in the team made of the running lead "web" (started
    with OPTIONS) by team from-session - the board's live attach stood in for, the member's start captured."""
    running.make(options, record=record)
    monkeypatch.setattr(m, "attach_live", lambda name, start, helper=None, out=print: {"attached": "live"})
    team.from_session("web", out=lambda line: None)
    monkeypatch.setattr(team, "existing_sessions", lambda name, agents: [])
    monkeypatch.setattr(team, "login_missing", lambda data, agents=None: [])
    started = []
    team.add_member("web", agent, out=lambda line: None,
                    run=lambda argv, **kw: started.append(argv) or subprocess.CompletedProcess(argv, 0, "", ""))
    argv = started[-1]
    return argv[:argv.index("--")]  # (the launcher's options; after -- its first prompt)


def add_tor_profile():
    """A Tor profile "tor" (sandbox-ai vpn add, in this test's HOME)."""
    done = subprocess.run([str(ROOT / "sandbox-ai"), "vpn", "add", "tor", "--tor"], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=120)
    assert done.returncode == 0, done.stderr


def has(argv, *words):
    """Whether WORDS (an option and its value) are in ARGV as one run."""
    return any(argv[index:index + len(words)] == list(words) for index in range(len(argv)))


# --- team from-session + add-member: what a member gets of its lead ----------------------------------------------------

def test_a_member_of_a_team_made_of_a_session_gets_its_leads_mode_and_vpn(running, monkeypatch, isolated):
    add_tor_profile()
    argv = member_argv(running, monkeypatch, ["--backend", "podman", "--mode", "high"],
                       record={"mode": {"name": "high", "refuses": []}, "vpn_profile": "tor"})
    assert has(argv, "--mode", "high") and has(argv, "--vpn", "tor")
    assert has(argv, "--workspace", str(running.folder.resolve()))


NARROWING = [  # what the human chose to keep the lead in; dropped, the member on the same workspace is wider
    pytest.param(["--workspace-ro"], id="workspace-ro"),
    pytest.param(["--hide", ".env"], id="hide"),
    pytest.param(["--offline"], id="offline"),
    pytest.param(["--budget", "5"], id="budget"),
    pytest.param(["--telemetry", "strict"], id="telemetry-strict"),
    pytest.param(["--privacy-check", "always"], id="privacy-check"),
    pytest.param(["--no-config"], id="no-config"),
]


@pytest.mark.parametrize("words", NARROWING)
def test_a_member_of_a_team_made_of_a_session_keeps_what_narrows_its_lead(running, monkeypatch, words):
    argv = member_argv(running, monkeypatch, ["--backend", "podman", *words])
    assert has(argv, *words), argv


def test_a_member_of_a_team_made_of_a_session_keeps_its_leads_rules(running, monkeypatch, isolated):
    """--rules is one of finding 1 too (separate: its value is a file)."""
    rules = isolated / "rules.json"
    rules.write_text(json.dumps({"version": 1, "rules": []}))
    argv = member_argv(running, monkeypatch, ["--backend", "podman", "--rules", str(rules)])
    assert has(argv, "--rules", str(rules)), argv


NEEDED = [  # what the lead's work reaches or uses; dropped, the member lacks it (the reported K3's family)
    pytest.param(["--allow-host", "git.lan.example"], id="allow-host"),
    pytest.param(["--dangerously-skip-permissions"], id="skip-permissions"),
    pytest.param(["--memory", "16g"], id="memory"),
    pytest.param(["--llm", "macbook"], id="llm-reported-K3"),
    pytest.param(["--vpn-bypass-tcp", BYPASS], id="bypass-reported-K3", marks=pytest.mark.xfail(
        strict=True, reason="the rule (feature/agents-with-llm): of the lead's ways past Tor only the one to its --llm "
                            "server is carried; this lead has no --llm")),
]


@pytest.mark.parametrize("words", NEEDED)
def test_a_member_of_a_team_made_of_a_session_gets_what_its_lead_works_with(running, monkeypatch, words):
    argv = member_argv(running, monkeypatch, ["--backend", "podman", *words])
    assert has(argv, *words), argv


def test_team_start_gives_every_member_the_teams_options():
    """team start (not from-session): the options after -- reach every member as they are."""
    data = {"name": "t", "members": ["opencode", "codex"], "lead": "opencode", "workspace": "/w", "vpn": None,
            "member_vpn": {}, "roles": {}, "member_options": {},
            "options": ["--hide", ".env", "--budget", "5", "--llm", "macbook", "--vpn-bypass-tcp", BYPASS]}
    for agent in data["members"]:
        argv = team.launcher_argv(data, agent)
        assert has(argv, "--hide", ".env") and has(argv, "--budget", "5") and has(argv, "--vpn-bypass-tcp", BYPASS)


# --- a helper: what its own sandbox gets of its lead -----------------------------------------------------------------

def helper_command(folder, options, helper="codex"):
    """The launcher command of HELPER for a lead (opencode) saved with OPTIONS in FOLDER: the start's own steps
    (start_arguments, add_helpers, server_network, helper_command) - as mcp.ensure_running builds it."""
    data = {"agent": "opencode", "options": ["--backend", "podman", "--no-config", *options], "cwd": str(folder)}
    a = m.start_arguments(data, ["--helper", helper])
    s.add_helpers(a)
    name = s.helper_name(helper, a.workspaces[0])
    plan = m.server_network(name, a.helper_definitions[name], m.server_vpn(a, name))
    return m.helper_command(name, plan, a, folder / "state", folder / "sock", None)


@pytest.fixture
def project(isolated):
    folder = isolated / "ws"
    folder.mkdir()
    (folder / ".env").write_text("TOKEN=not-for-the-agent\n")
    return folder


def test_a_helper_gets_what_narrows_its_lead(project, isolated):
    rules = isolated / "rules.json"
    rules.write_text(json.dumps({"version": 1, "rules": []}))
    argv = helper_command(project, ["--workspace-ro", "--mode", "medium", "--telemetry", "strict", "--rules", str(rules),
                                    "--dangerously-skip-permissions", "--no-auth"])
    assert "--no-config" in argv and "--workspace-ro" in argv and has(argv, "--mode", "medium")
    assert has(argv, "--telemetry", "strict") and has(argv, "--rules", str(rules)) and "--no-auth" in argv
    assert "--dangerously-skip-permissions" in argv


def test_a_helper_does_not_see_what_its_lead_hides(project):
    """--hide .env keeps the file out of the lead's sight; its helper on the same /work (whose answers the lead
    reads) is started without it."""
    argv = helper_command(project, ["--hide", ".env"])
    assert has(argv, "--hide", ".env"), argv


def test_a_helper_spends_within_its_leads_budget(project):
    argv = helper_command(project, ["--budget", "5"])
    assert any(word == "--budget" for word in argv), argv


def test_a_helper_behind_its_leads_vpn(project):
    add_tor_profile()
    argv = helper_command(project, ["--vpn", "tor", "--vpn-bypass-tcp", BYPASS])
    assert has(argv, "--vpn", "tor", "--vpn-check", "stop")
    # (its lead's --vpn-bypass-tcp is not its own: a helper reaches its own provider only - with --llm a helper is
    # refused today, the reported K1, whose fix must then carry the bypass to the model server)
    assert "--vpn-bypass-tcp" not in argv


# --- the real ./sandbox-ai: dry runs ----------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def host():
    found = Host(Path(tempfile.mkdtemp(prefix="dsh-", dir="/tmp")))
    assert found.run("vpn", "add", "tor", "--tor").returncode == 0
    assert found.run("llm", "add", "macbook", "--kind", "lmstudio", "--url", LAN_SERVER, "--model", "qwen3"
                     ).returncode == 0
    yield found
    shutil.rmtree(found.directory, ignore_errors=True)


def last_line(done):
    lines = [line for line in (done.stderr or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""


def test_the_users_lead_starts_on_its_own(host):
    """The user's session of 2026-11-28 (opencode, a model server in the LAN, Tor, the bypass for that server)."""
    done = host.run("opencode", "--dry-run", "--no-config", "--llm", "macbook", "--vpn", "tor", "--vpn-bypass-tcp",
                    BYPASS)
    assert done.returncode == 0, done.stderr[-2000:]


def test_a_team_with_the_users_options_starts_every_member(host):
    done = host.run("team", "start", "u1", "--agents", "opencode,codex", "--dry-run", "--", "--llm", "macbook",
                    "--vpn", "tor", "--vpn-bypass-tcp", BYPASS)
    assert done.returncode == 0, done.stderr[-2000:]
    assert "u1-opencode would start (leads)" in done.stdout and "u1-codex would start" in done.stdout


@pytest.mark.parametrize("words", [pytest.param(["--with", "codex"], id="with", marks=pytest.mark.xfail(
    strict=True, reason="decided (feature/agents-with-llm): Codex --with at a start is sent to a helper - its model "
                        "is its command's --profile, which a call from the lead's shell lacks")),
    pytest.param(["--helper", "codex"], id="helper")])
def test_a_second_agent_beside_a_lead_on_a_model_server(host, words):
    done = host.run("opencode", "--dry-run", "--no-config", "--llm", "macbook", *words)
    assert done.returncode == 0, last_line(done)


def test_a_team_can_work_on_a_read_only_workspace(host):
    """team start refuses --workspace-ro with "the team chooses these itself" - it never does: no team (and no
    member) can be given a read-only workspace."""
    done = host.run("team", "start", "ro", "--agents", "claude,codex", "--dry-run", "--", "--workspace-ro")
    assert done.returncode == 0, last_line(done)


def test_the_team_refuses_options_it_chooses_itself(host):
    done = host.run("team", "start", "own", "--agents", "claude,codex", "--dry-run", "--", "--session", "x")
    assert done.returncode == 1 and "the team chooses these itself: --session" in done.stderr


def test_a_member_named_in_the_teams_with_is_refused_before_any_member_starts(host):
    """`-- --with codex` in a team with codex: refused only by codex's own start ("that is the agent of this
    start"), after the lead's would start - in a real start the lead runs by then."""
    done = host.run("team", "start", "w1", "--agents", "claude,codex", "--dry-run", "--", "--with", "codex")
    assert done.returncode == 1
    assert "would start" not in done.stdout and "this start" not in done.stderr, (done.stdout, done.stderr)


def test_team_start_checks_every_member_before_the_first_starts(isolated, monkeypatch, tmp_path):
    """A refusal only a later member's start says (here: --with of a member; also a project file for another agent,
    the reported K2) leaves the members before it running: team start runs no member's checks before the lead
    starts. Each member's start is the launcher's real dry run here; one that passes counts as started."""
    started = []

    def run(argv, **kw):
        dry = argv[:argv.index("--")] + ["--dry-run"] + argv[argv.index("--"):] if "--dry-run" not in argv else argv
        cut = dry.index("--mcp")
        dry = dry[:cut] + dry[cut + 2:]  # (the board, which a dry run does not know)
        done = subprocess.run(dry, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
        if done.returncode == 0 and "--dry-run" not in argv:
            started.append(argv[argv.index("--session") + 1])
        return done
    monkeypatch.setattr(team, "logins_first", lambda *a, **k: None)
    monkeypatch.setattr(team, "existing_sessions", lambda name, agents: [])
    workspace = tmp_path / "w"
    workspace.mkdir()
    status = team.start("w2", ["claude", "codex"], workspace, ["--no-config", "--with", "codex"],
                        out=lambda line: None, run=run)
    assert status == 1
    assert started == [], f"started before the refusal: {started}"


def test_cairns_way_out_for_a_worker_leads_somewhere(host):
    """--cairn-workers codex says: add --with codex. With --llm, that is refused next (reported K1): the way out
    named leads into the next wall."""
    first = host.run("opencode", "--dry-run", "--no-config", "--llm", "macbook", "--cairn", "--cairn-workers", "codex")
    assert first.returncode == 1 and "add --with codex" in first.stderr
    second = host.run("opencode", "--dry-run", "--no-config", "--llm", "macbook", "--cairn", "--cairn-workers",
                      "codex", "--with", "codex")
    assert second.returncode == 0, last_line(second)


# --- agents add against a running session (the real ./sandbox-ai, its real shell relay and control server) ------------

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
def live(monkeypatch):
    """make(OPTIONS, record): a running session "web" (OpenCode in a team image) of a fake user, started with
    OPTIONS: its supervisor, its run with the real control server, its real shell relay (a fake tmux and /proc)."""
    rt = s.RUNTIME
    short = Path(tempfile.mkdtemp(prefix="dsl-", dir="/tmp"))
    host = Host(short)
    stops, procs = [], []

    def make(options=("--backend", "podman"), record=None, agent="opencode"):
        assert host.run("llm", "add", "macbook", "--kind", "lmstudio", "--url", LAN_SERVER, "--model", "qwen3"
                        ).returncode == 0
        state = host.home / ".local/state/sandbox-ai/sessions/web"
        tmux, session, agent_home = state / "tmux", state / "session", state / "home"
        for folder in (agent_home, tmux, session):
            folder.mkdir(parents=True)
        (session / "hosts").write_text("127.0.0.1 localhost\n")  # (the sandbox's /etc/hosts, the run's)
        (state / "start-done").write_text("")  # (its start is over: its terminal was ready - sessions.START_DONE)
        supervisor = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)", "agent_sandbox.py",
                                       "--tmux-socket-dir", str(tmux)])
        procs.append(supervisor)
        (state / "session.json").write_text(json.dumps({
            "agent": agent, "options": list(options), "agent_args": [], "backend": "podman",
            "workspace": str(host.workspace), "cwd": str(host.workspace), "created": "2026-11-28T01:00:00Z",
            "pod": "agent-session-web", "name": "web", "pid": supervisor.pid, "started": "2026-11-28T01:00:01Z"}))
        run = host.runtime / "sandbox-ai/runs/session-web"
        run.mkdir(parents=True)
        (run / "run.json").write_text(json.dumps({
            "run": "session-web", "agent": agent, "kind": "agent", "backend": "podman", "name": "web",
            "pid": supervisor.pid, "start": "web", "workspace": str(host.workspace), "session": "agent-session-web",
            "session_dir": str(session), "agent_home": str(agent_home), "mcp_live": True, "mcp_servers": [],
            "mode": {"name": "medium", "refuses": []}, "companions": [], "start_options": list(options),
            "image_agents": ["claude", "codex", "opencode"], "rule_hooks": False, **(record or {})}))
        stop = threading.Event()
        stops.append(stop)
        relays = rt.McpRelays(run_dir=short / "relays", log=short / "calls.jsonl", live=True)
        threading.Thread(target=rt.control_server, args=(run / "control.sock", rt.RuntimeNetwork(
            {}, None, lambda script: None), stop, [], None, None, relays), daemon=True).start()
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
        threading.Thread(target=rt.shell_relay, args=(str(tmux / "shell.sock"), str(host.workspace)),
                         daemon=True).start()
        deadline = time.monotonic() + 10
        while not ((tmux / "shell.sock").exists() and (run / "control.sock").exists()) and time.monotonic() < deadline:
            time.sleep(0.05)
        host.session, host.run_dir, host.inside = session, run, inside
        return host
    yield make
    for stop in stops:
        stop.set()
    for supervisor in procs:
        supervisor.kill()
        supervisor.wait()
    shutil.rmtree(short, ignore_errors=True)


def answer(done):
    assert "Traceback" not in done.stderr, done.stderr
    return json.loads(done.stdout)


def test_a_companion_joins_a_lead_with_a_read_only_workspace_and_hidden_files(live):
    """In the same sandbox a companion has the lead's workspace, mounts and hidden files as they are."""
    web = live(["--backend", "podman", "--workspace-ro", "--hide", ".env"])
    result = answer(web.run("agents", "add", "web", "codex", "--json"))
    assert result["ok"] and result["added"] == "live" and result["verified"]["ok"], result


def test_a_companion_joins_a_lead_on_a_model_server(live):
    web = live(["--backend", "podman", "--llm", "macbook"], record={"llm": "macbook"})
    result = answer(web.run("agents", "add", "web", "codex", "--dry-run", "--json"))
    assert result["ok"], result


def test_a_project_file_the_agent_wrote_meanwhile_does_not_block_agents_add(live):
    """The lead started without a project file; its agent writes one into /work (the directory the start was made
    in). `agents add` then reads it as a new start would and refuses: "... is not trusted. Review it, then run:
    sandbox-ai wizard trust ... (or start with --no-config)" - the running sandbox never had that file, and
    agents add has no --no-config. (resume and team from-session meet the same; REBIRTH_FIXED keeps --no-config
    out of a resume too.)"""
    web = live(["--backend", "podman"])
    (web.workspace / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "opencode",
                                                                "options": ["--allow-host", "evil.example"]}))
    done = web.run("agents", "add", "web", "codex", "--dry-run", "--json")
    result = answer(done)
    assert result["ok"], result["error"]


def test_a_project_file_the_agent_wrote_does_not_refuse_agents_add_and_is_said(live):
    """Finding 9, fixed in 0.2.42: the run's configuration is what it started with. A file written under the running
    sandbox refused every live addition ("is not trusted … start with --no-config", an option none of them takes);
    now the addition uses what the run started with and says that the file changed."""
    web = live(["--backend", "podman"])
    (web.workspace / ".sandbox-ai.json").write_text(json.dumps({"version": 1, "agent": "opencode", "options": []}))
    result = answer(web.run("agents", "add", "web", "codex", "--dry-run", "--json"))
    assert "is not trusted" not in json.dumps(result) and "--no-config" not in json.dumps(result), result
    assert result["ok"] and any("appeared while it runs" in note and "the configuration web started with" in note
                                for note in result.get("notes", [])), result


def test_why_a_companions_hosts_were_not_opened_is_in_its_answer(live):
    """When `sandbox-ai net allow` refuses the companion's provider hosts (here: the run's supervisor does not
    answer on its control socket), agents add's answer - the JSON the app shows - says only "... were not opened:
    exit status 1": net allow wrote its reason to standard error, not to the OUT agents_live gave it."""
    web = live(["--backend", "podman"])
    (web.run_dir / "control.sock").unlink()
    done = web.run("agents", "add", "web", "codex", "--json")
    result = answer(done)
    assert not result["ok"] and "were not opened" in result["error"]
    assert "exit status" not in result["error"], (result["error"], done.stderr)


# --- a bridge's side: its run's rules for tainted runs, read anew -----------------------------------------------------

TAINT_RULES = {"version": 1, "untrusted": [], "mcp": [
    {"id": "write-tainted", "server": "*", "tool": "*", "decision": "ask", "when": {"tainted": True}}]}


def bridge_rules(running, isolated, project_file=None):
    rules = isolated / "taint.json"
    rules.write_text(json.dumps(TAINT_RULES))
    running.make(["--backend", "podman", "--rules", str(rules)])
    if project_file is not None:
        (running.folder / ".sandbox-ai.json").write_text(json.dumps(project_file))
    bridge = load("bridge_derived_starts", "bridge.py")
    bridge._modules = getattr(bridge, "_modules", {})
    notes = []
    config = bridge.relay_config({"id": "b1", "a": {"server": "bridge-peer", "start": "web", "name": "web"}}, "a",
                                 notes)
    return [rule["name"] for rule in config["rules"]], notes


def test_a_bridge_side_gets_its_runs_rules_for_tainted_runs(running, isolated):
    names, notes = bridge_rules(running, isolated)
    assert names[0] == str(isolated / "taint.json") or any("taint" in name for name in names[:-1]), (names, notes)
    assert notes == []


def test_a_project_file_the_agent_wrote_does_not_take_its_runs_rules_off_a_bridge(running, isolated):
    """Finding 9's worst consequence, read in bridge.relay_config: a .sandbox-ai.json the agent writes into its
    start's folder makes start_arguments refuse, and the bridge's side goes on WITHOUT the run's rules for tainted
    runs (only a note): the agent switched off its own run's rules on the bridge."""
    names, notes = bridge_rules(running, isolated, {"version": 1, "agent": "opencode", "options": []})
    assert len(names) > 1, (names, notes)


# --- what team start says of a member's refusal; what it gives every member -------------------------------------------

def test_a_members_refusal_is_said_whole(host):
    """The launcher refuses a start with two problems of its MCP servers in several lines (a heading, then one line
    each); team start's dry run (and so the app's and the web's team check, which ask it with --json) keeps only the
    LAST line of the member's standard error: here the second problem without the heading - the first is lost."""
    done = host.run("team", "start", "m1", "--agents", "opencode,codex", "--dry-run", "--", "--no-config", "--mcp",
                    "nope", "--mcp-limits", "nope2=memory=1g")
    assert done.returncode == 1
    assert "nope" in done.stderr.replace("nope2", "") and "2 problems" in done.stderr, done.stderr


def test_one_agents_arguments_are_not_given_to_another_member(isolated, tmp_path):
    """`team start ... -- OPTIONS -- ARGS`: ARGS (here OpenCode's --print-logs) reach every member, Codex too, before
    the member's own first prompt (… -- --print-logs -- PROMPT); the dry run says "would start" for each."""
    data = team.prepare("a1", ["opencode", "codex"], tmp_path, ["--no-config", "--", "--print-logs"],
                        out=lambda line: None, taken=[])
    argv = team.launcher_argv(data, "codex")
    assert "--print-logs" not in argv, argv


# --- the words of refusals on these paths (K4) -----------------------------------------------------------------------

def wireguard_profile(name="wg"):
    v = team.vpn_module()
    v.save_profile({"version": 1, "name": name, "type": "wireguard", "provider": None,
                    "wireguard": {"addresses": ["10.66.1.2/32"], "private_key_secret": "VPN_WG_KEY",
                                  "preshared_key_secrets": {}, "peers": []}})
    return v.load_profile(name)


def test_a_member_refused_the_leads_wireguard_is_told_the_way_that_fits(running, monkeypatch, isolated):
    """A team made of a session behind WireGuard: its members get the lead's profile, which the lead holds - a
    member is refused. The refusal names the profile's generic fixes (another device key, Tor); it does not say
    that the profile is the lead's, taken over by the team, nor the way add-member has: --vpn OTHER."""
    wireguard_profile()
    running.make(["--backend", "podman", "--vpn", "wg"], record={"vpn_profile": "wg"})
    monkeypatch.setattr(m, "attach_live", lambda name, start, helper=None, out=print: {"attached": "live"})
    team.from_session("web", out=lambda line: None)
    monkeypatch.setattr(team, "existing_sessions", lambda name, agents: [])
    with pytest.raises(ValueError) as refused:
        team.add_member("web", "codex", out=lambda line: None, holder=lambda profile: "the session web",
                        run=lambda argv, **kw: subprocess.CompletedProcess(argv, 0, "", ""))
    text = str(refused.value)
    assert "in use by the session web" in text
    assert "--vpn" in text and ("lead" in text or "team" in text), text


@pytest.mark.parametrize("record,state", [({"mcp_live": False}, "running"), ({}, "stopped")], ids=["old-run", "stopped"])
def test_agents_add_on_a_start_that_cannot_take_it_speaks_of_agents(running, monkeypatch, isolated, record, state):
    """agents add (and team from-session) reach their running start through mcp.live_target, whose refusals speak
    of MCP servers: "... cannot take an MCP server while it runs: restart it with the server (sandbox-ai mcp attach
    NAME web --restart)", "--live is for a running sandbox; without it the server is attached for its next start"."""
    al = load("agents_live_derived_starts", "agents_live.py")
    al._modules["mcp"] = m
    run = running.make(["--backend", "podman"], record=record)
    if state == "stopped":
        shutil.rmtree(run)
        (isolated / "proc" / "4100").rename(isolated / "proc" / "gone")
    out = []
    assert al.main(["add", "web", "codex", "--json"], out=out.append) == 1
    error = json.loads(out[-1])["error"]
    assert "MCP server" not in error and "--live" not in error and "NAME" not in error, error
