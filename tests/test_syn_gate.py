"""The SYN gate's supervisor side (runtime.SynWatch, RuntimeNetwork's gate chains): a connection to a destination nobody
allowed waits - its SYN dropped, the client's stack sends it again - while the human is asked, and gets a reset once
the human denied it; it never completes a handshake with the connection proxy (review 2026-12-10). The rules
themselves, by packets: tests/test_agent_sandbox.py: EgressDefaultDenyTests; the generated text: the contracts of
gate_matches, gate_rules and firewall_rules."""
import importlib.util
import json
from pathlib import Path
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_net_syn_gate", ROOT / "sandbox/net.py")
net = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(net)
rt = net.launcher().RUNTIME

START = {"https": ["192.0.2.10/32"], "nets": [], "tcp": [], "loopback": [8080]}


@pytest.fixture
def network(tmp_path):
    applied = []
    found = rt.RuntimeNetwork(START, tmp_path / "allow.json", applied.append)
    found.applied, found.gated = applied, True
    return found


class Who:
    """The sandbox's sockets as /proc/net/tcp shows them: SOCKETS [(remote address, port, state)]."""

    def __init__(self, sockets, uid=0):
        self.sockets_now = sockets
        self.asked, self.uid = [], uid

    def sockets(self, **_):  # (the filters of Attribution.sockets: this fake holds what is asked for)
        return [{"protocol": "tcp", "remote": (address, port), "state": state, "local": ("10.0.2.100", 40000 + n),
                 "uid": self.uid, "inode": n} for n, (address, port, state) in enumerate(self.sockets_now, 1)]

    def by_remote(self, protocol, address, port):
        self.asked.append((protocol, address, port))
        return {"process": {"pid": 4711, "command": "curl"}, "state": "SYN_SENT"}


class Broker:
    timeout = 60

    def __init__(self, answers=None):
        self.questions, self.answers = [], answers or {}
        self.decided, self.lock = {}, threading.Lock()

    def ask(self, kind, details, wait=True):
        self.questions.append((kind, details, wait))
        return self.answers.get(details["destination"])


def watch(network, who, broker, clock=None):
    return rt.SynWatch(network, broker, who, clock=clock or (lambda: 100.0))


def test_a_connection_that_waits_for_the_gate_is_asked_about_once_and_not_held_by_a_thread(network):
    who, broker = Who([("1.1.1.1", 443, "SYN_SENT")]), Broker()
    look = watch(network, who, broker)
    look.look()
    look.look()  # (the client's next SYN: the same socket, the same question)
    assert broker.questions == [("connect", {"destination": "1.1.1.1:443", "address": "1.1.1.1", "port": 443,
                                             "protocol": "tcp", "process": {"pid": 4711, "command": "curl"}}, False)]


def test_nothing_is_asked_about_what_is_allowed_established_loopback_or_a_waiting_that_is_over(network):
    who = Who([("192.0.2.10", 443, "SYN_SENT"), ("198.51.100.9", 443, "ESTABLISHED"), ("127.0.0.5", 8080, "SYN_SENT"),
               ("::1", 8080, "SYN_SENT"), ("0.0.0.0", 80, "SYN_SENT"), ("224.0.0.1", 80, "SYN_SENT")])
    broker = Broker()
    watch(network, who, broker).look()
    assert broker.questions == []


def test_a_destination_is_asked_afresh_at_the_agents_next_try_and_after_the_question_timed_out(network):
    now = [100.0]
    who, broker = Who([("1.1.1.1", 443, "SYN_SENT")]), Broker()
    look = watch(network, who, broker, clock=lambda: now[0])
    look.look()
    now[0] += broker.timeout + 1
    look.look()  # still waiting, the question is open (or late): not asked again yet
    assert len(broker.questions) == 1
    now[0] += 10
    look.look()  # its timeout passed: asked again (the broker opens the same question once more)
    assert len(broker.questions) == 2
    who.sockets_now = []
    look.look()  # the agent gave up
    who.sockets_now = [("1.1.1.1", 443, "SYN_SENT")]
    look.look()  # its next try
    assert len(broker.questions) == 3


def test_a_question_the_broker_refuses_outright_gets_a_reset_at_once(network):
    who = Who([("1.1.1.1", 443, "SYN_SENT"), ("8.8.8.8", 443, "SYN_SENT")])
    broker = Broker({"1.1.1.1:443": {"decision": "deny", "scope": "run", "reason": "blocked always for this project"}})
    watch(network, who, broker).look()
    assert network.refused == {("1.1.1.1", 443)}
    # (the refused destinations are in a set, 0.2.83: the chain has one rule for it)
    assert "add rule inet agent_sandbox refused meta nfproto ipv4 meta l4proto tcp ct original ip daddr . meta l4proto . ct original " \
           "proto-dst @refused_tcp4 reject with tcp reset" in network.applied[-1]
    assert "add element inet agent_sandbox refused_tcp4 { 1.1.1.1 . 6 . 443 }" in network.applied[-1]


