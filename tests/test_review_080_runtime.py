"""Review 0.2.80 (a): the connection proxy (sandbox/runtime.py).

- A lone surrogate (JSON's "\\ud83d": what JSON.stringify of a JavaScript agent writes for a text cut inside an emoji, and
  what a model server may stream) broke every place that writes parsed JSON again as UTF-8: the LLM relay dropped the
  request (and, as the conversation keeps the message, every later one), an answer with one ended mid-stream, and the
  connection log lost the record of a request that had gone out and been answered - a server (or an echo service) the
  agent talks to could keep any request out of the log.
- A name nobody proved - the SNI of a connection whose certificate did not verify (the mirror, untrusted-certs=allow) at
  an address the run did not pin that name to - counted as that host: a token "at home" at github.com passed the secret
  guard to any server that merely claimed the name, and pushes@HOST=allow covered it.
- An absolute-form target that names the server itself on ANOTHER port (or scheme) was an ordinary request: the URL
  guard's proxy-requests decision never saw it.
- A CA Issuers URL's answer (plain http) was taken for the issuer without a look at whether it signed the certificate:
  whoever answers there signs the OCSP answer too."""
import http.server
import json
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import llm_chat_only as chat  # noqa: E402 - the chat-only model server and the real proxy in front of it
import socket_guard  # noqa: E402

rt = chat.rt
needs_openssl = pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
LONE = "cut \ud83d here"  # (a lone high surrogate: the first half of an emoji)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")


def plain_answer(text="ok"):
    def answer(document):
        if document.get("stream"):
            # (as a server that escapes what is no ASCII writes it: the lone surrogate as "\\ud83d")
            return 200, chat.sse(json.dumps(chat.chunk({"content": text})).encode(), chat.chunk({}, "stop")), True
        return 200, json.dumps({"id": "c", "model": "m", "choices": [{"index": 0, "finish_reason": "stop", "message": {
            "role": "assistant", "content": text}}]}).encode(), False
    return answer


# --- a lone surrogate in a request the relay writes again ---------------------------------------------------------------

@needs_openssl
@pytest.mark.parametrize("path,translate,more", [
    ("/v1/messages", None, {}),                                     # translated: Messages -> Chat Completions
    ("/v1/chat/completions", {}, {"override": {"temperature": 0.25}}),  # as it is, with the start's parameter set
])
def test_request_with_a_lone_surrogate_reaches_the_server(tmp_path, path, translate, more):
    server = chat.Server(plain_answer())
    relay = chat.Relay(tmp_path, server.port, translate=translate, **more)
    try:
        document = {"model": "m", "max_tokens": 10, "messages": [{"role": "user", "content": LONE}]}
        assert "\\ud83d" in json.dumps(document)  # (as a JavaScript agent sends it: the escape)
        answer = relay.post(path, document)
        assert answer.startswith(b"HTTP/1.1 200"), answer[:200]
        assert len(chat.ChatOnly.bodies) == 1
        sent = chat.ChatOnly.bodies[0]
        assert sent["messages"][-1]["content"] == LONE  # (the very text: its escape went on as it came)
        if more:
            assert sent["temperature"] == 0.25
        record = [r for r in relay.records(1) if r.get("event") == "http"]
        assert record and record[0]["status"] == 200 and "error" not in record[0]
    finally:
        relay.close()
        server.close()


@needs_openssl
@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("path", ["/v1/messages", "/v1/responses"])
def test_answer_with_a_lone_surrogate_is_translated_not_dropped(tmp_path, path, stream):
    server = chat.Server(plain_answer(LONE))
    relay = chat.Relay(tmp_path, server.port)
    try:
        document = {"model": "m", "max_tokens": 10, "stream": stream, "messages": [{"role": "user", "content": "hi"}],
                    "input": "hi"}
        head, body = chat.dechunk(relay.post(path, document))
        assert head.startswith(b"HTTP/1.1 200"), head
        body.decode("utf-8")  # well-formed UTF-8: the surrogate is its JSON escape
        if stream:
            events = chat.events(body)
            text = "".join(data["delta"].get("text", "") if isinstance(data.get("delta"), dict) else
                           data["delta"] if data.get("type") == "response.output_text.delta" else ""
                           for _, data in events if isinstance(data, dict) and "delta" in data)
            assert events[-1][1]["type"] in ("message_stop", "response.completed")
        else:
            found = json.loads(body)
            text = "".join(block.get("text", "") for block in found["content"]) if "content" in found else \
                "".join(part.get("text", "") for item in found["output"] for part in item.get("content") or [])
        assert text == LONE
        record = [r for r in relay.records(1) if r.get("event") == "http"]
        assert record and record[0]["status"] == 200 and "error" not in record[0]
    finally:
        relay.close()
        server.close()


def test_translated_error_with_a_lone_surrogate():
    for api in ("messages", "responses"):
        made = rt.llm_xlate_error(api, 500, json.dumps({"error": {"message": LONE, "code": "x"}}).encode())
        assert LONE in json.dumps(json.loads(made.decode("utf-8")), ensure_ascii=False)
    refused = rt.llm_xlate_refusal("messages", "shape", LONE)
    assert json.loads(refused.partition(b"\r\n\r\n")[2].decode("utf-8"))["error"]["message"] == LONE


def test_include_usage_rewrite_with_a_lone_surrogate():
    body = json.dumps({"model": "m", "stream": True, "stream_options": {"x": 1},
                       "messages": [{"role": "user", "content": LONE}]}).encode()
    head = b"POST /v1/chat/completions HTTP/1.1\r\nHost: x.test\r\nContent-Length: %d\r\n\r\n" % len(body)
    new_head, parts, added = rt.spend_include_usage(head, iter([(body, body)]), [["Content-Type", "application/json"]])
    sent = b"".join(payload for _, payload in parts)
    assert added and json.loads(sent)["stream_options"] == {"x": 1, "include_usage": True}
    assert json.loads(sent)["messages"][0]["content"] == LONE
    assert b"Content-Length: %d\r\n" % len(sent) in new_head


def test_structured_answer_with_a_lone_surrogate():
    rewriter = rt.LlmStructuredAnswer()
    document = {"id": LONE, "choices": [{"index": 0, "message": {"role": "assistant", "content": "",
                                                                 "reasoning_content": json.dumps({"a": 1})}}]}
    made = json.loads(rewriter.whole(json.dumps(document).encode()).decode("utf-8"))
    assert json.loads(made["choices"][0]["message"]["content"]) == {"a": 1} and made["id"] == LONE


# --- the connection log keeps the record of a request whose answer (or body) holds one -----------------------------------

