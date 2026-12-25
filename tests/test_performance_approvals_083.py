"""Performance round 4 of 0.2.83: approvals.questions() (what `approvals list`, the app's tabs and the web interface read every
second or so) listed the questions' folder, then read and parsed every question's .json before it looked for the .done or
.answer beside it - 2000 questions of which 50 are open cost 35 ms to find the 50. Now the folder is listed once (os.scandir),
the answers are read from that listing and a question with an answer is not opened unless the answered ones are asked for.
What it answers is what it answered: REFERENCE below is the function as it was; the two are compared on generated folders
(damaged files, files that are no dict, answers of every kind, a dangling link, a folder named like a question, names that are
no question id, the timeout state, the browser kind) for every combination of its options; and the files opened are counted
(structural, no clock)."""
import importlib.util
import json
import os
from pathlib import Path
import random

import pytest

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("sandbox_approvals_perf_083", ROOT / "sandbox/approvals.py")
ap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ap)


def reference(runs, answered=False, late=False):
    """approvals.questions() before this round."""
    found = []
    for name, record in runs:
        directory = Path(record["directory"]) / "approvals"
        try:
            files = sorted(directory.glob("*.json"))
        except OSError:
            continue
        for path in files:
            if not ap.ID.fullmatch(path.stem):
                continue
            try:
                question = json.loads(path.read_text())
            except (OSError, ValueError, RecursionError):
                continue
            if not isinstance(question, dict):
                continue
            done = path.with_suffix(".done")
            if done.exists():
                if not answered:
                    continue
                try:
                    question["result"] = json.loads(done.read_text())
                except (OSError, ValueError, RecursionError):
                    pass
                result = question.get("result") if isinstance(question.get("result"), dict) else {}
                question["state"] = ap.result_state(result)
                question["answered"] = ap.answered_at(done)
            elif path.with_suffix(".answer").exists():
                if not answered:
                    continue
                try:
                    given = json.loads(path.with_suffix(".answer").read_text())
                except (OSError, ValueError, RecursionError):
                    given = {}
                given = given if isinstance(given, dict) else {}
                question["state"] = "allowed" if given.get("decision") == "allow" else "refused"
                question["result"] = {k: given.get(k) for k in ("decision", "scope")} | {"reason": "answered"}
                question["applying"] = True
                question["answered"] = ap.answered_at(path.with_suffix(".answer"))
            else:
                state = ap.question_state(path) if question.get("kind") != "browser" else {}
                if state.get("state") == "timeout":
                    if not (late or answered):
                        continue
                    question["state"], question["timed_out"] = "timeout", state.get("time")
                    question["tries"] = state.get("tries")
                else:
                    question["state"] = "open"
                    if state.get("state") == "open" and isinstance(state.get("time"), str):
                        # (0.2.85: its "time" stays when it was asked first; the reopen is "waiting_since")
                        question["waiting_since"] = state["time"]
                        question["tries"] = state.get("tries")
            found.append((name, record, question))
    return found


BODIES = [lambda ident, rnd: json.dumps({"id": ident, "kind": rnd.choice(["http", "browser", "dns", "bridge"]),
                                         "time": "2026-12-01T10:00:00Z", "host": "example.test"}),
          lambda ident, rnd: "{not json", lambda ident, rnd: "[1, 2]", lambda ident, rnd: '"text"', lambda ident, rnd: ""]
SIDECARS = [
    ("done", lambda rnd: json.dumps({"decision": rnd.choice(["allow", "deny"]),
                                     "reason": rnd.choice(["ok", "no answer in time", "not answered yet", ""])})),
    ("done", lambda rnd: "garbage"), ("done", lambda rnd: "[]"),
    ("answer", lambda rnd: json.dumps({"decision": rnd.choice(["allow", "deny"]), "scope": "once"})),
    ("answer", lambda rnd: "nope"),
    ("state", lambda rnd: json.dumps({"state": rnd.choice(["open", "timeout", "other"]), "time": "2026-12-02T09:00:00Z",
                                      "tries": rnd.randint(1, 4)})),
    ("state", lambda rnd: "][")]


