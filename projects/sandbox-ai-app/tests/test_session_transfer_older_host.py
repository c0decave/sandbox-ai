"""Move to host… / Copy to host…: a host whose sandbox-ai is too old for it is updated right there (review 3 of the
session copy/move, 2026-12-25). Before: "It failed (exit 1): see what sandbox-ai said below." - the words below named
`sandbox-ai hosts update HOST` to type somewhere else, and the dialog had to be filled in again afterwards. Now the
dialog says what it is in a line, shows "Update sandbox-ai on HOST", and the same copy or move runs again once the
update is done - nothing is asked twice."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import backend, update_offer  # noqa: E402

from test_session_transfer import dialog_of, sai, ui  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

OLD_TARGET = ("sandbox-ai session move: the sandbox-ai on ct1 is older and cannot take a session's state: update it "
              "(sandbox-ai hosts update ct1), or copy only its configuration (--config-only)\n"
              "What fixes it (copy these lines), then move it again:\n  sandbox-ai hosts update ct1\n")
OLD_SOURCE = ("sandbox-ai session copy: the sandbox-ai on ct2 is older and cannot send a session's state to another "
              "host: update it (sandbox-ai hosts update ct2), then copy it again - nothing was sent\n")


def updates(monkeypatch, sai):
    """update_offer.run stood in for: the hosts it was asked to update; each update "succeeds" and runs THEN."""
    asked = []

    def run(parent, sai_, host, then=None, from_here=False):
        asked.append(host)
        sai.answer = (0, "sandbox-ai session move: web runs on ct1 as web", "")
        if then is not None:
            then()
        return True
    monkeypatch.setattr(update_offer, "run", run)
    return asked


def test_a_target_that_is_too_old_is_said_in_a_line_and_updated_by_one_click_then_it_moves(ui, sai, monkeypatch):
    asked = updates(monkeypatch, sai)
    dialog, succeeded = dialog_of(ui, sai, monkeypatch, move=True)
    dialog.show()
    sai.answer = (1, "", OLD_TARGET)
    QTest.mouseClick(dialog.go_button, Qt.MouseButton.LeftButton)
    assert succeeded == [] and "ct1" in dialog.status.text() and "exit" not in dialog.status.text()
    button = dialog.update_button
    assert button.isVisible() and "ct1" in button.text()
    moves = [call for call in sai.calls if call[:2] == ("session", "move")]
    ui.asked.clear()
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert asked == ["ct1"]
    again = [call for call in sai.calls if call[:2] == ("session", "move")]
    assert len(again) == len(moves) + 1 and again[-1] == moves[-1], "the same move once more"
    assert ui.asked == [], "nothing is asked twice"
    assert succeeded == ["ct1"] and not button.isVisible()
    dialog.close()


def test_the_host_the_session_is_on_is_the_one_that_is_updated(ui, sai, monkeypatch):
    asked = updates(monkeypatch, sai)
    from sandbox_ai_app.session_transfer import SessionTransferDialog
    monkeypatch.setattr(sai, "session_transfer_plan", lambda name, source=None: (["/srv/w"], []), raising=False)
    monkeypatch.setattr(sai, "session_state_supported", lambda: True)
    dialog = SessionTransferDialog(None, sai, "web", move=False, source="ct2")
    dialog.show()
    dialog.host.set_host("ct1") if hasattr(dialog.host, "set_host") else None
    sai.answer = (1, "", OLD_SOURCE)
    QTest.mouseClick(dialog.go_button, Qt.MouseButton.LeftButton)
    assert dialog.update_button.isVisible() and "ct2" in dialog.update_button.text(), dialog.status.text()
    QTest.mouseClick(dialog.update_button, Qt.MouseButton.LeftButton)
    assert asked == ["ct2"]
    dialog.close()


def test_another_failure_shows_no_update(ui, sai, monkeypatch):
    dialog, _ = dialog_of(ui, sai, monkeypatch, move=True)
    dialog.show()
    sai.answer = (1, "", "sandbox-ai session move: web cannot be imported on ct1:\n  no such agent\n")
    QTest.mouseClick(dialog.go_button, Qt.MouseButton.LeftButton)
    assert not dialog.update_button.isVisible()
    dialog.close()


def test_a_target_that_refuses_the_state_as_newer_gets_the_same_update_button(ui, sai, monkeypatch):
    """Copy review 2026-12-29, C2: a host that refuses the archive as one of a newer sandbox-ai (the project's MCP
    servers, a canary's mark) - what sandbox-ai says when its update was not done right there (no terminal) - shows
    "Update sandbox-ai on HOST", then the same move once more."""
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("transfer_parts_for_app_test",
                                                  Path(os.environ["SANDBOX_AI_HOME"]) / "sandbox/transfer_parts.py")
    parts = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parts)
    for marked in (False, True):
        asked = updates(monkeypatch, sai)
        dialog, _ = dialog_of(ui, sai, monkeypatch, move=True)
        dialog.show()
        sai.answer = (1, "", parts.newer_message("move", "web", "ct1", marked)
                      + "\nWhat fixes it (copy these lines), then move it again:\n  sandbox-ai hosts update ct1\n")
        QTest.mouseClick(dialog.go_button, Qt.MouseButton.LeftButton)
        assert dialog.update_button.isVisible() and "ct1" in dialog.update_button.text(), dialog.status.text()
        QTest.mouseClick(dialog.update_button, Qt.MouseButton.LeftButton)
        assert asked == ["ct1"]
        dialog.close()