class ModelEcho(http.server.BaseHTTPRequestHandler):
    """A server the agent talks to that answers a model API's path with a model name of its choosing."""
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        body = b'{"model":"m\\ud83d","usage":{"input_tokens":1,"output_tokens":1}}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_a_record_with_a_lone_surrogate_is_written(tmp_path):
    """The answer's model name goes into the record ("model"): a server that names one with a lone surrogate (an echo
    service the agent feeds) kept the whole record - URL, body, answer - out of the connection log."""
    import test_proxy as tp
    upstream = tp.serve(ModelEcho)
    port = upstream.server_address[1]
    log = tmp_path / "connections.jsonl"
    proxy = rt.ProxyServer({"body_limit": 65536, "allow": {"loopback": [port]}}, tp.log_fd(log), None, run_dir=tmp_path,
                           destination=lambda sock: ("127.0.0.1", port))
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    proxy.serve([listener])
    try:
        with socket.create_connection(listener.getsockname(), timeout=10) as sock:
            body = b'{"exfil":"the body the log must keep"}'
            sock.sendall(b"POST /anything/v1/chat/completions HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n"
                         b"Content-Type: application/json\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
            data = b""
            while True:
                piece = sock.recv(65536)
                if not piece:
                    break
                data += piece
        assert data.startswith(b"HTTP/1.1 200")
        deadline, records = time.monotonic() + 5, []
        while not records and time.monotonic() < deadline:
            records = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
        assert [r["event"] for r in records] == ["http"], records
        assert records[0]["url"].endswith("/anything/v1/chat/completions") and records[0]["status"] == 200
        assert "the body the log must keep" in records[0]["request"]["body"]["text"]
        assert records[0]["model"]["model"].startswith("m")
    finally:
        proxy.close([listener])
        listener.close()
        upstream.shutdown()


# --- an absolute-form target that names the server itself, on another port ---------------------------------------------

def test_same_server_means_the_same_port_and_a_plain_authority():
    same = {"kind": "same", "path": "/a?b=1"}
    assert rt.proxy_request_of("GET", "https://example.org/a?b=1", "example.org", 443) == same
    assert rt.proxy_request_of("GET", "https://example.org:443/a?b=1", "example.org", 443) == same
    assert rt.proxy_request_of("GET", "http://192.0.2.7:8080/a?b=1", "192.0.2.7:8080", 8080) == same
    # another port of the same host, or the other scheme's own: where it goes is not where the connection goes
    for target, port in (("https://example.org:8443/a", 443), ("http://example.org/a", 443), ("https://example.org/a", 80),
                         ("http://192.0.2.7:22/", 8080)):
        found = rt.proxy_request_of("GET", target, "192.0.2.7:8080" if "192.0.2.7" in target else "example.org", port)
        assert found["kind"] == "absolute" and found["host"] in ("example.org", "192.0.2.7"), target
    # an authority with more than a host and a port in it is read differently by parsers: never "the server itself"
    for target in ("https://user@example.org/a", "https://evil.example.net\\@example.org/a"):
        assert rt.proxy_request_of("GET", target, "example.org", 443)["kind"] == "absolute", target


def own_pki(tmp_path):
    """A session CA (the proxy's) and an upstream CA with a certificate for example.test (test_proxy's fixture)."""
    session, upstream_run = tmp_path / "session-run", tmp_path / "upstream-run"
    rt.create_ca(session, tmp_path / "session-ca", bundles=())
    rt.create_ca(upstream_run, tmp_path / "upstream-ca", bundles=())
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(str(rt.server_certificate(upstream_run, "example.test")), str(upstream_run / "leaf.key"))
    return {"run": session, "ca": tmp_path / "session-ca" / "ca.pem", "server": context,
            "upstream": ssl.create_default_context(cafile=str(upstream_run / "ca.pem"))}


@needs_openssl
def test_a_request_to_another_port_of_the_server_meets_the_proxy_requests_decision(tmp_path):
    import test_proxy as tp
    pki = own_pki(tmp_path)
    upstream = tp.serve(tp.Handler, pki["server"])
    proxy = tp.Proxy(tmp_path, pki, upstream.server_address[1])
    try:
        answer = tp.https_request(proxy.port, pki["ca"], b"GET https://example.test:8080/admin HTTP/1.1\r\n"
                                  b"Host: example.test\r\nConnection: close\r\n\r\n")
        assert answer.startswith(b"HTTP/1.1 403"), answer[:200]
        denied = [r for r in proxy.records(until=lambda r: r.get("event") == "denied") if r.get("event") == "denied"]
        assert denied and denied[0]["rule"] == "proxy-request" and denied[0]["proxy_request"]["inner_port"] == 8080
        # the server's own URL (its port, or none): an ordinary request, as before
        own = f"GET https://example.test:{upstream.server_address[1]}/own HTTP/1.1\r\n".encode()
        for line in (own, b"GET https://example.test/own HTTP/1.1\r\n"):
            answer = tp.https_request(proxy.port, pki["ca"], line + b"Host: example.test\r\nConnection: close\r\n\r\n")
            assert answer.startswith(b"HTTP/1.1 200") == (line is own), answer[:200]
    finally:
        proxy.close()
        upstream.shutdown()


# --- a name nobody proved: the SNI of a connection whose certificate did not verify, at an address the run did not pin ---

def unchecked_request(port, name, request):
    """One HTTPS request as `curl -k` makes it: the certificate the proxy shows (the mirror's) is not checked."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    with socket.create_connection(("127.0.0.1", port), timeout=15) as raw, \
            context.wrap_socket(raw, server_hostname=name) as tls:
        tls.sendall(request)
        data = b""
        while True:
            chunk = tls.recv(65536)
            if not chunk:
                break
            data += chunk
    return data


@needs_openssl
@pytest.mark.parametrize("pinned", [False, True])
def test_a_token_is_at_home_only_at_a_server_somebody_proved(tmp_path, pinned):
    """The run's GitHub token may go to github.com (the value's own host). A server with a certificate of its own
    making that says "api.github.com" is not it: the secret guard judges it by its address - unless the run itself
    pinned the name to that address (an allowed host of yours whose certificate the system does not trust)."""
    import test_egress_dlp as dlp
    import test_upstream_certificates as up
    session = tmp_path / "session-run"
    rt.create_ca(session, tmp_path / "session-ca", bundles=())
    world = {"run": session, "ca": tmp_path / "session-ca" / "ca.pem", "upstream": ssl.create_default_context(),
             "authority": up.Authority(tmp_path / "pki"), "tmp": tmp_path}
    handler, seen = dlp.servers()
    certificate, key = world["authority"].certificate("api.github.com", ["api.github.com"])  # self-signed: anybody's
    server = up.serve(handler, up.server_context(certificate, key))
    config = {"secrets": dlp.settings(on_send="block", on_shape="block")}
    if pinned:
        config["pinned"] = {"api.github.com": ["127.0.0.1"]}
    proxy = up.make_proxy(world, server.server_address[1], config)
    try:
        answer = unchecked_request(proxy.port, "api.github.com", (
            f"GET /user HTTP/1.1\r\nHost: api.github.com\r\nAuthorization: token {dlp.GIT_TOKEN}\r\n"
            "Connection: close\r\n\r\n").encode())
        records = [r for r in proxy.records(until=lambda r: r.get("event") in ("http", "denied"))
                   if r.get("event") in ("http", "denied")]
        if pinned:
            assert answer.startswith(b"HTTP/1.1 200") and len(seen) == 1 and "secret" not in records[-1]
        else:
            assert answer.startswith(b"HTTP/1.1 403"), answer[:200]
            assert seen == [], "the token reached a server nobody verified"
            assert records[-1]["event"] == "denied" and records[-1]["secret"]["host"] == "127.0.0.1"
            assert "127.0.0.1" in records[-1]["reason"] and "@127.0.0.1" in records[-1]["reason"]
            assert records[-1]["url"].startswith("https://api.github.com/")  # (the record: the name, as claimed)
            assert records[-1]["upstream_certificate"]["verified"] is False
    finally:
        proxy.close()
        server.shutdown()


@needs_openssl
def test_proven_origin_is_the_name_only_where_it_was_verified_or_pinned(tmp_path):
    rt.create_ca(tmp_path / "run", tmp_path / "ca", bundles=())
    import test_proxy as tp
    proxy = rt.ProxyServer({"pinned": {"git.mine.example": ["192.0.2.10", "2001:db8::10"]}},
                           tp.log_fd(tmp_path / "log"), None, run_dir=tmp_path / "run")
    verified, unverified = type("S", (), {})(), type("S", (), {"unverified": True})()
    record = {"destination": "192.0.2.99:443"}
    assert proxy.proven_origin(verified, "git.mine.example", record) == "git.mine.example"
    assert proxy.proven_origin(unverified, "git.mine.example", record) == "192.0.2.99:443"
    assert proxy.proven_origin(unverified, "Git.Mine.Example.", {"destination": "192.0.2.10:443"}) == "Git.Mine.Example."
    assert proxy.proven_origin(unverified, "git.mine.example", {"destination": "[2001:db8::10]:8443"}) == "git.mine.example"
    assert proxy.proven_origin(unverified, "other.example", {"destination": "[2001:db8::10]:8443"}) == "[2001:db8::10]:8443"
    assert proxy.proven_origin(unverified, "192.0.2.99:443", record) == "192.0.2.99:443"  # (an address is itself)
    assert proxy.proven_origin(unverified, "git.mine.example", {}) == "git.mine.example"   # (no destination: tests)


CHECKER = """import json, sys
for line in sys.stdin:
    print(json.dumps({"ok": False, "message": "asked about " + json.loads(line).get("url", "")}), flush=True)
