"""sandbox-ai stats usage as a human reads it (cli-tables review 2026-12-30, slice D): a heading, then a grid per part
- the groups (the numbers right-aligned, the project last, ~ for your HOME), the top consumers, the idle runs, the
warnings (yellow), the host's figures as fields - before: one sentence of ~300 characters per group."""
import importlib.util
import json
import os
from pathlib import Path
import time

import pytest

from cli_render_helpers import coloured, plain, terminal, widest

ROOT = Path(__file__).resolve().parents[1]
GIB = 1 << 30


def load():
    spec = importlib.util.spec_from_file_location("sandbox_monitor_cli_tables", ROOT / "sandbox" / "monitor.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_run(folder, run, header, samples):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"monitor-20261117-100000-{run}.jsonl"
    path.write_text("\n".join([json.dumps({"header": 1, "run": run, "interval": 10, **header})]
                              + [json.dumps(sample) for sample in samples]) + "\n")
    last = max(sample["t"] for sample in samples)
    os.utime(path, (last, last))


@pytest.fixture
def series(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    now = time.time()
    logs = tmp_path / "state" / "sandbox-ai" / "logs"
    write_run(logs / "web-1", "claude-aaa", {"name": "web", "agent": "claude", "workspace": str(tmp_path / "home" / "web")},
              [{"t": now - 3000 + i * 10, "dt": 10, "cpu": 2.0, "mem": 2 * GIB, "rd": 1000, "wr": 2000, "rx": 10,
                "tx": 20, "pids": 50} for i in range(100)]
              + [{"event": "warning", "t": now - 100, "kind": "memory", "text": "the memory is near its limit",
                  "advice": "raise --memory"}])
    write_run(logs / "api-2", "codex-bbb", {"name": "api", "agent": "codex", "workspace": "/p/api"},
              [{"t": now - 2400 + i * 60, "dt": 60, "cpu": 0.001, "mem": 3 * GIB} for i in range(40)])
    return now


@pytest.mark.parametrize("colour", [False, True])
def test_stats_usage_is_a_heading_and_grids(series, monkeypatch, colour):
    terminal(monkeypatch, colour, columns=100)
    said = []
    load().stats_main(["usage", "--since", "2h"], out=said.append)
    text = "\n".join(said)
    lines = [plain(line) for line in text.splitlines()]
    assert lines[0].startswith("usage since ") and lines[0].endswith("2h, by project")
    assert lines[1].split() == ["RUNS", "CPU-H", "CPUS", "avg/max", "GiB", "avg/max", "DISK", "read/written", "NET",
                                "in/out", "WARN", "PROJECT"]
    web = next(line for line in lines if line.endswith("  ~/web"))
    api = next(line for line in lines if line.endswith("  /p/api"))
    assert web.split()[:2] == ["1", "0.56"] and web.index("0.56") + 4 == api.index("0.00") + 4  # right-aligned
    for heading in ("top consumers (CPU)", "idle while holding memory", "warnings"):
        assert heading in lines
    warning = lines[lines.index("warnings") + 2]
    assert warning.split()[2:] == ["web", "the", "memory", "is", "near", "its", "limit", "-", "raise", "--memory"]
    assert widest(lines) <= 100
    if colour:
        assert coloured(text, "33", "the memory is near its limit")
    else:
        assert "\x1b" not in text


def test_nothing_recorded_is_one_line(tmp_path, monkeypatch):
    terminal(monkeypatch, False)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    said = []
    load().stats_main(["usage"], out=said.append)
    assert said[0].splitlines()[1:] == ["  nothing recorded in this window"]
