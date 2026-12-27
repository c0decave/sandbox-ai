"""User 2026-12-12: the allowances you kept 'always' for a project are part of a restart, or the app asks: a session
whose next start reads no project file (started with --no-config, another --config, --last-config) lacks what its
project file kept. The app reads it (`sandbox-ai keep NAME --kept-always --json` on its host) before a resume or a
restart and asks once - Take them in, Start without, Cancel - and the command gets --take-kept or --no-take-kept."""
import json

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtWidgets import QPushButton  # noqa: E402

from sandbox_ai_app import backend, stop_keep  # noqa: E402

LISTING = {"start": "web", "project": "/work/web/.sandbox-ai.json", "file": "trusted", "items": [
    {"id": "host:kept.example.org", "kind": "host", "value": "kept.example.org", "source": "project file",
     "option": ["--allow-host", "kept.example.org"], "applied": False, "offered": True,
     "why": "it is started with --no-config"},
    {"id": "address:192.0.2.7:8443", "kind": "address", "value": "192.0.2.7:8443", "source": "project file",
     "option": ["--allow-tcp", "192.0.2.7:8443"], "applied": False, "offered": True,
     "why": "it is started with --no-config"},
    {"id": "host:always.example.org", "kind": "host", "value": "always.example.org", "source": "approved always",
     "option": ["--allow-host", "always.example.org"], "applied": True, "offered": False, "why": None}]}


def test_the_list_is_read_from_the_host(monkeypatch):
    sai = backend.SandboxAI()
    calls = []
    monkeypatch.setattr(sai, "host_run", lambda host, *argv, **kw: calls.append((host, argv)) or
                        (0, json.dumps(LISTING), ""))
    found = sai.kept_list("ct1", "web")
    assert calls == [("ct1", ("keep", "web", "--kept-always", "--json"))]
    assert [(i["id"], i["offered"], i["applied"]) for i in found["items"]] == [
        ("host:kept.example.org", True, False), ("address:192.0.2.7:8443", True, False),
        ("host:always.example.org", False, True)]
    monkeypatch.setattr(sai, "host_run", lambda *a, **kw: (2, "", "unrecognized arguments: --kept-always"))
    assert sai.kept_list("ct1", "web") is None, "an older host: its restart as before"
    monkeypatch.setattr(sai, "host_run", lambda *a, **kw: (1, "", "sandbox-ai keep: nothing named web"))
    assert sai.kept_list("ct1", "web") is None
    monkeypatch.setattr(sai, "host_run", lambda *a, **kw: (0, "[]", ""))
    with pytest.raises(ValueError):
        sai.kept_list("ct1", "web")


def answered(qapp, label):
    texts = []

    def run(dialog):
        texts.extend(label_.text() for label_ in dialog.findChildren(QtWidgets.QLabel))
        [button for button in dialog.findChildren(QPushButton) if button.text() == label][0].click()
    return stop_keep.ask_kept(None, {("local", "web"): LISTING}, run=run), texts


def test_the_question_and_the_words_each_answer_gives(qapp):
    key = ("local", "web")
    taken, texts = answered(qapp, "Take them in")
    assert stop_keep.kept_words(taken, key) == ["--take-kept"]
    assert any("These 2 allowances you chose 'always' for are not part of this start (it is started with "
               "--no-config): take them in now?" in text for text in texts), texts
    assert any("kept.example.org" in text for text in texts) and any("192.0.2.7:8443" in text for text in texts)
    assert not any("always.example.org" in text for text in texts), "what the start has is not asked about"
    without, _ = answered(qapp, "Start without")
    assert stop_keep.kept_words(without, key) == ["--no-take-kept"]
    assert answered(qapp, "Cancel")[0] is None
    assert stop_keep.kept_words({}, key) == [], "nothing asked: the command as before"


def test_the_again_words_carry_the_kept_answer_and_the_restart_takes_them():
    key = ("local", "web")
    answer = {key: (["host:cdn.example.net"], True), (*key, "kept"): True}
    assert stop_keep.again_words(answer, key) == ["--again-only=host:cdn.example.net", "--take-kept"]
    assert stop_keep.again_words({key: ([], False), (*key, "kept"): False}, key) == ["--no-again", "--no-take-kept"]
    assert stop_keep.again_words({(*key, "kept"): True}, key) == ["--take-kept"], "only the kept question was asked"
    assert backend.again_args(["--again", "--take-kept"]) == ["--again", "--take-kept"]
    assert backend.resume_args("web", restart=True, again=["--no-take-kept"])[:3] == ["resume", "--no-take-kept",
                                                                                      "--restart"]
    with pytest.raises(ValueError):
        backend.again_args(["--take-kept=1"])


def test_only_a_host_that_has_something_lacking_is_asked_about():
    class Sai:
        def __init__(self, listing):
            self.listing = listing

        def kept_list(self, host, name):
            return self.listing
    assert stop_keep.read_kept(Sai(LISTING), [("local", "web")]) == {("local", "web"): LISTING}
    nothing = {**LISTING, "items": LISTING["items"][2:]}
    assert stop_keep.read_kept(Sai(nothing), [("local", "web")]) == {}
    assert stop_keep.read_kept(Sai(None), [("local", "web")]) == {}


def test_a_restart_asks_after_the_again_question_and_passes_the_words_on(qapp):
    """kept_after: the words of the again question stay, the kept answer is added; Cancel stops; a start that lacks
    nothing goes on with the words as they are."""
    class Sai:
        def __init__(self, listing):
            self.listing = listing

        def kept_list(self, host, name):
            return self.listing
    key = ("local", "web")
    got = []
    original = stop_keep.ask_kept
    try:
        stop_keep.ask_kept = lambda page, found, run=None, restart=False: {(*key, "kept"): True}
        stop_keep.kept_after(None, Sai(LISTING), "local", "web", ["--again"], got.append,
                             runner=lambda work, *a, **kw: kw["done"](work(*a), None))
        assert got == [["--again", "--take-kept"]]
        stop_keep.ask_kept = lambda *a, **kw: None
        stop_keep.kept_after(None, Sai(LISTING), "local", "web", ["--again"], got.append,
                             runner=lambda work, *a, **kw: kw["done"](work(*a), None))
        assert len(got) == 1, "Cancel: nothing goes on"
    finally:
        stop_keep.ask_kept = original
    stop_keep.kept_after(None, Sai(None), "local", "web", ["--again"], got.append,
                         runner=lambda work, *a, **kw: kw["done"](work(*a), None))
    assert got[-1] == ["--again"]


def test_the_allowances_window_says_what_was_kept_always_and_what_this_run_lacks():
    from sandbox_ai_app import approvals_sections as sections
    assert sections.kept_line(None) == "" and sections.kept_line([]) == ""
    kept = [{"kind": "host", "value": "kept.example.org", "source": "project file", "has": False,
             "why": "this run read no project file there (--no-config)"},
            {"kind": "host", "value": "always.example.org", "source": "approved always", "has": True, "why": None}]
    line = sections.kept_line(kept)
    assert "Kept always for this project: 2" in line and "1 not in this run: kept.example.org" in line, line
    assert "--no-config" in line and "always.example.org" not in line
    assert "not in this run" not in sections.kept_line([{**kept[1]}])
