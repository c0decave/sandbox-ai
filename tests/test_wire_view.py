"""The wire view of a request and its answer (wire_view.py; the user, 2026-12-19: "so die Anfragen wie sie tatsaechlich ans
target geschickt worden sind"): the connection log keeps each request's head exactly as the proxy wrote it to the server
and each answer's head exactly as it came, with the framing of their bodies (chunk size lines, extensions, trailer), so
that the wire view shows them byte for byte - an unusual header order, the spelling of the names, duplicates, a chunked
body. The credentials the proxy itself puts in are stars of the same length there, whatever redact_activity says. A
record of an older sandbox-ai has no wire: it is rebuilt from the parsed record and says so."""
import contextlib
import gzip
import importlib.util
import json
from pathlib import Path
import shutil
import socketserver
import sys
import threading

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_proxy import pki, rt, Proxy, stop_what_tests_left  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "sandbox" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


wv = load("sandbox_wire_view_t", "wire_view.py")
needs_openssl = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")


@pytest.fixture(autouse=True)
def _redaction_off():
    rt.set_activity_redaction(False)  # the default
    yield
    rt.set_activity_redaction(False)


class RawServer(socketserver.BaseRequestHandler):
    """An upstream server that keeps the bytes it received (a head, then a chunked or sized body) and answers with
    ANSWER, byte for byte."""
    received, answer = [], b""

    def handle(self):
        data = b""
        self.request.settimeout(5)
        while b"\r\n\r\n" not in data:
            data += self.request.recv(65536)
        head, _, rest = data.partition(b"\r\n\r\n")
        if b"chunked" in head.lower():
            while not rest.endswith(b"0\r\n\r\n"):
                rest += self.request.recv(65536)
        else:
            length = next((int(line.split(b":")[1]) for line in head.split(b"\r\n")
                           if line.lower().startswith(b"content-length:")), 0)
            while len(rest) < length:
                rest += self.request.recv(65536)
        RawServer.received.append(head + b"\r\n\r\n" + rest)
        self.request.sendall(RawServer.answer)


class TlsServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, context):
        super().__init__(("127.0.0.1", 0), RawServer)
        self.socket = context.wrap_socket(self.socket, server_side=True)


@contextlib.contextmanager
def upstream(pki, answer):
    RawServer.received, RawServer.answer = [], answer
    server = TlsServer(pki["server"])
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


def through(tmp_path, pki, request, answer, config=None):
    """REQUEST sent through the real proxy to a server that answers ANSWER: (the record, what the server got, what
    the agent got)."""
    from test_proxy import https_request
    with upstream(pki, answer) as port:
        proxy = Proxy(tmp_path, pki, port, config)
        try:
            got = https_request(proxy.port, pki["ca"], request)
            records = proxy.records(until=lambda r: r.get("event") == "http" and "response" in r)
            text = proxy.log.read_text()
        finally:
            proxy.close()
    record = next(r for r in records if r.get("event") == "http")
    return record, RawServer.received[-1], got, text


ODD_REQUEST = (b"POST /up?q=1&b=%20 HTTP/1.1\r\nhost: example.test\r\nX-dup: one\r\nuser-AGENT: odd/1.0\r\n"
               b"x-DUP: two\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n"
               b"5;ext=1\r\nhello\r\n6\r\n world\r\n0\r\n\r\n")
ODD_ANSWER = (b"HTTP/1.1 200 Fine\r\ncontent-TYPE: text/plain\r\nSet-Cookie: a=1\r\nset-cookie: b=2\r\n"
              b"Transfer-Encoding: chunked\r\nConnection: close\r\n\r\n4;note=x\r\nabcd\r\n3\r\nefg\r\n0\r\n"
              b"X-Trailer: t\r\n\r\n")


