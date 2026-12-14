"""`sandbox-ai net revoke` takes back what `net allow` gave - and ends what was open through it. Review 2026-12-10 ("ob
bei all deny auch wirklich all deny ist"): the firewall's rules changed at once, but a connection the connection proxy
had open to the revoked destination kept running for as long as its peer kept it open (a stream, a websocket, a kept
alive HTTPS connection), and a UDP or ICMP flow rode on its conntrack state (tests/test_agent_sandbox.py:
EgressDefaultDenyTests). The kill switch and a stricter security mode ended open connections already; a revoke is a
narrowing too.

What a revoke leaves alone: a connection that was allowed "once" (its own answer, one connection: it is not in the
allow-list, and a revoke of something else is no reason to end it) and a connection to a destination that is still
allowed."""
import importlib.util
import json
import os
from pathlib import Path
import socket
import ssl
import sys
import threading
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_proxy import Handler, Proxy, pki, serve  # noqa: E402,F401
from test_proxy_pool import read_answer  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_net_revoke_flows", ROOT / "sandbox/net.py")
net = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(net)
rt = net.launcher().RUNTIME

START = {"https": ["192.0.2.10/32"], "loopback": []}


@pytest.fixture
def network(tmp_path):
    applied = []
    found = rt.RuntimeNetwork(START, tmp_path / "allow.json", applied.append)
    found.applied = applied
    return found


def allow_now(tmp_path):
    return json.loads((tmp_path / "allow.json").read_text())


def server_with(tmp_path, allow, **entries):
    """A proxy (no listener) holding open connections ENTRIES ({number: (address, port, extra)}); the ends the
    other side of each connection reads on: {number: socket}."""
    server = rt.ProxyServer({"allow": allow}, os.open(os.devnull, os.O_WRONLY), run_dir=tmp_path)
    peers = {}
    for number, (address, port, extra) in entries.items():
        near, far = socket.socketpair()
        far.settimeout(0.5)
        server.live[int(number[1:])] = {"sockets": [near], "address": address, "port": port, "name": False, **extra}
        peers[int(number[1:])] = far
    return server, peers


def ended(peer):
    try:
        return peer.recv(1) == b""
    except (socket.timeout, BlockingIOError):
        return False
    except OSError:
        return True  # (a reset)


def test_a_revoke_is_written_to_the_proxys_allow_list_as_a_change_to_act_on(network, tmp_path):
    network.change({"op": "allow", "https": ["203.0.113.77/32"]})
    assert "revoke_serial" not in allow_now(tmp_path)  # an allow narrows nothing
    network.change({"op": "revoke", "https": ["203.0.113.77/32"]})
    first = allow_now(tmp_path)["revoke_serial"]
    network.change({"op": "revoke", "https": ["198.51.100.1/32"]})  # (a revoke of what was not allowed: still a look)
    assert allow_now(tmp_path)["revoke_serial"] == first + 1
    assert allow_now(tmp_path)["https"] == ["192.0.2.10/32"]


def test_a_revoke_the_firewall_refused_changes_nothing(network, tmp_path):
    network.change({"op": "allow", "https": ["203.0.113.77/32"]})
    before = allow_now(tmp_path)

    def refused(script):
        raise OSError("nft said no")
    network.apply_rules = refused
    with pytest.raises(OSError):
        network.change({"op": "revoke", "https": ["203.0.113.77/32"]})
    assert allow_now(tmp_path) == before and network.revoke_serial == 0


def test_the_proxy_ends_the_connections_a_revoke_took_back_and_only_those(tmp_path):
    allow = {"https": ["192.0.2.10/32"], "loopback": []}
    server, peers = server_with(tmp_path, allow, c1=("192.0.2.10", 443, {}), c2=("203.0.113.77", 443, {}),
                                c3=("203.0.113.78", 443, {"once": True}))
    assert server.close_revoked(1) == 1
    assert ended(peers[2])
    assert not ended(peers[1]) and not ended(peers[3])  # still allowed; allowed once, for itself alone


