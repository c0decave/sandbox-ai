"""End to end (user 2026-12-30: warnings when a sandbox keeps working at its limits; the phone only at 95 %): the
real ./sandbox-ai starts a run with --cpus 1 (Podman faked: its sandbox runs a while, `podman stats` says 0.98 CPUs
and 7 of 8 GiB), the load window shortened for the test (SANDBOX_AI_LOAD_WINDOW). While it runs `list --json`
carries its load (memory at 87 %: a warning; CPU at 98 %: critical), `list` marks it with the command that raises
the limit, `top` shows the warnings; the phone (a webhook channel of `sandbox-ai notify`, event limits) gets the CPU
one alone - the memory one at 87 % never goes there, and the 95 % one goes once. Afterwards the run's safeguard
records and activity hold the warnings and `stats usage` says how long it worked at its limits."""
import http.server
import json
from pathlib import Path
import threading
import time

from live_fakes import Host

GIB = 1 << 30


class Hook:
    """A webhook that keeps every request's JSON body."""

    def __init__(self):
        self.bodies = []
        hook = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                hook.bodies.append(json.loads(self.rfile.read(length) or b"{}"))
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *args):
                pass
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/in"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def test_a_run_at_its_limits_is_warned_listed_phoned_at_95_percent_and_summed_up(tmp_path):
    host = Host(tmp_path / "host")
    host.add_image("localhost/claude-sandbox:latest")
    hook = Hook()
    try:
        added = host.run("notify", "add", "phone", "--webhook", hook.url, "--events", "limits", "--when", "always",
                         "--rate", "0")
        assert added.returncode == 0, added.stderr
        stats = tmp_path / "stats.json"
        stats.write_text(json.dumps({"CPUNano": 980_000_000, "MemUsage": 7 * GIB, "MemLimit": 8 * GIB,
                                     "NetInput": 0, "NetOutput": 0, "BlockInput": 0, "BlockOutput": 0, "PIDs": 5}))
        env = {"FAKE_PODMAN_RUN": "0:24", "FAKE_PODMAN_STATS": str(stats), "SANDBOX_AI_MONITOR_INTERVAL": "1",
               "SANDBOX_AI_LOAD_WINDOW": "6"}
        process = host.popen("claude", "--no-tmux", "--cpus", "1", env=env)
        try:
            entry, deadline = None, time.monotonic() + 90
            while time.monotonic() < deadline and process.poll() is None:
                shown = host.run("list", "--json", env=env)
                assert shown.returncode == 0, shown.stderr
                entry = next((e for e in json.loads(shown.stdout) if e.get("kind") != "mcp" and e.get("load")), None)
                if entry is not None and len(entry["load"]) == 2:
                    break
                time.sleep(0.5)
            assert entry is not None, "list --json never carried the run's load"
            load = {item["resource"]: item for item in entry["load"]}
            assert set(load) == {"memory", "cpu"}, entry["load"]
            assert load["memory"]["level"] == "warning" and load["memory"]["percent"] == 87.5
            # (a kept start - a task kept by default: its later starts get the new limit too, limits --keep)
            assert load["memory"]["argv"] == ["limits", entry["run"], "--memory", "12g", "--keep"]
            assert load["cpu"]["level"] == "critical" and load["cpu"]["percent"] >= 95
            assert load["cpu"]["argv"][:3] == ["limits", entry["run"], "--cpus"]
            table = host.run("list", env={**env, "NO_COLOR": "1", "COLUMNS": "160"})
            assert table.returncode == 0 and "running, at limit" in table.stdout, table.stdout
            assert f"works at {load['cpu']['percent']:.0f} % of its CPU limit" in table.stdout, table.stdout
            assert "sandbox-ai limits " in table.stdout and " --cpus " in table.stdout
            top = host.run("top", "--json", "--no-measure", env=env)
            [row] = [r for r in json.loads(top.stdout)["runs"] if r["run"] == entry["run"]]
            assert {w["kind"] for w in row["warnings"]} >= {"load-memory", "load-cpu-95"}
        finally:
            out, err = process.communicate(timeout=120)
        assert process.returncode == 0, err
        # the phone: the CPU at 95 % alone, once
        until = time.monotonic() + 10
        while not hook.bodies and time.monotonic() < until:
            time.sleep(0.2)
        events = [event for body in hook.bodies for event in body["events"]]
        assert [event["event"] for event in events] == ["limits"], hook.bodies
        assert "CPU limit (95 %)" in events[0]["what"], events
    finally:
        hook.close()
    logs = Path(host.home) / ".local/state/sandbox-ai/logs"
    safeguards = [json.loads(line) for line in next(logs.glob("*/safeguards.jsonl")).read_text().splitlines()]
    targets = {entry.get("target") for entry in safeguards if entry["kind"] == "resources"}
    assert {"load-memory", "load-cpu"} <= targets and "load-cpu-95" not in targets
    activity = [json.loads(line) for line in next(logs.glob("*/activity.jsonl")).read_text().splitlines()]
    warned = {entry["details"]["warning"] for entry in activity if entry["kind"] == "resources"}
    assert {"load-memory", "load-cpu", "load-cpu-95"} <= warned
    done = host.run("stats", "usage", "--since", "1h", "--json")
    [run] = json.loads(done.stdout)["runs"]
    assert run["at_limit"]["cpu"] > 0 and run["at_limit"]["memory"] > 0 and run["at_limit"]["swap"] == 0
    text = host.run("stats", "usage", "--since", "1h", env={"NO_COLOR": "1"})
    assert "at the limit" in text.stdout and "CPU " in text.stdout


