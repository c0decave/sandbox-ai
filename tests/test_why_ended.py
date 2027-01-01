"""A sandbox that ends says why (user report 2026-11-27: "all my Claude sandboxes died at once, no idea why" - on
this machine and on a host over SSH; nothing told them). endcause.py: what the launcher knows at the end (exit.json
"ended_by", "evidence"), what the records say after the fact, starts that ended together, what this host shows now;
`sandbox-ai why` through the real entry point; list --json carries it."""
import importlib.util
import json
from pathlib import Path
import signal
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


E = load("sandbox_ai_endcause_test", "endcause.py")


def test_what_the_launcher_knows_at_the_end():
    assert E.at_end(None, SystemExit(128 + signal.SIGTERM)) == {"ended_by": "signal",
                                                                 "evidence": "the supervisor got SIGTERM"}
    assert E.at_end(None, SystemExit(128 + signal.SIGHUP))["evidence"] == "the supervisor got SIGHUP"
    oom = E.at_end(137, None, oom=2)
    assert oom["ended_by"] == "oom" and "OOM killer ended 2 processes" in oom["evidence"] and "oom_kill" in \
        oom["evidence"]
    guard = E.at_end(1, None, guard_ended=[{"name": "node", "pid": 42}])
    assert guard["ended_by"] == "memory-guard" and "node (PID 42)" in guard["evidence"]
    assert E.at_end(0) == {"ended_by": "agent-exit", "evidence": "the agent exited with status 0"}
    killed = E.at_end(137)
    assert killed["ended_by"] == "signal" and "SIGKILL" in killed["evidence"] and "not known" in killed["evidence"]
    assert "SIGTERM (exit status 143)" in E.at_end(143)["evidence"]
    assert E.at_end(125)["ended_by"] == "unknown" and "Podman" in E.at_end(125)["evidence"]
    assert E.at_end(None)["ended_by"] == "unknown"  # never a guess stated as a fact


def test_the_records_after_the_fact():
    assert E.explain({"status": 143}, stop="sandbox-ai stop q1")["ended_by"] == "stop"  # a stop first: no failure
    assert E.explain({"status": 0, "ended_by": "oom", "evidence": "x"})["ended_by"] == "oom"
    assert E.explain({}, tmux={"status": 3, "seconds": 12})["evidence"] == (
        "the agent exited with status 3 after 12 s (the sandbox's word: the agent can write that status itself)")
    gone = E.explain({}, supervisor_end={"why": "its supervisor was killed"})
    assert gone["ended_by"] == "unknown" and "ran on" in gone["evidence"]
    assert E.explain({"status": 137})["ended_by"] == "signal" and "SIGKILL" in E.explain({"status": 137})["evidence"]
    assert E.explain(None) == {"ended_by": "unknown", "evidence": "nothing was recorded of its end"}


def test_starts_that_ended_together():
    rows = [("a", "2026-11-27T16:00:31Z"), ("b", "2026-11-27T16:00:32Z"), ("c", "2026-11-27T16:00:33Z"),
            ("d", "2026-11-27T17:00:00Z")]
    assert E.together(rows) == [[("a", "2026-11-27T16:00:31Z"), ("b", "2026-11-27T16:00:32Z"),
                                 ("c", "2026-11-27T16:00:33Z")]]
    assert E.together(rows[3:]) == []


def test_what_this_host_shows(tmp_path):
    proc = tmp_path / "proc"
    (proc / "pressure").mkdir(parents=True)
    ended = time.time() - 600
    (proc / "stat").write_text(f"cpu 1 2 3\nbtime {int(ended + 120)}\n")  # started after they ended: a reboot
    (proc / "pressure" / "memory").write_text("some avg10=0.00 avg60=1.50 avg300=12.25 total=1\nfull avg10=0 avg60=0 "
                                              "avg300=0 total=0\n")
    lines = E.host_evidence(ended, proc=proc, runtime_dir=str(tmp_path / "gone"), podman_answers=lambda: False,
                            dns_answers=lambda: True)
    text = "\n".join(lines)
    assert "after they ended: a reboot or a power loss" in text
    assert "runtime folder" in text and "is not there" in text
    assert "memory pressure now: 12.2 %" in text or "memory pressure now: 12.3 %" in text
    assert "Podman does not answer now" in text and "DNS answers now" in text
    (proc / "stat").write_text(f"btime {int(ended - 86400)}\n")
    assert any("no reboot in between" in line for line in E.host_evidence(ended, proc=proc))


# --- end to end: ./sandbox-ai with the fake Podman --------------------------------------------------------------------

@pytest.fixture
def host(tmp_path):
    from live_fakes import Host
    made = Host(tmp_path)
    made.add_image("localhost/claude-sandbox:latest")
    made.env["SANDBOX_AI_WHY_NO_HOST_CHECKS"] = "1"
    return made


def started(host, status):
    result = host.run("claude", env={"FAKE_PODMAN_RUN": f"{status}:0"})
    name = next(line.split()[1] for line in result.stderr.splitlines()
                if line.startswith("agent-sandbox: ") and " keeps its HOME; continue it with" in line)
    return name


