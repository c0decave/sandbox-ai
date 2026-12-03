"""The supervisor's look at the firewall's refusals no longer forks nft once a second: the sets only grow, so their
element count (asked over netlink) says when nft has to read them. Every record and its timing stay: a changed count is
read at once; nft reads anyway every DENIED_CHECK_EVERY s; a count that fails or is wrong puts the look back to nft
every second. (No wall clock: the clock and the counts are fakes.)"""
import importlib.util
import json
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_runtime_watch", ROOT / "sandbox/runtime.py")
rt = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rt)


class Setup:
    def __init__(self, tmp_path, monkeypatch):
        monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
        monkeypatch.setitem(rt.DENIED_TOGETHER, "pair", True)
        self.tmp, self.elements, self.time, self.counts_error = tmp_path, [], 0.0, None
        self.run = Mock(side_effect=self.nft)
        monkeypatch.setattr(rt.subprocess, "run", self.run)
        self.seen = set()
        self.watch = rt.DeniedWatch(counts=self.counts, clock=lambda: self.time)

    def nft(self, command, **kwargs):
        four = {"nftables": [{"set": {"name": "denied4", "elem": [{"concat": [a, "tcp", 80]} for a in self.elements]}}]}
        return Mock(returncode=0, stdout=json.dumps(four) + '\n{"nftables": []}\n')

    def counts(self):
        if self.counts_error:
            raise self.counts_error
        return (len(self.elements), 0)

    def records(self):
        log = self.tmp / "egress-denied.jsonl"
        return [json.loads(line)["address"] for line in log.read_text().splitlines()] if log.exists() else []

    def look(self, seconds=1.0):
        self.time += seconds
        self.watch.poll(self.seen)


def test_an_idle_sandbox_forks_nothing_after_the_first_look(tmp_path, monkeypatch):
    t = Setup(tmp_path, monkeypatch)
    for _ in range(25):
        t.look()
    assert t.run.call_count == 1  # (the first look: nothing known yet)
    t.look(rt.DENIED_CHECK_EVERY)
    assert t.run.call_count == 2  # (the full look now and then)
    assert t.records() == []


def test_a_refusal_is_recorded_at_the_look_after_it(tmp_path, monkeypatch):
    t = Setup(tmp_path, monkeypatch)
    t.look()
    t.elements.append("198.51.100.7")
    t.look()
    assert t.records() == ["198.51.100.7"] and t.run.call_count == 2
    t.elements.append("198.51.100.8")
    t.look()
    t.look()
    assert t.records() == ["198.51.100.7", "198.51.100.8"] and t.run.call_count == 3


def test_a_count_that_fails_sends_every_look_to_nft(tmp_path, monkeypatch):
    t = Setup(tmp_path, monkeypatch)
    t.counts_error = OSError(1, "Operation not permitted")
    t.elements.append("198.51.100.7")
    for _ in range(3):
        t.look()
    assert t.run.call_count == 3 and t.records() == ["198.51.100.7"]
    assert t.watch.trusted is False


def test_a_refusal_the_count_did_not_announce_is_recorded_and_ends_the_trust(tmp_path, monkeypatch):
    t = Setup(tmp_path, monkeypatch)
    t.watch.counts = lambda: (0, 0)  # (a count that never moves)
    t.look()
    t.elements.append("198.51.100.9")
    t.look()  # (not asked: the count says nothing new)
    assert t.records() == []
    t.look(rt.DENIED_CHECK_EVERY)  # the full look finds it
    assert t.records() == ["198.51.100.9"] and t.watch.trusted is False
    before = t.run.call_count
    t.look()
    t.look()
    assert t.run.call_count == before + 2


def test_a_look_nft_could_not_start_is_asked_again_at_once(tmp_path, monkeypatch):
    t = Setup(tmp_path, monkeypatch)
    t.look()
    t.elements.append("198.51.100.7")
    good = t.run.side_effect
    t.run.side_effect = BlockingIOError(11, "Resource temporarily unavailable")
    t.look()
    assert t.records() == []
    t.run.side_effect = good
    t.look()
    assert t.records() == ["198.51.100.7"]
