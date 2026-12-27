# Part 3 of 3 of sandbox/vpn_runtime.py: not a module. vpn_runtime.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of vpn_runtime.py.


# --- the start's tunnel, lent to its own MCP servers ------------------------------------------------------------
#
# A WireGuard key (Mullvad's too) or a persistent Tailscale node works in one sandbox at a time: the same key twice
# gets the same tunnel address, and the server sends to whichever tunnel spoke last. So a networked MCP server behind
# its start's such --vpn brings up no tunnel of its own: the start's VPN container LENDS its tunnel, and the server's
# VPN container BORROWS it.
#   lender    the start's VPN container, in the agent's pod behind its kill switch: a Unix socket (LEND_SOCKET) in a
#             folder only it and its servers' VPN containers mount - never the agent's container nor a server's own.
#             Each connection asks for one thing: one TCP connection to a public IPv4 address ("tcp"), one DNS
#             question to the tunnel's resolver ("dns"), or what the lender is ("ping"). Its sockets carry LEND_MARK:
#             the agent's connection proxy never sees them and its firewall lets them by (they are the server's, not
#             the agent's) - after its cut chain, so `sandbox-ai net cut` holds them as it holds the agent's own
#             packets - and the kill switch lets them out through the tunnel only. Nothing of the start's own
#             namespace (loopback, the pod's addresses) nor of the networks beside the tunnel is reached.
#   borrower  the server's VPN container, its own network namespace: a kill switch through which nothing leaves at
#             all but over loopback (borrow_rules: as behind Tor, every TCP connection over IPv4 is redirected to
#             BORROW_PORT and every lookup on port 53 to BORROW_DNS; other UDP and IPv6 are dropped), and the relay
#             (Borrower) that hands each connection and each lookup to the lender.
# The start's end takes its VPN container, and the lender, with it: a borrower reaches nothing from then on, says so
# ("down") and ends - its kill switch stays in its namespace (fail closed); the launcher stops the servers too.
#
# Who may ask the lender is decided by the mount (every container of this user's Podman is the same uid) - so the
# folder is never one a sandbox sees (vpn.check_paths, the launcher's check_given_path) and never a link
# (vpn.lend_folder) - and by the run's token: 256 random bits the start's launcher makes for each run (vpn.py
# prepare_lending), handed to the lender and to each borrower of that run on standard input with the profile's secrets
# (never in the environment, a command line or a log; on the host a file of the user's alone beside the mounted
# folder, not in it). Every request carries it and the lender compares it in constant time (token_matches): one
# without it, or with another run's (a borrower a killed start left behind, a volume of the run's name used again,
# any other container that got the mount), is denied (LenderDenied) - that borrower's lender is gone for it, and it
# ends. The servers are not trusted either, so one of them must not
# take the tunnel from the others: a relay hands the lender BORROW_LIMIT connections and lookups at once at most (the
# lender serves LEND_LIMIT), a lender that is full is there, not gone (LenderRefused, lender_gone), a connection one
# side of which has ended is closed after LEND_HALF_OPEN seconds of silence (splice), and no accept loop ends on an
# error that passes.
#
# `sandbox-ai net cut` of the start holds the lent connections too (LEND_MARK passes the start's firewall after its
# cut chain): "all" and "remote" stop them, "api" all but those to the start's own model API, "local" none (they reach
# the internet only; a lookup stops where the tunnel's resolver has a private address, as the agent's own does). A
# packet of a lent TCP connection that the cut forbids is answered with a reset (runtime.cut_rules), so a connection
# that was open before ends at once at both relays, and one that says nothing ends at its next keepalive probe
# (LEND_KEEPALIVE).
LEND_DIR = Path("/run/sandbox-ai-lend")
LEND_SOCKET = LEND_DIR / "lend.sock"
BORROW_PORT = 9041
BORROW_DNS = "127.0.54.1"
LEND_LIMIT = 512  # connections a lender serves at once
# ... and a borrower's relay hands it at once (its TCP connections and its lookups together): one server alone never
# holds all the lender's connections against the run's other servers.
BORROW_LIMIT = 256
LEND_LINE = 8192  # bytes of a request's line (a DNS question of 4096 bytes in base64, and what names it)
LEND_ANSWER = 128 << 10  # bytes of an answer's line (a DNS answer of 65535 bytes in base64)
ACCEPT_PAUSE = 0.2  # seconds before accept() is tried again after an error that passes (no descriptor left)
# Seconds a spliced connection stays open, silent, once one of its directions has ended (the server's program closed
# it, or the far end did): then it is closed, and its slot is free again.
LEND_HALF_OPEN = 120
LEND_CONNECT_TIMEOUT = 20
LEND_PING = 5  # seconds between a borrower's looks at its lender
LEND_MISSES = 3  # looks in a row that find no lender: it is gone
LEND_READY = 15  # seconds a borrower waits for its lender at its start
# A lender whose LEND_LIMIT connections are all in use (the start's other servers) still answers a look (ping) on one
# of LEND_SPARE places of its own: a borrower that starts then, and each borrower's look during the run, learn that it
# is there and what it lends. Only the borrowers' own VPN containers send looks (a server's program reaches the lender
# through its relay, which asks for connections and lookups only), so these places are not the servers' to fill.
LEND_SPARE = 8
# Seconds a borrower at its start waits for a lender that refuses even its look (every place taken), asking again
# after BUSY_DELAYS (the last one over and over); then it says the lender is busy - it is there, and lends.
LEND_BUSY = 60
BUSY_DELAYS = (0.5, 1, 2, 4, 5)
# A lent TCP connection probes its far end after IDLE seconds of silence, every INTERVAL seconds, COUNT times: each
# probe is a packet the start's kill switch (sandbox-ai net cut) judges, so a cut connection that says nothing ends
# too (and one whose far end is gone without a word is not kept for good).
LEND_KEEPALIVE = (15, 5, 3)
LEND_TOKEN = re.compile(r"[0-9a-f]{64}")  # the run's token: 256 random bits in hex (vpn.py new_lend_token)
LEND_DENIED = "this is not the token of the run that lends this tunnel"
SO_ORIGINAL_DST = 80  # (linux/netfilter_ipv4.h)


_lend_token = None  # the run's token once use_lend_token() ran (a borrowing container): each request carries it


def lend_token(value):
    """VALUE as a run's token (LEND_TOKEN), or ValueError - which never shows it."""
    if not isinstance(value, str) or not LEND_TOKEN.fullmatch(value):
        raise ValueError("no token of the run that lends its tunnel (the launcher hands it over with the secrets)")
    return value


def use_lend_token(token):
    """Every request to the lender carries TOKEN from now on (the borrowing container: its launcher handed it over
    on standard input)."""
    global _lend_token
    _lend_token = lend_token(token)


def token_matches(given, token):
    """Whether GIVEN (a request's "token": anything a borrower sent) is TOKEN, compared in constant time."""
    if not isinstance(given, str) or len(given) > 256:
        return False
    return hmac.compare_digest(given.encode("utf-8", "replace"), token.encode())


def read_line(sock, limit=LEND_LINE):
    """One line (without its newline) from SOCK, read a byte at a time: what follows it is the connection's own
    data. ValueError for a line longer than LIMIT or one that ends early."""
    data = bytearray()
    while True:
        byte = sock.recv(1)
        if not byte:
            raise ValueError("the line ended early")
        if byte == b"\n":
            return bytes(data)
        data += byte
        if len(data) > limit:
            raise ValueError("the line is too long")


def send_line(sock, document):
    sock.sendall(json.dumps(document, separators=(",", ":")).encode() + b"\n")


def splice(one, other, half_open=None):
    """Copy both ways between the connected sockets ONE and OTHER until both directions have ended (the end of one
    direction is passed on as a half-close; an error ends both); both are closed then. Once one direction has ended,
    the other has HALF_OPEN seconds (LEND_HALF_OPEN) of silence at most: a far end that never closes - the server's
    program long gone - would else keep the connection, and its slot of the lender and of the relay, for good."""
    half_open = LEND_HALF_OPEN if half_open is None else half_open
    ended = []  # [when a direction ended, or data last went by after that]
    # What comes is passed on at once (TCP_NODELAY; a Unix socket has none): with Nagle's algorithm on a TCP side a
    # second piece - a request's body after its head, an answer's after its headers - waited for the peer's delayed
    # ACK of the first, 40 ms each way through each end of a lent tunnel.
    for sock in (one, other):
        with contextlib.suppress(OSError, AttributeError):
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def copy(source, target):
        try:
            # poll, not select (a descriptor above 1023 is none to select) and not the socket's own timeout (the
            # other direction's thread sends on this socket: its timeout would be that one's too).
            waiting = select.poll()
            waiting.register(source, select.POLLIN)
            while True:
                if not waiting.poll(min(1000, max(10, half_open * 250))):
                    if ended and time.monotonic() - ended[0] >= half_open:
                        raise OSError("the other direction ended, and this one says nothing")
                    continue
                data = source.recv(65536)
                if not data:
                    ended[:] = [time.monotonic()]
                    with contextlib.suppress(OSError):
                        target.shutdown(socket.SHUT_WR)
                    return
                target.sendall(data)
                if ended:
                    ended[:] = [time.monotonic()]
        except (OSError, ValueError):
            for sock in (source, target):
                with contextlib.suppress(OSError):
                    sock.shutdown(socket.SHUT_RDWR)
    back = threading.Thread(target=copy, args=(other, one), daemon=True)
    try:
        back.start()
    except RuntimeError:  # (no thread to be had now: nothing is copied one way only)
        back = None
    if back is not None:
        copy(one, other)
        back.join()
    for sock in (one, other):
        with contextlib.suppress(OSError):
            sock.close()


