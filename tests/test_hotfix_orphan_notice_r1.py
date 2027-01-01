"""Review of the 0.2.90 orphan notices (hotfix r1): why an orphaned session lost its supervisor is found ONCE per run
and kept - a listing (the web page polls every 5 s) never reads the kernel's journal, only `sandbox-ai why` does -;
only this run's supervisor.log and launcher.log lines count; with no record's time it says when it was first seen
orphaned, the same at every look; a guess (little free space now, a moved boot time, its unit gone now) ranks below
the run's exit status and is said and kept as one; a record of an earlier run never blocks the next; a stop that
SIGKILLs the supervisor never stops a pod of its name that is another's, and records the stop once. Through the
real ./sandbox-ai with a fake Podman whose pod runs on (live_fakes: FAKE_PODMAN_ORPHAN)."""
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
from test_hotfix_orphan_notice import RUN, STOP, entry_of, sandbox_saw_it_gone, stamp  # noqa: E402
from test_hotfix_orphaned_stop import POD, orphaned, pods_left  # noqa: E402

sys.path.insert(0, str(F.ROOT / "sandbox"))
import endcause as E  # noqa: E402


@pytest.fixture
def host(tmp_path):
    made = F.Host(tmp_path / "h")
    made.add_image("localhost/claude-sandbox:latest")
    made.env["SANDBOX_AI_WHY_NO_HOST_CHECKS"] = "1"
    return made


def journal_fake(host, tmp_path):
    """journalctl on the host's PATH that logs each call (and says nothing of an OOM kill); the host checks on."""
    calls = tmp_path / "journalctl.calls"
    (host.bin / "journalctl").write_text(f"#!/bin/sh\necho \"$@\" >> {calls}\necho '-- No entries --'\n")
    (host.bin / "journalctl").chmod(0o755)
    host.env.pop("SANDBOX_AI_WHY_NO_HOST_CHECKS", None)
    return calls



def boot_time():
    """This machine's boot (/proc/stat btime), or 0."""
    try:
        return next(float(line.split()[1]) for line in open("/proc/stat") if line.startswith("btime "))
    except (OSError, StopIteration, ValueError, IndexError):
        return 0.0


BOOTED = boot_time()

def many_orphans(host, tmp_path, count):
    """COUNT sessions s0.. of HOST orphaned: their supervisor gone without a word (their run's facts only), their
    pods running."""
    pods, base = {}, host.home / ".local/state/sandbox-ai/sessions"
    for index in range(count):
        run, name = f"claude-{index:08x}", f"s{index}"
        directory = base / name
        (directory / "home").mkdir(parents=True)
        (directory / "session.json").write_text(json.dumps({
            "agent": "claude", "options": [], "agent_args": [], "backend": "podman", "workspace": str(host.workspace),
            "cwd": str(host.workspace), "created": "2026-12-01T00:00:00Z", "keep": True, "ready": True, "name": name,
            "run": run, "pod": f"agent-{run}"}))
        # (started after this machine's boot: a CI runner booted minutes ago would make it "the machine restarted")
        started = min(max(time.time() - 600, BOOTED + 120), time.time() - 1)
        (directory / "run-facts.json").write_text(json.dumps({"run": run, "started": started,
                                                              "pid": 40000 + index}))  # (no unit: its being gone would be a guess)
        pods[f"agent-{run}"] = {"labels": {"sandbox-ai.session": str((directory / "tmux").resolve()),
                                           "sandbox-ai.run": run},
                                "containers": [{"Id": f"i{index}", "State": "running", "infra": True},
                                               {"Id": f"a{index}", "State": "running"}]}
    scenario = tmp_path / "pods.json"
    scenario.write_text(json.dumps({"pods": pods, "fail": {}, "noanswer": 0}))
    return {"FAKE_PODMAN_ORPHAN": str(scenario)}


