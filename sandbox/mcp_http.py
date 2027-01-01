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

With --remote the URL is a hosted MCP server on the internet (ElevenLabs' https://api.elevenlabs.io/v1/mcp): https
only, a public name (or a public address as digits), the port of the URL (443 by default). Every address the name
resolves to must be public (never this host, your network, carrier-grade NAT, link-local or the clouds' metadata
service): the connection goes to one of the addresses checked, with TLS and the name checked against the system's
certificates. An https_proxy of this host is used (CONNECT; no_proxy honoured): then the proxy reaches the name.
Nothing but this one host and port is contacted. SANDBOX_AI_MCP_HTTP_OAUTH names the server whose OAuth login
(mcp_oauth.py: sandbox-ai mcp login NAME) gives the Bearer token: read from sandbox-ai's secrets for each request,
refreshed before it expires and once more when the server answers 401 - an answer that the login is over (revoked,
refresh refused) says to log in again. --sse speaks the older HTTP+SSE transport (2024-11-05): one GET event stream,
whose "endpoint" event names where the messages are POSTed (same scheme, host and port only).

    python3 -I mcp_http.py [--lan | --remote [--sse]] URL
"""
import base64
import contextlib
import ipaddress
import json
import os
import re
import socket
import sys
import threading
import time
from urllib.parse import urljoin, urlsplit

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
# --remote with an API key (mcp_remote.py's login "key"): the header the key goes in as it is (X-API-Key) - without
# it the key is the Bearer token of the Authorization header
HEADER_ENV = "SANDBOX_AI_MCP_HTTP_HEADER"
# --remote with an API key: the server whose key is read from sandbox-ai's secrets as the relay starts (its secret:
# mcp_remote.key_secret - MCP_KEY_ and the name in capitals, - as _); a key in TOKEN_ENV comes first (a Mac's VM)
KEY_ENV = "SANDBOX_AI_MCP_HTTP_KEY"
# headers a key never replaces (the request's own)
OWN_HEADERS = {"host", "content-length", "content-type", "accept", "transfer-encoding", "connection", "user-agent",
               "mcp-session-id", "mcp-protocol-version", "mcp-method", "mcp-name", "last-event-id", "te", "upgrade",
               "proxy-authorization", "cookie"}
OAUTH_ENV = "SANDBOX_AI_MCP_HTTP_OAUTH"  # --remote: the server whose OAuth login gives the token (mcp_oauth.py)
# --remote in podman machine's VM (macOS): the Unix socket its tokens are asked at - the Mac keeps them (mcp_machine.py)
BROKER_ENV = "SANDBOX_AI_MCP_HTTP_BROKER"
REMOTE_HINT = "is the server reachable from this host (its name, your network, a proxy)?"
# A public DNS name: labels of letters, digits and -, at least one dot, a top-level label that is no number.
DNS_NAME = re.compile(r"(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z][A-Za-z0-9-]{0,62}")
REMOTE_QUERY = re.compile(r"[A-Za-z0-9._~=&%+-]{0,300}")
HINT_ENV = "SANDBOX_AI_MCP_HTTP_HINT"
BURP_HINT = ("is Burp running with its MCP extension loaded and enabled (its MCP tab)? sandbox-ai mcp burp extension "
             "shows the jar to load")
TOKEN_PATTERN = re.compile(r"[\x21-\x7e]{1,512}")  # what a Bearer token may hold here: visible ASCII, no blank
NOT_ANSWERING = -32000
VERSION_META = "io.modelcontextprotocol/protocolVersion"
HEADER_NAME = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]{1,100}")  # an HTTP field name (RFC 9110 token)
SAFE_INTEGER = (1 << 53) - 1
# --remote: the human's kill switch (sandbox-ai net cut of a run that reaches this server, mcp_egress.cut_source) holds
# for the relay as for the agents and the catalog's servers - what cuts the internet ("public", "all") stops its
# requests and ends what is on its way; looked at this often (seconds), and before every request.
CUT_EVERY = 1.0
CUT_BLOCKS = ("public", "all")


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


def public_address(address):
    """Whether ADDRESS (an ipaddress object) is one of the public internet: not this host, not a private, shared
    (carrier-grade NAT), link-local, multicast or reserved one, not the clouds' metadata service."""
    if address.version == 6 and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return address.is_global and not address.is_multicast and address not in METADATA


def checked_remote_url(url):
    """(host, port, path with its query) of URL, a hosted MCP server: https, a public name or a public address as
    digits, a plain path; ValueError otherwise."""
    if not isinstance(url, str) or len(url) > 500 or any(c in url for c in "\r\n\t\0 \\"):
        raise ValueError("the remote MCP server's URL must be https://HOST/PATH such as https://api.elevenlabs.io/v1/mcp")
    parts = urlsplit(url)
    try:
        port = parts.port or 443
    except ValueError:
        port = None
    host = parts.hostname or ""
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    named = literal is None and DNS_NAME.fullmatch(host) is not None and not host.lower().endswith(
        (".local", ".localhost", ".internal", ".home.arpa", ".lan", ".test", ".invalid", ".example"))
    if parts.scheme != "https" or not port or parts.username or parts.password or parts.fragment or \
            not (named or (literal is not None and public_address(literal))) or \
            not REMOTE_QUERY.fullmatch(parts.query or ""):
        raise ValueError(f"the remote MCP server's URL {url} is not https://HOST[:PORT]/PATH with HOST a public name "
                         "(or a public address): https only, no user, no fragment (a server in your own network: "
                         "add it with --endpoint, or as a catalog server)")
    path = parts.path or "/"
    if not re.fullmatch(r"/[A-Za-z0-9._~/@:+-]{0,300}", path) or "/../" in path + "/" or "/./" in path + "/":
        raise ValueError(f"the remote MCP server's path {path!r} is not a plain path")
    return host.lower(), port, path + (f"?{parts.query}" if parts.query else "")


def public_addresses(host, port):
    """The addresses HOST resolves to - all of them public (public_address), else ValueError: a name that also
    leads into your network or to this host is refused whole, never a part of it used."""
    try:
        found = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise OSError(f"the name {host} does not resolve here ({exc.__class__.__name__})") from None
        found = []
        for info in infos:
            address = ipaddress.ip_address(info[4][0].split("%", 1)[0])
            if address not in found:
                found.append(address)
    refused = [address for address in found if not public_address(address)]
    if refused or not found:
        raise ValueError(f"{host} resolves to {refused[0] if refused else 'nothing'}, which is not a public address: a "
                         "remote MCP server is reached on the public internet only (never this host or your network)")
    return found


def https_proxy_of(host):
    """(proxy host, port, Proxy-Authorization or None) of this host's https_proxy for HOST, or None (none set, HOST in
    no_proxy, or no http:// proxy)."""
    import urllib.request
    proxies = urllib.request.getproxies_environment()
    url = proxies.get("https")
    if not url or urllib.request.proxy_bypass_environment(host, proxies):
        return None
    parts = urlsplit(url if "://" in url else "http://" + url)
    if parts.scheme != "http" or not parts.hostname:
        return None
    login = None
    if parts.username:
        from urllib.parse import unquote
        login = "Basic " + base64.b64encode(f"{unquote(parts.username)}:{unquote(parts.password or '')}".encode()
                                            ).decode("ascii")
    return parts.hostname, parts.port or 80, login


# http.client and ssl (with email's parser: ~12 ms and 2 MiB) are loaded at the first connection, never for the URL
# checks (checked_url, checked_remote_url): `mcp list`, `mcp show` and every start that reads a definition with an
# endpoint or a remote server loaded them for those alone (performance 0.2.92 p2).
MAKING = threading.Lock()


def https_connection_class():
    """PublicHTTPSConnection (made at its first use, once)."""
    made = globals().get("PublicHTTPSConnection")
    if made is not None:
        return made
    with MAKING:
        if "PublicHTTPSConnection" not in globals():
            globals()["PublicHTTPSConnection"] = made_https_connection_class()
    return globals()["PublicHTTPSConnection"]


def __getattr__(name):
    """mcp_http.PublicHTTPSConnection made at its first use (https_connection_class)."""
    if name == "PublicHTTPSConnection":
        return https_connection_class()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def made_https_connection_class():
    """The class PublicHTTPSConnection (http.client and ssl loaded for it)."""
    import http.client
    import ssl

    class PublicHTTPSConnection(http.client.HTTPSConnection):
        """An HTTPS connection to a public host only (public_addresses: the address connected to is one that was
        checked, never a second lookup), TLS against the system's certificates with the name checked; through this
        host's https_proxy where one is set (CONNECT: the proxy resolves the name)."""

        def __init__(self, host, port, timeout):
            proxy = https_proxy_of(host)
            context = ssl.create_default_context()
            if proxy is None:
                super().__init__(host, port, timeout=timeout, context=context)
            else:
                super().__init__(proxy[0], proxy[1], timeout=timeout, context=context)
                self.set_tunnel(host, port, headers={"Proxy-Authorization": proxy[2]} if proxy[2] else None)
            self.target = host

        def connect(self):
            if self._tunnel_host:
                return super().connect()
            last = None
            for address in public_addresses(self.host, self.port):
                try:
                    sock = socket.create_connection((str(address), self.port), self.timeout)
                    break
                except OSError as exc:
                    last = exc
            else:
                raise last or OSError(f"{self.host} cannot be reached")
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)

    return PublicHTTPSConnection


