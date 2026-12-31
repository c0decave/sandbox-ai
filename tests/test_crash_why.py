"""A supervisor's end gets a clear why (user report 2026-12-29, live on 0.2.90: "its supervisor (PID ...) ended without
a word: a SIGKILL (the kernel's OOM killer, kill -9) or a crash; the kernel's journal has no OOM kill of it <--- das
ist aber kein klares warum, bitte Abstürze und Gründe dafür besser protokollieren").

lifesigns.py: the supervisor's crash.log (faulthandler, an uncaught error: named with its file:line), its heartbeat
(last seen alive, its memory and the host's), the kills sandbox-ai sends itself (kills.jsonl), and the checks of the
journal (the kernel's OOM killer, systemd-oomd, earlyoom, nohang, its unit, a logout, a coredump) and of a Mac (crash
reports, memorystatus) - each said as found, ruled out or not checkable; `sandbox-ai why` through its entry point."""
import importlib.util
import json
from pathlib import Path
import signal
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


L = load("sandbox_ai_lifesigns_test", "lifesigns.py")
E = load("sandbox_ai_endcause_crash_test", "endcause.py")


def entry(raw):
    return json.dumps(raw)


def journal_runner(system=(), user=(), refused=False):
    """A journalctl that answers SYSTEM's entries (raw journal JSON) for the system journal and USER's for --user."""
    calls = []

    def run(command, **kw):
        calls.append(command)
        if refused:
            return subprocess.CompletedProcess(command, 1, "", "No journal files were opened due to insufficient "
                                                              "permissions.\n")
        rows = user if "--user" in command else system
        return subprocess.CompletedProcess(command, 0, "".join(entry(row) + "\n" for row in rows), "")
    run.calls = calls
    return run


def at(seconds):
    return str(int(seconds * 1e6))


FACTS = {"run": "claude-1a2b3c4d", "pid": 4321, "started": 1_800_000_000.0, "boot": 1_799_990_000, "uid": 1000,
         "pgid": 4321, "sid": 4300,
         "cgroup": "/user.slice/user-1000.slice/user@1000.service/app.slice/app-gnome-terminal-9.scope",
         "starter_cgroup": "/user.slice/user-1000.slice/user@1000.service/app.slice/app-gnome-terminal-9.scope"}


# --- crash.log: a fatal signal, an error nobody caught, a thread's error ------------------------------------------------

CRASHING = r"""
import importlib.util, os, signal, sys, threading, time
spec = importlib.util.spec_from_file_location("lifesigns", sys.argv[1])
life = importlib.util.module_from_spec(spec); spec.loader.exec_module(life)
life.CrashCapture(sys.argv[2], "r1").start()
def deep_inside():
    if sys.argv[3] == "segv":
        os.kill(os.getpid(), signal.SIGSEGV)
    if sys.argv[3] == "thread":
        t = threading.Thread(target=lambda: {}["gone"], name="watcher"); t.start(); t.join()
        os.kill(os.getpid(), signal.SIGKILL)
    raise KeyError("the-missing-key")
deep_inside()
"""


@pytest.mark.parametrize("how", ["segv", "error", "thread"])
def test_crash_log_names_a_fatal_signal_an_uncaught_error_and_a_threads_error(tmp_path, how):
    script = tmp_path / "supervisor.py"
    script.write_text(CRASHING)
    done = subprocess.run([sys.executable, str(script), str(ROOT / "sandbox" / "lifesigns.py"), str(tmp_path), how],
                          capture_output=True, text=True, timeout=60)
    log = (tmp_path / "crash.log").read_text()
    assert log.startswith("sandbox-ai supervisor: run r1, PID ")
    found = L.crash_found(tmp_path, "r1")
    if how == "segv":
        assert done.returncode == -signal.SIGSEGV
        assert "Fatal Python error: Segmentation fault" in log and "deep_inside" in log
        assert found["kind"] == "fatal" and found["text"] == "Segmentation fault"
        assert found["where"].startswith("supervisor.py:") and found["where"].endswith(" in deep_inside")
    elif how == "error":
        assert done.returncode == 1 and "KeyError" in done.stderr  # (standard error - supervisor.log - as before)
        assert "the supervisor ended by an error nobody caught" in log and "the-missing-key" in log
        record = json.loads((tmp_path / "crash-end.json").read_text())
        assert record["by"] == "crash" and record["run"] == "r1" and record["error"] == "KeyError: 'the-missing-key'"
        assert found["kind"] == "error" and found["where"].endswith(" in deep_inside")
    else:
        assert done.returncode == -signal.SIGKILL
        assert "its thread watcher ended by an error" in log
        assert found["kind"] == "thread" and "its thread watcher ended by KeyError" in found["text"]
    assert L.crash_found(tmp_path, "r2") is None  # (another run's crash.log says nothing of this one)


