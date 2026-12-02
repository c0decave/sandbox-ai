#!/usr/bin/env python3
"""An MCP server over Streamable HTTP on this host's loopback - or at a private address of a machine of yours (--lan:
x64dbg's plugin in your Windows VM) - as a stdio MCP server for sandbox-ai's relay.

What the relay (runtime.py --internal-mcp-serve, the gateway with the MCP rules, the call records and the questions)
runs for each connection of a server whose definition has an "endpoint" (mcp.py): Burp's MCP extension in your own
Burp, sandbox-ai's Burp host mode (burp.py). It runs on this host, as you, never in an agent's sandbox: the agent
reaches the endpoint only through the relay, and nothing but this program connects to it. Each JSON-RPC message on
stdin is POSTed to the endpoint (Accept: application/json and text/event-stream; the session's Mcp-Session-Id and
MCP-Protocol-Version); every message of the answer - a JSON body or an SSE stream - goes to stdout as one line. A
request runs in a thread of its own, so a call Burp holds for your approval does not hold a ping or a cancellation.
A session the server forgot (HTTP 404: Burp's extension ends sessions idle for 30 minutes) is opened again with the
client's own initialize and the request sent once more. The URL must be http on loopback (127.0.0.1, localhost,
[::1]): the extension refuses any other Host header. Server-initiated messages outside an answer (the GET stream)
are not read: the extension sends none.

With --lan the URL's host may also be one private address of yours as digits (IPv4 10/8, 172.16/12, 192.168/16,
100.64/10, link-local 169.254/16 except the clouds' metadata address, IPv6 unique-local fc00::/7 and link-local
fe80::/10): never a name (no DNS: the one address checked is the one reached), never a public address, nothing that
means every interface. A token (the server's Bearer token: x64dbg's plugin wants one) comes in the environment
variable SANDBOX_AI_MCP_HTTP_TOKEN, read once and removed from the environment; it goes into each request's
Authorization header and nowhere else - never into an answer, an error or a log line. SANDBOX_AI_MCP_HTTP_HINT: what
an error says when the endpoint does not answer (default: Burp's).

MCP 2026-07-28 (docs/design/mcp-protocol-2026.md) has no session: a request that names its version in params._meta
is sent with that version in MCP-Protocol-Version, its method in Mcp-Method, its tool's, prompt's or resource's name
in Mcp-Name, the tool parameters its definition marks with x-mcp-header in Mcp-Param-* headers (a tool whose marks
break the spec's rules is left out of the list), and no Mcp-Session-Id. An HTTP error whose body is the JSON-RPC error
of the request (a modern server's UnsupportedProtocolVersion, say: what a client's era probe reads) is passed on as
it came. A request whose answer ended without its response (a 2025-11-25 server that closes its SSE stream early
and expects the client to resume it: not done here) is answered with an error that says so. Standard library only.

    python3 -I mcp_http.py [--lan] URL
"""
import base64
import contextlib
import http.client
import ipaddress
import json
import os
import re
import socket
import sys
import threading
import time
from urllib.parse import urlsplit

VERSION = "1"
MESSAGE_LIMIT = 8 << 20  # bytes of one message from the client
ANSWER_LIMIT = 16 << 20  # bytes of one HTTP answer of the server
ANSWER_MESSAGES = 100_000  # messages of one SSE answer (notifications before the response), at most
TIMEOUT = 3600  # seconds one request may take (a call can wait for your approval in Burp)
LOOPBACK = ("127.0.0.1", "localhost", "::1")
# --lan: a private address of a machine of yours (a VM's host-only network) - these networks, never the metadata one.
LAN_NETWORKS = tuple(ipaddress.ip_network(net) for net in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "169.254.0.0/16", "fc00::/7", "fe80::/10"))
# The clouds' metadata services (instance credentials), as vpn_runtime.EGRESS_METADATA refuses them for the servers of
# the catalog: AWS/GCP/Azure/..., ECS, Oracle's, Alibaba Cloud's (100.100.100.200 lies in the 100.64.0.0/10 --lan takes:
# review 2026-12-02 r2-11) and AWS's IPv6 ones.
METADATA = tuple(ipaddress.ip_address(address) for address in (
    "169.254.169.254", "169.254.170.2", "169.254.170.23", "100.100.100.200", "fd00:ec2::254", "fd00:ec2::23"))
