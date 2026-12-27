"""A catalog MCP server of network egress-all reaches what its session's agent may reach, and a question for the rest
(pentest 0.2.77, M2/M8/M10: ffuf and playwright reached the whole internet whatever the agent's own allow-list said -
an agent that may reach one host sent anything anywhere, proven with an echo service).

Held here, without Podman or a kernel (the table's kernel side, pasta, `podman unshare nsenter` and the stub's port 53
in a real namespace are a live check):
  - the table of kind "session" refuses everything and opens the pins; its lookups never leave the namespace;
  - the DNS stub (packets, the question it asks the launcher, the answer it gives back);
  - the gate: a name the session may reach is pinned at its lookup; a name outside it is not looked up but asked
    (tests/test_mcp_session_egress_hold.py); another port of a name it may look up, and a raw address, are refused AND
    asked (the question names the server and the session), and an answer opens it for the running server at once -
    allowed once, for the run, always; denied; answered after the time ran out;
  - the question in the human's tools (sandbox-ai approvals: what it says, the answer, "always" kept for the project);
  - the choice: egress-all is the session's, `internet` is the whole internet (with its warning), a server started
    on its own asks into its own queue."""
import importlib.util
import json
import os
from pathlib import Path
import socket
import struct
import sys
import threading
import time
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, SANDBOX / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("sandbox_vpn_runtime_session_test", "vpn_runtime.py")
eg = load("sandbox_mcp_egress_session_test", "mcp_egress.py")
sm = eg.session_module()
PUBLIC = "93.184.216.34"
PUBLIC6 = "2606:2800:220:1:248:1893:25c8:1946"
OTHER = "1.1.1.1"
PASTA = "pasta:--no-map-gw,-t,none,-u,none,-T,none,-U,none"


# --- the table ---------------------------------------------------------------------------------------------------------

def test_the_session_table_refuses_everything_and_opens_only_its_pins():
    rules = rt.egress_rules("session", own=["203.0.113.9"], resolvers=["10.0.2.3"], pins=[(PUBLIC, 443)])
    assert f"add element inet sandbox_ai_mcp_egress egress_targets4 {{ {PUBLIC} . 6 . 443 }}" in rules
    assert rules.split("add element")[0].rstrip().endswith("reject with icmpx type admin-prohibited\n }\n}")
    assert "dport 53 accept" not in rules, "no lookup leaves the namespace: the stub answers them"
    assert "10.0.2.3" not in rules
    assert "oifname \"lo\" accept" in rules, "the stub is on its loopback"


def test_the_session_table_never_pins_a_private_address_nor_a_metadata_service():
    for address in ("192.168.1.1", "10.0.0.1", "169.254.169.254"):
        with pytest.raises(ValueError):
            rt.egress_rules("session", pins=[(address, 443)])


def test_the_session_table_is_proven_after_it_is_loaded():
    rules = rt.egress_rules("session", pins=[(PUBLIC, 443)])
    listing = rules.replace("policy accept;", "policy accept;")
    assert rt.egress_problem(listing, "session") is None
    assert "not one of the server's hosts" in rt.egress_problem(listing.replace(
        "reject with icmpx type admin-prohibited\n }", " }"), "session")


def test_a_release_opens_a_pin_in_the_session_table_while_it_runs():
    lines = rt.egress_release_rules({"pins": [[PUBLIC, 443]]})
    assert lines.strip().endswith(f"ip daddr {PUBLIC} tcp dport 443 accept")


# --- the DNS stub ------------------------------------------------------------------------------------------------------

def packet(name, qtype=1, ident=0x1234, flags=0x0100):
    labels = b"".join(bytes([len(part)]) + part.encode() for part in name.split("."))
    return struct.pack("!HHHHHH", ident, flags, 1, 0, 0, 0) + labels + b"\0" + struct.pack("!HH", qtype, 1)


def parsed(data):
    ident, flags, questions, answers = struct.unpack("!HHHH", data[:8])
    return {"id": ident, "rcode": flags & 0xF, "answers": answers, "qr": bool(flags & 0x8000), "tail": data[12:]}


def test_the_stub_answers_a_lookup_with_what_the_launcher_says():
    asked = []
    stub = rt.DnsStub(lambda name, qtype: (asked.append((name, qtype)) or (0, [PUBLIC, PUBLIC6])))
    answer = parsed(stub.packet(packet("Example.COM")))
    assert asked == [("example.com", 1)]
    assert answer["qr"] and answer["rcode"] == 0 and answer["answers"] == 1 and answer["id"] == 0x1234
    assert socket.inet_aton(PUBLIC) in answer["tail"] and socket.inet_pton(socket.AF_INET6, PUBLIC6) not in answer["tail"]
    answer = parsed(stub.packet(packet("example.com", qtype=28)))
    assert answer["answers"] == 1 and socket.inet_pton(socket.AF_INET6, PUBLIC6) in answer["tail"]


