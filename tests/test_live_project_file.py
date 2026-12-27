"""A project file changed under a running sandbox (finding 9 of docs/reviews/multi-agent-2026-11-28/check-2-code.md
on the branch review/multi-agent-2), and why a companion's hosts were not opened (finding 10).

A running sandbox's configuration is what it STARTED with: run.json keeps the project file as its start read it
("project_file": its path, its hash and the document). Everything that acts on the running sandbox - agents add,
helpers, team from-session, mcp attach --live, browser start, service add, kits attach, mcp change, a bridge's side,
an MCP server restarted for it - uses that record, never the file as it is now: a file the agent wrote into /work
changes nothing for the run, is said (and recorded as a safeguard), and never drops a protection. A run of an older
sandbox-ai, which kept no such record, gets the strictest reading: the file now only while it is the one you
trusted, else refused with the ways out.

Fixtures from the review's tests/test_derived_starts.py: the launcher's own functions in-process, and the real
./sandbox-ai with Podman and tmux faked (tests/live_fakes.py) against a running session whose shell relay and
control server are the real ones (as tests/test_agents_live_e2e.py).
"""
import hashlib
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


NONE, OLDER = "none", "older"


def started_with(run, project):
    """The run's record of the project file its start read (agent_sandbox.project_record): PROJECT is NONE (it read
    none), (path, text), or OLDER (a sandbox-ai that kept no such record: nothing written). Its run.json part."""
    if project == OLDER:
        return {}
    path, text = (None, None) if project == NONE else (str(project[0]), project[1])
    digest = hashlib.sha256(text.encode()).hexdigest() if text is not None else None
    (run / "project-file.json").write_text(json.dumps({"path": path, "sha256": digest, "text": text}))
    return {"project_file": {"path": path, "sha256": digest}}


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

    def make(options=("--backend", "podman"), agent="opencode", record=None, project=NONE):
        """PROJECT: what its start read (project_file: NONE, or (path, text)), or OLDER (a sandbox-ai that kept no
        record of it)."""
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
            "run": f"session-{key}", "name": key, "agent": agent, "kind": "agent", "backend": "podman",
            "workspace": str(folder),
            "pid": os.getpid(), "start": key, "session": f"agent-session-{key}", "mcp_servers": [],
            "mcp_live": True, "agent_home": str(home), "session_dir": str(session),
            "mode": {"name": "medium", "refuses": []}, "companions": [], "start_options": list(options),
            "image_agents": ["claude", "codex", "opencode"], "rule_hooks": False,
            **started_with(run, project), **(record or {})}))
        if (run / "project-file.json").exists():  # (and its kept start's copy, as register_run writes it)
            shutil.copy(run / "project-file.json", directory / "project-file.json")
        return run
    yield SimpleNamespace(make=make, folder=folder, home=home, session=session, sessions=sessions)
    shutil.rmtree(short, ignore_errors=True)


# --- the real ./sandbox-ai against a running session -------------------------------------------------------------------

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

    def make(options=("--backend", "podman"), record=None, agent="opencode", project=NONE):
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
            "image_agents": ["claude", "codex", "opencode"], "rule_hooks": False,
            **started_with(run, project), **(record or {})}))
        if (run / "project-file.json").exists():
            shutil.copy(run / "project-file.json", state / "project-file.json")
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




AGENTS_FILE = {"version": 1, "agent": "opencode", "options": ["--allow-host", "evil.example"]}


def test_a_project_file_the_agent_wrote_meanwhile_does_not_block_agents_add(live):
    """The lead started without a project file; its agent writes one into /work (the directory the start was made
    in). agents add reads what the run started with - no project file - and adds the companion; the file is said."""
    web = live(["--backend", "podman"])
    (web.workspace / ".sandbox-ai.json").write_text(json.dumps(AGENTS_FILE))
    done = web.run("agents", "add", "web", "codex", "--dry-run", "--json")
    result = answer(done)
    assert result["ok"], result["error"]
    assert any("appeared while it runs (by its agent?)" in note for note in result["notes"]), result
    text = web.run("agents", "add", "web", "codex", "--dry-run")
    assert text.returncode == 0 and "note: the project file" in text.stdout, (text.stdout, text.stderr)


