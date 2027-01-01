"""Review 0.2.92, area web, round 1 (docs/reviews/092/web-r1.md): ARTEX's console proxy and another page's
requests, its connections and head time; a VPN configuration's text (its private key) in the audit log; a body the
service does not read left on the connection as the next request; an upload of another login."""
import json
import select
from pathlib import Path
import socket
import sys
import threading
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_web import FakeRunner, add_user, cookie_of, home, login, logged_in, server, service, w, HEADERS  # noqa: E402,F401
from test_web_direct_fix import ask_proxy, console_server  # noqa: E402

COOKIE = "__Host-sandbox-ai"


@pytest.fixture
def console():
    """A console proxy for a stand-in console on this machine, its session cookie "good": (its port, what the
    console was sent)."""
    proxy = w.module("artex_web_proxy")
    listener, seen, stop = console_server()
    allowed = lambda headers: f"{COOKIE}=good" in (headers.get("Cookie") or "")  # noqa: E731
    proxies = proxy.Proxies("127.0.0.1", 0, None, allowed, lambda *a: ["false"], COOKIE)
    try:
        yield proxies.open("local", "web", listener.getsockname()[1]), seen, proxy
    finally:
        proxies.close_all()
        stop()


# --- W1: another page of the same site (another console's port) never acts on a console with the user's session ----

def test_a_request_from_another_consoles_page_is_refused_and_never_reaches_the_console(console):
    at, seen, _ = console
    other = at + 1
    for head in (
            # a fetch()/form POST of the page on another console's port: its Origin is that page's
            "POST /api/delete HTTP/1.1\r\nHost: box.lan:%d\r\nOrigin: https://box.lan:%d\r\nCookie: %s=good\r\n"
            "Content-Length: 0\r\n\r\n" % (at, other, COOKIE),
            # its WebSocket to this console
            "GET /ws HTTP/1.1\r\nHost: box.lan:%d\r\nOrigin: https://box.lan:%d\r\nCookie: %s=good\r\n"
            "Upgrade: websocket\r\nConnection: Upgrade\r\n\r\n" % (at, other, COOKIE),
            # an <img> of it: no Origin, but the browser says where it comes from
            "GET /api/delete?all=1 HTTP/1.1\r\nHost: box.lan:%d\r\nSec-Fetch-Site: same-site\r\n"
            "Sec-Fetch-Mode: no-cors\r\nCookie: %s=good\r\n\r\n" % (at, COOKIE),
            # the console in a frame of another page (clicks of the user's on it)
            "GET / HTTP/1.1\r\nHost: box.lan:%d\r\nSec-Fetch-Site: same-site\r\nSec-Fetch-Mode: navigate\r\n"
            "Sec-Fetch-Dest: iframe\r\nCookie: %s=good\r\n\r\n" % (at, COOKIE)):
        answer = ask_proxy(at, head)
        assert answer.startswith("HTTP/1.1 403"), answer
    assert not seen, "nothing of another page reaches the console"


def test_the_consoles_own_page_and_opening_it_from_the_web_interface_still_go_through(console):
    at, seen, _ = console
    own = ask_proxy(at, "POST /api/x HTTP/1.1\r\nHost: box.lan:%d\r\nOrigin: https://box.lan:%d\r\nCookie: %s=good\r\n"
                        "Sec-Fetch-Site: same-origin\r\nContent-Length: 0\r\n\r\n" % (at, at, COOKIE))
    assert own.startswith("HTTP/1.1 200"), own
    # the Open console button of the web interface (its own port): a navigation of a new tab
    opened = ask_proxy(at, "GET / HTTP/1.1\r\nHost: box.lan:%d\r\nSec-Fetch-Site: same-site\r\nSec-Fetch-Mode: "
                           "navigate\r\nSec-Fetch-Dest: document\r\nCookie: %s=good\r\n\r\n" % (at, COOKIE))
    assert opened.startswith("HTTP/1.1 200"), opened
    assert len(seen) == 2


# --- W4: the console proxy's connections are bounded, and so is the time of a request's head --------------------

