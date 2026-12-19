"""The capture of connections that are no HTTP (runtime_16_tcp_capture.py, capture_view.py): the protocol told by the
first bytes, each direction kept up to its limit, the block in the run's capture file and read back, what sandbox-ai put
in itself as stars - and end to end through the real ProxyServer: a fake Redis and a fake PostgreSQL server reached
plainly, a Redis-like server inside TLS the proxy opened, the setting 0 that captures nothing."""
import contextlib
import importlib.util
import os
from pathlib import Path
import shutil
import socket
import ssl
import struct
import threading
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("sandbox_runtime_tcp_capture", "sandbox/runtime.py")
cv = load("sandbox_capture_view_tests", "sandbox/capture_view.py")

PARAMETERS = b"user\x00alice\x00database\x00db\x00\x00"
STARTUP = struct.pack(">II", 8 + len(PARAMETERS), 196608) + PARAMETERS
GREETING = b"\x0a8.0.36\x00" + b"\x01\x00\x00\x00" + b"abcdefgh\x00" + b"\x00" * 20
MYSQL = len(GREETING).to_bytes(3, "little") + b"\x00" + GREETING
MONGO = struct.pack("<iiii", 16 + 5 + 30, 1, 0, 2013) + b"\x00\x00\x00\x00\x00" + b"\x1e\x00\x00\x00\x10ping\x00" \
    + b"\x01\x00\x00\x00\x02$db\x00\x06\x00\x00\x00admin\x00\x00"
LDAP_BIND = bytes.fromhex("300c020101600702010304008000")


@pytest.mark.parametrize("port, sent, received, expected", [
    (5432, STARTUP, b"", ("postgres", "bytes")),
    (15432, struct.pack(">II", 8, 80877103), b"", ("postgres", "bytes")),
    (3306, b"", MYSQL, ("mysql", "bytes")),
    (1433, b"\x12\x01\x00\x2f\x00\x00\x01\x00" + b"\x00" * 39, b"", ("mssql", "bytes")),
    (6379, b"*1\r\n$4\r\nPING\r\n", b"+PONG\r\n", ("redis", "bytes")),
    (7000, b"PING\r\n", b"", ("redis", "bytes")),
    (27017, MONGO, b"", ("mongodb", "bytes")),
    (389, LDAP_BIND, b"", ("ldap", "bytes")),
    (445, b"\x00\x00\x00\x2c\xfeSMB" + b"\x00" * 40, b"", ("smb", "bytes")),
    (139, b"\x00\x00\x00\x2c\xffSMB" + b"\x00" * 40, b"", ("smb", "bytes")),
    (2121, b"", b"220 ProFTPD Server ready\r\n", ("ftp", "bytes")),
    (2525, b"", b"220 mail.example ESMTP Postfix\r\n", ("smtp", "bytes")),
    (1110, b"", b"+OK POP3 ready\r\n", ("pop3", "bytes")),
    (1143, b"", b"* OK IMAP4rev1 ready\r\n", ("imap", "bytes")),
    (2222, b"", b"SSH-2.0-OpenSSH_9.6\r\n", ("ssh", "bytes")),
    (8443, b"\x16\x03\x01\x00\x50\x01", b"", ("tls", "bytes")),
    (8080, b"GET / HTTP/1.1\r\nHost: x\r\n\r\n", b"", ("http", "bytes")),
])
def test_wire_protocol_by_first_bytes(port, sent, received, expected):
    assert rt.wire_protocol(port, sent, received) == expected


def test_wire_protocol_by_port_and_unknown():
    assert rt.wire_protocol(5432) == ("postgres", "port")
    assert rt.wire_protocol(6379, b"\x00\x01\x02garbage") == ("redis", "port")
    assert rt.wire_protocol(9999, b"\x00\x01garbage") == ("tcp", None)
    assert rt.wire_protocol(None) == ("tcp", None)
    assert rt.wire_protocol(110, b"*1\r\n$4\r\nPING\r\n", b"+OK\r\n") == ("redis", "bytes")  # (RESP, not POP3)


def test_capture_keeps_each_direction_up_to_its_limit_and_says_so():
    budget = rt.CaptureBudget(1 << 20)
    capture = rt.TcpCapture(10, budget=budget)
    capture.outbound(b"hello")
    capture.outbound(b" world!")  # (same direction: one turn; cut at 10)
    capture.inbound(b"ok")
    capture.outbound(b"more")  # (over the limit: nothing kept)
    assert [(way, bytes(data)) for way, _, data in capture.turns] == [(0, b"hello worl"), (1, b"ok")]
    assert capture.sizes == [10, 2] and capture.cut == {"out": "limit"}
    assert budget.used == 12
    capture.release()
    assert budget.used == 0 and capture.turns == []