TOKEN_ENV = "SANDBOX_AI_MCP_HTTP_TOKEN"
HINT_ENV = "SANDBOX_AI_MCP_HTTP_HINT"
BURP_HINT = ("is Burp running with its MCP extension loaded and enabled (its MCP tab)? sandbox-ai mcp burp extension "
             "shows the jar to load")
TOKEN_PATTERN = re.compile(r"[\x21-\x7e]{1,512}")  # what a Bearer token may hold here: visible ASCII, no blank
NOT_ANSWERING = -32000
VERSION_META = "io.modelcontextprotocol/protocolVersion"
HEADER_NAME = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]{1,100}")  # an HTTP field name (RFC 9110 token)
SAFE_INTEGER = (1 << 53) - 1


def lan_address(host):
    """Whether HOST (a URL's host) is a private address of a machine of yours as digits (LAN_NETWORKS), not the
    metadata service's."""
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    if address in METADATA or str(address) != host.lower():  # (no other spelling: 192.168.056.1, ::ffff:...)
        return False
    return any(address in network for network in LAN_NETWORKS if network.version == address.version)


def checked_url(url, lan=False):
    """(host, port, path) of URL, an http URL on loopback - with LAN also at a private address of yours (lan_address);
    ValueError otherwise."""
    if not isinstance(url, str) or len(url) > 300 or any(c in url for c in "\r\n\t\0 "):
        raise ValueError("the endpoint must be an http URL such as http://127.0.0.1:9876/mcp")
    parts = urlsplit(url)
    try:
        port = parts.port
    except ValueError:
        port = None
    where = parts.hostname in LOOPBACK or (lan and parts.hostname is not None and lan_address(parts.hostname))
    if parts.scheme != "http" or not where or not port or parts.username or parts.password \
            or parts.query or parts.fragment:
        if lan:
            raise ValueError(f"the endpoint {url} is not http://ADDRESS:PORT/PATH with ADDRESS this host's loopback or "
                             "one private address of yours as digits (a VM's host-only address such as "
                             "192.168.56.101; no name, no public address, not 0.0.0.0): plain http, a port, no user, "
                             "query or fragment")
        raise ValueError(f"the endpoint {url} is not http://127.0.0.1:PORT/PATH: only this host's loopback, plain "
                         "http, a port, no user, query or fragment (Burp's extension accepts no other Host)")
    path = parts.path or "/"
    if not re.fullmatch(r"/[A-Za-z0-9._~/-]{0,200}", path) or "/../" in path + "/":
        raise ValueError(f"the endpoint's path {path!r} is not a plain path")
    return parts.hostname, port, path


def modern_version(message):
    """The MCP version a request of 2026-07-28 or later names in params._meta, or None (a handshake-era message)."""
    params = message.get("params") if isinstance(message, dict) else None
    meta = params.get("_meta") if isinstance(params, dict) else None
    version = meta.get(VERSION_META) if isinstance(meta, dict) else None
    return version[:40] if isinstance(version, str) and version >= "2026-07-28" else None


def header_value(value):
    """VALUE (a string, an integer, a boolean) as an MCP header carries it: plain visible ASCII as it is, anything else
    (non-ASCII, control characters, leading or trailing blanks, the sentinel itself) as =?base64?...?=."""
    text = ("true" if value else "false") if isinstance(value, bool) else str(value)
    plain = all(" " <= c <= "~" or c == "\t" for c in text) and text == text.strip(" \t") and not (
        text.startswith("=?base64?") and text.endswith("?="))
    return text if plain else "=?base64?" + base64.b64encode(text.encode("utf-8")).decode("ascii") + "?="