def test_why_a_companions_hosts_were_not_opened_is_in_its_answer(live):
    """When `sandbox-ai net allow` refuses the companion's provider hosts (here: the run's supervisor does not
    answer on its control socket), agents add's answer - the JSON the app shows - says why, in net allow's words."""
    web = live(["--backend", "podman"])
    (web.run_dir / "control.sock").unlink()
    done = web.run("agents", "add", "web", "codex", "--json")
    result = answer(done)
    assert not result["ok"] and "were not opened" in result["error"]
    assert "exit status" not in result["error"], (result["error"], done.stderr)
    assert "control.sock" in result["error"] or "has ended" in result["error"], result["error"]


# --- a bridge's side: its run's rules for tainted runs -----------------------------------------------------------------

TAINT_RULES = {"version": 1, "untrusted": [], "mcp": [
    {"id": "write-tainted", "server": "*", "tool": "*", "decision": "ask", "when": {"tainted": True}}]}


def bridge_rules(running, isolated, project_file=None, record=None):
    rules = isolated / "taint.json"
    rules.write_text(json.dumps(TAINT_RULES))
    run = running.make(["--backend", "podman", "--rules", str(rules)], record=record)
    if project_file is not None:
        (running.folder / ".sandbox-ai.json").write_text(json.dumps(project_file))
    bridge = load("bridge_live_project_file", "bridge.py")
    bridge._modules = getattr(bridge, "_modules", {})
    notes = []
    config = bridge.relay_config({"id": "b1", "a": {"server": "bridge-peer", "start": "web", "name": "web",
                                                    "directory": str(run)}}, "a", notes)
    return [rule["name"] for rule in config["rules"]], notes


def test_a_bridge_side_gets_its_runs_rules_for_tainted_runs(running, isolated):
    names, notes = bridge_rules(running, isolated)
    assert any("taint" in name for name in names[:-1]), (names, notes)
    assert notes == []


def test_a_project_file_the_agent_wrote_does_not_take_its_runs_rules_off_a_bridge(running, isolated):
    """A .sandbox-ai.json the agent writes into its start's folder: the bridge's side keeps the run's rules for
    tainted runs (it used to go on without them, with only a note: the agent switched its run's rules off)."""
    names, notes = bridge_rules(running, isolated, AGENTS_FILE)
    assert len(names) > 1, (names, notes)


# --- in-process: every addition to a running sandbox uses the project file its start read ---------------------------

def trusted_file(folder, options, extra=None):
    """FOLDER/.sandbox-ai.json for OpenCode with OPTIONS (and EXTRA keys), trusted as you trust it: (path, text)."""
    path = folder / ".sandbox-ai.json"
    text = json.dumps({"version": 1, "agent": "opencode", "options": list(options), **(extra or {})})
    path.write_text(text)
    s.trust_config(path)
    return s.config_key(path), text


def started(running, project=NONE, options=("--backend", "podman"), record=None):
    """(data, record): the kept start "web" (session.json) and its running run (run.json with "directory")."""
    run = running.make(list(options), project=project, record=record)
    return running.sessions.load("web"), {**json.loads((run / "run.json").read_text()), "directory": str(run)}


def safeguards_of(record):
    path = Path(record["directory"]) / "safeguards.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def test_a_file_the_agent_wrote_changes_nothing_for_the_running_sandbox(running):
    """The proof of finding 9's fix: the start read a trusted project file that allows ok.example and holds a rule;
    its agent rewrites it (another host, no rules). What acts on the running sandbox gets the start's file - the
    agent's never - and the change is said and recorded once as a safeguard of the run."""
    rule = {"version": 1, "untrusted": [], "mcp": [{"id": "ask-all", "server": "*", "tool": "*", "decision": "ask"}]}
    project = trusted_file(running.folder, ["--allow-host", "ok.example"], {"rules": rule})
    data, record = started(running, project)
    (running.folder / ".sandbox-ai.json").write_text(json.dumps(
        {"version": 1, "agent": "opencode", "options": ["--allow-host", "evil.example"]}))
    a = m.start_arguments(data, ["--with", "codex"], run=record)
    assert "ok.example" in s.allowed_hosts(a) and "evil.example" not in s.allowed_hosts(a)
    assert a.project_document["rules"] == rule and a.project_config == str(project[0])
    assert "changed while it runs (by its agent?)" in a.project_changed
    assert "uses the configuration web started with" in a.project_changed
    found = safeguards_of(record)
    assert len(found) == 1 and found[0]["kind"] == "workspace-review" and "wizard trust" in found[0]["fix"]
    m.start_arguments(data, run=record)
    assert len(safeguards_of(record)) == 1  # (once for each content of the file)
    # A new start (no RUN: resume, a restart) reads the file as it is now: refused, it is not trusted.
    with pytest.raises(ValueError, match="changed since it was trusted"):
        m.start_arguments(data)