def challenge_params(header):
    """The parameters of a Bearer challenge in a WWW-Authenticate HEADER ({"error", "scope", "resource_metadata",
    ...}), or {}."""
    found = {}
    text = header or ""
    at = text.lower().find("bearer")
    if at < 0:
        return found
    for match in re.finditer(r'([A-Za-z_][A-Za-z0-9_-]*)\s*=\s*(?:"((?:[^"\\]|\\.)*)"|([^\s,"]+))', text[at + 6:]):
        found.setdefault(match.group(1).lower(), (match.group(2) if match.group(2) is not None else match.group(3))
                         .replace('\\"', '"')[:2000])
    return found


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


class Unauthorized(Exception):
    """HTTP 401 of the server (its WWW-Authenticate's Bearer parameters in .params)."""

    def __init__(self, params):
        super().__init__("401")
        self.params = params


class NotAnswering(Exception):
    pass


class Cut(ValueError):
    """The kill switch holds (sandbox-ai net cut): nothing goes to the server until it is lifted."""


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
    def __init__(self, url, out=None, timeout=TIMEOUT, lan=False, token=None, hint=None, remote=False,
                 token_source=None, cut=None, header=None):
        self.url = url
        if header is not None and not (isinstance(header, str) and HEADER_NAME.fullmatch(header)
                                       and header.lower() not in OWN_HEADERS and token is not None):
            raise ValueError("the key's header must be an HTTP field name of its own, with a key")
        self.header = header  # (TOKEN goes in this header as it is, not as the Bearer token of Authorization)
        # --remote: CUT() -> what the kill switch means now (mcp_session_egress.cut_effect), or None without one
        self.cut = cut
        self.cut_held = None
        self.open_connections = set()  # what is on its way to the server: shut when a cut comes
        self.open_lock = threading.Lock()
        self.remote = remote
        self.host, self.port, self.path = checked_remote_url(url) if remote else checked_url(url, lan=lan)
        if token is not None and not (isinstance(token, str) and TOKEN_PATTERN.fullmatch(token)):
            raise ValueError("the endpoint's token must be visible ASCII without blanks (1-512 characters)")
        self.token = token
        # --remote with an OAuth login: TOKEN_SOURCE(force) gives the current access token (refreshed when FORCE or
        # due); every token it gave is kept out of what goes to the client (scrubbed).
        self.token_source = token_source
        self.tokens = [token] if token else []
        self.hint = hint or (REMOTE_HINT if remote else BURP_HINT)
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
        line = json.dumps(self.scrubbed_message(message) if self.tokens else message, separators=(",", ":"),
                          ensure_ascii=False)
        with self.write_lock:  # (the line and its newline apart: LINE + "\n" was one more copy of a big answer)
            self.out.write(line)
            self.out.write("\n")
            self.out.flush()

    def bearer(self, force=False):
        """The Bearer token of the next request: the fixed one, or the OAuth login's (refreshed when FORCE)."""
        if self.token_source is None:
            return self.token
        try:
            token = self.token_source(force)
        except Exception as exc:  # noqa: BLE001 - said to the client as the call's error (no token in it)
            raise ValueError(str(exc)[:1000]) from None
        if not (isinstance(token, str) and TOKEN_PATTERN.fullmatch(token)):
            raise ValueError("the login's access token is not a Bearer token (visible ASCII, 1-512 characters)")
        if token not in self.tokens:
            self.tokens.append(token)
        return token

    def connection(self):
        if self.remote:
            return https_connection_class()(self.host, self.port, self.timeout)
        import http.client
        return http.client.HTTPConnection(self.host, self.port, timeout=self.timeout)

    def cut_problem(self):
        """What is said while the kill switch cuts the internet (the server is on it), else None. A look that fails
        cuts nothing and lifts nothing (as the catalog servers' egress guard)."""
        if self.cut is None:
            return None
        try:
            effect = self.cut()
        except Exception:  # noqa: BLE001
            effect = self.cut_held
        if effect != self.cut_held:
            print("sandbox-ai mcp-http: " + (f"the network is cut (sandbox-ai net cut): {self.url} is not reached"
                                             if effect in CUT_BLOCKS else f"the cut is lifted: {self.url} is reached "
                                             "again"), file=sys.stderr, flush=True)
        self.cut_held = effect
        if effect not in CUT_BLOCKS:
            return None
        return (f"the network is cut (sandbox-ai net cut{': everything' if effect == 'all' else ': the internet'}): "
                f"{self.url} is not reached until the cut is lifted (sandbox-ai net cut RUN off)")

    def held(self, connection):
        """CONNECTION counted as on its way (ended by a cut); a context."""
        bridge = self

        class Held:
            def __enter__(self):
                with bridge.open_lock:
                    bridge.open_connections.add(connection)
                return connection

            def __exit__(self, *_):
                with bridge.open_lock:
                    bridge.open_connections.discard(connection)
        return Held()

    def end_open(self):
        """Everything on its way to the server ended (the kill switch came)."""
        with self.open_lock:
            found = list(self.open_connections)
        for item in found:  # (a connection, or the socket an answer holds: getresponse drops it from a closing one)
            with contextlib.suppress(OSError, AttributeError):
                (item if isinstance(item, socket.socket) else item.sock).shutdown(socket.SHUT_RDWR)

    def watch_cut(self, stopped):
        """Until STOPPED: the kill switch looked at every CUT_EVERY seconds; when it cuts, what is on its way ends."""
        while not stopped.wait(CUT_EVERY):
            if self.cut_problem():
                self.end_open()

    def post(self, message, method="POST", path=None):
        """(messages, session id) of the server's answer to MESSAGE. An OAuth login's token the server refuses
        (401) is refreshed and the request sent once more."""
        problem = self.cut_problem()
        if problem:
            raise Cut(problem)
        try:
            return self.post_once(message, method, path)
        except Unauthorized as refused:
            if self.token_source is None:
                raise ValueError(self.refused_key() if self.token else self.no_login()) from None
            self.bearer(force=True)
            try:
                return self.post_once(message, method, path)
            except Unauthorized:
                raise ValueError(self.login_again(refused.params)) from None

    def authorized(self, headers, token):
        """HEADERS with TOKEN: in the key's own header (self.header), else as the Bearer token of Authorization."""
        if token and self.header:
            headers[self.header] = token
        elif token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def refused_key(self):
        """What a 401 to the fixed token says: a remote server's API key (sandbox-ai mcp login NAME keeps another),
        else an endpoint's token."""
        if self.remote:
            name = os.environ.get("SANDBOX_AI_MCP_NAME") or "NAME"
            return f"the server refused its API key (HTTP 401): keep the right one - sandbox-ai mcp login {name}"
        return "the server refused the token (HTTP 401): the token sandbox-ai sends is not the server's - copy it again"

    def no_login(self):
        """What a 401 says where nothing was sent: a remote server added without a login wants one (its login, or its
        API key, asked by sandbox-ai mcp login NAME), else an endpoint that wants a token."""
        if self.remote:
            name = os.environ.get("SANDBOX_AI_MCP_NAME") or "NAME"
            return f"the server wants a login (HTTP 401): log in to it - sandbox-ai mcp login {name}"
        return "the server refused the token (HTTP 401): it wants a token, and none is set"

    def login_again(self, params):
        """What a 401 of the server says after a fresh token too."""
        name = os.environ.get("SANDBOX_AI_MCP_NAME") or "NAME"
        return (f"the server refuses the login's token (HTTP 401{', ' + params['error'] if params.get('error') else ''}"
                f"): the login was revoked or ended - log in again: sandbox-ai mcp login {name}")

    def post_once(self, message, method="POST", path=None):
        headers = {"Accept": "application/json, text/event-stream", "User-Agent": f"sandbox-ai-mcp-http/{VERSION}"}
        self.authorized(headers, self.bearer())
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
        connection = self.connection()
        with self.held(connection):
            return self.sent(connection, message, method, path, headers, body, deadline)

    def sent(self, connection, message, method, path, headers, body, deadline):
        import http.client
        import ssl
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
                connection.request(method, path or self.path, body=body, headers=headers)
                sock = connection.sock  # (getresponse drops it from the connection of an answer that closes it)
                with self.open_lock:
                    self.open_connections.add(sock)
                watchdog.start()
                answer = connection.getresponse()
            except (ConnectionError, OSError, http.client.HTTPException) as exc:
                problem = self.cut_problem()
                if problem:
                    raise Cut(problem) from None
                if expired.is_set():
                    raise ValueError(f"the server did not finish its answer within {self.timeout:g} s") from None
                if isinstance(exc, http.client.HTTPException):
                    raise
                if isinstance(exc, ssl.SSLCertVerificationError):
                    raise ValueError(f"{self.url}: its certificate is not trusted here ({exc.verify_message})") from None
                raise NotAnswering(f"{self.url} does not answer ({exc.__class__.__name__}: {exc})") from None
            try:
                data = self.read_answer(sock, answer, deadline, message)
            except ValueError:
                problem = self.cut_problem()
                if problem:
                    raise Cut(problem) from None
                if expired.is_set():
                    raise ValueError(f"the server did not finish its answer within {self.timeout:g} s") from None
                raise
            problem = self.cut_problem() if self.cut is not None else None
            if problem:  # (an answer a cut ended looks whole as well)
                raise Cut(problem)
            if expired.is_set():  # (a read the shutdown ended looks like the answer's end: it is cut, not whole)
                raise ValueError(f"the server did not finish its answer within {self.timeout:g} s")
            if answer.status == 404 and "Mcp-Session-Id" in headers and method == "POST":
                raise SessionGone()
            if answer.status in (202, 204) or method == "DELETE":
                return [], answer.getheader("Mcp-Session-Id")
            if answer.status == 401:  # (said without the body or the token: a wrong or missing token)
                raise Unauthorized(challenge_params(answer.getheader("WWW-Authenticate")))
            if answer.status == 403 and self.token_source is not None:
                params = challenge_params(answer.getheader("WWW-Authenticate"))
                if params.get("error") == "insufficient_scope":
                    name = os.environ.get("SANDBOX_AI_MCP_NAME") or "NAME"
                    raise ValueError(f"the server wants more of your account than the login allowed (scope "
                                     f"{params.get('scope') or 'not said'}): log in again with it - sandbox-ai mcp "
                                     f"login {name}" + (f" --scope '{params['scope']}'" if params.get("scope") else ""))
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
            with self.open_lock:
                self.open_connections.discard(locals().get("sock"))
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
        for token in self.tokens:
            text = text.replace(token, "[token]")
        return text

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
        # CHUNKS: the body's pieces, joined once at its end; a stream's text after its last whole event is PENDING
        # (CRLF as LF; CARRY: a CR at the end of a piece, whose LF may come with the next), searched for the end of an
        # event only where the newest piece added to it (SCANNED: how far it was). Adding each piece to all before it
        # copied the answer again with every 64 KiB read, and a stream's whole text was replaced and searched again:
        # an 8 MiB event took 0.55 s of the relay (perf round 0.2.91).
        chunks, found, total = [], [], 0
        pending, carry, scanned = bytearray(), b"", 0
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
            total += len(chunk)  # (the whole answer: a stream's events are taken out of PENDING as they are read, and a
            # server that streamed notifications without its response grew without a limit - review 2026-12-02 r2-7)
            if total > ANSWER_LIMIT or len(found) > ANSWER_MESSAGES:
                raise ValueError(f"the server's answer is larger than {ANSWER_LIMIT >> 20} MiB")
            if not stream:
                if chunk:
                    chunks.append(chunk)
            else:
                piece = carry + chunk
                carry = b"\r" if chunk and piece.endswith(b"\r") else b""
                pending += (piece[:-1] if carry else piece).replace(b"\r\n", b"\n")
                # Whole events only (a blank line ends one); the rest waits for more bytes - or for the end.
                end = pending.rfind(b"\n\n", max(0, scanned - 1))
                scanned = len(pending)
                if end >= 0 or not chunk:
                    cut = end + 2 if chunk else len(pending)
                    complete = bytes(pending[:cut])
                    del pending[:cut]
                    scanned = len(pending)
                    fresh = parse_answer(kind, complete)
                    found += fresh
                    if any(isinstance(item, dict) and "method" not in item and item.get("id") == wanted
                           for item in fresh):
                        return found
            if not chunk:
                # read1 does not raise IncompleteRead where the body is shorter than its Content-Length (chunked
                # truncation is reported by http.client itself): what is left of the declared length is counted here
                # (review 2026-12-02 r2-13) - a whole JSON message that parsed would be taken for a whole answer.
                if isinstance(answer.length, int) and answer.length > 0:
                    raise ValueError(f"the answer ended {answer.length} bytes before its Content-Length (a broken "
                                     "answer)")
                return found if stream else b"".join(chunks)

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
        stopped = threading.Event()
        if self.cut is not None:
            threading.Thread(target=self.watch_cut, args=(stopped,), name="mcp-http-cut", daemon=True).start()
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
            stopped.set()
            for thread in threads:
                thread.join(5)
            if self.session and not self.cut_problem():
                try:
                    self.timeout = 5
                    self.post(None, method="DELETE")
                except Exception:  # noqa: BLE001 - the server ends the session itself when idle
                    pass


