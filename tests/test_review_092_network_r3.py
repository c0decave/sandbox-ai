"""Review 0.2.92, network round 3 (live on a Mac first, each finding then proved here): a lookup the agent made
before the human released its domain stays unanswered after `net allow --allow-domain` (the host's watch never looks
at a question it saw again), net allow's table says a run of this sandbox-ai was "started by an older sandbox-ai",
and its take-back line leaves out the host ports it lists."""
import importlib.util
import json
from pathlib import Path
import threading
import time

from test_net import fake_resolver, net, no_login_runtime, rt, sandbox  # noqa: F401 - the fixtures

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_approvals_r3", ROOT / "sandbox/approvals.py")
ap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ap)


def wildcard_run(tmp_path):
    directory = tmp_path / "run"
    (directory / "approvals").mkdir(parents=True)
    session = tmp_path / "session"
    session.mkdir()
    (session / "hosts").write_text("127.0.0.1 localhost\n")
    record = {"run": "claude-1", "pid": 1, "workspace": str(tmp_path), "session_dir": str(session),
              "allow_wildcards": []}
    (directory / "run.json").write_text(json.dumps(record))
    return {**record, "directory": str(directory)}


def watching(approvals, notes, auto):
    stop = threading.Event()
    thread = threading.Thread(target=ap.watch, args=(approvals, stop), kwargs={
        "notify": lambda title, text: notes.append(text), "interval": 0.05,
        "wildcards": lambda question, rec, wildcard: auto.append((question["name"], wildcard))})
    thread.start()
    return stop, thread


def wait_for(condition, seconds=5):
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.05)
    return condition()


# --- F1: a lookup asked before its domain was released stayed unanswered ---------------------------------------------

def test_a_lookup_asked_before_its_domain_is_released_is_answered_once_it_is(tmp_path):
    """Live (Mac, podman): `curl https://de.wikipedia.org` asked "look up de.wikipedia.org"; then `net allow
    --allow-domain wikipedia.org`. fr.wikipedia.org resolved at once, de.wikipedia.org did not: every lookup of it
    reopened the old question (tries 2, 3 ...), which the host's watch had seen before the wildcard came and never
    looked at again - the agent got SERVFAIL or a timeout, the human a question for a name already released."""
    record = wildcard_run(tmp_path)
    approvals = Path(record["directory"]) / "approvals"
    (approvals / "1700000000-1-1.json").write_text(json.dumps({"id": "1700000000-1-1", "kind": "dns",
                                                               "name": "de.example.org"}))
    (approvals / "1700000000-1-2.json").write_text(json.dumps({"id": "1700000000-1-2", "kind": "dns",
                                                               "name": "other.example"}))
    (approvals / "1700000000-1-3.json").write_text(json.dumps({"id": "1700000000-1-3", "kind": "dns",
                                                               "name": "answered.example.org"}))
    notes, auto = [], []
    stop, thread = watching(approvals, notes, auto)
    try:
        assert wait_for(lambda: len(notes) == 3)  # the three were announced
        assert auto == []
        (approvals / "1700000000-1-3.done").write_text(json.dumps({"decision": "deny"}))  # the human answered it
        time.sleep(0.2)
        (Path(record["directory"]) / "wildcards.json").write_text(json.dumps(["*.example.org"]))  # net allow
        assert wait_for(lambda: auto)
        time.sleep(0.3)
    finally:
        stop.set()
        thread.join(5)
    assert auto == [("de.example.org", "*.example.org")]  # the answered one and the other name are left alone
    assert len(notes) == 3  # nothing is announced a second time


def test_a_lookup_the_watch_answered_below_a_wildcard_is_not_answered_twice(tmp_path):
    record = wildcard_run(tmp_path)
    (Path(record["directory"]) / "wildcards.json").write_text(json.dumps(["*.example.org"]))
    approvals = Path(record["directory"]) / "approvals"
    (approvals / "1700000000-1-1.json").write_text(json.dumps({"id": "1700000000-1-1", "kind": "dns",
                                                               "name": "api.example.org"}))
    notes, auto = [], []
    stop, thread = watching(approvals, notes, auto)
    try:
        assert wait_for(lambda: auto)
        (Path(record["directory"]) / "wildcards.json").write_text(json.dumps(["*.example.org", "*.example.net"]))
        time.sleep(0.4)
    finally:
        stop.set()
        thread.join(5)
    assert auto == [("api.example.org", "*.example.org")]


