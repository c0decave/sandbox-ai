"""A small interpreter of the nftables tables sandbox-ai writes (agent_sandbox.firewall_rules, runtime.runtime_rules,
cut_rules, mode_rules): the verdict of the output hook for one packet, so that a test can say "this ruleset denies
that packet" without a kernel (no namespace, no CAP_NET_ADMIN needed).

It reads only the rule forms sandbox-ai generates and REFUSES every other (NotImplementedError): a new kind of rule
must be taught here, which is the point - a test that guards the default deny must understand every rule it judges.

    table = Ruleset(firewall_rules(...) + runtime_rules(state) + ...)    # text with `add rule` lines too
    table.verdict(Packet(dst="192.0.2.1", proto="udp", dport=53))        # "accept" or "drop"

The allow-lists are in named sets (`set NAME { type ipv4_addr; flags interval; }`, filled by `add element`, changed by
`delete element` and `flush set`; a rule looks one up with `ip daddr @NAME` or a concatenation `ip daddr . meta l4proto .
th dport @NAME`): a lookup whose key does not have the set's types is refused as nft refuses it.

The hook order is the kernel's: base chains of one hook by priority (the connection proxy's NAT chain at -100 first,
then the filter chain at 0), a chain's policy when no rule ends the packet. A packet the NAT chain redirects is
judged afterwards as the kernel judges it: its destination is the proxy's loopback port, `ct status dnat`, and its
output interface is still the one it was routed to. Standard library only."""
import bisect
import ipaddress
import re
from dataclasses import dataclass, field


@dataclass
class Packet:
    dst: str
    proto: str = "tcp"              # tcp, udp, icmp, icmpv6, sctp, gre, or any other name / number as text
    dport: int = 0
    sport: int = 40000
    oif: str = "eth0"               # "lo" for the sandbox's own loopback
    iif: str = "eth0"               # (a packet that comes in: the prerouting hook)
    state: str = "new"              # "new", "established", "related"
    uid: int = 0                    # the agent's: the sandbox's root
    gid: int = 0
    mark: int = 0
    icmpv6_type: str = ""
    hoplimit: int = 64
    tcp_rst: bool = False
    tcp_flags: set = None           # {"syn", "ack", "rst", "fin", ...}; None: not said (a `tcp flags` match is TCP_RST)
    dnat: bool = False
    original: tuple = None          # (address, port) before a redirect: ct original
    raw: bool = False               # sent by a raw socket (bound to no address: `socket wildcard 1`)
    log: list = field(default_factory=list)

    @property
    def version(self):
        return ipaddress.ip_address(self.dst).version


