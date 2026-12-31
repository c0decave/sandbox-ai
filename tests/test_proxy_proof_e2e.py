"""The connection proxy as a user meets it, proven with real clients (curl, Python's ssl) through the real ProxyServer on a
real socket with TLS inspection, to a local upstream TLS server with its own CA (test_proxy's harness: only the firewall's
redirect is replaced by a fixed original destination). What the other files did not prove end to end (check 2026-12-17,
"tls proxy + ssh mitm proxy sauber pruefen"): an HTTP/2 client is held to HTTP/1.1 by ALPN and works; HTTP/2 without ALPN is
refused with its reason; bodies of many megabytes both ways arrive whole; an answer streams (the client has the first part
before the server sends the next); a WebSocket inside TLS carries frames both ways; a server or a client that drops mid-body
ends that exchange and the proxy goes on serving; curl's keep-alive reuses one connection through the proxy."""
import base64
import contextlib
import hashlib
import http.server
import json
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_proxy import Proxy, pki, serve, stop_what_tests_left  # noqa: E402,F401 - the fixtures are used by name

pytestmark = pytest.mark.skipif(not shutil.which("curl") or not shutil.which("openssl"), reason="needs curl and openssl")

NAME = "example.test"
BIG = 24 << 20          # bytes of the large download
UPLOAD = 8 << 20        # bytes of the large upload
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def pattern(size):
    """SIZE deterministic bytes (not one repeated byte: a proxy that cut or repeated a piece would change the hash)."""
    block = hashlib.sha256(b"seed").digest() * 2048  # 64 KiB
    return (block * (size // len(block) + 1))[:size]


class Upstream(http.server.BaseHTTPRequestHandler):
    """GET /hi, /big, /stream, /drop, /ws (WebSocket echo); POST /upload answers the body's length and sha256."""
    protocol_version = "HTTP/1.1"
    released = threading.Event()   # set by the client of /stream once it has the first part
    uploads = []                   # (length, complete) of what /upload got

    def log_message(self, *args):
        pass

    def reply(self, body, status=200, kind="text/plain"):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/big":
            self.reply(pattern(BIG), kind="application/octet-stream")
        elif self.path == "/stream":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            first = b"first-part\n"
            self.wfile.write(b"%x\r\n%s\r\n" % (len(first), first))
            self.wfile.flush()
            # The next part only once the client HAS the first: a proxy that held the answer back until its end
            # would make this wait run out.
            late = b"second-part:" + (b"after-the-client-had-the-first" if type(self).released.wait(15) else b"timeout")
            self.wfile.write(b"%x\r\n%s\r\n0\r\n\r\n" % (len(late), late))
            self.wfile.flush()
        elif self.path == "/drop":
            self.send_response(200)
            self.send_header("Content-Length", "100000")
            self.end_headers()
            self.wfile.write(b"x" * 1000)
            self.wfile.flush()
            with contextlib.suppress(OSError):
                self.connection.shutdown(socket.SHUT_RDWR)
            self.close_connection = True
        elif self.path == "/ws" and (self.headers.get("Upgrade") or "").lower() == "websocket":
            self.websocket()
        else:
            self.reply(json.dumps({"path": self.path, "note": "hello"}).encode(), kind="application/json")

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        digest, got = hashlib.sha256(), 0
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            while True:
                size = int(self.rfile.readline().split(b";")[0], 16)
                if not size:
                    self.rfile.readline()
                    break
                data = self.rfile.read(size)
                digest.update(data)
                got += len(data)
                self.rfile.readline()
            complete = True
        else:
            while got < length:
                try:
                    data = self.rfile.read(min(65536, length - got))
                except OSError:
                    # A cut upload ends with a reset as well as with an end: the proxy lets go of a server whose TLS
                    # 1.3 session tickets it never read (nothing asked it to answer yet), and a socket closed with
                    # unread bytes sends a reset. Python 3.11's ssl reads that as the end, 3.9's and 3.13's raise
                    # (CI of 0.2.84: the handler died, nothing was recorded) - either way the body stays incomplete.
                    break
                if not data:
                    break
                digest.update(data)
                got += len(data)
            complete = got == length
        type(self).uploads.append((got, complete))
        if complete:
            self.reply(f"{got} {digest.hexdigest()}".encode())

    def websocket(self):
        key = self.headers["Sec-WebSocket-Key"]
        accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
        self.send_response(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept)
        self.end_headers()
        self.wfile.write(ws_frame(b"server-speaks-first", masked=False))
        self.wfile.flush()
        while True:
            payload = ws_read(self.rfile)
            if payload is None:
                break
            self.wfile.write(ws_frame(b"echo:" + payload, masked=False))
            self.wfile.flush()
        self.close_connection = True


def ws_frame(payload, masked=True):
    """One final text frame (a client's is masked, RFC 6455 5.3)."""
    head = bytes([0x81])
    length = len(payload)
    flag = 0x80 if masked else 0
    if length < 126:
        head += bytes([flag | length])
    elif length < 1 << 16:
        head += bytes([flag | 126]) + struct.pack("!H", length)
    else:
        head += bytes([flag | 127]) + struct.pack("!Q", length)
    if not masked:
        return head + payload
    mask = b"\x11\x22\x33\x44"
    return head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload))


