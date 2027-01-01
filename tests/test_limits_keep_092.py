"""sandbox-ai limits RUN ... --keep (user 2026-12-31: "warum haben wir kein --keep bei limits um neue limits auch bei
neustart zu behalten?"): the new limits go into the saved options of the run's kept start as well - as resume NAME
--memory SIZE keeps them -, so its next start, restart and resume use them; --show marks what is kept; a run without a
kept start says it has nothing to keep them in and changes nothing."""
import argparse
import importlib.util
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_devices_limits_keep_tests", ROOT / "sandbox/devices.py")
d = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(d)


@pytest.fixture
def kept(tmp_path, monkeypatch):
    """A running sandbox "mine" of the kept start "web" (session.json with its saved options), its limits set by a
    stand-in (SET: what it was asked), its current limits read from a stand-in (LIVE)."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    starts = d.module("starts")
    sessions = starts.module("sessions")
    work = tmp_path / "work"
    work.mkdir()
    directory = sessions.session_dir("web")
    (directory / "home").mkdir(parents=True)
    data = {"agent": "claude", "options": ["--workspace", str(work), "--memory", "8g", "--allow-host", "a.example"],
            "agent_args": [], "backend": "podman", "workspace": str(work), "cwd": str(work), "keep": True,
            "created": "2026-12-31T00:00:00Z"}
    sessions.save("web", data)
    entry = {"name": "web", "id": "web", "kind": "session", "state": "running", "run": "mine",
             "directory": str(directory)}
    world = argparse.Namespace(entry=entry, sessions=sessions, set=[], live={
        "memory": 8 << 30, "memory_high": None, "cpus": 4.0, "pids": 4096, "swap": None, "swap_used": None})

    def find(name, found=None):
        if world.entry is not None and name in (world.entry["name"], world.entry["id"], world.entry["run"]):
            return world.entry
        raise ValueError(f"nothing named {name} runs or is kept")
    monkeypatch.setattr(starts, "find", find)
    record = {"run": "mine", "start": "web", "backend": "podman", "directory": str(tmp_path / "run")}
    monkeypatch.setattr(d.module("net"), "running", lambda: {"mine": record})

    def set_limits(found, memory=None, cpus=None, pids=None, out=print, swap=None, room=None, **kwargs):
        world.set.append({"memory": memory, "cpus": cpus, "pids": pids, "swap": swap})
        out(f"limits of {found['run']}: set")
        return "systemd"
    monkeypatch.setattr(d, "set_limits", set_limits)
    monkeypatch.setattr(d, "current_limits", lambda record: dict(world.live))
    monkeypatch.setattr(d.module("fixes"), "on_terminal", lambda: False)
    world.options = lambda: sessions.load("web")["options"]
    return world


def test_keep_puts_the_new_limits_into_the_kept_starts_saved_options(kept):
    lines = []
    assert d.main(["mine", "--memory", "12g", "--cpus", "2", "--keep"], out=lines.append, prog="limits") == 0
    assert kept.set == [{"memory": "12g", "cpus": "2", "pids": None, "swap": None}]
    options = kept.options()
    # replaced, not added (one --memory), the rest as it was
    assert options.count("--memory") == 1 and options[options.index("--memory") + 1] == "12g"
    assert options[options.index("--cpus") + 1] == "2" and "a.example" in options
    assert lines[-1] == "kept for its later starts: --memory 12g --cpus 2"  # (one short line)


def test_none_is_kept_as_no_limit_and_swap_and_pids_too(kept):
    """none keeps "no limit" for the later starts (dropping --memory would give them the default 8g again)."""
    assert d.main(["mine", "--memory", "none", "--swap", "0", "--pids", "8192", "--keep"], out=lambda line: None,
                  prog="limits") == 0
    options = kept.options()
    assert options[options.index("--memory") + 1] == "none"
    assert options[options.index("--swap") + 1] == "0" and options[options.index("--pids") + 1] == "8192"


def test_without_keep_the_saved_options_stay_as_they_were(kept):
    before = kept.options()
    lines = []
    assert d.main(["mine", "--memory", "12g"], out=lines.append, prog="limits") == 0
    assert kept.options() == before and not any("kept" in line for line in lines)


@pytest.mark.parametrize("case", ["task", "no-keep", "mcp"])
def test_a_run_without_a_kept_start_says_so_and_changes_nothing(kept, case, capsys):
    if case == "task":
        kept.entry = None  # (a task in the foreground without a kept start: not among the starts)
    elif case == "mcp":
        kept.entry = {**kept.entry, "kind": "mcp"}
    else:
        kept.sessions.save("web", {**kept.sessions.load("web"), "keep": False})
    before = kept.options()
    assert d.main(["mine", "--memory", "12g", "--keep"], out=lambda line: None, prog="limits") == 1
    err = capsys.readouterr().err
    assert err.startswith("sandbox-ai limits: --keep: nothing to keep them in: ") and "Traceback" not in err
    assert len(err.strip().splitlines()) == 1
    assert ("--no-keep" in err) == (case == "no-keep")
    assert kept.set == [] and kept.options() == before  # nothing changed, neither now nor later


def test_a_refused_change_keeps_nothing(kept, monkeypatch, capsys):
    def refused(*args, **kwargs):
        raise ValueError("the sandbox's cgroup was not found (has it ended?)")
    monkeypatch.setattr(d, "set_limits", refused)
    before = kept.options()
    assert d.main(["mine", "--memory", "12g", "--keep"], out=lambda line: None, prog="limits") == 1
    assert "has it ended" in capsys.readouterr().err and kept.options() == before


def test_options_that_do_not_go_together_are_set_for_the_run_and_said_not_kept(kept, monkeypatch, capsys):
    monkeypatch.setattr(kept.sessions, "changed_options", lambda data, given=(), dropped=(): (_ for _ in ()).throw(
        ValueError("these options do not go together")))
    assert d.main(["mine", "--memory", "12g", "--keep"], out=lambda line: None, prog="limits") == 1
    err = capsys.readouterr().err
    assert "set until it ends, not kept for its later starts: these options do not go together" in err
    assert kept.set  # (set for the run all the same)


def test_keep_goes_with_a_value_and_not_with_show(kept, capsys):
    for argv in (["mine", "--keep"], ["mine", "--show", "--keep", "--memory", "2g"]):
        with pytest.raises(SystemExit) as exc:
            d.main(argv, out=lambda line: None, prog="limits")
        assert exc.value.code == 2
    assert "--keep goes with --memory" in capsys.readouterr().err


def test_show_marks_what_its_later_starts_keep(kept):
    lines = []
    assert d.main(["mine", "--show", "--json"], out=lines.append, prog="limits") == 0
    data = json.loads(lines[-1])
    assert data["keep"] is True and data["kept"] == {"memory": "8g"} and data["memory"] == 8 << 30
    assert d.main(["mine", "--show"], out=lines.append, prog="limits") == 0
    rows = {line.split()[0]: line for line in lines[-5:]}
    assert rows["memory"].endswith("8g (kept)") and "kept" not in rows["cpus"]
    # kept, but other than now: what the later starts get
    d.main(["mine", "--cpus", "2", "--keep"], out=lambda line: None, prog="limits")
    assert d.main(["mine", "--show"], out=lines.append, prog="limits") == 0
    rows = {line.split()[0]: line for line in lines[-5:]}
    assert rows["cpus"].endswith("4 (later starts: 2)")
    # no kept start: nothing to keep, nothing marked
    kept.entry = None
    assert d.main(["mine", "--show", "--json"], out=lines.append, prog="limits") == 0
    assert json.loads(lines[-1])["keep"] is False and json.loads(lines[-1])["kept"] == {}


@pytest.mark.parametrize("saved, live, mark", [
    ("12g", 12 << 30, "kept"), ("none", None, "kept"), ("12g", None, "later starts: 12g"),
    ("512m", 512 << 20, "kept"), ("lots", 1, "later starts: lots")])
def test_kept_mark(saved, live, mark):
    assert d.kept_mark("memory", saved, {"memory": live}) == mark


def test_kept_mark_of_cpus_pids_and_swap():
    assert d.kept_mark("cpus", "1.5", {"cpus": 1.5}) == "kept"
    assert d.kept_mark("pids", "4096", {"pids": 4096}) == "kept"
    assert d.kept_mark("swap", "0", {"swap": 0}) == "kept" and d.kept_mark("swap", "0", {"swap": None}) != "kept"


def test_a_hosts_start_gets_keep_too():
    """HOST:NAME runs the command on that host (hosts run HOST limits NAME ...): --keep goes with it."""
    spec = importlib.util.spec_from_file_location("sandbox_main_limits_keep_tests", ROOT / "sandbox/main.py")
    main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main)
    assert main.on_host("limits", ["nas:web", "--memory", "12g", "--keep"], load=lambda: {"nas": {}}) == (
        "nas", ["web", "--memory", "12g", "--keep"])
