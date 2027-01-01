"""The human's kill switch (sandbox-ai net cut) and the limits of the questions of an MCP server of a session's network
(review G of 0.2.80, two open items):
  - the cut reaches a session server live: while it holds the gate neither pins nor asks (lookups fail, refusals are
    only recorded), the watch empties the released chain of the server's table (which ends the connections its pins
    carried) and puts a rule at its head that rejects what the mode cuts; lifted, everything is pinned again from the
    session's policy and what was released and answered - a cut is temporary;
  - "internet" servers are cut the same way (the runs that reach them hold the cut);
  - the questions are limited as the agent's broker is (20 open, 500 per run, over every connection of the run), a
    refusal past the limit is recorded and said once, and the questions a killed guard left open are closed."""
import importlib.util
import json
import os
from pathlib import Path
import queue
import threading
import time

import pytest

from mcp_source import mcp_source  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("sandbox_vpn_runtime_cut_test", "vpn_runtime.py")
eg = load("sandbox_mcp_egress_cut_test", "mcp_egress.py")
sm = eg.session_module()
PUBLIC = "93.184.216.34"
OTHER = "1.1.1.1"


class Rig:
    def __init__(self, tmp_path, names=(), server="playwright"):
        self.directory = tmp_path / "run"
        (self.directory / "approvals").mkdir(parents=True, exist_ok=True)
        self.pins, self.said, self.records = [], [], []
        self.resolver, self.looked = {}, []
        self.state = {"names": list(names), "wildcards": [], "nets": []}
        policy = sm.Policy(lambda: self.state, kept=lambda: self.gate.decisions["allow"])
        questions = sm.Questions(self.directory, {"server": server, "instance": server, "session": "demo",
                                                  "run": "run-1"})
        self.gate = sm.Gate(policy, questions, self.pin, self.lookup, None, None, self.said.append, time.monotonic,
                            server, record=self.records.append)

    def lookup(self, name):
        self.looked.append(name)
        return self.resolver.get(name, [])

    def pin(self, addresses, port):
        self.pins += [(a, port) for a in addresses]
        return True

    def questions(self):
        return [json.loads(p.read_text()) for p in sorted((self.directory / "approvals").glob("*.json"))]

    def answer(self, ident, decision, scope="once"):
        (self.directory / "approvals" / f"{ident}.answer").write_text(json.dumps({"decision": decision, "scope": scope}))


# --- what a mode means for a server ------------------------------------------------------------------------------------

@pytest.mark.parametrize("mode, effect", [
    (None, None), ("off", None), ("remote", "public"), ("local", "local"), ("api", "all"), ("all", "all"),
    ("remote+local", "all"), ("api+remote", "all"), ("local+remote", "all"), ("nonsense", None), (3, None)])
def test_a_mode_means_what_it_means_for_the_agent_for_a_server_of_the_internet(mode, effect):
    assert sm.cut_effect(mode) == effect


def test_the_cut_of_a_run_is_read_from_its_directory_and_the_strongest_holds(tmp_path):
    one, two = tmp_path / "one", tmp_path / "two"
    one.mkdir()
    two.mkdir()
    read = sm.cut_reader(lambda: [one, two, tmp_path / "gone"])
    assert read() is None
    (one / "cut.json").write_text(json.dumps({"mode": "local", "cuts": {}}))
    assert read() == "local"
    (two / "cut.json").write_text(json.dumps({"mode": "remote"}))
    assert read() == "all", "the internet and the local network cut together: everything"
    (two / "cut.json").write_text("{damaged")
    assert read() == "all", "one that cannot be read is the strongest cut: a record a full disk cut short"
    (two / "cut.json").unlink()
    assert read() == "local"


# --- the gate while it is cut ---------------------------------------------------------------------------------------------

def test_while_cut_a_lookup_fails_and_nothing_is_pinned_or_asked(tmp_path):
    rig = Rig(tmp_path, names=["api.example.com"])
    rig.resolver["api.example.com"] = [PUBLIC]
    assert rig.gate.query("api.example.com", 1)[0] == 0 and rig.pins == [(PUBLIC, 443)]
    rig.gate.set_cut(True)
    rig.pins.clear()
    rig.looked.clear()
    assert rig.gate.query("api.example.com", 1) == (sm.SERVFAIL, [])
    assert rig.gate.query("evil.example.net", 1) == (sm.SERVFAIL, [])
    assert rig.gate.refused(OTHER, "tcp", 443) is None
    assert rig.looked == [] and rig.pins == [] and rig.questions() == [], "no lookup, no pin, no question"


