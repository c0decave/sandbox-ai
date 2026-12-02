"""The Streamable HTTP bridge (mcp_http.py: Burp's MCP extension, endpoints on this host's loopback) with MCP
2026-07-28 (docs/design/mcp-protocol-2026.md): no session; each request names its version in _meta and in
MCP-Protocol-Version, its method in Mcp-Method, its name in Mcp-Name, x-mcp-header parameters in Mcp-Param-*; a
modern error in an HTTP 400 is what a client's era probe reads (passed on as it came); an answer that ends without
the response (2025-11-25's SSE polling, not resumed here) is answered with an error instead of never.

A fake modern endpoint (it validates the headers as the spec's servers must) and a 2025-11-25 one that closes its
event stream early."""
import base64
import http.server
import importlib.util
import io
import json
from pathlib import Path
import socket
import threading

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("mcp_http_revisions", ROOT / "sandbox" / "mcp_http.py")
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)

MODERN = "2026-07-28"
META = {"io.modelcontextprotocol/protocolVersion": MODERN, "io.modelcontextprotocol/clientCapabilities": {}}
TOOLS = [{"name": "execute_sql", "inputSchema": {"type": "object", "properties": {
             "region": {"type": "string", "x-mcp-header": "Region"}, "query": {"type": "string"}}}},
         {"name": "bad_mark", "inputSchema": {"type": "object", "properties": {
             "rows": {"type": "array", "items": {"type": "string", "x-mcp-header": "Row"}}}}},
         {"name": "plain", "inputSchema": {"type": "object"}}]


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def decoded(value):
    if value and value.startswith("=?base64?") and value.endswith("?="):
        return base64.b64decode(value[9:-2]).decode("utf-8")
    return value


class Endpoint:
    """MODE "modern": a 2026-07-28 server that checks the headers against the body (400 with the JSON-RPC error);
    "early": a 2025-11-25 server whose event stream for tools/call ends before its response; "paged": a modern one that
    lists one tool to a page (nextCursor)."""

    def __init__(self, mode="modern"):
        self.mode, self.seen = mode, []
        self.port = free_port()
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                owner.seen.append((dict(self.headers), body))
                if owner.mode == "early":
                    if body.get("method") == "initialize":
                        return self.send({"jsonrpc": "2.0", "id": body["id"], "result": {
                            "protocolVersion": "2025-11-25", "capabilities": {"tools": {}},
                            "serverInfo": {"name": "early"}}}, {"Mcp-Session-Id": "s1"})
                    if "id" not in body:
                        return self.raw(202, b"")
                    stream = b'id: e1\nretry: 1000\ndata: \n\n'  # primes the stream, then closes it (SEP-1699)
                    return self.raw(200, stream, "text/event-stream")
                version = (body.get("params") or {}).get("_meta", {}).get("io.modelcontextprotocol/protocolVersion")
                if self.headers.get("MCP-Protocol-Version") != version:
                    return self.error(body, -32020, "Header mismatch: MCP-Protocol-Version")
                if version != MODERN:
                    return self.error(body, -32022, "Unsupported protocol version",
                                      {"supported": [MODERN], "requested": version})
                if self.headers.get("Mcp-Method") != body["method"] or "Mcp-Session-Id" in self.headers:
                    return self.error(body, -32020, "Header mismatch: Mcp-Method")
                if body["method"] == "tools/call":
                    if decoded(self.headers.get("Mcp-Name")) != body["params"]["name"]:
                        return self.error(body, -32020, "Header mismatch: Mcp-Name")
                    region = body["params"]["arguments"].get("region")
                    if body["params"]["name"] == "execute_sql" and decoded(self.headers.get("Mcp-Param-Region")) \
                            != region:
                        return self.error(body, -32020, "Header mismatch: Mcp-Param-Region")
                    result = {"resultType": "complete", "content": [{"type": "text", "text": f"ran in {region}"}]}
                elif body["method"] == "tools/list" and owner.mode == "paged":
                    cursor = body["params"].get("cursor")  # one tool to a page
                    result = {"resultType": "complete", "tools": [TOOLS[0] if cursor is None else TOOLS[1]],
                              **({"nextCursor": "page-2"} if cursor is None else {})}
                elif body["method"] == "tools/list":
                    result = {"resultType": "complete", "tools": TOOLS, "ttlMs": 1000, "cacheScope": "private"}
                else:
                    result = {"resultType": "complete", "supportedVersions": [MODERN], "capabilities": {"tools": {}},
                              "_meta": {"io.modelcontextprotocol/serverInfo": {"name": "modern-sql", "version": "2"}}}
                return self.send({"jsonrpc": "2.0", "id": body["id"], "result": result})

            def error(self, body, code, message, data=None):
                return self.raw(400, json.dumps({"jsonrpc": "2.0", "id": body.get("id"), "error": {
                    "code": code, "message": message, **({"data": data} if data else {})}}).encode())

            def send(self, message, headers=None):
                return self.raw(200, json.dumps(message).encode(), headers=headers)

            def raw(self, status, data, kind="application/json", headers=None):
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                for name, value in (headers or {}).items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(data)

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}/mcp"

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def run(endpoint, *messages):
    """MESSAGES through one bridge, one after the other (as an agent that waits for each answer sends them)."""
    out = io.StringIO()
    bridge = H.Bridge(endpoint.url, out=out)
    for message in messages:
        bridge.forward(message)
    return {found.get("id"): found for found in map(json.loads, out.getvalue().splitlines())}