def test_e2e_why_one_start_and_several_that_ended_together(host):
    first, second, third = started(host, 3), started(host, 143), started(host, 143)
    one = host.run("why", first)
    assert one.returncode == 0, one.stderr
    lines = one.stdout.splitlines()
    assert lines[0].startswith(f"{first} ended ") and "the agent ended by itself - the agent exited with status 3" in \
        lines[0]
    assert "What to do: continue it with: sandbox-ai resume " + first in one.stdout  # (no error in its log: it does not say "its last lines say why")
    data = json.loads(host.run("why", first, "--json").stdout)
    assert data["ended_by"] == "agent-exit" and data["supervisor_tail"] is not None
    every = host.run("why")
    assert every.returncode == 0, every.stderr
    # the two ended by a signal together; the one whose agent exited by itself is its own end
    together = next(line for line in every.stdout.splitlines() if "starts ended at " in line)
    assert together.startswith("2 starts ended at ") and "a cause outside them" in together
    assert second in together and third in together and first not in together
    # (one table of the starts since the cli-tables review, BY and EVIDENCE wrapped in their columns: review R4)
    assert any(line.startswith(f"{second} ") for line in every.stdout.splitlines())
    assert "SIGTERM (exit status 143)" in " ".join(every.stdout.split())
    assert max(len(line) for line in every.stdout.splitlines() if "starts ended at " not in line) <= 100
    listed = json.loads(host.run("list", "--json").stdout)
    rows = listed if isinstance(listed, list) else listed.get("starts") or listed.get("sessions") or []
    flat = json.dumps(listed)
    assert '"ended_by": "agent-exit"' in flat and "the agent exited with status 3" in flat


# --- the causes 0.2.36 did not tell apart (item 1 of the second part) -------------------------------------------------

def fake_proc(tmp_path, helper="pasta", netns="net:[4026532999]", other="net:[4026531840]"):
    """A /proc with the sandbox's first process (PID 100, in NETNS), the pod's network helper (PID 200, holding NETNS
    open), another pasta of another sandbox (PID 300) and this host's btime."""
    proc = tmp_path / "proc"
    (proc / "100" / "ns").mkdir(parents=True)
    (proc / "100" / "ns" / "net").symlink_to(netns)
    for pid, held in ((200, netns), (300, other)):
        (proc / str(pid) / "fd").mkdir(parents=True)
        (proc / str(pid) / "comm").write_text(helper + "\n")
        (proc / str(pid) / "stat").write_text(f"{pid} ({helper}) S 1 1 1 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 777 0 0\n")
        (proc / str(pid) / "fd" / "0").symlink_to("/dev/null")
        (proc / str(pid) / "fd" / "5").symlink_to(held)
    (proc / "stat").write_text("cpu 1 2 3\nbtime 1700000000\n")
    return proc


def test_the_network_helper_of_a_sandbox_is_found_by_its_network_namespace(tmp_path):
    proc = fake_proc(tmp_path)
    assert E.network_helper(100, proc=proc) == {"name": "pasta", "pid": 200, "start": 777}
    assert E.network_helper(999, proc=proc) is None  # no such process: nothing guessed
    import shutil
    shutil.rmtree(proc / "200")
    assert E.network_helper(100, proc=proc) is None  # the other sandbox's pasta is not this one's


def test_the_end_watch_sees_the_network_helper_go_before_the_sandbox(tmp_path):
    import shutil
    proc = fake_proc(tmp_path)
    clock = iter(range(1000, 2000, 2))
    watch = E.EndWatch(lambda: 100, proc=proc, clock=lambda: float(next(clock)))
    watch.check()  # found
    assert watch.helper == {"name": "pasta", "pid": 200, "start": 777} and watch.helper_gone is None
    watch.check()
    assert watch.helper_gone is None
    shutil.rmtree(proc / "200")  # pasta ended (killed, or a suspend ended it)
    watch.check()
    gone = watch.helper_gone
    assert isinstance(gone, float)
    facts = watch.facts(ended_at=gone + 7)
    assert facts["helper"] == {"name": "pasta", "pid": 200, "gone_at": gone}
    # the PID given out again to another program: gone all the same
    proc2 = fake_proc(tmp_path / "again")
    watch2 = E.EndWatch(lambda: 100, proc=proc2)
    watch2.check()
    (proc2 / "200" / "stat").write_text("200 (bash) S 1 1 1 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 999 0 0\n")
    watch2.check()
    assert watch2.helper_gone is not None
    # bwrap: slirp4netns is the launcher's own child, its PID known at once
    proc3 = fake_proc(tmp_path / "bwrap", helper="slirp4netns")
    watch3 = E.EndWatch(lambda: None, proc=proc3, helper=lambda: 200)
    watch3.check()
    assert watch3.helper["name"] == "slirp4netns"