def listed(host, env):
    done = host.run("list", "--json", "--all", env=env)
    assert done.returncode == 0, done.stderr[-3000:]
    return {entry["name"]: entry for entry in json.loads(done.stdout)}


# --- H1: found once per run, never the journal from a listing ------------------------------------------------------

def test_a_listing_of_many_orphans_reads_no_journal_and_finds_each_cause_once(host, tmp_path):
    calls = journal_fake(host, tmp_path)
    env = many_orphans(host, tmp_path, 12)
    begun = time.monotonic()
    first = listed(host, env)
    took = time.monotonic() - begun
    assert all(first[f"s{i}"]["state"] == "orphaned" and first[f"s{i}"]["orphaned_cause"]["cause"] == "killed"
               for i in range(12)), first
    assert not calls.exists(), calls.read_text()  # (no journalctl from a listing)
    kept = host.home / ".local/state/sandbox-ai/sessions/s0/orphan-cause.json"
    checked = json.loads(kept.read_text())["checked"]
    again = listed(host, env)
    assert json.loads(kept.read_text())["checked"] == checked  # (looked at once: not again within ORPHAN_RECHECK)
    assert again["s0"]["orphaned_cause"] == first["s0"]["orphaned_cause"]
    assert "checked" not in again["s0"]["orphaned_cause"]
    assert not calls.exists()
    assert took < 60, took
    # `why` - asked by the human - reads the kernel's journal, once
    why = host.run("why", "s0", env=env)
    assert "s0" in why.stdout, why.stdout + why.stderr
    assert calls.read_text().count("-k") == 1, calls.read_text()


# --- H2: only this run's log lines ---------------------------------------------------------------------------------

def test_an_earlier_runs_crash_in_supervisor_log_is_not_this_runs_cause(host, tmp_path):
    directory, _, env = orphaned(host, tmp_path)
    sandbox_saw_it_gone(host)
    old = "Traceback (most recent call last):\nRuntimeError: the run before went wrong\n"
    (directory / "supervisor.log").write_text(old + "agent-sandbox: web is running\n")
    data = json.loads((directory / "session.json").read_text())
    data["supervisor_log_from"] = {"run": RUN, "offset": len(old)}
    (directory / "session.json").write_text(json.dumps(data))
    cause = entry_of(host, env)["orphaned_cause"]
    assert cause["cause"] != "crash" and "run before" not in json.dumps(cause), cause


def test_a_crash_after_the_runs_offset_is_still_said(host, tmp_path):
    directory, _, env = orphaned(host, tmp_path)
    sandbox_saw_it_gone(host)
    old = "agent-sandbox: the run before\n"
    (directory / "supervisor.log").write_text(old + "Traceback (most recent call last):\nRuntimeError: this one\n")
    data = json.loads((directory / "session.json").read_text())
    data["supervisor_log_from"] = {"run": RUN, "offset": len(old)}
    (directory / "session.json").write_text(json.dumps(data))
    cause = entry_of(host, env)["orphaned_cause"]
    assert cause["cause"] == "crash" and "RuntimeError: this one" in cause["evidence"], cause


def test_a_launch_keeps_where_its_run_begins_in_supervisor_log(host, tmp_path):
    """The real resume (its pod's creation stopped by the fake): session.json keeps the run's offset."""
    directory, _, env = orphaned(host, tmp_path)
    (directory / "supervisor.log").write_text("the run before\n" * 3)
    host.run("resume", "web", env=env)
    data = json.loads((directory / "session.json").read_text())
    assert data["run"] != RUN and data.get("supervisor_log_from") == {"run": data["run"], "offset": 45}, data


