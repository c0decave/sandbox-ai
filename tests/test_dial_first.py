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
    results = rt.ProbeResults(None, apply=calls.append, wait=0.5)  # (both answers within the window, under load too)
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
    # (off is set first, then the chain switched and the safeguard said, on the worker's thread: wait for all of it -
    # under load the check came between them, core shard 2026-12-20)
    while (failing.off is None or not said) and time.monotonic() < deadline:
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


# nmap -sT's window (CI 15 of 0.2.84, ARTEX flow: "42759: filtered (expected 37089: open, 42759: closed)"). A connect
# scan measures its timeout on the port that answers first - one known open completes its handshake with the proxy on
# this machine at once - so the timeout falls to nmap's floor, min_rtt_timeout: 100 ms (-T3/-T4; 50 ms with -T5). A
# connect probe past it is closed by nmap ("timedout probes close socket -- late resp. impossible", scan_engine.cc
# probeExpireTime) and sent once more (allowedTryno: max_successful_tryno + 1); the kernel's own SYN retransmit after
# 1 s never comes. So the closed port's answer must be in the firewall before that second SYN: within 100 ms of the
# first. It took a look every 200 ms (PROBE_LOOK) and 50 ms of batching (PROBE_FLUSH_SECONDS): 200 to 250 ms.
NMAP_MIN_RTT_TIMEOUT = 0.1


def scans(tmp_path, found, results, applied, lock, first_arrives):
    """[seconds] from a socket waiting in SYN_SENT for a closed port to its answer in the firewall: three scans of
    198.51.100.7 in a row, the proxy's look running (its thread), the next begun as the last was answered; with
    FIRST_ARRIVES the first one's open port reaches the proxy as its closed port's SYN waits (arrived)."""
    proc, staging = tmp_path / "proc", tmp_path / "staging"
    (proc / "net").mkdir(parents=True)
    (proc / "net" / "tcp").write_text("  sl  local_address rem_address   st\n")
    found.proc = proc
    stop = threading.Event()
    threading.Thread(target=found.run, args=(stop,), daemon=True).start()
    time.sleep(0.05)  # (the look waits idle)
    took = []
    try:
        for n in range(3):
            port = 42759 + n
            (staging / "net" / "tcp").unlink(missing_ok=True)
            fake_socket(staging, "tcp", ("10.231.0.100", 50000 + n), ("198.51.100.7", port), 9000 + n, state=2,
                        uid=1000)
            began = time.monotonic()
            (staging / "net" / "tcp").replace(proc / "net" / "tcp")  # (at once: never half a table)
            if n == 0 and first_arrives:
                found.arrived("198.51.100.7", 37089)
            element = f"probe_closed4 {{ 198.51.100.7 . 6 . {port} timeout 30s }}"
            deadline = began + 3
            while time.monotonic() < deadline:
                with lock:
                    at = next((when for when, text in applied if element in text), None)
                if at is not None:
                    took.append(at - began)
                    break
                time.sleep(0.002)
            else:
                pytest.fail(f"no answer for port {port} within 3 s")
    finally:
        stop.set()
    return took


def refusing_probe():
    """(SynProbe whose every dial the destination refuses at once - as one on this computer does through pasta -, its
    answers into a ProbeResults, [(when, nft text)] applied, the lock of that list)."""
    applied, lock = [], threading.Lock()

    def apply(text):
        with lock:
            applied.append((time.monotonic(), text))
    results = rt.ProbeResults(None, apply=apply)

    class Refused(rt.SynProbe):
        def dial(self, key):
            self.finish(key, errno.ECONNREFUSED, socket.socket(), self.clock())
    return Refused(Server(), lambda kind, details: results.put(details)), results, applied, lock


def test_a_closed_ports_answer_is_in_the_firewall_before_nmaps_second_syn(tmp_path):
    """The proxy's look, its dial and the supervisor's batch, by the clock: the closed port of a scan whose open port
    reached the proxy (arrived: the look wakes at once), and of the scans that follow it (a look every PROBE_LOOK while
    a dial is that recent), is in the firewall's set of closed ports well within nmap -sT's 100 ms."""
    assert rt.PROBE_LOOK + rt.PROBE_FLUSH_SECONDS <= NMAP_MIN_RTT_TIMEOUT / 2  # (the rest: the dial, nft's own call)
    found, results, applied, lock = refusing_probe()
    took = scans(tmp_path, found, results, applied, lock, first_arrives=True)
    assert max(took) < NMAP_MIN_RTT_TIMEOUT, [f"{t * 1000:.0f} ms" for t in took]


def test_the_look_is_fast_only_while_a_scan_may_be_on():
    """Each look walks the kernel's whole table of connections (about 1 ms on a large host): every PROBE_IDLE_LOOK
    while nothing was dialed for PROBE_BUSY - longer than a closed or unreachable answer is kept, so a scan whose port
    answered at once from the firewall finds the look fast -, every PROBE_LOOK after a dial or a connection the
    firewall let through at once (an open answer: arrived), which wakes it too. Not for the loopback, nor for a
    destination dial first never holds (HTTPS of an allowed name)."""
    assert rt.PROBE_BUSY > max(rt.PROBE_SECONDS["closed"], rt.PROBE_SECONDS["unreachable"])
    found, _ = probe()
    now = [1000.0]
    found.clock = lambda: now[0]
    assert found.pace() == rt.PROBE_IDLE_LOOK > rt.PROBE_LOOK
    for address, port in (("127.0.0.1", 8080), ("192.0.2.10", 443), ("203.0.113.9", 80), ("x", 1)):
        found.arrived(address, port)
        assert found.pace() == rt.PROBE_IDLE_LOOK and not found.woken.is_set(), (address, port)
    found.arrived("198.51.100.7", 37089)
    assert found.pace() == rt.PROBE_LOOK and found.woken.is_set()
    started = time.monotonic()
    found.settle()  # (woken: no wait)
    assert time.monotonic() - started < rt.PROBE_IDLE_LOOK and not found.woken.is_set()
    now[0] += rt.PROBE_BUSY + 1
    assert found.pace() == rt.PROBE_IDLE_LOOK


def test_the_proxy_tells_the_look_of_each_connection(tmp_path, pki):  # noqa: F811
    """ProxyServer.handle: every connection's destination to SynProbe.arrived, before anything else is decided."""
    echo = listener()
    proxy = tp.Proxy(tmp_path, pki, echo.getsockname()[1])
    told = []
    try:
        proxy.server.probe = type("Look", (), {"arrived": lambda self, *pair: told.append(pair),
                                               "take": lambda self, *pair: None})()
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.sendall(b"x")
            deadline = time.monotonic() + 5
            while not told and time.monotonic() < deadline:
                time.sleep(0.01)
        assert told == [("127.0.0.1", echo.getsockname()[1])]
    finally:
        proxy.close()
        echo.close()