def test_what_the_launcher_knows_at_the_end_now():
    ended = 1_800_000_000.0
    helper = E.at_end(1, None, facts={"helper": {"name": "pasta", "pid": 200, "gone_at": ended - 9},
                                      "ended_at": ended})
    assert helper["ended_by"] == "network-helper-gone"
    assert "its network helper pasta (PID 200) ended at " in helper["evidence"] and "9 s before the sandbox" in \
        helper["evidence"]
    # gone only with the sandbox's own end: no cause of it
    assert E.at_end(0, None, facts={"helper": {"name": "pasta", "pid": 200, "gone_at": ended},
                                    "ended_at": ended})["ended_by"] == "agent-exit"
    pod = E.at_end(137, None, facts={"pod_gone": "sbx-q1"})
    assert pod["ended_by"] == "pod-gone" and "its pod sbx-q1 was gone" in pod["evidence"]
    slept = E.at_end(0, None, facts={"suspended": 754})
    assert slept["ended_by"] == "agent-exit" and "the machine was suspended for 13 min during the run" in \
        slept["evidence"]
    assert "suspended" not in E.at_end(0, None, facts={"suspended": 5})["evidence"]
    updated = E.at_end(143, None, facts={"podman_changed": "/usr/bin/podman at 15:58"})
    assert "Podman's program changed during the run (/usr/bin/podman at 15:58)" in updated["evidence"]
    # the supervisor's last words decide what its signal was
    words = {"signal": "SIGTERM", "parent": {"pid": 1, "name": "systemd"}, "system": "stopping", "user": "stopping"}
    assert E.at_end(None, SystemExit(143), words=words)["ended_by"] == "host-shutdown"
    words = {**words, "system": "running"}
    session = E.at_end(None, SystemExit(143), words=words)
    assert session["ended_by"] == "user-session-ended" and "systemctl --user is-system-running: stopping" in \
        session["evidence"]
    plain = E.at_end(None, SystemExit(129), words={"signal": "SIGHUP", "parent": {"pid": 812, "name": "tmux: server"},
                                                   "system": "running", "user": "running", "runtime_dir": True})
    assert plain["ended_by"] == "signal" and "its parent: tmux: server (PID 812)" in plain["evidence"]


def test_the_supervisors_last_words(tmp_path):
    proc = tmp_path / "proc"
    (proc / "812").mkdir(parents=True)
    (proc / "812" / "comm").write_text("tmux: server\n")
    asked = []

    def ask(command, **kw):
        asked.append(command)
        import subprocess
        return subprocess.CompletedProcess(command, 1, "stopping\n" if "--user" in command else "running\n", "")
    line = E.last_words(1, "r1", tmp_path, parent=812, proc=proc, runtime_dir=str(tmp_path), runner=ask)
    assert line == ("the supervisor got SIGHUP (its parent: tmux: server, PID 812; the system: running; your user "
                    "session: stopping)")
    words = E.read_record(tmp_path, E.LAST_WORDS, run="r1")
    assert words["signal"] == "SIGHUP" and words["user"] == "stopping" and words["runtime_dir"] is True
    assert E.read_record(tmp_path, E.LAST_WORDS, run="r2") is None  # another run's words are not this one's
    # said once: a second signal during the clean-up does not overwrite the first
    E.last_words(15, "r1", tmp_path, parent=812, proc=proc, runtime_dir=str(tmp_path), runner=ask)
    assert E.read_record(tmp_path, E.LAST_WORDS, run="r1")["signal"] == "SIGHUP"
    # no systemctl (macOS, a container): not asked, nothing claimed
    def missing(command, **kw):
        raise FileNotFoundError(command[0])
    line = E.last_words(15, "r3", tmp_path / "x", parent=812, proc=proc, runtime_dir="/nonexistent", runner=missing)
    assert line == ("the supervisor got SIGTERM (its parent: tmux: server, PID 812; your user session's runtime "
                    "folder /nonexistent is gone)")


def test_the_records_of_a_run_without_an_end(tmp_path):
    facts = {"run": "r2", "started": 1_800_000_000, "boot": 1_799_990_000, "pid": 4321, "cgroup": "/user.slice/x"}
    # exit.json of the run before: not this run's end
    old = {"run": "r1", "status": 0, "ended_by": "agent-exit", "evidence": "the agent exited with status 0"}
    rebooted = E.explain(old, facts=facts, boot=1_800_000_500)
    assert rebooted["ended_by"] == "unknown"
    assert rebooted["evidence"].startswith("no end was recorded; the machine booted at ")
    assert "after the run started" in rebooted["evidence"]
    looked = []
    silent = E.explain(None, facts=facts, boot=1_799_990_000,
                       look=lambda f: looked.append(f) or {"cgroup_oom": ("/user.slice/x", 2),
                                                           "journal": ["Out of memory: Killed process 4321 (python3)"]})
    assert looked == [facts]
    assert "its supervisor (PID 4321) ended without a word" in silent["evidence"]
    assert "its supervisor's cgroup /user.slice/x counts 2 OOM kills (memory.events)" in silent["evidence"]
    assert "the kernel's journal: Out of memory: Killed process 4321 (python3)" in silent["evidence"]
    assert silent["ended_by"] == "oom"  # (proven: the kernel's journal names its PID - 2026-12-29)
    nothing = E.explain(None, facts=facts, boot=1_799_990_000, look=lambda f: {"journal": None})
    assert nothing["ended_by"] == "unknown"
    assert "the cause was not found; not checked: the kernel's OOM killer" in nothing["evidence"]
    assert "a SIGKILL" not in nothing["evidence"] and "or a crash" not in nothing["evidence"]
    # its last words, though exit.json was never written (the clean-up was cut short)
    words = {"run": "r2", "signal": "SIGTERM", "system": "stopping", "user": "stopping"}
    assert E.explain(old, facts=facts, words=words, boot=1_800_000_500)["ended_by"] == "host-shutdown"
    # this run's exit.json still decides when there is one
    assert E.explain({**old, "run": "r2"}, facts=facts, boot=1)["ended_by"] == "agent-exit"


