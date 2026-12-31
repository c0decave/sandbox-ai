# Part 17 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it, so that the names are the ones of runtime.py.
# --- the UDP relay: UDP targets of the run, recorded (--allow-udp, sandbox-ai net allow --allow-udp) ---------------
#
# A pentest speaks UDP to its targets (SNMP 161, the target's own nameserver on 53, NTP, TFTP, SIP, IKE ...). --allow-udp
# ADDRESS:PORT opens one such pair, and only through this relay: the firewall's NAT chain "udp_relay" redirects the
# agent's (and ARTEX's) datagrams to that pair to a loopback port of its own (one per pair: UDP_RELAY_FIRST on, in the
# order the pairs came; udp_relay_map), where the relay - in the connection proxy's process, as its user, whose own
# packets the redirect leaves alone - sends them on from a socket of its own, connected to the pair (only the target's
# answers come back), and sends each answer back to the client from the loopback port, which the kernel's NAT turns
# into the target's address again. The pair's own loopback port is how the relay knows the destination: a UDP socket
# has no SO_ORIGINAL_DST (that is TCP's), and IP_RECVORIGDSTADDR says the original destination only for TPROXY, which
# works in the prerouting hook alone (the agent's packets are the output hook's) and needs CAP_NET_ADMIN for the
# relay's sockets - the proxy has none. A redirect to a port of its own per pair needs nothing but a NAT rule.
#
# The filter chain lets the redirected datagrams pass (udp_relay_passes, by the loopback ports) and the relay's own to
# the pairs (the "udp" sets: only the proxy's user, set_rules) - never the agent's own to a pair directly: a pair is
# reached through the relay or not at all (a start without the proxy cannot open one: --allow-udp needs it).
#
# Every datagram is recorded (UdpFlow): the connection log gets an "udp" record per flow - the client's address and
# port and the pair - once it has been quiet for UDP_QUIET (and every UDP_RECORD_SECONDS of a flow that never is),
# with each datagram since the last record (direction, time, bytes: "chunks", base64) up to UDP_CAPTURE bytes each
# way per flow, and a label of what it speaks (udp_protocol: snmp, dns, ntp, tftp, sip, ike, dtls, quic). The kill
# switch (the allow file's "cut") and a revoke end a flow at once; a flow idle for UDP_IDLE ends too.
import selectors

UDP_PROTOCOL = 17              # (a number: no protocol name from /etc/protocols, which the images do not carry)
UDP_RELAY_FIRST = 15100        # the first loopback port of the relay (PROXY_PORT is 15001)
UDP_RELAY_PAIRS = 128          # pairs relayed at once: one NAT rule and one loopback port each
UDP_RELAY_PORTS = f"{UDP_RELAY_FIRST}-{UDP_RELAY_FIRST + UDP_RELAY_PAIRS - 1}"
UDP_RANGE_PORTS = 64           # ports one ADDRESS:FIRST-LAST may name
UDP_IDLE = 60.0                # seconds a flow without a datagram stays open
UDP_QUIET = 1.0                # seconds without a datagram after which a flow's datagrams so far are recorded
UDP_RECORD_SECONDS = 30.0      # a flow that is never quiet is recorded this often
UDP_CAPTURE = 256 << 10        # bytes of datagrams kept per flow and direction (proxy.json "capture_limit")
UDP_CAPTURE_RANGE = (0, 64 << 20)
UDP_FLOWS = 512                # flows open at once; the one quiet the longest makes room for a new one
UDP_DATAGRAM = 65535
UDP_RECORDS = 4096             # records waiting for the log's writer, at most (more are counted, not kept)
# What the relay holds of the datagrams it keeps (review M2: each was a dict of its own, a flow's capture of one-byte
# datagrams ~62 MB, and a new source port a fresh one): a flow keeps UDP_CHUNKS datagrams at most, each as a tuple,
# and every flow and every record waiting for the writer together UDP_BUDGET bytes - a datagram's own and
# UDP_CHUNK_COST for its entry - given back once its record is written. Beyond: counted, not kept.
UDP_CHUNKS = 4096
UDP_BUDGET = 16 << 20
UDP_CHUNK_COST = 192
UDP_RELAY_CHAIN = "udp_relay"


