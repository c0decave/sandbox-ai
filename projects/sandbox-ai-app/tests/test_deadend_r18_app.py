"""Dead-end round R18 (the web UI's pass 2; the app's counterpart of one of its fixes): Add hook of a name the kit has
already - "remove it first (sandbox-ai kits remove-hook)" - now one question, then `kits add-hook --replace` (end to
end with the real sandbox-ai kits); declined, the kit keeps its hook and says so."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend, kits_page, widgets  # noqa: E402

from test_projects import env, project, window  # noqa: E402,F401 - shared fixtures

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


@pytest.fixture
def wait(qapp, window):
    from conftest import wait_until
    return lambda condition, timeout=20.0: wait_until(qapp, lambda: condition() and not window.kits.task.running,
                                                      timeout)


def hook(folder, text):
    folder.mkdir(parents=True)
    path = folder / "check.sh"
    path.write_text(f"#!/bin/sh\necho {text}\n")
    return path


def kit_with_a_hook(window, wait, tmp_path):
    sai = window.sai
    if not sai.has_kits_command():
        pytest.skip("this sandbox-ai has no kits command")
    assert sai.kit_command("new", "e2e", options=["--agent=claude"])[0] == 0
    assert sai.kit_command("add-hook", "e2e", str(hook(tmp_path / "one", "old")))[0] == 0
    page = window.kits
    page.refresh()
    assert wait(lambda: widgets.find_row(page.table, "user:e2e") >= 0)
    page.table.selectRow(widgets.find_row(page.table, "user:e2e"))
    return page


def test_add_hook_of_a_name_the_kit_has_asks_and_replaces_it(window, env, wait, monkeypatch, tmp_path):
    page = kit_with_a_hook(window, wait, tmp_path)
    widgets.SHOWN.clear()
    page.run("add-hook", "e2e", str(hook(tmp_path / "two", "new")), title="Add hook")
    copied = env / "data" / "sandbox-ai" / "kits" / "e2e" / "claude" / "hooks" / "check.sh"
    assert wait(lambda: "new" in copied.read_text(), 30), page.message.text()
    asked = [text for _title, text, _details in widgets.SHOWN if "replace it" in str(text)]
    assert asked and "check.sh" in asked[0], widgets.SHOWN
    assert "remove-hook" not in page.message.text() and "replaced" in page.message.text(), page.message.text()


def test_add_hook_declined_keeps_the_old_one_and_says_so(window, env, wait, monkeypatch, tmp_path):
    page = kit_with_a_hook(window, wait, tmp_path)
    monkeypatch.setattr(widgets, "confirm", lambda parent, title, text, accept, *a, **k: accept != "Replace")
    page.run("add-hook", "e2e", str(hook(tmp_path / "two", "new")), title="Add hook")
    assert wait(lambda: "Not replaced" in page.message.text(), 30), page.message.text()
    copied = env / "data" / "sandbox-ai" / "kits" / "e2e" / "claude" / "hooks" / "check.sh"
    assert "old" in copied.read_text() and "check.sh" in page.message.text()


# --- a schedule whose run runs now (Sandboxes & sessions › Schedules) ------------------------------------------------

REFUSED = ("sandbox-ai schedule remove: a run of nightly runs now (its start nightly-1229020000): let it end, or "
           "remove it with --stop (its start is stopped first)")


@pytest.mark.parametrize("listed_running", [True, False])
def test_remove_of_a_schedule_whose_run_runs_stops_it_after_one_question(window, qapp, monkeypatch, listed_running):
    from conftest import wait_until
    from sandbox_ai_app import schedules_view
    box = window.sandboxes.schedules_box
    calls = []

    def host_run(host, *argv, timeout=None, **kw):
        calls.append(list(argv))
        if "--stop" in argv:
            return 0, "sandbox-ai schedule: nightly removed\n", ""
        return 1, "", REFUSED
    monkeypatch.setattr(window.sai, "host_run", host_run)
    monkeypatch.setattr(box, "refresh", lambda: None)
    box.schedules = [{"name": "nightly", "every": "1d", "paused": False, "running": listed_running}]
    widgets.fill(box.list, [["nightly"]], keys=["nightly"])
    box.list.selectRow(0)
    widgets.SHOWN.clear()
    monkeypatch.setattr(widgets, "AUTO_ANSWER", True)
    questions = []  # (the stop's question goes through ask_first too: its action schedule-remove, as the web's)
    monkeypatch.setattr(schedules_view, "ask_first", lambda parent, action, title, text, *a, **k:
                        questions.append((action, str(text))) or True)
    box.remove()
    assert wait_until(qapp, lambda: any("--stop" in c for c in calls), 10), calls
    assert calls[-1] == ["schedule", "remove", "nightly", "--stop"], calls
    assert len(calls) == (1 if listed_running else 2), calls
    asked = [action for action, text in questions if "stop it, then remove" in text]
    assert asked == ["schedule-remove"], questions
    assert wait_until(qapp, lambda: "Removed: nightly" in box.status.text(), 10), box.status.text()
