"""Review 0.2.92, area launcher, round 3: the findings fixed (docs/reviews/092/launcher-r3.md)."""
import json
import os
from pathlib import Path
import signal
import sys
import time
import types

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402
from test_agent_sandbox_contracts import rt, s  # noqa: E402
from test_fixes_e2e import CLAUDE, login  # noqa: E402


# H1 (medium, live on the Mac): `--memory 64m` (any limit the agent outgrew) on macOS - the container in podman
# machine's VM, whose cgroup the launcher on the Mac cannot read (no resource watch there, nor with --podman-url) -
# ended with exit status 137 and not a word; `sandbox-ai why` then said "a process in the sandbox did (the agent's own
# kill, pkill or killall) ... (no OOM kill was counted)". The supervisor (PID 1 in the container, never the OOM
# killer's pick: oom_first) reads its cgroup's memory.events after the agent ended and leaves the count in the run's
# control directory; the launcher says it and why's cause is "oom".

def events(folder, kills):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "memory.events").write_text(f"low 0\nhigh 0\nmax 4\noom 1\noom_kill {kills}\noom_group_kill 0\n")
    return folder


def test_the_supervisor_leaves_the_oom_kills_of_its_cgroup_for_the_launcher(tmp_path):
    control = tmp_path / "control"
    control.mkdir()
    assert rt.record_oom_kills(events(tmp_path / "cg", 2), control) == 2
    assert (control / rt.OOM_FILE).read_text() == "2\n"
    assert s.sandbox_oom_kills(control) == 2


def test_no_oom_kill_leaves_no_file_and_reads_as_none(tmp_path):
    control = tmp_path / "control"
    control.mkdir()
    assert rt.record_oom_kills(events(tmp_path / "cg", 0), control) == 0
    assert rt.record_oom_kills(tmp_path / "no-cgroup", control) == 0
    assert not (control / rt.OOM_FILE).exists() and s.sandbox_oom_kills(control) == 0


def test_the_end_of_a_run_the_launcher_could_not_watch_says_the_oom_kill(tmp_path):
    control = tmp_path / "control"
    control.mkdir()
    (control / rt.OOM_FILE).write_text("1\n")
    a = types.SimpleNamespace(control_dir=str(control), memory="64m", cpus="2", pids="4096", swap=None,
                              podman_url=None, backend="podman")
    count, line = s.oom_at_end(a, None)  # (macOS: no resource watch)
    assert count == 1 and "ran out of memory" in line and "--memory 64m" in line and "1 process" in line
    cause = s.load_endcause_module().at_end(137, None, count)
    assert cause["ended_by"] == "oom", cause


def test_what_the_resource_watch_said_already_is_not_said_twice(tmp_path):
    control = tmp_path / "control"
    control.mkdir()
    (control / rt.OOM_FILE).write_text("1\n")
    a = types.SimpleNamespace(control_dir=str(control), memory="2g", podman_url=None, backend="podman")
    assert s.oom_at_end(a, types.SimpleNamespace(oom_counted=1)) == (1, None)


# H2 (medium, live on the Mac) and H3 (low): Ctrl+C while the start looked up its allowed hosts in Podman's network
# printed Python's traceback (KeyboardInterrupt; so at every step before the agent ran: the MCP servers' start, the
# pod's creation) and left the lookup's container behind on the Mac ("Created", no name of sandbox-ai's, no label:
# never removed by sandbox-ai gc) - one more at every interrupted start. The lookup's container has a name now and is
# removed when the lookup did not end on its own; the launcher says it was interrupted in one line, and ends as by
# SIGINT.

@pytest.fixture
def host(tmp_path):
    return F.Host(tmp_path / "h")


def test_ctrl_c_in_the_host_lookup_removes_its_container_and_shows_no_traceback(host):
    login(host)
    host.add_image(CLAUDE)
    process = host.popen("claude", "--no-config", "--no-tmux", "--ask", "off", "--allow-host", "example.org",
                         env={"FAKE_PODMAN_LOOKUP_HOLD": "60"})
    deadline = time.monotonic() + 120
    lookup = None
    while time.monotonic() < deadline and lookup is None and process.poll() is None:
        lookup = next((call for call in host.calls() if call[:1] == ["run"] and "-c" in call and "--pod" not in call),
                      None)
        time.sleep(0.1)
    assert lookup is not None, process.communicate(timeout=60)
    time.sleep(0.5)
    process.send_signal(signal.SIGINT)
    out, err = process.communicate(timeout=120)
    assert "Traceback" not in err and "KeyboardInterrupt" not in err, err[-3000:]
    assert "interrupted" in err, err[-3000:]
    assert process.returncode in (-signal.SIGINT, 128 + signal.SIGINT), (process.returncode, err[-2000:])
    name = lookup[lookup.index("--name") + 1]
    assert name.startswith("sandbox-ai-lookup-"), lookup
    removed = [call for call in host.calls() if call[:2] == ["rm", "--force"] and name in call]
    assert removed, host.calls()[-5:]


