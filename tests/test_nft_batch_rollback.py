"""A change of the firewall that fails half-way is undone (0.2.83, review of the firewall).

A change of a run goes to nft in several calls when it is long (runtime.ELEMENTS_PER_CALL). The old single script was all
or nothing, so "nft did not finish; nothing was changed" was true. With several calls the first ones were applied
when a later one failed: those destinations stayed open (or closed) although the human was told the change failed.
Now `_commit` walks back through the calls it made, the last first, with the inverse of each (an element added is taken
back, one taken back is added, the rules are the ones before): every step is a state the change itself passed through,
none lets through more than the old state or the failed one, and the end is the old state - so the sentence is true. If
the undoing fails too, the error says what the firewall holds now. Also here: a retry after a commit that stayed
half-done is never stuck on "conflicting intervals" (the set's old elements go before the new ones come, where its chain
does nothing yet). The kernel's own words for the sets: tests/test_nft_batch_live.py (CI); nft_sim answers as nft does for
a missing element and an overlapping interval."""
import copy
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nft_sim  # noqa: E402
import test_nft_batch_size as T  # noqa: E402

rt = T.rt

ADDRESSES = [f"192.0.2.{i}" for i in range(1, 41, 2)] + [f"198.51.100.{i}" for i in range(1, 25, 2)] + \
    [f"2001:db8::{i:x}" for i in range(1, 9)]
PROBES = [*ADDRESSES, "192.0.2.4", "10.0.0.5", "203.0.113.9"]
NARROW = {"all": False, "nets": [], "https": ADDRESSES[:6], "tcp": [], "dns": [], "loopback": [8080]}   # (the start's has 10)
WIDE = {"all": False, "nets": [], "https": ADDRESSES[:9], "tcp": [], "dns": [], "loopback": [8080]}


def held(run):
    """What the run's mirror says its sets hold (an empty set is none)."""
    return {name: found for name, found in run.loaded.items() if found}


def verdicts(table):
    return {(a, p): table.verdict(nft_sim.Packet(a, "tcp", p)) for a in PROBES for p in (443, 80)}


class Flaky(T.Kernel):
    """The kernel of test_nft_batch_size, in which the calls numbered FAIL (counted from ARM on) are refused as a call
    nft refuses one: nothing of it is applied. WATCH(verdicts) is told the verdicts after every call that was applied."""

    def __init__(self, start):
        super().__init__(start=start)
        self.number, self.fail, self.watch, self.armed = 0, set(), None, False

    def __call__(self, script):
        if self.armed:
            number, self.number = self.number, self.number + 1
            if number in self.fail:
                raise OSError("nft said no")
        super().__call__(script)
        if self.armed and self.watch:
            self.watch(verdicts(self.table))

    def arm(self, fail=()):
        self.armed, self.number, self.fail = True, 0, set(fail)

    def snapshot(self):
        return copy.deepcopy((self.table.members, self.table.chains, self.table.ranges))


def scenario(name, monkeypatch):
    """(run, kernel, op): a run whose firewall started with ADDRESSES, primed as NAME says, and the change that follows."""
    monkeypatch.setattr(rt, "ELEMENTS_PER_CALL", 1 if name.startswith("cut") else 4)  # (the cut's sets are short)
    kernel = Flaky(ADDRESSES[:10])
    run = T.network(kernel, ADDRESSES[:10])
    run.change({"op": "allow", "https": ["203.0.113.9"]})  # (the rules of a first commit are the ones a failing one goes back to)
    if name == "allow":
        return run, kernel, lambda: run.change({"op": "allow", "https": ADDRESSES[10:], "nets": ["10.0.0.0/8"]})
    if name == "revoke":
        run.change({"op": "allow", "https": ADDRESSES[10:]})
        return run, kernel, lambda: run.change({"op": "revoke", "https": ADDRESSES[10:30]})
    if name == "mode on":
        return run, kernel, lambda: run.set_base(NARROW)
    if name == "mode wider":
        run.set_base(NARROW)
        return run, kernel, lambda: run.set_base(WIDE)
    if name == "mode off":
        run.set_base(NARROW)
        return run, kernel, lambda: run.set_base(None)
    if name == "cut on":
        return run, kernel, lambda: run.set_cut("api")
    if name == "cut off":
        run.set_cut("api")
        return run, kernel, lambda: run.set_cut("off")
    raise AssertionError(name)


NAMES = ["allow", "revoke", "mode on", "mode wider", "mode off", "cut on", "cut off"]


def calls_of(name, monkeypatch):
    """How many calls to nft the change of NAME makes, and the kernel it leaves (members, chains)."""
    run, kernel, op = scenario(name, monkeypatch)
    kernel.arm()
    op()
    return kernel.number, kernel.snapshot()[:2]