def test_launcher_log_lines_before_the_runs_start_are_not_its(host, tmp_path):
    directory, _, env = orphaned(host, tmp_path)
    sandbox_saw_it_gone(host)
    started = time.time()
    (directory / "run-facts.json").write_text(json.dumps({"run": RUN, "started": started, "pid": 4242}))
    log = host.home / ".local/state/sandbox-ai/launcher.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    before = time.strftime("%Y-%m-%d %H:%M:%S.000", time.localtime(started - 3600))
    log.write_text(f"{before} 4242 ERROR   pod: Error: no space left on device\n")
    cause = entry_of(host, env)["orphaned_cause"]
    assert cause["cause"] != "disk-full" and "no space" not in json.dumps(cause), cause
    kept = directory / "orphan-cause.json"
    kept.unlink()
    after = time.strftime("%Y-%m-%d %H:%M:%S.000", time.localtime(started + 5))
    with log.open("a") as stream:
        stream.write(f"{after} 4242 ERROR   pod: Error: no space left on device\n")
    assert entry_of(host, env)["orphaned_cause"]["cause"] == "disk-full"


# --- M1: a stable time ---------------------------------------------------------------------------------------------

def test_without_a_records_time_it_says_when_it_was_first_seen_the_same_every_time(host, tmp_path):
    directory, _, env = orphaned(host, tmp_path)
    (directory / "run-facts.json").write_text(json.dumps({"run": RUN, "started": time.time() - 60, "pid": 4242}))
    first = entry_of(host, env)
    time.sleep(1.2)
    (directory / "orphan-cause.json").write_text(json.dumps({  # (looked at again: long ago)
        **json.loads((directory / "orphan-cause.json").read_text()), "checked": 0}))
    again = entry_of(host, env)
    assert first["orphaned_cause"]["when"] == again["orphaned_cause"]["when"], (first, again)
    assert again["orphaned_cause"]["when_is_first_seen"] is True
    assert "first seen orphaned at" in again["orphaned_why"], again["orphaned_why"]


# --- M2: guesses below the run's records ---------------------------------------------------------------------------

def test_the_exit_status_beats_little_free_space_now():
    found = E.orphan_cause(terminal={"status": 1, "why": "its supervisor ended (exit status 1)"}, free=10 << 20,
                           run=RUN)
    assert found["cause"] == "failed" and not found["guess"], found
    signalled = E.orphan_cause(terminal={"status": -15, "why": "its supervisor (PID 1) ended (killed by SIGTERM)"},
                               facts={"pid": 1, "started": 1}, free=10 << 20, run=RUN,
                               look=lambda f: {"unit_gone": "app-x.scope"})
    assert signalled["cause"] == "killed" and not signalled["guess"], signalled
    low = E.orphan_cause(facts={"pid": 1, "started": 1}, free=10 << 20, run=RUN)
    assert low["cause"] == "disk-full" and low["guess"] and low["words"].startswith("probably "), low
    assert not E.orphan_final(low)


def test_a_boot_time_moved_by_a_clock_step_is_no_restart():
    facts = {"pid": 1, "started": 1000.0, "boot": 500.0}
    assert E.orphan_cause(facts=facts, boot=530.0, run=RUN)["cause"] == "killed"
    restarted = E.orphan_cause(facts=facts, boot=5000.0, run=RUN)
    assert restarted["cause"] == "host-reboot" and restarted["guess"] and "probably" in restarted["words"]
    unit = E.orphan_cause(facts=facts, look=lambda f: {"unit_gone": "app-x.scope"}, run=RUN)
    assert unit["cause"] == "unit-ended" and unit["guess"] and not E.orphan_final(unit)


def test_a_kept_guess_is_looked_at_again_and_a_later_exit_status_wins(host, tmp_path):
    directory, _, env = orphaned(host, tmp_path)
    (directory / "orphan-cause.json").write_text(json.dumps({
        "run": RUN, "cause": "unit-ended", "guess": True, "words": "probably ...", "evidence": "its unit is gone now",
        "when": stamp(60), "when_is_first_seen": True, "first_seen": stamp(60), "checked": time.time() - 3600}))
    (directory / "supervisor-ended.json").write_text(json.dumps({
        "time": stamp(), "by": "terminal", "run": RUN, "status": 3, "pod": POD,
        "why": "its supervisor (PID 4242) ended (exit status 3) while its sandbox ran on"}))
    cause = entry_of(host, env)["orphaned_cause"]
    assert cause["cause"] == "failed" and "exit status 3" in cause["evidence"], cause
    assert cause["first_seen"] == stamp(60) or cause["first_seen"].startswith(stamp(60)[:15]), cause


