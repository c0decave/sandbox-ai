"""Review 0.2.92, area network, round 1 (docs/reviews/092/network-r1.md): what the DNS stub over TCP (dns_tcp_front)
says about who asked, and the names of a query forwarded as it came (the mode open) that the canary and blocklist
checks read."""
import importlib.util
import json
from pathlib import Path
import socket
import struct
import subprocess
import sys
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_net_review_092_network_r1", ROOT / "sandbox/net.py")
net = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(net)
rt = net.launcher().RUNTIME


def dns_question(name, qtype=1, ident=0x4243):
    return struct.pack("!HHHHHH", ident, 0x0100, 1, 0, 0, 0) + b"".join(
        bytes([len(label)]) + label.encode() for label in name.split(".")) + b"\0" + struct.pack("!HH", qtype, 1)


def free_port():
    """A port free for UDP and TCP both (the stub takes the same number for each): the UDP one the kernel gave can be
    taken for TCP on a busy machine (CI #266: "Address already in use") - another is tried then."""
    for _ in range(50):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp, socket.socket() as tcp:
            udp.bind(("127.0.0.1", 0))
            port = udp.getsockname()[1]
            try:
                tcp.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise OSError("no port free for both UDP and TCP")


def records(path, wait=5.0, until=lambda found: bool(found)):
    deadline = time.monotonic() + wait
    while True:
        found = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        if until(found) or time.monotonic() > deadline:
            return found
        time.sleep(0.05)


@pytest.fixture
def stub(tmp_path, monkeypatch):
    """The supervisor's DNS stub, UDP and TCP, on a port of its own, with the real Attribution (this /proc)."""
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
    (tmp_path / "hosts").write_text("192.0.2.53 pinned.lab\n")
    port, stop = free_port(), threading.Event()
    who = rt.Attribution(proc=Path("/proc"))
    common = {"port": port, "stop": stop, "who": who}
    threads = [threading.Thread(target=rt.dns_logger, args=({"pinned.lab"},), daemon=True,
                                kwargs={**common, "pins": rt.HostsPins(tmp_path / "hosts")}),
               threading.Thread(target=rt.dns_tcp_front, daemon=True, kwargs=common)]
    for thread in threads:
        thread.start()
    time.sleep(0.3)
    yield {"port": port, "logs": tmp_path}
    stop.set()
    for thread in threads:
        thread.join(5)


CLIENT = r"""
import socket, struct, sys, time
query = bytes.fromhex(sys.argv[2])
with socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=5) as client:
    client.sendall(struct.pack("!H", len(query)) + query)
    head = client.recv(2)
    size = struct.unpack("!H", head)[0]
    body = b""
    while len(body) < size:
        body += client.recv(size - len(body))
    print(body[3] & 0xF, flush=True)
    time.sleep(1.0)  # (its socket stays open while the stub's record is written)
"""


def test_a_lookup_over_tcp_names_the_program_that_asked_not_the_supervisor(stub):
    # The TCP front asked the UDP stub from a socket of its own: the stub's record (and its question, its canary
    # alarm) named the supervisor - the process holding that socket - as the program that looked the name up.
    query = dns_question("nowhere.lab")
    client = subprocess.Popen([sys.executable, "-I", "-c", CLIENT, str(stub["port"]), query.hex()],
                              stdout=subprocess.PIPE, text=True)
    try:
        assert client.stdout.readline().strip() == "3"  # (NXDOMAIN, as over UDP)
        found = records(stub["logs"] / "egress-denied.jsonl")
    finally:
        client.wait(10)
    assert [r["host"] for r in found] == ["nowhere.lab"]
    process = found[0].get("process") or {}
    assert process.get("pid") == client.pid, process
    assert process.get("pid") != __import__("os").getpid()


def test_a_lookup_over_udp_still_names_its_own_program(stub):
    code = (r"import socket, sys, time; s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(5); "
            r"s.sendto(bytes.fromhex(sys.argv[2]), ('127.0.0.1', int(sys.argv[1]))); print(s.recv(512)[3] & 15, "
            r"flush=True); time.sleep(1.0)")
    client = subprocess.Popen([sys.executable, "-I", "-c", code, str(stub["port"]), dns_question("away.lab").hex()],
                              stdout=subprocess.PIPE, text=True)
    try:
        assert client.stdout.readline().strip() == "3"
        found = records(stub["logs"] / "egress-denied.jsonl")
    finally:
        client.wait(10)
    assert (found[0].get("process") or {}).get("pid") == client.pid


def test_the_relayed_askers_are_forgotten_once_answered(stub):
    with socket.create_connection(("127.0.0.1", stub["port"]), timeout=5) as client:
        rt.dns_tcp_send(client, dns_question("pinned.lab"))
        assert socket.inet_aton("192.0.2.53") in rt.dns_tcp_read(client)
    assert rt.DNS_TCP_ASKERS == {}