def test_journal_and_cgroup_reads(tmp_path):
    cg = tmp_path / "cg" / "user.slice" / "x"
    cg.mkdir(parents=True)
    (cg / "memory.events").write_text("low 0\nhigh 0\nmax 3\noom 1\noom_kill 2\n")
    assert E.cgroup_oom_kills("/user.slice/x", root=tmp_path / "cg") == 2
    assert E.cgroup_oom_kills("/user.slice/gone", root=tmp_path / "cg") is None
    import subprocess

    def journal(command, **kw):
        return subprocess.CompletedProcess(command, 0, "2026-11-27T16:00:01 h kernel: Out of memory: Killed process "
                                                       "4321 (python3) total-vm:1kB\n2026-11-27T16:00:02 h kernel: "
                                                       "other\n", "")
    assert E.journal_kills(4321, 1_800_000_000, runner=journal) == [
        "2026-11-27T16:00:01 h kernel: Out of memory: Killed process 4321 (python3) total-vm:1kB"]

    def refused(command, **kw):
        return subprocess.CompletedProcess(command, 1, "", "No journal files were opened due to insufficient "
                                                           "permissions.\n")
    assert E.journal_kills(4321, 1_800_000_000, runner=refused) is None


def name_of(stderr):
    return next(line.split()[1] for line in stderr.splitlines()
                if line.startswith("agent-sandbox: ") and " keeps its HOME; continue it with" in line)


def test_e2e_a_pod_removed_from_outside(host):
    result = host.run("claude", env={"FAKE_PODMAN_RUN": "137:0", "FAKE_PODMAN_POD_REMOVED": "1"})
    name = name_of(result.stderr)
    one = host.run("why", name)
    assert one.returncode == 0, one.stderr
    assert "its pod was removed from outside - its pod " in one.stdout and "was gone when the sandbox ended" in \
        one.stdout
    assert "What to do: something removed its pod (podman pod rm, podman system reset)" in one.stdout


def wait_for(path_or_check, seconds=60.0):
    end = time.time() + seconds
    while time.time() < end:
        if path_or_check():
            return True
        time.sleep(0.1)
    return False


def running_start(host, seconds="20"):
    """A start whose sandbox runs SECONDS: (process, its start's directory) once its facts are written."""
    process = host.popen("claude", env={"FAKE_PODMAN_RUN": f"0:{seconds}"})
    sessions = Path(host.env.get("XDG_STATE_HOME") or Path(host.env["HOME"]) / ".local/state") / "sandbox-ai" / \
        "sessions"
    assert wait_for(lambda: any(sessions.glob("*/run-facts.json"))), "the run's facts were never written"
    return process, next(sessions.glob("*/run-facts.json")).parent


def test_e2e_the_supervisors_last_words_at_sighup(host):
    process, directory = running_start(host)
    time.sleep(1.0)  # (its sandbox runs: the fake's run --pod)
    process.send_signal(signal.SIGHUP)
    _, err = process.communicate(timeout=120)
    assert "agent-sandbox: the supervisor got SIGHUP (its parent: " in err, err
    words = json.loads((directory / "last-words.json").read_text())
    assert words["signal"] == "SIGHUP" and words["parent"]["pid"] > 0
    name = name_of(err)
    one = host.run("why", name)
    assert one.returncode == 0, one.stderr
    assert one.stdout.splitlines()[0].startswith(f"{name} ended ")
    # what the host says decides between a signal, your user session and a shutdown: here none of them stopped
    assert ("the supervisor got SIGHUP" in one.stdout), one.stdout


def test_e2e_a_supervisor_killed_without_a_word(host):
    process, directory = running_start(host)
    time.sleep(1.0)
    process.kill()  # SIGKILL, as the kernel's OOM killer ends it: nothing written
    process.communicate(timeout=60)
    facts = json.loads((directory / "run-facts.json").read_text())
    data = json.loads((directory / "session.json").read_text())
    assert facts["run"] == data["run"] and facts["pid"] > 0
    one = host.run("why", directory.name, "--json")
    assert one.returncode == 0, one.stderr
    answer = json.loads(one.stdout)
    if answer["ended_by"] is None:  # (still seen as running or orphaned: then its words say that)
        pytest.fail(f"not seen as ended: {answer}")
    assert answer["ended_by"] == "unknown"
    # (no bare "a SIGKILL or a crash" any more: what was checked and ruled out - user report 2026-12-29)
    assert answer["evidence"].startswith(f"its supervisor (PID {facts['pid']}) ended without a word: the cause was "
                                         "not found - ruled out: "), answer["evidence"]
    assert "a kill by sandbox-ai itself" in answer["evidence"]


def test_a_network_helper_gone_is_said_at_once(tmp_path):
    import shutil
    proc = fake_proc(tmp_path)
    told = []
    watch = E.EndWatch(lambda: 100, proc=proc, gone=told.append)
    watch.check()
    shutil.rmtree(proc / "200")
    watch.check()
    watch.check()
    assert len(told) == 1 and told[0].startswith("its network helper pasta (PID 200) ended at ")
    assert "the sandbox has no network from now on" in told[0]


# --- the provider's side: the run's connection log (item 2) ------------------------------------------------------------

def http(host, status, at="2026-11-27T16:00:00Z"):
    return {"time": at, "event": "http", "method": "POST", "url": f"https://{host}/v1/messages", "status": status}