def test_the_journal_unreadable_is_not_read_without_an_oom_kill():
    hint = ("Hint: You are currently not seeing messages from other users and the system.\n      Users in groups "
            "'adm', 'systemd-journal', 'wheel' can see all messages.\n")

    def unprivileged(command, **kw):
        assert "-q" not in command
        return subprocess.CompletedProcess(command, 0, "-- No entries --\n", hint)
    assert E.journal_kills(4321, 1_800_000_000, runner=unprivileged) is None

    def none(command, **kw):
        return subprocess.CompletedProcess(command, 0, "-- No entries --\n", "")
    assert E.journal_kills(4321, 1_800_000_000, runner=none) == []


def test_macos_help_names_no_journalctl_or_linger():
    for cause in ("killed", "user-session-ended", "unit-ended"):
        said = E.orphan_help({"cause": cause}, "s1", platform="darwin")
        assert "journalctl" not in said and "loginctl" not in said and "systemd" not in said, said
    assert "journalctl" in E.orphan_help({"cause": "killed"}, "s1", platform="linux")


# --- M5: records of the gone supervisor ----------------------------------------------------------------------------

def test_a_record_of_an_earlier_run_is_replaced_and_a_stops_wins(tmp_path):
    import liveness as L
    assert L.record_supervisor_end(tmp_path, "old run", "terminal", run="claude-00000001")
    assert L.record_supervisor_end(tmp_path, "this run", "terminal", run="claude-00000002")
    assert L.supervisor_end(tmp_path)["why"] == "this run"
    assert not L.record_supervisor_end(tmp_path, "again", "terminal", run="claude-00000002")  # (the first stays)
    assert L.record_supervisor_end(tmp_path, "the stop killed it", "stop", run="claude-00000002")
    assert not L.record_supervisor_end(tmp_path, "the reaper, later", "terminal", run="claude-00000002")
    assert L.supervisor_end(tmp_path) | {"time": None} == {"time": None, "why": "the stop killed it", "by": "stop",
                                                           "run": "claude-00000002"}
    (tmp_path / L.SUPERVISOR_END).write_text("{damaged")
    assert L.record_supervisor_end(tmp_path, "over a damaged one", "terminal", run="claude-00000002")


REAP = ("import importlib.util, json, sys; spec = importlib.util.spec_from_file_location('s', sys.argv[1]); "
        "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); path = sys.argv[2]\n"
        "def stop_pod(*a, **k):\n"
        "    data = json.load(open(path)); data['run'] = 'claude-0000beef'; json.dump(data, open(path, 'w'))\n"
        "    return True, ''\n"
        "m.liveness().stop_pod = stop_pod\n"
        "class P:\n    pid = 4242\n    def wait(self): return -9\n"
        "print(json.dumps(m.reap_supervisor('web', P(), 'claude-0badc0de', out=lambda line: None, "
        "notify=lambda *a: None)))")


def test_the_reaper_writes_no_record_once_a_resume_began_the_next_run(host, tmp_path):
    directory, _, env = orphaned(host, tmp_path)
    done = subprocess.run([sys.executable, "-c", REAP, str(F.ROOT / "sandbox" / "sessions.py"),
                           str(directory / "session.json")], env={**host.env, **env}, capture_output=True, text=True,
                          timeout=120)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "null", done.stdout + done.stderr
    assert not (directory / "supervisor-ended.json").exists()


# --- L1: the stop that SIGKILLs ------------------------------------------------------------------------------------

