"""Copy/Move to host…: where the session's folders go on the host chosen is asked of that host before anything is sent
(`sandbox-ai session copy NAME HOST --plan-folders`: 0.2.87) and proposed in the dialog's fields - a folder that cannot
be made at the same path there (the user's /mnt/ext/… on a host without /mnt/ext) no longer ends the move after
everything was sent: the proposal is in its field, changeable there or with … (the host's folders), and Copy takes it."""
import json
import os

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets", reason="PySide6 is not installed")
from sandbox_ai_app import backend  # noqa: E402

from test_session_transfer import dialog_of, sai, ui  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not os.environ.get("SANDBOX_AI_HOME") and not backend.shutil.which("sandbox-ai"),
                                reason="set SANDBOX_AI_HOME to a sandbox-ai checkout")

PLAN = {"host": "ct1", "home": "/home/u", "known": True, "folders": [
    {"path": "/mnt/ext/home/alice/src/desk", "role": "workspace", "there": "/home/u/src/desk",
     "action": "map", "sure": True, "files": False, "why": "/mnt, the nearest folder that exists, is not writable",
     "looked": "/mnt/ext/home/alice/src/desk", "mapped": False},
    {"path": "/srv/data", "role": "mount", "there": "/srv/data", "action": "same", "sure": True, "files": False,
     "why": "", "looked": "/srv/data", "mapped": False}]}
PATHS = ("/mnt/ext/home/alice/src/desk", "/srv/data")


def planned(sai, monkeypatch, plan=PLAN, status=0):
    asked = []

    def call(*args, timeout=120, input=None, argv=None):
        sai.calls.append(args)
        if "--plan-folders" in args:
            asked.append(args)
            return (status, json.dumps(plan) if status == 0 else "", "" if status == 0 else "refused")
        return sai.answer
    monkeypatch.setattr(sai, "call", call)
    monkeypatch.setattr(sai, "session_places_supported", lambda: True)
    return asked


def test_the_words_of_the_folder_plan(sai, monkeypatch):
    asked = planned(sai, monkeypatch)
    plan = sai.session_folder_plan("web", "ct1", maps=[("/a", "/b")], with_workspace=True)
    assert asked == [("session", "copy", "web", "ct1", "--map=/a=/b", "--with-workspace", "--plan-folders")]
    assert plan["folders"][0]["there"] == "/home/u/src/desk"
    sai.session_folder_plan("web", "ct1", source="ct2", new_name="w2")
    assert asked[-1] == ("session", "copy", "ct2:web", "ct1", "--as", "w2", "--plan-folders")
    planned(sai, monkeypatch, plan=["no"])
    with pytest.raises(ValueError):
        sai.session_folder_plan("web", "ct1")
    planned(sai, monkeypatch, status=1)
    with pytest.raises(ValueError):
        sai.session_folder_plan("web", "ct1")


def test_the_dialog_proposes_where_a_folder_goes_on_the_host_and_copy_takes_it(ui, sai, monkeypatch):
    asked = planned(sai, monkeypatch)
    dialog, succeeded = dialog_of(ui, sai, monkeypatch, paths=PATHS)
    assert asked and asked[-1][:4] == ("session", "copy", "web", "ct1"), "asked of the host chosen, before anything runs"
    assert dialog.edits[PATHS[0]].text() == "/home/u/src/desk"
    assert dialog.edits[PATHS[1]].text() == "/srv/data"
    assert "/home/u/src/desk" in dialog.status.text() and "not writable" in dialog.status.text()
    sai.answer = (0, "sandbox-ai session copy: web runs on ct1 as web\n", "")
    dialog.go_button.click()
    assert sai.calls[-1] == ("session", "copy", "web", "ct1",
                             "--map=/mnt/ext/home/alice/src/desk=/home/u/src/desk")
    assert succeeded == ["ct1"]
    dialog.close()


def test_what_the_user_typed_is_kept_and_another_host_is_asked_again(ui, sai, monkeypatch):
    asked = planned(sai, monkeypatch)
    dialog, _ = dialog_of(ui, sai, monkeypatch, paths=PATHS)
    dialog.edits[PATHS[0]].setText("/data/mine")
    dialog.edits[PATHS[0]].textEdited.emit("/data/mine")
    count = len(asked)
    dialog.host.set_host("ct2")
    assert len(asked) == count + 1 and asked[-1][3] == "ct2"
    assert "--map=/mnt/ext/home/alice/src/desk=/data/mine" in asked[-1], "the host is asked with what was typed"
    assert dialog.edits[PATHS[0]].text() == "/data/mine", "what was typed stays"
    dialog.close()


def test_a_plan_that_cannot_be_read_changes_nothing_and_an_older_sandbox_ai_is_not_asked(ui, sai, monkeypatch):
    asked = planned(sai, monkeypatch, status=1)
    dialog, _ = dialog_of(ui, sai, monkeypatch, paths=PATHS)
    assert [edit.text() for edit in dialog.edits.values()] == list(PATHS)
    dialog.close()
    asked = planned(sai, monkeypatch)
    monkeypatch.setattr(sai, "session_places_supported", lambda: False)
    dialog, _ = dialog_of(ui, sai, monkeypatch, paths=PATHS)
    assert asked == [] and [edit.text() for edit in dialog.edits.values()] == list(PATHS)
    dialog.close()