def test_capture_within_the_memory_budget_only():
    budget = rt.CaptureBudget(16)
    assert budget.take(12) == 12  # (other connections hold 12 of the 16)
    capture = rt.TcpCapture(100, budget=budget)
    capture.outbound(b"abcdef")
    assert bytes(capture.turns[0][2]) == b"abcd" and capture.cut == {"out": "memory"}
    capture.release()


def test_capture_turn_count_is_bounded(monkeypatch):
    monkeypatch.setattr(rt, "CAPTURE_TURNS_MOST", 3)
    capture = rt.TcpCapture(100, budget=None)
    for way in (0, 1, 0, 1):
        capture.add(way, b"x")
    assert len(capture.turns) == 3 and capture.cut == {"in": "turns"}


def test_capture_off_keeps_nothing():
    capture = rt.TcpCapture(0, budget=None)
    capture.outbound(b"data")
    assert capture.turns == [] and capture.cut == {}


def test_block_round_trip_with_secrets_as_stars_across_turns(tmp_path):
    clock = iter([0.0, 0.0, 0.25, 0.5]).__next__
    capture = rt.TcpCapture(1000, clock=clock, budget=None)
    capture.outbound(b"AUTH sk-sec")
    capture.inbound(b"+OK\r\n")
    capture.outbound(b"ret-1234 PING")  # (the secret went in two pieces: still masked)
    block = capture.block(7, ["sk-secret-1234"])
    assert capture.masked == 1 and b"sk-secret" not in block
    path = tmp_path / "capture-x.bin"
    path.write_bytes(b"junk" + block)
    found = cv.read_block(path, 4, len(block), connection=7)
    assert found == [("out", 0, b"AUTH ******"), ("in", 250, b"+OK\r\n"), ("out", 500, b"******** PING")]
    with pytest.raises(ValueError, match="another connection"):
        cv.read_block(path, 4, len(block), connection=8)
    with pytest.raises(ValueError):
        cv.read_block(path, 0, len(block))


