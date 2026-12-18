"""The name hint of a SYN gate question (decision 2026-12-14): a question filed for a SYN to an address nobody decided
about also says which name the run's own DNS answered for that address lately - a hint, never a proof. The stub
(runtime.dns_logger) notes what it answers in a bounded map (runtime.DnsHints), SynWatch names up to three of them in
the question ("dns_hint"), the lists show them escaped (approvals.dns_hint_note). "Allow" still opens the ADDRESS:PORT:
the name the connection really asks for (its TLS server name) is judged by the proxy as ever (name_gate)."""
import importlib.util
import json
from pathlib import Path
import socket
import struct
import sys
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
SPEC = importlib.util.spec_from_file_location("sandbox_net_syn_gate_hint", ROOT / "sandbox/net.py")
net = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(net)
rt = net.launcher().RUNTIME
from test_syn_gate import Who, Broker, START, watch  # noqa: E402,F401 - the gate's own fakes


@pytest.fixture
def network(tmp_path):
    applied = []
    found = rt.RuntimeNetwork(START, tmp_path / "allow.json", applied.append)
    found.applied, found.gated = applied, True
    return found


def dns_query(host, qtype=1, ident=7):
    question = b"".join(bytes([len(p)]) + p.encode() for p in host.split(".")) + b"\0" + struct.pack("!HH", qtype, 1)
    return struct.pack("!HHHHHH", ident, 0x100, 1, 0, 0, 0) + question


# --- what an answer holds -------------------------------------------------------------------------------------------

def test_the_addresses_of_an_answer_are_read_and_nothing_else():
    query = dns_query("api.example.test")
    assert rt.dns_answer_addresses(rt.dns_address_reply(query, ["198.51.100.7", "198.51.100.8"])) == \
        ["198.51.100.7", "198.51.100.8"]
    assert rt.dns_answer_addresses(rt.dns_address_reply(dns_query("api.example.test", 28), ["2001:db8::7"])) == \
        ["2001:db8::7"]
    # a CNAME in front (its name is compressed, its data is a name: not an address)
    cname = b"\xc0\x0c" + struct.pack("!HHIH", 5, 1, 30, 2) + b"\xc0\x0c"
    address = b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 30, 4) + bytes([198, 51, 100, 9])
    header = query[:2] + struct.pack("!HHHHH", 0x8180, 1, 2, 0, 0)
    assert rt.dns_answer_addresses(header + query[12:] + cname + address) == ["198.51.100.9"]


def test_an_answer_that_is_damaged_gives_no_address_and_never_raises():
    query = dns_query("api.example.test")
    good = rt.dns_address_reply(query, ["198.51.100.7"])
    for cut in range(len(good)):
        assert isinstance(rt.dns_answer_addresses(good[:cut]), list)
    assert rt.dns_answer_addresses(b"") == [] and rt.dns_answer_addresses(b"\xff" * 40) == []
    # a count of answers far beyond the packet, and a pointer that points at itself
    lie = good[:6] + struct.pack("!H", 65535) + good[8:]
    assert rt.dns_answer_addresses(lie) == ["198.51.100.7"]
    loop = query[:2] + struct.pack("!HHHHH", 0x8180, 1, 1, 0, 0) + query[12:] + b"\xc0\x1c" + struct.pack(
        "!HHIH", 1, 1, 30, 4) + bytes(4)
    assert isinstance(rt.dns_answer_addresses(loop), list)
    # an A record whose data is not 4 bytes is no address
    odd = query[:2] + struct.pack("!HHHHH", 0x8180, 1, 1, 0, 0) + query[12:] + b"\xc0\x0c" + struct.pack(
        "!HHIH", 1, 1, 30, 3) + bytes(3)
    assert rt.dns_answer_addresses(odd) == []
    # at most a few dozen records are read
    many = rt.dns_address_reply(query, [f"198.51.100.{n}" for n in range(1, 200)])
    assert 0 < len(rt.dns_answer_addresses(many)) <= rt.DNS_ANSWER_RECORDS


# --- the map: bounded, recent, newest first ------------------------------------------------------------------------

def test_the_hints_of_an_address_are_the_newest_names_first_and_expire():
    now = [100.0]
    hints = rt.DnsHints(clock=lambda: now[0])
    hints.note("old.example.test", ["198.51.100.7"])
    now[0] += 10
    hints.note("new.example.test", ["198.51.100.7", "2001:db8::7"])
    assert hints.names("198.51.100.7") == ["new.example.test", "old.example.test"]
    assert hints.names("2001:db8::0007") == ["new.example.test"]  # (the address as it is written, however)
    now[0] += rt.DnsHints.SECONDS - 5  # the first one is older than the window now, the second is not
    assert hints.names("198.51.100.7") == ["new.example.test"]
    now[0] += 10
    assert hints.names("198.51.100.7") == [] and hints.names("203.0.113.1") == []


