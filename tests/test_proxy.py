"""The connection proxy end to end: real TLS, real HTTP servers, real `git push` through the proxy.

The firewall's redirect is replaced by a fixed original destination; everything else (certificates,
TLS on both sides, HTTP parsing, logging, the push check with privacy.py) is the real code."""
import base64
import contextlib
import http.server
import importlib.util
import functools
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import socketserver
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import types

import pytest
import socket_guard  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sandbox_runtime_proxy", ROOT / "sandbox/runtime.py")
rt = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rt)


@pytest.fixture(autouse=True)
def _records_redacted():
    """These tests are of the records as redacted: the setting redact_activity on (it is off by default; the tests of
    the default are in test_redact_activity.py)."""
    rt.set_activity_redaction(True)
    yield
    rt.set_activity_redaction(False)


pytestmark = pytest.mark.skipif(not shutil.which("openssl") or not shutil.which("git"),
                                reason="needs openssl and git")
TOKEN = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_GET(self):
        body = json.dumps({"path": self.path, "access_token": "server-secret", "note": "hello"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Set-Cookie", "session=abc")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if "chunked" in self.headers.get("Transfer-Encoding", ""):
            data = b""
            while True:
                size = int(self.rfile.readline().split(b";")[0], 16)
                if not size:
                    self.rfile.readline()
                    break
                data += self.rfile.read(size)
                self.rfile.readline()
        else:
            data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        body = b"echo:" + data
        self.send_response(201)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class GitHandler(http.server.BaseHTTPRequestHandler):
    """Smart HTTP through `git http-backend`."""
    protocol_version = "HTTP/1.0"
    root = None

    def log_message(self, *args):
        pass

    def handle_git(self):
        path, _, query = self.path.partition("?")
        length = int(self.headers.get("Content-Length") or 0)
        data = self.rfile.read(length) if length else b""
        if not length and "chunked" in self.headers.get("Transfer-Encoding", ""):
            while True:
                size = int(self.rfile.readline().split(b";")[0], 16)
                if not size:
                    self.rfile.readline()
                    break
                data += self.rfile.read(size)
                self.rfile.readline()
        env = {"PATH": os.environ["PATH"], "GIT_PROJECT_ROOT": str(self.root), "GIT_HTTP_EXPORT_ALL": "1",
               "REQUEST_METHOD": self.command, "PATH_INFO": path, "QUERY_STRING": query,
               "CONTENT_TYPE": self.headers.get("Content-Type", ""), "CONTENT_LENGTH": str(len(data)),
               "REMOTE_USER": "tester", "REMOTE_ADDR": "127.0.0.1",
               "HTTP_CONTENT_ENCODING": self.headers.get("Content-Encoding", ""),
               "GIT_PROTOCOL": self.headers.get("Git-Protocol", "")}
        result = subprocess.run(["git", "http-backend"], input=data, env=env, capture_output=True)
        head, _, body = result.stdout.partition(b"\r\n\r\n")
        status = 200
        headers = []
        for line in head.split(b"\r\n"):
            name, _, value = line.decode().partition(":")
            if name.lower() == "status":
                status = int(value.split()[0])
            elif name:
                headers.append((name, value.strip()))
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = handle_git


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


# What a test started and left: the upstream servers (serve), the proxies' servers with their listeners, and the
# log descriptors of the proxies made without a Proxy - ended after each test (stop_what_tests_left). A test that
# left them ran its threads and held its sockets for the rest of the process: in one run with the files after it,
# hundreds of threads and descriptors (the flake of test_take_relays, 2026-11-22).
LEFT = {"servers": [], "proxies": [], "fds": []}


@pytest.fixture(autouse=True)
def stop_what_tests_left():
    yield
    while LEFT["servers"]:
        server = LEFT["servers"].pop()
        with contextlib.suppress(OSError):
            server.shutdown()
            server.server_close()
    while LEFT["proxies"]:
        proxy, listeners = LEFT["proxies"].pop()
        proxy.close(listeners)
        for listener in listeners:
            with contextlib.suppress(OSError):
                listener.close()
    while LEFT["fds"]:
        with contextlib.suppress(OSError):
            os.close(LEFT["fds"].pop())


def serve(handler, context=None):
    server = Server(("127.0.0.1", 0), handler)
    if context:
        server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    LEFT["servers"].append(server)
    return server


def log_fd(path):
    """A proxy's log, open for appending; closed after the test."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    LEFT["fds"].append(fd)
    return fd


@pytest.fixture
def pki(tmp_path):
    """A session CA (the proxy's) and an upstream CA with a certificate for example.test."""
    session, upstream = tmp_path / "session-run", tmp_path / "upstream-run"
    rt.create_ca(session, tmp_path / "session-ca", bundles=())
    rt.create_ca(upstream, tmp_path / "upstream-ca", bundles=())
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(str(rt.server_certificate(upstream, "example.test")), str(upstream / "leaf.key"))
    trust_upstream = ssl.create_default_context(cafile=str(upstream / "ca.pem"))
    return {"run": session, "ca": tmp_path / "session-ca" / "ca.pem", "server": server, "upstream": trust_upstream}


def complete_records(text):
    """The records of a log the proxy may be writing right now: only its finished lines (0.2.82's CI: the line being
    written, read half, was "Unterminated string")."""
    return [json.loads(line) for line in text.split("\n")[:-1] if line.strip()]


def test_a_line_still_being_written_is_not_read_yet():
    assert complete_records('{"a": 1}\n{"b": "hal') == [{"a": 1}]
    assert complete_records('{"a": 1}\n{"b": 2}\n') == [{"a": 1}, {"b": 2}]
    assert complete_records("") == []


class Proxy:
    def __init__(self, tmp_path, pki, destination_port, config=None, checker=None):
        self.log = tmp_path / "connections.jsonl"
        self.fd = os.open(self.log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        config = {"body_limit": 65536, "allow": {"loopback": [destination_port]}, **(config or {})}
        self.server = rt.ProxyServer(config, self.fd, checker, run_dir=pki["run"],
                                     destination=lambda sock: ("127.0.0.1", destination_port),
                                     upstream=pki["upstream"])
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen()
        self.port = self.listener.getsockname()[1]
        self.server.serve([self.listener])
        LEFT["proxies"].append((self.server, [self.listener]))

    def records(self, wait=2.0, until=None):
        """The log's records once there is one (or one matching UNTIL), at most WAIT seconds later."""
        deadline = time.monotonic() + wait
        while True:
            found = complete_records(self.log.read_text())
            if (found if until is None else any(until(r) for r in found)) or time.monotonic() > deadline:
                return found
            time.sleep(0.05)

    def close(self):
        self.server.close([self.listener])
        self.listener.close()
        os.close(self.fd)


def https_request(port, ca, request, name="example.test"):
    context = ssl.create_default_context(cafile=str(ca))
    with socket.create_connection(("127.0.0.1", port)) as raw, context.wrap_socket(raw, server_hostname=name) as tls:
        tls.sendall(request)
        data = b""
        while True:
            chunk = tls.recv(65536)
            if not chunk:
                break
            data += chunk
        return data


def test_https_is_opened_logged_and_redacted(tmp_path, pki):
    upstream = serve(Handler, pki["server"])
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        answer = https_request(proxy.port, pki["ca"],
                               b"GET /v1/items?api_key=abc123&q=x HTTP/1.1\r\nHost: example.test\r\n"
                               b"Authorization: Bearer secret-token-value\r\nConnection: close\r\n\r\n")
        assert answer.startswith(b"HTTP/1.1 200") and b"server-secret" in answer
        record = next(r for r in proxy.records(until=lambda r: r.get("event") == "http") if r.get("event") == "http")
        assert record["url"] == "https://example.test/v1/items?api_key=[redacted]&q=x"
        assert record["status"] == 200 and record["method"] == "GET"
        assert ["Authorization", "[redacted]"] in record["request"]["headers"]
        assert ["Set-Cookie", "[redacted]"] in record["response"]["headers"]
        body = record["response"]["body"]
        assert '"access_token": "[redacted]"' in body["text"] and '"note": "hello"' in body["text"]
        assert "server-secret" not in proxy.log.read_text() and "secret-token-value" not in proxy.log.read_text()
    finally:
        proxy.close()
        upstream.shutdown()


def test_chunked_post_keep_alive_and_truncation(tmp_path, pki):
    upstream = serve(Handler, pki["server"])
    proxy = Proxy(tmp_path, pki, upstream.server_address[1], {"body_limit": 8})
    try:
        chunked = b"5\r\nhello\r\n6\r\n world\r\n0\r\n\r\n"
        answer = https_request(proxy.port, pki["ca"],
                               b"POST /a HTTP/1.1\r\nHost: example.test\r\nTransfer-Encoding: chunked\r\n\r\n" + chunked
                               + b"GET /b HTTP/1.1\r\nHost: example.test\r\nConnection: close\r\n\r\n")
        assert b"echo:hello world" in answer and b'"path": "/b"' in answer
        records = [r for r in proxy.records() if r.get("event") == "http"]
        deadline = time.monotonic() + 2
        while len(records) < 2 and time.monotonic() < deadline:
            time.sleep(0.05)
            records = [r for r in proxy.records() if r.get("event") == "http"]
        post = records[0]
        assert post["status"] == 201
        assert post["request"]["body"] == {"size": 11, "truncated": True, "text": "hello wo"}
        assert records[1]["url"] == "https://example.test/b"
    finally:
        proxy.close()
        upstream.shutdown()


def test_program_rejecting_the_session_ca_is_logged_with_a_hint(tmp_path, pki):
    upstream = serve(Handler, pki["server"])
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        with pytest.raises(ssl.SSLError):
            # Trusts only the real server's CA, like a program with pinned or built-in roots.
            https_request(proxy.port, tmp_path / "upstream-ca" / "ca.pem", b"GET / HTTP/1.1\r\n\r\n")
        record = next(r for r in proxy.records(until=lambda r: r.get("event") == "tls-refused") if r.get("event") == "tls-refused")
        assert record["host"] == "example.test" and "--no-inspect example.test" in record["hint"]
    finally:
        proxy.close()
        upstream.shutdown()


def test_a_program_that_goes_away_mid_handshake_did_not_refuse_the_session_ca(tmp_path, pki):
    """A short command (`claude plugin install`) that ends with a request of its own still in its TLS handshake:
    the connection is reset without an alert. Logged as abandoned, with no advice to stop inspecting the host."""
    upstream = serve(Handler, pki["server"])
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        client = ssl.create_default_context(cafile=str(pki["ca"])).wrap_bio(incoming, outgoing,
                                                                             server_hostname="example.test")
        with pytest.raises(ssl.SSLWantReadError):
            client.do_handshake()
        hello = outgoing.read()
        raw = socket.create_connection(("127.0.0.1", proxy.port))
        raw.sendall(hello)
        raw.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        raw.close()  # a reset, no alert
        record = next(r for r in proxy.records(until=lambda r: r.get("event") == "tls-refused")
                      if r.get("event") == "tls-refused")
        assert record["host"] == "example.test" and record.get("abandoned") is True
        assert "--no-inspect" not in record["hint"] and "closed the connection" in record["hint"]
    finally:
        proxy.close()
        upstream.shutdown()


def test_handshake_abandoned_tells_a_reset_from_an_alert():
    from ssl import SSLError, SSLEOFError
    assert rt.handshake_abandoned(ConnectionResetError(104, "Connection reset by peer"))
    assert rt.handshake_abandoned(SSLEOFError(8, "EOF occurred in violation of protocol"))
    assert rt.handshake_abandoned(SSLError("TLS/SSL connection has been closed (EOF)"))
    assert not rt.handshake_abandoned(SSLError(1, "[SSL: TLSV1_ALERT_UNKNOWN_CA] tlsv1 alert unknown ca"))
    assert not rt.handshake_abandoned(SSLError(1, "[SSL: SSLV3_ALERT_BAD_CERTIFICATE] sslv3 alert bad certificate"))
    assert not rt.handshake_abandoned(ValueError("x"))


def test_no_inspect_passes_tls_through_unopened(tmp_path, pki):
    upstream = serve(Handler, pki["server"])
    proxy = Proxy(tmp_path, pki, upstream.server_address[1], {"no_inspect": ["*.test"]})
    try:
        answer = https_request(proxy.port, tmp_path / "upstream-ca" / "ca.pem",
                               b"GET / HTTP/1.1\r\nHost: example.test\r\nConnection: close\r\n\r\n")
        assert answer.startswith(b"HTTP/1.1 200")
        record = proxy.records()[0]
        assert record["event"] == "tls-passthrough" and record["host"] == "example.test"
        assert record["bytes_in"] > 0 and "request" not in record
    finally:
        proxy.close()
        upstream.shutdown()


def test_untrusted_server_certificate_is_refused(tmp_path, pki):
    upstream = serve(Handler, pki["server"])
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    proxy.server.upstream = ssl.create_default_context(cafile=str(pki["ca"]))  # not the server's CA
    try:
        with pytest.raises((ssl.SSLError, ConnectionError, OSError)):
            https_request(proxy.port, pki["ca"], b"GET / HTTP/1.1\r\n\r\n")
        record = next(r for r in proxy.records(until=lambda r: r.get("event") == "tls-upstream-failed") if r.get("event") == "tls-upstream-failed")
        assert "--no-inspect example.test" in record["hint"]
    finally:
        proxy.close()
        upstream.shutdown()


def test_denied_destination_and_ssh(tmp_path, pki):
    proxy = Proxy(tmp_path, pki, 9, {"allow": {}, "ssh": {"block": True, "allowed": [], "public_git": []}})
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.settimeout(5)
            try:
                assert client.recv(10) == b""
            except ConnectionResetError:
                pass
        assert proxy.records()[0]["event"] == "denied"
        proxy.server.config["allow"] = {"loopback": [9]}
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.sendall(b"SSH-2.0-OpenSSH_9.9\r\n")
            client.settimeout(5)
            try:
                assert client.recv(10) == b""
            except ConnectionResetError:
                pass  # closed with the banner unread
        record = proxy.records()[-1]
        deadline = time.monotonic() + 2
        while record.get("protocol") != "ssh" and time.monotonic() < deadline:
            time.sleep(0.05)
            record = proxy.records()[-1]
        assert record["event"] == "denied" and record["protocol"] == "ssh" and "HTTPS" in record["reason"]
    finally:
        proxy.close()


def test_other_tcp_is_relayed_and_counted(tmp_path, pki):
    echo = socket.socket()
    echo.bind(("127.0.0.1", 0))
    echo.listen()

    def run():
        connection, _ = echo.accept()
        with connection:
            connection.sendall(b"220 ready\r\n")  # a server-first protocol
            connection.sendall(connection.recv(100).upper())
    threading.Thread(target=run, daemon=True).start()
    proxy = Proxy(tmp_path, pki, echo.getsockname()[1])
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.settimeout(10)
            data = b""
            while b"\r\n" not in data:
                data += client.recv(100)
            assert data == b"220 ready\r\n"
            client.sendall(b"quit")
            assert client.recv(100) == b"QUIT"
        record = proxy.records(wait=5)[0]
        assert record["event"] == "tcp" and record["bytes_out"] == 4 and record["bytes_in"] == 15
    finally:
        proxy.close()
        echo.close()


class GreetingFirst(socketserver.BaseRequestHandler):
    """A server that speaks before any request (a banner, or an "answer" nobody asked for), then notes what it gets."""
    seen = []

    def handle(self):
        self.request.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
        data = b""
        self.request.settimeout(3)
        with contextlib.suppress(OSError):
            while True:
                chunk = self.request.recv(65536)
                if not chunk:
                    break
                data += chunk
        type(self).seen.append(data)


def complete_answer(answer):
    """ANSWER holds a whole HTTP answer with its Content-Length."""
    head, found, body = answer.partition(b"\r\n\r\n")
    lengths = [line.split(b":", 1)[1] for line in head.split(b"\r\n") if line.lower().startswith(b"content-length:")]
    return bool(found and lengths) and len(body) >= int(lengths[0])


@pytest.mark.parametrize("safety", ["on", "off"])
@pytest.mark.parametrize("tls,port", [(True, 443), (False, 80)], ids=["https", "http"])
def test_a_server_speaking_first_on_an_http_port_follows_parse_safety(tmp_path, pki, tls, port, safety):
    """On 80 and 443 only HTTP the proxy reads goes (another protocol is refused: it would hide HTTP from the checks). A
    server that spoke first there made the connection "a server-first protocol", relayed unread: the agent's request
    after it - a canary token in it, a second Host, a push - passed the secret guard, the canaries, the rules, parse
    safety and the push check (CI of 0.2.84, 3.9: a target answering at once got a request with two Host headers through
    under parse safety on). Parse safety on (the default): refused, and said - nothing of the request reaches the server;
    off (parse-safety@HOST=off, the pentest profiles "everything"): relayed raw, byte for byte, logged as "raw" with the
    setting that decided."""
    GreetingFirst.seen = []
    target = serve(GreetingFirst, pki["server"] if tls else None)
    canary = "AKIAQQCANARYTOKEN0001"
    switch = f"parse-safety@{'example.test' if tls else '127.0.0.1'}"
    proxy = Proxy(tmp_path, pki, port, {"canary": {"forms": [[canary, "aws-canary", "plain"]], "names": [], "block": True},
                                        "decide": {switch: safety}})
    proxy.server.connect = lambda where, timeout=None: socket.create_connection(("127.0.0.1", target.server_address[1]),
                                                                                timeout)
    data = f"GET /?k={canary} HTTP/1.1\r\nHost: example.test\r\nHost: evil.example\r\nConnection: close\r\n\r\n".encode()
    with socket.create_connection(("127.0.0.1", proxy.port), timeout=20) as raw:
        client = ssl.create_default_context(cafile=str(pki["ca"])).wrap_socket(raw, server_hostname="example.test") \
            if tls else raw
        time.sleep(1.5)  # (the server's first bytes are there before the request: past the proxy's peek of the client)
        with contextlib.suppress(OSError):
            client.sendall(data)
        client.settimeout(10)
        answer = b""
        with contextlib.suppress(OSError):
            while not complete_answer(answer):  # (then the client closes: a raw relay ends with it)
                chunk = client.recv(65536)
                if not chunk:
                    break
                answer += chunk
        client.close()  # (the TLS socket holds the connection: closing RAW alone would not end it)
    deadline = time.monotonic() + 5
    while not GreetingFirst.seen and time.monotonic() < deadline:
        time.sleep(0.05)
    logged = proxy.records(wait=5, until=lambda r: r.get("event") in ("denied", "raw"))
    if safety == "on":
        assert answer.startswith(b"HTTP/1.1 502") and b"sandbox-ai: refused: " in answer and b"spoke" in answer \
            and f"{switch}=off".encode() in answer, answer[:400]
        assert GreetingFirst.seen == [b""], [len(seen) for seen in GreetingFirst.seen]
        denied = [r for r in logged if r.get("event") == "denied"]
        assert denied and "spoke" in denied[-1]["reason"], logged
        assert not [r for r in logged if r.get("event") == "raw"], logged
        return
    assert answer == b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok", answer[:300]
    assert GreetingFirst.seen == [data], [len(seen) for seen in GreetingFirst.seen]
    raw_records = [r for r in logged if r.get("event") == "raw"]
    assert raw_records and "spoke" in raw_records[0]["reason"] and raw_records[0]["decided"] == switch, logged
    assert raw_records[0]["bytes_out"] == len(data) and raw_records[0]["bytes_in"] == len(answer), raw_records
    assert not [r for r in logged if r.get("event") == "denied"], logged


# --- git push through the proxy --------------------------------------------------------------------


def git(*args, cwd=None, env=None):
    # Without the caller's Git settings: inside a sandbox, core.hooksPath (GIT_CONFIG_*) runs the sandbox's own
    # pre-push check, which would refuse the test's pushes before they reach the proxy under test.
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          env={**clean, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                               "GIT_TERMINAL_PROMPT": "0", **(env or {})})


@pytest.fixture
def git_setup(tmp_path, pki):
    root = tmp_path / "server"
    (root / "repo.git").mkdir(parents=True)
    git("init", "--bare", "-q", str(root / "repo.git"))
    git("config", "http.receivepack", "true", cwd=root / "repo.git")
    GitHandler.root = root
    upstream = serve(type("H", (GitHandler,), {"root": root}))
    work = tmp_path / "work"
    work.mkdir()
    identity = ["-c", "user.name=Tester", "-c", "user.email=tester@example.org"]
    git("init", "-q", "-b", "main", cwd=work)
    (work / "README.md").write_text("hello\n")
    git("add", ".", cwd=work)
    git(*identity, "commit", "-q", "-m", "first", cwd=work)
    rules = {"pattern": [{"id": "example-warning", "regex": "WARN-ME", "severity": "warn", "reason": "a test warning"}],
             "allow": []}
    (tmp_path / "push.json").write_text(json.dumps({"mode": "always", "own_hosts": [],
                                                     "workspaces": [{"path": str(work), "rules": rules}]}))
    checker = subprocess.Popen([sys.executable, "-I", str(ROOT / "sandbox/privacy.py"), "serve",
                                str(tmp_path / "push.json")], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1], {"push_check": True}, checker=checker)
    url = f"http://127.0.0.1:{proxy.port}/repo.git"
    yield {"work": work, "url": url, "proxy": proxy, "identity": identity, "server": root / "repo.git"}
    proxy.close()
    upstream.shutdown()
    checker.stdin.close()
    checker.wait(5)


def test_clean_push_goes_through(git_setup):
    g = git_setup
    pushed = git("push", g["url"], "main", cwd=g["work"])
    assert pushed.returncode == 0, pushed.stderr
    assert git("rev-parse", "main", cwd=g["server"]).stdout.strip() == git("rev-parse", "main", cwd=g["work"]).stdout.strip()
    pushes = [r["push"] for r in g["proxy"].records() if r.get("push")]
    assert pushes and pushes[-1]["ok"] and pushes[-1]["refs"] == ["refs/heads/main"]


def test_push_with_a_secret_is_refused_even_without_hooks(git_setup):
    g = git_setup
    assert git("push", g["url"], "main", cwd=g["work"]).returncode == 0
    (g["work"] / "config.py").write_text(f"TOKEN = '{TOKEN}'\n")
    git("add", ".", cwd=g["work"])
    git(*g["identity"], "commit", "-q", "-m", "add config", cwd=g["work"])
    before = git("rev-parse", "main", cwd=g["server"]).stdout.strip()
    pushed = git("-c", "core.hooksPath=/dev/null", "push", "--no-verify", g["url"], "main", cwd=g["work"])
    assert pushed.returncode != 0
    assert "sandbox-ai" in pushed.stderr and "config.py" in pushed.stderr
    assert "refused by the sandbox-ai privacy check" in pushed.stderr
    assert git("rev-parse", "main", cwd=g["server"]).stdout.strip() == before
    # Only the new commit was checked: the advertised one was known to the server already.
    refused = [r for r in g["proxy"].records() if r.get("push") and not r["push"]["ok"]]
    assert refused and TOKEN not in g["proxy"].log.read_text()


def test_push_from_outside_the_workspaces_is_refused(git_setup, tmp_path):
    g = git_setup
    other = tmp_path / "elsewhere"
    other.mkdir()
    git("init", "-q", "-b", "main", cwd=other)
    (other / "x").write_text("x\n")
    git("add", ".", cwd=other)
    git(*g["identity"], "commit", "-q", "-m", "x", cwd=other)
    pushed = git("push", g["url"], "main:side", cwd=other)
    assert pushed.returncode != 0 and "in no workspace" in pushed.stderr
    assert git("rev-parse", "--verify", "-q", "side", cwd=g["server"]).returncode != 0


def test_large_push_with_expect_continue(git_setup):
    g = git_setup
    (g["work"] / "big.bin").write_bytes(b"\0" + os.urandom(3 << 20))  # binary: its start shows that
    git("add", ".", cwd=g["work"])
    git(*g["identity"], "commit", "-q", "-m", "big", cwd=g["work"])
    pushed = git("-c", "http.postBuffer=65536", "push", g["url"], "main", cwd=g["work"])
    assert pushed.returncode == 0, pushed.stderr
    assert git("rev-parse", "main", cwd=g["server"]).stdout.strip() == git("rev-parse", "main", cwd=g["work"]).stdout.strip()


def test_https_push_to_a_public_host_is_checked(tmp_path, pki):
    """Through the opened TLS, with the default mode, to a host that counts as public."""
    root = tmp_path / "server"
    (root / "repo.git").mkdir(parents=True)
    git("init", "--bare", "-q", str(root / "repo.git"))
    git("config", "http.receivepack", "true", cwd=root / "repo.git")
    # .test is a private suffix; a name like this one counts as a public Git server.
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(str(rt.server_certificate(tmp_path / "upstream-run", "git.example.org")),
                           str(tmp_path / "upstream-run" / "leaf.key"))
    upstream = serve(type("H", (GitHandler,), {"root": root}), server)
    work = tmp_path / "work"
    work.mkdir()
    identity = ["-c", "user.name=Tester", "-c", "user.email=tester@example.org"]
    git("init", "-q", "-b", "main", cwd=work)
    (work / "notes.txt").write_text(f"token {TOKEN}\n")
    git("add", ".", cwd=work)
    git(*identity, "commit", "-q", "-m", "notes", cwd=work)
    (tmp_path / "push.json").write_text(json.dumps({"mode": "public", "own_hosts": [], "workspaces": [
        {"path": str(work), "rules": {"pattern": [], "allow": []}}]}))
    checker = subprocess.Popen([sys.executable, "-I", str(ROOT / "sandbox/privacy.py"), "serve",
                                str(tmp_path / "push.json")], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1], {"push_check": True}, checker=checker)
    try:
        url = f"https://git.example.org:{proxy.port}/repo.git"
        pushed = git("-c", f"http.curloptResolve=git.example.org:{proxy.port}:127.0.0.1", "push", url, "main",
                     cwd=work, env={"GIT_SSL_CAINFO": str(pki["ca"])})
        assert pushed.returncode != 0 and "notes.txt" in pushed.stderr, pushed.stderr
        assert git("rev-parse", "--verify", "-q", "main", cwd=root / "repo.git").returncode != 0
        record = next(r for r in proxy.records(until=lambda r: r.get("push")) if r.get("push"))
        assert record["url"].startswith("https://git.example.org:") and not record["push"]["ok"]
    finally:
        proxy.close()
        upstream.shutdown()
        checker.stdin.close()
        checker.wait(5)


# --- ways around the proxy, closed -----------------------------------------------------------------


def raw_tls(port, ca, name, delay_hello=0.0, request=b"GET / HTTP/1.1\r\nHost: example.test\r\nConnection: close\r\n\r\n"):
    """A TLS client over a plain socket that can hold back its ClientHello."""
    context = ssl.create_default_context(cafile=str(ca))
    incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
    tls = context.wrap_bio(incoming, outgoing, server_hostname=name)
    sock = socket.create_connection(("127.0.0.1", port))
    sock.settimeout(10)
    time.sleep(delay_hello)
    while True:
        try:
            tls.do_handshake()
            break
        except ssl.SSLWantReadError:
            sock.sendall(outgoing.read())
            data = sock.recv(65536)
            if not data:
                raise ConnectionError("closed during the handshake")
            incoming.write(data)
    tls.write(request)
    sock.sendall(outgoing.read())
    answer = b""
    while True:
        try:
            answer += tls.read(65536)
        except ssl.SSLWantReadError:
            data = sock.recv(65536)
            if not data:
                break
            incoming.write(data)
        except (ssl.SSLZeroReturnError, ssl.SSLEOFError):
            break
    sock.close()
    return answer


def test_a_late_client_hello_is_still_opened(tmp_path, pki):
    upstream = serve(Handler, pki["server"])
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        answer = raw_tls(proxy.port, pki["ca"], "example.test", delay_hello=1.5)
        assert answer.startswith(b"HTTP/1.1 200")
        assert any(r.get("event") == "http" for r in proxy.records(until=lambda r: r.get("event") == "http"))
    finally:
        proxy.close()
        upstream.shutdown()


def test_an_incomplete_client_hello_is_refused(tmp_path, pki):
    upstream = serve(Handler, pki["server"])
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.sendall(b"\x16\x03\x01\x02\x00\x01")  # a record of 512 bytes that never comes
            client.settimeout(60)  # the proxy waits 30 s for the rest
            try:
                assert client.recv(10) == b""
            except ConnectionResetError:
                pass
        record = proxy.records(wait=45)[0]
        assert record["event"] == "denied" and "incomplete" in record["reason"]
    finally:
        proxy.close()
        upstream.shutdown()


def test_no_inspect_name_must_belong_to_the_address(tmp_path, pki):
    """An exempted name on a connection to some other server would carry anything unopened."""
    upstream = serve(Handler, pki["server"])  # serves example.test only
    proxy = Proxy(tmp_path, pki, upstream.server_address[1], {"no_inspect": ["exempt.example.org"]})
    try:
        with pytest.raises((ssl.SSLError, ConnectionError, OSError)):
            raw_tls(proxy.port, tmp_path / "upstream-ca" / "ca.pem", "exempt.example.org")
        record = proxy.records()[0]
        assert record["event"] == "denied" and "is not a server of exempt.example.org" in record["reason"]
    finally:
        proxy.close()
        upstream.shutdown()


@pytest.mark.parametrize("head", [
    b"POST / HTTP/1.1\r\nHost: example.test\r\nContent-Length: 5\r\nTransfer-Encoding: chunked\r\n\r\n",
    b"POST / HTTP/1.1\r\nHost: example.test\r\nTransfer-Encoding: xchunked\r\n\r\n",
    b"POST / HTTP/1.1\r\nHost: example.test\r\nContent-Length: 5\r\nContent-Length: 6\r\n\r\n",
    b"POST / HTTP/1.1\r\nHost: example.test\nContent-Length: 5\r\n\r\n",
    b"CONNECT github.com:443 HTTP/1.1\r\nHost: github.com:443\r\n\r\n",
], ids=["cl-and-te", "odd-te", "two-lengths", "bare-lf", "connect"])
def test_ambiguous_requests_and_tunnels_never_reach_the_server(tmp_path, pki, head):
    seen = []

    class Recording(Handler):
        def handle_one_request(self):
            seen.append(self.raw_requestline)
            return super().handle_one_request()
    upstream = serve(Recording)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.sendall(head + b"hello")
            client.settimeout(10)
            answer = b""
            with contextlib.suppress(ConnectionResetError):
                while chunk := client.recv(1000):
                    answer += chunk
        assert seen == [] or seen == [b""], seen
        # (a proxy request: proxy-requests, default deny; ambiguous framing: a 400 that says why - pentest check 2026-12-17)
        assert answer.startswith((b"HTTP/1.1 405", b"HTTP/1.1 403")) or (
            answer.startswith(b"HTTP/1.1 400") and b"\r\n\r\nsandbox-ai: refused: " in answer), answer
        assert any(r.get("event") in ("error", "denied") for r in proxy.records())
    finally:
        proxy.close()
        upstream.shutdown()


OBFUSCATED_FRAMING = [
    b"Transfer-Encoding: \x0bchunked", b"Transfer-Encoding: \xa0chunked", b"Transfer-Encoding: chunked\x0c",
    b"Transfer-Encoding:\x0bchunked", b"Transfer-Encoding: chunked\x1f", b"Transfer-Encoding: \x85chunked",
    b"Content-Length: \x0b5", b"Content-Length: 5\x1f", b"Content-Length: \xa05", b"Content-Length: 5\x00",
    b"Content-Length: 5\x7f", b"Transfer\x7f-Encoding: chunked", b"Content-Length\x0b: 5",
]


@pytest.mark.parametrize("field", OBFUSCATED_FRAMING)
def test_a_framing_header_a_server_may_read_differently_is_refused_not_read_leniently(field):
    """Review 0.2.77 f: Python's strip() takes \x0b, \x0c, \x1c-\x1f, \x85 and \xa0 off a header value, so "Transfer-Encoding:
    \x0bchunked" was chunked for the proxy - and, forwarded as it came, no framing at all for a server that does not
    take the byte for a space: the rest of the body is the next request there (the classic obfuscated Transfer-Encoding).
    Control characters in a header are refused as bare CR, LF and NUL are; only space and tab trim a value."""
    head = b"POST / HTTP/1.1\r\nHost: example.test\r\n" + field + b"\r\n\r\n"
    with pytest.raises(ValueError):
        line, headers = rt.parse_head(head, strict=True)
        rt.request_framing(headers, line)


def test_header_values_keep_what_is_legitimate():
    """No false positive: a space or tab trims, a value may carry bytes above 0x7f (a cookie in UTF-8, a filename)."""
    head = (b"POST /a HTTP/1.1\r\nHost: example.test\r\nTransfer-Encoding: \t chunked \t\r\n"
            b"Cookie: n=\xc3\xa9; m=\xc2\xa0\r\nX-Tab: a\tb\r\n\r\n")
    line, headers = rt.parse_head(head, strict=True)
    assert rt.request_framing(headers, line) == ("chunked",)
    assert dict(headers)["X-Tab"] == "a\tb"


@pytest.mark.parametrize("field", [b"Transfer-Encoding: \x0bchunked", b"Content-Length: \xa05"])
def test_an_obfuscated_framing_header_never_reaches_the_server(tmp_path, pki, field):
    got = []

    def recorder():
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        threading.Thread(target=lambda: [got.append(listener.accept()[0].recv(65536)) for _ in range(1)],
                         daemon=True).start()
        return listener
    listener = recorder()
    proxy = Proxy(tmp_path, pki, listener.getsockname()[1])
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.sendall(b"POST / HTTP/1.1\r\nHost: example.test\r\n" + field + b"\r\n\r\n"
                           b"5\r\nhello\r\n0\r\n\r\nGET /smuggled HTTP/1.1\r\nHost: example.test\r\n\r\n")
            client.settimeout(10)
            with contextlib.suppress(OSError):
                while client.recv(1000):
                    pass
        time.sleep(0.3)
        assert got in ([], [b""]), got
        assert any(r.get("event") in ("error", "denied") for r in proxy.records())
    finally:
        proxy.close()
        socket_guard.close_listener(listener)


def test_an_ssh_server_speaking_first_is_refused(tmp_path, pki):
    """SSH on another port, with the client waiting for the server's banner (as on ssh.github.com:443)."""
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()

    def run():
        connection, _ = server.accept()
        with connection:
            connection.sendall(b"SSH-2.0-OpenSSH_9.9\r\n")
            with contextlib.suppress(OSError):
                connection.recv(100)
    threading.Thread(target=run, daemon=True).start()
    proxy = Proxy(tmp_path, pki, server.getsockname()[1], {"ssh": {"block": True, "allowed": [], "public_git": []}})
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.settimeout(10)
            with contextlib.suppress(ConnectionResetError):
                assert client.recv(100) == b""
        record = proxy.records(wait=5)[0]
        assert record["event"] == "denied" and record["protocol"] == "ssh"
    finally:
        proxy.close()
        server.close()


def test_a_disguised_push_path_is_still_checked(git_setup):
    g = git_setup
    (g["work"] / "config.py").write_text(f"TOKEN = '{TOKEN}'\n")
    git("add", ".", cwd=g["work"])
    git(*g["identity"], "commit", "-q", "-m", "secret", cwd=g["work"])
    url = g["url"].replace("/repo.git", "//repo.git")
    pushed = git("push", url, "main", cwd=g["work"])
    assert pushed.returncode != 0 and "config.py" in pushed.stderr



def test_pieces_of_a_request_or_banner_are_waited_for(tmp_path, pki):
    """A method or an SSH banner sent byte by byte is classified once complete, not relayed blindly."""
    upstream = serve(Handler)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1], {"ssh": {"block": True, "allowed": [], "public_git": []}})
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            for piece in (b"PO", b"ST /x HTTP/1.1\r\nHost: a\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"):
                client.sendall(piece)
                time.sleep(0.3)
            client.settimeout(10)
            assert client.recv(100).startswith(b"HTTP/1.1 201")
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.sendall(b"S")
            time.sleep(0.3)
            client.sendall(b"SH-2.0-x\r\n")
            client.settimeout(10)
            with contextlib.suppress(ConnectionResetError):
                assert client.recv(100) == b""
        events = [(r.get("event"), r.get("protocol")) for r in proxy.records(wait=5)]
        deadline = time.monotonic() + 5
        while len(events) < 2 and time.monotonic() < deadline:
            time.sleep(0.1)
            events = [(r.get("event"), r.get("protocol")) for r in proxy.records()]
        assert ("http", None) in events and ("denied", "ssh") in events
    finally:
        proxy.close()
        upstream.shutdown()


