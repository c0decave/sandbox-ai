"""Performance round 0.2.92, area supervisor, p2 (docs/reviews/092/perf-supervisor-p2.md). Counts, never a clock:
the files a look opens (an audit hook), the key objects a series' samples share, what one run's read holds.

- launchlog.changed()/state(): a state that stays the same is answered from this process' last reading of
  launcher.states.json while the file is the one read (device, inode, size, mtime, ctime; a file modified within
  STAMP_SLACK of its reading is never trusted) - no lock and no read of it for each start of a listing;
- sessions.listing(): each session's record read once per look (prune's first look and the row share it);
- monitor.clean_record(): a sample of numbers only is checked at C speed and kept whole (same result as the loop), a
  file's samples share one copy of each key name; usage() lets a run's samples go before the next run is read.
"""
import importlib.util
import json
import math
import os
from pathlib import Path
import sys
import time
import weakref

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = load("sandbox_monitor_perf092_p2", "sandbox/monitor.py")

OPENS = []
COUNTING = [False]


# Python 3.9's pathlib opens through io.open with an opener that calls os.open: two "open" events for one file (from
# 3.10 on one). The opener's own os.open is left out, so a read counts once on every Python (CI #259, py3.9: 500 == 250).
def pathlib_opener(frame):
    return frame is not None and frame.f_code.co_name == "_opener" and frame.f_code.co_filename.endswith("pathlib.py")


def hook(event, args):
    if COUNTING[0] and event == "open" and not (args[1] is None and pathlib_opener(sys._getframe(1))):
        OPENS.append(str(args[0]))


sys.addaudithook(hook)


@pytest.fixture
def opens():
    OPENS.clear()
    COUNTING[0] = True
    yield OPENS
    COUNTING[0] = False


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))


def aged(path, seconds=10):
    """PATH's modification time SECONDS back (as a file written a while ago)."""
    info = os.stat(path)
    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns - seconds * 1_000_000_000))


# --- launchlog: a state that stays the same, answered without the file's lock and read -----------------------------

def test_a_state_polled_again_opens_the_states_file_once_not_once_per_poll(opens):
    log = load("launchlog_perf092_p2_a", "sandbox/launchlog.py")
    for index in range(50):
        assert log.changed(("session", f"s{index}"), "stopped", "session", f"s{index}: stopped") is True
    aged(log.states_path())
    log.changed(("session", "s0"), "stopped", "session", "s0: stopped")  # (read once: its stamp kept)
    OPENS.clear()
    for _ in range(3):  # three looks of a listing
        for index in range(50):
            assert log.changed(("session", f"s{index}"), "stopped", "session", "x") is False
            assert log.state(("session", f"s{index}")) == "stopped"
    assert [path for path in opens if "launcher.states" in path] == []  # (base: 300 locks and 300 reads)
    assert log.state(("session", "none"), "dflt") == "dflt"


def test_another_process_change_is_seen_at_once_whatever_its_size_and_time():
    one = load("launchlog_perf092_p2_b", "sandbox/launchlog.py")
    two = load("launchlog_perf092_p2_c", "sandbox/launchlog.py")
    assert one.changed(("session", "a"), "running", "session", "a: running") is True
    aged(one.states_path())
    assert one.changed(("session", "a"), "running", "session", "a") is False  # (one's stamp now trusted)
    assert two.changed(("session", "a"), "stopped", "session", "a: stopped") is True
    assert one.state(("session", "a")) == "stopped"
    assert one.changed(("session", "a"), "stopped", "session", "a") is False
    # Rewritten in place with the same size and its old modification time put back: its change time tells.
    aged(one.states_path())
    assert one.changed(("session", "a"), "stopped", "session", "a") is False
    path = one.states_path()
    text = path.read_text()
    info = os.stat(path)
    path.write_text(text.replace('"stopped"', '"paused!"'))
    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
    assert os.stat(path).st_size == info.st_size
    assert one.state(("session", "a")) == "paused!"
    assert one.changed(("session", "a"), "stopped", "session", "a: stopped") is True
    path.unlink()  # (gone: read as empty, as before)
    assert one.changed(("session", "a"), "stopped", "session", "a: stopped") is True


