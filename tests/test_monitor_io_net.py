"""The system monitor's disk IO and network (the user 2026-12-31: "shows disk IO and network as 0 bytes - that cannot be
right"): what each backend really gives, counted once, and "not measured" with its reason where nothing was measured -
never 0 bytes for a figure nobody measured.

Proven causes (each case below fails on 0.2.91):
- `podman stats` of Podman 5 and later (the Mac's podman machine, --podman-url, a Linux host whose cgroup is not
  seen) gives the network as a map per interface ("Network": {"eth0": {"RxBytes", "TxBytes"}}), not as NetInput /
  NetOutput: read as 0 bytes. Every container of a pod shares the pod's network namespace and reports the same bytes:
  summed, an agent with a service counted twice.
- systemd gives a user's services the cpu, memory and pids controllers only (user@.service: Delegate=pids memory cpu):
  no io.stat in the run's cgroup, no disk figure, and the history summed that as 0 bytes.
- Bubblewrap's process the launcher knows (the outer bwrap; systemd-run --scope execs it) stays in the host's network
  namespace: its network was never measured.
"""
import importlib.util
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_monitor_io_net_test", ROOT / "sandbox/monitor.py")
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)

GIB = 1 << 30
POD_CGROUP = "/user.slice/user@1000.service/user.slice/user-libpod_pod_abc.slice"


def row(name, rx=0, tx=0, read=0, written=0, network="map", cpu=1_000_000_000):
    """One row of `podman stats --format {{json .ContainerStats}}` as Podman 6.1 prints it (seen on the Mac's podman
    machine); NETWORK "old": Podman 4's NetInput/NetOutput, None: no network figures at all."""
    found = {"Name": name, "CPUNano": cpu, "MemUsage": GIB, "MemLimit": 8 * GIB, "BlockInput": read,
             "BlockOutput": written, "PIDs": 3}
    if network == "map":
        found["Network"] = {"enp0s1": {"RxBytes": rx, "RxDropped": 0, "RxErrors": 0, "RxPackets": 4, "TxBytes": tx,
                                       "TxDropped": 0, "TxErrors": 0, "TxPackets": 1}}
    elif network == "old":
        found.update(NetInput=rx, NetOutput=tx)
    return found


def lines(*rows):
    return "\n".join(json.dumps(entry) for entry in rows)


# --- podman stats (macOS, --podman-url, a cgroup not seen) ------------------------------------------------------

def test_podman_5_network_map_is_counted():
    found = m.stats_counters(lines(row("agent-r1-agent", rx=8_816_400, tx=109_195)), "agent-r1-")
    assert found["rx_bytes"] == 8_816_400 and found["tx_bytes"] == 109_195
    # lo is no traffic of the sandbox's (Podman lists only the pod's own interfaces; a lo is left out all the same)
    data = row("agent-r1-agent", rx=100, tx=50)
    data["Network"]["lo"] = {"RxBytes": 10 ** 9, "TxBytes": 10 ** 9}
    assert m.stats_counters(lines(data), "agent-r1-")["rx_bytes"] == 100


def test_the_pods_containers_share_one_network_counted_once():
    # The agent and a service (--service: POD-service-db) in one pod: both report the pod's network namespace.
    text = lines(row("agent-r1-agent", rx=5000, tx=700, written=4096),
                 row("agent-r1-service-db", rx=5000, tx=700, written=1024),
                 row("0123456789ab-infra", rx=5000, tx=700))
    found = m.stats_counters(text, "agent-r1-")
    assert found["rx_bytes"] == 5000 and found["tx_bytes"] == 700
    assert found["wbytes"] == 5120  # (each container's own disk: summed)
    old = m.stats_counters(lines(row("agent-r1-agent", 300, 30, network="old"),
                                 row("agent-r1-service-db", 300, 30, network="old")), "agent-r1-")
    assert old["rx_bytes"] == 300 and old["tx_bytes"] == 30


def test_podman_stats_without_network_figures_is_not_measured():
    found = m.stats_counters(lines(row("agent-r1-agent", network=None)), "agent-r1-")
    assert "rx_bytes" not in found and "tx_bytes" not in found
    assert found["why"]["net"]
    s = m.sample({**found, "time": 0.0}, {**found, "time": 10.0})
    assert "rx" not in s and "tx" not in s