def modern(ident, method, **params):
    return {"jsonrpc": "2.0", "id": ident, "method": method, "params": {"_meta": META, **params}}


def test_modern_requests_carry_their_headers_and_no_session():
    endpoint = Endpoint()
    try:
        found = run(endpoint, modern(1, "server/discover"), modern(2, "tools/list"),
                    modern(3, "tools/call", name="execute_sql", arguments={"region": "us-west1", "query": "x"}),
                    modern(4, "tools/call", name="execute_sql", arguments={"region": "Zürich ", "query": "x"}))
        assert found[1]["result"]["supportedVersions"] == [MODERN]
        assert [t["name"] for t in found[2]["result"]["tools"]] == ["execute_sql", "plain"]  # bad_mark left out
        assert found[3]["result"]["content"][0]["text"] == "ran in us-west1"
        assert found[4]["result"]["content"][0]["text"] == "ran in Zürich "
        headers = {body["id"]: head for head, body in endpoint.seen}
        assert headers[3]["Mcp-Param-Region"] == "us-west1" and headers[3]["Mcp-Name"] == "execute_sql"
        assert headers[4]["Mcp-Param-Region"].startswith("=?base64?")
        assert all("Mcp-Session-Id" not in head for head in headers.values())
    finally:
        endpoint.close()


def test_a_modern_error_in_an_http_400_is_passed_on_as_it_came():
    """What a dual-era client's probe reads to tell a modern server from a legacy one: -32022 with the versions."""
    endpoint = Endpoint()
    try:
        probe = {"jsonrpc": "2.0", "id": 7, "method": "server/discover", "params": {"_meta": {
            **META, "io.modelcontextprotocol/protocolVersion": "2026-12-01"}}}
        found = run(endpoint, probe)
        assert found[7]["error"]["code"] == -32022 and found[7]["error"]["data"]["supported"] == [MODERN]
    finally:
        endpoint.close()


def test_an_answer_that_ends_without_its_response_is_answered():
    endpoint = Endpoint("early")
    try:
        found = run(endpoint, {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {
            "protocolVersion": "2025-11-25", "capabilities": {}}}, {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "slow", "arguments": {}}})
        assert found[1]["error"]["code"] == -32603 and "without the response" in found[1]["error"]["message"]
    finally:
        endpoint.close()