def ws_read(stream):
    """The payload of the next frame of STREAM (a file with read), None at a close frame or the end."""
    head = stream.read(2)
    if len(head) < 2 or head[0] & 0x0F == 0x8:
        return None
    length = head[1] & 0x7F
    if length == 126:
        length = struct.unpack("!H", stream.read(2))[0]
    elif length == 127:
        length = struct.unpack("!Q", stream.read(8))[0]
    mask = stream.read(4) if head[1] & 0x80 else None
    data = stream.read(length)
    return bytes(b ^ mask[i % 4] for i, b in enumerate(data)) if mask else data


@pytest.fixture
def world(tmp_path, pki):
    Upstream.released = threading.Event()
    Upstream.uploads = []
    upstream = serve(Upstream, pki["server"])
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    yield {"proxy": proxy, "ca": pki["ca"], "tmp": tmp_path, "upstream": upstream}
    proxy.close()


def curl(world, *args, timeout=120):
    """curl through the proxy as an agent's curl reaches it: NAME resolves to the proxy's port, the session CA trusted."""
    port = world["proxy"].port
    return subprocess.run(["curl", "-sS", "--max-time", "90", "--resolve", f"{NAME}:{port}:127.0.0.1",
                           "--cacert", str(world["ca"]), *args], capture_output=True, timeout=timeout)


def url(world, path):
    return f"https://{NAME}:{world['proxy'].port}{path}"


def events(world, kind, until=None, wait=5.0):
    return [r for r in world["proxy"].records(wait=wait, until=until or (lambda r: r.get("event") == kind))
            if r.get("event") == kind]


def tls_client(world, alpn=None):
    context = ssl.create_default_context(cafile=str(world["ca"]))
    if alpn:
        context.set_alpn_protocols(alpn)
    raw = socket.create_connection(("127.0.0.1", world["proxy"].port), timeout=20)
    return context.wrap_socket(raw, server_hostname=NAME)


# --- HTTP/2 and ALPN --------------------------------------------------------------------------------------------

def test_an_http2_client_is_held_to_http_1_1_by_alpn_and_works_inspected(world):
    done = curl(world, "--http2", "-w", "\n%{http_version}", url(world, "/hi"))
    assert done.returncode == 0, done.stderr
    body, _, version = done.stdout.decode().rpartition("\n")
    assert version == "1.1" and '"path": "/hi"' in body
    record = events(world, "http")[0]
    assert record["url"].startswith(f"https://{NAME}:") and record["url"].endswith("/hi") and record["status"] == 200
    assert "h2" in record.get("alpn", []), record  # (what the client offered is logged; what it got is 1.1)


def test_python_ssl_offering_h2_only_gets_no_h2(world):
    with tls_client(world, alpn=["h2", "http/1.1"]) as tls:
        assert tls.selected_alpn_protocol() == "http/1.1"
        tls.sendall(f"GET /hi HTTP/1.1\r\nHost: {NAME}\r\nConnection: close\r\n\r\n".encode())
        assert tls.recv(12) == b"HTTP/1.1 200"