class Ruleset:
    """The tables of TEXT: `table inet NAME { ... }` blocks and `add rule`/`flush chain`/`add chain` commands."""

    def __init__(self, text):
        self.chains, self.hooks, self.policy = {}, {}, {}
        # The dynamic sets the table declares (`set NAME { type A . B; ... }`): NAME -> its key types; what the rules
        # `add @NAME { KEY }` put into them (the elements, in the order they came) - state that outlives a packet,
        # as in the kernel. denied(NAME) is what `nft -j list set` shows of one.
        self.set_types, self.sets = {}, {}
        # The named sets of allow-lists: NAME -> set of elements (an address or network as text; a concatenation as the
        # tuple of its parts), kept as the kernel keeps them across the commands of a script.
        self.members, self.intervals = {}, set()
        self.ranges = {}  # an interval set's elements as sorted (first address, last address) numbers, for lookups
        self.parse(text)

    # --- parsing ------------------------------------------------------------------------------------------------

    def parse(self, text):
        chain = None
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            declared = re.match(r"set (\w+) \{ type ([\w. ]+?);( flags interval;)?", line)
            if declared:
                if declared[3]:
                    self.intervals.add(declared[1])
                    self.ranges.setdefault(declared[1], [])
                self.set_types[declared[1]] = tuple(word for word in declared[2].split() if word != ".")
                self.sets.setdefault(declared[1], [])
                self.members.setdefault(declared[1], set())
                continue
            element = re.match(r"(add|delete|create) element inet \w+ (\w+) \{ (.*) \}$", line)
            if element:
                self.change_elements(element[1], element[2], element[3])
                continue
            flushed = re.match(r"flush set inet \w+ (\w+)$", line)
            if flushed:
                if flushed[1] not in self.members:
                    raise ValueError(f"nft: set {flushed[1]!r} is not declared")
                self.members[flushed[1]] = set()
                if flushed[1] in self.ranges:
                    self.ranges[flushed[1]] = []
                continue
            if line.startswith("table ") or line.startswith("set ") or line == "}":
                chain = None if line == "}" or line.startswith("table ") else chain
                continue
            header = re.match(r"chain (\w+) \{(.*)$", line)
            if header:
                chain = header[1]
                self.chains.setdefault(chain, [])
                rest = header[2].strip()
                hook = re.match(r"type (\w+) hook (\w+) priority (-?\d+); policy (\w+);", rest)
                if hook:
                    self.hooks[chain] = (hook[1], hook[2], int(hook[3]))
                    self.policy[chain] = hook[4]
                if rest.endswith("}"):  # (an empty chain on one line)
                    chain = None
                continue
            if line.startswith("flush chain "):
                self.chains[line.split()[-1]] = []
                continue
            if line.startswith("add chain "):
                self.chains.setdefault(line.split()[-1], [])
                continue
            added = re.match(r"add rule inet \w+ (\w+) (.*)$", line)
            if added:
                self.chains.setdefault(added[1], []).append(tokens(added[2]))
                continue
            if chain is not None:
                self.chains[chain].append(tokens(line))
                continue
            raise NotImplementedError(f"nft line not understood: {line!r}")

    def change_elements(self, verb, name, text):
        """`add element` / `delete element` of the elements in TEXT (separated by commas), checked as nft checks them: the
        set is declared, a concatenation has the parts of the set's type, an interval set takes no overlapping
        elements and never one it does not hold is taken back."""
        if name not in self.members:
            raise ValueError(f"nft: set {name!r} is not declared")
        types = self.set_types[name]
        for raw in text.split(","):
            # (an element's own timeout - the probe sets, runtime.probe_script - is kept by the kernel; never expired here)
            raw = re.sub(r"\s+timeout\s+[0-9]+[smhd]?\s*$", "", raw)
            parts = [part.strip() for part in raw.split(" . ")]
            if len(parts) != len(types):
                raise ValueError(f"nft: element {raw.strip()!r} does not fit the set {name!r} of {list(types)}")
            key = []
            for part, kind in zip(parts, types):
                if kind in ("ipv4_addr", "ipv6_addr"):
                    version = int(kind[3])
                    net = ipaddress.ip_network(part, strict=False)
                    if net.version != version or (net.prefixlen != net.max_prefixlen and "/" not in part):
                        raise ValueError(f"nft: element {part!r} is no {kind}")
                    key.append(net)
                else:
                    key.append(int(part))  # (a protocol or a port by its number: no /etc/protocols in the images)
            key = tuple(key)
            span = (int(key[0].network_address), int(key[0].broadcast_address)) if name in self.ranges else None
            if verb == "delete":
                if key not in self.members[name]:
                    raise ValueError(f"nft: Error: Could not process rule: No such file or directory: {raw.strip()}")
                self.members[name].discard(key)
                if span:
                    self.ranges[name].remove(span)
                continue
            if span and key not in self.members[name]:
                found, at = self.ranges[name], bisect.bisect_left(self.ranges[name], span)
                for other in found[max(at - 1, 0):at + 1]:
                    if other[0] <= span[1] and span[0] <= other[1]:
                        raise ValueError(f"nft: Error: conflicting intervals specified: {raw.strip()}")
                found.insert(at, span)
            self.members[name].add(key)

    def interval(self, name):
        return name in self.intervals

    # --- evaluation ---------------------------------------------------------------------------------------------

    def verdict(self, packet, hook="output", detail=False):
        """"accept" or "drop" (a reject is a drop; DETAIL: "reject" for what is answered, "unreachable" for an ICMP host
        unreachable): the hook's verdict."""
        for name in sorted((n for n, h in self.hooks.items() if h[1] == hook), key=lambda n: self.hooks[n][2]):
            result = self.run(name, packet)
            if result in ("drop", "reject", "unreachable") or (result is None and self.policy[name] == "drop"):
                return result if detail and result else "drop"
        return "accept"  # (a redirect or an accept ends one chain, the next hook's chain still judges the packet)

    def run(self, name, packet):
        """The verdict of chain NAME: "accept", "drop", "reject", "return" or None (fell off the end)."""
        for rule in self.chains[name]:
            result = self.rule(rule, packet)
            if result is None:
                continue
            if result[0] == "jump":
                inner = self.run(result[1], packet)
                if inner in ("accept", "drop", "reject", "unreachable"):
                    return inner
                continue
            if result[0] == "return":
                return "return"
            return result[0]
        return None

    def rule(self, words, packet):
        """The verdict of one rule for PACKET: None when its matches do not hold, else (verdict[, argument])."""
        at = 0
        while at < len(words):
            word = words[at]
            kind = MATCHES.get(word)
            if word in ("accept", "drop", "return"):
                return (word,)
            if word == "reject":
                return ("unreachable",) if "host-unreachable" in words[at:] else ("reject",)
            if word == "jump":
                return ("jump", words[at + 1])
            if word == "redirect":
                packet.dnat, packet.original = True, packet.original or (packet.dst, packet.dport)
                packet.dst = "127.0.0.1" if packet.version == 4 else "::1"
                packet.dport = int(words[at + 2].lstrip(":"))
                return ("accept",)
            if word != "add" and self.is_lookup(words, at):
                held, at = self.lookup(words, at, packet)
                if not held:
                    return None
                continue
            if word == "add":  # `add @denied4 { KEY }`: the destination goes into a set the supervisor reads; no verdict
                self.add_to_set(words, at, packet)
                return None
            if kind is None:
                raise NotImplementedError(f"nft match not understood: {' '.join(words[at:at + 4])!r}")
            held, at = kind(self, words, at, packet)
            if not held:
                return None
        return None  # (matched, and nothing to decide)


    def is_lookup(self, words, at):
        """The words from AT are a lookup in a named set: a key (expressions joined by ".") then `@NAME`."""
        for end in range(at, len(words)):
            if words[end].startswith("@"):
                return end > at
            if words[end] not in KEY_WORDS:
                return False
        return False

    def lookup(self, words, at, packet):
        """(whether the key of the concatenation at WORDS[at] is in the set that follows it, next index): the key's parts
        must have the types of the set, as nft checks when it loads the rule."""
        key, kinds, nxt, other = [], [], at, False
        typed = transport_known(words[:at])
        while True:
            try:
                kind, value, nxt = key_expression(words, nxt, packet, typed)
            except OtherFamily:
                other = True  # (the rule does not match: the rest of the key is read for its types all the same)
                original = words[nxt] == "ct"
                kind, value, nxt = (f"ipv{4 if words[nxt + (2 if original else 0)] == 'ip' else 6}_addr", None,
                                    nxt + (4 if original else 2))
            key.append(value)
            kinds.append(kind)
            if words[nxt] != ".":
                break
            nxt += 1
        if other:
            self.member(words[nxt][1:], [part or "0" for part in key], kinds, check=True)
            return False, nxt + 1
        return self.member(words[nxt][1:], key, kinds), nxt + 1

    def member(self, name, key, kinds, check=False):
        """Whether KEY (parts of the types KINDS) is an element of the set NAME (a network holds its addresses)."""
        if name not in self.set_types:
            raise ValueError(f"nft: set {name!r} is not declared")
        if INVALID_TYPE in kinds:
            known = kinds[:kinds.index(INVALID_TYPE)]
            raise ValueError("nft: Error: datatype mismatch: expected concatenation of "
                             f"({', '.join(TYPE_NAMES[kind] for kind in self.set_types[name])}), expression has type "
                             f"concatenation of ({', '.join(TYPE_NAMES[kind] for kind in known)})")
        if tuple(kinds) != self.set_types[name]:
            raise ValueError(f"nft: the key {kinds} does not fit the set {name!r} of {list(self.set_types[name])}")
        if check:
            return False
        if name in self.ranges:  # (one address in the intervals: the last that starts at or before it)
            found, number = self.ranges[name], int(ipaddress.ip_address(key[0]))
            at = bisect.bisect_right(found, (number, 1 << 129)) - 1
            return at >= 0 and found[at][0] <= number <= found[at][1]
        exact = tuple(ipaddress.ip_network(part) if kind in ("ipv4_addr", "ipv6_addr") else
                      int(PROTOCOL_NUMBERS.get(part, part)) if kind == "inet_proto" else int(part)
                      for kind, part in zip(kinds, key))
        return exact in self.members[name]

    def add_to_set(self, words, at, packet):
        """`add @NAME { KEY }`: KEY (expressions joined by ".") evaluated for PACKET, into the set NAME - which must be
        declared, and its key must have the declared types (nft refuses a rule that does not: the firewall would not
        load)."""
        name = words[at + 1]
        if not name.startswith("@") or words[at + 2] != "{" or words[-1] != "}":
            raise NotImplementedError(f"nft statement not understood: {' '.join(words[at:at + 5])!r}")
        name = name[1:]
        if name not in self.set_types:
            raise ValueError(f"nft: set {name!r} is not declared")
        key, kinds, nxt = [], [], at + 3
        typed = transport_known(words[:at])
        while words[nxt] != "}":
            kind, value, nxt = key_expression(words, nxt, packet, typed)
            key.append(value)
            kinds.append(kind)
            if words[nxt] == ".":
                nxt += 1
        if INVALID_TYPE in kinds:
            # nft: a ct key of a port (proto-dst, proto-src) has no datatype until an earlier match of the rule fixed the
            # transport protocol (`meta l4proto tcp`); inside a concatenation it is then not an inet_service, and the
            # whole ruleset fails to load (CI of 0.2.81: "datatype mismatch ... expression has type concatenation of").
            known = kinds[:kinds.index(INVALID_TYPE)]
            raise ValueError("nft: Error: datatype mismatch: expected concatenation of "
                             f"({', '.join(TYPE_NAMES[kind] for kind in self.set_types[name])}), expression has type "
                             f"concatenation of ({', '.join(TYPE_NAMES[kind] for kind in known)})")
        if tuple(kinds) != self.set_types[name]:
            raise ValueError(f"nft: the key {kinds} does not fit the set {name!r} of {list(self.set_types[name])}")
        if tuple(key) not in self.sets[name]:
            self.sets[name].append(tuple(key))

    def denied(self, name):
        """What `nft -j list set inet agent_sandbox NAME` prints of the set (what runtime.poll_denied reads): the
        protocol by its number, as the images' nft lists it - they carry no /etc/protocols (CI of 0.2.81:
        '"protocol": 6')."""
        return {"nftables": [{"metainfo": {}}, {"set": {"name": name, "table": "agent_sandbox", "family": "inet",
                                                        "elem": [{"concat": [PROTOCOL_NUMBERS.get(part, part)
                                                                             if kind == "inet_proto" else part
                                                                             for part, kind in zip(key, self.set_types[name])]}
                                                                 for key in self.sets[name]]}}]}