def test_the_providers_side_from_the_connection_log(tmp_path):
    hosts = ["api.example.com"]
    said = E.provider_side([http("api.example.com", 200), http("api.example.com", 401), http("other.org", 200),
                            http("api.example.com", 401), http("api.example.com", 401)], hosts)
    assert said == "its last 3 answers from api.example.com were 401 (the login or API key was refused)"
    assert E.provider_side([http("api.example.com", 429)], hosts) == \
        "its last answer from api.example.com was 429 (a rate or usage limit)"
    refused = {"time": "t", "event": "error", "error": "connect: [Errno 111] Connection refused", "names":
               ["api.example.com"], "failure": "refused", "stage": "connect"}
    assert E.provider_side([http("api.example.com", 200), refused, dict(refused, failure="timed out")], hosts) == \
        "its last 2 connections to api.example.com failed (refused, timed out)"
    assert E.provider_side([http("api.example.com", 200)], hosts) is None  # the provider answered: nothing to say
    assert E.provider_side([], hosts) is None
    # read from the run's log in the start's log folder (its last part only)
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "connections-20261127-160000-run-1.jsonl").write_text(
        "\n".join(json.dumps(r) for r in [http("api.example.com", 401)] * 2) + "\nnot json\n")
    (logs / "connections-20261127-150000-run-0.jsonl").write_text(json.dumps(http("api.example.com", 200)) + "\n")
    assert E.provider_of({"logs": str(logs), "model_hosts": hosts}, "run-1") == \
        "its last 2 answers from api.example.com were 401 (the login or API key was refused)"
    assert E.provider_of({"logs": str(logs), "model_hosts": hosts}, "run-9") is None


def test_ends_on_different_hosts_within_a_minute():
    rows = [("local", "q1", "2026-11-27T16:00:01Z", "signal"), ("coding-101", "c3", "2026-11-27T16:00:40Z", "unknown"),
            ("local", "q2", "2026-11-27T17:30:00Z", "signal"), ("local", "q3", "2026-11-27T17:30:20Z", "signal"),
            ("coding-101", "c4", "2026-11-27T16:00:30Z", "agent-exit")]  # its agent's own end: not of the group
    groups = E.across_hosts(rows)
    assert groups == [[("local", "q1", "2026-11-27T16:00:01Z", "signal"),
                       ("coding-101", "c3", "2026-11-27T16:00:40Z", "unknown")]]  # q2, q3: one host only
    text = E.across_text(groups[0])
    assert text.startswith("on this machine and on coding-101 starts ended within 39 s of each other (q1 here; c3 on "
                           "coding-101): a cause between them - the network, or the provider")


def test_e2e_why_with_the_provider_side_and_the_hosts(host, tmp_path):
    from live_fakes import Host
    name = started(host, 1)
    data_dir = Path(host.env.get("XDG_STATE_HOME") or Path(host.env["HOME"]) / ".local/state") / "sandbox-ai"
    directory = next((data_dir / "sessions").glob("*/run-facts.json")).parent
    facts = json.loads((directory / "run-facts.json").read_text())
    assert "api.anthropic.com" in facts["model_hosts"] and facts["logs"]
    log = Path(facts["logs"]) / f"connections-20261127-160000-{facts['run']}.jsonl"
    log.write_text("\n".join(json.dumps(http("api.anthropic.com", 401)) for _ in range(3)) + "\n")
    one = host.run("why", name)
    assert "its last 3 answers from api.anthropic.com [model provider (Anthropic)] were 401 (the login or API key was refused)" in one.stdout
    assert f"What to do: its provider refused its login: log in again (sandbox-ai login claude), then: sandbox-ai " \
        f"resume {name}" in one.stdout
    # another host (over SSH) whose start ended in the same minute
    other = Host(tmp_path / "other", user="other")
    other.add_image("localhost/claude-sandbox:latest")
    other.env["SANDBOX_AI_WHY_NO_HOST_CHECKS"] = "1"
    started(other, 143)
    host.route_ssh("other@coding-101", other)
    assert host.run("hosts", "add", "coding-101", "other@coding-101").returncode == 0
    every = host.run("why", "--hosts")
    assert every.returncode == 0, every.stderr
    across = next(line for line in every.stdout.splitlines() if line.startswith("on this machine and on coding-101"))
    assert "a cause between them - the network, or the provider" in across
    assert any(line.startswith("coding-101 ") for line in every.stdout.splitlines())  # (its HOST column)
    assert "SIGTERM (exit status 143)" in " ".join(every.stdout.split())
    data = json.loads(host.run("why", "--hosts", "--json").stdout)
    assert data["across"] and data["hosts"]["coding-101"]["ended"]


def test_review24_the_providers_answers_do_not_replace_the_help_of_an_end_that_was_not_the_agents(host):
    """Review 24h: a run the kernel's OOM killer (or you, or the host) ended whose last provider answers were 401 got
    "log in again" as what to do - the provider's side is said (a fact), but the help is the cause's own; the
    provider's help stands where the agent ended by itself (or nothing else is known)."""
    name = started(host, 1)
    data_dir = Path(host.env.get("XDG_STATE_HOME") or Path(host.env["HOME"]) / ".local/state") / "sandbox-ai"
    directory = next((data_dir / "sessions").glob("*/run-facts.json")).parent
    facts = json.loads((directory / "run-facts.json").read_text())
    log = Path(facts["logs"]) / f"connections-20261127-160000-{facts['run']}.jsonl"
    log.write_text("\n".join(json.dumps(http("api.anthropic.com", 401)) for _ in range(3)) + "\n")
    record = json.loads((directory / "exit.json").read_text())
    record.update(ended_by="oom", evidence="the kernel's OOM killer ended 2 processes in the sandbox")
    (directory / "exit.json").write_text(json.dumps(record))
    data = json.loads(host.run("why", name, "--json").stdout)
    assert data["ended_by"] == "oom" and "were 401" in data["evidence"], data
    assert "--memory" in data["help"] and "log in again" not in data["help"], data["help"]


