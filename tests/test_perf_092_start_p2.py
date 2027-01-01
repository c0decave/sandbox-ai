"""Performance and RAM round p2 of 0.2.92, the start of an agent (`sandbox-ai claude ...` until its sandbox runs),
after p1 (tests/test_perf_092_start_p1.py). Structural, no clock: real starts (live_fakes.py's host: Podman, tmux,
npm faked) traced through an audit hook - spawns (in which thread), loads by path, threads begun and waited for, the
lines said - and the parts that changed, each counted.

Time: the allowed names' lookup in Podman's network (one container) ran after the start's checks, alone - on a Mac
~170 ms of ~530 ms before the sandbox, and validate's questions to podman machine took about as long before it. It
is begun before the checks now (lookup_ahead), in a thread of its own, and taken where the start looks the names up
when the checks changed nothing of what it asks; a start refused meanwhile waits for it (no lookup outlives it), a
name that is no host name begins none. image_refresh's look at the start's image read the telemetry guard's rows per
agent (ast, tokenize: ~15 ms of CPU under the GIL) and loaded doctor.py for its user-bus test (10 ms, 1 MiB): the
build hash is kept between processes by what it is made of, the test is images.py's own.

RAM: eleven agents' modules loaded for their --AGENT-enable help in the parser of every start (LazyHelpAppend: read
where shown), and starts.py's copies of endcause.py, fixes.py and browser.py for a new start's name (the run's now):
84 -> 69 modules loaded by path before the sandbox runs, 50.2 -> 48.9 MiB VmRSS there (Linux, fakes)."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

import pytest

from live_fakes import Host, ROOT

SANDBOX = ROOT / "sandbox"
AGENT_HELPS = ("hermes", "qwen", "goose", "openhands", "nanobot", "letta", "opencode2", "pi", "omp", "vibe", "zcode")

TRACER = r"""
import importlib.util, json, os, runpy, sys, threading
events, loads = [], []
real = importlib.util.spec_from_file_location
def spy(name, location=None, *args, **kwargs):
    loads.append([str(name), os.path.basename(str(location)), len(events)])
    return real(name, location, *args, **kwargs)
importlib.util.spec_from_file_location = spy
def callers():
    frame, found = sys._getframe(2), []
    while frame is not None:
        found.append(frame.f_code.co_name)
        frame = frame.f_back
    return found
start, join = threading.Thread.start, threading.Thread.join
def started(self):
    events.append(["thread", id(self), "lookup_ahead" in callers()])
    return start(self)
def joined(self, timeout=None):
    events.append(["join", id(self), threading.current_thread() is threading.main_thread()])
    return join(self, timeout)
threading.Thread.start, threading.Thread.join = started, joined
def hook(event, args):
    if event == "subprocess.Popen":
        events.append(["spawn", [str(word) for word in (args[1] or [])][:8], id(threading.current_thread()),
                       threading.current_thread() is threading.main_thread()])
sys.addaudithook(hook)
write = sys.stderr.write
def said(text):
    if text.strip():
        events.append(["said", text.strip()])
    return write(text)
sys.stderr.write = said
def report():
    with open(os.environ["TRACE_OUT"], "w") as stream:
        json.dump({"events": events, "loads": loads}, stream)