def is_local_address(address):
    """Whether ADDRESS is one of this network namespace's own (it can be bound to)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.bind((str(address), 0))
        except OSError:
            return False
        return True


# Never lent, whatever ipaddress calls them (its tables change with Python's versions, and multicast is "global" to
# it): this network, the private ones, carrier-grade NAT (a tailnet's addresses), loopback, link-local (the clouds'
# metadata services), the protocol assignments, the documentation and benchmark networks, multicast, the reserved
# block and broadcast.
NOT_LENT = tuple(ipaddress.IPv4Network(n) for n in (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12", "192.0.0.0/24",
    "192.0.2.0/24", "192.168.0.0/16", "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/4",
    "240.0.0.0/4"))


def lend_target(address, port, local=is_local_address):
    """(address, port) of a lent connection: a public IPv4 address (the tunnel is lent for the internet) that is not
    one of the start's own namespace, and a port; ValueError for anything else - loopback, the pod's addresses, the
    local and private networks (NOT_LENT), IPv6, a name, an address in any other spelling than its plain one."""
    try:
        if not isinstance(address, str):
            raise ValueError("no text")
        ip = ipaddress.IPv4Address(address)
    except ValueError:
        raise ValueError(f"not an IPv4 address: {str(address)[:64]!r}") from None
    if isinstance(port, bool) or not isinstance(port, int) or not 0 < port < 65536:
        raise ValueError(f"not a port: {str(port)[:16]!r}")
    if not ip.is_global or ip.is_multicast or any(ip in network for network in NOT_LENT):
        raise ValueError(f"{ip} is no public address: the start's tunnel is lent for the internet only")
    if local(str(ip)):
        raise ValueError(f"{ip} is an address of the start's own sandbox")
    return str(ip), port


def lent_socket(kind=socket.SOCK_STREAM, mark=LEND_MARK):
    """An IPv4 socket for a lent connection, marked with MARK (the agent's proxy never sees it, its firewall lets it
    by after its cut chain; the kill switch holds it to the tunnel). OSError when the mark does not hold: unmarked,
    the agent's rules would judge it as the agent's."""
    sock = socket.socket(socket.AF_INET, kind)
    option = getattr(socket, "SO_MARK", 36)
    try:
        sock.setsockopt(socket.SOL_SOCKET, option, mark)
        if sock.getsockopt(socket.SOL_SOCKET, option) != mark:
            raise OSError("the mark did not hold")
    except OSError as exc:
        sock.close()
        raise OSError(f"a lent connection cannot be marked ({exc}): it needs CAP_NET_ADMIN") from None
    return sock


def keep_lent_alive(sock, keepalive=LEND_KEEPALIVE):
    """The lent TCP connection SOCK probes its far end while it says nothing (KEEPALIVE: idle, interval, count): a
    connection the start's kill switch cut ends whether it speaks or not (each probe is a packet the cut answers with
    a reset). Where the kernel has no such option it stays as it is: the cut holds its packets all the same. (No
    limit on unanswered data, TCP_USER_TIMEOUT: that would also end a connection whose far end only reads slowly.)"""
    idle, interval, count = keepalive
    options = [(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)]
    for name, value in (("TCP_KEEPIDLE", idle), ("TCP_KEEPINTVL", interval), ("TCP_KEEPCNT", count)):
        if hasattr(socket, name):
            options.append((socket.IPPROTO_TCP, getattr(socket, name), int(value)))
    for level, option, value in options:
        with contextlib.suppress(OSError):
            sock.setsockopt(level, option, value)
    return sock


def lent_connection(target, timeout=LEND_CONNECT_TIMEOUT):
    """A marked TCP connection to TARGET (lend_target's), through the tunnel."""
    sock = lent_socket()
    try:
        keep_lent_alive(sock)
        sock.settimeout(timeout)
        sock.connect(target)
        sock.settimeout(None)
    except BaseException:
        sock.close()
        raise
    return sock


def lent_lookup(query, resolver, timeout=5.0, tcp=False):
    """The answer of the tunnel's RESOLVER to the DNS QUERY (bytes), asked over UDP through the tunnel. TCP (the
    question came to the relay over TCP): an answer that came truncated is asked again over TCP - a stub without EDNS
    gets 512 bytes over UDP, sees "truncated" and asks again over TCP, and must not get the truncated answer once
    more. (A question that came over UDP gets the UDP answer as it is: its asker takes no more than that.)"""
    if not isinstance(query, bytes) or not 12 <= len(query) <= 4096:
        raise ValueError("not a DNS question")
    resolver = str(ipaddress.IPv4Address(resolver))
    deadline = time.monotonic() + timeout
    with lent_socket(socket.SOCK_DGRAM) as sock:
        sock.connect((resolver, 53))
        sock.send(query)
        while True:
            left = deadline - time.monotonic()
            if left <= 0:  # (answers to other questions, one after another, are no answer)
                raise socket.timeout("the tunnel's resolver did not answer the question")
            sock.settimeout(left)
            answer = sock.recv(65535)
            if len(answer) >= 12 and answer[:2] == query[:2]:
                break
    if tcp and answer[2] & 0x02:  # TC
        with contextlib.suppress(OSError, ValueError, struct.error):
            with lent_socket() as sock:
                sock.settimeout(max(1.0, deadline - time.monotonic()))
                sock.connect((resolver, 53))
                sock.sendall(struct.pack("!H", len(query)) + query)
                whole = read_exact(sock, struct.unpack("!H", read_exact(sock, 2))[0])
            if len(whole) >= 12 and whole[:2] == query[:2]:
                return whole
    return answer


def accepting_ended(server, exc=None):
    """Whether the listening socket SERVER is closed or shut down (its accept() fails for good: EXC, its error, is
    EINVAL after a shutdown), not only failing for a moment (no descriptor left)."""
    if getattr(exc, "errno", None) == errno.EINVAL:
        return True
    try:
        return server.fileno() < 0
    except (OSError, ValueError):
        return True


def refuse(conn, why):
    """The connection CONN told WHY it is not served (the lender's answer line), and closed."""
    with contextlib.suppress(OSError):
        conn.settimeout(2)
        send_line(conn, {"error": why})
    with contextlib.suppress(OSError):
        conn.close()


BUSY = "too many connections through the start's tunnel at once"


class LenderRefused(OSError):
    """The lender answered and refused the request (its reason): it is there - unlike one that does not answer."""


class LenderDenied(OSError):
    """The lender answered and denied the request: its token is not that of the lender's run. For this borrower the
    lender is gone (lender_gone) - it is another run's, or none of sandbox-ai's."""


class Lender:
    """The lender of a start's VPN container (see above): its socket at PATH; its TUNNEL and PROFILE (the name) said
    to whoever asks (ping) with the run's TOKEN - without which none is made, and no request is served. CONNECT,
    LOOKUP and LOCAL: how it connects, asks the resolver, knows its own addresses."""

    def __init__(self, tunnel, profile, path=None, connect=lent_connection, lookup=lent_lookup,
                 local=is_local_address, limit=LEND_LIMIT, token=None):
        self.token = lend_token(_lend_token if token is None else token)
        self.tunnel, self.profile, self.path = tunnel, str(profile), Path(path or LEND_SOCKET)
        self.connect, self.lookup, self.local = connect, lookup, local
        self.slots = threading.BoundedSemaphore(limit)
        self.spare = threading.BoundedSemaphore(LEND_SPARE)  # (looks only, once every slot is taken)
        self.resolver = mcp_dns_resolver(tunnel)
        self.server = None

    def facts(self):
        return {"ok": True, "profile": self.profile, "interface": self.tunnel.get("interface"),
                "resolver": self.resolver}

    def start(self):
        """Listen at PATH (its folder is the mount the launcher gave; a socket an earlier container left goes)."""
        if not self.path.parent.is_dir():
            raise RuntimeError(f"the folder of the lent tunnel's socket ({self.path.parent}) is not there")
        with contextlib.suppress(FileNotFoundError):
            self.path.unlink()
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            server.bind(str(self.path))
            os.chmod(self.path, 0o600)
            server.listen(64)
        except BaseException:
            server.close()
            raise
        self.server = server
        self.serving = threading.Thread(target=self.serve, daemon=True)
        self.serving.start()
        return self

    def serve(self):
        """Each connection in a thread of its own while a slot is left; one beyond them is told so (a lender that is
        full is there: LenderRefused). Only its socket's end (close) ends this: an accept() that fails for a moment
        (no descriptor left) or a thread that cannot be had would else take every server's network for good."""
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError as exc:
                if accepting_ended(self.server, exc):
                    return
                time.sleep(ACCEPT_PAUSE)
                continue
            slots, looks_only = self.slots, False
            if not slots.acquire(blocking=False):
                slots, looks_only = self.spare, True
                if not slots.acquire(blocking=False):
                    refuse(conn, BUSY)
                    continue
            try:
                threading.Thread(target=self.handle, args=(conn, slots, looks_only), daemon=True).start()
            except RuntimeError:  # (no thread to be had now: handle, which gives the slot back, never ran)
                slots.release()
                refuse(conn, "the start's tunnel takes no further connection now")

    def handle(self, conn, slots=None, looks_only=False):
        """One request on CONN; SLOTS: the place it holds (given back at the end). LOOKS_ONLY: on a spare place, only
        a look (ping) is answered, any other request refused as at a full lender."""
        spliced = False
        try:
            conn.settimeout(10)
            try:
                request = json.loads(read_line(conn))
                if not isinstance(request, dict):
                    raise ValueError("not a request")
                if not token_matches(request.get("token"), self.token):
                    # Every request, a look (ping) too: who has not this run's token learns nothing and gets nothing.
                    send_line(conn, {"error": LEND_DENIED, "denied": True})
                    return
                op = request.get("op")
                if looks_only and op != "ping":
                    send_line(conn, {"error": BUSY})
                elif op == "ping":
                    send_line(conn, self.facts())
                elif op == "dns":
                    query = base64.b64decode(str(request.get("query", "")), validate=True)
                    if not 12 <= len(query) <= 4096:
                        raise ValueError("not a DNS question")
                    answer = self.lookup(query, self.resolver, tcp=True) if request.get("tcp") is True else \
                        self.lookup(query, self.resolver)
                    send_line(conn, {"ok": True, "answer": base64.b64encode(answer).decode()})
                elif op == "tcp":
                    target = lend_target(request.get("address"), request.get("port"), self.local)
                    out = self.connect(target)
                    send_line(conn, {"ok": True})
                    conn.settimeout(None)
                    spliced = True
                    splice(conn, out)
                else:
                    raise ValueError(f"unknown request {str(op)[:32]!r}")
            except (OSError, ValueError, TypeError, RecursionError) as exc:
                if not spliced:
                    with contextlib.suppress(OSError):
                        send_line(conn, {"error": str(exc)[:300]})
        finally:
            if not spliced:
                with contextlib.suppress(OSError):
                    conn.close()
            (slots or self.slots).release()

    def close(self):
        """Shut the socket down, wait for its accept loop to end, then close it: a thread left in accept() on a closed
        socket takes the connections of the next socket with that descriptor number (runtime: ProxyServer.close)."""
        if self.server is not None:
            stop_accepting([self.server], [getattr(self, "serving", None)])
            with contextlib.suppress(OSError):
                self.path.unlink()


ACCEPT_STOP_WAIT = 5.0


def stop_accepting(sockets, threads, wait=ACCEPT_STOP_WAIT):
    """SOCKETS shut down (an accept() or recv() blocked on one returns), THREADS (their loops) waited for, at most
    WAIT seconds in all, then the sockets closed."""
    for sock in sockets:
        with contextlib.suppress(OSError):
            sock.shutdown(socket.SHUT_RDWR)
    deadline = time.monotonic() + wait
    for thread in threads:
        if thread is not None and thread is not threading.current_thread():
            thread.join(max(0.0, deadline - time.monotonic()))
    for sock in sockets:
        with contextlib.suppress(OSError):
            sock.close()


def ask_lender(request, path=None, timeout=10, token=None):
    """REQUEST to the lender at PATH, with the run's TOKEN (use_lend_token's when none is given): (its answer, the
    socket - for "tcp" the connection through it). OSError when it is not there, LenderRefused (an OSError) when it
    is and refuses, with its reason, LenderDenied (an OSError) when the token is not its run's."""
    token = _lend_token if token is None else token
    if token is not None:
        request = {**request, "token": token}
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.settimeout(timeout)
        sock.connect(str(path or LEND_SOCKET))
        # A lender that is full says so and closes at once, without reading: the request may meet a closed socket
        # (EPIPE) - its line is there to be read all the same, and says that it is there.
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            send_line(sock, request)
        answer = json.loads(read_line(sock, LEND_ANSWER))
    except (OSError, ValueError, RecursionError) as exc:
        sock.close()
        raise OSError(f"the start's lent tunnel did not answer ({exc})") from None
    if not isinstance(answer, dict) or not answer.get("ok"):
        sock.close()
        why = answer.get("error") if isinstance(answer, dict) else answer
        if isinstance(answer, dict) and answer.get("denied") is True:
            raise LenderDenied(f"the start's lent tunnel denied it: {str(why)[:300]}")
        raise LenderRefused(f"the start's lent tunnel refused it: {str(why)[:300]}")
    return answer, sock


def lender_gone(profile_name, path=None, ask=None):
    """Why the lender at PATH is no longer the one of a borrower of PROFILE_NAME's tunnel, or None while it is: it
    does not answer (the start ended), it denies this borrower's token (another run lends there now: the folder -
    macOS: the volume - of a run's name, used again by its next start; LenderDenied is an OSError that is no
    LenderRefused), or it lends another profile's tunnel. A lender that answers and refuses - every connection in
    use - is there: one busy server must not end the VPN containers of all the others."""
    try:
        facts, sock = (ask or ask_lender)({"op": "ping"}, path, timeout=5)
        sock.close()
    except LenderRefused:
        return None
    except OSError as exc:
        return str(exc)
    if facts.get("profile") != profile_name:
        return f"it lends the tunnel of {str(facts.get('profile'))[:40]!r} now"
    return None


def borrow_rules(port=BORROW_PORT, dns=BORROW_DNS):
    """The kill switch of a borrowing VPN container: nothing leaves this namespace but over loopback (it has no
    tunnel: the lender is reached through a Unix socket). Every TCP connection over IPv4 is redirected to PORT and
    every lookup on port 53 (UDP and TCP) to DNS - the relay's - before the filter sees them; other UDP and all IPv6
    are dropped. The redirect runs after an agent's own to its connection proxy (priority -100): in a command server's
    pod what that one redirected reaches the relay through the proxy."""
    dns = ipaddress.IPv4Address(dns)
    return "\n".join([
        f"table inet {TABLE} {{",
        " chain output { type filter hook output priority -5; policy drop;",
        '  oifname "lo" accept',
        "  ct status dnat ip daddr 127.0.0.0/8 accept", "  ct status dnat ip6 daddr ::1 accept",
        "  reject with icmpx type admin-prohibited", " }",
        " chain input { type filter hook input priority -5; policy drop;",
        '  iifname "lo" accept', "  ct state established,related accept", " }",
        " chain forward { type filter hook forward priority -5; policy drop; }",
        " chain divert { type nat hook output priority -90; policy accept;",
        "  ip daddr 127.0.0.0/8 return", "  meta nfproto ipv6 return",
        f"  udp dport 53 dnat ip to {dns}:53", f"  tcp dport 53 dnat ip to {dns}:53",
        f"  meta l4proto tcp redirect to :{int(port)}", " }",
        "}", ""])


def original_destination(sock):
    """(address, port) a connection redirected here was meant for (SO_ORIGINAL_DST)."""
    raw = sock.getsockopt(socket.SOL_IP, SO_ORIGINAL_DST, 16)
    port, packed = struct.unpack_from("!2xH4s", raw)
    return socket.inet_ntoa(packed), port


class Borrower:
    """The relay of a borrowing VPN container: TCP on 127.0.0.1:PORT (each redirected connection to the lender, for
    its original destination) and DNS on DNS:53 (UDP and TCP: each question to the lender)."""

    def __init__(self, path=None, port=BORROW_PORT, dns=BORROW_DNS, destination=original_destination,
                 ask=ask_lender, limit=BORROW_LIMIT):
        self.path, self.port, self.dns = path, int(port), str(dns)
        self.destination, self.ask = destination, ask
        self.sockets = []
        # What it hands the lender at once, connections and lookups together (BORROW_LIMIT): a server's flood ends
        # here - closed or dropped - not as a thread each, nor as all the lender's connections.
        self.slots = threading.BoundedSemaphore(limit)

    def hand(self, work, *args):
        """WORK(*ARGS) in a thread of its own while a slot is left: whether it was begun."""
        if not self.slots.acquire(blocking=False):
            return False

        def run():
            try:
                work(*args)
            finally:
                self.slots.release()
        try:
            threading.Thread(target=run, daemon=True).start()
        except RuntimeError:  # (no thread to be had now)
            self.slots.release()
            return False
        return True

    def accepted(self, server, work):
        """Each connection of the listening SERVER to WORK (hand); one beyond the slots is closed at once. Ends with
        the socket (close), not on an accept() that fails for a moment."""
        while True:
            try:
                conn, _ = server.accept()
            except OSError as exc:
                if accepting_ended(server, exc):
                    return
                time.sleep(ACCEPT_PAUSE)
                continue
            if not self.hand(work, conn):
                with contextlib.suppress(OSError):
                    conn.close()

    def start(self):
        tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        dns_tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sockets = [tcp, udp, dns_tcp]
        try:
            for sock in (tcp, dns_tcp):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            tcp.bind(("127.0.0.1", self.port))
            tcp.listen(128)
            udp.bind((self.dns, 53))
            dns_tcp.bind((self.dns, 53))
            dns_tcp.listen(32)
        except BaseException:
            self.close()
            raise
        self.threads = []
        for target, sock in ((self.accept_tcp, tcp), (self.serve_udp, udp), (self.accept_dns, dns_tcp)):
            thread = threading.Thread(target=target, args=(sock,), daemon=True)
            thread.start()
            self.threads.append(thread)
        return self

    def close(self):
        """As the lender's close: the accept loops end before their sockets are closed."""
        stop_accepting(self.sockets, getattr(self, "threads", ()))

    def accept_tcp(self, server):
        self.accepted(server, self.relay)

    def relay(self, conn):
        try:
            address, port = self.destination(conn)
            _answer, lent = self.ask({"op": "tcp", "address": address, "port": port}, self.path,
                                     timeout=LEND_CONNECT_TIMEOUT + 5)
        except (OSError, ValueError, struct.error):
            with contextlib.suppress(OSError):
                conn.close()
            return
        lent.settimeout(None)
        splice(conn, lent)

    def lookup(self, query, tcp=False):
        """The lender's answer to the DNS QUERY; TCP: it came over TCP (a truncated answer is asked again so)."""
        answer, sock = self.ask({"op": "dns", "query": base64.b64encode(query).decode(), **({"tcp": True} if tcp
                                                                                             else {})}, self.path)
        sock.close()
        return base64.b64decode(str(answer.get("answer", "")), validate=True)

    def serve_udp(self, sock):
        while True:
            try:
                query, peer = sock.recvfrom(4096)
            except OSError:
                if accepting_ended(sock):
                    return
                time.sleep(ACCEPT_PAUSE)
                continue

            def answer(query=query, peer=peer):
                with contextlib.suppress(OSError, ValueError):
                    sock.sendto(self.lookup(query), peer)
            self.hand(answer)  # (beyond the slots: dropped, as a resolver under load drops; the client asks again)

    def accept_dns(self, server):
        self.accepted(server, self.serve_dns_tcp)

    def serve_dns_tcp(self, conn):
        try:
            conn.settimeout(30)
            while True:
                head = conn.recv(2, socket.MSG_WAITALL)
                if len(head) < 2:
                    return
                query = conn.recv(struct.unpack("!H", head)[0], socket.MSG_WAITALL)
                answer = self.lookup(query, tcp=True)
                conn.sendall(struct.pack("!H", len(answer)) + answer)
        except (OSError, ValueError):
            return
        finally:
            with contextlib.suppress(OSError):
                conn.close()


def lender_facts(profile_name, path=None, ask=None, wait=LEND_READY, clock=time.monotonic,
                 sleep=time.sleep, busy=LEND_BUSY):
    """What the lender at PATH says of itself (ping), waited for up to WAIT seconds; ValueError when there is none,
    when it denies this borrower's token (at once: waiting changes nothing), or when it lends the tunnel of another
    profile than PROFILE_NAME. A lender that refuses the look (every place taken, its spare ones too: LenderRefused)
    is there: asked again after BUSY_DELAYS for up to BUSY seconds, then ValueError says it is busy."""
    begun = clock()
    deadline, refused = begun + wait, 0
    while True:
        try:
            facts, sock = (ask or ask_lender)({"op": "ping"}, path, timeout=5)
            sock.close()
            break
        except LenderDenied as exc:
            raise ValueError(f"the start's tunnel is not lent to this server: {exc}") from None
        except LenderRefused as exc:
            delay = BUSY_DELAYS[min(refused, len(BUSY_DELAYS) - 1)]
            refused += 1
            if clock() + delay - begun > busy:
                raise ValueError(f"the start's lent tunnel is busy: every one of its {LEND_LIMIT} connections is "
                                 "in use by the start's other MCP servers, and it refused this server's look "
                                 f"{refused} times in {int(clock() - begun)} s ({exc}). It is there and lends: start "
                                 "this server again once they use fewer") from None
            sleep(delay)
        except OSError as exc:
            if clock() >= deadline:
                raise ValueError(f"the start's tunnel is not lent here: {exc} (a start lends it while it runs; the "
                                 "server comes up with that start)") from None
            sleep(0.5)
    if facts.get("profile") != profile_name:
        raise ValueError(f"the start lends the tunnel of {str(facts.get('profile'))[:40]!r}, not of {profile_name}")
    return facts


def up_borrowed(payload, runner, borrower=None, facts=None):
    """A borrowing VPN container: the kill switch first (nothing leaves but over loopback), then the relay, then the
    lender asked what it lends. The "tunnel" the checks see: loopback, the relay's resolver, IPv4 only."""
    load_killswitch(runner, borrow_rules())
    (borrower or Borrower()).start()
    lent = (facts or lender_facts)(payload["profile"]["name"])
    run = str((payload.get("borrow") or {}).get("run") or "")[:80]
    return {"interface": "lo", "implementation": "the start's tunnel, lent", "addresses": [],
            "ipv4": True, "ipv6": False, "full4": True, "full6": False,
            "endpoints": [f"the tunnel of the start {run}" if run else "the start's tunnel"], "dns": [BORROW_DNS],
            "lent": {"run": run or None, "interface": lent.get("interface"), "resolver": lent.get("resolver")}}


# What became of the optional wireguard-go when the image was built (Containerfile.vpn writes it).
WIREGUARD_GO_STATUS = Path("/usr/local/share/sandbox-ai/wireguard-go")


def wireguard_go():
    """wireguard-go's path in this image, or None: it is left out when it could not be built."""
    return shutil.which("wireguard-go")


def no_wireguard_go_message():
    try:
        status = WIREGUARD_GO_STATUS.read_text().strip()[:300]
    except OSError:
        status = ""
    return ("the host has no WireGuard kernel module loaded (the kernel's WireGuard could not create the interface) "
            "and this VPN image has no wireguard-go, the fallback for that" + (f" ({status})" if status else "") +
            ": load the module on the host (sudo modprobe wireguard; sandbox-ai doctor shows it), or rebuild the "
            "image with network for Go's module proxy: sandbox-ai build vpn")


def up_wireguard(payload, runner, resolve=system_resolver):
    wireguard = payload["profile"]["wireguard"]
    endpoints = {}
    for index, peer in enumerate(wireguard["peers"]):
        if peer.get("endpoint"):
            endpoints[str(index)] = resolve_endpoint(peer["endpoint"]["host"], peer["endpoint"]["port"], resolve)
    tunnel = wireguard_tunnel(wireguard, endpoints)
    interface = tunnel["interface"]
    load_killswitch(runner, killswitch_rules(interface, [(a, "udp", p) for a, p in endpoints.values()],
                                             tunnel_ipv6=tunnel["ipv6"]))
    defaults = parse_default_routes(runner.run(["ip", "-4", "route", "show", "default"]).stdout,
                                    runner.run(["ip", "-6", "route", "show", "default"], check=False).stdout)
    # The kernel's WireGuard where the module is there (it is namespace-aware); wireguard-go through /dev/net/tun
    # otherwise.
    if runner.run(["ip", "link", "add", "dev", interface, "type", "wireguard"], check=False).returncode == 0:
        tunnel["implementation"] = "kernel"
    else:
        if not wireguard_go():
            raise RuntimeError(no_wireguard_go_message())
        RUN.mkdir(mode=0o700, exist_ok=True)
        log = open(RUN / "wireguard-go.log", "ab")
        runner.spawn(["wireguard-go", "--foreground", interface], log)
        deadline = time.monotonic() + 15
        while runner.run(["ip", "link", "show", "dev", interface], check=False).returncode != 0:
            if time.monotonic() > deadline:
                raise RuntimeError("neither the kernel's WireGuard nor wireguard-go could create the interface "
                                   "(is /dev/net/tun there?)")
            time.sleep(0.2)
        tunnel["implementation"] = "wireguard-go"
    secrets_ = payload.get("secrets", {})
    runner.run(["wg", "setconf", interface, "/dev/stdin"],
               data=wg_setconf(wireguard, secrets_["private_key"], secrets_.get("preshared_keys", {}), endpoints))
    for command in route_commands(interface, wireguard["addresses"],
                                  [n for peer in wireguard["peers"] for n in peer["allowed_ips"]],
                                  [(a, "udp", p) for a, p in endpoints.values()], defaults,
                                  wireguard.get("mtu") or DEFAULT_MTU):
        runner.run(command)
    tunnel["dns"] = list(payload["profile"].get("dns") or [])
    return tunnel


def openvpn_command(config_path, auth_path, full):
    """openvpn with the sanitized configuration and everything that must not come from it: the device, the mark,
    our own route-up hook (the only script it may run) and, for a full tunnel, the default routes."""
    command = ["openvpn", "--config", str(config_path), "--dev", INTERFACES["openvpn"], "--dev-type", "tun",
               "--mark", str(MARK), "--script-security", "2",
               "--route-up", "/usr/bin/python3 -I /vpn/vpn_runtime.py openvpn-route-up",
               # Reconnects keep the tun device (and so the kill switch's way out); they retry for as long as the
               # sandbox runs, and a start that does not connect in time ends with the container.
               "--persist-tun"]
    if auth_path:
        command += ["--auth-user-pass", str(auth_path)]
    if full:
        command += ["--redirect-gateway", "def1", "ipv6"]
    return command


def openvpn_remote_lines(remotes):
    return "".join(f"remote {address} {int(port)} {proto}\n" for address, port, proto in remotes)


def openvpn_state(environment):
    """What the route-up hook records: the device, the tunnel's addresses and the DNS the server pushed."""
    dns = []
    for key in sorted((k for k in environment if k.startswith("foreign_option_")),
                      key=lambda k: int(k.rpartition("_")[2]) if k.rpartition("_")[2].isdigit() else 0):
        parts = environment[key].split()
        if len(parts) == 3 and parts[0] == "dhcp-option" and parts[1] in ("DNS", "DNS6"):
            with contextlib.suppress(ValueError):
                dns.append(str(ipaddress.ip_address(parts[2])))
    # OpenVPN 2.6 also passes --dns options as dns_server_N_address_M.
    for key in sorted(k for k in environment if re.fullmatch(r"dns_server_\d+_address_\d+", k)):
        with contextlib.suppress(ValueError):
            dns.append(str(ipaddress.ip_address(environment[key].split()[0])))
    return {"dev": environment.get("dev", ""), "ipv4": environment.get("ifconfig_local", ""),
            "ipv6": environment.get("ifconfig_ipv6_local", ""), "dns": list(dict.fromkeys(dns))}


def openvpn_route_up(environment=None, path=RUN / "openvpn.json"):
    """openvpn --route-up: record the state for the runtime (atomically)."""
    state = openvpn_state(dict(os.environ if environment is None else environment))
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state))
    os.replace(temporary, path)
    return 0