def udp_pair(address, port):
    """(address, port) of a UDP pair, checked: an address of one host (no scope ID, not loopback, multicast or the
    unspecified one: the relay sends to one target) and a port 1-65535. ValueError says what is wrong."""
    text = str(address)
    if "%" in text:
        raise ValueError(f"a UDP target takes no IPv6 scope ID: {text!r}")
    ip = ipaddress.ip_address(text)
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.is_loopback or ip.is_multicast or ip.is_unspecified or (ip.version == 4 and int(ip) == 0xffffffff):
        raise ValueError(f"a UDP target is one host's address (not loopback, multicast or broadcast): {ip}")
    if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
        raise ValueError(f"a UDP port is 1-65535: {port!r}")
    return str(ip), port


def udp_pairs(values):
    """The UDP pairs of VALUES ([address, port] each), checked (udp_pair), each once, in order."""
    found = []
    for value in values or ():
        if not isinstance(value, (list, tuple)) or len(value) < 2:
            raise ValueError(f"a UDP target is [address, port]: {value!r}")
        pair = udp_pair(value[0], value[1])
        if pair not in found:
            found.append(pair)
    return found


def udp_relay_map(pairs, kept=None):
    """{(address, port): loopback port} of PAIRS: a pair KEPT ({pair: port}: what the run's relay listens on already)
    keeps its port, every other gets the lowest one free (UDP_RELAY_FIRST on). ValueError beyond UDP_RELAY_PAIRS."""
    pairs = udp_pairs(pairs)
    if len(pairs) > UDP_RELAY_PAIRS:
        raise ValueError(f"at most {UDP_RELAY_PAIRS} UDP targets (address and port) are relayed at once, not {len(pairs)}")
    found = {}
    for pair in pairs:
        port = (kept or {}).get(pair)
        if isinstance(port, int) and UDP_RELAY_FIRST <= port < UDP_RELAY_FIRST + UDP_RELAY_PAIRS and \
                port not in found.values():
            found[pair] = port
    free = (port for port in range(UDP_RELAY_FIRST, UDP_RELAY_FIRST + UDP_RELAY_PAIRS) if port not in found.values())
    for pair in pairs:
        if pair not in found:
            found[pair] = next(free)
    return found


def udp_relay_entries(mapping):
    """[[address, port, loopback port]] of MAPPING (udp_relay_map), by loopback port: the allow file's "udp"."""
    return [[address, port, local] for (address, port), local in sorted(mapping.items(), key=lambda item: item[1])]


def udp_entries(values, check=None):
    """{(address, port): loopback port} of the allow file's "udp" VALUES ([[address, port, loopback port]]); an entry
    that is none is left out (the relay listens where the firewall redirects, nowhere else). CHECK: how a pair is
    checked (udp_pair; a test's relay reaches a target on loopback)."""
    found = {}
    for value in values if isinstance(values, list) else ():
        try:
            pair = (check or udp_pair)(value[0], value[1])
            local = value[2]
        except (TypeError, ValueError, IndexError):
            continue
        if isinstance(local, int) and not isinstance(local, bool) and \
                UDP_RELAY_FIRST <= local < UDP_RELAY_FIRST + UDP_RELAY_PAIRS and local not in found.values():
            found[pair] = local
    return found


# The security mode open (Pentest Mode): HTTP/3 to ANY address. The proxy's QUIC gateway reaches only names the run
# pinned - behind the NAT redirect the original destination of a datagram is not known (quic_admit) -, so a target's
# HTTP/3 was refused and fell back to TCP. In the mode open the NAT chain "udp_relay" ends with this rule, after the
# pairs' redirects: UDP to port 443 is not redirected to the gateway (accept ends the NAT hook), and the filter's
# allowances (every destination in the mode open) let it out as any other UDP. Taken back with the mode.
QUIC_DIRECT = "udp dport 443 accept"