import atexit
atexit.register(report)
target = os.path.join(sys.argv[1], "launcher", "agent_sandbox.py")
sys.argv = [target] + sys.argv[2:]
runpy.run_path(target, run_name="__main__")
"""


@pytest.fixture(scope="module")
def host(tmp_path_factory):
    host = Host(tmp_path_factory.mktemp("perf-092-start-p2"))
    host.add_image("localhost/claude-sandbox:latest")
    (host.directory / "tracer.py").write_text(TRACER)
    yield host
    assert host.leftovers() == {}


def traced(host, *options, code=0):
    out = host.directory / "trace.json"
    python = str(host.bin / "python3") if host.shimmed else sys.executable
    result = subprocess.run([python, "-I", str(host.directory / "tracer.py"), str(SANDBOX), "claude", *options],
                            cwd=host.workspace, env={**host.env, "FAKE_PODMAN_RUN": "0:0", "TRACE_OUT": str(out)},
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
    assert result.returncode == code, result.stderr
    return json.loads(out.read_text())


@pytest.fixture(scope="module")
def started(host):
    """The trace of a second `sandbox-ai claude --no-tmux` (a kept start of the first one there: its entry read for
    the new start's name)."""
    traced(host, "--no-tmux")
    return traced(host, "--no-tmux")


def lookups(trace):
    return [event for event in trace["events"] if event[0] == "spawn" and any(
        word.startswith("sandbox-ai-lookup-") for word in event[1])]


def index_of(trace, text):
    return next(index for index, event in enumerate(trace["events"]) if event[0] == "said" and text in event[1])


def test_the_lookup_is_begun_before_the_checks_and_asked_once(started):
    events = started["events"]
    begun = [index for index, event in enumerate(events) if event[0] == "thread" and event[2]]
    assert len(begun) == 1  # (lookup_ahead's thread)
    # check_login's line comes after validate: the lookup's thread was begun before it, its container asked in it
    assert begun[0] < index_of(started, "the host has no claude login")
    [lookup] = lookups(started)
    assert lookup[2] == events[begun[0]][1] and not lookup[3]
    assert begun[0] < index_of(started, "looking up 5 allowed host names") < index_of(started, "starting the sandbox")


def test_a_start_refused_by_its_checks_waits_for_its_lookup(host):
    trace = traced(host, "--no-tmux", "--copy", "/nonexistent/sandbox-ai-p2:.p2", code=1)
    events = trace["events"]
    [thread] = [event[1] for event in events if event[0] == "thread" and event[2]]
    assert any(event[0] == "join" and event[1] == thread and event[2] for event in events)  # (launch: settle_lookup)
    assert len(lookups(trace)) == 1 and "not there" in trace["events"][-1][1]


def test_a_name_that_is_no_host_name_begins_no_lookup(host):
    trace = traced(host, "--no-tmux", "--allow-host", "bad_name!", code=1)
    assert not lookups(trace) and not any(event[0] == "thread" and event[2] for event in trace["events"])
    assert any(event[0] == "said" and "Invalid hostname" in event[1] for event in trace["events"])


def before_run(trace):
    events = trace["events"]
    run = next(index for index, event in enumerate(events) if event[0] == "spawn"
               and event[1][:3] == ["podman", "run", "--rm"] and "--pod" in event[1])
    return [entry for entry in trace["loads"] if entry[2] < run]


def test_the_parser_loads_no_agents_module_for_its_help(started):
    loaded = {entry[1] for entry in before_run(started)}
    # (nanobot.py: record_home_manifest asks it where its settings would be - not the parser's)
    assert loaded & {f"{agent}.py" for agent in AGENT_HELPS} <= {"nanobot.py"} and "hermes_guard.py" not in loaded


def test_the_starts_name_takes_the_runs_modules(started):
    copies = [entry[0] for entry in before_run(started) if entry[0].endswith("_for_starts")]
    assert not {"sandbox_ai_endcause_for_starts", "sandbox_ai_fixes_for_starts",
                "sandbox_ai_browser_for_starts"} & set(copies), copies
    assert "doctor.py" not in {entry[1] for entry in before_run(started)}  # (images.user_bus: its own test)


def test_the_start_loads_fewer_modules_by_path(started):
    assert len(before_run(started)) <= 72  # (84 before the round, 69 after)


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def launcher():
    return load("sandbox_ai_launcher_for_perf_092_start_p2", "agent_sandbox.py")


def test_an_agents_enable_help_is_read_where_it_is_shown(launcher):
    asked = []
    parser = launcher.StartParser(prog="p")
    action = parser.add_argument("--x-enable", action=launcher.LazyHelpAppend, default=[],
                                 help=lambda: asked.append(1) or "features: %(default)s")
    assert asked == [] and isinstance(action, argparse._AppendAction)  # (Python 3.14 formats helps when added)
    assert "features: []" in parser.format_help() and action.help == "features: %(default)s" and asked == [1]
    assert parser.parse_args(["--x-enable", "a", "--x-enable", "b"]).x_enable == ["a", "b"] and asked == [1]
    actions = launcher.build_parser()._option_string_actions
    for agent in AGENT_HELPS:
        assert actions[f"--{agent}-enable"].help == getattr(launcher, f"load_{agent}_module")().help_text()


@pytest.fixture
def images(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    return load("sandbox_ai_images_for_perf_092_start_p2", "images.py")


def test_the_build_hash_is_kept_between_processes(images, monkeypatch):
    first = {agent: images.build_hash(agent) for agent in images.AGENTS}
    kept = json.loads(images.build_hashes_path().read_text())
    assert stat.S_IMODE(images.build_hashes_path().stat().st_mode) == 0o600 and set(kept.values()) <= set(first.values())
    again = load("sandbox_ai_images_again_for_perf_092_start_p2", "images.py")  # (another process: nothing in memory)
    monkeypatch.setattr(again, "agent_view", lambda data, agent: pytest.fail("read again"))
    assert {agent: again.build_hash(agent) for agent in again.AGENTS} == first


def test_a_kept_build_hash_is_the_one_reckoned(images, tmp_path, monkeypatch):
    kept = {agent: images.build_hash(agent) for agent in images.AGENTS}
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "none"))  # (nothing kept: each reckoned anew)
    assert {agent: images.build_hash(agent) for agent in images.AGENTS} == kept
    # A copy of the folder whose guard has another row for claude: another hash, the rows of the others the same.
    root = tmp_path / "tree"
    root.mkdir()
    for path in SANDBOX.iterdir():
        if path.is_file() and (path.name.startswith("Containerfile.") or path.suffix in (".py", ".lock", ".sh")):
            shutil.copy2(path, root / path.name)
    guard = (root / "telemetry_guard.py").read_text()
    assert images.build_hash("claude", root) == kept["claude"]
    assert '"claude":' in guard
    (root / "telemetry_guard.py").write_text(guard.replace('"claude":', '"claude": {} or', 1))
    assert images.build_hash("claude", root) != kept["claude"]
    assert images.build_hash("codex", root) == kept["codex"]


