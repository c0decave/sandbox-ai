"""The response pane's data (0.2.77): the connection proxy records the server's answer - status line, headers, body up to the
limit (the setting response_body_limit, 512 KiB by default), decoded for display, media only with the setting
response_media - and, with the setting tls_debug (off by default), the TLS proxy's own debug record.

Everything through the real proxy with a local test upstream (tests/test_proxy.py's harness): real TLS on both sides.
The user's decisions (2026-12-11): the body up to 512 KiB; binary bodies up to that too, but images, video and audio only
when the setting enables them (else type, size and SHA-256); redaction only with redact_activity on - with it off nothing
is masked in requests or answers, logins included."""
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import socket
import sys
import threading
import time
import zlib

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_proxy as tp  # noqa: E402
from test_proxy import pki  # noqa: E402,F401

rt = tp.rt
pytestmark = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 8
MP4 = b"\x00\x00\x00\x18ftypmp42" + bytes(range(256)) * 4


@pytest.fixture(autouse=True)
def _redaction_off():
    """The default of 0.2.76: off (the proxy tests' own fixture turns it on)."""
    rt.set_activity_redaction(False)
    yield
    rt.set_activity_redaction(False)


class Answers(tp.Handler):
    """GET /NAME answers what ROUTES[NAME] says: (status, [headers], body); /sse streams two events, the second after RELEASE."""
    routes = {}
    release = threading.Event()

    def do_GET(self):
        name = self.path.split("?")[0]
        if name == "/sse":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for text in (b"event: first\ndata: {\"n\": 1}\n\n", b"event: second\ndata: {\"n\": 2}\n\n"):
                if text.startswith(b"event: second"):
                    Answers.release.wait(10)
                self.wfile.write(b"%x\r\n" % len(text) + text + b"\r\n")
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
            return
        status, headers, body = Answers.routes[name]
        self.send_response(status)
        for key, value in headers:
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def ask(tmp_path, pki, path, config=None, request=b""):
    """GET PATH through a proxy of CONFIG: (the http record, the proxy's log text)."""
    upstream = tp.serve(Answers, pki["server"])
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1], config or {})
    try:
        tp.https_request(proxy.port, pki["ca"], b"GET " + path.encode() + b" HTTP/1.1\r\nHost: example.test\r\n"
                         + request + b"Connection: close\r\n\r\n")
        found = next(r for r in proxy.records(until=lambda r: r.get("event") == "http") if r.get("event") == "http")
        return found, proxy.log.read_text()
    finally:
        proxy.close()
        upstream.shutdown()


# -- the answer: status line, headers, body --------------------------------------------------------------------------

def test_the_answer_is_recorded_whole_up_to_512_kib_by_default(tmp_path, pki):
    document = json.dumps({"items": ["x" * 40] * 4000}).encode()  # ~170 KiB: the 64 KiB of before would cut it
    Answers.routes["/big"] = (200, [("Content-Type", "application/json"), ("X-Trace", "t-1")], document)
    record, _ = ask(tmp_path, pki, "/big")
    answer = record["response"]
    assert answer["status_line"] == "HTTP/1.0 200 OK" or answer["status_line"].startswith("HTTP/1.")
    body = answer["body"]
    assert body["size"] == len(document) and body["truncated"] is False and "limit" not in body
    assert json.loads(body["text"]) == json.loads(document)
    assert ["X-Trace", "t-1"] in answer["headers"]


def test_a_gzip_bomb_is_decoded_only_up_to_the_limit_and_the_record_says_it_was_cut(tmp_path, pki):
    packed = gzip.compress(b"\0" * (200 << 20), 9)  # ~200 KiB on the wire, 200 MiB decoded
    assert len(packed) < 1 << 20
    Answers.routes["/bomb"] = (200, [("Content-Type", "text/plain"), ("Content-Encoding", "gzip, gzip")], gzip.compress(packed))
    Answers.routes["/bomb1"] = (200, [("Content-Type", "application/octet-stream"), ("Content-Encoding", "gzip")], packed)
    record, text = ask(tmp_path, pki, "/bomb1", {"response_limit": 4096})
    body = record["response"]["body"]
    assert body["truncated"] is True and body["limit"] == 4096 and body["decoded_from"] == "gzip"
    assert len(text) < 64 << 10 and body["size"] == len(packed)
    (tmp_path / "again").mkdir()
    record, text = ask(tmp_path / "again", pki, "/bomb", {"response_limit": 4096})
    body = record["response"]["body"]
    assert body["truncated"] is True and len(text) < 64 << 10  # (stacked codings: each stage stops at the limit)


