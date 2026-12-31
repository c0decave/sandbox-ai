"""Happy/sad/edge contracts of the launcher functions the supervisor's life signs (0.2.91, user report 2026-12-29: "no
clear why") added: start_life_signs, load_lifesigns_module."""
import contextlib
import json
import os
import sys
import types

from test_agent_sandbox_contracts import s, scenario  # noqa: F401


def test_load_lifesigns_module(scenario):
    module = s.load_lifesigns_module()
    assert module is s.load_lifesigns_module()
    if scenario == "happy":
        assert module.alive_line({"at": 1_800_000_000.0, "rss_kb": 2048}).startswith("last seen alive ")
    elif scenario == "sad":
        assert module.alive_line({}) is None and module.crash_found(None, "r1") is None
    else:
        assert module.kills_of(1, path="/nonexistent/kills.jsonl") == []


def test_start_life_signs(scenario, tmp_path):
    a = types.SimpleNamespace(run_id="run-1", dry_run=False)
    if scenario == "happy":
        before = sys.excepthook
        with contextlib.ExitStack() as cleanup:
            capture, beat = s.start_life_signs(a, cleanup, tmp_path, environ={})
            assert (tmp_path / "crash.log").read_text().startswith(f"sandbox-ai supervisor: run run-1, PID {os.getpid()},")
            assert sys.excepthook == capture.main_error
            for _ in range(200):
                if (tmp_path / "heartbeat.json").exists():
                    break
                beat.stopping.wait(0.02)
            assert json.loads((tmp_path / "heartbeat.json").read_text())["run"] == "run-1"
        assert sys.excepthook is before and beat.stopping.is_set()  # (the run's end lets them go)
        assert "the run ended through its clean-up" in (tmp_path / "crash.log").read_text()
    elif scenario == "sad":  # no start's directory: nothing kept, nowhere else
        with contextlib.ExitStack() as cleanup:
            assert s.start_life_signs(a, cleanup, None, environ={}) is None
    else:  # the tests' default (SANDBOX_AI_CRASH_CAPTURE=0) and a dry run: none
        with contextlib.ExitStack() as cleanup:
            assert s.start_life_signs(a, cleanup, tmp_path, environ={"SANDBOX_AI_CRASH_CAPTURE": "0"}) is None
            a.dry_run = True
            assert s.start_life_signs(a, cleanup, tmp_path, environ={}) is None
        assert not (tmp_path / "crash.log").exists()