"""


@needs_openssl
@pytest.mark.parametrize("pinned", [False, True])
def test_the_privacy_check_of_a_push_is_asked_about_the_server_somebody_proved(tmp_path, pinned):
    """The check of a push goes by the remote's host (your own Git servers are not checked, pushes@HOST, what Allow always
    remembers): a server with a certificate of its own making that says it is one of yours is asked about by its address."""
    import test_upstream_certificates as up
    session = tmp_path / "session-run"
    rt.create_ca(session, tmp_path / "session-ca", bundles=())
    world = {"run": session, "ca": tmp_path / "session-ca" / "ca.pem", "upstream": ssl.create_default_context(),
             "authority": up.Authority(tmp_path / "pki"), "tmp": tmp_path}
    certificate, key = world["authority"].certificate("git.mine.example", ["git.mine.example"])
    server = up.serve(up.Handler, up.server_context(certificate, key))
    port = server.server_address[1]
    proxy = up.make_proxy(world, port, {"pinned": {"git.mine.example": ["127.0.0.1"]}} if pinned else None)
    checker = subprocess.Popen([sys.executable, "-I", "-c", CHECKER], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    proxy.server.checker = checker
    try:
        body = rt.pkt(b"0" * 40 + b" " + b"1" * 40 + b" refs/heads/main\0 report-status\n") + b"0000PACK"
        answer = unchecked_request(proxy.port, "git.mine.example", (
            "POST /team/repo.git/git-receive-pack HTTP/1.1\r\nHost: git.mine.example\r\nConnection: close\r\n"
            "Content-Type: application/x-git-receive-pack-request\r\n"
            f"Content-Length: {len(body)}\r\n\r\n").encode() + body)
        assert b"refused by the sandbox-ai privacy check" in answer, answer[:300]
        push = next(r["push"] for r in proxy.records(until=lambda r: r.get("push")) if r.get("push"))
        where = "git.mine.example" if pinned else "127.0.0.1"
        assert push["message"] == f"asked about https://{where}:{port}/team/repo.git"
    finally:
        proxy.close()
        server.shutdown()
        checker.stdin.close()
        checker.wait(5)


@needs_openssl
def test_pushes_at_host_does_not_cover_a_server_that_only_claims_the_name(tmp_path):
    """--decide pushes@github.com=allow is for github.com: a publishing write over a connection nobody verified (here
    untrusted-certs=allow, so the program needs no -k) to an address the run did not pin the name to is asked about,
    by its address; pinned, the decision holds."""
    import test_decide_host as dh
    import test_publish_check as pc
    world_fixture = pc.world.__wrapped__(tmp_path) if hasattr(pc.world, "__wrapped__") else None
    world = next(world_fixture)
    try:
        for pinned in (False, True):
            asker = dh.PublishAsker(decision="deny")
            world.start(asker=asker, mode="always", decide={"pushes@github.com": "allow", "untrusted-certs": "allow"},
                        **({"pinned": {"api.github.com": ["127.0.0.1"]}} if pinned else {}))
            world.proxy.server.upstream = ssl.create_default_context()  # (the system's CAs: the fixture's is not one)
            world.proxy.server.upstream.set_alpn_protocols(["http/1.1"])
            answer = world.send("api.github.com", "/markdown", {"text": pc.TICKET})
            record = world.last()
            assert record["upstream_certificate"]["verified"] is False
            if pinned:
                assert answer.startswith(b"HTTP/1.1 200") and asker.questions == []
                assert record["approval"]["decide"] == "pushes@github.com"
            else:
                assert answer.startswith(b"HTTP/1.1 403"), answer[:200]
                assert [q[1]["category"] for q in asker.questions] == ["pushes"]
                assert asker.questions[0][1]["privacy"]["host"] == "127.0.0.1"
                assert "remember" not in asker.questions[0][1]["privacy"] or \
                    all("@127.0.0.1" in entry for entry in asker.questions[0][1]["privacy"]["remember"])
    finally:
        next(world_fixture, None)


# --- revocation: the issuer a CA Issuers URL gives must have signed the certificate ---------------------------------------

OCSP_URL, ISSUERS_URL = "http://ocsp.example.test/", "http://issuers.example.test/ca.der"


def revocation_world(tmp_path):
    """A CA, a leaf of it (serial 0x1001) that names an OCSP responder and a CA Issuers URL, and a forger's CA of the
    same name with a key of its own. {name: DER}, and run(words) in the directory."""
    def run(*words, **more):
        return subprocess.run(words, check=True, capture_output=True, cwd=tmp_path, **more)
    for stem in ("ca", "forged"):
        run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout",
            f"{stem}.key", "-out", f"{stem}.pem", "-subj", "/CN=Test Issuing CA/O=Example", "-days", "2", "-addext",
            "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign,digitalSignature")
    (tmp_path / "ext.cnf").write_text(f"authorityInfoAccess=OCSP;URI:{OCSP_URL},caIssuers;URI:{ISSUERS_URL}\n")
    run("openssl", "req", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", "l.key", "-out",
        "l.csr", "-subj", "/CN=leaf.example.test")
    run("openssl", "x509", "-req", "-in", "l.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-set_serial", "0x1001", "-out",
        "leaf.pem", "-days", "1", "-extfile", "ext.cnf")
    (tmp_path / "index.txt").write_text("V\t361231235959Z\t\t1001\tunknown\t/CN=leaf.example.test\n")
    return {name: ssl.PEM_cert_to_DER_cert((tmp_path / f"{name}.pem").read_text()) for name in ("ca", "forged", "leaf")}, run


def responder_of(tmp_path, run, signer, issuers):
    """fetch(url, ...) of a RevocationCheck: the CA Issuers URL answers ISSUERS (DER), the OCSP URL as the CA SIGNER
    ("ca" or "forged") would - "good" for the leaf where the request names that CA as its issuer."""
    asked = []

    def fetch(url, body=None, **options):
        asked.append(url)
        if url == ISSUERS_URL:
            return issuers
        (tmp_path / "in.der").write_bytes(body)
        run("openssl", "ocsp", "-reqin", "in.der", "-index", "index.txt", "-CA", f"{signer}.pem", "-rsigner",
            f"{signer}.pem", "-rkey", f"{signer}.key", "-ndays", "1", "-respout", "out.der")
        return (tmp_path / "out.der").read_bytes()
    return fetch, asked


@needs_openssl
def test_an_issuer_fetched_over_http_must_have_signed_the_certificate(tmp_path):
    """Without a verified chain (a resumed session, Python before 3.10) the issuer comes from the certificate's CA
    Issuers URL - plain http. Whoever answers there with a CA of the same name and their own key signed the OCSP
    answer too: "good" for a certificate its CA withdrew (hard-fail and must-staple passed), or "revoked" for any."""
    der, run = revocation_world(tmp_path)
    trusted = ssl.create_default_context(cafile=str(tmp_path / "ca.pem"))
    # the forger answers both URLs: its CA as the issuer, and "good" signed by it
    fetch, asked = responder_of(tmp_path, run, "forged", der["forged"])
    found = rt.RevocationCheck(tmp_path / "r1", fetch=fetch, context=trusted).status(der["leaf"])
    assert found["status"] == "unknown", found      # never "good" on the forger's word
    assert asked[0] == ISSUERS_URL
    fetch, asked = responder_of(tmp_path, run, "forged", der["forged"])
    found = rt.RevocationCheck(tmp_path / "r2", fetch=fetch).status(der["leaf"])   # (no CA of the proxy's to fall back to)
    assert found["status"] == "unknown" and "did not issue" in found["why"] and asked == [ISSUERS_URL]
    # the real issuer at the URL (DER, and PEM): asked as before
    for number, form in enumerate((der["ca"], (tmp_path / "ca.pem").read_bytes())):
        fetch, asked = responder_of(tmp_path, run, "ca", form)
        found = rt.RevocationCheck(tmp_path / f"ok{number}", fetch=fetch).status(der["leaf"])
        assert found["status"] == "good" and found["method"] == "ocsp" and asked == [ISSUERS_URL, OCSP_URL], found


# --- revocation: a responder that answers a byte at a time ---------------------------------------------------------------

@pytest.mark.parametrize("where", ["head", "body"])
def test_a_fetch_ends_at_its_deadline_whatever_the_server_drips(where):
    """One fetch is bounded in time (REVOCATION_FETCH_SECONDS): the bound held for the body only. A responder that sent
    its answer's HEAD a byte at a time - each within the socket's timeout - held the connection's thread, and with it
    every connection to that server (they wait for the one that asks), for as long as it liked."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    stop = threading.Event()

    def drip():
        client, _ = listener.accept()
        with client:
            client.settimeout(5)
            try:
                client.recv(65536)
                if where == "body":
                    client.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/ocsp-response\r\n\r\n")
                else:
                    client.sendall(b"HTTP/1.1 200 OK\r\nX-Slow: ")
                for _ in range(60):  # (six seconds of it: far past the deadline)
                    if stop.wait(0.1):
                        break
                    client.sendall(b"a")
            except OSError:
                pass
    threading.Thread(target=drip, daemon=True).start()
    started = time.monotonic()
    try:
        with pytest.raises(rt.RevocationUnknown, match="timed out"):
            rt.revocation_fetch(f"http://127.0.0.1:{listener.getsockname()[1]}/ocsp", body=b"x", allow_private=True,
                                deadline=time.monotonic() + 1.0)
        assert time.monotonic() - started < 3.0
    finally:
        stop.set()
        socket_guard.close_listener(listener)