def test_a_run_that_ended_through_its_clean_up_is_no_crash(tmp_path):
    capture = L.CrashCapture(tmp_path, "r1")
    before = sys.excepthook
    capture.start()
    try:
        assert sys.excepthook == capture.main_error
    finally:
        capture.stop()
    assert sys.excepthook is before
    found = L.crash_found(tmp_path, "r1")
    assert found["clean"] and found["kind"] is None
    import os
    assert E.explain(None, facts={**FACTS, "run": "r1", "pid": os.getpid()}, boot=1_799_990_000, look=lambda f: L.diagnose(
        f, tmp_path, platform="files", kills=tmp_path / "kills.jsonl"))["evidence"].startswith(
        f"its supervisor (PID {os.getpid()}) ended without a word: the cause was not found - ruled out: a crash "
        "(crash.log), a kill by sandbox-ai itself")


def test_an_error_that_ends_the_run_is_named_with_its_place():
    def failing():
        return {}["x"]
    try:
        failing()
    except KeyError as exc:
        caught = exc
    found = E.at_end(None, caught)
    assert found["ended_by"] == "crash"
    assert found["evidence"].startswith("its supervisor ended by an error: KeyError: 'x' at test_crash_why.py:")
    assert found["evidence"].endswith(" in failing")
    import errno
    gone = E.at_end(None, OSError(errno.EIO, "Input/output error"))
    assert gone["ended_by"] == "signal" and "its terminal went away" in gone["evidence"]
    refused = E.at_end(None, ValueError("Podman could not start the pod\nmore"))
    assert refused == {"ended_by": "unknown", "evidence": "its supervisor ended by its refusal: Podman could not start "
                                                          "the pod"}
    assert E.at_end(0, KeyError("x"))["ended_by"] == "agent-exit"  # (the agent's status came first: its end)
    assert E.WORDS["crash"] and E.WORDS["host-shutdown"] and "crash" in E.CAUSES and E.HELP["crash"]


# --- the heartbeat ----------------------------------------------------------------------------------------------------

def fake_proc(tmp_path, pid=4321):
    proc = tmp_path / "proc"
    (proc / str(pid)).mkdir(parents=True)
    (proc / str(pid) / "status").write_text("Name:\tpython3\nVmRSS:\t  215040 kB\n")
    (proc / "meminfo").write_text("MemTotal:       16000000 kB\nMemFree: 1 kB\nMemAvailable:    1120000 kB\n")
    (proc / "pressure").mkdir()
    (proc / "pressure" / "memory").write_text("some avg10=41.50 avg60=20.00 avg300=5.00 total=1\n"
                                              "full avg10=12.25 avg60=6.00 avg300=1.00 total=1\n")
    return proc


def test_the_heartbeat_says_when_it_was_last_alive_and_the_memory_then(tmp_path):
    proc = fake_proc(tmp_path)
    sign = L.life_sign("r1", pid=4321, proc=proc, platform="linux", now=1_800_000_100.0)
    assert sign == {"run": "r1", "pid": 4321, "time": "2027-01-15T08:01:40Z", "at": 1_800_000_100.0, "rss_kb": 215040,
                    "mem_total_kb": 16000000, "mem_available_kb": 1120000, "psi_some": 41.5, "psi_full": 12.25}
    line = L.alive_line(sign)
    clock = time.strftime("%H:%M:%S", time.localtime(1_800_000_100))
    later = time.strftime("%H:%M:%S", time.localtime(1_800_000_120))
    assert line == (f"last seen alive {clock} (210 MB; host memory 93 % used, memory pressure some 42 %, full 12 %); "
                    f"it ended between {clock} and {later} (a heartbeat every 15 s)")
    assert "it was paused after that" in L.alive_line(sign, paused=True)
    beats = []
    beat = L.Heartbeat(tmp_path, "r1", interval=0.05, sign=lambda: beats.append(1) or {**sign, "n": len(beats)}).start()
    deadline = time.time() + 10
    while len(beats) < 3 and time.time() < deadline:
        time.sleep(0.02)
    beat.stop()
    kept = json.loads((tmp_path / "heartbeat.json").read_text())
    assert kept["run"] == "r1" and kept["n"] >= 2  # (written again and again, all or nothing)
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".heartbeat")]