def up_openvpn(payload, runner, resolve=system_resolver, timeout=90):
    profile = payload["profile"]
    openvpn = profile["openvpn"]
    remotes = []
    for remote in openvpn["remotes"]:
        for family in (4, 6):
            for address in resolve(remote["host"], family)[:4]:
                remotes.append((address, int(remote["port"]), remote["proto"]))
    if not remotes:
        raise ValueError("no remote of the configuration resolves")
    full = openvpn.get("full", True)
    load_killswitch(runner, killswitch_rules(INTERFACES["openvpn"],
                                             [(a, "tcp" if p.startswith("tcp") else "udp", port)
                                              for a, port, p in remotes]))
    RUN.mkdir(mode=0o700, exist_ok=True)
    config = RUN / "client.ovpn"
    write_private(config, payload["secrets"]["openvpn_config"] + "\n" + openvpn_remote_lines(remotes))
    auth = None
    if payload["secrets"].get("openvpn_auth"):
        auth = RUN / "auth"
        write_private(auth, payload["secrets"]["openvpn_auth"] + "\n")
    state = RUN / "openvpn.json"
    with contextlib.suppress(FileNotFoundError):
        state.unlink()
    log_path = RUN / "openvpn.log"
    process = runner.spawn(openvpn_command(config, auth, full), open(log_path, "ab"))
    deadline = time.monotonic() + timeout
    while not state.exists():
        if process.poll() is not None or time.monotonic() > deadline:
            tail = log_tail(log_path, payload)
            raise RuntimeError(f"OpenVPN did not connect{' (it exited)' if process.poll() is not None else ''}:\n{tail}")
        time.sleep(0.3)
    # The credentials stay in this container's private /run: OpenVPN reads them again when it reconnects.
    recorded = json.loads(state.read_text())
    has4, has6 = bool(recorded.get("ipv4")), bool(recorded.get("ipv6"))
    if not has6:
        # The server gave no IPv6 address: none goes into the tunnel either (it would carry a source address of
        # the uplink).
        runner.run(["nft", "insert", "rule", "inet", TABLE, "output", "oifname", INTERFACES["openvpn"], "meta",
                    "nfproto", "ipv6", "drop"])
    return {"interface": INTERFACES["openvpn"], "implementation": "openvpn",
            "addresses": [a for a in (recorded.get("ipv4"), recorded.get("ipv6")) if a],
            "ipv4": has4, "ipv6": has6, "full4": full and has4, "full6": full and has6,
            "endpoints": [f"{format_endpoint(a, port)}/{p}" for a, port, p in remotes],
            "dns": list(profile.get("dns") or recorded.get("dns") or [])}