def test_review24_exit_status_126_and_127_are_not_said_to_be_podmans_own_failure():
    """Review 24h: the supervisor passes the agent's exit status on (wait_child), and 126/127 are also a shell's
    "cannot run" / "not found" - an agent's task that ends so is not "Podman's own failure, not the agent's"."""
    assert "Podman's own failure" in E.at_end(125)["evidence"]
    for status in (126, 127):
        said = E.at_end(status)
        assert said["ended_by"] == "unknown" and "not the agent's" not in said["evidence"], said
        assert "or the program in the sandbox" in said["evidence"], said


def test_review24_the_sandboxs_own_end_record_does_not_outweigh_what_the_host_shows():
    """Review 24h: the agent can write tmux/ended ({"status": 0}) at any time. When its launcher could not record
    the end (the machine rebooted, the supervisor was SIGKILLed), `why` should say what the host shows - not take the
    sandbox's word as the agent's own end."""
    facts = {"run": "r2", "started": 1_800_000_000, "boot": 1_799_990_000, "pid": 4321, "cgroup": "/user.slice/x"}
    rebooted = E.explain(None, facts=facts, tmux={"status": 0, "seconds": 5}, boot=1_800_000_500)
    assert rebooted["ended_by"] != "agent-exit" and "the machine booted at " in rebooted["evidence"], rebooted
    silent = E.explain(None, facts=facts, tmux={"status": 0, "seconds": 5}, boot=1_799_990_000,
                       look=lambda f: {"cgroup_oom": ("/user.slice/x", 2)})
    assert silent["ended_by"] != "agent-exit" and "ended without a word" in silent["evidence"], silent
    for said in (rebooted, silent):  # the sandbox's record is named, as its own word
        assert "the sandbox's own record says the agent exited with status 0 after 5 s" in said["evidence"], said
    # With the end its launcher recorded for this run, or for a run that recorded no facts (before 0.2.38), as before.
    assert E.explain(None, tmux={"status": 0, "seconds": 5})["ended_by"] == "agent-exit"
    assert E.explain({"run": "r2", "status": 0}, facts=facts, tmux={"status": 0, "seconds": 5})["ended_by"] == \
        "agent-exit"


@pytest.mark.parametrize("status, said", [
    (126, "a program that could not be run"), (127, "a program that was not found"),
    (125, "Podman's own failure"), (3, "nothing recorded why")])
def test_an_exit_status_alone_says_what_the_shells_and_podmans_codes_mean(status, said):
    """User report 2026-12-01: `sandbox-ai why` of a session that ended with exit status 126 said only "nothing
    recorded why" - the end's own words for 125/126/127 (cause_at_end) were not used when only the status was kept."""
    found = E.explain({"status": status})
    assert found["ended_by"] == "unknown" and said in found["evidence"] and f"exit status {status}" in found["evidence"]


# --- user report 2026-12-03: "verbindung und sandbox gerade gestorben": the agent got SIGTERM, from whom not known ---

def test_a_signal_the_supervisor_did_not_get_is_said_to_come_from_the_sandbox_or_aimed_at_it():
    """The supervisor got no signal (no last words, no SystemExit by one): neither sandbox-ai's stop nor the host's
    shutdown or logout sent it - a process in the sandbox (the agent's own kill/pkill) or a program aimed at it."""
    found = E.at_end(143)
    assert found["ended_by"] == "signal"
    assert "its supervisor got no signal" in found["evidence"] and "kill" in found["evidence"]
    assert "podman stop" in found["evidence"]
    # 0.2.64 (ed0a686a3): a shutdown can end the supervisor and the sandbox at once - said as "most likely", not as a fact
    assert "most likely neither" in found["evidence"] and "can end both at once" in found["evidence"]
    # the supervisor's own signal is said as before
    assert E.at_end(None, SystemExit(128 + signal.SIGTERM))["evidence"] == "the supervisor got SIGTERM"
    assert E.help_for({"ended_by": "signal", "evidence": found["evidence"]}, "q1") != E.HELP["signal"].format(name="q1")
    assert "last commands" in E.help_for({"ended_by": "signal", "evidence": found["evidence"]}, "q1")
    assert E.help_for({"ended_by": "signal", "evidence": "the supervisor got SIGTERM"}, "q1") == \
        E.HELP["signal"].format(name="q1")


def claude_line(when, command, tool="Bash"):
    return json.dumps({"type": "assistant", "timestamp": when, "message": {"content": [
        {"type": "text", "text": "x"}, {"type": "tool_use", "name": tool, "input": {"command": command}}]}})


