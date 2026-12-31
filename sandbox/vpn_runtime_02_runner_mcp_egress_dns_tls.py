# Part 2 of 3 of sandbox/vpn_runtime.py: not a module. vpn_runtime.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of vpn_runtime.py.


# --- running it ------------------------------------------------------------------------------------------------

class Runner:
    """The commands of the setup; tests replace it with a recorder."""

    def __init__(self):
        self.children = []

    def run(self, command, data=None, check=True):
        result = subprocess.run(command, input=data, capture_output=True, text=True, timeout=60)
        if check and result.returncode != 0:
            raise RuntimeError(f"{command[0]} {command[1] if len(command) > 1 else ''} failed: "
                               f"{redact(result.stderr.strip())[-400:]}")
        return result

    def spawn(self, command, log):
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        self.children.append(process)
        return process

    def stream(self, command):
        """COMMAND with its output to read as it comes (tailscale up prints a login URL and waits)."""
        return subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True)


def load_killswitch(runner, rules):
    runner.run(["nft", "-f", "-"], data=rules)
    runner.run(["nft", "list", "table", "inet", TABLE])


def killswitch_problem(listing):
    """None when LISTING (`nft list table inet TABLE`) shows the kill switch in place - its output, input and forward
    chains each drop what no rule accepts - else what is missing. What MCP servers are checked against before each
    one starts in this namespace (vpn.mcp_guard, vpn.check_pod_vpn): a container whose tunnel is not up yet, or
    whose table is gone, lets none start."""
    if not isinstance(listing, str) or f"table inet {TABLE}" not in listing:
        return f"the kill switch (nft table inet {TABLE}) is not loaded"
    for hook in ("output", "input", "forward"):
        if not re.search(rf"type filter hook {hook} priority [^;\n]*; policy drop;", listing):
            return f"the kill switch's {hook} chain does not drop what it does not accept"
    return None


def killswitch_command(out, runner=None):
    """`vpn_runtime.py killswitch`, run with podman exec in a running VPN container: {"ok": true} when the kill
    switch is in place (killswitch_problem), else {"ok": false, "problem": ...}; exit status 0 or 1."""
    try:
        listing = (runner or Runner()).run(["nft", "list", "table", "inet", TABLE], check=False)
        problem = killswitch_problem(listing.stdout if listing.returncode == 0 else "")
    except (OSError, subprocess.SubprocessError) as exc:
        problem = f"nft did not run: {exc}"
    out.write(json.dumps({"ok": problem is None, **({"problem": problem} if problem else {})}) + "\n")
    return 0 if problem is None else 1


MCP_DNS_TABLE = "sandbox_ai_mcp_dns"


def mcp_dns_resolver(tunnel):
    """The resolver an MCP server's lookups go to (mcp_dns_rules): the tunnel's first IPv4 resolver, else the first
    of FALLBACK_DNS (as gather_checks asks them), through the tunnel."""
    for server in list(tunnel.get("dns") or []) + list(FALLBACK_DNS):
        with contextlib.suppress(ValueError):
            if ipaddress.ip_address(server).version == 4:
                return str(ipaddress.ip_address(server))
    return FALLBACK_DNS[0]


def mcp_dns_source(tunnel):
    """The tunnel's own IPv4 address - the first of its addresses ("10.66.0.2/32" as a WireGuard profile writes it,
    or bare as OpenVPN and Tailscale report theirs) - or None: the source address of an MCP server's redirected
    lookups (mcp_dns_rules)."""
    for address in tunnel.get("addresses") or []:
        if not isinstance(address, str):  # (ipaddress takes a number for an address too)
            continue
        with contextlib.suppress(ValueError):
            found = ipaddress.ip_interface(address).ip
            if found.version == 4:
                return str(found)
    return None


MCP_DNS_TUNNEL_CHAIN = "mcp_dns_tunnel_only"


def mcp_dns_rules(resolver, interface, mark=CHECK_MARK, source=None):
    """For the VPN container of an MCP image server (payload "mcp"): every lookup on port 53, whatever resolver the
    server's /etc/resolv.conf names (the one Podman gave the VPN container: pasta's forwarder or the host's own),
    goes to the VPN's RESOLVER, through the tunnel (INTERFACE); one over IPv6 is refused. The runtime's own checks
    (MARK) keep the resolvers they name. Without it a lookup never left past the tunnel either (the kill switch), but
    went to a resolver of your own network through the tunnel, or nowhere.

    The kill switch's output chain judges a packet by the interface of the route chosen before the redirect (nft's
    oifname stays that of the first route through all of the output hook, while the redirect routes it anew): a
    lookup sent to a resolver on the uplink's own network (pasta's, the host's - CI's killswitch job: "dns lan
    resolver" failed with EPERM) was refused although it would have gone through the tunnel. So the kill switch's
    table gets two more rules: its output chain lets a redirected lookup (conntrack: destination NAT) to RESOLVER:53
    pass, and a postrouting chain of its own - which sees the interface the packet really leaves by - drops such a
    lookup that would leave by any other interface than INTERFACE (the tunnel gone, its route back on the uplink).
    Both in the kill switch's table: they never outlive it, nor it them.

    SOURCE (the tunnel's own IPv4 address, mcp_dns_source): the address a redirected lookup leaves the tunnel with.
    The kernel chooses a packet's source address with its first route too, and the redirect changes the destination
    only: a lookup sent to a resolver on the uplink's own network went into the tunnel with the UPLINK's address,
    which the VPN's server drops - WireGuard as not one of the peer's allowed addresses, any provider as not the
    address it gave (CI's killswitch job, once the lookup passed the kill switch: "no answer from 192.168.50.1"; on a
    host whose resolver is on its own network, as pasta copies it into the container, no MCP server behind a VPN
    resolved a name). A postrouting NAT chain gives each redirected lookup that leaves by INTERFACE the address
    SOURCE (snat: of the redirect's own kernel module, and the address is known - no masquerade to load); its answer
    comes back through the same connection. Without SOURCE (a tunnel without an IPv4 address) there is no such
    chain."""
    resolver = ipaddress.IPv4Address(resolver)
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", str(interface or "")):
        raise ValueError(f"not an interface name: {interface!r}")
    redirected = f"ct status dnat ip daddr {resolver}"
    source_chain = []
    if source is not None:
        source = ipaddress.IPv4Address(source)
        source_chain = [" chain dns_source { type nat hook postrouting priority 100; policy accept;",
                        f'  {redirected} udp dport 53 oifname "{interface}" snat ip to {source}',
                        f'  {redirected} tcp dport 53 oifname "{interface}" snat ip to {source}', " }"]
    return "\n".join([
        f"table inet {MCP_DNS_TABLE} {{",
        # (no nft keyword as a chain's name: "redirect" made nft -f fail, and with it every such VPN container)
        " chain dns_redirect { type nat hook output priority -90; policy accept;",
        f"  meta mark {int(mark):#x} return",
        f"  meta nfproto ipv4 udp dport 53 dnat ip to {resolver}:53",
        f"  meta nfproto ipv4 tcp dport 53 dnat ip to {resolver}:53", " }",
        *source_chain,
        " chain dns_refuse { type filter hook output priority -6; policy accept;",
        f"  meta mark {int(mark):#x} return",
        "  meta nfproto ipv6 udp dport 53 reject with icmpx type admin-prohibited",
        "  meta nfproto ipv6 tcp dport 53 reject with icmpx type admin-prohibited", " }",
        "}",
        f"add chain inet {TABLE} {MCP_DNS_TUNNEL_CHAIN} {{ type filter hook postrouting priority -5; policy accept; }}",
        f'add rule inet {TABLE} {MCP_DNS_TUNNEL_CHAIN} {redirected} udp dport 53 oifname != "{interface}" drop',
        f'add rule inet {TABLE} {MCP_DNS_TUNNEL_CHAIN} {redirected} tcp dport 53 oifname != "{interface}" drop',
        f"insert rule inet {TABLE} output {redirected} udp dport 53 accept",
        f"insert rule inet {TABLE} output {redirected} tcp dport 53 accept", ""])


