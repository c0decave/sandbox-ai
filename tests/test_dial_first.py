"""Dial first (review of ARTEX r2, finding 1): with --allow ADDRESS every port completed a handshake with the connection
proxy, so a connect scan (nmap -sT) saw all of them open - a closed port reset only after connect() had succeeded, a
filtered one held a proxy connection for 30 s. Now the firewall holds the SYN of such a connection (runtime.PROBE_CHAIN;
by packets: tests/test_agent_sandbox.py EgressDefaultDenyTests, in the kernel: tests/test_syn_gate_live.py) until the
proxy dialed the destination itself (SynProbe, here with real sockets on this machine's loopback and a fake /proc) and
the supervisor put the answer into the firewall (ProbeResults, serve_asks). The client then gets the destination's own
answer; the open dial is the connection the proxy uses, so the destination sees one connection."""
import contextlib
import errno
import json
import socket
import threading
import time

import pytest

import test_proxy as tp
from test_attribution import fake_socket
from test_proxy import pki  # noqa: F401  (fixture)

rt = tp.rt
ALLOW = {"nets": ["198.51.100.0/24"], "https": ["192.0.2.10/32"], "tcp": [["192.0.2.80", 8443]], "loopback": [8080],
         "once": [["203.0.113.5", 25]], "by_name": [["203.0.113.6", 443, ["example.org"]]]}


class Server:
    """What SynProbe needs of the proxy: its allow-list and its log."""

    def __init__(self, allow=None):
        self.allowed, self.records = allow or ALLOW, []

    def allow(self):
        return self.allowed

    def log(self, record):
        self.records.append(record)


def probe(server=None, proc=None, reports=None):
    reports = [] if reports is None else reports
    found = rt.SynProbe(server or Server(), lambda kind, details: reports.append((kind, details)),
                        **({"proc": proc} if proc is not None else {}))
    return found, reports


def until_settled(found, keys, wait=10.0):
    deadline = time.monotonic() + wait
    while any(key in found.flight for key in keys) and time.monotonic() < deadline:
        found.settle(0.05)


def listener(backlog=16):
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(backlog)
    return sock


def closed_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()  # (bound, never listening: a reset)
    return port


def test_only_what_the_firewall_holds_for_a_dial_is_dialed(tmp_path):
    """The sockets in SYN_SENT of the sandbox, not the proxy's own, outside loopback - and of those only what an
    address range, an address and port, an answer "once" or a proven name let through: HTTPS of an allowed name goes to
    the proxy at once, and what nobody allowed is the SYN gate's question, never dialed."""
    proc = tmp_path / "proc"
    for n, (remote, uid, state) in enumerate([
            (("198.51.100.7", 22), 0, 2), (("198.51.100.7", 23), 1000, 2),  # the agent's, ARTEX's: dialed
            (("192.0.2.80", 8443), 0, 2), (("203.0.113.5", 25), 0, 2), (("203.0.113.6", 443), 0, 2),
            (("198.51.100.7", 24), rt.PROXY_UID, 2),  # the proxy's own way out: never
            (("192.0.2.10", 443), 0, 2),  # HTTPS of an allowed name: the redirect takes it at once
            (("203.0.113.9", 443), 0, 2),  # nobody allowed it: the SYN gate asks, nothing is dialed
            (("198.51.100.7", 80), 0, 1),  # established: nothing waits
            (("127.0.0.1", 8080), 0, 2), (("2001:db8::7", 22), 0, 2)]):
        fake_socket(proc, "tcp", ("10.0.2.100", 40000 + n) if ":" not in remote[0] else ("fd00::2", 40000 + n), remote,
                    7000 + n, state=state, uid=uid)
    found, _ = probe(proc=proc)
    waiting = found.waiting()
    assert ("198.51.100.7", 24) not in waiting and ("198.51.100.7", 80) not in waiting
    assert ("127.0.0.1", 8080) not in waiting and ("2001:db8::7", 22) in waiting
    assert {key for key in waiting if found.wanted(*key, ALLOW)} == {
        ("198.51.100.7", 22), ("198.51.100.7", 23), ("192.0.2.80", 8443), ("203.0.113.5", 25), ("203.0.113.6", 443)}
    assert found.wanted("203.0.113.9", 443, {"all": True, "https": ["192.0.2.10/32"]})  # every destination allowed
    assert not found.wanted("192.0.2.10", 443, {"all": True, "https": ["192.0.2.10/32"]})
    assert not found.wanted("not an address", 1, ALLOW)
    # Neither table readable: dial first cannot work - said once, and the look stops.
    blind, reports = probe(proc=tmp_path / "absent")
    assert blind.look() is False and blind.look() is False
    assert reports == [("probe-off", {"why": "the proxy cannot read /proc/net/tcp"})]


