"""The TLS name check of an MCP server of its session (docs/guide/mcp.md): a connection to a pinned address must name -
in its ClientHello's SNI, or a plain request's Host header - a name its session allows; another name, or none, is refused
and asked about like a new host. Pins are addresses: without it a hostile server reaches any site of a pinned CDN address.

Held here with real sockets on loopback (the relay), a gate with a session's approvals folder and fake processes; the
kernel side (the nat table's redirect, SO_ORIGINAL_DST, the SO_MARK of the relay's own connections, `podman unshare
nsenter` in a real namespace) needs a live check."""
import contextlib
import importlib.util
import json
from pathlib import Path
import socket
import ssl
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


rt = load("sandbox_vpn_runtime_tls_test", "vpn_runtime.py")
eg = load("sandbox_mcp_egress_tls_test", "mcp_egress.py")
sm = eg.session_module()
PUBLIC = "93.184.216.34"
OTHER = "1.1.1.1"


def client_hello(name):
    """The bytes of a real TLS ClientHello naming NAME (none: no server_name extension)."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
    tls = context.wrap_bio(incoming, outgoing, server_hostname=name)
    with pytest.raises(ssl.SSLWantReadError):
        tls.do_handshake()
    return outgoing.read()


# --- the table -------------------------------------------------------------------------------------------------------

def test_the_filter_chain_is_the_same_without_the_check_and_judges_the_relays_packets_with_it():
    plain = rt.egress_rules("session", pins=[(PUBLIC, 443)])
    assert "  meta mark != 0x0 accept\n" in plain
    checked = rt.egress_rules("session", pins=[(PUBLIC, 443)], relay_mark=rt.EGRESS_RELAY_MARK)
    assert "meta mark != 0x0 accept" not in checked
    assert f"meta mark != 0x0 meta mark != {rt.EGRESS_RELAY_MARK:#x} accept" in checked, \
        "only the relay's own packets are no exception - and they meet the pins, the released chain and the kill switch"
    assert rt.egress_problem(checked, "session") is None


def test_the_nat_table_redirects_every_tcp_connection_to_the_relay_and_never_passes_ipv6_unchecked():
    rules = rt.egress_relay_rules(4001, 4002)
    assert "redirect to :4001" in rules and "redirect to :4002" in rules
    assert f"meta mark {rt.EGRESS_RELAY_MARK:#x} accept" in rules and 'oifname "lo" accept' in rules
    assert "priority -100" in rules, "after the egress filter (-150) has judged the original destination"
    assert "redirect to :4002" not in rt.egress_relay_rules(4001) and "meta l4proto tcp drop" in rt.egress_relay_rules(4001)
    assert rt.egress_relay_problem(rules, 4001) is None
    assert "not loaded" in rt.egress_relay_problem("", 4001)
    assert "not the one" in rt.egress_relay_problem(rules.replace(":4001", ":4009"), 4001)


# --- the names a connection says ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("head, host", [
    (b"GET / HTTP/1.1\r\nHost: Example.COM\r\nAccept: */*\r\n\r\n", "example.com"),
    (b"GET / HTTP/1.1\r\nhost:api.example.com:8080\r\n\r\n", "api.example.com"),
    (b"GET / HTTP/1.1\r\nHost: example.com.\r\n\r\n", "example.com"),
    (b"GET / HTTP/1.1\r\nHost: a.example\r\nHost: b.example\r\n\r\n", None),  # two: parsers differ on which
    (b"GET / HTTP/1.1\r\nX: y\r\n Host: b.example\r\nHost: a.example\r\n\r\n", None),  # a folded header
    (b"GET / HTTP/1.1\r\nHost : a.example\r\n\r\n", None),
    (b"GET / HTTP/1.1\r\nHost: [::1]:80\r\n\r\n", None),
    (b"GET / HTTP/1.1\r\n\r\n", None),
    (b"GET / HTTP/1.1\r\nHost: evil.example/../x\r\n\r\n", None),
])
def test_the_host_of_a_plain_request(head, host):
    assert rt.http_request_host(head) == host


# --- the relay, with real sockets ---------------------------------------------------------------------------------------

class Upstream:
    """A server that records what reaches it and answers 'pong'; the relay's destination."""

    def __init__(self, speaks_first=False):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.received, self.speaks_first = [], speaks_first
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.handle, args=(conn,), daemon=True).start()

    def handle(self, conn):
        with conn:
            if self.speaks_first:
                conn.sendall(b"banner")
            conn.settimeout(2)
            try:
                data = conn.recv(65536)
            except OSError:
                return
            self.received.append(data)
            conn.sendall(b"pong")

    @property
    def address(self):
        return self.sock.getsockname()