# --- an MCP server's way out: the internet, not your network ----------------------------------------------------
#
# A catalog MCP server with network reaches the internet, never your local network: its network namespace gets
# EGRESS_TABLE, which refuses every destination of EGRESS_REFUSED (the private networks, carrier-grade NAT, loopback,
# link-local with the clouds' metadata services, the documentation, benchmark and reserved networks, multicast, IPv6's
# unique-local and link-local ones, the translation prefixes that embed an IPv4 address) and this host's own
# addresses, over IPv4 and IPv6, whatever name led there (a DNS answer that points into your network - rebinding - meets
# the same refusal). The kinds (mcp.py's "network" of a definition):
#   internet  ("full")      everything public; DNS to the namespace's own resolvers (one of them is often in your
#                           network: your router, pasta's forwarder at 169.254.1.1, slirp4netns's 10.0.2.3) on port 53 only
#   hosts     ("allowlist") only the addresses its catalog entry's hosts had when the server's connection began
#                           (pinned, public ones only), on their ports; no DNS at all - the names are in its /etc/hosts
#   lan       ("lan")       everything but the clouds' metadata services (you chose it, with a warning)
#   targets   ("targets")   only what you released for it: ALLOW_TCP, ALLOW_PRIVATE and the names you released with a
#                           port (pinned when its connection begins, as a hosts server's, its answers in your network
#                           too - you named them; never the metadata services); no DNS at all, nothing else
# ALLOW_PRIVATE (networks) and ALLOW_TCP (address, port) open parts of your network to a server of any kind - a
# metadata service too where you named it or a network that holds it (the human decides: the user, 2026-12-28).
# Every kind adds what it refuses (TCP and UDP: address, protocol, port) to the sets EGRESS_REFUSED_SETS before the
# refusal, which the launcher's watch of each connection reads (egress_watch: the log of refused connections) - and
# through which it opens a target you release while the server runs (egress-watch's "release").
# Without a VPN the launcher loads the table into each connection's namespace before the server runs (mcp_egress.py);
# behind a VPN the VPN container loads it into its namespace, which the server's containers join (payload
# "mcp_egress"): before the VPN's own redirects (its lookups to the tunnel's resolver, Tor's TransPort), so that the
# original destination is judged; the VPN's own packets (marked; tor's user) pass it.
EGRESS_TABLE = "sandbox_ai_mcp_egress"
EGRESS_KINDS = ("internet", "hosts", "lan", "targets", "session")
# Kinds with no DNS of their own and their names pinned in /etc/hosts; "targets" pins answers in your network too.
EGRESS_PINNED_KINDS = ("hosts", "targets")
# "session": what the agent of the server's start may reach (its allow-list, what is released while it runs) and
# nothing else until you answer a question (mcp_session_egress.py). Closed like the pinned kinds (the pins are the
# addresses of the names it may reach, opened while it runs), but its names are not in /etc/hosts: its lookups go to
# a stub in its namespace (EGRESS_DNS_GATE) that asks the launcher, so no lookup leaves it either.
EGRESS_CLOSED_KINDS = (*EGRESS_PINNED_KINDS, "session")
EGRESS_REFUSED_SETS = ("refused4", "refused6")
EGRESS_REFUSED_SIZE = 4096  # destinations a connection's sets keep (a full set refuses on, unrecorded)
EGRESS_RELEASED_CHAIN = "released"
# The addresses and ports the table opens at its start (a "hosts" server's pins, allow_tcp) are in sets, not in a rule
# for each: nft sends a batch in one netlink message, and where the socket's buffer cannot be raised (a rootless
# container's: SO_SNDBUFFORCE needs CAP_NET_ADMIN in the initial user namespace) one above about 208 KiB fails with
# "Message too long" - 64 hosts of a catalog entry can answer with a thousand addresses. The elements come in calls of
# at most EGRESS_ELEMENTS_PER_CALL (the same numbers as runtime.ELEMENTS_PER_CALL; this file runs alone).
EGRESS_TARGET_SETS = ("egress_targets4", "egress_targets6")
# A cloud's metadata service you named as ADDRESS:PORT (--allow-tcp: the human's choice, with a warning - it hands the
# host's instance credentials to the server): its own sets, opened after the kill switch (the released chain's head)
# and before the metadata services' refusal, as a network you named that holds one (--allow-private; the user,
# 2026-12-28). Never by a kind's own reach, a name, a pin or a redirect.
EGRESS_METADATA_SETS = ("egress_metadata4", "egress_metadata6")
EGRESS_ELEMENTS_PER_CALL = 256
# Rules of a release (egress_release_rules) in one call at most: a rule is about ten times its text in netlink (~1 KiB
# for an IPv6 pin), so a call stays far below the ~208 KiB a rootless namespace's netlink socket sends.
EGRESS_RULES_PER_CALL = 64
EGRESS_CALL_MARK = "# --- the next nft call ---"
EGRESS_PRIORITY = -150  # before every NAT redirect of this namespace (-100 and later)
# Behind a VPN a "session" server's lookups (IPv4, port 53, to whatever resolver its resolv.conf names: the VPN
# container's) are redirected to 127.0.0.1:53, the stub of its connection's watch (egress-watch --dns-gate
# --dns-local): after the egress filter, before every other redirect of the namespace (the tunnel's resolver at -90,
# Tor's TransPort at -100) - the first NAT of a connection is its only one.
EGRESS_STUB_CHAIN = "dns_stub"
EGRESS_STUB_PRIORITY = -120
EGRESS_REFUSED = tuple(ipaddress.ip_network(n) for n in (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12", "192.0.0.0/24",
    "192.0.2.0/24", "192.168.0.0/16", "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/4",
    "240.0.0.0/4",
    "::/128", "::1/128", "::ffff:0:0/96", "64:ff9b::/96", "64:ff9b:1::/48", "100::/64", "2001:db8::/32", "2002::/16",
    "fc00::/7", "fe80::/10", "fec0::/10", "ff00::/8"))
# The clouds' metadata services (instance credentials): refused even with "lan" - but where you named one (above).
EGRESS_METADATA = tuple(ipaddress.ip_network(n) for n in (
    "169.254.169.254/32", "169.254.170.2/32", "169.254.170.23/32", "100.100.100.200/32", "fd00:ec2::254/128",
    "fd00:ec2::23/128"))
EGRESS_REJECT = "reject with icmpx type admin-prohibited"
# IPv6's neighbour discovery: the solicitations and advertisements go to fe80::/10 and ff00::/8, which every kind but
# "lan" refuses - without them a server with network has no IPv6 at all (its only neighbour is pasta or the VPN's
# side). They pass only as the kernel sends them: hop limit 255, never routed (RFC 4861); nothing else of the link.
EGRESS_ND = "icmpv6 type { nd-neighbor-solicit, nd-neighbor-advert, nd-router-solicit } ip6 hoplimit 255 accept"


def egress_refused(address):
    """Whether ADDRESS (text or ipaddress) lies in a network an internet server never reaches (EGRESS_REFUSED)."""
    ip = ipaddress.ip_address(str(address))
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return any(ip.version == net.version and ip in net for net in EGRESS_REFUSED)


def egress_endpoint(value):
    """(address, port) of VALUE: "ADDRESS:PORT", "[IPV6]:PORT", or a pair; ValueError otherwise."""
    if isinstance(value, (list, tuple)) and len(value) == 2:
        address, port = value
    else:
        text = str(value)
        match = re.fullmatch(r"\[([0-9A-Fa-f:.]+)\]:([0-9]{1,5})|([0-9.]+):([0-9]{1,5})", text)
        if not match:
            raise ValueError(f"{text[:80]!r}: give ADDRESS:PORT ([ADDRESS]:PORT for IPv6), e.g. 192.168.1.20:8080")
        address, port = (match[1], match[2]) if match[1] else (match[3], match[4])
    ip = ipaddress.ip_address(str(address))
    if isinstance(port, bool) or not 0 < int(port) < 65536:
        raise ValueError(f"{value}: the port must lie between 1 and 65535")
    return str(ip), int(port)


def egress_family(net):
    return "ip" if net.version == 4 else "ip6"


def egress_set(networks):
    """'{ A, B }' of NETWORKS (one family), collapsed (nft refuses overlapping intervals in a set: this host's own
    address inside a private network), the single addresses without a prefix."""
    shown = [str(net.network_address) if net.num_addresses == 1 else str(net)
             for net in ipaddress.collapse_addresses(networks)]
    return "{ " + ", ".join(shown) + " }"


