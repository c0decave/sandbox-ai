"""Copy/Move to host… run again (review 3 of the session copy/move, 2026-12-25).

- The folders are planned as the copy will run: with the name it gets there and "Replace a session of that name
  there" - so the host answers with the place the first run made, not a second folder beside it (X9).
- A session of that name on the host: before, "It failed (exit 1): see what sandbox-ai said below." Now the dialog says
  it in a line and offers "Replace it on HOST" (the name's field is right there for another one): one click, the one
  question of a replacement, and the same copy or move runs."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from sandbox_ai_app import backend  # noqa: E402

from test_session_transfer import dialog_of, sai, ui  # noqa: E402,F401
from test_session_transfer_places import PATHS, PLAN, planned  # noqa: E402

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

TAKEN = ("sandbox-ai session copy: nothing was copied: ct1 has a session web already (stopped): choose another name "
         "there (--as NAME), or replace it (--replace: it is deleted there first, its HOME there too)\n")


def test_the_words_of_a_plan_for_a_copy_that_replaces(sai, monkeypatch):
    asked = planned(sai, monkeypatch)
    sai.session_folder_plan("web", "ct1", with_workspace=True, new_name="w2", replace=True)
    assert asked[-1] == ("session", "copy", "web", "ct1", "--as", "w2", "--replace", "--with-workspace",
                         "--plan-folders")


def test_the_folders_are_planned_again_with_replace_and_the_name_there(ui, sai, monkeypatch):
    monkeypatch.setattr(sai, "session_replace_supported", lambda: True)
    asked = planned(sai, monkeypatch)
    dialog, _ = dialog_of(ui, sai, monkeypatch, paths=PATHS)
    dialog.show()
    assert "--replace" not in asked[-1]
    before = len(asked)
    QTest.mouseClick(dialog.replace, Qt.MouseButton.LeftButton, pos=QPoint(6, dialog.replace.height() // 2))
    assert dialog.replace.isChecked() and len(asked) == before + 1 and "--replace" in asked[-1], asked[-1]
    dialog.new_name.setText("w2")
    dialog.new_name.editingFinished.emit()
    assert asked[-1][asked[-1].index("--as") + 1] == "w2"
    dialog.close()


def test_a_place_the_first_run_made_is_shown_as_such(ui, sai, monkeypatch):
    plan = {**PLAN, "folders": [{**PLAN["folders"][0], "again": True,
                                 "why": "the place an earlier run of this made: its files there are replaced"}]}
    planned(sai, monkeypatch, plan=plan)
    dialog, _ = dialog_of(ui, sai, monkeypatch, paths=PATHS[:1])
    assert dialog.edits[PATHS[0]].text() == "/home/u/src/desk"
    assert "earlier run" in dialog.status.text() or "replaced" in dialog.status.text()
    dialog.close()


def test_a_session_of_that_name_there_is_said_in_a_line_and_replaced_by_one_click(ui, sai, monkeypatch):
    monkeypatch.setattr(sai, "session_replace_supported", lambda: True)
    dialog, succeeded = dialog_of(ui, sai, monkeypatch)
    dialog.show()
    sai.answer = (1, "", TAKEN)
    QTest.mouseClick(dialog.go_button, Qt.MouseButton.LeftButton)
    assert "web" in dialog.status.text() and "exit" not in dialog.status.text() and succeeded == []
    button = dialog.replace_button
    assert button.isVisible() and "ct1" in button.text()
    sai.answer = (0, "sandbox-ai session copy: web runs on ct1 as web", "")
    ui.asked.clear()
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert [action for action, _, _ in ui.asked] == ["session-replace"], "the one question of a replacement"
    assert sai.calls[-1][:4] == ("session", "copy", "web", "ct1") and "--replace" in sai.calls[-1]
    assert succeeded == ["ct1"] and dialog.replace.isChecked() and not button.isVisible()
    dialog.close()


def test_a_no_to_the_replacement_leaves_everything_as_it_is(ui, sai, monkeypatch):
    monkeypatch.setattr(sai, "session_replace_supported", lambda: True)
    dialog, succeeded = dialog_of(ui, sai, monkeypatch)
    dialog.show()
    sai.answer = (1, "", TAKEN)
    QTest.mouseClick(dialog.go_button, Qt.MouseButton.LeftButton)
    ui.answer_yes = False
    calls = len(sai.calls)
    QTest.mouseClick(dialog.replace_button, Qt.MouseButton.LeftButton)
    assert len(sai.calls) == calls and succeeded == []
    dialog.close()
