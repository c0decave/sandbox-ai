"""A connection question is about the name the connection claims as well as its address (approvals reviews
2026-12-20, F1-F4 and E3): nothing that answers it by itself - a release seen while it waits (ApprovalBroker.covered,
released_late), a name that follows its addresses (NameFollow.claim), an answer given to another connection of the
same address (the question's slot, a late "allow once") - lets a connection through for a name nobody released or
allowed.

The real ApprovalBroker, RuntimeNetwork and NameFollow; end to end the real ProxyServer with real TLS (the Shared CDN
harness of tests/test_review_080_runtime.py: one address that serves many names) with the real broker as its asker."""
import json
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import test_review_080_runtime as cdn  # noqa: E402  (the Shared harness: a real proxy in front of a CDN address)

rt = cdn.rt
SHARED = cdn.SHARED          # the CDN address (the Shared harness's): example.test, other.test ... are served there
PIN = "192.0.2.20"           # another address of example.test (its pin)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")


def network_with(base):
    return rt.RuntimeNetwork(base, None, lambda *_: None)


def connect(address, host=None, port=443):
    return {"destination": f"{address}:{port}", "address": address, "port": port, "protocol": "tls",
            **({"host": host} if host else {})}


def found(directory, suffix):
    return [json.loads(path.read_text()) for path in sorted(Path(directory).glob(f"*{suffix}"))]