def egress_rules(kind, own=(), resolvers=(), pins=(), allow_private=(), allow_tcp=(), dns="direct", exempt_uids=(),
                 relay_mark=None):
    """The table EGRESS_TABLE for an MCP server of KIND (EGRESS_KINDS) - see above. OWN: this host's own addresses
    (refused unless "lan"). RESOLVERS: the namespace's resolvers, reached on port 53 alone where they lie in a refused
    network (DNS "direct"); DNS "redirected" (behind a VPN: every lookup goes to the tunnel's resolver or Tor, whatever
    address it was sent to) lets port 53 pass to wherever (the redirect follows), never for "hosts". PINS: [(address,
    port)] a "hosts" server reaches (TCP). ALLOW_PRIVATE: networks, ALLOW_TCP: [(address, port)] of your network opened
    on purpose. EXEMPT_UIDS: users whose packets pass (tor's own, behind a Tor profile); marked packets pass too - only
    a process with CAP_NET_ADMIN marks one (a VPN's own, its runtime's checks), and an MCP server has none. DNS "stub"
    (a "session" server behind a VPN): its IPv4 lookups pass, to be redirected to the stub of its watch on
    127.0.0.1:53 (EGRESS_STUB_CHAIN, in this table: never one without the other). RELAY_MARK
    (the TLS name check, EGRESS_RELAY_MARK): the packets of its relay are no exception - they meet every rule here, the
    pins, the released chain, the kill switch - and only the nat table skips them (egress_relay_rules)."""
    if kind not in EGRESS_KINDS:
        raise ValueError(f"not a kind of MCP egress: {kind!r}")
    if dns not in ("direct", "redirected", "stub") or (dns == "stub" and kind != "session"):
        raise ValueError(f"not a DNS mode of MCP egress: {dns!r}")
    lines = [f"table inet {EGRESS_TABLE} {{",
             *[f" set {name} {{ type ipv{name[-1]}_addr . inet_proto . inet_service; flags dynamic; "
               f"size {EGRESS_REFUSED_SIZE}; }}" for name in EGRESS_REFUSED_SETS],
             *[f" set {name} {{ type ipv{name[-1]}_addr . inet_proto . inet_service; }}"
               for name in (*EGRESS_TARGET_SETS, *EGRESS_METADATA_SETS)],
             # What you release while the server runs (egress-watch), and the kill switch at its head: jumped to before
             # every rule that opens something. It never holds a metadata service but one you named, or a network
             # of yours that holds it (egress_release_rules), so the services' refusal after it holds for the rest.
             f" chain {EGRESS_RELEASED_CHAIN} {{", " }",
             f" chain output {{ type filter hook output priority {EGRESS_PRIORITY}; policy accept;",
             '  oifname "lo" accept',
             "  meta mark != 0x0 accept" if relay_mark is None else f"  meta mark != 0x0 meta mark != {int(relay_mark):#x} accept",
             f"  {EGRESS_ND}"]
    lines += [f"  meta skuid {int(uid)} accept" for uid in exempt_uids]
    lines.append(f"  jump {EGRESS_RELEASED_CHAIN}")
    # A metadata service you named (ADDRESS:PORT) and a network you named that holds one, then the clouds' metadata
    # services refused: whatever is opened after this (another network of yours, an address, a name) never reaches them.
    lines += [f"  meta nfproto ipv{version} {'ip' if version == 4 else 'ip6'} daddr . meta l4proto . th dport "
              f"@{name} accept" for version, name in zip((4, 6), EGRESS_METADATA_SETS)]
    networks = sorted({egress_network(value) for value in allow_private}, key=lambda net: (net.version, net))
    holding = [net for net in networks if egress_holds_metadata(net)]
    lines += [f"  {egress_family(net)} daddr {egress_set([net])} accept" for net in holding]
    for version in (4, 6):
        family = [net for net in EGRESS_METADATA if net.version == version]
        match = f"{'ip' if version == 4 else 'ip6'} daddr {egress_set(family)}"
        lines += [*egress_log_rules(match, version), f"  {match} {EGRESS_REJECT}"]
    # (what the table opens at its start: ADDRESS . TCP . PORT in the sets, one rule for each family)
    targets = {egress_plain(value) for value in allow_tcp}
    metadata = {target for target in targets if egress_metadata(target[0])}
    targets -= metadata
    lines += [f"  meta nfproto ipv{version} {'ip' if version == 4 else 'ip6'} daddr . meta l4proto . th dport "
              f"@{name} accept" for version, name in zip((4, 6), EGRESS_TARGET_SETS)]
    lines += [f"  {egress_family(net)} daddr {egress_set([net])} accept" for net in networks if net not in holding]
    if kind in EGRESS_CLOSED_KINDS:
        for address, port in sorted({egress_endpoint(value) for value in pins}):
            ip = ipaddress.ip_address(address)
            if kind in ("hosts", "session") and egress_refused(ip):
                raise ValueError(f"{ip} is no public address: a server's host is never pinned to it")
            if egress_metadata(ip):
                raise ValueError(f"{ip} is a cloud's metadata service: a server's target is never pinned to it")
            targets.add((str(ip), port))
        stub = []
        if dns == "stub":
            lines += ["  meta nfproto ipv4 udp dport 53 accept", "  meta nfproto ipv4 tcp dport 53 accept"]
            stub = [f" chain {EGRESS_STUB_CHAIN} {{ type nat hook output priority {EGRESS_STUB_PRIORITY}; "
                    "policy accept;", "  meta mark != 0x0 return",
                    *[f"  meta skuid {int(uid)} return" for uid in exempt_uids],
                    "  meta nfproto ipv4 udp dport 53 redirect to :53",
                    "  meta nfproto ipv4 tcp dport 53 redirect to :53", " }"]
        lines += [*egress_log_rules(), f"  {EGRESS_REJECT}", " }", *stub, "}", ""]
        return egress_text("\n".join(lines), targets, metadata)
    if dns == "redirected":
        lines += ["  udp dport 53 accept", "  tcp dport 53 accept"]
    else:
        for raw in sorted({str(ipaddress.ip_address(str(value))) for value in resolvers}):
            ip = ipaddress.ip_address(raw)
            family = "ip" if ip.version == 4 else "ip6"
            lines += [f"  {family} daddr {ip} udp dport 53 accept", f"  {family} daddr {ip} tcp dport 53 accept"]
    refused = list(EGRESS_METADATA) if kind == "lan" else [*EGRESS_REFUSED, *(
        ipaddress.ip_network(str(value)) for value in own)]
    for version in (4, 6):
        family = [net for net in refused if net.version == version]
        if family:
            match = f"{'ip' if version == 4 else 'ip6'} daddr {egress_set(family)}"
            lines += egress_log_rules(match, version)
            lines.append(f"  {match} {EGRESS_REJECT}")
    lines += [" }", "}", ""]
    return egress_text("\n".join(lines), targets, metadata)


def egress_plain(value):
    """(address, port) of VALUE as egress_endpoint gives it, an IPv4-mapped address ([::ffff:169.254.169.254]:80) as
    the IPv4 address it names: the destination of its packets (the user, 2026-12-28: a notation you chose opens what
    it names, never nothing while it says it opened it)."""
    address, port = egress_endpoint(value)
    ip = ipaddress.ip_address(address)
    return (str(ip.ipv4_mapped) if ip.version == 6 and ip.ipv4_mapped is not None else str(ip)), port


def egress_network(value):
    """The network VALUE (a CIDR or an address) names, an IPv4-mapped one (::ffff:169.254.0.0/112) as its IPv4
    network: the destinations of its packets."""
    net = ipaddress.ip_network(str(value), strict=False)
    if net.version == 6 and net.subnet_of(ipaddress.ip_network("::ffff:0:0/96")):
        net = ipaddress.ip_network((int(net.network_address) & 0xFFFFFFFF, net.prefixlen - 96))
    return net


def egress_holds_metadata(net):
    """Whether the network NET (egress_network) holds one of the clouds' metadata services (EGRESS_METADATA)."""
    return any(net.version == meta.version and net.overlaps(meta) for meta in EGRESS_METADATA)


def egress_text(base, targets, metadata=()):
    """The egress table's file: BASE (the table's text), then the TARGETS ({(address, port)}) added to its sets, and
    METADATA (the metadata services you named exactly) to theirs - in one call when they fit one, else each in a call
    of its own (egress_calls), between comment lines (the file is one valid nft script for any other reader)."""
    elements = {name: [] for name in (*EGRESS_TARGET_SETS, *EGRESS_METADATA_SETS)}
    for sets, pairs in ((EGRESS_TARGET_SETS, targets), (EGRESS_METADATA_SETS, metadata)):
        for ip, port in sorted(((ipaddress.ip_address(address), int(port)) for address, port in pairs),
                               key=lambda pair: (pair[0].version, pair[0], pair[1])):
            elements[sets[0 if ip.version == 4 else 1]].append(f"{ip} . 6 . {port}")
    calls, current, count = [], [base], 0
    for name, values in elements.items():
        for at in range(0, len(values), EGRESS_ELEMENTS_PER_CALL):
            chunk = values[at:at + EGRESS_ELEMENTS_PER_CALL]
            if count + len(chunk) > EGRESS_ELEMENTS_PER_CALL:
                calls.append(current)
                current, count = [], 0
            current.append(f"add element inet {EGRESS_TABLE} {name} {{ {', '.join(chunk)} }}\n")
            count += len(chunk)
    return f"{EGRESS_CALL_MARK}\n".join("".join(call) for call in calls + [current])


