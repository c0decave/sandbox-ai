"""Copy/move review round 2 (2026-12-29), C6/C7 in the app: a copy or move whose import there was kept but whose start
there failed - or whose connection ended before it could be told whether it was kept - said "It failed (exit 1): see
what sandbox-ai said below." (a move left half done). Now the dialog says it in a line and offers "Start it on HOST and
finish the move" (`session move NAME HOST --finish`): started there, then stopped here - nothing is sent again."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import backend  # noqa: E402

from test_session_transfer import dialog_of, sai, ui  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

FAILED = ("sandbox-ai session move: web was imported on ct1 as w2, but its start there failed (exit 1):\n"
          "  agent-sandbox: the pod could not be made\n"
          "  start it there and finish the move: sandbox-ai session move web ct1 --as w2 --finish\n")
UNTOLD = ("sandbox-ai session copy: the connection to ct1 ended (exit status 255) while the state was on its way, and "
          "ct1 does not answer now: whether it kept web cannot be told yet (an import keeps a session only complete, "
          "or nothing); here the session is as it was\n")


def test_the_words_of_a_finish():
    assert backend.session_transfer_args("move", "web", "ct1", "w2", [("/a", "/b")], finish=True,
                                         delete_source=True, state=True, with_workspace=True) == [
        "session", "move", "web", "ct1", "--as", "w2", "--map=/a=/b", "--finish", "--delete-source"]


def test_a_move_imported_there_whose_start_failed_is_finished_by_one_click(ui, sai, monkeypatch):
    monkeypatch.setattr(sai, "session_finish_supported", lambda: True)
    dialog, succeeded = dialog_of(ui, sai, monkeypatch, move=True)
    dialog.show()
    dialog.new_name.setText("w2")
    sai.answer = (1, "", FAILED)
    QTest.mouseClick(dialog.go_button, Qt.MouseButton.LeftButton)
    assert "Imported on ct1 as w2, but not started there" in dialog.status.text(), dialog.status.text()
    button = dialog.finish_button
    assert button.isVisible() and button.text() == "Start it on ct1 and finish the move" and succeeded == []
    sai.answer = (0, "sandbox-ai session move: web runs on ct1 as w2", "")
    ui.asked.clear()
    # (the finish stops it here - with the box ticked meanwhile, deletes it: asked as the move itself, No first)
    ui.answer_yes, calls = False, len(sai.calls)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert [action for action, _, _ in ui.asked] == ["session-move"] and len(sai.calls) == calls, sai.calls[calls:]
    assert "Start w2 on ct1 and finish the move?" in ui.asked[0][1] and button.isVisible(), ui.asked
    ui.answer_yes = True
    ui.asked.clear()
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert sai.calls[-1][:7] == ("session", "move", "web", "ct1", "--as", "w2", "--finish"), sai.calls[-1]
    assert "--with-workspace" not in sai.calls[-1] and "--check" not in sai.calls[-1], "nothing is sent again"
    assert succeeded == ["ct1"] and not button.isVisible()
    assert [action for action, _, _ in ui.asked] == ["session-move"], "a finish replaces nothing, grants nothing"
    dialog.close()


def test_a_copy_whose_connection_ended_untold_looks_again_with_one_click(ui, sai, monkeypatch):
    monkeypatch.setattr(sai, "session_finish_supported", lambda: True)
    dialog, succeeded = dialog_of(ui, sai, monkeypatch)
    dialog.show()
    sai.answer = (1, "", UNTOLD)
    QTest.mouseClick(dialog.go_button, Qt.MouseButton.LeftButton)
    assert "whether it kept web is not known yet" in dialog.status.text(), dialog.status.text()
    assert dialog.finish_button.isVisible() and dialog.finish_button.text() == "Start it on ct1"
    sai.answer = (0, "sandbox-ai session copy: web runs on ct1 as web", "")
    ui.asked.clear()
    QTest.mouseClick(dialog.finish_button, Qt.MouseButton.LeftButton)
    assert sai.calls[-1] == ("session", "copy", "web", "ct1", "--finish") and succeeded == ["ct1"]
    assert ui.asked == [], "a copy's finish only starts it there: nothing to ask"
    dialog.close()


def test_an_older_sandbox_ai_offers_no_finish(ui, sai, monkeypatch):
    monkeypatch.setattr(sai, "session_finish_supported", lambda: False)
    dialog, _ = dialog_of(ui, sai, monkeypatch, move=True)
    dialog.show()
    sai.answer = (1, "", FAILED)
    QTest.mouseClick(dialog.go_button, Qt.MouseButton.LeftButton)
    assert not dialog.finish_button.isVisible()
    dialog.close()