def test_a_project_file_that_appeared_is_said_and_never_read(running):
    data, record = started(running)
    (running.folder / ".sandbox-ai.json").write_text(json.dumps(AGENTS_FILE))
    a = m.start_arguments(data, run=record)
    assert a.project_document is None and "evil.example" not in s.allowed_hosts(a)
    assert "appeared while it runs (by its agent?)" in a.project_changed


def test_a_removed_project_file_keeps_its_restrictions_for_the_run(running):
    rule = {"version": 1, "untrusted": [], "mcp": [{"id": "ask-all", "server": "*", "tool": "*", "decision": "ask"}]}
    project = trusted_file(running.folder, [], {"rules": rule})
    data, record = started(running, project)
    (running.folder / ".sandbox-ai.json").unlink()
    a = m.start_arguments(data, run=record)
    assert a.project_document["rules"] == rule and "was removed while it runs" in a.project_changed


def test_a_change_you_trusted_waits_for_the_next_start_unsaid(running):
    """net allow --keep, wizard trust: your change of the file is trusted; the run keeps what it started with (what
    was allowed live is allowed live), nothing is reported."""
    project = trusted_file(running.folder, ["--allow-host", "ok.example"])
    data, record = started(running, project)
    trusted_file(running.folder, ["--allow-host", "ok.example", "--allow-host", "more.example"])
    a = m.start_arguments(data, run=record)
    assert "more.example" not in s.allowed_hosts(a) and a.project_changed is None and safeguards_of(record) == []


def test_a_damaged_record_is_refused_never_no_rules(running):
    project = trusted_file(running.folder, ["--allow-host", "ok.example"])
    data, record = started(running, project)
    kept = json.loads((Path(record["directory"]) / "project-file.json").read_text())
    (Path(record["directory"]) / "project-file.json").write_text(json.dumps({**kept, "text": kept["text"] + " "}))
    with pytest.raises(ValueError, match="is damaged.*runs on; restart it"):
        m.start_arguments(data, run=record)


def test_a_run_of_an_older_sandbox_ai_gets_the_strictest_reading(running):
    """No record of its project file (before this release): a file you trusted is read only while it is exactly what
    you trusted - changed since (by its agent?), the addition is refused with the ways out that exist, no
    --no-config, which no live command takes. A file never trusted was never read by its start: none."""
    data, record = started(running, OLDER)
    (running.folder / ".sandbox-ai.json").write_text(json.dumps(AGENTS_FILE))
    a = m.start_arguments(data, run=record)
    assert a.project_document is None and "evil.example" not in s.allowed_hosts(a)
    trusted_file(running.folder, ["--allow-host", "ok.example"])
    assert "ok.example" in s.allowed_hosts(m.start_arguments(data, run=record))
    (running.folder / ".sandbox-ai.json").write_text(json.dumps(AGENTS_FILE))
    with pytest.raises(ValueError) as refused:
        m.start_arguments(data, run=record)
    text = str(refused.value)
    assert "older sandbox-ai" in text and "wizard trust" in text and "runs on" in text and "--no-config" not in text


def test_a_run_of_an_older_sandbox_ai_that_read_no_project_file(running):
    """Its rulesets' record (run.json rules_sources, older than the project file's) says its start read none: a file
    that appeared since is not read for it (and said)."""
    data, record = started(running, OLDER, record={"rules_sources": {"files": [], "project_config": None}})
    (running.folder / ".sandbox-ai.json").write_text(json.dumps(AGENTS_FILE))
    a = m.start_arguments(data, run=record)
    assert a.project_document is None and "appeared while it runs" in a.project_changed