def test_what_the_human_denied_is_reset_and_what_the_human_allowed_is_not(network):
    broker = Broker()
    broker.decided = {("connect", "192.0.2.66:443"): {"decision": "deny", "scope": "run"},
                      ("connect", "[2001:db8::66]:22"): {"decision": "deny", "scope": "always"},
                      ("connect", "192.0.2.67:443"): {"decision": "allow", "scope": "run"},
                      ("dns", "example.org"): {"decision": "deny", "scope": "run"},
                      ("connect", "not a destination"): {"decision": "deny", "scope": "run"}}
    assert watch(network, Who([]), broker).look() is True
    assert network.refused == {("192.0.2.66", 443), ("2001:db8::66", 22)}
    broker.decided = {}  # taken back (approvals ask-again): a destination asked afresh
    assert watch(network, Who([]), broker).look() is True
    assert network.refused == frozenset()


def test_without_a_broker_nobody_is_asked_and_the_firewall_resets_by_itself(network):
    who = Who([("1.1.1.1", 443, "SYN_SENT")])
    assert watch(network, who, None).look() is False
    assert network.applied == []


def test_a_run_without_the_gate_is_left_alone(tmp_path):
    applied = []
    plain = rt.RuntimeNetwork(START, tmp_path / "allow.json", applied.append)
    assert plain.gated is False and plain.set_refused([("192.0.2.66", 443)]) is False and applied == []
    plain.change({"op": "allow", "https": ["203.0.113.77/32"]})
    assert "gate" not in applied[-1].replace("agent_sandbox", "")


def test_every_change_of_what_is_allowed_changes_the_gate_with_it(network):
    network.change({"op": "allow", "https": ["203.0.113.77/32"], "tcp": [["192.0.2.80", 22]]})
    script = network.applied[-1]
    assert "add rule inet agent_sandbox gate ct original ip daddr @gate_https4 meta l4proto tcp ct original " \
           "proto-dst 443 accept" in script
    assert "add element inet agent_sandbox gate_https4 { 192.0.2.10, 203.0.113.77 }" in script  # the start's own, and new
    assert "add element inet agent_sandbox gate_tcp4 { 192.0.2.80 . 6 . 22 }" in script
    network.change({"op": "revoke", "https": ["203.0.113.77/32"]})
    assert "delete element inet agent_sandbox gate_https4 { 203.0.113.77 }" in network.applied[-1]
    assert "add element inet agent_sandbox gate_https4" not in network.applied[-1]  # (nothing is sent again)
    network.allow_once("198.51.100.9", 25, timer=lambda seconds, function: seen.append(seconds) or threading.Timer(
        3600, function))
    assert "add element inet agent_sandbox gate_tcp4 { 198.51.100.9 . 6 . 25 }" in network.applied[-1]


seen = []


def test_an_answer_of_once_holds_until_the_next_syn_can_come(network):
    """A client's SYN comes again after 1, 3, 7, 15, 31 and 63 s: one window of 30 s could fall between two."""
    seen.clear()
    network.allow_once("198.51.100.9", 25, timer=lambda seconds, function: seen.append(seconds) or threading.Timer(
        3600, function))
    assert seen == [rt.RuntimeNetwork.ONCE_GATED_SECONDS] and rt.RuntimeNetwork.ONCE_GATED_SECONDS >= 64
    assert rt.RuntimeNetwork.ONCE_SECONDS == 30  # (a run without the gate: as before)


def test_a_denied_set_the_firewall_refused_changes_nothing(network):
    def refused(script):
        raise OSError("nft said no")
    network.apply_rules = refused
    with pytest.raises(OSError):
        network.set_refused([("192.0.2.66", 443)])
    assert network.refused == frozenset()


def test_a_refusal_for_this_try_only_is_no_denial(network):
    """Too many questions, the kill switch: a deny "once" - the destination is asked about again, not reset for good."""
    who = Who([("1.1.1.1", 443, "SYN_SENT")])
    broker = Broker({"1.1.1.1:443": {"decision": "deny", "scope": "once", "reason": "too many questions"}})
    watch(network, who, broker).look()
    assert network.refused == frozenset() and network.applied == []