def test_a_macs_heartbeat_from_ps_and_sysctl():
    answers = {("ps", "-o", "rss=", "-p", "77"): "  51200\n", ("sysctl", "-n", "hw.memsize"): "17179869184\n",
               ("sysctl", "-n", "kern.memorystatus_level"): "8\n",
               ("sysctl", "-n", "kern.memorystatus_vm_pressure_level"): "4\n"}

    def run(command, **kw):
        return subprocess.CompletedProcess(command, 0, answers.get(tuple(command), ""), "")
    sign = L.life_sign("r1", pid=77, platform="darwin", runner=run, now=1_800_000_000.0)
    assert sign["rss_kb"] == 51200 and sign["mem_total_kb"] == 16777216 and sign["pressure_level"] == 4
    assert "50 MB; host memory 92 % used, memory pressure critical" in L.alive_line(sign)


# --- sandbox-ai's own kills -------------------------------------------------------------------------------------------

def test_every_kill_sandbox_ai_sends_is_kept_and_found_by_its_pid_or_group(tmp_path):
    path = tmp_path / "kills.jsonl"
    L.record_kill(4321, signal.SIGKILL, "sandbox-ai stop q1", "its supervisor did not end within 30 s", path=path)
    L.record_kill(4300, signal.SIGHUP, "the web interface", "its terminal was closed", group=True, path=path)
    L.record_kill(999, signal.SIGTERM, "sandbox-ai delete --damaged", "x", path=path)
    assert [e["signal"] for e in L.kills_of(4321, path=path)] == ["SIGKILL"]
    assert [e["who"] for e in L.kills_of(4321, groups=(4300,), path=path)] == ["sandbox-ai stop q1",
                                                                              "the web interface"]
    assert L.kills_of(4321, since=time.time() + 60, path=path) == []  # (an older PID of the same number: not it)
    assert path.stat().st_mode & 0o777 == 0o600
    said = L.diagnose({**FACTS, "started": time.time() - 60}, tmp_path, platform="files", kills=path)
    found = E.proven(said["findings"])  # (the newest: the web's hang-up of the terminal it ran in, after the stop)
    assert found["check"] == "own-kills" and found["cause"] == "signal"
    assert found["text"].startswith("sandbox-ai itself sent SIGHUP to the processes of the terminal it ran in at ")
    assert found["text"].endswith(": the web interface (its terminal was closed)")
    alone = L.diagnose({**FACTS, "sid": None, "started": time.time() - 60}, tmp_path, platform="files", kills=path)
    assert E.proven(alone["findings"])["cause"] == "stop"
    assert E.proven(alone["findings"])["text"].startswith("sandbox-ai itself sent SIGKILL to it at ")
    # (the kept file stays bounded: its newer half is kept)
    for number in range(4000):
        L.record_kill(number + 10_000, signal.SIGTERM, "x", "y" * 60, path=path)
    assert path.stat().st_size <= L.KILLS_LIMIT + 4096


# --- the journal: who ended it ----------------------------------------------------------------------------------------