def test_a_name_still_released_keeps_its_connection(tmp_path):
    allow = {"https": [], "by_name": [["203.0.113.77", 443, ["example.org"]]]}
    server, peers = server_with(tmp_path, allow, c1=("203.0.113.77", 443, {"by_name": {"name": "example.org"}}),
                                c2=("203.0.113.77", 443, {"by_name": {"name": "example.net"}}))
    assert server.close_revoked(1) == 1
    assert not ended(peers[1]) and ended(peers[2])


def test_the_watch_looks_when_the_revoke_serial_changes_not_before(tmp_path):
    server = rt.ProxyServer({"allow": {"https": [], "revoke_serial": 4}}, os.open(os.devnull, os.O_WRONLY),
                            run_dir=tmp_path)
    looks, stop = [], threading.Event()
    server.close_revoked = lambda serial: looks.append(serial) or 0

    def next_tick():
        threading.Timer(0.15, lambda: server.config.update({"allow": {"https": [], "revoke_serial": 5}})).start()
        threading.Timer(0.5, stop.set).start()
    next_tick()
    server.watch_cut(stop, every=0.02)
    assert looks == [5]  # not at the start (4 was there already), once for the change


def test_the_proxy_looks_again_when_ending_failed(tmp_path):
    server = rt.ProxyServer({"allow": {"https": [], "revoke_serial": 1}}, os.open(os.devnull, os.O_WRONLY),
                            run_dir=tmp_path)
    looks, stop = [], threading.Event()

    def close_revoked(serial):
        looks.append(serial)
        if len(looks) == 1:
            raise OSError("for the test")
        stop.set()
        return 0
    server.close_revoked = close_revoked
    threading.Timer(0.1, lambda: server.config.update({"allow": {"https": [], "revoke_serial": 2}})).start()
    server.watch_cut(stop, every=0.02)
    assert looks == [2, 2]


def keep_alive(port, ca, tls_name="example.test"):
    """An open HTTPS connection of the agent through the proxy, one request answered; (tls, answer)."""
    context = ssl.create_default_context(cafile=str(ca))
    raw = socket.create_connection(("127.0.0.1", port))
    tls = context.wrap_socket(raw, server_hostname=tls_name)
    tls.settimeout(3)
    tls.sendall(b"GET /a HTTP/1.1\r\nHost: example.test\r\n\r\n")
    return tls, read_answer(tls)


def open_after(tls, seconds=2.0):
    """Whether TLS still carries a request throughout SECONDS (the proxy ends a connection within its next look)."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            tls.sendall(b"GET /b HTTP/1.1\r\nHost: example.test\r\n\r\n")
            read_answer(tls)
        except (OSError, AssertionError):
            return False
        time.sleep(0.1)
    return True


def test_an_open_connection_ends_within_a_look_of_the_proxy_once_its_destination_is_revoked(tmp_path, pki):
    upstream = serve(Handler, pki["server"])
    port = upstream.server_address[1]
    proxy = Proxy(tmp_path, pki, port, {"allow": {"loopback": [port]}})
    try:
        tls, answer = keep_alive(proxy.port, pki["ca"])
        assert answer.startswith(b"HTTP/1.1 200")
        assert open_after(tls, 0.6)  # allowed: it stays
        proxy.server.config["allow"] = {"loopback": [], "revoke_serial": 1}  # `net revoke` (the supervisor's list)
        assert not open_after(tls)
        assert any(r.get("event") == "revoked" for r in proxy.records(until=lambda r: r.get("event") == "revoked"))
    finally:
        proxy.close()


def test_a_connection_allowed_once_survives_the_revoke_of_something_else(tmp_path, pki):
    upstream = serve(Handler, pki["server"])
    port = upstream.server_address[1]
    proxy = Proxy(tmp_path, pki, port, {"allow": {"loopback": [], "once": [["127.0.0.1", port]]}})
    proxy.server.asker = lambda kind, details: {"decision": "allow", "scope": "once", "reason": "answered"}
    try:
        tls, answer = keep_alive(proxy.port, pki["ca"])
        assert answer.startswith(b"HTTP/1.1 200")
        assert any(entry.get("once") for entry in proxy.server.live.values())
        proxy.server.config["allow"] = {"loopback": [], "revoke_serial": 1}  # the once window is over; a revoke
        assert open_after(tls, 1.0)
    finally:
        proxy.close()
