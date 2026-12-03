"""Performance round 1 of 0.2.65 (what runs all the time): the loops that looked at a folder of the whole run every one to
two seconds (the safeguards watch of the approvals folder, the launcher's watch of the same folder) look again only
when the folder changed; the connection proxy's cut watch reads its allow-list's file once a tick, not twice. What
they find, tell and decide is what they did: the same questions, the same notifications, the same closings."""
import importlib.util
import json
import os
from pathlib import Path
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sg = load("safeguards_for_test_performance_runtime_r1", "safeguards.py")
ap = load("approvals_for_test_performance_runtime_r1", "approvals.py")
rt = load("runtime_for_test_performance_runtime_r1", "runtime.py")

LONG_AGO = time.time_ns() - 3_600_000_000_000


def aged(folder):
    """FOLDER's modification time an hour ago: a quiet folder (what a look may skip)."""
    os.utime(folder, ns=(LONG_AGO, LONG_AGO))


def question(folder, ident, done=None, text=None):
    (folder / f"{ident}.json").write_text(text if text is not None else json.dumps({"kind": "connect", "id": ident}))
    if done is not None:
        (folder / f"{ident}.done").write_text(json.dumps(done))


class Scans:
    """Counts the folder listings of a module (os.scandir)."""

    def __init__(self, monkeypatch, module):
        self.count, real = 0, module.os.scandir

        def scandir(*args, **kwargs):
            self.count += 1
            return real(*args, **kwargs)
        monkeypatch.setattr(module.os, "scandir", scandir)


# --- the safeguards watch's look at the approvals folder -------------------------------------------------------------

def test_a_quiet_approvals_folder_is_listed_once_not_at_every_look(tmp_path, monkeypatch):
    for n in range(50):
        question(tmp_path, f"1-{n}-1", {"decision": "allow"})
    aged(tmp_path)
    scans, questions = Scans(monkeypatch, sg), sg.Questions(tmp_path)
    first = questions.poll()
    assert len(first) == 50 and all(done == {"decision": "allow"} for _, done in first)
    for _ in range(5):
        assert questions.poll() == []
    assert scans.count == 1  # (a look at a quiet folder with nothing unread: none)


def test_a_new_question_and_its_answer_are_found_after_a_quiet_stretch(tmp_path):
    aged(tmp_path)
    questions = sg.Questions(tmp_path)
    assert questions.poll() == [] and questions.poll() == []
    question(tmp_path, "1-1-1")  # asked, not decided: held back until its .done
    assert questions.poll() == []
    aged(tmp_path)
    assert questions.poll() == []
    (tmp_path / "1-1-1.done").write_text(json.dumps({"decision": "deny"}))
    found = questions.poll()
    assert [(q["id"], d) for q, d in found] == [("1-1-1", {"decision": "deny"})]
    assert questions.poll() == []


def test_a_question_written_in_place_is_read_again_until_it_parses(tmp_path, monkeypatch):
    """A file that is not JSON (yet) changes no folder stamp when it is completed: it is not skipped."""
    question(tmp_path, "2-1-1", {"decision": "allow"}, text="{")
    aged(tmp_path)
    scans, questions = Scans(monkeypatch, sg), sg.Questions(tmp_path)
    assert questions.poll() == [] and questions.poll() == []
    assert scans.count == 2
    (tmp_path / "2-1-1.json").write_text(json.dumps({"kind": "connect", "id": "2-1-1"}))
    aged(tmp_path)
    assert [q["id"] for q, _ in questions.poll()] == ["2-1-1"]


def test_the_last_look_of_a_run_reads_the_folder_even_when_quiet(tmp_path):
    question(tmp_path, "3-1-1")  # never decided
    aged(tmp_path)
    questions = sg.Questions(tmp_path)
    assert questions.poll() == [] and questions.poll() == []
    assert [(q["id"], d) for q, d in questions.poll(final=True)] == [("3-1-1", None)]