@pytest.mark.parametrize("piece", [b"PO", b""], ids=["split-method", "late-request"])
def test_https_request_in_pieces_or_late_is_still_parsed(tmp_path, pki, piece):
    upstream = serve(Handler, pki["server"])
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        context = ssl.create_default_context(cafile=str(pki["ca"]))
        with socket.create_connection(("127.0.0.1", proxy.port)) as raw, \
                context.wrap_socket(raw, server_hostname="example.test") as tls:
            if piece:
                tls.sendall(piece)
            time.sleep(1.0 if piece else 6.0)
            tls.sendall(b"ST /x HTTP/1.1\r\nHost: example.test\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
                        if piece else b"GET /late HTTP/1.1\r\nHost: example.test\r\nConnection: close\r\n\r\n")
            tls.settimeout(10)
            assert tls.recv(100).startswith(b"HTTP/1.1 20")
        assert any(r.get("event") == "http" for r in proxy.records(until=lambda r: r.get("event") == "http"))
    finally:
        proxy.close()
        upstream.shutdown()


def test_absolute_urls_are_refused(tmp_path, pki):
    upstream = serve(Handler)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.sendall(b"POST http://intranet/repo.git/git-receive-pack HTTP/1.1\r\nHost: x\r\nContent-Length: 0\r\n\r\n")
            client.settimeout(10)
            assert client.recv(100).startswith(b"HTTP/1.1 403")
    finally:
        proxy.close()
        upstream.shutdown()


