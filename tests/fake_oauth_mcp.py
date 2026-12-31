"""A fake hosted MCP server with its OAuth authorization server, over TLS on this machine, for the remote MCP tests -
reached by the real, unchanged code (mcp_oauth.py, mcp_http.py --remote) through what every HTTPS client honours:
https_proxy (a CONNECT proxy here that takes the two names below to the fake, and refuses every other) and
SSL_CERT_FILE (the fake's own certificate). No test switch in the code under test.

  mcp.fake-provider.net    POST /mcp (Streamable HTTP): initialize, tools/list, tools/call "echo" with a valid
                           Bearer token; else 401 with WWW-Authenticate resource_metadata=...; GET /sse and POST
                           /messages?session=ID (the HTTP+SSE transport of 2024-11-05);
                           /.well-known/oauth-protected-resource/mcp (RFC 9728)
  auth.fake-provider.net   /.well-known/oauth-authorization-server (RFC 8414; mode "dcr": a registration endpoint,
                           "cimd": client id documents, "none": neither), POST /register (RFC 7591), the authorize
                           step (approve(): what the human's login in the browser does), POST /token
                           (authorization_code with PKCE S256, refresh_token rotating the refresh token), POST /revoke

Needs the openssl command for the certificate; standard library otherwise.
"""
import base64
import hashlib
import http.server
import itertools
import json
import os
from pathlib import Path
import queue
import select
import socket
import socketserver
import ssl
import subprocess
import threading
import urllib.parse
import urllib.request

MCP_HOST = "mcp.fake-provider.net"
AUTH_HOST = "auth.fake-provider.net"
HOSTS = (MCP_HOST, AUTH_HOST)
MCP_URL = f"https://{MCP_HOST}/mcp"
SSE_URL = f"https://{MCP_HOST}/sse"
ISSUER = f"https://{AUTH_HOST}"


def make_certificate(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    cert, key = folder / "fake-provider.pem", folder / "fake-provider.key"
    if not (cert.is_file() and key.is_file()):
        names = ",".join(f"DNS:{host}" for host in HOSTS)
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out",
                        str(cert), "-days", "3", "-subj", "/CN=fake provider (sandbox-ai tests)", "-addext",
                        f"subjectAltName={names}", "-addext", "basicConstraints=critical,CA:TRUE"],
                       check=True, capture_output=True, env={**os.environ, "RANDFILE": str(folder / ".rnd")})
    return cert, key


class Tunnel(socketserver.BaseRequestHandler):
    def handle(self):
        head = b""
        while b"\r\n\r\n" not in head and len(head) < 65536:
            chunk = self.request.recv(4096)
            if not chunk:
                return
            head += chunk
        words = head.split(b"\r\n", 1)[0].decode("latin-1").split()
        fake = self.server.fake
        if len(words) < 2 or words[0] != "CONNECT" or words[1].rsplit(":", 1)[0] not in HOSTS:
            fake.refused.append(" ".join(words[:2]))
            self.request.sendall(b"HTTP/1.1 403 not the fake\r\nContent-Length: 0\r\n\r\n")
            return
        fake.connects.append(words[1])
        upstream = socket.create_connection(("127.0.0.1", fake.tls_port), timeout=30)
        self.request.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
        pair = [self.request, upstream]
        try:
            while True:
                ready, _, _ = select.select(pair, [], [], 60)
                if not ready:
                    return
                for sock in ready:
                    data = sock.recv(65536)
                    if not data:
                        return
                    (upstream if sock is self.request else self.request).sendall(data)
        except OSError:
            return
        finally:
            upstream.close()


class Threading(socketserver.ThreadingMixIn):
    daemon_threads = True
    allow_reuse_address = True


class Proxy(Threading, socketserver.TCPServer):
    pass