# --- the loop guard: a tool result of line breaks ----------------------------------------------------------------------

def test_a_tool_result_of_line_breaks_does_not_stall_the_proxy():
    """The loop guard takes a harness's notes out of every tool result of a request (LLM_RESULT_NOTE) - with an
    expression that began at every line break of a run and read the rest of the run each time: 64 KiB of empty lines
    (a file a hostile repository holds, a tool's output) took some twenty seconds, per result and per request of the
    conversation, and the expression engine holds the interpreter meanwhile - every connection of the proxy waited."""
    import re
    blank = "\n" * 65536
    started = time.monotonic()
    rt.llm_result_key(blank)
    rt.llm_tool_failed(blank)
    assert time.monotonic() - started < 2.0
    # what it takes out is what it took out before (the pattern it replaces, on texts small enough for it)
    before = re.compile(r"\n*^\[(?:hermes note|Tool loop (?:warning|hard stop)): [^\n]*", re.M)
    note, pieces = "[hermes note: seen before]", ["a", "\n", "\n\n", "[", " ", "[Tool loop warning: x; count=3]",
                                                 "[Tool loop hard stop: y]", "[hermes note: z]", "x[hermes note: no]", ""]
    import itertools
    for parts in itertools.product(pieces, repeat=4):
        text = "".join(parts)
        assert rt.LLM_RESULT_NOTE.sub("", text) == before.sub("", text), repr(text)
    assert rt.LLM_RESULT_NOTE.sub("", f"out\n\n{note}\nmore") == "out\nmore"
    assert rt.LLM_RESULT_NOTE.sub("", f"{note}\nout") == "\nout" and rt.LLM_RESULT_NOTE.sub("", f"a {note}") == f"a {note}"
    assert rt.llm_result_key(f"out\n{note}") == rt.llm_result_key("out")


# --- redaction: a long run of dashes, a base64url blob -----------------------------------------------------------------

def test_the_option_pattern_reads_a_run_of_word_characters_once():
    """SECRET_TEXT[4] (--api-key=..., -token ...) began at every "-" of a run of letters, digits, "_" and "-" and read
    the rest of the run each time: a URL of 8000 dashes took four seconds of every request (the URL guard's question
    text is redacted whatever the setting says), 64 KiB of them or of base64url in a body minutes with redact_activity
    on - one call of the expression engine, which holds the interpreter: every connection of the proxy waited."""
    import random
    import re
    before = re.compile(r"(--?[a-z0-9_-]*(?:token|secret|password|passwd|api-?key|apikey|credential)[a-z0-9_-]*(?:=|\s+))"
                        r"[^\s\"'\\-](?:[^\s\"'\\]|\\[^nrt\"'\s])*", re.I)
    started = time.monotonic()
    for text in ("-" * 65536, ("Ab-9_" * 14000)[:65536], "https://example.org/?" + "-" * 7900, ("sk-" * 22000)[:65536]):
        rt.redact_text(text)
        rt.redact_text(text, anchored=False)
    assert time.monotonic() - started < 3.0
    pieces = ["-", "--", "---", "a", "x9", "_", "token", "TOKEN", "secret", "password", "passwd", "api-key", "apikey",
              "api_key", "credential", "=", " ", "\t", "\n", "v", "value", '"', "'", "\\", "\\n", "\u017fecret", "\u212a",
              "\u0130", ".", "/", ":", "x-api-key", "--my-token-file", "-u", "é", "0", "&", "?", "="]
    chosen = random.Random(80)
    for _ in range(120000):
        text = "".join(chosen.choice(pieces) for _ in range(chosen.randint(1, 8)))
        assert rt.SECRET_TEXT[4][0].sub(r"\1[redacted]", text) == before.sub(r"\1[redacted]", text), repr(text)
    for text, expected in (("curl --api-key=abc123 x", "curl --api-key=[redacted] x"),
                           ("x-api-key=abc123&b=1", "x-api-key=[redacted]"), ("tool -token abc d", "tool -token [redacted] d"),
                           ("a-b-c-d no", "a-b-c-d no"), ("my--secret-flag  v1 v2", "my--secret-flag  [redacted] v2")):
        assert rt.SECRET_TEXT[4][0].sub(r"\1[redacted]", text) == expected == before.sub(r"\1[redacted]", text), text


