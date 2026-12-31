"""sandbox-ai usage and top as a human reads them (cli-tables review 2026-12-30): usage's fields aligned, its top
processes a table with the numbers right-aligned and the names of the sandbox's processes escaped; top a table that fits
the terminal (the numbers right-aligned, the warnings last), its run and project names escaped. Colour only when it is
on; the JSON as it was."""
import importlib.util
import json
from pathlib import Path

import pytest

from cli_render_helpers import coloured, plain, terminal, widest

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(f"sandbox_{name}_cli_tables", ROOT / f"sandbox/{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


u = load("usage")
m = load("monitor")
GIB = 1 << 30


def usage_entry(**extra):
    return {"run": "claude-abc", "name": "web", "source": "cgroup", "orphaned": False,
            "cpu": {"used_cpus": 1.25, "limit_cpus": 4, "host_cpus": 8, "percent": 31.2, "throttled_percent": None},
            "memory": {"used_bytes": 2 * GIB, "limit_bytes": 8 * GIB, "percent": 25.0, "tmpfs_bytes": GIB // 2},
            "pids": {"current": 12, "limit": 4096, "percent": 0.3}, "warnings": ["memory"],
            "top": [{"pid": 4242, "cpu_percent": 87.5, "rss_bytes": GIB, "threads": 12, "name": "node\x1b[2J"},
                    {"pid": 7, "cpu_percent": 0.5, "rss_bytes": 10 << 20, "threads": 1, "name": "bash"}],
            "caps": {}, **extra}


@pytest.mark.parametrize("colour", [False, True])
def test_usage_fields_aligned_and_its_processes_a_table(monkeypatch, colour):
    terminal(monkeypatch, colour)
    monkeypatch.setitem(u._modules, "net", type("Net", (), {
        "running": staticmethod(lambda: {"claude-abc": {"run": "claude-abc"}}),
        "orphaned_runs": staticmethod(lambda: {}), "NotRunning": type("NotRunning", (ValueError,), {}),
        "choose": staticmethod(lambda runs, name, **k: runs["claude-abc"])}))
    monkeypatch.setattr(u, "measure", lambda records, *a, **k: [usage_entry()])
    out = []
    assert u.main([], out=out.append, sleep=lambda s: None) == 0
    text = "\n".join(out)
    lines = plain(text).split("\n")
    assert "\x1b[2J" not in text and "node\\x1b[2J" in plain(text), "a process name of the sandbox is escaped"
    assert "  memory     2.0 GiB of 8.0 GiB" in plain(text)  # (as before: the keys aligned)
    header = next(line for line in lines if "PID" in line)
    assert header.split() == ["PID", "CPU", "MEMORY", "THREADS", "NAME"]
    row = next(line for line in lines if "4242" in line)
    assert row.index("4242") + 4 == header.index("PID") + 3, "numbers right-aligned under their header"
    assert "10.0 MiB" in next(line for line in lines if " bash" in line), "a size in the unit that suits it"
    assert widest(out) <= 100
    out = []
    monkeypatch.setattr(u, "measure", lambda records, *a, **k: [usage_entry()])
    assert u.main(["--json"], out=out.append, sleep=lambda s: None) == 0 and "\x1b" not in out[0]
    assert json.loads(out[0])["top"][0]["name"] == "node\x1b[2J", "--json as it was"
    out = text.split("\n")
    if colour:
        assert coloured(text, "33", "warning: memory is nearly full")
        assert next(line for line in out if "PID" in line).lstrip(" ").startswith("\x1b[1m")
    else:
        assert "\x1b" not in text


def top_rows():
    sample = {"cpu": 1.5, "cpu_pct": 37.5, "mem": 3 * GIB, "mem_lim": 8 * GIB, "rd": 1 << 20, "wr": 2 << 20,
              "rx": 3 << 10, "tx": 4 << 10, "pids": 9}
    return [{"name": "a-very-long-run-name-of-a-start\x07", "project": "/home/alice/src/the-project\x1b[1m",
             "agent": "claude", "sample": sample, "warnings": [{"kind": "memory", "advice": "raise --memory to 12g"}]},
            {"name": "git", "parent": "web", "project": "/srv/app", "agent": "codex", "sample": {}, "warnings": []}]


@pytest.mark.parametrize("colour", [False, True])
def test_top_is_a_table_that_fits_the_terminal(monkeypatch, colour):
    terminal(monkeypatch, colour, columns=120)
    host = {"sample": {"cpu_pct": 20, "cpus": 8, "load1": 1.5, "mem_total": 16 * GIB, "mem_avail": 9 * GIB}}
    text = m.top_table(top_rows(), host)
    lines = plain(text).split("\n")
    assert lines[0].startswith("host: CPU 20 %")
    assert lines[1].split()[:3] == ["RUN", "PROJECT", "AGENT"] and lines[1].split()[-1] == "WARNINGS"
    assert "\x07" not in text and "the-project\x1b" not in text, "names of the sandbox escaped"
    assert lines[2].startswith("a-very-long-run-name-") and "a-very-long-run-name-of-a-start" not in lines[2], \
        "a long run name cut to 22 with an ellipsis (the line of its advice names it whole)"
    assert lines[3].startswith("git <web")
    assert widest([text]) <= 120, text
    assert "raise --memory to 12g" in text
    if colour:
        assert coloured(text, "33", "memory")
    else:
        assert "\x1b" not in text
