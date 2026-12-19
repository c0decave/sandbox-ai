"""HTTP/3 through the connection proxy (0.2.84), in one process with the real gateway process: an aioquic client (the
agent's program) -> the proxy's QUIC listener -> sandbox/quic_gateway.py (started by the proxy as in the sandbox, with
its own filter) -> the proxy's exchange() -> a local HTTPS server (HTTP/1.1). Every request over HTTP/3 meets what it
meets over TCP: the rules (a 403 over HTTP/3), the push check, the credentials put in on the wire, the records
("protocol": "h3", "h3"); a connection that would be asked about is never asked - dropped as "quic-refused", the
program uses TCP. A server whose certificate does not verify gets the mirror CA's, as over TCP; a gateway killed leaves
TCP working.

Needs the gateway's parts (sandbox/quic.lock): SANDBOX_AI_QUIC_EXTRAS_ROOT names the folder quic_extras.fetch() filled
(its quic-LOCKHASH/ARCH); without it these tests are skipped."""
import contextlib
import ctypes
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_proxy as tp  # noqa: E402  (its upstream servers, CAs and HTTPS client)

rt = tp.rt
_spec = importlib.util.spec_from_file_location("quic_extras_for_h3", ROOT / "sandbox/quic_extras.py")
qx = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(qx)
EXTRAS = qx.present(root=os.environ["SANDBOX_AI_QUIC_EXTRAS_ROOT"]) if os.environ.get("SANDBOX_AI_QUIC_EXTRAS_ROOT") \
    else None