def tailscale_up_command(tailscale, socket_path, auth_path):
    command = ["tailscale", f"--socket={socket_path}", "up", f"--hostname={tailscale['hostname']}",
               "--accept-dns=false", "--accept-routes=false", "--netfilter-mode=off", "--timeout=300s", "--reset"]
    if auth_path:
        command.append(f"--auth-key=file:{auth_path}")
    if tailscale.get("login_server"):
        command.append(f"--login-server={tailscale['login_server']}")
    if tailscale.get("exit_node"):
        command += [f"--exit-node={tailscale['exit_node']}", "--exit-node-allow-lan-access=false"]
    return command


def tailscale_status(document, exit_node=None):
    """(facts, problems) of `tailscale status --json`."""
    problems = []
    state = document.get("BackendState")
    if state != "Running":
        problems.append(f"tailscale is {state or 'not running'}")
    own = (document.get("Self") or {}).get("TailscaleIPs") or []
    if not own:
        problems.append("the node has no tailnet address")
    exit_status = document.get("ExitNodeStatus")
    if exit_node and not (isinstance(exit_status, dict) and exit_status.get("Online")):
        problems.append(f"the exit node {exit_node} is not active")
    versions = {ipaddress.ip_address(a).version for a in own if isinstance(a, str)}
    return {"addresses": own, "exit_node": exit_status.get("TailscaleIPs") if isinstance(exit_status, dict) else None,
            "ipv4": 4 in versions, "ipv6": 6 in versions}, problems


