"""Performance round 0.2.92, area supervisor, p1: the launcher's watches of a running sandbox (docs/reviews/092/
perf-supervisor-p1.md). Counts, never a clock: the files a look opens (an audit hook: a file object or os.open), the
writes and renames of a store, the looks a watch makes in a simulated hour.

- monitor.tree_counters (Bubblewrap without a scope of its own): every process's stat read once per look - the
  parents' scan of /proc and the tree's own figures share it (it was read twice for each process of the tree);
- the per-process reads of a look (stat, io, comm, status) go through os.open/os.read, no file object and no pathlib
  (at 200 processes of a run and 1000 of the host: monitor's look with /proc/PID/io 4.0 -> 2.0 ms, tree_counters
  20 -> 6.7 ms, the memory watch's tick 0.84 -> 0.49 ms; same figures);
- limits.LimitsWatch.reset_notes: the usage-limits store is read again only when it changed or a told window's reset
  has come, and written only when one did (it was read and written back every 5 s for every run);
- endcause.EndWatch: no network helper found in HELPER_LOOKS looks with the sandbox's PID - none is looked for any
  more (every look read every process's name of the host, every 2 s for the whole run).
"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = load("sandbox_monitor_perf092", "sandbox/monitor.py")
lim = load("sandbox_limits_perf092", "sandbox/limits.py")
E = load("sandbox_endcause_perf092", "sandbox/endcause.py")

OPENS = []  # (path, a file object?) of every open while COUNTING
COUNTING = [False]


# Python 3.9's pathlib opens through io.open with an opener that calls os.open: two "open" events for one file (from
# 3.10 on one). The opener's own os.open is left out, so a read counts once on every Python (CI #259, py3.9: 500 == 250).
def pathlib_opener(frame):
    return frame is not None and frame.f_code.co_name == "_opener" and frame.f_code.co_filename.endswith("pathlib.py")


def hook(event, args):
    if COUNTING[0] and event == "open" and not (args[1] is None and pathlib_opener(sys._getframe(1))):
        OPENS.append((str(args[0]), args[1] is not None))  # (os.open has no mode)
    elif COUNTING[0] and event in ("os.rename", "os.replace"):
        OPENS.append(("rename:" + str(args[0]), True))


sys.addaudithook(hook)


@pytest.fixture
def opens():
    OPENS.clear()
    COUNTING[0] = True
    yield OPENS
    COUNTING[0] = False


def fake_proc(root, tree=10, host=50):
    """/proc with HOST processes of the host (parent 1) and a TREE below PID 1000 (a chain: each the child of the one
    before), each with stat, io, comm and status."""
    proc = root / "proc"
    for index in range(tree + host):
        pid = 1000 + index
        parent = (pid - 1 if index else 1) if index < tree else 1
        directory = proc / str(pid)
        directory.mkdir(parents=True)
        name = "kthreadd" if index in (0, 3) else "node"
        fields = ["S", str(parent)] + ["0"] * 9 + [str(index), "1", "2", "3"] + ["0", "0", "2", "0", "0", "0",
                                                                                  "25"] + ["0"] * 20
        (directory / "stat").write_text(f"{pid} ({name}) " + " ".join(fields) + "\n")
        (directory / "io").write_text(f"rchar: 9\nwchar: 9\nread_bytes: {4096 * index}\nwrite_bytes: 512\n"
                                      "cancelled_write_bytes: 7\n")
        (directory / "comm").write_text(name + "\n")
        (directory / "status").write_text(f"Name:\t{name}\nVmRSS:\t{1000 + index} kB\n")
    return proc


def per_process(found, proc):
    return [(path, buffered) for path, buffered in found if path.startswith(str(proc) + "/")]


def test_tree_counters_read_each_process_s_stat_once_and_without_a_file_object(tmp_path, opens):
    proc = fake_proc(tmp_path, tree=10, host=50)
    opens.clear()
    found = m.tree_counters(1000, proc=proc, clock=lambda: 5.0, own_netns="net:[1]")
    COUNTING[0] = False
    tick, page = os.sysconf("SC_CLK_TCK"), os.sysconf("SC_PAGE_SIZE")
    assert found["procs"] == 10 and found["pids"] == 20 and found["mem"] == 10 * 25 * page
    assert found["cpu_usec"] == sum(index + 1 + 2 + 3 for index in range(10)) * 1_000_000 // tick
    assert (found["rbytes"], found["wbytes"]) == (4096 * sum(range(10)), 512 * 10)
    stats = [path for path, _ in per_process(opens, proc) if path.endswith("/stat")]
    assert len(stats) == 60 and len(set(stats)) == 60  # (each once: 70 before, the tree's ten twice)
    assert not [path for path, buffered in per_process(opens, proc) if buffered and not path.endswith("/net/dev")]
    # a tree whose root is gone: nothing measured, as before
    shutil.rmtree(proc / "1000")
    assert m.tree_counters(1000, proc=proc) is None


def test_the_disk_of_a_run_from_its_processes_io_is_read_without_a_file_object(tmp_path, opens):
    proc = fake_proc(tmp_path, tree=0, host=20)
    (proc / "1005" / "io").unlink()  # (gone meanwhile: skipped)
    opens.clear()
    assert m.proc_io(range(1000, 1020), proc) == (4096 * (sum(range(20)) - 5), 512 * 19)
    assert m.proc_io([1005, 4242], proc) is None
    COUNTING[0] = False
    reads = per_process(opens, proc)
    assert len(reads) == 22 and not [path for path, buffered in reads if buffered]


def test_the_memory_watch_finds_its_supervisor_without_a_file_object_per_process(tmp_path, opens):
    COUNTING[0] = False
    s = load("agent_sandbox_perf092", "sandbox/agent_sandbox.py")
    proc = fake_proc(tmp_path, tree=0, host=40)
    group = tmp_path / "cgroup" / "libpod-abc.scope"
    group.mkdir(parents=True)
    (group / "cgroup.procs").write_text("".join(f"{1000 + index}\n" for index in range(40)))
    watch = s.ResourceWatch(lambda: None, "run", proc=proc)
    watch.cgroup = group
    OPENS.clear()
    COUNTING[0] = True
    assert watch.supervisor_rss() == (1003, 1003 * 1024)  # (the largest of the two named kthreadd)
    COUNTING[0] = False
    reads = per_process(OPENS, proc)
    assert len([path for path, _ in reads if path.endswith("/comm")]) == 40
    assert len([path for path, _ in reads if path.endswith("/status")]) == 2
    assert not [path for path, buffered in reads if buffered]


def store_with(path, resets_at, level):
    document = lim.empty_store()
    document["accounts"]["anthropic/api/key1"] = {
        "provider": "anthropic", "kind": "api", "alias": "key1", "seen_at": 1000.0,
        "windows": [{"name": "5h", "bucket": "window", "used_pct": 85, "resets_at": resets_at}],
        "warned": {"5h": {"level": level}}}
    document["history"]["anthropic/api/key1"] = [{"t": 1000.0 - 60 * index, "5h": 85} for index in range(100)]
    path.write_text(json.dumps(document))


def test_the_usage_limits_watch_rewrites_its_store_only_when_a_window_resets(tmp_path, opens):
    store, log = tmp_path / "state" / "limits.json", tmp_path / "spend.jsonl"
    store.parent.mkdir()
    log.write_text("")
    store_with(store, resets_at=2000.0, level=80)
    before = store.stat()
    clock = [1000.0]
    told = []
    watch = lim.LimitsWatch(log, told.extend, store_path=store, clock=lambda: clock[0])
    OPENS.clear()
    for _ in range(120):  # ten minutes of looks at 5 s, the window told at 80 % and not reset yet
        assert watch.reset_notes() == 0
        clock[0] += 5
    store_paths = [(path, buffered) for path, buffered in OPENS if "limits.json" in path]
    assert len(store_paths) == 1  # read once (12 reads, 12 writes and renames a minute before)
    assert not [path for path, _ in store_paths if path.startswith("rename:")] and told == []
    assert (store.stat().st_ino, store.stat().st_mtime_ns) == (before.st_ino, before.st_mtime_ns)
    clock[0] = 2000.0  # its reset: told once, written once
    OPENS.clear()
    assert watch.reset_notes() == 1 and [event["type"] for event in told] == ["reset"]
    assert len([path for path, _ in OPENS if path.startswith("rename:") and "limits.json" in path]) == 1
    assert json.loads(store.read_text())["accounts"]["anthropic/api/key1"]["warned"]["5h"] == {"level": 0}
    assert watch.reset_notes() == 0 and watch.reset_notes() == 0 and len(told) == 1
    # another writer's change (a run's record told another window): read again, told when due
    store_with(store, resets_at=1500.0, level=100)
    assert watch.reset_notes() == 1 and len(told) == 2


def test_the_usage_limits_watch_makes_no_store_where_there_is_none(tmp_path):
    store, log = tmp_path / "state" / "limits.json", tmp_path / "spend.jsonl"
    log.write_text("")
    watch = lim.LimitsWatch(log, lambda events: None, store_path=store)
    for _ in range(10):
        assert watch.reset_notes() == 0
    assert not store.exists()  # (an empty store was written at every look)


class Hour:
    """A watch's stop event over a simulated hour of looks every 2 s."""

    def __init__(self, looks=1800):
        self.looks, self.waits = looks, 0

    def wait(self, seconds):
        self.waits += 1
        return False

    def is_set(self):
        return self.waits > self.looks


