"""The path of a released name lookup from its question to packets (user 2026-12-10: "Auflösen freigeben" in a remote
sandbox, yet the agent said it did not work): the DNS stub of the sandbox files the question (and refuses the lookup at
once), `sandbox-ai approvals allow` on the machine the sandbox runs on pins the name in the sandbox's /etc/hosts and
writes the answer, the supervisor opens the firewall for the addresses. Real stub, real broker, real answer; only
the host's resolver and the firewall are fakes. docs/design/network-approvals-local-remote.md."""
import json
import socket
import struct
import threading
import time

import pytest

import test_approvals_rework as rework
from test_approvals_rework import live, wait_for  # noqa: F401 - the fixture

net, rt, ap = rework.net, rework.rt, rework.ap
ADDRESS = "93.184.216.34"
NAME = "files.example.org"


def packet(host, qtype=1, ident=7):
    question = b"".join(bytes([len(p)]) + p.encode() for p in host.split(".")) + b"\0" + struct.pack("!HH", qtype, 1)
    return struct.pack("!HHHHHH", ident, 0x100, 1, 0, 0, 0) + question


def ask_stub(port, host, qtype=1, wait=2):
    """(rcode, answer count) of the stub's reply to a lookup of HOST."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.settimeout(wait)
        client.sendto(packet(host, qtype), ("127.0.0.1", port))
        reply = client.recv(1024)
    return reply[3] & 0xF, struct.unpack("!H", reply[6:8])[0]


@pytest.fixture
def stub(live, tmp_path, monkeypatch):
    """The run's DNS stub on a free port, reading the sandbox's /etc/hosts (tmp_path/hosts) as the supervisor does."""
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
    (tmp_path / "hosts").write_text("127.0.0.1 localhost\n")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    stop = threading.Event()
    thread = threading.Thread(target=rt.dns_logger, args=(set(), port, stop, live["broker"]), daemon=True,
                              kwargs={"pins": rt.HostsPins(tmp_path / "hosts"), "wildcards": lambda: set()})
    thread.start()
    time.sleep(0.2)
    yield port
    stop.set()
    thread.join(3)


def only_question(live):
    assert wait_for(lambda: len(list(live["approvals"].glob("*.json"))) == 1)
    return json.loads(next(live["approvals"].glob("*.json")).read_text())


def release(question, scope="once", resolver=None):
    lines = []
    ap.answer(question["id"], "allow", scope, resolver=resolver or (lambda host: [ADDRESS]), out=lines.append,
              wait=1.0)
    return lines


def test_a_released_name_resolves_at_once_for_every_type_the_resolvers_ask(live, stub):
    assert ask_stub(stub, NAME) == (3, 0), "refused at once"
    question = only_question(live)
    assert question["kind"] == "dns" and question["name"] == NAME
    release(question)
    assert ask_stub(stub, NAME, 1) == (0, 1)
    assert ask_stub(stub, NAME, 28) == (0, 0), "no AAAA record: NOERROR without answers, not a refusal"
    # A resolver of its own (Chromium, c-ares) also asks the types it knows (HTTPS 65, TXT 16, CNAME 5, SVCB 64): a
    # name that exists has no record of them: NOERROR without answers - NXDOMAIN says the NAME does not exist.
    for qtype in (65, 64, 16, 5, 15):
        assert ask_stub(stub, NAME, qtype)[0] == 0, qtype


def test_the_name_resolves_only_after_the_sandbox_opened_its_addresses(live, stub, monkeypatch):
    """The retry of the agent connects within milliseconds of the first lookup that works: pinned before the
    supervisor read the answer (0.2 s; a second for a question that timed out), it met a closed firewall."""
    made = live["broker"]
    opened = []
    real = made.network.change

    def slow(request, ssh=True):
        time.sleep(0.4)  # (nft, the proxy's allow file)
        result = real(request, ssh)
        opened.append(request)
        return result
    monkeypatch.setattr(made.network, "change", slow)
    assert ask_stub(stub, NAME) == (3, 0)
    question = only_question(live)
    seen = []
    real_update = net.update_hosts
    monkeypatch.setattr(net, "update_hosts", lambda record, names, remove=(): (
        seen.append(list(opened)), real_update(record, names, remove))[1])
    release(question, "run")
    assert seen == [[{"op": "allow", "https": [ADDRESS]}]], "pinned after its addresses were opened"
    assert ask_stub(stub, NAME) == (0, 1)


def test_retries_before_the_answer_ask_nothing_new_and_a_late_once_stays_for_every_later_lookup(live, stub):
    """The agent retries while the human has not answered, the question times out meanwhile (60 s in a real run), and
    the answer comes after: it is the same question all along, and its answer - given as "once" - holds for the lookups
    that follow (the name is pinned for the run: the first lookup that works does not use it up)."""
    for _ in range(3):
        assert ask_stub(stub, NAME) == (3, 0)
    question = only_question(live)
    made = live["broker"]
    assert wait_for(lambda: made.late and not made.pending), "its try timed out: still open, answerable"
    assert ask_stub(stub, NAME) == (3, 0)
    assert wait_for(lambda: made.pending), "the next lookup opens the same question again"
    assert len(list(live["approvals"].glob("*.json"))) == 1 and only_question(live)["id"] == question["id"]
    assert wait_for(lambda: made.late and not made.pending)
    release(question, "once")  # (the question had timed out: a late answer)
    for _ in range(3):
        assert ask_stub(stub, NAME) == (0, 1)
    assert (live["approvals"] / f"{question['id']}.done").exists()
    assert json.loads((live["approvals"] / f"{question['id']}.answer").read_text())["scope"] == "run"
    assert any(change == ("change", json.dumps({"op": "allow", "https": [ADDRESS]}, sort_keys=True))
               for change in made.network.changes)


def test_a_denied_name_stays_refused_without_a_new_question_until_it_is_asked_again(live, stub):
    assert ask_stub(stub, NAME) == (3, 0)
    question = only_question(live)
    ap.answer(question["id"], "deny", "run", out=lambda line: None)
    assert wait_for(lambda: (live["approvals"] / f"{question['id']}.done").exists())
    assert ask_stub(stub, NAME) == (3, 0)
    time.sleep(0.3)
    assert len(list(live["approvals"].glob("*.json"))) == 1, "a denied name is not asked again by itself"
    status, lines = rework.cli("ask-again", question["id"])
    assert status == 0, lines
    assert ask_stub(stub, NAME) == (3, 0)
    assert wait_for(lambda: len(list(live["approvals"].glob("*.json"))) == 2), "asked again: a new question"


class Answering:
    """A broker standing in for the supervisor's: every question gets ANSWER."""

    def __init__(self, answer):
        self.answer = answer

    def ask(self, kind, details, wait=True, late=None):
        return self.answer