def up_tailscale(payload, runner, timeout=300, out=None):
    tailscale = payload["profile"]["tailscale"]
    interface = INTERFACES["tailscale"]
    exit_node = tailscale.get("exit_node")
    if exit_node:
        load_killswitch(runner, killswitch_rules(interface, mask=TAILSCALE_MARK[1], mark=TAILSCALE_MARK[0],
                                                 any_marked=True))
    RUN.mkdir(mode=0o700, exist_ok=True)
    socket_path = RUN.parent / "tailscale" / "tailscaled.sock"
    socket_path.parent.mkdir(mode=0o755, exist_ok=True)
    state = "mem:" if tailscale.get("ephemeral") else "/var/lib/tailscale/tailscaled.state"
    log_path = RUN / "tailscaled.log"
    daemon = runner.spawn(["tailscaled", f"--tun={interface}", f"--socket={socket_path}", f"--state={state}",
                           "--port=0"], open(log_path, "ab"))
    deadline = time.monotonic() + 30
    while not socket_path.exists():
        if daemon.poll() is not None or time.monotonic() > deadline:
            raise RuntimeError(f"tailscaled did not start:\n{log_tail(log_path, payload)}")
        time.sleep(0.2)
    auth = None
    if payload["secrets"].get("tailscale_auth_key"):
        auth = RUN / "authkey"
        write_private(auth, payload["secrets"]["tailscale_auth_key"])
    up = runner.stream(tailscale_up_command(tailscale, socket_path, auth))
    announced, output = False, []
    deadline = time.monotonic() + timeout
    while up.poll() is None or select.select([up.stdout], [], [], 0)[0]:
        if time.monotonic() > deadline:
            up.kill()
            raise RuntimeError("tailscale up did not finish (log the node in, or give the profile an auth key)")
        if not select.select([up.stdout], [], [], 0.5)[0]:
            continue
        line = up.stdout.readline()
        if not line:
            break
        output.append(redact(line.rstrip(), [payload["secrets"].get("tailscale_auth_key")]))
        url = re.search(r"https://\S+", line)
        if url and not announced and "visit" in "".join(output[-3:]).lower():
            emit("login", out=out, url=url[0])
            announced = True
    if auth:
        auth.unlink()
    if up.wait() != 0:
        raise RuntimeError("tailscale up failed:\n" + "\n".join(output[-15:]))
    # The node runs once `up` returns; the exit node may take a few seconds more to be reached.
    deadline = time.monotonic() + 30
    while True:
        status = json.loads(runner.run(["tailscale", f"--socket={socket_path}", "status", "--json"]).stdout)
        facts, problems = tailscale_status(status, exit_node)
        if not problems:
            break
        if time.monotonic() > deadline:
            raise RuntimeError("; ".join(problems))
        time.sleep(1)
    return {"interface": interface, "implementation": "tailscale", "addresses": facts["addresses"],
            "ipv4": facts["ipv4"], "ipv6": facts["ipv6"], "full4": bool(exit_node), "full6": bool(exit_node),
            "exit_node": facts["exit_node"], "endpoints": [], "dns": list(payload["profile"].get("dns") or [QUAD100])}