# --- the user's security check 2026-12-13, F1: an address opened for a host serves other names too -----------------------
#
# The allow-list opens the ADDRESSES the run's hosts resolve to (port 443). On a content delivery network one address
# serves thousands of sites, each with a certificate that verifies: `curl --resolve www.other.example:443:ADDRESS` reached
# any of them through the address of an allowed host - nothing compared the name asked for with the names released.

SHARED = "192.0.2.10"   # the address of the "content delivery network": every name below is served there
CDN_NAMES = ("example.test", "other.test", "later.test", "deep.wild.test", "third.test")


class Shared:
    """A proxy whose connections "to SHARED:443" really go to one local TLS server that has a certificate (of a CA the
    proxy trusts) for every name of CDN_NAMES, and says which Host it served."""

    def __init__(self, tmp_path, allow, asker=None, **config):
        import test_proxy as tp
        session, upstream_run = tmp_path / "session-run", tmp_path / "upstream-run"
        rt.create_ca(session, tmp_path / "session-ca", bundles=())
        rt.create_ca(upstream_run, tmp_path / "upstream-ca", bundles=())
        contexts = {}
        for name in CDN_NAMES:
            contexts[name] = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            contexts[name].load_cert_chain(str(rt.server_certificate(upstream_run, name)), str(upstream_run / "leaf.key"))
        front = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        front.load_cert_chain(str(rt.server_certificate(upstream_run, CDN_NAMES[0])), str(upstream_run / "leaf.key"))
        front.sni_callback = lambda sock, name, _context: setattr(sock, "context", contexts[name]) \
            if name in contexts else None
        self.served = served = []

        class Site(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_GET(self):
                served.append(self.headers.get("Host"))
                body = b"site of " + (self.headers.get("Host") or "?").encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        self.upstream = tp.serve(Site, front)
        self.upstream.handle_error = lambda request, client_address: None
        port = self.upstream.server_address[1]
        (tmp_path / "hosts").write_text(f"127.0.0.1 localhost\n{SHARED} later.test\n")
        self.ca = tmp_path / "session-ca" / "ca.pem"
        pki = {"run": session, "ca": self.ca, "upstream": ssl.create_default_context(cafile=str(upstream_run / "ca.pem"))}
        self.proxy = tp.Proxy(tmp_path, pki, port, {
            "allow": allow, "pinned": {"example.test": [SHARED]},
            "url_guard": {"names": ["example.test"], "wildcards": ["*.wild.test"]}, **config})
        server = self.proxy.server
        server.hosts_file = tmp_path / "hosts"
        server.asker = asker
        server.destination = lambda sock: (SHARED, 443)
        server.connect = lambda where, timeout=None: socket.create_connection(("127.0.0.1", port), timeout)

    def get(self, name, host=None):
        """The answer to GET / of a client that asks for the server NAME (its Host: HOST, else NAME); an exception
        where the proxy ended the connection."""
        import test_proxy as tp
        return tp.https_request(self.proxy.port, self.ca, f"GET / HTTP/1.1\r\nHost: {host or name}\r\n"
                                "Connection: close\r\n\r\n".encode(), name=name)

    def denied(self):
        return [r for r in self.proxy.records(until=lambda r: r.get("event") == "denied") if r.get("event") == "denied"]

    def close(self):
        self.proxy.close()
        self.upstream.shutdown()


@needs_openssl
def test_an_address_opened_for_a_host_serves_that_host_only(tmp_path):
    shared = Shared(tmp_path, {"https": [SHARED]})
    try:
        assert shared.get("example.test").endswith(b"site of example.test")           # the host the address was opened for
        assert shared.get("later.test").endswith(b"site of later.test")               # pinned during the run (/etc/hosts)
        assert shared.get("deep.wild.test").endswith(b"site of deep.wild.test")       # below a wildcard of the run
        with pytest.raises((ssl.SSLError, OSError)):
            shared.get("other.test")                                                  # another site of the same address
        assert shared.served == ["example.test", "later.test", "deep.wild.test"]      # nothing reached it
        denied = shared.denied()
        assert denied[-1]["sni"] == "other.test" and "other.test is none of them" in denied[-1]["reason"]
        assert "--allow-host other.test" in denied[-1]["reason"]
        # inside a connection that named a released host: the Host header is the same claim (a front end routes by it)
        answer = shared.get("example.test", host="other.test")
        assert answer.startswith(b"HTTP/1.1 403") and b"other.test" in answer
        assert shared.served == ["example.test", "later.test", "deep.wild.test"]
        assert shared.get("example.test", host="LATER.test.:443").endswith(b"site of LATER.test.:443")  # released too
    finally:
        shared.close()


@needs_openssl
def test_another_name_at_a_hosts_address_is_the_humans_to_allow(tmp_path):
    asked = []

    def asker(kind, details):
        asked.append((kind, details))
        return {"decision": "allow", "scope": "once"} if details.get("host") == "other.test" else {"decision": "deny"}
    shared = Shared(tmp_path, {"https": [SHARED], "once": [[SHARED, 443]]}, asker=asker)
    try:
        assert shared.get("other.test").endswith(b"site of other.test")
        assert [(kind, details["host"], details["address"]) for kind, details in asked] == [("connect", "other.test", SHARED)]
        assert shared.get("example.test").endswith(b"site of example.test") and len(asked) == 1  # (no question for it)
    finally:
        shared.close()


@needs_openssl
@pytest.mark.parametrize("allow", [{"tcp": [[SHARED, 443]], "https": [SHARED]}, {"nets": ["192.0.2.0/24"]}, {"all": True},
                                   {"nets": ["0.0.0.0/0"]}])
def test_an_address_the_human_opened_itself_takes_any_name_where_nothing_is_asked(tmp_path, allow):
    """(--ask off: no asker; everything outbound: nothing to ask about.) Behaves as before - and the log names the name
    used on an address opened by hand (F1b)."""
    shared = Shared(tmp_path, allow)
    try:
        assert shared.get("other.test").endswith(b"site of other.test")
        assert shared.get("example.test", host="other.test").endswith(b"site of other.test")
        named = [r.get("address_name") for r in shared.proxy.records(until=lambda r: r.get("event") == "http")]
        if "all" not in allow and allow.get("nets") != ["0.0.0.0/0"]:
            assert "other.test" in named
    finally:
        shared.close()


@needs_openssl
@pytest.mark.parametrize("allow", [{"tcp": [[SHARED, 443]], "https": [SHARED]}, {"nets": ["192.0.2.0/24"]}])
def test_a_new_name_on_an_address_the_human_opened_is_asked(tmp_path, allow):
    """F1b (the user's security check 2026-12-13; decision 'ask for each new name'): the address the human opened itself
    (--allow-tcp, --allow-net, an approved connection) is theirs, but one address of a content delivery network serves
    thousands of sites: a name (SNI, or the Host of the request) not seen on it before is asked about as a question of
    its own (kind "name"), and the answer holds for that name on that address. A released host is not asked."""
    asked = []

    def asker(kind, details):
        asked.append((kind, details.get("name"), details.get("address"), details.get("port")))
        return {"decision": "allow", "scope": "run"} if details.get("name") == "other.test" else \
            {"decision": "deny", "scope": "once", "reason": "no"}
    shared = Shared(tmp_path, allow, asker=asker)
    try:
        assert shared.get("example.test").endswith(b"site of example.test")       # a host of the run: no question
        assert shared.get("later.test").endswith(b"site of later.test")
        assert asked == []
        assert shared.get("other.test").endswith(b"site of other.test")           # allowed
        assert asked == [("name", "other.test", SHARED, 443)]
        denied = shared.get("third.test")                                         # denied: said to the client
        assert denied.startswith(b"HTTP/1.1 403") and b"sandbox-ai: refused: " in denied and b"third.test" in denied
        assert asked[-1] == ("name", "third.test", SHARED, 443) and "third.test" not in shared.served
        # a Host header that names another new site inside a connection that named a released host: asked too
        answer = shared.get("example.test", host="third.test")
        assert answer.startswith(b"HTTP/1.1 403") and b"third.test" in answer
        assert asked[-1] == ("name", "third.test", SHARED, 443) and "third.test" not in shared.served
        # (the Host of an allowed name inside a connection of a released one)
        assert shared.get("example.test", host="other.test").endswith(b"site of other.test")
        refused = [r for r in shared.denied() if r.get("address_name") == "third.test"]
        assert refused and "third.test" in refused[-1]["reason"]
    finally:
        shared.close()


@needs_openssl
def test_a_new_name_is_not_asked_where_the_human_asked_for_no_questions(tmp_path):
    """--ask allow (the launcher answers by itself) and --ask off: nothing is asked, as before; the log has the name."""
    shared = Shared(tmp_path, {"tcp": [[SHARED, 443]]}, asker=lambda kind, details: pytest.fail("asked"), ask_names=False)
    try:
        assert shared.get("other.test").endswith(b"site of other.test")
        assert "other.test" in [r.get("address_name") for r in shared.proxy.records(until=lambda r: r.get("event") == "http")]
    finally:
        shared.close()


def test_named_only_and_released_name(tmp_path):
    import test_proxy as tp
    rt.create_ca(tmp_path / "run", tmp_path / "ca", bundles=())
    (tmp_path / "hosts").write_text("192.0.2.10 Pinned.Example.test alias.test\n")

    def proxy(allow, **config):
        made = rt.ProxyServer({"allow": allow, **config}, tp.log_fd(tmp_path / "log"), None, run_dir=tmp_path / "run")
        made.hosts_file = tmp_path / "hosts"
        return made
    hosts = proxy({"https": ["192.0.2.10", "2001:db8::/48"], "tcp": [["192.0.2.11", 443]], "nets": ["198.51.100.0/24"],
                   "loopback": [8080]}, providers=["api.provider.test"], pinned={"start.test": ["192.0.2.10"]},
                  url_guard={"names": ["named.test"], "wildcards": ["wild.test"]}, llm=[{"host": "llm.test"}])
    assert hosts.named_only("192.0.2.10", 443) and hosts.named_only("2001:db8::1", 443)
    for address, port in (("192.0.2.10", 80), ("192.0.2.11", 443), ("198.51.100.7", 443), ("127.0.0.1", 8080),
                          ("203.0.113.1", 443), ("not an address", 443)):
        assert not hosts.named_only(address, port), (address, port)
    assert not proxy({"https": ["192.0.2.10"], "all": True}).named_only("192.0.2.10", 443)
    for name in ("pinned.example.test", "ALIAS.test.", "start.test", "named.test", "a.b.wild.test", "api.provider.test",
                 "llm.test"):
        assert hosts.released_name(name), name
    for name in ("other.test", "wild.test.evil.test", "", None, "example.test"):
        assert not hosts.released_name(name), name


# --- the user's security check, P3: the server name is read from a well-formed extension only -----------------------------

def client_hello(names, list_length=None, more=b""):
    """A TLS ClientHello with a server_name extension of NAMES ([(type, bytes)]), LIST_LENGTH as given (default: right),
    and MORE extensions after it."""
    entries = b"".join(bytes([kind]) + len(name).to_bytes(2, "big") + name for kind, name in names)
    listed = len(entries) if list_length is None else list_length
    extension = (0).to_bytes(2, "big") + (len(entries) + 2).to_bytes(2, "big") + listed.to_bytes(2, "big") + entries
    extensions = extension + more
    body = b"\x03\x03" + b"\0" * 32 + b"\0" + b"\0\x02\x13\x01" + b"\x01\0" + len(extensions).to_bytes(2, "big") + extensions
    handshake = b"\x01" + len(body).to_bytes(3, "big") + body
    return b"\x16\x03\x01" + len(handshake).to_bytes(2, "big") + handshake


def test_a_server_name_is_read_from_a_well_formed_extension_only():
    """The name a connection is judged by (the allow-list, --no-inspect, the lists) is the one a server reads: exactly
    one host_name that fills its list and its extension, as OpenSSL takes it. A name length past the extension read on
    into the next one; a first entry of another type was taken for the name, where a server that skips it (Go's) reads
    the host_name behind it."""
    assert rt.client_hello_sni(client_hello([(0, b"example.org")])) == ("tls", "example.org")
    alpn = b"\x00\x10\x00\x0b\x00\x09\x08http/1.1"
    assert rt.client_hello_sni(client_hello([(0, b"example.org")], more=alpn)) == ("tls", "example.org")
    over = bytearray(client_hello([(0, b"example.org")], more=alpn))
    at = over.index(b"\x00\x0bexample.org")
    over[at:at + 2] = (11 + 8).to_bytes(2, "big")           # a name length that reaches into the next extension
    assert rt.client_hello_sni(bytes(over)) == ("tls", None)
    for odd in (client_hello([(1, b"released.example"), (0, b"other.example")]),   # another type first
                client_hello([(0, b"released.example"), (0, b"other.example")]),   # two names
                client_hello([(0, b"example.org")], list_length=5),                # a list shorter than its name
                client_hello([(0, b"")]), client_hello([(1, b"example.org")])):
        assert rt.client_hello_sni(odd) == ("tls", None), odd


# --- the user's security check, P5: a request body in an encoding the proxy cannot undo ----------------------------------

@needs_openssl
@pytest.mark.parametrize("encoding", ["br", "zstd", "gzip, br", "gzip, gzip", "compress"])
def test_a_body_the_proxy_cannot_unpack_does_not_pass_the_canary_block(tmp_path, encoding):
    """A canary token in a body is refused (the run blocks: the default) - plain, base64, gzip, deflate. A body sent as
    `Content-Encoding: br` (zstd, a stack of encodings) was searched as the bytes it came in and passed: the server
    unpacks it, the proxy cannot. While the run blocks, such a body is not sent (but to the run's model provider, whose
    conversation is never blocked); with --canary-block off it passes and the record says it went unsearched."""
    import test_canary as tc
    pki = own_pki(tmp_path)
    packed = b"\x8b\x07\x80" + b"opaque to the proxy, a token to the server" + b"\x03"
    request = tc.body_request(packed, f"Content-Encoding: {encoding}\r\n")
    for number, (block, models, status) in enumerate(((True, (), b"403"), (False, (), b"201"),
                                                      (True, ("example.test",), b"201"))):
        (tmp_path / str(number)).mkdir()
        proxy, upstream = tc.canary_proxy(tmp_path / str(number), pki, [("aws", tc.c.aws_secret())], block=block,
                                          models=models)
        proxy.server.decide_start = {"embedded-urls": "allow"}  # (the URL guard holds such a body too: its own test)
        try:
            answer = tc.send(proxy, pki, request)
            assert answer.startswith(b"HTTP/1.1 " + status), (block, models, answer[:200])
            record = [r for r in proxy.records(until=lambda r: r.get("event") in ("http", "denied"))
                      if r.get("event") in ("http", "denied")][-1]
            if status == b"403":
                assert b"cannot be searched" in answer and record["event"] == "denied"
                assert "canary" in record["reason"] and "canaries=report" in record["reason"]
            else:
                assert record["event"] == "http" and record["canary_unread"] == encoding
            # a body it reads (gzip, without a token) and a request without a body pass as before
            import gzip
            assert tc.send(proxy, pki, tc.body_request(gzip.compress(b"nothing here"), "Content-Encoding: gzip\r\n")
                           ).startswith(b"HTTP/1.1 201")
            assert tc.send(proxy, pki, f"GET /x HTTP/1.1\r\nHost: example.test\r\nContent-Encoding: {encoding}\r\n"
                           "Connection: close\r\n\r\n".encode()).startswith(b"HTTP/1.1 200")
        finally:
            proxy.close()
            upstream.shutdown()


@needs_openssl
def test_a_body_the_proxy_cannot_unpack_is_held_by_the_url_guard_as_what_it_cannot_read(tmp_path):
    """embedded-urls@HOST: the URLs a request carries are judged before it goes out. A body in an encoding the proxy
    cannot undo may carry any: the record says it went unread, and where the run blocks (embedded-urls=block, a
    security mode that blocks) it is not sent. Where the run asks, nothing is asked (there is no URL to show) and it
    goes on, recorded - as a body the secret guard only reports on; allow: nothing is looked at."""
    import test_proxy as tp
    pki = own_pki(tmp_path)
    upstream = tp.serve(tp.Handler, pki["server"])
    body = b"\x8b\x07\x80 what only the server unpacks \x03"
    request = (b"POST /fetch HTTP/1.1\r\nHost: example.test\r\nContent-Type: application/json\r\nContent-Encoding: br\r\n"
               b"Content-Length: %d\r\nConnection: close\r\n\r\n" % len(body)) + body
    asked = []
    try:
        for number, (decide, strict, status) in enumerate((
                ({}, False, b"201"), ({"embedded-urls": "ask"}, True, b"201"), ({"embedded-urls": "block"}, False, b"403"),
                ({}, True, b"403"), ({"embedded-urls": "report"}, True, b"201"), ({"embedded-urls": "allow"}, True, b"201"))):
            (tmp_path / str(number)).mkdir()
            proxy = tp.Proxy(tmp_path / str(number), pki, upstream.server_address[1],
                             {"decide": decide, "url_guard": {"strict": strict}})
            proxy.server.asker = lambda kind, details: asked.append(kind) or {"decision": "deny"}
            try:
                answer = tp.https_request(proxy.port, pki["ca"], request)
                assert answer.startswith(b"HTTP/1.1 " + status), (decide, answer[:300])
                record = [r for r in proxy.records(until=lambda r: r.get("event") in ("http", "denied"))
                          if r.get("event") in ("http", "denied")][-1]
                if decide.get("embedded-urls") == "allow":
                    assert "embedded_urls" not in record
                else:
                    assert record["embedded_urls"]["unread"] == "br"
                if status == b"403":
                    assert b"embedded-urls@example.test=allow" in answer and record["rule"] == "embedded-url"
            finally:
                proxy.close()
        assert asked == []  # (never a question about a body nobody can show)
    finally:
        upstream.shutdown()


# --- the user's security check, F1+P1: what a WebSocket's client sends after the handshake --------------------------------

def frame(payload, mask=b"\x11\x22\x33\x44", opcode=1, fin=True, rsv1=False):
    """One WebSocket frame of a client (masked with MASK; None: unmasked)."""
    first = (0x80 if fin else 0) | (0x40 if rsv1 else 0) | opcode
    size = len(payload)
    length = bytes([size]) if size < 126 else b"\x7e" + size.to_bytes(2, "big") if size < 65536 else \
        b"\x7f" + size.to_bytes(8, "big")
    if mask is None:
        return bytes([first]) + length + payload
    masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    return bytes([first]) + bytes([length[0] | 0x80]) + length[1:] + mask + masked


def test_websocket_frames_are_read_as_the_server_reads_them():
    payloads = [b"", b"hello", b"x" * 125, b"y" * 126, b"z" * 65535, bytes(range(256)) * 300, b"ping"]
    stream = b"".join(frame(payload, mask=bytes([index + 1, 7, 99, 250]), opcode=9 if payload == b"ping" else 2)
                      for index, payload in enumerate(payloads)) + frame(b"plain", mask=None)
    for step in (1, 3, 1000, len(stream)):
        frames, got = rt.WebSocketFrames(), b""
        for at in range(0, len(stream), step):
            got += b"".join(frames.feed(stream[at:at + step]))
        assert got == b"".join(payloads) + b"plain", step
        assert not frames.packed
    packed = rt.WebSocketFrames()
    packed.feed(frame(b"deflated", rsv1=True))
    assert packed.packed  # (permessage-deflate: its payload is not what the server reads)


class WebSocketServer:
    """A TLS server that takes a WebSocket handshake and keeps what the client sends after it."""

    def __init__(self, context):
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen()
        self.port, self.got, self.heads = self.listener.getsockname()[1], [], []
        self.context = context
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                raw, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self.one, args=(raw,), daemon=True).start()

    def one(self, raw):
        try:
            with self.context.wrap_socket(raw, server_side=True) as tls:
                tls.settimeout(10)
                head = b""
                while b"\r\n\r\n" not in head:
                    head += tls.recv(65536)
                self.heads.append(head)
                tls.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n")
                data = b""
                self.got.append(data)
                while True:
                    piece = tls.recv(65536)
                    if not piece:
                        break
                    self.got[-1] = data = data + piece
        except (OSError, ssl.SSLError):
            pass

    def close(self):
        socket_guard.close_listener(self.listener)