# --- the cgroup (Podman and Bubblewrap on Linux) -------------------------------------------------------------------

def cgroup(root, procs=(4242, 4243), io=None):
    """A pod's cgroup as a user's systemd gives it by default: cpu, memory, pids - no io controller, no io.stat."""
    top = root / POD_CGROUP.lstrip("/")
    leaf = top / "libpod-0123.scope" / "container"
    leaf.mkdir(parents=True, exist_ok=True)
    (top / "cgroup.controllers").write_text("cpu memory pids\n")
    (top / "memory.current").write_text(f"{GIB}\n")
    (top / "cpu.stat").write_text("usage_usec 100\nnr_periods 0\nnr_throttled 0\n")
    (top / "cgroup.procs").write_text("")
    (leaf / "cgroup.procs").write_text("".join(f"{pid}\n" for pid in procs))
    if io is not None:
        (top / "io.stat").write_text(io)
    return top, leaf


def process(proc, pid, netns="net:[7]", read=None, written=None, rx=1000, tx=500, parent=1):
    folder = proc / str(pid)
    (folder / "net").mkdir(parents=True, exist_ok=True)
    (folder / "ns").mkdir(exist_ok=True)
    (folder / "stat").write_text(f"{pid} (x) S {parent} 1 1 0 -1 0 0 0 0 0 1 1 0 0 20 0 1 0 1 0 0\n")
    (folder / "cgroup").write_text(f"0::{POD_CGROUP}/libpod-0123.scope/container\n")
    (folder / "net" / "dev").write_text(
        "Inter-|   Receive |  Transmit\n face |bytes packets errs drop fifo frame compressed multicast|bytes\n"
        "    lo: 99999 1 0 0 0 0 0 0 99999 1 0 0 0 0 0 0\n"
        f"  tap0: {rx} 10 0 0 0 0 0 0 {tx} 5 0 0 0 0 0 0\n")
    link = folder / "ns" / "net"
    if not link.is_symlink():
        link.symlink_to(netns)
    if read is not None:
        (folder / "io").write_text(f"rchar: 999999\nwchar: 999999\nsyscr: 1\nsyscw: 1\nread_bytes: {read}\n"
                                   f"write_bytes: {written}\ncancelled_write_bytes: 0\n")
    return proc


def test_a_cgroup_without_the_io_controller_measures_disk_by_its_processes(tmp_path):
    top, leaf = cgroup(tmp_path / "cg")
    proc = tmp_path / "proc"
    process(proc, 4242, read=4096, written=8192)
    process(proc, 4243, read=1000, written=0)
    found = m.cgroup_counters(top, leaf, 4242, proc, clock=lambda: 1.0, own_netns="net:[1]")
    assert found["rbytes"] == 5096 and found["wbytes"] == 8192  # read_bytes / write_bytes: storage, not rchar
    assert "io" not in found.get("why", {})
    # io.stat where it is: that one (the kernel's own count for the cgroup)
    top, leaf = cgroup(tmp_path / "cg2", io="8:0 rbytes=10 wbytes=20 rios=1 wios=1\n")
    assert m.cgroup_counters(top, leaf, 4242, proc, own_netns="net:[1]")["wbytes"] == 20


def test_a_cgroup_without_io_and_unreadable_processes_says_not_measured(tmp_path):
    top, leaf = cgroup(tmp_path / "cg")
    proc = tmp_path / "proc"
    process(proc, 4242)
    process(proc, 4243)
    found = m.cgroup_counters(top, leaf, 4242, proc, own_netns="net:[1]")
    assert "rbytes" not in found and "wbytes" not in found
    assert "io controller" in found["why"]["io"] and "Delegate" in found["why"]["io"]