INVALID_TYPE = "invalid_type"
KEY_WORDS = {"ip", "ip6", "daddr", "meta", "l4proto", "th", "dport", "ct", "original", "proto-dst", "."}
PROTOCOL_NUMBERS = {"icmp": 1, "ipip": 4, "tcp": 6, "udp": 17, "dccp": 33, "gre": 47, "esp": 50, "ah": 51, "ospf": 89,
                    "icmpv6": 58, "ipv6-icmp": 58, "sctp": 132, "udplite": 136}
TYPE_NAMES = {"ipv4_addr": "IPv4 address", "ipv6_addr": "IPv6 address", "inet_proto": "Internet protocol",
              "inet_service": "internet network service"}
# The transport protocols nft knows the ports of (its protocol descriptions with a port field): after a rule matched
# ONE of them (`meta l4proto tcp`, `ip protocol tcp`, `ip6 nexthdr tcp`: a match of equality with one value, not a set
# and not "!="), a ct key of a port has the type inet_service in the rest of that rule.
PORT_PROTOCOLS = {"tcp", "udp", "udplite", "sctp", "dccp", "6", "17", "136", "132", "33"}


def transport_known(before):
    """Whether the words BEFORE a statement of one rule (WORDS up to it) matched a single transport protocol with ports."""
    for at in range(len(before) - 2):
        if before[at:at + 2] in (["meta", "l4proto"], ["ip", "protocol"], ["ip6", "nexthdr"]) \
                and before[at + 2] in PORT_PROTOCOLS:
            return True
    return False