def bound_logs(directory=None, limit=LOG_LIMIT):
    """The logs of the daemons in DIRECTORY (default RUN: DAEMON_LOGS), which a daemon holds open for appending, kept
    below LIMIT bytes: a log that grew past it is copied to NAME.1 (the older part, replacing the one before) and
    emptied in place - its daemon goes on appending to the same file (it was opened "ab"; wireguard-go retries a
    handshake with an endpoint that does not answer for as long as the tunnel stands, and /run is memory). Bytes it
    wrote between the copy and the emptying are lost. The names cut."""
    directory, cut = Path(directory if directory is not None else RUN), []
    for name in DAEMON_LOGS:
        path = directory / name
        try:
            fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW)
        except OSError:
            continue
        try:
            size = os.fstat(fd).st_size
            if not stat.S_ISREG(os.fstat(fd).st_mode) or size <= limit:
                continue
            temporary = directory / f".{name}.1.{os.getpid()}.tmp"
            out = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
            try:
                offset = 0
                while offset < size:
                    data = os.pread(fd, min(1 << 20, size - offset), offset)
                    if not data:
                        break
                    os.write(out, data)
                    offset += len(data)
            finally:
                os.close(out)
            os.replace(temporary, directory / f"{name}.1")
            os.ftruncate(fd, 0)
            cut.append(name)
        except OSError:
            with contextlib.suppress(OSError):
                os.unlink(directory / f".{name}.1.{os.getpid()}.tmp")
        finally:
            os.close(fd)
    return cut


def write_private(path, text):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write(text)


def log_tail(path, payload, lines=20):
    try:
        text = Path(path).read_text(errors="replace").splitlines()[-lines:]
    except OSError:
        return ""
    return "\n".join(redact(line, secret_values(payload)) for line in text)


def route_device(address, runner):
    """The device `ip route get` names for ADDRESS (policy routing included)."""
    result = runner.run(["ip", "route", "get", str(address)], check=False)
    match = re.search(r"\bdev (\S+)", result.stdout or "")
    return match[1] if match else None


READY_SLACK = 10  # seconds of the launcher's wait kept for what follows the checks (the names, the ready event)


def check_deadline(checks, servers, tor, started):
    """When the first address check must end (time.monotonic()): the launcher waits checks["ready_seconds"] from
    about STARTED (vpn.ready_timeout), less what the checks after it take at most (IPv6, each resolver, the DNS and
    onion probes) and READY_SLACK. None without both (a check during the run: nobody waits for it)."""
    seconds = checks.get("ready_seconds")
    if started is None or isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
        return None
    timeout = float(checks.get("timeout", 8))
    urls = len(checks.get("urls") or []) or 1
    after = (timeout / 2 if tor else timeout * urls) + len(servers) * timeout / 2 + \
        (timeout if checks.get("dns_probe") else 0) + (timeout if tor else 0)
    return started + float(seconds) - after - READY_SLACK


def gather_checks(payload, tunnel, runner, get=fetch, started=None, dns=None):
    """The checks from inside: the address each echo service sees over IPv4 and IPv6, the way to each resolver,
    their answers, and the egress address of the resolver chain (whoami.akamai.net answers with the address of
    the resolver that asked it). STARTED (or the payload's "started", main's for the first check): when the launcher
    began to wait for this container - its retries end in time (check_deadline). Behind Tor every lookup, the
    .onion probes too, goes through DNS (a TorDns: main's, else one of its own), patient while tor builds its first
    circuit."""
    checks = payload.get("checks") or {}
    started = payload.get("started") if started is None else started
    servers = tunnel["dns"] or list(FALLBACK_DNS)
    tor = bool(tunnel.get("tor"))
    lookup = (dns or TorDns()).lookup if tor else None
    resolve = resolver_for(servers, lookup)
    result = {"dns": {"servers": servers, "configured": bool(tunnel["dns"]), "routes": {}, "answers": {}}}
    timeout = float(checks.get("timeout", 8))
    if checks.get("ip", True):
        result["ipv4"] = echo_retried(checks.get("urls") or [], 4, resolve, get, timeout, tor,
                                      checks.get("attempts", TOR_ATTEMPTS if tor else ATTEMPTS),
                                      deadline=check_deadline(checks, servers, tor, started))
        result["ipv6"] = probe_ipv6(timeout / 2) if tor else echo(checks.get("urls") or [], 6, resolve, get, timeout)
    probe_name = (checks.get("urls") or ["https://example.com"])[0]
    probe_name = urllib.parse.urlsplit(probe_name).hostname
    for server in servers:
        if not tor:  # tor's DNSPort is on loopback; that every lookup reaches it is shown below
            result["dns"]["routes"][server] = route_device(server, runner)
        try:
            (lookup or dns_lookup)(probe_name, server, 1, timeout=timeout / 2)
            result["dns"]["answers"][server] = True
        except (OSError, ValueError) as exc:
            result["dns"]["answers"][server] = str(exc)
    if checks.get("dns_probe"):
        try:
            result["dns"]["egress"] = resolve(checks["dns_probe"], 4)
        except (OSError, ValueError) as exc:
            result["dns"]["egress_error"] = str(exc)
    load = getattr(TOR_FRONT, "load", None) if tor else None
    if load is not None:
        result["dns"]["front"] = load()  # (what the sandbox's own lookups met there: dropped since the last check)
    if tor:
        # Mapped into TOR_VIRTUAL_NET by tor's DNSPort, and so by an outside resolver if the redirect works - asked as
        # patiently as every other lookup through tor right after its bootstrap (no answer yet is "not yet"); an
        # answer outside TOR_VIRTUAL_NET is a failure all the same (vpn.tor_dns_failures).
        onion = {}
        for where, server in (("tor", TOR_DNS), ("outside", OUTSIDE_RESOLVER)):
            try:
                onion[where] = lookup(ONION_PROBE, server, 1, timeout=timeout / 2)
            except (OSError, ValueError) as exc:
                onion[where] = str(exc)
        result["dns"]["onion"] = onion
    return result


def resolve_hosts(names, tunnel, mode_tailnet=False, lookup=None):
    """{name: [addresses]} for the agent's pinned names, through the tunnel's resolvers (Tailscale without an exit
    node: MagicDNS, then the container's own resolver, since only the tailnet goes through the tunnel). LOOKUP: how
    a resolver is asked (Tor: a TorDns's, patient while tor builds circuits; without one behind Tor - the launcher's
    requests while the tunnel serves - one of TOR_DNS_REQUEST_BUDGET seconds: never a single raw try at tor's
    DNSPort)."""
    if lookup is None and tunnel.get("tor"):
        lookup = TorDns(patience=TOR_DNS_REQUEST_BUDGET, name_patience=TOR_DNS_REQUEST_BUDGET, circuit=True,
                        clock=time.monotonic, sleep=time.sleep,
                        deadline=time.monotonic() + TOR_DNS_REQUEST_BUDGET).lookup
    resolve = resolver_for(tunnel["dns"] or list(FALLBACK_DNS), lookup)
    # Addresses of a family the tunnel does not carry would only make programs try a way the kill switch refuses.
    families = (4, 6) if mode_tailnet else tuple(v for v in (4, 6) if tunnel.get(f"ipv{v}")) or (4,)
    result = {}
    for name in names:
        addresses = []
        for family in families:
            try:
                found = resolve(name, family)
            except OSError:
                if not mode_tailnet and family == families[0]:
                    raise
                found = []
            # Without an exit node only the tailnet goes through Tailscale: other names as without a VPN.
            addresses += found or (system_resolver(name, family) if mode_tailnet else [])
        if not addresses:
            raise NoAddress(f"Cannot resolve allowed host {name} through the VPN")
        result[name] = sorted(set(addresses))
    return result


