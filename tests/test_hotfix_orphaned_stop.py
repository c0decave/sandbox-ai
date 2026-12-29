"""Hotfix 0.2.90 (user report 2026-12-28, after 0.2.89: "ich dachte das orphaned problem sei in .89 behoben und man
koennte neu starten oder stoppen, das geht noch immer nicht!"): an orphaned session - its supervisor gone, its pod on
- ends with `sandbox-ai stop NAME` and starts again with `sandbox-ai resume NAME` (also --restart) whatever Podman's
pod removal does, never with a `podman ...` line to copy. Through the real ./sandbox-ai with a fake Podman whose pods
fail as Podman's do (live_fakes: FAKE_PODMAN_ORPHAN)."""
import json
from pathlib import Path
import subprocess
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import live_fakes as F  # noqa: E402
from test_cli_direct_fix_r4 import stopped_session  # noqa: E402

POD = "agent-claude-0badc0de"


@pytest.fixture
def host(tmp_path):
    made = F.Host(tmp_path / "h")
    made.add_image("localhost/claude-sandbox:latest")
    return made


def orphaned(host, tmp_path, containers=None, fail=None, noanswer=0):
    """The session web of HOST orphaned: its supervisor gone, its pod POD (an infra and an agent container) running.
    CONTAINERS: their rows instead; FAIL: Podman's failures by step."""
    directory = stopped_session(host)
    owner = str((directory / "tmux").resolve())
    scenario = tmp_path / "pods.json"
    scenario.write_text(json.dumps({
        "pods": {POD: {"labels": {"sandbox-ai.session": owner, "sandbox-ai.run": "claude-0badc0de"},
                       "containers": containers or [{"Id": "1nfra", "State": "running", "infra": True},
                                                    {"Id": "a9e47", "State": "running"}]}},
        "fail": fail or {}, "noanswer": noanswer}))
    env = {"FAKE_PODMAN_ORPHAN": str(scenario), "FAKE_PODMAN_STOP_AT": str(tmp_path / "pod-create.json")}
    return directory, scenario, env


def pods_left(scenario):
    return json.loads(scenario.read_text())["pods"]


def state_of(host, env):
    listed = host.run("list", "--json", "--all", env=env)
    return next((e["state"] for e in json.loads(listed.stdout) if e.get("name") == "web"), None), listed.stderr


def started_again(tmp_path):
    """The resume got as far as making the new run's pod (the fake stops a start there)."""
    made = tmp_path / "pod-create.json"
    return made.exists() and json.loads(made.read_text())[:2] == ["pod", "create"]


def no_podman_line(text):
    return "podman pod rm" not in text and "podman rm" not in text and "Traceback" not in text


def test_an_orphaned_session_is_listed_orphaned_and_stopped(host, tmp_path):
    _, scenario, env = orphaned(host, tmp_path)
    assert state_of(host, env)[0] == "orphaned"
    done = host.run("stop", "web", env=env)
    assert done.returncode == 0, done.stderr
    assert POD not in pods_left(scenario) and state_of(host, env)[0] == "stopped"


def test_a_pod_whose_removal_fails_keeps_neither_the_stop_nor_the_resume_from_working(host, tmp_path):
    """Podman stops its containers but refuses every `pod rm` (a lock it cannot free, a dependency it does not name):
    the stop ends it, and the resume - which removed the last run's pod first and refused with "remove it yourself
    with: podman pod rm --force ..." - starts it again: the new run has a pod of its own."""
    _, scenario, env = orphaned(host, tmp_path, fail={"pod rm": "125:Error: freeing lock for pod 27985c72: no such "
                                                                "file or directory"})
    done = host.run("stop", "web", env=env)
    assert done.returncode == 0 and no_podman_line(done.stderr), done.stderr
    assert state_of(host, env)[0] == "stopped"
    resumed = host.run("resume", "web", env=env)
    assert started_again(tmp_path), resumed.stderr
    assert no_podman_line(resumed.stderr) and "remove it yourself" not in resumed.stderr, resumed.stderr


@pytest.mark.parametrize("words", [("resume", "web"), ("resume", "web", "--restart")])
def test_resume_of_an_orphaned_session_whose_pod_cannot_be_removed_starts_it_again(host, tmp_path, words):
    _, scenario, env = orphaned(host, tmp_path, fail={"pod rm": "125:Error: freeing lock for pod 27985c72: no such "
                                                                "file or directory"})
    resumed = host.run(*words, env=env)
    assert started_again(tmp_path), resumed.stderr
    assert no_podman_line(resumed.stderr), resumed.stderr