def test_the_stub_answers_nothing_but_addresses():
    asked = []
    stub = rt.DnsStub(lambda name, qtype: asked.append(name) or (0, [PUBLIC]))
    for qtype in (16, 15, 65, 5, 255):  # TXT, MX, HTTPS, CNAME, ANY: no channel out through a lookup
        answer = parsed(stub.packet(packet("data.example.com", qtype=qtype)))
        assert answer["rcode"] == 0 and answer["answers"] == 0
    assert asked == []


def test_the_stub_drops_what_is_no_plain_question():
    stub = rt.DnsStub(lambda name, qtype: (0, []))
    assert stub.packet(b"\x00\x01") is None and stub.packet(b"x" * 40) is None
    response = bytearray(packet("example.com"))
    response[2] |= 0x80  # a response, not a question
    assert stub.packet(bytes(response)) is None


def test_the_stub_fails_a_lookup_whose_question_failed():
    def broken(name, qtype):
        raise RuntimeError("no launcher")
    assert parsed(rt.DnsStub(broken).packet(packet("example.com")))["rcode"] == rt.DNS_RCODES["servfail"]


def test_the_stub_answers_over_udp_and_tcp():
    stub = rt.DnsStub(lambda name, qtype: (0, [PUBLIC]), port=0, bind=("127.0.0.1",))
    stub.open()
    stub.serve()
    try:
        udp = next(s for s in stub.sockets if s.type == socket.SOCK_DGRAM)
        tcp = next(s for s in stub.sockets if s.type == socket.SOCK_STREAM)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.settimeout(5)
            client.sendto(packet("example.com"), udp.getsockname())
            assert parsed(client.recvfrom(512)[0])["answers"] == 1
        with socket.create_connection(tcp.getsockname(), timeout=5) as client:
            query = packet("example.com")
            client.sendall(struct.pack("!H", len(query)) + query)
            length = struct.unpack("!H", client.recv(2, socket.MSG_WAITALL))[0]
            assert parsed(client.recv(length, socket.MSG_WAITALL))["answers"] == 1
    finally:
        stub.close()


def closed_ports_refuse(listeners, close):
    """CLOSE() while each of LISTENERS' threads waits in accept(): then no connection to their ports is taken."""
    addresses = [sock.getsockname()[:2] for sock in listeners]
    assert addresses
    time.sleep(0.3)  # (their threads wait in accept() now)
    close()
    for address in addresses:
        with pytest.raises(ConnectionRefusedError):
            socket.create_connection(address, timeout=5).close()


def test_a_closed_stub_takes_no_connection_any_more():
    """close() only closed the sockets while their threads waited in accept() and recvfrom(): on Linux such a socket
    listens on until that call returns. A stub "closed" took the next connection to its port and dropped it - CI of
    0.2.84: an earlier test's stub held [::]:PORT for the rest of the run, and a web service test whose service got
    the same port number on 127.0.0.1 had its connection to localhost (::1 first) closed in the TLS handshake."""
    stub = rt.DnsStub(lambda name, qtype: (0, [PUBLIC]), port=0, bind=("127.0.0.1", "::1"))
    stub.open()
    stub.serve()
    closed_ports_refuse([s for s in stub.sockets if s.type == socket.SOCK_STREAM], stub.close)


def test_the_watch_hands_the_launchers_answer_to_the_question_that_waits_for_it():
    """egress-watch --dns-gate: {"query"} goes out, the launcher's {"answer"} comes in to the stub's waiting question."""
    slot = {"event": threading.Event(), "answer": None}
    answers = iter([[json.dumps({"answer": 5, "rcode": 0, "addresses": [PUBLIC]}), "not json"], None])
    rt.watch_loop(lambda: set(), lambda seconds: next(answers), 0.01, set(), lambda **fields: None,
                  lambda command, data=None: None, {5: slot}, threading.Lock())
    assert slot["event"].is_set() and slot["answer"]["addresses"] == [PUBLIC]


def test_the_watch_says_whether_its_stub_listens():
    lines = []
    out = types.SimpleNamespace(write=lambda text: lines.append(json.loads(text)), flush=lambda: None)
    rt.egress_watch_command(None, out, run=lambda command, data=None: types.SimpleNamespace(
        returncode=1, stdout="", stderr=""), every=0.01, receive=lambda seconds: None, dns=True, stub_port=0)
    assert lines[0] == {"watching": True, "dns": True}
    lines.clear()
    rt.egress_watch_command(None, out, run=lambda command, data=None: types.SimpleNamespace(
        returncode=1, stdout="", stderr=""), every=0.01, receive=lambda seconds: None)
    assert lines[0] == {"watching": True}, "a server of another kind has no stub"


