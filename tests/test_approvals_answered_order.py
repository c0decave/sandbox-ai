"""The answered questions in `sandbox-ai approvals list --state allowed|refused|timeout|all`, which the app's tabs, the
web interface and `approvals history` show (user 2026-12-01, the app's Allowed tab: "a strange order, and it seems a
lot of allowed approvals are missing"): newest ANSWER first, whatever the order they were asked in, the same for every
run and every look, and each answer says when it was given ("answered": the time its .done or .answer was written -
the question's own "time" is when it was ASKED)."""
import importlib.util
import json
import os
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("sandbox_approvals_answered_tests", ROOT / "sandbox/approvals.py")
ap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ap)

BASE = 1_780_000_000


def stamp(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def run_folder(tmp_path, name):
    directory = tmp_path / name
    (directory / "approvals").mkdir(parents=True)
    return directory, {"run": name, "directory": str(directory)}


def ask(approvals, ident, asked):
    (approvals / f"{ident}.json").write_text(json.dumps({
        "id": ident, "time": stamp(asked), "timeout": 60, "kind": "connect", "destination": "192.0.2.7:8443",
        "address": "192.0.2.7", "port": 8443}))


def answer(folder, ident, asked, answered, decision="allow", **extra):
    """A question asked at ASKED (seconds), answered at ANSWERED: its .done's modification time."""
    approvals = folder / "approvals"
    ask(approvals, ident, asked)
    done = approvals / f"{ident}.done"
    done.write_text(json.dumps({"id": ident, "decision": decision, "scope": "once", "reason": "answered", **extra}))
    os.utime(done, (answered, answered))


def listing(monkeypatch, runs, state="allowed"):
    monkeypatch.setattr(ap, "policy_scope", lambda: "always")
    return ap.listed(state, runs)


def test_answered_questions_are_listed_newest_answer_first_not_newest_question_first(tmp_path, monkeypatch):
    folder, record = run_folder(tmp_path, "claude-1")
    # asked 1, 2, 3 - answered in the order 2, 3, 1 (the first one waited longest for its answer)
    answer(folder, f"{BASE + 1}-7-1", BASE + 1, BASE + 300)
    answer(folder, f"{BASE + 2}-7-2", BASE + 2, BASE + 100)
    answer(folder, f"{BASE + 3}-7-3", BASE + 3, BASE + 200)
    found = listing(monkeypatch, {"claude-1": record})
    assert [entry["id"] for entry in found] == [f"{BASE + 1}-7-1", f"{BASE + 3}-7-3", f"{BASE + 2}-7-2"]
    assert [entry["answered"] for entry in found] == [stamp(BASE + 300), stamp(BASE + 200), stamp(BASE + 100)]


def test_the_order_is_the_same_across_runs_and_for_answers_given_in_the_same_second(tmp_path, monkeypatch):
    first, first_record = run_folder(tmp_path, "a-run")
    second, second_record = run_folder(tmp_path, "b-run")
    for index in range(1, 4):  # three answers in one second in each of two runs: asked 1, 2, 3
        answer(first, f"{BASE + index}-5-{index}", BASE + index, BASE + 50)
        answer(second, f"{BASE + index}-9-{index}", BASE + index, BASE + 50)
    answer(second, f"{BASE + 9}-9-9", BASE + 9, BASE + 60)
    runs = {"a-run": first_record, "b-run": second_record}
    again = {"b-run": second_record, "a-run": first_record}  # (the registry's order does not matter)
    found = [entry["id"] for entry in listing(monkeypatch, runs)]
    assert found == [entry["id"] for entry in listing(monkeypatch, again)]
    assert found[0] == f"{BASE + 9}-9-9", "the newest answer first"
    # the same second: the question asked last first (its id is the clock first, then the process, then a counter)
    assert found[1:] == [f"{BASE + 3}-9-3", f"{BASE + 3}-5-3", f"{BASE + 2}-9-2", f"{BASE + 2}-5-2",
                         f"{BASE + 1}-9-1", f"{BASE + 1}-5-1"]


def test_a_decision_changed_later_counts_as_the_newest_answer(tmp_path, monkeypatch):
    """approvals deny ID on an allowed question rewrites its .done (mark_changed): that is an answer too."""
    folder, record = run_folder(tmp_path, "claude-1")
    answer(folder, f"{BASE + 1}-7-1", BASE + 1, BASE + 10)
    answer(folder, f"{BASE + 2}-7-2", BASE + 2, BASE + 20)
    os.utime(folder / "approvals" / f"{BASE + 1}-7-1.done", (BASE + 30, BASE + 30))
    found = listing(monkeypatch, {"claude-1": record})
    assert [entry["id"] for entry in found] == [f"{BASE + 1}-7-1", f"{BASE + 2}-7-2"]


def test_a_question_nobody_answered_is_ordered_by_when_it_timed_out(tmp_path, monkeypatch):
    folder, record = run_folder(tmp_path, "claude-1")
    approvals = folder / "approvals"
    for index, (asked, out) in enumerate(((1, 500), (2, 400)), 1):
        ident = f"{BASE + asked}-7-{index}"
        ask(approvals, ident, BASE + asked)
        (approvals / f"{ident}.state").write_text(json.dumps({"state": "timeout", "time": stamp(BASE + out)}))
    answer(folder, f"{BASE + 3}-7-3", BASE + 3, BASE + 450, decision="deny")
    found = listing(monkeypatch, {"claude-1": record}, "all")
    assert [entry["id"] for entry in found] == [f"{BASE + 1}-7-1", f"{BASE + 3}-7-3", f"{BASE + 2}-7-2"]
    assert "answered" not in found[0], "nobody answered it"


def test_an_answer_not_yet_applied_says_when_it_was_given_too(tmp_path, monkeypatch):
    folder, record = run_folder(tmp_path, "claude-1")
    approvals = folder / "approvals"
    ident = f"{BASE + 1}-7-1"
    ask(approvals, ident, BASE + 1)
    given = approvals / f"{ident}.answer"
    given.write_text(json.dumps({"decision": "allow", "scope": "run"}))
    os.utime(given, (BASE + 77, BASE + 77))
    (found,) = listing(monkeypatch, {"claude-1": record})
    assert found["state"] == "allowed" and found["answered"] == stamp(BASE + 77)