def test_the_kept_build_hashes_are_bounded_and_only_ours(images, monkeypatch):
    for number in range(images.BUILD_HASHES_KEPT + 6):
        images.keep_build_hash(hashlib.sha256(str(number).encode()).hexdigest(), "0" * 64)
    kept = images.kept_build_hashes()
    assert len(kept) == images.BUILD_HASHES_KEPT and hashlib.sha256(b"0").hexdigest() not in kept
    path = images.build_hashes_path()
    path.chmod(0o666)  # (writable by others: counts as none)
    assert images.kept_build_hashes() == {}
    path.chmod(0o600)
    path.write_text(json.dumps({"x" * 64: "not a hash", "../a": "0" * 64}))
    assert images.kept_build_hashes() == {}
    path.unlink()
    os.symlink(tmp_target := path.parent / "elsewhere.json", path)
    tmp_target.write_text(json.dumps({"0" * 64: "1" * 64}))
    assert images.kept_build_hashes() == {}  # (a link: O_NOFOLLOW)


def test_images_tells_a_user_bus_without_doctor(images, monkeypatch):
    loaded = []
    real = importlib.util.spec_from_file_location
    monkeypatch.setattr(importlib.util, "spec_from_file_location",
                        lambda name, location=None, *args, **kwargs: loaded.append(str(location)) or
                        real(name, location, *args, **kwargs))
    found = images.user_bus()
    images.podman()
    assert not [path for path in loaded if path.endswith("doctor.py")]
    doctor = load("sandbox_ai_doctor_for_perf_092_start_p2", "doctor.py")
    assert found == (doctor.user_bus() is not None) and images.user_bus(424242) is (doctor.user_bus(424242) is not None)