def wait_for(condition, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return False


def answer(directory, ident, decision="allow", scope="once", **more):
    (Path(directory) / f"{ident}.answer").write_text(json.dumps({"decision": decision, "scope": scope, **more}))


# --- F1: an address open only for names covers no stranger ------------------------------------------------------------

def test_an_address_open_only_for_names_is_not_open_directly():
    network = network_with({"https": [f"{SHARED}/32"], "tcp": [["192.0.2.30", 8443]], "nets": ["198.51.100.0/24"]})
    network.followed[("192.0.2.40", 443)] = {"example.test"}
    network.by_name[("192.0.2.50", 443)] = {"example.test"}
    assert network.allows(SHARED, 443) and not network.allows_directly(SHARED, 443)          # a released name's
    assert network.allows("192.0.2.40", 443) and not network.allows_directly("192.0.2.40", 443)  # followed
    assert not network.allows_directly("192.0.2.50", 443)                                     # opened by name
    assert network.allows_directly("192.0.2.30", 8443) and not network.allows_directly("192.0.2.30", 443)
    assert network.allows_directly("198.51.100.7", 443)
    network.change({"op": "allow", "tcp": [[SHARED, 443]]})
    assert network.allows_directly(SHARED, 443)                                               # opened as an address
    assert network_with({"all": True}).allows_directly(SHARED, 443)


def test_a_stranger_at_an_address_open_only_for_names_waits_for_the_human(tmp_path):
    """The user's 66 questions (S2): the proxy asks because the name is no released one; the address being open for
    OTHER names answered that question by itself within RELEASED_EVERY - allow, for the run, nothing remembered."""
    network = network_with({"https": [f"{SHARED}/32"]})
    broker = rt.ApprovalBroker(tmp_path / "q", network, timeout=30, poll=0.02)
    assert broker.ask("connect", connect(SHARED, "cdn.polyhaven.com"), wait=False) is None
    time.sleep(rt.RELEASED_EVERY * 3)
    question, = found(tmp_path / "q", ".json")
    assert not found(tmp_path / "q", ".done")                  # not closed by a "release"
    assert any(entry["id"] == question["id"] for entry in broker.pending.values())
    answer(tmp_path / "q", question["id"], "deny")


def test_a_stranger_question_that_timed_out_is_not_closed_as_released(tmp_path):
    network = network_with({"https": [f"{SHARED}/32"]})
    broker = rt.ApprovalBroker(tmp_path / "q", network, timeout=0.3, poll=0.02)
    result = broker.ask("connect", connect(SHARED, "cdn.polyhaven.com"))
    assert result["reason"] == rt.NOT_ANSWERED
    time.sleep(broker.late_poll * 6)
    assert not found(tmp_path / "q", ".done") and len(broker.late) == 1    # still open, still the human's
    again = broker.ask("connect", connect(SHARED, "cdn.polyhaven.com"))   # the retry waits for the same question
    assert again["reason"] == rt.NOT_ANSWERED and len(found(tmp_path / "q", ".json")) == 1


def test_a_decision_for_the_run_does_not_hold_once_its_address_is_open_only_for_names(tmp_path):
    """Allowed for the run (opened as an address), then `net revoke` of that address while a released name keeps it
    open on 443: the decision no longer holds - else every name there would pass on it."""
    network = network_with({"https": [f"{SHARED}/32"]})
    broker = rt.ApprovalBroker(tmp_path / "q", network, timeout=30, poll=0.02)
    results = []
    thread = threading.Thread(target=lambda: results.append(broker.ask("connect", connect(SHARED, "other.test"))),
                              daemon=True)
    thread.start()
    assert wait_for(lambda: found(tmp_path / "q", ".json"))
    answer(tmp_path / "q", found(tmp_path / "q", ".json")[0]["id"], "allow", "run")
    thread.join(5)
    assert results[0]["decision"] == "allow" and network.allows_directly(SHARED, 443)
    network.change({"op": "revoke", "tcp": [[SHARED, 443]]})
    assert broker.revoked() == [("connect", f"{SHARED}:443")]


@cdn.needs_openssl
def test_end_to_end_a_stranger_at_a_cdn_address_is_not_served_without_an_answer(tmp_path):
    """The real proxy (SHARED open for example.test only) asks the real broker about other.test: nobody answers, so
    nothing reaches the site - neither while the question waits nor on the next try."""
    network = network_with({"https": [SHARED]})
    broker = rt.ApprovalBroker(tmp_path / "q", network, timeout=2, poll=0.02)
    shared = cdn.Shared(tmp_path, {"https": [SHARED]}, asker=broker.ask)
    try:
        for _ in range(2):
            with pytest.raises(OSError):
                shared.get("other.test")
        assert shared.served == []
        question, = found(tmp_path / "q", ".json")                  # one question, waited for twice
        assert question["host"] == "other.test" and not found(tmp_path / "q", ".done")
        assert shared.get("example.test").endswith(b"site of example.test")   # (the released name passes)
    finally:
        shared.close()


# --- F2: a covered close is recorded as one ---------------------------------------------------------------------------

def test_a_covered_close_says_released_meanwhile_not_released_at_the_start(tmp_path):
    network = network_with({})
    broker = rt.ApprovalBroker(tmp_path / "q", network, timeout=30, poll=0.02)
    results = []
    thread = threading.Thread(target=lambda: results.append(broker.ask("connect", connect("192.0.2.30", port=8443))),
                              daemon=True)
    thread.start()
    assert wait_for(lambda: found(tmp_path / "q", ".json"))
    network.change({"op": "allow", "tcp": [["192.0.2.30", 8443]]})
    thread.join(5)
    done, = found(tmp_path / "q", ".done")
    assert done["reason"] == results[0]["reason"] == "released meanwhile: its address" and done["released"] is True
    assert rt.COVERED_REASON != rt.RELEASED_REASON and rt.RELEASED_REASON.startswith("allowed automatically")


# --- F3: a followed address is the followed name's, not any name's ----------------------------------------------------

def follow_for(tmp_path, network, broker):
    hosts = tmp_path / "hosts-follow"
    hosts.write_text(f"{PIN} example.test\n")
    follow = rt.NameFollow(network, explicit=("example.test",), hosts_file=hosts, broker=broker)
    follow.learned["example.test"] = {SHARED: "stub"}
    network.followed[(SHARED, 443)] = {"example.test"}
    return follow


def test_a_claim_for_another_name_is_no_claim(tmp_path):
    network = network_with({"https": [f"{PIN}/32"]})
    broker = rt.ApprovalBroker(tmp_path / "q", network, timeout=30, poll=0.02)
    follow = follow_for(tmp_path, network, broker)
    assert follow.claim(connect(SHARED, "example.test")) == "example.test"
    assert follow.claim(connect(SHARED, "EXAMPLE.test.")) == "example.test"
    assert follow.claim(connect(SHARED, "evil.other.test")) is None
    assert follow.claim({**connect(SHARED, "evil.other.test"), "dns_hint": {"names": ["example.test"]}}) is None
    assert follow.claim(connect(SHARED, "bad name")) is None
    assert follow.claim(connect(SHARED)) == "example.test"          # no name claimed (raw TCP): the address's name
    answered = broker.ask("connect", connect(SHARED, "evil.other.test"), wait=False)
    assert answered is None and len(found(tmp_path / "q", ".json")) == 1   # asked
    assert broker.ask("connect", connect(SHARED, "example.test"))["followed"] == "example.test"
    answer(tmp_path / "q", found(tmp_path / "q", ".json")[0]["id"], "deny")


@cdn.needs_openssl
def test_end_to_end_another_name_at_a_followed_address_is_asked(tmp_path):
    network = network_with({"https": [f"{PIN}/32"]})
    broker = rt.ApprovalBroker(tmp_path / "q", network, timeout=2, poll=0.02)
    follow_for(tmp_path, network, broker)
    # (the proxy's allow-list as the supervisor writes it: the followed address open on 443 as the name's)
    shared = cdn.Shared(tmp_path, {"https": [f"{PIN}/32", f"{SHARED}/32"],
                                   "followed": [[SHARED, 443, ["example.test"]]]}, asker=broker.ask)
    try:
        with pytest.raises(OSError):
            shared.get("other.test")
        assert shared.served == []
        question, = found(tmp_path / "q", ".json")
        assert question["host"] == "other.test"
    finally:
        shared.close()


# --- F4: a connection question is the claimed name's too ------------------------------------------------------------

def test_a_connection_with_another_name_gets_a_question_of_its_own(tmp_path):
    network = network_with({})
    broker = rt.ApprovalBroker(tmp_path / "q", network, timeout=30, poll=0.02)
    results = {}
    first = threading.Thread(target=lambda: results.setdefault("a", broker.ask("connect", connect(SHARED, "a.test"))),
                             daemon=True)
    first.start()
    assert wait_for(lambda: found(tmp_path / "q", ".json"))
    second = threading.Thread(target=lambda: results.setdefault("b", broker.ask("connect", connect(SHARED, "b.test"))),
                              daemon=True)
    second.start()
    assert wait_for(lambda: len(found(tmp_path / "q", ".json")) == 2)
    shown = {q["host"]: q["id"] for q in found(tmp_path / "q", ".json")}
    answer(tmp_path / "q", shown["a.test"], "allow", "once")
    first.join(5)
    assert results["a"]["decision"] == "allow" and second.is_alive()
    answer(tmp_path / "q", shown["b.test"], "deny")
    second.join(5)
    assert results["b"]["decision"] == "deny"


def test_a_late_allow_once_is_for_the_name_it_showed(tmp_path):
    network = network_with({})
    broker = rt.ApprovalBroker(tmp_path / "q", network, timeout=0.3, poll=0.02)
    assert broker.ask("connect", connect(SHARED, "a.test"))["reason"] == rt.NOT_ANSWERED
    question, = found(tmp_path / "q", ".json")
    answer(tmp_path / "q", question["id"], "allow", "once")
    assert wait_for(lambda: broker.granted)
    other = broker.ask("connect", connect(SHARED, "b.test"))         # another name: not the grant's
    assert other["reason"] == rt.NOT_ANSWERED and broker.granted
    mine = broker.ask("connect", connect(SHARED, "a.test"))
    assert mine["decision"] == "allow" and mine["question"] == question["id"] and not broker.granted


@cdn.needs_openssl
def test_end_to_end_allow_once_shown_for_one_name_does_not_pass_a_concurrent_other_name(tmp_path):
    network = network_with({})
    broker = rt.ApprovalBroker(tmp_path / "q", network, timeout=30, poll=0.02)
    # (the proxy's allow-list as the supervisor's allow_once makes it: the address in "once" while the answer holds)
    shared = cdn.Shared(tmp_path, {"once": [[SHARED, 443]]}, asker=broker.ask)
    results = {}

    def get(name):
        try:
            results[name] = shared.get(name)
        except OSError as exc:
            results[name] = exc
    try:
        first = threading.Thread(target=get, args=("example.test",), daemon=True)
        first.start()
        assert wait_for(lambda: found(tmp_path / "q", ".json"))
        second = threading.Thread(target=get, args=("other.test",), daemon=True)
        second.start()
        assert wait_for(lambda: len(found(tmp_path / "q", ".json")) == 2)
        shown = {q["host"]: q["id"] for q in found(tmp_path / "q", ".json")}
        answer(tmp_path / "q", shown["example.test"], "allow", "once")
        first.join(20)
        time.sleep(0.5)
        assert shared.served == ["example.test"] and second.is_alive()   # other.test waits for its own question
        answer(tmp_path / "q", shown["other.test"], "deny")
        second.join(20)
        assert isinstance(results["other.test"], OSError) and shared.served == ["example.test"]
    finally:
        shared.close()


def test_the_claimed_name_pinned_at_that_address_still_covers_it(tmp_path):
    """A release of the claimed name itself (its address pinned for it and opened on 443) lets the waiting connection
    go on, as the proxy lets that name through there: what the release made, nothing more - a connection to the same
    address that names another server (its own question: F4) still waits (F1)."""
    hosts = tmp_path / "hosts"
    hosts.write_text("")
    network = network_with({})
    broker = rt.ApprovalBroker(tmp_path / "q", network, timeout=30, poll=0.02, hosts_file=hosts)
    broker.names = rt.NameRelease(network, setting="ask", hosts_file=hosts)
    results = []
    thread = threading.Thread(target=lambda: results.append(broker.ask("connect", connect(SHARED, "example.test"))),
                              daemon=True)
    thread.start()
    assert wait_for(lambda: found(tmp_path / "q", ".json"))
    stranger = threading.Thread(target=lambda: results.append(broker.ask("connect", connect(SHARED, "other.test"))),
                                daemon=True)
    stranger.start()
    assert wait_for(lambda: len(found(tmp_path / "q", ".json")) == 2)
    network.change({"op": "allow", "https": [SHARED]})            # net allow --allow-host example.test
    hosts.write_text(f"{SHARED} example.test\n")
    thread.join(5)
    assert [(r["decision"], r["scope"], r["reason"]) for r in results] == [
        ("allow", "run", f"{rt.COVERED_REASON}: its address")]
    time.sleep(rt.RELEASED_EVERY * 3)
    assert stranger.is_alive()                                     # other.test: still asked
    other = next(q for q in found(tmp_path / "q", ".json") if q["host"] == "other.test")
    answer(tmp_path / "q", other["id"], "deny")
    stranger.join(5)


# --- E3: a late answer being applied holds its question open ----------------------------------------------------------

def test_a_retry_while_a_late_answer_is_applied_waits_for_that_answer(tmp_path):
    """The human allows for the run after the question timed out; the firewall change takes a moment (a real nft call):
    a retry in that moment waits for the same question instead of filing a new one."""
    applying, go = threading.Event(), threading.Event()

    def nft(script):
        applying.set()
        go.wait(10)
    network = rt.RuntimeNetwork({}, None, nft)
    broker = rt.ApprovalBroker(tmp_path / "q", network, timeout=0.3, poll=0.02)
    assert broker.ask("connect", connect(SHARED, "a.test"))["reason"] == rt.NOT_ANSWERED
    question, = found(tmp_path / "q", ".json")
    answer(tmp_path / "q", question["id"], "allow", "run")
    assert applying.wait(5)                                          # the late answer is being applied
    results = []
    retry = threading.Thread(target=lambda: results.append(broker.ask("connect", connect(SHARED, "a.test"))),
                             daemon=True)
    retry.start()
    time.sleep(0.3)
    go.set()
    retry.join(5)
    assert len(found(tmp_path / "q", ".json")) == 1                  # no new question
    assert results[0]["decision"] == "allow" and results[0]["scope"] == "run"
    assert not broker.pending and not broker.late


def test_a_late_answer_that_cannot_be_applied_frees_its_question(tmp_path):
    def nft(script):
        raise OSError("nft failed")
    network = rt.RuntimeNetwork({}, None, nft)
    broker = rt.ApprovalBroker(tmp_path / "q", network, timeout=0.3, poll=0.02)
    assert broker.ask("connect", connect(SHARED, "a.test"))["reason"] == rt.NOT_ANSWERED
    question, = found(tmp_path / "q", ".json")
    answer(tmp_path / "q", question["id"], "allow", "run")
    assert wait_for(lambda: found(tmp_path / "q", ".done"))
    assert wait_for(lambda: not broker.pending and not broker.late)
