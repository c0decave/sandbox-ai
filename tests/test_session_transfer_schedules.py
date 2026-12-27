"""The schedules that work in a session's workspace go along with a copy or move (review 3: before, a session was
moved and its nightly schedule went on starting agents in the folder it had left - nothing was said).

A schedule names no session: it starts an agent in a folder (its workdir). The ones of the session's workspace (or a
folder below it) are added on the target with their folder as it lies there (`schedule add` there). A move pauses
them where the session was (never two machines running the same schedule); a copy adds them paused at the target. One
that cannot be added there is named as left out, with why and what adds it; a timer that is off there is turned on
when asked (a terminal, --fix)."""
import json

import pytest

from test_session_state import Host, isolated, m, make_session, put, st  # noqa: F401
from test_session_state_transfer import HELP, StreamHost, _relay_rig


@pytest.fixture
def ts(st):
    return st.module("transfer_schedules")


def add_schedule(ts, name, workdir, **fields):
    schedule = ts.schedule()
    document = {"version": 1, "name": name, "created": 1.0, "timing": {"kind": "every", "value": "1d"},
                "on_push": None, "agent": "claude", "options": ["--allow-host", "example.org"], "agent_args": [],
                "prompt": "tidy up\nand report", "preset": None, "preset_values": [], "board": None,
                "workdir": str(workdir), "ask": "off", "limit": 600, "missed": "once", "keep_starts": 3,
                "commit": None, "push": None, "push_url": None, "notify": True, "paused": False, **fields}
    schedule.save(schedule.check_schedule(document))
    return document


class ScheduleHost(StreamHost):
    """A host that takes schedules: `schedule add` there answers as ADDED says (default: added, its timer on)."""

    def __init__(self, added=(0, "sandbox-ai schedule: nightly added - every 1d", ""), **kwargs):
        super().__init__(**kwargs)
        self.added = added

    def run(self, host, args, timeout=120, **kwargs):
        if list(args[:2]) == ["schedule", "add"]:
            self.calls.append(list(args))
            return self.added
        if list(args[:1]) == ["schedule"]:
            self.calls.append(list(args))
            return 0, "", ""
        return super().run(host, args, timeout)


def schedule_calls(host):
    return [call for call in host.calls if call[:1] == ["schedule"]]


def test_the_schedules_of_a_workspace_are_found_and_others_are_not(tmp_path, ts):
    _, workspace = make_session(tmp_path)
    (workspace / "sub").mkdir()
    add_schedule(ts, "nightly", workspace)
    add_schedule(ts, "below", workspace / "sub")
    add_schedule(ts, "elsewhere", tmp_path)
    assert [row["name"] for row in ts.of_workspace(str(workspace))] == ["below", "nightly"]
    assert ts.of_workspace(None) == []


def test_a_move_adds_its_schedule_there_with_the_folder_as_it_lies_there_and_pauses_it_here(tmp_path, st, ts):
    _, workspace = make_session(tmp_path)
    (workspace / "sub").mkdir()
    add_schedule(ts, "nightly", workspace / "sub", options=["--allow-host", "example.org", "-w", str(workspace)])
    add_schedule(ts, "elsewhere", tmp_path)
    host, lines = ScheduleHost(), []
    assert st.transfer(m, "work", "ct1", maps=[f"{workspace}=/there/proj"], move=True, run=host.run,
                       run_stream=host.run_stream, out=lines.append) == 0
    [added] = schedule_calls(host)
    assert added[:2] == ["schedule", "add"] and "--workdir=/there/proj/sub" in added and "--every=1d" in added
    assert "--prompt=tidy up\nand report" in added and "--limit=600s" in added and "--replace" not in added
    assert added[added.index("--"):] == ["--", "claude", "--allow-host", "example.org", "-w", "/there/proj"]
    assert host.calls.index(added) > host.calls.index(["session", "resume", "work"]), "once it runs there"
    assert ts.schedule().load("nightly")["paused"] is True, "never two machines running the same schedule"
    assert ts.schedule().load("elsewhere")["paused"] is False
    text = "\n".join(lines)
    assert "the schedule nightly was added on ct1" in text and "paused here" in text, text


def test_a_copy_adds_it_paused_there_and_leaves_it_running_here(tmp_path, st, ts):
    _, workspace = make_session(tmp_path)
    add_schedule(ts, "nightly", workspace)
    host, lines = ScheduleHost(), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    added, paused = schedule_calls(host)
    assert added[:2] == ["schedule", "add"] and paused == ["schedule", "pause", "nightly"]
    assert ts.schedule().load("nightly")["paused"] is False
    assert "added on ct1, paused there" in "\n".join(lines)