class OtherFamily(ValueError):
    """A key of one address family looked at in a packet of the other: a lookup does not match it (nft adds the
    family as a condition of the rule), a set key of it is an error."""


def key_expression(words, at, packet, typed=True):
    """(type, value, next index) of the key expression at WORDS[at] of a set element: the packet's destination and
    protocol and port as they are NOW (`ip daddr`, `th dport`: after a redirect those of the proxy), or those of the
    connection before it (`ct original ...`)."""
    original = words[at] == "ct" and words[at + 1] == "original"
    expression = words[at + 2:at + 4] if original else words[at:at + 2]
    address, port = (packet.original or (packet.dst, packet.dport)) if original else (packet.dst, packet.dport)
    if expression == ["ip", "daddr"] or expression == ["ip6", "daddr"]:
        version = 4 if expression[0] == "ip" else 6
        if ipaddress.ip_address(address).version != version:
            raise OtherFamily(f"nft: {' '.join(expression)} of an IPv{ipaddress.ip_address(address).version} packet")
        return f"ipv{version}_addr", address, at + (4 if original else 2)
    if expression == ["meta", "l4proto"] and not original:
        return "inet_proto", packet.proto, at + 2
    if expression == ["th", "dport"] and not original:
        return "inet_service", packet.dport, at + 2
    if original and words[at + 2] in ("proto-dst", "proto-src"):
        return ("inet_service" if typed else INVALID_TYPE), port if words[at + 2] == "proto-dst" else packet.sport, at + 3
    if words[at] == "ct" and words[at + 1] in ("proto-dst", "proto-src"):
        return ("inet_service" if typed else INVALID_TYPE), \
            packet.dport if words[at + 1] == "proto-dst" else packet.sport, at + 2
    raise NotImplementedError(f"nft set key not understood: {' '.join(words[at:at + 4])!r}")