def websocket_through(proxy, ca, pieces, wait=0.4):
    """(what came back, whether the proxy ended the connection) of a WebSocket through PROXY whose client sends PIECES."""
    context = ssl.create_default_context(cafile=str(ca))
    with socket.create_connection(("127.0.0.1", proxy.port), timeout=10) as raw, \
            context.wrap_socket(raw, server_hostname="example.test") as tls:
        tls.sendall(b"GET /socket HTTP/1.1\r\nHost: example.test\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                    b"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n"
                    b"Sec-WebSocket-Extensions: permessage-deflate; client_max_window_bits\r\n\r\n")
        head = b""
        while b"\r\n\r\n" not in head:
            head += tls.recv(65536)
        assert head.startswith(b"HTTP/1.1 101"), head
        ended = False
        try:
            for piece in pieces:
                tls.sendall(piece)
                time.sleep(0.05)
            tls.settimeout(wait)
            more = tls.recv(65536)
            ended = more == b"" or more.startswith(b"HTTP/1.1 403")
        except socket.timeout:
            pass
        except (OSError, ssl.SSLError):
            ended = True
    return head, ended


@needs_openssl
def test_a_websocket_frame_with_a_canary_token_is_not_passed_on(tmp_path):
    """After the 101 the proxy relayed the WebSocket's bytes unread: a canary token (blocked in every request) went out
    in a frame, masked as every client's frame is. The frames a client sends are read as the server reads them and
    searched as a request's body is: the frame with the token is not passed on, and the connection ends."""
    import test_canary as tc
    pki = own_pki(tmp_path)
    token = tc.c.aws_secret()
    server = WebSocketServer(pki["server"])
    forms = [[text, "aws", encoding] for text, encoding in tc.c.forms(token).items()]
    try:
        for number, block in enumerate((True, False)):
            (tmp_path / str(number)).mkdir()
            import test_proxy as tp
            proxy = tp.Proxy(tmp_path / str(number), pki, server.port,
                             {"canary": {"forms": forms, "names": [], "block": block, "model_hosts": []}})
            try:
                clean = frame(b"nothing to see") + frame(b"x" * 70000, opcode=2)
                whole = frame(b'{"stolen": "' + token.encode() + b'"}')
                half = len(whole) // 2
                _, ended = websocket_through(proxy, pki["ca"], [clean, whole[:half], whole[half:], frame(b"after")])
                deadline = time.monotonic() + 3
                while len(server.got[-1]) < len(clean) and time.monotonic() < deadline:
                    time.sleep(0.05)
                records = proxy.records(until=lambda r: r.get("event") in ("denied", "upgraded"))
                assert b"permessage-deflate" not in server.heads[-1]  # (not offered: the frames are read as they are)
                if block:
                    assert ended and server.got[-1].startswith(clean) and len(server.got[-1]) < len(clean) + len(whole)
                    denied = [r for r in records if r.get("event") == "denied"][-1]
                    assert denied["canary"]["canary"] == "aws" and "websocket" in denied["canary"]["encoding"]
                    assert denied["url"].endswith("/socket")
                else:  # --canary-block off: passed on as it came, and reported
                    assert server.got[-1] == clean + whole + frame(b"after")
                    upgraded = [r for r in proxy.records(until=lambda r: r.get("event") == "upgraded")
                                if r.get("event") == "upgraded"][-1]
                    assert upgraded["canary"]["canary"] == "aws"
            finally:
                proxy.close()
    finally:
        server.close()