def resolve_each(names, tunnel, mode_tailnet=False, lookup=None):
    """({name: [addresses]}, {name: {"error", "text"}}) of NAMES through the tunnel's resolvers: resolve_hosts for
    each name by itself, so that one name that does not resolve never takes the others along (the start decides by
    the kind of name). The codes and words are name_lookup.py's: "no_name" (NXDOMAIN or no address: definite),
    "no_answer" (no resolver answered), "failed" (an error code, SERVFAIL)."""
    found, failed = {}, {}
    for name in names:
        try:
            found.update(resolve_hosts([name], tunnel, mode_tailnet, **({"lookup": lookup} if lookup else {})))
        except NoAddress:
            failed[name] = {"error": "no_name", "text": "the name does not exist (or has no address) through the VPN"}
        except DnsError as exc:
            failed[name] = {"error": "failed", "text": f"the lookup failed through the VPN ({exc})"}
        except (OSError, ValueError) as exc:
            failed[name] = {"error": "no_answer", "text": "no answer from the VPN's resolvers"
                                                          + (f" ({str(exc)[:160]})" if str(exc) else "")}
    return found, failed


# --- requests of the launcher while the tunnel serves --------------------------------------------------------------
#
# A line on standard input is one request {"op", "id", ...}; the answer is one event {"event": "answer", "id", ...}
# (or with "error"). The launcher sends one at a time and waits for its answer. Every lookup goes to the tunnel's
# resolvers, every connection through the tunnel: sandbox-ai llm check|models|status of a server that only the VPN
# reaches, and the lookups of names allowed during a run (`resolve`, through podman exec).

def addresses_of(name, tunnel, tailnet=False):
    """The addresses of NAME through the tunnel's resolvers (resolve_hosts' rules for families and the tailnet)."""
    return resolve_hosts([name], tunnel, tailnet)[name]


def within_networks(address, networks):
    ip = ipaddress.ip_address(address)
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return any(ip.version == net.version and ip in net for net in map(ipaddress.ip_network, networks))


def target_of(url, tunnel, tailnet, resolve=None):
    """(parts, address, port) for URL (http or https): its host resolved through the tunnel."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("only http and https URLs")
    try:
        address = str(ipaddress.ip_address(parts.hostname))
    except ValueError:
        found = (resolve or (lambda name: addresses_of(name, tunnel, tailnet)))(parts.hostname)
        if not found:
            raise ValueError(f"{parts.hostname} has no address through the VPN") from None
        address = found[0]
    return parts, address, parts.port or (443 if parts.scheme == "https" else 80)


def tls_context_for(ca=None):
    context = ssl.create_default_context()
    if ca:
        context.load_verify_locations(cadata=ca)
    return context


def plain_problem(parts, address, request):
    """Why a request with a secret (an API key, a header the launcher marked) may not go over plain http to ADDRESS:
    only to the networks the launcher names ("plain_networks"; None: any, the endpoint was added with
    --insecure-http). None when it may."""
    networks = request.get("plain_networks")
    if parts.scheme != "http" or not request.get("secret") or networks is None:
        return None
    if within_networks(address, networks):
        return None
    return (f"plain http to {address} would cross networks you do not control unencrypted (the key would go with "
            "it; nothing was sent)")


def request_connect(request, tunnel, tailnet, connect=socket.create_connection, resolve=None):
    """Reach URL's host and port through the tunnel; for https the TLS handshake with the certificate checked
    (the request's "ca" too): {"address", "tls"}."""
    parts, address, port = target_of(request["url"], tunnel, tailnet, resolve)
    timeout = float(request.get("timeout") or REQUEST_TIMEOUT)
    with connect((address, port), timeout=timeout) as sock:
        if parts.scheme == "https":
            with tls_context_for(request.get("ca")).wrap_socket(sock, server_hostname=parts.hostname) as tls:
                return {"address": address, "tls": tls.version()}
    return {"address": address, "tls": None}


def request_http(request, tunnel, tailnet, resolve=None):
    """One HTTP request through the tunnel, no redirect followed: {"status", "body" (base64), "address"}."""
    parts, address, port = target_of(request["url"], tunnel, tailnet, resolve)
    problem = plain_problem(parts, address, request)
    if problem:
        raise ValueError(problem)
    timeout = float(request.get("timeout") or REQUEST_TIMEOUT)
    if parts.scheme == "https":
        connection = PinnedHTTPSConnection(parts.hostname, address, port, timeout, tls_context_for(request.get("ca")))
    else:
        connection = PinnedHTTPConnection(parts.hostname, address, port, timeout)
    limit = min(int(request.get("limit") or REQUEST_LIMIT), REQUEST_LIMIT)
    body = base64.b64decode(request["body"]) if request.get("body") else None
    headers = {str(k): str(v) for k, v in (request.get("headers") or {}).items()}
    try:
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        connection.request(request.get("method") or ("GET" if body is None else "POST"), target, body=body,
                           headers=headers)
        response = connection.getresponse()
        data = response.read(limit + 1)[:limit]
        return {"status": response.status, "body": base64.b64encode(data).decode(), "address": address}
    finally:
        connection.close()


def handle_request(line, tunnel, tailnet, secrets=()):
    """The answer event to one request LINE of the launcher."""
    try:
        request = json.loads(line)
        if not isinstance(request, dict):
            raise ValueError("a request is a JSON object")
    except (ValueError, RecursionError) as exc:
        return {"event": "answer", "id": None, "error": f"unreadable request: {exc}"}
    ident, op = request.get("id"), request.get("op")
    try:
        if op == "resolve":
            names = request.get("names")
            if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
                raise ValueError("names: a list of host names")
            return {"event": "answer", "id": ident, "hosts": resolve_hosts(names, tunnel, tailnet)}
        if op == "connect":
            return {"event": "answer", "id": ident, **request_connect(request, tunnel, tailnet)}
        if op == "http":
            return {"event": "answer", "id": ident, **request_http(request, tunnel, tailnet)}
        raise ValueError(f"unknown request {op!r}")
    except (OSError, ValueError, KeyError, TypeError, ssl.SSLError, http.client.HTTPException) as exc:
        extra = [str(v) for v in (request.get("headers") or {}).values()] if isinstance(request.get("headers"), dict) \
            else []
        return {"event": "answer", "id": ident, "error": redact(f"{getattr(exc, 'reason', None) or exc}",
                                                              [*secrets, *extra])}


def recheck(payload, tunnel, runner, get=fetch):
    """The address checks again while serving (IPv4 and IPv6 echo, the resolvers): the "recheck" event's checks."""
    return gather_checks(payload, tunnel, runner, get)


def save_serve_state(tunnel, tailnet, path=None):
    """What `resolve` needs of the running tunnel, in the container's private /run."""
    with contextlib.suppress(OSError):
        write_private(path or SERVE_STATE, json.dumps({"dns": tunnel.get("dns") or [], "ipv4": tunnel.get("ipv4"),
                                                       "ipv6": tunnel.get("ipv6"), "tailnet": bool(tailnet),
                                                       "tor": bool(tunnel.get("tor"))}))


def baseline(settings, resolve=system_resolver, get=fetch):
    """The public addresses (IPv4, IPv6) and the resolver's egress of the network this runs in, outside every VPN:
    what the checks compare the tunnel's with."""
    result = {}
    for family in (4, 6):
        result[f"ipv{family}"] = echo(settings["urls"], family, resolve, get, settings["timeout"]).get("ip")
    if settings.get("dns_probe"):
        try:
            result["dns_egress"] = resolve(settings["dns_probe"], 4)
        except (OSError, ValueError):
            result["dns_egress"] = []
    return result


def baseline_command(stdin, out):
    """`vpn_runtime.py baseline`: baseline() of the settings on standard input, as one JSON line (a remote Podman
    engine's own addresses: the launcher runs this in a plain container there)."""
    try:
        settings = json.loads(stdin.read(1 << 16))
        out.write(json.dumps(baseline({"urls": [u for u in settings.get("urls") or [] if isinstance(u, str)],
                                       "timeout": float(settings.get("timeout") or 8),
                                       "dns_probe": settings.get("dns_probe")})) + "\n")
        return 0
    except (OSError, ValueError, TypeError, AttributeError, RecursionError) as exc:
        out.write(json.dumps({"error": str(exc)}) + "\n")
        return 1


def resolve_command(stdin, out, path=None, clock=time.monotonic, sleep=time.sleep):
    """`vpn_runtime.py resolve`, run by the launcher with podman exec in the running VPN container: the names on
    standard input (a JSON list) resolved through the tunnel's resolvers, {"hosts": {...}} or {"error"} on stdout.
    Its lookups are marked as the checks' are: the agent's firewall in the namespace does not hold them (tor's
    DNSPort is closed to the agent without --dns)."""
    use_check_mark()
    try:
        state = json.loads(Path(path or SERVE_STATE).read_text())
        names = json.loads(stdin.read(1 << 16))
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names) or len(names) > 256:
            raise ValueError("expected a JSON list of host names")
        tunnel = {"dns": state.get("dns") or [], "ipv4": state.get("ipv4"), "ipv6": state.get("ipv6")}
        # Behind Tor a name an exit could not look up (SERVFAIL) is asked again, within the launcher's 30 s.
        lookup = TorDns(patience=TOR_DNS_RESOLVE_PATIENCE, name_patience=TOR_DNS_RESOLVE_PATIENCE,
                        circuit=True, clock=clock, sleep=sleep).lookup if state.get("tor") else None
        out.write(json.dumps({"hosts": resolve_hosts(names, tunnel, bool(state.get("tailnet")), lookup)}) + "\n")
        return 0
    except NoAddress as exc:  # (the launcher closes such a name's question: approvals.name_lookup)
        out.write(json.dumps({"error": str(exc), "no_address": True}) + "\n")
        return 1
    except (OSError, ValueError, RecursionError) as exc:
        out.write(json.dumps({"error": str(exc)}) + "\n")
        return 1


