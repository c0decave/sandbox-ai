"""The load watch (load_watch.py): a sandbox that keeps working at its limits - memory (its working set), swap and
CPU, each against its own limit - is warned about once per episode: at 80 % or more for 80 % of the last 10
minutes; the phone only at 95 % by the same rule. An episode ends when the resource was below for a while, or at
once when its limit was raised; a new one warns again. The time at the limit goes into each sample (summed in the
rollups). Never a limit changed."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_load_watch_test", ROOT / "sandbox/load_watch.py")
lw = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(lw)

GIB = 1 << 30


def samples(start, count, dt=10, **values):
    """COUNT samples DT seconds apart from START on, each with VALUES."""
    return [{"t": start + dt * (index + 1), "dt": dt, **values} for index in range(count)]


def fed(watch, entries):
    started, ended = [], []
    for entry in entries:
        made, gone = watch.feed(entry)
        started += made
        ended += gone
    return started, ended


def test_shares_are_measured_against_each_limit_and_only_where_there_is_one():
    found = lw.shares({"mem": 7 * GIB, "mem_ws": 6 * GIB, "mem_lim": 8 * GIB, "swap": GIB, "swap_lim": 2 * GIB,
                       "cpu": 1.9, "cpu_lim": 2.0})
    assert found["memory"] == (75.0, 6 * GIB, 8 * GIB)  # the working set: the file cache the kernel may drop is out
    assert found["swap"] == (50.0, GIB, 2 * GIB) and found["cpu"] == (95.0, 1.9, 2.0)
    assert lw.shares({"mem": 7 * GIB, "mem_lim": 8 * GIB})["memory"][0] == 87.5  # (podman stats: no working set)
    # no limit (none, 0 = "max", missing): not measured - the host's CPUs are no limit of the sandbox's
    assert lw.shares({"mem": 7 * GIB, "mem_lim": 0, "cpu": 3.0, "swap": GIB}) == {}
    assert lw.shares({"mem": True, "mem_lim": 8 * GIB, "cpu": "1", "cpu_lim": 2}) == {}  # numbers only


def test_marks_say_the_seconds_at_the_limit_of_a_sample():
    assert lw.marks({"dt": 10, "mem": 7 * GIB, "mem_lim": 8 * GIB, "cpu": 0.5, "cpu_lim": 2}) == \
        {"atl_mem": 10, "atl_cpu": 0}
    assert lw.marks({"dt": 10, "mem": GIB}) == {}
    assert lw.marks({"mem": 7 * GIB, "mem_lim": 8 * GIB}) == {}  # (the first sample: no seconds yet)


def test_memory_at_its_limit_for_most_of_ten_minutes_warns_once_with_the_command_that_raises_it():
    watch = lw.LoadWatch("claude-1", "web")
    # 7 minutes at 90 %: not yet (80 % of 10 minutes is 8)
    started, _ = fed(watch, samples(0, 42, mem=int(7.2 * GIB), mem_lim=8 * GIB, psi_mem=12.0))
    assert started == []
    started, _ = fed(watch, samples(420, 6, mem=int(7.2 * GIB), mem_lim=8 * GIB, psi_mem=12.0))
    [warning] = started
    assert warning["kind"] == "load-memory" and warning["level"] == "warning" and warning["phone"] is False
    assert warning["values"]["percent"] == 90.0 and warning["values"]["limit"] == 8 * GIB
    assert warning["values"]["pressure"] == 12.0  # memory.pressure (PSI) where the cgroup gives it
    assert warning["argv"] == ["limits", "claude-1", "--memory", "12g"]
    assert "web" in warning["text"] and "90 %" in warning["text"] and "8.0 GiB" in warning["text"]
    assert warning["advice"].startswith("raise its memory limit")
    # one warning per episode: it goes on, nothing new
    started, ended = fed(watch, samples(480, 30, mem=int(7.2 * GIB), mem_lim=8 * GIB))
    assert started == [] and ended == [] and list(watch.active) == ["load-memory"]
    # under 95 %: no phone
    assert not any(w["phone"] for w in watch.active.values())


def test_a_short_peak_or_a_gap_is_no_episode():
    watch = lw.LoadWatch("r", "r")
    # 5 minutes at 99 %, then 5 minutes at 50 %: 50 % of the window
    started, _ = fed(watch, samples(0, 30, mem=int(7.9 * GIB), mem_lim=8 * GIB)
                     + samples(300, 30, mem=4 * GIB, mem_lim=8 * GIB))
    assert started == []
    # the samples missing (the recorder looked no more) count as below: 7 minutes measured is not 8
    watch = lw.LoadWatch("r", "r")
    started, _ = fed(watch, samples(1000, 42, mem=int(7.9 * GIB), mem_lim=8 * GIB)
                     + samples(1000 + 420 + 120, 1, mem=int(7.9 * GIB), mem_lim=8 * GIB))
    assert started == []


def test_at_95_percent_the_phone_warning_follows_once_per_episode():
    watch = lw.LoadWatch("r1", "api", host_cpus=8)
    started, _ = fed(watch, samples(0, 50, cpu=1.95, cpu_lim=2.0))
    kinds = sorted(w["kind"] for w in started)
    assert kinds == ["load-cpu", "load-cpu-95"]
    [phone] = [w for w in started if w["phone"]]
    assert phone["level"] == "error" and phone["argv"] == ["limits", "r1", "--cpus", "4"]
    assert "97 %" in phone["text"] or "98 %" in phone["text"]
    # what is shown per resource: the 95 % one (not both)
    assert [w["kind"] for w in watch.shown()] == ["load-cpu-95"]
    started, _ = fed(watch, samples(500, 30, cpu=1.95, cpu_lim=2.0))
    assert started == []


def test_the_episode_ends_after_a_while_below_and_a_new_one_warns_again():
    watch = lw.LoadWatch("r", "r")
    fed(watch, samples(0, 50, swap=int(1.8 * GIB), swap_lim=2 * GIB))
    assert list(watch.active) == ["load-swap"]
    # 2 minutes below: still the same episode (it may come back at once)
    _, ended = fed(watch, samples(500, 12, swap=GIB // 2, swap_lim=2 * GIB))
    assert ended == []
    started, ended = fed(watch, samples(620, 2, swap=int(1.8 * GIB), swap_lim=2 * GIB))
    assert started == [] and ended == []
    # long enough below (CLEAR): over
    _, ended = fed(watch, samples(640, 31, swap=GIB // 2, swap_lim=2 * GIB))
    assert [w["kind"] for w in ended] == ["load-swap"] and watch.active == {}
    # a new episode: warned again
    started, _ = fed(watch, samples(1000, 50, swap=int(1.8 * GIB), swap_lim=2 * GIB))
    assert [w["kind"] for w in started] == ["load-swap"]


def test_a_raised_limit_ends_the_episode_at_once_a_lowered_one_does_not():
    watch = lw.LoadWatch("r", "r")
    fed(watch, samples(0, 50, mem=int(7.5 * GIB), mem_lim=8 * GIB))
    assert "load-memory" in watch.active
    _, ended = fed(watch, samples(500, 1, mem=int(7.5 * GIB), mem_lim=6 * GIB))
    assert ended == []
    _, ended = fed(watch, samples(510, 1, mem=int(7.5 * GIB), mem_lim=16 * GIB))
    assert [w["kind"] for w in ended] == ["load-memory"]
    # the limit taken away (none): over too, and nothing measured any more
    watch = lw.LoadWatch("r", "r")
    fed(watch, samples(0, 50, cpu=1.7, cpu_lim=2.0))
    _, ended = fed(watch, samples(500, 1, cpu=1.7))
    assert [w["kind"] for w in ended] == ["load-cpu"]
    # (the 95 % one ends with it)
    watch = lw.LoadWatch("r", "r")
    fed(watch, samples(0, 50, cpu=1.99, cpu_lim=2.0))
    _, ended = fed(watch, samples(500, 1, cpu=1.99, cpu_lim=8.0))
    assert sorted(w["kind"] for w in ended) == ["load-cpu", "load-cpu-95"]


def test_the_window_is_a_setting_for_tests_and_bounded():
    assert lw.window_setting({}) == lw.WINDOW == 600
    assert lw.window_setting({"SANDBOX_AI_LOAD_WINDOW": "6"}) == 6.0
    for wrong in ("0", "1", "-5", "nan", "x", "999999"):
        assert lw.window_setting({"SANDBOX_AI_LOAD_WINDOW": wrong}) == lw.WINDOW
    watch = lw.LoadWatch("r", "r", window=6)
    started, _ = fed(watch, samples(0, 6, dt=1, mem=int(7.9 * GIB), mem_lim=8 * GIB))
    assert sorted(w["kind"] for w in started) == ["load-memory", "load-memory-95"]
    assert watch.clear == 3  # (half the window when it is shorter than CLEAR)


def test_suggestions_are_more_than_now_and_the_human_chooses():
    assert lw.suggestion("memory", 8 * GIB, 7 * GIB) == "12g"
    assert lw.suggestion("memory", 8 * GIB, 11 * GIB) == "14g"
    assert lw.suggestion("swap", 2 * GIB, 2 * GIB) == "3g"
    assert lw.suggestion("cpu", 2.0, 1.9, host_cpus=3) == "3"
    assert lw.suggestion("cpu", 0.5, 0.5, host_cpus=8) == "1.5"
    assert lw.suggestion("cpu", 8.0, 8.0, host_cpus=8) is None  # nothing more to give: no command offered
    watch = lw.LoadWatch("r", "r", host_cpus=2)
    started, _ = fed(watch, samples(0, 50, cpu=1.95, cpu_lim=2.0))
    assert all(w["argv"] is None for w in started) and "more CPUs" in started[0]["advice"]


def test_summary_of_the_load_warnings_for_list_and_status():
    watch = lw.LoadWatch("r", "web")
    fed(watch, samples(1000, 50, mem=int(7.9 * GIB), mem_lim=8 * GIB, cpu=1.7, cpu_lim=2.0))
    live = {"warnings": [*watch.shown(), {"kind": "memory", "level": "warning", "since": 1}]}
    found = lw.summary(live)
    assert [(entry["resource"], entry["level"]) for entry in found] == [("memory", "critical"), ("cpu", "warning")]
    memory = found[0]
    assert memory["percent"] >= 95 and memory["limit"] == 8 * GIB and memory["since"] == 1000
    assert memory["argv"] == ["limits", "r", "--memory", "12g"]
    assert set(memory) == {"resource", "level", "percent", "limit", "since", "argv", "text", "advice"}
    assert json.dumps(found)  # (stable values only: list --watch compares them)
    assert lw.summary(None) == [] and lw.summary({"warnings": "x"}) == []
    assert lw.summary({"warnings": [{"kind": "load-memory", "values": "x"}, 5]}) == []


def test_marker_words_for_the_tables():
    entry = [{"resource": "memory", "level": "critical", "percent": 97.0}, {"resource": "cpu", "level": "warning",
                                                                             "percent": 88.0}]
    assert lw.marker(entry) == "at limit: memory 97 %, CPU 88 %"
    assert lw.marker([]) == ""


def test_fill_limits_gives_podman_stats_the_cpu_limit_of_the_start_or_the_one_set_since(tmp_path):
    counters = {"source": "podman", "cpu_now": 1.0}
    assert lw.fill_limits(dict(counters), {"cpus": "2"}, None)["cpu_lim"] == 2.0
    (tmp_path / "limits-live.json").write_text(json.dumps({"cpus": "3.5", "memory": "16g"}))
    assert lw.fill_limits(dict(counters), {"cpus": "2"}, tmp_path)["cpu_lim"] == 3.5
    (tmp_path / "limits-live.json").write_text(json.dumps({"cpus": "none"}))
    assert "cpu_lim" not in lw.fill_limits(dict(counters), {"cpus": "2"}, tmp_path)
    (tmp_path / "limits-live.json").write_text("{not json")
    assert lw.fill_limits(dict(counters), {"cpus": "2"}, tmp_path)["cpu_lim"] == 2.0
    # a cgroup's own limit stays; nothing for None
    assert lw.fill_limits({"cpu_lim": 4.0}, {"cpus": "2"}, None)["cpu_lim"] == 4.0
    assert lw.fill_limits(None, {"cpus": "2"}, None) is None
    assert "cpu_lim" not in lw.fill_limits({}, {}, None)


def test_resource_warnings_never_go_to_the_phone_through_the_safeguards():
    """0.2.92 (user 2026-12-31: "the phone only at 95 %"): neither the 80 % load warnings nor the monitor's older
    ones (memory near the limit at 90 %, the CPU limit holding a run back, processes near the limit, the host low on
    memory, the proxy's places full) go to the phone; the 95 % ones are sent by the monitor itself. A process ended
    for memory, an OOM kill and a usage limit still go there."""
    spec = importlib.util.spec_from_file_location("safeguards_for_load_watch", ROOT / "sandbox/safeguards.py")
    sg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sg)
    load = {"kind": "resources", "count": 1, "entry": {"kind": "resources", "target": "load-memory"}}
    assert sg.phone_event(load) is None
    for target in ("memory", "cpu", "pids", "io", "host-memory", "connection proxy", None):
        warning = {"kind": "resources", "count": 2, "entry": {"kind": "resources", "target": target}}
        assert sg.phone_event(warning) is None, target
    for kind in ("memory", "oom", "usage-limit"):
        assert sg.phone_event({"kind": kind, "count": 1, "entry": {"target": "x"}})[0] == "limits", kind
    assert sg.phone_event({"kind": "firewall", "count": 1, "entry": {"target": "x"}})[0] == "safeguards"
    sent, shown = [], []

    class Approvals:
        @staticmethod
        def phone(*args, **kwargs):
            sent.append(args)

        @staticmethod
        def desktop_notification(title, text, urgency="normal"):
            shown.append(title)
    sg.desktop_sender(Approvals)({**load, "level": "warning", "title": "resource warning", "text": "t"})
    assert sent == [] and shown == ["resource warning"]  # (the desktop and the app still show it)


def test_a_kept_starts_warning_suggests_keep_for_its_later_starts_too():
    """0.2.92 (user 2026-12-31): the raise command of a kept start keeps the new limit for its later starts too
    (limits ... --keep); a run without a kept start (keep False, the default) gets the command without it."""
    watch = lw.LoadWatch("claude-1", "web", keep=True)
    [warning] = fed(watch, samples(0, 60, mem=int(7.2 * GIB), mem_lim=8 * GIB))[0]
    assert warning["argv"] == ["limits", "claude-1", "--memory", "12g", "--keep"]
    assert "sandbox-ai limits claude-1 --memory 12g --keep (--keep: its later starts too" in warning["advice"]
    [plain] = fed(lw.LoadWatch("claude-1", "web"), samples(0, 60, mem=int(7.2 * GIB), mem_lim=8 * GIB))[0]
    assert plain["argv"] == ["limits", "claude-1", "--memory", "12g"] and "--keep" not in plain["advice"]
    # the summary the list, the app and the web read carries it as it is
    [entry] = lw.summary({"warnings": [warning]})
    assert entry["argv"][-1] == "--keep"