@pytest.mark.parametrize("name", NAMES)
def test_a_call_that_fails_at_any_point_leaves_the_firewall_as_it_was(name, monkeypatch):
    total, after = calls_of(name, monkeypatch)
    assert total >= 1
    for k in range(total):
        run, kernel, op = scenario(name, monkeypatch)
        old, old_loaded, old_state = kernel.snapshot(), held(run), copy.deepcopy(run.state)
        old_verdicts, old_active = verdicts(kernel.table), dict(run.active)
        seen = []
        kernel.watch = seen.append
        kernel.arm(fail=[k])
        with pytest.raises(OSError, match="nft said no"):
            op()
        # what it did is gone: the same sets, the same rules, the same verdicts, and the mirror says so
        assert kernel.snapshot() == old, (name, k)
        assert held(run) == old_loaded and run.active == old_active and run.state == old_state, (name, k)
        assert verdicts(kernel.table) == old_verdicts, (name, k)
        # no step of the undoing let through what neither the old state nor the failed one did
        failed = seen[k - 1] if k else old_verdicts  # (the state when call K was refused: after calls 0..K-1)
        for step in seen[k:]:
            for packet, verdict in step.items():
                assert verdict != "accept" or old_verdicts[packet] == "accept" or failed[packet] == "accept", \
                    (name, k, packet)
        # asked again, with nft well, the change comes out as it does without a failure (the mirror was right: no
        # element taken back that is not there, none added that overlaps)
        kernel.watch, kernel.armed = None, False
        op()
        assert kernel.snapshot()[:2] == after, (name, k)


@pytest.mark.parametrize("name", NAMES)
def test_an_undoing_that_fails_too_says_what_the_firewall_holds_and_the_next_change_finishes(name, monkeypatch):
    total, after = calls_of(name, monkeypatch)
    said = 0
    for k in range(1, total):  # (the undoing starts at the call before K; K = 0 has nothing to undo)
        run, kernel, op = scenario(name, monkeypatch)
        old = kernel.snapshot()[0]
        kernel.arm(fail=[k, k + 1])
        with pytest.raises(OSError) as raised:
            op()
        message = str(raised.value)
        assert "nothing was changed" not in message and "undo" in message, (name, k, message)
        held = kernel.table.members
        more = sum(len(held[n] - old[n]) for n in held)
        fewer = sum(len(old[n] - held[n]) for n in held)
        counted = re.search(r"holds (\d+) entries more and (\d+) fewer", message)
        assert counted and (int(counted[1]), int(counted[2])) == (more, fewer), (name, k, message, more, fewer)
        said += 1
        assert run.state != {} and isinstance(run.loaded, dict)
        kernel.armed = False
        op()  # (the mirror is what the kernel holds: no refused element, no conflict)
        assert kernel.snapshot()[:2] == after, (name, k)
    assert said


@pytest.mark.parametrize("first", ["cut", "allow"])
def test_the_first_change_of_a_run_goes_back_to_the_empty_chains_the_launcher_made(first, monkeypatch):
    """review 72: the rules before the first change of a run were not kept (rules_applied None), so a first change that
    failed after its rules call could not be undone - the new rules stayed in place. The launcher makes the chains the
    run changes empty (firewall_rules): that is what a first change goes back to, so it is undone like any other."""
    monkeypatch.setattr(rt, "ELEMENTS_PER_CALL", 4)
    change = (lambda run: run.set_cut("api")) if first == "cut" else \
        (lambda run: run.change({"op": "allow", "https": ADDRESSES[10:], "nets": ["10.0.0.0/8"]}))
    kernel = Flaky(ADDRESSES[:10])
    run = T.network(kernel, ADDRESSES[:10])
    kernel.arm()
    change(run)
    total, after = kernel.number, kernel.snapshot()[:2]
    assert total >= 2
    for k in range(total):
        kernel = Flaky(ADDRESSES[:10])
        run = T.network(kernel, ADDRESSES[:10])
        old, old_verdicts, old_active = kernel.snapshot(), verdicts(kernel.table), dict(run.active)
        kernel.arm(fail=[k])
        with pytest.raises(OSError, match="nft said no"):
            change(run)
        assert verdicts(kernel.table) == old_verdicts, (first, k)
        assert kernel.snapshot()[0] == old[0] and run.active == old_active and not held(run), (first, k)
        assert {name: rules for name, rules in kernel.snapshot()[1].items() if rules} == \
            {name: rules for name, rules in old[1].items() if rules}, (first, k)  # (an empty cut_MODE chain may stay)
        kernel.armed = False
        change(run)  # the same change finishes it
        assert kernel.snapshot()[:2] == after, (first, k)


