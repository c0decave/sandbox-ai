# Part 1 of 3 of sandbox/vpn_runtime.py: not a module. vpn_runtime.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of vpn_runtime.py.


# The tunnel's own packets carry this mark (WireGuard's fwmark, OpenVPN's --mark). Setting a mark needs
# CAP_NET_ADMIN (or CAP_NET_RAW) in the network namespace, which the agent and the proxy never have.
MARK = 0xca6c
# tailscaled marks its own sockets (coordination server, DERP, peers) with this value under this mask.
TAILSCALE_MARK = (0x80000, 0xff0000)
TABLE = "sandbox_ai_vpn"
INTERFACES = {"wireguard": "wg0", "openvpn": "tun0", "tailscale": "tailscale0"}
RUN = Path("/run/vpn")
TAILNET = ["100.64.0.0/10", "fd7a:115c:a1e0::/48"]
QUAD100 = "100.100.100.100"  # Tailscale's MagicDNS resolver
FALLBACK_DNS = ["1.1.1.1", "8.8.8.8"]  # what the sandbox uses with --dns when the profile names no resolver
# Tor (vpn add --tor). Containerfile.tor creates debian-tor with this uid before Debian's tor package (which keeps
# an existing debian-tor with a system uid): the kill switch and the agent's firewall know tor's packets by it
# (meta skuid), which only a process with CAP_SETUID could take on, and the agent and the proxy have none.
TOR_UID = 950
TOR_USER = "debian-tor"
TOR_TRANS_PORT = 9040
TOR_SOCKS_PORT = 9050
# Tor Browser's own SocksPort (--browser torbrowser, browser.py): opened only for a start with it, on its default
# port, with Tor Browser's own flags (its torrc-defaults: circuits isolated by the SOCKS credentials it sends per
# site, kept while a connection lives). The agent's firewall lets only TOR_BROWSER_GID - the group of Tor Browser's
# container - reach it (vpn.tor_browser_rules).
TOR_BROWSER_SOCKS_PORT = 9150
TOR_BROWSER_GID = 951
# The resolver behind Tor, on a loopback address of its own (the agent's DNS stub has 127.0.0.1:53): port 53 there is
# TorDnsFront's, which answers with IPv4 only and hands every question to tor's own DNSPort on TOR_DNS_PORT (asked by
# nothing else; tor answers an AAAA question with an IPv6 address whatever its flags say: see TorDnsFront).
TOR_DNS = "127.0.53.1"
TOR_DNS_PORT = 9053
TOR_VIRTUAL_NET = "10.192.0.0/10"  # where AutomapHostsOnResolve maps .onion names
TOR_CHECK = "https://check.torproject.org/api/ip"  # {"IsTor": true, "IP": ...}
# The Tor Project's own onion service: tor maps it at once (no network), an outside resolver has no answer.
ONION_PROBE = "2gzyxa5ihm7nsggfxnu52rck2vv4rvmdlkiu3zzui5du4xyclen53wid.onion"
OUTSIDE_RESOLVER = "1.1.1.1"  # asked to show that a lookup sent elsewhere reaches tor's DNSPort as well
IPV6_PROBE = "2606:4700:4700::1111"  # a literal IPv6 address that must stay unreachable behind Tor
# Tor's bootstrap (a profile's tor.bootstrap_timeout, bootstrap_attempts, bootstrap_stall; bootstrap_settings):
# each attempt has BOOTSTRAP_TIMEOUT seconds, more while its percentage still rises (up to twice as long); one whose
# percentage stays for BOOTSTRAP_STALL seconds has stalled, and tor starts again (a new guard, fresh circuits), up
# to BOOTSTRAP_ATTEMPTS attempts in all. The kill switch stays loaded all the while.
BOOTSTRAP_TIMEOUT = 300
BOOTSTRAP_ATTEMPTS = 3
BOOTSTRAP_STALL = 90
BOOTSTRAP_LIMITS = {"timeout": (60, 3600), "attempts": (1, 10), "stall": (30, 1800)}
BOOTSTRAP_STILL = 30  # while the percentage stays, "still at N%" this often: the launcher sees the start goes on
BOOTSTRAP_RESTART = 15  # seconds a restart of tor may take (the old one ended, the kill switch looked at)
BRIDGE_TRANSPORTS = {"obfs4": "/usr/bin/obfs4proxy"}
DEFAULT_MTU = 1420
DEFAULT_KEEPALIVE = 25  # keeps the conntrack entry (and NAT on the way) of the endpoint alive
ECHO_LIMIT = 64 << 10
# While serving, the address the echo services see is checked again this often (seconds; the payload's
# checks.recheck, 0: never): a provider's exit that moved, a tunnel that stalls, show during the run, not only at
# its start.
RECHECK = 600
LOG_LIMIT = 2 << 20  # bytes of a daemon's log in RUN (wireguard-go.log, openvpn.log, tailscaled.log, tor.log) before it is cut
DAEMON_LOGS = ("wireguard-go.log", "openvpn.log", "tailscaled.log", "tor.log")
# With a Tor profile the first check during the run comes this soon after the start (seconds): it sees the namespace
# with the agent's own firewall in place, not only as it was before the agent started.
FIRST_RECHECK = 60
# The checks' own sockets carry this mark once the container serves (serve, check, resolve): the agent's firewall in
# the same namespace (agent_sandbox.firewall_rules) lets them pass unredirected, so that a check during the run
# measures the tunnel, not the agent's connection proxy or its allow-list. Setting a mark needs CAP_NET_ADMIN, which
# neither the agent nor the proxy has; the kill switch treats a marked check like any other packet (only MARK, the
# tunnel's own, and tailscaled's mark are let past it), so it leaves through the tunnel, or through Tor.
CHECK_MARK = 0xca6d
# A lent connection's sockets (the start's tunnel, lent to its own MCP servers: Lender, below) carry a mark of their
# own. The agent's firewall lets them by too, unredirected - they are the servers', not the agent's - but only AFTER
# its cut chain (agent_sandbox.firewall_rules), where the checks' mark passes before it: `sandbox-ai net cut` judges a
# lent connection as it judges the agent's own packets (runtime.cut_rules), so what the cut forbids stops, also one
# that was open before. The VPN's kill switch treats it like any other packet: through the tunnel, or not at all.
LEND_MARK = 0xca6e
REQUEST_LIMIT = 8 << 20  # the body of an answer to a request of the launcher (llm check|models through the VPN)
REQUEST_TIMEOUT = 10
SERVE_STATE = RUN / "serve.json"  # what `resolve` (podman exec during a run) needs of the tunnel: its resolvers
QTYPES = {4: 1, 6: 28}  # A, AAAA
SECRET_PATTERNS = [re.compile(r"[A-Za-z0-9+/]{42,43}="), re.compile(r"tskey-[A-Za-z0-9-]+"),
                   re.compile(r"\b[0-9]{16}\b")]  # WireGuard keys, Tailscale auth keys, Mullvad accounts


def emit(event, out=None, **fields):
    """One event line for the launcher."""
    stream = out or sys.stdout
    stream.write(json.dumps({"event": event, **fields}) + "\n")
    stream.flush()


def redact(text, extra=()):
    """TEXT without keys, auth keys, account numbers or the given secret values."""
    text = str(text)
    for value in extra:
        if value:
            text = text.replace(value, "[secret]")
    for pattern in SECRET_PATTERNS:
        text = pattern.sub("[secret]", text)
    return text


# --- DNS: a small stub client, so that lookups go to the resolver named, through the tunnel -----------------

def encode_name(name):
    labels = name.rstrip(".").split(".")
    if not name or len(name) > 253:
        raise ValueError(f"invalid name {name!r}")
    out = b""
    for label in labels:
        raw = label.encode("idna") if not label.isascii() else label.encode()
        if not 0 < len(raw) < 64:
            raise ValueError(f"invalid name {name!r}")
        out += bytes([len(raw)]) + raw
    return out + b"\0"


def dns_query_packet(name, qtype, ident):
    return struct.pack("!HHHHHH", ident, 0x0100, 1, 0, 0, 0) + encode_name(name) + struct.pack("!HH", qtype, 1)


def skip_name(data, offset):
    while True:
        if offset >= len(data):
            raise ValueError("truncated DNS reply")
        length = data[offset]
        if length & 0xC0 == 0xC0:
            return offset + 2
        if length == 0:
            return offset + 1
        offset += 1 + length


RCODES = {1: "FORMERR", 2: "SERVFAIL", 4: "NOTIMP", 5: "REFUSED"}


class NoAddress(ValueError):
    """A name the tunnel's resolvers answered for without an address (NXDOMAIN, or no A/AAAA record): definite, unlike
    a resolver that did not answer (resolve_hosts; resolve_command says it as "no_address")."""


class DnsError(ValueError):
    """A resolver's answer with an error code other than NXDOMAIN (RCODE: 2 is SERVFAIL)."""

    def __init__(self, rcode):
        self.rcode = int(rcode)
        named = RCODES.get(self.rcode)
        super().__init__(f"DNS error code {self.rcode}" + (f" ({named})" if named else ""))


def dns_answers(data, ident, qtype):
    """Addresses of type QTYPE in a reply to query IDENT; [] for NXDOMAIN or no data. The resolver follows CNAME
    chains and returns their records in the same answer."""
    if len(data) < 12:
        raise ValueError("short DNS reply")
    rid, flags, qdcount, ancount, _, _ = struct.unpack("!HHHHHH", data[:12])
    if rid != ident or not flags & 0x8000:
        raise ValueError("not a reply to this query")
    rcode = flags & 0xF
    if rcode == 3:
        return []
    if rcode:
        raise DnsError(rcode)
    offset = 12
    for _ in range(qdcount):
        offset = skip_name(data, offset) + 4
    found = []
    for _ in range(ancount):
        offset = skip_name(data, offset)
        if offset + 10 > len(data):
            raise ValueError("truncated DNS reply")
        rtype, rclass, _ttl, length = struct.unpack("!HHIH", data[offset:offset + 10])
        offset += 10
        rdata = data[offset:offset + length]
        if len(rdata) != length:
            raise ValueError("truncated DNS reply")
        offset += length
        if rclass == 1 and rtype == qtype == 1 and length == 4:
            found.append(str(ipaddress.IPv4Address(rdata)))
        elif rclass == 1 and rtype == qtype == 28 and length == 16:
            found.append(str(ipaddress.IPv6Address(rdata)))
    return found


def dns_lookup(name, server, qtype, timeout=4.0, port=53):
    """Addresses of NAME from the resolver SERVER: UDP, TCP when the reply is truncated."""
    ident = secrets.randbits(16)
    packet = dns_query_packet(name, qtype, ident)
    family = socket.AF_INET6 if ipaddress.ip_address(server).version == 6 else socket.AF_INET
    deadline = time.monotonic() + timeout
    with check_socket(family, socket.SOCK_DGRAM) as sock:
        sock.connect((server, port))
        sock.send(packet)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([sock], [], [], remaining)[0]:
                raise TimeoutError(f"no answer from {server}")
            data = sock.recv(4096)
            if len(data) >= 4 and struct.unpack("!H", data[:2])[0] == ident:
                break  # anything else is a stray or spoofed packet: keep waiting
    if struct.unpack("!H", data[2:4])[0] & 0x0200:  # truncated: ask again over TCP
        with check_connection((server, port), timeout=max(deadline - time.monotonic(), 0.5)) as sock:
            sock.sendall(struct.pack("!H", len(packet)) + packet)
            length = struct.unpack("!H", read_exact(sock, 2))[0]
            data = read_exact(sock, length)
    return dns_answers(data, ident, qtype)


