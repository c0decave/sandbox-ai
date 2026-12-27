"""What a hostile MCP server of a session's network (egress-all), or the agent that steers it, does not get past
(review of 0.2.80's session egress):
  - a name its session may not reach is never looked up - the lookup itself would carry what the server says out
    through this host's resolver, and its answer back (a tunnel in both directions without one question); it is asked,
    as the agent's own lookups are, and the stub says the name does not exist meanwhile. So a name that shares a CDN's
    address with a name the session holds is not handed that open address either;
  - what was answered "for the run" is the run's: the next session of the server's name, or the server started on its
    own later, does not inherit it (egress-decisions.json outlived the run);
  - an address that only reads as public (NAT64, site-local) is never pinned from a lookup;
  - "always" for an IPv6 address is known to the next start;
  - an allow that could not be opened is not said (nor remembered) as allowed;
  - the questions of a connection that ended are closed, not left open for an answer nobody applies;
  - a flood of lookups or of refused connections makes neither the stub nor the launcher start a thread for each."""
import contextlib
import importlib.util
import json
from pathlib import Path
import socket
import struct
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


rt = load("sandbox_vpn_runtime_session_hold_test", "vpn_runtime.py")
eg = load("sandbox_mcp_egress_session_hold_test", "mcp_egress.py")
sm = eg.session_module()
PUBLIC = "93.184.216.34"
PUBLIC6 = "2606:2800:220:1:248:1893:25c8:1946"
OTHER = "1.1.1.1"


class Rig:
    """A gate with a resolver that records what it was asked, a table that records its pins, a session's approvals."""

    def __init__(self, tmp_path, names=(), wildcards=(), nets=(), answers=None, server="playwright", decisions=None):
        self.directory = tmp_path / "run"
        (self.directory / "approvals").mkdir(parents=True, exist_ok=True)
        self.pins, self.said, self.saved, self.looked = [], [], [], []
        self.resolver = answers if answers is not None else {}
        self.clock = [1000.0]
        self.state = {"names": list(names), "wildcards": list(wildcards), "nets": list(nets)}
        policy = sm.Policy(lambda: self.state, kept=lambda: self.gate.decisions["allow"])
        questions = sm.Questions(self.directory, {"server": server, "instance": server, "session": "demo-session",
                                                  "run": "run-1"}, clock=lambda: self.clock[0])
        self.gate = sm.Gate(policy, questions, self.pin, self.lookup, decisions, self.saved.append, self.said.append,
                            lambda: self.clock[0], server)

    def lookup(self, name):
        self.looked.append(name)
        return self.resolver.get(name, [])

    def pin(self, addresses, port):
        self.pins += [(a, port) for a in addresses]
        return True

    def questions(self):
        return [json.loads(path.read_text()) for path in sorted((self.directory / "approvals").glob("*.json"))]

    def answer(self, ident, decision, scope):
        (self.directory / "approvals" / f"{ident}.answer").write_text(json.dumps({"decision": decision, "scope": scope}))

    def done(self, ident):
        return json.loads((self.directory / "approvals" / f"{ident}.done").read_text())


# --- the lookup is the channel -----------------------------------------------------------------------------------------

def test_a_name_outside_the_session_is_never_looked_up_and_is_asked(tmp_path):
    rig = Rig(tmp_path, names=["github.com"], answers={"c2VjcmV0.evil.example.com": [PUBLIC]})
    assert rig.gate.query("c2VjcmV0.evil.example.com", 1) == (sm.NXDOMAIN, [])
    assert rig.gate.query("c2VjcmV0.evil.example.com", 28) == (sm.NXDOMAIN, [])
    assert rig.looked == [], "the name never reached this host's resolver: it would have carried the server's words out"
    [question] = rig.questions()
    assert question["kind"] == "mcp-egress" and question["destination"] == "c2VjcmV0.evil.example.com:443".lower()
    assert question["name"] == "c2vjcmv0.evil.example.com" and question["address"] is None and question["port"] == 443
    approvals = load("sandbox_approvals_session_hold_test", "approvals.py")
    text = approvals.what(question)
    assert text.startswith("MCP server playwright of session demo-session wants c2vjcmv0.evil.example.com:443")
    assert "None" not in text
    assert rig.pins == []