def test_a_retry_after_a_commit_that_stayed_half_done_is_never_stuck_on_conflicting_intervals(monkeypatch):
    """review of 0.2.83: the sets of a mode that starts were added before its rules and taken back after them, so after a
    commit that failed between the two (and could not be undone) the next one added a wider network first - nft: conflicting
    intervals - and every retry failed the same way."""
    monkeypatch.setattr(rt, "ELEMENTS_PER_CALL", 1)
    start = ["192.0.2.10", "10.0.0.0/8"]
    narrow = {"all": False, "nets": [], "https": ["10.1.0.0/16", "10.2.0.0/16"], "tcp": [], "dns": [], "loopback": [8080]}
    wide = {"all": False, "nets": [], "https": ["10.0.0.0/8"], "tcp": [], "dns": [], "loopback": [8080]}
    probe = Flaky(start)
    T.network(probe, start).set_base(narrow)
    rules_call = next(n for n, script in enumerate(probe.calls) if "add rule inet agent_sandbox mode drop" in script)
    assert rules_call >= 1  # (a call before the one with the rules)
    kernel = Flaky(start)
    run = T.network(kernel, start)
    kernel.arm(fail=range(rules_call, 1000))  # the first set's call is in; the rules' call and the undoing are refused
    with pytest.raises(OSError):
        run.set_base(narrow)
    assert kernel.table.members["mode_https4"]  # (what the sets hold: the narrow list's networks)
    kernel.armed = False
    run.set_base(wide)  # not "conflicting intervals specified"
    assert {str(n) for (n,) in kernel.table.members["mode_https4"]} == {"10.0.0.0/8"}


def test_the_plan_for_a_chain_that_does_nothing_yet_takes_back_before_it_adds():
    chain = ["flush chain inet agent_sandbox mode"]
    plan = rt.commit_plan([(chain, {"mode_https4": ["10.0.0.0/8"]}, False, True)],
                          {"mode_https4": frozenset(["10.1.0.0/16", "10.2.0.0/16"])})
    effects = [effect[:2] for _, found in plan for effect in found]
    assert effects == [("delete", "mode_https4"), ("add", "mode_https4")]
    text = "".join(script for script, _ in plan)
    assert text.index("delete element") < text.index("add element") < text.index("flush chain")
    # where the chain stops doing anything the set is taken back after the rules, as before
    plan = rt.commit_plan([(chain, {"mode_https4": []}, True, False)], {"mode_https4": frozenset(["10.1.0.0/16"])})
    text = "".join(script for script, _ in plan)
    assert text.index("flush chain") < text.index("delete element")


TOR_SETTINGS = {**T.SETTINGS, "tor": True, "bypass": [[f"192.168.1.{i}", 22] for i in range(1, 11)]}


@pytest.mark.parametrize("before, after", [("api", "local"), ("local", "api"), ("local", "off"), ("remote", "local")])
def test_a_cut_split_over_calls_never_lets_a_bypass_target_through_that_both_cuts_refuse(before, after, monkeypatch):
    """review 72: the kill switch's "local" cut behind Tor refuses its bypass targets by the set cut_bypass_tcp4, but
    commit_ops took that set for one that lets through (DENY_SETS held only "refused"): from the "api" cut (everything
    refused) to "local" the rules came first and the targets after them, call by call - a LAN target was let through
    for a moment that the old cut and the new one both refuse. Where a cut refuses by a set, its elements come before
    the rules and go after them, whatever the set is called."""
    monkeypatch.setattr(rt, "ELEMENTS_PER_CALL", 1)
    kernel = Flaky(ADDRESSES[:10])
    run = T.network(kernel, ADDRESSES[:10])
    run.cut_settings = rt.cut_settings(TOR_SETTINGS)
    run.change({"op": "allow", "https": ["203.0.113.9"]})
    run.set_cut(before)
    targets = [nft_sim.Packet(address, "tcp", port) for address, port in TOR_SETTINGS["bypass"]]

    def cut(packet):
        return kernel.table.run("cut", packet) in ("drop", "reject")
    old = [cut(packet) for packet in targets]
    seen = []
    kernel.watch = lambda _: seen.append([cut(packet) for packet in targets])
    kernel.arm()
    run.set_cut(after)
    new = [cut(packet) for packet in targets]
    assert len(seen) > 2 or {before, after} == {"remote", "local"}  # (split over calls; both cuts keep the same targets)
    for step in seen:
        for at, refused in enumerate(step):
            assert refused or not old[at] or not new[at], (before, after, TOR_SETTINGS["bypass"][at], seen)