def build(folder, rnd, count):
    approvals = folder / "approvals"
    approvals.mkdir(parents=True)
    for number in range(count):
        ident = f"{1_780_000_000 + rnd.randint(0, 999)}-{rnd.randint(1, 99999)}-{rnd.randint(1, 9)}"
        (approvals / f"{ident}.json").write_text(rnd.choice(BODIES)(ident, rnd))
        for _ in range(rnd.choice([0, 0, 1, 1, 2, 3])):
            kind, text = rnd.choice(SIDECARS)
            (approvals / f"{ident}.{kind}").write_text(text(rnd))
        if rnd.random() < 0.03:  # an answer that is a dangling link
            (approvals / f"{ident}.done").unlink(missing_ok=True)
            (approvals / f"{ident}.done").symlink_to(folder / "nowhere")
        if rnd.random() < 0.03:  # an answer that is a link to a file
            (approvals / f"{ident}.answer").unlink(missing_ok=True)
            (approvals / f"{ident}.answer").symlink_to(approvals / f"{ident}.json")
    (approvals / "1780000000-1-1.json").mkdir(exist_ok=True)  # (a folder named like a question)
    for odd in ("notes.json", "x-1-1.json", ".json", "1-2-3.json.bak", "1780000000-1-2.done", "5-5-5.state"):
        (approvals / odd).write_text("{}")


def runs_of(tmp_path, seed, count):
    rnd = random.Random(seed)
    runs = []
    for number in range(3):
        folder = tmp_path / f"run{number}"
        if number < 2:
            build(folder, rnd, count)
        runs.append((f"run-{number}", {"directory": str(folder)}))  # (the third has no approvals folder at all)
    return runs


@pytest.mark.parametrize("seed", range(12))
@pytest.mark.parametrize("answered,late", [(False, False), (False, True), (True, False), (True, True)])
def test_questions_are_what_they_were(tmp_path, seed, answered, late):
    runs = runs_of(tmp_path, seed, 120)
    new = ap.questions(runs, answered=answered, late=late)
    assert new == reference(runs, answered=answered, late=late)
    assert json.dumps(new, sort_keys=False) == json.dumps(reference(runs, answered=answered, late=late), sort_keys=False)
    assert (new != []) or seed == -1  # (the corpus has questions of every state)


def test_a_dict_of_runs_and_a_missing_folder_are_as_before(tmp_path):
    runs = runs_of(tmp_path, 99, 40)
    assert ap.questions(dict(runs), late=True) == reference(runs, late=True)
    assert ap.questions([("gone", {"directory": str(tmp_path / "gone")})]) == []
    (tmp_path / "plain").write_text("a file, no folder")
    assert ap.questions([("plain", {"directory": str(tmp_path / "plain")})]) == []


def test_only_the_open_questions_are_opened(tmp_path, monkeypatch):
    """2000 questions, 50 of them without an answer: asking for the open ones opens 50 files (the questions with an answer are
    not read), not 2000; the answered ones are asked for, every question and its answer are read."""
    approvals = tmp_path / "run" / "approvals"
    approvals.mkdir(parents=True)
    for number in range(2000):
        ident = f"{1_780_000_000 + number}-{number}-1"
        (approvals / f"{ident}.json").write_text(json.dumps({"id": ident, "kind": "http", "time": "2026-12-01T10:00:00Z"}))
        if number % 40:
            (approvals / f"{ident}.done").write_text(json.dumps({"decision": "allow", "reason": "ok"}))
    runs = [("run", {"directory": str(tmp_path / "run")})]
    opened = []
    real = Path.read_text
    # Only what is read in this directory: the spy is on every Path of the process, and a waiting try another test
    # left behind (a broker of the sandbox polling its question's .answer file) may read one meanwhile (CI of 0.2.83).
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: (
        opened.append(self.name) if self.parent == approvals else None, real(self, *a, **k))[1])
    found = ap.questions(runs)
    assert len(found) == 50
    assert [name for name in opened if not name.endswith(".state")] == sorted(f"{q['id']}.json" for _, _, q in found)
    opened.clear()
    assert len(ap.questions(runs, answered=True)) == 2000
    assert len([name for name in opened if name.endswith((".json", ".done"))]) == 2000 + 1950