class SseBridge(Bridge):
    """The HTTP+SSE transport of 2024-11-05 (--sse): one GET event stream from the server - its first "endpoint"
    event names the URL the client POSTs its messages to (same scheme, host and port, else refused), and every
    "message" event is a message to the client. The stream's end ends the connection (ON_END): the agent's next one
    opens a new stream."""

    def __init__(self, *args, on_end=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.endpoint = None
        self.problem = None
        self.ready = threading.Event()
        self.on_end = on_end
        self.pending = {}  # the ids of the client's requests not answered yet (an answer comes on the stream)
        self.pending_lock = threading.Lock()

    def answered(self, request_id):
        """Whether REQUEST_ID was still waiting for its answer (taken off the list now)."""
        with self.pending_lock:
            return self.pending.pop(json.dumps(request_id), None) is not None

    def fail_pending(self, problem):
        with self.pending_lock:
            waiting, self.pending = list(self.pending.values()), {}
        for request_id in waiting:
            self.write({"jsonrpc": "2.0", "id": request_id, "error": {"code": NOT_ANSWERING, "message": problem}})

    def listen(self):
        answer = None
        connection = None
        try:
            problem = self.cut_problem()
            if problem:
                raise Cut(problem)
            for attempt in (0, 1):
                connection = self.connection()
                with self.open_lock:
                    self.open_connections.add(connection)
                headers = {"Accept": "text/event-stream", "User-Agent": f"sandbox-ai-mcp-http/{VERSION}"}
                self.authorized(headers, self.bearer(force=attempt == 1))
                connection.request("GET", self.path, headers=headers)
                with self.open_lock:
                    self.open_connections.add(connection.sock)
                answer = connection.getresponse()
                if answer.status == 401 and self.token_source is not None and attempt == 0:
                    with self.open_lock:
                        self.open_connections.discard(connection)
                    connection.close()
                    continue
                break
            kind = (answer.getheader("Content-Type") or "").split(";")[0].strip().lower()
            if answer.status == 401:
                raise ValueError(self.login_again(challenge_params(answer.getheader("WWW-Authenticate")))
                                 if self.token_source is not None else self.refused_key() if self.token else
                                 self.no_login())
            if answer.status != 200 or kind != "text/event-stream":
                raise ValueError(f"the server answered its event stream with HTTP {answer.status} ({kind or 'no type'})")
            with contextlib.suppress(OSError, AttributeError):
                connection.sock.settimeout(None)  # (an idle stream is no error: the agent may not call for hours)
            event, data, size = "message", [], 0
            while True:
                line = answer.readline(MESSAGE_LIMIT + 2)
                if not line:
                    break
                size += len(line)
                if size > ANSWER_LIMIT:
                    raise ValueError(f"an event of the server is larger than {ANSWER_LIMIT >> 20} MiB")
                text = line.decode("utf-8", "replace").rstrip("\r\n")
                if text == "":
                    if data:
                        self.event(event, "\n".join(data))
                    event, data, size = "message", [], 0
                elif text.startswith("event:"):
                    event = text[6:].strip()
                elif text.startswith("data:"):
                    data.append(text[6:] if text.startswith("data: ") else text[5:])
            problem = self.cut_problem()  # (a stream the kill switch ended)
            if problem:
                raise Cut(problem)
        except Exception as exc:  # noqa: BLE001 - said to the client's requests, then the connection ends
            if not isinstance(exc, Cut) and self.cut_problem():
                exc = Cut(self.cut_problem())
            self.problem = f"the MCP server {self.url}: " + self.scrubbed(str(exc))[:1000]
            print(f"sandbox-ai mcp-http: {self.problem}", file=sys.stderr)
        finally:
            if connection is not None:
                with self.open_lock:
                    self.open_connections -= {connection, getattr(connection, "sock", None)}
            self.ready.set()
            self.fail_pending((self.problem or f"the MCP server {self.url} ended its event stream: the connection "
                               "ends (the next one opens a new stream)")[:2000])
            if self.on_end is not None:
                self.on_end()

    def event(self, kind, data):
        if kind == "endpoint":
            target = urlsplit(urljoin(self.url, data.strip()))
            try:
                port = target.port or 443
            except ValueError:
                port = None
            if (target.scheme, (target.hostname or "").lower(), port) != ("https", self.host, self.port) or \
                    target.username or not re.fullmatch(r"/[A-Za-z0-9._~/@:+-]{0,300}", target.path or "/") or \
                    not REMOTE_QUERY.fullmatch(target.query or ""):
                raise ValueError(f"its endpoint event names another place ({data.strip()[:100]!r}): refused - "
                                 "messages go to the server's own host only")
            self.endpoint = (target.path or "/") + (f"?{target.query}" if target.query else "")
            self.ready.set()
            return
        if kind != "message":
            return
        try:
            message = json.loads(data)
        except (ValueError, RecursionError):
            return
        for item in message if isinstance(message, list) else [message]:
            if isinstance(item, dict):
                if "method" not in item and "id" in item:
                    self.answered(item["id"])
                self.write(item)

    def forward(self, message):
        request_id = message.get("id")
        is_request = "method" in message and request_id is not None
        problem = None
        if is_request:
            with self.pending_lock:
                self.pending[json.dumps(request_id)] = request_id
        if not self.ready.wait(30) or self.endpoint is None:
            problem = self.problem or f"the MCP server {self.url} named no endpoint for messages within 30 s"
        else:
            try:
                messages, _ = self.post(message, path=self.endpoint)
                for found in messages:  # (a server that answers in the POST itself)
                    if isinstance(found, dict):
                        if "method" not in found and "id" in found:
                            self.answered(found["id"])
                        self.write(found)
            except NotAnswering as exc:
                problem = f"{exc}: {self.hint}"
            except Exception as exc:  # noqa: BLE001 - the request fails, the connection goes on
                problem = f"the MCP server {self.url}: {exc}"
        if problem and is_request and self.answered(request_id):
            self.write({"jsonrpc": "2.0", "id": request_id, "error": {"code": NOT_ANSWERING, "message": problem[:2000]}})

    def serve(self, stream, linger=10):
        threading.Thread(target=self.listen, name="mcp-sse", daemon=True).start()
        try:
            return super().serve(stream)
        finally:
            # The client's input ended: what it asked last is still on its way on the stream - LINGER seconds.
            deadline = time.monotonic() + linger
            while self.pending and time.monotonic() < deadline and not self.problem:
                time.sleep(0.05)


def oauth_module():
    """mcp_oauth.py beside this file (the OAuth login's tokens), loaded once."""
    import importlib.util
    loaded = sys.modules.get("sandbox_ai_mcp_oauth_for_http")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_oauth_for_http",
                                                      os.path.join(os.path.dirname(os.path.realpath(__file__)),
                                                                   "mcp_oauth.py"))
        loaded = importlib.util.module_from_spec(spec)
        sys.modules["sandbox_ai_mcp_oauth_for_http"] = loaded
        spec.loader.exec_module(loaded)
    return loaded