@needs_openssl
def test_an_odd_request_and_its_chunked_answer_are_shown_byte_for_byte(tmp_path, pki):
    record, received, got, _ = through(tmp_path, pki, ODD_REQUEST, ODD_ANSWER)
    # (the proxy takes the chunk extension off a request's body: the wire is what the server got, not what came)
    assert b"5\r\nhello" in received and b";ext" not in received
    assert wv.wire_bytes(record, "request") == received
    assert wv.wire_bytes(record, "response") == ODD_ANSWER == got
    request = wv.message(record, "request")
    assert request["source"] == "wire" and request["exact"] and not request["notes"]
    assert request["head"].split("\n")[:5] == ["POST /up?q=1&b=%20 HTTP/1.1", "host: example.test", "X-dup: one",
                                               "user-AGENT: odd/1.0", "x-DUP: two"]
    assert wv.render(request, "body") == "5\nhello\n6\n world\n0\n\n"
    assert wv.render(request, "all") == wv.render(request, "headers") + "\n\n" + wv.render(request, "body")
    answer = wv.message(record, "response")
    assert "set-cookie: b=2" in answer["head"] and "4;note=x\nabcd" in wv.render(answer, "body")
    assert "X-Trailer: t" in wv.render(answer, "all")


@needs_openssl
def test_a_credential_the_proxy_put_in_is_stars_of_its_length_in_the_wire_and_never_lost(tmp_path, pki):
    key, placeholder = "registry-SECRET-0123456789abcdef", "sandbox-ai-api-key-placeholder-TOKEN"
    request = (f"GET /x HTTP/1.1\r\nHost: example.test\r\nAuthorization: Bearer {placeholder}\r\n"
               "Connection: close\r\n\r\n").encode()
    answer = b"HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n"

    def config(port):
        return {"api_keys": [{"host": "example.test", "port": port, "name": "TOKEN", "placeholder": placeholder,
                              "key": key}]}
    with upstream(pki, answer) as port:
        from test_proxy import https_request
        proxy = Proxy(tmp_path, pki, port, config(port))
        try:
            https_request(proxy.port, pki["ca"], request)
            records = proxy.records(until=lambda r: r.get("event") == "http")
        finally:
            proxy.close()
    assert key.encode() in RawServer.received[-1]  # the server got the key
    record = next(r for r in records if r.get("event") == "http")
    wire = record["request"]["wire"]
    assert key not in json.dumps(wire) and f"Bearer {'*' * len(key)}" in wire["head"]
    assert wire["masked"] == ["Authorization"]
    shown = wv.message(record, "request")
    assert any(note["kind"] == "masked" for note in shown["notes"]) and key not in wv.render(shown, "all")
    assert len(wv.wire_bytes(record, "request")) == len(RawServer.received[-1])  # (stars: the same length)


@needs_openssl
def test_with_redaction_on_the_wire_head_masks_what_the_record_masks(tmp_path, pki):
    rt.set_activity_redaction(True)
    request = (b"GET /v1?api_key=abc123 HTTP/1.1\r\nHost: example.test\r\nCookie: s=topsecret\r\n"
               b"Connection: close\r\n\r\n")
    record, received, _, text = through(tmp_path, pki, request, b"HTTP/1.1 204 No\r\nConnection: close\r\n\r\n")
    assert b"topsecret" in received and "topsecret" not in text and "abc123" not in text
    assert "Cookie: [redacted]" in record["request"]["wire"]["head"]


@needs_openssl
def test_a_compressed_answer_is_shown_decoded_and_says_so(tmp_path, pki):
    body = gzip.compress(b'{"hello": "world"}')
    answer = (b"HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\nContent-Length: %d\r\nConnection: close\r\n\r\n"
              % len(body)) + body
    record, _, _, _ = through(tmp_path, pki, b"GET / HTTP/1.1\r\nHost: example.test\r\nConnection: close\r\n\r\n",
                              answer)
    shown = wv.message(record, "response")
    assert not shown["exact"] and wv.wire_bytes(record, "response") is None
    assert '{"hello": "world"}' in wv.render(shown, "body")
    assert any(note["kind"] == "decoded" and note["encoding"] == "gzip" for note in shown["notes"])
    assert shown["head"].startswith("HTTP/1.1 200 OK\nContent-Encoding: gzip")


