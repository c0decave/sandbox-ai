"""ARTEX supervised (review round 1 of 0.2.84, findings 5, 11, 13 and 18):

  5  ARTEX or its PostgreSQL ending in the middle of a run is said and recoverable: the runtime starts a crashed
     ARTEX again (a few times, waiting longer each time) once it had been up, ends non-zero when PostgreSQL ends; the
     launcher watches the container (podman wait), keeps its output before anything removes it, says
     "error: ARTEX ended (exit N)" with that file, marks console.json ended and stops the console's forward; a crash
     at the start fails the start at once (not after the 240 s of its ready wait)
 11  a stop ends ARTEX cleanly (podman stop: SIGTERM, ARTEX first, then PostgreSQL's fast shutdown) before the pod is
     removed with --time 0
 13  ARTEX's LLM key placeholder is the one the connection proxy swaps, for every agent and every kind of --llm
     server (Hermes at OpenRouter has its own)
 18  ARTEX's login token: its signing key new at every start (the old tokens die with the old password), its cookie
     (needed: the console's downloads and image previews are plain links) per console (its port in the name),
     HttpOnly, SameSite=Strict, under /api/ only, short-lived, and dropped at the logout

Plus: a postmaster.pid left by a hard kill never blocks PostgreSQL's next start."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("launcher_for_artex_supervision", "sandbox/agent_sandbox.py")
artex = load("artex_supervision", "sandbox/artex.py")
runtime = load("artex_runtime_supervision", "sandbox/artex_runtime.py")
services = load("services_for_artex_supervision", "sandbox/services.py")
llm = load("llm_for_artex_supervision", "sandbox/llm.py")
rt = load("runtime_for_artex_supervision", "sandbox/runtime.py")
artex._launcher = services._launcher = s
services._artex = artex
PATCHES = ROOT / "sandbox/artex-build/patches"
COOKIE_PATCH = "0012-auth-cookie-per-console.patch"
CONTAINERFILE = (ROOT / "sandbox/Containerfile.artex").read_text()


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data-home"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_LLM_NO_CONTEXT_FETCH", "1")
    (tmp_path / "runtime").mkdir()
    (tmp_path / "state" / "sandbox-ai").mkdir(parents=True)
    (tmp_path / "state" / "sandbox-ai" / "exposed.json").write_text("[]")
    monkeypatch.setattr(s, "load_artex_module", lambda: artex)
    monkeypatch.setattr(s, "load_services_module", lambda: services)
    monkeypatch.setattr(s, "on_machine", lambda a: False)
    return tmp_path


def checked(*options, agent="claude"):
    a = s.parse_args([agent, "--artex", *options])
    a.vpn_profile = None
    a.run_id = f"{agent}-1234abcd"
    a.keep_home = False
    a.services = []
    s.check_artex(a)
    return a


# -- the runtime in the container: a fake PostgreSQL and ARTEX --

class Clock:
    def __init__(self):
        self.now = 0.0
        self.slept = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def serve(tmp_path, monkeypatch, artex_plan, postgres_ends_after=None, opened=lambda port: True, during=None,
          environ=None):
    """runtime.serve with a fake PostgreSQL and ARTEX. ARTEX_PLAN: per launch, (polls it runs, its exit status) - its
    last entry for every further launch. POSTGRES_ENDS_AFTER: PostgreSQL ends (status 1) after so many of the loop's
    looks. DURING(clock, started): called at every sleep. (status, started processes, events, clock)."""
    monkeypatch.setattr(runtime, "SOCKET_DIR", tmp_path / "sock")
    monkeypatch.setattr(runtime, "SKILLS", tmp_path / "skills-image")
    (tmp_path / "skills-image").mkdir(exist_ok=True)
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"port": 8787, "proxy_port": 8788, "data": str(tmp_path / "data"), "llm": {}}))
    started, events, clock = [], [], Clock()

    def run(argv, **kwargs):
        if argv[0].endswith("initdb"):
            Path(argv[argv.index("-D") + 1], "PG_VERSION").write_text("15")
        return subprocess.CompletedProcess(argv, 0, "1\n", "")

    class Process:
        def __init__(self, argv, **kwargs):
            self.argv, self.returncode, self.polls, self.at = argv, None, 0, clock.now
            self.postgres = argv[0].endswith("postgres")
            self.name = "postgres" if self.postgres else "artex"
            started.append(self)
            if self.postgres:
                (tmp_path / "sock").mkdir(exist_ok=True)
                (tmp_path / "sock" / ".s.PGSQL.5432").write_text("")
                self.plan = (postgres_ends_after, 1) if postgres_ends_after is not None else (None, None)
            else:
                os.read(kwargs["pass_fds"][0], 100)
                launches = len([p for p in started if not p.postgres])
                self.plan = artex_plan[min(launches - 1, len(artex_plan) - 1)]
            events.append(("start", self.name))

        def poll(self):
            if self.returncode is None and self.plan[0] is not None:
                self.polls += 1
                if self.polls > self.plan[0]:
                    self.returncode = self.plan[1]
                    events.append(("ended", self.name, self.returncode))
            return self.returncode

        def send_signal(self, number):
            events.append(("signal", self.name, number))
            self.returncode = 0 if self.returncode is None else self.returncode

        def wait(self, timeout=None):
            events.append(("wait", self.name, timeout))
            return self.returncode

        def kill(self):
            self.returncode = -9

    def sleep(seconds):
        clock.sleep(seconds)
        if during:
            during(clock, started)
        if clock.now > 10000:
            raise AssertionError("the runtime never ended")
    status = runtime.serve(cfg, environ=environ if environ is not None else {runtime.PASSWORD_ENV: "secret-password-1"},
                           popen=Process, run=run, sleep=sleep, clock=clock, opened=opened)
    return status, started, events, clock


def artexes(started):
    return [p for p in started if not p.postgres]


def test_a_crashed_artex_is_started_again_a_few_times_waiting_longer_each_time(tmp_path, monkeypatch):
    """Finding 5: ARTEX crashing in the middle of a run (it had been up: its console accepted) is started again, after
    a wait that grows, at most CRASH_RESTARTS times; then the runtime ends with ARTEX's status (a signal's as 128+N)."""
    status, started, events, clock = serve(tmp_path, monkeypatch, [(5, -9)])
    assert len(artexes(started)) == 1 + runtime.CRASH_RESTARTS
    assert status == 128 + 9
    launched = [p.at for p in artexes(started)]
    gaps = [later - earlier for earlier, later in zip(launched, launched[1:])]
    assert all(later > earlier for earlier, later in zip(gaps, gaps[1:])), f"it waits longer each time: {gaps}"
    assert gaps[0] >= runtime.CRASH_BACKOFF
    # PostgreSQL ran on through ARTEX's restarts, and was stopped once, at the end
    assert [e for e in events if e[:2] == ("start", "postgres")] == [("start", "postgres")]


def test_a_crash_once_it_ran_long_starts_a_new_count(tmp_path, monkeypatch):
    """A crash after a long quiet run is no crash loop: the count starts again."""
    steady = int(runtime.CRASH_STABLE / 0.5) + 10
    plan = [(steady, 1)] * (runtime.CRASH_RESTARTS + 2) + [(3, 1)]
    status, started, _, _ = serve(tmp_path, monkeypatch, plan)
    assert len(artexes(started)) > 1 + runtime.CRASH_RESTARTS and status == 1


def test_an_artex_that_ends_before_its_console_was_up_is_not_started_again(tmp_path, monkeypatch):
    """A crash at the start (its console never accepted) ends the run at once with its status: the launcher fails the
    start then, with its output, not after the ready wait."""
    status, started, _, clock = serve(tmp_path, monkeypatch, [(2, 1)], opened=lambda port: False)
    assert status == 1 and len(artexes(started)) == 1
    assert clock.now < 5


def test_the_restored_backup_s_restart_stays_as_it_was(tmp_path, monkeypatch):
    status, started, _, _ = serve(tmp_path, monkeypatch, [(1, 75), (1, 75), (None, None)],
                                  during=lambda clock, started: clock.now > 30 and
                                  signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None))
    assert status == 0 and len(artexes(started)) == 3


def test_postgres_ending_stops_artex_and_ends_the_run_non_zero(tmp_path, monkeypatch, capsys):
    """Finding 5: PostgreSQL ending (out of memory, a full disk) is no quiet end: ARTEX is stopped (SIGTERM) and the
    runtime ends with PG_ENDED_STATUS; it says so. (Not restarted: a postmaster that ended may leave backends and
    their shared memory behind, and a new one on the same data then is not safe; the session's next start is.)"""
    status, started, events, _ = serve(tmp_path, monkeypatch, [(None, None)], postgres_ends_after=4)
    assert status == runtime.PG_ENDED_STATUS != 0
    assert ("signal", "artex", signal.SIGTERM) in events
    assert "PostgreSQL ended (exit status 1)" in capsys.readouterr().err


def test_sigterm_stops_artex_first_then_postgres_with_its_fast_shutdown(tmp_path, monkeypatch):
    """Finding 11: the run's end (podman stop: SIGTERM through pid1.py) stops ARTEX, waits for it, then PostgreSQL's
    fast shutdown (SIGINT) - within podman stop's time; the status is 0; the handlers are given back."""
    before = signal.getsignal(signal.SIGTERM)
    status, _, events, _ = serve(tmp_path, monkeypatch, [(None, None)],
                                 during=lambda clock, started: clock.now > 3 and
                                 signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None))
    assert status == 0
    stops = [e for e in events if e[0] in ("signal", "wait")]
    assert stops[:2] == [("signal", "artex", signal.SIGTERM), ("wait", "artex", runtime.ARTEX_STOP_WAIT)]
    assert stops[2:4] == [("signal", "postgres", signal.SIGINT), ("wait", "postgres", runtime.PG_STOP_WAIT)]
    assert runtime.ARTEX_STOP_WAIT + runtime.PG_STOP_WAIT < artex.STOP_SECONDS
    assert signal.getsignal(signal.SIGTERM) == before