def test_the_journal_names_the_kernels_oom_kill_oomd_earlyoom_a_coredump_and_a_logout():
    start = FACTS["started"]
    kernel = {"__REALTIME_TIMESTAMP": at(start + 50), "_TRANSPORT": "kernel",
              "MESSAGE": "Memory cgroup out of memory: Killed process 4321 (python3) total-vm:1kB"}
    oomd = {"__REALTIME_TIMESTAMP": at(start + 60), "SYSLOG_IDENTIFIER": "systemd-oomd",
            "MESSAGE": "Killed /user.slice/user-1000.slice/user@1000.service/app.slice due to memory pressure for "
                       "/user.slice/user-1000.slice/user@1000.service being 62.25% > 50.00% for > 20s with reclaim"}
    other = {**oomd, "MESSAGE": "Killed /user.slice/user-1001.slice due to memory pressure for x"}
    early = {"__REALTIME_TIMESTAMP": at(start + 70), "SYSLOG_IDENTIFIER": "earlyoom",
             "MESSAGE": 'sending SIGTERM to process 4321 uid 1000 "python3": badness 900, VmRSS 1200 MiB'}
    core = {"__REALTIME_TIMESTAMP": at(start + 80), "SYSLOG_IDENTIFIER": "systemd-coredump", "COREDUMP_PID": "4321",
            "COREDUMP_SIGNAL_NAME": "SIGSEGV", "COREDUMP_COMM": "python3.12",
            "MESSAGE": "Process 4321 (python3.12) of user 1000 dumped core."}
    for rows, check, cause, said in (
            ([kernel], "kernel-oom", "oom", "the kernel's OOM killer killed it at "),
            ([other, oomd], "oom-daemons", "oom", "systemd-oomd killed /user.slice/user-1000.slice/user@1000.service/"
                                                  "app.slice at "),
            ([early], "oom-daemons", "oom", "earlyoom killed it at "),
            ([core], "coredump", "crash", "it crashed at ")):
        found = L.journal_findings(FACTS, start, start + 100, "all", runner=journal_runner(rows))
        top = E.proven(found)
        assert top["check"] == check and top["cause"] == cause and top["text"].startswith(said), found
    assert "SIGSEGV in python3.12 (coredump kept: coredumpctl info 4321)" in E.proven(L.journal_findings(
        FACTS, start, start + 100, "all", runner=journal_runner([core])))["text"]
    assert "its memory cgroup's limit ran out" in E.proven(L.journal_findings(
        FACTS, start, start + 100, "all", runner=journal_runner([kernel])))["text"]
    # a login session's start: its logout
    session = {**FACTS, "starter_cgroup": "/user.slice/user-1000.slice/session-3.scope",
               "cgroup": "/user.slice/user-1000.slice/session-3.scope"}
    logout = {"__REALTIME_TIMESTAMP": at(start + 90), "SYSLOG_IDENTIFIER": "systemd-logind",
              "MESSAGE": "Removed session 3."}
    run = journal_runner([logout])
    top = E.proven(L.journal_findings(session, start, start + 100, "all", runner=run))
    assert top["cause"] == "user-session-ended" and "you logged out: logind ended login session 3" in top["text"]
    assert "UNIT=session-3.scope" in run.calls[0]
    # nothing of it: each check said as ruled out
    nothing = L.journal_findings(FACTS, start, start + 100, "all", runner=journal_runner([other]))
    assert {item["check"]: item["state"] for item in nothing} == {"kernel-oom": "none", "oom-daemons": "none",
                                                                 "coredump": "none", "logout": "none"}
    assert L.journal_findings(FACTS, start, start + 100, "all", runner=journal_runner(refused=True)) is None


def test_its_unit_stopped_or_killed_for_memory_is_said_with_what_that_unit_was():
    start = FACTS["started"]
    stopped = {"__REALTIME_TIMESTAMP": at(start + 5), "USER_UNIT": "app-gnome-terminal-9.scope",
               "MESSAGE": "Stopped app-gnome-terminal-9.scope - VTE child process."}
    found = L.unit_findings(FACTS, start, start + 100, None, runner=journal_runner(user=[stopped]))
    assert found[0]["cause"] == "signal"
    assert found[0]["text"].startswith("the unit app-gnome-terminal-9.scope of the app or terminal window it was "
                                       "started from (closing that window ends it) was stopped at ")
    oom = {**stopped, "MESSAGE": "app-gnome-terminal-9.scope: Failed with result 'oom-kill'."}
    assert L.unit_findings(FACTS, start, start + 100, None, runner=journal_runner(user=[stopped, oom]))[0]["cause"] \
        == "oom"
    own = {**FACTS, "unit": "sandbox-ai-supervisor-claude-1a2b3c4d.scope",
           "cgroup": "/user.slice/user-1000.slice/user@1000.service/app.slice/sandbox-ai-supervisor-claude-1a2b3c4d.scope"}
    run = journal_runner(user=[])
    gone = L.unit_findings(own, start, start + 100, "sandbox-ai-supervisor-claude-1a2b3c4d.scope", runner=run)
    assert gone[0]["text"].startswith("its own unit sandbox-ai-supervisor-claude-1a2b3c4d.scope is gone")
    assert ["-u", "sandbox-ai-supervisor-claude-1a2b3c4d.scope"] == run.calls[0][-6:-4] or \
        "sandbox-ai-supervisor-claude-1a2b3c4d.scope" in run.calls[0]
    other = {"__REALTIME_TIMESTAMP": at(start + 5), "USER_UNIT": "x.service", "MESSAGE": "Started x.service."}
    assert L.unit_findings(FACTS, start, start + 100, None, runner=journal_runner(user=[other]))[0]["state"] == \
        "none"
    # a journal that keeps nothing of that time (no journald, a volatile one after a restart) rules nothing out
    assert L.unit_findings(FACTS, start, start + 100, None, runner=journal_runner(user=[])) is None
    assert L.journal_findings(FACTS, start, start + 100, "all", runner=journal_runner([])) == "empty"
    said = L.diagnose({**FACTS, "started": start}, None, platform="linux", runner=journal_runner([]), access="all",
                      now=start + 100, kills="/nonexistent/kills.jsonl", cgroups="/nonexistent")
    assert said["journal"] == "empty"
    found = E.silent_end({**FACTS, "boot": start - 10}, start - 10, lambda f: said)
    assert "not checked: the kernel's OOM killer" in found["evidence"]
    assert "(the journal keeps nothing of that time)" in found["evidence"]