# --- what the session may reach ---------------------------------------------------------------------------------------

def make_policy(**state):
    state.setdefault("names", [])
    return sm.Policy(lambda: state, kept=lambda: {})


def test_the_policy_is_the_names_the_session_pins_and_its_wildcards():
    policy = make_policy(names=["github.com"], wildcards=["*.pypi.org"])
    assert policy.allows_name("github.com", 443) and not policy.allows_name("github.com", 8080)
    assert policy.allows_name("files.pypi.org", 443)
    assert not policy.allows_name("pypi.org", 443), "the names below it, as for the agent (runtime.under_wildcard)"
    assert not policy.allows_name("evil.example", 443) and not policy.allows_name("notpypi.org", 443)


def test_the_policy_holds_an_address_the_sessions_own_allow_list_holds():
    policy = make_policy(nets=["198.51.100.0/24"], https=["203.0.113.0/24"], tcp=[["192.0.2.7", 8080]])
    assert policy.allows_address("198.51.100.4", 22) and policy.allows_address("203.0.113.5", 443)
    assert not policy.allows_address("203.0.113.5", 80)
    assert policy.allows_address("192.0.2.7", 8080) and not policy.allows_address("192.0.2.7", 80)
    assert not policy.allows_address("93.184.216.34", 443)


def test_the_policy_of_a_session_that_cannot_be_read_allows_nothing():
    def broken():
        raise OSError("gone")
    assert not sm.Policy(broken).allows_name("github.com", 443)


def test_the_session_reader_takes_the_run_files(tmp_path):
    run, hosts = tmp_path / "run", tmp_path / "session"
    run.mkdir(), hosts.mkdir()
    (hosts / "hosts").write_text("127.0.0.1 localhost\n93.184.216.34 api.example.com example.com\n::1 localhost\n")
    (run / "run.json").write_text(json.dumps({"allow_wildcards": ["*.github.com"]}))
    (run / "wildcards.json").write_text(json.dumps(["*.pypi.org"]))
    read = sm.session_reader({"directory": str(run), "session_dir": str(hosts),
                              "show": lambda: {"nets": ["198.51.100.0/24"], "tcp": [[PUBLIC, 8443]]}})
    state = read()
    assert state["names"] == ["api.example.com", "example.com"]
    assert state["wildcards"] == ["*.github.com", "*.pypi.org"]
    assert state["nets"] == ["198.51.100.0/24"] and state["tcp"] == [[PUBLIC, 8443]]


# --- the gate ----------------------------------------------------------------------------------------------------------

class Rig:
    """A gate with a fake resolver, a table that records its pins, and a session's approvals folder."""

    def __init__(self, tmp_path, names=(), wildcards=(), nets=(), answers=None, server="playwright",
                 session="demo-session", timeout=60):
        self.directory = tmp_path / "run"
        (self.directory / "approvals").mkdir(parents=True)
        self.pins, self.said, self.saved = [], [], []
        self.resolver = answers if answers is not None else {}
        self.clock = [1000.0]
        self.state = {"names": list(names), "wildcards": list(wildcards), "nets": list(nets)}
        policy = sm.Policy(lambda: self.state, kept=lambda: self.gate.decisions["allow"])
        questions = sm.Questions(self.directory, {"server": server, "instance": server, "session": session,
                                                  "run": "run-1"}, timeout=timeout, clock=lambda: self.clock[0])
        self.gate = sm.Gate(policy, questions, self.pin, lambda name: self.resolver.get(name, []), None,
                            self.saved.append, self.said.append, lambda: self.clock[0], server)

    def pin(self, addresses, port):
        self.pins += [(a, port) for a in addresses]
        return True

    def questions(self):
        return [json.loads(path.read_text()) for path in sorted((self.directory / "approvals").glob("*.json"))]

    def answer(self, ident, decision, scope):
        (self.directory / "approvals" / f"{ident}.answer").write_text(json.dumps({"decision": decision, "scope": scope}))


def test_a_name_the_session_may_reach_is_pinned_when_the_server_looks_it_up(tmp_path):
    rig = Rig(tmp_path, names=["github.com"], answers={"github.com": [PUBLIC, PUBLIC6]})
    assert rig.gate.query("github.com", 1) == (0, [PUBLIC])
    assert rig.gate.query("github.com", 28) == (0, [PUBLIC6])
    assert set(rig.pins) == {(PUBLIC, 443), (PUBLIC6, 443)}
    assert rig.questions() == []


