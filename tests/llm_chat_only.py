"""A model server that has Chat Completions only (POST /v1/chat/completions, GET /v1/models) and nothing else - no
/v1/messages, no /v1/responses: what the API translation of the relay (runtime.llm_xlate_*) is for - and the real
proxy (runtime.ProxyServer) in front of it, as a start with --llm NAME has it. Shared by the translation's tests."""
import argparse
import http.server
import importlib.util
import json
import os
from pathlib import Path
import socket
import threading
import time
from test_proxy import complete_records  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("sandbox_runtime_chat_only", "sandbox/runtime.py")
llm = load("sandbox_llm_chat_only", "sandbox/llm.py")


def sse(*chunks, sep=b"\n\n"):
    """Chat Completions server-sent events: each chunk a data line (bytes as they are, else JSON), then [DONE]."""
    lines = [c if isinstance(c, bytes) else json.dumps(c, ensure_ascii=False).encode() for c in chunks]
    return b"".join(b"data: " + line + sep for line in lines) + b"data: [DONE]" + sep


def chunk(delta=None, finish=None, usage=None, ident="chatcmpl-1", model="m", **more):
    """One chat.completion.chunk."""
    found = {"id": ident, "object": "chat.completion.chunk", "created": 1, "model": model,
             "choices": [{"index": 0, "delta": delta or {}, "finish_reason": finish}] if delta is not None or finish
             else [], **more}
    if usage is not None:
        found["usage"] = usage
    return found