class RelayRig:
    def __init__(self, allowed=(), addresses=(), hello_wait=0.5):
        self.upstream = Upstream()
        self.decisions = []
        self.allowed, self.addresses = set(allowed), set(addresses)
        parser = rt.proxy_parser()
        destination = self.upstream.address
        self.relay = rt.TlsRelay(self.decide, parser=types.SimpleNamespace(
            client_hello_sni=parser.client_hello_sni, original_destination=lambda conn: destination),
                                 connect=lambda address, port, family: socket.create_connection((address, port), 5),
                                 bind=("127.0.0.1",), hello_wait=hello_wait)
        self.ports = self.relay.open()
        self.relay.serve()

    def decide(self, address, port, kind, name):
        self.decisions.append((kind, name))
        if kind == "address":
            return address in self.addresses
        return name in self.allowed

    def connect(self):
        conn = socket.create_connection(("127.0.0.1", self.ports[4]), 5)
        conn.settimeout(5)
        return conn

    def close(self):
        self.relay.close()
        self.upstream.sock.close()


@pytest.fixture
def rig():
    made = []

    def make(**options):
        made.append(RelayRig(**options))
        return made[-1]
    yield make
    for each in made:
        each.close()


def reset_or_closed(conn):
    try:
        return conn.recv(10) == b""
    except (ConnectionResetError, BrokenPipeError):
        return True


def test_a_connection_that_names_an_allowed_name_reaches_the_destination_with_every_byte(rig):
    r = rig(allowed={"allowed.example.com"})
    hello = client_hello("allowed.example.com")
    with r.connect() as conn:
        conn.sendall(hello)
        assert conn.recv(10) == b"pong"
    assert r.upstream.received == [hello], "the ClientHello is passed on unchanged: nothing is decrypted or rewritten"
    assert ("tls", "allowed.example.com") in r.decisions


def test_another_name_on_the_same_pinned_address_is_closed_and_never_reaches_it(rig):
    """The hostile server of the 0.2.80 gap: the address is pinned for allowed.example.com, it says evil.example.net."""
    r = rig(allowed={"allowed.example.com"})
    with r.connect() as conn:
        conn.sendall(client_hello("evil.example.net"))
        assert reset_or_closed(conn)
    time.sleep(0.2)
    assert r.upstream.received == [] and ("tls", "evil.example.net") in r.decisions


def test_a_client_hello_without_a_name_is_closed(rig):
    r = rig(allowed={"allowed.example.com"})
    with r.connect() as conn:
        conn.sendall(client_hello(None))
        assert reset_or_closed(conn)
    assert ("tls", None) in r.decisions and r.upstream.received == []


def test_a_plain_request_is_judged_by_its_host_header(rig):
    r = rig(allowed={"allowed.example.com"})
    with r.connect() as conn:
        conn.sendall(b"GET / HTTP/1.1\r\nHost: allowed.example.com\r\n\r\n")
        assert conn.recv(10) == b"pong"
    with r.connect() as conn:
        conn.sendall(b"GET / HTTP/1.1\r\nHost: evil.example.net\r\n\r\n")
        assert reset_or_closed(conn)
    assert ("http", "allowed.example.com") in r.decisions and ("http", "evil.example.net") in r.decisions
    assert len(r.upstream.received) == 1


def test_a_request_that_comes_in_pieces_is_judged_whole(rig):
    r = rig(allowed={"allowed.example.com"})
    with r.connect() as conn:
        conn.sendall(b"GET / HTT")
        time.sleep(0.1)
        conn.sendall(b"P/1.1\r\nHost: allowed.example.com\r\n\r\n")
        assert conn.recv(10) == b"pong"


def test_something_that_is_neither_tls_nor_http_has_no_name_and_is_closed(rig):
    r = rig(allowed={"allowed.example.com"})
    with r.connect() as conn:
        conn.sendall(b"SSH-2.0-evil\r\n")
        assert reset_or_closed(conn)
    assert ("other", None) in r.decisions and r.upstream.received == []


def test_a_client_hello_that_comes_late_is_judged_when_it_comes_never_waved_through(rig):
    """Review 0.2.80 F, for the relay: a client that names its server after a pause meets the same rule."""
    r = rig(allowed={"allowed.example.com"}, hello_wait=3)
    with r.connect() as conn:
        time.sleep(0.8)  # (more than a proxy's first look)
        conn.sendall(client_hello("evil.example.net"))
        assert reset_or_closed(conn)
    assert ("tls", "evil.example.net") in r.decisions and r.upstream.received == []
    with r.connect() as conn:
        time.sleep(0.8)
        conn.sendall(client_hello("allowed.example.com"))
        assert conn.recv(10) == b"pong"


def test_a_connection_that_says_nothing_is_asked_as_no_name_then_closed(rig):
    r = rig(allowed={"allowed.example.com"}, hello_wait=0.3)
    with r.connect() as conn:
        assert reset_or_closed(conn)
    assert ("other", None) in r.decisions and r.upstream.received == []