def test_the_end_watch_stops_looking_for_a_network_helper_that_is_not_there(tmp_path, opens):
    proc = fake_proc(tmp_path, tree=0, host=50)
    (proc / "1000" / "ns").mkdir()
    (proc / "1000" / "ns" / "net").symlink_to("net:[4026532000]")  # (no helper holds it: rootful, netavark)
    pids = iter([None, None, None])  # (its PID not known yet: those looks are not counted)
    opens.clear()
    watch = E.EndWatch(lambda: next(pids, 1000), proc=proc)
    watch.stopping = Hour()
    watch.watch_end()
    assert watch.stopping.waits == 1 + 3 + E.HELPER_LOOKS and watch.helper is None and watch.facts() == {}
    COUNTING[0] = False
    names = [path for path, _ in per_process(opens, proc) if path.endswith("/comm")]
    assert len(names) == 50 * E.HELPER_LOOKS  # (1800 looks of 50 an hour before)


def test_the_end_watch_still_sees_a_helper_go(tmp_path):
    proc = tmp_path / "proc"
    (proc / "100" / "ns").mkdir(parents=True)
    (proc / "100" / "ns" / "net").symlink_to("net:[4026532000]")
    (proc / "200" / "fd").mkdir(parents=True)
    (proc / "200" / "comm").write_text("pasta\n")
    (proc / "200" / "stat").write_text("200 (pasta) S 1 1 1 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 777 0 0\n")
    (proc / "200" / "fd" / "5").symlink_to("net:[4026532000]")
    told = []
    watch = E.EndWatch(lambda: 100, proc=proc, gone=told.append)

    class Stop:
        waits = 0

        def wait(self, seconds):
            self.waits += 1
            if self.waits == 20:
                shutil.rmtree(proc / "200")  # pasta ended after 40 s
            return False

        def is_set(self):
            return self.waits > 1800
    watch.stopping = Stop()
    watch.watch_end()
    assert watch.helper["pid"] == 200 and watch.helper_gone is not None and len(told) == 1
    assert watch.stopping.waits == 21  # (found at once, watched until it went)