def tokens(line):
    """The words of RULE LINE: braces and commas as words of their own, quotes kept."""
    return re.findall(r'"[^"]*"|[{},]|[^\s{},]+', line)


def braces(words, at):
    """([items], next index) of the `{ a, b }` at WORDS[at], or ([word], at + 1) of a plain word."""
    if words[at] != "{":
        return [words[at]], at + 1
    items, at = [], at + 1
    while words[at] != "}":
        if words[at] != ",":
            items.append(words[at])
        at += 1
    return items, at + 1


def net_in(address, spec):
    ip = ipaddress.ip_address(address)
    net = ipaddress.ip_network(spec, strict=False)
    return ip.version == net.version and ip in net


def number(text, base=0):
    return int(text, base) if not isinstance(text, int) else text


def m_meta(self, words, at, p):
    what = words[at + 1]
    if what == "mark":
        if words[at + 2] == "and":  # meta mark and MASK == VALUE
            return (p.mark & number(words[at + 3])) == number(words[at + 5]), at + 6
        negate = words[at + 2] in ("!=", "ne")
        values, nxt = braces(words, at + 3 if negate else at + 2)
        found = p.mark in {number(v) for v in values}
        return found != negate, nxt
    if what in ("skuid", "skgid"):
        own = p.uid if what == "skuid" else p.gid
        negate = words[at + 2] in ("!=", "ne")
        values, nxt = braces(words, at + 3 if negate else at + 2)
        return (own in {int(v) for v in values}) != negate, nxt
    if what == "nfproto":
        return {"ipv4": 4, "ipv6": 6}[words[at + 2]] == p.version, at + 3
    if what == "l4proto":
        values, nxt = braces(words, at + 2)
        numbers = {"1": "icmp", "6": "tcp", "17": "udp", "58": "icmpv6", "132": "sctp"}
        values = {numbers.get(v, v) for v in values}
        return p.proto in values or (p.proto == "icmpv6" and "ipv6-icmp" in values), nxt
    raise NotImplementedError(f"meta {what}")