def test_header_values_and_marks():
    assert H.header_value("us-west1") == "us-west1"
    assert H.header_value(True) == "true" and H.header_value(-7) == "-7"
    for value in ("Hello, 世界", " padded ", "line1\nline2", "=?base64?literal?="):
        encoded = H.header_value(value)
        assert decoded(encoded) == value and encoded.startswith("=?base64?")
    assert H.mirrored_parameters({"type": "object", "properties": {"a": {"type": "object", "properties": {
        "b": {"type": "integer", "x-mcp-header": "B"}}}}}) == [(("a", "b"), "B")]
    for bad in ({"properties": {"a": {"type": "number", "x-mcp-header": "A"}}},
                {"properties": {"a": {"type": "string", "x-mcp-header": "A"}, "b": {"type": "string",
                                                                                    "x-mcp-header": "a"}}},
                {"properties": {"a": {"type": "string", "x-mcp-header": "Bad Name"}}},
                {"anyOf": [{"properties": {"a": {"type": "string", "x-mcp-header": "A"}}}]}):
        try:
            H.mirrored_parameters(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_an_event_without_data_carries_no_message():
    """2025-11-25's priming event (an id, empty data) before the answer in one stream."""
    stream = b'id: e1\nretry: 100\ndata: \n\nevent: message\nid: e2\ndata: {"jsonrpc": "2.0", "id": 1, "result": {}}\n\n'
    assert H.parse_answer("text/event-stream", stream) == [{"jsonrpc": "2.0", "id": 1, "result": {}}]


class Stream:
    """An endpoint whose POST answer is an SSE stream that is never closed by the server (keep-alive comments): MODE
    "respond" sends the response to the request first, "never" only keep-alives, "json-drip" a JSON body (declared
    long) that arrives a byte at a time."""

    def __init__(self, mode):
        self.mode, self.port, self.stop = mode, free_port(), threading.Event()
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"  # (no length: the stream ends when the connection does)

            def log_message(self, *args):
                pass

            def do_POST(self):  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if "id" not in body:
                    self.send_response(202)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json" if owner.mode == "json-drip"
                                 else "text/event-stream")
                if owner.mode == "json-drip":
                    self.send_header("Content-Length", "100000")
                self.end_headers()
                try:
                    if owner.mode == "respond":
                        self.wfile.write(b": keep-alive\n\n")
                        self.wfile.write(("event: message\ndata: " + json.dumps({
                            "jsonrpc": "2.0", "id": body["id"], "result": {"content": []}}) + "\n\n").encode())
                        self.wfile.flush()
                    while not owner.stop.wait(0.05):
                        self.wfile.write(b" " if owner.mode == "json-drip" else b": keep-alive\n\n")
                        self.wfile.flush()
                except OSError:
                    pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}/mcp"

    def close(self):
        self.stop.set()
        self.httpd.shutdown()
        self.httpd.server_close()


def call(endpoint, timeout):
    """The answer to one tools/call and the seconds it took."""
    import time
    out = io.StringIO()
    bridge = H.Bridge(endpoint.url, out=out, timeout=timeout)
    started = time.monotonic()
    bridge.forward({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "t", "arguments": {}}})
    return json.loads(out.getvalue().splitlines()[0]), time.monotonic() - started


def test_an_event_stream_the_server_keeps_open_ends_with_the_response():
    """Burp's extension (and others) keep the SSE stream of an answer open with keep-alives: the call returned only
    at the 3600 s timeout. The stream is ended as soon as the response to the request has arrived."""
    endpoint = Stream("respond")
    try:
        found, seconds = call(endpoint, timeout=30)
        assert found["id"] == 5 and found["result"] == {"content": []}
        assert seconds < 5
    finally:
        endpoint.close()


def test_a_stream_that_never_answers_ends_at_the_deadline_whatever_it_drips():
    """Keep-alives every 50 ms must not extend the one deadline of the answer."""
    endpoint = Stream("never")
    try:
        found, seconds = call(endpoint, timeout=1.5)
        assert found["id"] == 5 and found["error"]["code"] == -32603 and "within" in found["error"]["message"]
        assert 1 <= seconds < 6
    finally:
        endpoint.close()


def test_a_json_body_that_drips_ends_at_the_deadline_too():
    endpoint = Stream("json-drip")
    try:
        found, seconds = call(endpoint, timeout=1.5)
        assert found["error"]["code"] == -32603 and "within" in found["error"]["message"]
        assert 1 <= seconds < 6
    finally:
        endpoint.close()


def test_a_token_an_error_body_quotes_never_reaches_the_agent():
    """A server that answers HTTP 500 with the Authorization header it was sent: the error of the call says [token]."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):  # noqa: N802
            self.rfile.read(int(self.headers["Content-Length"]))
            data = ("bad request, headers: " + self.headers.get("Authorization", "")).encode()
            self.send_response(500)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        out = io.StringIO()
        bridge = H.Bridge(f"http://127.0.0.1:{httpd.server_address[1]}/mcp", out=out, token="s3cr3t-token-value")
        bridge.forward({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        text = out.getvalue()
        assert "s3cr3t-token-value" not in text and "[token]" in text
    finally:
        httpd.shutdown()
        httpd.server_close()