def read_exact(sock, size):
    data = b""
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise ValueError("connection closed")
        data += chunk
    return data


def resolver_for(servers, lookup=None):
    """A resolver (name, family) -> [addresses] that asks SERVERS in turn; literal addresses stay as they are."""
    def resolve(name, family):
        ask = lookup or dns_lookup
        try:
            address = ipaddress.ip_address(name)
            return [str(address)] if address.version == family else []
        except ValueError:
            pass
        errors = []
        for server in servers:
            try:
                return ask(name, server, QTYPES[family])
            except (OSError, ValueError) as exc:
                errors.append(f"{server}: {exc}")
        raise OSError("; ".join(errors) or "no resolver")
    return resolve


# tor says "Bootstrapped 100%" before it has a circuit an exit looks names up through: until then its DNSPort answers
# SERVFAIL (or nothing), and it does so for a name one exit cannot resolve. Such an answer means "not yet" (TorDns).
TOR_DNS_PATIENCE = 90  # seconds: how long the lookups wait for tor's first circuit after its bootstrap
TOR_DNS_NAME_PATIENCE = 30  # seconds: once tor has resolved a name, how long another name's SERVFAIL is asked again
TOR_DNS_RESOLVE_PATIENCE = 20  # seconds: a name allowed during the run (vpn.resolver_for_run waits 30 s in all)
# seconds, in all: a lookup the launcher asks the serving container for (handle_request: sandbox-ai llm check's
# resolve and connect, which wait 15 s beyond their own timeout)
TOR_DNS_REQUEST_BUDGET = 12
TOR_DNS_DELAYS = (2, 3, 5, 8, 10, 15)  # the pauses before the 2nd, 3rd, ... try
TOR_DNS_WELL_KNOWN = "check.torproject.org"  # asked too while tor has no circuit: no circuit, or a failing name?


class TorDnsError(OSError):
    """tor's DNSPort gave no answer for a name within the patience (TorDns)."""


class TorDns:
    """Lookups at tor's DNSPort after its bootstrap, patient with SERVFAIL and with no answer: asked again after
    TOR_DNS_DELAYS - while no lookup has worked yet, up to PATIENCE seconds in all for tor's first circuit (every
    other try asks TOR_DNS_WELL_KNOWN too, which tells a missing circuit from a name that fails); once one has, up
    to NAME_PATIENCE seconds for each name. Each try is said (OUT: the launcher's progress). Never past DEADLINE
    (CLOCK's time: the launcher's wait). Only the server it is given is asked - tor's DNSPort on loopback, behind the
    kill switch, which nothing here touches. Any other error (NXDOMAIN is an empty answer, the kill switch's refusal)
    is not tried again."""

    def __init__(self, out=None, patience=TOR_DNS_PATIENCE, name_patience=TOR_DNS_NAME_PATIENCE, deadline=None,
                 clock=time.monotonic, sleep=time.sleep, ask=None, circuit=False):
        self.out, self.patience, self.name_patience, self.deadline = out, patience, name_patience, deadline
        self.clock, self.sleep, self.ask = clock, sleep, ask
        self.circuit = circuit  # a lookup through tor has answered: tor has a circuit
        self.waiting = None  # when the wait for the first circuit began
        self.unanswered = []  # what each lookup without an answer got while there was no circuit (any name)

    @staticmethod
    def not_yet(exc):
        """What an answer of tor's DNSPort that means "not yet" is called, else None."""
        if isinstance(exc, DnsError) and exc.rcode == 2:
            return "SERVFAIL"
        if isinstance(exc, (TimeoutError, socket.timeout)):
            return "no answer"
        return None

    def say(self, text):
        if self.out is not None:
            emit("progress", out=self.out, message=text)

    def lookup(self, name, server, qtype, timeout=4.0, port=53):
        ask = self.ask or tor_own_lookup
        tries, seen, begun, known, entered = 0, [], None, None, self.clock()
        while True:
            tries += 1
            try:
                found = ask(name, server, qtype, timeout=timeout, port=port)
            except (OSError, ValueError) as exc:
                what = self.not_yet(exc)
                if what is None:
                    raise
                seen.append(what)
                if not self.circuit:
                    self.unanswered.append(what)
            else:
                # tor maps an .onion name itself: its answer proves no circuit to an exit
                self.circuit = self.circuit or not name.rstrip(".").lower().endswith(".onion")
                return found
            now = self.clock()
            begun = now if begun is None else begun
            if not self.circuit:
                self.waiting = now if self.waiting is None else self.waiting
                if tries % 2 == 0 and name.rstrip(".").lower() != TOR_DNS_WELL_KNOWN:
                    try:
                        ask(TOR_DNS_WELL_KNOWN, server, 1, timeout=timeout, port=port)
                        self.circuit, begun, known = True, now, True  # the name's own patience from now on
                    except (OSError, ValueError) as exc:
                        known = False
                        if self.not_yet(exc) is None:
                            raise
                        self.unanswered.append(self.not_yet(exc))
            start = begun if self.circuit else self.waiting
            patience = self.name_patience if self.circuit else self.patience
            delay = TOR_DNS_DELAYS[min(tries - 1, len(TOR_DNS_DELAYS) - 1)]
            if now + delay - start > patience or \
                    (self.deadline is not None and now + delay + timeout > self.deadline):
                raise TorDnsError(self.failure(name, seen, now - (begun if self.circuit else entered), known, server,
                                               waited=now - start))
            if self.circuit:
                self.say(f"Tor: {name} has no answer through Tor yet ({seen[-1]}, try {tries}); asking again")
            else:
                self.say(f"Tor: waiting for its first circuit (DNS through Tor: {seen[-1]}, try {tries})")
            self.sleep(delay)

    def failure(self, name, seen, seconds, known, server=TOR_DNS, waited=None):
        """Why NAME has no answer: what it was asked how often (SEEN: each try's "not yet", in SECONDS), and while
        there was no circuit how many lookups of any name went unanswered in WAITED seconds."""
        def count(what):
            return ", ".join(f"{kind} {what.count(kind)}x" for kind in dict.fromkeys(what))
        asked = f"{len(seen)} tr{'ies' if len(seen) != 1 else 'y'} in {int(seconds)} s: {count(seen)}"
        if not self.circuit and len(self.unanswered) > len(seen):
            asked += (f"; {len(self.unanswered)} lookups of any name in {int(waited or seconds)} s since the first "
                      f"unanswered one: {count(self.unanswered)}")
        if name.rstrip(".").lower().endswith(".onion"):  # tor maps these itself, without a circuit or an exit
            via = "" if server == TOR_DNS else f", sent to {server} and redirected there"
            return (f"tor's DNSPort {TOR_DNS} did not map {name} into its virtual network ({asked}{via}): tor is not "
                    "answering lookups yet. Try again in a minute. Nothing left past Tor: the kill switch held "
                    "throughout")
        if self.circuit:
            return (f"tor resolves other names, but not {name} ({asked} from tor's DNSPort {TOR_DNS}): the Tor exits "
                    "could not look it up. Is the name right and its DNS working? Try again later")
        neither = f"; {TOR_DNS_WELL_KNOWN} neither" if known is False else ""
        return (f"tor has bootstrapped, but its DNSPort {TOR_DNS} answered no lookup of {name} ({asked}{neither}): "
                "tor has no working circuit to an exit yet. Try again in a minute; if it stays so, the Tor network "
                "is slow or blocked from here (bridges: sandbox-ai vpn add NAME --tor --bridges FILE), or this "
                "host's clock is off. Nothing left past Tor: the kill switch held throughout")


def system_resolver(name, family):
    """The host's (or container's) own resolver, for one address family."""
    kind = socket.AF_INET if family == 4 else socket.AF_INET6
    try:
        return sorted({info[4][0] for info in socket.getaddrinfo(name, 443, family=kind, type=socket.SOCK_STREAM)})
    except socket.gaierror as exc:
        if exc.errno in (socket.EAI_NONAME, getattr(socket, "EAI_NODATA", -5), getattr(socket, "EAI_ADDRFAMILY", -9)):
            return []
        raise OSError(str(exc)) from None


# --- the address echo: who the internet thinks we are, over IPv4 and IPv6 separately -------------------------

_check_mark = None  # CHECK_MARK once use_check_mark() ran (the serving container), else None


def use_check_mark(mark=CHECK_MARK):
    """Mark the checks' sockets from now on (in the VPN container, which has CAP_NET_ADMIN)."""
    global _check_mark
    _check_mark = mark


def check_socket(family, kind):
    """A socket for a check: marked with CHECK_MARK when use_check_mark() ran. A mark that cannot be set (no
    CAP_NET_ADMIN: a plain container for the baseline) leaves it unmarked."""
    sock = socket.socket(family, kind)
    if _check_mark is not None:
        with contextlib.suppress(OSError):
            sock.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_MARK", 36), _check_mark)
    return sock


def check_connection(address, timeout=None):
    """socket.create_connection for the IP literal ADDRESS (address, port), through check_socket."""
    host, port = address[0], int(address[1])
    try:
        family = socket.AF_INET6 if ipaddress.ip_address(host.split("%")[0]).version == 6 else socket.AF_INET
    except ValueError:  # a name (only in tests: the checks connect to the addresses they resolved)
        return socket.create_connection((host, port), timeout)
    sock = check_socket(family, socket.SOCK_STREAM)
    try:
        if timeout is not None:
            sock.settimeout(timeout)
        sock.connect((host, port))
    except BaseException:
        sock.close()
        raise
    return sock


class PinnedHTTPConnection(http.client.HTTPConnection):
    """HTTP to ADDRESS, whatever the host name resolves to elsewhere (the name came from our own resolver)."""

    def __init__(self, host, address, port, timeout):
        super().__init__(host, port, timeout=timeout)
        self.address = address

    def connect(self):
        self.sock = check_connection((self.address, self.port), self.timeout)


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS to ADDRESS with the certificate checked for the host name (SNI)."""

    def __init__(self, host, address, port, timeout, context):
        super().__init__(host, port, timeout=timeout, context=context)
        self.address = address
        self.tls = context

    def connect(self):
        sock = check_connection((self.address, self.port), self.timeout)
        self.sock = self.tls.wrap_socket(sock, server_hostname=self.host)


def fetch(url, address, timeout=8.0, context=None, limit=ECHO_LIMIT):
    """(status, body) of GET URL from ADDRESS."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme == "https":
        port = parts.port or 443
        connection = PinnedHTTPSConnection(parts.hostname, address, port, timeout,
                                           context or ssl.create_default_context())
    elif parts.scheme == "http":
        port = parts.port or 80
        connection = PinnedHTTPConnection(parts.hostname, address, port, timeout)
    else:
        raise ValueError(f"unsupported URL {url}")
    try:
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        connection.request("GET", target, headers={"User-Agent": "sandbox-ai-vpn-check",
                                                   "Accept": "application/json, text/plain"})
        response = connection.getresponse()
        body = response.read(limit + 1)
        if len(body) > limit:
            raise ValueError("reply too large")
        return response.status, body
    finally:
        connection.close()