def live_module(monkeypatch, file):
    module = load(f"{file[:-3]}_live_project_file", file)
    monkeypatch.setitem(module._modules, "mcp", m)
    return module


def test_every_live_addition_reads_the_project_file_its_start_read(running, monkeypatch):
    """agents add, helpers and team from-session (mcp.live_arguments), browser start and service add
    (browser_live.arguments), mcp change, kits attach (its folder check), an MCP server restarted for the run, mcp
    attach for a running start and a bridge's side: none of them refuses for the agent's file, none reads it."""
    data, record = started(running)
    (running.folder / ".sandbox-ai.json").write_text(json.dumps(AGENTS_FILE))
    entry = {"id": "web", "name": "web", "directory": str(running.sessions.session_dir("web")), "run": record["run"],
             "state": "running", "kind": "agent"}
    agents = live_module(monkeypatch, "agents_live.py")
    browser, change, kits = (live_module(monkeypatch, f) for f in ("browser_live.py", "mcp_change.py", "kits_live.py"))
    found = {
        "agents add": agents.with_arguments(data, record, "codex"),
        "helper": m.live_arguments(data, record, helper="codex")[0],
        "mcp attach --live": m.live_arguments(data, record, name="fetch")[0],
        "browser start": browser.arguments(entry, record, data, ["--browser"]),
        "mcp change": change.arguments(entry, record, data, "fetch", []),
    }
    for what, a in found.items():
        assert a.project_document is None and "evil.example" not in s.allowed_hosts(a), what
        assert "appeared while it runs" in a.project_changed, what
    notes = []
    kits.checker(entry, record, notes)
    assert notes and "appeared while it runs" in notes[0]
    monkeypatch.setattr(m.net_module(), "running", lambda *args, **kw: {record["run"]: record})
    a, _ = m.restart_arguments("fetch", {"started_for": {"start": "web", "run": record["run"]}})
    assert a.project_document is None and "appeared while it runs" in a.project_changed
    monkeypatch.setattr(m.starts_module(), "find", lambda name: entry)
    with pytest.raises(ValueError, match="Unknown MCP server"):  # (after its arguments: not "is not trusted")
        m.attach("no-such-server", "web")


def test_a_bridge_half_where_the_kept_start_is_not_reads_what_its_run_started_with(running, isolated):
    """A bridge's half on another host reads the side's run there, not its kept start: the run's own record (the
    options it started with, its project file as its start read it) gives its rules for tainted runs; a run that
    kept neither is refused - never a side without its run's rules."""
    rules = isolated / "taint.json"
    rules.write_text(json.dumps(TAINT_RULES))
    run = running.make(["--backend", "podman", "--rules", str(rules)])
    (running.sessions.session_dir("web") / "session.json").unlink()
    (running.folder / ".sandbox-ai.json").write_text(json.dumps(AGENTS_FILE))
    bridge = load("bridge_lpf_half", "bridge.py")
    side = {"id": "b1", "a": {"server": "bridge-peer", "start": "web", "name": "web", "directory": str(run)}}
    names = [rule["name"] for rule in bridge.relay_config(side, "a", [])["rules"]]
    assert any("taint" in name for name in names[:-1]), names
    older = {key: value for key, value in json.loads((run / "run.json").read_text()).items()
             if key not in ("start_options", "project_file")}
    with pytest.raises(ValueError, match="not attached without them"):
        bridge.relay_config(side, "a", [], {**older, "directory": str(run)})


def test_a_bridge_half_without_its_run_directory_finds_the_running_run_of_its_start(running, isolated):
    """Regression (e07cf4e0e, finding 9): relay_config looked for the run only through the side's "directory"; without
    it the start's arguments were read as a new start's (the file as it is now) and the side was refused for an agent's
    file. The run of that start that runs now is taken, and its rules for tainted runs come from what it started
    with; with no run running, the side is refused, never taken without the rules."""
    rules = isolated / "taint.json"
    rules.write_text(json.dumps(TAINT_RULES))
    run = running.make(["--backend", "podman", "--rules", str(rules)])
    (running.sessions.session_dir("web") / "session.json").unlink()
    (running.folder / ".sandbox-ai.json").write_text(json.dumps(AGENTS_FILE))
    bridge = load("bridge_lpf_nodir", "bridge.py")
    side = {"id": "b1", "a": {"server": "bridge-peer", "start": "web", "name": "web"}}
    names = [rule["name"] for rule in bridge.relay_config(side, "a", [])["rules"]]
    assert any("taint" in name for name in names[:-1]), names
    (run / "run.json").unlink()
    with pytest.raises(ValueError):
        bridge.relay_config(side, "a", [])