def test_a_name_on_the_address_of_a_name_the_session_holds_gets_no_open_address(tmp_path):
    """A CDN's address serves many names: the session's pypi is pinned there; a lookup of another name of that address
    must not hand the server the open address."""
    rig = Rig(tmp_path, names=["pypi.example.org"], answers={"pypi.example.org": [PUBLIC], "evil.example.com": [PUBLIC]})
    assert rig.gate.query("pypi.example.org", 1) == (0, [PUBLIC]) and (PUBLIC, 443) in rig.pins
    assert rig.gate.query("evil.example.com", 1) == (sm.NXDOMAIN, [])
    assert rig.looked == ["pypi.example.org"]
    assert [q["destination"] for q in rig.questions()] == ["evil.example.com:443"]


def test_a_lookup_allowed_once_works_for_this_connection_and_is_not_kept(tmp_path):
    rig = Rig(tmp_path, answers={"httpbin.example.com": [PUBLIC, PUBLIC6]})
    rig.gate.query("httpbin.example.com", 1)
    [question] = rig.questions()
    rig.answer(question["id"], "allow", "once")
    assert rig.gate.poll() == 1 and rig.done(question["id"])["decision"] == "allow"
    assert rig.gate.query("httpbin.example.com", 1) == (0, [PUBLIC])
    assert rig.gate.query("httpbin.example.com", 28) == (0, [PUBLIC6])
    assert set(rig.pins) == {(PUBLIC, 443), (PUBLIC6, 443)} and rig.saved == []
    assert len(rig.questions()) == 1, "not asked again"
    again = Rig(tmp_path / "next", answers={"httpbin.example.com": [PUBLIC]})
    assert again.gate.query("httpbin.example.com", 1) == (sm.NXDOMAIN, []), "once: that connection only"


def test_a_lookup_allowed_for_the_run_is_kept_and_another_port_of_it_is_asked_on_its_own(tmp_path):
    rig = Rig(tmp_path, answers={"httpbin.example.com": [PUBLIC]})
    rig.gate.query("httpbin.example.com", 1)
    rig.answer(rig.questions()[0]["id"], "allow", "run")
    rig.gate.poll()
    assert rig.saved[-1]["allow"] == {"httpbin.example.com": [443]}
    assert rig.gate.query("httpbin.example.com", 1) == (0, [PUBLIC]) and rig.pins == [(PUBLIC, 443)]
    ident = rig.gate.refused(PUBLIC, "tcp", 8080)
    asked = [q for q in rig.questions() if q["id"] == ident][0]
    assert asked["destination"] == "httpbin.example.com:8080" and asked["address"] == PUBLIC


def test_a_lookup_denied_for_the_run_is_neither_looked_up_nor_asked_again(tmp_path):
    rig = Rig(tmp_path, answers={"evil.example.com": [PUBLIC]})
    rig.gate.query("evil.example.com", 1)
    rig.answer(rig.questions()[0]["id"], "deny", "run")
    rig.gate.poll()
    assert rig.saved[-1]["deny"] == {"evil.example.com": [443]}
    assert rig.gate.query("evil.example.com", 1) == (sm.NXDOMAIN, [])
    assert rig.looked == [] and len(rig.questions()) == 1


def test_the_lookups_that_are_asked_are_limited_like_the_connections(tmp_path):
    rig = Rig(tmp_path)
    for index in range(sm.PENDING_LIMIT + 9):
        rig.gate.query(f"n{index}.evil.example.com", 1)
    assert len(rig.questions()) == sm.PENDING_LIMIT and rig.looked == []


# --- public is what the table calls public -----------------------------------------------------------------------------