def test_a_name_outside_the_session_does_not_exist_for_the_server_until_you_allow_it(tmp_path):
    rig = Rig(tmp_path, names=["github.com"], answers={"httpbin.example.com": [PUBLIC]})
    assert rig.gate.query("httpbin.example.com", 1) == (sm.NXDOMAIN, [])
    assert rig.pins == [] and [q["destination"] for q in rig.questions()] == ["httpbin.example.com:443"]


def test_a_lookup_never_gives_the_server_a_private_address(tmp_path):
    rig = Rig(tmp_path, names=["rebind.example.com"], answers={"rebind.example.com": ["192.168.1.9", "127.0.0.1"]})
    assert rig.gate.query("rebind.example.com", 1) == (sm.NXDOMAIN, [])
    assert rig.pins == []


@pytest.mark.parametrize("name", ["localhost", "intranet", "printer.local", "x.internal", "93.184.216.34", "", "a..b"])
def test_a_lookup_of_no_public_name_fails(tmp_path, name):
    assert Rig(tmp_path, answers={name: [PUBLIC]}).gate.query(name, 1) == (sm.NXDOMAIN, [])


def test_a_lookup_whose_pin_fails_fails_too(tmp_path):
    rig = Rig(tmp_path, names=["github.com"], answers={"github.com": [PUBLIC]})
    rig.gate.pin = lambda addresses, port: False
    assert rig.gate.query("github.com", 1) == (sm.SERVFAIL, [])


def test_a_connection_outside_the_session_is_asked_and_the_question_names_the_server_and_the_session(tmp_path):
    rig = Rig(tmp_path, names=["httpbin.example.com"], answers={"httpbin.example.com": [PUBLIC]})
    rig.gate.query("httpbin.example.com", 1)
    ident = rig.gate.refused(PUBLIC, "tcp", 8080)
    [question] = rig.questions()
    assert ident == question["id"] and question["kind"] == "mcp-egress"
    assert question["server"] == "playwright" and question["session"] == "demo-session"
    assert question["destination"] == "httpbin.example.com:8080" and question["address"] == PUBLIC
    approvals = load("sandbox_approvals_session_test", "approvals.py")
    assert approvals.what(question).startswith(
        f"MCP server playwright of session demo-session wants httpbin.example.com:8080 ({PUBLIC}:8080)")
    assert rig.pins == [(PUBLIC, 443)], "the session's HTTPS of it; the other port refused until you answer"
    assert rig.gate.refused(PUBLIC, "tcp", 8080) is None and len(rig.questions()) == 1, "asked once while it waits"


def test_an_address_never_looked_up_is_asked_as_an_address(tmp_path):
    rig = Rig(tmp_path)
    rig.gate.refused(PUBLIC, "tcp", 8443)
    [question] = rig.questions()
    assert question["destination"] == f"{PUBLIC}:8443" and question["name"] is None


def test_allowed_once_opens_the_destination_for_the_running_server_at_once(tmp_path):
    rig = Rig(tmp_path, names=["httpbin.example.com"], answers={"httpbin.example.com": [PUBLIC, OTHER]})
    rig.gate.query("httpbin.example.com", 1)
    ident = rig.gate.refused(PUBLIC, "tcp", 8080)
    assert rig.gate.poll() == 0 and (PUBLIC, 8080) not in rig.pins
    rig.answer(ident, "allow", "once")
    assert rig.gate.poll() == 1
    assert {(PUBLIC, 8080), (OTHER, 8080)} <= set(rig.pins), "every address of the name it looked up (a CDN)"
    done = json.loads((rig.directory / "approvals" / f"{ident}.done").read_text())
    assert done["decision"] == "allow" and rig.saved == [], "once: this connection only, nothing kept"


def test_allowed_for_the_run_is_kept_and_not_asked_again(tmp_path):
    rig = Rig(tmp_path, names=["httpbin.example.com"], answers={"httpbin.example.com": [PUBLIC]})
    rig.gate.query("httpbin.example.com", 1)
    rig.answer(rig.gate.refused(PUBLIC, "tcp", 8080), "allow", "run")
    rig.gate.poll()
    assert rig.saved and rig.saved[-1]["allow"] == {"httpbin.example.com": [8080]}
    # the next connection of the same session's server: a lookup pins it, no question
    other = Rig(tmp_path / "again", answers={"httpbin.example.com": [PUBLIC]})
    other.gate.decisions = rig.saved[-1]
    assert other.gate.query("httpbin.example.com", 1) == (0, [PUBLIC]) and (PUBLIC, 8080) in other.pins
    assert other.questions() == []