def test_a_run_at_its_limits_on_another_host_is_warned_there_and_seen_from_here(tmp_path):
    """Remote parity: the run works at its limits on ct1; from here `top --host ct1`, the list the app and the web
    read from ct1 (`hosts run ct1 -- list --json`) and `stats usage --host ct1` show the same warnings and time."""
    here, there = Host(tmp_path / "here"), Host(tmp_path / "there")
    there.add_image("localhost/claude-sandbox:latest")
    here.route_ssh("user@192.0.2.9", there)
    assert here.run("hosts", "add", "ct1", "user@192.0.2.9").returncode == 0
    stats = tmp_path / "stats.json"
    stats.write_text(json.dumps({"CPUNano": 980_000_000, "MemUsage": 7 * GIB, "MemLimit": 8 * GIB,
                                 "NetInput": 0, "NetOutput": 0, "BlockInput": 0, "BlockOutput": 0, "PIDs": 5}))
    env = {"FAKE_PODMAN_RUN": "0:20", "FAKE_PODMAN_STATS": str(stats), "SANDBOX_AI_MONITOR_INTERVAL": "1",
           "SANDBOX_AI_LOAD_WINDOW": "6"}
    there.env.update(env)
    process = there.popen("claude", "--no-tmux", "--cpus", "1")
    try:
        entry, deadline = None, time.monotonic() + 90
        while time.monotonic() < deadline and process.poll() is None:
            shown = here.run("hosts", "run", "ct1", "--", "list", "--json")
            assert shown.returncode == 0, shown.stderr
            entry = next((e for e in json.loads(shown.stdout) if e.get("kind") != "mcp" and e.get("load")), None)
            if entry is not None and len(entry["load"]) == 2:
                break
            time.sleep(0.5)
        assert entry is not None, "the list from ct1 never carried the run's load"
        assert {item["resource"]: item["level"] for item in entry["load"]} == {"memory": "warning",
                                                                               "cpu": "critical"}
        top = here.run("top", "--host", "ct1", "--json", "--no-measure")
        assert top.returncode == 0, top.stderr
        [row] = [r for r in json.loads(top.stdout)["runs"] if r["run"] == entry["run"]]
        assert {w["kind"] for w in row["warnings"]} >= {"load-memory", "load-cpu-95"}
    finally:
        out, err = process.communicate(timeout=120)
    assert process.returncode == 0, err
    done = here.run("stats", "usage", "--host", "ct1", "--since", "1h", "--json")
    assert done.returncode == 0, done.stderr
    [run] = json.loads(done.stdout)["runs"]
    assert run["at_limit"]["cpu"] > 0 and run["at_limit"]["memory"] > 0