def test_a_lookup_that_ended_on_its_own_removes_nothing(monkeypatch):
    ran = []

    def run(command, **kwargs):
        ran.append(command)
        return types.SimpleNamespace(returncode=0, stdout=json.dumps({"example.org": ["192.0.2.1"]}), stderr="")
    monkeypatch.setattr(s.subprocess, "run", run)
    a = types.SimpleNamespace(podman_url=None, network=None, image=CLAUDE)
    assert s.resolve_pod_hosts(a, ["example.org"]) == {"example.org": ["192.0.2.1"]}
    assert len(ran) == 1 and "--name" in ran[0] and "--rm" in ran[0]


def test_why_of_a_start_interrupted_before_its_agent_ran_says_the_signal():
    cause = s.load_endcause_module().at_end(None, KeyboardInterrupt(), 0, received=s.interrupted_by(KeyboardInterrupt()))
    assert cause["ended_by"] == "signal" and "SIGINT" in cause["evidence"], cause
    assert s.interrupted_by(None) is None and s.interrupted_by(ValueError("x")) is None


# H4 (low, live on the Mac): the engine's CPUs (the default --cpus: half of them; the highest --cpus taken) were this
# machine's whenever `podman machine inspect` named no machine (one not called podman-machine-default, CONTAINER_HOST)
# and always with --podman-url (another host's Podman): the Mac's 18 for a 4-CPU podman machine - the default
# "--cpus 9" there limited nothing, and the CPU count given to the agent's tools (cpus.sh) was 9. Asked of the engine
# itself then (podman info).

def test_the_cpus_of_a_remote_engine_are_its_own(monkeypatch):
    asked = []

    def run(command, **kwargs):
        asked.append(command)
        return types.SimpleNamespace(returncode=0, stdout="4\n", stderr="")
    monkeypatch.setattr(s.subprocess, "run", run)
    monkeypatch.setattr(s, "_engine_cpus", {})
    monkeypatch.setattr(s.os, "cpu_count", lambda: 18)
    a = types.SimpleNamespace(podman_url="ssh://u@host/run/podman/podman.sock", backend="podman")
    assert s.engine_cpus(a) == 4 and s.engine_cpus(a) == 4
    assert len(asked) == 1 and asked[0][:4] == ["podman", "--remote", "--url", a.podman_url], asked


def test_an_engine_that_cannot_say_its_cpus_leaves_this_machines(monkeypatch):
    monkeypatch.setattr(s.subprocess, "run", lambda command, **kwargs: types.SimpleNamespace(returncode=125,
                                                                                           stdout="", stderr="x"))
    monkeypatch.setattr(s, "_engine_cpus", {})
    monkeypatch.setattr(s.os, "cpu_count", lambda: 18)
    assert s.engine_cpus(types.SimpleNamespace(podman_url="tcp://192.0.2.9:8080", backend="podman")) == 18
    if sys.platform != "darwin":  # (a local engine on Linux: this machine's, never asked)
        monkeypatch.setattr(s.subprocess, "run", lambda *args, **kwargs: pytest.fail("asked"))
        assert s.engine_cpus(types.SimpleNamespace(podman_url=None, backend="podman")) == 18


# H5 (low, live on the Mac): `--memory 32m` or `64m` passed (r1's floor: Podman's 6m) and ended with exit status 137
# before the agent ran - the sandbox's own supervisor (firewall, connection proxy) was the OOM killer's pick, so nothing
# could count or say it; 96m killed one of its helpers. Refused below 128m, with why.

@pytest.mark.parametrize("value", ["32m", "64m", "96m"])
def test_a_memory_limit_the_sandbox_itself_cannot_start_in_is_refused(value):
    with pytest.raises(ValueError, match=r"--memory is at least 128m \(the sandbox's own supervisor"):
        s.resource_limits(s.parse_args(["claude", "--memory", value]))
    assert s.resource_limits(s.parse_args(["claude", "--memory", "128m"]))["memory"] == "128m"