# --- F2/F3: net allow's table after the change ----------------------------------------------------------------------

def test_net_allow_does_not_call_a_run_of_this_sandbox_ai_an_older_ones(sandbox):
    """Live: `net allow nr3 --allow-host example.org`, then `net revoke` of it - the table after the revoke said "its
    start's own allowances are not recorded: it was started by an older sandbox-ai", of a run this very sandbox-ai
    had started (its run.json has "reach"); net show of the same run did not say it."""
    record = json.loads((sandbox["run"] / "run.json").read_text())
    (sandbox["run"] / "run.json").write_text(json.dumps({**record, "reach": [
        {"kind": "https", "what": "api.anthropic.com", "source": "provider"}]}))
    lines = []
    assert net.main(["allow", "--allow-host", "example.org"], out=lines.append, resolver=fake_resolver) == 0
    assert net.main(["revoke", "--allow-host", "example.org"], out=lines.append, resolver=fake_resolver) == 0
    assert not [line for line in lines if "older sandbox-ai" in line], lines


def test_the_take_back_line_names_the_host_ports_it_lists(sandbox, monkeypatch, tmp_path):
    record = json.loads((sandbox["run"] / "run.json").read_text())
    (sandbox["run"] / "run.json").write_text(json.dumps({**record, "host_relay": True}))
    monkeypatch.setattr(net, "start_relay", lambda record, port: None)
    monkeypatch.setattr(net, "stop_relay", lambda record, port: None)

    class Relay:
        def __init__(self, port, directory, upstream=None):
            self.port = port

        def close(self):
            pass
    sandbox["network"].relay_factory, sandbox["network"].relay_dir = Relay, tmp_path
    lines = []
    assert net.main(["allow", "--allow-host-port", "9125"], out=lines.append, resolver=fake_resolver) == 0
    take_back = [line for line in lines if "take back:" in line]
    assert take_back and "--allow-host-port PORT" in take_back[-1], lines


# --- F4: with `net allow --dns`, an answer larger than the client's UDP size never came over TCP either -----------

import socket  # noqa: E402
import struct  # noqa: E402

import pytest  # noqa: E402

from test_review_092_network_r1 import dns_question, free_port  # noqa: E402

OPT_1232 = b"\0" + struct.pack("!HHIH", 41, 1232, 0, 0)
OPT_512 = b"\0" + struct.pack("!HHIH", 41, 512, 0, 0)


def with_opt(query, opt=OPT_1232):
    return query[:10] + struct.pack("!H", 1) + query[12:] + opt


def edns_size(query):
    """The query's EDNS UDP size (512 without an OPT record)."""
    if not struct.unpack("!H", query[10:12])[0]:
        return 512
    end = rt.dns_name_end(query, 12) + 4
    return struct.unpack("!H", query[end + 3:end + 5])[0]