def test_an_address_you_released_passes_unread_so_a_server_that_speaks_first_works(rig):
    r = rig(addresses={"127.0.0.1"})
    r.upstream.speaks_first = True
    with r.connect() as conn:
        assert conn.recv(6) == b"banner"
        conn.sendall(b"hello")
        assert conn.recv(10) == b"pong"
    assert r.decisions == [("address", None)]


def test_a_verdict_that_fails_closes_the_connection(rig):
    r = rig(allowed={"allowed.example.com"})

    def broken(address, port, kind, name):
        raise RuntimeError("no launcher")
    r.relay.decide = broken
    try:
        conn = r.connect()
    except ConnectionResetError:  # (under load the reset can come as early as the connect: closed all the same)
        conn = None
    if conn is not None:
        with conn:
            with contextlib.suppress(OSError):
                conn.sendall(client_hello("allowed.example.com"))
            assert reset_or_closed(conn)
    assert r.upstream.received == []


def test_a_destination_that_cannot_be_reached_closes_the_connection(rig):
    r = rig(allowed={"allowed.example.com"})

    def down(address, port, family):
        raise OSError("unreachable")
    r.relay.connect = down
    with r.connect() as conn:
        conn.sendall(client_hello("allowed.example.com"))
        assert reset_or_closed(conn)


def test_the_relay_holds_a_bounded_number_of_connections(rig):
    r = rig(allowed={"allowed.example.com"}, hello_wait=5)
    r.relay.slots = threading.BoundedSemaphore(1)
    first = r.connect()
    try:
        time.sleep(0.2)
        try:
            second = r.connect()
        except ConnectionResetError:  # (closed so soon that the connect's own check of the socket saw the reset)
            return
        with second:
            assert reset_or_closed(second), "the second is closed unread while the first holds the only place"
    finally:
        first.close()


# --- the watch process --------------------------------------------------------------------------------------------------

def run_watch(relay, lines=(), **options):
    out = []
    sink = types.SimpleNamespace(write=lambda text: out.append(json.loads(text)), flush=lambda: None)
    commands = []

    def run(command, data=None):
        commands.append((command, data))
        if command[:2] == ["nft", "list"]:
            return types.SimpleNamespace(returncode=0, stdout=rt.egress_relay_rules(relay.ports[4], relay.ports.get(6)),
                                         stderr="")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")
    feed = iter([list(lines), None])
    rt.egress_watch_command(None, sink, run=run, every=0.01, receive=lambda seconds: next(feed), tls=True,
                            relay=relay, **options)
    return out, commands


def test_the_watch_says_tls_once_its_relay_listens_and_its_nat_rules_are_loaded_and_listed_back():
    relay = rt.TlsRelay(lambda *a: False, parser=types.SimpleNamespace(), bind=("127.0.0.1",))
    out, commands = run_watch(relay)
    assert out[0] == {"watching": True, "tls": True}
    loaded = [data for command, data in commands if command == ["nft", "-f", "-"]]
    assert any(f"redirect to :{relay.ports[4]}" in data for data in loaded)
    assert relay.stop.is_set(), "the relay ends with the watch"


def test_a_closed_relay_takes_no_connection_any_more():
    """As the DNS stub's (test_mcp_session_egress): closed while its threads wait in accept(), it listened on."""
    from test_mcp_session_egress import closed_ports_refuse
    relay = rt.TlsRelay(lambda *a: False, parser=types.SimpleNamespace())
    relay.open()
    relay.serve()
    closed_ports_refuse(relay.sockets, relay.close)


def test_the_watch_says_no_tls_when_the_relay_or_its_rules_did_not_come_up():
    class Broken(rt.TlsRelay):
        def open(self):
            raise OSError("no port")
    out, _ = run_watch(Broken(lambda *a: False, parser=types.SimpleNamespace()))
    assert out[0] == {"watching": True, "tls": False}, "the launcher starts no server then (fail closed)"
    relay = rt.TlsRelay(lambda *a: False, parser=types.SimpleNamespace(), bind=("127.0.0.1",))
    sink = []
    rt.egress_watch_command(None, types.SimpleNamespace(write=lambda t: sink.append(json.loads(t)), flush=lambda: None),
                            run=lambda command, data=None: types.SimpleNamespace(returncode=1, stdout="", stderr="nft"),
                            every=0.01, receive=lambda seconds: None, tls=True, relay=relay)
    assert sink[0] == {"watching": True, "tls": False}


def test_a_watch_without_the_check_has_no_tls_field():
    out = []
    rt.egress_watch_command(None, types.SimpleNamespace(write=lambda t: out.append(json.loads(t)), flush=lambda: None),
                            run=lambda command, data=None: types.SimpleNamespace(returncode=1, stdout="", stderr=""),
                            every=0.01, receive=lambda seconds: None)
    assert out[0] == {"watching": True}


