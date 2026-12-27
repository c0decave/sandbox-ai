"""Review 2026-12-21 r3 L2 (app): after Block always or Allow always the Refused and Allowed tabs said "refused (for
this run)" / "allowed (for this run)" - the project keeps it. A result the project still keeps says "always": from
another host's list ("kept": "always") and from this machine's questions (marked by the scan from what the project
remembers, approvals.kept_always_questions)."""
import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")

from sandbox_ai_app import pages  # noqa: E402

from test_approvals_buttons import env, page  # noqa: E402,F401


def test_a_result_the_project_keeps_says_always(qapp):
    assert pages.scope_text({"decision": "deny", "scope": "run", "kept": "always"}) == "always"
    assert pages.scope_text({"decision": "deny", "scope": "run"}) == "for this run"


def test_this_machines_answered_questions_are_marked_kept_always(env, qapp, page, tmp_path, monkeypatch):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    monkeypatch.setattr(page.sai, "kept_always_questions", lambda: {str(workspace.resolve()): {"q-1"}}, raising=False)
    record = {"workspace": str(workspace)}
    answered = [("r1", record, {"id": "q-1", "result": {"decision": "deny", "scope": "run"}}),
                ("r1", record, {"id": "q-2", "result": {"decision": "deny", "scope": "run"}})]
    _, marked = page.with_kept(([], answered))
    assert marked[0][2]["result"]["kept"] == "always" and "kept" not in marked[1][2]["result"]
    assert "kept" not in answered[0][2]["result"], "the cached question is not changed in place"