def test_an_answer_that_comes_while_cut_is_applied_when_it_is_lifted(tmp_path):
    rig = Rig(tmp_path)
    ident = rig.gate.refused(OTHER, "tcp", 8443)
    rig.gate.set_cut(True)
    rig.answer(ident, "allow", "once")
    assert rig.gate.poll() == 0 and rig.pins == []
    rig.gate.set_cut(False)
    assert rig.gate.poll() == 1 and rig.pins[-1:] == [(OTHER, 8443)]


def test_when_the_cut_is_lifted_what_the_session_may_reach_is_pinned_again(tmp_path):
    rig = Rig(tmp_path, names=["api.example.com", "gone.example.com"])
    rig.resolver.update({"api.example.com": [PUBLIC], "gone.example.com": ["8.8.8.8"]})
    rig.gate.query("api.example.com", 1)
    rig.gate.query("gone.example.com", 1)
    ident = rig.gate.refused(OTHER, "tcp", 8443)
    rig.answer(ident, "allow", "once")
    rig.gate.poll()
    rig.gate.grant("released.example.com", 443)  # (mcp allow --allow-host, allowed once)
    rig.gate.addresses["released.example.com"] = ["9.9.9.9"]
    rig.gate.set_cut(True)
    assert rig.gate.opened == set(), "what the table held is gone with the flush"
    rig.state["names"] = ["api.example.com"]  # (the session no longer holds the other: not pinned again)
    rig.pins.clear()
    rig.gate.set_cut(False)
    assert sorted(rig.pins) == [(OTHER, 8443), ("9.9.9.9", 443), (PUBLIC, 443)]
    assert rig.gate.query("api.example.com", 1)[0] == 0 and rig.looked.count("api.example.com") == 2


def test_a_pin_that_began_before_the_cut_is_not_remembered_as_open_after_it(tmp_path):
    rig = Rig(tmp_path)
    started, go = threading.Event(), threading.Event()

    def slow(addresses, port):
        started.set()
        go.wait(5)
        return True
    rig.gate.pin = slow
    worker = threading.Thread(target=rig.gate.pin_all, args=([PUBLIC], 443))
    worker.start()
    started.wait(5)
    rig.gate.set_cut(True)
    go.set()
    worker.join(5)
    assert rig.gate.opened == set(), "the table was emptied after that pin: it must be pinned again"


# --- the watch: the table is flushed ---------------------------------------------------------------------------------------

class FakeWatcher:
    """egress-watch as a process: says watching, answers each line it is written."""

    def __init__(self, problem=None):
        self.lines, self.written, self.problem = queue.Queue(), [], problem
        self.lines.put(json.dumps({"watching": True}) + "\n")
        self.stdout = iter(self.lines.get, None)
        self.stdin = self

    def write(self, text):
        message = json.loads(text)
        ident = {"id": message.pop("id")} if "id" in message else {}  # (its answer repeats the request's number)
        self.written.append(message)
        if "flush" in message:
            self.lines.put(json.dumps({"problem": self.problem, **ident} if self.problem else
                                      {"flushed": message["flush"], **ident}) + "\n")
        elif "release" in message:
            self.lines.put(json.dumps({"released": message["release"], **ident}) + "\n")

    def flush(self):
        pass

    def close(self):
        self.lines.put(None)

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


def watch_of(tmp_path, kind, cut, gate=None, **config):
    fake = FakeWatcher(**config.pop("fake", {}))
    full = {"kind": kind, "hosts": [], "allow_private": [], "allow_tcp": [], "server": "web",
            "log": str(tmp_path / "egress-refused.jsonl"), "released": str(tmp_path / "egress-released.json"), **config}
    watch = eg.Watch.started(full, ["egress-watch"], popen=lambda command, **o: fake, own=["198.51.99.4"],
                             every=3600, gate=gate, cut=cut)
    return watch, fake


def flushes(fake):
    return [m["flush"] for m in fake.written if "flush" in m]