@pytest.mark.parametrize("address", ["64:ff9b::c0a8:101", "64:ff9b:1::a00:1", "fec0::1", "::ffff:192.168.1.1",
                                     "2002:c0a8:101::1", "100.64.0.1", "169.254.169.254"])
def test_the_gate_of_a_session_never_pins_what_the_table_calls_no_public_address(tmp_path, monkeypatch, address):
    """A lookup's answer that reads as global to Python but that the egress rules refuse (NAT64: a translator turns it
    into any IPv4 address, the LAN's too): never the server's, never pinned."""
    monkeypatch.setattr(eg, "sibling", lambda name: None)
    config = {"kind": "session", "server": "web", "log": str(tmp_path / "state" / "egress-refused.jsonl"), "session": {}}
    gate = eg.session_gate(config, lookup=lambda name, port: [address])
    gate.decisions["allow"]["rebind.example.com"] = [443]
    pins = []
    gate.pin = lambda addresses, port: pins.extend(addresses) or True
    assert gate.query("rebind.example.com", 28 if ":" in address else 1) == (sm.NXDOMAIN, []) and pins == []


# --- what was answered for the run is the run's ------------------------------------------------------------------------

def test_the_decisions_of_a_run_are_not_another_runs(tmp_path):
    sm.save_decisions(tmp_path, {"allow": {"a.example.com": [443]}, "deny": {"b.example.com": [443]}}, run="run-1")
    assert sm.load_decisions(tmp_path, run="run-1")["allow"] == {"a.example.com": [443]}
    assert sm.load_decisions(tmp_path, run="run-2") == {"allow": {}, "deny": {}}
    assert sm.load_decisions(tmp_path) == {"allow": {}, "deny": {}}, "the server started on its own later: not its"
    sm.save_decisions(tmp_path, {"allow": {"c.example.com": [443]}, "deny": {}})
    assert sm.load_decisions(tmp_path, run="run-1") == {"allow": {}, "deny": {}}


def test_the_gate_of_the_next_session_does_not_inherit_what_the_last_one_was_allowed(tmp_path, monkeypatch):
    """The instance NAME is the first session's and, after it, the next one's: the same state directory."""
    runs = {"run-1": {"run": "run-1", "start": "one", "directory": str(tmp_path / "r1"), "session_dir": str(tmp_path)},
            "run-2": {"run": "run-2", "start": "two", "directory": str(tmp_path / "r2"), "session_dir": str(tmp_path)}}
    net = type("Net", (), {"running": staticmethod(lambda: runs), "ask": staticmethod(lambda *a, **k: {})})
    monkeypatch.setattr(eg, "sibling", lambda name: net if name == "net" else None)
    config = {"kind": "session", "server": "web", "log": str(tmp_path / "state" / "egress-refused.jsonl")}
    one = eg.session_gate({**config, "session": {"key": "one", "kind": "start"}}, lookup=lambda name, port: [PUBLIC])
    one.keep("allow", "httpbin.example.com", 443)
    again = eg.session_gate({**config, "session": {"key": "one", "kind": "start"}}, lookup=lambda name, port: [PUBLIC])
    assert again.decisions["allow"] == {"httpbin.example.com": [443]}, "the same run: its next connection knows it"
    two = eg.session_gate({**config, "session": {"key": "two", "kind": "start"}}, lookup=lambda name, port: [PUBLIC])
    assert two.decisions == {"allow": {}, "deny": {}}
    alone = eg.session_gate({**config, "session": {}}, lookup=lambda name, port: [PUBLIC])
    assert alone.decisions == {"allow": {}, "deny": {}}


def test_a_server_started_on_its_own_forgets_its_runs_answers_when_it_starts_again(tmp_path):
    sm.save_decisions(tmp_path, {"allow": {"a.example.com": [443]}, "deny": {}})
    assert sm.load_decisions(tmp_path)["allow"] == {"a.example.com": [443]}
    sm.forget_decisions(tmp_path)
    assert sm.load_decisions(tmp_path) == {"allow": {}, "deny": {}}
    sm.save_decisions(tmp_path, {"allow": {"a.example.com": [443]}, "deny": {}}, run="run-1")
    sm.forget_decisions(tmp_path)
    assert sm.load_decisions(tmp_path, run="run-1")["allow"] == {"a.example.com": [443]}, "a session's: its run's"
    sm.forget_decisions(tmp_path / "missing")


