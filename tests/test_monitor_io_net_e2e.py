"""End to end through the real ./sandbox-ai: a run whose `podman stats` speaks Podman 5 and later (the network per
interface, as the Mac's podman machine prints it) with a service beside the agent in its pod - `top` and `stats usage`
show its network once, at the rate it had, never 0 bytes; a run whose `podman stats` has no network figures says
"not measured" (the user 2026-12-31: disk IO and network shown as 0 bytes)."""
import json
import time

from live_fakes import Host

GIB = 1 << 30


def run_and_look(tmp_path, row, members="agent"):
    host = Host(tmp_path / "host")
    host.add_image("localhost/claude-sandbox:latest")
    stats = tmp_path / "stats.json"
    stats.write_text(json.dumps({"CPUNano": 500_000_000, "MemUsage": GIB, "MemLimit": 8 * GIB, "PIDs": 4, **row}))
    env = {"FAKE_PODMAN_RUN": "0:9", "FAKE_PODMAN_STATS": str(stats), "FAKE_PODMAN_STATS_MEMBERS": members,
           "SANDBOX_AI_MONITOR_INTERVAL": "1"}
    process = host.popen("claude", "--no-tmux", env=env)
    live, table = None, None
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and process.poll() is None:
            shown = host.run("top", "--json", "--no-measure", env=env)
            assert shown.returncode == 0, shown.stderr
            live = next((r for r in json.loads(shown.stdout)["runs"] if r["sample"].get("cpu") is not None), None)
            if live is not None:
                table = host.run("top", "--no-measure", env=env).stdout
                break
            time.sleep(0.5)
    finally:
        out, err = process.communicate(timeout=120)
    assert process.returncode == 0, err
    assert live is not None, "top never showed the run's sample"
    usage = host.run("stats", "usage", "--since", "1h", "--json")
    assert usage.returncode == 0, usage.stderr
    text = host.run("stats", "usage", "--since", "1h")
    return live, table, json.loads(usage.stdout), text.stdout


def test_podman_5_network_of_a_pod_with_a_service_is_shown_once(tmp_path):
    network = {"Network": {"eth0": {"RxBytes": 1000, "TxBytes": 500, "RxPackets": 1, "TxPackets": 1}},
               "BlockInput": 0, "BlockOutput": 2000}
    live, table, usage, text = run_and_look(tmp_path, network, members="agent,service-db")
    s = live["sample"]
    assert 800 <= s["rx"] <= 1200 and 400 <= s["tx"] <= 600, s  # (summed over the pod's two containers: 2000)
    assert 3200 <= s["wr"] <= 4800, s  # (each container's own disk: summed)
    assert not live.get("unmeasured")
    assert "not measured" not in table
    [run] = usage["runs"]
    assert run["net_measured"] and run["io_measured"]
    assert 800 * run["seconds"] <= run["received"] <= 1200 * run["seconds"] + 1000
    assert "not measured" not in text


def test_podman_stats_without_network_figures_says_not_measured(tmp_path):
    live, table, usage, text = run_and_look(tmp_path, {"BlockInput": 100, "BlockOutput": 100})
    assert "rx" not in live["sample"] and live["unmeasured"]["net"].startswith("not measured")
    assert "not measured" in table and "podman stats gives no network figures" in table
    [run] = usage["runs"]
    assert run["net_measured"] is False and run["io_measured"] is True
    assert "not measured" in text