def udp_relay_lines(mapping, quic_direct=False):
    """The rules (no "add rule") of the NAT chain "udp_relay" for MAPPING ({pair: loopback port}): each pair's
    datagrams redirected to its own loopback port. Nothing else of UDP is redirected - QUIC_DIRECT (the mode open)
    keeps HTTP/3 from the gateway's redirect too."""
    lines = []
    for (address, port), local in sorted(mapping.items(), key=lambda item: item[1]):
        ip = ipaddress.ip_address(address)
        lines.append(f"{'ip' if ip.version == 4 else 'ip6'} daddr {ip} udp dport {int(port)} redirect to :{int(local)}")
    return [*lines, *([QUIC_DIRECT] if quic_direct else [])]


def udp_relay_parts(mapping, quic_direct=False):
    """(rules, sets) that replace the NAT chain "udp_relay" with MAPPING's redirects (RuntimeNetwork._commit);
    QUIC_DIRECT: HTTP/3 goes out directly (the mode open, udp_relay_lines)."""
    chain = f"{SET_TABLE} {UDP_RELAY_CHAIN}"
    return [f"flush chain {chain}", *[f"add rule {chain} {line}" for line in udp_relay_lines(mapping, quic_direct)]], {}


def udp_relay_passes():
    """The filter chain's matches of the datagrams redirected to the relay (by the relay's loopback ports): accepted,
    as the redirect to the proxy is (firewall_passes)."""
    return [f"ct status dnat ip daddr 127.0.0.1 udp dport {UDP_RELAY_PORTS}",
            f"ct status dnat ip6 daddr ::1 udp dport {UDP_RELAY_PORTS}"]


def udp_relay_guard(uid):
    """The output chain's rule (with its verdict) that drops a datagram on the loopback from one of the relay's ports
    that is not the relay's own (UID: the proxy's user): a socket another user bound there first (the relay binds
    them all at its start: UdpRelay.reserve) never answers a client as its target (review L1)."""
    return f'meta skuid != {int(uid)} oifname "lo" udp sport {UDP_RELAY_PORTS} drop'


def udp_capture_limit(config):
    """Bytes kept per flow and direction: proxy.json's "capture_limit" (bytes: the setting that limits the capture of
    the connections that are no HTTP, tcp_capture_limit in KiB - one limit for what the proxy captures), else
    UDP_CAPTURE; 0 keeps none (the datagrams are counted all the same)."""
    value = config.get("capture_limit") if isinstance(config, dict) else None
    if isinstance(value, int) and not isinstance(value, bool) and UDP_CAPTURE_RANGE[0] <= value <= UDP_CAPTURE_RANGE[1]:
        return value
    return UDP_CAPTURE


# --- what a datagram speaks: a label for the log, nothing decides by it ---------------------------------------------

# Ports and what their servers speak: the label of a flow whose datagrams said nothing clear ("protocol_by": "port").
UDP_PORT_PROTOCOLS = {53: "dns", 67: "dhcp", 68: "dhcp", 69: "tftp", 123: "ntp", 137: "netbios", 138: "netbios",
                      161: "snmp", 162: "snmp", 500: "ike", 514: "syslog", 520: "rip", 623: "ipmi", 1194: "openvpn",
                      1812: "radius", 1813: "radius", 1900: "ssdp", 4500: "ike", 5060: "sip", 5353: "mdns",
                      11211: "memcached", 51820: "wireguard"}
DNS_TYPES_KNOWN = frozenset((1, 2, 5, 6, 12, 15, 16, 28, 33, 35, 43, 46, 48, 52, 64, 65, 255, 257))
IKE_EXCHANGES = frozenset((2, 4, 5, 6, 32, 33, 34, 35, 36, 37, 38, 43))
SIP_METHODS = (b"INVITE ", b"ACK ", b"BYE ", b"CANCEL ", b"OPTIONS ", b"REGISTER ", b"PRACK ", b"SUBSCRIBE ",
               b"NOTIFY ", b"PUBLISH ", b"INFO ", b"REFER ", b"MESSAGE ", b"UPDATE ")


def ber_length(data, at):
    """(length, index after it) of the BER length at DATA[at]; ValueError for one that is none."""
    first = data[at]
    if first < 0x80:
        return first, at + 1
    count = first & 0x7f
    if not 1 <= count <= 3 or at + 1 + count > len(data):
        raise ValueError("no BER length")
    return int.from_bytes(data[at + 1:at + 1 + count], "big"), at + 1 + count