def test_sigterm_during_a_crash_wait_ends_the_run(tmp_path, monkeypatch):
    status, started, _, _ = serve(tmp_path, monkeypatch, [(2, 1)],
                                  during=lambda clock, started: len(artexes(started)) == 1 and
                                  started[-1].returncode is not None and
                                  signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None))
    assert status == 0 and len(artexes(started)) == 1


def test_the_token_signing_key_is_new_at_every_start(tmp_path, monkeypatch):
    """Finding 18: ARTEX keeps its JWT signing key in its keys folder, on the kept volume: tokens signed by the last
    run stayed valid with the new password. The runtime writes a new key (0600) before ARTEX starts, every run, and
    removes the old place of it in the workspace (ARTEX would move that back)."""
    keys = tmp_path / "data" / "keys"
    legacy = tmp_path / "data" / "data" / "jwt.key"
    legacy.parent.mkdir(parents=True)
    legacy.write_text("L" * 32)
    serve(tmp_path, monkeypatch, [(1, 0)], opened=lambda port: False)
    first = (keys / "jwt.key").read_text()
    assert len(first) >= 32 and re.fullmatch(r"[A-Za-z0-9]+", first)
    assert (keys / "jwt.key").stat().st_mode & 0o777 == 0o600 and not legacy.exists()
    serve(tmp_path, monkeypatch, [(1, 0)], opened=lambda port: False)
    assert (keys / "jwt.key").read_text() != first