def egress_calls(text):
    """The calls to nft (nft -f -) that load an egress table's file (egress_rules): its parts between the comment lines."""
    return [part for part in text.split(f"{EGRESS_CALL_MARK}\n") if part.strip()]


def load_egress(text, run):
    """The egress table's file TEXT loaded with RUN (a function of an nft command line and its input: nft -f -), one
    call after the other; a call that fails after the first takes the table back, so that nothing is half loaded."""
    for number, call in enumerate(egress_calls(text)):
        try:
            run(["nft", "-f", "-"], call)
        except BaseException:
            if number:
                with contextlib.suppress(Exception):
                    run(["nft", "delete", "table", "inet", EGRESS_TABLE], None)
            raise


def egress_metadata(address):
    """Whether ADDRESS is one of the clouds' metadata services (EGRESS_METADATA): never reached, never released - but
    as ADDRESS:PORT you named or in a network you named (egress_rules, egress_release_rules)."""
    ip = ipaddress.ip_address(str(address))
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return any(ip.version == net.version and ip in net for net in EGRESS_METADATA)


def egress_log_rules(match="", version=None):
    """The rules that record what the next rule refuses (TCP and UDP: address, protocol, port) in EGRESS_REFUSED_SETS
    - each a rule of its own: a full set ends its rule, never the refusal after it. MATCH: what is refused (none: all
    that comes here); VERSION 4 or 6 (None: both)."""
    rules = []
    for v, name in zip((4, 6), EGRESS_REFUSED_SETS):
        if version in (None, v):
            family = "ip" if v == 4 else "ip6"
            rules.append(f"  meta nfproto ipv{v} {match + ' ' if match else ''}meta l4proto {{ tcp, udp }} "
                         f"add @{name} {{ {family} daddr . meta l4proto . th dport }}")
    return rules


def egress_problem(listing, kind=None):
    """None when LISTING (`nft list table inet EGRESS_TABLE`) shows an MCP server's egress table in place - its output
    chain before every redirect, and (KIND given) what that kind refuses - else what is missing. Each connection of a
    server is checked against it before the server runs in the namespace."""
    if not isinstance(listing, str) or f"table inet {EGRESS_TABLE}" not in listing:
        return f"the MCP server's egress rules (nft table inet {EGRESS_TABLE}) are not loaded"
    if not re.search(rf"type filter hook output priority (?:{EGRESS_PRIORITY}|mangle); policy accept;", listing):
        return "the egress rules' output chain is not the one loaded"
    if kind in EGRESS_CLOSED_KINDS and \
            not re.search(r"\n\s*reject with icmpx (?:type )?admin-prohibited\s*\n\s*}", listing):
        return ("the egress rules do not refuse what is not one of the server's hosts" if kind in ("hosts", "session")
                else
                "the egress rules do not refuse what you did not release for the server")
    if kind == "session" and re.search(r"\bdport 53 accept", listing) and not (
            re.search(rf"chain {EGRESS_STUB_CHAIN} \{{\s*type nat hook output priority (?:{EGRESS_STUB_PRIORITY}|dstnat - 20);",
                      listing) and re.search(r"udp dport 53 redirect to :53", listing)
            and re.search(r"tcp dport 53 redirect to :53", listing)):
        return "the egress rules let lookups pass without their redirect to the server's DNS stub"
    if kind == "internet" and not re.search(r"ip daddr \{[^}]*10\.0\.0\.0/8[^}]*\} reject", listing):
        return "the egress rules do not refuse your local network"
    if kind == "lan" and "169.254.169.254" not in listing:
        return "the egress rules do not refuse the clouds' metadata service"
    return None


def egress_command(out, kind=None, runner=None):
    """`vpn_runtime.py egress [KIND]`, run with podman exec in a running VPN container of an MCP server: {"ok": true}
    when its egress table is in place (egress_problem), else {"ok": false, "problem": ...}; exit status 0 or 1."""
    try:
        listing = (runner or Runner()).run(["nft", "list", "table", "inet", EGRESS_TABLE], check=False)
        problem = egress_problem(listing.stdout if listing.returncode == 0 else "", kind)
    except (OSError, subprocess.SubprocessError) as exc:
        problem = f"nft did not run: {exc}"
    out.write(json.dumps({"ok": problem is None, **({"problem": problem} if problem else {})}) + "\n")
    return 0 if problem is None else 1


def egress_pins(hosts, resolved, private=False):
    """([(address, port)], {name: [addresses]}, [dropped]) of HOSTS (["NAME:PORT"]) from RESOLVED ({name:
    [addresses]}): only public addresses are pinned - an answer that points into a refused network (rebinding) is
    dropped and said; PRIVATE (a "targets" server's names, which you released): answers in your network too, never a
    metadata service. ValueError when a host keeps no address at all."""
    pins, names, dropped = [], {}, []
    for host in hosts:
        name, port = egress_host(host)
        kept = []
        for address in resolved.get(name) or []:
            with contextlib.suppress(ValueError):
                if egress_metadata(address) if private else egress_refused(address):
                    dropped.append(f"{name} -> {address}")
                    continue
                kept.append(str(ipaddress.ip_address(str(address))))
        if not kept:
            raise ValueError(f"{name} has no {'usable' if private else 'public'} address" + (f" (it pointed into a private network: "
                                                                 f"{', '.join(d for d in dropped if d.startswith(name + ' '))})"
                                                                 if any(d.startswith(name + " ") for d in dropped) else ""))
        names[name] = sorted(set(names.get(name, [])) | set(kept))
        pins += [(address, port) for address in kept]
    return sorted(set(pins)), names, dropped


def load_mcp_egress(egress, resolved, runner, tor=False):
    """The egress table of an MCP server behind this VPN container (payload "mcp_egress": {"kind", "hosts",
    "allow_private", "allow_tcp"}), loaded and checked; RESOLVED: the hosts' names as the tunnel resolved them. Its
    lookups are redirected (to the tunnel's resolver, or Tor's); tor's own packets pass. Returns {"kind", "pins":
    {name: [addresses]}, "dropped": [...]} for the launcher (the server's /etc/hosts); ValueError when it cannot hold."""
    if not isinstance(egress, dict) or egress.get("kind") not in EGRESS_KINDS:
        raise ValueError("an MCP server's egress must name its kind (internet, hosts, lan or targets)")
    kind = egress["kind"]
    pins, names, dropped = ([], {}, [])
    if kind in EGRESS_PINNED_KINDS:
        pins, names, dropped = egress_pins(egress.get("hosts") or [], resolved or {}, private=kind == "targets")
    # (a "session" server: its lookups to the stub of each connection's watch, which asks; the others' to the
    # tunnel's resolver or Tor's)
    rules = egress_rules(kind, pins=pins, allow_private=egress.get("allow_private") or [],
                         allow_tcp=egress.get("allow_tcp") or [], dns="stub" if kind == "session" else "redirected",
                         exempt_uids=[TOR_UID] if tor else [])
    load_egress(rules, lambda command, data: runner.run(command, data=data))
    listing = runner.run(["nft", "list", "table", "inet", EGRESS_TABLE], check=False)
    problem = egress_problem(listing.stdout if listing.returncode == 0 else "", kind)
    if problem:
        raise ValueError(problem)
    return {"kind": kind, "pins": names, "dropped": dropped}