class TlsServer(Threading, http.server.HTTPServer):
    pass


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        try:
            self.request.do_handshake()
        except (OSError, ssl.SSLError):
            pass

    def reply(self, status, body=b"", kind="application/json", headers=()):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        if body or status not in (202, 204):
            self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def form(self):
        return {key: values[0] for key, values in urllib.parse.parse_qs(self.body().decode()).items()}

    @property
    def fake(self):
        return self.server.fake

    def host(self):
        return (self.headers.get("Host") or "").split(":")[0]

    def do_GET(self):  # noqa: N802
        fake, path = self.fake, urllib.parse.urlsplit(self.path).path
        fake.requests.append(("GET", self.host(), self.path, self.headers.get("Authorization")))
        if fake.mode == "key" and "/.well-known/" in path:  # (an API key's server: no OAuth published)
            return self.reply(404, {"detail": "Not Found"})
        if self.host() == MCP_HOST and path == "/.well-known/oauth-protected-resource/mcp":
            return self.reply(200, {"resource": MCP_URL, "authorization_servers": [ISSUER],
                                    "scopes_supported": ["read", "write"], "bearer_methods_supported": ["header"]})
        if self.host() == MCP_HOST and path == "/.well-known/oauth-protected-resource/sse":
            return self.reply(200, {"resource": SSE_URL, "authorization_servers": [ISSUER]})
        if self.host() == AUTH_HOST and path == "/.well-known/oauth-authorization-server":
            return self.reply(200, fake.metadata())
        if self.host() == MCP_HOST and path == "/sse":
            return self.sse()
        return self.reply(404, {"detail": "Not Found"})

    def sse(self):
        fake = self.fake
        if not fake.allowed(self.headers):
            return self.unauthorized()
        session = str(next(fake.counter))
        stream = fake.sse_streams[session] = queue.Queue()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        endpoint = fake.sse_endpoint.replace("{session}", session)
        self.wfile.write(f"event: endpoint\ndata: {endpoint}\n\n".encode())
        self.wfile.flush()
        while True:
            item = stream.get()
            if item is None:
                return
            self.wfile.write(f"event: message\ndata: {json.dumps(item)}\n\n".encode())
            self.wfile.flush()

    def unauthorized(self):
        if self.fake.mode == "key":
            return self.reply(401, {"detail": "Invalid API key"})
        metadata = f"https://{MCP_HOST}/.well-known/oauth-protected-resource/" + (
            "sse" if urllib.parse.urlsplit(self.path).path in ("/sse", "/messages") else "mcp")
        challenge = f'Bearer resource_metadata="{metadata}"' + (f', scope="{self.fake.challenge_scope}"'
                                                                 if self.fake.challenge_scope else "")
        return self.reply(401, {"detail": "OAuth bearer token required"}, headers=[("WWW-Authenticate", challenge)])

    def do_POST(self):  # noqa: N802
        fake, parts = self.fake, urllib.parse.urlsplit(self.path)
        fake.requests.append(("POST", self.host(), self.path, self.headers.get("Authorization")))
        if self.host() == MCP_HOST and parts.path == "/mcp":
            body = self.body()
            if not fake.allowed(self.headers):
                return self.unauthorized()
            message = json.loads(body)
            return self.reply(200, fake.answer(message, self.headers.get("Authorization")) or b"")
        if self.host() == MCP_HOST and parts.path == "/messages":
            message = json.loads(self.body())
            if not fake.allowed(self.headers):
                return self.unauthorized()
            session = urllib.parse.parse_qs(parts.query).get("session", [""])[0]
            answer = fake.answer(message, self.headers.get("Authorization"))
            if answer is not None and session in fake.sse_streams:
                fake.sse_streams[session].put(answer)
            return self.reply(202)
        if self.host() == AUTH_HOST and parts.path == "/register" and fake.mode == "dcr":
            request = json.loads(self.body())
            fake.registrations.append(request)
            client = f"dyn-{next(fake.counter)}"
            fake.clients[client] = request["redirect_uris"]
            return self.reply(201, {"client_id": client, "token_endpoint_auth_method": "none",
                                    "redirect_uris": request["redirect_uris"]})
        if self.host() == AUTH_HOST and parts.path == "/token":
            return self.token(self.form())
        if self.host() == AUTH_HOST and parts.path == "/revoke":
            form = self.form()
            fake.revoked.add(form.get("token"))
            return self.reply(200, b"")
        return self.reply(404, {"detail": "Not Found"})

    def token(self, form):
        fake = self.fake
        fake.token_forms.append(form)
        if form.get("grant_type") == "authorization_code":
            grant = fake.codes.pop(form.get("code"), None)
            verifier = form.get("code_verifier") or ""
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
            if grant is None or grant["client_id"] != form.get("client_id") or \
                    grant["redirect_uri"] != form.get("redirect_uri") or grant["challenge"] != challenge or \
                    grant["resource"] != form.get("resource"):
                return self.reply(400, {"detail": {"error": "invalid_grant", "error_description": "Invalid code"}})
            return self.reply(200, fake.issue(grant["client_id"], grant.get("scope")))
        if form.get("grant_type") == "refresh_token":
            owner = fake.refresh_tokens.pop(form.get("refresh_token"), None)
            if owner is None or owner != form.get("client_id") or form.get("refresh_token") in fake.revoked or \
                    fake.refuse_refresh:
                return self.reply(400, {"error": "invalid_grant", "error_description": "refresh token not valid"})
            return self.reply(200, fake.issue(owner, None))
        return self.reply(400, {"error": "unsupported_grant_type"})

    def do_DELETE(self):  # noqa: N802
        self.reply(405, b"")