def test_each_dial_finds_the_destinations_own_answer_and_is_recorded_once():
    """Open: kept for the connection that follows (one connection at the destination); closed: a reset; no answer
    within PROBE_TIMEOUT (a listener whose queue is full drops the SYN, as a firewall does): filtered - not reported,
    the client's SYN stays dropped."""
    open_, full = listener(), listener(backlog=0)
    stuck = []
    for _ in range(3):  # (its queue full: the next SYN is dropped - never waited for here)
        sock = socket.socket()
        sock.setblocking(False)
        sock.connect_ex(full.getsockname())
        stuck.append(sock)
    time.sleep(0.2)
    closed = closed_port()
    found, reports = probe()
    keys = [("127.0.0.1", open_.getsockname()[1]), ("127.0.0.1", closed), ("127.0.0.1", full.getsockname()[1])]
    try:
        found_timeout = rt.PROBE_TIMEOUT
        rt.PROBE_TIMEOUT = 1.0
        for key in keys:
            found.dial(key)
        until_settled(found, keys)
    finally:
        rt.PROBE_TIMEOUT = found_timeout
    assert sorted(reports, key=lambda r: r[1]["port"]) == sorted(
        [("probed", {"address": "127.0.0.1", "port": keys[0][1], "state": "open"}),
         ("probed", {"address": "127.0.0.1", "port": closed, "state": "closed"})], key=lambda r: r[1]["port"])
    assert {key: entry[0] for key, entry in found.known.items()} == {keys[0]: "open", keys[1]: "closed",
                                                                     keys[2]: "filtered"}
    records = {record["destination"]: record for record in found.server.records}
    assert len(found.server.records) == 3
    assert records[f"127.0.0.1:{keys[0][1]}"]["event"] == "probe"
    assert records[f"127.0.0.1:{closed}"]["failure"] == "refused" and records[f"127.0.0.1:{closed}"]["stage"] == "probe"
    assert records[f"127.0.0.1:{keys[2][1]}"]["failure"] == "timed out"
    # The open dial is the proxy's connection: taken once, blocking again; the destination accepted exactly one.
    kept = found.take(*keys[0])
    assert kept is not None and kept.gettimeout() == 30 and found.take(*keys[0]) is None
    accepted, _ = open_.accept()
    open_.settimeout(0.3)
    with pytest.raises(socket.timeout):
        open_.accept()
    kept.sendall(b"ping")
    assert accepted.recv(4) == b"ping"
    for sock in (kept, accepted, open_, full, *stuck):
        sock.close()


def test_a_dial_the_destination_closed_meanwhile_is_not_used_and_an_unused_one_ends_cleanly(tmp_path):
    server_side = listener()
    (tmp_path / "net").mkdir()
    (tmp_path / "net" / "tcp").write_text("  sl  local_address rem_address   st\n")  # (nothing waits)
    found, reports = probe(proc=tmp_path)
    key = ("127.0.0.1", server_side.getsockname()[1])
    found.dial(key)
    until_settled(found, [key])
    accepted, _ = server_side.accept()
    accepted.close()  # (the destination ended it)
    time.sleep(0.1)
    assert found.take(*key) is None
    # Kept longer than PROBE_KEEP and nobody came for it: closed with a FIN (the destination reads its end).
    found.known.clear()
    found.dial(key)
    until_settled(found, [key])
    accepted, _ = server_side.accept()
    accepted.settimeout(5)
    later = found.clock() + rt.PROBE_KEEP + 1
    found.clock = lambda: later
    assert found.look() is True
    assert accepted.recv(10) == b"" and found.take(*key) is None
    accepted.close()
    server_side.close()


def test_the_proxys_own_refused_dial_corrects_an_open_answer():
    found, reports = probe()
    found.known[("192.0.2.80", 8443)] = ("open", found.clock() + 60)
    found.correct("192.0.2.80", 8443)
    found.correct("192.0.2.80", 8443)  # (said once)
    assert reports == [("probed", {"address": "192.0.2.80", "port": 8443, "state": "closed"})]


def test_the_connection_after_the_dial_uses_it_and_the_destination_sees_one_connection(tmp_path, pki):  # noqa: F811
    echo, accepted = listener(), []

    def serve():
        while True:
            try:
                connection, _ = echo.accept()
            except OSError:
                return
            accepted.append(connection)
            threading.Thread(target=greet, args=(connection,), daemon=True).start()

    def greet(connection):
        with contextlib.suppress(OSError):
            connection.sendall(b"220 ready\r\n")
            while connection.recv(100):
                pass
            connection.shutdown(socket.SHUT_WR)
    threading.Thread(target=serve, daemon=True).start()
    proxy = tp.Proxy(tmp_path, pki, echo.getsockname()[1])
    try:
        found, reports = probe(server=proxy.server)
        proxy.server.probe = found
        key = ("127.0.0.1", echo.getsockname()[1])
        found.dial(key)
        until_settled(found, [key])
        deadline = time.monotonic() + 5
        while not accepted and time.monotonic() < deadline:
            time.sleep(0.02)
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.settimeout(10)
            assert client.recv(100) == b"220 ready\r\n"
        records = proxy.records(wait=5, until=lambda r: r.get("event") == "tcp")
        assert [r for r in records if r.get("event") == "tcp"][0]["dialed_first"] is True, records
        time.sleep(0.2)
        assert len(accepted) == 1  # the dial and the connection are one
    finally:
        proxy.close()
        echo.close()
        for connection in accepted:
            connection.close()