def test_a_journal_that_is_not_readable_is_said_and_its_fix_named(tmp_path):
    facts = {**FACTS, "started": time.time() - 60, "boot": time.time() - 3600}
    said = L.diagnose(facts, tmp_path, platform="linux", runner=journal_runner(refused=True), access="own",
                      kills=tmp_path / "kills.jsonl", cgroups=tmp_path / "nocg", user="user")
    found = E.explain(None, facts=facts, boot=facts["boot"], look=lambda f: said)
    assert found["ended_by"] == "unknown" and found["journal_unreadable"]
    assert ("not checked: the kernel's OOM killer, systemd-oomd, earlyoom and nohang, a coredump, a logout, its unit "
            "being stopped (the system journal is not readable for user (not in the group systemd-journal))") in \
        found["evidence"]
    assert "a SIGKILL" not in found["evidence"]
    fix = L.journal_fix("user")
    assert fix["commands"] == [["sudo", "usermod", "-aG", "systemd-journal", "user"]]
    fixes = load("sandbox_ai_fixes_crash_test", "fixes.py")
    block = fixes.refusal("x", [fix], flag=None, again="ask again")
    assert "What fixes it (copy these lines), then ask again:\n  sudo usermod -aG systemd-journal user" in block
    assert L.journal_access(uid=1000, groups=[1000, 190], names={1000: "user", 190: "systemd-journal"}.get) == "all"
    assert L.journal_access(uid=1000, groups=[1000], names={1000: "user"}.get) == "own"
    assert L.journal_access(uid=0, groups=[]) == "all"


def test_after_the_usermod_the_journal_is_read_through_the_group():
    run = journal_runner([])
    L.journal_entries(["_TRANSPORT=kernel"], 1, 2, runner=run, through_group="systemd-journal")
    assert run.calls[0][:3] == ["sg", "systemd-journal", "-c"] and "journalctl" in run.calls[0][3]


def test_a_mac_crash_report_and_a_memorystatus_kill(tmp_path):
    reports = tmp_path / "DiagnosticReports"
    reports.mkdir()
    (reports / "Python-2026-12-29-120310.ips").write_text('{"app_name":"Python","bug_type":"309"}\n{\n  "pid" : 4321,\n'
                                                           '  "exception" : {"type":"EXC_BAD_ACCESS","signal":"SIGSEGV"}\n}')

    def log(command, **kw):
        return subprocess.CompletedProcess(command, 0, "2026-12-29 12:03:10.1 kernel: memorystatus: killing_specific_"
                                                       "process pid 4321 [Python] (vm-pageshortage 0) 1234KB\n", "")
    found = L.mac_findings({**FACTS, "started": time.time() - 60}, time.time() - 60, time.time(), runner=log,
                           reports=reports)
    states = {item["check"]: item for item in found}
    assert states["mac-crash-report"]["cause"] == "crash" and "SIGSEGV" in states["mac-crash-report"]["text"]
    assert states["mac-memorystatus"]["cause"] == "oom" and "macOS killed it for memory" in \
        states["mac-memorystatus"]["text"]
    assert E.proven(found)["check"] == "mac-crash-report"


def test_what_proves_it_comes_first_the_rest_is_said_too(tmp_path):
    proc = fake_proc(tmp_path)
    (tmp_path / "heartbeat.json").write_text(json.dumps(
        L.life_sign(FACTS["run"], pid=4321, proc=proc, platform="linux", now=FACTS["started"] + 40)))
    start = FACTS["started"]
    oomd = {"__REALTIME_TIMESTAMP": at(start + 50), "SYSLOG_IDENTIFIER": "systemd-oomd",
            "MESSAGE": f"Killed {FACTS['cgroup']} due to memory pressure for /user.slice being 70% > 50%"}
    said = L.diagnose(FACTS, tmp_path, platform="linux", runner=journal_runner([oomd]), access="all",
                      kills=tmp_path / "kills.jsonl", cgroups=tmp_path / "nocg", now=start + 100)
    found = E.explain(None, facts=FACTS, boot=1_799_990_000, look=lambda f: said)
    assert found["ended_by"] == "oom"
    clock = time.strftime("%H:%M:%S", time.localtime(start + 50))
    assert found["cause_text"] == (f"its supervisor (PID 4321) ended without a word: systemd-oomd killed "
                                   f"{FACTS['cgroup']} at {clock} for memory pressure (its own cgroup)")
    assert found["alive_text"].startswith("last seen alive ") and "host memory 93 % used" in found["alive_text"]
    assert found["evidence"] == found["cause_text"] + "; " + found["alive_text"]