def test_one_that_cannot_be_added_there_is_named_as_left_out_and_stays_as_it_is_here(tmp_path, st, ts):
    _, workspace = make_session(tmp_path)
    add_schedule(ts, "nightly", workspace)
    host, lines = ScheduleHost(added=(1, "", "sandbox-ai schedule: --limit: at most 24h")), []
    assert st.transfer(m, "work", "ct1", move=True, run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    text = "\n".join(lines)
    assert "not taken along: the schedule nightly" in text and "--limit: at most 24h" in text, text
    assert "schedule add" in text, "with what adds it there"
    assert ts.schedule().load("nightly")["paused"] is False, "the only one that runs is not paused"


def test_a_board_or_preset_of_this_machine_is_said_before_it_is_tried(tmp_path, st, ts, monkeypatch):
    _, workspace = make_session(tmp_path)
    monkeypatch.setattr(ts.schedule(), "check_schedule", lambda document: document)
    add_schedule(ts, "boarded", workspace, board="triage", agent=None)
    host, lines = ScheduleHost(), []
    assert st.transfer(m, "work", "ct1", run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    assert schedule_calls(host) == [] and "the schedule boarded" in "\n".join(lines) and "board triage" in "\n".join(lines)


def test_a_timer_that_is_off_there_is_turned_on_when_asked(tmp_path, st, ts):
    _, workspace = make_session(tmp_path)
    add_schedule(ts, "nightly", workspace)
    off = (0, "sandbox-ai schedule: nightly added\n  the timer is not on yet: sandbox-ai schedule enable", "")
    host, lines = ScheduleHost(added=off), []
    assert st.transfer(m, "work", "ct1", move=True, run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    assert ["schedule", "enable"] not in host.calls
    assert "its timer is off" in "\n".join(lines) and "--fix" in "\n".join(lines)
    host, lines = ScheduleHost(added=off), []
    ts.schedule().set_paused("nightly", False, lambda line: None)
    assert st.transfer(m, "work", "ct1", move=True, replace=True, fix=True, run=host.run,
                       run_stream=host.run_stream, out=lines.append) == 0
    assert ["schedule", "enable"] in host.calls and "timer was turned on" in "\n".join(lines)


def test_a_check_says_which_schedules_would_go_along_and_adds_none(tmp_path, st, ts):
    _, workspace = make_session(tmp_path)
    add_schedule(ts, "nightly", workspace)
    host, lines = ScheduleHost(), []
    assert st.transfer(m, "work", "ct1", check=True, run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    assert schedule_calls(host) == [] and "nightly" in "\n".join(lines)


def test_the_plan_of_a_session_names_its_schedules_for_a_relay(tmp_path, st, ts):
    _, workspace = make_session(tmp_path)
    add_schedule(ts, "nightly", workspace)
    plan = m.plan_json("work")
    assert [row["name"] for row in plan["schedules"]] == ["nightly"] and plan["schedules"][0]["prompt"]


def test_a_relayed_move_adds_them_at_the_target_and_pauses_them_on_the_source(tmp_path, st, ts, monkeypatch):
    _, workspace = make_session(tmp_path)
    document = add_schedule(ts, "nightly", workspace)
    argv, run, ran, got = _relay_rig(tmp_path, st, monkeypatch)
    row = {**ts.row_of(document)}

    def planned(host, words, timeout=120, **kw):
        if list(words)[:2] == ["session", "plan"]:
            return 0, json.dumps({"agent": "claude", "options": [], "schedules": [row, {"name": "../evil"}, 7]}), ""
        return run(host, words, timeout, **kw)
    said = []
    assert st.relay(m, "far", "work", "near", maps=[f"{workspace}=/there/proj"], move=True, argv=argv, run=planned,
                    out=said.append) == 0
    added = [words for host, words in ran if host == "near" and words[:2] == ["schedule", "add"]]
    assert len(added) == 1 and "--workdir=/there/proj" in added[0] and added[0][-2:] == ["--", "claude"] or \
        added[0][added[0].index("--") + 1] == "claude"
    assert ("far", ["schedule", "pause", "nightly"]) in ran, ran
    assert not any("evil" in " ".join(words) for _, words in ran), "what a host says is data: only a schedule's name"


def test_a_schedule_paused_here_arrives_paused_by_a_move(tmp_path, st, ts):
    """Live 2026-12-25: a schedule paused on the source ran again at the target of a move."""
    _, workspace = make_session(tmp_path)
    add_schedule(ts, "nightly", workspace)
    ts.schedule().set_paused("nightly", True, lambda line: None)
    host, lines = ScheduleHost(), []
    assert st.transfer(m, "work", "ct1", move=True, run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    added, paused = schedule_calls(host)
    assert added[:2] == ["schedule", "add"] and paused == ["schedule", "pause", "nightly"]
    assert "paused there as it was here" in "\n".join(lines), lines


def test_one_that_is_there_already_from_an_earlier_run_is_one_short_line(tmp_path, st, ts):
    """Live 2026-12-25: the same transfer run again warned of its own schedule, with a command to copy."""
    _, workspace = make_session(tmp_path)
    add_schedule(ts, "nightly", workspace)
    said = "sandbox-ai schedule add: there is a schedule nightly already: --replace to change it"  # (as it says it)
    host, lines = ScheduleHost(added=(1, "", said)), []
    assert st.transfer(m, "work", "ct1", move=True, run=host.run, run_stream=host.run_stream, out=lines.append) == 0
    text = "\n".join(line for line in lines if "schedule" in line)
    assert "ct1 has a schedule nightly already: it stays as it is there" in text, text
    assert "warning" not in text and "schedule add" not in text, text
    assert ts.schedule().load("nightly")["paused"] is False, "not known to be the same: this one is not touched"