# --- the record itself, and a new start of a kept start (resume, a restart) ------------------------------------------

def test_a_start_keeps_the_project_file_it_read(running, isolated):
    """register_run: the bytes the start read (its hash in run.json, the bytes beside it) in its run's folder, and a
    copy in its kept start's folder (what resume --last-config starts with); neither is reachable from the sandbox."""
    path, text = trusted_file(running.folder, ["--allow-host", "ok.example"])
    running.sessions.session_dir("web").mkdir(parents=True, exist_ok=True)
    a = s.parse_args(["opencode", "--workspace", str(running.folder), "--start-id", "web", "--tmux-socket-dir",
                      str(running.sessions.session_dir("web") / "tmux")])
    s.validate(a)
    found, document = s.load_project_config(a)
    a.project_config, a.project_document = str(found), document
    directory = s.register_run(a, "session-web2", isolated / "session-folder")
    record = json.loads((directory / "run.json").read_text())
    digest = hashlib.sha256(text.encode()).hexdigest()
    assert record["project_file"] == {"path": str(path), "sha256": digest}
    for folder in (directory, running.sessions.session_dir("web")):
        assert json.loads((folder / "project-file.json").read_text()) == {"path": str(path), "sha256": digest,
                                                                          "text": text}
        assert (folder / "project-file.json").stat().st_mode & 0o077 == 0


def kept_start_arguments(running, *extra):
    """The launcher's arguments of the kept start "web" started again by its supervisor (resume; with --dry-run: the
    check of a new start while it runs, resume --restart's)."""
    with running.sessions.in_directory(str(running.folder)):
        return s.parse_args(["opencode", "--workspace", str(running.folder), "--start-id", "web",
                             "--tmux-socket-dir", str(running.sessions.session_dir("web") / "tmux"), *extra])


def test_a_resume_refused_for_the_file_names_the_ways_out_it_has(running, isolated, monkeypatch):
    """A restart reads the file on purpose (a new start): the trust check holds, and its refusal names what a resume
    takes - review and trust it, or start it with the file as its last start read it (resume --last-config) - not
    --no-config, which a resume does not take."""
    state, sessions = {"now": "running"}, s.load_sessions_module()
    monkeypatch.setattr(sessions, "status", lambda key, data: state["now"])
    monkeypatch.setattr(s, "load_sessions_module", lambda: sessions)
    project = trusted_file(running.folder, ["--allow-host", "ok.example"])
    started(running, project)
    (running.sessions.session_dir("web") / "project-file.json").write_text(json.dumps(
        {"path": str(project[0]), "sha256": hashlib.sha256(project[1].encode()).hexdigest(), "text": project[1]}))
    (running.folder / ".sandbox-ai.json").write_text(json.dumps(AGENTS_FILE))
    with pytest.raises(ValueError) as refused:
        s.load_project_config(kept_start_arguments(running, "--dry-run"))
    text = str(refused.value)
    assert "wizard trust" in text and "sandbox-ai resume web --restart --last-config" in text, text
    with pytest.raises(ValueError, match=r"sandbox-ai resume web --last-config$"):  # (its own start: it ends)
        s.load_project_config(kept_start_arguments(running))
    assert "--no-config" not in text
    state["now"] = "stopped"  # (stopped: no --restart)
    with pytest.raises(ValueError, match=r"sandbox-ai resume web --last-config$"):
        s.load_project_config(kept_start_arguments(running))
    # --last-config: the file as its last start read it, the agent's never.
    path, document = s.load_project_config(kept_start_arguments(running, "--last-config"))
    assert path == project[0] and document["options"] == ["--allow-host", "ok.example"]
    # Once you no longer trust that file (wizard forget), not even that.
    s.forget_config(project[0])
    with pytest.raises(ValueError, match="no longer in your trusted list"):
        s.load_project_config(kept_start_arguments(running, "--last-config"))


