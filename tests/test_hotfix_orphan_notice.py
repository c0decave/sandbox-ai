"""Hotfix 0.2.90 (the user, 2026-12-28: "we need an info / warning / error when a sandbox is orphaned or dies, I only
ever notice by chance" - "and then it must be clear why and what the problem was, so that it does not happen
again"): an orphaned session says WHY its supervisor ended, from the host's evidence - the terminal's exit status
of it, its last words at a signal, a crash in its supervisor.log, the launcher's own word that Podman could not
remove its pod (a full disk) - WHEN, and WHAT TO DO; kept in its directory the moment it is first seen (it outlives
the evidence and a restart of the app); said by `list --json` (orphaned_cause), `why`, `attach` and `resume`.
Through the real ./sandbox-ai with a fake Podman whose pod runs on (live_fakes: FAKE_PODMAN_ORPHAN)."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402
from test_hotfix_orphaned_stop import POD, orphaned, pods_left  # noqa: E402

RUN = "claude-0badc0de"


@pytest.fixture
def host(tmp_path):
    made = F.Host(tmp_path / "h")
    made.add_image("localhost/claude-sandbox:latest")
    made.env["SANDBOX_AI_WHY_NO_HOST_CHECKS"] = "1"
    return made


def stamp(seconds_ago=0):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - seconds_ago))


def run_dir(host):
    """The run directory of the orphaned run, as its launcher registered it ($XDG_RUNTIME_DIR/sandbox-ai/runs)."""
    directory = host.runtime / "sandbox-ai" / "runs" / RUN
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    return directory


def sandbox_saw_it_gone(host):
    """What the sandbox's own watch writes 2 s after its launcher is gone: no cause, only that it is gone."""
    (run_dir(host) / "supervisor-ended.json").write_text(json.dumps({
        "time": stamp(), "why": "its launcher, the supervisor on the host, has ended", "by": "sandbox", "cut": "all"}))


def entry_of(host, env):
    listed = host.run("list", "--json", "--all", env=env)
    assert listed.returncode == 0, listed.stderr
    return next(e for e in json.loads(listed.stdout) if e.get("name") == "web")


def test_the_terminals_exit_status_of_its_supervisor_says_why_not_the_sandboxs_word(host, tmp_path):
    """The sandbox's watch writes its record first ("has ended"); the terminal that started the supervisor saw it
    killed by SIGKILL: that is said, with what to do."""
    directory, _, env = orphaned(host, tmp_path)
    sandbox_saw_it_gone(host)
    (directory / "supervisor-ended.json").write_text(json.dumps({
        "time": stamp(), "by": "terminal", "run": RUN, "status": -9, "pod": POD,
        "why": "its supervisor (PID 4242) ended (killed by SIGKILL) while its sandbox ran on"}))
    entry = entry_of(host, env)
    assert entry["state"] == "orphaned"
    cause = entry["orphaned_cause"]
    assert cause["cause"] == "killed" and "SIGKILL" in cause["evidence"], cause
    assert cause["when"] and "journalctl" in cause["help"] and "sandbox-ai stop web" in cause["help"], cause
    assert "SIGKILL" in entry["orphaned_why"] and "What to do:" in entry["orphaned_why"], entry["orphaned_why"]


def test_its_last_words_at_a_signal_say_who_ended_it_and_stay_after_the_evidence_is_gone(host, tmp_path):
    directory, _, env = orphaned(host, tmp_path)
    sandbox_saw_it_gone(host)
    words = directory / "last-words.json"
    words.write_text(json.dumps({"run": RUN, "time": stamp(5), "signal": "SIGTERM",
                                 "parent": {"pid": 1234, "name": "plasmashell"}}))
    cause = entry_of(host, env)["orphaned_cause"]
    assert cause["cause"] == "signal" and "SIGTERM" in cause["evidence"] and "plasmashell" in cause["evidence"], cause
    assert "never kill its supervisor" in cause["help"], cause
    kept = json.loads((directory / "orphan-cause.json").read_text())
    assert kept["run"] == RUN and kept["cause"] == "signal", kept
    words.unlink()  # (what it was seen by is gone: what was kept is said)
    again = entry_of(host, env)
    assert again["orphaned_cause"]["cause"] == "signal" and "plasmashell" in again["orphaned_why"], again
    why = host.run("why", "web", env=env)
    assert "SIGTERM" in why.stdout and "What to do:" in why.stdout, why.stdout + why.stderr


def test_a_crash_of_the_supervisor_is_said_with_its_last_lines(host, tmp_path):
    directory, _, env = orphaned(host, tmp_path)
    sandbox_saw_it_gone(host)
    (directory / "supervisor.log").write_text("agent-sandbox: web is running\nTraceback (most recent call last):\n"
                                              '  File "agent_sandbox.py", line 1, in <module>\n'
                                              "RuntimeError: the watch went wrong\n")
    cause = entry_of(host, env)["orphaned_cause"]
    assert cause["cause"] == "crash" and "RuntimeError: the watch went wrong" in cause["evidence"], cause
    assert any("RuntimeError" in line for line in cause["log"]) and "sandbox-ai report web" in cause["help"], cause