def test_a_cut_flushes_the_table_blocks_it_and_the_lift_opens_it_again_from_the_policy_and_the_releases(tmp_path):
    rig = Rig(tmp_path, names=["api.example.com"])
    rig.resolver["api.example.com"] = [PUBLIC]
    (tmp_path / "egress-released.json").write_text(json.dumps({"allow_tcp": ["192.168.1.33:27042"]}))
    mode = [None]
    watch, fake = watch_of(tmp_path, "session", lambda: mode[0], rig.gate)
    rig.gate.query("api.example.com", 1)
    assert flushes(fake) == [] and fake.written[0] == {"release": {
        "allow_tcp": ["192.168.1.33:27042"], "allow_private": [], "pins": []}}
    released = len(fake.written)
    rig.pins.clear()
    mode[0] = "all"
    assert watch.look_at_cut() is True
    assert flushes(fake) == [{"block": "all", "own": []}] and rig.gate.cutting is True
    assert watch.release() is False and len(fake.written) == released + 1, "nothing opened while cut (the flush only)"
    assert watch.look_at_cut() is False, "nothing changed: nothing sent"
    mode[0] = None
    assert watch.look_at_cut() is True
    assert flushes(fake) == [{"block": "all", "own": []}, {"block": None, "own": []}] and rig.gate.cutting is False
    assert fake.written[-1] == {"release": {"allow_tcp": [], "allow_private": [], "pins": [[PUBLIC, 443]]}}, \
        "the server's name is pinned again at once"
    assert watch.release() is True and fake.written[-1] == {"release": {
        "allow_tcp": ["192.168.1.33:27042"], "allow_private": [], "pins": []}}, "the release comes back after a cut"
    watch.close()


def test_a_server_that_starts_while_cut_starts_behind_the_block(tmp_path):
    watch, fake = watch_of(tmp_path, "internet", lambda: "public")
    assert flushes(fake) == [{"block": "public", "own": []}]
    assert fake.written.index({"flush": {"block": "public", "own": []}}) == 0, "before anything is released"
    watch.close()


def test_a_local_cut_names_this_hosts_addresses_and_leaves_the_gate_asking(tmp_path):
    rig = Rig(tmp_path, names=["api.example.com"])
    rig.resolver["api.example.com"] = [PUBLIC]
    watch, fake = watch_of(tmp_path, "session", lambda: "local", rig.gate)
    assert flushes(fake) == [{"block": "local", "own": ["198.51.99.4"]}]
    assert rig.gate.cutting is False and rig.gate.query("api.example.com", 1)[0] == 0, "the internet stays"
    watch.close()


def test_a_flush_the_table_does_not_take_is_tried_again_and_the_gate_stays_closed(tmp_path, capsys):
    rig = Rig(tmp_path)
    watch, fake = watch_of(tmp_path, "session", lambda: "all", rig.gate, fake={"problem": "nft refused the flush"})
    assert watch.cut_held is None and rig.gate.cutting is True, "fail closed"
    assert "kill switch could not be applied" in capsys.readouterr().err
    fake.problem = None
    assert watch.look_at_cut() is True and watch.cut_held == "all"
    watch.close()


def test_a_cut_that_cannot_be_read_changes_nothing(tmp_path):
    def broken():
        raise OSError("gone")
    watch, fake = watch_of(tmp_path, "session", broken)
    assert flushes(fake) == []
    watch.close()


# --- the rules of the flush -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("block", ["all", "public", "local"])
def test_the_flush_empties_the_chain_and_blocks_what_the_mode_cuts_recording_it(block):
    text = rt.egress_flush_rules({"block": block, "own": ["198.51.99.4"]})
    lines = text.splitlines()
    assert lines[0] == f"flush chain inet {rt.EGRESS_TABLE} released"
    assert lines[1:3] == [f"flush set inet {rt.EGRESS_TABLE} {name}" for name in rt.EGRESS_REFUSED_SETS]
    assert all(line.startswith(f"add rule inet {rt.EGRESS_TABLE} released ") for line in lines[3:])
    rejects = [line for line in lines if line.endswith(rt.EGRESS_REJECT)]
    assert len(rejects) == 2 and "add @refused4" in text and "add @refused6" in text
    if block == "public":
        assert "ip daddr != {" in text and "10.0.0.0/8" in text
    if block == "local":
        assert "ip daddr { " in text and "198.51.99.4" in text and "!=" not in text
    if block == "all":
        assert "daddr" not in " ".join(rejects)


def test_the_lift_only_flushes_and_a_wrong_block_is_refused():
    assert rt.egress_flush_rules({"block": None}) == (
        f"flush chain inet {rt.EGRESS_TABLE} released\nflush set inet {rt.EGRESS_TABLE} refused4\n"
        f"flush set inet {rt.EGRESS_TABLE} refused6\n")
    with pytest.raises(ValueError):
        rt.egress_flush_rules({"block": "everything"})


