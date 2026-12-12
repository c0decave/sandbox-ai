"""`sandbox-ai activity RUN` for a run that has ended and logged outside the default folders: its log folder is in the
record `sandbox-ai canaries list` keeps, and the run's timeline is read from there."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


activity = load("sandbox_activity_ended_test", ROOT / "sandbox/activity.py")
canary = load("sandbox_canary_ended_test", ROOT / "sandbox/canary.py")


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return tmp_path


def timeline(directory, run, summary="did something"):
    directory.mkdir(parents=True, exist_ok=True)
    record = {"v": 1, "time": "2026-12-01T10:00:00.000Z", "run": run, "session": None, "agent": "claude",
              "kind": "prompt", "summary": summary, "details": {}, "source": "claude", "id": "p1"}
    (directory / "activity.jsonl").write_text(json.dumps(record) + "\n")


def keep(run, log_dir, status="ended", agent="claude"):
    canary.write_json(canary.run_state(run), {"run": run, "status": status, "started": "2026-12-01T10:00:00Z",
                                             "agent": agent, "log_dir": str(log_dir) if log_dir else None,
                                             "canaries": [{"id": "aws"}]})


def shown(argv):
    out = []
    assert activity.cli(argv, out.append) == 0
    return [json.loads(line) for line in out]


def test_an_ended_run_in_a_folder_of_its_own_is_found_from_its_canary_record(state):
    elsewhere = state / "elsewhere" / "logs"
    timeline(elsewhere, "claude-ended1", "from the folder of its own")
    keep("claude-ended1", elsewhere)
    assert activity.find_run("claude-ended1") == elsewhere
    assert [r["summary"] for r in shown(["claude-ended1", "--json"])] == ["from the folder of its own"]


def test_the_default_folders_are_still_searched_without_a_record(state):
    default = state / "state" / "sandbox-ai" / "logs" / "app-1234"
    timeline(default, "claude-old2")
    assert activity.find_run("claude-old2") == default


def test_a_record_pointing_nowhere_leaves_the_run_unfound(state):
    keep("claude-gone3", state / "missing")
    keep("claude-none4", None)
    assert activity.find_run("claude-gone3") is None and activity.find_run("claude-none4") is None
    with pytest.raises(ValueError, match="no activity of a run"):
        activity.locate(activity.parser().parse_args(["claude-gone3"]))


def test_a_record_cannot_name_a_folder_that_is_a_link_or_holds_no_timeline(state):
    real = state / "real"
    timeline(real, "claude-link5")
    (state / "link").symlink_to(real)
    keep("claude-link5", state / "link")
    empty = state / "empty"
    empty.mkdir()
    keep("claude-empty6", empty)
    assert activity.find_run("claude-link5") is None and activity.find_run("claude-empty6") is None


def test_the_run_list_names_the_agent_and_the_log_folder(state, capsys):
    elsewhere = state / "elsewhere"
    keep("claude-ended1", elsewhere)
    out = []
    assert canary.list_runs(out.append, as_json=True) == 0
    entry = json.loads(out[0])[0]
    assert entry["run"] == "claude-ended1" and entry["agent"] == "claude" and entry["log_dir"] == str(elsewhere)