def test_a_container_stuck_stopping_is_removed_by_itself(host, tmp_path):
    """Its agent container stays "stopping" through pod stop, pod kill and pod rm (its conmon gone, a process that
    does not end): it is removed by itself (podman rm --force --time 0), then the pod - the stop ends it."""
    _, scenario, env = orphaned(host, tmp_path, containers=[
        {"Id": "1nfra", "State": "running", "infra": True},
        {"Id": "a9e47", "State": "running", "resists": ["pod stop", "pod kill", "pod rm", "rm"]}])
    done = host.run("stop", "web", env=env)
    assert done.returncode == 0 and no_podman_line(done.stderr), done.stderr
    assert POD not in pods_left(scenario) and state_of(host, env)[0] == "stopped"


def test_a_process_podman_names_that_is_not_the_containers_is_never_killed(host, tmp_path):
    """Nothing Podman does ends the container (its conmon gone) and Podman names a PID: a process of this user with
    Podman's container= in its environment - another rootless container's, a PID taken again since - is not killed
    when it is not in that container's cgroup or did not start with it (0.2.90 review H1): the stop says in words that
    the pod could not be stopped, the process runs on."""
    process = subprocess.Popen(["sleep", "300"], env={"container": "podman", "PATH": "/usr/bin:/bin"})
    try:
        _, scenario, env = orphaned(host, tmp_path, containers=[
            {"Id": "1nfra", "State": "running", "infra": True},
            {"Id": "a9e47" * 12 + "a9e4", "State": "running", "Pid": process.pid, "StartedAt": int(time.time()),
             "resists": ["pod stop", "pod kill", "pod rm", "rm", "rm --time 0", "kill"]}])
        done = host.run("stop", "web", env=env)
        assert done.returncode != 0 and "could not be stopped" in done.stderr and no_podman_line(done.stderr), \
            done.stderr
        assert process.poll() is None
    finally:
        process.kill()
        process.wait()


def test_podman_that_does_not_answer_at_first_is_asked_again(host, tmp_path):
    """Podman's store locked for a moment (another podman command holds it): the stop did not say "is not running"
    while its pod runs on - it asks again, then ends it."""
    _, scenario, env = orphaned(host, tmp_path, noanswer=2)
    done = host.run("stop", "web", env=env)
    assert done.returncode == 0, done.stderr
    assert "is not running" not in done.stderr and POD not in pods_left(scenario), done.stderr


def test_deleting_an_orphaned_session_stops_it_first_when_asked(host, tmp_path):
    """`session delete NAME` of an orphaned session: its pod is ended first (asked on a terminal; --yes, the deletion
    confirmed: done), then it goes - whatever Podman's `pod rm` says; before: "Stop session web before deleting it"."""
    directory, scenario, env = orphaned(host, tmp_path, fail={"pod rm": "125:Error: freeing lock for pod 27985c72"})
    refused = host.run("session", "delete", "web", env=env)
    assert refused.returncode != 0 and directory.exists() and state_of(host, env)[0] == "orphaned", refused.stderr
    done = host.run("session", "delete", "web", "--yes", env=env)
    assert done.returncode == 0 and no_podman_line(done.stderr), done.stderr
    assert not directory.exists() and not any(c["State"] in ("running", "stopping")
                                              for c in pods_left(scenario).get(POD, {}).get("containers", []))


def liveness_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("sandbox_starts_hotfix_orphan", F.ROOT / "sandbox/starts.py")
    starts = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(starts)
    return starts.module("liveness")


IDENT = "c0ffee" * 10 + "c0de"


def proc_of(root, pid, cgroup, started, environ=b"container=podman\0PATH=/bin\0"):
    """A /proc (ROOT) in which the process PID sits in CGROUP and started at STARTED (Unix seconds)."""
    import os
    ticks = os.sysconf("SC_CLK_TCK")
    (root / str(pid)).mkdir(parents=True)
    (root / "stat").write_text("cpu  1 2 3\nbtime 1000\n")
    fields = ["S"] + ["0"] * 18 + [str(int((started - 1000) * ticks))] + ["0"] * 10
    (root / str(pid) / "stat").write_text(f"{pid} (sleep) " + " ".join(fields) + "\n")
    (root / str(pid) / "environ").write_bytes(environ)
    if cgroup is not None:
        (root / str(pid) / "cgroup").write_text(f"0::{cgroup}\n")
    return root


@pytest.mark.parametrize("case", ["its own", "another container's", "its conmon's", "no cgroup", "started later",
                                  "no container=", "remote Podman", "no start time"])