def test_the_watch_process_flushes_with_nft_and_says_so():
    ran, said = [], []

    class Done:
        returncode, stdout, stderr = 0, "", ""
    lines = iter([[json.dumps({"flush": {"block": "all"}})], None])
    out = type("Out", (), {"write": lambda s, t: said.append(json.loads(t)), "flush": lambda s: None})()
    rt.egress_watch_command(None, out, run=lambda command, data=None: ran.append((command, data)) or Done(),
                            receive=lambda seconds: next(lines), every=0.01)
    flushed = [r for r in ran if r[0] == ["nft", "-f", "-"]]
    assert flushed and flushed[0][1].startswith("flush chain")
    assert {"flushed": {"block": "all"}} in said


def test_what_the_table_refused_before_a_flush_is_said_again_when_it_is_refused_after_it():
    """The flush empties what was opened: an address the gate had opened when the table refused it (one the session's
    allow-list holds as an address: --allow, --allow-tcp; a connection to an address without a lookup) is refused
    again - and the watch, which says a refusal once, never said it again: after `net cut off` the server could not
    reach it until it was started anew, nor was a destination it first tried during the cut ever asked about (review
    0.2.81 b). The flush forgets what was refused: the next refusal is new."""
    refused, said, ran = [{(PUBLIC, "tcp", 8443)}], [], []

    class Done:
        returncode, stdout, stderr = 0, "", ""

    def run(command, data=None):
        ran.append(data)
        if data and all(f"flush set inet {rt.EGRESS_TABLE} {name}\n" in data for name in rt.EGRESS_REFUSED_SETS):
            refused[0] = set()
        return Done()
    steps = iter([[json.dumps({"flush": {"block": None}})], "the server tries again", [], None])

    def receive(seconds):
        step = next(steps)
        if isinstance(step, str):
            refused[0] = {(PUBLIC, "tcp", 8443)}
            return []
        return step
    rt.watch_loop(lambda: set(refused[0]), receive, 0.01, set(), lambda **fields: said.append(fields), run, {},
                  threading.Lock())
    assert [fields for fields in said if "refused" in fields] == [{"refused": [PUBLIC, "tcp", 8443]}] * 2
    assert {"flushed": {"block": None}} in said


# --- an "internet" server is cut by the runs that reach it ----------------------------------------------------------------

def test_an_internet_server_takes_the_cut_of_the_runs_that_reach_it(tmp_path):
    cut_run, other = tmp_path / "a", tmp_path / "b"
    cut_run.mkdir()
    other.mkdir()
    (cut_run / "cut.json").write_text(json.dumps({"mode": "remote"}))
    runs = {"run-a": {"directory": str(cut_run), "mcp_servers": ["web"]},
            "run-b": {"directory": str(other), "mcp_servers": ["fetch"]},
            "mcp-web": {"directory": str(other), "kind": "mcp", "mcp_servers": ["web"]},
            "run-c": {"directory": str(other), "mcp_servers": ["web"], "mcp_instances": {"web": "web.1234abcd"}}}
    read = eg.cut_source({"kind": "internet", "server": "web"}, running=lambda: runs)
    assert read() == "public"
    assert eg.cut_source({"kind": "internet", "server": "web.1234abcd"}, running=lambda: runs)() is None, \
        "its instance is the one the run's own limits name"
    assert eg.cut_source({"kind": "lan", "server": "web"}) is None and eg.cut_source({"kind": "hosts"}) is None