def test_empty_lines_before_a_request_do_not_hide_it(tmp_path, pki, monkeypatch):
    """Servers skip empty lines before a request line; so does the proxy, which then reads the request."""
    upstream = serve(Handler)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.sendall(b"\r\n\r\nGET /after-blank HTTP/1.1\r\nHost: a\r\nConnection: close\r\n\r\n")
            client.settimeout(10)
            assert client.recv(100).startswith(b"HTTP/1.1 200")
        found = proxy.records(wait=10, until=lambda r: r.get("event") == "http")
        assert any(r.get("event") == "http" for r in found), json.dumps(found)
        record = next(r for r in found if r.get("event") == "http")
        assert record["url"].endswith("/after-blank")
        # Anything else on an HTTP port is refused rather than passed through unread.
        monkeypatch.setattr(rt, "HTTP_PORTS", (upstream.server_address[1],))
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.sendall(b"\x80\x2e\x01\x03\x01 something that is no HTTP")
            client.settimeout(10)
            with contextlib.suppress(ConnectionResetError):
                assert client.recv(100) == b""
        refused = lambda r: r.get("reason", "").startswith("neither HTTP nor TLS")  # noqa: E731
        assert any(refused(r) for r in proxy.records(wait=10, until=refused))
    finally:
        proxy.close()
        upstream.shutdown()


def test_push_after_empty_lines_is_checked(git_setup, monkeypatch):
    g = git_setup
    (g["work"] / "config.py").write_text(f"TOKEN = '{TOKEN}'\n")
    git("add", ".", cwd=g["work"])
    git(*g["identity"], "commit", "-q", "-m", "secret", cwd=g["work"])
    real = rt.Stream.head
    # Make every request of git start with empty lines, as a hostile client would.
    pushes = []

    def spy(self):
        head = real(self)
        if head and b"git-receive-pack" in head:
            pushes.append(head)
        return head
    monkeypatch.setattr(rt.Stream, "head", spy)
    pushed = git("push", g["url"], "main", cwd=g["work"])
    assert pushed.returncode != 0 and "config.py" in pushed.stderr


# --- approvals in the proxy -------------------------------------------------------------------------


class Asker:
    """Stands in for the supervisor: records questions; ALLOW adds the destination to the allow-list."""

    def __init__(self, proxy_config, allow):
        self.questions, self.config, self.allowed = [], proxy_config, allow

    def __call__(self, kind, details):
        self.questions.append((kind, details))
        if self.allowed:
            self.config["allow"].setdefault("loopback", []).append(details.get("port"))
            return {"decision": "allow", "scope": "run", "reason": "answered"}
        return {"decision": "deny", "scope": "run", "reason": "no answer within 60 s"}


@pytest.mark.parametrize("allowed", [True, False], ids=["approved", "refused"])
def test_a_forbidden_destination_is_asked_about(tmp_path, pki, allowed):
    upstream = serve(Handler, pki["server"])
    proxy = Proxy(tmp_path, pki, upstream.server_address[1], {"allow": {"loopback": []}})
    proxy.server.asker = Asker(proxy.server.config, allowed)
    try:
        if allowed:
            assert https_request(proxy.port, pki["ca"], b"GET / HTTP/1.1\r\nHost: example.test\r\nConnection: close\r\n\r\n"
                                 ).startswith(b"HTTP/1.1 200")
        else:
            with pytest.raises((ssl.SSLError, OSError)):
                https_request(proxy.port, pki["ca"], b"GET / HTTP/1.1\r\n\r\n")
        kind, details = proxy.server.asker.questions[0]
        assert kind == "connect" and details["host"] == "example.test" and details["port"] == upstream.server_address[1]
        if not allowed:
            record = proxy.records(until=lambda r: r.get("event") == "denied")[-1]
            assert "not approved" in record["reason"] and record["approval"]["decision"] == "deny"
    finally:
        proxy.close()
        upstream.shutdown()


def test_a_push_with_warnings_is_asked_about(git_setup):
    g = git_setup
    asked = []
    g["proxy"].server.asker = lambda kind, details: asked.append((kind, details)) or {"decision": "deny", "reason": "no answer"}
    # A finding of a warn rule: the push is held for a question, refused when it is not approved.
    (g["work"] / "notes.txt").write_text("WARN-ME\n")
    git("add", ".", cwd=g["work"])
    git(*g["identity"], "commit", "-q", "-m", "notes", cwd=g["work"])
    pushed = git("push", g["url"], "main", cwd=g["work"])
    assert asked and asked[0][0] == "push" and asked[0][1]["refs"] == ["refs/heads/main"], asked
    assert pushed.returncode != 0 and "not approved" in pushed.stderr
    # Approved: the same push goes through.
    g["proxy"].server.asker = lambda kind, details: {"decision": "allow", "scope": "once", "reason": "answered"}
    assert git("push", g["url"], "main", cwd=g["work"]).returncode == 0