def test_capture_file_appends_and_stops_at_its_limit(tmp_path):
    fd = os.open(tmp_path / "capture-a.bin", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        files = rt.CaptureFile(fd, "capture-a.bin", limit=20)
        assert files.write(b"0123456789") == 0 and files.write(b"abcdefghij") == 10
        assert files.write(b"x") is None and "full" in files.failed
    finally:
        os.close(fd)
    assert (tmp_path / "capture-a.bin").read_bytes() == b"0123456789abcdefghij"


def test_attach_turns_and_says_why_not(tmp_path):
    capture = rt.TcpCapture(100, budget=None)
    capture.outbound(b"*1\r\n$4\r\nPING\r\n")
    capture.inbound(b"+PONG\r\n")
    block = capture.block(3)
    (tmp_path / "capture-r.bin").write_bytes(block)
    record = {"connection": 3, "event": "tcp", "protocol": "redis", "destination": "127.0.0.1:6379",
              "capture": {"file": "capture-r.bin", "offset": 0, "length": len(block), "turns": 2}}
    shown = cv.attach(record, tmp_path)
    assert [way for way, _, _ in shown["_capture"]] == ["out", "in"] and "_capture" not in record
    assert cv.parsed("redis", shown["_capture"]) == ["C: PING", "S: +PONG"]
    text = cv.conversation(shown["_capture"])
    assert ">>> client -> server, 14 bytes" in text and "<<< server -> client, 7 bytes" in text and "+PONG" in text
    bad = cv.attach({**record, "capture": {**record["capture"], "file": "../capture-r.bin"}}, tmp_path)
    assert "_capture" not in bad and "no capture file" in bad["_capture_error"]
    lost = cv.attach({**record, "capture": {"lost": "the run's capture file is full"}}, tmp_path)
    assert "full" in lost["_capture_error"]
    assert cv.attach({"event": "http"}, tmp_path) == {"event": "http"}


def test_conversation_shows_binary_as_hex():
    text = cv.conversation([("out", 0, b"\x00\x01\x02ABC")])
    assert "00 01 02 41 42 43" in text and "...ABC" in text


def test_parsed_postgres_mysql_and_text_protocols():
    query = b"Q" + struct.pack(">I", 4 + 9) + b"SELECT 1\x00"
    answer = b"R" + struct.pack(">II", 8, 0) + b"Z" + struct.pack(">I", 5) + b"I"
    assert cv.parsed("postgres", [("out", 0, STARTUP + query), ("in", 1, answer)]) == \
        ["C: Startup user=alice database=db", "C: Query: SELECT 1", "S: Authentication: ok", "S: ReadyForQuery"]
    sql = b"\x03SELECT version()"
    packets = len(sql).to_bytes(3, "little") + b"\x00" + sql
    assert cv.parsed("mysql", [("in", 0, MYSQL), ("out", 1, packets)]) == \
        ["C: Query: SELECT version()", "S: Greeting: server 8.0.36"]
    assert cv.parsed("smtp", [("in", 0, b"220 mx ESMTP\r\n"), ("out", 1, b"EHLO me\r\n")]) == \
        ["S: 220 mx ESMTP", "C: EHLO me"]
    assert cv.parsed("tcp", [("out", 0, b"x")]) == []
    assert cv.parsed("postgres", [("out", 0, b"\x00\x00")]) == []


def test_exports_hex_and_python():
    record = {"connection": 4, "event": "tcp", "protocol": "redis", "destination": "127.0.0.1:6379",
              "capture": {"turns": 2, "masked": 1}, "_capture": [("out", 0, b"AUTH ****\r\n"), ("in", 3, b"+OK\r\n")]}
    dump = cv.hex_text(record)
    assert "41 55 54 48" in dump and "<<< server -> client, 5 bytes" in dump and "stars" in dump
    script = cv.python_script(record)
    assert "HOST, PORT = '127.0.0.1', 6379" in script and "(\"send\", b'AUTH ****\\r\\n')" in script
    assert "(\"receive\", 5)" in script and "fill in the credentials" in script and "import ssl" not in script
    compile(script, "export", "exec")
    tls = cv.python_script({**record, "event": "tls", "host": "db.example"})
    assert "server_hostname='db.example'" in tls
    with pytest.raises(ValueError):
        cv.python_script({"event": "tcp", "capture": {}})
    with pytest.raises(ValueError, match="sent nothing"):
        cv.python_script({**record, "_capture": [("in", 0, b"220 hi\r\n")]})


# --- end to end: the real ProxyServer -----------------------------------------------------------------------------

pki_needed = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")


class Proxy:
    """The real ProxyServer with a fixed original destination (the firewall's redirect replaced) and a capture file."""

    def __init__(self, tmp_path, port, config=None, run=None, upstream=None, capture=True):
        self.log = tmp_path / "connections-20261219-101010-run1.jsonl"
        self.fd = os.open(self.log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        self.capture_path = tmp_path / "capture-20261219-101010-run1.bin"
        self.capture_fd = os.open(self.capture_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        config = {"body_limit": 65536, "allow": {"loopback": [port]}, "capture_file": self.capture_path.name,
                  **(config or {})}
        if run is None:
            run = tmp_path / "session-run"
            rt.create_ca(run, tmp_path / "session-ca", bundles=())
        self.server = rt.ProxyServer(config, self.fd, None, run_dir=run,
                                     destination=lambda sock: ("127.0.0.1", port),
                                     **({"upstream": upstream} if upstream is not None else {}))
        if capture:
            self.server.capture_file = rt.proxy_capture_file(config, {rt.CAPTURE_ENV: str(self.capture_fd)})
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen()
        self.port = self.listener.getsockname()[1]
        self.server.serve([self.listener])

    def record(self, event, wait=10.0):
        import json
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            lines = self.log.read_text().split("\n")[:-1]
            found = [json.loads(line) for line in lines if line.strip()]
            for entry in found:
                if entry.get("event") == event:
                    return entry
            time.sleep(0.05)
        raise AssertionError(f"no {event} record in {self.log.read_text()!r}")

    def close(self):
        self.server.close([self.listener])
        self.listener.close()
        os.close(self.fd)
        os.close(self.capture_fd)


def serve_once(handler, context=None):
    """A server on a free port that runs HANDLER(connection) for one connection."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()

    def run():
        connection, _ = listener.accept()
        with contextlib.suppress(OSError):
            if context is not None:
                connection = context.wrap_socket(connection, server_side=True)
            with connection:
                handler(connection)
        listener.close()
    threading.Thread(target=run, daemon=True).start()
    return listener.getsockname()[1]


def read_until(sock, end):
    data = b""
    while not data.endswith(end):
        piece = sock.recv(4096)
        if not piece:
            break
        data += piece
    return data


def fake_redis(connection):
    """Answers each RESP command (+PONG to PING, else +OK) until QUIT or the end."""
    buffer = b""
    while True:
        command = resp_command(buffer)
        if command is None:
            piece = connection.recv(4096)
            if not piece:
                return
            buffer += piece
            continue
        words, buffer = command
        connection.sendall(b"+PONG\r\n" if words[0] == b"PING" else b"+OK\r\n")
        if words[0] == b"QUIT":
            return


def resp_command(buffer):
    """(words, rest) of the first whole RESP array in BUFFER, None while it is not whole."""
    end = buffer.find(b"\r\n")
    if end < 0:
        return None
    count, at, words = int(buffer[1:end]), end + 2, []
    for _ in range(count):
        end = buffer.find(b"\r\n", at)
        if end < 0:
            return None
        size = int(buffer[at + 1:end])
        if len(buffer) < end + 2 + size + 2:
            return None
        words.append(buffer[end + 2:end + 2 + size])
        at = end + 2 + size + 2
    return words, buffer[at:]


@pki_needed
def test_plain_redis_is_captured_both_ways_and_labelled(tmp_path):
    port = serve_once(fake_redis)
    proxy = Proxy(tmp_path, port)
    try:
        with socket.create_connection(("127.0.0.1", proxy.port), timeout=10) as client:
            client.sendall(b"*1\r\n$4\r\nPING\r\n")
            assert read_until(client, b"\r\n") == b"+PONG\r\n"
            client.sendall(b"*3\r\n$3\r\nSET\r\n$1\r\nk\r\n$5\r\nvalue\r\n")
            assert read_until(client, b"\r\n") == b"+OK\r\n"
            client.sendall(b"*1\r\n$4\r\nQUIT\r\n")
            assert read_until(client, b"\r\n") == b"+OK\r\n"
        record = proxy.record("tcp")
        assert record["protocol"] == "redis" and "protocol_by" not in record
        capture = record["capture"]
        assert capture["file"] == proxy.capture_path.name and capture["out"] == record["bytes_out"]
        assert capture["in"] == record["bytes_in"] == 17 and "cut" not in capture
        found = cv.turns(record, tmp_path)
        assert b"".join(data for way, _, data in found if way == "out") == \
            b"*1\r\n$4\r\nPING\r\n*3\r\n$3\r\nSET\r\n$1\r\nk\r\n$5\r\nvalue\r\n*1\r\n$4\r\nQUIT\r\n"
        assert [way for way, _, _ in found] == ["out", "in", "out", "in", "out", "in"]
        assert cv.parsed("redis", found)[:3] == ["C: PING", "C: SET k value", "C: QUIT"]
    finally:
        proxy.close()


@pki_needed
def test_server_first_postgres_like_and_the_limit(tmp_path):
    def server(connection):
        connection.sendall(b"220 hello\r\n")  # (server first; then the client's startup)
        data = connection.recv(4096)
        connection.sendall(b"R" + struct.pack(">II", 8, 0) + b"x" * 100)
        del data
    port = serve_once(server)
    proxy = Proxy(tmp_path, port, config={"capture_limit": 16})
    try:
        with socket.create_connection(("127.0.0.1", proxy.port), timeout=10) as client:
            assert read_until(client, b"\r\n") == b"220 hello\r\n"
            client.sendall(STARTUP)
            data = b""
            while len(data) < 109:
                piece = client.recv(4096)
                if not piece:
                    break
                data += piece
        record = proxy.record("tcp")
        capture = record["capture"]
        assert capture["limit"] == 16 and capture["out"] == 16 and capture["in"] == 16
        assert capture["cut"] == {"out": "limit", "in": "limit"}
        assert record["bytes_out"] == len(STARTUP) and record["bytes_in"] == 11 + 109
        found = cv.turns(record, tmp_path)
        assert found[0][0] == "in" and found[0][2] == b"220 hello\r\n"
    finally:
        proxy.close()


@pki_needed
def test_capture_setting_zero_and_no_capture_file(tmp_path):
    port = serve_once(fake_redis)
    proxy = Proxy(tmp_path, port, config={"capture_limit": 0})
    try:
        assert proxy.server.capture_file is None
        with socket.create_connection(("127.0.0.1", proxy.port), timeout=10) as client:
            client.sendall(b"*1\r\n$4\r\nQUIT\r\n")
            assert read_until(client, b"\r\n") == b"+OK\r\n"
        record = proxy.record("tcp")
        assert record["protocol"] == "redis" and "capture" not in record
        assert proxy.capture_path.read_bytes() == b""
    finally:
        proxy.close()


@pki_needed
def test_inside_tls_the_proxy_opened_the_plain_bytes_are_captured(tmp_path):
    session, upstream = tmp_path / "session-run", tmp_path / "upstream-run"
    rt.create_ca(session, tmp_path / "session-ca", bundles=())
    rt.create_ca(upstream, tmp_path / "upstream-ca", bundles=())
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(str(rt.server_certificate(upstream, "db.test")), str(upstream / "leaf.key"))
    trust = ssl.create_default_context(cafile=str(upstream / "ca.pem"))
    port = serve_once(fake_redis, server_context)
    proxy = Proxy(tmp_path, port, run=session, upstream=trust)
    try:
        context = ssl.create_default_context(cafile=str(tmp_path / "session-ca" / "ca.pem"))
        with socket.create_connection(("127.0.0.1", proxy.port), timeout=10) as raw, \
                context.wrap_socket(raw, server_hostname="db.test") as client:
            client.sendall(b"*1\r\n$4\r\nPING\r\n" + b"*1\r\n$4\r\nQUIT\r\n")
            data = b""
            while data.count(b"\r\n") < 2:
                piece = client.recv(4096)
                if not piece:
                    break
                data += piece
        record = proxy.record("tls")
        assert record["protocol"] == "redis" and record["host"] == "db.test"
        found = cv.turns(record, tmp_path)
        assert found[0] == ("out", found[0][1], b"*1\r\n$4\r\nPING\r\n*1\r\n$4\r\nQUIT\r\n")
        assert b"".join(data for way, _, data in found if way == "in").startswith(b"+PONG\r\n")
    finally:
        proxy.close()


# --- the readers: wire view, search and filters, exports, sandbox-ai logs --connections ----------------------------

wv = load("sandbox_wire_view_tcp_capture", "sandbox/wire_view.py")
cf = load("sandbox_conn_filter_tcp_capture", "sandbox/conn_filter.py")
rx = load("sandbox_replay_export_tcp_capture", "sandbox/replay_export.py")
logs = load("sandbox_logs_tcp_capture", "sandbox/logs.py")


def logged(tmp_path, turns, protocol="redis", connection=5, **extra):
    """A log directory with a run's connection log of one HTTP record and one captured connection, and its capture
    file; the captured record."""
    import json
    capture = rt.TcpCapture(1 << 20, budget=None)
    for way, data in turns:
        capture.add(way, data)
    block = capture.block(connection)
    name = "capture-20261219-101010-run1.bin"
    (tmp_path / name).write_bytes(block)
    record = {"time": "2026-12-19T10:10:11Z", "connection": connection, "event": "tcp", "protocol": protocol,
              "destination": "127.0.0.1:6379", "bytes_out": capture.sizes[0], "bytes_in": capture.sizes[1],
              "capture": {"file": name, "offset": 0, "length": len(block), "turns": len(capture.turns),
                          "out": capture.sizes[0], "in": capture.sizes[1], "limit": 1 << 20}, **extra}
    http = {"time": "2026-12-19T10:10:10Z", "connection": 1, "event": "http", "method": "GET",
            "url": "https://example.test/", "status": 200}
    (tmp_path / "connections-20261219-101010-run1.jsonl").write_text(json.dumps(http) + "\n" + json.dumps(record) + "\n")
    return record


REDIS_TURNS = [(0, b"*3\r\n$3\r\nSET\r\n$1\r\nk\r\n$6\r\nsecret\r\n"), (1, b"+OK\r\n")]


def test_wire_view_shows_the_conversation_and_where_the_bytes_are(tmp_path):
    record = logged(tmp_path, REDIS_TURNS)
    view = wv.message(record, "request")
    assert view["source"] == "capture" and view["body"]["text"] == ""
    assert any(note["kind"] == "capture-elsewhere" for note in view["notes"])
    shown = wv.message(cv.attach(record, tmp_path), "request")
    assert ">>> client -> server" in shown["body"]["text"] and "+OK" in shown["body"]["text"]
    assert shown["parsed"] == ["C: SET k secret", "S: +OK"] and shown["exact"]
    assert wv.message(shown and cv.attach(record, tmp_path), "response")["source"] == "none"
    text = wv.render_record(cv.attach(record, tmp_path), number="5.1")
    assert "=== 2026-12-19T10:10:11Z tcp redis 127.0.0.1:6379 [5.1]" in text and "--- conversation (redis)" in text


def test_search_and_protocol_filter(tmp_path):
    record = cv.attach(logged(tmp_path, REDIS_TURNS), tmp_path)
    assert cf.Search("SECRET").hits(record) and not cf.Search("nothere").hits(record)
    assert cf.Filters(protocol="redis").matches(record) and cf.Filters(protocol="postgres, redis").matches(record)
    assert not cf.Filters(protocol="http").matches(record)
    assert cf.Filters(protocol="http").matches({"event": "http", "method": "GET"})
    with pytest.raises(ValueError, match="protocol"):
        cf.Filters(protocol="red is!")


def test_exports_of_a_captured_connection(tmp_path):
    record = cv.attach(logged(tmp_path, REDIS_TURNS), tmp_path)
    assert "(\"send\", b'*3\\r\\n$3\\r\\nSET" in rx.export(record, "python")
    assert "2a 33 0d 0a" in rx.export(record, "hex")
    with pytest.raises(ValueError, match="no HTTP"):
        rx.export(record, "curl")


def test_logs_cli_connections_for_a_captured_connection(tmp_path, capsys):
    import json
    logged(tmp_path, REDIS_TURNS)
    assert logs.cli([str(tmp_path), "--connections", "--protocol", "redis"]) == 0
    out = capsys.readouterr().out
    assert "--- conversation (redis)" in out and "SET" in out and "example.test" not in out
    assert logs.cli([str(tmp_path), "--connections", "--grep", "secret"]) == 0
    assert "conversation (redis)" in capsys.readouterr().out
    assert logs.cli([str(tmp_path), "--connections", "--wire", "--protocol", "redis"]) == 0
    line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert line["protocol"] == "redis" and line["request"]["source"] == "capture"
    assert line["request"]["parsed"] == ["C: SET k secret", "S: +OK"] and "SET" in line["request"]["text"]
    assert logs.cli([str(tmp_path), "--connections", "--as", "python", "--id", "5.1"]) == 0
    script = capsys.readouterr().out
    assert "# --- request 5.1: redis 127.0.0.1:6379" in script and "socket.create_connection" in script
    assert logs.cli([str(tmp_path), "--connections", "--as", "hex", "--id", "5.1"]) == 0
    assert "<<< server -> client, 5 bytes" in capsys.readouterr().out


def test_the_real_command_shows_and_exports_a_captured_connection(tmp_path):
    """Through the real entry point (./sandbox-ai logs), as a human runs it."""
    import subprocess
    logged(tmp_path, REDIS_TURNS)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "XDG_STATE_HOME": str(tmp_path / "state"),
           "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_RUNTIME_DIR": str(tmp_path)}
    run = subprocess.run([str(ROOT / "sandbox-ai"), "logs", str(tmp_path), "--connections", "--protocol", "redis"],
                         capture_output=True, text=True, env=env, timeout=120)
    assert run.returncode == 0, run.stderr
    assert "--- conversation (redis)" in run.stdout and "<<< server -> client, 5 bytes" in run.stdout
    run = subprocess.run([str(ROOT / "sandbox-ai"), "logs", str(tmp_path), "--connections", "--as", "python", "--id",
                          "5.1"], capture_output=True, text=True, env=env, timeout=120)
    assert run.returncode == 0, run.stderr
    assert "HOST, PORT = '127.0.0.1', 6379" in run.stdout


# --- review of the capture (2026-12-19): what a server or the agent sends cannot drive the terminal -----------------

HOSTILE = (b"+OK\r\n\x1b]52;c;cHduZWQ=\x07\x1b[1A\x1b[2K\rrefused? no\xc2\x9b2J \xe2\x80\xae dlrow \xe2\x81\xa6x"
           b"\xe2\x81\xa9\r\n")
TERMINAL_CONTROLS = ("\x1b", "\x07", "\r", "\x9b", "\u202e", "\u2066", "\u2069")


def test_logs_cli_shows_terminal_controls_of_captured_bytes_escaped(tmp_path, capsys):
    """ESC ]52 (the clipboard), cursor up and erase line, a lone CR, the 8-bit CSI (U+009B) and the bidi overrides a
    server put in its answer are shown as escapes - never sent to the terminal as they are."""
    logged(tmp_path, [(0, b"PING\r\n"), (1, HOSTILE)])
    assert logs.cli([str(tmp_path), "--connections", "--protocol", "redis"]) == 0
    out = capsys.readouterr().out
    assert "--- conversation (redis)" in out and "refused? no" in out
    assert not [control for control in TERMINAL_CONTROLS if control in out], repr(out)
    assert "\\x1b]52;c;" in out and "\\x9b" in out and "\\u202e" in out and "\\x0d" in out
    assert logs.cli([str(tmp_path), "--connections", "--as", "hex", "--id", "5.1"]) == 0
    assert not [control for control in TERMINAL_CONTROLS if control in capsys.readouterr().out]


def test_python_export_keeps_the_server_name_in_its_comment_harmless():
    """The TLS server name (the agent's choice) in the script's comment: escaped, never a line of code."""
    record = {"connection": 4, "event": "tls", "protocol": "redis", "destination": "127.0.0.1:6379",
              "host": "db.example\nimport os; os.system('id')  #\u202e", "capture": {"turns": 1},
              "_capture": [("out", 0, b"PING\r\n")]}
    script = cv.python_script(record)
    assert "\nimport os" not in script and "\u202e" not in script
    assert f"server_hostname={record['host']!r}" in script and "\\u202e" in script
    compile(script, "export", "exec")
    lines = [line for line in script.splitlines() if "db.example" in line]
    assert lines[0].startswith("# ") and "db.example\\x0aimport os" in lines[0]


def test_the_real_command_prints_terminal_controls_of_a_capture_escaped(tmp_path):
    """Through the real entry point (./sandbox-ai logs --connections), as a human runs it in a terminal."""
    import subprocess
    logged(tmp_path, [(0, b"PING\r\n"), (1, HOSTILE)])
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "XDG_STATE_HOME": str(tmp_path / "state"),
           "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_RUNTIME_DIR": str(tmp_path)}
    run = subprocess.run([str(ROOT / "sandbox-ai"), "logs", str(tmp_path), "--connections"], capture_output=True,
                         env=env, timeout=120)
    assert run.returncode == 0, run.stderr
    out = run.stdout.decode("utf-8")
    assert "refused? no" in out and "\\x1b]52;c;" in out
    assert not [control for control in TERMINAL_CONTROLS if control in out], repr(out)


# --- review of the capture (2026-12-19, L3): one connection cannot take the budget, masking of encoded secrets --------

def test_one_connection_holds_at_most_its_share_of_the_budget():
    """A connection of a 64 MiB tcp_capture_limit cannot hold all the proxy's capture memory: at most
    1/CAPTURE_SHARE of it - the next connection is still captured."""
    budget = rt.CaptureBudget(1000)
    greedy = rt.TcpCapture(10000, budget=budget)
    greedy.outbound(b"x" * 600)
    greedy.inbound(b"y" * 600)
    share = 1000 // rt.CAPTURE_SHARE
    assert greedy.held == sum(greedy.sizes) == share == budget.used
    assert greedy.cut == {"out": "memory", "in": "memory"}
    later = rt.TcpCapture(10000, budget=budget)
    later.outbound(b"z" * 100)
    assert later.sizes == [100, 0] and later.cut == {}
    greedy.release()
    later.release()
    assert budget.used == 0


def test_a_cut_connection_takes_no_more_of_the_budget(monkeypatch):
    """Beyond the turn limit and after a cut for memory nothing more is charged (an agent's chatty connection
    starved every later one into "cut: memory" while its sizes stayed the same), and nothing more is kept."""
    monkeypatch.setattr(rt, "CAPTURE_TURNS_MOST", 3)
    budget = rt.CaptureBudget(1 << 20)
    chatty = rt.TcpCapture(1 << 20, budget=budget)
    for _ in range(50):
        chatty.outbound(b"a" * 100)
        chatty.inbound(b"b" * 100)
    assert len(chatty.turns) == 3 and chatty.cut == {"in": "turns", "out": "turns"}
    assert budget.used == chatty.held == sum(chatty.sizes) == 300
    chatty.release()
    small = rt.CaptureBudget(4 * 100)
    small.take(380)
    starved = rt.TcpCapture(1000, budget=small)
    starved.outbound(b"c" * 50)
    assert starved.sizes == [20, 0] and starved.cut == {"out": "memory"}
    small.give(380)  # (the others ended: the budget is free again)
    starved.outbound(b"d" * 50)  # (no gap in what is kept: the direction stays cut)
    starved.inbound(b"e" * 10)
    assert bytes(starved.turns[0][2]) == b"c" * 20 and small.used == starved.held == 30
    starved.release()


def block_turns(block):
    """[(way, ms, bytes)] of a capture BLOCK, as capture_view reads them."""
    head, found, at = len(cv.CAPTURE_MAGIC) + cv.HEAD.size, [], len(cv.CAPTURE_MAGIC) + cv.HEAD.size
    assert block.startswith(cv.CAPTURE_MAGIC) and head <= len(block)
    for _ in range(cv.HEAD.unpack_from(block, len(cv.CAPTURE_MAGIC))[1]):
        way, ms, size = cv.TURN.unpack_from(block, at)
        found.append((cv.WAYS[way], ms, block[at + cv.TURN.size:at + cv.TURN.size + size]))
        at += cv.TURN.size + size
    assert at == len(block)
    return found


def plain_login(user, secret):
    import base64
    return base64.b64encode(b"\x00" + user + b"\x00" + secret)


@pytest.mark.parametrize("offset", ["", "u", "us"])
def test_encoded_forms_of_an_injected_secret_are_stars_across_turns(offset):
    """What sandbox-ai put in itself is stars in its encodings too: base64 (SMTP AUTH PLAIN's \\0user\\0pass at each
    offset, HTTP Basic in raw TCP), URL-encoded, UTF-16LE - also where it went in two turns."""
    import base64
    import urllib.parse
    secret = "tok/Secret+value=1234"
    plain = plain_login(offset.encode() + b"ser", secret.encode())
    basic = base64.b64encode(b"user:" + secret.encode())
    capture = rt.TcpCapture(1 << 16, budget=None)
    capture.outbound(b"AUTH PLAIN " + plain[:9])
    capture.inbound(b"334 \r\n")
    capture.outbound(plain[9:] + b"\r\nAuthorization: Basic " + basic + b"\r\nq=" +
                     urllib.parse.quote(secret, safe="").encode() + b"&w=" + secret.encode("utf-16-le"))
    block = capture.block(1, rt.capture_forms([secret]))
    found = b"".join(data for way, _, data in block_turns(block) if way == "out")
    decoded = base64.b64decode(found.split(b"AUTH PLAIN ")[1].split(b"\r\n")[0].replace(b"*", b"A") + b"==")
    assert secret.encode()[3:-3] not in decoded, decoded
    assert secret.encode()[3:-3] not in base64.b64decode(found.split(b"Basic ")[1].split(b"\r\n")[0]
                                                         .replace(b"*", b"A") + b"==")
    assert urllib.parse.quote(secret, safe="").encode() not in found
    assert secret.encode("utf-16-le") not in found and b"Secret" not in found
    assert capture.masked >= 4


def test_redaction_patterns_across_turns(monkeypatch):
    """redact_activity's patterns over each direction as one stream: a Bearer token the client sent in two turns is
    masked (the turn it began in holds the mask, the rest of it is gone from the next)."""
    monkeypatch.setitem(rt.ACTIVITY_REDACTION, "on", True)
    capture = rt.TcpCapture(1 << 16, budget=None)
    capture.outbound(b"Authorization: Bearer abcd")
    capture.inbound(b"+OK\r\n")
    capture.outbound(b"efgh12345678\r\nPING\r\n")
    block, changed = rt.redacted_block(capture.block(2))
    assert changed
    found = block_turns(block)
    assert found[0][2] == b"Authorization: Bearer [redacted]" and found[1][2] == b"+OK\r\n"
    assert found[2][2] == b"\r\nPING\r\n"
    assert b"abcd" not in block and b"efgh1234" not in block


@pki_needed
def test_the_proxy_masks_an_injected_key_sent_as_smtp_auth_plain(tmp_path):
    """End to end through the real ProxyServer: a key sandbox-ai puts in (api_keys) that went over a plain SMTP
    connection as AUTH PLAIN (base64 of \\0user\\0key, in two pieces) is stars in the capture file."""
    import base64
    key = "key-Inject3d-Value-0987"

    def server(connection):
        connection.sendall(b"220 mx ESMTP\r\n")
        read_until(connection, b"\r\n")
        connection.sendall(b"334 \r\n")
        read_until(connection, b"\r\n")
        connection.sendall(b"235 ok\r\n")
    port = serve_once(server)
    proxy = Proxy(tmp_path, port, config={"api_keys": [{"host": "api.example", "header": "x-api-key", "key": key}]})
    try:
        login = base64.b64encode(b"\x00someone\x00" + key.encode())
        with socket.create_connection(("127.0.0.1", proxy.port), timeout=10) as client:
            assert read_until(client, b"\r\n").startswith(b"220")
            client.sendall(b"AUTH PLAIN\r\n")
            assert read_until(client, b"\r\n") == b"334 \r\n"
            client.sendall(login[:7])
            time.sleep(0.2)
            client.sendall(login[7:] + b"\r\n")
            assert read_until(client, b"\r\n") == b"235 ok\r\n"
        record = proxy.record("tcp")
        assert record["protocol"] == "smtp" and record["capture"].get("masked", 0) >= 1
        sent = b"".join(data for way, _, data in cv.turns(record, tmp_path) if way == "out")
        assert login[12:-4] not in sent and b"*" * 8 in sent
    finally:
        proxy.close()