def test_a_body_beyond_the_limit_says_where_it_was_cut_and_keeps_its_size(tmp_path, pki):
    Answers.routes["/long"] = (200, [("Content-Type", "text/plain")], b"abcdefgh" * 1024)  # 8 KiB
    record, _ = ask(tmp_path, pki, "/long", {"response_limit": 2048})
    body = record["response"]["body"]
    assert body["size"] == 8192 and body["truncated"] is True and body["limit"] == 2048
    assert len(body["text"]) == 2048


def test_the_limit_is_kept_in_range(tmp_path, pki):
    low = tp.Proxy(tmp_path, pki, 1, {"response_limit": 10})
    assert low.server.answer_limit() == 1024  # at least 1 KiB
    low.close()
    other = tp.Proxy(tmp_path / "b" if (tmp_path / "b").mkdir() is None else tmp_path, pki, 1, {"response_limit": 10 ** 12})
    assert other.server.answer_limit() == 65536 << 10
    other.close()
    default = tp.Proxy(tmp_path / "c" if (tmp_path / "c").mkdir() is None else tmp_path, pki, 1, {"response_limit": True})
    assert default.server.answer_limit() == 512 << 10  # (a bool is no number)
    default.close()


def test_logins_in_requests_and_answers_are_as_they_were_with_redaction_off_and_masked_with_it_on(tmp_path, pki):
    Answers.routes["/cookie"] = (200, [("Content-Type", "application/json"), ("Set-Cookie", "sid=server-cookie")],
                                 b'{"access_token": "server-token-value", "password": "hunter2"}')
    request = b"Authorization: Bearer agent-login-value\r\nCookie: sid=agent-cookie\r\n"
    record, text = ask(tmp_path, pki, "/cookie", request=request)
    assert ["Authorization", "Bearer agent-login-value"] in record["request"]["headers"]
    assert ["Set-Cookie", "sid=server-cookie"] in record["response"]["headers"]
    assert '"access_token": "server-token-value"' in record["response"]["body"]["text"]
    rt.set_activity_redaction(True)
    record, text = ask(tmp_path / "on" if (tmp_path / "on").mkdir() is None else tmp_path, pki, "/cookie", {"redact_activity": True},
                       request)
    assert ["Authorization", "[redacted]"] in record["request"]["headers"]
    assert ["Set-Cookie", "[redacted]"] in record["response"]["headers"]
    assert "server-token-value" not in text and "agent-login-value" not in text


# -- decoded for display ---------------------------------------------------------------------------------------------

def test_gzip_and_deflate_answers_are_decoded_and_keep_their_raw_size(tmp_path, pki):
    plain = json.dumps({"hello": "world", "n": list(range(200))}).encode()
    packed = gzip.compress(plain)
    Answers.routes["/gz"] = (200, [("Content-Type", "application/json"), ("Content-Encoding", "gzip")], packed)
    record, _ = ask(tmp_path, pki, "/gz")
    body = record["response"]["body"]
    assert json.loads(body["text"]) == json.loads(plain)
    assert body["size"] == len(packed) and body["decoded_from"] == "gzip" and body["decoded_size"] == len(plain)
    raw = zlib.compressobj(wbits=-15)
    Answers.routes["/raw"] = (200, [("Content-Type", "text/plain"), ("Content-Encoding", "deflate")],
                              raw.compress(b"raw deflate stream") + raw.flush())
    other = tmp_path / "raw"
    other.mkdir()
    record, _ = ask(other, pki, "/raw")
    assert record["response"]["body"]["text"] == "raw deflate stream"