def test_model_usage_and_credentials_are_logged(tmp_path, pki):
    class ModelAPI(Handler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            body = (b'event: message_start\ndata: {"type":"message_start","message":{"model":"claude-opus-5-5",'
                    b'"usage":{"input_tokens":1500,"output_tokens":1}}}\n\n' + b": ping\n\n" * 20000 +
                    b'event: message_delta\ndata: {"type":"message_delta","usage":{"output_tokens":420}}\n\n')
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    upstream = serve(ModelAPI, pki["server"])
    proxy = Proxy(tmp_path, pki, upstream.server_address[1], {"response_limit": 65536})
    try:
        https_request(proxy.port, pki["ca"], b"POST /v1/messages HTTP/1.1\r\nHost: example.test\r\nx-api-key: sk-x\r\n"
                                             b"Content-Length: 2\r\nConnection: close\r\n\r\n{}")
        record = next(r for r in proxy.records(until=lambda r: r.get("event") == "http") if r.get("event") == "http")
        # The usage comes from the end of a stream far beyond the logged 64 KiB.
        assert record["model"] == {"model": "claude-opus-5-5", "usage": {"input_tokens": 1500, "output_tokens": 420}}
        assert record["credentials"] == ["x-api-key"] and record["response"]["body"]["truncated"]
    finally:
        proxy.close()
        upstream.shutdown()


def test_ssh_to_an_allowed_tcp_target_is_limited_to_its_port(tmp_path, pki):
    """--allow-tcp IP:PORT opens SSH to that port only; an address merely approved gets none."""
    proxy = Proxy(tmp_path, pki, 9, {"allow": {}, "ssh": {"block": True, "allowed": [], "public_git": [],
                                                          "allowed_tcp": [["203.0.113.5", 22]]}})
    try:
        assert proxy.server.ssh_refused("203.0.113.5", 22) is None
        assert proxy.server.ssh_refused("203.0.113.5", 2222)
        assert proxy.server.ssh_refused("198.51.100.9", 22)
    finally:
        proxy.close()


def test_no_ssh_into_a_range_with_a_public_git_host(tmp_path, pki):
    """--allow 140.82.112.0/20 with github.com pinned at 140.82.121.4: SSH to 140.82.121.35 is refused."""
    proxy = Proxy(tmp_path, pki, 9, {"allow": {}, "ssh": {"block": True, "allowed": ["140.82.112.0/20", "10.0.0.0/8"],
                                                          "public_git": ["140.82.121.4"]}})
    try:
        assert "public Git host" in proxy.server.ssh_refused("140.82.121.35", 22)
        assert proxy.server.ssh_refused("10.1.2.3", 22) is None
    finally:
        proxy.close()


class BigHandler(Handler):
    def do_GET(self):
        body = b"x" * (8 << 20)
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        with contextlib.suppress(OSError):
            self.wfile.write(body)


def test_a_client_closing_early_still_leaves_its_request_in_the_log(tmp_path, pki):
    """The request went out: a client that resets once it has the start of the answer must not erase it."""
    upstream = serve(BigHandler)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        client = socket.create_connection(("127.0.0.1", proxy.port))
        client.sendall(b"GET /big HTTP/1.1\r\nHost: a\r\n\r\n")
        client.settimeout(10)
        assert client.recv(100).startswith(b"HTTP/1.1 200")
        client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        client.close()  # reset with most of the body unsent
        is_http = lambda r: r.get("event") == "http"  # noqa: E731
        record = next(r for r in proxy.records(wait=10, until=is_http) if is_http(r))
        assert record["url"].endswith("/big") and record["method"] == "GET"
    finally:
        proxy.close()
        upstream.shutdown()


def test_allow_http_rules_limit_methods_and_paths(tmp_path, pki):
    """Once a host has --allow-http rules, only matching requests reach it; the bare address is no way around."""
    upstream = serve(Handler)
    port = upstream.server_address[1]
    rules = [{"host": "api.example", "methods": ["GET"], "path": "/repos/**", "addresses": ["127.0.0.1"]}]
    proxy = Proxy(tmp_path, pki, port, {"http_rules": rules})
    try:
        assert proxy.server.http_refused("api.example", "GET", "/repos/a/b") is None
        assert "not among the requests allowed" in proxy.server.http_refused("api.example", "POST", "/repos/a/b")
        assert proxy.server.http_refused("api.example", "GET", "/gists")
        assert proxy.server.http_refused("other.example", "POST", "/") is None  # no rules: as before
        # Plain HTTP to the pinned address: refused with a 403 the agent can read, and logged.
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.sendall(b"POST /gists HTTP/1.1\r\nHost: api.example\r\nContent-Length: 2\r\n\r\nhi")
            client.settimeout(10)
            answer = client.recv(1000)
        assert answer.startswith(b"HTTP/1.1 403") and b"--allow-http" in answer
        refused = lambda r: r.get("event") == "denied" and "--allow-http" in r.get("reason", "")  # noqa: E731
        assert any(refused(r) for r in proxy.records(wait=10, until=refused))
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.sendall(b"GET /repos/x HTTP/1.1\r\nHost: api.example\r\nConnection: close\r\n\r\n")
            client.settimeout(10)
            assert client.recv(100).startswith(b"HTTP/1.1 200")
    finally:
        proxy.close()
        upstream.shutdown()


def test_allow_http_cannot_be_bypassed(tmp_path, pki):
    """Bypasses found in review: another name of the same certificate with the API's Host header, dot segments,
    encodings, and a rule pattern whose * crossed path segments."""
    rules = [{"host": "api.example", "methods": ["POST"], "path": "/repos/myorg/*/pulls",
              "addresses": ["192.0.2.21"]}]
    proxy = Proxy(tmp_path, pki, 9, {"http_rules": rules})
    refused = proxy.server.http_refused
    try:
        assert refused("api.example", "POST", "/repos/myorg/app/pulls", "api.example") is None
        # SNI www.example (same certificate), Host api.example: the API's rules apply, and the mismatch is refused.
        assert "differs from the server name" in refused("www.example", "POST", "/gists", "api.example")
        # The connection went to the API's pinned address under another verified name: its rules apply.
        assert refused("www.example", "POST", "/gists", "www.example", address="192.0.2.21")
        # * stays within one segment.
        assert refused("api.example", "POST", "/repos/myorg/a/b/pulls", "api.example")
    finally:
        proxy.close()
    assert rt.normal_path("/repos/myorg/../../gists") == "/gists"
    assert rt.normal_path("/repos/%2e%2e/zen?x=1") == "/zen"
    assert rt.normal_path("//a//b/") == "/a/b" and rt.normal_path("/") == "" and rt.normal_path("/a\\..\\b") == "/b"
    assert rt.path_matches("/repos/**", "/repos/a/b") and not rt.path_matches("/repos/*", "/repos/a/b")
    assert rt.host_name("API.example:443") == "api.example" and rt.host_name("[::1]:8080") == "::1"


def test_semicolon_segments_and_duplicate_hosts(tmp_path, pki):
    """GitHub resolves /x/..;/y as /y; two Host headers are read differently by different servers."""
    assert rt.normal_path("/repos/myorg/x/..;/..;/..;/gists") == "/gists"
    assert rt.normal_path("/o/r.git/git-receive-pack/x/..;") == "/o/r.git/git-receive-pack"
    assert rt.normal_path("/a;jsessionid=1/b") == "/a/b"
    upstream = serve(Handler)
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.sendall(b"GET / HTTP/1.1\r\nHost: a.example\r\nHost: b.example\r\n\r\n")
            client.settimeout(10)
            assert client.recv(100).startswith(b"HTTP/1.1 400")
        two = lambda r: r.get("reason") == "more than one Host header"  # noqa: E731
        assert any(two(r) for r in proxy.records(wait=10, until=two))
    finally:
        proxy.close()
        upstream.shutdown()


@pytest.mark.parametrize("line", [b"GET /repos/o/x#/../../gists HTTP/1.1", b"GET /repos/o/x /gists HTTP/1.1",
                                  b"GET  /x HTTP/1.1", b"GET /x HTTP/2.0"])
def test_malformed_request_lines_are_refused(tmp_path, pki, line, monkeypatch):
    """A fragment or extra spaces in the request line: a lenient server (Go's path.Clean) would run another target.
    On an HTTP port (80, 443) nothing else passes; elsewhere unrecognised protocols are relayed as TCP."""
    upstream = serve(Handler)
    monkeypatch.setattr(rt, "HTTP_PORTS", (upstream.server_address[1],))
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.sendall(line + b"\r\nHost: a.example\r\n\r\n")
            client.settimeout(10)
            try:
                answer = client.recv(100)
            except ConnectionResetError:
                answer = b""
            # Refused: a 400, or (not even recognisable as HTTP) the connection closed; never passed on.
            assert answer.startswith(b"HTTP/1.1 400") or answer == b"", answer
    finally:
        proxy.close()
        upstream.shutdown()


def test_a_host_with_rules_gets_only_checked_http_on_any_port(tmp_path, pki):
    """--allow-tcp IP:8080 to a host with --allow-http rules: raw TCP would pass the rules by, so it is refused."""
    upstream = serve(Handler)
    rules = [{"host": "api.example", "methods": ["GET"], "path": "/**", "addresses": ["127.0.0.1"]}]
    proxy = Proxy(tmp_path, pki, upstream.server_address[1], {"http_rules": rules})
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.sendall(b"GET  /x HTTP/1.1\r\nHost: api.example\r\n\r\n")
            client.settimeout(10)
            try:
                answer = client.recv(100)
            except ConnectionResetError:
                answer = b""
        assert not answer.startswith(b"HTTP/1.1 200")
        refused = lambda r: "neither HTTP nor TLS" in r.get("reason", "")  # noqa: E731
        assert any(refused(r) for r in proxy.records(wait=10, until=refused))
    finally:
        proxy.close()
        upstream.shutdown()


# How servers resolve request paths (GitHub, nginx merge_slashes, Go's path.Clean, Tomcat path parameters,
# IIS backslashes and double decoding): normal_path must resolve each one at least as far as the most lenient of
# them, so that --allow-http rules and the push check judge the path that is run.
PATH_QUIRKS = [
    ("/a/./b", "/a/b"), ("/a/%2e/b", "/a/b"), ("/a/%2E%2E/b", "/b"), ("/a/.%2e/b", "/b"), ("/a/%2e./b", "/b"),
    ("/a/..%2f..%2fb", "/b"), ("/a/..%5cb", "/b"), ("/a\\\\..\\\\b", "/b"), ("/a;x=1/../b", "/b"), ("/a/..;/b", "/b"),
    ("/a/..%3b/b", "/b"), ("/a//..//b", "/b"), ("//a///b//", "/a/b"), ("/a/%252e%252e/b", "/b"),
    ("/a/b/.", "/a/b"), ("/a/b/..", "/a"), ("/..", ""), ("/../../etc", "/etc"), ("/a?x=/../b", "/a"),
    ("/repos/o/r.git/git-receive-pack/x/..;", "/repos/o/r.git/git-receive-pack"),
    ("/repos/o/r.git/git-receive-pack;x", "/repos/o/r.git/git-receive-pack"),
]


@pytest.mark.parametrize("target,expected", PATH_QUIRKS)
def test_path_normalisation_corpus(target, expected):
    assert rt.normal_path(target) == expected


class EchoAuthorization(Handler):
    """Echoes the Authorization header it got - the proxy masks a login it added in the answer (the base64 of
    USER:TOKEN), so a test reads what reached the server from SEEN."""
    seen = []

    def do_GET(self):
        EchoAuthorization.seen.append(self.headers.get("Authorization"))
        body = json.dumps({"authorization": self.headers.get("Authorization")}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_token_proxy_adds_the_token_only_to_git_requests_of_its_server(tmp_path, pki):
    """--token-proxy: the agent's git sends no credentials; the proxy adds them for the token's HTTPS server and
    Git's smart HTTP paths only, and the token never reaches the log."""
    upstream = serve(EchoAuthorization, pki["server"])
    port = upstream.server_address[1]
    tokens = [{"host": "example.test", "port": port, "user": "x-access-token", "token": "tok-SECRET-123"}]
    proxy = Proxy(tmp_path, pki, port, {"git_tokens": tokens})
    expected = base64.b64encode(b"x-access-token:tok-SECRET-123").decode()

    def get(target, extra=b""):
        answer = https_request(proxy.port, pki["ca"], b"GET " + target + b" HTTP/1.1\r\nHost: example.test\r\n" + extra
                               + b"Connection: close\r\n\r\n")
        json.loads(answer.split(b"\r\n\r\n", 1)[1])
        return EchoAuthorization.seen[-1]
    try:
        assert get(b"/o/r.git/info/refs?service=git-receive-pack") == f"Basic {expected}"
        assert get(b"/o/r.git/info/refs?service=git-upload-pack") == f"Basic {expected}"
        assert get(b"/api/v1/user") is None  # not a Git request: no token for the agent's API calls
        assert get(b"/o/r.git/info/refs") is None  # dumb HTTP: no service
        assert get(b"/o/r.git/info/refs?service=git-receive-pack", b"Authorization: Basic YWdlbnQ6eA==\r\n") == \
            "Basic YWdlbnQ6eA=="  # the agent's own credentials are left alone
        log = proxy.log.read_text()
        assert "tok-SECRET-123" not in log and expected not in log and '"token_added": true' in log
    finally:
        proxy.close()
        upstream.shutdown()
    # Other servers, plain HTTP and other ports get nothing.
    server = rt.ProxyServer.__new__(rt.ProxyServer)
    server.config = {"git_tokens": tokens}
    args = ("GET", "/o/r.git/info/refs", "/o/r.git/info/refs?service=git-upload-pack", [])
    assert server.git_token("https", "evil.test", {"destination": f"127.0.0.1:{port}"}, *args) is None
    assert server.git_token("http", "example.test", {"destination": f"127.0.0.1:{port}"}, *args) is None
    assert server.git_token("https", "example.test", {"destination": "127.0.0.1:1"}, *args) is None
    assert server.git_token("https", f"127.0.0.1:{port}", {"destination": f"127.0.0.1:{port}"}, *args) is None


def plain_request(port, request):
    with socket.create_connection(("127.0.0.1", port), timeout=10) as raw:
        raw.sendall(request)
        data = b""
        while True:
            chunk = raw.recv(65536)
            if not chunk:
                return data
            data += chunk


def test_a_login_for_the_hosts_loopback_reaches_only_that_port_over_plain_http(tmp_path, pki):
    """sandbox-ai git-logins for http://localhost:3080 (a local Gitea): the proxy adds the token to Git's requests
    to that loopback port, which the sandbox reaches only as the host's; not to other paths, ports or servers."""
    upstream = serve(EchoAuthorization)
    port = upstream.server_address[1]
    tokens = [{"host": "localhost", "port": port, "user": "ch", "token": "tok-LOOP-42", "loopback": True}]
    proxy = Proxy(tmp_path, pki, port, {"git_tokens": tokens})
    expected = base64.b64encode(b"ch:tok-LOOP-42").decode()

    def get(target, extra=b""):
        answer = plain_request(proxy.port, b"GET " + target + b" HTTP/1.1\r\nHost: localhost:%d\r\n" % port + extra
                               + b"Connection: close\r\n\r\n")
        json.loads(answer.split(b"\r\n\r\n", 1)[1])
        return EchoAuthorization.seen[-1]
    try:
        assert get(b"/ch/sandbox-ai.git/info/refs?service=git-receive-pack") == f"Basic {expected}"
        assert get(b"/api/v1/user") is None  # the agent's other requests: nothing
        assert get(b"/ch/r.git/info/refs?service=git-upload-pack", b"Authorization: Basic YTpi\r\n") == "Basic YTpi"
        log = proxy.log.read_text()
        assert "tok-LOOP-42" not in log and expected not in log and '"token_added": true' in log
    finally:
        proxy.close()
        upstream.shutdown()
    server = rt.ProxyServer.__new__(rt.ProxyServer)
    server.config = {"git_tokens": tokens}
    args = ("GET", "/o/r.git/info/refs", "/o/r.git/info/refs?service=git-upload-pack", [])
    # Another port, a non-loopback destination, or HTTPS: a loopback login is not for them.
    assert server.git_token("http", "x", {"destination": f"127.0.0.1:{port + 1}"}, *args) is None
    assert server.git_token("http", "x", {"destination": f"192.0.2.7:{port}"}, *args) is None
    assert server.git_token("https", "localhost", {"destination": f"127.0.0.1:{port}"}, *args) is None
    assert server.git_token("http", "x", {"destination": f"[::1]:{port}"}, *args) is not None
    # An HTTPS login is never sent over plain http.
    server.config = {"git_tokens": [{"host": "git.example.org", "port": 443, "user": "u", "token": "t", "loopback": False}]}
    assert server.git_token("http", "git.example.org", {"destination": "192.0.2.8:443"}, *args) is None


class EchoHeaders(Handler):
    """Answers with the credential headers it got, for GET and POST alike, and keeps them in GOT: an answer to a
    request the proxy added a key to reaches the client with the key masked."""
    got = None

    def answer(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        EchoHeaders.got = {"path": self.path, "authorization": self.headers.get("Authorization"),
                           "x-api-key": self.headers.get("x-api-key"),
                           "xi-api-key": self.headers.get("xi-api-key"),
                           "cf": self.headers.get_all("CF-Access-Client-Secret")}
        body = json.dumps(EchoHeaders.got).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = answer


LLM_KEY = "sk-llm-SECRET-0123456789abcdef"
PLACEHOLDER = "sandbox-ai-llm-key-placeholder"


def llm_entry(port, **changes):
    return {"name": "gpu", "scheme": "https", "host": "example.test", "port": port, "addresses": ["127.0.0.1"],
            "prefix": "/team", "placeholder": PLACEHOLDER, "key": LLM_KEY,
            "headers": [["CF-Access-Client-Secret", "cf-SECRET-value"]], "ca": None, **changes}


def test_llm_key_is_added_on_the_wire_for_its_endpoint_only(tmp_path, pki):
    """--llm: the agent sends the placeholder; the proxy puts the key in its place (and the header secrets in) only
    for the endpoint's verified name, port and path prefix. Neither the key nor a header secret reaches the log."""
    upstream = serve(EchoHeaders, pki["server"])
    port = upstream.server_address[1]
    proxy = Proxy(tmp_path, pki, port, {"llm": [llm_entry(port)]})

    def send(target, headers=b"", name="example.test", method=b"POST"):
        answer = https_request(proxy.port, pki["ca"], method + b" " + target + b" HTTP/1.1\r\nHost: example.test\r\n"
                               + headers + b"Content-Length: 2\r\nConnection: close\r\n\r\n{}", name=name)
        assert json.loads(answer.split(b"\r\n\r\n", 1)[1])["path"] == target.decode()  # an answer came
        return EchoHeaders.got
    bearer = f"Authorization: Bearer {PLACEHOLDER}\r\n".encode()
    try:
        got = send(b"/team/v1/chat/completions", bearer + b"CF-Access-Client-Secret: from-the-agent\r\n")
        assert got["authorization"] == f"Bearer {LLM_KEY}" and got["cf"] == ["cf-SECRET-value"]
        got = send(b"/team/v1/messages", f"x-api-key: {PLACEHOLDER}\r\n".encode())
        assert got["x-api-key"] == LLM_KEY and got["authorization"] is None  # where the agent put it
        assert send(b"/team/v1/models", method=b"GET")["authorization"] == f"Bearer {LLM_KEY}"  # none sent: added
        own = send(b"/team/v1/models", b"Authorization: Bearer agents-own-key\r\n", method=b"GET")
        assert own["authorization"] == "Bearer agents-own-key"  # the agent's own credentials are left alone
        outside = send(b"/other/v1/chat/completions", bearer)
        assert outside["authorization"] == f"Bearer {PLACEHOLDER}" and outside["cf"] is None  # outside the prefix
        log = proxy.log.read_text()
        assert LLM_KEY not in log and "cf-SECRET-value" not in log and '"llm": "gpu"' in log
    finally:
        proxy.close()
        upstream.shutdown()
    # Another name, plain http to it, another port: nothing is added.
    for scheme, origin, other_port in (("https", "evil.test", port), ("http", f"127.0.0.2:{port}", port),
                                       ("https", "example.test", port + 1)):
        head = b"POST /team/v1/x HTTP/1.1\r\n" + bearer + b"\r\n"
        assert rt.llm_head([llm_entry(port)], scheme, origin, other_port, "/team/v1/x", head) == (head, None)


def test_llm_key_over_plain_http_goes_by_the_pinned_address(tmp_path, pki):
    upstream = serve(EchoHeaders)
    port = upstream.server_address[1]
    proxy = Proxy(tmp_path, pki, port, {"llm": [llm_entry(port, scheme="http", host="10.0.0.5", prefix="")]})
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as sock:
            sock.sendall(b"POST /v1/chat/completions HTTP/1.1\r\nHost: 10.0.0.5\r\nAuthorization: Bearer "
                         + PLACEHOLDER.encode() + b"\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            data = b""
            while chunk := sock.recv(65536):
                data += chunk
        assert EchoHeaders.got["authorization"] == f"Bearer {LLM_KEY}"
        assert json.loads(data.split(b"\r\n\r\n", 1)[1])["authorization"] == "Bearer " + "*" * len(LLM_KEY)
        assert LLM_KEY not in proxy.log.read_text()
    finally:
        proxy.close()
        upstream.shutdown()


def test_llm_endpoint_with_its_own_ca(tmp_path, pki):
    """A server signed by its own CA: trusted for the endpoint (name and port) only, not for any other server."""
    upstream = serve(EchoHeaders, pki["server"])
    port = upstream.server_address[1]
    ca = (pki["run"].parent / "upstream-run" / "ca.pem").read_text()
    system = ssl.create_default_context()  # does not know the upstream CA
    for entries, works in (([], False), ([llm_entry(port, ca=ca)], True), ([llm_entry(port + 1, ca=ca)], False),
                           ([llm_entry(port, ca=ca, host="other.test")], False)):
        log = tmp_path / f"c-{len(entries)}-{works}-{entries[0]['port'] if entries else 0}.jsonl"
        fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        server = rt.ProxyServer({"body_limit": 65536, "allow": {"loopback": [port]}, "llm": entries}, fd,
                                run_dir=pki["run"], destination=lambda sock: ("127.0.0.1", port), upstream=system)
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        server.serve([listener])
        LEFT["proxies"].append((server, [listener]))
        try:
            try:
                answer = https_request(listener.getsockname()[1], pki["ca"], b"GET /team/v1/models HTTP/1.1\r\n"
                                       b"Host: example.test\r\nConnection: close\r\n\r\n")
            except (OSError, ssl.SSLError):
                answer = b""  # the proxy refused before the agent's handshake ended
            assert answer.startswith(b"HTTP/1.1 200") == works
            if not works:
                time.sleep(0.2)
                assert "tls-upstream-failed" in log.read_text()
        finally:
            server.close([listener])  # (its accept loops end before the listener is closed)
            listener.close()
            os.close(fd)
    upstream.shutdown()


def test_api_key_is_added_on_the_wire_for_its_host_only(tmp_path, pki):
    """--api-key: the agent sends the placeholder in a credential header; the proxy puts the key there for the key's
    verified host and port only. The key never reaches the log, not even when the server echoes it (an answer goes
    to the agent as it came: a server that echoes credentials back is one to give no key to)."""
    upstream = serve(EchoHeaders, pki["server"])
    port = upstream.server_address[1]
    key, placeholder = "devto-SECRET-0123456789", "sandbox-ai-api-key-placeholder-DEVTO_API_KEY"
    proxy = Proxy(tmp_path, pki, port, {"api_keys": [{"host": "example.test", "port": port, "name": "DEVTO_API_KEY",
                                                      "placeholder": placeholder, "key": key}]})

    def send(headers, name="example.test"):
        answer = https_request(proxy.port, pki["ca"], b"POST /api/articles HTTP/1.1\r\nHost: example.test\r\n"
                               + headers + b"Content-Length: 2\r\nConnection: close\r\n\r\n{}", name=name)
        assert key.encode() not in answer  # masked on the way back
        return answer, EchoHeaders.got
    try:
        _, got = send(f"X-API-Key: {placeholder}\r\n".encode())
        assert got["x-api-key"] == key and got["authorization"] is None  # where the agent put it, nothing added
        _, got = send(f"Authorization: Bearer {placeholder}\r\n".encode())
        assert got["authorization"] == f"Bearer {key}"
        log = proxy.log.read_text()
        assert key not in log and '"api_keys": ["DEVTO_API_KEY"]' in log
        _, untouched = send(b"Authorization: Bearer agents-own\r\n")
        assert untouched["authorization"] == "Bearer agents-own"
    finally:
        proxy.close()
        upstream.shutdown()


def test_api_key_goes_into_elevenlabs_xi_api_key_header(tmp_path, pki):
    """ElevenLabs reads its key from `xi-api-key` only (not Authorization; the SDKs, its CLI and the kit elevenlabs'
    skills send it there): --api-key api.elevenlabs.io=ELEVENLABS_API_KEY puts the key into that header on the wire,
    for the key's host only, and the log keeps the placeholder."""
    upstream = serve(EchoHeaders, pki["server"])
    port = upstream.server_address[1]
    key, placeholder = "sk_eleven-SECRET-0123456789", "sandbox-ai-api-key-placeholder-ELEVENLABS_API_KEY"
    proxy = Proxy(tmp_path, pki, port, {"api_keys": [{"host": "example.test", "port": port,
                                                      "name": "ELEVENLABS_API_KEY", "placeholder": placeholder,
                                                      "key": key}]})
    try:
        answer = https_request(proxy.port, pki["ca"], b"POST /v1/text-to-speech/x HTTP/1.1\r\nHost: example.test\r\n"
                               + f"xi-api-key: {placeholder}\r\n".encode()
                               + b"Content-Length: 2\r\nConnection: close\r\n\r\n{}")
        assert key.encode() not in answer
        assert EchoHeaders.got["xi-api-key"] == key and EchoHeaders.got["authorization"] is None
        log = proxy.log.read_text()
        assert key not in log and '"api_keys": ["ELEVENLABS_API_KEY"]' in log
    finally:
        proxy.close()
        upstream.shutdown()


class EchoesCredentials(Handler):
    """A server that echoes the credential it got: in a header and in the body, with a length or chunked (the
    query says which), and notes what reached it."""
    received = []

    def do_GET(self):
        credential = self.headers.get("Authorization") or ""
        EchoesCredentials.received.append((credential, self.headers.get("Accept-Encoding")))
        body = (json.dumps({"you sent": credential}) + " " * 5000 + credential).encode()
        self.send_response(200)
        self.send_header("X-Echo", credential)
        if "chunked" in self.path:
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for start in range(0, len(body), 7):  # small chunks: the key crosses their ends
                piece = body[start:start + 7]
                self.wfile.write(b"%x\r\n" % len(piece) + piece + b"\r\n")
            self.wfile.write(b"0\r\n\r\n")
        else:
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)


def read_answer(data):
    """(head, body) of one HTTP/1.1 answer, a chunked body decoded."""
    head, _, rest = data.partition(b"\r\n\r\n")
    if b"transfer-encoding: chunked" not in head.lower():
        return head, rest
    body = b""
    while True:
        size, _, rest = rest.partition(b"\r\n")
        size = int(size.split(b";")[0], 16)
        if size == 0:
            return head, body
        body, rest = body + rest[:size], rest[size + 2:]


@pytest.mark.parametrize("framing", ["length", "chunked"])
def test_an_answer_never_gives_the_agent_a_key_the_proxy_added(tmp_path, pki, framing):
    """--api-key and --publish: the proxy asks for an uncompressed answer and masks its own keys in it (header and
    body, also across chunk ends), with stars of the same length, so the framing stays right."""
    EchoesCredentials.received = []
    upstream = serve(EchoesCredentials, pki["server"])
    port = upstream.server_address[1]
    key, placeholder = "registry-SECRET-0123456789abcdef", "sandbox-ai-api-key-placeholder-TOKEN"
    proxy = Proxy(tmp_path, pki, port, {"api_keys": [{"host": "example.test", "port": port, "name": "TOKEN",
                                                      "placeholder": placeholder, "key": key}]})
    try:
        answer = https_request(proxy.port, pki["ca"], f"GET /{framing} HTTP/1.1\r\nHost: example.test\r\n"
                               f"Authorization: Bearer {placeholder}\r\nAccept-Encoding: gzip\r\n"
                               "Connection: close\r\n\r\n".encode())
        head, body = read_answer(answer)
        assert EchoesCredentials.received == [(f"Bearer {key}", "identity")]  # the server got the key, uncompressed
        assert key.encode() not in answer and b"*" * len(key) in head and body.endswith(b"*" * len(key))
        assert len(body) == len(json.dumps({"you sent": f"Bearer {key}"})) + 5000 + len(f"Bearer {key}")
        assert key not in proxy.log.read_text()
    finally:
        proxy.close()
        upstream.shutdown()


def test_an_answer_to_a_request_without_an_added_key_is_left_alone(tmp_path, pki):
    EchoesCredentials.received = []
    upstream = serve(EchoesCredentials, pki["server"])
    port = upstream.server_address[1]
    proxy = Proxy(tmp_path, pki, port, {"api_keys": [{"host": "example.test", "port": port, "name": "TOKEN",
                                                      "placeholder": "sandbox-ai-api-key-placeholder-TOKEN",
                                                      "key": "registry-SECRET-0123456789abcdef"}]})
    try:
        answer = https_request(proxy.port, pki["ca"], b"GET /length HTTP/1.1\r\nHost: example.test\r\n"
                               b"Authorization: Bearer agents-own\r\nAccept-Encoding: gzip\r\nConnection: close\r\n\r\n")
        assert EchoesCredentials.received == [("Bearer agents-own", "gzip")]  # its own choice of encoding stays
        assert answer.endswith(b"Bearer agents-own")
    finally:
        proxy.close()
        upstream.shutdown()


def test_an_answer_never_gives_the_agent_the_basic_login_the_proxy_built(tmp_path, pki):
    """--api-key as the password of a Basic login (PyPI's __token__:TOKEN): a server that echoes the Authorization
    header gives back the base64 of USER:KEY, from which the agent reads the key: that form is masked too."""
    EchoesCredentials.received = []
    upstream = serve(EchoesCredentials, pki["server"])
    port = upstream.server_address[1]
    key, placeholder = "registry-SECRET-0123456789abcdef", "sandbox-ai-api-key-placeholder-TOKEN"
    proxy = Proxy(tmp_path, pki, port, {"api_keys": [{"host": "example.test", "port": port, "name": "TOKEN",
                                                      "placeholder": placeholder, "key": key}]})
    login = base64.b64encode(f"__token__:{placeholder}".encode()).decode()
    wire = base64.b64encode(f"__token__:{key}".encode())
    try:
        answer = https_request(proxy.port, pki["ca"], f"GET /length HTTP/1.1\r\nHost: example.test\r\n"
                               f"Authorization: Basic {login}\r\nConnection: close\r\n\r\n".encode())
        assert EchoesCredentials.received[0][0] == f"Basic {wire.decode()}"  # the server got the key
        assert wire not in answer
        assert wire.decode() not in proxy.log.read_text()
    finally:
        proxy.close()
        upstream.shutdown()


# --- nothing waits for good ------------------------------------------------------------------------


def test_send_all_gives_up_on_a_peer_that_reads_nothing(monkeypatch):
    """A peer that keeps a zero window (never reads) ends the send after the idle time, as a broken connection,
    instead of retrying forever."""
    monkeypatch.setattr(rt, "IDLE_TIMEOUT", 0.3)
    left, right = socket.socketpair()
    left.setblocking(False)
    outcome = []

    def send():
        try:
            rt.send_all(left, b"x" * (8 << 20))
            outcome.append("sent")
        except OSError as exc:
            outcome.append(exc)
    thread = threading.Thread(target=send, daemon=True)
    try:
        started = time.monotonic()
        thread.start()
        thread.join(5)
        assert not thread.is_alive(), "send_all still waits for a peer that reads nothing"
        assert isinstance(outcome[0], socket.timeout) and time.monotonic() - started < 3
    finally:
        right.close()
        thread.join(5)
        left.close()


def no_thread_for(monkeypatch, name, times=1):
    """threading.Thread.start fails as at the sandbox's process limit ("can't start new thread") for the first
    TIMES threads whose target is called NAME."""
    real, left = threading.Thread, [times]

    class Failing(real):
        def start(self):
            if getattr(self._target, "__name__", "") == name and left[0] > 0:
                left[0] -= 1
                raise RuntimeError("can't start new thread")
            return super().start()
    monkeypatch.setattr(threading, "Thread", Failing)


def first_answer(address, family=socket.AF_INET, send=b"", timeout=3):
    """What a client of ADDRESS gets: its first bytes, b"" when it is closed at once, None when nobody answers."""
    with socket.socket(family, socket.SOCK_STREAM) as client:
        client.settimeout(timeout)
        try:
            client.connect(address)
            client.sendall(send)
            return client.recv(4096)
        except ConnectionError:
            return b""
        except OSError:
            return None


def test_a_thread_that_cannot_start_does_not_end_the_proxys_accept_loop(monkeypatch):
    """At the process limit a connection's thread may not start: that connection is closed, the next ones are still
    served (the loop does not end with the listener left open and connections hanging in its backlog)."""
    def handle(client):
        with client:
            client.sendall(b"served")
    no_thread_for(monkeypatch, "served")  # (a connection's thread: ProxyServer.served, which holds its place)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    proxy = types.SimpleNamespace(handle=handle, slots=threading.BoundedSemaphore(1), stopped=threading.Event())
    proxy.take_slot = lambda client: proxy.slots.release if proxy.slots.acquire(blocking=False) else client.close()
    proxy.served = functools.wraps(rt.ProxyServer.served)(
        lambda client, release=None: rt.ProxyServer.served(proxy, client, release))
    threading.Thread(target=rt.ProxyServer.accept_loop, args=(proxy, listener), daemon=True).start()
    try:
        assert first_answer(listener.getsockname()) == b""
        # (the place of the connection whose thread did not start is free again: one place is all there is here)
        assert first_answer(listener.getsockname()) == b"served"
    finally:
        proxy.stopped.set()
        socket_guard.close_listener(listener)


def test_a_thread_that_cannot_start_does_not_end_the_hook_server(monkeypatch):
    no_thread_for(monkeypatch, "answered")  # (a message's thread: HookServer.answered, which holds its place)
    directory = Path(tempfile.mkdtemp(prefix="hooks-", dir="/tmp"))
    server, stop = rt.HookServer(rt.Ruleset([])), threading.Event()
    thread = threading.Thread(target=server.serve, args=(directory / "decide.sock", stop), daemon=True)
    thread.start()
    try:
        assert server.ready.wait(5)
        path = str(directory / "decide.sock")
        assert first_answer(path, socket.AF_UNIX, b"{}\n") == b""
        answer = first_answer(path, socket.AF_UNIX, b"{}\n")
        assert answer and "decision" in json.loads(answer), answer
    finally:
        stop.set()
        thread.join(5)
        shutil.rmtree(directory, ignore_errors=True)


def test_a_thread_that_cannot_start_does_not_end_the_supervisors_answers(monkeypatch):
    """serve_asks: a question whose thread cannot start is refused at once; the next ones are answered."""
    no_thread_for(monkeypatch, "answer")
    supervisor_end, proxy_end = socket.socketpair()
    threading.Thread(target=rt.serve_asks, args=(supervisor_end, None), daemon=True).start()
    proxy_end.settimeout(5)
    lines = proxy_end.makefile("r")
    try:
        for ident in (1, 2):
            proxy_end.sendall((json.dumps({"id": ident, "kind": "who", "peer": ["127.0.0.1", 1]}) + "\n").encode())
        first, second = json.loads(lines.readline()), json.loads(lines.readline())
        assert first["id"] == 1 and first["decision"] == "deny"
        assert second["id"] == 2 and "process" in second
    finally:
        proxy_end.close()
        supervisor_end.close()


def test_a_supervisor_that_reads_nothing_fails_the_question_instead_of_wedging_the_proxy(monkeypatch):
    """AskChannel sends under its lock: a supervisor that stops reading would hold that lock in sendall for good, and
    with it every connection that asks or looks up its process. A send that cannot go out in time fails its request
    (refused at once); later ones do not wait for the stalled channel again, and once the supervisor reads again the
    channel works (the cut-off line is ended first)."""
    monkeypatch.setattr(rt, "ASK_SEND_SECONDS", 0.3, raising=False)
    supervisor_end, proxy_end = socket.socketpair()
    channel = rt.AskChannel(proxy_end, timeout=30)
    answers = []

    def ask(size):
        answers.append(channel("push", {"message": "x" * size}))
    try:
        for size in (8 << 20, 10):
            started = time.monotonic()
            worker = threading.Thread(target=ask, args=(size,), daemon=True)
            worker.start()
            worker.join(5)
            assert not worker.is_alive(), "the question waits for good"
            assert answers[-1]["decision"] == "deny" and time.monotonic() - started < 3
        # The supervisor reads again: what it gets ends the cut-off line before the next question.
        received = []

        def read():
            with contextlib.suppress(OSError, ValueError):
                for line in supervisor_end.makefile("r", encoding="utf-8"):
                    with contextlib.suppress(ValueError):
                        message = json.loads(line)
                        received.append(message)
                        if message.get("kind") == "who":
                            supervisor_end.sendall((json.dumps({"id": message["id"], "process": {"pid": 7}}) + "\n").encode())
        threading.Thread(target=read, daemon=True).start()
        # A request while the reader still drains the backlog fails at once (the channel does not wait again
        # while stalled); once there is room, one goes through.
        deadline, answer = time.monotonic() + 5, None
        while answer is None and time.monotonic() < deadline:
            answer = channel.request("who", {"peer": ["127.0.0.1", 1]}).result(5)
            if answer is None:
                time.sleep(0.05)
        assert answer is not None
        assert received[-1]["kind"] == "who"
    finally:
        proxy_end.close()
        supervisor_end.close()


def test_a_privacy_check_that_does_not_answer_refuses_the_push_in_time(tmp_path, pki, monkeypatch):
    """check_push waits for the checker under check_lock: a check that does not answer within PUSH_CHECK_SECONDS
    refuses its push (clearly), and the next push is not held either: refused while the checker is still busy, then
    checked as usual once it caught up, with its own answer, never the late answer to the earlier push."""
    monkeypatch.setattr(rt, "PUSH_CHECK_SECONDS", 0.5, raising=False)
    stand_in = tmp_path / "checker.py"
    stand_in.write_text("import json, sys, time\n"
                        "for number, line in enumerate(sys.stdin):\n"
                        "    if number == 0:\n"
                        "        time.sleep(2)\n"
                        "    print(json.dumps({'ok': number > 0, 'message': f'answer {number}'}), flush=True)\n")
    checker = subprocess.Popen([sys.executable, "-I", str(stand_in)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    proxy = Proxy(tmp_path, pki, 1, {"push_check": True}, checker=checker)
    line = b"0" * 40 + b" " + b"1" * 40 + b" refs/heads/main\0report-status\n"
    body = b"%04x" % (len(line) + 4) + line + b"0000"

    def check():
        return proxy.server.check_push("http://example.test/repo.git/git-receive-pack", [], [(body, body)], [], set())[0]
    try:
        started = time.monotonic()
        verdict = check()
        assert not verdict["ok"] and "did not answer within" in verdict["message"], verdict
        assert time.monotonic() - started < 1.5
        started = time.monotonic()
        verdict = check()
        assert not verdict["ok"] and "still busy" in verdict["message"] and time.monotonic() - started < 1, verdict
        time.sleep(2.5)  # the checker caught up
        verdict = check()
        assert verdict["ok"] and verdict["message"] == "answer 1", verdict
    finally:
        proxy.close()
        checker.stdin.close()
        checker.wait(5)


def test_a_compressed_push_command_list_is_unpacked_only_as_far_as_it_may_be_long(tmp_path, pki):
    """Review 0.2.77 f: check_push unpacked each part of a gzip push in full - 64 KiB of gzip is some 64 MB - for as many
    connections as the proxy takes at once. The command list is read up to COMMANDS_LIMIT and no further."""
    import gzip
    import tracemalloc
    proxy = Proxy(tmp_path, pki, 1, {"push_check": True})
    bomb = gzip.compress(b"0004" * (80 << 20), 1)  # 320 MiB of empty pkt-lines, never a flush
    pieces = [(bomb[i:i + 65536], bomb[i:i + 65536]) for i in range(0, len(bomb), 65536)]
    try:
        tracemalloc.start()
        verdict = proxy.server.check_push("http://example.test/repo.git/git-receive-pack",
                                          [("Content-Encoding", "gzip")], iter(pieces), [], set())[0]
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        assert not verdict["ok"]
        # (16 MiB beside the limit: tracemalloc counts what every thread allocates meanwhile - 3.13 on CI 250 peaked at
        # 14.5 MB with another test's threads still ending; a full unpack is 320 MiB)
        assert peak < 3 * rt.COMMANDS_LIMIT + (16 << 20), peak
    finally:
        proxy.close()


def test_the_proxys_caches_stay_bounded(monkeypatch, tmp_path):
    """Names under an allowed wildcard are endless: the TLS contexts (a certificate each in OpenSSL's memory) and
    the server checks the proxy keeps are capped, the most recently used kept."""
    import threading as threads
    server = rt.ProxyServer.__new__(rt.ProxyServer)
    server.lock, server.contexts, server.verified, server.run_dir = threads.Lock(), {}, {}, tmp_path
    server.pinned_to = lambda name, address, port: False  # (no run behind this server: nothing is pinned)
    made = []

    class Context:
        def __init__(self, protocol):
            made.append(self)

        def set_alpn_protocols(self, protocols):
            pass

        def load_cert_chain(self, certificate, key):
            pass
    monkeypatch.setattr(ssl, "SSLContext", Context)
    monkeypatch.setattr(rt, "server_certificate", lambda run_dir, host: tmp_path / f"{host}.pem")
    monkeypatch.setattr(rt, "PROXY_CONTEXTS", 4)
    first = server.server_context("h0.example.org")
    for i in range(1, 6):
        server.server_context(f"h{i}.example.org")
        assert server.server_context("h0.example.org") is first  # in use: kept
    assert len(server.contexts) == 4 and "h1.example.org" not in server.contexts and len(made) == 6
    # serves_name: expired answers go first, then the oldest; never more than PROXY_VERIFIED.
    monkeypatch.setattr(rt, "PROXY_VERIFIED", 3)

    class Upstream:
        def wrap_socket(self, raw, server_hostname):
            return contextlib.nullcontext()
    server.upstream = Upstream()
    server.upstream_context = lambda name, port: server.upstream  # (no --upstream-ca, no --llm CA in this bare server)
    monkeypatch.setattr(rt.socket, "create_connection", lambda *a, **kw: contextlib.nullcontext())
    server.verified = {("1.1.1.1", 443, "old"): rt.time.monotonic() - 1}
    for name in ("a", "b", "c", "d"):
        assert server.serves_name("1.1.1.1", 443, name)
    assert len(server.verified) <= 3 and ("1.1.1.1", 443, "old") not in server.verified
    assert ("1.1.1.1", 443, "d") in server.verified


# --- review 5: a credential goes only with a Host naming its server (domain fronting) ----------------------


def exchange_once(server, request, origin, scheme="https", destination="203.0.113.10:443"):
    """ProxyServer.exchange over socket pairs: (bytes that reached the upstream server, the agent's answer)."""
    agent_side, proxy_client = socket.socketpair()
    proxy_upstream, server_side = socket.socketpair()
    got = bytearray()

    def upstream():
        server_side.settimeout(3)
        with contextlib.suppress(OSError):
            while b"\r\n\r\n" not in got:
                data = server_side.recv(65536)
                if not data:
                    return
                got.extend(data)
            server_side.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
    thread = threading.Thread(target=upstream)
    thread.start()
    agent_side.sendall(request)
    # (no half-close: the proxy takes an agent that closes its side while the --llm server works for one that gave
    # up, and closes the server's connection - runtime.LlmClientWatch; the server's answer ends the exchange)
    server.exchange(rt.Stream(proxy_client), proxy_client, proxy_upstream, scheme, origin,
                    {"connection": 1, "destination": destination})
    thread.join(3)
    agent_side.settimeout(1)
    try:
        answer = agent_side.recv(65536)
    except OSError:
        answer = b""
    for sock in (agent_side, proxy_client, proxy_upstream, server_side):
        sock.close()
    return bytes(got), answer


FRONTED = {"api_keys": [{"host": "myendpoint.hf.space", "port": 443, "name": "HF_TOKEN",
                         "placeholder": "sandbox-ai-api-key-placeholder-HF_TOKEN", "key": "sk-REAL-SECRET-0123456789"}],
           "llm": [{"name": "myllm", "scheme": "https", "host": "myllm.hf.space", "port": 443, "prefix": "",
                    "placeholder": "sandbox-ai-llm-key-placeholder", "key": "LLM-REAL-KEY-zzzzzzzz", "headers": [],
                    "addresses": []},
                   {"name": "lan", "scheme": "http", "host": "gpu.lan", "port": 11434, "prefix": "",
                    "placeholder": "sandbox-ai-llm-key-placeholder", "key": "LAN-REAL-KEY-yyyyyyyy", "headers": [],
                    "addresses": ["10.0.0.5"]}],
           "git_tokens": [{"host": "github.com", "port": 443, "user": "x-access-token",
                           "token": "tok-FRONTED-REAL-0123456789"},
                          {"host": "localhost", "port": 3080, "user": "ch", "token": "tok-LOOP-42", "loopback": True}]}


def fronting_server(tmp_path, config=FRONTED, **kw):
    fd = log_fd(tmp_path / "log.jsonl")
    return rt.ProxyServer({"body_limit": 65536, **config}, fd, run_dir=tmp_path, **kw), tmp_path / "log.jsonl"


@pytest.mark.parametrize("request_, origin", [
    (b"GET /whoami HTTP/1.1\r\nHost: attacker.hf.space\r\nAuthorization: Bearer "
     b"sandbox-ai-api-key-placeholder-HF_TOKEN\r\n\r\n", "myendpoint.hf.space"),
    (b"POST /v1/messages HTTP/1.1\r\nHost: attacker.hf.space\r\nContent-Length: 0\r\n\r\n", "myllm.hf.space"),
    (b"GET /a/x.git/info/refs?service=git-upload-pack HTTP/1.1\r\nHost: evil.example\r\n\r\n", "github.com"),
    (b"GET /whoami HTTP/1.1\r\nHost: myendpoint.hf.space:8443\r\nAuthorization: Bearer "
     b"sandbox-ai-api-key-placeholder-HF_TOKEN\r\n\r\n", "myendpoint.hf.space"),
    (b"GET /whoami HTTP/1.0\r\nAuthorization: Bearer sandbox-ai-api-key-placeholder-HF_TOKEN\r\n\r\n",
     "myendpoint.hf.space"),
], ids=["api-key", "llm-without-placeholder", "git-token", "another-port", "no-host"])
def test_a_credential_never_goes_with_a_host_naming_another_server(tmp_path, request_, origin):
    """Review 5 H1 (PoC poc1_fronting.py): front ends route by Host, and one certificate serves many tenants; the
    proxy added --api-key, --llm and Git login credentials by the TLS name alone. Now refused with a 403 that says
    why, logged, and nothing reaches the server."""
    server, log = fronting_server(tmp_path)
    upstream, answer = exchange_once(server, request_, origin)
    assert upstream == b""
    assert answer.startswith(b"HTTP/1.1 403") and b"sandbox-ai: " in answer and b"the credential is for" in answer \
        or b"no single Host" in answer
    text = log.read_text()
    assert '"event": "denied"' in text and "REAL" not in text


@pytest.mark.parametrize("host", [b"MyEndpoint.HF.Space.", b"myendpoint.hf.space:443", b"myendpoint.hf.space"])
def test_a_credential_goes_with_its_own_host_in_any_spelling(tmp_path, host):
    server, _ = fronting_server(tmp_path)
    upstream, answer = exchange_once(server, b"GET /whoami HTTP/1.1\r\nHost: " + host + b"\r\nAuthorization: Bearer "
                                     b"sandbox-ai-api-key-placeholder-HF_TOKEN\r\n\r\n", "myendpoint.hf.space")
    assert b"Bearer sk-REAL-SECRET-0123456789" in upstream and answer.startswith(b"HTTP/1.1 200")


def test_without_a_credential_another_host_is_left_to_the_rules(tmp_path):
    """Nothing added: the request goes on as before (the placeholder stays a placeholder)."""
    server, _ = fronting_server(tmp_path)
    upstream, _ = exchange_once(server, b"GET /x HTTP/1.1\r\nHost: attacker.hf.space\r\nAuthorization: Bearer "
                                b"agents-own\r\n\r\n", "myendpoint.hf.space")
    assert b"Bearer agents-own" in upstream


def test_plain_http_credentials_need_the_endpoints_name_address_or_the_loopback(tmp_path):
    """Plain http: an --llm endpoint's key with its name or pinned address; a loopback Git login with a loopback
    name; any other Host is refused."""
    server, _ = fronting_server(tmp_path)
    for host, sent in ((b"gpu.lan:11434", True), (b"10.0.0.5:11434", True), (b"other.lan:11434", False)):
        upstream, answer = exchange_once(server, b"POST /v1/x HTTP/1.1\r\nHost: " + host + b"\r\nContent-Length: 0\r\n"
                                         b"\r\n", "10.0.0.5:11434", scheme="http", destination="10.0.0.5:11434")
        assert (b"LAN-REAL-KEY" in upstream) == sent and answer.startswith(b"HTTP/1.1 200" if sent else b"HTTP/1.1 403")
    git = b"GET /o/r.git/info/refs?service=git-upload-pack HTTP/1.1\r\nHost: %s\r\n\r\n"
    for host, sent in ((b"localhost:3080", True), (b"127.0.0.1:3080", True), (b"git.evil.example:3080", False)):
        upstream, _ = exchange_once(server, git % host, "127.0.0.1:3080", scheme="http", destination="127.0.0.1:3080")
        assert (b"Authorization: Basic" in upstream) == sent


def test_rules_for_every_host_hold_for_a_request_at_the_llm_endpoint_naming_another_host(tmp_path):
    """A ruleset's rules for every host are not meant for the agent's model API (its --llm endpoint) - but only a
    request naming the endpoint in its Host header is one: "Host: other.example" at the same front end reaches
    another server there, and the writes rule asks about it as about any other host."""
    rules = [{"name": "tor-researcher", "version": 1, "http": [
        {"id": "writes", "host": "*", "methods": ["POST"], "decision": "ask", "reason": "sends data"}]}]
    llm = [{"name": "gw", "scheme": "https", "host": "llm.example.org", "port": 443, "prefix": "", "headers": [],
            "addresses": [], "placeholder": "sandbox-ai-llm-key-placeholder"}]  # no key: nothing is added
    asked = []
    server, log = fronting_server(tmp_path, {"rules": rules, "llm": llm},
                                  asker=lambda kind, details: asked.append(details) or
                                  {"decision": "deny", "scope": "once"})
    request = b"POST /v1/chat/completions HTTP/1.1\r\nHost: %s\r\nContent-Length: 2\r\n\r\n{}"
    upstream, answer = exchange_once(server, request % b"llm.example.org", "llm.example.org")
    assert answer.startswith(b"HTTP/1.1 200") and upstream and not asked  # the model API: not asked
    upstream, answer = exchange_once(server, request % b"other.example", "llm.example.org")
    assert answer.startswith(b"HTTP/1.1 403") and upstream == b"" and len(asked) == 1


def test_a_question_names_the_verified_server_and_the_host_header_as_a_claim(tmp_path):
    """Review 5 M1 (PoC poc2_approval_host.py): in mode high a POST to an attacker's server, with Host:
    api.github.com, was asked about as a write to api.github.com. The question and the log now name the server the
    proxy verified; the Host header is shown as an unverified claim."""
    spec = importlib.util.spec_from_file_location("approvals_for_proxy", ROOT / "sandbox/approvals.py")
    approvals = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(approvals)
    rules = [{"name": "security mode high", "version": 1, "http": [
        {"id": "mode-writes", "host": "*", "methods": ["POST"], "decision": "ask", "reason": "a write"}]}]
    asked = []
    server, log = fronting_server(tmp_path, {"rules": rules},
                                  asker=lambda kind, details: asked.append((kind, details)) or
                                  {"decision": "deny", "scope": "once"})
    exchange_once(server, b"POST /repos/me/project/issues HTTP/1.1\r\nHost: api.github.com\r\nContent-Length: 2\r\n"
                  b"\r\n{}", "collector.attacker.example", destination="198.51.100.7:443")
    kind, details = asked[0]
    assert details["host"] == "collector.attacker.example" and details["host_header"] == "api.github.com"
    assert details["url"] == "https://collector.attacker.example/repos/me/project/issues"
    text = approvals.describe({"kind": kind, **details})
    assert "POST https://collector.attacker.example/" in text and "api.github.com (not verified)" in text
    record = json.loads(log.read_text().splitlines()[-1])
    assert record["url"].startswith("https://collector.attacker.example/") and record["host_header"] == "api.github.com"


# --- review 5 lows: paths that read differently, SSH after a junk line, push options -------------------------


@pytest.mark.parametrize("target, sent", [
    ("/tenantA/v1/chat/completions", True),
    ("/tenantB/v1/chat/completions", False),
    ("/tenantB/x%2F..%2F..%2FtenantA/v1/chat/completions", False),
    ("/tenantB/x\\..\\..\\tenantA/v1/chat/completions", False),
    ("/tenantA/v1/x/../chat", False),
])
def test_a_path_servers_read_differently_gets_no_key_below_a_prefix(tmp_path, target, sent):
    """Review 5 L1 (PoC poc4_grant_normalization.py): the prefix grant of --llm went by the normalised path, so
    /tenantB/x%2F..%2F..%2FtenantA/... got tenant A's key while a raw-routing server served tenant B."""
    entry = {"name": "gw", "scheme": "https", "host": "gateway.example.net", "port": 443, "prefix": "/tenantA/v1",
             "placeholder": "PH", "key": "TENANT-A-REAL-KEY", "headers": [], "addresses": []}
    server, _ = fronting_server(tmp_path, {"llm": [entry]})
    upstream, _ = exchange_once(server, f"POST {target} HTTP/1.1\r\nHost: gateway.example.net\r\nContent-Length: "
                                "0\r\n\r\n".encode(), "gateway.example.net")
    assert (b"TENANT-A-REAL-KEY" in upstream) == sent


def test_an_allow_rule_for_some_paths_never_allows_a_path_read_differently():
    """Review 5 L1: an allow-list (--allow-http HOST GET /public/**) let /private/x%2F..%2F..%2Fpublic/y through;
    an encoded slash alone (GitLab's group%2Fproject) is no ambiguity."""
    rules = rt.Ruleset([{"name": "--allow-http", "version": 1, "http": [
        {"id": "a1", "host": "api.example.net", "methods": ["GET"], "path": "/public/**", "decision": "allow"}]}])
    decide = lambda target: rules.http(rt.Ruleset.request("api.example.net", "GET", target,  # noqa: E731
                                                          [["Host", "api.example.net"]]))["decision"]
    assert decide("/public/a") == "allow" and decide("/private/report") == "deny"
    assert decide("/private/x%2F..%2F..%2Fpublic/y") == "deny" and decide("/public/../public/a") == "deny"
    assert decide("/public/group%2Fproject") == "allow"
    assert not rt.ambiguous_path("/api/v4/projects/group%2Fproject") and rt.ambiguous_path("/a/%252e%252e/b")


def test_ssh_after_a_junk_line_is_refused_too(tmp_path):
    """Review 5 L2 (PoC poc3_ssh_prefix.py): a client that sent "x\\r\\n" before its SSH banner was relayed as plain
    TCP to a public Git host (Go's x/crypto/ssh servers skip such lines). Any early line counts, and the server's
    banner too."""
    assert rt.ssh_banner(b"SSH-2.0-x\r\n") and rt.ssh_banner(b"x\r\nSSH-2.0-OpenSSH_9.6\r\n")
    assert not rt.ssh_banner(b"GET / HTTP/1.1\r\n") and not rt.ssh_banner(b"x" * 300 + b"\nSSH-2.0-late")
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(5)
    port = listener.getsockname()[1]
    received = []

    def sshd():  # speaks first, as SSH servers do
        with contextlib.suppress(OSError):
            conn, _ = listener.accept()
            conn.sendall(b"SSH-2.0-Go\r\n")
            conn.settimeout(2)
            data = b""
            with contextlib.suppress(OSError):
                while chunk := conn.recv(4096):
                    data += chunk
            received.append(data)
            conn.close()
    threading.Thread(target=sshd, daemon=True).start()
    server, log = fronting_server(tmp_path, {"allow": {"loopback": [port]},
                                             "ssh": {"block": True, "public_git": ["127.0.0.1"]}},
                                  destination=lambda sock: ("127.0.0.1", port))
    server.attribute = lambda record: None
    pair = socket.socket()
    pair.bind(("127.0.0.1", 0))
    pair.listen(1)
    client = socket.create_connection(pair.getsockname())
    redirected, _ = pair.accept()
    client.sendall(b"x\r\n")  # a junk line, its banner later
    thread = threading.Thread(target=server.handle, args=(redirected,))
    thread.start()
    thread.join(10)
    client.close()
    socket_guard.close_listener(listener)
    assert not any(data for data in received)
    assert '"protocol": "ssh"' in log.read_text() and "public Git host" in log.read_text()


def test_push_options_go_to_the_privacy_check(tmp_path):
    """Review 5 L3 (PoC poc5_push_options.py): the options of git push -o (published by GitLab as merge request
    texts) were passed on unread; they go to the checker with the commands."""
    server, _ = fronting_server(tmp_path, {})
    seen = []
    server.checker = object()
    server.ask_checker = lambda request, *pack: (seen.append(request), {"ok": False, "message": "private"})[1]
    old, new = "0" * 40, "1" * 40
    body = (rt.pkt(f"{old} {new} refs/heads/feature\0report-status push-options\n".encode()) + b"0000"
            + rt.pkt(b"merge_request.create") + rt.pkt(b"merge_request.description=PRIVATE") + b"0000"
            + b"PACK\x00\x00\x00\x02")
    request = (b"POST /a/public.git/git-receive-pack HTTP/1.1\r\nHost: gitlab.com\r\nContent-Type: "
               b"application/x-git-receive-pack-request\r\nContent-Length: %d\r\n\r\n" % len(body)) + body
    upstream, answer = exchange_once(server, request, "gitlab.com")
    assert seen[0]["push_options"] == ["merge_request.create", "merge_request.description=PRIVATE"]
    assert b"merge_request.description" not in upstream and b"refused by the sandbox-ai privacy check" in answer
    # an options list that never ends cannot be checked: refused
    seen.clear()
    cut = body.split(b"PACK")[0][:-4]
    upstream, answer = exchange_once(server, (b"POST /a/public.git/git-receive-pack HTTP/1.1\r\nHost: gitlab.com\r\n"
                                              b"Content-Length: %d\r\n\r\n" % len(cut)) + cut, "gitlab.com")
    assert seen == [] and upstream == b"" and answer.startswith(b"HTTP/1.1 200")  # refused, nothing passed on


class KeepAlive(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def do_GET(self):
        body = b'{"ok": true}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def test_keep_alive_requests_are_not_held_back_by_nagle(tmp_path, pki):
    """The proxy writes a request's or answer's head and body separately: without TCP_NODELAY each second write
    waited for the peer's delayed ACK, some 40 ms per request (100 requests took over 4 s, now well under 1)."""
    upstream = serve(KeepAlive, pki["server"])
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        context = ssl.create_default_context(cafile=str(pki["ca"]))
        with socket.create_connection(("127.0.0.1", proxy.port)) as raw, \
                context.wrap_socket(raw, server_hostname="example.test") as tls:
            begin, buffer = time.monotonic(), b""
            for _ in range(100):
                tls.sendall(b"GET / HTTP/1.1\r\nHost: example.test\r\n\r\n")
                while b'{"ok": true}' not in buffer:
                    buffer += tls.recv(65536)
                buffer = buffer.split(b'{"ok": true}', 1)[1]
            assert time.monotonic() - begin < 2.5
    finally:
        proxy.close()
        upstream.shutdown()



class ClosesIdle(KeepAlive):
    """Closes a connection idle 0.3 s after an answer (LM Studio, Ollama: a few seconds). Its idle time starts with
    the answer, not with the connection: a server that closed before the first request came - the proxy's first
    certificate for the name, an openssl process, took longer than 0.3 s on 3.9's CI of 0.2.84 - is another case
    (no answer at all), and the test's first read then saw the end over and over (a loop until the step was killed)."""

    def do_GET(self):
        super().do_GET()
        self.connection.settimeout(0.3)


@pytest.mark.parametrize("slow_certificate", [0.0, 0.6])
def test_a_connection_the_server_closed_while_idle_is_closed_for_the_client_too(tmp_path, pki, monkeypatch,
                                                                               slow_certificate):
    """OpenCode against a local model server showed "the socket connection was closed unexpectedly": the server
    closed its idle side, the proxy kept the client's open, and the client's next request on it got no answer. Now
    the client's connection closes with the server's, so the client opens a new one for its next request. Also when
    the proxy's certificate for the name comes slowly (SLOW_CERTIFICATE seconds, as on a busy runner)."""
    made = rt.server_certificate
    monkeypatch.setattr(rt, "server_certificate", lambda *args: (time.sleep(slow_certificate), made(*args))[1])
    upstream = serve(ClosesIdle, pki["server"])
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        context = ssl.create_default_context(cafile=str(pki["ca"]))
        with socket.create_connection(("127.0.0.1", proxy.port), timeout=10) as raw, \
                context.wrap_socket(raw, server_hostname="example.test") as tls:
            tls.sendall(b"GET / HTTP/1.1\r\nHost: example.test\r\n\r\n")
            buffer = b""
            while b'{"ok": true}' not in buffer:
                chunk = tls.recv(65536)
                assert chunk, f"closed before the answer: {buffer!r}"
                buffer += chunk
            tls.settimeout(5)
            closed = b""
            try:
                closed = tls.recv(65536)  # the server's idle close reaches the client as its own close
            except ssl.SSLZeroReturnError:
                closed = b""
            assert closed == b""
    finally:
        proxy.close()
        upstream.shutdown()


@pytest.mark.parametrize("connection", ["Content-Length", "keep-alive, Transfer-Encoding", "close, host", "x, Expect",
                                        "Content-Encoding"])
def test_a_connection_header_that_names_a_header_the_proxy_relies_on_never_reaches_the_server(tmp_path, pki, connection):
    """Review 0.2.77 f: "Connection: Content-Length" asks the next hop to drop the header (RFC 9110 7.6.1): a front end
    behind the server (a CDN's edge) forwards the body as the next request - hop-by-hop smuggling. The proxy reads the
    framing it forwards; a request that lets a hop remove it is refused."""
    got = []
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    threading.Thread(target=lambda: got.append(listener.accept()[0].recv(65536)), daemon=True).start()
    proxy = Proxy(tmp_path, pki, listener.getsockname()[1])
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.sendall(f"POST / HTTP/1.1\r\nHost: example.test\r\nConnection: {connection}\r\nContent-Length: 5\r\n"
                           "\r\nhello".encode())
            client.settimeout(3)
            answer = b""
            with contextlib.suppress(OSError):
                while chunk := client.recv(1000):
                    answer += chunk
        time.sleep(0.3)
        assert answer.startswith(b"HTTP/1.1 400"), answer
        assert got in ([], [b""]), got
        assert any(r.get("event") == "denied" and "Connection" in r.get("reason", "") for r in proxy.records())
    finally:
        proxy.close()
        socket_guard.close_listener(listener)


def test_the_ordinary_connection_tokens_pass(tmp_path, pki):
    upstream = serve(Handler, pki["server"])
    proxy = Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        for token in ("close", "TE", "Upgrade", "keep-alive", "TE, keep-alive"):
            answer = https_request(proxy.port, pki["ca"], f"GET /x HTTP/1.1\r\nHost: example.test\r\nConnection: {token}"
                                   "\r\nTE: trailers\r\nConnection: close\r\n\r\n".encode())
            assert answer.startswith(b"HTTP/1.1 200"), (token, answer[:100])
    finally:
        proxy.close()
        upstream.shutdown()


# --- ARTEX (--artex) beside the agent: its own placeholder, no credential of the agent's (review round 3 of 0.2.84) ---

ARTEX_PLACEHOLDER = "sandbox-ai-artex-llm-key-placeholder"


def artex_entry(port, **changes):
    """The --llm entry of ARTEX's own placeholder (artex.proxy_llm_entries): the key on inference paths only."""
    return llm_entry(port, placeholder=ARTEX_PLACEHOLDER, artex=True, loop={"enabled": False}, **changes)


def send_to(proxy, pki, target, headers=b"", method=b"POST"):
    answer = https_request(proxy.port, pki["ca"], method + b" " + target + b" HTTP/1.1\r\nHost: example.test\r\n"
                           + headers + b"Content-Length: 2\r\nConnection: close\r\n\r\n{}")
    assert json.loads(answer.split(b"\r\n\r\n", 1)[1])["path"] == target.decode()  # an answer came
    return EchoHeaders.got


def test_artex_s_placeholder_gets_the_key_on_its_inference_paths_only(tmp_path, pki):
    """ARTEX's model traffic carries a placeholder of its own: the proxy swaps it for the --llm key on the calls ARTEX
    makes (Chat Completions, Responses, Messages, the model list), and on no other path of the server - a prompt-
    injected ARTEX worker gets no key for /v1/files. The agent's own placeholder works as before."""
    upstream = serve(EchoHeaders, pki["server"])
    port = upstream.server_address[1]
    proxy = Proxy(tmp_path, pki, port, {"llm": [llm_entry(port), artex_entry(port)]})
    artex = f"Authorization: Bearer {ARTEX_PLACEHOLDER}\r\n".encode()
    agent = f"Authorization: Bearer {PLACEHOLDER}\r\n".encode()
    try:
        assert send_to(proxy, pki, b"/team/v1/chat/completions", artex)["authorization"] == f"Bearer {LLM_KEY}"
        assert send_to(proxy, pki, b"/team/v1/models", artex, b"GET")["authorization"] == f"Bearer {LLM_KEY}"
        assert send_to(proxy, pki, b"/team/v1/responses", artex)["authorization"] == f"Bearer {LLM_KEY}"
        files = send_to(proxy, pki, b"/team/v1/files", artex)
        assert files["authorization"] == f"Bearer {ARTEX_PLACEHOLDER}" and files["cf"] is None
        assert send_to(proxy, pki, b"/team/v1/files", agent)["authorization"] == f"Bearer {LLM_KEY}"  # (the agent's)
        assert LLM_KEY not in proxy.log.read_text()
    finally:
        proxy.close()
        upstream.shutdown()


def test_artex_s_connections_get_no_git_login_no_api_key_and_no_key_of_the_agent_s(tmp_path, pki):
    """ARTEX shares the agent's network: its connections (its socket's owner is ARTEX's user, config "artex") get no
    Git login, no --api-key or --publish key, and the --llm key only for its own placeholder - never for the agent's
    placeholder or a request without credentials. The same requests from another user (the agent's) get them."""
    upstream = serve(EchoHeaders, pki["server"])
    port = upstream.server_address[1]
    api = "sandbox-ai-api-key-placeholder-DEVTO_API_KEY"
    config = {"llm": [llm_entry(port), artex_entry(port)],
              "git_tokens": [{"host": "example.test", "port": port, "user": "x-access-token", "token": "tok-GIT-7",
                              "loopback": False}],
              "api_keys": [{"host": "example.test", "port": port, "name": "DEVTO_API_KEY", "placeholder": api,
                            "key": "devto-SECRET-0123456789"}]}
    git = base64.b64encode(b"x-access-token:tok-GIT-7").decode()
    for uid, artex in ((os.getuid(), True), (os.getuid() + 1, False)):
        (tmp_path / str(uid)).mkdir()
        proxy = Proxy(tmp_path / str(uid), pki, port, {**config, "artex": {"uid": uid}})
        try:
            refs = send_to(proxy, pki, b"/o/r.git/info/refs?service=git-receive-pack", method=b"GET")
            assert refs["authorization"] == (None if artex else f"Basic {git}")
            key = send_to(proxy, pki, b"/api/articles", f"X-API-Key: {api}\r\n".encode())
            assert key["x-api-key"] == (api if artex else "devto-SECRET-0123456789")
            bare = send_to(proxy, pki, b"/team/v1/models", method=b"GET")
            assert bare["authorization"] == (None if artex else f"Bearer {LLM_KEY}")
            theirs = send_to(proxy, pki, b"/team/v1/chat/completions", f"Authorization: Bearer {PLACEHOLDER}\r\n".encode())
            assert theirs["authorization"] == f"Bearer {PLACEHOLDER if artex else LLM_KEY}"
            own = send_to(proxy, pki, b"/team/v1/chat/completions",
                          f"Authorization: Bearer {ARTEX_PLACEHOLDER}\r\n".encode())
            assert own["authorization"] == f"Bearer {LLM_KEY}"
        finally:
            proxy.close()
    upstream.shutdown()


def test_a_connection_whose_owner_cannot_be_read_gets_no_credential_but_goes_on(tmp_path, pki, monkeypatch):
    """ARTEX review r5-5: with --artex, a connection whose owner the kernel's table does not show (None) was taken for the
    agent's and got its Git login and keys (fail open). Now it gets no credential - it may be ARTEX's - and still goes
    through (the agent's own request is answered, only without the key); its record says why, loudly."""
    upstream = serve(EchoHeaders, pki["server"])
    port = upstream.server_address[1]
    api = "sandbox-ai-api-key-placeholder-DEVTO_API_KEY"
    config = {"llm": [llm_entry(port), artex_entry(port)], "artex": {"uid": os.getuid() + 1},
              "git_tokens": [{"host": "example.test", "port": port, "user": "x-access-token", "token": "tok-GIT-7",
                              "loopback": False}],
              "api_keys": [{"host": "example.test", "port": port, "name": "DEVTO_API_KEY", "placeholder": api,
                            "key": "devto-SECRET-0123456789"}]}
    git = base64.b64encode(b"x-access-token:tok-GIT-7").decode()
    for owner in (None, os.getuid()):
        monkeypatch.setattr(rt, "socket_owner_uid", lambda local, remotes, proc=None, owner=owner: owner)
        (tmp_path / str(owner)).mkdir()
        proxy = Proxy(tmp_path / str(owner), pki, port, config)
        try:
            refs = send_to(proxy, pki, b"/o/r.git/info/refs?service=git-receive-pack", method=b"GET")
            assert refs["authorization"] == (None if owner is None else f"Basic {git}")
            key = send_to(proxy, pki, b"/api/articles", f"X-API-Key: {api}\r\n".encode())
            assert key["x-api-key"] == (api if owner is None else "devto-SECRET-0123456789")
            theirs = send_to(proxy, pki, b"/team/v1/chat/completions", f"Authorization: Bearer {PLACEHOLDER}\r\n".encode())
            assert theirs["authorization"] == f"Bearer {PLACEHOLDER if owner is None else LLM_KEY}"
            said = [r for r in proxy.records(wait=5, until=lambda r: r.get("event") == "http") if r.get("event") == "http"]
            unknown = [r for r in said if r.get("artex_owner") == "unknown"]
            assert (len(unknown) == len(said)) if owner is None else not unknown, said
        finally:
            proxy.close()
    upstream.shutdown()


def test_the_owner_of_a_connection_is_read_from_the_kernel_s_socket_table(tmp_path):
    """socket_owner_uid: the uid of the TCP socket with that local end and one of those remote ends (/proc/net/tcp,
    tcp6), the real table for a real connection; None for an end nobody has."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    with socket.create_connection(listener.getsockname()) as client:
        accepted, peer = listener.accept()
        with accepted:
            assert rt.socket_owner_uid(peer, [accepted.getsockname()]) == os.getuid()
            assert rt.socket_owner_uid(peer, [("127.0.0.1", 1)]) is None
            assert rt.socket_owner_uid(("127.0.0.1", 1), [accepted.getsockname()]) is None
    listener.close()