def test_only_that_containers_own_process_is_killed_by_its_pid(tmp_path, case):
    """kill_process(PID, ID, STARTED) ends a process only when everything says it is that container's: its cgroup
    names the container (libpod-ID, never libpod-conmon-ID), it started with it, Podman's container= is in its
    environment, this host's Podman (no CONTAINER_HOST / CONTAINER_CONNECTION) - a PID Podman's state names that is
    another process by now, or another rootless container's, is left alone (0.2.90 review H1)."""
    live = liveness_module()
    process = subprocess.Popen(["sleep", "300"], env={"PATH": "/usr/bin:/bin"})
    try:
        started = 1700000000
        scope = f"/user.slice/user-1000.slice/user@1000.service/user.slice/libpod-{IDENT}.scope/container"
        cgroup = {"another container's": scope.replace(IDENT, "ab" * 32),
                  "its conmon's": f"/user.slice/libpod-conmon-{IDENT}.scope", "no cgroup": None}.get(case, scope)
        proc = proc_of(tmp_path / "proc", process.pid, cgroup, started + (60 if case == "started later" else 1),
                       environ=b"PATH=/bin\0" if case == "no container=" else b"container=podman\0PATH=/bin\0")
        environ = {"CONTAINER_HOST": "unix:///run/podman.sock"} if case == "remote Podman" else {}
        killed = live.kill_process(process.pid, IDENT, None if case == "no start time" else started, proc=proc,
                                   environ=environ)
        if case == "its own":
            assert killed is True and process.wait(5) == -9
        else:
            assert killed is False and process.poll() is None
        assert live.kill_process(2 ** 22 + 7, IDENT, started, proc=proc, environ={}) is False
    finally:
        process.kill()
        process.wait()


def hanging(host, tmp_path, monkeypatch, hang):
    """liveness, with the fake Podman of HOST on PATH whose steps HANG ({step: seconds}) for the orphaned pod POD."""
    _, scenario, env = orphaned(host, tmp_path)
    data = json.loads(scenario.read_text())
    data["hang"] = hang
    scenario.write_text(json.dumps(data))
    for key, value in {**host.env, **env}.items():
        monkeypatch.setenv(key, value)
    return liveness_module(), scenario


def steps_after(host, first):
    calls = [" ".join(c[:2]) if c[0] == "pod" else c[0] for c in host.calls()]
    return calls[calls.index(first) + 1:] if first in calls else None


def test_a_stop_podman_does_not_answer_ends_within_its_deadline(host, tmp_path, monkeypatch):
    """Podman busy: `pod stop` does not answer. The stop used to go on to pod rm, pod kill, rm of each container -
    each with a timeout of its own, 410 s for one pod -, now it ends within its one deadline, nothing harder follows a
    step Podman did not answer, and it says in words that Podman did not answer (never "it still runs") (0.2.90 review
    H3). The real deadline is below the app's and the web page's timeouts for a stop."""
    live, scenario = hanging(host, tmp_path, monkeypatch, {"pod stop": 60, "pod rm": 60, "pod kill": 60, "rm": 60})
    begun = time.monotonic()
    stopped, said = live.stop_pod(POD, None, 1, deadline=6)
    assert time.monotonic() - begun < 10
    assert stopped is False and live.no_answer(said), said
    assert steps_after(host, "pod stop") == [], host.calls()
    words = live.stop_refused("web", POD, said)
    assert "did not answer in time" in words and "it still runs" not in words and "podman pod" not in words
    assert live.STOP_DEADLINE + 10 < 150 and live.deadline_of(None, 30).seconds == live.STOP_DEADLINE


def test_a_step_that_timed_out_is_asked_again_not_a_harder_one(monkeypatch):
    """A podman step that timed out is asked again after a pause while the deadline leaves time (a store busy a
    moment), never taken for a refusal (0.2.90 review H3)."""
    live = liveness_module()
    asked = []

    def runner(command, **kwargs):
        asked.append((command, kwargs["timeout"]))
        if len(asked) == 1:
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])
        return subprocess.CompletedProcess(command, 0, "", "")
    monkeypatch.setattr(live, "RUNNER", runner)
    monkeypatch.setattr(live.time, "sleep", lambda seconds: None)
    said = []
    assert live.podman_step(None, ("pod", "rm", "--force", POD), 60, said, "test", live.Deadline(30)) is None
    assert [c for c, _ in asked] == [["podman", "pod", "rm", "--force", POD]] * 2 and all(t <= 30 for _, t in asked)


