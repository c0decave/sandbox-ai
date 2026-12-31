"""Orphaned sessions "by chance" (user, 2026-12-28): a session's supervisor was started in a session of its own
(setsid) but stayed in the cgroup - the systemd unit - of whatever started it: the desktop app's, a terminal window's
scope, an SSH login's session-N.scope, the web service. When that unit ends (the app closed or restarted, the window
closed, systemd-oomd, `systemctl --user restart` of the web service) systemd kills every process in it - the
supervisor too - while the pod (conmon, in Podman's own scope) runs on. Since 0.2.91 each supervisor runs in a
transient scope unit of its own (sandbox-ai-supervisor-RUN.scope) where a systemd manager is reachable; everywhere
else (containers, macOS, no manager) as before. systemd itself is not here: a fake systemd-run on PATH logs its
arguments and runs the command in place, as `systemd-run --scope` does."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from live_fakes import Host, outliving  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_sessions_scope_test", ROOT / "sandbox/sessions.py")
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)
ENDCAUSE = importlib.util.spec_from_file_location("sandbox_endcause_scope_test", ROOT / "sandbox/endcause.py")
endcause = importlib.util.module_from_spec(ENDCAUSE)
ENDCAUSE.loader.exec_module(endcause)

# systemd-run as far as the start needs it: its arguments logged (a JSON line), FAKE_SYSTEMD_RUN_FAIL=TEXT: the call
# that names a unit (the supervisor's, not the check before it) says TEXT and fails with exit status 1, as systemd-run
# does when its scope cannot be made; FAKE_SYSTEMD_RUN_NONE=1: every call fails so (no manager answers). Else what
# follows "--" runs in place (exec: the same PID), as with --scope.
SYSTEMD_RUN = r"""#!/bin/sh
PYTHON -I -c 'import json, os, sys; open(os.environ["FAKE_SYSTEMD_RUN_LOG"], "a").write(json.dumps(sys.argv[1:]) + "\n")' "$@"
case " $* " in *" --unit="*) [ -n "$FAKE_SYSTEMD_RUN_FAIL" ] && { echo "$FAKE_SYSTEMD_RUN_FAIL" >&2; exit 1; } ;; esac
[ -n "$FAKE_SYSTEMD_RUN_NONE" ] && { echo "Failed to connect to bus: No such file or directory" >&2; exit 1; }
while [ "$#" -gt 0 ] && [ "$1" != "--" ]; do shift; done
shift
exec "$@"
"""
SYSTEMCTL = r"""#!/bin/sh
PYTHON -I -c 'import json, os, sys; open(os.environ["FAKE_SYSTEMCTL_LOG"], "a").write(json.dumps(sys.argv[1:]) + "\n")' "$@"
exit 0
"""


def wait_for(check, timeout=60):
    deadline = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < deadline, "waited in vain"
        time.sleep(0.05)


def lines(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines()] if Path(path).exists() else []


def with_systemd(host, manager=True):
    """HOST with the fakes of systemd-run and systemctl on PATH and - MANAGER - a user manager's sockets in its
    runtime folder (what the start looks for before it asks systemd-run)."""
    for name, text in (("systemd-run", SYSTEMD_RUN), ("systemctl", SYSTEMCTL)):
        (host.bin / name).write_text(text.replace("PYTHON", sys.executable, 1))
        (host.bin / name).chmod(0o755)
    if manager:
        (host.runtime / "systemd").mkdir(exist_ok=True)
        for path in (host.runtime / "bus", host.runtime / "systemd" / "private"):
            path.write_text("")
    host.env.update(FAKE_SYSTEMD_RUN_LOG=str(host.directory / "systemd-run.log"),
                    FAKE_SYSTEMCTL_LOG=str(host.directory / "systemctl.log"))
    host.env.pop("SANDBOX_AI_SUPERVISOR_SCOPE", None)  # (the tests' default: no unit of its own; conftest.py)
    return host


def started(host, env, name="q1"):
    """The session NAME of qwen started in the background and held at its pod (FAKE_PODMAN_POD_HOLD); its record."""
    host.add_image("localhost/qwen-sandbox:latest")
    process = host.popen("qwen", "--session", name, env=env)
    wait_for(lambda: host.stopped_at() is not None)
    record = json.loads((host.home / f".local/state/sandbox-ai/sessions/{name}/session.json").read_text())
    return process, record


def finish(host, process, hold):
    """The held start goes on (fails at its pod) and is waited for: what it said on standard error."""
    hold.touch()
    try:
        said = process.communicate(timeout=60)[1]
    except subprocess.TimeoutExpired:
        process.kill()
        said = process.communicate()[1]
    outliving(host.directory, wait=30)
    return said


def environ_of(pid):
    raw = (Path("/proc") / str(pid) / "environ").read_bytes().split(b"\0")
    return dict(item.decode(errors="replace").split("=", 1) for item in raw if b"=" in item)


def test_a_supervisor_runs_in_a_scope_unit_of_its_own_where_a_user_manager_answers(tmp_path):
    """The start asks systemd-run once whether a scope can be made (a check that runs `true`), then starts the
    supervisor in sandbox-ai-supervisor-RUN.scope (--user --scope --collect: the same PID, its log and its working
    folder as before); the unit is kept in the session's record and handed to the supervisor (its run's facts)."""
    host = with_systemd(Host(tmp_path))
    hold = host.directory / "release-pod"
    process, record = started(host, {"FAKE_PODMAN_POD_HOLD": str(hold)})
    try:
        run = record["run"]
        unit = f"sandbox-ai-supervisor-{run}.scope"
        assert record["unit"] == unit and record["unit_manager"] == "user", record
        calls = lines(host.directory / "systemd-run.log")
        assert calls[0] == ["--user", "--scope", "--quiet", "--collect", "--", "true"], calls
        launch = next(call for call in calls if f"--unit={unit}" in call)
        assert launch[:4] == ["--user", "--scope", "--quiet", "--collect"]
        command = launch[launch.index("--") + 1:]
        # (the interpreter the launcher runs under: ./sandbox-ai execs `python3` from PATH - on a CI runner the
        # system's /usr/bin/python3, not the tests' own interpreter: CI #256)
        assert command[0] == shutil.which("python3", path=host.env["PATH"]) and command[1] == "-I", command
        assert command[2].endswith("agent_sandbox.py")
        assert "--pod-name" in command and f"agent-{run}" in command
        # systemd-run ran it in place: the recorded PID is the supervisor itself, which knows its unit.
        cmdline = [os.fsdecode(arg) for arg in (Path("/proc") / str(record["pid"]) / "cmdline").read_bytes().split(b"\0")]
        assert cmdline[-len(command):-1] == command[1:] and not any("systemd-run" in arg for arg in cmdline)
        assert environ_of(record["pid"])["SANDBOX_AI_SUPERVISOR_UNIT"] == unit
        facts = host.home / ".local/state/sandbox-ai/sessions/q1/run-facts.json"
        wait_for(facts.exists)
        assert json.loads(facts.read_text())["unit"] == unit
    finally:
        finish(host, process, hold)


def test_where_its_unit_cannot_be_made_the_supervisor_starts_as_before(tmp_path):
    """systemd-run refuses the supervisor's scope after its check worked (a unit of that name, the manager's policy):
    never a start that fails for it - the supervisor is started as before, without a unit, and nothing is said."""
    host = with_systemd(Host(tmp_path))
    hold = host.directory / "release-pod"
    process, record = started(host, {"FAKE_PODMAN_POD_HOLD": str(hold),
                                     "FAKE_SYSTEMD_RUN_FAIL": "Failed to start transient scope unit: Access denied"})
    said = ""
    try:
        assert "unit" not in record and "unit_manager" not in record, record
        cmdline = (Path("/proc") / str(record["pid"]) / "cmdline").read_bytes()
        assert b"agent_sandbox.py" in cmdline and b"systemd-run" not in cmdline
        assert "SANDBOX_AI_SUPERVISOR_UNIT" not in environ_of(record["pid"])
    finally:
        said = finish(host, process, hold)
    assert "transient scope" not in said and "sandbox-ai-supervisor" not in said, said


@pytest.mark.parametrize("case", ["no manager", "manager does not answer"])
def test_without_a_user_manager_nothing_changes(tmp_path, case):
    """A container, a login without systemd, a manager whose bus does not answer: the supervisor starts as it always
    did (systemd-run is not even asked without the manager's sockets)."""
    host = with_systemd(Host(tmp_path), manager=case != "no manager")
    hold = host.directory / "release-pod"
    env = {"FAKE_PODMAN_POD_HOLD": str(hold), **({"FAKE_SYSTEMD_RUN_NONE": "1"} if case != "no manager" else {})}
    process, record = started(host, env)
    try:
        assert "unit" not in record
        calls = lines(host.directory / "systemd-run.log")
        assert calls == ([] if case == "no manager" else [["--user", "--scope", "--quiet", "--collect", "--", "true"]])
    finally:
        finish(host, process, hold)


# --- the decision, in-process ---------------------------------------------------------------------------------------

def manager_dirs(tmp_path):
    runtime = tmp_path / "rt"
    (runtime / "systemd").mkdir(parents=True)
    (runtime / "bus").write_text("")
    (runtime / "systemd" / "private").write_text("")
    return runtime


def test_which_manager_a_supervisor_unit_is_asked_of(tmp_path):
    live = m.liveness()
    runtime = manager_dirs(tmp_path)
    env = {"XDG_RUNTIME_DIR": str(runtime)}
    which = lambda name: f"/usr/bin/{name}"  # noqa: E731
    system = tmp_path / "system-private"
    assert live.unit_manager(env, platform="linux", uid=1000, which=which, system=system) == "user"
    assert live.unit_manager(env, platform="darwin", uid=1000, which=which, system=system) is None, "macOS: launchd"
    assert live.unit_manager({}, platform="linux", uid=1000, which=which, system=system) is None, "no runtime folder"
    assert live.unit_manager(env, platform="linux", uid=1000, which=lambda name: None, system=system) is None
    assert live.unit_manager({**env, "SANDBOX_AI_SUPERVISOR_SCOPE": "0"}, platform="linux", uid=1000, which=which,
                             system=system) is None
    assert live.unit_manager(env, platform="linux", uid=0, which=which, system=system) is None, "root, no system one"
    system.write_text("")
    assert live.unit_manager(env, platform="linux", uid=0, which=which, system=system) == "system"
    assert live.scope_prefix("codex-1a2b3c4d", "system")[:4] == ["systemd-run", "--scope", "--quiet", "--collect"]
    assert "--unit=sandbox-ai-supervisor-codex-1a2b3c4d.scope" in live.scope_prefix("codex-1a2b3c4d", "user")
    assert live.supervisor_unit("codex-1a2b3c4d") == "sandbox-ai-supervisor-codex-1a2b3c4d.scope"
    assert live.supervisor_unit("../x") is None and live.supervisor_unit("-x") is None


def test_on_macos_the_supervisor_is_started_in_a_session_of_its_own_without_a_unit(tmp_path, monkeypatch):
    """macOS has launchd, no systemd: the supervisor is started as before, in a session (and process group) of its
    own - launchd ends the process group of an app that quits, never another one - and no systemd-run is asked."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(manager_dirs(tmp_path)))
    monkeypatch.delenv("SANDBOX_AI_SUPERVISOR_SCOPE", raising=False)
    monkeypatch.setattr(m.liveness(), "host_platform", lambda: "darwin")
    seen = []

    def popen(cmd, **kwargs):
        seen.append((cmd, kwargs))
        (m.session_dir("s") / "tmux" / "relay").mkdir(exist_ok=True)
        (m.session_dir("s") / "tmux" / "relay" / "attach.sock").touch()
        return type("P", (), {"pid": 4242, "poll": lambda self: None})()
    monkeypatch.setattr(m.subprocess, "Popen", popen)
    monkeypatch.setattr(m, "clear_stale_pod", lambda *a: None)
    monkeypatch.setattr(m, "watch_supervisor", lambda *a: None)
    monkeypatch.setattr(m, "logout_note", lambda *a: None)
    directory = m.session_dir("s")
    for path in (directory, directory / "home", directory / "tmux"):
        path.mkdir(parents=True, exist_ok=True)
    data = {"agent": "codex", "options": ["--workspace", "/srv/w"], "agent_args": [], "backend": "podman",
            "workspace": "/srv/w", "cwd": "/", "created": "2026-10-31T00:00:00Z", "pod": "agent-session-s"}
    m.save("s", data)
    m.launch("s", data, [])
    [(cmd, kwargs)] = seen
    assert cmd[0] == sys.executable and kwargs["start_new_session"] is True
    assert "unit" not in m.load("s")


# --- stop: the unit of its own run, and only that ------------------------------------------------------------------

@pytest.fixture
def stubborn(tmp_path, monkeypatch):
    """The session s whose supervisor ignores SIGTERM (a real process whose arguments name its tmux folder)."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    directory = m.session_dir("s")
    for path in (directory, directory / "home", directory / "tmux"):
        path.mkdir(parents=True, exist_ok=True)
    child = subprocess.Popen([sys.executable, "-I", "-c", "import signal, sys, time; signal.signal(signal.SIGTERM, "
                              "signal.SIG_IGN); sys.stdout.write('x\\n'); sys.stdout.flush(); time.sleep(60)",
                              str(directory / "tmux")], stdout=subprocess.PIPE)
    child.stdout.readline()  # (its SIGTERM is ignored from here on)
    run = "codex-1a2b3c4d"
    data = {"agent": "codex", "options": [], "agent_args": [], "backend": "podman", "workspace": "/srv/w", "cwd": "/",
            "created": "2026-10-31T00:00:00Z", "pod": f"agent-{run}", "run": run, "mode": "tmux", "ready": True,
            "pid": child.pid, "pid_start": m.launcher().process_start(child.pid), "unit_manager": "user",
            "unit": f"sandbox-ai-supervisor-{run}.scope"}
    m.save("s", data)
    calls = []
    monkeypatch.setattr(m.liveness(), "UNIT_RUNNER", lambda cmd, **kw: calls.append(cmd) or
                        subprocess.CompletedProcess(cmd, 0, "", ""))
    monkeypatch.setattr(m, "clear_stale_pod", lambda *a, **k: None)
    monkeypatch.setattr(m, "lost", lambda *a, **k: False)
    yield data, calls
    child.kill()
    child.wait()


def test_a_stop_that_has_to_kill_the_supervisor_ends_what_is_left_in_its_own_unit(stubborn):
    data, calls = stubborn
    m.stop("s", timeout=0.5)
    assert ["systemctl", "--user", "kill", "--signal=SIGKILL", "--", data["unit"]] in calls, calls


@pytest.mark.parametrize("unit", ["dbus.service", "sandbox-ai-supervisor-codex-99999999.scope", "app.slice",
                                  "sandbox-ai-supervisor-codex-1a2b3c4d.scope --user"])
def test_a_stop_never_kills_a_unit_that_is_not_its_runs_own(stubborn, unit):
    data, calls = stubborn
    data["unit"] = unit
    m.save("s", data)
    m.stop("s", timeout=0.5)
    assert not any(call[:1] == ["systemctl"] for call in calls), calls


def test_a_supervisor_that_ends_by_sigterm_leaves_its_unit_alone(tmp_path, monkeypatch):
    live = m.liveness()
    calls = []
    monkeypatch.setattr(live, "UNIT_RUNNER", lambda cmd, **kw: calls.append(cmd) or
                        subprocess.CompletedProcess(cmd, 5, "", "Unit not loaded."))
    assert live.kill_unit("sandbox-ai-supervisor-codex-1a2b3c4d.scope", "system", "codex-1a2b3c4d") is False
    assert calls == [["systemctl", "kill", "--signal=SIGKILL", "--", "sandbox-ai-supervisor-codex-1a2b3c4d.scope"]]
    assert live.kill_unit(None, "user", "codex-1a2b3c4d") is False and len(calls) == 1
    assert live.kill_unit("sandbox-ai-supervisor-codex-1a2b3c4d.scope", "other", "codex-1a2b3c4d") is False


# --- why: its own unit or the one it was started from ---------------------------------------------------------------

def test_why_tells_its_own_unit_from_the_one_it_was_started_from():
    facts = {"run": "codex-1a2b3c4d", "pid": 4242, "unit": "sandbox-ai-supervisor-codex-1a2b3c4d.scope",
             "starter_cgroup": "/user.slice/user-1000.slice/user@1000.service/app.slice/app-gnome-x-1.scope",
             "cgroup": "/user.slice/user-1000.slice/user@1000.service/app.slice/sandbox-ai-supervisor-codex-1a2b3c4d.scope"}
    own = endcause.unit_end(facts, "sandbox-ai-supervisor-codex-1a2b3c4d.scope")
    assert own[0] == "own" and "its own unit sandbox-ai-supervisor-codex-1a2b3c4d.scope" in own[1]
    assert "systemctl --user stop" in own[1] and "linger" in own[1]
    starter = endcause.unit_end({**facts, "unit": None}, "app-gnome-x-1.scope")
    assert starter[0] == "starter" and "app-gnome-x-1.scope" in starter[1] and "started from" in starter[1]
    said = endcause.explain(facts={**facts, "started": 1.0, "boot": 0.5}, boot=0.5,
                            look=lambda f: {"unit_gone": "sandbox-ai-supervisor-codex-1a2b3c4d.scope"})
    assert "its own unit sandbox-ai-supervisor-codex-1a2b3c4d.scope" in said["evidence"]


def test_an_orphan_whose_own_unit_is_gone_is_not_blamed_on_the_app_or_terminal():
    """The hotfix's orphan cause (endcause.orphan_cause) with the supervisor in a scope of its own: its own unit gone is
    no app or terminal closed (unit-ended) - it was stopped itself (unit-stopped), said with unit_end's words; a run
    without a unit of its own (an older start, no systemd manager) still says the unit it was started in."""
    facts = {"run": "codex-1a2b3c4d", "pid": 4242, "started": 1.0, "uid": 1000,
             "unit": "sandbox-ai-supervisor-codex-1a2b3c4d.scope",
             "cgroup": "/user.slice/user-1000.slice/user@1000.service/app.slice/sandbox-ai-supervisor-codex-1a2b3c4d.scope"}
    own = endcause.orphan_cause(facts=facts, look=lambda f: {"unit_gone": facts["unit"], "journal": []},
                                run="codex-1a2b3c4d")
    assert own["cause"] == "unit-stopped" and own["guess"] and not endcause.orphan_final(own), own
    assert "its own unit sandbox-ai-supervisor-codex-1a2b3c4d.scope" in own["evidence"], own
    assert "app or terminal" not in own["words"], own
    assert "systemctl" in endcause.orphan_help(own, "s1") and "loginctl enable-linger" in endcause.orphan_help(own, "s1")
    older = endcause.orphan_cause(facts={**facts, "unit": None, "cgroup": "/user.slice/app.slice/app-term-7.scope"},
                                  look=lambda f: {"unit_gone": "app-term-7.scope", "journal": []}, run="codex-1a2b3c4d")
    assert older["cause"] == "unit-ended" and "app-term-7.scope" in older["evidence"], older


def test_the_run_facts_name_its_unit_only_when_it_is_its_runs(monkeypatch):
    env = {"SANDBOX_AI_SUPERVISOR_UNIT": "sandbox-ai-supervisor-codex-1a2b3c4d.scope",
           "SANDBOX_AI_STARTER_CGROUP": "/user.slice/user-1000.slice/session-3.scope"}
    facts = endcause.start_facts("codex-1a2b3c4d", environ=env)
    assert facts["unit"] == "sandbox-ai-supervisor-codex-1a2b3c4d.scope"
    assert facts["starter_cgroup"] == "/user.slice/user-1000.slice/session-3.scope"
    other = endcause.start_facts("codex-99999999", environ={**env, "SANDBOX_AI_STARTER_CGROUP": "x\ny"})
    assert other["unit"] is None and other["starter_cgroup"] is None


# --- linger: said once, with its fix offered ------------------------------------------------------------------------

def test_a_start_from_the_app_or_over_ssh_says_once_that_a_logout_would_end_it_and_offers_linger(tmp_path,
                                                                                                    monkeypatch, capsys):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    linger = tmp_path / "linger"
    linger.mkdir()
    app = {"SANDBOX_AI_APP_TAB": "0123456789abcdef", "USER": "dev"}
    assert "desktop app" in endcause.logout_ends_sandboxes(app, linger, uid=1000)
    assert endcause.logout_ends_sandboxes({"USER": "dev"}, linger, uid=1000) is None
    monkeypatch.setattr(m, "logout_note", lambda *a: "its sandboxes end when your last login there ends")
    ran = []
    monkeypatch.setattr(m.launcher().FIXES, "on_terminal", lambda: True)
    monkeypatch.setattr(m.launcher().FIXES, "answer", lambda question, read=None: "y")
    monkeypatch.setattr(m.launcher().FIXES, "run_one", lambda command, terminal=False: ran.append(command) or (0, ""))
    m.say_logout_note("podman")
    m.say_logout_note("podman")
    err = capsys.readouterr().err
    assert err.count("its sandboxes end when your last login there ends") == 1, err
    assert ran == [["loginctl", "enable-linger"]]