def egress_module():
    """mcp_egress.py beside this file (the kill switch's reader for an MCP server), loaded once."""
    import importlib.util
    loaded = sys.modules.get("sandbox_ai_mcp_egress_for_http")
    if loaded is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_mcp_egress_for_http",
                                                      os.path.join(os.path.dirname(os.path.realpath(__file__)),
                                                                   "mcp_egress.py"))
        loaded = importlib.util.module_from_spec(spec)
        sys.modules["sandbox_ai_mcp_egress_for_http"] = loaded
        spec.loader.exec_module(loaded)
    return loaded


def cut_reader(instance, running=None):
    """CUT() -> what the kill switches of the runs that reach the server's INSTANCE mean for it now (mcp_egress.
    cut_source, as for a catalog server on the internet), or None where that cannot be read (then nothing is cut)."""
    if not instance:
        return None
    try:
        return egress_module().cut_source({"kind": "internet", "server": str(instance)}, running)
    except Exception as exc:  # noqa: BLE001 - said: the relay runs, without the kill switch's look
        print(f"sandbox-ai mcp-http: the kill switch is not looked at ({exc.__class__.__name__}: {exc})",
              file=sys.stderr, flush=True)
        return None


def remote_key(server):
    """The API key of the remote server SERVER from sandbox-ai's secrets (never asked for: a relay has no terminal).
    ValueError: none kept, or the secrets are locked - said with the login that keeps it."""
    name = "MCP_KEY_" + re.sub(r"[^A-Za-z0-9]", "_", server).upper()
    try:
        key = oauth_module().secret_store().get(name, ask=False)
    except (OSError, ValueError) as exc:
        raise ValueError(f"the API key of {server} cannot be read ({exc}): sandbox-ai secrets unlock") from None
    if not key:
        raise ValueError(f"the API key of {server} is not kept here: sandbox-ai mcp login {server}")
    return key.strip()