# -- the pure view -----------------------------------------------------------------------------------------------

def old_record(**more):
    return {"time": "2026-12-01T10:00:00Z", "event": "http", "method": "POST",
            "url": "https://api.example/v1/x?y=1", "status": 201,
            "request": {"headers": [["Host", "api.example"], ["Content-Type", "application/json"]],
                        "body": {"size": 7, "truncated": False, "text": '{"a":1}'}},
            "response": {"status_line": "HTTP/1.1 201 Created", "headers": [["Content-Length", "2"]],
                         "body": {"size": 2, "truncated": False, "text": "ok"}}, **more}


def test_a_record_of_an_older_sandbox_ai_is_rebuilt_from_the_parsed_one_and_says_so():
    request = wv.message(old_record(), "request")
    assert request["source"] == "rebuilt" and not request["exact"]
    assert wv.render(request, "all") == 'POST /v1/x?y=1 HTTP/1.1\nHost: api.example\nContent-Type: application/json\n\n{"a":1}'
    assert request["notes"][0]["kind"] == "rebuilt" and wv.wire_bytes(old_record(), "request") is None
    answer = wv.message(old_record(), "response")
    assert wv.render(answer, "all") == "HTTP/1.1 201 Created\nContent-Length: 2\n\nok"


def test_a_refused_request_was_never_sent_and_has_no_answer():
    refused = {"event": "denied", "method": "GET", "url": "https://x.example/", "reason": "not allowed",
               "request": {"headers": [["Host", "x.example"]]}}
    shown = wv.message(refused, "request")
    assert shown["source"] == "rebuilt" and any(note["kind"] == "not-sent" for note in shown["notes"])
    assert wv.message(refused, "response")["source"] == "none"
    assert wv.render(wv.message({"event": "dns"}, "request"), "all") == ""


def test_a_binary_body_is_a_hex_dump_with_its_size():
    import base64
    data = bytes(range(256))
    record = {"event": "http", "method": "PUT", "url": "https://x.example/b",
              "request": {"headers": [], "body": {"size": 256, "truncated": False,
                                                  "base64": base64.b64encode(data).decode()},
                          "wire": {"head": "PUT /b HTTP/1.1\r\nContent-Length: 256", "kept": 256}}}
    shown = wv.message(record, "request")
    assert shown["body"]["kind"] == "binary" and shown["body"]["size"] == 256
    assert wv.render(shown, "body").startswith("00000000  00 01 02")
    assert wv.wire_bytes(record, "request") == b"PUT /b HTTP/1.1\r\nContent-Length: 256\r\n\r\n" + data


def test_a_cut_body_says_where_and_framing_beyond_what_is_kept_is_not_invented():
    record = {"event": "http", "method": "POST", "url": "https://x.example/",
              "request": {"headers": [], "body": {"size": 11, "truncated": True, "text": "hello wo"},
                          "wire": {"head": "POST / HTTP/1.1\r\nTransfer-Encoding: chunked", "kept": 8,
                                   "framing": [[0, "5\r\n"], [5, "\r\n6\r\n"], [11, "\r\n0\r\n\r\n"]]}}}
    shown = wv.message(record, "request")
    assert wv.render(shown, "body") == "5\nhello\n6\n wo"
    assert not shown["exact"] and any(note["kind"] == "truncated" for note in shown["notes"])


def test_parts_and_their_names():
    assert wv.PARTS == ("all", "headers", "body") and wv.DEFAULT_PART == "all"
    with pytest.raises(ValueError):
        wv.render(wv.message(old_record(), "request"), "nonsense")


def test_the_wire_record_is_bounded():
    framing = rt.WireFraming(10)
    for _ in range(rt.WIRE_FRAMING_MOST + 50):
        framing.add(b"1\r\n", b"")
        framing.add(b"x", b"x")
    found = framing.record()
    assert found["framing_cut"] and len(found["framing"]) <= rt.WIRE_FRAMING_MOST
    assert all(offset <= 11 for offset, _ in found["framing"])