# --- whose connections the gate holds (review 0.2.81 b) -----------------------------------------------------------

def test_the_proxys_own_connection_on_its_way_out_is_never_asked_about(network):
    """The redirect leaves the proxy's own connections alone (meta skuid PROXY_UID): the gate never holds one. Its
    socket to a destination allowed once - or opened by name - waits in SYN_SENT for as long as the server takes to
    answer, and was asked about as if the agent's waited there: a second question for what the human just allowed."""
    who, broker = Who([("1.1.1.1", 443, "SYN_SENT")], uid=rt.PROXY_UID), Broker()
    watch(network, who, broker).look()
    assert broker.questions == []
    who.uid = 0  # the agent's own socket to the same destination: asked
    watch(network, who, broker).look()
    assert [details["destination"] for _, details, _ in broker.questions] == ["1.1.1.1:443"]


def test_tors_own_connections_are_never_asked_about_and_another_user_of_that_number_is(network):
    """Behind a Tor profile tor's sockets (its own user: the firewall's VPN mark "meta skuid N") are in the pod's
    network namespace, each in SYN_SENT until its relay answers: none of them is the agent's, the gate holds none."""
    tor = Who([("198.51.100.77", 9001, "SYN_SENT")], uid=950)
    network.vpn_mark = "meta skuid 950"
    broker = Broker()
    watch(network, tor, broker).look()
    assert broker.questions == []
    network.vpn_mark = "meta mark & 0xff0000 == 0x80000"  # (another VPN: no user of its own)
    watch(network, tor, broker).look()
    assert len(broker.questions) == 1


# --- "allow once" at the gate opens the gate, and the proxy judges the connection (review 0.2.81 b) ----------------