def parse_echo(body):
    """(address, provider says VPN or None) of an echo reply: JSON with "ip" (Mullvad: "mullvad_exit_ip") or a bare
    address."""
    text = body.decode("utf-8", "replace").strip()
    vpn = None
    try:
        document = json.loads(text)
    except (ValueError, RecursionError):
        document = None
    if isinstance(document, dict):
        value = next((document[key] for key in ("ip", "IP", "address", "ip_addr") if isinstance(document.get(key), str)), "")
        if isinstance(document.get("mullvad_exit_ip"), bool):
            vpn = document["mullvad_exit_ip"]
        if isinstance(document.get("IsTor"), bool):  # check.torproject.org/api/ip
            vpn = document["IsTor"]
    else:
        value = text.splitlines()[0] if text else ""
    return str(ipaddress.ip_address(value.strip())), vpn


BLOCKED_ERRNOS = {1, 13, 101, 113}  # EPERM (the kill switch), EACCES, ENETUNREACH, EHOSTUNREACH


def echo(urls, family, resolve, get=fetch, timeout=8.0):
    """What the first echo service that answers over IPv4 or IPv6 (FAMILY) sees: {"ip", "vpn", "url"}, or
    {"error", "kind"}: "blocked" (no route or refused locally), "no-address" (the service has no address of this
    family), "failed" (anything else)."""
    errors, kinds, timeouts, refused = [], set(), 0, 0
    for url in urls:
        host = urllib.parse.urlsplit(url).hostname
        try:
            addresses = resolve(host, family)
        except (OSError, ValueError) as exc:
            errors.append(f"{host}: lookup failed: {exc}")
            kinds.add("failed")
            continue
        if not addresses:
            errors.append(f"{host}: no IPv{family} address")
            kinds.add("no-address")
            continue
        try:
            status, body = get(url, addresses[0], timeout)
            if status != 200:
                raise ValueError(f"HTTP {status}")
            ip, vpn = parse_echo(body)
            if ipaddress.ip_address(ip).version != family:
                raise ValueError(f"answered with {ip}")
            return {"ip": ip, "vpn": vpn, "url": url}
        except OSError as exc:
            timed_out = isinstance(exc, (socket.timeout, TimeoutError))
            blocked = exc.errno in BLOCKED_ERRNOS or timed_out
            timeouts += 1 if timed_out and exc.errno not in BLOCKED_ERRNOS else 0
            refused += 1 if exc.errno in BLOCKED_ERRNOS else 0
            kinds.add("blocked" if blocked else "failed")
            errors.append(f"{host}: {exc.strerror or exc}")
        except (ValueError, http.client.HTTPException) as exc:
            kinds.add("failed")
            errors.append(f"{host}: {exc}")
    kind = "blocked" if kinds == {"blocked"} or kinds == {"blocked", "no-address"} else \
        "no-address" if kinds == {"no-address"} else "failed"
    # "timeout": nothing was refused here (EPERM, EACCES, no route: the kill switch, a missing route), only no answer
    # came in time - a tunnel that just came up (echo_retried tries it again).
    return {"error": "; ".join(errors) or "no echo service configured", "kind": kind,
            **({"timeout": True} if timeouts and not refused else {})}


# A connection through a tunnel that just came up (above all a Tor circuit after bootstrap: a slow or refusing exit,
# a TLS connection closed at once) can fail once and work a few seconds later. The address check tries again before
# it says "no connection" - only for an error, never past an answer (an address that is not the VPN's fails at once).
ATTEMPTS, TOR_ATTEMPTS = 2, 4
RETRY_DELAYS = (3, 6, 12)  # seconds before the 2nd, 3rd, 4th attempt (Tor: about 21 s in all, plus each attempt's own)


def echo_retried(urls, family, resolve, get=fetch, timeout=8.0, tor=False, attempts=ATTEMPTS, sleep=time.sleep,
                 deadline=None, clock=time.monotonic):
    """echo(), tried up to ATTEMPTS times while it ends in an error: behind Tor any error (a new circuit may pick
    another exit), else one that is "failed" or a timeout with nothing refused (echo's "timeout") - never what the
    kill switch or a missing route refuses (EPERM, EACCES, ENETUNREACH, EHOSTUNREACH), nor "no-address". DEADLINE
    (CLOCK's time): no attempt starts that could not end before it (TIMEOUT for each echo service); the answer says
    "cut_short" then. The answer of the last attempt, with "attempts" when more than one was made."""
    attempts = max(1, int(attempts))
    per_attempt = float(timeout) * max(1, len(urls))
    cut_short = False
    for attempt in range(attempts):
        result = echo(urls, family, resolve, get, timeout)
        retry = "error" in result and (tor and result.get("kind") != "no-address" or result.get("kind") == "failed"
                                       or bool(result.get("timeout")))
        if not retry or attempt == attempts - 1:
            break
        delay = RETRY_DELAYS[min(attempt, len(RETRY_DELAYS) - 1)]
        if deadline is not None and clock() + delay + per_attempt > deadline:
            cut_short = True  # the launcher would stop waiting before another one ended: the reason is this one
            break
        sleep(delay)
    if attempt:
        result = {**result, "attempts": attempt + 1}
    if cut_short:
        result = {**result, "cut_short": True}
    return result


# --- the kill switch -------------------------------------------------------------------------------------------

def mark_match(mark=MARK, mask=None):
    """The nft expression for packets carrying the tunnel's mark."""
    return f"meta mark and {mask:#x} == {mark:#x}" if mask else f"meta mark {mark:#x}"


def killswitch_rules(interface, endpoints=(), mark=MARK, mask=None, any_marked=False, tunnel_ipv6=True):
    """The table that lets nothing leave this network namespace except through INTERFACE, plus the tunnel's own
    packets (carrying MARK) to its ENDPOINTS [(address, "udp"|"tcp", port)]. ANY_MARKED (Tailscale, whose DERP
    relays, coordination server and peers change at run time) lets marked packets go anywhere. Without
    TUNNEL_IPV6 (the tunnel has no IPv6 address) no IPv6 packet leaves at all, the tunnel included.

    Established connections are not accepted by state: one that left through the tunnel must not continue over
    the uplink when the tunnel goes away. Connections the agent's firewall redirects to its proxy (loopback after
    NAT) pass; the proxy's own connections meet this table again."""
    match = mark_match(mark, mask)
    lines = [f"table inet {TABLE} {{",
             " chain output { type filter hook output priority -5; policy drop;",
             '  oifname "lo" accept']
    if not tunnel_ipv6:
        lines.append(f'  oifname "{interface}" meta nfproto ipv6 drop')
    lines += [f'  oifname "{interface}" accept',
              "  ct status dnat ip daddr 127.0.0.0/8 accept", "  ct status dnat ip6 daddr ::1 accept"]
    if any_marked:
        lines.append(f"  {match} accept")
    for address, proto, port in endpoints:
        ip = ipaddress.ip_address(address)
        if proto not in ("udp", "tcp"):
            raise ValueError(f"endpoint protocol {proto!r}")
        lines.append(f"  {match} {'ip' if ip.version == 4 else 'ip6'} daddr {ip} {proto} dport {int(port)} accept")
    lines += ["  ip6 hoplimit 255 icmpv6 type { nd-router-solicit, nd-neighbor-solicit, nd-neighbor-advert } accept",
              "  reject with icmpx type admin-prohibited", " }",
              " chain input { type filter hook input priority -5; policy drop;",
              '  iifname "lo" accept', "  ct state established,related accept",
              "  ip6 hoplimit 255 icmpv6 type { nd-router-advert, nd-neighbor-solicit, nd-neighbor-advert } accept",
              " }",
              " chain forward { type filter hook forward priority -5; policy drop; }",
              "}", ""]
    return "\n".join(lines)


def covers_all(networks, version):
    """True if NETWORKS (CIDR strings) together cover every address of IP VERSION (0.0.0.0/0, or /1 + /1, ...)."""
    nets = [ipaddress.ip_network(n, strict=False) for n in networks]
    nets = [n for n in nets if n.version == version]
    whole = ipaddress.ip_network("0.0.0.0/0" if version == 4 else "::/0")
    return list(ipaddress.collapse_addresses(nets)) == [whole] if nets else False


# --- WireGuard -------------------------------------------------------------------------------------------------

def format_endpoint(address, port):
    ip = ipaddress.ip_address(address)
    return f"[{ip}]:{int(port)}" if ip.version == 6 else f"{ip}:{int(port)}"


def wg_setconf(wireguard, private_key, preshared, endpoints, mark=MARK):
    """The `wg setconf` text: keys, the mark and every peer, with each endpoint as the address resolved once at
    the start (a later lookup could point the tunnel somewhere the kill switch does not allow)."""
    lines = ["[Interface]", f"PrivateKey = {private_key}", f"FwMark = {mark:#x}"]
    if wireguard.get("listen_port"):
        lines.append(f"ListenPort = {int(wireguard['listen_port'])}")
    for index, peer in enumerate(wireguard["peers"]):
        lines += ["", "[Peer]", f"PublicKey = {peer['public_key']}"]
        if preshared.get(str(index)):
            lines.append(f"PresharedKey = {preshared[str(index)]}")
        lines.append("AllowedIPs = " + ", ".join(peer["allowed_ips"]))
        if str(index) in endpoints:
            address, port = endpoints[str(index)]
            lines.append(f"Endpoint = {format_endpoint(address, port)}")
            lines.append(f"PersistentKeepalive = {int(peer.get('keepalive') or DEFAULT_KEEPALIVE)}")
        elif peer.get("keepalive"):
            lines.append(f"PersistentKeepalive = {int(peer['keepalive'])}")
    return "\n".join(lines) + "\n"


def parse_default_routes(text4, text6):
    """{4: (gateway or None, device), 6: ...} from `ip -4/-6 route show default`."""
    routes = {}
    for version, text in ((4, text4), (6, text6)):
        for line in text.splitlines():
            match = re.match(r"default(?: via (\S+))?(?: .*?)? dev (\S+)", line.strip())
            if match:
                routes[version] = (match[1], match[2])
                break
    return routes


def route_commands(interface, addresses, allowed, endpoints, defaults, mtu=DEFAULT_MTU):
    """ip(8) argument lists that put the tunnel's networks on INTERFACE. The endpoints keep their way out over the
    uplink (DEFAULTS {4: (gateway, device), 6: ...}); a /0 replaces the default route; a family the tunnel has no
    address of gets no route at all (the kill switch drops it). Nothing else changes: split tunnels route only
    their networks, and the kill switch refuses the rest."""
    commands = []
    for address in dict.fromkeys(addr for addr, _, _ in endpoints):
        ip = ipaddress.ip_address(address)
        if ip.version not in defaults:
            raise ValueError(f"the endpoint {ip} needs an IPv{ip.version} uplink, which this network has not")
        gateway, device = defaults[ip.version]
        commands.append(["ip", f"-{ip.version}", "route", "replace", f"{ip}/{ip.max_prefixlen}",
                         *(["via", gateway] if gateway else []), "dev", device])
    for address in addresses:
        version = ipaddress.ip_interface(address).version
        commands.append(["ip", f"-{version}", "address", "add", address, "dev", interface])
    commands.append(["ip", "link", "set", "dev", interface, "mtu", str(int(mtu)), "up"])
    families = {ipaddress.ip_interface(address).version for address in addresses}
    seen = set()
    for network in allowed:
        net = ipaddress.ip_network(network, strict=False)
        if net.version not in families or net in seen:
            continue
        seen.add(net)
        commands.append(["ip", f"-{net.version}", "route", "replace", "default" if net.prefixlen == 0 else str(net),
                         "dev", interface])
    return commands


