"""The load warnings in the system monitor (monitor.py with load_watch.py): the cgroup's swap and working set read
beside the rest, each sample's seconds at the limit kept in the series (summed in the rollups), the warnings of a
run that keeps working at its limits in its live record (top, list, the app, the web) and said once per episode,
and `stats usage` saying how long each run worked at its limits."""
import importlib.util
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_monitor_load_test", ROOT / "sandbox/monitor.py")
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)

GIB = 1 << 30


class Clock:
    def __init__(self, now=1_800_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


def cgroup(root, current=6 * GIB, inactive_file=GIB, swap=GIB // 2, swap_max=2 * GIB, limit=8 * GIB):
    top = root / "machine-libpod_pod_abc.slice"
    leaf = top / "libpod-0123.scope" / "container"
    leaf.mkdir(parents=True, exist_ok=True)
    (leaf.parent / "memory.max").write_text(f"{limit}\n")
    (leaf.parent / "memory.swap.max").write_text(f"{swap_max}\n")
    (top / "memory.swap.max").write_text("max\n")
    (top / "memory.current").write_text(f"{current}\n")
    (top / "memory.swap.current").write_text(f"{swap}\n")
    (top / "memory.stat").write_text(f"anon {current - inactive_file}\ninactive_file {inactive_file}\nshmem 0\n")
    (top / "cpu.stat").write_text("usage_usec 0\nnr_periods 0\nnr_throttled 0\n")
    return top, leaf


def test_the_cgroup_gives_swap_its_limit_and_the_working_set(tmp_path):
    top, leaf = cgroup(tmp_path)
    counters = m.cgroup_counters(top, leaf)
    assert counters["swap"] == GIB // 2 and counters["swap_lim"] == 2 * GIB
    assert counters["mem_ws"] == 5 * GIB and counters["mem"] == 6 * GIB
    later = dict(counters, time=counters["time"] + 10)
    found = m.sample(counters, later)
    assert found["swap"] == GIB // 2 and found["swap_lim"] == 2 * GIB and found["mem_ws"] == 5 * GIB
    # no swap limit (max everywhere): none taken
    (leaf.parent / "memory.swap.max").write_text("max\n")
    assert m.cgroup_counters(top, leaf)["swap_lim"] == 0
    assert "swap_lim" not in m.sample(counters, dict(m.cgroup_counters(top, leaf), time=counters["time"] + 10))


def test_load_kinds_are_monitor_kinds_and_their_seconds_are_summed_in_rollups():
    lw = m.module("load_watch")
    for kind in ("load-memory", "load-swap", "load-cpu", "load-memory-95", "load-swap-95", "load-cpu-95"):
        assert m.KINDS[kind] == lw.KINDS[kind]  # (the same level and title in both)
    assert {"atl_mem", "atl_swap", "atl_cpu"} <= m.SUM_KEYS and "swap_lim" in m.LAST_KEYS
    rollup = m.Rollup(60)
    for t in range(0, 60, 10):
        rollup.add({"t": 1200 + t, "dt": 10, "atl_mem": 10, "mem": GIB})
    assert rollup.flush()["atl_mem"] == 60


def recorder(tmp_path, said, clock, window="60"):
    import os
    os.environ["SANDBOX_AI_LOAD_WINDOW"] = window
    try:
        return m.Recorder({"run": "claude-1", "name": "web", "kind": "agent"}, lambda: None, tmp_path / "logs",
                          interval=10, warn=lambda w, started: said.append((w["kind"], started, w.get("phone"))),
                          root=tmp_path / "monitor", host_cpus=8, clock=clock)
    finally:
        del os.environ["SANDBOX_AI_LOAD_WINDOW"]


def test_a_run_at_its_memory_limit_is_warned_once_shown_live_and_its_time_at_the_limit_kept(tmp_path):
    clock, said = Clock(), []
    rec = recorder(tmp_path, said, clock)
    for _ in range(8):  # 80 s at 85 % of 8 GiB (the window: 60 s)
        clock.now += 10
        rec.record({"t": int(clock.now), "dt": 10, "mem": int(6.8 * GIB), "mem_lim": 8 * GIB, "cpu": 0.1})
    assert said == [("load-memory", True, False)]
    live = m.live_record("claude-1", tmp_path / "monitor", now=clock.now)
    [warning] = [w for w in live["warnings"] if w["kind"].startswith("load-")]
    assert warning["kind"] == "load-memory" and warning["argv"] == ["limits", "claude-1", "--memory", "12g"]
    assert warning["level"] == "warning" and warning["values"]["percent"] == 85.0
    assert m.load_of("claude-1", tmp_path / "monitor", now=clock.now)[0]["resource"] == "memory"
    assert m.load_of("other", tmp_path / "monitor", now=clock.now) == []
    # below for long enough: cleared; then a new episode within the hour is said again (not held back by RENOTIFY)
    for _ in range(4):
        clock.now += 10
        rec.record({"t": int(clock.now), "dt": 10, "mem": 2 * GIB, "mem_lim": 8 * GIB})
    assert said[-1] == ("load-memory", False, False)
    for _ in range(8):
        clock.now += 10
        rec.record({"t": int(clock.now), "dt": 10, "mem": int(6.8 * GIB), "mem_lim": 8 * GIB})
    assert said[-1] == ("load-memory", True, False) and len([s for s in said if s[1]]) == 2
    rec.stop()
    files = m.series_files([tmp_path / "logs"])["claude-1"]
    _, samples, events = m.read_run(files, 0, "monitor")
    assert sum(s.get("atl_mem", 0) for s in samples) == 160  # (16 samples at the limit, 10 s each)
    assert [e["kind"] for e in events if e["event"] == "warning"] == ["load-memory", "load-memory"]


def test_the_95_percent_warning_goes_with_phone(tmp_path):
    clock, said = Clock(), []
    rec = recorder(tmp_path, said, clock)
    for _ in range(7):
        clock.now += 10
        rec.record({"t": int(clock.now), "dt": 10, "cpu": 1.98, "cpu_lim": 2.0})
    assert sorted(said) == [("load-cpu", True, False), ("load-cpu-95", True, True)]
    live = m.live_record("claude-1", tmp_path / "monitor", now=clock.now)
    assert [w["kind"] for w in live["warnings"]] == ["load-cpu-95"]  # one per resource: the higher
    assert m.load_of("claude-1", tmp_path / "monitor", now=clock.now)[0]["level"] == "critical"
    rec.stop()


def test_stats_usage_says_how_long_each_run_worked_at_its_limits(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    folder = tmp_path / "logs" / "p"
    folder.mkdir(parents=True)
    base = int(time.time()) - 400
    samples = [{"t": base + 10 * i, "dt": 10, "cpu": 1.9, "cpu_lim": 2, "mem": GIB, "mem_lim": 8 * GIB,
                "atl_cpu": 10, "atl_mem": 0} for i in range(1, 31)]
    lines = [json.dumps({"header": 1, "run": "claude-9", "name": "api", "interval": 10, "workspace": "/w"})]
    lines += [json.dumps(s) for s in samples]
    (folder / "monitor-20270115-080000-claude-9.jsonl").write_text("\n".join(lines) + "\n")
    data = m.usage("1h", "run", folders=[folder], now=base + 400, host_root=tmp_path / "none")
    [run] = data["runs"]
    assert run["at_limit"] == {"memory": 0.0, "swap": 0.0, "cpu": 300.0}
    [group] = data["groups"]
    assert group["at_limit"]["cpu"] == 300.0
    text = m.usage_text(data)
    assert "at the limit" in text and "CPU 5 min" in text and "api" in text
    # none at a limit: no such section (quiet)
    for s in samples:
        s["atl_cpu"] = 0
    (folder / "monitor-20270115-080000-claude-9.jsonl").write_text(
        "\n".join(lines[:1] + [json.dumps(s) for s in samples]) + "\n")
    data = m.usage("1h", "run", folders=[folder], now=base + 400, host_root=tmp_path / "none")
    assert "at the limit" not in m.usage_text(data)
