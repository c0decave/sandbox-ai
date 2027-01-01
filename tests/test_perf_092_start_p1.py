"""Performance and RAM round p1 of 0.2.92, the start of an agent (`sandbox-ai claude ...` until its sandbox runs).
Structural, no clock: a real start (live_fakes.py's host: Podman, tmux, npm faked) traced through an audit hook - its
spawns (in which thread, in which order), its loads by path - and the parts that changed, each counted.

Time: the start asked Podman whether its image is there (`podman image exists`) at the start of validate and
whether it is outdated (`podman image inspect` and its hashes) only once validate needed the answer, then waited
for both, one after the other: 65-80 ms of every launcher's start (a session's start has two: its terminal's and its
supervisor's). Both are asked once the options are settled now (launch_once), each in a thread of its own, and
answered while the start goes on; a new session's question for ARTEX's volumes (sessions.new_key, after its checks)
is asked then too. The host's privacy values (git config) are asked once per start, not twice.

RAM: the copies a start loaded of a module the run has (sessions.py and its liveness.py for starts.py, images.py
and its doctor.py for image_refresh.py, statedirs.py for the daily compaction, team.py for mcp.py, lint.py for the
workspace review) are the run's; devices.py is loaded only for a start with devices: 90 -> 81 modules loaded by
path before the sandbox runs."""
import collections
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import types

import pytest

from live_fakes import Host, ROOT

SANDBOX = ROOT / "sandbox"

TRACER = r"""
import importlib.util, json, os, runpy, sys, threading
loads, events = [], []
real = importlib.util.spec_from_file_location
def spy(name, location=None, *args, **kwargs):
    loads.append([str(name), os.path.basename(str(location))])
    events.append(["load", os.path.basename(str(location))])
    return real(name, location, *args, **kwargs)
importlib.util.spec_from_file_location = spy
def hook(event, args):
    if event == "subprocess.Popen":
        events.append(["spawn", [str(word) for word in (args[1] or [])][:6],
                       threading.current_thread() is threading.main_thread()])
sys.addaudithook(hook)
def report():
    with open(os.environ["TRACE_OUT"], "w") as stream:
        json.dump({"loads": loads, "events": events}, stream)
import atexit
atexit.register(report)
target = os.path.join(sys.argv[1], "launcher", "agent_sandbox.py")
sys.argv = [target] + sys.argv[2:]
runpy.run_path(target, run_name="__main__")
"""


@pytest.fixture(scope="module")
def started(tmp_path_factory):
    """The trace of `sandbox-ai claude --no-tmux` (the launcher's own process), its sandbox run by the fake Podman."""
    host = Host(tmp_path_factory.mktemp("perf-092-start"))
    host.add_image("localhost/claude-sandbox:latest")
    tracer, out = host.directory / "tracer.py", host.directory / "trace.json"
    tracer.write_text(TRACER)
    python = str(host.bin / "python3") if host.shimmed else sys.executable
    result = subprocess.run([python, "-I", str(tracer), str(SANDBOX), "claude", "--no-tmux"], cwd=host.workspace,
                            env={**host.env, "FAKE_PODMAN_RUN": "0:0", "TRACE_OUT": str(out)},
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, result.stderr
    trace = json.loads(out.read_text())
    events = trace["events"]
    run = next(index for index, event in enumerate(events) if event[0] == "spawn"
               and event[1][:3] == ["podman", "run", "--rm"] and "--pod" in event[1])
    yield {"before": events[:run], "all": events, "loads": trace["loads"]}
    host.leftovers()


def spawns(events, *words):
    return [event for event in events if event[0] == "spawn" and
            any(event[1][index:index + len(words)] == list(words) for index in range(len(event[1])))]


# --- time --------------------------------------------------------------------------------------------------------

def test_the_image_questions_are_asked_before_the_starts_folders_are_planned(started):
    """`image exists` and `image inspect` begin before the kept start's key is chosen (its `volume ls`): asked once
    the options are settled, answered while the start goes on - before, the inspect began only when validate needed
    its answer, and the start waited for it."""
    before = started["before"]
    first = {name: before.index(spawns(before, *words)[0])
             for name, words in (("exists", ("image", "exists")), ("inspect", ("image", "inspect")),
                                 ("volumes", ("volume", "ls")))}
    assert first["exists"] < first["volumes"] and first["inspect"] < first["volumes"], before
    asked = spawns(before, "image", "exists")[:1] + spawns(before, "image", "inspect")
    assert asked and not any(event[2] for event in asked), "asked in the start's own thread"


def test_the_image_is_asked_for_as_often_as_before(started):
    """Asked ahead, never twice: one `image exists` for the checks (the start's last one, before its pod, stays), one
    `image inspect` for whether it is outdated."""
    before = started["before"]
    assert len(spawns(before, "image", "exists")) == 2, spawns(before, "image", "exists")
    assert len(spawns(before, "image", "inspect")) == 1


def test_the_hosts_privacy_values_are_asked_once(started):
    """git config --global --get user.email: twice a start before (the proxy's files and the hooks' rules)."""
    assert len(spawns(started["before"], "git", "config")) == 1


# --- RAM ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("file", ["sessions.py", "images.py", "doctor.py", "statedirs.py", "team.py", "lint.py",
                                  "liveness.py"])
