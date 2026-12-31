"""sandbox-ai spend as a human reads it (cli-tables review 2026-12-30, slice D): the runs a grid (the counts
right-aligned, the total under a rule), the notes wrapped at the terminal, a run's counts as aligned fields, the price
table a grid per provider (1000, not 1000.0), the limits a table - before: f-string padding, one long sentence."""
import json
import os
from pathlib import Path
import subprocess
import time

import pytest

from cli_render_helpers import coloured, plain, terminal, widest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def home(tmp_path, monkeypatch):
    folder = tmp_path / "state" / "sandbox-ai" / "logs" / "proj-0123456789ab"
    folder.mkdir(parents=True)
    now = time.time()
    (folder / "spend-20261117-100000-run-a.jsonl").write_text("\n".join(json.dumps(r) for r in (
        {"v": 1, "time": now - 100, "event": "run", "run": "run-a", "project": "/home/alice/proj",
         "project_key": "proj-0123456789ab", "agent": "claude", "name": "box",
         "budgets": [{"id": "run", "usd": 5, "used": 0, "label": "budget of this run (--budget)"}]},
        {"v": 1, "time": now - 90, "provider": "anthropic", "model": "claude-sonnet-4-5", "billing": "api",
         "in": 1000, "cached": 5000, "out": 300, "usd": 2.0},
        {"v": 1, "time": now - 80, "provider": "openai", "model": "mystery-1", "billing": "api", "in": 10, "out": 5,
         "usd": None},
        {"v": 1, "time": now - 60, "event": "budget", "budget": "run", "level": 80, "used": 4.2, "usd": 5},
    )) + "\n")
    for key, value in (("XDG_CONFIG_HOME", tmp_path / "cfg"), ("XDG_STATE_HOME", tmp_path / "state"),
                       ("XDG_DATA_HOME", tmp_path / "data"), ("HOME", tmp_path / "home")):
        monkeypatch.setenv(key, str(value))
    (tmp_path / "home").mkdir()
    return tmp_path


def spend(*argv, colour=False, columns=80):
    env = {**os.environ, "COLUMNS": str(columns)}
    env.pop("NO_COLOR", None)
    env.pop("FORCE_COLOR", None)
    env["FORCE_COLOR" if colour else "NO_COLOR"] = "1"
    done = subprocess.run([str(ROOT / "sandbox-ai"), "spend", *argv], capture_output=True, text=True, env=env,
                          timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout


@pytest.mark.parametrize("colour", [False, True])
def test_the_runs_are_a_grid_with_the_total_under_a_rule(home, colour):
    text = spend(colour=colour)
    lines = [plain(line) for line in text.splitlines()]
    assert lines[0].split() == ["RUN", "REQUESTS", "INPUT", "CACHED", "WRITTEN", "OUTPUT", "COST"]
    assert lines[1].split()[:2] == ["run-a", "2"] and lines[2].startswith("---")
    assert lines[3].startswith("total") and lines[1].index(" 2 ") == lines[3].index(" 2 ")  # counts right-aligned
    assert any("no price for mystery-1" in line for line in lines)
    assert widest(lines) <= 80
    if colour:
        assert coloured(text, "33", "note: 1 request(s) of unknown cost")  # a warning, yellow
    else:
        assert "\x1b" not in text


@pytest.mark.parametrize("colour", [False, True])
def test_one_run_is_a_heading_and_aligned_fields(home, colour):
    text = spend("run", "run-a", colour=colour)
    lines = [plain(line) for line in text.splitlines()]
    assert lines[0].startswith("box") and "USD 2.00" in lines[0]
    fields = {line.split()[0]: line.split()[1] for line in lines[1:6]}
    assert fields == {"requests": "2", "input": "1010", "cached": "5000", "written": "0", "output": "305"}
    assert lines[1].index("2") == lines[2].index("1010")
    assert any("84 % of USD 5.00 - budget of this run" in line for line in lines)
    if colour:
        assert coloured(text, "33", "[####")  # 84 %: the bar yellow
    else:
        assert "\x1b" not in text


def test_the_price_table_is_a_grid_per_provider(home):
    spend("prices", "set", "mystery-1", "in=1000", "out=2000")
    lines = spend("prices").splitlines()
    custom = lines.index("custom:")
    assert lines[custom + 1].split() == ["MODEL", "IN", "CACHED", "WRITTEN", "OUT", "LONG", "PROMPTS"]
    assert lines[custom + 2].split() == ["*mystery-1", "1000", "1000", "-", "2000"]
    assert widest(lines) <= 80  # the source's long sentence wraps


def test_the_limits_are_a_table(home):
    project = home / "home" / "proj"
    project.mkdir()
    spend("limit", "set", "--project", str(project), "--day", "10")
    spend("limit", "set", "--all", "--month", "100")
    lines = spend("limit").splitlines()
    assert lines[0].split() == ["USD", "LIMIT", "PROJECT"]
    assert lines[1].split()[0] == "10.00" and "day limit of the project proj" in lines[1]
    assert lines[1].endswith("~/proj") and lines[2].endswith("-")
    assert lines[1].index("10.00") + 5 == lines[2].index("100.00") + 6  # right-aligned


def test_no_limits_is_one_line(home):
    assert spend("limit").splitlines() == ["no limits; set one, e.g.: sandbox-ai spend limit set --project . --day 10"]