def test_a_resume_whose_left_pod_podman_does_not_answer_ends_within_its_deadline(host, tmp_path, monkeypatch):
    """The resume removes the pod an earlier run left (remove_stale_pod): with Podman not answering it ran remove_pod,
    then stop_pod - which runs remove_pod again - each step with its own timeout (~13 min). Now one deadline, no second
    stop, and it says that Podman did not answer, with the removal offered (0.2.90 review H2, H3, L3)."""
    live, scenario = hanging(host, tmp_path, monkeypatch, {"pod rm": 60})
    monkeypatch.setattr(live, "STOP_DEADLINE", 6)
    import importlib.util
    from types import SimpleNamespace
    spec = importlib.util.spec_from_file_location("agent_sandbox_hotfix_review", F.ROOT / "sandbox/agent_sandbox.py")
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    monkeypatch.setattr(launcher, "load_starts_module", lambda: SimpleNamespace(module=lambda name: live))
    owner = json.loads(scenario.read_text())["pods"][POD]["labels"]["sandbox-ai.session"]
    begun = time.monotonic()
    with pytest.raises(ValueError) as refused:
        launcher.remove_stale_pod(SimpleNamespace(podman_url=None, podman_connection=None), POD, owner)
    assert time.monotonic() - begun < 10
    text = str(refused.value)
    assert "did not answer" in text and "it still runs" not in text and "podman pod" not in text, text
    assert "pod stop" not in [" ".join(c[:2]) for c in host.calls()]
    assert refused.value.fixes and refused.value.fixes[0]["commands"][0][-1] == POD


def test_resume_of_an_orphaned_session_that_keeps_no_home_ends_nothing(host, tmp_path):
    """An orphaned --no-keep session: the resume ended its pod first and then pruned it ("its HOME was discarded")
    - one click ended and removed it. Now it is refused before anything ends, in words, with the stop named; its pod
    runs on and its directory stays (0.2.90 review M1)."""
    directory, scenario, env = orphaned(host, tmp_path)
    data = json.loads((directory / "session.json").read_text())
    data["keep"] = False
    (directory / "session.json").write_text(json.dumps(data))
    resumed = host.run("resume", "web", env=env)
    assert resumed.returncode != 0 and "keeps no HOME" in resumed.stderr and "sandbox-ai stop web" in resumed.stderr, \
        resumed.stderr
    assert directory.exists() and not started_again(tmp_path)
    assert any(c["State"] == "running" for c in pods_left(scenario)[POD]["containers"])
    assert "pod stop" not in [" ".join(c[:2]) for c in host.calls()]


def test_only_the_runs_own_containers_outside_its_pod_are_removed(host, tmp_path):
    """Podman refuses the pod's removal: each container of it is removed alone - no longer with `--depend`, which took
    every container that shares its network along (another start's MCP server or VPN, --network=container:...),
    whoever's it was; of those outside the pod only the ones with this run's label go (0.2.90 review L1)."""
    _, scenario, env = orphaned(host, tmp_path, fail={"pod rm": "125:Error: freeing lock for pod 27985c72"})
    data = json.loads(scenario.read_text())
    data["pods"]["agent-mcp-other"] = {"labels": {}, "containers": [
        {"Id": "5e771ce", "State": "running", "Labels": {"sandbox-ai.run": "claude-0badc0de"}},
        {"Id": "07he7", "State": "running", "Labels": {"sandbox-ai.run": "mcp-other"}}]}
    scenario.write_text(json.dumps(data))
    done = host.run("stop", "web", env=env)
    assert done.returncode == 0, done.stderr
    left = [c["Id"] for c in pods_left(scenario)["agent-mcp-other"]["containers"]]
    assert left == ["07he7"], left
    assert not [c for c in host.calls() if c[:1] == ["rm"] and "--depend" in c], host.calls()


def test_a_stop_while_podman_hangs_does_not_ask_it_again_and_again(host, tmp_path):
    """Podman that does not answer at all (`pod ps` hangs): the stop asked it four more times, each with the whole
    timeout - ~84 s before it said anything. A look that got no answer is not repeated (0.2.90 review L5); one that
    was refused at once (a locked store: test_podman_that_does_not_answer_at_first_is_asked_again) still is."""
    _, scenario, env = orphaned(host, tmp_path)
    data = json.loads(scenario.read_text())
    data["hang"] = {"pod ps": 60}
    scenario.write_text(json.dumps(data))
    begun = time.monotonic()
    host.run("stop", "web", env=env, timeout=200)
    took = time.monotonic() - begun
    looks = [c for c in host.calls() if c[:2] == ["pod", "ps"]]
    assert len(looks) <= 2 and took < 60, (len(looks), took)