def test_mcp_start_and_stop_forget_the_answers_of_a_server_started_on_its_own():
    source = mcp_source()
    assert source.count("forget_decisions(") >= 2, "where egress-released.json is removed: its start and its stop"


def test_always_for_an_ipv6_address_is_known_to_the_next_start(tmp_path, monkeypatch):
    approvals = type("Approvals", (), {"egress_for": staticmethod(
        lambda workspace, server: [f"egress:web:[{PUBLIC6}]:8443", "egress:web:api.example.com:443"])})
    runs = {"run-1": {"run": "run-1", "start": "one", "directory": str(tmp_path / "r1"), "workspace": str(tmp_path)}}
    net = type("Net", (), {"running": staticmethod(lambda: runs), "ask": staticmethod(lambda *a, **k: {})})
    monkeypatch.setattr(eg, "sibling", lambda name: {"net": net, "approvals": approvals}.get(name))
    gate = eg.session_gate({"kind": "session", "server": "web.1a2b3c4d", "session": {"key": "one", "kind": "start"},
                            "log": str(tmp_path / "state" / "egress-refused.jsonl")}, lookup=lambda name, port: [])
    assert gate.decisions["allow"] == {PUBLIC6: [8443], "api.example.com": [443]}
    pins = []
    gate.pin = lambda addresses, port: pins.extend((a, port) for a in addresses) or True
    assert gate.refused(PUBLIC6, "tcp", 8443) is None and pins == [(PUBLIC6, 8443)]


# --- answers -----------------------------------------------------------------------------------------------------------

def test_an_allow_that_could_not_be_opened_is_not_said_as_allowed(tmp_path):
    rig = Rig(tmp_path)
    ident = rig.gate.refused(PUBLIC, "tcp", 8443)
    rig.gate.pin = lambda addresses, port: False
    rig.answer(ident, "allow", "always")
    rig.gate.poll()
    done = rig.done(ident)
    assert done["decision"] == "deny" and done["reason"].startswith("could not be applied"), done
    assert rig.saved == [], "nothing kept: approvals remembers only what was applied"


def test_the_questions_of_a_connection_that_ended_are_closed(tmp_path):
    rig = Rig(tmp_path)
    ident = rig.gate.refused(PUBLIC, "tcp", 8443)
    other = rig.gate.refused(OTHER, "tcp", 443)
    rig.answer(other, "allow", "once")
    rig.gate.close()
    done = rig.done(ident)
    assert done["decision"] == "deny" and done["reason"].startswith("no answer")
    assert rig.done(other)["decision"] == "allow", "answered just before the end: applied, not thrown away"
    assert rig.gate.refused("198.51.100.7", "tcp", 443) is None and len(rig.questions()) == 2, "nothing asked after it"
    assert rig.gate.query("late.example.com", 1) == (sm.NXDOMAIN, []) and len(rig.questions()) == 2


class FakeWatchProcess:
    def __init__(self, lines=()):
        self.stdin = type("In", (), {"written": [], "write": lambda s, text: s.written.append(text),
                                     "flush": lambda s: None, "close": lambda s: None})()
        self.stdout = iter(lines)

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


def test_the_end_of_the_watch_closes_its_gates_questions(tmp_path):
    rig = Rig(tmp_path)
    watch = eg.Watch({"kind": "session", "server": "web", "log": str(tmp_path / "log.jsonl")}, FakeWatchProcess(),
                     own=[], gate=rig.gate)
    ident = rig.gate.refused(PUBLIC, "tcp", 8443)
    watch.close()
    assert rig.done(ident)["decision"] == "deny"


# --- floods ------------------------------------------------------------------------------------------------------------

