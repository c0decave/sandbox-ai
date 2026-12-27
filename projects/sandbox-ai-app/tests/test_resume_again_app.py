"""User 2026-11-27 (docs/reviews/released-holds-2026-11-27.md, proposal 3): the app's Resume of a stopped session asks
once about what its last run released for the run (`sandbox-ai keep NAME --last-run --json` on its host): a tick per
item, Resume and release the ticked again (the main button), Resume without them (forgotten), Cancel - and the resume
gets --again, --again-only=ID ... or --no-again."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtWidgets import QCheckBox, QPushButton  # noqa: E402

from sandbox_ai_app import backend, stop_keep  # noqa: E402

LISTING = {"start": "web", "setting": "ask", "items": [
    {"id": "host:cdn.example.net", "kind": "host", "value": "cdn.example.net", "source": "approval", "scope": "run",
     "option": ["--allow-host", "cdn.example.net"], "offered": True, "why": None},
    {"id": "address:93.184.216.99:8443", "kind": "address", "value": "93.184.216.99:8443", "source": "net allow",
     "scope": None, "option": ["--allow-tcp", "93.184.216.99:8443"], "offered": True, "why": None},
    {"id": "address:192.0.2.9:22", "kind": "address", "value": "192.0.2.9:22", "source": "net allow", "scope": None,
     "option": ["--allow-tcp", "192.0.2.9:22"], "offered": False, "why": "--allow-tcp is forbidden by the policy"}]}


def test_the_list_is_read_from_the_host(monkeypatch):
    sai = backend.SandboxAI()
    calls = []
    monkeypatch.setattr(sai, "host_run", lambda host, *argv, **kw: calls.append((host, argv)) or
                        (0, json.dumps(LISTING), ""))
    found = sai.again_list("ct1", "web")
    assert calls == [("ct1", ("keep", "web", "--last-run", "--json"))]
    assert [(i["id"], i["offered"]) for i in found["items"]] == [("host:cdn.example.net", True),
                                                                 ("address:93.184.216.99:8443", True),
                                                                 ("address:192.0.2.9:22", False)]
    assert found["setting"] == "ask"
    monkeypatch.setattr(sai, "host_run", lambda *a, **kw: (2, "", "unrecognized arguments: --last-run"))
    assert sai.again_list("ct1", "web") is None, "an older host: its resume as before"


def answered(qapp, label, untick=()):
    def run(dialog):
        for box in dialog.findChildren(QCheckBox):
            if any(text in box.text() for text in untick):
                box.setChecked(False)
        [button for button in dialog.findChildren(QPushButton) if button.text() == label][0].click()
    return stop_keep.ask_again(None, {("local", "web"): LISTING}, run=run)


def test_the_question_and_the_words_each_answer_gives(qapp):
    key = ("local", "web")
    every = answered(qapp, "Resume and release the ticked again")
    # (all ticked: still exactly the ids shown, never a bare --again - r5 M1)
    assert stop_keep.again_words(every, key) == ["--again-only=host:cdn.example.net",
                                                 "--again-only=address:93.184.216.99:8443"]
    some = answered(qapp, "Resume and release the ticked again", untick=("cdn.example.net",))
    assert stop_keep.again_words(some, key) == ["--again-only=address:93.184.216.99:8443"]
    none = answered(qapp, "Resume without them")
    assert stop_keep.again_words(none, key) == ["--no-again"]
    assert answered(qapp, "Cancel") is None
    assert stop_keep.again_words({}, key) == [], "nothing kept: the resume as before"


def test_only_a_host_that_asks_and_has_something_is_asked_about():
    class Sai:
        def __init__(self, listing):
            self.listing = listing

        def again_list(self, host, name):
            return self.listing
    assert stop_keep.read_again(Sai(LISTING), [("local", "web")]) == {("local", "web"): LISTING}
    assert stop_keep.read_again(Sai({**LISTING, "setting": "yes"}), [("local", "web")]) == {}
    assert stop_keep.read_again(Sai({**LISTING, "items": LISTING["items"][2:]}), [("local", "web")]) == {}
    assert stop_keep.read_again(Sai(None), [("local", "web")]) == {}