def main(argv=None, environ=None):
    argv = sys.argv[1:] if argv is None else argv
    environ = os.environ if environ is None else environ
    flags = []
    while argv[:1] and argv[0] in ("--lan", "--remote", "--sse"):
        flags.append(argv[0])
        argv = argv[1:]
    lan, remote, sse = "--lan" in flags, "--remote" in flags, "--sse" in flags
    if len(argv) != 1 or (lan and remote) or (sse and not remote):
        print("usage: mcp_http.py [--lan | --remote [--sse]] URL", file=sys.stderr)
        return 2
    token = environ.pop(TOKEN_ENV, None) or None  # read once, gone from the environment
    header = environ.pop(HEADER_ENV, None) or None
    keyed = environ.pop(KEY_ENV, None) or None
    server = environ.pop(OAUTH_ENV, None) or None
    broker = environ.pop(BROKER_ENV, None) or None
    try:
        source = None
        if (server or broker) and not remote:
            raise ValueError("an OAuth login is for a remote server (--remote)")
        if broker is not None:
            source = oauth_module().BrokerSource(broker)
        elif server is not None:
            source = oauth_module().TokenSource(server, argv[0])
        if (header is not None or keyed is not None) and not remote:
            raise ValueError("an API key is for a remote server (--remote)")
        if keyed is not None and token is None:
            token = remote_key(keyed)
        options = dict(lan=lan, token=token, header=header, hint=(environ.get(HINT_ENV) or "")[:400] or None, remote=remote,
                       token_source=source,
                       cut=cut_reader(environ.get("SANDBOX_AI_MCP_INSTANCE")) if remote else None)
        if sse:
            def ended():
                sys.stdout.flush()
                os._exit(0)  # (the stream is the session: the connection ends with it)
            bridge = SseBridge(argv[0], on_end=ended, **options)
        else:
            bridge = Bridge(argv[0], **options)
    except ValueError as exc:
        print(f"sandbox-ai mcp-http: {exc}", file=sys.stderr)
        return 2
    return bridge.serve(sys.stdin)


if __name__ == "__main__":
    sys.exit(main())