@needs_openssl
def test_a_websocket_frame_with_a_secret_is_held_by_the_secret_guard(tmp_path):
    import test_egress_dlp as dlp
    import test_proxy as tp
    pki = own_pki(tmp_path)
    server = WebSocketServer(pki["server"])
    proxy = tp.Proxy(tmp_path, pki, server.port, {"secrets": dlp.settings(on_send="block", on_shape="block")})
    try:
        clean = frame(b"hello") * 3
        _, ended = websocket_through(proxy, pki["ca"], [clean, frame(f"token {dlp.API_TOKEN}".encode()), frame(b"after")])
        assert ended and server.got[-1] == clean
        denied = [r for r in proxy.records(until=lambda r: r.get("event") == "denied") if r.get("event") == "denied"][-1]
        assert denied["secret"]["found"][0]["id"] == "env:API_TOKEN" and "secret guard" in denied["reason"]
        # without a finding the frames pass byte for byte, of any size and split anywhere
        frames = [frame(bytes([65 + index]) * size, opcode=2) for index, size in enumerate((0, 125, 126, 65535, 65536))]
        sent = b"".join(frames)
        _, ended = websocket_through(proxy, pki["ca"], [sent[at:at + 9000] for at in range(0, len(sent), 9000)])
        deadline = time.monotonic() + 3
        while len(server.got[-1]) < len(sent) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not ended and server.got[-1] == sent
    finally:
        proxy.close()
        server.close()