def resolve_endpoint(host, port, resolve=system_resolver):
    """(address, port) of a peer's endpoint: an address as it is, a name resolved once (IPv4 preferred)."""
    for family in (4, 6):
        addresses = resolve(host, family)
        if addresses:
            return addresses[0], int(port)
    raise ValueError(f"the endpoint {host} has no address")


def wireguard_tunnel(wireguard, endpoints):
    """(tunnel facts) of a WireGuard profile once its endpoints are known."""
    allowed = [n for peer in wireguard["peers"] for n in peer["allowed_ips"]]
    families = {ipaddress.ip_interface(a).version for a in wireguard["addresses"]}
    return {"interface": INTERFACES["wireguard"], "addresses": list(wireguard["addresses"]),
            "ipv4": 4 in families, "ipv6": 6 in families,
            "full4": 4 in families and covers_all(allowed, 4), "full6": 6 in families and covers_all(allowed, 6),
            "endpoints": [format_endpoint(a, p) for a, p in endpoints.values()]}


# --- Tor --------------------------------------------------------------------------------------------------------

def parse_bridges(text):
    """[{"transport", "address", "port", "fingerprint", "args"}] of bridge lines: `[Bridge] [obfs4] IPV4:PORT
    [FINGERPRINT] [KEY=VALUE ...]`; empty lines and # comments are skipped. An error names the line's number, never
    its contents: a bridge's address is its secret."""
    bridges = []
    for number, raw in enumerate(text.splitlines(), 1):
        words = raw.split()
        if not words or words[0].startswith("#"):
            continue
        if words[0].lower() == "bridge":
            words = words[1:]
        where = f"bridge line {number}"
        transport = None
        if words and not re.match(r"[0-9\[]", words[0]):
            transport = words.pop(0).lower()
            if transport == "snowflake":
                raise ValueError(f"{where}: snowflake needs UDP (WebRTC), which the kill switch drops; use obfs4 "
                                 "bridges")
            if transport not in BRIDGE_TRANSPORTS:
                raise ValueError(f"{where}: the transport {transport[:24]!r} is not supported (obfs4 or plain "
                                 "bridges)")
        if not words:
            raise ValueError(f"{where}: no address")
        address = words.pop(0)
        if address.startswith("["):
            raise ValueError(f"{where}: IPv6 bridges are not supported (tor runs with ClientUseIPv6 0 here)")
        match = re.fullmatch(r"([0-9.]{7,15}):([0-9]{1,5})", address)
        if not match:
            raise ValueError(f"{where}: expected IPV4:PORT after the transport")
        try:
            ip = ipaddress.IPv4Address(match[1])
        except ValueError:
            raise ValueError(f"{where}: invalid address") from None
        if ip.is_loopback or ip.is_unspecified or ip.is_multicast or ip.is_link_local:
            raise ValueError(f"{where}: not a bridge's address")
        port = int(match[2])
        if not 1 <= port <= 65535:
            raise ValueError(f"{where}: the port must be 1-65535")
        fingerprint = None
        if words and re.fullmatch(r"[0-9A-Fa-f]{40}", words[0]):
            fingerprint = words.pop(0).upper()
        args = []
        for word in words:
            if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}=[A-Za-z0-9+/=._,:-]{1,512}", word):
                raise ValueError(f"{where}: expected KEY=VALUE options after the fingerprint")
            args.append(word)
        if transport == "obfs4":
            keys = {arg.split("=", 1)[0] for arg in args}
            if not {"cert", "iat-mode"} <= keys:
                raise ValueError(f"{where}: an obfs4 bridge needs cert= and iat-mode=")
        elif args:
            raise ValueError(f"{where}: options belong to a transport (obfs4 ...)")
        bridges.append({"transport": transport, "address": str(ip), "port": port, "fingerprint": fingerprint,
                        "args": args})
    if len(bridges) > 32:
        raise ValueError("more than 32 bridges")
    return bridges


def bridge_line(bridge):
    return " ".join(["Bridge", *([bridge["transport"]] if bridge["transport"] else []),
                     f"{bridge['address']}:{int(bridge['port'])}",
                     *([bridge["fingerprint"]] if bridge["fingerprint"] else []), *bridge["args"]])


def exit_countries(values):
    codes = [str(value).lower() for value in values or []]
    if len(codes) > 16 or not all(re.fullmatch(r"[a-z]{2}", code) for code in codes):
        raise ValueError("exit countries are two-letter country codes (de, or de,nl,ch)")
    return codes


def tor_config(tor, bridges=(), browser=False):
    """The torrc: a client only, TransPort and DNSPort (behind TorDnsFront) for the whole namespace, .onion names
    mapped into TOR_VIRTUAL_NET, a SocksPort only when the profile asks for one, Tor Browser's own (BROWSER: a start
    with --browser torbrowser) only for it, IPv4 only, the exit countries, the bridges."""
    lines = ["# sandbox-ai: written for this start from the profile; nothing else is read",
             f"User {TOR_USER}", "DataDirectory /var/lib/tor", "RunAsDaemon 0", "Log notice stdout", "SafeLogging 1",
             "AvoidDiskWrites 1", "ClientOnly 1", "ControlPort 0", "ClientUseIPv4 1", "ClientUseIPv6 0",
             "ClientPreferIPv6ORPort 0",
             # No ControlPort (a TCP port would be the agent's too: the pod shares loopback). A Unix socket in this
             # container's own folder: what `sandbox-ai tor status` reads (see "what tor itself says").
             f"ControlSocket {TOR_CONTROL_SOCKET}", "ControlSocketsGroupWritable 0",
             # (NoPreferIPv6Automap: a SOCKS RESOLVE of an .onion name is mapped into TOR_VIRTUAL_NET, not IPv6.)
             *([f"SocksPort 127.0.0.1:{TOR_SOCKS_PORT} IsolateDestAddr NoPreferIPv6Automap"] if tor.get("socks")
               # (never "SocksPort 0" beside Tor Browser's: tor refuses a nonzero SocksPort along with "SocksPort 0"
               # in one configuration - and opens no SocksPort but the lines given, so 9050 stays closed)
               else [] if browser else ["SocksPort 0"]),
             # Tor Browser's: the flags of its own torrc-defaults (it sends per-site SOCKS credentials: isolated by
             # them, IsolateSOCKSAuth being tor's default, kept alive with them).
             *([f"SocksPort 127.0.0.1:{TOR_BROWSER_SOCKS_PORT} IPv6Traffic PreferIPv6 KeepAliveIsolateSOCKSAuth"]
               if browser else []),
             # Only TorDnsFront asks it (on TOR_DNS:53, where every lookup of the namespace goes).
             f"TransPort 127.0.0.1:{TOR_TRANS_PORT} IsolateDestAddr", f"DNSPort {TOR_DNS}:{TOR_DNS_PORT}",
             "AutomapHostsOnResolve 1", "AutomapHostsSuffixes .onion", f"VirtualAddrNetworkIPv4 {TOR_VIRTUAL_NET}"]
    countries = exit_countries(tor.get("exit_country"))
    if countries:
        lines += ["ExitNodes " + ",".join("{" + code + "}" for code in countries), "StrictNodes 1"]
    if bridges:
        lines.append("UseBridges 1")
        for transport in sorted({b["transport"] for b in bridges if b["transport"]}):
            lines.append(f"ClientTransportPlugin {transport} exec {BRIDGE_TRANSPORTS[transport]}")
        lines += [bridge_line(bridge) for bridge in bridges]
    return "\n".join(lines) + "\n"


# The networks a Tor start may reach past Tor (--vpn-bypass-tcp): the local network's, never one on the internet,
# which would see your own address. Carrier-grade NAT (100.64.0.0/10) lies outside your network.
BYPASS_NETWORKS = tuple(ipaddress.IPv4Network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
                                                           "169.254.0.0/16"))


METADATA_ADDRESSES = (ipaddress.IPv4Address("169.254.169.254"), ipaddress.IPv4Address("169.254.170.2"))


def bypass_target(value):
    """(address, port) of one --vpn-bypass-tcp value, an IPv4 ADDRESS:PORT in the local network."""
    if isinstance(value, dict):
        address, port = value.get("address"), value.get("port")
    else:
        address, sep, port = str(value).rpartition(":")
        if not sep:
            raise ValueError(f"--vpn-bypass-tcp {value}: give ADDRESS:PORT, e.g. 192.168.1.20:1234")
    try:
        ip = ipaddress.IPv4Address(str(address))
        port = int(port)
    except ValueError:
        raise ValueError(f"--vpn-bypass-tcp {value}: give an IPv4 address and a port, e.g. 192.168.1.20:1234") from None
    if not 0 < port < 65536:
        raise ValueError(f"--vpn-bypass-tcp {value}: the port must lie between 1 and 65535")
    if ip in METADATA_ADDRESSES:
        raise ValueError(f"--vpn-bypass-tcp {value}: {ip} is a cloud's metadata service (instance credentials), "
                         "never reached past Tor")
    if not any(ip in network for network in BYPASS_NETWORKS):
        raise ValueError(f"--vpn-bypass-tcp {value}: only an address of your local network (10.0.0.0/8, "
                         "172.16.0.0/12, 192.168.0.0/16, 169.254.0.0/16) may be reached past Tor; one on the internet "
                         "would see your own address")
    return str(ip), port


def tor_rules(uid=TOR_UID, bridges=(), bypass=()):
    """The kill switch for tor: only tor's own TCP over IPv4 leaves (to its bridges alone when it has some); every
    other TCP connection is redirected to its TransPort and every lookup on port 53 to TOR_DNS:53 (TorDnsFront, in
    front of its DNSPort), before the filter sees them; other UDP (QUIC included) and all IPv6 are dropped. The
    redirect runs after the agent's own to its connection proxy (priority -100): what that one redirects reaches tor
    through the proxy. BYPASS (--vpn-bypass-tcp): TCP to exactly these addresses and ports of the local network
    leaves directly, neither redirected nor dropped; the agent reaches them through its connection proxy only, as
    everything else."""
    uid = int(uid)
    targets = [bypass_target(value) for value in bypass]
    lines = [f"table inet {TABLE} {{",
             " chain output { type filter hook output priority -5; policy drop;",
             '  oifname "lo" accept',
             "  ct status dnat ip daddr 127.0.0.0/8 accept", "  ct status dnat ip6 daddr ::1 accept",
             "  meta nfproto ipv6 reject with icmpx type admin-prohibited"]
    for bridge in bridges:
        lines.append(f"  meta skuid {uid} ip daddr {ipaddress.IPv4Address(bridge['address'])} tcp dport "
                     f"{int(bridge['port'])} accept")
    if not bridges:
        lines.append(f"  meta skuid {uid} meta nfproto ipv4 meta l4proto tcp accept")
    lines += [f"  ip daddr {address} tcp dport {port} accept" for address, port in targets]
    lines += ["  reject with icmpx type admin-prohibited", " }",
              " chain input { type filter hook input priority -5; policy drop;",
              '  iifname "lo" accept', "  ct state established,related accept", " }",
              " chain forward { type filter hook forward priority -5; policy drop; }",
              " chain divert { type nat hook output priority -90; policy accept;",
              f"  meta skuid {uid} return", "  ip daddr 127.0.0.0/8 return", "  meta nfproto ipv6 return",
              *[f"  ip daddr {address} tcp dport {port} return" for address, port in targets],
              f"  udp dport 53 dnat ip to {TOR_DNS}:53", f"  meta l4proto tcp redirect to :{TOR_TRANS_PORT}", " }",
              "}", ""]
    return "\n".join(lines)


