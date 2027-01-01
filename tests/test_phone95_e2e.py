"""End to end (user 2026-12-31: "the phone only at 95 %"): the real ./sandbox-ai starts a run (Podman faked: its
sandbox runs a while, `podman stats` says the memory it uses), the load window shortened for the test. A run at
91 % of its memory gets the 90 % memory warning (the app, the web, the CLI, the desktop, its safeguard records) but
the phone (a webhook channel of `sandbox-ai notify`, event limits) gets nothing; a run at 96 % gets one phone
message, the 95 % one, once."""
import json
from pathlib import Path
import time

from live_fakes import Host
from test_load_warnings_e2e import Hook

GIB = 1 << 30


def run_at(tmp_path, percent, seconds):
    """Start a run whose `podman stats` says PERCENT of its 8 GiB for SECONDS; (phone events, safeguard records)."""
    host = Host(tmp_path / "host")
    host.add_image("localhost/claude-sandbox:latest")
    hook = Hook()
    try:
        added = host.run("notify", "add", "phone", "--webhook", hook.url, "--events", "limits", "--when", "always",
                         "--rate", "0")
        assert added.returncode == 0, added.stderr
        stats = tmp_path / "stats.json"
        stats.write_text(json.dumps({"CPUNano": 100_000_000, "MemUsage": int(8 * GIB * percent / 100),
                                     "MemLimit": 8 * GIB, "NetInput": 0, "NetOutput": 0, "BlockInput": 0,
                                     "BlockOutput": 0, "PIDs": 5}))
        env = {"FAKE_PODMAN_RUN": f"0:{seconds}", "FAKE_PODMAN_STATS": str(stats), "SANDBOX_AI_MONITOR_INTERVAL": "1",
               "SANDBOX_AI_LOAD_WINDOW": "6"}
        process = host.popen("claude", "--no-tmux", "--memory", "8g", env=env)
        out, err = process.communicate(timeout=150)
        assert process.returncode == 0, err
        time.sleep(2)  # (the phone's sender runs beside the run's end)
        events = [event for body in hook.bodies for event in body["events"]]
    finally:
        hook.close()
    logs = Path(host.home) / ".local/state/sandbox-ai/logs"
    safeguards = [json.loads(line) for path in logs.glob("*/safeguards.jsonl")
                  for line in path.read_text().splitlines()]
    return events, safeguards


def test_a_run_at_91_percent_memory_sends_nothing_to_the_phone(tmp_path):
    events, safeguards = run_at(tmp_path, 91, 14)
    # the 90 % warning is there for the app, the web, the CLI and the desktop ...
    assert any(entry["kind"] == "resources" and entry.get("target") == "memory" for entry in safeguards), safeguards
    # ... but not on the phone
    assert events == [], events


def test_a_run_at_96_percent_memory_sends_the_95_percent_warning_once(tmp_path):
    events, _ = run_at(tmp_path, 96, 18)
    assert [event["event"] for event in events] == ["limits"], events
    assert "memory limit (95 %)" in events[0]["what"], events