def test_a_stale_postmaster_pid_is_removed_only_when_no_postgres_of_this_data_runs(tmp_path):
    """A hard kill (podman pod rm --time 0, kill -9, a crash of the host) leaves postmaster.pid on the kept volume.
    PostgreSQL ignores it when its PID is no process - but in the new container's own PID namespace that number may
    be another process (PostgreSQL then refuses: "lock file already exists"). Removed before PostgreSQL starts unless
    the PID is a postgres of this very data folder."""
    pgdata = tmp_path / "pg"
    pgdata.mkdir()
    proc = tmp_path / "proc"
    (proc / "7").mkdir(parents=True)
    (proc / "7" / "cmdline").write_bytes(b"/usr/bin/python3\0-I\0/sandbox-artex/pid1.py\0")
    (pgdata / "postmaster.pid").write_text(f"7\n{pgdata}\n1700000000\n5432\n/tmp/artex-pg\n")
    assert runtime.clear_stale_lock(pgdata, proc) is True and not (pgdata / "postmaster.pid").exists()
    (proc / "8").mkdir()
    (proc / "8" / "cmdline").write_bytes(f"/usr/lib/postgresql/15/bin/postgres\0-D\0{pgdata}\0".encode())
    (pgdata / "postmaster.pid").write_text(f"8\n{pgdata}\n")
    assert runtime.clear_stale_lock(pgdata, proc) is False and (pgdata / "postmaster.pid").exists()
    (pgdata / "postmaster.pid").write_text(f"99\n{pgdata}\n")  # no such process
    assert runtime.clear_stale_lock(pgdata, proc) is True
    assert runtime.clear_stale_lock(pgdata, proc) is False  # (none there)