def test_denied_is_refused_and_not_asked_again_for_the_run(tmp_path):
    rig = Rig(tmp_path, names=["httpbin.example.com"], answers={"httpbin.example.com": [PUBLIC]})
    rig.gate.query("httpbin.example.com", 1)
    rig.answer(rig.gate.refused(PUBLIC, "tcp", 8080), "deny", "run")
    rig.gate.poll()
    assert rig.pins == [(PUBLIC, 443)] and rig.saved[-1]["deny"] == {"httpbin.example.com": [8080]}
    assert rig.gate.refused(PUBLIC, "tcp", 8080) is None and len(rig.questions()) == 1


def test_an_answer_that_came_after_the_time_ran_out_still_opens_it(tmp_path):
    rig = Rig(tmp_path, timeout=60)
    ident = rig.gate.refused(PUBLIC, "tcp", 443)
    rig.clock[0] += 120
    rig.gate.poll()
    state = json.loads((rig.directory / "approvals" / f"{ident}.state").read_text())
    assert state["state"] == "timeout" and rig.pins == [], "no decision: it stays refused and open"
    rig.answer(ident, "allow", "run")
    rig.gate.poll()
    assert (PUBLIC, 443) in rig.pins


def test_what_the_session_allows_opens_without_a_question(tmp_path):
    rig = Rig(tmp_path, nets=["93.184.216.0/24"])
    assert rig.gate.refused(PUBLIC, "tcp", 443) is None
    assert rig.pins == [(PUBLIC, 443)] and rig.questions() == []


def test_what_the_session_releases_while_it_runs_opens_without_a_question(tmp_path):
    rig = Rig(tmp_path, answers={"api.example.com": [PUBLIC]})
    assert rig.gate.query("api.example.com", 1) == (sm.NXDOMAIN, []) and len(rig.questions()) == 1
    rig.state["names"].append("api.example.com")  # `sandbox-ai net allow --allow-host` for the session, later
    assert rig.gate.query("api.example.com", 1) == (0, [PUBLIC]), "the same lookup works now"
    assert (PUBLIC, 443) in rig.pins and len(rig.questions()) == 1


def test_udp_is_refused_and_never_asked(tmp_path):
    rig = Rig(tmp_path)
    assert rig.gate.refused(PUBLIC, "udp", 443) is None and rig.questions() == [] and rig.pins == []


def test_the_questions_of_a_connection_are_limited(tmp_path):
    rig = Rig(tmp_path)
    for index in range(sm.PENDING_LIMIT + 5):
        rig.gate.refused(f"198.51.100.{index + 1}", "tcp", 443)
    assert len(rig.questions()) == sm.PENDING_LIMIT


def test_the_decisions_of_the_run_are_read_back_from_the_state_directory(tmp_path):
    sm.save_decisions(tmp_path, {"allow": {"a.example.com": [443, 8080]}, "deny": {"b.example.com": [443]}})
    assert sm.load_decisions(tmp_path) == {"allow": {"a.example.com": [443, 8080]}, "deny": {"b.example.com": [443]}}
    (tmp_path / sm.DECISIONS_FILE).write_text("[1]")
    assert sm.load_decisions(tmp_path) == {"allow": {}, "deny": {}}
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".")], "no temporary file left"


# --- the human's tools -------------------------------------------------------------------------------------------------