# --- the names of a query forwarded as it came (the mode open) ----------------------------------------------------

def pointer_query():
    """Two questions: the first one label whose bytes are "telemetry.lab" in wire form, the second "x" and a pointer
    into that label - "x.telemetry.lab" to a nameserver that follows it."""
    first = b"\x0e\x09telemetry\x03lab\x00"
    header = struct.pack("!HHHHHH", 0x5151, 0x0100, 2, 0, 0, 0)
    return header + first + struct.pack("!HH", 1, 1) + b"\x01x" + struct.pack("!H", 0xC000 | 13) + \
        struct.pack("!HH", 1, 1)


def test_dns_query_names_follows_a_compression_pointer():
    assert "x.telemetry.lab" in rt.dns_query_names(pointer_query())


def test_dns_query_names_of_a_pointer_loop_ends():
    looped = struct.pack("!HHHHHH", 1, 0x0100, 1, 0, 0, 0) + struct.pack("!H", 0xC000 | 12) + struct.pack("!HH", 1, 1)
    assert rt.dns_query_names(looped) == []


def test_in_the_mode_open_every_question_is_read_not_the_first_16():
    many = struct.pack("!HHHHHH", 1, 0x0100, 20, 0, 0, 0) + b"".join(
        b"\x01" + bytes([97 + n]) + b"\x03lab\x00" + struct.pack("!HH", 1, 1) for n in range(20))
    assert len(rt.dns_query_names(many)) == 16
    assert len(rt.dns_query_names(many, limit=rt.DNS_QUESTIONS_READ)) == 20


def test_an_unreadable_query_is_still_forwarded_in_the_mode_open(open_stub):
    # (Pentest Mode's decision, review P2: what the stub cannot read goes on as it came - no name of it can be resolved)
    looped = struct.pack("!HHHHHH", 0x77, 0x0100, 1, 0, 0, 0) + struct.pack("!H", 0xC000 | 12) + struct.pack("!HH", 1, 1)
    answer = open_stub["ask"](looped)
    assert answer[:2] == b"\x00\x77" and answer[3] & 0xF == 0 and len(open_stub["got"]) == 1


@pytest.fixture
def open_stub(tmp_path, monkeypatch):
    """The UDP stub in the mode open, DNS allowed to a nameserver of the test's that records what reaches it."""
    monkeypatch.setattr(rt, "LOG_DIR", tmp_path)
    (tmp_path / "sandbox-ai-telemetry.list").write_text("telemetry.lab\n")
    lists = rt.DnsBlocklists({"lists": [{"id": "sandbox-ai-telemetry", "name": "telemetry", "category": "telemetry",
                                         "file": "sandbox-ai-telemetry.list"}]}, tmp_path)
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
            server.sendto(data[:2] + b"\x81\x80" + data[4:], peer)
    port = free_port()
    threads = [threading.Thread(target=nameserver, daemon=True),
               threading.Thread(target=rt.dns_logger, args=(set(),), daemon=True,
                                kwargs={"port": port, "stop": stop, "forward": lambda: ["127.0.0.1"],
                                        "upstream_port": server.getsockname()[1], "opened": lambda: True,
                                        "blocklists": lists})]
    for thread in threads:
        thread.start()
    time.sleep(0.3)

    def ask(query):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.settimeout(5)
            client.sendto(query, ("127.0.0.1", port))
            return client.recv(4096)
    yield {"ask": ask, "got": got, "logs": tmp_path}
    stop.set()
    for thread in threads:
        thread.join(5)
    server.close()


def test_in_the_mode_open_a_blocklisted_name_behind_a_pointer_is_not_forwarded(open_stub):
    answer = open_stub["ask"](pointer_query())
    assert answer[3] & 0xF != 0 and open_stub["got"] == []
    assert "telemetry" in (open_stub["logs"] / "egress-denied.jsonl").read_text()


def test_in_the_mode_open_a_query_with_more_questions_than_are_read_is_not_forwarded(open_stub):
    many = struct.pack("!HHHHHH", 7, 0x0100, 17, 0, 0, 0) + b"".join(
        b"\x01" + bytes([97 + n]) + b"\x03lab\x00" + struct.pack("!HH", 1, 1) for n in range(16)) + \
        b"\x01q\x09telemetry\x03lab\x00" + struct.pack("!HH", 1, 1)
    answer = open_stub["ask"](many)
    assert answer[3] & 0xF != 0 and open_stub["got"] == []


def test_in_the_mode_open_a_query_of_two_plain_questions_is_still_forwarded(open_stub):
    two = struct.pack("!HHHHHH", 9, 0x0100, 2, 0, 0, 0) + b"".join(
        name + struct.pack("!HH", 1, 1) for name in (b"\x01a\x03lab\x00", b"\x01b\x03lab\x00"))
    answer = open_stub["ask"](two)
    assert answer[3] & 0xF == 0 and len(open_stub["got"]) == 1