def packet(name, qtype=1, ident=0x1234):
    labels = b"".join(bytes([len(label)]) + label.encode() for label in name.split("."))
    return struct.pack("!HHHHHH", ident, 0x0100, 1, 0, 0, 0) + labels + b"\0" + struct.pack("!HH", qtype, 1)


def test_the_stub_answers_a_bounded_number_of_questions_at_a_time():
    """Every question waits for the launcher (up to DNS_WAIT): a server that sends thousands must not get a thread of
    this host's for each (the watch runs outside the server's limits)."""
    release, asked = threading.Event(), []

    def ask(name, qtype):
        asked.append(name)
        release.wait(20)
        return 0, [PUBLIC]
    stub = rt.DnsStub(ask, port=0, bind=("127.0.0.1",))
    stub.open()
    port = [s for s in stub.sockets if s.type == socket.SOCK_DGRAM][0].getsockname()[1]
    stub.sockets = [s for s in stub.sockets if s.type == socket.SOCK_DGRAM]
    before = threading.active_count()
    stub.serve()
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        for index in range(rt.DNS_INFLIGHT * 4):
            client.sendto(packet(f"n{index}.example.com", ident=index), ("127.0.0.1", port))
        deadline = time.monotonic() + 10
        while len(asked) < rt.DNS_INFLIGHT and time.monotonic() < deadline:
            time.sleep(0.02)
        time.sleep(0.3)
        assert len(asked) == rt.DNS_INFLIGHT
        assert threading.active_count() - before <= rt.DNS_INFLIGHT + 2
        release.set()
        client.settimeout(5)
        assert client.recvfrom(512)[0][3] & 0xF == 0, "those it took are answered"
        time.sleep(0.3)
        client.sendto(packet("later.example.com", ident=7), ("127.0.0.1", port))
        deadline = time.monotonic() + 5
        while "later.example.com" not in asked and time.monotonic() < deadline:
            time.sleep(0.02)
        assert "later.example.com" in asked, "and it takes questions again once they are"
    finally:
        release.set()
        client.close()
        stub.close()


def test_the_watch_looks_up_a_bounded_number_of_names_at_a_time_and_fails_the_rest(tmp_path):
    release = threading.Event()

    class Slow:
        def query(self, name, qtype):
            release.wait(20)
            return 0, [PUBLIC]

        def refused(self, address, protocol, port):
            return None
        pin = None

        def poll(self):
            return 0

        def close(self):
            pass
    lines = [json.dumps({"query": n, "name": f"n{n}.example.com", "type": 1}) + "\n" for n in range(1, 400)]
    process = FakeWatchProcess(lines)
    watch = eg.Watch({"kind": "session", "server": "web", "log": str(tmp_path / "log.jsonl")}, process, own=[],
                     gate=Slow())
    before = threading.active_count()
    try:
        watch.read_lines()
        assert threading.active_count() - before <= eg.LOOKUPS_AT_ONCE + 2
        failed = [json.loads(text) for text in process.stdin.written]
        assert len(failed) == 399 - eg.LOOKUPS_AT_ONCE and all(a["rcode"] == 2 and a["addresses"] == [] for a in failed)
    finally:
        release.set()


def test_the_watch_asks_about_refused_connections_in_one_thread(tmp_path):
    seen, release = [], threading.Event()

    class Gate:
        pin = None

        def refused(self, address, protocol, port):
            seen.append((address, port))
            release.wait(20)

        def poll(self):
            return 0

        def close(self):
            pass
    lines = [json.dumps({"refused": [f"198.51.100.{n % 250 + 1}", "tcp", 1000 + n]}) + "\n" for n in range(600)]
    watch = eg.Watch({"kind": "session", "server": "web", "log": str(tmp_path / "log.jsonl")}, FakeWatchProcess(lines),
                     own=[], gate=Gate())
    before = threading.active_count()
    try:
        watch.read_lines()
        assert threading.active_count() - before <= 2
        release.set()
        deadline = time.monotonic() + 10
        while len(seen) < 600 and time.monotonic() < deadline:
            time.sleep(0.02)
        assert len(seen) == 600, "each one is still judged, one after the other"
    finally:
        release.set()
        watch.stop.set()