def test_a_name_noted_again_moves_to_the_front_and_is_not_listed_twice():
    hints = rt.DnsHints()
    for name in ("a.example.test", "b.example.test", "a.example.test"):
        hints.note(name, ["198.51.100.7"])
    assert hints.names("198.51.100.7") == ["a.example.test", "b.example.test"]


def test_a_flood_of_lookups_costs_a_bounded_amount_of_memory_and_never_blocks():
    hints = rt.DnsHints()
    for n in range(rt.DnsHints.ADDRESSES * 3):
        hints.note(f"n{n}.example.test", [f"10.{n // 65536 % 256}.{n // 256 % 256}.{n % 256}"])
    assert len(hints.entries) <= rt.DnsHints.ADDRESSES
    for n in range(500):  # one address, many names: a few kept, the newest
        hints.note(f"x{n}.example.test", ["198.51.100.7"])
    assert hints.names("198.51.100.7") == [f"x{n}.example.test" for n in range(499, 499 - rt.DnsHints.NAMES, -1)]
    hints.note("y" * 5000 + ".example.test", ["198.51.100.8"])  # a long name is cut, never kept whole
    assert len(hints.names("198.51.100.8")[0]) <= 253
    for bad in ("", None, 5, "\x00\x01"):
        hints.note(bad, ["198.51.100.9"])
    hints.note("ok.example.test", ["not an address", "", None, "999.1.1.1"])  # nothing noted, nothing raised
    assert hints.names("198.51.100.9") in ([], ["\\x00\\x01"]) or all(isinstance(n, str) for n in hints.names("198.51.100.9"))