def test_serve_clears_a_stale_lock_before_postgres_starts(tmp_path, monkeypatch):
    pg = tmp_path / "data" / "pg"
    pg.mkdir(parents=True)
    (pg / "PG_VERSION").write_text("15")
    (pg / "postmaster.pid").write_text("1\n/elsewhere\n")
    seen = []
    monkeypatch.setattr(runtime, "clear_stale_lock", lambda pgdata, proc=None: seen.append(Path(pgdata)) or True)
    serve(tmp_path, monkeypatch, [(1, 0)], opened=lambda port: False)
    assert seen == [pg]


# -- the launcher's watch of the container --

def watched(config, status="137", alive=True, stopping=False, console=True, logged=None):
    a = checked()
    a.control_dir = config / "runs" / "claude-1234abcd"
    a.control_dir.mkdir(parents=True)
    a.log_dir = config / "logs"
    a.artex_stopping = stopping
    l = s.launcher_namespace()
    if logged is not None:
        l.LOG = type("Log", (), {"error": staticmethod(lambda area, text: logged.append((area, text))),
                                 "warning": staticmethod(lambda area, text: logged.append((area, text))),
                                 "info": staticmethod(lambda *_: None), "debug": staticmethod(lambda *_: None)})
    artex.prepare_folders(a, l, token=lambda n: "q" * n)
    if console:
        artex.write_console(artex.console_dir(a, l), "http://127.0.0.1:8787", "q" * 24, "pod-service-artex", 8787)
    (a.control_dir / s.RUNTIME.SERVICES_STARTED).write_text(json.dumps({"ok": True, "services": ["artex"]}))
    calls, said = [], []

    def run(argv, **kwargs):
        calls.append(argv)
        if "wait" in argv:
            return subprocess.CompletedProcess(argv, 0, f"{status}\n", "")
        if "logs" in argv:
            return subprocess.CompletedProcess(argv, 0, b"sandbox-ai artex: PostgreSQL ended\n", b"")
        return subprocess.CompletedProcess(argv, 0, "", "")
    result = artex.watch(a, "pod", lambda: alive, l, run=run, sleep=lambda _: None, out=said.append)
    return a, result, calls, said


def test_artex_ending_in_the_middle_of_a_run_is_said_with_its_kept_output(config):
    """Finding 5: the container ends while the run goes on: its output is kept at once (the pod and the container go
    later), the start says "error: ARTEX ended (exit N)" and where the output is, console.json is marked ended,
    the supervisor is told (a start still waiting fails at once) and the forward stops."""
    a, result, calls, said = watched(config, status=str(runtime.PG_ENDED_STATUS))
    assert ["wait", "pod-service-artex"] == calls[0][-2:]
    assert any(call[-4:] == ["logs", "--tail", "5000", "pod-service-artex"] for call in calls)
    log = config / "logs" / "service-artex-claude-1234abcd.log"
    assert log.read_bytes() == b"sandbox-ai artex: PostgreSQL ended\n" and log.stat().st_mode & 0o777 == 0o600
    assert result == {"exit": runtime.PG_ENDED_STATUS, "log": str(log)}
    assert a.artex_ended == result
    error = said[0]
    assert error.startswith(f"error: ARTEX ended (exit {runtime.PG_ENDED_STATUS}") and str(log) in error
    assert "PostgreSQL" in error
    entry = json.loads((artex.console_dir(a, s.launcher_namespace()) / artex.CONSOLE_FILE).read_text())
    assert entry["state"] == "ended" and entry["exit"] == runtime.PG_ENDED_STATUS and entry["log"] == str(log)
    assert entry["password"] == "q" * 24
    ended = json.loads((a.control_dir / s.RUNTIME.SERVICES_ENDED).read_text())
    assert ended == {"artex": {"exit": runtime.PG_ENDED_STATUS, "log": str(log)}}
    shown = []
    runs = a.control_dir.parent
    (a.control_dir / "run.json").write_text(json.dumps({"name": "lab", "artex": {"server": "x"}}))
    assert artex.console_command(["console"], out=shown.append, runs=runs) == 1, "ended: an error (round 4)"
    assert shown == []