def test_brotli_is_decoded_where_the_module_is_there_and_kept_as_it_came_where_not(tmp_path, pki, monkeypatch):
    Answers.routes["/br"] = (200, [("Content-Type", "text/plain"), ("Content-Encoding", "br")], b"\x8b\x02\x80xyz")
    without = tmp_path / "without"
    without.mkdir()
    monkeypatch.setitem(sys.modules, "brotli", None)  # (import raises: not installed)
    record, _ = ask(without, pki, "/br")
    body = record["response"]["body"]
    assert body["encoding"] == "br" and "base64" in body and "text" not in body
    fake = type(sys)("brotli")

    class Decompressor:  # (a stream decoder: what the first bytes say, then nothing more)
        done = False

        def process(self, data):
            found, self.done = b"" if self.done else b"decoded by brotli", True
            return found
    fake.Decompressor = Decompressor
    monkeypatch.setitem(sys.modules, "brotli", fake)
    with_module = tmp_path / "with"
    with_module.mkdir()
    record, _ = ask(with_module, pki, "/br")
    body = record["response"]["body"]
    assert body["text"] == "decoded by brotli" and body["decoded_from"] == "br"


# -- streamed answers are never held back ------------------------------------------------------------------------------

def test_a_streamed_answer_reaches_the_agent_as_it_comes_and_is_recorded_whole(tmp_path, pki):
    Answers.release.clear()
    upstream = tp.serve(Answers, pki["server"])
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1])
    context = tp.ssl.create_default_context(cafile=str(pki["ca"]))
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as raw, \
                context.wrap_socket(raw, server_hostname="example.test") as tls:
            tls.sendall(b"GET /sse HTTP/1.1\r\nHost: example.test\r\nConnection: close\r\n\r\n")
            tls.settimeout(5)
            data = b""
            while b"event: first" not in data:  # the first event arrives while the server still holds the second
                data += tls.recv(65536)
            assert b"event: second" not in data
            Answers.release.set()
            while True:
                chunk = tls.recv(65536)
                if not chunk:
                    break
                data += chunk
        record = next(r for r in proxy.records(until=lambda r: r.get("event") == "http") if r.get("event") == "http")
        text = record["response"]["body"]["text"]
        assert "event: first" in text and "event: second" in text and '"n": 2' in text
    finally:
        Answers.release.set()
        proxy.close()
        upstream.shutdown()


# -- images, video and audio need the setting --------------------------------------------------------------------------

@pytest.mark.parametrize("headers, body, kind", [
    ([("Content-Type", "image/png")], PNG, "image"),
    ([("Content-Type", "application/octet-stream")], PNG, "image"),  # (the first bytes say it: a mislabel is no way round)
    ([("Content-Type", "text/plain")], MP4, "video"),
    ([("Content-Type", "audio/mpeg")], b"ID3\x03" + bytes(200), "audio"),
])
def test_media_is_not_stored_by_default_only_its_type_size_and_hash(tmp_path, pki, headers, body, kind):
    Answers.routes["/media"] = (200, headers, body)
    record, text = ask(tmp_path, pki, "/media")
    answer = record["response"]["body"]
    assert set(answer) == {"size", "media"} and answer["size"] == len(body)
    assert answer["media"]["kind"] == kind and answer["media"]["stored"] is False
    assert answer["media"]["sha256"] == hashlib.sha256(body).hexdigest()
    assert "base64" not in text and "text" not in answer and answer["media"]["reason"]


def test_media_is_stored_when_the_setting_says_so(tmp_path, pki):
    Answers.routes["/media"] = (200, [("Content-Type", "image/png")], PNG)
    record, _ = ask(tmp_path, pki, "/media", {"response_media": True})
    answer = record["response"]["body"]
    assert answer["media"] == {"kind": "image", "type": "image/png", "stored": True}
    import base64
    assert base64.b64decode(answer["base64"]) == PNG and answer["size"] == len(PNG)