# --- end to end: ./sandbox-ai with the fake Podman --------------------------------------------------------------------

@pytest.fixture
def host(tmp_path):
    from live_fakes import Host
    made = Host(tmp_path)
    made.add_image("localhost/claude-sandbox:latest")
    made.env["SANDBOX_AI_WHY_NO_HOST_CHECKS"] = "1"
    made.env["SANDBOX_AI_CRASH_CAPTURE"] = "1"
    return made


def wait_for(check, seconds=60.0):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.1)
    return False


def running_start(host):
    process = host.popen("claude", env={"FAKE_PODMAN_RUN": "0:30"})
    sessions = Path(host.env.get("XDG_STATE_HOME") or Path(host.env["HOME"]) / ".local/state") / "sandbox-ai" / \
        "sessions"
    assert wait_for(lambda: any(sessions.glob("*/heartbeat.json"))), "no heartbeat was written"
    return process, next(sessions.glob("*/heartbeat.json")).parent


def test_e2e_a_supervisor_that_segfaults_is_named_with_its_place_and_its_last_heartbeat(host):
    process, directory = running_start(host)
    facts = json.loads((directory / "run-facts.json").read_text())
    beat = json.loads((directory / "heartbeat.json").read_text())
    assert beat["run"] == facts["run"] and beat["pid"] == facts["pid"] == process.pid
    assert (directory / "crash.log").read_text().startswith(f"sandbox-ai supervisor: run {facts['run']}, PID ")
    time.sleep(0.5)
    process.send_signal(signal.SIGSEGV)  # (a fault in the supervisor: faulthandler writes all threads' tracebacks)
    process.communicate(timeout=60)
    assert process.returncode == -signal.SIGSEGV
    assert "Fatal Python error: Segmentation fault" in (directory / "crash.log").read_text()
    answer = json.loads(host.run("why", directory.name, "--json").stdout)
    assert answer["ended_by"] in ("crash", None), answer  # (None: its sandbox seen as running on - orphaned)
    assert "ended without a word: it crashed: Segmentation fault at " in answer["evidence"], answer
    assert answer["alive_text"].startswith("last seen alive "), answer
    text = host.run("why", directory.name)
    lines = text.stdout.splitlines()
    assert "it crashed: Segmentation fault at " in lines[0] and "crash.log" in lines[0], text.stdout
    assert lines[1].startswith("Last seen alive "), text.stdout


def test_e2e_a_supervisor_killed_by_sandbox_ai_itself_says_who_and_why(host):
    process, directory = running_start(host)
    state = Path(host.env.get("XDG_STATE_HOME") or Path(host.env["HOME"]) / ".local/state")
    # (as the web interface does when its terminal of a run is closed and the run does not end: its process group)
    subprocess.run([sys.executable, "-c", "import importlib.util, signal, sys; s = importlib.util.spec_from_file_"
                    "location('l', sys.argv[1]); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); "
                    "m.kill_sent(int(sys.argv[2]), signal.SIGKILL, 'the web interface', 'its terminal was closed')",
                    str(ROOT / "sandbox" / "lifesigns.py"), str(process.pid)],
                   env={**host.env, "XDG_STATE_HOME": str(state)}, check=True, timeout=60)
    process.communicate(timeout=60)
    assert (state / "sandbox-ai" / "kills.jsonl").is_file()
    answer = json.loads(host.run("why", directory.name, "--json").stdout)
    assert ("ended without a word: sandbox-ai itself sent SIGKILL to it at " in answer["evidence"]
            and "the web interface (its terminal was closed)" in answer["evidence"]), answer
    listed = json.loads(host.run("list", "--json").stdout)
    assert "sandbox-ai itself sent SIGKILL to it" in json.dumps(listed)  # (list, the app's and the web's rows too)


# --- the journal's fix in place: the CLI's block, the web's button, the app's window ----------------------------------