def test_r4_1_an_end_in_the_middle_of_a_run_is_in_the_launcher_log_too(config):
    """Review round 4 of 0.2.84, finding 1: the end was only a line on the launcher's stderr (a session's
    supervisor.log); launcher.log has it too, with the start's name, its exit status and its output's file."""
    logged = []
    _, result, _, said = watched(config, status="137", logged=logged)
    assert [area for area, _ in logged] == ["artex"], logged
    text = logged[0][1]
    assert "ARTEX ended (exit 137" in text and "claude-1234abcd" in text and str(result["log"]) in text, text


def test_a_killed_artex_says_how(config):
    _, result, _, said = watched(config, status="137", console=False)
    assert result["exit"] == 137 and "killed" in said[0]


def test_the_watch_is_quiet_at_the_run_s_own_end(config):
    """The run ended (or the launcher stops ARTEX itself): no error, nothing written."""
    for options in ({"alive": False}, {"stopping": True}):
        a, result, calls, said = watched(config, **options)
        assert result is None and said == [] and not getattr(a, "artex_ended", None)
        assert not (a.control_dir / s.RUNTIME.SERVICES_ENDED).exists()
        import shutil
        shutil.rmtree(a.control_dir)
        shutil.rmtree(artex.console_dir(a, s.launcher_namespace()))


def test_the_watch_waits_for_the_start_and_leaves_a_failed_one_alone(config):
    a = checked()
    a.control_dir = config / "run"
    a.control_dir.mkdir()
    (a.control_dir / s.RUNTIME.SERVICES_STARTED).write_text(json.dumps({"ok": False, "error": "x"}))
    assert artex.watch(a, "pod", lambda: True, s.launcher_namespace(), run=lambda *x, **k: pytest.fail("ran"),
                       sleep=lambda _: None, out=lambda text: None) is None
    (a.control_dir / s.RUNTIME.SERVICES_STARTED).unlink()
    assert artex.watch(a, "pod", lambda: False, s.launcher_namespace(), run=lambda *x, **k: pytest.fail("ran"),
                       sleep=lambda _: None, out=lambda text: None) is None


def test_the_forward_stops_once_artex_ended(config):
    """The forward no longer takes connections it can only drop: once ARTEX ended, its listener is closed."""
    a = checked()
    a.control_dir = config / "runs" / "claude-1234abcd"
    a.control_dir.mkdir(parents=True)
    artex.prepare_folders(a, s.launcher_namespace(), token=lambda n: "q" * n)
    (a.control_dir / s.RUNTIME.SERVICES_STARTED).write_text(json.dumps({"ok": True, "services": ["artex"]}))
    (a.control_dir / s.RUNTIME.SERVICES_READY).write_text(json.dumps({"ready": ["artex"]}))
    a.artex_port = 0
    finished = threading.Event()

    def forward():
        artex.forward(a, "pod", lambda: True, s.launcher_namespace(), out=lambda text: None)
        finished.set()
    threading.Thread(target=forward, daemon=True).start()
    console = artex.console_dir(a, s.launcher_namespace()) / artex.CONSOLE_FILE
    for _ in range(250):
        if console.exists():
            break
        threading.Event().wait(0.02)
    assert console.exists() and not finished.wait(0.3)
    a.artex_ended = {"exit": 1, "log": None}
    assert finished.wait(5), "the forward ended with ARTEX"


def test_the_supervisor_fails_the_start_at_once_when_a_service_ended(tmp_path):
    """Finding 5: a crash at the start no longer costs the ready wait (240 s for ARTEX), and the message names its
    kept output, not `podman logs` of a container that is gone by then."""
    (tmp_path / rt.SERVICES_STARTED).write_text(json.dumps({"ok": True, "services": ["artex"]}))
    looks = []

    def opened(port):
        looks.append(port)
        if len(looks) == 3:
            (tmp_path / rt.SERVICES_ENDED).write_text(json.dumps({"artex": {"exit": 1, "log": "/logs/a.log"}}))
        return False
    clock = Clock()
    said = rt.await_services([{"name": "artex", "ready": 8787, "timeout": 240}], tmp_path, opened=opened, clock=clock,
                             sleep=clock.sleep)
    assert said == "the service artex ended (exit 1) before it accepted connections; its output: /logs/a.log"
    assert clock.now < 5
    (tmp_path / rt.SERVICES_ENDED).unlink()
    said = rt.await_services([{"name": "db", "ready": 5432, "timeout": 2}], tmp_path, opened=lambda port: False,
                             clock=clock, sleep=clock.sleep)
    assert "podman logs" not in said and "did not accept connections on port 5432 within 2 s" in said


