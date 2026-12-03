"""`sandbox-ai list --json --watch`: a long poll for the starts - it returns at once when they differ from what STAMP
describes, at the timeout otherwise, and prints the same list `list --json` prints (the entries), with a stamp."""
import json
import threading
import time

from test_starts import isolated, make_start, register, scenario, st, sessions  # noqa: F401


def listed(*argv):
    lines = []
    assert st.main(["list", "--json", *argv], out=lines.append) == 0
    return json.loads("".join(lines))


def test_without_a_stamp_it_answers_at_once_with_the_same_entries_and_a_stamp(tmp_path):
    make_start("alpha", tmp_path)
    began = time.monotonic()
    answer = listed("--watch")
    assert time.monotonic() - began < 3
    assert answer["entries"] == listed() and len(answer["entries"]) == 1
    assert isinstance(answer["stamp"], str) and 0 < len(answer["stamp"]) <= 64


def test_an_old_stamp_answers_at_once(tmp_path):
    make_start("alpha", tmp_path)
    began = time.monotonic()
    answer = listed("--watch", "--since", "stale", "--timeout", "20")
    assert time.monotonic() - began < 3 and answer["stamp"] != "stale"


def test_the_same_state_waits_for_the_timeout_and_keeps_the_stamp(tmp_path):
    make_start("alpha", tmp_path)
    stamp = listed("--watch")["stamp"]
    began = time.monotonic()
    answer = listed("--watch", "--since", stamp, "--timeout", "1")
    took = time.monotonic() - began
    assert 0.9 <= took < 3 and answer["stamp"] == stamp and answer["entries"] == listed()


def test_a_new_start_returns_within_a_second_of_its_files(tmp_path):
    make_start("alpha", tmp_path)
    stamp = listed("--watch")["stamp"]
    time.sleep(0.2)
    threading.Timer(0.5, lambda: make_start("beta", tmp_path)).start()
    began = time.monotonic()
    answer = listed("--watch", "--since", stamp, "--timeout", "20")
    took = time.monotonic() - began
    assert took < 2.5 and answer["stamp"] != stamp and len(answer["entries"]) == 2


def test_a_registered_run_returns_within_a_second(tmp_path):
    stamp = listed("--watch")["stamp"]
    time.sleep(0.2)
    threading.Timer(0.5, lambda: register("claude-r1")).start()
    began = time.monotonic()
    answer = listed("--watch", "--since", stamp, "--timeout", "20")
    assert time.monotonic() - began < 2.5 and [e["id"] for e in answer["entries"]] == ["claude-r1"]


def test_the_listing_is_made_again_only_when_a_file_changed_or_after_the_safety_time(tmp_path):
    make_start("alpha", tmp_path)
    calls, clock = [], [0.0]
    stamp = st.list_stamp(st.with_storage(st.entries()))

    def listing():
        calls.append(clock[0])
        return st.with_storage(st.entries())

    def sleep(seconds):
        clock[0] += seconds
    time.sleep(0.2)
    _, new = st.watched_entries(stamp, 12, listing=listing, sleep=sleep, clock=lambda: clock[0])
    assert new == stamp
    # the first look, the safety re-lists every LIST_WATCH_FULL seconds, the last at the timeout: not one per tick
    assert len(calls) <= 5, calls


def test_a_file_of_the_listing_that_changed_makes_the_signal_differ(tmp_path):
    make_start("alpha", tmp_path)
    time.sleep(0.2)
    before = st.list_watch_signal()
    assert before is not None and st.list_watch_signal() == before
    data = json.loads((sessions.session_dir("alpha") / "session.json").read_text())
    sessions.save("alpha", {**data, "x": 1})
    time.sleep(0.2)
    assert st.list_watch_signal() != before


def test_a_file_just_written_is_looked_at_again(tmp_path):
    make_start("alpha", tmp_path)
    assert st.list_watch_signal(now_ns=time.time_ns() + 10**10) is not None
    assert st.list_watch_signal(now_ns=0) is None


def test_watch_without_json_or_since_without_watch_is_refused(tmp_path):
    assert st.main(["list", "--watch"], out=lambda line: None, err=lambda line: None) == 1
    assert st.main(["list", "--json", "--since", "x"], out=lambda line: None, err=lambda line: None) == 1