def test_other_binary_bodies_are_stored_up_to_the_limit_without_the_media_setting(tmp_path, pki):
    import base64
    data = b"PK\x03\x04" + bytes(range(256)) * 40  # a zip-like body: no media
    Answers.routes["/zip"] = (200, [("Content-Type", "application/zip")], data)
    record, _ = ask(tmp_path, pki, "/zip")
    body = record["response"]["body"]
    assert base64.b64decode(body["base64"]) == data and "media" not in body and "binary" not in body
    # (the earlier way - a digest and the first bytes only - is the start's choice connection_bodies "text")
    other = tmp_path / "text"
    other.mkdir()
    record, _ = ask(other, pki, "/zip", {"connection_bodies": "text"})
    assert "binary" in record["response"]["body"] and "base64" not in record["response"]["body"]


# -- the memory the answers hold -----------------------------------------------------------------------------------------

def test_the_answers_held_at_once_are_bounded_by_the_budget():
    budget = rt.CaptureBudget(100)
    first, second = rt.Capture(80, budget=budget), rt.Capture(80, budget=budget)
    first.add(b"a" * 80)
    second.add(b"b" * 80)
    assert len(first.buffer) == 80 and len(second.buffer) == 20 and second.short and second.total == 80
    assert budget.used == 100
    del first
    assert budget.used == 20  # (an answer that is done gives its bytes back)
    third = rt.Capture(50, budget=budget)
    third.add(b"c" * 50)
    assert len(third.buffer) == 50 and not third.short


def test_an_answer_the_memory_budget_kept_nothing_of_still_says_it_had_a_body():
    # (review 0.2.77 e: with the budget used up the record said "no body" for an answer of 27 bytes)
    budget = rt.CaptureBudget(10)
    first = rt.Capture(1000, budget=budget)
    first.add(b"x" * 10)  # (kept: a finished one gives its bytes back)
    held = rt.Capture(1000, digest=True, budget=budget)
    held.add(b"hello world, a body of text")
    record = rt.AnswerRecord.body(held, [["Content-Type", "text/plain"]], 1000)
    assert record == {"size": 27, "truncated": True, "limit": 1000, "limited_by": "memory"}


def test_a_capture_hashes_what_passes_beyond_its_limit():
    capture = rt.Capture(4, digest=True)
    capture.add(b"abcdef")
    capture.add(b"ghij")
    assert capture.data == b"abcd" and capture.total == 10 and capture.sha256() == hashlib.sha256(b"abcdefghij").hexdigest()
    assert rt.Capture(4).sha256() is None


def test_answer_record_helpers():
    assert rt.AnswerRecord.media_kind([["Content-Type", "Image/WEBP; q=1"]], b"") == "image"
    assert rt.AnswerRecord.media_kind([], b"RIFF\x00\x00\x00\x00WAVEfmt ") == "audio"
    assert rt.AnswerRecord.media_kind([["Content-Type", "application/json"]], b'{"a": 1}') is None
    assert rt.AnswerRecord.media_kind([], b"ID3\x03\x00\x00\x00") == "audio"
    assert rt.AnswerRecord.media_kind([["Content-Type", "text/plain"]], b"ID3 is a tag format: this text is not audio") is None
    assert rt.AnswerRecord.inflate(gzip.compress(b"x" * 100), "gzip", 10) == (b"x" * 10, True)
    assert rt.AnswerRecord.inflate(b"junk", "gzip", 10) == (None, False)
    assert rt.AnswerRecord.inflate(b"junk", "unknown-coding", 10) == (None, False)