def run_stub(tmp_path, monkeypatch, broker, **kwargs):
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    stop = threading.Event()
    thread = threading.Thread(target=rt.dns_logger, args=(set(), port, stop, broker), daemon=True, kwargs=kwargs)
    thread.start()
    time.sleep(0.2)
    return port, stop, thread


def test_a_lookup_nobody_answered_in_time_is_a_failure_for_now_not_a_name_that_does_not_exist(tmp_path, monkeypatch):
    """A name below a released wildcard waits for the host's answer; none in time (SERVFAIL: the resolver says
    "temporary failure", try again), a refusal (NXDOMAIN) for what the host denied."""
    for answer, rcode in ((rt.NOT_ANSWERED, 2), ("refused", 3)):
        broker = Answering({"decision": "deny", "scope": "once", "reason": answer})
        port, stop, thread = run_stub(tmp_path, monkeypatch, broker, wildcards=lambda: {"example.org"})
        try:
            assert ask_stub(port, NAME) == (rcode, 0), answer
        finally:
            stop.set()
            thread.join(3)


def test_nameservers_that_do_not_answer_are_a_failure_for_now_not_a_name_that_does_not_exist(tmp_path, monkeypatch):
    """`net allow --dns` where the network lets no DNS to 1.1.1.1 / 8.8.8.8 leave (a remote host's): every lookup
    came back NXDOMAIN - "Name or service not known", the agent reported the release did not work."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as silent:
        silent.bind(("127.0.0.1", 0))  # takes the queries, never answers
        upstream = silent.getsockname()[1]
        port, stop, thread = run_stub(tmp_path, monkeypatch, None, forward=lambda: ["127.0.0.1"],
                                      upstream_port=upstream)
        try:
            assert ask_stub(port, NAME, wait=5) == (2, 0)
        finally:
            stop.set()
            thread.join(3)


def test_a_name_the_sandbox_did_not_apply_is_not_pinned(live, stub, monkeypatch):
    made = live["broker"]

    def refuse(request, ssh=True):
        raise ValueError("the kill switch holds")
    monkeypatch.setattr(made.network, "change", refuse)
    assert ask_stub(stub, NAME) == (3, 0)
    question = only_question(live)
    # (the answer is an error: the page, the web interface and a phone never say "allowed" for it - review 2)
    with pytest.raises(ValueError, match="the sandbox did not apply it .*could not be applied: the kill switch holds"):
        release(question, "run")
    assert ask_stub(stub, NAME) == (3, 0), "still refused: its addresses are closed, nothing is pinned"


def test_the_agents_intro_says_a_refused_lookup_is_asked_and_worth_retrying():
    """The agent saw a name that "does not exist" and reported that the release did not work: what it reads at the
    start tells it the lookup is asked in the background and to retry the same name (the skill says it, but the
    skill is only read after a failure)."""
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("agent_sandbox_net_intro", Path(__file__).resolve().parents[1] /
                                                  "sandbox/agent_sandbox.py")
    sandbox = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sandbox)
    intro = sandbox.load_intro_module()
    text = intro.text({"folders": [{"sandbox": "/work", "mode": "rw", "kind": "project"}]})
    assert "as if the name did not exist" in text and "retry it every few seconds" in text and "port 443" in text
    assert "retry it" not in intro.text({"folders": [], "offline": True}), "no question is asked offline"
