"""Move to host…: "Delete it here afterwards" - the choice the command line (--delete-source) and the web interface
have (review 2 of the session copy/move, 2026-12-25: the app's move always left the session behind, stopped, with a
second visit to the Sessions page to delete it). Off by default; named in the one question a move asks; never with
"only its configuration" (its HOME, the conversation, would be gone and nowhere else)."""
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend  # noqa: E402

from test_session_transfer import dialog_of, sai, ui  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")


def test_the_words_of_a_move_that_deletes_the_session_here():
    assert backend.session_transfer_args("move", "web", "ct1", delete_source=True, state=True) == [
        "session", "move", "web", "ct1", "--delete-source"]
    assert backend.session_transfer_args("move", "web", "local", delete_source=True, state=True, source="ct2") == [
        "session", "move", "ct2:web", "local", "--delete-source"]
    for words in (dict(command="copy", state=True), dict(command="move", state=False),
                  dict(command="move", state=True, check=True)):
        command = words.pop("command")
        with pytest.raises(ValueError):
            backend.session_transfer_args(command, "web", "ct1", delete_source=True, **words)


def test_a_move_offers_to_delete_it_here_afterwards_and_passes_it_on(ui, sai, monkeypatch):
    monkeypatch.setattr(sai, "session_delete_source_supported", lambda: True)
    dialog, succeeded = dialog_of(ui, sai, monkeypatch, move=True)
    box = dialog.delete_here
    assert not box.isHidden() and not box.isChecked(), "offered for a move, off by default"
    assert "HOME" in box.toolTip() and "--delete-source" in box.toolTip()
    box.setChecked(True)
    dialog.go_button.click()
    asked = [text for action, text, _ in ui.asked if action == "session-move"]
    assert asked and "deleted here" in asked[0], "the one question of a move says it"
    assert sai.calls[-1] == ("session", "move", "web", "ct1", "--delete-source") and succeeded == ["ct1"]
    dialog.close()


def test_a_check_and_only_its_configuration_never_delete_it(ui, sai, monkeypatch):
    monkeypatch.setattr(sai, "session_delete_source_supported", lambda: True)
    dialog, _ = dialog_of(ui, sai, monkeypatch, move=True)
    dialog.delete_here.setChecked(True)
    dialog.check_button.click()
    assert sai.calls[-1] == ("session", "move", "web", "ct1", "--check")
    dialog.state.setChecked(False)
    assert not dialog.delete_here.isEnabled() and not dialog.delete_here.isChecked()
    dialog.go_button.click()
    assert sai.calls[-1] == ("session", "move", "web", "ct1", "--config-only")
    dialog.close()


def test_a_copy_and_an_older_sandbox_ai_offer_no_delete(ui, sai, monkeypatch):
    monkeypatch.setattr(sai, "session_delete_source_supported", lambda: True)
    copy, _ = dialog_of(ui, sai, monkeypatch, move=False)
    assert copy.delete_here.isHidden()
    copy.close()
    monkeypatch.setattr(sai, "session_delete_source_supported", lambda: False)
    old, _ = dialog_of(ui, sai, monkeypatch, move=True)
    assert old.delete_here.isHidden()
    old.go_button.click()
    assert sai.calls[-1] == ("session", "move", "web", "ct1")
    old.close()