def test_a_zstd_or_brotli_bomb_is_read_only_up_to_the_limit(monkeypatch):
    """The modules are optional (zstandard, brotli); what they decode of a small body is not: a call with no bound would
    hold the whole bomb. The fakes fail when it is asked for more than the bound."""
    import io
    import types

    class Reader:
        def __init__(self, stream):
            self.stream = stream

        def read(self, size=-1):
            assert 0 < size < 1 << 20, "no bound"
            return b"z" * size  # (a bomb: always more)

    class Zstd:
        def decompressobj(self):
            raise AssertionError("decompressobj() decodes the whole body")

        def stream_reader(self, stream):
            assert isinstance(stream, io.BytesIO)
            return Reader(stream)
    monkeypatch.setitem(sys.modules, "compression", types.ModuleType("compression"))  # (no compression.zstd)
    monkeypatch.setitem(sys.modules, "zstandard", types.SimpleNamespace(ZstdDecompressor=Zstd))
    assert rt.AnswerRecord.inflate(b"frame", "zstd", 100) == (b"z" * 100, True)

    calls = []

    class Brotli:
        def process(self, data, output_buffer_limit=None):
            calls.append(output_buffer_limit)
            assert output_buffer_limit is not None, "no bound"
            return b"b" * min(output_buffer_limit, 1 << 20)
    monkeypatch.setitem(sys.modules, "brotli", types.SimpleNamespace(Decompressor=Brotli))
    assert rt.AnswerRecord.inflate(b"x" * 16384, "br", 100) == (b"b" * 100, True) and calls == [101]

    class OldBrotli:  # (before 1.2: process(data) only - fed a few bytes at a time, stopped past the limit)
        def process(self, data):
            assert len(data) <= 4, "a piece of a bomb"
            return b"o" * 40
    monkeypatch.setitem(sys.modules, "brotli", types.SimpleNamespace(Decompressor=OldBrotli))
    assert rt.AnswerRecord.inflate(b"x" * 16384, "br", 100) == (b"o" * 100, True)


# -- the TLS proxy's debug record ----------------------------------------------------------------------------------------

def test_without_the_setting_there_is_no_debug_record(tmp_path, pki):
    Answers.routes["/small"] = (200, [("Content-Type", "text/plain")], b"hi")
    record, text = ask(tmp_path, pki, "/small")
    assert "tls_proxy" not in text and "tls_proxy" not in record


def test_the_debug_record_holds_the_tls_facts_the_decisions_the_timings_and_who_answered(tmp_path, pki):
    Answers.routes["/small"] = (200, [("Content-Type", "text/plain")], b"hi")
    record, _ = ask(tmp_path, pki, "/small", {"tls_debug": True})
    debug = record["tls_proxy"]
    upstream = debug["tls"]["upstream"]
    assert upstream["sni"] == "example.test" and upstream["version"] in ("TLSv1.2", "TLSv1.3")
    assert upstream["alpn"] in ("http/1.1", None) and upstream["cipher"]["name"] and upstream["verify"].startswith("ok")
    assert upstream["chain"] and upstream["chain"][0]["subject"] and upstream["chain"][0]["not_after"]
    assert upstream["chain"][0]["issuer"] and len(upstream["chain"][0]["sha256"]) == 64
    assert debug["tls"]["agent"]["version"] in ("TLSv1.2", "TLSv1.3")
    assert debug["tls"]["connect_ms"] >= 0
    assert {"dns_ms", "connect_ms", "tls_ms", "first_byte_ms", "total_ms"} <= set(debug["timings"])
    assert debug["timings"]["dns_ms"] is None and debug["timings"]["first_byte_ms"] >= 0
    assert debug["answered_by"] == "upstream" and "answer" not in debug
    assert debug["decisions"][0]["step"] == "allow-list"
    assert record["response"]["status_line"].startswith("HTTP/1.")


def test_the_debug_record_names_what_the_proxy_changed_in_the_request(tmp_path, pki):
    Answers.routes["/small"] = (200, [("Content-Type", "text/plain")], b"hi")
    config = {"tls_debug": True, "api_keys": [{"name": "svc", "host": "example.test", "port": 0, "placeholder": "ph-0001",
                                                "key": "real-" + "k" * 20}]}
    upstream = tp.serve(Answers, pki["server"])
    config["api_keys"][0]["port"] = upstream.server_address[1]
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1], config)
    try:
        tp.https_request(proxy.port, pki["ca"], b"GET /small HTTP/1.1\r\nHost: example.test\r\n"
                         b"Authorization: Bearer ph-0001\r\nConnection: close\r\n\r\n")
        record = next(r for r in proxy.records(until=lambda r: r.get("event") == "http") if r.get("event") == "http")
        changes = record["tls_proxy"]["request_changes"]["headers"]
        assert any(change["header"] == "Authorization" and change["change"] == "changed" for change in changes)
        # (redaction off, the default: nothing masked - the proxy's own key as it went out, the user's choice 2026-12-11)
        assert any(change.get("to") == "Bearer real-" + "k" * 20 for change in changes)
    finally:
        proxy.close()
        upstream.shutdown()