def snmp_like(data):
    """True for an SNMP message: SEQUENCE { INTEGER version 0|1|3, ... } over the whole datagram."""
    try:
        if len(data) < 8 or data[0] != 0x30:
            return False
        length, at = ber_length(data, 1)
        if at + length != len(data) or data[at] != 0x02 or data[at + 1] != 1:
            return False
        return data[at + 2] in (0, 1, 3)
    except (IndexError, ValueError):
        return False


def dns_like(data):
    """True for a DNS message: a header that holds one to a few questions, the first a name of labels and a type."""
    if len(data) < 17:
        return False
    questions = int.from_bytes(data[4:6], "big")
    if not 1 <= questions <= 4 or (data[2] >> 3) & 0x0f > 5:
        return False
    at = 12
    for _ in range(128):
        if at >= len(data):
            return False
        size = data[at]
        if size == 0:
            break
        if size > 63:
            return False
        at += 1 + size
    else:
        return False
    if at + 5 > len(data):
        return False
    kind, klass = int.from_bytes(data[at + 1:at + 3], "big"), int.from_bytes(data[at + 3:at + 5], "big")
    return kind in DNS_TYPES_KNOWN and (klass in (3, 4, 255) or klass & 0x7fff == 1)


def udp_protocol(data, port=None):
    """What DATA (a datagram, either way) to or from PORT speaks, as far as its first bytes tell: snmp, dns, ntp,
    tftp, sip, ike, dtls, quic - or None. A label for the log, never a verdict."""
    data = bytes(data or b"")
    if snmp_like(data):
        return "snmp"
    if data.startswith(SIP_METHODS) and b" sip:" in data[:200].lower() or data.startswith(b"SIP/2.0 "):
        return "sip"
    if port in (500, 4500):
        ike = data[4:] if port == 4500 and data[:4] == b"\0\0\0\0" else data
        if len(ike) >= 28 and ike[17] in (0x10, 0x20) and ike[18] in IKE_EXCHANGES:
            return "ike"
    if len(data) >= 13 and 20 <= data[0] <= 25 and data[1] == 0xfe and data[2] in (0xff, 0xfd, 0xfc):
        return "dtls"
    if len(data) >= 7 and data[0] & 0xc0 == 0xc0 and data[1:5] in (b"\0\0\0\1", b"\x6b\x33\x43\xcf") and \
            port in (443, 4433, 8443, None):
        return "quic"
    if port == 123 and len(data) >= 48 and 1 <= (data[0] >> 3) & 7 <= 4 and 1 <= data[0] & 7 <= 5:
        return "ntp"
    if port == 69 and len(data) >= 4 and data[0] == 0 and 1 <= data[1] <= 6:
        return "tftp"
    if len(data) >= 4 and data[:2] in (b"\0\1", b"\0\2") and data.endswith(b"\0") and \
            data.split(b"\0")[-2].lower() in (b"octet", b"netascii", b"mail"):
        return "tftp"
    if dns_like(data):
        return "dns"
    return None


# --- the relay -----------------------------------------------------------------------------------------------------

class UdpFlow:
    """One client's datagrams to one pair through the relay: the socket connected to the pair, what was counted and
    what waits for the next record."""

    def __init__(self, number, local, client, target, upstream, now, process=None):
        self.number, self.local, self.client, self.target, self.upstream = number, local, client, target, upstream
        self.started = self.last = self.recorded = now
        self.process = process  # the supervisor's answer who the client is (Pending), read when the record is written
        self.counts = {"datagrams_out": 0, "datagrams_in": 0, "bytes_out": 0, "bytes_in": 0}
        self.kept = {"out": 0, "in": 0}       # bytes of datagrams kept so far (UDP_CAPTURE each way)
        # CHUNKS: (direction, ms, size, the bytes kept) since the last record; COUNT: kept in all (UDP_CHUNKS); HELD:
        # what CHUNKS hold of the relay's budget; SHORT: a datagram was not kept for the budget
        self.chunks, self.not_kept, self.part, self.protocol, self.errors = [], 0, 0, None, []
        self.count, self.held, self.short = 0, 0, False