def test_podman_that_could_not_remove_its_pod_on_a_full_disk_says_free_space(host, tmp_path):
    directory, _, env = orphaned(host, tmp_path)
    (run_dir(host) / "supervisor-ended.json").write_text(json.dumps({
        "time": stamp(), "by": "launcher", "run": RUN, "pod": POD, "cut": "all",
        "why": f"Podman could not remove its pod {POD} at the end of the run (Error: database or disk is full)"}))
    entry = entry_of(host, env)
    cause = entry["orphaned_cause"]
    assert cause["cause"] == "disk-full" and "disk is full" in cause["evidence"], cause
    assert "sandbox-ai gc" in cause["help"] and "kill switch all" in entry["orphaned_why"], entry["orphaned_why"]


def test_attach_and_resume_say_why_as_an_error_first(host, tmp_path):
    directory, scenario, env = orphaned(host, tmp_path)
    sandbox_saw_it_gone(host)
    (directory / "supervisor-ended.json").write_text(json.dumps({
        "time": stamp(), "by": "terminal", "run": RUN, "status": -9, "pod": POD,
        "why": "its supervisor (PID 4242) ended (killed by SIGKILL) while its sandbox ran on"}))
    attached = host.run("attach", "web", env=env)
    assert "agent-sandbox: error: web runs without its supervisor" in attached.stderr, attached.stderr
    assert "SIGKILL" in attached.stderr and "What to do:" in attached.stderr, attached.stderr
    resumed = host.run("resume", "web", env=env)
    first = next(line for line in resumed.stderr.splitlines() if "without its supervisor" in line)
    assert first.startswith("agent-sandbox: error:") and "SIGKILL" in first, resumed.stderr
    assert POD not in pods_left(scenario), resumed.stderr
    # its next run starts without the records of this one (written once: they kept every later one out)
    assert not (directory / "supervisor-ended.json").exists() and not (directory / "orphan-cause.json").exists()


STOP = ("import importlib.util, sys; spec = importlib.util.spec_from_file_location('s', sys.argv[1]); "
        "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); sys.exit(m.stop('web', timeout=1))")


def test_a_stop_that_kills_a_hung_supervisor_whose_pod_runs_on_ends_the_pod_and_keeps_why(host, tmp_path):
    """sandbox-ai stop: SIGTERM, then after its wait SIGKILL to a supervisor that does not end; its clean-up did not
    remove its pod (Podman did not answer its inspect): it said "stopped" and left the pod running, orphaned, with no
    word of why. Now the pod is ended as an orphaned one's is, why is kept, and the stop is in its history once. (The
    real sessions.stop with a wait of 1 s instead of 30, in a process of its own with the fakes; a pod of its name
    that is another's: test_hotfix_orphan_notice_r1.)"""
    directory, scenario, env = orphaned(host, tmp_path)
    pods = json.loads(scenario.read_text())
    pods["fail"] = {"pod inspect": "125:Error: database is locked"}
    scenario.write_text(json.dumps(pods))
    hung = subprocess.Popen([sys.executable, "-c", "import signal, time; signal.signal(signal.SIGTERM, "
                             "signal.SIG_IGN); time.sleep(120)", "--tmux-socket-dir", str(directory / "tmux")])
    try:
        data = json.loads((directory / "session.json").read_text())
        data["pid"] = hung.pid
        (directory / "session.json").write_text(json.dumps(data))
        time.sleep(0.3)
        assert entry_of(host, env)["state"] == "running"
        done = subprocess.run([sys.executable, "-c", STOP, str(F.ROOT / "sandbox" / "sessions.py")],
                              env={**host.env, **env}, capture_output=True, text=True, timeout=120)
        assert done.returncode == 0, done.stderr
        assert hung.wait(10) == -9
        assert POD not in pods_left(scenario), done.stderr
        assert entry_of(host, env)["state"] == "stopped"
        kept = json.loads((directory / "supervisor-ended.json").read_text())
        assert kept["by"] == "stop" and "did not end within 1 s" in kept["why"], kept
        stops = [line for path in host.home.glob(".local/state/sandbox-ai/**/web.jsonl")
                 for line in path.read_text().splitlines() if json.loads(line).get("event") == "stop"]
        assert len(stops) == 1, stops
    finally:
        if hung.poll() is None:
            hung.kill()


def test_a_supervisor_ended_with_the_unit_it_was_started_in_says_so(tmp_path):
    """Started from an app or terminal in its own systemd scope, the supervisor is ended with that scope (closing it,
    a logout, systemd-oomd) while its pod, in Podman's cgroup, runs on: the scope gone from the cgroup tree says it."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sandbox"))
    import endcause
    root = tmp_path / "cg"
    (root / "user.slice/app.slice/app-term-7.scope").mkdir(parents=True)
    (root / "cgroup.controllers").write_text("memory pids\n")
    gone = "/user.slice/app.slice/app-editor-3.scope"
    assert endcause.unit_gone(gone, root) == "app-editor-3.scope"
    assert endcause.unit_gone("/user.slice/app.slice/app-term-7.scope", root) is None  # still there
    assert endcause.unit_gone("/user.slice/app.slice", root) is None  # not a unit
    assert endcause.unit_gone("/../etc", root) is None and endcause.unit_gone(gone, tmp_path / "none") is None
    facts = {"pid": 4242, "started": time.time() - 60, "cgroup": gone}
    found = endcause.orphan_cause(facts=facts, look=lambda f: {"unit_gone": "app-editor-3.scope", "journal": []},
                                  run=RUN)
    assert found["cause"] == "unit-ended" and "app-editor-3.scope" in found["evidence"], found
    assert "loginctl enable-linger" in endcause.orphan_help(found, "s1")