def test_a_states_file_modified_just_before_its_reading_is_read_again(opens):
    """Within STAMP_SLACK of its last modification another write may leave its time as it was: not trusted."""
    log = load("launchlog_perf092_p2_d", "sandbox/launchlog.py")
    assert log.changed(("k",), 1, "area", None) is True
    OPENS.clear()
    for _ in range(3):
        assert log.changed(("k",), 1, "area", None) is False
    assert len([path for path in opens if path.endswith("launcher.states.json")]) == 3
    assert log._read["stamp"] is None


def test_forget_states_drops_the_stamp():
    log = load("launchlog_perf092_p2_e", "sandbox/launchlog.py")
    log.changed(("k",), 1, "area", None)
    aged(log.states_path())
    log.state(("k",))
    assert log._read["stamp"] is not None
    log.forget_states()
    assert log._read["stamp"] is None and log.changed(("k",), 1, "area", None) is True


# --- sessions: each record read once per look ------------------------------------------------------------------------

def test_a_listing_reads_each_session_record_once_and_not_the_states_file(tmp_path, monkeypatch, opens):
    sessions = load("sandbox_sessions_perf092_p2", "sandbox/sessions.py")
    monkeypatch.setattr(sessions, "PROC", tmp_path / "proc")
    (tmp_path / "proc").mkdir()
    for index in range(20):
        directory = sessions.session_dir(f"s{index:02d}")
        directory.mkdir(parents=True)
        (directory / "session.json").write_text(json.dumps({
            "agent": "codex", "backend": "podman", "workspace": "/srv/w", "created": "2026-10-31T00:00:00Z",
            "keep": True, "pid": 999999, "pid_start": 1}))
    broken = sessions.session_dir("zz")
    broken.mkdir()
    (broken / "session.json").write_text("{ not json")
    first = sessions.rows()
    aged(sessions.LOG.states_path())
    sessions.rows()  # (the states file read once more: its stamp kept)
    OPENS.clear()
    assert sessions.rows() == first
    assert len([path for path in opens if path.endswith("session.json")]) == 21  # (base: 41, prune's and the row's)
    assert [path for path in opens if "launcher.states" in path] == []
    assert first[-1][:4] == ["zz", "?", "?", "damaged"] and all(row[3] == "stopped" for row in first[:-1])


def test_prune_with_the_record_given_refuses_what_load_refuses(tmp_path, monkeypatch):
    sessions = load("sandbox_sessions_perf092_p2_b", "sandbox/sessions.py")
    assert sessions.prune("../x", data={"agent": "codex"}) is False  # (no session id)
    directory = sessions.session_dir("gone")
    directory.mkdir(parents=True)
    (directory / "session.json").write_text(json.dumps({"agent": "codex", "keep": False}))
    assert sessions.prune("gone", data=["no", "object"]) is False
    assert sessions.prune("gone", data={"agent": 5, "keep": False}) is False  # (shape_problem: as load() refuses)
    assert directory.is_dir()


# --- monitor: samples cleaned at C speed, their keys shared, one run held at a time ----------------------------------

class Text(str):
    pass