def mirrored_parameters(schema):
    """[(path, header name)] of the parameters a tool's input SCHEMA marks with x-mcp-header (2026-07-28); ValueError
    when a mark breaks the spec's rules: a token name, unique regardless of case, on a string, integer or boolean
    reachable from the root through "properties" alone."""
    found, names = [], set()

    def walk(node, path, reachable, depth):
        if depth > 32:
            raise ValueError("the schema is nested too deeply")
        if isinstance(node, list):
            for item in node:
                walk(item, path, False, depth + 1)
            return
        if not isinstance(node, dict):
            return
        if "x-mcp-header" in node:
            name = node["x-mcp-header"]
            if not reachable or not path:
                raise ValueError("x-mcp-header on a parameter not reached through properties alone")
            if not isinstance(name, str) or not HEADER_NAME.fullmatch(name):
                raise ValueError(f"x-mcp-header {str(name)[:60]!r} is not a header name")
            if name.lower() in names:
                raise ValueError(f"x-mcp-header {name!r} given twice")
            if node.get("type") not in ("string", "integer", "boolean"):
                raise ValueError(f"x-mcp-header {name!r} on a parameter that is no string, integer or boolean")
            names.add(name.lower())
            found.append((path, name))
        for key, value in node.items():
            if key == "properties" and isinstance(value, dict):
                for prop, sub in value.items():
                    walk(sub, path + (prop,), reachable, depth + 1)
            elif key != "x-mcp-header":
                walk(value, path, False, depth + 1)
    walk(schema, (), True, 0)
    return found


def request_headers(message, mirrored):
    """The headers of 2026-07-28 for the request MESSAGE: Mcp-Method, Mcp-Name, Mcp-Param-* (MIRRORED: {tool: [(path,
    name)]} of the tools listed)."""
    method, params = message.get("method"), message.get("params") if isinstance(message.get("params"), dict) else {}
    headers = {"MCP-Protocol-Version": modern_version(message), "Mcp-Method": str(method)}
    source = params.get("uri") if method == "resources/read" else params.get("name") \
        if method in ("tools/call", "prompts/get") else None
    if isinstance(source, str):
        headers["Mcp-Name"] = header_value(source)
    arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
    for path, name in mirrored.get(params.get("name"), []) if method == "tools/call" else []:
        value = arguments
        for key in path:
            value = value.get(key) if isinstance(value, dict) else None
        if isinstance(value, bool) or isinstance(value, str) or isinstance(value, int) and abs(value) <= SAFE_INTEGER:
            headers[f"Mcp-Param-{name}"] = header_value(value)
    return headers


class SessionGone(Exception):
    pass


class NotAnswering(Exception):
    pass


def parse_answer(content_type, body):
    """The JSON-RPC messages of an answer: a JSON body (one message or a batch) or an SSE stream (its data lines)."""
    kind = (content_type or "").split(";")[0].strip().lower()
    text = body.decode("utf-8", "replace")
    if kind == "application/json":
        found = json.loads(text) if text.strip() else []
        return found if isinstance(found, list) else [found]
    if kind == "text/event-stream":
        messages, data = [], []
        for line in text.replace("\r\n", "\n").split("\n") + [""]:
            if line == "":
                # An event without data - 2025-11-25's priming event (an id, empty data) - carries no message.
                if "\n".join(data).strip():
                    messages.append(json.loads("\n".join(data)))
                data = []
            elif line.startswith("data:"):
                data.append(line[6:] if line.startswith("data: ") else line[5:])
        return messages
    raise ValueError(f"the server answered with {kind or 'no content type'}")