def test_an_anchor_in_the_hosts_network_namespace_uses_the_sandboxs_own(tmp_path):
    # Bubblewrap: the launcher knows the outer bwrap (in the host's namespace); the sandbox's processes are in their own.
    top, leaf = cgroup(tmp_path / "cg", procs=(500, 501, 502))
    proc = tmp_path / "proc"
    process(proc, 500, netns="net:[1]", rx=10 ** 12, tx=10 ** 12, read=0, written=0)
    process(proc, 501, netns="net:[9]", rx=3000, tx=2000, read=0, written=0, parent=500)
    process(proc, 502, netns="net:[9]", rx=3000, tx=2000, read=0, written=0, parent=501)
    found = m.cgroup_counters(top, leaf, 500, proc, own_netns="net:[1]")
    assert found["rx_bytes"] == 3000 and found["tx_bytes"] == 2000
    tree = m.tree_counters(500, proc, own_netns="net:[1]")
    assert tree["rx_bytes"] == 3000 and tree["tx_bytes"] == 2000
    # Only the host's namespace: not measured (never the host's whole traffic), with the reason.
    process(proc, 501, netns="net:[1]")
    process(proc, 502, netns="net:[1]")
    alone = tmp_path / "alone"
    for pid, parent in ((600, 1), (601, 600)):
        process(alone, pid, netns="net:[1]", read=0, written=0, parent=parent)
    found = m.tree_counters(600, alone, own_netns="net:[1]")
    assert "rx_bytes" not in found and "network namespace" in found["why"]["net"]


# --- what is shown ---------------------------------------------------------------------------------------------------

class Clock:
    def __init__(self, now=1_800_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


def test_not_measured_is_said_live_in_top_and_never_shown_as_0_bytes(tmp_path):
    clock = Clock()
    counters = {"time": 0.0, "source": "cgroup", "mem": GIB, "cpu_usec": 0,
                "why": {"io": "not measured: no io controller (systemd: Delegate=io)"}}

    def read():
        counters.update(time=clock(), cpu_usec=counters["cpu_usec"] + 1_000_000)
        return dict(counters)
    recorder = m.Recorder({"run": "claude-abc", "name": "web", "agent": "claude", "kind": "agent"}, read,
                          tmp_path / "logs", interval=10, root=tmp_path / "monitor", clock=clock)
    for _ in range(3):
        clock.now += 10
        recorder.tick()
    live = m.live_record("claude-abc", tmp_path / "monitor", now=clock.now)
    assert live["unmeasured"] == {"io": "not measured: no io controller (systemd: Delegate=io)"}
    assert all(point[3] is None for point in live["spark"])  # (its spark: no 0 for the disk)
    rows, _ = m.top_rows([{"run": "claude-abc", "name": "web"}], root=tmp_path / "monitor", now=clock.now,
                         measure=False)
    assert rows[0]["unmeasured"]["io"].startswith("not measured")
    text = m.top_table(rows, None)
    assert "not measured" in text and "0 B/0 B" not in text
    recorder.stop()
    files = m.series_files([tmp_path / "logs"])["claude-abc"]
    _, samples, _ = m.read_run(files, 0, "monitor")
    found = m.summarise(samples, 10)
    assert found["io_measured"] is False and found["net_measured"] is False
    assert m.downsample(samples)[-1][3] is None


def test_stats_usage_says_not_measured_instead_of_0_bytes(tmp_path):
    logs = tmp_path / "logs"
    series = m.Series(logs, "claude-abc", {"run": "claude-abc", "name": "web", "workspace": "/w/p"}, 10)
    now = int(time.time())
    for index in range(6):  # CPU and memory, no disk IO (no io controller), network measured
        series.write({"t": now - 60 + index * 10, "dt": 10.0, "cpu": 0.5, "mem": GIB, "rx": 1000, "tx": 100})
    series.close()
    data = m.usage("1h", now=now, folders=[logs], host_root=tmp_path / "none")
    [run] = data["runs"]
    assert run["io_measured"] is False and run["net_measured"] is True and run["received"] > 0
    [group] = data["groups"]
    assert group["io_measured"] is False and group["net_measured"] is True
    text = m.usage_text(data)
    assert "not measured" in text and "0 B/0 B" not in text
    assert m.merge_series([[[1, 0.5, 1, None, 10]], [[1, 0.5, 1, None, 5]]]) == [[1, 1.0, 2, None, 15]]