def test_a_folder_changed_just_now_is_not_skipped(tmp_path, monkeypatch):
    """Two changes within one tick of a coarse clock: the stamp alone would hide the second."""
    scans, questions = Scans(monkeypatch, sg), sg.Questions(tmp_path)
    question(tmp_path, "4-1-1", {"decision": "allow"})
    assert len(questions.poll()) == 1
    question(tmp_path, "4-2-1", {"decision": "allow"})
    assert len(questions.poll()) == 1
    assert scans.count == 2


def test_the_first_2000_questions_and_symlinks_are_as_before(tmp_path):
    for n in range(2003):
        question(tmp_path, f"5-{n:05d}-1", {"decision": "allow"})
    target = tmp_path / "elsewhere.txt"
    target.write_text(json.dumps({"kind": "connect"}))
    (tmp_path / "9-9-9.json").symlink_to(target)
    (tmp_path / "9-9-9.done").write_text("{}")
    found = sg.Questions(tmp_path).poll()
    assert len(found) == 2000 and found[-1][0]["id"] == "5-01999-1"
    assert all(q["id"] != "9-9-9" for q, _ in found)


# --- the launcher's watch of the same folder ---------------------------------------------------------------------

class Ticks:
    """A stop whose wait(interval) runs the next step of a script, then says whether the watch goes on."""

    def __init__(self, steps):
        self.steps = list(steps)

    def wait(self, _interval):
        if not self.steps:
            return True
        self.steps.pop(0)()
        return False


def test_the_launchers_watch_looks_at_a_quiet_folder_once(tmp_path, monkeypatch):
    for n in range(30):
        question(tmp_path, f"{n + 1}-1-1", {"decision": "allow"})
    aged(tmp_path)
    looks = []
    monkeypatch.setattr(ap, "settled", lambda *args: looks.append("settled"))
    monkeypatch.setattr(ap, "lookups", lambda *args: looks.append("lookups"))
    told = []
    ap.watch(tmp_path, Ticks([lambda: None] * 6), notify=lambda *a: told.append(a), buttons=None)
    assert looks == ["settled", "lookups"] and told == []  # (answered questions notify nobody)


def test_the_launchers_watch_still_tells_of_a_question_asked_in_a_quiet_stretch(tmp_path, monkeypatch):
    aged(tmp_path)
    monkeypatch.setattr(ap, "watched", lambda *a, **k: False)
    monkeypatch.setattr(ap, "phone", lambda *a, **k: None)
    told = []

    def ask():
        question(tmp_path, "7-1-1", text=json.dumps({"id": "7-1-1", "kind": "connect", "address": "203.0.113.5",
                                                      "port": 443, "protocol": "tcp"}))
    ap.watch(tmp_path, Ticks([lambda: None, lambda: None, ask, lambda: None, lambda: None]),
             notify=lambda title, text: told.append(text), buttons=None)
    assert len(told) == 1 and "7-1-1" in told[0]


def test_an_answer_to_an_asked_question_is_settled_after_a_quiet_stretch(tmp_path, monkeypatch):
    aged(tmp_path)
    monkeypatch.setattr(ap, "watched", lambda *a, **k: False)
    monkeypatch.setattr(ap, "phone", lambda *a, **k: None)
    settles, kept = [], []
    real = ap.settled

    def settled(directory, asking, asker):
        kept.append(asking)
        settles.append(sorted(asking))
        real(directory, asking, asker)
    monkeypatch.setattr(ap, "settled", settled)

    def ask():
        question(tmp_path, "8-1-1", text=json.dumps({"id": "8-1-1", "kind": "connect", "address": "203.0.113.6",
                                                      "port": 80, "protocol": "tcp"}))

    def decide():
        (tmp_path / "8-1-1.done").write_text(json.dumps({"decision": "deny", "reason": "no answer in time"}))
    ap.watch(tmp_path, Ticks([ask, lambda: aged(tmp_path), lambda: None, decide, lambda: None]),
             notify=lambda *a: None, buttons=None)
    # looks: the ask, the folder aged, (the quiet one skipped), the decision (which reads it), the one after (a folder
    # changed just now is looked at again): the question is asked no more
    assert settles == [[], ["8-1-1.json"], ["8-1-1.json"], []]
    assert kept[0] == {}
