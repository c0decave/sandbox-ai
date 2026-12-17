"""The answers of ended runs (user 2026-12-02: "the Approvals page's Allowed tab, and consistently Refused, Timed out and
All, must keep showing the answers of ended sessions, greyed out, with the session's name, instead of them vanishing when
the run ends"). A run's questions are files in its run directory, which goes with the run; when a run ends, what it
asked and what was answered is kept in the host's state directory (approvals-ended/, one file per run, written by the
launcher or by whatever cleans an ended run up - never by the sandbox), as `approvals list` showed it, and
`approvals list --state allowed|refused|timeout|all` lists it again, marked "ended". Bounded: by days, runs, entries per
run and bytes; old files are cleaned up at each write and by the daily compaction."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import time

import pytest
from launcher_source import launcher_source  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ap = load("sandbox_approvals_ended_tests", "sandbox/approvals.py")
BASE = 1_780_000_000


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "runtime"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(ap, "policy_scope", lambda: "always")
    # No run of this machine counts as running: the run folders here name pids (1, 10..14, 4242) that are real
    # processes on a CI runner, whose questions were then listed as a live run's besides the kept ones (CI
    # 2026-12-02). A test that wants a live run gives it (listed(STATE, runs)).
    monkeypatch.setattr(ap, "asking_runs", lambda: [])
    # Nor as an orphan: listing them looks for runs whose launcher is gone (net.orphaned_runs), which cleans up a
    # dead run's folder after keeping its answers with the real module's bounds (liveness.keep_answers) - on a CI
    # runner the run folders here were so taken away between two keep_ended calls (CI 2026-12-02: 3849 <= 2500).
    monkeypatch.setattr(ap, "orphan_questions", lambda: [])
    return tmp_path


def stamp(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def run_folder(tmp_path, name="claude-1", pid=4242, session="my-session", **record):
    directory = tmp_path / "runtime" / "sandbox-ai" / "runs" / name
    (directory / "approvals").mkdir(parents=True)
    (directory / "run.json").write_text(json.dumps({
        "run": name, "pid": pid, "pid_start": 777, "workspace": str(tmp_path / "home" / "project"), "name": session,
        **record}))
    return directory


def answer(directory, ident, asked, answered, decision="allow", scope="run", reason="answered", **fields):
    approvals = directory / "approvals"
    (approvals / f"{ident}.json").write_text(json.dumps({
        "id": ident, "time": stamp(asked), "timeout": 60, "kind": "connect", "destination": "192.0.2.7:8443",
        "address": "192.0.2.7", "port": 8443, **fields}))
    done = approvals / f"{ident}.done"
    done.write_text(json.dumps({"id": ident, "decision": decision, "scope": scope, "reason": reason}))
    os.utime(done, (answered, answered))


def ended(tmp_path, name="claude-1", **kwargs):
    """A run with three questions: allowed, refused, and one nobody answered in time; then its end."""
    directory = run_folder(tmp_path, name, **kwargs)
    answer(directory, f"{BASE + 1}-7-1", BASE + 1, BASE + 100)
    answer(directory, f"{BASE + 2}-7-2", BASE + 2, BASE + 200, decision="deny", reason="denied by the human")
    third = directory / "approvals" / f"{BASE + 3}-7-3.json"
    third.write_text(json.dumps({"id": f"{BASE + 3}-7-3", "time": stamp(BASE + 3), "timeout": 60, "kind": "dns",
                                 "host": "slow.example.net"}))
    third.with_suffix(".state").write_text(json.dumps({"state": "timeout", "time": stamp(BASE + 300)}))
    (directory / "approvals" / f"{BASE + 4}-7-4.json").write_text(json.dumps({
        "id": f"{BASE + 4}-7-4", "time": stamp(BASE + 4), "timeout": 60, "kind": "connect",
        "destination": "192.0.2.9:80", "address": "192.0.2.9", "port": 80}))  # still open: nobody's answer, not kept
    return directory


def ids(entries):
    return [entry["id"] for entry in entries]


def test_a_run_that_ends_keeps_its_answers_and_they_are_listed_marked_ended_newest_answer_first(state):
    directory = ended(state)
    assert ap.keep_ended(directory) is not None
    for path in (directory / "approvals").glob("*"):
        path.unlink()  # the run directory goes with the run
    found = ap.listed("all")
    assert ids(found) == [f"{BASE + 3}-7-3", f"{BASE + 2}-7-2", f"{BASE + 1}-7-1"]
    assert [entry["state"] for entry in found] == ["timeout", "refused", "allowed"]
    for entry in found:
        assert entry["ended"] is True and entry["answerable"] is False and entry["actions"] == []
        assert entry["run"] == "claude-1" and "my-session" in entry["sandbox"]
    assert found[2]["answered"] == stamp(BASE + 100) and found[2]["result"]["decision"] == "allow"
    assert ids(ap.listed("allowed")) == [f"{BASE + 1}-7-1"]
    assert ids(ap.listed("refused")) == [f"{BASE + 2}-7-2"]
    assert ids(ap.listed("timeout")) == [f"{BASE + 3}-7-3"]
    assert ap.listed("open") == [], "an ended run has nothing open"


def test_ended_answers_are_sorted_in_with_the_live_ones_and_can_be_left_out(state):
    old = ended(state, "old-run")
    ap.keep_ended(old)
    live = run_folder(state, "live-run", pid=1, session="live-session")
    answer(live, f"{BASE + 9}-8-9", BASE + 9, BASE + 150)
    runs = {"live-run": {"run": "live-run", "directory": str(live), "name": "live-session"}}
    merged = ap.listed("allowed", runs, ended=True)
    assert ids(merged) == [f"{BASE + 9}-8-9", f"{BASE + 1}-7-1"]
    assert [entry.get("ended") for entry in merged] == [None, True]
    assert ids(ap.listed("allowed", runs)) == [f"{BASE + 9}-8-9"], "runs given: exactly those"
    assert ap.listed("allowed", runs, ended=False) == merged[:1]


def test_only_what_the_live_list_shows_is_kept_no_secret_no_action_no_page(state):
    directory = run_folder(state)
    answer(directory, f"{BASE + 1}-7-1", BASE + 1, BASE + 5, kind="browser", url="https://example.org/cb?token=SECRETVALUE",
           arguments_full='{"password": "hunter2"}')
    ap.keep_ended(directory)
    text = "".join(path.read_text() for path in (state / "state" / "sandbox-ai" / "approvals-ended").iterdir())
    assert "hunter2" not in text, "a tool call's arguments in full are not kept"
    assert "arguments_full" not in text
    # (nor the page's address: its query held a token - only its host, review 2026-12-02 r1-4)
    assert "SECRETVALUE" not in text and "/cb" not in text and "example.org" in text
    (entry,) = ap.listed("allowed")
    for field in ("url", "url_refused", "url_host", "details", "arguments_full", "callback", "kind_choices", "name_offer",
                  "allow_refused", "domains"):
        assert field not in entry, field
    assert "hunter2" not in json.dumps(entry)


def test_keeping_twice_is_one_file_and_a_run_without_answers_leaves_none(state):
    directory = ended(state)
    first = ap.keep_ended(directory)
    assert ap.keep_ended(directory) == first
    assert len(list((state / "state" / "sandbox-ai" / "approvals-ended").glob("*.json"))) == 1
    empty = run_folder(state, "quiet-run", pid=5)
    assert ap.keep_ended(empty) is None
    assert ap.keep_ended(state / "nowhere") is None
    assert len(list((state / "state" / "sandbox-ai" / "approvals-ended").glob("*.json"))) == 1


def test_a_run_of_the_same_name_started_again_keeps_its_own_file(state):
    first = ended(state, "session-1", pid=100)
    ap.keep_ended(first)
    shutil.rmtree(first)  # (its run directory went; the session starts again under the same name)
    second = run_folder(state, "session-1", pid=200)
    answer(second, f"{BASE + 50}-9-1", BASE + 50, BASE + 60)
    ap.keep_ended(second)
    assert len(list((state / "state" / "sandbox-ai" / "approvals-ended").glob("*.json"))) == 2
    assert f"{BASE + 50}-9-1" in ids(ap.listed("all")) and f"{BASE + 1}-7-1" in ids(ap.listed("all"))


def test_what_is_older_than_the_days_is_not_listed_and_is_removed(state, monkeypatch):
    first = ended(state, "old-run", pid=1)
    path = ap.keep_ended(first)
    second = run_folder(state, "new-run", pid=2)
    answer(second, f"{BASE + 70}-9-1", BASE + 70, BASE + 80)
    ap.keep_ended(second)
    old = time.time() - (ap.ENDED_DAYS + 1) * 86400
    os.utime(path, (old, old))
    assert ids(ap.listed("all")) == [f"{BASE + 70}-9-1"]
    assert ap.trim_ended() == 1 and not Path(path).exists()


def test_the_runs_kept_are_bounded_the_oldest_go_first(state, monkeypatch):
    monkeypatch.setattr(ap, "ENDED_RUNS", 3)
    for index in range(5):
        directory = run_folder(state, f"run-{index}", pid=10 + index)
        answer(directory, f"{BASE + index}-7-{index}", BASE + index, BASE + 10 + index)
        path = ap.keep_ended(directory)
        os.utime(path, (time.time() - 100 + index, time.time() - 100 + index))
    assert sorted(entry["run"] for entry in ap.listed("all")) == ["run-2", "run-3", "run-4"]
    assert len(list((state / "state" / "sandbox-ai" / "approvals-ended").glob("*.json"))) == 3


def test_the_entries_per_run_and_the_bytes_of_a_file_are_bounded_the_newest_stay(state, monkeypatch):
    monkeypatch.setattr(ap, "ENDED_PER_RUN", 4)
    directory = run_folder(state)
    for index in range(10):
        answer(directory, f"{BASE + index}-7-{index}", BASE + index, BASE + 100 + index)
    ap.keep_ended(directory)
    assert ids(ap.listed("all")) == [f"{BASE + index}-7-{index}" for index in (9, 8, 7, 6)]
    monkeypatch.setattr(ap, "ENDED_PER_RUN", 1000)
    monkeypatch.setattr(ap, "ENDED_FILE_LIMIT", 2500)
    ap.keep_ended(directory)
    path = next((state / "state" / "sandbox-ai" / "approvals-ended").glob("*.json"))
    assert path.stat().st_size <= 2500
    assert ids(ap.listed("all"))[0] == f"{BASE + 9}-7-9", "the newest answers stay"


def test_a_planted_or_damaged_file_never_lists_what_it_should_not(state):
    directory = ended(state)
    ap.keep_ended(directory)
    store = state / "state" / "sandbox-ai" / "approvals-ended"
    (store / "damaged.json").write_text("{not json")
    (store / "big.json").write_text(json.dumps({"entries": [{"id": "1-1-1"}]}) + " " * (ap.ENDED_FILE_LIMIT + 10))
    (store / "wrong.json").write_text(json.dumps({"entries": [
        {"id": "../../etc", "state": "allowed", "run": "x", "question": "q"},
        {"id": "5-5-5", "state": "banana", "run": "x", "question": "q"},
        {"id": "6-6-6", "state": "allowed", "run": "x\nINJECTED", "question": "line\x1b[31mred", "kind": ["x"],
         "actions": ["allow"], "answerable": True, "max_scope": "always", "url": "http://x"},
        "string", 5]}))
    found = ap.listed("allowed")
    forged = [entry for entry in found if entry["id"] == "6-6-6"]
    assert ids(found).count("5-5-5") == 0 and "../../etc" not in ids(found)
    assert len(forged) == 1
    entry = forged[0]
    assert entry["run"] == "x\\nINJECTED" and "\x1b" not in entry["question"]
    assert entry["actions"] == [] and entry["answerable"] is False and entry["ended"] is True
    assert "url" not in entry and entry["kind"] == "?"
    (store.parent / "approvals-ended-link").symlink_to(store)
    # a link in the place of the store is not followed
    shutil_target = state / "elsewhere"
    shutil_target.mkdir()
    (shutil_target / "x.json").write_text(json.dumps({"entries": [{"id": "7-7-7", "state": "allowed", "run": "r",
                                                                   "question": "q"}]}))
    store_dir = state / "state" / "sandbox-ai" / "approvals-ended"
    for child in store_dir.iterdir():
        child.unlink()
    store_dir.rmdir()
    store_dir.symlink_to(shutil_target)
    assert ap.listed("allowed") == []
    assert ap.keep_ended(directory) is None


def test_the_command_lists_the_ended_ones_and_no_ended_leaves_them_out(state, capsys):
    directory = ended(state)
    ap.keep_ended(directory)
    for path in (directory / "approvals").glob("*"):
        path.unlink()
    assert ap.main(["list", "--state", "allowed", "--json"]) == 0
    (entry,) = json.loads(capsys.readouterr().out)
    assert entry["ended"] is True and entry["id"] == f"{BASE + 1}-7-1"
    assert ap.main(["list", "--state", "allowed", "--json", "--no-ended"]) == 0
    assert json.loads(capsys.readouterr().out) == []
    assert ap.main(["list", "--state", "allowed"]) == 0
    text = capsys.readouterr().out
    assert "ended" in text and f"{BASE + 1}-7-1" in text
    assert ap.main(["list", "--state", "allowed", "--no-ended"]) == 0
    assert f"{BASE + 1}-7-1" not in capsys.readouterr().out


def test_the_open_list_never_has_ended_ones(state, capsys):
    directory = ended(state)
    ap.keep_ended(directory)
    assert ap.main(["list", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == []


def test_discarding_an_ended_run_keeps_its_answers_first(state):
    liveness = load("sandbox_liveness_ended_tests", "sandbox/liveness.py")
    directory = ended(state, "gone-run", pid=31)
    liveness.discard(directory)
    assert not directory.exists()
    assert ids(ap.listed("allowed")) == [f"{BASE + 1}-7-1"]
    liveness.discard(state / "runtime" / "nothing")  # (never an error)


def test_the_launcher_keeps_the_answers_before_it_removes_the_run_directory():
    """agent_sandbox: a cleanup step registered after the one that removes the control directory (callbacks run last
    first), not for a sandbox that outlives the launcher (its run directory stays: liveness.discard keeps them then)."""
    source = launcher_source()
    remove = source.index("cleanup.callback(unless_outlived, a, shutil.rmtree, a.control_dir, True)")
    keep = source.index("keep_ended_answers", remove)
    assert keep - remove < 1500
    assert "def keep_ended_answers" in source
    assert "unless_outlived, a, keep_ended_answers" in source[remove:keep + 200]


def test_the_daily_compaction_and_gc_trim_the_store(state):
    statedirs = load("sandbox_statedirs_ended_tests", "sandbox/statedirs.py")
    assert statedirs.ENDED_DAYS == ap.ENDED_DAYS and statedirs.ENDED_DIR == ap.ENDED_DIR
    directory = ended(state)
    path = ap.keep_ended(directory)
    old = time.time() - (ap.ENDED_DAYS + 1) * 86400
    os.utime(path, (old, old))
    assert statedirs.compact_ended(dry_run=True)["removed"] == 1 and Path(path).exists()
    assert statedirs.compact_ended()["removed"] == 1 and not Path(path).exists()
    assert statedirs.compact_ended()["removed"] == 0