def test_one_copy_of_each_module_the_run_has(started, file):
    """Before the round each was loaded twice before the sandbox ran (a copy for starts.py, image_refresh.py, the
    daily compaction, mcp.py, the workspace review)."""
    loaded = [entry for entry in started["before"] if entry[0] == "load" and entry[1] == file]
    assert len(loaded) <= 1, loaded


def test_devices_py_only_for_a_start_with_devices(started):
    assert not [entry for entry in started["before"] if entry[0] == "load" and entry[1] == "devices.py"]


def test_the_start_loads_fewer_modules_by_path(started):
    loaded = [entry for entry in started["before"] if entry[0] == "load"]
    assert len(loaded) <= 84, collections.Counter(entry[1] for entry in loaded)  # (90 before the round, 81 after)


# --- the parts ---------------------------------------------------------------------------------------------------

def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_row_asked_ahead_is_not_asked_again(monkeypatch):
    """image_refresh.look_ahead's row is start_check's: one inspect a start, not two."""
    refresh = load("image_refresh_for_perf_092_start", "image_refresh.py")
    asked = []
    monkeypatch.setattr(refresh, "row_for", lambda image: asked.append(image) or {"present": True,
                                                                                 "status": "current"})
    monkeypatch.setattr(refresh, "setting", lambda: "daily")
    monkeypatch.setattr(refresh, "opted_out", lambda: False)
    monkeypatch.setattr(refresh.os, "geteuid", lambda: 1000)
    row = refresh.look_ahead("localhost/claude-sandbox:latest")
    assert refresh.start_check("localhost/claude-sandbox:latest", row=row)() is None
    assert asked == ["localhost/claude-sandbox:latest"]
    monkeypatch.setattr(refresh, "setting", lambda: "off")  # (nothing asked ahead: asked when the check looks)
    row = refresh.look_ahead("localhost/claude-sandbox:latest")
    monkeypatch.setattr(refresh, "setting", lambda: "daily")
    assert refresh.start_check("localhost/claude-sandbox:latest", row=row)() is None and len(asked) == 2


def test_a_question_for_artex_volumes_while_one_is_asked_waits_for_its_answer(monkeypatch):
    """sessions.artex_volume_keys asked ahead (launcher prefetch_new_key) and by new_key: one `podman volume ls`."""
    sessions = load("sessions_for_perf_092_start", "sessions.py")
    asked, release = [], threading.Event()

    def names():
        asked.append(1)
        release.wait(10)
        return {"sandbox-ai-artex-old-session"}
    monkeypatch.setattr(sessions, "services_module", lambda: types.SimpleNamespace(
        artex_volume_names=names, ARTEX_VOLUME=__import__("re").compile(r"sandbox-ai-artex-(?P<key>.+)")))
    monkeypatch.setattr(sessions.shutil, "which", lambda name: "/usr/bin/" + name)
    ahead = threading.Thread(target=sessions.artex_volume_keys)
    ahead.start()
    while not asked:
        threading.Event().wait(0.01)
    later = {}
    waiter = threading.Thread(target=lambda: later.update(keys=sessions.artex_volume_keys()))
    waiter.start()
    release.set()
    ahead.join(10)
    waiter.join(10)
    assert later["keys"] == {"old-session"} and len(asked) == 1


def test_the_launchers_starts_takes_the_runs_sessions():
    """starts.module("sessions") gives what its loader named as its source (the launcher's run: its own sessions.py)."""
    starts = load("starts_for_perf_092_start", "starts.py")
    given = types.SimpleNamespace(name="the run's sessions.py")
    starts._sources["sessions"] = lambda: given
    assert starts.module("sessions") is given and starts.module("sessions") is given