def test_the_console_proxy_holds_a_bounded_number_of_connections_and_cuts_a_slow_head(console, monkeypatch):
    at, seen, proxy = console
    monkeypatch.setattr(proxy, "HEAD_DEADLINE", 1)
    held = [socket.create_connection(("127.0.0.1", at), timeout=10) for _ in range(proxy.MAX_CONNECTIONS)]
    try:
        time.sleep(0.3)
        late = socket.create_connection(("127.0.0.1", at), timeout=10)
        try:
            late.sendall(b"GET / HTTP/1.1\r\n")
            got = late.recv(100)
        except ConnectionResetError:  # (closed with what it sent unread)
            got = b""
        assert got == b"", "a connection beyond the limit is closed at once"
        late.close()
        # one byte at a time, each in time for a per-read timeout, is cut off at the head's deadline
        slow, started, closed = held[0], time.monotonic(), False
        while not closed and time.monotonic() - started < 4:
            try:
                slow.sendall(b"X")
            except OSError:
                closed = True
                break
            if select.select([slow], [], [], 0.2)[0]:  # (its end, or the refusal of what it sent)
                closed = True
        assert closed and time.monotonic() - started < 3
    finally:
        for sock in held:
            sock.close()
    # the places are free again
    time.sleep(0.5)
    answer = ask_proxy(at, "GET / HTTP/1.1\r\nHost: box.lan:%d\r\nCookie: %s=good\r\n\r\n" % (at, COOKIE))
    assert answer.startswith("HTTP/1.1 200"), answer


# --- W2: a VPN configuration's text (its private key) never goes into the audit log ------------------------------

def test_a_wireguard_configurations_text_is_never_written_to_the_audit_log(logged_in):
    key = "aGVyZSBpcyB0aGUgcHJpdmF0ZSBrZXkgb2YgdGhlIHR1bm5lbA=="
    text = f"[Interface]\nPrivateKey = {key}\nAddress = 10.0.0.2/32\n\n[Peer]\nPublicKey = cHVi\nEndpoint = vpn:51820\n"
    status, out = logged_in("POST", "/api/hosts/local/vpn", {"name": "wg1", "kind": "wireguard", "file_text": text,
                                                             "file_name": "wg1.conf"})
    assert status == 200, out
    audit = (w.state_dir() / "audit.jsonl").read_text()
    assert '"/api/hosts/local/vpn"' in audit, audit
    assert key not in audit and "PrivateKey" not in audit, audit
    bridges = "obfs4 192.0.2.5:443 0123456789ABCDEF0123456789ABCDEF01234567 cert=c2VjcmV0LWJyaWRnZQ iat-mode=0"
    status, out = logged_in("POST", "/api/hosts/local/vpn", {"name": "tor1", "kind": "tor", "bridges_text": bridges})
    assert "c2VjcmV0LWJyaWRnZQ" not in (w.state_dir() / "audit.jsonl").read_text()


# --- W3: a body the service does not read never stays on the connection as the next request ----------------------

def raw_exchange(server, data, wait=3.0):
    raw = socket.create_connection(("127.0.0.1", server["port"]), timeout=10)
    sock = server["context"].wrap_socket(raw, server_hostname="localhost")
    sock.sendall(data)
    sock.settimeout(wait)
    got, end = b"", time.monotonic() + wait
    try:
        while time.monotonic() < end:
            chunk = sock.recv(65536)
            if not chunk:
                return got, True
            got += chunk
    except (TimeoutError, socket.timeout):
        return got, False
    finally:
        sock.close()
    return got, False


def test_a_chunked_body_is_refused_and_never_read_as_the_next_request(server):
    port = server["port"]
    # (what a reverse proxy in front may pass on: a body of its own framing, here a whole request of its own)
    hidden = f"GET /api/me HTTP/1.1\r\nHost: localhost:{port}\r\n\r\n"
    data = (f"POST /api/logout HTTP/1.1\r\nHost: localhost:{port}\r\nOrigin: https://localhost:{port}\r\n"
            f"Content-Type: application/json\r\nTransfer-Encoding: chunked\r\n\r\n{hidden}").encode()
    got, closed = raw_exchange(server, data)
    assert got.startswith(b"HTTP/1.1 411"), got
    assert got.count(b"HTTP/1.1 ") == 1 and closed, got


def test_two_different_content_lengths_are_refused_and_the_connection_ends(server):
    port = server["port"]
    data = (f"POST /api/login HTTP/1.1\r\nHost: localhost:{port}\r\nOrigin: https://localhost:{port}\r\n"
            f"Content-Type: application/json\r\nContent-Length: 2\r\nContent-Length: 60\r\n\r\n{{}}"
            f"GET /api/me HTTP/1.1\r\nHost: localhost:{port}\r\n\r\n").encode()
    got, closed = raw_exchange(server, data)
    assert got.startswith(b"HTTP/1.1 400"), got
    assert got.count(b"HTTP/1.1 ") == 1 and closed, got