# -- the command line: the wire by default, the parsed record with --parsed ---------------------------------------

logs = load("sandbox_logs_wire_view", "logs.py")


def wire_record():
    return {"time": "2026-12-19T10:00:00Z", "event": "http", "method": "POST", "url": "https://x.example/up",
            "status": 200, "rule": "(allow)",
            "request": {"headers": [["host", "x.example"]], "body": {"size": 5, "truncated": False, "text": "hello"},
                        "wire": {"head": "POST /up HTTP/1.1\r\nhost: x.example\r\nTransfer-Encoding: chunked",
                                 "kept": 5, "framing": [[0, "5\r\n"], [5, "\r\n0\r\n\r\n"]]}},
            "response": {"status_line": "HTTP/1.1 200 OK", "headers": [["Content-Length", "2"]],
                         "body": {"size": 2, "truncated": False, "text": "ok"},
                         "wire": {"head": "HTTP/1.1 200 OK\r\nContent-Length: 2", "kept": 2}}}


def write_log(tmp_path, *records):
    directory = tmp_path / "logs"
    directory.mkdir(exist_ok=True)
    (directory / "connections-20261219-100000-run-1.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    return directory


def test_logs_connections_prints_the_wire_by_default(tmp_path, capsys):
    directory = write_log(tmp_path, wire_record(), old_record())
    assert logs.cli([str(directory), "--connections"]) == 0
    out = capsys.readouterr().out
    assert "POST /up HTTP/1.1\nhost: x.example\nTransfer-Encoding: chunked\n\n5\nhello\n0\n\n" in out
    assert "HTTP/1.1 200 OK\nContent-Length: 2\n\nok" in out
    assert "--- request (not byte for byte)" in out and "rebuilt from the parsed record" in out  # (the older one)
    assert logs.cli([str(directory), "--connections", "--part", "headers", "-n", "1"]) == 0
    out = capsys.readouterr().out
    assert "HTTP/1.1 201 Created" in out and "hello" not in out and '{"a":1}' not in out


def test_logs_connections_parsed_is_the_record_and_wire_is_json_for_programs(tmp_path, capsys):
    directory = write_log(tmp_path, wire_record())
    assert logs.cli([str(directory), "--connections", "--parsed"]) == 0
    assert json.loads(capsys.readouterr().out)["rule"] == "(allow)"
    assert logs.cli([str(directory), "--connections", "--wire"]) == 0
    line = json.loads(capsys.readouterr().out)
    assert line["url"] == "https://x.example/up" and line["request"]["exact"] and line["response"]["source"] == "wire"
    assert line["request"]["text"].startswith("POST /up HTTP/1.1\nhost: x.example") and "_bytes" not in line["request"]
    with pytest.raises(SystemExit):
        logs.cli([str(directory), "--parsed"])  # (only with --connections)


def test_logs_connections_shows_terminal_controls_of_a_body_escaped(tmp_path, capsys):
    """An answer's body (the server's) with ESC ]52, cursor up + erase line, a lone CR, the 8-bit CSI and a bidi
    override: escaped in what the terminal gets (review 2026-12-19)."""
    record = wire_record()
    body = "ok\x1b]52;c;cHduZWQ=\x07\x1b[1A\x1b[2K\rfine\u009b2J\u202eevil"
    record["response"]["body"] = {"size": len(body.encode()), "truncated": False, "text": body}
    record["response"]["wire"] = {"head": f"HTTP/1.1 200 OK\r\nContent-Length: {len(body.encode())}",
                                  "kept": len(body.encode())}
    directory = write_log(tmp_path, record)
    assert logs.cli([str(directory), "--connections"]) == 0
    out = capsys.readouterr().out
    assert "fine" in out and "\\x1b]52;c;" in out and "\\u202e" in out
    assert not [c for c in ("\x1b", "\x07", "\r", "\x9b", "\u202e") if c in out], repr(out)
    assert "\n" in out and "POST /up HTTP/1.1\nhost: x.example" in out  # (line breaks stay line breaks)
