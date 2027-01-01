"""End to end (0.2.92, user 2026-12-31: limits kept across restarts): the real ./sandbox-ai, Podman faked (its sandbox
runs a while; `podman stats` says it works at its limits). A kept start's load warning suggests `limits RUN --memory
12g --keep`; a --no-keep start's suggests it without --keep, and `limits RUN --memory 12g --keep` there says in one
line that it has nothing to keep them in - nothing changed, no traceback. A limit that could not be set is never kept
in the session's saved options. (Setting a cgroup's limits needs a real sandbox: tests/test_limits_keep_092.py.)"""
import json
from pathlib import Path
import time

from live_fakes import Host

GIB = 1 << 30


def running(host, env, process, load=False):
    """The list entry of the run once it runs (LOAD: once it carries its memory warning too)."""
    entry, deadline = None, time.monotonic() + 90
    while time.monotonic() < deadline and process.poll() is None:
        shown = host.run("list", "--json", env=env)
        assert shown.returncode == 0, shown.stderr
        entry = next((e for e in json.loads(shown.stdout) if e.get("kind") != "mcp" and e.get("run")
                      and e.get("state") == "running" and (not load or e.get("load"))), None)
        if entry is not None:
            return entry
        time.sleep(0.5)
    raise AssertionError(f"the run never showed up{' with its load' if load else ''}")


def start(host, tmp_path, *options):
    stats = tmp_path / "stats.json"
    stats.write_text(json.dumps({"CPUNano": 100_000_000, "MemUsage": 7 * GIB, "MemLimit": 8 * GIB,
                                 "NetInput": 0, "NetOutput": 0, "BlockInput": 0, "BlockOutput": 0, "PIDs": 5}))
    env = {"FAKE_PODMAN_RUN": "0:20", "FAKE_PODMAN_STATS": str(stats), "SANDBOX_AI_MONITOR_INTERVAL": "1",
           "SANDBOX_AI_LOAD_WINDOW": "6"}
    return env, host.popen("claude", "--no-tmux", *options, env=env)


def test_a_no_keep_start_has_nothing_to_keep_limits_in(tmp_path):
    host = Host(tmp_path / "host")
    host.add_image("localhost/claude-sandbox:latest")
    env, process = start(host, tmp_path, "--no-keep")
    try:
        entry = running(host, env, process, load=True)
        [memory] = [item for item in entry["load"] if item["resource"] == "memory"]
        assert memory["argv"] == ["limits", entry["run"], "--memory", "12g"]  # (nothing kept: no --keep)
        said = host.run("limits", entry["run"], "--memory", "12g", "--keep", env=env)
        assert said.returncode == 1
        assert said.stderr.startswith("sandbox-ai limits: --keep: nothing to keep them in: "), said.stderr
        assert len(said.stderr.strip().splitlines()) == 1 and "Traceback" not in said.stderr
        alone = host.run("limits", entry["run"], "--keep", env=env)
        assert alone.returncode == 2 and "--keep goes with --memory" in alone.stderr
    finally:
        _, err = process.communicate(timeout=120)
    assert process.returncode == 0, err


def test_a_kept_start_suggests_keep_and_keeps_nothing_it_could_not_set(tmp_path):
    host = Host(tmp_path / "host")
    host.add_image("localhost/claude-sandbox:latest")
    env, process = start(host, tmp_path)
    try:
        entry = running(host, env, process, load=True)
        [memory] = [item for item in entry["load"] if item["resource"] == "memory"]
        assert memory["argv"] == ["limits", entry["run"], "--memory", "12g", "--keep"]
        assert "--keep: its later starts too" in memory["advice"]
        [saved] = list((Path(host.home) / ".local/state/sandbox-ai/sessions").glob("*/session.json"))
        before = json.loads(saved.read_text())["options"]
        # (the faked sandbox has no cgroup: the change is refused - and then nothing is kept for its later starts)
        said = host.run("limits", entry["run"], "--memory", "12g", "--keep", env=env)
        assert said.returncode == 1 and "Traceback" not in said.stderr, said.stderr
        assert "kept for its later starts" not in said.stdout
        assert json.loads(saved.read_text())["options"] == before
        shown = host.run("limits", "--help", env=env)
        assert shown.returncode == 0 and "--keep" in shown.stdout and "later starts" in shown.stdout
    finally:
        _, err = process.communicate(timeout=120)
    assert process.returncode == 0, err