# -- the stop: ARTEX cleanly before the pod goes --

def test_the_run_s_end_stops_artex_cleanly_before_the_pod_is_removed(config, tmp_path, monkeypatch):
    """Finding 11: before `podman pod rm --force --time 0` (which kills at once), `podman stop --time T` of ARTEX's
    container: ARTEX and PostgreSQL end cleanly (no crash recovery at the next start, nothing in progress lost).
    Its output is kept after that (with the shutdown in it)."""
    a = checked("--log-dir", str(tmp_path / "logs"))
    order, launched = [], threading.Event()
    monkeypatch.setattr(services, "launch", lambda a, pod, session, alive, l: launched.set())
    monkeypatch.setattr(artex, "forward", lambda *args, **kwargs: None)
    monkeypatch.setattr(artex, "watch", lambda *args, **kwargs: None)
    monkeypatch.setattr(services, "collect_logs", lambda a, pod, l: order.append(("logs",)) or [])
    monkeypatch.setattr(s.subprocess, "run", lambda argv, **k: order.append(tuple(argv)) or
                        subprocess.CompletedProcess(argv, 0, "", ""))

    class Child:
        def poll(self):
            return 0
    monkeypatch.setattr(s.subprocess, "Popen", lambda argv: Child())
    monkeypatch.setattr(s, "wait_child", lambda child, heard=None: launched.wait(5) and 0)
    assert s.run_pod(a, tmp_path, tmp_path) == 0
    pod = s.pod_name(a)
    stop = ("podman", "stop", "--time", str(artex.STOP_SECONDS), f"{pod}-service-artex")
    assert stop in order, order
    removal = next(i for i, item in enumerate(order) if item[:3] == ("podman", "pod", "rm"))
    assert order.index(stop) < order.index(("logs",)) < removal
    assert a.artex_stopping is True


def test_a_start_without_artex_stops_nothing_first(config, tmp_path, monkeypatch):
    a = s.parse_args(["claude", "--service", "cache:image=redis", "--log-dir", str(tmp_path / "logs")])
    a.artex_container = None
    calls = []
    monkeypatch.setattr(s.subprocess, "run", lambda argv, **k: calls.append(argv) or
                        subprocess.CompletedProcess(argv, 0, "", ""))
    assert artex.stop_container(a, "pod", s.launcher_namespace()) is False and calls == []


# -- finding 13: the placeholder of every agent with every kind of server --

KEY = "sk-artex-matrix-0123456789abcdef"
COLUMNS = llm.matrix_servers()


@pytest.mark.parametrize("agent", llm.AGENTS)
@pytest.mark.parametrize("column", COLUMNS, ids=[c[0] for c in COLUMNS])
def test_artex_s_placeholder_is_the_one_the_proxy_swaps_for_every_agent_and_server(agent, column):
    """Finding 13: ARTEX sent llm.PLACEHOLDER while the proxy swaps placeholder_for(a, endpoint) - Hermes at OpenRouter
    has one with OpenRouter's key prefix, and every LLM call of ARTEX was a 401 there. Now (review round 3) ARTEX has
    a placeholder of its own, the proxy an entry for it beside the agent's (artex.proxy_llm_entries), for each agent
    of the launcher and each kind of server the matrix has; the request ARTEX sends gets the key."""
    _, _, found = column
    record = {"kind": found["kind"], "url": found["url"], **({"anthropic": True} if found.get("anthropic") else {}),
              "api_key_secret": "K"}
    store = llm.load_store()
    store["endpoints"]["cell"] = record
    llm.save_store(store)
    a = argparse.Namespace(llm="cell:m", agent=agent, no_provider_defaults=True, offline=False, no_inspect=[],
                           agent_args=[], local_config=False, env=[], secret_env=[], allow_tcp=[], allow_host=[],
                           allow_host_port=[], allow_http=[], no_proxy=False, llm_addresses=[], llm_param=[], vpn=None,
                           artex_container={"name": "artex"})
    sent = artex.llm_environment(a, argparse.Namespace(load_llm_module=lambda: llm))["OPENAI_API_KEY"]
    entries = artex.proxy_llm_entries(a, llm.proxy_entry(a, get=lambda name: KEY))
    entry = entries[-1]
    assert sent == entry["placeholder"] == artex.ARTEX_PLACEHOLDER and entry["artex"] is True
    parsed = llm.endpoint("cell")["parsed"]
    if parsed["scheme"] != "https":
        return  # (plain http: matched by its pinned addresses; the placeholder is the contract, checked above)
    path = (parsed["prefix"] or "") + "/v1/chat/completions"
    head = f"POST {path} HTTP/1.1\r\nHost: {parsed['host']}\r\nAuthorization: Bearer {sent}\r\n\r\n".encode()
    mine = rt.llm_entries_for(entries, [("Authorization", f"Bearer {sent}")])
    assert mine == [entry]
    new, name = rt.llm_head(mine, "https", parsed["host"], parsed["port"], path, head)
    assert name == "cell" and f"Authorization: Bearer {KEY}".encode() in new and sent.encode() not in new