def test_a_refused_dial_of_the_proxy_reports_the_port_closed(tmp_path, pki):  # noqa: F811
    closed = closed_port()
    proxy = tp.Proxy(tmp_path, pki, closed)
    try:
        found, reports = probe(server=proxy.server)
        proxy.server.probe = found
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.settimeout(10)
            with pytest.raises((ConnectionResetError, ConnectionAbortedError)):
                if client.recv(100) == b"":
                    raise ConnectionResetError
        deadline = time.monotonic() + 5
        while not reports and time.monotonic() < deadline:
            time.sleep(0.02)
        assert reports == [("probed", {"address": "127.0.0.1", "port": closed, "state": "closed"})]
    finally:
        proxy.close()


# --- the supervisor's side: the answers into the firewall ---------------------------------------------------------

def test_answers_go_into_the_firewall_together_and_a_refusal_switches_dial_first_off(monkeypatch):
    calls, said = [], []
    monkeypatch.setattr(rt, "safeguard_event", lambda kind, what, why, **fields: said.append((kind, what, why)))
    results = rt.ProbeResults(None, apply=calls.append, wait=0.01)
    assert results.put({"address": "198.51.100.7", "port": 22, "state": "open"})
    assert results.put({"address": "198.51.100.7", "port": 23, "state": "closed"})
    for bad in ({"address": "x", "port": 1, "state": "open"}, {"address": "198.51.100.7", "port": 0, "state": "open"},
                {"address": "198.51.100.7", "port": True, "state": "open"},
                {"address": "198.51.100.7", "port": 22, "state": "filtered"}, None):
        assert not results.put(bad)
    deadline = time.monotonic() + 5
    while not calls and time.monotonic() < deadline:
        time.sleep(0.01)
    assert len(calls) == 1 and "probe_open4 { 198.51.100.7 . 6 . 22 timeout 3600s }" in calls[0]
    assert "probe_closed4 { 198.51.100.7 . 6 . 23 timeout 30s }" in calls[0]

    def refuse(text):
        if text != rt.PROBE_OFF:
            raise OSError(errno.EPERM, "Operation not permitted")
        calls.append(text)
    failing = rt.ProbeResults(None, apply=refuse, wait=0.01)
    failing.put({"address": "198.51.100.7", "port": 22, "state": "open"})
    deadline = time.monotonic() + 5
    while failing.off is None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert "nft refused" in failing.off and calls[-1] == rt.PROBE_OFF
    assert said and said[0][:2] == ("guard", "dial first") and "connect scan" in said[0][2]
    assert not failing.put({"address": "198.51.100.7", "port": 22, "state": "open"})  # off: nothing more


def test_the_proxys_channel_brings_the_answers_without_a_thread_each():
    mine, theirs = socket.socketpair()
    taken, off = [], []

    class Probes:
        def put(self, details):
            taken.append(details)

        def switch_off(self, why):
            off.append(why)
    threading.Thread(target=rt.serve_asks, args=(mine, None), kwargs={"probes": Probes()}, daemon=True).start()
    theirs.sendall((json.dumps({"id": None, "kind": "probed", "address": "198.51.100.7", "port": 22,
                                "state": "open"}) + "\n" + json.dumps({"id": None, "kind": "probe-off",
                                                                      "why": "no /proc"}) + "\n").encode())
    deadline = time.monotonic() + 5
    while not off and time.monotonic() < deadline:
        time.sleep(0.01)
    assert taken == [{"address": "198.51.100.7", "port": 22, "state": "open"}]
    assert off == ["the connection proxy: no /proc"]
    theirs.close()
    mine.close()


def test_probe_script_puts_the_latest_answer_alone_into_its_set():
    text = rt.probe_script([("2001:db8::7", 22, "closed"), ("2001:db8::7", 22, "open")])
    assert text.count("add element") == 4 and text.count("delete element") == 3
    assert text.endswith("add element inet agent_sandbox probe_open6 { 2001:db8::7 . 6 . 22 timeout 3600s }\n")
    with pytest.raises(ValueError):
        rt.probe_script([("198.51.100.7", 22, "filtered")])
    with pytest.raises(ValueError):
        rt.probe_script([("198.51.100.7; flush ruleset", 22, "open")])