class ChatOnly(http.server.BaseHTTPRequestHandler):
    """The server. Class state, set by a test: ANSWER (a function (request body) -> (status, body bytes, streamed)),
    BODIES (the requests it got), HEADERS (their headers), PATHS."""
    protocol_version = "HTTP/1.1"
    answer = None
    bodies, headers, paths = [], [], []
    split = 0      # a streamed answer is cut into pieces of this many bytes (0: its events)
    chunked_json = False

    def log_message(self, *args):
        pass

    @classmethod
    def reset(cls, answer):
        cls.answer, cls.bodies, cls.headers, cls.paths, cls.split, cls.chunked_json = answer, [], [], [], 0, False

    def do_GET(self):
        ChatOnly.paths.append(self.path)
        if self.path.split("?")[0].endswith("/models"):
            body = json.dumps({"object": "list", "data": [{"id": "m", "object": "model", "created": 1700000000}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}"
        ChatOnly.paths.append(self.path)
        ChatOnly.headers.append({k.lower(): v for k, v in self.headers.items()})
        if not self.path.endswith("/chat/completions"):
            body = json.dumps({"error": {"message": f"unknown path {self.path}", "type": "not_found"}}).encode()
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        document = json.loads(raw)
        ChatOnly.bodies.append(document)
        status, body, streamed = ChatOnly.answer(document)
        self.send_response(status)
        if streamed:
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            size = ChatOnly.split
            pieces = [body[i:i + size] for i in range(0, len(body), size)] if size else \
                [part + b"\n\n" for part in body.split(b"\n\n") if part]
            for piece in pieces:
                self.wfile.write(b"%x\r\n" % len(piece) + piece + b"\r\n")
                self.wfile.flush()
                time.sleep(0.001)
            self.wfile.write(b"0\r\n\r\n")
        elif ChatOnly.chunked_json:
            self.send_header("Content-Type", "application/json")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for i in range(0, len(body), 17):
                piece = body[i:i + 17]
                self.wfile.write(b"%x\r\n" % len(piece) + piece + b"\r\n")
            self.wfile.write(b"0\r\n\r\n")
        else:
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)


class Server:
    def __init__(self, answer):
        ChatOnly.reset(answer)
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), ChatOnly)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class Relay:
    """The real ProxyServer with the --llm entry of a stored endpoint (kind openai-compatible: no Messages API, no
    Responses API), its firewall redirect replaced by a fixed destination: the chat-only server. TRANSLATE: the
    entry's "translate"; ENTRY: more of the proxy entry."""

    def __init__(self, tmp_path, port, translate=None, agent="claude", kind="openai-compatible", traffic=False, **entry):
        run_dir = tmp_path / "run"
        rt.create_ca(run_dir, tmp_path / "ca", bundles=())
        self.log = tmp_path / "connections.jsonl"
        self.fd = os.open(self.log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        llm.main(["add", "gw", "--kind", kind, "--url", f"http://127.0.0.1:{port}", "--model", "m"],
                 out=lambda line: None)
        a = argparse.Namespace(llm="gw", agent=agent, llm_param=[])
        a.llm_addresses = ["127.0.0.1"]
        proxy = llm.proxy_entry(a)
        proxy[0]["translate"] = translate if translate is not None else {"messages": True, "responses": True}
        proxy[0].update(entry)
        self.config = {"body_limit": 65536, "allow": {"loopback": [port]}, "llm": proxy}
        self.server = rt.ProxyServer(self.config, self.fd, None, run_dir=run_dir,
                                     destination=lambda sock: ("127.0.0.1", port))
        self.traffic_path = tmp_path / "llm-traffic-20261113-100000-run-7.jsonl" if traffic else None
        self.write_fd = None
        if traffic:  # the LLM traffic log: the proxy's writer thread, the pipe and the supervisor's file
            read_fd, self.write_fd = os.pipe()
            threading.Thread(target=rt.LlmTrafficFile(read_fd, self.traffic_path).serve, daemon=True).start()
            self.server.traffic = rt.LlmTraffic({"mode": "llm", "run": "run-7"}, self.write_fd, self.server.own_secrets)
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen()
        self.port = self.listener.getsockname()[1]
        self.server.serve([self.listener])

    def request(self, method, path, document=None, headers=()):
        body = json.dumps(document).encode() if document is not None else b""
        head = f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n".encode()
        if document is not None:
            head += b"Content-Type: application/json\r\nContent-Length: %d\r\n" % len(body)
        head += b"".join(f"{k}: {v}\r\n".encode() for k, v in headers) + b"\r\n"
        with socket.create_connection(("127.0.0.1", self.port), timeout=20) as sock:
            sock.sendall(head + body)
            data = b""
            while True:
                piece = sock.recv(65536)
                if not piece:
                    break
                data += piece
        return data

    def post(self, path, document, headers=()):
        return self.request("POST", path, document, headers)

    def records(self, count, timeout=10):
        """The connection log's records (at least COUNT of them), parsed."""
        deadline = time.time() + timeout
        while True:
            lines = complete_records(self.log.read_text())
            if len(lines) >= count or time.time() > deadline:
                return lines
            time.sleep(0.05)

    def traffic_records(self, count, timeout=10):
        """The LLM traffic log's records (at least COUNT of them), parsed."""
        deadline = time.time() + timeout
        while True:
            found = [json.loads(line) for line in self.traffic_path.read_text().splitlines()] \
                if self.traffic_path.exists() else []
            if len(found) >= count or time.time() > deadline:
                return found
            time.sleep(0.05)

    def close(self):
        self.server.close([self.listener])  # (its accept loops end before the listener is closed)
        self.listener.close()
        if self.write_fd is not None:
            self.server.traffic.close()
            os.close(self.write_fd)
        os.close(self.fd)


def dechunk(data):
    """(head, body) of an HTTP answer: a chunked body decoded."""
    head, _, body = data.partition(b"\r\n\r\n")
    if b"transfer-encoding: chunked" not in head.lower():
        return head, body
    out = b""
    while body:
        size, _, rest = body.partition(b"\r\n")
        size = int(size.split(b";")[0] or b"0", 16)
        if size == 0:
            break
        out += rest[:size]
        body = rest[size + 2:]
    return head, out


def events(body):
    """[(event name, data)] of a server-sent-events body (data parsed as JSON)."""
    found = []
    for block in body.decode("utf-8").split("\n\n"):
        name, data = None, None
        for line in block.split("\n"):
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data = line[5:].strip()
        if data is not None:
            found.append((name, json.loads(data)))
    return found