TOR_DNS_FRONT_LIMIT = 256  # questions TorDnsFront hands tor at once (beyond: dropped, the asker asks again)
TOR_FRONT = None  # the Tor container's TorDnsFront once up_tor started it: each check says its load (dns.front)
TOR_DNS_FRONT_WAIT = 30.0  # seconds it waits for tor's answer to one question (no answer: none for the asker either)
DNS_AAAA, DNS_A, DNS_IN = 28, 1, 1


def tor_own_lookup(name, server, qtype, timeout=4.0, port=53):
    """A lookup of the Tor container itself (its checks, the launcher's requests, `resolve`: TorDns asks so). One
    for tor's resolver address and port 53 goes straight to tor's DNSPort (TOR_DNS_PORT), as TorDnsFront hands a
    question on - an AAAA question asked as A, answered with no address - not through the front, whose
    TOR_DNS_FRONT_LIMIT places the sandbox's own lookups (--dns) may fill: an agent that floods DNS cannot starve
    the checks during the run. A lookup sent anywhere else (the outside resolver: its redirect to the front is what
    that probe checks) is sent as it is."""
    if server != TOR_DNS or int(port) != 53:
        return dns_lookup(name, server, qtype, timeout=timeout, port=port)
    found = dns_lookup(name, server, DNS_A if qtype == DNS_AAAA else qtype, timeout=timeout, port=TOR_DNS_PORT)
    return [] if qtype == DNS_AAAA else found


def dns_question_end(query):
    """The offset after the class of the DNS QUERY's only question (a query: QR 0, opcode 0, one question, an
    uncompressed name), else None."""
    if len(query) < 12:
        return None
    flags, qdcount = struct.unpack("!HH", query[2:6])
    if flags & 0xF800 or qdcount != 1:
        return None
    offset = 12
    while offset < len(query):
        length = query[offset]
        if length == 0:
            return offset + 5 if offset + 5 <= len(query) else None
        if length & 0xC0:
            return None
        offset += 1 + length
    return None


def dns_query_fault(query):
    """Why QUERY is not one plain DNS query the blocklists can judge, or None: runtime.dns_query_fault's test - a
    standard query (QR 0, opcode 0) with one question of plain labels (no compression pointer, none over 63 bytes),
    no answer or authority records, an EDNS OPT record at most beside it, the packet ending there. Review
    2026-12-02 r4-2: TorDnsFront handed every other shape to tor unchecked - a second question, a pointer to a name
    further on or an opcode other than 0 carried a listed name past the lists."""
    if len(query) < 12:
        return "shorter than its header"
    flags, qdcount, ancount, nscount, arcount = struct.unpack("!HHHHH", query[2:12])
    if flags & 0x8000 or (flags >> 11) & 0xF:
        return "not a standard query"
    if qdcount != 1 or ancount or nscount or arcount > 1:
        return "not one question alone"
    end, size = 12, 0
    while True:
        if end >= len(query):
            return "its name does not end"
        length = query[end]
        if not length:
            break
        if length > 63:
            return "a compressed name or a label over 63 bytes"
        end, size = end + 1 + length, size + 1 + length
        if size > 254:
            return "a name over 255 bytes"
    end += 5  # the final zero, type and class
    if end > len(query):
        return "its question is cut off"
    if arcount:
        if query[end:end + 3] != b"\0\0\x29" or end + 11 > len(query):
            return "an additional record other than EDNS"
        end += 11 + struct.unpack("!H", query[end + 9:end + 11])[0]
    return None if end == len(query) else "bytes past its records"


DNS_LISTS_DIR = "/vpn/dns-lists"  # the host's DNS blocklists the start ticked (read-only; the launcher mounts them)
DNS_LIST_FILE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\.list")


class DnsBlock:
    """The DNS blocklists of a Tor start, for the resolver in front of tor (payload "dns_lists": {"lists": [{"id",
    "name", "category", "file"}], "allow": [names], "asker"}), the same search as runtime.DnsBlocklists makes in
    the agent's container (a test keeps them alike): the sorted files mapped and searched in place - a name on one
    or below one gets no answer, whatever tor would say. A hit is told to the launcher at its 1st, 10th, 100th ...
    time (the event "dns-list"), which records it with the run's other refusals."""

    def __init__(self, config, directory=DNS_LISTS_DIR, tell=None):
        import mmap
        directory = Path(directory)
        self.lists, self.counts, self.lock = [], {}, threading.Lock()
        self.tell = tell or (lambda **fields: emit("dns-list", **fields))
        for entry in (config.get("lists") if isinstance(config.get("lists"), list) else [])[:64]:
            if not isinstance(entry, dict) or entry.get("kind") == "ip" or \
                    not DNS_LIST_FILE.fullmatch(str(entry.get("file", ""))):
                continue
            try:
                with open(directory / entry["file"], "rb") as stream:
                    data = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
            except (OSError, ValueError):
                continue
            self.lists.append(({"list": str(entry.get("id", ""))[:64], "list_name": str(entry.get("name", ""))[:80],
                                "category": str(entry.get("category", ""))[:40]}, data))
        self.allowed = {str(name).lower().rstrip(".") for name in config.get("allow") or [] if isinstance(name, str)}
        # a start's --allow-host names: that very name only, not what is below it (review 2026-12-02 r4-4)
        self.exact = {str(name).lower().rstrip(".") for name in config.get("allow_exact") or [] if isinstance(name, str)}
        self.asker = str(config.get("asker") or "agent")[:80]

    @staticmethod
    def has(data, key):
        low, high = 0, len(data)
        while low < high:
            middle = (low + high) // 2
            start = data.rfind(b"\n", 0, middle) + 1
            end = data.find(b"\n", start)
            end = len(data) if end < 0 else end
            if data[start:end] < key:
                low = end + 1
            else:
                high = start
        end = data.find(b"\n", low)
        return data[low:len(data) if end < 0 else end] == key

    def find(self, name):
        """{"list", "list_name", "category", "matched"} of the first list that holds NAME or a name above it."""
        name = name.lower().rstrip(".")
        parts = name.split(".")[-24:]
        parents = [".".join(parts[index:]) for index in range(max(1, len(parts) - 1))]
        if not self.lists or not name or "\n" in name or any(parent in self.allowed for parent in parents) \
                or name in self.allowed or name in self.exact:
            return None
        # Each parent on its own (as runtime.DnsList.matches does): a non-ASCII label low in the name must not end the
        # search of the ASCII names above it (review 2026-12-02 r4-2).
        for meta, data in self.lists:
            for parent in parents:
                if parent.isascii() and self.has(data, parent.encode("ascii")):
                    return {**meta, "matched": parent}
        return None

    def refuse(self, name, found):
        """Count the refusal of NAME by FOUND; tell the launcher at the 1st, 10th, 100th ... time."""
        with self.lock:
            key = (name, found["list"])
            if key not in self.counts and len(self.counts) >= 4096:
                key = ("(other names)", found["list"])
            count = self.counts[key] = self.counts.get(key, 0) + 1
        if count == 10 ** (len(str(count)) - 1):
            self.tell(host=name[:253], hits=count, asker=self.asker, via="dns", **found)


def dns_question_name(query):
    """The name of the DNS QUERY's only question, lower case, or None."""
    end = dns_question_end(query)
    if end is None:
        return None
    labels, offset = [], 12
    while offset < end - 4 and query[offset]:
        labels.append(query[offset + 1:offset + 1 + query[offset]].decode("ascii", "replace"))
        offset += 1 + query[offset]
    return ".".join(labels).lower() if labels else None


class TorDnsFront:
    """The resolver behind Tor (TOR_DNS:53, where the kill switch hands every lookup of the namespace, and the
    agent's resolver): every question goes to tor's DNSPort (TOR_DNS:TOR_DNS_PORT), an AAAA question asked as A and
    answered with tor's answer code (NXDOMAIN, SERVFAIL while tor has no circuit) and no address - nothing here
    reaches IPv6. tor itself cannot be told so: its DNSPort takes an AAAA question for "IPv6 only, IPv6 preferred"
    whatever the port's flags (NoIPv6Traffic, NoPreferIPv6Automap; dnsserv.c sets them per question), maps an .onion
    name to an address of its link-local VirtualAddrNetworkIPv6 (which cannot be switched off), and hands on the exits'
    IPv6 addresses of other names - a fetcher refused the .onion name (outside the announced network) or tried IPv6
    first. Every other question goes to tor as it is, and tor's answer back as it is; no answer from tor is no answer
    here either (the asker - TorDns too - asks again). UDP only, as tor's DNSPort. Its sockets carry CHECK_MARK
    (check_socket): the agent's firewall in this namespace (and a `sandbox-ai net cut`) judged the asker's question
    already, at TOR_DNS - what follows of it (the question to tor, the answer) passes it, as tor's own packets (its
    uid) did when tor answered there itself: the container's own checks, which pass a cut, get their answers."""

    def __init__(self, address=TOR_DNS, port=53, tor=(TOR_DNS, TOR_DNS_PORT), wait=TOR_DNS_FRONT_WAIT,
                 limit=TOR_DNS_FRONT_LIMIT, ask=None, blocked=None):
        self.address, self.port, self.tor, self.wait = str(address), int(port), tuple(tor), float(wait)
        self.blocked = blocked  # DnsBlock: a name on a DNS blocklist of the human's gets NXDOMAIN, tor is not asked
        self.ask = ask or self.ask_tor
        self.sockets = []
        self.limit = int(limit)
        self.slots = threading.BoundedSemaphore(limit)
        self.dropped, self.counting = 0, threading.Lock()

    def load(self):
        """{"limit", "dropped"}: the questions dropped for want of a place since the last call (the checks')."""
        with self.counting:
            dropped, self.dropped = self.dropped, 0
        return {"limit": self.limit, "dropped": dropped}

    def ask_tor(self, query):
        """tor's answer to QUERY (bytes), None when it gives none within WAIT seconds."""
        deadline = time.monotonic() + self.wait
        with check_socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(self.tor)
            sock.send(query)
            while True:
                left = deadline - time.monotonic()
                if left <= 0 or not select.select([sock], [], [], left)[0]:
                    return None
                try:
                    answer = sock.recv(65535)
                except ConnectionRefusedError:  # (tor not listening yet, or restarting: no answer)
                    return None
                if len(answer) >= 12 and answer[:2] == query[:2]:
                    return answer

    def answer(self, query):
        """The answer to the DNS QUERY (bytes), None for none."""
        if len(query) < 12:
            return None
        end = dns_question_end(query)
        if self.blocked is not None and self.blocked.lists and dns_query_fault(query):
            # A question the lists cannot judge (two questions, a pointer, another opcode ...) is not handed to tor
            # unchecked, as the agent's container's stub does not forward it (review 2026-12-02 r4-2): FORMERR, id and
            # RD kept; a response is no question and gets no answer.
            if struct.unpack("!H", query[2:4])[0] & 0x8000:
                return None
            flags = 0x8001 | (struct.unpack("!H", query[2:4])[0] & 0x0100)
            return query[:2] + struct.pack("!HHHHH", flags, 0, 0, 0, 0)
        if self.blocked is not None and end is not None:
            name = dns_question_name(query)
            found = self.blocked.find(name) if name else None
            if found:
                self.blocked.refuse(name, found)
                flags = 0x8183 | (struct.unpack("!H", query[2:4])[0] & 0x0100)  # NXDOMAIN, recursion as asked
                return query[:2] + struct.pack("!HHHHH", flags, 1, 0, 0, 0) + query[12:end]
        if end is None or struct.unpack("!HH", query[end - 4:end]) != (DNS_AAAA, DNS_IN):
            return self.ask(query)
        answer = self.ask(query[:end - 4] + struct.pack("!H", DNS_A) + query[end - 2:])
        if not answer or len(answer) < 12 or not answer[2] & 0x80:
            return None
        flags = struct.unpack("!H", answer[2:4])[0] & ~0x0200  # (no TC: there is nothing more to ask for)
        return query[:2] + struct.pack("!HHHHH", flags, 1, 0, 0, 0) + query[12:end]

    def start(self):
        sock = check_socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sockets = [sock]
        try:
            sock.bind((self.address, self.port))
        except BaseException:
            self.close()
            raise
        threading.Thread(target=self.serve, args=(sock,), daemon=True).start()
        return self

    def close(self):
        for sock in self.sockets:
            with contextlib.suppress(OSError):
                sock.close()

    def serve(self, sock):
        """Each question in a thread of its own while a slot is left (beyond: dropped, as a resolver under load
        drops). Ends with the socket (close), never on an error that passes."""
        while True:
            try:
                query, peer = sock.recvfrom(4096)
            except OSError:
                if accepting_ended(sock):
                    return
                time.sleep(ACCEPT_PAUSE)
                continue
            if not self.slots.acquire(blocking=False):
                with self.counting:
                    self.dropped += 1
                continue

            def reply(query=query, peer=peer):
                try:
                    with contextlib.suppress(OSError, ValueError, struct.error):
                        answer = self.answer(query)
                        if answer:
                            sock.sendto(answer, peer)
                finally:
                    self.slots.release()
            try:
                threading.Thread(target=reply, daemon=True).start()
            except RuntimeError:  # (no thread to be had now)
                self.slots.release()