def main(argv, stdin=sys.stdin, out=sys.stdout, runner=None, clock=time.monotonic, sleep=time.sleep):
    if argv[:1] == ["openvpn-route-up"]:
        return openvpn_route_up()
    if argv[:1] == ["resolve"]:
        return resolve_command(stdin, out)
    if argv[:1] == ["baseline"]:
        return baseline_command(stdin, out)
    if argv[:1] in (["tor-status"], ["tor-newnym"], ["tor-log"]):
        return tor_command(argv, out)
    if argv[:1] == ["killswitch"]:
        return killswitch_command(out)
    if argv[:1] == ["egress"]:
        return egress_command(out, argv[1] if len(argv) > 1 and argv[1] in EGRESS_KINDS else None)
    if argv[:1] == ["egress-watch"]:
        return egress_watch_command(stdin, out, dns="--dns-gate" in argv[1:], tls="--tls-check" in argv[1:],
                                    dns_local="--dns-local" in argv[1:])
    if argv[:1] not in (["serve"], ["check"]):
        print("sandbox-ai vpn runtime: internal entry point; use sandbox-ai vpn", file=sys.stderr)
        return 2
    payload = json.loads(stdin.readline())
    started = time.monotonic()  # (the launcher waits from about now: vpn.ready_timeout)
    runner = runner or Runner()
    use_check_mark()  # the agent's firewall, loaded later in this namespace, lets the checks pass to the tunnel
    borrow = payload.get("borrow")
    try:
        kind = payload["profile"]["type"]
        emit("progress", out=out, message="borrowing the start's tunnel" if borrow else f"bringing up {kind}")
        if borrow:
            # An MCP server's VPN container behind its start's tunnel (lent): no tunnel of its own, the same key never
            # twice. A Tor profile is never lent (each sandbox its own Tor), nor one that carries only the tailnet.
            if kind == "tor" or argv[0] != "serve":
                raise ValueError("only a serving container of a VPN profile that is no Tor profile borrows a tunnel")
            # The run's token, with which the lender knows its own run's borrowers: without it nothing is borrowed.
            use_lend_token((payload.get("secrets") or {}).get("lend_token"))
            tunnel = up_borrowed(payload, runner)
        elif kind == "wireguard":
            tunnel = up_wireguard(payload, runner)
        elif kind == "openvpn":
            tunnel = up_openvpn(payload, runner)
        elif kind == "tailscale":
            tunnel = up_tailscale(payload, runner, out=out)
        elif kind == "tor":
            tunnel = up_tor(payload, runner, out=out)
        else:
            raise ValueError(f"unknown VPN type {kind!r}")
        tailnet = kind == "tailscale" and not payload["profile"]["tailscale"].get("exit_node") and not borrow
        first = {**payload, "started": started}  # (only the first check: the launcher waits for it)
        # Tor: its first lookups may meet a DNSPort without a circuit yet (SERVFAIL): waited for within the
        # launcher's wait and said as progress - one wait for the checks and the agent's names alike.
        ready_seconds = (payload.get("checks") or {}).get("ready_seconds")
        waits = isinstance(ready_seconds, (int, float)) and not isinstance(ready_seconds, bool)
        dns = TorDns(out=out, clock=clock, sleep=sleep, deadline=clock() + float(ready_seconds) - READY_SLACK - (
            time.monotonic() - started) if waits else None) if kind == "tor" else None
        checks = gather_checks(first, tunnel, runner, **({"dns": dns} if dns else {})) if not tailnet else \
            gather_checks({**first, "checks": {**(payload.get("checks") or {}), "ip": False}}, tunnel, runner)
        hosts, unresolved = resolve_each(payload.get("resolve") or [], tunnel, tailnet,
                                         **({"lookup": dns.lookup} if dns else {}))
        lend = payload.get("lend")
        if lend and argv[0] == "serve":
            # The start's VPN container lends its tunnel to the start's own MCP servers (see "the start's tunnel,
            # lent"): before "ready". A start that has such servers now ("required": the launcher says so; a payload
            # that does not say is taken so) does not go on without it; any other goes on - its own network needs no
            # lender - and says in "ready" that, and why, its tunnel is not lent (the launcher then refuses a server
            # attached to it later).
            required = not (isinstance(lend, dict) and lend.get("required") is False)
            try:
                if kind == "tor" or tailnet or borrow:
                    raise ValueError("a Tor profile, a tailnet-only profile or a borrowed tunnel is not lent")
                Lender(tunnel, payload["profile"]["name"],
                       token=(payload.get("secrets") or {}).get("lend_token") or "").start()
                tunnel["lends"] = True
            except Exception as exc:  # noqa: BLE001 - whatever it is, the tunnel is not lent
                if required:
                    raise RuntimeError(f"the tunnel cannot be lent to the start's MCP servers: {exc}") from None
                tunnel["lends"] = False
                tunnel["lend_error"] = redact(f"{exc}", secret_values(payload))[:300]
        if payload.get("mcp") and kind != "tor" and not borrow:
            # The container of an MCP image server (vpn.mcp_wrapper): its lookups go to the VPN's resolver. Tor's
            # rules hand every lookup to its DNSPort already (and a borrowing container's to its relay); a
            # tailnet-only profile is refused before (vpn.py egress_problem) and here again.
            if tailnet:
                raise ValueError("a Tailscale profile without an exit node carries only the tailnet; it cannot be "
                                 "an MCP server's way out")
            tunnel["mcp_dns"] = mcp_dns_resolver(tunnel)
            source = mcp_dns_source(tunnel)
            if source:
                tunnel["mcp_dns_source"] = source
            runner.run(["nft", "-f", "-"], data=mcp_dns_rules(tunnel["mcp_dns"], tunnel["interface"], source=source))
        egress = payload.get("mcp_egress")
        if payload.get("mcp") and egress is not None:
            # The server's way out through the tunnel: the internet, not the networks beside or behind it (a
            # tailnet's addresses, the provider's), nor anything but its hosts for an allowlist server.
            tunnel["egress"] = load_mcp_egress(egress, hosts, runner, tor=kind == "tor")
        emit("ready", out=out, tunnel=tunnel, checks=checks, hosts=hosts,
             **({"unresolved": unresolved} if unresolved else {}))
    except Exception as exc:  # noqa: BLE001 - everything ends as an event the launcher shows
        emit("error", out=out, message=redact(f"{exc}", secret_values(payload)))
        return 1
    if argv[0] == "check":
        return 0
    # Serve: keep the tunnel until the launcher closes stdin; answer its requests (a line each); check the address
    # again every RECHECK seconds; report a daemon that dies (the kill switch stays).
    save_serve_state(tunnel, tailnet)
    checks_of = payload.get("checks") or {}
    every = float(checks_of.get("recheck", RECHECK) or 0) if not tailnet and checks_of.get("ip", True) else 0
    first = float(checks_of.get("first_recheck") or every)
    due = time.monotonic() + min(every, first)
    secrets_of = secret_values(payload)
    looked, misses = time.monotonic(), 0
    while True:
        if borrow and time.monotonic() - looked >= LEND_PING:
            # The lender is the start's VPN container: once it is gone (the start ended), nothing here reaches
            # anything any more - said, and this container ends (its kill switch stays in the namespace).
            looked = time.monotonic()
            gone = lender_gone(payload["profile"]["name"])
            misses = misses + 1 if gone else 0
            if misses >= LEND_MISSES:
                emit("down", out=out, message=f"the start that lent its tunnel is gone ({gone}); the kill switch "
                     "blocks all traffic now")
                return 3
        bound_logs()
        ready = select.select([stdin], [], [], max(0.0, min(2.0, due - time.monotonic())) if every else 2)[0]
        if ready:
            line = stdin.readline()
            if not line:
                return 0
            if line.strip():
                answer = handle_request(line, tunnel, tailnet, secrets_of)
                emit(answer.pop("event"), out=out, **answer)
        if every and time.monotonic() >= due:
            due = time.monotonic() + every
            try:
                emit("recheck", out=out, checks=recheck(payload, tunnel, runner))
            except Exception as exc:  # noqa: BLE001 - said, the next one comes at its time
                emit("recheck", out=out, error=redact(f"{exc}", secrets_of))
        for child in list(runner.children):
            if child.poll() is not None:
                emit("down", out=out, message=f"{child.args[0]} exited ({child.returncode}); the kill switch "
                     "blocks all traffic now")
                runner.children.remove(child)
