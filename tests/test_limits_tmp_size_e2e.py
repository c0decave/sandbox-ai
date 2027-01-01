"""End to end (0.2.92): the real ./sandbox-ai, Podman faked (its sandbox runs a while). `limits RUN --tmp-size 6g`
of a running kept start is never ignored: the size of /tmp stays until its restart, and that restart is said with
its command - `resume NAME --restart --tmp-size 6g` - as the block the app and the web UI run. (The cgroup side of
`limits` - crun's leaf below the scope - needs a real sandbox: tests/test_limits_leaf_092.py, and live in podman
machine.)"""
import json
import time

from live_fakes import Host


def test_tmp_size_of_a_running_start_names_the_restart_that_takes_it(tmp_path):
    host = Host(tmp_path / "host")
    host.add_image("localhost/claude-sandbox:latest")
    env = {"FAKE_PODMAN_RUN": "0:15"}
    process = host.popen("claude", "--no-tmux", env=env)
    try:
        entry, deadline = None, time.monotonic() + 90
        while entry is None and time.monotonic() < deadline and process.poll() is None:
            shown = host.run("list", "--json", env=env)
            entry = next((e for e in json.loads(shown.stdout or "[]") if e.get("kind") != "mcp" and e.get("run")
                          and e.get("state") == "running"), None)
            time.sleep(0.3)
        assert entry is not None, "the run never showed up"
        said = host.run("limits", entry["run"], "--tmp-size", "6g", env=env)
        assert said.returncode == 1 and "Traceback" not in said.stderr, said.stderr
        assert said.stderr.startswith("sandbox-ai limits: --tmp-size 6g: a running sandbox keeps its /tmp size "
                                      "until its restart"), said.stderr
        assert f"sandbox-ai resume {entry['name']} --restart --tmp-size 6g" in said.stderr
        bad = host.run("limits", entry["run"], "--tmp-size", "lots", env=env)
        assert bad.returncode == 1 and "expects a size" in bad.stderr
    finally:
        _, err = process.communicate(timeout=120)
    assert process.returncode == 0, err