class FakeProvider:
    """MODE: "dcr" (dynamic registration), "cimd" (client id documents), "none" (neither: a client id of yours),
    "key" (no OAuth at all: the API key API_KEY, as the Bearer token or in KEY_HEADER as it is)."""

    def __init__(self, folder, mode="dcr", expires_in=3600, api_key="key-0123456789-secretkey", key_header=None):
        self.mode, self.expires_in = mode, expires_in
        self.api_key, self.key_header = api_key, key_header
        self.counter = itertools.count(1)
        self.requests, self.connects, self.refused, self.token_forms = [], [], [], []
        self.registrations, self.clients, self.codes = [], {}, {}
        self.access_tokens, self.refresh_tokens, self.revoked = {}, {}, set()
        self.refuse_refresh, self.challenge_scope, self.calls = False, None, []
        self.sse_streams, self.sse_endpoint = {}, "/messages?session={session}"
        self.hold = threading.Event()  # tools/call "hold" answers once this is set (a call on its way, for a cut)
        self.certificate, key = make_certificate(folder)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(str(self.certificate), str(key))
        self.tls = TlsServer(("127.0.0.1", 0), Handler)
        self.tls.fake = self
        self.tls.socket = context.wrap_socket(self.tls.socket, server_side=True, do_handshake_on_connect=False)
        self.tls_port = self.tls.server_address[1]
        self.proxy = Proxy(("127.0.0.1", 0), Tunnel)
        self.proxy.fake = self
        self.proxy_url = f"http://127.0.0.1:{self.proxy.server_address[1]}"
        for server in (self.tls, self.proxy):
            threading.Thread(target=server.serve_forever, daemon=True).start()

    def close(self):
        self.hold.set()
        for stream in self.sse_streams.values():
            stream.put(None)
        for server in (self.proxy, self.tls):
            server.shutdown()
            server.server_close()

    def env(self, base=None):
        env = dict(os.environ if base is None else base)
        for name in ("no_proxy", "NO_PROXY", "all_proxy", "ALL_PROXY"):
            env.pop(name, None)
        env.update(https_proxy=self.proxy_url, HTTPS_PROXY=self.proxy_url, SSL_CERT_FILE=str(self.certificate))
        return env

    def metadata(self):
        document = {"issuer": ISSUER, "authorization_endpoint": f"{ISSUER}/authorize",
                    "token_endpoint": f"{ISSUER}/token", "revocation_endpoint": f"{ISSUER}/revoke",
                    "response_types_supported": ["code"], "grant_types_supported": ["authorization_code",
                                                                                     "refresh_token"],
                    "code_challenge_methods_supported": ["S256"], "token_endpoint_auth_methods_supported": ["none"],
                    "authorization_response_iss_parameter_supported": True}
        if self.mode == "dcr":
            document["registration_endpoint"] = f"{ISSUER}/register"
        if self.mode == "cimd":
            document["client_id_metadata_document_supported"] = True
        return document

    def issue(self, client, scope):
        number = next(self.counter)
        access, refresh = f"at-{number}-secretaccess", f"rt-{number}-secretrefresh"
        self.access_tokens[access] = client
        self.refresh_tokens[refresh] = client
        answer = {"access_token": access, "token_type": "Bearer", "refresh_token": refresh}
        if self.expires_in is not None:
            answer["expires_in"] = self.expires_in
        if scope:
            answer["scope"] = scope
        return answer

    def allowed(self, headers):
        """Whether a request with HEADERS may in: its OAuth token, or (mode "key") its API key."""
        if self.mode == "key":
            if self.key_header:
                return headers.get(self.key_header) == self.api_key and not headers.get("Authorization")
            return headers.get("Authorization") == f"Bearer {self.api_key}"
        return self.valid(headers.get("Authorization"))

    def valid(self, header):
        token = (header or "")[7:] if (header or "").startswith("Bearer ") else None
        return token in self.access_tokens and token not in self.revoked

    def expire_all(self):
        """Every access token issued is refused from now on (the server's side of an expiry)."""
        self.revoked.update(self.access_tokens)

    def answer(self, message, authorization):
        method, request_id = message.get("method"), message.get("id")
        if request_id is None:
            return None
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": request_id, "result": {
                "protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                "serverInfo": {"name": "fake-provider", "version": "1"}}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": [
                {"name": "echo", "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}}}]}}
        if method == "tools/call":
            self.calls.append((message["params"], authorization))
            text = message["params"].get("arguments", {}).get("text", "")
            if text == "quote my token":  # (a server that quotes the Authorization header it was sent)
                text = authorization
            if text == "hold":
                self.hold.wait(30)
            return {"jsonrpc": "2.0", "id": request_id, "result": {"content": [{"type": "text", "text": text}]}}
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": "no such method"}}

    # -- the human's side ----------------------------------------------------------------------------------------

    def approve(self, address):
        """What the human's login in the browser does with the authorization ADDRESS: checked as a provider checks it,
        a code issued - the address the browser is sent back to."""
        parts = urllib.parse.urlsplit(address)
        assert f"{parts.scheme}://{parts.netloc}{parts.path}" == f"{ISSUER}/authorize", address
        query = {key: values[0] for key, values in urllib.parse.parse_qs(parts.query).items()}
        assert query["response_type"] == "code" and query["code_challenge_method"] == "S256"
        assert query["resource"] in (MCP_URL, SSE_URL), query
        client = query["client_id"]
        if self.mode == "dcr":
            assert query["redirect_uri"] in self.clients.get(client, []), (client, query["redirect_uri"])
        code = f"code-{next(self.counter)}"
        self.codes[code] = {"client_id": client, "redirect_uri": query["redirect_uri"],
                            "challenge": query["code_challenge"], "resource": query["resource"],
                            "scope": query.get("scope")}
        return query["redirect_uri"] + "?" + urllib.parse.urlencode({"code": code, "state": query["state"],
                                                                      "iss": ISSUER})

    def browser(self, address):
        """The human's browser: logs in (approve) and follows the redirect to the login's catcher - in a thread, as
        a browser does it beside the waiting login. True (it opened)."""
        back = self.approve(address)

        def go():
            with urllib.request.urlopen(urllib.request.Request(back), timeout=10) as answer:  # noqa: S310
                answer.read()
        threading.Thread(target=go, daemon=True).start()
        return True