# --- W5: an upload is its login's: another login can neither use it nor drop it -----------------------------------

def test_an_upload_of_one_login_is_not_another_logins(home):
    alice, bob = add_user("alice"), add_user("bob")
    svc = service()
    svc.api.file_runner = lambda host, args, source, timeout=3600: (0, json.dumps({"written": True}), "")
    sessions = {}
    for name, secret in (("alice", alice), ("bob", bob)):
        _, headers, body = login(svc, secret, user=name)
        sessions[name] = {**HEADERS, "Cookie": cookie_of(headers), "X-CSRF-Token": body["csrf"]}
    data = b"the file of alice"
    left = [data]

    def read(count):
        piece, left[0] = left[0][:count], left[0][count:]
        return piece
    status, _, out = svc.upload({**sessions["alice"], "Content-Length": str(len(data))}, read, "192.0.2.1")
    ident = json.loads(out)["upload"]

    def call(who, method, path, body):
        status, _, out = svc.handle(method, path, sessions[who], json.dumps(body).encode(), "192.0.2.1")
        return status, json.loads(out)
    status, out = call("bob", "POST", f"/api/uploads/{ident}/drop", {})
    assert status == 200 and out == {"dropped": False}, out
    status, out = call("bob", "POST", "/api/hosts/local/folder-put", {"root": "/home/alice/w", "name": "f.txt",
                                                                      "upload": ident})
    assert status == 404 and out.get("code") == "upload-gone", out
    status, out = call("alice", "POST", "/api/hosts/local/folder-put", {"root": "/home/alice/w", "name": "f.txt",
                                                                        "upload": ident})
    assert status == 200, out



# --- W6: failed logins of an IPv6 client are counted for its /64, as its connections are -------------------------

def test_failed_logins_from_one_ipv6_64_share_one_throttle(home):
    secret = add_user()
    svc = service()
    for n in range(svc.limiter.free):
        status, _, _ = svc.handle("POST", "/api/login", HEADERS, json.dumps(
            {"user": "admin", "password": "wrong password!", "code": "000000"}).encode(), f"2001:db8:1:2::{n + 1:x}")
        assert status == 401
    status, _, body = svc.handle("POST", "/api/login", HEADERS, json.dumps(
        {"user": "admin", "password": "wrong password!", "code": "000000"}).encode(), "2001:db8:1:2::ff")
    assert status == 429, body  # another address of the same /64: the same client
    status, _, body = svc.handle("POST", "/api/login", HEADERS, json.dumps(
        {"user": "admin", "password": "correct horse battery", "code": w.totp(secret, int(time.time() // 30))}).encode(),
        "2001:db8:9:9::1")
    assert status == 200, body  # another client is not held up by it


def test_a_slow_head_after_the_tls_handshake_is_cut_off_too(home, monkeypatch):
    import shutil
    import ssl
    if not shutil.which("openssl"):
        pytest.skip("needs openssl")
    proxy = w.module("artex_web_proxy")
    monkeypatch.setattr(proxy, "HEAD_DEADLINE", 1)
    cert, key = w.make_certificate(["localhost"])
    listener, seen, stop = console_server()
    proxies = proxy.Proxies("127.0.0.1", 0, w.context_for(cert, key), lambda headers: True, lambda *a: ["false"],
                            COOKIE)
    try:
        at = proxies.open("local", "web", listener.getsockname()[1])
        client = ssl.create_default_context(cafile=str(cert))
        sock = client.wrap_socket(socket.create_connection(("127.0.0.1", at), timeout=10), server_hostname="localhost")
        started, closed = time.monotonic(), False
        while not closed and time.monotonic() - started < 4:
            try:
                sock.sendall(b"X")
            except OSError:
                closed = True
                break
            if select.select([sock], [], [], 0.2)[0]:
                sock.setblocking(False)
                try:
                    sock.recv(100)
                    closed = True  # (its end, or a refusal)
                except ssl.SSLWantReadError:
                    pass  # (TLS 1.3's session ticket: no data)
                except OSError:
                    closed = True
                finally:
                    sock.settimeout(10)
        assert closed and time.monotonic() - started < 3 and not seen
        sock.close()
    finally:
        proxies.close_all()
        stop()