def test_a_question_of_the_relay_goes_out_as_a_check_and_its_answer_comes_back_in():
    lines = []
    got = []

    class Relay(rt.TlsRelay):
        def serve(self):
            def ask():
                got.append(self.decide("93.184.216.34", 443, "tls", "evil.example.net"))
            threading.Thread(target=ask, daemon=True).start()
    relay = Relay(None, parser=types.SimpleNamespace(), bind=("127.0.0.1",))
    relay.decide = lambda address, port, kind, name: None  # (replaced by the watch's own)
    out = []
    sink = types.SimpleNamespace(write=lambda text: out.append(json.loads(text)), flush=lambda: None)

    def run(command, data=None):
        listing = rt.egress_relay_rules(relay.ports[4], relay.ports.get(6)) if command[:2] == ["nft", "list"] else ""
        return types.SimpleNamespace(returncode=0, stdout=listing, stderr="")
    answers = iter([[], [], [json.dumps({"answer": 1, "allow": True})], None])

    def receive(seconds):
        deadline = time.time() + 2
        while not any("check" in line for line in out) and time.time() < deadline:
            time.sleep(0.01)
        return next(answers)
    # (the watch gives the relay its own decide: a relay made in the watch; here the test's relay is wired by hand)
    monkey = relay
    original = rt.TlsRelay
    rt.TlsRelay = lambda decide, **options: setattr(monkey, "decide", decide) or monkey
    try:
        rt.egress_watch_command(None, sink, run=run, every=0.01, receive=receive, tls=True)
    finally:
        rt.TlsRelay = original
    check = next(line for line in out if "check" in line)
    assert check == {"check": 1, "address": "93.184.216.34", "port": 443, "kind": "tls", "name": "evil.example.net"}
    deadline = time.time() + 2
    while not got and time.time() < deadline:
        time.sleep(0.01)
    assert got == [True]


# --- review 0.2.81 a ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("head", [
    # a request ended by bare line feeds before the one the relay read: a server that takes them reads Host: evil
    b"GET / HTTP/1.1\nHost: evil.example\n\nGET / HTTP/1.1\r\nHost: ok.example\r\n\r\n",
    b"GET / HTTP/1.1\r\nX: y\nHost: evil.example\r\nHost: ok.example\r\n\r\n",
    b"GET / HTTP/1.1\r\nHost: ok.example\r\nX: y\rHost: evil.example\r\n\r\n",
    b"GET / HTTP/1.1\r\nHost: ok.example\r\nX: y\x00\r\n\r\n",
    # the target names the host itself: a server takes it before the Host header (RFC 9112 3.2.2)
    b"GET http://evil.example/ HTTP/1.1\r\nHost: ok.example\r\n\r\n",
    b"GET //evil.example/ HTTP/1.1\r\nHost: ok.example\r\n\r\n",
    b"CONNECT evil.example:443 HTTP/1.1\r\nHost: ok.example\r\n\r\n",
    b"GET  / HTTP/1.1\r\nHost: ok.example\r\n\r\n",
    b"GET /\r\nHost: ok.example\r\n\r\n",
])
def test_a_request_two_parsers_could_read_differently_names_no_host(head):
    assert rt.http_request_host(head) is None


@pytest.mark.parametrize("head", [b"OPTIONS * HTTP/1.1\r\nHost: ok.example\r\n\r\n",
                                  b"POST /a?b=http://x.example/ HTTP/1.0\r\nHost: ok.example\r\n\r\n"])
def test_a_plain_request_of_the_usual_form_keeps_its_host(head):
    assert rt.http_request_host(head) == "ok.example"


def test_a_connection_made_to_the_relay_itself_is_closed_unasked(rig):
    """The server can connect to the relay's port in its own namespace (loopback is never redirected): the original
    destination is then the relay itself, which would ask about 127.0.0.1 and, allowed, connect to itself in a loop."""
    r = rig(allowed={"ok.example"})
    parser = r.relay.parser
    r.relay.parser = types.SimpleNamespace(client_hello_sni=parser.client_hello_sni,
                                           original_destination=lambda conn: conn.getsockname()[:2])
    try:
        conn = r.connect()
    except ConnectionResetError:
        # The relay refuses it with a reset at once (TlsRelay.refuse: SO_LINGER 0), before it reads a byte: a reset
        # that came before the client's connect() returned is raised by connect() itself (CI of 0.2.84, 3.13).
        conn = None
    if conn is not None:
        with contextlib.suppress(OSError):  # (reset already)
            conn.sendall(client_hello("ok.example"))
        assert reset_or_closed(conn)
        conn.close()
    assert r.decisions == [] and r.upstream.received == []