def test_the_agents_last_commands_from_its_transcripts(tmp_path):
    """Claude Code's transcripts (~/.claude/projects/*/*.jsonl) and Codex's rollouts (~/.codex/sessions/Y/M/D/
    rollout-*.jsonl): the newest shell commands, in time order, each on one line; those before SINCE left out."""
    claude = tmp_path / ".claude" / "projects" / "-work"
    claude.mkdir(parents=True)
    (claude / "a.jsonl").write_text("\n".join([
        claude_line("2026-12-03T08:00:00.000Z", "npm install puppeteer"),
        "not json", json.dumps({"type": "user"}),
        claude_line("2026-12-03T09:25:59.000Z", "pkill -f node\n# clean up the browsers"),
    ]) + "\n")
    codex = tmp_path / ".codex" / "sessions" / "2026" / "12" / "03"
    codex.mkdir(parents=True)
    (codex / "rollout-x.jsonl").write_text("\n".join([
        json.dumps({"timestamp": "2026-12-03T09:00:00.000Z", "type": "response_item", "payload": {
            "type": "function_call", "name": "shell",
            "arguments": json.dumps({"command": ["bash", "-lc", "ls -la /work"]})}}),
        json.dumps({"timestamp": "2026-12-03T09:10:00.000Z", "type": "response_item", "payload": {
            "type": "function_call", "name": "exec_command", "arguments": json.dumps({"cmd": "kill -TERM 12"})}}),
    ]) + "\n")
    found = E.agent_commands(tmp_path)
    assert [c["command"] for c in found] == ["npm install puppeteer", "ls -la /work", "kill -TERM 12",
                                            "pkill -f node # clean up the browsers"]
    assert found[-1]["at"] == "2026-12-03T09:25:59.000Z"
    since = E.seconds_of("2026-12-03T09:05:00Z")
    assert [c["command"] for c in E.agent_commands(tmp_path, since=since)] == [
        "kill -TERM 12", "pkill -f node # clean up the browsers"]
    assert len(E.agent_commands(tmp_path, limit=2)) == 2
    assert E.agent_commands(tmp_path / "absent") == []
    (claude / "b.jsonl").symlink_to(tmp_path / "elsewhere.jsonl")  # a link is never followed
    assert len(E.agent_commands(tmp_path)) == 4


def test_e2e_why_names_the_agents_last_commands_after_a_signal_from_the_sandbox(host):
    """Through the real entry point: a start whose agent was ended by SIGTERM its supervisor never got - `sandbox-ai
    why` says so (not sandbox-ai, not the host), lists the agent's last shell commands from its kept HOME (secrets
    masked) and says where to look; --json carries them."""
    name = started(host, 143)
    directories = [d for d in (host.home / ".local/state/sandbox-ai/sessions").iterdir()
                   if (d / "home").is_dir()]
    assert directories
    for directory in directories:  # (its HOME: one start here)
        claude = directory / "home" / ".claude" / "projects" / "-work"
        claude.mkdir(parents=True, exist_ok=True)
        (claude / "t.jsonl").write_text(claude_line(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                                    "export API_TOKEN=sk-live-abcdef0123456789; pkill -f node") + "\n")
    shown = host.run("why", name)
    assert shown.returncode == 0, shown.stderr
    assert "its supervisor got no signal" in shown.stdout
    assert "The agent's last commands" in shown.stdout and "pkill -f node" in shown.stdout
    assert "sk-live-abcdef0123456789" not in shown.stdout
    assert "a kill, pkill or killall of its own" in shown.stdout
    data = json.loads(host.run("why", name, "--json").stdout)
    assert any("pkill -f node" in entry["command"] for entry in data["last_commands"])


def test_e2e_why_masks_a_secret_at_the_cut_before_the_command_is_cut(host):
    """0.2.64 (59e074d02), through `sandbox-ai why`: a token that straddles the 300th character of a command must be
    masked whole before the line is cut - cut first, its first characters (too few for the masking to know a token)
    showed in part. The unit test of the width only proves what agent_commands can do; why.last_commands has to ask
    for it."""
    name = started(host, 143)
    token = "ghp_" + "abcdefghij0123456789" * 2
    command = "echo " + "x" * 280 + " " + token + "; pkill -f node"
    for directory in (d for d in (host.home / ".local/state/sandbox-ai/sessions").iterdir() if (d / "home").is_dir()):
        claude = directory / "home" / ".claude" / "projects" / "-work"
        claude.mkdir(parents=True, exist_ok=True)
        (claude / "t.jsonl").write_text(claude_line(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), command) + "\n")
    shown = host.run("why", name)
    assert shown.returncode == 0, shown.stderr
    assert "The agent's last commands" in shown.stdout and "echo xxxx" in shown.stdout
    assert "ghp_" not in shown.stdout, "the token's first characters are not shown"
    assert "ghp_" not in host.run("why", name, "--json").stdout


# --- review 2026-12-03: the agent's HOME is the agent's own data ---

def test_a_command_is_masked_before_it_is_cut_and_a_planted_stamp_is_no_text(tmp_path):
    """A secret that straddles the 300th character must not survive as its masked-too-late prefix (the cut comes
    after the masking: WIDTH); a stamp that is no ISO time (escape sequences, megabytes) is said as "", never
    printed."""
    claude = tmp_path / ".claude" / "projects" / "-work"
    claude.mkdir(parents=True)
    long = "echo " + "x" * 280 + " API_KEY=sk-live-abcdef0123456789abcdef"
    (claude / "a.jsonl").write_text("\n".join([claude_line("\x1b]0;pwned\x07" + "9" * 5000, long)]) + "\n")
    found = E.agent_commands(tmp_path)
    assert found[0]["at"] == "" and found[0]["command"].endswith("API_KEY=sk-liv")  # (cut: the old way)
    wide = E.agent_commands(tmp_path, width=4000)
    assert wide[0]["at"] == "" and wide[0]["command"].endswith("sk-live-abcdef0123456789abcdef")