class UdpRelay:
    """The relay of the run's UDP pairs, in the connection proxy's process (SERVER: its ProxyServer - the allow file,
    the log, the connection numbers, the channel that says who a client is). One thread (run) serves every pair."""

    def __init__(self, server, capture=None, idle=UDP_IDLE, quiet=UDP_QUIET, clock=time.monotonic,
                 host4="127.0.0.1", host6="::1", check=None, budget=None):
        self.server, self.idle, self.quiet, self.clock, self.check = server, idle, quiet, clock, check
        self.budget = CaptureBudget(UDP_BUDGET) if budget is None else budget  # (what the kept datagrams hold)
        self.capture = udp_capture_limit(getattr(server, "config", {})) if capture is None else capture
        self.hosts = {4: host4, 6: host6}
        self.selector = selectors.DefaultSelector()
        self.listeners = {}   # loopback port: {"sock", "target"}
        self.flows = {}       # (loopback port, client address, client port): UdpFlow
        self.records = collections.deque()
        self.records_lost = 0
        self.wake = threading.Event()
        self.closed = False
        self.failed = {}      # loopback port: why it could not be listened on (said once)
        self.reserved = {}    # (IP version, loopback port): a socket bound there at the start, kept until close

    # -- the pairs --

    def sync(self, allow=None):
        """Listen on the loopback port of each pair the allow file lists now ("udp"); a pair it no longer lists (a
        revoke, a stricter mode) ends with its flows. Returns {pair: loopback port} listened on."""
        allow = self.server.allow() if allow is None else allow
        wanted = udp_entries(allow.get("udp"), self.check)
        by_port = {local: pair for pair, local in wanted.items()}
        for local in list(self.listeners):
            if by_port.get(local) != self.listeners[local]["target"]:
                self.stop_listening(local, "revoked")
        for local, pair in by_port.items():
            if local not in self.listeners:
                self.listen(local, pair)
        return {pair: local for pair, local in wanted.items() if local in self.listeners}

    def reserve(self, first=UDP_RELAY_FIRST, count=UDP_RELAY_PAIRS):
        """Bind every loopback port of the relay (COUNT from FIRST, IPv4 and IPv6) now, before the agent runs: a pair's
        port bound only once the pair came could be bound first by the agent, which then got the pair's redirected
        datagrams - ARTEX's too - and answered as the target (review L1). A port of no pair reads and drops what comes
        (discard). The sockets bound."""
        bound = 0
        for local in range(first, first + count):
            for version, family in ((4, socket.AF_INET), (6, socket.AF_INET6)):
                if (version, local) in self.reserved:
                    continue
                try:
                    sock = socket.socket(family, socket.SOCK_DGRAM)
                except OSError:
                    continue  # (no IPv6 here: nobody binds ::1 either)
                try:
                    if family == socket.AF_INET6:
                        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                    sock.bind((self.hosts[version], local))
                    sock.setblocking(False)
                except OSError as exc:
                    sock.close()
                    if exc.errno == errno.EADDRINUSE:
                        self.queue({"event": "error", "transport": "udp",
                                    "reason": f"the UDP relay's loopback port {local} (IPv{version}) is taken by "
                                              "another socket: a UDP target relayed there does not work"})
                    continue
                self.reserved[(version, local)] = sock
                self.selector.register(sock, selectors.EVENT_READ, ("reserved", (version, local)))
                bound += 1
        return bound

    def discard(self, key):
        """Read and drop what came to the reserved socket KEY of no pair (a few at a time)."""
        sock = self.reserved.get(key)
        for _ in range(64):
            try:
                sock.recvfrom(UDP_DATAGRAM)
            except (OSError, AttributeError):
                return

    def listen(self, local, pair):
        version = ipaddress.ip_address(pair[0]).version
        family = socket.AF_INET if version == 4 else socket.AF_INET6
        reserved = self.reserved.get((version, local))
        if reserved is not None:  # (bound at the start: now the pair's)
            with contextlib.suppress(KeyError, ValueError):
                self.selector.unregister(reserved)
            self.failed.pop(local, None)
            self.listeners[local] = {"sock": reserved, "target": pair, "reserved": (version, local)}
            self.selector.register(reserved, selectors.EVENT_READ, ("client", local))
            return
        try:
            sock = socket.socket(family, socket.SOCK_DGRAM)
        except OSError as exc:
            self.listen_failed(local, pair, exc)
            return
        try:
            if family == socket.AF_INET6:
                sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            sock.bind((self.hosts[version], local))
            sock.setblocking(False)
        except OSError as exc:
            sock.close()
            self.listen_failed(local, pair, exc)
            return
        self.failed.pop(local, None)
        self.listeners[local] = {"sock": sock, "target": pair}
        self.selector.register(sock, selectors.EVENT_READ, ("client", local))

    def listen_failed(self, local, pair, exc):
        if self.failed.get(local) == pair:
            return
        self.failed[local] = pair
        self.queue({"event": "error", "transport": "udp", "destination": endpoint_text(pair),
                    "reason": f"the UDP relay cannot listen on its loopback port {local} for this target: "
                              f"{exc.strerror or exc}"})

    def stop_listening(self, local, why):
        entry = self.listeners.pop(local, None)
        if entry is None:
            return
        for key in [key for key in self.flows if key[0] == local]:
            self.end(key, why)
        with contextlib.suppress(KeyError, ValueError, OSError):
            self.selector.unregister(entry["sock"])
        if entry.get("reserved") in self.reserved and not self.closed:  # (stays the relay's: no other socket binds it)
            with contextlib.suppress(KeyError, ValueError, OSError):
                self.selector.register(entry["sock"], selectors.EVENT_READ, ("reserved", entry["reserved"]))
            return
        entry["sock"].close()

    # -- datagrams --

    def from_client(self, local):
        entry = self.listeners.get(local)
        if entry is None:
            return
        try:
            data, client = entry["sock"].recvfrom(UDP_DATAGRAM)
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            return  # (an ICMP error of a reply sent to a client that is gone)
        now = self.clock()
        key = (local, str(client[0]).split("%")[0], int(client[1]))
        target = entry["target"]
        allow = self.server.allow()
        flow = self.flows.get(key)
        if not cut_allows(allow.get("cut"), target[0], target[1], "udp"):
            if flow is not None:
                self.end(key, "cut")
            self.refused(key, target, data, cut_reason(allow.get("cut")), now)
            return
        listed = getattr(self.server, "dns_listed", None)
        found = listed(address=target[0], way="address") if flow is None and callable(listed) else None
        if found:
            self.refused(key, target, data, None, now, found)
            return
        if flow is None:
            flow = self.open_flow(key, target, now)
            if flow is None:
                return
        flow.last = now
        self.keep(flow, "out", data, now)
        try:
            flow.upstream.send(data)
        except OSError as exc:
            if len(flow.errors) < 32:  # (as many as a record names)
                flow.errors.append({"ms": self.ms(flow, now), "error": exc.strerror or str(exc), "dir": "out"})

    def from_target(self, key):
        flow = self.flows.get(key)
        if flow is None:
            return
        try:
            data = flow.upstream.recv(UDP_DATAGRAM)
        except (BlockingIOError, InterruptedError):
            return
        except OSError as exc:  # an ICMP error the target's host or a router sent (port unreachable: a closed port)
            now = self.clock()
            word = "port unreachable" if exc.errno == errno.ECONNREFUSED else (exc.strerror or str(exc))
            if len(flow.errors) < 32 and (not flow.errors or flow.errors[-1].get("error") != word):
                flow.errors.append({"ms": self.ms(flow, now), "error": word, "dir": "in"})
            flow.last = now
            return
        now = self.clock()
        allow = self.server.allow()
        if not cut_allows(allow.get("cut"), flow.target[0], flow.target[1], "udp"):
            self.end(key, "cut")
            return
        entry = self.listeners.get(key[0])
        if entry is None:
            return
        flow.last = now
        self.keep(flow, "in", data, now)
        with contextlib.suppress(OSError):
            entry["sock"].sendto(data, (key[1], key[2]))

    def open_flow(self, key, target, now):
        if len(self.flows) >= UDP_FLOWS:  # the one quiet the longest makes room
            oldest = min(self.flows, key=lambda k: self.flows[k].last)
            self.end(oldest, "too many flows")
        family = socket.AF_INET if ipaddress.ip_address(target[0]).version == 4 else socket.AF_INET6
        try:
            upstream = socket.socket(family, socket.SOCK_DGRAM)
            upstream.setblocking(False)
            upstream.connect(target)
        except OSError as exc:
            with contextlib.suppress(NameError, OSError):
                upstream.close()
            self.queue({"event": "error", "transport": "udp", "source": endpoint_text(key[1:3]),
                        "destination": endpoint_text(target), "reason": f"the UDP relay cannot reach the target: "
                                                                         f"{exc.strerror or exc}"})
            return None
        flow = UdpFlow(self.number(), key[0], (key[1], key[2]), target, upstream, now, self.who(key[1], key[2]))
        self.flows[key] = flow
        self.selector.register(upstream, selectors.EVENT_READ, ("target", key))
        return flow

    def keep(self, flow, way, data, now):
        flow.counts[f"datagrams_{way}"] += 1
        flow.counts[f"bytes_{way}"] += len(data)
        if flow.protocol is None:
            flow.protocol = udp_protocol(data, flow.target[1])
        room = self.capture - flow.kept[way]
        if room <= 0 or flow.count >= UDP_CHUNKS:
            flow.not_kept += 1
            return
        kept = bytes(data[:room])
        cost = len(kept) + UDP_CHUNK_COST
        got = self.budget.take(cost)
        if got < cost:  # (all of it or nothing)
            self.budget.give(got)
            flow.not_kept, flow.short = flow.not_kept + 1, True
            return
        flow.kept[way] += len(kept)
        flow.count, flow.held = flow.count + 1, flow.held + cost
        flow.chunks.append((way, self.ms(flow, now), len(data), kept))

    def refused(self, key, target, data, reason, now, listed=None):
        """A datagram the kill switch or a blocklist refused: recorded (once a second per client and pair, at most)."""
        said = getattr(self, "said", None)
        if said is None:
            said = self.said = {}
        if now - said.get((key, target), -10.0) < 1.0:
            return
        said[(key, target)] = now
        if len(said) > 4096:
            said.clear()
        self.queue({"event": "denied", "transport": "udp", "source": endpoint_text(key[1:3]),
                    "destination": endpoint_text(target), "protocol": udp_protocol(data, target[1]) or "udp",
                    "bytes_out": len(data), **({"reason": reason} if reason else {}), **(listed or {}),
                    **self.attributed(self.who(key[1], key[2]))})

    @staticmethod
    def ms(flow, now):
        return max(0, int((now - flow.started) * 1000))

    # -- records --

    def number(self):
        lock = getattr(self.server, "lock", None)
        with lock if lock is not None else contextlib.nullcontext():
            self.server.counter = getattr(self.server, "counter", 0) + 1
            return self.server.counter

    def who(self, address, port):
        """The supervisor's lookup of the client's socket (a UDP one), read when the record is written; None without
        a channel."""
        channel = getattr(self.server, "who", None)
        if channel is None:
            return None
        with contextlib.suppress(OSError, ValueError):
            return channel.request("who", {"peer": [address, port], "protocol": "udp"})
        return None

    @staticmethod
    def attributed(pending):
        return {"process": pending} if pending is not None else {}

    def record(self, flow, ended=None):
        """The flow's record of what came since the last one (written by the writer thread): its datagrams, counted
        and kept, and ENDED (why the flow ended) when it did. Nothing new since the last record: none."""
        if not flow.chunks and not flow.not_kept and not flow.errors and not any(flow.counts.values()):
            return
        flow.part += 1
        now = self.clock()
        by_port = UDP_PORT_PROTOCOLS.get(flow.target[1]) if flow.protocol is None else None
        record = {"connection": flow.number, "event": "udp", "transport": "udp",
                  "source": endpoint_text(flow.client), "destination": endpoint_text(flow.target),
                  "protocol": flow.protocol or by_port or "udp", **({"protocol_by": "port"} if by_port else {}),
                  "part": flow.part, **flow.counts,
                  "ms": self.ms(flow, now), "chunks": flow.chunks, **self.attributed(flow.process)}
        if flow.not_kept:
            record["not_kept"] = flow.not_kept
            record["capture_limit"] = self.capture
        if flow.short:
            record["capture_budget"] = self.budget.total
        record["_held"] = flow.held  # (the writer gives it back: write_records)
        if flow.errors:
            record["errors"] = flow.errors[:32]
        if ended:
            record["ended"] = ended
        flow.chunks, flow.not_kept, flow.errors, flow.recorded, flow.held, flow.short = [], 0, [], now, 0, False
        flow.counts = dict.fromkeys(flow.counts, 0)
        self.queue(record)

    def queue(self, record):
        if len(self.records) >= UDP_RECORDS:
            self.records_lost += 1
            self.budget.give(record.get("_held") or 0)
            return
        self.records.append(record)
        self.wake.set()

    def write_records(self, stop):
        """The writer: the records go to the connection log (the proxy's log() waits for the supervisor's answer who
        a client is - never in the relay's own thread)."""
        while True:
            self.wake.wait(0.5)
            self.wake.clear()
            while self.records:
                record = self.records.popleft()
                held = record.pop("_held", 0)
                if "chunks" in record:  # (kept as tuples: each a dict, its bytes base64, only now)
                    record["chunks"] = udp_chunks(record["chunks"])
                if self.records_lost:
                    record = {**record, "records_lost": self.records_lost}
                    self.records_lost = 0
                with contextlib.suppress(Exception):  # (a record is never worth the relay)
                    self.server.log(record)
                record = None
                self.budget.give(held)
            if stop.is_set() and not self.records:
                return

    def end(self, key, why):
        flow = self.flows.pop(key, None)
        if flow is None:
            return
        self.record(flow, why)
        with contextlib.suppress(KeyError, ValueError, OSError):
            self.selector.unregister(flow.upstream)
        flow.upstream.close()

    def expire(self, now):
        for key, flow in list(self.flows.items()):
            if now - flow.last >= self.idle:
                self.end(key, "idle")
            elif now - flow.last >= self.quiet or now - flow.recorded >= UDP_RECORD_SECONDS:
                self.record(flow)

    # -- the loop --

    def step(self, timeout=0.25):
        """One look: what came is relayed, quiet flows recorded, idle ones ended."""
        for found, _ in self.selector.select(timeout) if self.selector.get_map() else ():
            kind, value = found.data
            if kind == "client":
                self.from_client(value)
            elif kind == "reserved":
                self.discard(value)
            else:
                self.from_target(value)
        if not self.selector.get_map():
            time.sleep(min(timeout, 0.25))
        self.expire(self.clock())

    def run(self, stop, every=1.0):
        """Relay until STOP is set; the allow file is looked at every EVERY seconds (a pair allowed or revoked)."""
        writer = threading.Thread(target=self.write_records, args=(stop,), name="udp-relay-log", daemon=True)
        writer.start()
        looked = None
        try:
            while not stop.is_set():
                now = self.clock()
                if looked is None or now - looked >= every:
                    looked = now
                    with contextlib.suppress(Exception):
                        self.sync()
                self.step()
        finally:
            self.close()
            self.wake.set()

    def close(self):
        if self.closed:
            return
        self.closed = True
        for key in list(self.flows):
            self.end(key, "closed")
        for local in list(self.listeners):
            self.stop_listening(local, "closed")
        for sock in self.reserved.values():
            with contextlib.suppress(OSError):
                sock.close()
        self.reserved = {}
        with contextlib.suppress(OSError):
            self.selector.close()


def udp_chunks(chunks):
    """The record's "chunks" of CHUNKS [(direction, ms, size, bytes kept)]: {"dir", "ms", "size", "base64"} each,
    "cut" where fewer bytes were kept than the datagram had."""
    found = []
    for way, ms, size, kept in chunks:
        chunk = {"dir": way, "ms": ms, "size": size, "base64": base64.b64encode(kept).decode("ascii")}
        if len(kept) < size:
            chunk["cut"] = True
        found.append(chunk)
    return found


def start_udp_relay(server):
    """The proxy's UDP relay (proxy_main): its thread, started once the proxy serves; the relay itself, or None where
    this process cannot run one."""
    relay = UdpRelay(server)
    relay.reserve()  # (its loopback ports bound before the agent runs: review L1)
    threading.Thread(target=relay.run, args=(server.stopped,), name="udp-relay", daemon=True).start()
    return relay
