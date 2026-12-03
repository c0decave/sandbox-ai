"""`sandbox-ai approvals watch`: a long poll for the questions - it returns at once when they differ from what STAMP
describes, at the timeout otherwise, and prints what `approvals list --state all --json` prints, with a new stamp."""
import importlib.util
import json
from pathlib import Path
import threading
import time

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("sandbox_approvals_watch_tests", ROOT / "sandbox/approvals.py")
ap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ap)


def make_run(tmp_path, monkeypatch):
    """One running sandbox whose approvals folder is real; the rest of the listing (policy, ended store) is quiet."""
    run = tmp_path / "run1"
    (run / "approvals").mkdir(parents=True)
    record = {"run": "run1", "directory": str(run)}
    monkeypatch.setattr(ap, "asking_runs", lambda: [("run1", record)])
    monkeypatch.setattr(ap, "orphan_questions", lambda: [])
    monkeypatch.setattr(ap, "policy_scope", lambda: "always")
    monkeypatch.setattr(ap, "ended_store", lambda create=False: None)
    return run / "approvals"


def ask(folder, ident, **extra):
    question = {"id": ident, "kind": "dns", "name": "example.org",
                "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "timeout": 60, **extra}
    (folder / f"{ident}.json").write_text(json.dumps(question))


def test_without_a_stamp_it_answers_at_once_with_the_listing_and_a_stamp(tmp_path, monkeypatch):
    folder = make_run(tmp_path, monkeypatch)
    ask(folder, "1-1-1")
    began = time.monotonic()
    entries, stamp = ap.watched_list("all", since=None, timeout=20)
    assert time.monotonic() - began < 2
    assert [e["id"] for e in entries] == ["1-1-1"] and stamp


def test_the_same_json_as_list(tmp_path, monkeypatch):
    folder = make_run(tmp_path, monkeypatch)
    ask(folder, "1-1-1")
    lines = []
    assert ap.main(["watch", "--json"], out=lines.append) == 0
    answer = json.loads("\n".join(lines))
    plain = []
    assert ap.main(["list", "--state", "all", "--json"], out=plain.append) == 0
    wanted = json.loads("\n".join(plain))
    assert set(answer) == {"stamp", "entries"} and answer["stamp"]
    for one, other in zip(answer["entries"], wanted):
        one.pop("seconds_left"), other.pop("seconds_left")
    assert answer["entries"] == wanted


def test_a_change_after_the_stamp_returns_at_once(tmp_path, monkeypatch):
    folder = make_run(tmp_path, monkeypatch)
    ask(folder, "1-1-1")
    _, stamp = ap.watched_list("all", since=None, timeout=1)
    timer = threading.Timer(0.6, ask, (folder, "1-1-2"))
    timer.start()
    began = time.monotonic()
    entries, new = ap.watched_list("all", since=stamp, timeout=20)
    took = time.monotonic() - began
    timer.join()
    assert took < 2.5, took
    assert sorted(e["id"] for e in entries) == ["1-1-1", "1-1-2"] and new != stamp


def test_a_state_change_returns_too(tmp_path, monkeypatch):
    folder = make_run(tmp_path, monkeypatch)
    ask(folder, "1-1-1")
    _, stamp = ap.watched_list("all", since=None, timeout=1)
    timer = threading.Timer(0.5, lambda: (folder / "1-1-1.done").write_text(json.dumps({"decision": "allow"})))
    timer.start()
    began = time.monotonic()
    entries, new = ap.watched_list("all", since=stamp, timeout=20)
    timer.join()
    assert time.monotonic() - began < 2.5
    assert entries[0]["state"] == "allowed" and new != stamp


def test_a_stamp_that_is_old_returns_at_once(tmp_path, monkeypatch):
    folder = make_run(tmp_path, monkeypatch)
    ask(folder, "1-1-1")
    began = time.monotonic()
    entries, stamp = ap.watched_list("all", since="stale", timeout=20)
    assert time.monotonic() - began < 2 and entries


def test_nothing_changes_it_returns_at_the_timeout_with_the_same_stamp(tmp_path, monkeypatch):
    folder = make_run(tmp_path, monkeypatch)
    ask(folder, "1-1-1")
    _, stamp = ap.watched_list("all", since=None, timeout=1)
    began = time.monotonic()
    entries, again = ap.watched_list("all", since=stamp, timeout=1.2)
    took = time.monotonic() - began
    assert 1.1 <= took < 2.5 and again == stamp and len(entries) == 1


def test_the_countdown_alone_is_no_change(tmp_path, monkeypatch):
    folder = make_run(tmp_path, monkeypatch)
    ask(folder, "1-1-1", timeout=60)
    first, stamp = ap.watched_list("all", since=None, timeout=1)
    assert first[0]["seconds_left"] is not None
    time.sleep(1.1)  # (seconds_left is one lower now: the stamp does not count it)
    _, again = ap.watched_list("all", since=stamp, timeout=0.3)
    assert again == stamp


def test_the_timeout_is_capped_and_never_negative():
    assert ap.watch_timeout(10_000) == ap.WATCH_MAX
    assert ap.watch_timeout(-5) == 0
    assert ap.watch_timeout("junk") == ap.WATCH_MAX
    assert ap.watch_timeout(7) == 7


def test_the_command_takes_since_and_timeout(tmp_path, monkeypatch):
    folder = make_run(tmp_path, monkeypatch)
    ask(folder, "1-1-1")
    lines = []
    ap.main(["watch", "--json"], out=lines.append)
    stamp = json.loads("\n".join(lines))["stamp"]
    lines.clear()
    began = time.monotonic()
    assert ap.main(["watch", "--json", "--since", stamp, "--timeout", "1"], out=lines.append) == 0
    assert 0.9 <= time.monotonic() - began < 2.5
    assert json.loads("\n".join(lines))["stamp"] == stamp


def test_the_text_form_lists_and_ends_with_the_stamp(tmp_path, monkeypatch):
    folder = make_run(tmp_path, monkeypatch)
    ask(folder, "1-1-1")
    lines = []
    assert ap.main(["watch"], out=lines.append) == 0
    text = "\n".join(lines)
    assert "1-1-1" in text and lines[-1].startswith("stamp: ")


def test_no_sandbox_at_all_is_an_empty_list(monkeypatch):
    monkeypatch.setattr(ap, "asking_runs", lambda: [])
    monkeypatch.setattr(ap, "orphan_questions", lambda: [])
    monkeypatch.setattr(ap, "policy_scope", lambda: "always")
    monkeypatch.setattr(ap, "ended_store", lambda create=False: None)
    entries, stamp = ap.watched_list("all", since=None, timeout=0)
    assert entries == [] and stamp