class Bridge:
    def __init__(self, url, out=None, timeout=TIMEOUT, lan=False, token=None, hint=None):
        self.url = url
        self.host, self.port, self.path = checked_url(url, lan=lan)
        if token is not None and not (isinstance(token, str) and TOKEN_PATTERN.fullmatch(token)):
            raise ValueError("the endpoint's token must be visible ASCII without blanks (1-512 characters)")
        self.token = token
        self.hint = hint or BURP_HINT
        self.out = out or sys.stdout
        self.timeout = timeout
        self.session = None
        self.protocol = None
        self.initialize = None  # the client's own initialize request: sent again for a session the server forgot
        self.mirrored = {}  # {tool: [(path, header name)]}: what a modern tools/list marked with x-mcp-header
        self.write_lock = threading.Lock()
        self.session_lock = threading.Lock()

    def write(self, message):
        # (every string of it without the token: a server may quote the Authorization header it was sent in a
        # JSON-RPC error or a result, not only in an HTTP error's text - review 2026-12-02 r2-6; replaced in the
        # strings, never in the serialized line, whose escaping of a quote or a backslash would differ)
        line = json.dumps(self.scrubbed_message(message) if self.token else message, separators=(",", ":"),
                          ensure_ascii=False)
        with self.write_lock:
            self.out.write(line + "\n")
            self.out.flush()

    def post(self, message, method="POST"):
        """(messages, session id) of the server's answer to MESSAGE."""
        headers = {"Accept": "application/json, text/event-stream", "User-Agent": f"sandbox-ai-mcp-http/{VERSION}"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        body = None
        if message is not None:
            body = json.dumps(message, separators=(",", ":")).encode()
            headers["Content-Type"] = "application/json"
        if message is not None and modern_version(message):
            headers.update(request_headers(message, self.mirrored))  # stateless: no session
        else:
            if self.session:
                headers["Mcp-Session-Id"] = self.session
            if self.protocol:
                headers["MCP-Protocol-Version"] = self.protocol
        deadline = time.monotonic() + self.timeout  # one deadline for the whole answer, however it drips
        connection = http.client.HTTPConnection(self.host, self.port, timeout=self.timeout)
        # The deadline holds for the status line and the headers too: their reads wait up to the timeout each, and a
        # server that sends a byte of its headers now and then held the call for ever (review 2026-12-02 r2-7).
        # When it has passed, the connection is shut: what reads it then ends at once.
        expired = threading.Event()

        def expire():
            expired.set()
            with contextlib.suppress(OSError, AttributeError):
                connection.sock.shutdown(socket.SHUT_RDWR)
        watchdog = threading.Timer(self.timeout, expire)
        watchdog.daemon = True
        try:
            try:
                connection.request(method, self.path, body=body, headers=headers)
                sock = connection.sock  # (getresponse drops it from the connection of an answer that closes it)
                watchdog.start()
                answer = connection.getresponse()
            except (ConnectionError, OSError, http.client.HTTPException) as exc:
                if expired.is_set():
                    raise ValueError(f"the server did not finish its answer within {self.timeout:g} s") from None
                if isinstance(exc, http.client.HTTPException):
                    raise
                raise NotAnswering(f"{self.url} does not answer ({exc.__class__.__name__}: {exc})") from None
            try:
                data = self.read_answer(sock, answer, deadline, message)
            except ValueError:
                if expired.is_set():
                    raise ValueError(f"the server did not finish its answer within {self.timeout:g} s") from None
                raise
            if expired.is_set():  # (a read the shutdown ended looks like the answer's end: it is cut, not whole)
                raise ValueError(f"the server did not finish its answer within {self.timeout:g} s")
            if answer.status == 404 and "Mcp-Session-Id" in headers and method == "POST":
                raise SessionGone()
            if answer.status in (202, 204) or method == "DELETE":
                return [], answer.getheader("Mcp-Session-Id")
            if answer.status == 401:  # (said without the body or the token: a wrong or missing token)
                raise ValueError("the server refused the token (HTTP 401): " + (
                    "the token sandbox-ai sends is not the server's - copy it again" if self.token else
                    "it wants a token, and none is set"))
            if answer.status != 200:
                errors = self.error_body(answer, data, message)
                if errors:  # the JSON-RPC error of this request (a modern server's -32022, say): passed on
                    return errors, None
                raise ValueError(f"the server answered HTTP {answer.status}: "
                                 f"{self.scrubbed(data[:200].decode('utf-8', 'replace').strip())}")
            return data if isinstance(data, list) else parse_answer(
                answer.getheader("Content-Type"), data), answer.getheader("Mcp-Session-Id")
        finally:
            watchdog.cancel()
            connection.close()

    def scrubbed_message(self, value, depth=0):
        """VALUE (a message as parsed) with the token taken out of every string in it, keys too."""
        if isinstance(value, str):
            return self.scrubbed(value)
        if depth > 64:  # (json.loads keeps to the interpreter's recursion limit; deeper is no message of a server)
            return value
        if isinstance(value, dict):
            return {self.scrubbed(key) if isinstance(key, str) else key: self.scrubbed_message(item, depth + 1)
                    for key, item in value.items()}
        if isinstance(value, list):
            return [self.scrubbed_message(item, depth + 1) for item in value]
        return value

    def scrubbed(self, text):
        """TEXT of a server's answer without this bridge's token: a server's error body may quote what it was sent
        (the Authorization header), and that text goes to the agent as the error of its call."""
        return text.replace(self.token, "[token]") if self.token else text

    def read_answer(self, sock, answer, deadline, message):
        """The body of ANSWER as bytes - or, for a request whose answer is an SSE stream, the list of the messages
        read up to the response to it: the stream is ended as soon as that response has arrived (an extension may
        keep it open with keep-alives for ever, and the call would wait for the whole TIMEOUT). One DEADLINE (a
        monotonic time) holds for the whole answer: each read waits no longer than what is left of it, so a server
        that drips a byte every few seconds cannot extend it. ValueError when the answer is larger than ANSWER_LIMIT
        or not finished in time."""
        kind = (answer.getheader("Content-Type") or "").split(";")[0].strip().lower()
        wanted = message.get("id") if isinstance(message, dict) and "method" in message else None
        stream = kind == "text/event-stream" and answer.status == 200 and wanted is not None
        data, found, total = b"", [], 0
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise ValueError(f"the server did not finish its answer within {self.timeout:g} s")
            try:
                # An answer read to its end is closed - and newer Pythons (3.11.x and 3.12.x of late 2026, 3.13)
                # then close the socket too, whose settimeout raised OSError: every answer of a known length
                # "broke while it was read" (CI 2026-12-02, Burp, x64dbg, every HTTP endpoint). Its end, not a break.
                if answer.isclosed():
                    chunk = b""
                else:
                    sock.settimeout(left)
                    chunk = answer.read1(65536)
            except (TimeoutError, socket.timeout):  # (3.9: socket.timeout is no TimeoutError yet)
                raise ValueError(f"the server did not finish its answer within {self.timeout:g} s") from None
            except OSError as exc:
                raise ValueError(f"the connection broke while the answer was read ({exc.__class__.__name__})") from None
            data += chunk
            total += len(chunk)  # (the whole answer: a stream's events are taken out of DATA as they are read, and a
            # server that streamed notifications without its response grew without a limit - review 2026-12-02 r2-7)
            if len(data) > ANSWER_LIMIT or total > ANSWER_LIMIT or len(found) > ANSWER_MESSAGES:
                raise ValueError(f"the server's answer is larger than {ANSWER_LIMIT >> 20} MiB")
            if stream:
                text = data.replace(b"\r\n", b"\n")
                # Whole events only (a blank line ends one); the rest waits for more bytes - or for the end.
                head, sep, tail = text.rpartition(b"\n\n")
                if sep or not chunk:
                    complete = head + sep if sep else b""
                    found += parse_answer(kind, complete + (tail if not chunk else b""))
                    data = tail if chunk else b""
                    if any(isinstance(item, dict) and "method" not in item and item.get("id") == wanted
                           for item in found):
                        return found
            if not chunk:
                # read1 does not raise IncompleteRead where the body is shorter than its Content-Length (chunked
                # truncation is reported by http.client itself): what is left of the declared length is counted here
                # (review 2026-12-02 r2-13) - a whole JSON message that parsed would be taken for a whole answer.
                if isinstance(answer.length, int) and answer.length > 0:
                    raise ValueError(f"the answer ended {answer.length} bytes before its Content-Length (a broken "
                                     "answer)")
                return found if stream else data

    @staticmethod
    def error_body(answer, data, message):
        """The JSON-RPC error responses to MESSAGE in an HTTP error's body, or []."""
        if not isinstance(message, dict) or "id" not in message:
            return []
        try:
            found = parse_answer(answer.getheader("Content-Type"), data)
        except ValueError:
            return []
        return [item for item in found if isinstance(item, dict) and isinstance(item.get("error"), dict)
                and item.get("id") == message["id"]]

    def listed(self, message, found):
        """A modern tools/list answer FOUND: the x-mcp-header marks of its tools kept (mirrored); a tool whose marks
        break the spec's rules is left out (the spec: a client rejects it), with a warning on stderr."""
        result = found.get("result") if isinstance(found, dict) else None
        tools = result.get("tools") if isinstance(result, dict) else None
        if message.get("method") != "tools/list" or not modern_version(message) or not isinstance(tools, list):
            return found
        kept = []
        for tool in tools:
            name = tool.get("name") if isinstance(tool, dict) else None
            try:
                marks = mirrored_parameters(tool.get("inputSchema")) if isinstance(tool, dict) else []
            except ValueError as exc:
                print(f"sandbox-ai mcp-http: the tool {str(name)[:100]!r} is left out: {exc}", file=sys.stderr)
                continue
            if isinstance(name, str):
                self.mirrored[name] = marks
            kept.append(tool)
        if len(kept) == len(tools):
            return found
        return {**found, "result": {**result, "tools": kept}}

    def reopen(self):
        """A new session with the client's own initialize (its answer is not passed on: the client has one)."""
        self.session = None
        messages, session = self.post(self.initialize)
        self.session = session
        self.post({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def forward(self, message):
        request_id = message.get("id")
        is_request = "method" in message and request_id is not None
        try:
            if message.get("method") == "initialize":
                with self.session_lock:
                    self.initialize = message
                    self.session = None
                    messages, session = self.post(message)
                    self.session = session or self.session
                    for found in messages:
                        result = found.get("result") if isinstance(found, dict) else None
                        if found.get("id") == request_id and isinstance(result, dict) and \
                                isinstance(result.get("protocolVersion"), str):
                            self.protocol = result["protocolVersion"][:40]
            else:
                try:
                    messages, _ = self.post(message)
                except SessionGone:
                    if self.initialize is None:
                        raise
                    with self.session_lock:
                        self.reopen()
                    messages, _ = self.post(message)
        except NotAnswering as exc:
            if is_request:
                self.write({"jsonrpc": "2.0", "id": request_id, "error": {"code": NOT_ANSWERING, "message": (
                    f"{exc}: {self.hint}")}})
            return
        except Exception as exc:  # noqa: BLE001 - the request fails, the connection goes on
            if is_request:
                self.write({"jsonrpc": "2.0", "id": request_id,
                            "error": {"code": -32603, "message": f"the MCP endpoint {self.url}: {exc}"[:2000]}})
            return
        answered = False
        for found in messages:
            if isinstance(found, dict):
                answered = answered or ("method" not in found and found.get("id") == request_id)
                self.write(self.listed(message, found) if found.get("id") == request_id else found)
        if is_request and not answered:
            self.write({"jsonrpc": "2.0", "id": request_id, "error": {"code": -32603, "message": (
                f"the MCP endpoint {self.url} ended its answer without the response to this request (a server that "
                "closes its event stream early and expects the client to resume it: not done by sandbox-ai's bridge)")}})

    def serve(self, stream):
        threads = []
        try:
            while True:
                line = stream.readline(MESSAGE_LIMIT + 1)
                if not line:
                    return 0
                if len(line) > MESSAGE_LIMIT:
                    print("sandbox-ai mcp-http: a message larger than 8 MiB was dropped", file=sys.stderr)
                    continue
                line = line.strip()
                if not line:
                    continue
                try:
                    message = json.loads(line)
                except (ValueError, RecursionError):  # (nested deeper than Python reads: damaged all the same)
                    self.write({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
                    continue
                if not isinstance(message, dict):
                    self.write({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}})
                    continue
                if message.get("method") == "initialize" or "method" not in message or message.get("id") is None:
                    self.forward(message)  # in order: the session first, notifications and answers as they come
                    continue
                thread = threading.Thread(target=self.forward, args=(message,), name="mcp-http", daemon=True)
                thread.start()
                threads = [t for t in threads if t.is_alive()] + [thread]
        finally:
            for thread in threads:
                thread.join(5)
            if self.session:
                try:
                    self.timeout = 5
                    self.post(None, method="DELETE")
                except Exception:  # noqa: BLE001 - the server ends the session itself when idle
                    pass


def main(argv=None, environ=None):
    argv = sys.argv[1:] if argv is None else argv
    environ = os.environ if environ is None else environ
    lan = argv[:1] == ["--lan"]
    argv = argv[1:] if lan else argv
    if len(argv) != 1:
        print("usage: mcp_http.py [--lan] URL", file=sys.stderr)
        return 2
    token = environ.pop(TOKEN_ENV, None) or None  # read once, gone from the environment
    try:
        bridge = Bridge(argv[0], lan=lan, token=token, hint=(environ.get(HINT_ENV) or "")[:400] or None)
    except ValueError as exc:
        print(f"sandbox-ai mcp-http: {exc}", file=sys.stderr)
        return 2
    return bridge.serve(sys.stdin)


if __name__ == "__main__":
    sys.exit(main())
