"""A start refused because the secrets are locked never loops (user 2026-12-15, 0.2.81: "weil secrets nicht unlocked
sind war hier eine sandbox in einer endless loop"; their launcher log: `codex ... --dry-run` and `codex ... --fix-plan`
in turn every 0.8 s for 4.5 minutes, each ending "Locked: the secrets are locked ...", until `secrets unlock`).

Start on a board whose launcher check refused it as locked: checked once more, its fix plan read once, then "Not
started" with Unlock… - and nothing more is run by itself."""
import os
import time

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtWidgets import QApplication  # noqa: E402

from sandbox_ai_app import backend, widgets  # noqa: E402

from test_board_view import page  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

LOCKED = "agent-sandbox: Locked: the secrets are locked (encrypted with the primary password): sandbox-ai secrets unlock"


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)


def test_a_start_refused_as_locked_checks_once_more_reads_the_plan_once_and_stops(page, tmp_path, monkeypatch):  # noqa: F811
    work = tmp_path / "work"
    work.mkdir()
    page.change("a workspace", lambda: page.board.add("workspace").props.update({"path": str(work)}))
    runs = []

    def dry_run(host, agent, argv, *a, **k):
        runs.append("dry-run")
        time.sleep(0.3)  # (the launcher's 0.3 s of the log: slower than the loop guard's window)
        return None, backend.Refusal(LOCKED)

    def fix_plan(host, agent, argv, timeout=150):
        runs.append("fix-plan")
        time.sleep(0.3)
        raise ValueError(LOCKED)
    monkeypatch.setattr(page.sai, "host_dry_run", dry_run)
    monkeypatch.setattr(page.sai, "host_fix_plan", fix_plan)
    monkeypatch.setattr(page.sai, "logged_in_here", lambda agents, session=None: set(agents), raising=False)
    page.check()
    pump(1.5)
    assert runs and set(runs) == {"dry-run"}, runs  # (the board's own check after the edit)
    runs.clear()
    widgets.SHOWN.clear()
    page.start()
    pump(8)
    # Its plan read (locked: not read), the launcher's check once more (refused), the plan of that check read: then
    # "Not started", with Unlock… - and nothing runs by itself after it.
    assert runs == ["fix-plan", "dry-run", "fix-plan"], runs
    title, text, *_ = widgets.SHOWN[-1]
    assert title == "Not started" and "secrets are locked" in text, widgets.SHOWN
    pump(3)
    assert len(runs) == 3, runs


def test_a_slow_loop_of_the_start_is_stopped_too(qapp, monkeypatch):
    """The guard behind it: a check of the same start that comes back every 0.8 s (the round of the log above, slower
    than 8 in 5 s) is stopped as a loop all the same."""
    from sandbox_ai_app import prerequisites
    clock = [1000.0]
    monkeypatch.setattr(prerequisites.time, "monotonic", lambda: clock[0])

    class Guarded(prerequisites.Prerequisites):
        def __init__(self):
            self.notes = []

        def prerequisite_agent(self):
            return "codex"

        def prerequisite_notice(self, text, role, **k):
            self.notes.append((role, text))

        def show_missing(self, *a, **k):
            pass
    guarded = Guarded()
    rounds = 0
    while not guarded.prerequisite_loop(("local", "{}"), {"plan": ["start"]}):
        rounds += 1
        clock[0] += 0.8
        assert rounds < 50, "never stopped"
    assert rounds == prerequisites.LOOP_LIMIT and guarded.notes[-1][0] == "notice-error"