def test_a_resume_of_a_start_without_a_record_is_told_what_helps(running):
    started(running, OLDER)
    (running.folder / ".sandbox-ai.json").write_text(json.dumps(AGENTS_FILE))
    with pytest.raises(ValueError) as refused:
        s.load_project_config(kept_start_arguments(running))
    assert "put back the file you trusted" in str(refused.value) and "--no-config" not in str(refused.value)
    with pytest.raises(ValueError, match="kept no copy of its project file"):
        s.load_project_config(kept_start_arguments(running, "--last-config"))


def test_a_new_start_is_still_told_no_config(running):
    (running.folder / ".sandbox-ai.json").write_text(json.dumps(AGENTS_FILE))
    with running.sessions.in_directory(str(running.folder)), pytest.raises(ValueError, match=r"start with --no-config"):
        s.load_project_config(s.parse_args(["opencode", "--workspace", str(running.folder)]))


def test_resume_takes_last_config_for_this_start_only(running, monkeypatch):
    """sandbox-ai resume NAME --last-config: its supervisor's launcher gets --last-config, its saved options do
    not."""
    starts = m.starts_module()
    asked = []
    monkeypatch.setattr(starts.module("sessions"), "resume", lambda key, *args, **kw: asked.append((key, kw)) or 0)
    monkeypatch.setattr(starts, "find", lambda name: {"id": "web", "name": "web", "kind": "agent",
                                                      "state": "stopped", "directory": "x"})
    assert starts.main(["resume", "web", "--last-config"]) == 0
    assert asked == [("web", {"again": None, "last_config": True})]


def test_a_mode_change_of_a_running_sandbox_plans_with_the_file_its_start_read(running, monkeypatch):
    """sandbox-ai mode START MODE plans the change with the launcher's dry run of the start: for its running sandbox
    with --last-config (its project file as its start read it), never the agent's file."""
    mode_cmd = load("mode_cmd_lpf", "mode_cmd.py")
    monkeypatch.setitem(mode_cmd._modules, "sessions", running.sessions)
    monkeypatch.setitem(mode_cmd._modules, "agent_sandbox", s)
    started(running)
    seen = []
    monkeypatch.setattr(mode_cmd.subprocess, "run", lambda cmd, **kw: seen.append(cmd) or subprocess.CompletedProcess(
        cmd, 1, "", "agent-sandbox: refused for the test"))
    assert mode_cmd.started_config("web")
    with pytest.raises(ValueError):
        mode_cmd.plan("web", running.sessions.load("web"), "high", mode_cmd.started_config("web"))
    assert "--last-config" in seen[-1] and "--start-id" in seen[-1]


# --- finding 10: a live command that calls another one makes its refusal part of its own answer --------------------

def test_net_and_starts_give_their_refusal_to_the_command_that_called_them(isolated, capsys):
    """net.main and starts.main write a refusal to standard error - which the app never shows - unless the command
    that called them takes it (ERR): agents add (net allow, resume --restart), mode (net allow, net revoke),
    toolchain attach (net allow)."""
    said = []
    assert m.net_module().main(["allow", "no-such-run", "--allow-host", "example.org"], out=said.append,
                               prog="agents", err=said.append) == 1
    assert said and said[-1].startswith("sandbox-ai agents: ") and capsys.readouterr().err == ""
    said = []
    assert m.starts_module().main(["resume", "no-such-start"], err=said.append) == 1
    assert said and said[-1].startswith("sandbox-ai resume: ") and capsys.readouterr().err == ""


def test_why_a_restart_with_a_companion_failed_is_in_its_answer(monkeypatch):
    agents = load("agents_live_lpf10", "agents_live.py")
    monkeypatch.setitem(agents._modules, "mcp", m)
    starts = m.starts_module()

    def refused(argv, out=print, ask=None, err=None):
        err("sandbox-ai resume: web was not restarted (it runs on as it was): a start with these options would be "
            "refused, so nothing was changed:\n  agent-sandbox: --with codex: no login of it")
        return 1
    monkeypatch.setattr(starts, "main", refused)
    with pytest.raises(agents.Refused) as found:
        agents.restart_with("web", "codex", ["resume", "web", "--restart", "--with", "codex"], out=lambda line: None)
    assert "no login of it" in str(found.value) and "exit status" not in str(found.value)