def test_an_answer_the_proxy_gave_itself_is_kept_exactly_as_the_agent_got_it(tmp_path, pki):
    upstream = tp.serve(Answers)
    rules = [{"host": "api.example", "methods": ["GET"], "path": "/repos/**", "addresses": ["127.0.0.1"]}]
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1], {"http_rules": rules, "tls_debug": True})
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.sendall(b"POST /gists HTTP/1.1\r\nHost: api.example\r\nContent-Length: 2\r\n\r\nhi")
            client.settimeout(10)
            got = client.recv(4000)
        refused = lambda r: r.get("event") == "denied" and "--allow-http" in r.get("reason", "")  # noqa: E731
        record = next(r for r in proxy.records(wait=10, until=refused) if refused(r))
        debug = record["tls_proxy"]
        assert debug["answered_by"] == "proxy" and debug["answer"]["status"] == 403
        assert debug["answer"]["text"] == got.decode("latin-1").replace("\r\n", "%0D%0A").replace("\n", "%0A") or \
            debug["answer"]["text"].startswith("HTTP/1.1 403 Forbidden")
        assert any(step["step"] == "outcome" and "--allow-http" in step["detail"]["reason"] for step in debug["decisions"])
    finally:
        proxy.close()
        upstream.shutdown()


def test_a_connection_the_proxy_ended_without_an_answer_says_so(tmp_path, pki):
    proxy = tp.Proxy(tmp_path, pki, 9, {"allow": {}, "tls_debug": True})
    try:
        with socket.create_connection(("127.0.0.1", proxy.port)) as client:
            client.settimeout(5)
            try:
                client.recv(10)
            except ConnectionResetError:
                pass
        record = proxy.records()[0]
        assert record["event"] == "denied" and "tls_proxy" in record
        assert record["tls_proxy"]["answered_by"] == "proxy" and record["tls_proxy"]["answer"]["status"] is None
        assert "no HTTP answer" in record["tls_proxy"]["answer"]["note"]
    finally:
        proxy.close()


def test_an_untrusted_upstream_certificate_is_in_the_debug_record(tmp_path, pki):
    upstream = tp.serve(Answers, pki["server"])
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1], {"tls_debug": True})
    proxy.server.upstream = tp.ssl.create_default_context(cafile=str(pki["ca"]))  # not the server's CA
    try:
        with pytest.raises((tp.ssl.SSLError, ConnectionError, OSError)):
            tp.https_request(proxy.port, pki["ca"], b"GET / HTTP/1.1\r\n\r\n")
        failed = lambda r: r.get("event") == "tls-upstream-failed"  # noqa: E731
        record = next(r for r in proxy.records(until=failed) if failed(r))
        verify = record["tls_proxy"]["tls"]["upstream"]["verify"]
        assert verify.startswith("failed:") and "certificate" in verify.lower()
    finally:
        proxy.close()
        upstream.shutdown()


def test_the_log_is_not_reachable_from_the_sandbox(tmp_path, monkeypatch):
    """The logs hold logins in clear text with redact_activity off (the user, 2026-12-11): they are the host user's own
    files. The agent's Firejail blacklists the log directory (/sandbox/log, where an explicit or the default log folder
    is mounted), so that nothing the agent runs can read what the proxy wrote - kept so by this test."""
    import subprocess
    log_dir = tmp_path / "sandbox-log"
    log_dir.mkdir()
    monkeypatch.setattr(rt, "LOG_DIR", log_dir)
    monkeypatch.setattr(rt.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout="", stderr=""))
    monkeypatch.setattr(rt, "firejail_narrowing", lambda *a, **k: [])
    command = rt.firejail_command([])
    assert f"--blacklist={log_dir}" in command
    # ... and the setting's own help says what the logs then hold (the app, the web page and `defaults` agree)
    assert "credentials in clear text" in (Path(__file__).resolve().parents[1] / "sandbox" / "defaults_cmd.py").read_text()