@pytest.mark.parametrize("record", [
    {"t": 5, "cpu": 0.5, "mem": 3, "dt": 10.0},
    {"t": 5, "cpu": float("nan"), "mem": 3},
    {"t": 5, "cpu": float("inf")},
    {"t": 5, "cpu": -0.0, "dt": -0.0},
    {"t": 5, "dt": 0, "n": 0.0, "interval": 0},
    {"t": 5, "mem": 10 ** 400},
    {"t": 5, "mem": 1e15, "rd": 1e15 + 1},
    {"t": 5, "oom": True},
    {"t": 5, "x" * 41: 1, "x" * 40: 2},
    {"t": 5, Text("cpu"): 1},
    {"t": 5, 7: 1},
    {"t": 5, "cpu": "1"},
    {"t": float("nan"), "mem": 10 ** 400},
    {**{f"k{i}": i for i in range(90)}},
    {"t": 5, "name": "n", "cpu": 1},
    {"t": 5, "values": {"a": 1}, "cpu": 1},
    {},
])
def test_clean_record_keeps_what_the_loop_kept(record):
    def by_loop(data):
        found = {}
        for key, value in list(data.items())[:80]:
            if not isinstance(key, str) or len(key) > 40:
                continue
            if key in m.TEXT_KEYS:
                if isinstance(value, str):
                    found[key] = m.printable(value, 600)
            elif key == "mcp_servers":
                if isinstance(value, list):
                    found[key] = [m.printable(item, 64) for item in value[:64] if isinstance(item, str)]
            elif key in ("values", "limits"):
                if isinstance(value, dict):
                    found[key] = {k: v for k, v in list(value.items())[:20]
                                  if isinstance(k, str) and m.measured(k, v) is not None}
            elif m.measured(key, value) is not None:
                found[key] = value
        return found
    expected = by_loop(record)
    for keys in (None, {}):
        got = m.clean_record(dict(record), keys)
        assert list(got.items()) == list(expected.items()) or (
            # (nan is no value equal to itself: compared by position)
            [k for k in got] == [k for k in expected] and all(
                (isinstance(a, float) and math.isnan(a) and math.isnan(b)) or a == b
                for a, b in zip(got.values(), expected.values())))


def test_number_is_what_it_was():
    for value, expected in ((1, 1), (2.5, 2.5), (True, None), (False, None), (None, None), ("1", None),
                            (float("inf"), None), (float("-inf"), None), (1e308, 1e308), ([1], None)):
        assert m.number(value) == expected and type(m.number(value)) is type(expected)
    assert m.number(float("nan")) is None


def series_file(directory, name, samples, start=1_800_000_000):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"monitor-1m-20270115-080000-{name}.jsonl"
    lines = [json.dumps({"header": 1, "run": name, "name": name, "agent": "codex", "interval": 10.0})]
    lines += [json.dumps({"t": start + 60 * index, "dt": 60.0, "n": 6, "cpu": 0.25 + index % 7, "cpu_pct": 12.5,
                          "mem": 1_000_000 + index, "mem_max": 2_000_000 + index, "rd": 100 + index, "wr": 7,
                          "rx": 3, "tx": 4, "pids": 12, "self_us": 900}, separators=(",", ":"))
              for index in range(samples)]
    path.write_text("\n".join(lines) + "\n")
    return path


def test_a_files_samples_share_one_copy_of_each_key(tmp_path):
    path = series_file(tmp_path / "logs", "r1", 300)
    header, samples, _ = m.read_series(path)
    assert header["run"] == "r1" and len(samples) == 300
    names = {id(key) for sample in samples for key in sample}
    assert len(names) == len(samples[0])  # (base: 300 copies of each name, json.loads makes each line's own)


def test_usage_holds_one_run_at_a_time(tmp_path, monkeypatch):
    """usage() lets a run's samples go before the next run is read (they were held beside it: two runs at once - a
    week's minutes of a run are 30 MiB)."""
    now = int(time.time())
    logs = tmp_path / "logs"
    for index in range(4):
        series_file(logs, f"r{index}", 300, start=now - 60 * 300)

    class Samples(list):
        pass
    real, held = m.read_run, []

    def read_run(files, since, kind):
        alive = [ref for ref in held if ref() is not None]
        assert alive == [], "the last run's samples are still held"
        header, samples, events = real(files, since, kind)
        samples = Samples(samples)
        held.append(weakref.ref(samples))
        return header, samples, events
    monkeypatch.setattr(m, "read_run", read_run)
    data = m.usage("7d", series=True, now=now, folders=[logs], host_root=tmp_path / "none")
    assert len(data["runs"]) == 4 and len(held) == 4 and all(row["seconds"] == 300 * 60 for row in data["runs"])