BOOTSTRAPPED = re.compile(r"Bootstrapped (\d{1,3})%(?: \(([a-z0-9_]+)\))?:? ?(.*)")


def bootstrap_progress(text):
    """(percent, summary) of tor's last bootstrap line in TEXT; (0, None) before the first."""
    found = (0, None)
    for line in text.splitlines():
        match = BOOTSTRAPPED.search(line)
        if match:
            found = (min(int(match[1]), 100), (match[3] or match[2] or "").strip()[:120] or None)
    return found


def bootstrap_settings(tor):
    """{"timeout", "attempts", "stall"} of Tor's bootstrap from a profile's "tor" (TOR: its bootstrap_timeout,
    bootstrap_attempts, bootstrap_stall; the defaults where it has none); ValueError for one out of its limits."""
    tor = tor if isinstance(tor, dict) else {}
    found = {}
    for key, default in (("timeout", BOOTSTRAP_TIMEOUT), ("attempts", BOOTSTRAP_ATTEMPTS), ("stall", BOOTSTRAP_STALL)):
        value = tor.get(f"bootstrap_{key}")
        value = default if value is None else value
        low, high = BOOTSTRAP_LIMITS[key]
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError(f"Tor's bootstrap_{key} is {low}-{high}" + (" seconds" if key != "attempts" else "")
                             + f", not {value!r}")
        found[key] = value
    return found


def attempt_seconds(settings):
    """How long one attempt at the bootstrap may take at most (its timeout, twice that while it still rises)."""
    return 2 * settings["timeout"] + BOOTSTRAP_RESTART


def bootstrap_seconds(settings):
    """How long the bootstrap may take at most, every attempt included (vpn.ready_timeout waits that long)."""
    return settings["attempts"] * attempt_seconds(settings)


class BootstrapStalled(RuntimeError):
    """An attempt at the bootstrap that ended without 100% while tor still ran: tor is started again."""

    def __init__(self, message, percent, summary):
        super().__init__(message)
        self.percent, self.summary = percent, summary


def read_from(path, offset):
    try:
        with open(path, "rb") as stream:
            stream.seek(offset)
            return stream.read().decode(errors="replace")
    except OSError:
        return ""


def wait_bootstrap(log_path, process, timeout=BOOTSTRAP_TIMEOUT, out=None, secrets=(), clock=time.monotonic,
                   sleep=time.sleep, stall=None, attempt=(1, 1), offset=0):
    """One attempt (ATTEMPT: its number and how many there are) at tor's bootstrap: until tor's log (LOG_PATH, from
    OFFSET on: this attempt's tor) says "Bootstrapped 100%", reporting each new percentage, and every
    BOOTSTRAP_STILL seconds one that stays. tor that exits: RuntimeError. BootstrapStalled: no new percentage for
    STALL seconds (default: TIMEOUT); past TIMEOUT an attempt that still rises (never STALL seconds without a new
    percentage) goes on, up to twice TIMEOUT. Messages carry how far it got and the log's last lines, the bridges (SECRETS) hidden."""
    stall = timeout if stall is None else stall
    begun = clock()
    shown, rose, said = None, begun, begun
    number, attempts = attempt
    of = f", attempt {number} of {attempts}" if attempts > 1 else ""

    def tail(text):
        return "\n".join(redact(line, secrets) for line in text.splitlines()[-15:])

    def got(percent, summary):
        return f"{percent}%" + (f" ({redact(summary, secrets)})" if summary else "")
    while True:
        text = read_from(log_path, offset)
        percent, summary = bootstrap_progress(text)
        now_ = clock()
        if percent != shown:
            emit("progress", out=out, message=f"tor: bootstrapped {got(percent, summary)}{of}")
            if shown is not None:
                rose = now_
            shown, said = percent, now_
        if percent >= 100:
            return percent
        if process.poll() is not None:
            raise RuntimeError(f"tor exited ({process.returncode}) at {percent}% of its bootstrap:\n{tail(text)}")
        still, took = now_ - rose, now_ - begun
        if still >= stall:
            raise BootstrapStalled(f"stalled at {got(percent, summary)} for {int(still)} s", percent, summary)
        if took >= 2 * timeout:
            raise BootstrapStalled(f"was not done within {int(took)} s, twice its {timeout} s although it still rose "
                                   f"(at {got(percent, summary)})", percent, summary)
        if now_ - said >= BOOTSTRAP_STILL:
            emit("progress", out=out, message=f"tor: still at {got(percent, summary)} for {int(still)} s{of}")
            said = now_
        sleep(0.5)


def signal_tor(process, kill=False, uid=TOR_UID, run=subprocess.run):
    """SIGTERM (KILL: SIGKILL) to tor's PROCESS. tor has become debian-tor (UID) by then, and root in the Tor container
    has no CAP_KILL (--cap-drop=ALL): root's own signal is refused (EPERM), so it is sent by a process of tor's own
    user, started with CAP_SETUID (which the container has for tor). No capability is added for it."""
    try:
        (process.kill if kill else process.terminate)()
        return
    except ProcessLookupError:
        return
    except PermissionError:
        pass
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        run([sys.executable, "-I", "-S", "-c", "import os, sys; os.kill(int(sys.argv[1]), int(sys.argv[2]))",
             str(process.pid), str(int(signal.SIGKILL if kill else signal.SIGTERM))], user=uid,
            stdin=subprocess.DEVNULL, capture_output=True, timeout=10, check=False)


def stop_tor(process, runner, uid=TOR_UID, run=subprocess.run, wait=10):
    """End the tor of an attempt that stalled (TERM, KILL after WAIT seconds; signal_tor: as tor's own user); the
    runner no longer reports it as down. RuntimeError when it still runs after that: the next attempt's tor could not
    bind its ports (it said "Address already in use", and why was lost)."""
    signal_tor(process, False, uid, run)
    try:
        process.wait(timeout=wait)
    except subprocess.TimeoutExpired:
        signal_tor(process, True, uid, run)
        try:
            process.wait(timeout=wait)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"the tor of the stalled attempt (PID {process.pid}) did not end: tor is not started "
                               "again") from None
    with contextlib.suppress(ValueError):
        runner.children.remove(process)


def fresh_guard(uid, path=None):
    """Tor's state file (its guards) gone before tor starts again: the next attempt picks a new guard; the cached
    directory documents stay. The data directory is debian-tor's (0700) and root here has no CAP_DAC_OVERRIDE: it
    becomes root's for the moment (CHOWN), then debian-tor's again. A failure leaves the guard as it was."""
    path = Path(path or TOR_DATA)
    try:
        os.chown(path, 0, 0, follow_symlinks=False)
        with contextlib.suppress(FileNotFoundError):
            (path / "state").unlink()
    except OSError:
        pass
    finally:
        with contextlib.suppress(OSError):
            own_data_directory(uid, path)


def bootstrap_hints(bridges):
    return ("What helps: " + ("other bridges" if bridges else "bridges, if this network blocks Tor")
            + " (sandbox-ai vpn add NAME --tor --bridges FILE --force); another network; this host's clock (tor "
            "refuses the directory when the clock is hours off: timedatectl); more time or attempts (sandbox-ai vpn "
            "set NAME --bootstrap-timeout SECONDS --bootstrap-attempts N)")


def bootstrap(start, log_path, runner, settings, out=None, secrets=(), bridges=(), uid=TOR_UID, clock=time.monotonic,
              sleep=time.sleep):
    """Tor's bootstrap with its retries (SETTINGS, bootstrap_settings): START() starts tor (its process); an attempt
    that stalls ends that tor and starts it again with a fresh guard - said, with the attempt's number - up to
    SETTINGS["attempts"] attempts. Between two attempts the kill switch (loaded before the first, never touched
    here) is looked at: gone, nothing starts again. Returns tor's process at 100%; RuntimeError with what was
    tried, the last bootstrap line and what helps."""
    attempts, tried, last, tail = settings["attempts"], [], None, ""
    for number in range(1, attempts + 1):
        try:
            offset = Path(log_path).stat().st_size
        except OSError:
            offset = 0
        process = start()
        try:
            wait_bootstrap(log_path, process, settings["timeout"], out, secrets, clock=clock, sleep=sleep,
                           stall=settings["stall"], attempt=(number, attempts), offset=offset)
            return process
        except BootstrapStalled as exc:
            tried.append(f"attempt {number} {exc}")
            lines = read_from(log_path, offset).splitlines()
            last = next((redact(line, secrets).strip() for line in reversed(lines) if BOOTSTRAPPED.search(line)), last)
            tail = "\n".join(redact(line, secrets) for line in lines[-10:])
            stop_tor(process, runner, uid)
            if number == attempts:
                break
            listing = runner.run(["nft", "list", "table", "inet", TABLE], check=False)
            problem = killswitch_problem(listing.stdout if listing.returncode == 0 else "")
            if problem:
                raise RuntimeError(f"Tor's bootstrap {exc}, and {problem}: tor is not started again") from None
            fresh_guard(uid)
            emit("progress", out=out, message=f"Tor bootstrap {exc}; trying again ({number + 1} of {attempts})")
    each = f"each {settings['timeout']} s, up to {2 * settings['timeout']} s while it still rose; stalled: no new " \
           f"percentage for {settings['stall']} s"
    raise RuntimeError(f"Tor did not finish its bootstrap in {attempts} attempt{'s' if attempts != 1 else ''} "
                       f"({each}): " + "; ".join(tried) + f". Its last bootstrap line: {last or 'none'}. "
                       + bootstrap_hints(bridges) + (f"\ntor's last lines:\n{tail}" if tail else ""))