def test_why_names_the_journals_fix_as_the_block_the_app_and_the_web_run():
    W = load("sandbox_ai_why_crash_test", "why.py")
    result = {"journal_unreadable": True, "user": "user"}
    block = W.journal_fix_block(result)
    assert block.startswith("The system journal is not readable for you: what ended it may be written there.\n"
                            "What fixes it (copy these lines), then ask again:\n  sudo usermod -aG systemd-journal user")
    assert W.journal_fix_block({**result, "journal_asked": True}) is None  # (asked on this terminal: not again)
    assert W.journal_fix_block({"user": "user"}) is None


def test_the_web_s_why_offers_the_journals_fix_as_a_button(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "tests"))
    spec = importlib.util.spec_from_file_location("test_web_for_crash_why", ROOT / "tests" / "test_web.py")
    T = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(T)
    for name, folder in (("HOME", "h"), ("XDG_CONFIG_HOME", "c"), ("XDG_STATE_HOME", "s"), ("XDG_DATA_HOME", "d"),
                         ("XDG_CACHE_HOME", "k"), ("XDG_RUNTIME_DIR", "r")):
        (tmp_path / folder).mkdir(mode=0o700, exist_ok=True)
        monkeypatch.setenv(name, str(tmp_path / folder))
    said = ("q1: its sandbox runs on without its supervisor: its supervisor (PID 7) ended without a word: the cause "
            "was not found - ruled out: a kill by sandbox-ai itself; not checked: the kernel's OOM killer\n"
            "The system journal is not readable for you: what ended it may be written there.\n"
            "What fixes it (copy these lines), then ask again:\n  sudo usermod -aG systemd-journal user\n"
            "Save your work in it, then: sandbox-ai stop q1\n")
    api = T.w.Api(runner=lambda host, args, timeout=120, input=None: (0, said, ""))
    found = api.why({"host": "local", "name": "q1"}, b"")
    assert found["fix"]["commands"] == "sudo usermod -aG systemd-journal user" and found["fix"]["steps"] == 0
    assert "copy these lines" not in found["output"] and "sudo usermod" not in found["output"]
    assert found["output"].startswith("q1: its sandbox runs on") and "Save your work in it" in found["output"]
    # the terminal it opens runs that host's own words (kept here), never what the browser sends
    argv = T.w.fix_root_argv("local", found["fix"]["id"])
    assert "usermod -aG systemd-journal user" in " ".join(argv)