def test_a_transcript_that_is_a_fifo_or_a_folder_link_is_skipped(tmp_path):
    """A FIFO in a transcript's place does not block the launcher's end; a folder that links elsewhere shows no
    file of the host outside the HOME."""
    import os
    claude = tmp_path / "home" / ".claude" / "projects" / "-work"
    claude.mkdir(parents=True)
    os.mkfifo(claude / "fifo.jsonl")
    assert E.transcript_tail(claude / "fifo.jsonl") == []
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "o.jsonl").write_text(claude_line("2026-12-03T08:00:00Z", "cat /etc/shadow") + "\n")
    (tmp_path / "home" / ".claude" / "projects" / "-link").symlink_to(outside)
    assert E.agent_commands(tmp_path / "home") == []


def test_stamps_are_utc_in_a_zone_with_summer_time(monkeypatch):
    """seconds_of(UTC stamp) is the same in every zone, summer time or not (mktime less time.timezone was an hour
    off in summer: the commands of the last hour were dropped or kept wrongly)."""
    monkeypatch.setenv("TZ", "Europe/Berlin")
    time.tzset()
    try:
        assert E.seconds_of("2026-07-01T12:00:00Z") == 1782907200.0
        assert E.stamp_seconds("2026-07-01T14:00:00+02:00") == 1782907200.0
    finally:
        monkeypatch.undo()
        time.tzset()


def test_the_help_without_commands_does_not_point_at_commands_above():
    found = E.at_end(143)
    assert "above" in E.help_for(found, "q1") and "above" not in E.help_for(found, "q1", commands=False)


def test_the_providers_host_says_what_it_is_where_the_list_knows_it():
    """sandbox/host_kinds.json: a label beside the host, for the human; a host it does not know stays as it is."""
    entries = [http("api.anthropic.com", 429), http("api.example.com", 429)]
    assert E.provider_side(entries[:1], ["api.anthropic.com"]) == \
        "its last answer from api.anthropic.com [model provider (Anthropic)] was 429 (a rate or usage limit)"
    assert E.provider_side(entries[1:], ["api.example.com"]) == \
        "its last answer from api.example.com was 429 (a rate or usage limit)"


def sandbox_ai(tmp_path, *args):
    """sandbox-ai ARGS through main.py, with folders of its own below TMP_PATH."""
    import os
    import subprocess
    import sys
    env = {key: value for key, value in os.environ.items() if not key.startswith(("SANDBOX_AI_", "XDG_"))}
    for name, folder in (("HOME", "h"), ("XDG_CONFIG_HOME", "c"), ("XDG_STATE_HOME", "s"), ("XDG_DATA_HOME", "d"),
                         ("XDG_CACHE_HOME", "k"), ("XDG_RUNTIME_DIR", "r")):
        (tmp_path / folder).mkdir(mode=0o700, exist_ok=True)
        env[name] = str(tmp_path / folder)
    return subprocess.run([sys.executable, str(ROOT / "sandbox/main.py"), *args], capture_output=True, text=True,
                          env=env, cwd=tmp_path, stdin=subprocess.DEVNULL, timeout=120)


def test_class_review_r2c5_why_of_a_name_that_is_not_there_says_it_in_one_line(tmp_path):
    """Class review R2C-5: `sandbox-ai why NAME` for a name that is not there (deleted, renamed, a typo) ended in a
    Python traceback (starts.find's ValueError, not caught); the app's Why window and the web showed it."""
    done = sandbox_ai(tmp_path, "why", "nosuch")
    assert done.returncode == 1 and "Traceback" not in done.stderr, done.stderr[-1500:]
    assert done.stderr.strip() == "sandbox-ai why: nothing named nosuch runs or is kept (see: sandbox-ai list)"
    done = sandbox_ai(tmp_path, "why", "nosuch", "--json")
    assert done.returncode == 1 and "Traceback" not in done.stderr
    # (a failing --json command answers {"ok": false, ...} on stdout - review 0.2.92 cli r1)
    assert json.loads(done.stdout) == {"ok": False, "status": 1,
                                       "error": "nothing named nosuch runs or is kept (see: sandbox-ai list)"}


def test_class_review_r2c5_the_web_s_why_of_a_name_that_is_not_there_says_it_in_one_line(tmp_path, monkeypatch):
    """The same through the web interface (GET /api/hosts/local/starts/NAME/why, this machine's real sandbox-ai):
    its refusal is the command's one line, never a traceback."""
    import sys
    sys.path.insert(0, str(ROOT / "tests"))
    spec = importlib.util.spec_from_file_location("test_web_for_why_r2c5", ROOT / "tests" / "test_web.py")
    T = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(T)
    for name, folder in (("HOME", "h"), ("XDG_CONFIG_HOME", "c"), ("XDG_STATE_HOME", "s"), ("XDG_DATA_HOME", "d"),
                         ("XDG_CACHE_HOME", "k"), ("XDG_RUNTIME_DIR", "r")):
        (tmp_path / folder).mkdir(mode=0o700, exist_ok=True)
        monkeypatch.setenv(name, str(tmp_path / folder))
    monkeypatch.setattr(T.w, "SCRYPT", T.FAST)
    secret = T.add_user()
    svc = T.w.Service({"localhost:8443"}, api=T.w.Api())  # (its runner: hosts.run, this machine's sandbox-ai)
    _, headers, body = T.login(svc, secret)
    ok = {**T.HEADERS, "Cookie": T.cookie_of(headers), "X-CSRF-Token": body["csrf"]}
    status, _, out = svc.handle("GET", "/api/hosts/local/starts/nosuch/why", ok, b"", "192.0.2.1")
    error = json.loads(out)["error"]
    assert status >= 400 and "Traceback" not in error and 'File "' not in error, error
    assert "nothing named nosuch runs or is kept" in error and "\n" not in error, error