def tor_uid(name=TOR_USER):
    try:
        return pwd.getpwnam(name).pw_uid
    except KeyError:
        raise RuntimeError(f"the Tor image has no user {name}: rebuild it with sandbox-ai build tor") from None


TOR_DATA = Path("/var/lib/tor")


def own_data_directory(uid, path=None):
    """Tor's data directory (the container's tmpfs, root's at first) becomes debian-tor's alone (0700), as tor wants
    it once it has become that user; a link or anything but a directory there is refused."""
    path = Path(path or TOR_DATA)
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode):
        raise RuntimeError(f"{path} is no directory in the Tor container")
    os.chmod(path, 0o700)  # first: once it is debian-tor's, root (no CAP_FOWNER here) may not change its mode
    os.chown(path, uid, uid, follow_symlinks=False)


def make_control_directory(uid, path=None):
    """The folder of tor's control socket: debian-tor's alone (0700) - tor makes the socket only in a folder of its
    User that nobody else may enter (checked against User even while it is root; a folder of root's, 1777, it
    refused: "not owned by this user (debian-tor, 950) but by root (0)"). The launcher's exec becomes that user to
    connect (drop_to_owner). Nothing of the agent's container reaches this tmpfs."""
    path = Path(path or TOR_CONTROL_DIR)
    # (not fatal: without the folder tor says so in its log and runs on; only the status of it is missing then)
    with contextlib.suppress(OSError):
        path.mkdir(mode=0o700, exist_ok=True)
        if stat.S_ISDIR(os.lstat(path).st_mode):  # (a link or anything else there: left alone)
            os.chmod(path, 0o700)  # first: once it is debian-tor's, root (no CAP_FOWNER here) may not change its mode
            os.chown(path, uid, uid, follow_symlinks=False)


def up_tor(payload, runner, out=None, uid_of=None, clock=time.monotonic, sleep=time.sleep, front=None):
    """tor behind its kill switch: the rules first, then the resolver in front of tor's DNSPort (FRONT: a
    TorDnsFront's, IPv4 only), the torrc (private, with the bridges), then tor, which binds its ports as root and
    becomes debian-tor; ready once it has bootstrapped (bootstrap: an attempt that stalls is tried again, with the
    kill switch in place all the while)."""
    tor = payload["profile"]["tor"]
    settings = bootstrap_settings(tor)
    bridges = parse_bridges((payload.get("secrets") or {}).get("tor_bridges") or "")
    if tor.get("bridges") and not bridges:
        raise ValueError("the profile has bridges, but none arrived")
    uid = (uid_of or tor_uid)()
    if uid != TOR_UID:
        raise RuntimeError(f"{TOR_USER} has the uid {uid} in the Tor image, not {TOR_UID}: rebuild it with "
                           "sandbox-ai build tor")
    load_killswitch(runner, tor_rules(uid, bridges, payload.get("bypass") or ()))
    global TOR_FRONT
    front = front or TorDnsFront(blocked=DnsBlock(payload["dns_lists"]) if isinstance(payload.get("dns_lists"), dict)
                                 else None)
    front.start()
    TOR_FRONT = front
    own_data_directory(uid)
    RUN.mkdir(mode=0o700, exist_ok=True)
    make_control_directory(uid)
    config, defaults = RUN / "torrc", RUN / "torrc-defaults"
    browser = payload.get("tor_browser") is True
    write_private(config, tor_config(tor, bridges, browser))
    write_private(defaults, "")
    log_path = RUN / "tor.log"

    def start():
        with open(log_path, "ab") as log:
            return runner.spawn(["tor", "-f", str(config), "--defaults-torrc", str(defaults)], log)
    bootstrap(start, log_path, runner, settings, out, secret_values(payload), bridges, uid, clock, sleep)
    count = len(bridges)
    return {"interface": f"TransPort 127.0.0.1:{TOR_TRANS_PORT}", "implementation": "tor", "addresses": [],
            "ipv4": True, "ipv6": False, "full4": True, "full6": False,
            "endpoints": [f"{count} bridge{'s' if count != 1 else ''}"] if count else ["the Tor network"],
            "dns": [TOR_DNS],
            "tor": {"uid": uid, "bridges": count, "exit_country": exit_countries(tor.get("exit_country")),
                    "socks": f"127.0.0.1:{TOR_SOCKS_PORT}" if tor.get("socks") else None,
                    "browser_socks": f"127.0.0.1:{TOR_BROWSER_SOCKS_PORT}" if browser else None,
                    "trans_port": f"127.0.0.1:{TOR_TRANS_PORT}"}}


# --- what tor itself says: its control socket (sandbox-ai tor status|newnym|log) ---------------------------------
#
# The state of a Tor start is read from the tor of its own container, never from a service on the internet: its
# bootstrap phase, its circuits (the relays of each), its streams, its version and its own warnings. A check that
# asked an outside service (check.torproject.org from the launcher or the app) would show that traffic to it as
# coming from this program; this asks nothing outside.
#
# tor's ControlPort stays 0 (a TCP port in the pod's namespace would be the agent's too: it shares loopback). Its
# ControlSocket is a Unix socket in a folder of this container's own tmpfs, which the agent's container does not see:
# only a process in this container reaches it - `podman exec ... vpn_runtime.py tor-status` of the launcher on this
# host, which takes tor's own user for it (CAP_SETUID and CAP_SETGID, which this container has for tor). Tor lets a
# connection to a ControlSocket in without a password while none is configured: the socket's file mode (0600, tor's
# user) is the lock.
TOR_CONTROL_DIR = Path("/run/tor-control")
TOR_CONTROL_SOCKET = TOR_CONTROL_DIR / "control.sock"
CONTROL_LINE = 1 << 16        # the longest line of tor's reply that is read
CONTROL_BLOCK = 4000          # the most lines of one data block (circuit-status of a busy client, a relay's entry)
LOG_LOOK = 64 << 10           # bytes of tor's log one look reads at most (the newest)
LOG_LINES = 200
WARNING_LINES = 8


class TorControlError(OSError):
    """tor's control socket is not there, does not answer or refuses: CODE says which (no-control: the socket does
    not exist - an older start; unreachable; auth; error)."""

    def __init__(self, message, code="error"):
        super().__init__(message)
        self.code = code


def tor_log_path():
    return RUN / "tor.log"