def hung_supervisor(directory):
    hung = subprocess.Popen([sys.executable, "-c", "import signal, time; signal.signal(signal.SIGTERM, "
                             "signal.SIG_IGN); time.sleep(120)", "--tmux-socket-dir", str(directory / "tmux")])
    data = json.loads((directory / "session.json").read_text())
    data["pid"] = hung.pid
    (directory / "session.json").write_text(json.dumps(data))
    time.sleep(0.3)
    return hung


def stops_in_history(host):
    found = list(host.home.glob(".local/state/sandbox-ai/**/web.jsonl"))
    return sum(1 for path in found for line in path.read_text().splitlines() if json.loads(line).get("event") == "stop")


def test_a_stop_that_kills_its_supervisor_leaves_a_pod_of_its_name_that_is_anothers(host, tmp_path):
    directory, scenario, env = orphaned(host, tmp_path)
    pods = json.loads(scenario.read_text())
    pods["pods"][POD]["labels"]["sandbox-ai.session"] = "/elsewhere/tmux"
    scenario.write_text(json.dumps(pods))
    hung = hung_supervisor(directory)
    try:
        done = subprocess.run([sys.executable, "-c", STOP, str(F.ROOT / "sandbox" / "sessions.py")],
                              env={**host.env, **env}, capture_output=True, text=True, timeout=120)
        assert done.returncode == 1, done.stderr
        assert hung.wait(10) == -9
        assert POD in pods_left(scenario), done.stderr  # (another's: never stopped here)
        assert "not labelled this session's" in done.stderr, done.stderr
        kept = json.loads((directory / "supervisor-ended.json").read_text())
        assert kept["by"] == "stop" and "left running" in kept["why"], kept
        assert stops_in_history(host) == 1
    finally:
        if hung.poll() is None:
            hung.kill()


# --- Podman's silence is no "not running" (the lead, 2026-12-29) ----------------------------------------------------

@pytest.mark.parametrize("silence", ["hangs", "refuses"])
def test_a_stop_while_podman_does_not_answer_says_so_not_that_it_is_not_running(host, tmp_path, silence):
    """`sandbox-ai stop NAME` while Podman does not answer whether its pod runs (it hangs; its store stays locked):
    it said "is not running" - silence counted as stopped. Now an error that says Podman did not answer, non-zero."""
    _, scenario, env = orphaned(host, tmp_path, noanswer=50 if silence == "refuses" else 0)
    if silence == "hangs":
        data = json.loads(scenario.read_text())
        data["hang"] = {"pod ps": 60}
        scenario.write_text(json.dumps(data))
    done = host.run("stop", "web", env=env, timeout=200)
    assert done.returncode != 0, done.stderr
    assert "is not running" not in done.stderr, done.stderr
    said = done.stderr.splitlines()[-1]
    assert said.startswith("sandbox-ai stop: Podman did not answer whether web runs") and "not stopped" in said, \
        done.stderr
    assert POD in pods_left(scenario)


def test_a_stop_while_podman_cannot_list_on_a_full_disk_says_the_full_disk(host, tmp_path):
    """`sandbox-ai stop NAME` while `podman pod ps` fails because the disk is full (Podman cannot write its
    database): not "Podman did not answer ... once Podman answers" (no way on) - the full disk, the storage check."""
    _, scenario, env = orphaned(host, tmp_path, noanswer=50)
    data = json.loads(scenario.read_text())
    data["noanswer_said"] = "Error: database or disk is full"
    scenario.write_text(json.dumps(data))
    done = host.run("stop", "web", env=env, timeout=200)
    assert done.returncode != 0 and "is not running" not in done.stderr, done.stderr
    said = done.stderr.splitlines()[-1]
    assert "the disk is full - Podman cannot say whether web runs" in said and "gc --check" in said, done.stderr
    assert "did not answer" not in said and POD in pods_left(scenario)