def test_http2_spoken_without_alpn_is_refused_with_its_reason(world):
    with tls_client(world) as tls:
        tls.sendall(b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n" + b"\x00\x00\x00\x04\x00\x00\x00\x00\x00")
        tls.settimeout(10)
        with contextlib.suppress(OSError):
            assert tls.recv(100) == b""
    denied = events(world, "denied")
    assert denied and denied[0]["reason"].startswith("HTTP/2 was not negotiated; the human passes")


# --- large and streamed bodies ----------------------------------------------------------------------------------

def test_a_download_of_many_megabytes_arrives_whole(world):
    out = world["tmp"] / "big.bin"
    done = curl(world, "-o", str(out), url(world, "/big"))
    assert done.returncode == 0, done.stderr
    assert out.stat().st_size == BIG and hashlib.sha256(out.read_bytes()).digest() == hashlib.sha256(pattern(BIG)).digest()
    record = events(world, "http")[0]
    assert record["status"] == 200 and record["bytes_in"] >= BIG


@pytest.mark.parametrize("chunked", [False, True])
def test_an_upload_of_many_megabytes_arrives_whole(world, chunked):
    data = pattern(UPLOAD)
    source = world["tmp"] / "up.bin"
    source.write_bytes(data)
    extra = ["-H", "Transfer-Encoding: chunked"] if chunked else []
    done = curl(world, "--data-binary", f"@{source}", *extra, url(world, "/upload"))
    assert done.returncode == 0, done.stderr
    assert done.stdout.decode() == f"{UPLOAD} {hashlib.sha256(data).hexdigest()}"
    assert Upstream.uploads == [(UPLOAD, True)]


def test_an_answer_streams_through_the_proxy_not_held_until_its_end(world):
    with tls_client(world) as tls:
        tls.sendall(f"GET /stream HTTP/1.1\r\nHost: {NAME}\r\nConnection: close\r\n\r\n".encode())
        tls.settimeout(12)
        got = b""
        while b"first-part" not in got:
            chunk = tls.recv(65536)
            assert chunk, f"the connection ended before the first part: {got!r}"
            got += chunk
        Upstream.released.set()  # (only now does the server send the rest)
        with contextlib.suppress(OSError):
            while chunk := tls.recv(65536):
                got += chunk
    assert b"second-part:after-the-client-had-the-first" in got


# --- WebSockets ---------------------------------------------------------------------------------------------------

def test_a_websocket_inside_tls_carries_frames_both_ways_and_is_logged(world):
    key = base64.b64encode(b"0123456789abcdef").decode()
    with tls_client(world) as tls:
        tls.sendall(f"GET /ws HTTP/1.1\r\nHost: {NAME}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                    f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        stream = tls.makefile("rb")
        status = stream.readline()
        assert status.startswith(b"HTTP/1.1 101"), status
        while stream.readline() not in (b"\r\n", b""):
            pass
        assert ws_read(stream) == b"server-speaks-first"
        for payload in (b"one", b"two" * 30000):
            tls.sendall(ws_frame(payload))
            assert ws_read(stream) == b"echo:" + payload
        tls.sendall(b"\x88\x80\x00\x00\x00\x00")  # close
        stream.close()  # (else the file keeps the socket open)
    upgraded = events(world, "upgraded", wait=8.0)
    assert upgraded and upgraded[0]["url"].endswith("/ws") and upgraded[0]["bytes_out"] > 90000


# --- drops --------------------------------------------------------------------------------------------------------

def test_a_server_that_drops_mid_body_ends_that_answer_and_the_proxy_goes_on(world):
    done = curl(world, url(world, "/drop"))
    assert done.returncode != 0 and len(done.stdout) <= 1000  # (curl: a partial answer, never a made-up whole one)
    again = curl(world, url(world, "/hi"))
    assert again.returncode == 0 and b'"path": "/hi"' in again.stdout


def test_a_client_that_drops_mid_upload_never_gives_the_server_a_whole_body_and_the_proxy_goes_on(world):
    with tls_client(world) as tls:  # (more than the proxy reads at once: the head and a part reach the server)
        tls.sendall(f"POST /upload HTTP/1.1\r\nHost: {NAME}\r\nContent-Length: 1000000\r\n\r\n".encode() + b"y" * 300000)
        time.sleep(0.3)
    deadline = time.monotonic() + 10
    while not Upstream.uploads and time.monotonic() < deadline:
        time.sleep(0.05)
    assert Upstream.uploads and Upstream.uploads[0][1] is False and Upstream.uploads[0][0] < 1000000
    again = curl(world, url(world, "/hi"))
    assert again.returncode == 0 and b'"path": "/hi"' in again.stdout


# --- connection reuse ---------------------------------------------------------------------------------------------

def test_curls_keep_alive_reuses_its_connection_through_the_proxy_and_each_request_is_logged(world):
    done = curl(world, "-v", url(world, "/hi?one"), url(world, "/hi?two"), url(world, "/hi?three"))
    assert done.returncode == 0, done.stderr
    assert done.stdout.count(b'"note": "hello"') == 3
    assert b"Re-using existing connection" in done.stderr or b"Reusing existing connection" in done.stderr
    records = events(world, "http", until=lambda r: r.get("url", "").endswith("three"))
    assert [r["url"].rsplit("?", 1)[1] for r in records] == ["one", "two", "three"]
    assert len({r.get("connection") for r in records}) == 1  # (one connection of the agent)