EGRESS_HOST = re.compile(r"(?=.{1,253}:)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
                         r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+:[0-9]{1,5}")


def egress_host(value):
    """(name, port) of a catalog entry's host "NAME:PORT" (a DNS name with a dot, a port); ValueError otherwise."""
    text = str(value)
    if not EGRESS_HOST.fullmatch(text):
        raise ValueError(f"{text[:80]!r} is not a host of the form NAME:PORT (api.example.com:443)")
    name, _, port = text.rpartition(":")
    if not 0 < int(port) < 65536:
        raise ValueError(f"{text}: the port must lie between 1 and 65535")
    return name.lower(), int(port)


def egress_hosts_file(names):
    """/etc/hosts of a "hosts" server: its pinned names ({name: [addresses]}) and loopback, nothing else."""
    lines = ["127.0.0.1\tlocalhost", "::1\tlocalhost ip6-localhost ip6-loopback"]
    for name in sorted(names):
        lines += [f"{address}\t{name}" for address in names[name]]
    return "\n".join(lines) + "\n"


def egress_refused_elements(documents):
    """{(address, protocol, port)} of the elements of `nft -j list set` DOCUMENTS (the refused sets)."""
    found = set()
    for document in documents:
        for item in (document.get("nftables") or []) if isinstance(document, dict) else []:
            for elem in (item.get("set") or {}).get("elem") or [] if isinstance(item, dict) else []:
                if isinstance(elem, dict) and "elem" in elem:
                    elem = elem["elem"].get("val", elem["elem"]) if isinstance(elem["elem"], dict) else elem["elem"]
                values = elem.get("concat") if isinstance(elem, dict) else None
                if isinstance(values, list) and len(values) == 3:
                    address, protocol, port = values
                    with contextlib.suppress(ValueError, TypeError):
                        found.add((str(ipaddress.ip_address(str(address))), str(protocol), int(port)))
    return found


def egress_release_rules(release):
    """The nft commands that open RELEASE ({"allow_tcp": [ADDRESS:PORT], "allow_private": [CIDR], "pins": [[ADDRESS,
    PORT]]}) in the chain EGRESS_RELEASED_CHAIN, as one text of calls to nft (egress_calls); ValueError for a pin of a
    metadata service (a name's or a session's address: only you name one) or every address. Only TCP to an address
    and port, or a network: as at the start (a metadata service you named, or a network that holds one, too)."""
    lines = []
    chain = f"inet {EGRESS_TABLE} {EGRESS_RELEASED_CHAIN}"
    if not isinstance(release, dict):
        raise ValueError("a release names allow_tcp, allow_private or pins")
    named = {egress_plain(value) for value in release.get("allow_tcp") or []}  # (ADDRESS:PORT you named)
    endpoints = [*named, *(egress_endpoint(value) for value in release.get("pins") or [])]
    for address, port in sorted(set(endpoints)):
        ip = ipaddress.ip_address(address)
        if egress_metadata(ip) and (address, port) not in named:
            # (a pin is a name's address or a session's: never a metadata service; only you name one)
            raise ValueError(f"{ip} is a cloud's metadata service: released only as you name it (--allow-tcp "
                             "ADDRESS:PORT, --allow-private NETWORK), never by a name")
        lines.append(f"add rule {chain} {'ip' if ip.version == 4 else 'ip6'} daddr {ip} tcp dport {port} accept")
    for value in release.get("allow_private") or []:
        net = egress_network(value)  # (a metadata service it holds is your choice too: the user, 2026-12-28)
        if net.prefixlen == 0:
            raise ValueError(f"{value} is every address: never released at run time")
        lines.append(f"add rule {chain} {egress_family(net)} daddr {egress_set([net])} accept")
    # In calls of at most EGRESS_RULES_PER_CALL rules (egress_calls), between comment lines: a release of hundreds of pins
    # (a session server's repin, every address of a released name) in ONE batch was above what the namespace's netlink
    # socket sends ("Message too long"). A release only opens: a call refused after others leaves less open, never more.
    calls = ["".join(f"{line}\n" for line in lines[at:at + EGRESS_RULES_PER_CALL])
             for at in range(0, len(lines), EGRESS_RULES_PER_CALL)]
    return f"{EGRESS_CALL_MARK}\n".join(calls)


EGRESS_BLOCKS = ("all", "public", "local")


def egress_flush_rules(flush):
    """The nft commands of FLUSH ({"block": None | "all" | "public" | "local", "own": [ADDRESS]}): the chain
    EGRESS_RELEASED_CHAIN emptied - every address the server was opened (pins, releases), and with it the connections
    those carried: the table judges each packet -, the sets of what it refused emptied, and, for BLOCK, one rule at its head that rejects (recording what it
    refuses, as the table's own refusal) what the human's kill switch (sandbox-ai net cut) cuts: "all" every
    destination, "public" every address that is not a private one (the internet is cut, your local network is not),
    "local" the private and reserved ones and OWN, this host's addresses (your local network is cut, the internet is
    not). The chain is jumped to before every rule that opens something, so what comes after it is behind the block."""
    if not isinstance(flush, dict) or flush.get("block") not in (None, *EGRESS_BLOCKS):
        raise ValueError("a flush names block all, public, local or none")
    chain = f"inet {EGRESS_TABLE} {EGRESS_RELEASED_CHAIN}"
    # (and what the table refused so far forgotten: what was opened when it was refused is refused again now, and the
    # watch says a refusal once - watch_loop forgets with it)
    lines = [f"flush chain {chain}", *[f"flush set inet {EGRESS_TABLE} {name}" for name in EGRESS_REFUSED_SETS]]
    block = flush.get("block")
    if block:
        own = [ipaddress.ip_network(str(value), strict=False) for value in flush.get("own") or []]
        for version in (4, 6):
            nets = [net for net in (*EGRESS_REFUSED, *own) if net.version == version]
            family = "ip" if version == 4 else "ip6"
            match = {"all": "", "public": f"{family} daddr != {egress_set(nets)}",
                     "local": f"{family} daddr {egress_set(nets)}"}[block]
            lines += [f"add rule {chain} {rule.strip()}" for rule in egress_log_rules(match, version)]
            lines.append(f"add rule {chain} meta nfproto ipv{version} {match + ' ' if match else ''}{EGRESS_REJECT}")
    return "\n".join(lines) + "\n"


# --- the DNS stub of a "session" server -----------------------------------------------------------------------------
#
# A "session" server has no resolver: its resolv.conf names this stub (127.0.0.1), which the launcher's watch starts in
# the server's namespace before the server runs. It answers nothing itself: every question for an address (A, AAAA) goes
# to the launcher ({"query": N, "name", "type"} on the watch's output; the answer {"answer": N, "rcode", "addresses"}
# on its input), which looks up only a name the server's session may reach (this host's resolver, public addresses
# only) and asks you about any other, which does not exist for the server meanwhile (mcp_session_egress.Gate). Any other
# query - another type (TXT, MX, SRV, PTR, HTTPS, AXFR ...), class or opcode, several questions, one it cannot read - goes
# to the launcher as it came ({"query": N, "packet": base64, "tcp": bool}; the answer {"answer": N, "packets": [base64]}):
# in a session in the security mode open (Pentest Mode: the user 2026-12-30, "lift everything", P3-E1) it is forwarded
# to this host's nameservers and each answer comes back as it came (a transfer over TCP: several); in any other session
# the launcher says "packets": null and the stub answers as before - another type empty, another class refused, the rest
# dropped: a lookup is no channel out of the namespace.
DNS_TTL = 30
DNS_ADDRESSES = 8  # addresses in one answer (it must fit the 512 bytes of a UDP answer)
DNS_WAIT = 90  # seconds a question waits for the launcher's answer (a question to you may be in it)
DNS_INFLIGHT = 64  # questions (and TCP connections) the stub holds at a time, each a thread; more are dropped
DNS_RCODES = {"noerror": 0, "servfail": 2, "nxdomain": 3, "refused": 5}
DNS_TYPES = (1, 28)  # A, AAAA
DNS_FORWARDED = 4096  # answer messages of one forwarded query taken (a zone transfer's; mcp_egress.FORWARD_MESSAGES)


def dns_question(data):
    """(id, name, type, class, question bytes, flags) of the one question in the packet DATA, or None for anything else
    (a response, another opcode, no or several questions, a compressed name)."""
    if len(data) < 17:
        return None
    ident, flags, questions = struct.unpack("!HHH", data[:6])
    if flags & 0x8000 or (flags >> 11) & 0xF or questions != 1:
        return None
    labels, at = [], 12
    while True:
        if at >= len(data):
            return None
        length = data[at]
        if length == 0:
            at += 1
            break
        if length & 0xC0 or at + 1 + length > len(data):
            return None
        labels.append(data[at + 1:at + 1 + length])
        at += 1 + length
    if at + 4 > len(data):
        return None
    qtype, qclass = struct.unpack("!HH", data[at:at + 4])
    try:
        name = ".".join(label.decode("ascii") for label in labels).lower()
    except UnicodeDecodeError:
        return None
    if not name or len(name) > 253:
        return None
    return ident, name, qtype, qclass, data[12:at + 4], flags


def dns_response(query, rcode=0, addresses=()):
    """The answer packet to QUERY (dns_question) with RCODE and the ADDRESSES of the family its type asks for."""
    ident, _name, qtype, _class, question, flags = query
    body, count = b"", 0
    for address in addresses:
        ip = ipaddress.ip_address(str(address))
        if (qtype == 1 and ip.version == 4 or qtype == 28 and ip.version == 6) and count < DNS_ADDRESSES:
            body += b"\xc0\x0c" + struct.pack("!HHIH", qtype, 1, DNS_TTL, len(ip.packed)) + ip.packed
            count += 1
    head = struct.pack("!HHHHHH", ident, 0x8000 | (flags & 0x0100) | 0x0080 | (rcode & 0xF), 1, count, 0, 0)
    return head + question + body


def close_listening(sockets):
    """Shut down and close each of SOCKETS, listening or not (UDP: shutdown wakes a waiting recvfrom, ENOTCONN)."""
    for sock in sockets:
        with contextlib.suppress(OSError):
            sock.shutdown(socket.SHUT_RDWR)
        with contextlib.suppress(OSError):
            sock.close()


class DnsStub:
    """The stub: ASK(name, type) -> (rcode, [addresses]) decides every question for an address; UDP and TCP on port 53
    of every address of the namespace (nothing outside it reaches them)."""

    def __init__(self, ask, port=53, bind=("0.0.0.0", "::"), forward=None):
        # FORWARD(packet, tcp) -> [answer packets] | None: the launcher's answer to any other query (the mode open:
        # forwarded as it came), None: answered here as before (answers)
        self.ask, self.port, self.bind, self.sockets, self.forward = ask, port, bind, [], forward
        self.stop = threading.Event()
        # The server sends as many questions as it likes, and the stub is a process of this host outside the server's
        # limits: no thread for each (a resolver asks a dropped question again).
        self.slots = threading.BoundedSemaphore(DNS_INFLIGHT)

    def packet(self, data):
        """The answer to the packet DATA, or None (dropped: not a plain question)."""
        query = dns_question(data)
        if query is None:
            return None
        if query[3] != 1:
            return dns_response(query, DNS_RCODES["refused"])
        if query[2] not in DNS_TYPES:
            return dns_response(query)  # (no data: nothing but addresses is answered)
        try:
            rcode, addresses = self.ask(query[1], query[2])
        except Exception:  # noqa: BLE001 - one question's failure never ends the stub
            rcode, addresses = DNS_RCODES["servfail"], []
        return dns_response(query, DNS_RCODES["nxdomain"] if rcode is None else rcode, addresses)

    def answers(self, data, tcp=False):
        """[answer packets] to the packet DATA: a plain question for an address (A, AAAA of class IN) as packet() answers
        it; any other the launcher's FORWARD first (a session in the mode open), else packet()'s answer ([]: dropped)."""
        query = dns_question(data)
        plain = query is not None and query[3] == 1 and query[2] in DNS_TYPES
        if plain:
            try:
                rcode, addresses = self.ask(query[1], query[2])
            except Exception:  # noqa: BLE001 - one question's failure never ends the stub
                rcode, addresses = DNS_RCODES["servfail"], []
            if rcode is not None or self.forward is None:  # (None: the launcher forwards it as it came - a name no
                return [dns_response(query, DNS_RCODES["nxdomain"] if rcode is None else rcode, addresses)]  # pin holds)
        if self.forward is not None and len(data) >= 12:
            try:
                forwarded = self.forward(data, tcp)
            except Exception:  # noqa: BLE001 - the launcher's failure: answered here, as before
                forwarded = None
            if forwarded is not None:
                return [bytes(each) for each in forwarded]
            if plain:
                return [dns_response(query, DNS_RCODES["servfail"])]
        answer = self.packet(data)
        return [] if answer is None else [answer]

    def open(self):
        """Listen (UDP and TCP, each address family where the namespace has it); the number of sockets opened. Several
        families may fail (no IPv6); none is an OSError."""
        last = None
        for address in self.bind:
            for kind in (socket.SOCK_DGRAM, socket.SOCK_STREAM):
                try:
                    sock = socket.socket(socket.AF_INET6 if ":" in address else socket.AF_INET, kind)
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    if ":" in address:
                        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                    sock.bind((address, self.port))
                    if kind == socket.SOCK_STREAM:
                        sock.listen(16)
                    self.sockets.append(sock)
                except OSError as exc:
                    last = exc
                    with contextlib.suppress(OSError, UnboundLocalError):
                        sock.close()
        if not self.sockets:
            raise last or OSError("no socket")
        return len(self.sockets)

    def serve(self):
        for sock in self.sockets:
            threading.Thread(target=self.loop, args=(sock,), name="egress-dns", daemon=True).start()

    def loop(self, sock):
        while not self.stop.is_set():
            try:
                if sock.type == socket.SOCK_DGRAM:
                    data, peer = sock.recvfrom(4096)
                    self.held(self.reply_udp, sock, data, peer)
                else:
                    connection, _peer = sock.accept()
                    if not self.held(self.reply_tcp, connection):
                        connection.close()
            except OSError:
                return

    def held(self, reply, *arguments):
        """REPLY(*ARGUMENTS) in a thread of its own while fewer than DNS_INFLIGHT run; False: dropped."""
        if not self.slots.acquire(blocking=False):
            return False

        def run():
            try:
                reply(*arguments)
            finally:
                self.slots.release()
        try:
            threading.Thread(target=run, name="egress-dns-reply", daemon=True).start()
        except RuntimeError:  # (no thread to be had)
            self.slots.release()
            return False
        return True

    def reply_udp(self, sock, data, peer):
        for answer in self.answers(data)[:1]:  # (one datagram answers a datagram)
            with contextlib.suppress(OSError):
                sock.sendto(answer, peer)

    def reply_tcp(self, connection):
        with contextlib.closing(connection):
            connection.settimeout(DNS_WAIT + 5)
            with contextlib.suppress(OSError):
                while True:
                    head = connection.recv(2, socket.MSG_WAITALL)
                    if len(head) < 2:
                        return
                    data = connection.recv(struct.unpack("!H", head)[0], socket.MSG_WAITALL)
                    answers = self.answers(data, tcp=True)
                    if not answers:
                        return
                    for answer in answers:  # (a zone transfer: message by message)
                        connection.sendall(struct.pack("!H", len(answer)) + answer)

    def close(self):
        """Stop listening: shut down first, so that a thread waiting in accept() or recvfrom() returns - a socket only
        closed while a thread waits in it listens on (Linux) and takes the next connection to its port."""
        self.stop.set()
        close_listening(self.sockets)


# --- the TLS name check of a "session" server (sandbox-ai defaults mcp_tls_check, mcp set NAME --tls-check) ----------
#
# Pins are addresses, not names: a server that connects to an address pinned for one name and sends another name in its
# TLS ClientHello reaches whatever that address serves (a CDN). With the check on, every connection of the server that
# its table lets through (a pinned address: the filter chain, priority EGRESS_PRIORITY, has judged the original
# destination) is redirected by a nat rule (priority -100) to a relay in the egress-watch process of this connection, in
# the server's namespace. The relay reads the server's first bytes - the ClientHello's server name (SNI, the parser of
# runtime.py's proxy), a plain HTTP request's Host header - and asks the launcher whether the session allows that name
# (mcp_session_egress.Gate.check: the same names, the same questions, the same answers as a lookup of it). Only then it
# connects to the original destination and copies both ways: nothing is decrypted, no CA is in the server's container,
# the relay never reads past the first request. A connection that names another name, no name, or nothing within
# RELAY_HELLO_WAIT seconds is closed with a reset (the late ClientHello is judged whenever it comes, never waved
# through), and asked about like a new host. The relay's own connections carry EGRESS_RELAY_MARK: the nat rule skips
# them and the filter judges them like any other packet (the kill switch ends them; egress_rules(relay_mark=)).
# Fail closed: the rules are loaded only with the relay listening and listed back; a relay that ends leaves the
# redirect, which refuses every connection (nothing listens there).
EGRESS_NAT_TABLE = "sandbox_ai_mcp_tls"
EGRESS_RELAY_MARK = 0x5a17
RELAY_HELLO_WAIT = 10.0  # seconds a connection has to say what it speaks (a server that speaks first is asked by address)
RELAY_HELLO_LIMIT = 16384 + 5 + 16  # bytes of a ClientHello: one TLS record at most
RELAY_HTTP_LIMIT = 16384  # bytes of a request's head
RELAY_INFLIGHT = 128  # connections the relay holds at a time (more are closed unread)
RELAY_CONNECT = 15.0
RELAY_VERDICT_WAIT = 25.0  # seconds the launcher's verdict is waited for (it never waits for an answer of yours)
HTTP_METHOD = re.compile(rb"[A-Z]{3,10} ")
HTTP_VERSION = re.compile(rb"HTTP/1\.[01]")


def egress_relay_rules(port4, port6=None, mark=EGRESS_RELAY_MARK):
    """The nat table that sends every TCP connection of the namespace that its egress table let through to the relay
    (127.0.0.1:PORT4, ::1:PORT6), the relay's own (MARK) and loopback's excepted. Without a PORT6 an IPv6 connection
    is dropped: never passed unchecked."""
    lines = [f"table inet {EGRESS_NAT_TABLE} {{",
             " chain output { type nat hook output priority -100; policy accept;",
             '  oifname "lo" accept', f"  meta mark {int(mark):#x} accept",
             f"  meta nfproto ipv4 tcp dport != 0 redirect to :{int(port4)}"]
    lines.append(f"  meta nfproto ipv6 tcp dport != 0 redirect to :{int(port6)}" if port6 else
                 "  meta nfproto ipv6 meta l4proto tcp drop")
    return "\n".join([*lines, " }", "}", ""])


def egress_relay_problem(listing, port4):
    """None when LISTING (`nft list table inet EGRESS_NAT_TABLE`) shows the redirect to the relay in place, else what is
    missing."""
    if not isinstance(listing, str) or f"table inet {EGRESS_NAT_TABLE}" not in listing:
        return f"the TLS name check's rules (nft table inet {EGRESS_NAT_TABLE}) are not loaded"
    if not re.search(rf"redirect to :{int(port4)}\b", listing) or "hook output priority" not in listing:
        return "the TLS name check's redirect is not the one loaded"
    return None


def http_request_host(head):
    """The host name of the plain HTTP request whose head is HEAD (bytes up to its empty line), lower case without port
    or trailing dot; None for none, several Host headers, a folded header or a name that is no host name - and for a
    head that another parser could read differently (review 0.2.81 a): a line with a bare line feed, carriage return
    or NUL in it (a server that ends lines at a line feed alone reads a request, or a Host header, this split never
    saw), and a request line that is not "METHOD /path HTTP/1.x" (a target that names its own host - absolute form,
    CONNECT's - is what a server serves, whatever the Host header says: RFC 9112 3.2.2)."""
    lines = head.split(b"\r\n\r\n", 1)[0].split(b"\r\n")
    if any(b"\n" in line or b"\r" in line or b"\0" in line for line in lines):
        return None
    request, lines = lines[0].split(b" "), lines[1:]
    if len(request) != 3 or not HTTP_VERSION.fullmatch(request[2]) or not (
            request[1] == b"*" or request[1].startswith(b"/") and not request[1].startswith(b"//")):
        return None
    hosts = []
    for line in lines:
        if line[:1] in (b" ", b"\t"):
            return None  # (obsolete line folding: parsers differ on what it continues)
        name, colon, value = line.partition(b":")
        if colon and name.strip().lower() == b"host":
            if name != name.strip():
                return None
            hosts.append(value.strip())
    if len(hosts) != 1:
        return None
    value = hosts[0].decode("ascii", "replace")
    if value.startswith("["):
        return None  # (an IPv6 literal names no host)
    host = value.rsplit(":", 1)[0] if value.count(":") == 1 else value
    host = host.rstrip(".").lower()
    return host if re.fullmatch(r"[a-z0-9_](?:[a-z0-9_.-]{0,251}[a-z0-9_])?", host) else None


def proxy_parser():
    """The runtime.py beside this file, loaded for its ClientHello parser (client_hello_sni) and the original destination
    of a redirected connection (original_destination): the ones the agent's connection proxy has."""
    spec = importlib.util.spec_from_file_location("sandbox_ai_runtime_for_tls_check",
                                                  Path(__file__).resolve().with_name("runtime.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("sandbox_ai_runtime_for_tls_check", module)
    exec(part_code(spec.origin), module.__dict__)  # (in the container from its source alone)
    return module


class TlsRelay:
    """The relay of the TLS name check: DECIDE(address, port, kind, name) -> bool, asked (the watch's launcher) for each
    redirected connection, first by address alone (kind "address": an address you released passes unread, as a server
    that speaks first needs), then with what the connection says it is for - kind "tls" (NAME its SNI), "http" (NAME its
    Host), "other" (no name: not TLS, not HTTP, a ClientHello without a name, or silence) - and a False closes it.
    PARSER: the module with client_hello_sni and original_destination; CONNECT(address, port, family) the way to the
    destination (marked sockets: tests give their own)."""

    def __init__(self, decide, parser=None, connect=None, bind=("127.0.0.1", "::1"), port=0, mark=EGRESS_RELAY_MARK,
                 hello_wait=RELAY_HELLO_WAIT, limit=RELAY_INFLIGHT):
        self.decide, self.parser, self.mark = decide, parser, mark
        self.connect, self.bind, self.port, self.hello_wait = connect or self.connected, bind, port, hello_wait
        self.slots = threading.BoundedSemaphore(limit)
        self.sockets, self.ports, self.stop = [], {}, threading.Event()

    def open(self):
        """Listen on each address of BIND (the first one's port, then the others on the same where free); {4: port,
        6: port or absent}. OSError when not even IPv4 listens."""
        self.parser = self.parser or proxy_parser()
        for address in self.bind:
            version = 6 if ":" in address else 4
            try:
                sock = socket.socket(socket.AF_INET6 if version == 6 else socket.AF_INET, socket.SOCK_STREAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                if version == 6:
                    sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                sock.bind((address, self.ports.get(4, self.port) if version == 6 else self.port))
                sock.listen(64)
            except OSError:
                with contextlib.suppress(OSError, UnboundLocalError):
                    sock.close()
                if version == 4:
                    self.close()
                    raise
                continue
            self.sockets.append(sock)
            self.ports[version] = sock.getsockname()[1]
        return dict(self.ports)

    def serve(self):
        for sock in self.sockets:
            threading.Thread(target=self.accept, args=(sock,), name="egress-tls-relay", daemon=True).start()

    def accept(self, server):
        while not self.stop.is_set():
            try:
                conn, _ = server.accept()
            except OSError:
                if accepting_ended(server):
                    return
                time.sleep(ACCEPT_PAUSE)
                continue
            if not self.slots.acquire(blocking=False):
                self.refuse(conn)
                continue
            try:
                threading.Thread(target=self.run, args=(conn,), name="egress-tls-conn", daemon=True).start()
            except RuntimeError:
                self.slots.release()
                self.refuse(conn)

    def run(self, conn):
        try:
            self.handle(conn)
        except Exception:  # noqa: BLE001 - whatever goes wrong, the connection is closed, never passed on unchecked
            self.refuse(conn)
        finally:
            self.slots.release()

    @staticmethod
    def refuse(conn):
        """CONN closed with a reset: the server's connect succeeded (the redirect), its first read fails at once."""
        with contextlib.suppress(OSError):
            conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        with contextlib.suppress(OSError):
            conn.close()

    def classify(self, data):
        """(kind, name) of what the first bytes DATA say, ("more", None) while they are only the start of something."""
        if data[0] == 0x16:
            kind, name = self.parser.client_hello_sni(data)
            return ("more", None) if kind == "partial" else ("tls", name) if kind == "tls" else ("other", None)
        if HTTP_METHOD.match(data):
            if b"\r\n\r\n" in data:
                return "http", http_request_host(data)
            return ("other", None) if len(data) >= RELAY_HTTP_LIMIT else ("more", None)
        if len(data) < 12 and any(method.startswith(data) or data.startswith(method)
                                  for method in (b"GET ", b"HEAD ", b"POST ", b"PUT ", b"DELETE ", b"OPTIONS ",
                                                 b"PATCH ", b"CONNECT ", b"TRACE ")):
            return "more", None
        return "other", None

    def first_bytes(self, conn):
        """(kind, name, data) of the connection's first bytes, waited for hello_wait seconds from the first look; what
        came by then judged as it is: a client that sends its ClientHello late is judged when it does."""
        deadline, data = time.monotonic() + self.hello_wait, b""
        waiting = select.poll()
        waiting.register(conn, select.POLLIN)
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return "other", None, data
            if not waiting.poll(min(1000, max(10, int(left * 1000)))):
                continue
            chunk = conn.recv(16384)
            if not chunk:
                return "closed", None, data
            data += chunk
            kind, name = self.classify(data)
            if kind != "more":
                return kind, name, data
            if len(data) >= RELAY_HELLO_LIMIT:
                return "other", None, data

    def handle(self, conn):
        address, port = self.parser.original_destination(conn)
        if (address, port) == conn.getsockname()[:2]:
            # Not redirected: the server connected to the relay's own port (loopback never is). Nothing to ask about,
            # and nothing to connect to - the relay itself, a loop of its own connections (review 0.2.81 a).
            self.refuse(conn)
            return
        if not self.decide(address, port, "address", None):
            kind, name, data = self.first_bytes(conn)
            if kind == "closed" or not self.decide(address, port, kind, name):
                self.refuse(conn)
                return
        else:
            data = b""
        upstream = self.connect(address, port, socket.AF_INET6 if ":" in address else socket.AF_INET)
        try:
            if data:
                upstream.sendall(data)
        except OSError:
            with contextlib.suppress(OSError):
                upstream.close()
            raise
        upstream.settimeout(None)
        splice(conn, upstream)

    def connected(self, address, port, family):
        sock = socket.socket(family, socket.SOCK_STREAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_MARK, self.mark)
            sock.settimeout(RELAY_CONNECT)
            sock.connect((address, port))
        except OSError:
            sock.close()
            raise
        return sock

    def close(self):
        self.stop.set()
        close_listening(self.sockets)  # (see DnsStub.close)


def open_relay(relay, converse, run):
    """The TLS name check's relay listening in this namespace with its nat rules loaded and listed back (the ports it
    got in them), or None: the launcher then starts no server (fail closed). RELAY: one made (tests)."""
    relay = relay or TlsRelay(lambda address, port, kind, name: converse(address=address, port=port, kind=kind, name=name))
    try:
        ports = relay.open()
        done = run(["nft", "-f", "-"], egress_relay_rules(ports[4], ports.get(6)))
        if done.returncode != 0:
            raise OSError((done.stderr or "nft refused the rules").strip()[-300:])
        listing = run(["nft", "list", "table", "inet", EGRESS_NAT_TABLE])
        if listing.returncode != 0 or egress_relay_problem(listing.stdout, ports[4]) is not None:
            raise OSError("the redirect to the relay is not in place")
        relay.serve()
    except (OSError, ValueError, ImportError, SyntaxError):
        relay.close()
        return None
    return relay


def egress_watch_command(stdin, out, run=None, every=1.0, receive=None, dns=False, stub_port=53, tls=False, relay=None,
                         dns_local=False):
    """`vpn_runtime.py egress-watch`, run in an MCP server's network namespace with CAP_NET_ADMIN there (the launcher's
    side: mcp_egress.Watch) for as long as STDIN stays open: first {"watching": true}; then every EVERY seconds each
    destination its egress rules refused that is new, {"refused": [address, protocol, port]}; a line {"release": {...}}
    on STDIN (egress_release_rules) opens what it names, answered {"released": ...} or {"problem": ...} - with the
    request's "id" where it has one (a number). RECEIVE(seconds)
    (tests): the lines that came within that time, None once STDIN ended. TLS (the check of server names, TlsRelay):
    the relay listens in this namespace, its nat rules are loaded and listed back, and {"watching": true, "tls": true}
    says so; each connection it holds asks {"check": N, "address", "port", "kind", "name"} and waits for {"answer": N,
    "allow": true} (no answer within RELAY_VERDICT_WAIT: closed). RELAY (tests): the relay to use. DNS_LOCAL (behind
    a VPN, where the table redirects the lookups to 127.0.0.1:53 and Tor's DNS front has 127.0.53.1:53): the stub
    listens on 127.0.0.1 alone. Returns 0."""
    run = run or (lambda command, data=None: subprocess.run(command, input=data, capture_output=True, text=True,
                                                            timeout=30))
    if receive is None:
        fd, pending = stdin.fileno(), [b""]

        def receive(seconds):
            if not select.select([fd], [], [], seconds)[0]:
                return []
            data = os.read(fd, 65536)
            if not data:
                return None
            *lines, pending[0] = (pending[0] + data).split(b"\n")
            return [line.decode("utf-8", "replace") for line in lines]

    def listed():
        documents = []
        for name in EGRESS_REFUSED_SETS:
            done = run(["nft", "-j", "list", "set", "inet", EGRESS_TABLE, name])
            if done.returncode == 0:
                with contextlib.suppress(ValueError, RecursionError):
                    documents.append(json.loads(done.stdout))
        return egress_refused_elements(documents)

    speaking = threading.Lock()

    def say(**fields):
        with speaking:
            out.write(json.dumps(fields) + "\n")
            out.flush()
    waiting, numbers = {}, [0]

    def ask(name, qtype):
        """The launcher's answer to a question for an address: (rcode, [addresses]); SERVFAIL when none comes."""
        with speaking:
            numbers[0] += 1
            number = numbers[0]
            waiting[number] = slot = {"event": threading.Event(), "answer": None}
        say(query=number, name=name, type=qtype)
        slot["event"].wait(DNS_WAIT)
        with speaking:
            waiting.pop(number, None)
        found = slot["answer"]
        if not isinstance(found, dict):
            return DNS_RCODES["servfail"], []
        if found.get("forward") is True:  # (a name the mode open forwards as it came: DnsStub.answers)
            return None, []
        addresses = [a for a in found.get("addresses") or [] if isinstance(a, str)]
        rcode = found.get("rcode")
        return (rcode if isinstance(rcode, int) and 0 <= rcode < 16 else DNS_RCODES["servfail"]), addresses

    def forward(packet, tcp):
        """The launcher's answer to any other query (DnsStub.answers): [answer packets] as its nameservers gave them (a
        session in the mode open), None: answered by the stub as before (any other session, no answer in time)."""
        with speaking:
            numbers[0] += 1
            number = numbers[0]
            waiting[number] = slot = {"event": threading.Event(), "answer": None}
        say(query=number, packet=base64.b64encode(bytes(packet)).decode("ascii"), tcp=bool(tcp))
        slot["event"].wait(DNS_WAIT)
        with speaking:
            waiting.pop(number, None)
        found = slot["answer"]
        packets = found.get("packets") if isinstance(found, dict) else None
        if not isinstance(packets, list):
            return None
        try:
            return [base64.b64decode(each, validate=True) for each in packets if isinstance(each, str)][:DNS_FORWARDED]
        except ValueError:
            return None
    def converse(**fields):
        """The launcher's answer to a question of the relay (a "check" line): True only when it says allow."""
        with speaking:
            numbers[0] += 1
            number = numbers[0]
            waiting[number] = slot = {"event": threading.Event(), "answer": None}
        say(check=number, **fields)
        slot["event"].wait(RELAY_VERDICT_WAIT)
        with speaking:
            waiting.pop(number, None)
        return isinstance(slot["answer"], dict) and slot["answer"].get("allow") is True
    seen = set()
    stub = None
    if dns:
        stub = DnsStub(ask, port=stub_port, **({"bind": ("127.0.0.1",)} if dns_local else {}), forward=forward)
        try:
            stub.open()
            stub.serve()
        except OSError:
            stub.close()
            stub = None
    relaying = None
    if tls:
        relaying = open_relay(relay, converse, run)
    say(watching=True, **({"dns": stub is not None} if dns else {}), **({"tls": relaying is not None} if tls else {}))
    try:
        return watch_loop(listed, receive, every, seen, say, run, waiting, speaking)
    finally:
        if stub is not None:
            stub.close()
        if relaying is not None:
            relaying.close()


def watch_loop(listed, receive, every, seen, say, run, waiting, speaking):
    """The loop of egress_watch_command: what the rules refused, the releases, the launcher's answers to the stub."""
    while True:
        for element in sorted(listed() - seen):
            seen.add(element)
            say(refused=list(element))
        lines = receive(every)
        if lines is None:
            for element in sorted(listed() - seen):  # (what was refused just before the connection ended)
                say(refused=list(element))
            return 0
        for line in lines:
            if not line.strip():
                continue
            ident = {}  # (a request's "id", repeated in its answer: the launcher takes no late answer for the next's)
            try:
                request = json.loads(line)
                if isinstance(request, dict) and isinstance(request.get("id"), int) and \
                        not isinstance(request["id"], bool):
                    ident = {"id": request["id"]}
                if isinstance(request, dict) and "answer" in request:  # (to a question of the DNS stub)
                    with speaking:
                        slot = waiting.get(request["answer"])
                    if slot is not None:
                        slot["answer"] = request
                        slot["event"].set()
                    continue
                if isinstance(request, dict) and "flush" in request:  # (the kill switch: mcp_egress.Watch.apply_cut)
                    done = run(["nft", "-f", "-"], egress_flush_rules(request["flush"]))
                    if done.returncode != 0:
                        raise ValueError(f"nft refused the flush: {(done.stderr or '').strip()[-300:]}")
                    seen.clear()  # (the sets are empty: the next refusal of a destination is said, and judged, anew)
                    say(flushed=request["flush"], **ident)
                    continue
                calls = egress_calls(egress_release_rules(request.get("release") if isinstance(request, dict) else None))
                for number, call in enumerate(calls):  # (one after the other: each of bounded size)
                    done = run(["nft", "-f", "-"], call)
                    if done.returncode != 0:
                        where = f" (call {number + 1} of {len(calls)}, {len(call.encode())} bytes; the calls before it " \
                            "are open)" if len(calls) > 1 else ""
                        raise ValueError(f"nft refused the release{where}: {(done.stderr or '').strip()[-300:]}")
                say(released=request["release"], **ident)
            except (ValueError, TypeError, KeyError, RecursionError) as exc:
                say(problem=str(exc)[:500], **ident)