def m_ifname(self, words, at, p):
    negate = words[at + 1] == "!="
    name = words[at + 2 if negate else at + 1].strip('"')
    return ((p.oif if words[at] == "oifname" else p.iif) == name) != negate, at + (3 if negate else 2)


TCP_FLAGS = {"fin": 0x01, "syn": 0x02, "rst": 0x04, "psh": 0x08, "ack": 0x10, "urg": 0x20, "ecn": 0x40, "cwr": 0x80}


def flag_value(words):
    """The flags WORDS name (`rst`, `( fin | syn )`, `0x14`) as a number."""
    value = 0
    for word in words:
        word = word.strip("()")
        if word in ("", "|"):
            continue
        value |= TCP_FLAGS[word] if word in TCP_FLAGS else int(word, 0)
    return value


def m_tcp_flags(p, words, at):
    """`tcp flags & MASK == VALUE` (a match) or `tcp flags set VALUE` (a statement: the rule's last words)."""
    value = sum(TCP_FLAGS[name] for name in p.tcp_flags or ())
    if words[at + 2] == "set":
        if p.proto == "tcp":
            new = flag_value(words[at + 3:])
            p.tcp_flags = {name for name, bit in TCP_FLAGS.items() if new & bit}
        return True, len(words)
    if words[at + 2] != "&":
        raise NotImplementedError(f"tcp flags {words[at + 2]}")
    end = next(n for n in range(at + 3, len(words)) if words[n] in ("==", "!="))
    mask = flag_value(words[at + 3:end])
    wanted = words[end + 1:end + 2]
    nxt = end + 2
    while nxt + 1 < len(words) and words[nxt] == "|":  # (a value of several flags: rst | ack)
        wanted += words[nxt + 1:nxt + 2]
        nxt += 2
    if p.tcp_flags is None:  # (a packet that names no flags: only TCP_RST says anything, as before flags were known)
        return p.proto == "tcp" and p.tcp_rst, nxt
    held = (value & mask) == flag_value(wanted)
    return p.proto == "tcp" and held == (words[end] == "=="), nxt


def m_ct(self, words, at, p):
    what = words[at + 1]
    if what == "state":
        states, nxt = [words[at + 2]], at + 3
        while nxt + 1 < len(words) and words[nxt] == ",":
            states.append(words[nxt + 1])
            nxt += 2
        return p.state in states, nxt
    if what == "status":
        return (p.dnat if words[at + 2] == "dnat" else False), at + 3
    if what == "original":
        # ct original ip daddr X | ip6 daddr X | proto-dst N
        address, port = p.original or (p.dst, p.dport)
        if words[at + 2] in ("ip", "ip6"):
            version = 4 if words[at + 2] == "ip" else 6
            negate = words[at + 4] == "!="
            values, nxt = braces(words, at + 5 if negate else at + 4)
            held = ipaddress.ip_address(address).version == version and any(net_in(address, v) for v in values)
            return held != negate, nxt
        if words[at + 2] == "proto-dst":
            values, nxt = braces(words, at + 3)
            return port in {int(v) for v in values}, nxt
    raise NotImplementedError(f"ct {words[at + 1:at + 4]}")


def m_ip(self, words, at, p):
    family = 4 if words[at] == "ip" else 6
    what = words[at + 1]
    if what in ("daddr", "saddr"):
        negate = words[at + 2] == "!="
        values, nxt = braces(words, at + 3 if negate else at + 2)
        if what == "saddr":  # (only the loopback-sourced Tor rules: the agent's own packets leave from its address)
            return False, nxt
        held = p.version == family and any(net_in(p.dst, v) for v in values)
        return held != negate, nxt
    if what == "hoplimit":
        return p.version == family == 6 and p.hoplimit == int(words[at + 2]), at + 3
    raise NotImplementedError(f"{words[at]} {what}")