@pytest.fixture
def forwarding_stub(tmp_path, monkeypatch):
    """The UDP stub and its TCP front of a run with `net allow --dns` (outside the mode open), before a nameserver of
    the test's whose TXT answer is 1.9 KB: truncated (TC, no records) for a UDP size below 1232 (its own size, as the
    resolvers of the DNS flag day have it), whole else."""
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
    server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server.bind(("127.0.0.1", 0))
    server.settimeout(0.2)
    got, stop = [], threading.Event()

    def nameserver():
        while not stop.is_set():
            try:
                data, peer = server.recvfrom(4096)
            except OSError:
                continue
            got.append(data)
            question_end = rt.dns_name_end(data, 12) + 4
            opt = struct.unpack("!H", data[10:12])[0]
            records = b"".join(b"\xc0\x0c" + struct.pack("!HHIH", 16, 1, 30, 201) + bytes([200]) + b"t" * 200
                               for _ in range(9))
            if edns_size(data) < 1232:
                answer = data[:2] + struct.pack("!HHHHH", 0x8380, 1, 0, 0, opt) + data[12:question_end] + \
                    (OPT_1232 if opt else b"")
            else:
                answer = data[:2] + struct.pack("!HHHHH", 0x8180, 1, 9, 0, opt) + data[12:question_end] + records + \
                    (OPT_1232 if opt else b"")
            server.sendto(answer, peer)
    port = free_port()
    common = {"port": port, "stop": stop, "forward": lambda: ["127.0.0.1"], "opened": lambda: False}
    threads = [threading.Thread(target=nameserver, daemon=True),
               threading.Thread(target=rt.dns_logger, args=(set(),), daemon=True,
                                kwargs={**common, "upstream_port": server.getsockname()[1]}),
               threading.Thread(target=rt.dns_tcp_front, daemon=True, kwargs=common)]
    for thread in threads:
        thread.start()
    time.sleep(0.3)

    def over_tcp(query):
        with socket.create_connection(("127.0.0.1", port), timeout=5) as client:
            client.sendall(struct.pack("!H", len(query)) + query)
            size = struct.unpack("!H", client.recv(2))[0]
            body = b""
            while len(body) < size:
                body += client.recv(size - len(body))
            return body
    yield {"tcp": over_tcp, "got": got}
    stop.set()
    for thread in threads:
        thread.join(5)
    server.close()


@pytest.mark.parametrize("edns", [False, True], ids=["without-edns", "edns-512"])
def test_a_truncated_answers_retry_over_tcp_gets_the_whole_answer(forwarding_stub, edns):
    """Live (Mac, `net allow --dns`): `dig TXT microsoft.com` - "Truncated, retrying in TCP mode", and the TCP answer
    was the same truncated one (the front asks the UDP stub, which asked the nameserver with the client's UDP size).
    `dig +bufsize=512 TXT google.com` (1 KB) and `dig +noedns` failed so - glibc's resolver sends no EDNS: every
    answer over 512 bytes. Now the TCP front asks with a UDP size of 1232 and, where the client sent no OPT record,
    takes the added one out of the answer. (microsoft.com's 4.9 KB still needs TCP to the nameserver: kept.)"""
    query = dns_question("big.example", qtype=16)
    query = with_opt(query, OPT_512) if edns else query
    answer = forwarding_stub["tcp"](query)
    flags, qd, an, ns, ar = struct.unpack("!HHHHH", answer[2:12])
    assert not flags & 0x0200, "still truncated"
    assert an == 9
    assert ar == (1 if edns else 0)  # an OPT record only for a client that sent one
    assert edns_size(forwarding_stub["got"][-1]) == 1232


def test_dns_edns_widened_and_stripped():
    plain = dns_question("a.example")
    widened, added = rt.dns_edns_widened(plain)
    assert added and rt.dns_query_fault(widened) is None and edns_size(widened) == 1232
    small, added = rt.dns_edns_widened(with_opt(plain, OPT_512))
    assert not added and edns_size(small) == 1232 and len(small) == len(with_opt(plain))
    big = with_opt(plain, b"\0" + struct.pack("!HHIH", 41, 8192, 0x8000, 0))
    assert rt.dns_edns_widened(big) == (big, False)  # never lowered; the DO bit kept
    odd = plain + b"junk"
    assert rt.dns_edns_widened(odd) == (odd, False)  # what the stub refuses goes as it came
    reply = widened[:2] + b"\x81\x80" + widened[4:]
    stripped = rt.dns_edns_stripped(reply)
    assert struct.unpack("!H", stripped[10:12])[0] == 0 and stripped == reply[:10] + b"\0\0" + plain[12:]
    assert rt.dns_edns_stripped(b"\x00\x01") == b"\x00\x01"  # unreadable: as it is