@pytest.fixture()
def approvals(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    module = load("sandbox_approvals_session_answer_test", "approvals.py")
    return module


def question_of(rig):
    """The question of the server's lookup of a name its session does not hold."""
    rig.gate.query("httpbin.example.com", 1)
    return rig.questions()[0]["id"]


def test_approvals_lists_and_answers_the_question_in_the_sessions_queue(tmp_path, approvals):
    rig = Rig(tmp_path, answers={"httpbin.example.com": [PUBLIC]})
    ident = question_of(rig)
    record = {"directory": str(rig.directory), "run": "run-1", "workspace": str(tmp_path / "project")}
    found = approvals.questions({"run-1": record})
    assert [q["id"] for _run, _record, q in found] == [ident]
    reply = approvals.answer(ident, "allow", "run", runs={"run-1": record}, out=lambda text: None)
    assert reply["decision"] == "allow" and reply["scope"] == "run"
    rig.gate.poll()
    assert rig.gate.query("httpbin.example.com", 1) == (0, [PUBLIC]) and (PUBLIC, 443) in rig.pins, \
        "the answer of `sandbox-ai approvals allow` opens it for the server live: the same lookup works"


def test_always_keeps_the_destination_for_the_project_and_a_later_start_has_it(tmp_path, approvals):
    project = tmp_path / "project"
    project.mkdir()
    rig = Rig(tmp_path, answers={"httpbin.example.com": [PUBLIC]})
    ident = question_of(rig)
    record = {"directory": str(rig.directory), "run": "run-1", "workspace": str(project)}
    stop = threading.Event()

    def server_side():  # (the server's gate applies the answer and writes .done, as it does while it runs)
        while not stop.is_set():
            rig.gate.poll()
            time.sleep(0.05)
    thread = threading.Thread(target=server_side)
    thread.start()
    try:
        approvals.answer(ident, "allow", "always", runs={"run-1": record}, out=lambda text: None, wait=5)
    finally:
        stop.set()
        thread.join()
    assert approvals.egress_for(project, "playwright") == ["egress:playwright:httpbin.example.com:443"]
    assert approvals.egress_for(project, "other") == []
    assert approvals.remembered()[str(project)]["mcp_egress"] == ["egress:playwright:httpbin.example.com:443"]
    assert approvals.forget(project, "egress:playwright:httpbin.example.com:443") is True
    assert approvals.egress_for(project) == []


def test_a_destination_remembered_always_is_known_to_the_next_gate(tmp_path, approvals, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    with approvals.approved_store() as data:
        approvals.remember_in(data, project, mcp_egress="egress:playwright:httpbin.example.com:443")
    monkeypatch.setattr(eg, "sibling", lambda name: approvals if name == "approvals" else None)
    monkeypatch.setattr(eg, "resolve_session", lambda held: {"key": "k", "directory": str(tmp_path / "run"),
                                                              "workspace": str(project), "label": "demo"})
    gate = eg.session_gate({"kind": "session", "server": "playwright", "session": {"key": "k", "kind": "start"},
                            "log": str(tmp_path / "state" / "egress-refused.jsonl")},
                           lookup=lambda name, port: [PUBLIC])
    assert gate.decisions["allow"] == {"httpbin.example.com": [443]}
    gate.pin = lambda addresses, port: True
    assert gate.query("httpbin.example.com", 1) == (0, [PUBLIC])


def test_a_server_started_on_its_own_asks_into_its_own_queue(tmp_path, monkeypatch):
    state = tmp_path / "state" / "sandbox-ai" / "mcp" / "ffuf"
    state.mkdir(parents=True)
    gate = eg.session_gate({"kind": "session", "server": "ffuf", "log": str(state / "egress-refused.jsonl")},
                           lookup=lambda name, port: [PUBLIC])
    assert gate.query("example.com", 1) == (sm.NXDOMAIN, []), "no session: nothing but what you answer"
    [path] = list((state / "approvals").glob("*.json"))
    question = json.loads(path.read_text())
    assert question["server"] == "ffuf" and question["session"] is None
    approvals = load("sandbox_approvals_alone_test", "approvals.py")
    assert "MCP server ffuf (started on its own) wants example.com:443" in approvals.what(question)
    assert approvals.mcp_runs(tmp_path / "state").get("mcp-ffuf"), "listed as run mcp-ffuf"


# --- the choice --------------------------------------------------------------------------------------------------------

def test_egress_all_is_the_sessions_and_internet_is_the_whole_internet():
    session = {"key": "k1", "kind": "start"}
    config = eg.egress_config({"network": "full", "session": session}, network=PASTA, session=session)
    assert config["kind"] == "session" and config["session"] == session
    assert eg.egress_config({"network": "internet"}, network=PASTA)["kind"] == "internet"
    assert eg.egress_config({"network": "none"}) is None


def test_behind_a_vpn_a_session_server_stays_its_sessions_and_asks(monkeypatch):
    """(Until 0.2.87 it was kind "hosts" with nothing pinned there: blind. tests/test_mcp_vpn_egress_all.py.)"""
    monkeypatch.setattr(eg, "settings", lambda *a, **kw: {"egress": "session", "tls_check": False})
    config = eg.egress_config({"network": "full"}, vpn=True, hosts_file="/s/h")
    assert config["kind"] == "session" and config["hosts"] == [] and "hosts_file" not in config


def test_the_run_line_of_a_session_server_has_exactly_the_stub_as_its_resolver():
    line = ["podman", "run", f"--network={PASTA}", "--dns=127.0.0.1", "img"]
    assert eg.run_line(line, PASTA, dns="127.0.0.1")[2] == "img"
    for bad in (["podman", "run", f"--network={PASTA}", "img"],
                ["podman", "run", f"--network={PASTA}", "--dns=127.0.0.1", "--dns=8.8.8.8", "img"],
                ["podman", "run", f"--network={PASTA}", "--dns=8.8.8.8", "img"]):
        with pytest.raises(ValueError):
            eg.run_line(bad, PASTA, dns="127.0.0.1")
    with pytest.raises(ValueError):
        eg.run_line(line, PASTA)  # (a server of another kind takes no --dns)


class FakePodman:
    """podman create/init/inspect/unshare/start/rm, as the guard calls them."""

    def __init__(self):
        self.calls, self.loaded = [], None

    def run(self, command, **options):
        self.calls.append(command)
        text, out = " ".join(command), ""
        if "create" in command:
            out = "a" * 64 + "\n"
        elif "inspect" in command and "--format" in command and "NetworkMode" in text:
            out = f"{PASTA}|/run/user/1000/netns/n1|/run/containers/resolv.conf|false"
        elif "-f" in command and "-" in command[-1:]:
            self.loaded = options.get("input")
        elif "list" in command:
            out = self.loaded or ""
        return types.SimpleNamespace(returncode=0, stdout=out, stderr="")


def test_the_guard_starts_a_session_server_only_with_its_stub(tmp_path, monkeypatch):
    fake = FakePodman()
    started = []

    class Process:
        returncode = 0

        def wait(self):
            return 0

        def poll(self):
            return 0
    watches = []

    def started_watch(cls, config, command, **options):
        watches.append((command, options))
        return types.SimpleNamespace(dns=True, close=lambda: None)
    monkeypatch.setattr(eg.Watch, "started", classmethod(started_watch))
    monkeypatch.setattr(eg, "session_gate", lambda config, lookup=None: "the gate")
    config = {"kind": "session", "network": PASTA, "hosts": [], "allow_private": [], "allow_tcp": [],
              "server": "playwright", "log": str(tmp_path / "egress-refused.jsonl"), "session": {"key": "k"}}
    command = ["podman", "run", f"--network={PASTA}", "--dns=127.0.0.1", "img"]
    status = eg.guard(config, command, run=fake.run, popen=lambda c, **o: started.append(c) or Process(), own=[],
                      read=lambda path: "nameserver 127.0.0.1\n")
    assert status == 0 and started
    assert "table inet" in fake.loaded and "tcp dport" not in fake.loaded, "nothing pinned before it looks anything up"
    assert watches[0][0][-1] == "--dns-gate" and watches[0][1]["gate"] == "the gate"


def test_the_guard_removes_a_session_server_whose_stub_did_not_start(tmp_path, monkeypatch):
    fake = FakePodman()
    monkeypatch.setattr(eg.Watch, "started", classmethod(lambda cls, config, command, **options:
                                                         types.SimpleNamespace(dns=False, close=lambda: None)))
    monkeypatch.setattr(eg, "session_gate", lambda config, lookup=None: None)
    config = {"kind": "session", "network": PASTA, "hosts": [], "allow_private": [], "allow_tcp": [],
              "server": "playwright", "log": str(tmp_path / "egress-refused.jsonl"), "session": {}}
    with pytest.raises(ValueError, match="DNS stub"):
        eg.guard(config, ["podman", "run", f"--network={PASTA}", "--dns=127.0.0.1", "img"], run=fake.run,
                 popen=lambda c, **o: pytest.fail("started"), own=[], read=lambda path: "")
    assert any("rm" in call for call in fake.calls), "removed unstarted"


# --- the watch of a connection, with the gate ---------------------------------------------------------------------------

class FakeWatchProcess:
    def __init__(self, lines):
        self.stdin = types.SimpleNamespace(write=self.take, flush=lambda: None, close=lambda: None)
        self.stdout = iter(lines)
        self.written, self.stopped = [], threading.Event()

    def take(self, text):
        self.written.append(json.loads(text))

    def wait(self, timeout=None):
        return 0


def test_the_watch_answers_the_stubs_lookups_and_asks_about_what_the_table_refused(tmp_path):
    asked, refused = [], []
    gate = types.SimpleNamespace(
        pin=None, query=lambda name, qtype: asked.append((name, qtype)) or (0, [PUBLIC]),
        refused=lambda address, protocol, port: refused.append((address, protocol, port)), poll=lambda: 0)
    config = {"kind": "session", "server": "playwright", "log": str(tmp_path / "egress-refused.jsonl"),
              "released": str(tmp_path / "released.json")}
    process = FakeWatchProcess([json.dumps({"watching": True, "dns": True}),
                                json.dumps({"query": 7, "name": "example.com", "type": 1}),
                                json.dumps({"refused": [PUBLIC, "tcp", 443]})])
    watch = eg.Watch(config, process, own=[], gate=gate)
    assert gate.pin == watch.pin
    watch.read_lines()
    deadline = time.time() + 5
    while time.time() < deadline and not (process.written and refused):
        time.sleep(0.02)
    assert watch.dns is True and asked == [("example.com", 1)]
    assert {"answer": 7, "rcode": 0, "addresses": [PUBLIC]} in process.written
    assert refused == [(PUBLIC, "tcp", 443)]
    assert "not reachable for its session" in (tmp_path / "egress-refused.jsonl").read_text()


def test_the_watch_never_pins_an_address_of_this_host(tmp_path):
    process = FakeWatchProcess([])
    watch = eg.Watch({"kind": "session"}, process, own=["203.0.113.9"], gate=types.SimpleNamespace(pin=None))
    sent = []
    watch.send = lambda request, wait=10.0: sent.append(request) or {"released": request}
    assert watch.pin(["203.0.113.9"], 443) is False and sent == []
    assert watch.pin(["203.0.113.9", PUBLIC], 443) is True and sent[0]["pins"] == [[PUBLIC, 443]]


# --- the start: which session a server serves ---------------------------------------------------------------------------


def mcp_module():
    sys.path.insert(0, str(ROOT / "tests"))
    import test_mcp_egress as unit
    return unit.m, unit.IMAGE


def test_a_start_gives_an_egress_all_server_its_session_and_no_other_network():
    mcp, image = mcp_module()
    start = types.SimpleNamespace(start_key="session-one")
    full = mcp.with_start_session(start, {"image": image, "network": "full"})
    assert full["session"] == {"key": "session-one", "kind": "start"}
    for definition in ({"image": image, "network": "internet"}, {"image": image, "network": "allowlist",
                                                               "hosts": ["a.example.com:443"]},
                       {"image": image, "network": "lan"}, {"image": image, "network": "none"},
                       {"image": image, "network": "targets"}):
        assert mcp.with_start_session(start, definition) == definition, definition["network"]
    assert mcp.with_start_session(types.SimpleNamespace(), {"image": image, "network": "full"}) == \
        {"image": image, "network": "full"}, "started on its own: no session, its own queue"
    run = types.SimpleNamespace(run_id="run-9")
    assert mcp.with_start_session(run, {"image": image, "network": "full"})["session"] == \
        {"key": "run-9", "kind": "run"}


def test_another_session_is_another_instance_of_the_server():
    mcp, image = mcp_module()
    base = {"image": image, "network": "full"}
    one = mcp.with_start_session(types.SimpleNamespace(start_key="one"), base)
    two = mcp.with_start_session(types.SimpleNamespace(start_key="two"), base)
    digest = lambda definition: mcp.definition_digest(definition, "podman", None)  # noqa: E731
    assert len({digest(base), digest(one), digest(two)}) == 3
    assert mcp.own_instance("ffuf", digest(one)) != mcp.own_instance("ffuf", digest(two))


def test_a_definition_file_never_names_a_session(tmp_path):
    mcp, image = mcp_module()
    with pytest.raises(ValueError, match="session is set by a start"):
        mcp.validated({"x": {"image": image, "network": "full", "session": {"key": "k", "kind": "start"}}}, "f")
    with pytest.raises(ValueError, match="session is"):
        mcp.validated_image({"image": image, "network": "full", "session": {"key": 1}}, "t")


def test_the_session_of_a_plan_is_found_among_the_running_starts():
    held = {"key": "session-one", "kind": "start"}
    running = {"mcp-ffuf": {"run": "mcp-ffuf", "kind": "mcp", "directory": "/x"},
               "run-5": {"run": "run-5", "start": "session-one", "name": "pentest", "directory": "/r/run-5",
                         "session_dir": "/r/s", "workspace": "/w"}}
    found = eg.resolve_session(held, running)
    assert found["directory"] == "/r/run-5" and found["label"] == "pentest" and found["workspace"] == "/w"
    assert eg.resolve_session(held, {}) == held, "no run now: its own queue (the key stays)"
    assert eg.resolve_session(None, running) == {}


def test_the_internet_choice_is_a_warning_and_never_a_refusal():
    mcp, image = mcp_module()
    note = mcp.egress_note("web", {"image": image, "network": "internet"})
    assert "whole public internet" in note and "whatever its session's allow-list says" in note
    assert "sandbox-ai mcp set web --network session" in note
    assert mcp.network_label({"image": image, "network": "internet"}) == "internet (the whole internet, not your LAN)"
    assert mcp.network_value("internet") == "internet" and "internet" in mcp.NETWORKS
    validated = mcp.validated({"x": {"image": image, "network": "internet"}}, "t")
    assert validated["x"]["network"] == "internet"