def m_icmpv6(self, words, at, p):
    values, nxt = braces(words, at + 2)
    return p.proto == "icmpv6" and p.icmpv6_type in values, nxt


def m_port(self, words, at, p):
    proto, what = words[at], words[at + 1]
    if what == "flags":  # tcp flags & rst == rst, tcp flags & (fin | syn | rst | ack) == rst, tcp flags set rst | ack
        return m_tcp_flags(p, words, at)
    negate = words[at + 2] == "!="
    values, nxt = braces(words, at + 3 if negate else at + 2)
    port = p.dport if what == "dport" else p.sport
    return p.proto == proto and any(in_port_range(port, v) for v in values) != negate, nxt


def in_port_range(port, value):
    """PORT is VALUE (a port) or within it (a range FIRST-LAST, as nft writes one: the UDP relay's loopback ports)."""
    first, _, last = str(value).partition("-")
    return int(first) <= port <= int(last or first)


def m_socket(self, words, at, p):
    """`socket wildcard 0|1`: the packet's own socket is bound to no address (a raw socket's; a TCP socket that
    connected never is) - runtime.RAW_DIRECT."""
    if words[at + 1] != "wildcard" or words[at + 2] not in ("0", "1"):
        raise NotImplementedError(f"socket {' '.join(words[at + 1:at + 3])}")
    return p.raw == (words[at + 2] == "1"), at + 3


MATCHES = {"meta": m_meta, "oifname": m_ifname, "iifname": m_ifname, "ct": m_ct, "ip": m_ip, "ip6": m_ip,
           "icmpv6": m_icmpv6, "tcp": m_port, "udp": m_port, "socket": m_socket}


def elements(text, name):
    """The elements, in order, that the `add element` commands of TEXT put into the set NAME (a concatenation as its text
    "ADDRESS . 6 . PORT"): the allow-lists are in sets, not in the rules."""
    found = []
    for line in text.splitlines():
        match = re.match(rf"add element inet \w+ {name} \{{ (.*) \}}$", line.strip())
        if match:
            found += [part.strip() for part in match[1].split(",")]
    return found


# --- how big a call's netlink batch is -----------------------------------------------------------------------------------
#
# nft sends one call's commands as ONE netlink batch; a rootless container's socket cannot send one above
# net.core.wmem_max (about 208 KiB on a stock kernel: "Message too long"). The size, estimated from the text without a
# kernel, generously (the encoding of nftables' netlink messages: every attribute a 4-byte header and its value padded
# to 4 bytes): a rule is a message header (~60 bytes) and one expression per match, load, comparison, lookup and verdict
# (36-76 bytes each) - about ten times its text; an element of a named set (`add element`) at most NETLINK_PER_ELEMENT
# (an interval is two elements, an IPv6 key 16 bytes); an element of an anonymous set in a rule (`{ 22, 80 }`) is an
# element of its own set message, 48 bytes at most.
NETLINK_PER_RULE = 64
NETLINK_PER_CHARACTER = 10
NETLINK_PER_ELEMENT = 160
NETLINK_PER_ANONYMOUS_ELEMENT = 48


def netlink_estimate(text):
    """The bytes of netlink the nft call TEXT sends at most (estimated, see above)."""
    total = 0
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line == "}":
            continue
        if re.match(r"(?:add|delete) element ", line):
            total += NETLINK_PER_RULE + NETLINK_PER_ELEMENT * (line.count(",") + 1)
            continue
        anonymous = 0
        for found in re.findall(r"\{([^{}]*)\}", line):
            if ";" not in found:  # (a set's or chain's own block is no set of values)
                anonymous += found.count(",") + 1
                line = line.replace("{" + found + "}", "{}", 1)
        total += NETLINK_PER_RULE + NETLINK_PER_CHARACTER * len(line) + NETLINK_PER_ANONYMOUS_ELEMENT * anonymous
    return total