pytestmark = [pytest.mark.skipif(EXTRAS is None, reason="the HTTP/3 gateway's parts are not fetched "
                                 "(SANDBOX_AI_QUIC_EXTRAS_ROOT: a folder quic_extras.fetch filled)"),
              pytest.mark.skipif(sys.version_info[:2] != (3, 11), reason="the parts are for CPython 3.11"),
              pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")]
stop_what_tests_left = tp.stop_what_tests_left
_records_redacted = tp._records_redacted


@pytest.fixture
def pki(tmp_path):
    session, upstream = tmp_path / "session-run", tmp_path / "upstream-run"
    rt.create_ca(session, tmp_path / "session-ca", bundles=())
    rt.create_ca(upstream, tmp_path / "upstream-ca", bundles=())
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(str(rt.server_certificate(upstream, "example.test")), str(upstream / "leaf.key"))
    return {"run": session, "ca": tmp_path / "session-ca" / "ca.pem", "server": server,
            "upstream": ssl.create_default_context(cafile=str(upstream / "ca.pem"))}


class H3Proxy(tp.Proxy):
    """tp.Proxy (TCP) plus stage 2: the gateway and a QUIC listener on a port of its own; every flow's destination is
    the upstream test server (as the firewall's redirect would have it, known here)."""

    def __init__(self, tmp_path, pki, port, config=None, checker=None, asker=None):
        super().__init__(tmp_path, pki, port, config, checker)
        self.server.asker = asker
        self.gateway = rt.QuicGateway(self.server, extras=EXTRAS, script=ROOT / "sandbox" / "quic_gateway.py")
        self.listener_quic = rt.QuicListener(self.gateway, port=0, addresses=("127.0.0.1",),
                                             destination=lambda source: ("127.0.0.1", port))
        self.gateway.send, self.gateway.forget, self.gateway.off = (self.listener_quic.send, self.listener_quic.forget,
                                                                    self.listener_quic.close)
        self.listener_quic.start()
        self.quic_port = self.listener_quic.sockets[0].getsockname()[1]

    def close(self):
        self.listener_quic.close()
        process = self.gateway.process
        if process is not None:
            with contextlib.suppress(OSError):
                process.kill()
            process.wait(5)
        super().close()


def h3_modules():
    # (no bytecode written into the parts' folder: quic_extras.present takes a folder with anything more for changed)
    sys.dont_write_bytecode = True
    if str(EXTRAS) not in sys.path:
        sys.path.append(str(EXTRAS))
    from aioquic.h3.connection import H3_ALPN, H3Connection
    from aioquic.h3.events import DataReceived, HeadersReceived
    from aioquic.quic.configuration import QuicConfiguration
    from aioquic.quic.connection import QuicConnection
    from aioquic.quic.events import ConnectionTerminated, HandshakeCompleted, StreamReset
    return locals()


def h3_requests(port, ca, requests, name="example.test", timeout=8.0, verify=True):
    """REQUESTS ([(headers, body)]) over one HTTP/3 connection to 127.0.0.1:PORT, in parallel: [(status, headers,
    body) or ("reset", code)]; ("no connection", reason) when the handshake never completes."""
    m = h3_modules()
    configuration = m["QuicConfiguration"](is_client=True, alpn_protocols=list(m["H3_ALPN"]), server_name=name,
                                           idle_timeout=timeout)
    if verify:
        configuration.load_verify_locations(cafile=str(ca))
    else:
        configuration.verify_mode = ssl.CERT_NONE
    quic = m["QuicConnection"](configuration=configuration)
    h3 = m["H3Connection"](quic)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.connect(("127.0.0.1", port))
    quic.connect(("127.0.0.1", port), now=time.monotonic())
    results, streams, handshake, ended = {}, {}, [False], [None]

    def flush():
        for data, _ in quic.datagrams_to_send(now=time.monotonic()):
            with contextlib.suppress(OSError):
                sock.send(data)

    def events():
        while True:
            event = quic.next_event()
            if event is None:
                return
            if isinstance(event, m["HandshakeCompleted"]):
                handshake[0] = True
                for headers, body in requests:
                    sid = quic.get_next_available_stream_id()
                    h3.send_headers(sid, headers, end_stream=not body)
                    if isinstance(body, list):  # (one DATA frame each)
                        for piece in body:
                            h3.send_data(sid, piece, end_stream=False)
                        h3.send_data(sid, b"", end_stream=True)
                    elif body:
                        h3.send_data(sid, body, end_stream=True)
                    streams[sid] = {"headers": [], "body": bytearray()}
            if isinstance(event, m["ConnectionTerminated"]):
                ended[0] = event.reason_phrase or f"{event.error_code:#x}"
            if isinstance(event, m["StreamReset"]) and event.stream_id in streams:
                results[event.stream_id] = ("reset", event.error_code)
            for h3_event in h3.handle_event(event):
                stream = streams.get(getattr(h3_event, "stream_id", None))
                if stream is None:
                    continue
                if isinstance(h3_event, m["HeadersReceived"]):
                    stream["headers"].append(h3_event.headers)
                elif isinstance(h3_event, m["DataReceived"]):
                    stream["body"] += h3_event.data
                if getattr(h3_event, "stream_ended", False):
                    final = stream["headers"][-1]
                    results[h3_event.stream_id] = (int(dict(final)[b":status"]), final, bytes(stream["body"]))
    deadline = time.monotonic() + timeout
    try:
        flush()
        while time.monotonic() < deadline and ended[0] is None and not (handshake[0] and len(results) == len(requests)):
            timer = quic.get_timer()
            wait = max(0.0, min(timer - time.monotonic(), 0.2)) if timer is not None else 0.2
            sock.settimeout(wait or 0.001)
            try:
                quic.receive_datagram(sock.recv(65536), ("127.0.0.1", port), now=time.monotonic())
            except (socket.timeout, BlockingIOError):
                pass
            except ConnectionRefusedError:
                return [("no connection", "port unreachable")]
            if timer is not None and time.monotonic() >= timer:
                quic.handle_timer(now=time.monotonic())
            events()
            flush()
        if not handshake[0]:
            return [("no connection", ended[0] or "no handshake")]
        return [results.get(sid, ("unanswered", None)) for sid in streams]
    finally:
        with contextlib.suppress(Exception):
            quic.close()
            flush()
        sock.close()


def get(path, *extra, method=b"GET"):
    return [(b":method", method), (b":scheme", b"https"), (b":authority", b"example.test"), (b":path", path),
            *extra]


def records(proxy, until, wait=5.0):
    return proxy.records(wait=wait, until=until)


def test_get_post_and_parallel_streams_go_through_exchange(tmp_path, pki):
    upstream = tp.serve(tp.Handler, pki["server"])
    proxy = H3Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        found = h3_requests(proxy.quic_port, pki["ca"], [(get(b"/one"), b""), (get(b"/two"), b""),
                                                          (get(b"/up", (b"content-length", b"5"), method=b"POST"),
                                                           b"hello"),
                                                          (get(b"/chunked", method=b"POST"), b"x" * 70000)])
        assert [r[0] for r in found] == [200, 200, 201, 201], found
        assert json.loads(found[0][2])["path"] == "/one" and json.loads(found[1][2])["path"] == "/two"
        assert found[2][2] == b"echo:hello" and found[3][2] == b"echo:" + b"x" * 70000
        assert all(name.islower() for name, _ in found[0][1])
        assert (b"connection", b"close") not in found[0][1]
        done = records(proxy, lambda r: r.get("event") == "http" and r.get("url", "").endswith("/chunked"))
        https = [r for r in done if r.get("event") == "http"]
        assert len(https) == 4 and all(r["protocol"] == "h3" for r in https)
        one = next(r for r in https if r["url"] == "https://example.test/one")
        assert one["h3"]["request"][0]["type"] == "HEADERS" and [":path", "/one"] in one["h3"]["request"][0]["headers"]
        admitted = next(r for r in done if r.get("event") == "quic")
        assert {r["h3"]["quic_conn"] for r in https} == {admitted["connection"]} and admitted["host"] == "example.test"
        assert len({r["h3"]["stream"] for r in https}) == 4
        frames = records(proxy, lambda r: r.get("event") == "h3-stream" and r["h3"]["request"][-1].get("size"))
        streamed = [r for r in frames if r.get("event") == "h3-stream"]
        assert any(f.get("type") == "DATA" for r in streamed for f in r["h3"]["response"])
    finally:
        proxy.close()


def test_a_rule_refusal_is_a_403_over_http3(tmp_path, pki):
    upstream = tp.serve(tp.Handler, pki["server"])
    port = upstream.server_address[1]
    proxy = H3Proxy(tmp_path, pki, port, {"http_rules": [{"host": "example.test", "methods": ["GET"],
                                                           "path": "/ok/**", "addresses": ["127.0.0.1"]}]})
    try:
        found = h3_requests(proxy.quic_port, pki["ca"], [(get(b"/ok/a"), b""), (get(b"/secret"), b"")])
        assert found[0][0] == 200 and found[1][0] == 403, found
        denied = records(proxy, lambda r: r.get("event") == "denied")
        assert any(r.get("event") == "denied" and r.get("protocol") == "h3" for r in denied)
    finally:
        proxy.close()


def test_a_connection_that_would_be_asked_about_is_dropped_never_asked(tmp_path, pki):
    upstream = tp.serve(tp.Handler, pki["server"])
    asked = []
    proxy = H3Proxy(tmp_path, pki, upstream.server_address[1], {"allow": {"loopback": []}},
                    asker=lambda *question: asked.append(question) or {"decision": "allow"})
    try:
        found = h3_requests(proxy.quic_port, pki["ca"], [(get(b"/"), b"")], timeout=3.0)
        assert found[0][0] == "no connection"
        refused = records(proxy, lambda r: r.get("event") == "quic-refused")
        entry = next(r for r in refused if r.get("event") == "quic-refused")
        assert entry["host"] == "example.test" and "asks nothing" in entry["reason"]
        assert asked == []
    finally:
        proxy.close()


def test_a_malformed_request_is_reset_and_recorded(tmp_path, pki):
    upstream = tp.serve(tp.Handler, pki["server"])
    proxy = H3Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        found = h3_requests(proxy.quic_port, pki["ca"], [(get(b"/x", (b"host", b"other.example")), b""),
                                                          (get(b"/fine"), b"")])
        assert found[0] == ("reset", 0x10E) and found[1][0] == 200, found
        denied = records(proxy, lambda r: r.get("event") == "denied" and "authority" in r.get("reason", ""))
        assert any(r.get("protocol") == "h3" and ":authority and Host differ" in r.get("reason", "") for r in denied)
    finally:
        proxy.close()


def test_the_push_check_holds_over_http3(tmp_path, pki):
    upstream = tp.serve(tp.Handler, pki["server"])
    checker = subprocess.Popen([sys.executable, "-I", "-c", "import sys, json\nfor line in sys.stdin:\n"
                                "    print(json.dumps({'ok': False, 'message': 'a secret in notes.txt'}), flush=True)"],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    proxy = H3Proxy(tmp_path, pki, upstream.server_address[1], {"push_check": True}, checker=checker)
    command = f"{'0' * 40} {'1' * 40} refs/heads/main\0report-status\n".encode()
    body = b"%04x" % (len(command) + 4) + command + b"0000"
    try:
        found = h3_requests(proxy.quic_port, pki["ca"], [(get(b"/repo.git/git-receive-pack", (
            b"content-type", b"application/x-git-receive-pack-request"), method=b"POST"), body)])
        assert found[0][0] == 200 and b"ng refs/heads/main refused by the sandbox-ai privacy check" in found[0][2], found
        pushed = records(proxy, lambda r: r.get("push"))
        entry = next(r for r in pushed if r.get("push"))
        assert entry["protocol"] == "h3" and entry["push"]["ok"] is False
        assert "a secret in notes.txt" in entry["push"]["message"]
    finally:
        proxy.close()
        checker.stdin.close()
        checker.wait(5)


def test_the_api_key_is_put_in_on_the_wire(tmp_path, pki):
    upstream = tp.serve(tp.EchoHeaders, pki["server"])
    port = upstream.server_address[1]
    key, placeholder = "devto-SECRET-0123456789", "sandbox-ai-api-key-placeholder-DEVTO_API_KEY"
    proxy = H3Proxy(tmp_path, pki, port, {"api_keys": [{"host": "example.test", "port": port, "name": "DEVTO_API_KEY",
                                                        "placeholder": placeholder, "key": key}]})
    try:
        tp.EchoHeaders.got = None
        found = h3_requests(proxy.quic_port, pki["ca"], [(get(b"/api", (b"x-api-key", placeholder.encode()),
                                                              (b"content-length", b"2"), method=b"POST"), b"{}")])
        assert found[0][0] in (200, 201) and key.encode() not in found[0][2], found
        assert tp.EchoHeaders.got["x-api-key"] == key
        assert key not in proxy.log.read_text()
    finally:
        proxy.close()


def test_an_untrusted_server_certificate_is_mirrored_as_over_tcp(tmp_path, pki):
    own = tmp_path / "self-signed"
    rt.create_ca(own, tmp_path / "self-signed-ca", bundles=())
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(str(rt.server_certificate(own, "example.test")), str(own / "leaf.key"))
    upstream = tp.serve(tp.Handler, context)
    proxy = H3Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        assert h3_requests(proxy.quic_port, pki["ca"], [(get(b"/"), b"")], timeout=3.0)[0][0] == "no connection"
        found = h3_requests(proxy.quic_port, pki["ca"], [(get(b"/m"), b"")], verify=False)  # (curl -k)
        assert found[0][0] == 200, found
        opened = records(proxy, lambda r: r.get("event") == "quic" and r.get("mirrored"))
        assert any(r.get("event") == "quic" and r.get("mirrored") for r in opened)
    finally:
        proxy.close()


def test_a_killed_gateway_leaves_tcp_working_and_starts_again(tmp_path, pki):
    upstream = tp.serve(tp.Handler, pki["server"])
    proxy = H3Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        assert h3_requests(proxy.quic_port, pki["ca"], [(get(b"/a"), b"")])[0][0] == 200
        pid = proxy.gateway.process.pid
        os.kill(pid, signal.SIGKILL)
        ended = records(proxy, lambda r: r.get("event") == "quic-gateway")
        assert any(r.get("event") == "quic-gateway" and "ended" in r.get("error", "") for r in ended)
        answer = tp.https_request(proxy.port, pki["ca"], b"GET /tcp HTTP/1.1\r\nHost: example.test\r\n"
                                  b"Connection: close\r\n\r\n")
        assert answer.startswith(b"HTTP/1.1 200")
        assert h3_requests(proxy.quic_port, pki["ca"], [(get(b"/b"), b"")])[0][0] == 200
        assert proxy.gateway.process.pid != pid
    finally:
        proxy.close()


def test_the_gateway_has_no_internet_socket(tmp_path, pki):
    """Its own filter: the gateway process can create AF_UNIX sockets only (checked from inside it)."""
    program = bytes.fromhex(rt.quic_filter())
    probe = subprocess.run([sys.executable, "-I", "-c",
                            "import sys, socket, importlib.util\n"
                            f"spec = importlib.util.spec_from_file_location('g', {str(ROOT / 'sandbox/quic_gateway.py')!r})\n"
                            "g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)\n"
                            "g.harden(bytes.fromhex(sys.argv[1]))\n"
                            "socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)\n"
                            "for family in (socket.AF_INET, socket.AF_INET6):\n"
                            "    try:\n        socket.socket(family, socket.SOCK_DGRAM)\n"
                            "    except OSError as exc:\n        print(exc.errno)\n", program.hex()],
                           capture_output=True, text=True, timeout=30)
    assert probe.returncode == 0, probe.stderr
    assert probe.stdout.split() == ["97", "97"]  # EAFNOSUPPORT


def test_an_authority_that_is_not_the_server_name_is_refused_as_over_tcp(tmp_path, pki):
    """Review of 0.2.84 (H1): an address open for the run's names alone (named_only: one address of a content delivery
    network, thousands of sites on it) - over TCP a Host header naming another site than the connection's server name
    is a 403 ("(host)"). Over HTTP/3 the :authority is that same claim: the same 403, not the other site."""
    upstream = tp.serve(tp.Handler, pki["server"])
    proxy = H3Proxy(tmp_path, pki, upstream.server_address[1])
    proxy.server.named_only = lambda address, port: True  # (as if 127.0.0.1 were such a CDN address)
    proxy.server.released_name = lambda name: str(name).lower().rstrip(".") == "example.test"  # (the run's host)
    try:
        tcp = tp.https_request(proxy.port, pki["ca"], b"GET /tcp HTTP/1.1\r\nHost: attacker.example\r\n"
                               b"Connection: close\r\n\r\n")
        assert tcp.startswith(b"HTTP/1.1 403"), tcp[:200]
        other = [(b":method", b"GET"), (b":scheme", b"https"), (b":authority", b"attacker.example"), (b":path", b"/x")]
        found = h3_requests(proxy.quic_port, pki["ca"], [(other, b""), (get(b"/fine"), b"")])
        assert found[0][0] == 403 and b"attacker.example" in found[0][2], found
        assert found[1][0] == 200, found
        denied = records(proxy, lambda r: r.get("event") == "denied" and r.get("protocol") == "h3")
        entry = next(r for r in denied if r.get("event") == "denied" and r.get("protocol") == "h3")
        assert entry["rule"] == "(host)" and entry["host_header"] == "attacker.example"
    finally:
        proxy.close()


def test_refused_flows_are_forgotten_and_closed_at_once(tmp_path, pki, monkeypatch):
    """Review of 0.2.84 (L1): a refused flow stayed in the proxy's table for good - after QUIC_FLOWS of them every new
    QUIC connection was dropped in silence - and its program waited for its handshake to time out. Now it is forgotten
    and the gateway answers its Initial with a CONNECTION_CLOSE (CONNECTION_REFUSED): the program falls back to TCP at
    once."""
    monkeypatch.setattr(rt.quic_module(), "QUIC_FLOWS", 3)
    upstream = tp.serve(tp.Handler, pki["server"])
    proxy = H3Proxy(tmp_path, pki, upstream.server_address[1], {"no_inspect": ["refused.test"]})
    try:
        for _ in range(5):
            started = time.monotonic()
            found = h3_requests(proxy.quic_port, pki["ca"], [(get(b"/"), b"")], name="refused.test", timeout=6.0)
            assert found[0][0] == "no connection" and time.monotonic() - started < 3.0, found
            assert "refused by sandbox-ai" in found[0][1], found  # (the gateway's CONNECTION_CLOSE)
        assert proxy.gateway.flows == {} or all(f.get("state") == "open" for f in proxy.gateway.flows.values())
        assert h3_requests(proxy.quic_port, pki["ca"], [(get(b"/after"), b"")])[0][0] == 200
    finally:
        proxy.close()


def test_many_data_frames_neither_end_the_gateway_nor_its_records(tmp_path, pki):
    """Review of 0.2.84 (M3): every DATA frame of a request was kept for the record - 12000 of them made the stream's
    last message to the proxy larger than the channel takes (EMSGSIZE), which ended the gateway (three times: QUIC
    off for the run). Now at most 1000 are recorded, and a message too large is cut, never the gateway's end."""
    upstream = tp.serve(tp.Handler, pki["server"])
    proxy = H3Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        found = h3_requests(proxy.quic_port, pki["ca"], [(get(b"/many", method=b"POST"), [b"y"] * 12000)], timeout=20)
        assert found[0][0] == 201 and found[0][2] == b"echo:" + b"y" * 12000, found[0][:1]
        pid = proxy.gateway.process.pid
        done = records(proxy, lambda r: r.get("event") == "h3-stream", wait=10)
        streamed = next(r for r in done if r.get("event") == "h3-stream")
        assert len(streamed["h3"]["request"]) <= 1001
        assert h3_requests(proxy.quic_port, pki["ca"], [(get(b"/after"), b"")])[0][0] == 200
        assert proxy.gateway.process.pid == pid
        assert not any(r.get("event") == "quic-gateway" for r in records(proxy, None, wait=0.5))
    finally:
        proxy.close()


def status_field(pid, name):
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith(name + ":"):
            return line.split(":", 1)[1].split()
    return None


def test_the_gateway_is_started_by_its_own_users_spawner(tmp_path, pki):
    """Review of 0.2.84 (H2): in the sandbox the proxy starts the spawner (quic_spawner) while it may still change
    users; the spawner becomes QUIC_UID, confines itself (Landlock) and starts each gateway the proxy asks for, whose
    channel it is handed as a descriptor. Here (no right to change users) it keeps this test's user: the way is the
    same - the gateway is the spawner's child, not the proxy's; it is ended through the spawner and started again."""
    upstream = tp.serve(tp.Handler, pki["server"])
    spawner = rt.quic_spawner(EXTRAS, ROOT / "sandbox" / "quic_gateway.py", uid=os.getuid())
    assert spawner.error is None, spawner.error
    proxy = H3Proxy(tmp_path, pki, upstream.server_address[1])
    proxy.gateway.spawner = spawner
    try:
        assert h3_requests(proxy.quic_port, pki["ca"], [(get(b"/a"), b"")])[0][0] == 200
        pid = proxy.gateway.process.pid
        assert status_field(pid, "PPid") == [str(spawner.process.pid)]
        assert status_field(pid, "NoNewPrivs") == ["1"] and status_field(pid, "Seccomp") == ["2"]
        assert status_field(spawner.process.pid, "NoNewPrivs") == ["1"]
        assert status_field(spawner.process.pid, "Uid") == [str(os.getuid())] * 4
        assert spawner.info["uid"] == proxy.gateway.isolation["uid"] == os.getuid()
        landlock = ctypes.CDLL(None, use_errno=True).syscall(444, None, ctypes.c_size_t(0), 1)
        if landlock >= 1:  # (both confined by Landlock: nothing but the Python and the parts to read)
            assert spawner.info["landlock"] == proxy.gateway.isolation["landlock"] == landlock
        proxy.gateway.process.kill()  # (the proxy has no right to signal another user's process: the spawner does it)
        ended = records(proxy, lambda r: r.get("event") == "quic-gateway")
        assert any(r.get("event") == "quic-gateway" and "ended" in r.get("error", "") for r in ended)
        assert h3_requests(proxy.quic_port, pki["ca"], [(get(b"/b"), b"")])[0][0] == 200
        assert proxy.gateway.process.pid != pid
    finally:
        proxy.close()
        spawner.close()