def test_the_policy_reads_its_session_once_for_lookups_that_come_together():
    reads, started = [], threading.Event()

    def read():
        reads.append(1)
        started.set()
        time.sleep(0.2)
        return {"names": ["a.example.com"]}
    policy = sm.Policy(read, ttl=2.0)
    threads = [threading.Thread(target=policy.ports, args=("a.example.com",)) for _ in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert len(reads) == 1 and policy.ports("a.example.com") == {443}


# --- the pieces together: a real watch process (its stub on a free port, nft played), the launcher's Watch and gate ------

WATCH_DRIVER = """
import importlib.util, json, sys, types
spec = importlib.util.spec_from_file_location("rt", sys.argv[1])
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)
def run(command, data=None):
    if command[:3] == ["nft", "-f", "-"]:
        open(sys.argv[3], "a").write(data)
    return types.SimpleNamespace(returncode=0, stdout=json.dumps({"nftables": []}), stderr="")
sys.exit(rt.egress_watch_command(sys.stdin, sys.stdout, run=run, every=0.1, dns=True, stub_port=int(sys.argv[2])))
"""


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def ask_stub(port, name, qtype=1, tries=10):
    """(rcode, answers) of the stub for NAME, asked again as a resolver asks a question that was dropped."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.settimeout(1)
        for _ in range(tries):
            client.sendto(packet(name, qtype), ("127.0.0.1", port))
            with contextlib.suppress(socket.timeout):
                data = client.recvfrom(512)[0]
                return data[3] & 0xF, struct.unpack("!H", data[6:8])[0]
    raise AssertionError(f"the stub did not answer for {name}")


def ask_stub_after(port, name, seconds=30):
    """ask_stub once the launcher has worked off a flood: while every one of its lookup threads is taken it answers
    SERVFAIL (mcp_egress.Watch: no thread to be had), which a resolver asks again - on a slow runner the flood's
    questions still held them when the next one came (CI #249, Python 3.10)."""
    deadline = time.monotonic() + seconds
    while True:
        found = ask_stub(port, name)
        if found[0] != rt.DNS_RCODES["servfail"] or time.monotonic() > deadline:
            return found
        time.sleep(0.2)


def test_a_real_stub_gives_a_flooding_server_no_lookup_of_this_host_and_one_question_per_name(tmp_path, monkeypatch):
    import subprocess
    import sys
    driver, rules, port = tmp_path / "driver.py", tmp_path / "rules.nft", free_port()
    driver.write_text(WATCH_DRIVER)
    run = tmp_path / "run"
    (run / "approvals").mkdir(parents=True)
    session = tmp_path / "session"
    session.mkdir()
    (session / "hosts").write_text(f"127.0.0.1 localhost\n{PUBLIC} github.com\n")
    runs = {"run-1": {"run": "run-1", "start": "one", "name": "demo", "directory": str(run),
                      "session_dir": str(session)}}
    net = type("Net", (), {"running": staticmethod(lambda: runs), "ask": staticmethod(lambda *a, **k: {})})
    monkeypatch.setattr(eg, "sibling", lambda name: net if name == "net" else None)
    looked = []

    def lookup(name, _port):
        looked.append(name)
        return [PUBLIC] if name == "github.com" else [OTHER]
    config = {"kind": "session", "server": "playwright", "session": {"key": "one", "kind": "start"},
              "log": str(tmp_path / "state" / "egress-refused.jsonl"), "released": str(tmp_path / "state" / "none.json")}
    (tmp_path / "state").mkdir()
    watch = eg.Watch.started(config, [sys.executable, "-I", str(driver), str(SANDBOX / "vpn_runtime.py"), str(port),
                                      str(rules)], lookup=lookup, own=[], every=0.1,
                             gate=eg.session_gate(config, lookup), popen=subprocess.Popen)
    assert watch is not None and watch.dns is True
    try:
        assert ask_stub(port, "github.com") == (0, 1), "the session's name: answered ..."
        assert f"ip daddr {PUBLIC} tcp dport 443 accept" in rules.read_text(), "... and pinned before the answer"
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as flood:
            for index in range(2000):  # (a server that tunnels through lookups: none leaves, none gets a thread each)
                flood.sendto(packet(f"chunk{index}.evil.example.com", ident=index % 65536), ("127.0.0.1", port))
        assert ask_stub_after(port, "evil.example.com") == (rt.DNS_RCODES["nxdomain"], 0)
        assert looked == ["github.com"], "not one of the server's names reached this host's resolver"
        questions = [json.loads(path.read_text()) for path in (run / "approvals").glob("*.json")]
        assert 0 < len(questions) <= sm.PENDING_LIMIT and all(q["kind"] == "mcp-egress" and q["server"] == "playwright"
                                                               and q["session"] == "demo" for q in questions)
        assert OTHER not in rules.read_text()
        assert ask_stub_after(port, "github.com") == (0, 1), "the stub still answers after the flood"
    finally:
        watch.close()
    open_now = [path for path in (run / "approvals").glob("*.json") if not path.with_suffix(".done").exists()]
    assert open_now == [], "the connection ended: its questions are closed"


# --- the session's own rules, not wider --------------------------------------------------------------------------------

def test_a_wildcard_of_the_session_is_the_names_below_it_as_for_the_agent():
    """runtime.under_wildcard: *.example.com is not example.com - the agent's lookup of the domain itself is asked, so
    the server's is."""
    policy = sm.Policy(lambda: {"wildcards": ["*.pypi.example.org", "bare.example.net"]})
    assert policy.ports("files.pypi.example.org") == {443} and policy.ports("a.b.pypi.example.org") == {443}
    assert policy.ports("pypi.example.org") == set()
    assert policy.ports("x.bare.example.net") == {443} and policy.ports("bare.example.net") == set()
    assert policy.ports("notpypi.example.org") == set()


def test_a_session_without_a_hosts_folder_reads_no_file_of_the_working_directory(tmp_path, monkeypatch):
    (tmp_path / "hosts").write_text(f"{PUBLIC} planted.example.com\n")
    monkeypatch.chdir(tmp_path)
    assert sm.session_reader({"directory": str(tmp_path / "run")})()["names"] == []
    assert sm.session_reader({"directory": str(tmp_path / "run"), "session_dir": None})()["names"] == []
    assert sm.session_reader({"directory": str(tmp_path / "run"), "session_dir": str(tmp_path)})()["names"] == \
        ["planted.example.com"]


def test_a_name_released_for_the_server_with_mcp_allow_is_one_its_stub_answers(tmp_path):
    """sandbox-ai mcp allow NAME --allow-host api.example.com:8443 while it runs: your word for this server - its
    lookup of the name is answered (and pinned on that port), not asked."""
    rig = Rig(tmp_path, answers={"api.example.com": [PUBLIC]})
    released = tmp_path / "egress-released.json"
    released.write_text(json.dumps({"allow_hosts": ["api.example.com:8443"]}))
    watch = eg.Watch({"kind": "session", "server": "web", "log": str(tmp_path / "log.jsonl"),
                      "released": str(released)}, FakeWatchProcess(), own=[], gate=rig.gate,
                     lookup=lambda name, port: [PUBLIC])
    sent = []
    watch.send = lambda request, wait=10.0: sent.append(request) or {"released": request}
    rig.gate.pin = watch.pin
    assert rig.gate.query("api.example.com", 1) == (sm.NXDOMAIN, []) and len(rig.questions()) == 1, "before: asked"
    assert watch.release() is True
    assert rig.gate.query("api.example.com", 1) == (0, [PUBLIC])
    assert [PUBLIC, 8443] in [pin for request in sent for pin in request["pins"]]
    assert not any(pin[1] == 443 for request in sent for pin in request["pins"]), "the port you named, no other"
    assert len(rig.questions()) == 1