def test_hermes_at_openrouter_is_in_the_matrix():
    """(The cell the finding was about is one of the matrix's: OpenRouter is a column, Hermes an agent.)"""
    assert "hermes" in llm.AGENTS and any(found["parsed"]["host"] == llm.HERMES_OPENROUTER_HOST
                                          for _, _, found in COLUMNS)


# -- finding 18: the console's cookie --

def cookie_patch():
    return (PATCHES / COOKIE_PATCH).read_text()


def added(patch, path):
    """The lines PATCH adds to the file PATH."""
    found, inside = [], False
    for line in patch.splitlines():
        if line.startswith("+++ "):
            inside = line == f"+++ b/{path}"
        elif inside and line.startswith("+"):
            found.append(line[1:])
    return "\n".join(found)


def test_the_token_cookie_is_the_console_s_own_httponly_strict_and_short():
    """Finding 18: ARTEX's console wrote artex_token for 127.0.0.1 (every port), 7 days, readable by script - two
    consoles overwrote each other's, and the browser sends it to every server on 127.0.0.1. The cookie is needed
    (the backup's export, a task's file downloads and image previews are plain links the browser fetches with it), so
    the server sets it at the login: named with the console's port, HttpOnly, SameSite=Strict, Path=/api/, as long as
    the token (12 h); read under that name only; dropped at the logout; the console's script writes none."""
    patch = cookie_patch()
    auth = added(patch, "server/auth.go")
    assert 'tokenCookie = "artex_token_"' in auth and "net.SplitHostPort(r.Host)" in auth
    for part in ("HttpOnly: true", "SameSite: http.SameSiteStrictMode", 'Path:     "/api/"', "jwtTTL         = 12 * time.Hour"):
        assert part in auth, part
    assert "if name := tokenCookieName(r); name != \"\"" in auth and "func (s *Server) authLogout(" in auth
    assert 'r.Cookie("artex_token")' in "\n".join(line[1:] for line in patch.splitlines()
                                                     if line.startswith("-") and not line.startswith("---"))
    assert 'mux.HandleFunc("POST /api/auth/logout", s.authLogout)' in added(patch, "server/server.go")
    web = added(patch, "web/src/lib/auth.ts")
    assert "document.cookie = `${TOKEN_KEY}=${" not in web and "/api/auth/logout" in web
    tests = added(patch, "server/token_cookie_test.go")
    for name in ("TestTokenCookieIsTheConsolesOwn", "TestExtractTokenReadsOnlyTheConsolesCookie",
                 "TestLoginSetsTheCookieAndLogoutDropsIt"):
        assert f"func {name}(" in tests and name.split("Test", 1)[1][:10] in CONTAINERFILE, name
    assert "TestTokenCookie" in CONTAINERFILE and "TestLoginSetsTheCookie" in CONTAINERFILE
    assert "grep -q 'func tokenCookieName' server/auth.go" in CONTAINERFILE


def test_the_cookie_patch_is_numbered_and_described_like_the_others():
    names = sorted(path.name for path in PATCHES.glob("*.patch"))
    assert COOKIE_PATCH in names
    for name in names:
        first = (PATCHES / name).read_text().splitlines()[0]
        assert re.match(rf"sandbox-ai's patch {int(name[:4])} of {len(names)} to ARTEX v", first), first