def test_a_session_server_reads_the_cut_of_the_run_of_its_session(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    (run / "cut.json").write_text(json.dumps({"mode": "all"}))
    session = {"key": "start-1", "kind": "start"}
    config = eg.egress_config({"network": "full", "session": session}, server="web", state=tmp_path, session=session)
    original = eg.resolve_session
    eg.resolve_session = lambda held, running=None: {"key": "start-1", "run": "r", "directory": str(run)}
    try:
        assert eg.cut_source(config)() == "all"
    finally:
        eg.resolve_session = original


# --- the limits of the questions --------------------------------------------------------------------------------------------

def test_the_questions_are_limited_like_the_brokers_over_every_connection_of_the_run(tmp_path):
    runtime = load("sandbox_runtime_limits_test", "runtime.py")
    assert (sm.OPEN_QUESTIONS, sm.RUN_QUESTIONS) == (runtime.OPEN_QUESTIONS, runtime.RUN_QUESTIONS)
    rig = Rig(tmp_path)
    for index in range(sm.OPEN_QUESTIONS + 7):
        rig.gate.query(f"n{index}.evil.example.com", 1)
    assert len(rig.questions()) == sm.OPEN_QUESTIONS
    other = sm.Questions(rig.directory, {"server": "playwright", "instance": "playwright"})
    assert other.ask({"name": "x.example.com", "port": 443}) is None and other.limited == "open", \
        "a second connection of the run has no fresh budget of open questions"


def test_the_total_of_a_run_holds_over_reconnections_and_is_said_once(tmp_path, monkeypatch):
    monkeypatch.setattr(sm, "RUN_QUESTIONS", 5)
    first = Rig(tmp_path)
    for index in range(5):
        ident = first.gate.refused(f"198.51.100.{index + 1}", "tcp", 443)
        first.answer(ident, "deny", "once")
        first.gate.poll()
    again = Rig(tmp_path)  # (the server reconnected: a new connection of the same run)
    assert again.gate.refused("198.51.100.99", "tcp", 443) is None
    assert again.gate.query("late.evil.example.com", 1) == (sm.NXDOMAIN, [])
    assert len(first.questions()) == 5
    assert [r["address"] for r in again.records] == ["198.51.100.99", "late.evil.example.com"]
    assert all("5 questions of this run" in r["why"] for r in again.records)
    said = [t for t in first.said + again.said if "nothing more is asked" in t]
    assert len(said) == 1, "said once for the run, not at each refusal and not by each connection"


def test_the_browsers_questions_are_counted_apart(tmp_path, monkeypatch):
    monkeypatch.setattr(sm, "RUN_QUESTIONS", 2)
    rig = Rig(tmp_path)
    (rig.directory / "approvals" / "1-1-1.json").write_text(json.dumps({"id": "1-1-1", "kind": "browser"}))
    assert rig.gate.refused(OTHER, "tcp", 443) is not None and rig.gate.refused(OTHER, "tcp", 444) is not None
    assert rig.gate.refused(OTHER, "tcp", 445) is None


def test_the_count_of_the_run_is_one_file_of_its_directory_with_no_fixed_temporary_name(tmp_path):
    rig = Rig(tmp_path)
    rig.gate.refused(OTHER, "tcp", 443)
    assert json.loads((rig.directory / sm.COUNT_FILE).read_text())["asked"] == 1
    assert oct((rig.directory / sm.COUNT_FILE).stat().st_mode & 0o777) == "0o600"


def test_the_questions_a_killed_guard_left_open_are_closed_by_the_next_connection(tmp_path):
    rig = Rig(tmp_path)
    ident = rig.gate.refused(PUBLIC, "tcp", 8443)
    path = rig.directory / "approvals" / f"{ident}.json"
    dead = json.loads(path.read_text())
    assert dead["pid"] == os.getpid()
    dead["pid"] = 2 ** 22 + 12345  # (no such process)
    path.write_text(json.dumps(dead))
    living = rig.gate.refused(OTHER, "tcp", 8443)  # (this guard's own: alive)
    successor = Rig(tmp_path)
    successor.gate.close()  # (its end, or its start: sweep)
    done = json.loads((rig.directory / "approvals" / f"{ident}.done").read_text())
    assert done["decision"] == "deny" and "killed" in done["reason"]
    assert not (rig.directory / "approvals" / f"{living}.done").exists(), "a live connection's question stays open"
    assert sm.sweep_questions(rig.directory, "playwright") == 0, "closed once"


def test_a_sweep_leaves_other_instances_and_other_kinds_alone(tmp_path):
    folder = tmp_path / "approvals"
    folder.mkdir()
    (folder / "1.json").write_text(json.dumps({"id": "1", "kind": "mcp-egress", "instance": "other", "pid": 2 ** 22 + 7}))
    (folder / "2.json").write_text(json.dumps({"id": "2", "kind": "browser", "instance": "web", "pid": 2 ** 22 + 7}))
    (folder / "3.json").write_text(json.dumps({"id": "3", "kind": "mcp-egress", "instance": "web"}))
    assert sm.sweep_questions(tmp_path, "web") == 0 and not list(folder.glob("*.done"))


def test_the_instance_is_swept_at_its_start_and_its_stop(tmp_path):
    source = mcp_source()
    assert source.count("sweep_instance(") == 2
    state = tmp_path / "state"
    (state / "approvals").mkdir(parents=True)
    (state / "approvals" / "9.json").write_text(json.dumps({"id": "9", "kind": "mcp-egress", "instance": "web",
                                                             "pid": 2 ** 22 + 9}))
    assert eg.sweep_instance("web", state, running=lambda: {}) == 1