@pytest.mark.skipif(not __import__("shutil").which("node"), reason="needs node")
def test_the_web_s_why_card_has_the_journals_fix_button(tmp_path):
    from test_web import FAKE_DOM, run_driver
    driver = FAKE_DOM + r"""
const byId = (id) => body.all().find(n => n.id === id);
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  answer = (method, path) => path.endsWith("/why") ? { output: "q1: its sandbox runs on without its supervisor: x\n", fix: { id: "said:abc", steps: 0, commands: "sudo usermod -aG systemd-journal user" } } : { output: "ok" };
  vm.runInContext('whyCard(__main, { host: "ct1", name: "q1", state: "orphaned" })', context); await settle();
  const card = byId("why-card");
  const button = card.all().find(n => n.tagName === "button" && n.textContent === "Let it read the system journal");
  result.button = !!button;
  result.title = button ? button.attributes.title : "";
  result.text = card.textContent.includes("its sandbox runs on without its supervisor");
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""
    result = run_driver(tmp_path, driver, "whyfix")
    assert result == {"button": True, "title": "sudo usermod -aG systemd-journal user", "text": True}


def test_e2e_a_stop_keeps_the_signal_it_sends_and_ends_through_the_clean_up(host):
    process, directory = running_start(host)
    name = json.loads((directory / "session.json").read_text()).get("name") or directory.name
    done = host.run("stop", name)
    process.communicate(timeout=120)
    assert done.returncode == 0, done.stderr
    state = Path(host.env.get("XDG_STATE_HOME") or Path(host.env["HOME"]) / ".local/state")
    kills = [json.loads(line) for line in (state / "sandbox-ai" / "kills.jsonl").read_text().splitlines()]
    assert kills[-1]["signal"] == "SIGTERM" and kills[-1]["who"] == f"sandbox-ai stop {name}"
    assert kills[-1]["pid"] == process.pid
    assert "the run ended through its clean-up" in (directory / "crash.log").read_text()
    answer = json.loads(host.run("why", directory.name, "--json").stdout)
    assert answer["ended_by"] == "stop", answer  # (its stop record says it: no crash, no guess)


def test_the_web_s_terminal_kills_are_kept(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "tests"))
    spec = importlib.util.spec_from_file_location("test_web_for_crash_kills", ROOT / "tests" / "test_web.py")
    T = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(T)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    T.w.kill_noted(4300, signal.SIGHUP, "the web interface", "its terminal was closed")
    line = json.loads((tmp_path / "sandbox-ai" / "kills.jsonl").read_text())
    assert (line["pid"], line["group"], line["signal"], line["who"]) == (4300, True, "SIGHUP", "the web interface")


# --- an orphaned start (its pod runs on): the hotfix's orphan cause, with what the life signs prove ------------------

def this_boot():
    """When this machine booted, as a supervisor keeps it in its run's facts: a boot time made up before it (an hour
    before the run) said "the machine restarted" on a CI runner booted less than an hour ago (CI #256)."""
    boot = E.boot_time()
    assert boot is not None, "no btime in /proc/stat"
    return boot


def orphan_host(tmp_path):
    import live_fakes as F
    made = F.Host(tmp_path / "h")
    made.add_image("localhost/claude-sandbox:latest")
    made.env["SANDBOX_AI_WHY_NO_HOST_CHECKS"] = "1"
    return made


def test_e2e_an_orphans_crash_and_last_heartbeat_are_said_by_list_why_and_its_notice(tmp_path):
    from test_hotfix_orphaned_stop import orphaned
    host = orphan_host(tmp_path)
    directory, _, env = orphaned(host, tmp_path)
    run, started = "claude-0badc0de", time.time() - 120
    (directory / "run-facts.json").write_text(json.dumps({"run": run, "started": started, "pid": 4242,
                                                          "boot": this_boot()}))
    # (what the supervisor kept: its crash.log - faulthandler's dump at its fault - and its last heartbeat)
    (directory / "crash.log").write_text(
        f"sandbox-ai supervisor: run {run}, PID 4242, started 2026-12-29T12:00:00Z\nFatal Python error: Segmentation "
        "fault\n\nThread 0x00007f01 (most recent call first):\n  File \"/x/endcause.py\", line 9 in watch_end\n\n"
        "Current thread 0x00007f00 (most recent call first):\n  File \"/x/launcher_08_pods_processes_bwrap.py\", "
        "line 1234 in run_pod\n  File \"/x/agent_sandbox.py\", line 5 in main\n")
    (directory / "heartbeat.json").write_text(json.dumps({"run": run, "pid": 4242, "at": started + 60,
                                                          "rss_kb": 81920, "mem_total_kb": 1000, "mem_available_kb": 100}))
    listed = host.run("list", "--json", "--all", env=env)
    entry = next(e for e in json.loads(listed.stdout) if e.get("name") == "web")
    cause = entry["orphaned_cause"]
    assert entry["state"] == "orphaned" and cause["cause"] == "crash" and not cause["guess"], cause
    assert "its supervisor (PID 4242): it crashed: Segmentation fault at launcher_08_pods_processes_bwrap.py:1234 " \
           "in run_pod" in cause["evidence"], cause
    assert "last seen alive " in cause["evidence"] and "(80 MB; host memory 90 % used)" in cause["evidence"]
    assert "Segmentation fault" in entry["orphaned_why"]  # (the line below the table, the app's and the web's notice)
    text = host.run("why", "web", env=env).stdout.splitlines()
    assert text[0].startswith("web: its sandbox runs on without its supervisor, which ended ") and \
        "its supervisor crashed - its supervisor (PID 4242): it crashed: Segmentation fault" in text[0], text
    assert "last seen alive" not in text[0] and text[1].startswith("Last seen alive "), text
    assert any(line.startswith("What to do: a fault of sandbox-ai") for line in text), text


def test_e2e_an_orphan_killed_without_a_word_says_what_was_ruled_out_not_a_sigkill_or_a_crash(tmp_path):
    from test_hotfix_orphaned_stop import orphaned
    host = orphan_host(tmp_path)
    directory, _, env = orphaned(host, tmp_path)
    run, started = "claude-0badc0de", time.time() - 120
    (directory / "run-facts.json").write_text(json.dumps({"run": run, "started": started, "pid": 4242,
                                                          "boot": this_boot()}))
    (directory / "crash.log").write_text(f"sandbox-ai supervisor: run {run}, PID 4242, started x\n")
    data = json.loads(host.run("why", "web", "--json", env=env).stdout)
    cause = data["orphaned_cause"]
    assert cause["cause"] == "killed", cause
    assert "ended without a word: the cause was not found - ruled out: a crash (crash.log), a kill by sandbox-ai " \
           "itself" in cause["evidence"], cause
    assert "a SIGKILL (kill -9" not in cause["evidence"]
