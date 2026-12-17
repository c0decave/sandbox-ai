"""Performance round 5 of 0.2.83: `sandbox-ai list --json` (what the app and the web interface run every few seconds) with many
stopped sessions. 80 stopped sessions that were stopped with `sandbox-ai stop` took 112 ms against 46 ms with none: the first
of them made sessions.stop_reason load the whole launcher (agent_sandbox.py with runtime, modes, fixes, telemetry_guard,
cloud_models, configio: 36 ms) for one function, printable(), that sessions.py has of its own. And every start was read twice
(prune loaded the record again to find that it keeps its HOME), /proc/stat once per stopped start with a record of its end,
and the folder of the sessions was built from its parts five times per start.
Structural, no clock: the modules a listing loads, the files it reads."""
import importlib.util
import json
import os
from pathlib import Path
import random
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parent.parent
SANDBOX = ROOT / "sandbox"
SPEC = importlib.util.spec_from_file_location("sandbox_starts_perf_083", SANDBOX / "starts.py")
st = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(st)
sessions = st.module("sessions")

RUNNER = r"""
import importlib.util, json, os, runpy, sys
sandbox = sys.argv[1]
loaded = []
real = importlib.util.spec_from_file_location
def spy(name, path=None, *args, **kwargs):
    loaded.append(os.path.basename(str(path)))
    return real(name, path, *args, **kwargs)
importlib.util.spec_from_file_location = spy
sys.argv = ["main.py"] + sys.argv[2:]
code = 0
try:
    runpy.run_path(os.path.join(sandbox, "main.py"), run_name="__main__")
except SystemExit as exc:
    code = exc.code
sys.stderr.write("\nLOADED " + json.dumps({"code": code, "files": loaded}))
"""


@pytest.fixture
def state(tmp_path, monkeypatch):
    for name, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"), ("XDG_RUNTIME_DIR", "runtime"),
                      ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache")):
        (tmp_path / sub).mkdir(mode=0o700)
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("SANDBOX_AI_NO_DEPRECATION", "1")
    monkeypatch.setattr(sessions, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    return tmp_path


def make_sessions(count, keep=True, stop_record=True, backend="docker"):
    for number in range(count):
        key = f"stopped-{number:03d}"
        directory = sessions.session_dir(key)
        directory.mkdir(parents=True)
        run = f"session-{key}"
        (directory / "session.json").write_text(json.dumps({
            "agent": "claude", "options": ["--session", key], "agent_args": [], "backend": backend, "pod": f"agent-{key}",
            "run": run, "pid": 99990000 + number, "pid_start": 1, "created": "2026-11-01T10:00:00Z",
            "started": "2026-11-02T10:00:00Z", "workspace": "/work/project", "keep": keep}))
        (directory / "exit.json").write_text(json.dumps({"run": run, "status": 0, "ended": "2026-11-02T11:00:00Z"}))
        if stop_record:
            (directory / "stopped.json").write_text(json.dumps({"run": run, "by": "sandbox-ai stop", "time": "x"}))


def test_a_listing_of_stopped_sessions_does_not_load_the_launcher(state):
    make_sessions(5)
    env = {key: value for key, value in os.environ.items() if not key.startswith("SANDBOX_AI") or key.endswith("DEPRECATION")}
    done = subprocess.run([sys.executable, "-I", "-c", RUNNER, str(SANDBOX), "list", "--json"], env=env, capture_output=True,
                          text=True, timeout=120, stdin=subprocess.DEVNULL)
    head, _, tail = done.stderr.rpartition("\nLOADED ")
    found = json.loads(tail)
    entries = json.loads(done.stdout)
    assert [entry["state"] for entry in entries] == ["stopped"] * 5
    assert all(entry.get("ended_by") == "stop" for entry in entries)  # (the stop record was read: that is what loaded it)
    assert "agent_sandbox.py" not in found["files"], found["files"]


def test_stop_reason_escapes_what_the_launcher_escapes(state):
    rnd = random.Random(83)
    alphabet = "abc XYZ\n\t\r\x00\x07\x1b[31m\x7f\x85\u200b\u202e\u2066\ufeff\u00e4\u00df\u4e2d\U0001f600\ud7ff"
    launcher = sessions.launcher()
    make_sessions(1, stop_record=False)
    directory = sessions.session_dir("stopped-000")
    data = json.loads((directory / "session.json").read_text())
    for _ in range(300):
        by = "".join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 60)))
        (directory / "stopped.json").write_text(json.dumps({"run": data["run"], "by": by}))
        assert sessions.stop_reason("stopped-000", data) == launcher.printable(by)[:600]
    (directory / "stopped.json").write_text(json.dumps({"run": "another", "by": "x"}))
    assert sessions.stop_reason("stopped-000", data) is None


def test_each_record_is_read_once_per_start_and_the_host_start_once(state, monkeypatch):
    make_sessions(30)
    for number in range(30):  # (the end facts of a start: what asks when the host started)
        (sessions.session_dir(f"stopped-{number:03d}") / "run-facts.json").write_text(json.dumps({"run": f"session-stopped-{number:03d}"}))
    opened = []
    real = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: (opened.append((self.parent.name, self.name)), real(self, *a, **k))[1])
    found = st.start_entries()
    assert len(found) == 30 and {entry["state"] for entry in found.values()} == {"stopped"}
    records = [name for _, name in opened if name == "session.json"]
    assert len(records) == 30, "a start that keeps its HOME is read once"
    assert [name for _, name in opened if name == "stat"].count("stat") <= 1


def test_a_start_that_discards_its_home_is_still_pruned_and_a_damaged_one_listed(state):
    make_sessions(2, keep=False)
    broken = sessions.session_dir("broken")
    broken.mkdir()
    (broken / "session.json").write_text("{nope")
    shaped = sessions.session_dir("shaped")
    shaped.mkdir()
    (shaped / "session.json").write_text(json.dumps({"agent": "claude", "options": "not a list", "keep": False}))
    found = st.start_entries()
    assert found["broken"]["state"] == "damaged" and found["shaped"]["state"] == "damaged"
    assert not any(key.startswith("stopped-") for key in found)
    assert not sessions.session_dir("stopped-000").exists() and not sessions.session_dir("stopped-001").exists()
    assert (broken / "session.json").exists() and (shaped / "session.json").exists()
    assert st.start_entries(prune=False).keys() >= {"broken", "shaped"}


def test_the_folder_of_the_sessions_follows_the_environment(state, monkeypatch, tmp_path):
    first = sessions.root()
    assert first == tmp_path / "state" / "sandbox-ai" / "sessions" and sessions.root() == first
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "other"))
    assert sessions.root() == tmp_path / "other" / "sandbox-ai" / "sessions"
    monkeypatch.delenv("XDG_STATE_HOME")
    monkeypatch.setenv("HOME", str(tmp_path / "home1"))
    assert sessions.root() == tmp_path / "home1" / ".local/state" / "sandbox-ai" / "sessions"
    monkeypatch.setenv("HOME", str(tmp_path / "home2"))
    assert sessions.root() == tmp_path / "home2" / ".local/state" / "sandbox-ai" / "sessions"
    assert sessions.session_dir("abc") == sessions.root() / "abc"