def test_allow_once_at_the_gate_opens_the_gate_and_the_proxy_asks_about_the_connection_with_its_name(network, tmp_path):
    """The gate's question shows an address (and a hint of the run's DNS at most): "allow once" lets the SYN through
    to the proxy, and is not that connection's answer there - the proxy asks about it with the server name it really
    sends (an address allowed once is not "directly open": name_gate asks nothing, this question is where the human
    sees the name). Held here so that nobody saves the human that second question by passing the connection on the
    first answer: the hint is the agent's own lookup, the name on the connection another one."""
    broker = rt.ApprovalBroker(tmp_path / "approvals", network, timeout=30.0, poll=0.02)
    rt.SynWatch(network, broker, Who([("1.1.1.1", 443, "SYN_SENT")])).look()
    [question] = [json.loads(path.read_text()) for path in sorted((tmp_path / "approvals").glob("*.json"))]
    assert "host" not in question
    (tmp_path / "approvals" / f"{question['id']}.answer").write_text(json.dumps({"decision": "allow", "scope": "once"}))
    deadline = time.monotonic() + 5
    while broker.pending and time.monotonic() < deadline:
        time.sleep(0.02)
    assert network.applied and ("add element inet agent_sandbox gate_tcp4 { 1.1.1.1 . 6 . 443 }"
                                in network.applied[-1])
    assert not network.allows("1.1.1.1", 443) and broker.granted == {}
    got = []
    thread = threading.Thread(target=lambda: got.append(broker.ask("connect", {
        "destination": "1.1.1.1:443", "address": "1.1.1.1", "port": 443, "protocol": "tls",
        "host": "other.example.test"})), daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while len(list((tmp_path / "approvals").glob("*.json"))) < 2 and time.monotonic() < deadline:
        time.sleep(0.02)
    asked = [json.loads(path.read_text()) for path in sorted((tmp_path / "approvals").glob("*.json"))]
    assert [entry.get("host") for entry in asked] == [None, "other.example.test"] and not got


# --- a scan floods no questions (review of ARTEX r2, finding 4) ----------------------------------------------------

def test_a_scan_of_one_address_is_one_question_for_its_waiting_ports(network):
    """nmap against an address nobody allowed: one question per address, naming every port waiting at that moment
    (one answer covers them), counted once - not a question per port, which flooded the human and used up the run's
    questions. A port that comes while the question is open waits for its answer, then is asked about with the rest."""
    who, broker = Who([("1.1.1.1", port, "SYN_SENT") for port in (8080, 22, 443, 80)]), Broker()
    look = watch(network, who, broker)
    look.look()
    [(kind, details, wait)] = broker.questions
    assert (kind, wait, details["destination"], details["port"], details["ports"]) == \
        ("connect", False, "1.1.1.1:22", 22, [22, 80, 443, 8080])
    who.sockets_now.append(("1.1.1.1", 9000, "SYN_SENT"))
    look.look()
    assert len(broker.questions) == 1  # (its question is open: 9000 waits for it)
    # A single port is asked as before: no "ports".
    single = Broker()
    watch(network, Who([("8.8.8.8", 53, "SYN_SENT")]), single).look()
    assert "ports" not in single.questions[0][1]


def test_the_gate_leaves_room_for_the_runs_other_questions(network):
    """A sweep of many addresses opens at most SYN_OPEN_QUESTIONS gate questions at a time: a request the run's rules
    ask about (destructive-http=ask), a push, still get a question."""
    who = Who([(f"198.51.100.{n}", 22, "SYN_SENT") for n in range(1, 30)])
    broker = Broker()
    watch(network, who, broker).look()
    assert len(broker.questions) == rt.SYN_OPEN_QUESTIONS < rt.OPEN_QUESTIONS


def test_a_denied_group_resets_every_port_it_asked_about(network):
    who = Who([("1.1.1.1", port, "SYN_SENT") for port in (22, 80)])
    broker = Broker()
    look = watch(network, who, broker)
    look.look()
    broker.decided = {("connect", "1.1.1.1:22"): {"decision": "deny", "scope": "run"}}
    look.look()
    assert network.refused == {("1.1.1.1", 22), ("1.1.1.1", 80)}
    # Blocked always for the project (the broker refuses the question outright): that port alone; the others are
    # asked about on their own at the next look.
    blocked = Broker({"1.1.1.1:22": {"decision": "deny", "scope": "always", "reason": "blocked always"}})
    other = rt.RuntimeNetwork(START, None, [].append)
    other.gated = True
    look = watch(other, Who([("1.1.1.1", port, "SYN_SENT") for port in (22, 80)]), blocked)
    look.look()
    assert other.refused == {("1.1.1.1", 22)}
    look.look()
    assert blocked.questions[-1][1]["destination"] == "1.1.1.1:80" and "ports" not in blocked.questions[-1][1]


def test_the_humans_answer_to_a_group_opens_the_ports_it_named_and_no_other(network, tmp_path):
    broker = rt.ApprovalBroker(tmp_path / "approvals", network, timeout=30.0, poll=0.02)
    rt.SynWatch(network, broker, Who([("1.1.1.1", port, "SYN_SENT") for port in (22, 80, 443)])).look()
    [question] = [json.loads(path.read_text()) for path in sorted((tmp_path / "approvals").glob("*.json"))]
    assert question["ports"] == [22, 80, 443] and question["destination"] == "1.1.1.1:22"
    (tmp_path / "approvals" / f"{question['id']}.answer").write_text(json.dumps({"decision": "allow", "scope": "run"}))
    deadline = time.monotonic() + 5
    while broker.pending and time.monotonic() < deadline:
        time.sleep(0.02)
    assert all(network.allows("1.1.1.1", port) for port in (22, 80, 443))
    assert not network.allows("1.1.1.1", 8080)
    # (what the question named is all the answer covers: a list it never showed is refused)
    for bad in ([22, "80"], [22] * 2000, [0], [True]):
        with pytest.raises((ValueError, TypeError)):
            broker._apply("connect", {"address": "1.1.1.2", "port": 22, "ports": bad}, {"scope": "run"})
    assert not network.allows("1.1.1.2", 22)


APPROVALS_SPEC = importlib.util.spec_from_file_location("approvals_syn_gate_groups", ROOT / "sandbox/approvals.py")
approvals = importlib.util.module_from_spec(APPROVALS_SPEC)
APPROVALS_SPEC.loader.exec_module(approvals)


def test_the_human_sees_every_port_a_group_covers_and_always_remembers_each():
    question = {"kind": "connect", "destination": "1.1.1.1:22", "address": "1.1.1.1", "port": 22,
                "ports": list(range(22, 40))}
    text = approvals.what(question)
    assert "18 ports of this address wait (22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33 and 6 more): the answer " \
           "covers these, not the scan's next ones (every port of the address: allow --address)" in text
    assert approvals.group_destinations(question)[:2] == ["1.1.1.1:22", "1.1.1.1:23"]
    assert len(approvals.group_destinations(question)) == 18
    assert approvals.group_destinations({"address": "2001:db8::1", "port": 22}) == ["[2001:db8::1]:22"]
    for bad in ({**question, "ports": [23, 24]}, {**question, "ports": [22, "x"]}, {**question, "address": "x"},
                {**question, "ports": list(range(1, 2000))}):
        assert approvals.group_destinations(bad) == []
    assert "ports of this address" not in approvals.what({**question, "ports": [22]})