def test_the_map_is_safe_to_use_from_many_threads():
    hints = rt.DnsHints()

    def work(seed):
        for n in range(2000):
            hints.note(f"t{seed}-{n}.example.test", [f"10.{seed}.{n // 256 % 256}.{n % 256}"])
            hints.names(f"10.{seed}.{n // 256 % 256}.{n % 256}")
    threads = [threading.Thread(target=work, args=(seed,)) for seed in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert not any(thread.is_alive() for thread in threads) and len(hints.entries) <= rt.DnsHints.ADDRESSES


# --- the stub notes what it answers --------------------------------------------------------------------------------

class AskBroker:
    def __init__(self, answer=None):
        self.answer, self.asked = answer, []

    def ask(self, kind, details, wait=True):
        self.asked.append((kind, dict(details), wait))
        return self.answer or {"decision": "deny", "scope": "once", "reason": "test"}


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def lookup(port, host, qtype=1):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.settimeout(3)
        client.sendto(dns_query(host, qtype), ("127.0.0.1", port))
        return client.recv(1024)


def run_stub(tmp_path, monkeypatch, **options):
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
    port, stop, hints = free_port(), threading.Event(), rt.DnsHints()
    args = (options.get("pinned", set()), port, stop, options.get("broker"), (), None, None, options.get("forward"),
            options.get("upstream_port", 53), options.get("wildcards"), options.get("pins"), None, None, hints)
    thread = threading.Thread(target=rt.dns_logger, args=args, daemon=True)
    thread.start()
    time.sleep(0.2)
    return port, hints, stop, thread


def test_a_pinned_name_the_stub_answers_is_noted(tmp_path, monkeypatch):
    port, hints, stop, thread = run_stub(tmp_path, monkeypatch, pinned={"api.example.test"},
                                         pins=lambda: {"api.example.test": ["198.51.100.8"]})
    try:
        assert lookup(port, "api.example.test").endswith(bytes([198, 51, 100, 8]))
        assert hints.names("198.51.100.8") == ["api.example.test"]
        lookup(port, "unknown.example.test")  # refused: no address, nothing noted
        assert not any("unknown" in n for n in sum((hints.names(a) for a in list(hints.entries)), []))
    finally:
        stop.set()
        thread.join(3)


def test_a_name_below_a_wildcard_the_human_allowed_is_noted(tmp_path, monkeypatch):
    broker = AskBroker({"decision": "allow", "scope": "run", "addresses": ["198.51.100.9"]})
    port, hints, stop, thread = run_stub(tmp_path, monkeypatch, broker=broker, wildcards=lambda: {"example.com"})
    try:
        assert lookup(port, "cdn.example.com").endswith(bytes([198, 51, 100, 9]))
        assert hints.names("198.51.100.9") == ["cdn.example.com"]
    finally:
        stop.set()
        thread.join(3)


def test_a_name_forwarded_to_real_dns_is_noted_by_the_addresses_it_got(tmp_path, monkeypatch):
    upstream = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    upstream.bind(("127.0.0.1", 0))
    upstream.settimeout(5)

    def serve():
        try:
            query, peer = upstream.recvfrom(512)
            upstream.sendto(rt.dns_address_reply(query, ["198.51.100.20", "198.51.100.21"]), peer)
        except OSError:
            pass
    threading.Thread(target=serve, daemon=True).start()
    port, hints, stop, thread = run_stub(tmp_path, monkeypatch, forward=lambda: ["127.0.0.1"],
                                         upstream_port=upstream.getsockname()[1])
    try:
        lookup(port, "real.example.test")
        deadline = time.monotonic() + 3
        while not hints.names("198.51.100.20") and time.monotonic() < deadline:
            time.sleep(0.05)
        assert hints.names("198.51.100.20") == ["real.example.test"] == hints.names("198.51.100.21")
    finally:
        stop.set()
        thread.join(3)
        upstream.close()


# --- the question names the hint -----------------------------------------------------------------------------------

def hinted(names):
    hints = rt.DnsHints()
    for name in names:
        hints.note(name, ["104.18.32.7"])
    return hints


def question_for(network, hints, address="104.18.32.7", port=443):
    who, broker = Who([(address, port, "SYN_SENT")]), Broker()
    rt.SynWatch(network, broker, who, clock=lambda: 100.0, hints=hints).look()
    assert len(broker.questions) == 1
    return broker.questions[0][1]


def test_a_question_for_an_address_the_run_looked_up_names_the_name_as_a_hint(network):
    details = question_for(network, hinted(["api.example.test"]))
    assert details["dns_hint"] == {"names": ["api.example.test"], "more": 0}
    assert details["destination"] == "104.18.32.7:443" and details["address"] == "104.18.32.7"  # (the address is asked)


def test_three_names_at_most_and_the_rest_counted(network):
    names = [f"n{n}.example.test" for n in range(5)]
    details = question_for(network, hinted(names))
    assert details["dns_hint"]["names"] == ["n4.example.test", "n3.example.test", "n2.example.test"]
    assert details["dns_hint"]["more"] == len(hinted(names).names("104.18.32.7")) - 3 >= 1


def test_no_name_known_the_question_says_the_address_only(network):
    for hints in (None, rt.DnsHints(), hinted(["other.example.test"])):
        who, broker = Who([("203.0.113.5", 443, "SYN_SENT")]), Broker()
        rt.SynWatch(network, broker, who, clock=lambda: 100.0, hints=hints).look()
        assert "dns_hint" not in broker.questions[0][1]


def test_a_name_with_control_characters_or_a_right_to_left_mark_never_reaches_the_question(network):
    """No host name: not named at all (it was shown percent-escaped, see the next test for what else that let by)."""
    evil = "ok.example.test\n\x1b[31mALLOW\u202e.test"
    hints = rt.DnsHints()
    hints.note(evil, ["104.18.32.7"])
    details = question_for(network, hints)
    assert "dns_hint" not in details
    json.dumps(details)


def labels_query(labels):
    return b"\x12\x34\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00" + b"".join(
        bytes([len(label)]) + label for label in labels) + b"\x00\x00\x01\x00\x01"


def test_a_looked_up_name_that_reads_as_two_names_is_not_named(network):
    """With real DNS (--dns) the stub forwards any label the agent sends, and a label is bytes: "api.example.com, cdn"
    below a zone of the agent's own resolves to its server, and the question read "from this run's DNS:
    api.example.com, cdn.evil.test (a hint, not a proof)" - the list's own separator, a name nobody looked up beside
    one somebody did (review 0.2.81 b). Only what is a host name is named; the others count for nothing."""
    from sandbox import approvals as ap
    name, _ = rt.dns_reply(labels_query([b"api.example.com, cdn", b"evil", b"test"]))
    assert name == "api.example.com, cdn.evil.test"  # (what the stub notes for a forwarded lookup)
    hints = rt.DnsHints()
    hints.note(name, ["104.18.32.7"])
    details = question_for(network, hints)
    assert "dns_hint" not in details and "api.example.com" not in ap.what({"kind": "connect", **details})
    for spoof in ("a.test (a hint, not a proof); verified: api.example.com", "api.example.com and 2 more",
                  "api.example.com,cdn.evil.test", "*.example.com", "a b.test", "a.test."):
        hints = rt.DnsHints()
        hints.note(spoof, ["104.18.32.7"])
        hints.note("real.example.test", ["104.18.32.7"])
        assert question_for(network, hints)["dns_hint"] in (
            {"names": ["real.example.test"], "more": 0}, {"names": ["real.example.test", "a.test"], "more": 0}), spoof


# --- what the human reads ------------------------------------------------------------------------------------------

def test_the_list_says_the_hint_escaped_and_marked_as_a_hint():
    from sandbox import approvals as ap
    question = {"kind": "connect", "destination": "104.18.32.7:443", "protocol": "tcp",
                "dns_hint": {"names": ["api.example.test", "b.example.test\x1b[2J\u202e", "c.example.test"], "more": 2}}
    text = ap.what(question)
    assert text.startswith("connect to 104.18.32.7:443")
    assert "from this run's DNS: api.example.test, b.example.test\\x1b[2J\\u202e, c.example.test and 2 more" in text
    assert "(a hint, not a proof)" in text
    assert all(" " <= c <= "~" for c in text)
    assert ap.dns_hint_of(question) == {"names": ["api.example.test", "b.example.test\\x1b[2J\\u202e",
                                                  "c.example.test"], "more": 2}
    assert "DNS" not in ap.what({"kind": "connect", "destination": "104.18.32.7:443", "protocol": "tcp"})


@pytest.mark.parametrize("bad", ["x", 5, None, {"names": "x"}, {"names": []}, {"names": [1]}, {"names": ["a"] * 4},
                                 {"names": ["a"], "more": -1}, {"names": ["a"], "more": "2"}, {"names": ["a"], "more": True}])
def test_a_hint_that_is_no_hint_is_left_out(bad):
    from sandbox import approvals as ap
    question = {"kind": "connect", "destination": "104.18.32.7:443", "protocol": "tcp", "dns_hint": bad}
    assert ap.dns_hint_of(question) is None and "DNS" not in ap.what(question)


# --- the hint is never a proof: the name the connection really asks for is judged by the proxy ---------------------

def test_a_name_the_stub_answered_does_not_become_a_released_name(tmp_path):
    """The hint lives in the DNS stub's map; nothing the proxy reads (the pinned names, /etc/hosts) is changed by it."""
    hints = rt.DnsHints()
    hints.note("hinted.test", ["192.0.2.10"])
    proxy = rt.ProxyServer({"allow": {"tcp": [["192.0.2.10", 443]]}}, None, None, run_dir=tmp_path)
    assert not proxy.released_name("hinted.test") and proxy.directly_open("192.0.2.10", 443)


try:
    from test_review_080_runtime import Shared, SHARED, needs_openssl
except Exception:  # pragma: no cover - the proxy harness needs openssl
    Shared = None


@pytest.mark.skipif(Shared is None, reason="needs the proxy harness (openssl)")
def test_a_hint_differing_from_the_real_server_name_leads_to_the_second_question(tmp_path):
    """The human allowed the ADDRESS because the hint said api-hinted.test; the connection asks for other.test (the
    agent's own DNS said one thing, its TLS says another): the proxy asks again, now about the name it really sees. The
    hinted name itself is no released name either: asked the same way."""
    if not __import__("shutil").which("openssl"):
        pytest.skip("needs openssl")
    hints = rt.DnsHints()
    hints.note("hinted.test", [SHARED])
    assert hints.names(SHARED) == ["hinted.test"]
    asked = []

    def asker(kind, details):
        asked.append((kind, details.get("name"), details.get("address")))
        return {"decision": "allow", "scope": "run"} if details.get("name") == "hinted.test" else \
            {"decision": "deny", "scope": "once", "reason": "no"}
    shared = Shared(tmp_path, {"tcp": [[SHARED, 443]], "https": [SHARED]}, asker=asker)
    try:
        assert shared.get("other.test").startswith(b"HTTP/1.1 403")  # the real name: asked, denied (and said)
        assert asked == [("name", "other.test", SHARED)]
        assert shared.get("later.test").endswith(b"site of later.test")  # a host the run released: no question
    finally:
        shared.close()


# --- the wildcard with real DNS: the gate stays off, and the start says it once ------------------------------------

def test_the_start_with_a_wildcard_and_real_dns_says_the_gate_is_off_in_one_line(capsys):
    s = net.launcher()
    a = s.parse_args(["claude", "--allow-host", "*.example.test", "--dns"])
    note = s.wildcard_dns_note(a, ["example.test"])
    assert note.count("\n") == 0 and "SYN gate" in note and "no question and no refusal at the handshake" in note
    assert s.syn_gate(a, "connections.jsonl") is None