class TorControl:
    """A connection to tor's control socket (tor's control protocol: a command a line, a reply a line or more:
    "250-key=value" more follows, "250 OK" the last, "250+key=" a data block that ends with a line of one dot)."""

    def __init__(self, path=None, timeout=5.0, connect=None):
        path = str(path or TOR_CONTROL_SOCKET)
        if not os.path.exists(path):
            raise TorControlError("tor has no control socket here (this Tor start is from an older sandbox-ai)",
                                  "no-control")
        sock = (connect or socket.socket)(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        try:
            sock.connect(path)
        except OSError as exc:
            sock.close()
            raise TorControlError(f"tor's control socket is not reachable: {exc.strerror or exc}",
                                  "unreachable") from None
        self.sock, self.reader = sock, sock.makefile("rb")
        code, lines = self.command("AUTHENTICATE")
        if code != 250:
            self.close()
            raise TorControlError(f"tor did not accept the control connection ({code} {lines[0][0][:80]})", "auth")

    def close(self):
        for part in (self.reader, self.sock):
            with contextlib.suppress(OSError):
                part.close()

    def line(self):
        raw = self.reader.readline(CONTROL_LINE + 1)
        if not raw:
            raise TorControlError("tor closed the control connection", "unreachable")
        if len(raw) > CONTROL_LINE:
            raise TorControlError("a line of tor's reply is too long", "error")
        return raw.decode("utf-8", "replace").rstrip("\r\n")

    def command(self, text):
        """(code, [(line, data block or None)]) of tor's reply to one command. A command is one line: no newline."""
        if "\n" in text or "\r" in text:
            raise ValueError("one control command is one line")
        try:
            self.sock.sendall(text.encode() + b"\r\n")
            lines = []
            while True:
                reply = self.line()
                if len(reply) < 4 or not reply[:3].isdigit() or reply[3] not in " -+":
                    raise TorControlError("tor's reply is no control reply", "error")
                code, mark, body = int(reply[:3]), reply[3], reply[4:]
                if mark == "+":
                    block = []
                    while True:
                        more = self.line()
                        if more == ".":
                            break
                        block.append(more[1:] if more.startswith("..") else more)
                        if len(block) > CONTROL_BLOCK:
                            raise TorControlError("a data block of tor's reply is too long", "error")
                    lines.append((body, "\n".join(block)))
                else:
                    lines.append((body, None))
                    if mark == " ":
                        return code, lines
        except TorControlError:
            raise
        except TimeoutError:
            raise TorControlError("tor did not answer on its control socket", "unreachable") from None
        except OSError as exc:
            raise TorControlError(f"tor's control socket: {exc.strerror or exc}", "unreachable") from None

    def getinfo(self, key):
        """The value of GETINFO KEY (its data block's text when it has one); TorControlError for tor's refusal."""
        code, lines = self.command(f"GETINFO {key}")
        if code != 250:
            raise TorControlError(f"tor refused GETINFO {key.split('/')[0]} ({code} {lines[0][0][:80]})", "error")
        body, block = lines[0]
        return block if block is not None else body.partition("=")[2]


CONTROL_PAIR = re.compile(r'([A-Z_]+)=("(?:[^"\\]|\\.)*"|\S*)')


def control_pairs(text):
    """{KEY: value} of the KEY=VALUE and KEY="quoted value" words of a line of tor's reply."""
    found = {}
    for key, value in CONTROL_PAIR.findall(text):
        found[key] = re.sub(r"\\(.)", r"\1", value[1:-1]) if value.startswith('"') else value
    return found


def parse_bootstrap(text):
    """{"percent", "tag", "summary", "warning"} of GETINFO status/bootstrap-phase (NOTICE BOOTSTRAP PROGRESS=100
    TAG=done SUMMARY="Done"); percent 0 for what cannot be read."""
    pairs = control_pairs(str(text))
    try:
        percent = min(max(int(pairs.get("PROGRESS", "0")), 0), 100)
    except ValueError:
        percent = 0
    return {"percent": percent, "tag": pairs.get("TAG", "")[:60], "summary": pairs.get("SUMMARY", "")[:160],
            "warning": pairs.get("WARNING", "")[:200] or None}


FINGERPRINT = re.compile(r"[0-9A-Fa-f]{40}")


def parse_circuits(text):
    """[{"id", "status", "purpose", "flags", "created", "hops": [{"fingerprint", "nickname"}]}] of GETINFO
    circuit-status (a line each: ID STATUS [PATH] KEY=VALUE ...; a path is $FINGERPRINT~nickname,...)."""
    found = []
    for line in str(text).splitlines():
        words = line.split()
        if len(words) < 2:
            continue
        hops = []
        if len(words) > 2 and words[2].startswith("$"):
            for hop in words[2].split(","):
                fingerprint, _, nickname = hop[1:].replace("=", "~", 1).partition("~")
                if FINGERPRINT.fullmatch(fingerprint):
                    hops.append({"fingerprint": fingerprint.upper(),
                                 "nickname": re.sub(r"[^A-Za-z0-9]", "", nickname)[:19]})
        pairs = control_pairs(" ".join(words[2:]))
        found.append({"id": words[0][:20], "status": words[1][:20], "purpose": pairs.get("PURPOSE", "")[:30],
                      "flags": [flag[:24] for flag in pairs.get("BUILD_FLAGS", "").split(",") if flag][:8],
                      "created": pairs.get("TIME_CREATED", "")[:32], "hops": hops[:8]})
    return found


def parse_streams(text):
    """{circuit id: number of streams on it} of GETINFO stream-status (ID STATUS CIRCUIT TARGET): only how many,
    never where they go."""
    counts = {}
    for line in str(text).splitlines():
        words = line.split()
        if len(words) >= 3:
            counts[words[2][:20]] = counts.get(words[2][:20], 0) + 1
    return counts


def relay_info(control, fingerprint, cache):
    """{"address", "country", "flags"} of the relay FINGERPRINT as tor knows it (its consensus entry, its GeoIP file);
    the keys None where tor does not know (a bridge is no relay of the consensus; no GeoIP file)."""
    if fingerprint in cache:
        return cache[fingerprint]
    info = {"address": None, "country": None, "flags": []}
    cache[fingerprint] = info
    try:
        entry = control.getinfo(f"ns/id/{fingerprint}")
    except TorControlError:
        return info
    for line in entry.splitlines():
        words = line.split()
        if words[:1] == ["r"] and len(words) >= 7:
            with contextlib.suppress(ValueError):
                info["address"] = str(ipaddress.IPv4Address(words[6]))
        elif words[:1] == ["s"]:
            info["flags"] = [flag[:20] for flag in words[1:12]]
    if info["address"]:
        with contextlib.suppress(TorControlError):
            country = control.getinfo(f"ip-to-country/{info['address']}").strip().lower()
            info["country"] = country if re.fullmatch(r"[a-z]{2}", country) else None
    return info


def tor_state(bootstrap, established, built):
    """ready: bootstrapped, tor says a circuit can be built and one is; bootstrapping; no-circuits: bootstrapped
    without one (the network went away, or tor is idle)."""
    if bootstrap["percent"] < 100:
        return "bootstrapping"
    return "ready" if established and built else "no-circuits"


def read_log_tail(path=None, since=None):
    """(text, {"size", "end", "skipped_bytes", "restarted"}) of tor's log: its newest LOG_LOOK bytes, or - SINCE
    (the "end" of an earlier look) - what came after it. A log shorter than SINCE began anew. An unfinished last
    line is left for the next look when SINCE is given."""
    path = Path(path or tor_log_path())
    meta = {"size": 0, "end": 0, "skipped_bytes": 0, "restarted": False}
    try:
        with open(path, "rb") as stream:
            size = os.fstat(stream.fileno()).st_size
            start = max(0, size - LOG_LOOK)
            if isinstance(since, int):
                if since > size:
                    meta["restarted"] = True
                else:
                    start = max(since, start)
            stream.seek(start)
            data = stream.read(LOG_LOOK)
    except OSError:
        return "", meta
    end, skipped = start + len(data), 0
    if isinstance(since, int) and not meta["restarted"]:
        data = data[:data.rfind(b"\n") + 1]  # (an unfinished last line comes with the next look)
        end = start + len(data)
    else:
        skipped = start
        if start and b"\n" in data:  # the newest part begins inside a line: that one is left out
            cut = data.index(b"\n") + 1
            data, skipped = data[cut:], start + cut
    meta.update(size=size, end=end, skipped_bytes=skipped)
    return data.decode("utf-8", "replace"), meta


def log_warnings(path=None, limit=WARNING_LINES):
    """The newest warnings and errors in tor's own log ([warn], [err]), secrets masked."""
    text, _ = read_log_tail(path)
    found = [redact(line)[:400] for line in text.splitlines() if re.search(r"\[(?:warn|err)\]", line)]
    return found[-limit:]


def tor_status(control, circuits=False, warnings=()):
    """The state of the tor CONTROL talks to, from what tor says: {"ok", "state" (ready, bootstrapping, no-circuits),
    "version", "bootstrap", "circuit_established", "circuits_built", "streams", "traffic", "warnings", "circuits"
    (only when asked: each with its hops - nickname, fingerprint, address, country, flags - and its number of
    streams)}."""
    bootstrap = parse_bootstrap(control.getinfo("status/bootstrap-phase"))
    established = control.getinfo("status/circuit-established").strip() == "1"
    found = parse_circuits(control.getinfo("circuit-status"))
    on = parse_streams(control.getinfo("stream-status"))
    built = [circuit for circuit in found if circuit["status"] == "BUILT"]
    status = {"ok": True, "state": tor_state(bootstrap, established, built),
              "version": (control.getinfo("version").split() or [""])[0][:40],
              "bootstrap": bootstrap, "circuit_established": established, "circuits_built": len(built),
              "streams": sum(on.values()), "traffic": {}, "warnings": list(warnings)}
    for key in ("read", "written"):
        with contextlib.suppress(TorControlError, ValueError):
            status["traffic"][key] = int(control.getinfo(f"traffic/{key}"))
    if circuits:
        cache, listed = {}, []
        for circuit in found[:64]:
            hops = [{**hop, **relay_info(control, hop["fingerprint"], cache)} for hop in circuit["hops"]]
            listed.append({**circuit, "hops": hops, "streams": on.get(circuit["id"], 0)})
        status["circuits"] = listed
    return status


def drop_to_owner(path):
    """The process becomes the owner of the control socket's folder (tor's own user, whose alone it is: root in this
    container has no CAP_DAC_OVERRIDE to look into it, a stat of the socket itself is refused); whether the socket is
    there is seen as that user (TorControl). TorControlError when it cannot."""
    if os.getuid() != 0:
        return
    try:
        owner = os.stat(Path(path).parent)
        if owner.st_uid != 0:
            os.setgroups([])
            os.setgid(owner.st_gid)
            os.setuid(owner.st_uid)
    except FileNotFoundError:
        raise TorControlError("tor has no control socket here (this Tor start is from an older sandbox-ai)",
                              "no-control") from None
    except OSError as exc:
        raise TorControlError(f"cannot become tor's user to reach its control socket: {exc.strerror or exc}") from None


def tor_log_command(options, out, log=None):
    """`tor-log [--since N] [--lines N]`: a look at tor's own log (the shape of `sandbox-ai logs --json`)."""
    since, lines = None, LOG_LINES
    for index, word in enumerate(options):
        if word in ("--since", "--lines") and index + 1 < len(options):
            value = int(options[index + 1])
            if value < 0:
                raise ValueError("negative number")
            if word == "--since":
                since = value
            else:
                lines = min(max(value, 1), 10000)
    text, meta = read_log_tail(log or tor_log_path(), since)
    shown = [redact(line)[:600] for line in text.splitlines()][-lines:]
    out.write(json.dumps({"ok": True, "path": f"{RUN}/tor.log (in the Tor container)", "limit": LOG_LOOK,
                          "lines": shown, **meta}) + "\n")
    return 0


def tor_command(argv, out, path=None, log=None, drop=True):
    """`vpn_runtime.py tor-status [--circuits]`, `tor-newnym` and `tor-log [--since N] [--lines N]`, run by the launcher
    with podman exec in the running Tor container: one JSON line on stdout, {"ok": true, ...} or {"ok": false,
    "code", "error", "warnings"}. Exit status 0 when it answered."""
    what, options = argv[0], argv[1:]
    log = log or tor_log_path()
    warnings = []
    try:
        if what == "tor-log":
            return tor_log_command(options, out, log)
        warnings = log_warnings(log)  # (read first: root's, before the process becomes tor's user, who cannot read it)
        socket_path = path or TOR_CONTROL_SOCKET
        if drop:  # (not in the tests: they are no root and own their socket)
            drop_to_owner(socket_path)
        control = TorControl(socket_path)
        try:
            if what == "tor-newnym":
                try:
                    wait = int(control.getinfo("newnym-wait"))
                except (TorControlError, ValueError):
                    wait = 0
                code, answer = control.command("SIGNAL NEWNYM")
                if code != 250:
                    raise TorControlError(f"tor refused NEWNYM ({code} {answer[0][0][:80]})")
                result = {"ok": True, "wait": wait, "warnings": warnings}
            else:
                result = tor_status(control, "--circuits" in options, warnings)
        finally:
            control.close()
        out.write(json.dumps(result) + "\n")
        return 0
    except TorControlError as exc:
        out.write(json.dumps({"ok": False, "code": exc.code, "error": redact(exc), "warnings": warnings}) + "\n")
        return 1
    except (ValueError, OSError) as exc:
        out.write(json.dumps({"ok": False, "code": "error", "error": redact(exc)}) + "\n")
        return 1


def probe_ipv6(timeout, connect=None):
    """Behind Tor there is no IPv6 resolver to ask an echo service with: a connection to a literal IPv6 address
    must fail locally. {"error", "kind": "blocked"|"failed"}, or {"ip", ...} when it connected (a leak)."""
    try:
        sock = (connect or check_connection)((IPV6_PROBE, 443), timeout)
    except OSError as exc:
        blocked = exc.errno in BLOCKED_ERRNOS or isinstance(exc, (socket.timeout, TimeoutError))
        return {"error": exc.strerror or str(exc), "kind": "blocked" if blocked else "failed"}
    sock.close()
    return {"ip": IPV6_PROBE, "vpn": None, "url": f"tcp://[{IPV6_PROBE}]:443"}


def secret_values(payload):
    """The values a message must never show: the secrets, and each bridge's address, fingerprint and certificate
    (tor's log can name them), longest first."""
    found = [v for v in (payload.get("secrets") or {}).values() if isinstance(v, str) and v]
    with contextlib.suppress(ValueError, AttributeError):
        for bridge in parse_bridges((payload.get("secrets") or {}).get("tor_bridges") or ""):
            found += [f"{bridge['address']}:{bridge['port']}", bridge["address"],
                      *([bridge["fingerprint"]] if bridge["fingerprint"] else []),
                      *[arg.split("=", 1)[1] for arg in bridge["args"] if arg.startswith("cert=")]]
    return sorted(set(found), key=len, reverse=True)