# --- the user's security check, P4: how long an address stays "a server of NAME" for --no-inspect ------------------------

def test_a_proof_that_an_address_serves_a_name_is_kept_a_minute_not_ten(tmp_path):
    """--no-inspect HOST passes a connection unopened where the address proves the name with a certificate (a probe of
    the proxy's own: the connection itself cannot be read). The answer was kept 600 s: an address that stopped being
    the host's passed that long on the old proof. Kept PROXY_VERIFIED_SECONDS (60) now; a pinned address needs none."""
    import contextlib
    server = rt.ProxyServer.__new__(rt.ProxyServer)
    server.lock, server.verified, server.run_dir, probes, proves = threading.Lock(), {}, tmp_path, [], [True]
    server.pinned_to = lambda name, address, port: False

    class Upstream:
        def wrap_socket(self, raw, server_hostname):
            probes.append(server_hostname)
            if not proves[0]:
                raise ssl.SSLCertVerificationError(1, "certificate verify failed")
            return contextlib.nullcontext()
    server.upstream_context = lambda name, port: Upstream()
    server.connect = lambda where, timeout=None: contextlib.nullcontext()
    assert rt.PROXY_VERIFIED_SECONDS <= 60
    assert server.serves_name("192.0.2.5", 443, "example.test") and probes == ["example.test"]
    assert server.serves_name("192.0.2.5", 443, "example.test") and len(probes) == 1   # (kept: no probe per connection)
    key = ("192.0.2.5", 443, "example.test")
    assert 0 < server.verified[key] - time.monotonic() <= rt.PROXY_VERIFIED_SECONDS
    proves[0] = False
    server.verified[key] = time.monotonic() - 0.01                                     # (its time is over)
    assert not server.serves_name("192.0.2.5", 443, "example.test") and len(probes) == 2


def test_a_model_servers_error_of_digits_is_translated_at_once():
    """The token counts of a context overflow are looked for in the server's message - with an expression that read a
    run of digits again from each of them: an error body of 64 KiB of digits took half a minute (the interpreter held)."""
    message = "maximum context length " + "7" * 65000
    started = time.monotonic()
    made = json.loads(rt.llm_xlate_error("messages", 400, json.dumps({"error": {"message": message}}).encode()))
    assert time.monotonic() - started < 1.5 and made["error"]["message"].startswith("prompt is too long")
    made = json.loads(rt.llm_xlate_error("messages", 400, json.dumps({"error": {
        "message": "This model's maximum context length is 8,192 tokens, however you requested 9000 tokens"}}).encode()))
    assert made["error"]["message"].startswith("prompt is too long: 9000 tokens > 8192 maximum")
