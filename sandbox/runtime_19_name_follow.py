# Part 16 of 16 of sandbox/runtime.py: not a module. runtime.py runs it in its own namespace (run_part),
# after the part before it, so that the names are the ones of runtime.py.
# --- the name follows its addresses (address_by_name "follow", docs/design/name-follows-addresses.md) ---------------
#
# The user (2026-12-19): "wenn ein HOSTNAME / DNS name freigegeben worden ist [soll] die naechste/andere IP auf die er
# zeigt automatisch erlaubt [werden] ... weil viele hosts mehrere ips haben und wir uns sonst die finger wund
# freigeben". A name the human allowed opens every address it points to, now and later, for what it was allowed for
# (its ports): the start's pins, each answer of this host's resolver for it (asked through the launcher: HostLookups,
# never the sandbox's own DNS), each answer the sandbox's DNS stub forwarded for it. Where it may point:
#
#   public addresses            every followed name
#   private, ULA, CGNAT         only a name the HUMAN gave by name (--allow-host NAME, --allow-tcp NAME:PORT, the
#                               project file, a preset, `net allow`): a lab's hosts. Never a name below a wildcard, an
#                               answered lookup, a host set's, the provider's (DNS rebinding)
#   never                       loopback, link-local (the clouds' metadata services among them), multicast, reserved,
#                               NAT64, an IPv4-mapped address, the sandbox's own addresses, networks and gateways, what
#                               the kill switch cuts, what the administrator's allow_within leaves out
#
# What it opens is held apart (RuntimeNetwork.followed, per name): a revoke of the name closes it, a stricter mode
# takes it back, `net show` lists it ("NAME -> addresses, followed"), each opening is in dns.jsonl ("followed").
FOLLOW_TARGETS = 2048        # address and port pairs opened by following the names you gave in one run, at most
FOLLOW_TARGETS_OTHER = 512   # ... by following any other name (below a wildcard, a host set's): a share of its own,
#                              so that names the agent can multiply never use up yours (review L2)
FOLLOW_PER_NAME = 64         # addresses one name is followed to at most
FOLLOW_KEEP = 1800.0         # seconds an address stays followed after its name last pointed there (stub, this host)
FOLLOW_REFRESH = 60.0        # a name the stub answers is looked up on this host at most once in this time
FOLLOW_CLAIM_NAMES = 32      # names a connection to an address nobody allowed is checked against at most
FOLLOW_CLAIM_WAIT = 2.0      # seconds this host's answers for them are waited for before the question is asked
FOLLOW_LOOKUPS = 8           # this host's lookups of following at once
FOLLOW_WATCH = 1.0           # how often a name taken back (/etc/hosts, the mode) is looked for
FOLLOW_PROOFS = ("pinned", "stub", "resolver")  # how an address became the name's: start pin, stub answer, host lookup
FOLLOWED_REASON = "an address of a name you allowed (the name follows its addresses)"
# The clouds' metadata services (instance credentials), as mcp_http.METADATA and vpn_runtime.EGRESS_METADATA refuse
# them: never followed, whatever a name the human gave says.
FOLLOW_METADATA = tuple(ipaddress.ip_address(address) for address in (
    "169.254.169.254", "169.254.170.2", "169.254.170.23", "100.100.100.200", "fd00:ec2::254", "fd00:ec2::23"))
CGNAT = ipaddress.ip_network("100.64.0.0/10")
# What a name the human gave may point to besides public addresses: exactly these (review L3: Python's is_private
# also holds 0/8, the documentation and benchmark ranges, and differs between its versions).
FOLLOW_PRIVATE = tuple(ipaddress.ip_network(net) for net in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "fc00::/7"))
# Never by name, whatever is_global says: a tunnel that carries any IPv4 address (6to4, Teredo: 2002:a9fe:a9fe:: is
# the metadata service, 2002:7f00:1:: the loopback), the deprecated site-local range, "this network" and the
# documentation ranges.
FOLLOW_NEVER = (("6to4 (it carries an IPv4 address)", ("2002::/16",)),
                ("Teredo (it carries an IPv4 address)", ("2001::/32",)),
                ("site-local (deprecated)", ("fec0::/10",)),
                ('"this network" (0.0.0.0/8)', ("0.0.0.0/8",)),
                ("a documentation range", ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "2001:db8::/32",
                                           "3fff::/20")))
FOLLOW_NEVER = tuple((what, tuple(ipaddress.ip_network(net) for net in nets)) for what, nets in FOLLOW_NEVER)


def follow_refusal(ip, explicit, own=(), open_=False):
    """Why a followed name may not open the address IP (an ipaddress object), or None. EXPLICIT: the human gave the
    name by name (it may point into a private network: FOLLOW_PRIVATE); OWN: the sandbox's own networks and
    addresses. Public: is_global and none of FOLLOW_NEVER. OPEN_ (the security mode open, the human's "everything
    allowed"): any name may point into private and link-local networks and to the clouds' metadata services (the start
    said what those hand out); loopback, multicast, reserved, the tunnels that carry another address and the sandbox's
    own networks stay out - they are no destination of a name."""
    if ip.version == 6 and ip.ipv4_mapped is not None:
        return "an IPv4-mapped address: never by name"
    if ip in FOLLOW_METADATA and not open_:
        return "a cloud's metadata service: never by name (the security mode open allows it)"
    if ip.version == 6 and any(ip in net for net in NAT64):
        return "a NAT64 translation (of any IPv4 address): never by name"
    if ip.is_link_local and open_ and not ip.is_multicast:
        return None if not any(ip.version == net.version and ip in net for net in own) else \
            "the sandbox's own network, address or gateway: never by name"
    if ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
        return "a loopback, link-local, multicast or reserved address: never by name" + \
            (" (the security mode open allows link-local)" if ip.is_link_local else "")
    for what, nets in FOLLOW_NEVER:
        if any(ip.version == net.version and ip in net for net in nets):
            return f"{what}: never by name"
    for net in own:
        with contextlib.suppress(TypeError, ValueError):
            if ip.version == net.version and ip in net:
                return "the sandbox's own network, address or gateway: never by name"
    private = any(ip.version == net.version and ip in net for net in FOLLOW_PRIVATE)
    if private and open_:
        return None
    if private or not public_address(ip):
        if not explicit:
            return ("not a public address: only a name you gave yourself follows into a private network (DNS "
                    "rebinding; the security mode open lets any name)")
        if not private:
            return "neither public nor private: never by name"
    return None


def own_routes(proc=Path("/proc")):
    """The sandbox's own addresses and gateways as networks (/32, /128), read from PROC: its interfaces' IPv6
    addresses (net/if_inet6), the gateways of its IPv4 and IPv6 routes (net/route, net/ipv6_route) and its IPv4
    addresses (net/fib_trie, LOCAL entries). [] where nothing can be read (a test's host, macOS's VM reads its own)."""
    found = set()
    with contextlib.suppress(OSError, ValueError):
        for line in (proc / "net/if_inet6").read_text().splitlines():
            fields = line.split()
            if fields:
                found.add(ipaddress.IPv6Address(int(fields[0], 16)))
    with contextlib.suppress(OSError, ValueError):
        for line in (proc / "net/route").read_text().splitlines()[1:]:
            fields = line.split()
            if len(fields) > 2 and int(fields[2], 16):
                found.add(ipaddress.ip_address(struct.pack("<I", int(fields[2], 16))))
    with contextlib.suppress(OSError, ValueError):
        for line in (proc / "net/ipv6_route").read_text().splitlines():
            fields = line.split()
            if len(fields) > 4 and int(fields[4], 16):
                found.add(ipaddress.IPv6Address(int(fields[4], 16)))
    with contextlib.suppress(OSError, ValueError):
        last = None
        for line in (proc / "net/fib_trie").read_text().splitlines():
            stripped = line.strip()
            if stripped.startswith("|--"):
                last = stripped[3:].strip()
            elif stripped == "/32 host LOCAL" and last:
                found.add(ipaddress.ip_address(last))
    return sorted((ipaddress.ip_network(ip) for ip in found if not ip.is_loopback),
                  key=lambda net: (net.version, net))


class NameFollow:
    """The run's names that follow their addresses (see FOLLOW_TARGETS above): which names, for which ports, what each
    points to now and how that is known. NETWORK: the RuntimeNetwork (allow_followed, drop_followed, allows,
    cut_refusal, check_within). EXPLICIT: the names the human gave by name. TCP: {name: ports} beyond HTTPS
    (--allow-tcp NAME:PORT); UDP likewise (the UDP relay's: --allow-udp NAME:PORT, read with addresses()). A name
    pinned in /etc/hosts whose pinned addresses are open on 443 follows on 443 (a host set's, the provider's, an
    answered lookup's, one below a wildcard: public addresses only). OWN: the sandbox's own networks (config.json's,
    and own_routes). LOOKUP: name -> [addresses] or None (HostLookups: this host's resolver; None where nobody answers,
    --ask off). MODE: the run's security mode (paranoid follows nothing: a DNS answer is weaker than a certificate).
    SETTING: address_by_name (only "follow" follows). BROKER: the run's ApprovalBroker - your "deny" of an address
    and port for the run (or "block always") holds over following (denies)."""

    def __init__(self, network, explicit=(), tcp=None, udp=None, own=(), lookup=None, mode=None, setting="follow",
                 hosts_file=Path("/etc/hosts"), clock=time.monotonic, refresh=FOLLOW_REFRESH, broker=None,
                 hosts=None, open_=False):
        self.network, self.lookup, self.mode, self.setting, self.broker = network, lookup, mode, setting, broker
        self.open = bool(open_)  # (the security mode open: follow_refusal's OPEN_)
        self.explicit = {str(name).lower().rstrip(".") for name in explicit}
        # The names you gave as --allow-host NAME (HOSTS; else every explicit name without a port), and those whose
        # HTTPS you revoked during the run: they follow on 443 no more, whatever /etc/hosts and the start's sets say
        # (review L4: a start's --allow-host NAME stays pinned and open there).
        self.hosts_given = {str(name).lower().rstrip(".") for name in hosts} if hosts is not None else None
        self.revoked = set()
        self.tcp = {str(name).lower().rstrip("."): set(ports) for name, ports in (tcp or {}).items()}
        self.udp = {str(name).lower().rstrip("."): set(ports) for name, ports in (udp or {}).items()}
        if self.hosts_given is None:
            self.hosts_given = self.explicit - set(self.tcp)
        self.own = [ipaddress.ip_network(str(net), strict=False) for net in own]
        self.pins, self.clock, self.refresh_every = HostsPins(hosts_file), clock, refresh
        self.lock = threading.RLock()
        self.learned = {}     # {name: {address: proof}}: what it points to beyond its pins
        self.seen = {}        # {name: {address: when}}: when an answer last gave the name that address (expire)
        self.refreshed = {}   # {name: when this host was last asked about it}
        self.inflight = {}    # {name: Event}: a lookup of this host's under way
        self.slots = threading.BoundedSemaphore(FOLLOW_LOOKUPS)
        self.listeners = []   # callables (name, added, removed): the UDP relay follows the same addresses
        if network is not None:
            network.follow = self

    @classmethod
    def from_config(cls, cfg, network, lookup=None, mode=None, proc=Path("/proc"), broker=None):
        """The run's NameFollow from config.json ("address_by_name", "follow": {"explicit", "hosts", "tcp", "udp",
        "own"});
        BROKER: the run's ApprovalBroker (its denials hold over following)."""
        given = cfg.get("follow") if isinstance(cfg.get("follow"), dict) else {}
        own = [*(given.get("own") or []), *own_routes(proc)]
        hosts = given.get("hosts") if isinstance(given.get("hosts"), list) else None
        return cls(network, explicit=given.get("explicit") or (), tcp=follow_ports(given.get("tcp")), hosts=hosts,
                   udp=follow_ports(given.get("udp")), own=own, lookup=lookup, mode=mode,
                   setting=cfg.get("address_by_name", "follow"), broker=broker, open_=given.get("open") is True)

    def active(self):
        """Whether names follow now: the setting follow, a mode other than paranoid, a mode that never narrowed the
        run (what a stricter `sandbox-ai mode` leaves is the start's pins alone)."""
        mode = (self.mode or {}).get("name") if isinstance(self.mode, dict) else None
        return self.setting == "follow" and mode != "paranoid" and \
            getattr(self.network, "mode_base", None) is None

    def pinned(self):
        with self.lock:
            return {name: list(addresses) for name, addresses in self.pins().items()}

    def https_released(self, name, pinned=None):
        """NAME is pinned and one of its pinned addresses is open on 443 (its --allow-host, a host set's)."""
        addresses = (pinned if pinned is not None else self.pinned()).get(name) or []
        allows = getattr(self.network, "allows", None)
        return bool(addresses) and callable(allows) and any(allows(address, 443) for address in addresses)

    def ports(self, name, pinned=None):
        """The TCP ports NAME follows on: its --allow-tcp NAME:PORT ports, and 443 while it is released for HTTPS
        (and you did not revoke it: revoked)."""
        with self.lock:
            found = set(self.tcp.get(name, ()))
            revoked = name in self.revoked
        if not revoked and self.https_released(name, pinned):
            found.add(443)
        return found

    def names(self, port=None):
        """The names that follow (on PORT): configured ones and those released for HTTPS."""
        pinned = self.pinned()
        with self.lock:
            candidates = set(self.tcp) | set(self.learned) | set(pinned)
        found = []
        for name in sorted(candidates):
            ports = self.ports(name, pinned)
            if ports and (port is None or port in ports):
                found.append(name)
        return found

    def refusal(self, name, address):
        """Why NAME may not open ADDRESS, or None (follow_refusal; the kill switch on each of its ports)."""
        try:
            ip = ipaddress.ip_address(str(address))
        except ValueError:
            return "no address"
        return follow_refusal(ip, name in self.explicit, self.own, self.open)

    def denies(self, address, port):
        """Whether the human denied ADDRESS:PORT for the run: the SYN gate's refusals (RuntimeNetwork.refused, which
        cover a scan's ports too), the broker's "deny" for the run and its "block always" (review M1: following opened
        what you had denied, from the stub's answer, the refresh and a claim of another address)."""
        if (address, port) in getattr(self.network, "refused", ()):
            return True
        if self.broker is None:
            return False
        details = {"destination": f"[{address}]:{port}" if ":" in address else f"{address}:{port}",
                   "address": address, "port": port, "protocol": "tcp"}
        try:
            return bool(self.broker.denied_for_run("connect", details) or self.broker.blocked("connect", details))
        except Exception:  # noqa: BLE001 - a broker that cannot say denies nothing it did not record
            return False

    def drop_denied(self):
        """Close what names followed to that the human denied since (FOLLOW_WATCH: watch); an address of a name whose
        every port is denied is no longer the name's. The pairs closed."""
        lock = getattr(self.network, "lock", None)
        with lock if lock is not None else contextlib.nullcontext():
            targets = list(getattr(self.network, "followed", None) or ())
        denied = {target for target in targets if self.denies(*target)}
        closed = self.network.drop_followed(None, only=denied.__contains__) if denied else []
        with self.lock:
            learned = {name: list(found) for name, found in self.learned.items()}
        for name, found in learned.items():
            ports = self.ports(name)
            if not ports or self.udp.get(name):
                continue
            gone = [address for address in found if all(self.denies(address, port) for port in ports)]
            if gone:
                with self.lock:
                    for address in gone:
                        self.learned.get(name, {}).pop(address, None)
                    if not self.learned.get(name, True):
                        self.learned.pop(name, None)
                for listener in list(self.listeners):
                    with contextlib.suppress(Exception):
                        listener(name, [], gone)
        return closed

    def addresses(self, name):
        """Every address NAME points to now as far as the run knows: its pins and what it followed to (the UDP relay's
        pairs: each with NAME's --allow-udp ports)."""
        with self.lock:
            return sorted({*self.pins().get(name, ()), *self.learned.get(name, {})})

    def learn(self, name, addresses, proof):
        """ADDRESSES are NAME's (PROOF: FOLLOW_PROOFS): those not known yet and allowed for it open on NAME's ports
        (RuntimeNetwork.allow_followed) before anything hands them on. The [(address, port)] opened."""
        name = str(name or "").lower().rstrip(".")
        if not name or not self.active() or proof not in FOLLOW_PROOFS:
            return []
        pinned = self.pinned()
        ports = self.ports(name, pinned)
        if not ports and not self.udp.get(name):
            return []
        mine = set(pinned.get(name) or ())
        admitted, refused = [], []
        with self.lock:
            known = self.learned.get(name, {})
            for value in addresses:
                with contextlib.suppress(ValueError, TypeError):
                    address = str(ipaddress.ip_address(str(value)))
                    if address in known:  # (it still points there: kept on - expire)
                        self.seen.setdefault(name, {})[address] = self.clock()
                    if address in mine or address in known or address in admitted:
                        continue
                    if len(known) + len(admitted) >= FOLLOW_PER_NAME:
                        refused.append((address, f"{name} follows {FOLLOW_PER_NAME} addresses at most"))
                        continue
                    why = self.refusal(name, address)
                    (refused.append((address, why)) if why else admitted.append(address))
        pairs, denied = [], []
        for address in admitted:
            for port in sorted(ports):
                cut = getattr(self.network, "cut_refusal", lambda *_: None)("connect", {"address": address,
                                                                                        "port": port})
                if isinstance(cut, str) and cut:
                    continue
                if self.denies(address, port):  # (your "deny" for the run holds over following)
                    denied.append((address, port))
                    continue
                pairs.append((address, port))
        refused += [(f"{address}:{port}" if ":" not in address else f"[{address}]:{port}",
                     "you denied it for this run") for address, port in denied]
        opened = []
        if pairs:
            try:
                opened = self.network.allow_followed(name, pairs, yours=set(self.explicit))
            except (ValueError, OSError, subprocess.CalledProcessError) as exc:
                refused += [(address, printable_text(str(exc), 200)) for address in admitted]
                admitted = []
        # (an address is the name's once one of its pairs is open: opened now, or open already for another name)
        kept = [address for address in admitted if not ports or
                any(a == address and self.network.allows(a, p) for a, p in pairs)]
        share = "names you gave" if name in self.explicit else "other names"
        refused += [(address, f"the run follows names to {FOLLOW_TARGETS} addresses and ports for names you gave, "
                              f"{FOLLOW_TARGETS_OTHER} for other names: {share} used theirs up")
                    for address in admitted if address not in kept and any(a == address for a, _ in pairs)]
        if kept:
            with self.lock:
                self.learned.setdefault(name, {}).update({address: proof for address in kept})
                self.seen.setdefault(name, {}).update({address: self.clock() for address in kept})
            for listener in list(self.listeners):
                with contextlib.suppress(Exception):
                    listener(name, list(kept), [])
        if kept or refused:
            log_event("dns.jsonl", {"host": name, "followed": kept, "proof": proof, "ports": sorted(ports),
                                    **({"follow_refused": [{"address": a, "why": w} for a, w in refused[:8]]}
                                       if refused else {})})
        return opened

    def expire(self, keep=None):
        """Close what names followed to and no answer gave them for KEEP seconds (FOLLOW_KEEP; a pin never expires): a
        CDN's rotation leaves no address open for good, nor uses up the run's share (review L2). {name: [addresses]}
        closed."""
        keep = FOLLOW_KEEP if keep is None else keep
        now, found = self.clock(), {}
        with self.lock:
            for name, addresses in self.learned.items():
                seen = self.seen.get(name, {})
                old = [address for address in addresses if now - seen.get(address, now) >= keep]
                if old:
                    found[name] = old
            for name, old in found.items():
                for address in old:
                    self.learned[name].pop(address, None)
                    self.seen.get(name, {}).pop(address, None)
                if not self.learned[name]:
                    self.learned.pop(name, None)
                    self.seen.pop(name, None)
        for name, old in found.items():
            gone = set(old)
            with contextlib.suppress(ValueError, OSError, subprocess.CalledProcessError):
                self.network.drop_followed(name, only=lambda target: target[0] in gone)
            for listener in list(self.listeners):
                with contextlib.suppress(Exception):
                    listener(name, [], list(old))
        return found

    def answer(self, name, pinned):
        """What the DNS stub answers for the pinned NAME: PINNED and what NAME followed to (all of it open already);
        this host is asked about NAME again in the background when FOLLOW_REFRESH passed (refresh)."""
        if not self.active():
            return list(pinned)
        self.schedule(name)  # (only when due, and only a name that follows)
        with self.lock:
            learned = list(self.learned.get(name, {}))
        return list(dict.fromkeys([*pinned, *learned]))

    def looked_up(self, name, wait=BY_NAME_RESOLVE_WAIT):
        """This host's resolver's addresses for NAME (LOOKUP, FOLLOW_LOOKUPS at once, a slot waited for WAIT seconds at
        most), or None."""
        if self.lookup is None or not self.slots.acquire(timeout=wait):
            return None
        try:
            return self.lookup(name)
        except Exception:  # noqa: BLE001 - a lookup that fails is no answer
            return None
        finally:
            self.slots.release()

    def due(self, name):
        with self.lock:
            return self.lookup is not None and self.clock() - self.refreshed.get(name, -self.refresh_every) >= \
                self.refresh_every

    def schedule(self, name):
        """Ask this host about NAME in the background (refresh), at most once per FOLLOW_REFRESH; False if not now."""
        if not self.due(name) or not self.ports(name):
            return False
        with self.lock:
            self.refreshed[name] = self.clock()
        try:
            threading.Thread(target=self.refresh, args=(name,), name="follow-refresh", daemon=True).start()
        except RuntimeError:  # (no thread to be had: the next answer tries again)
            with self.lock:
                self.refreshed.pop(name, None)
            return False
        return True

    def refresh(self, name):
        """This host's resolver's answer for NAME, its new addresses followed; the answer (None: not asked)."""
        if self.lookup is None:
            return None
        with self.lock:
            event = self.inflight.get(name)
            mine = event is None
            if mine:
                event = self.inflight[name] = threading.Event()
        if not mine:
            event.wait(FOLLOW_CLAIM_WAIT + BY_NAME_RESOLVE_WAIT)
            return None
        try:
            found = self.looked_up(name)
            with self.lock:
                self.refreshed[name] = self.clock()
            if found:
                self.learn(name, found, "resolver")
            return found
        except Exception:  # noqa: BLE001 - a lookup that fails is no answer
            return None
        finally:
            with self.lock:
                self.inflight.pop(name, None)
            event.set()

    def candidates(self, address, port, hints=()):
        """The names (at most FOLLOW_CLAIM_NAMES) a connection to ADDRESS:PORT may be for: those that follow on PORT,
        the ones named by HINTS (the stub's recent answers for ADDRESS) first, then those with an address next to it
        (the same /24, /48), the names the human gave, the rest."""
        pinned = self.pinned()
        with self.lock:
            learned = {name: set(found) for name, found in self.learned.items()}
        hinted = {str(name).lower().rstrip(".") for name in hints}
        names = [name for name in self.names(port)]

        def rank(name):
            near = NameRelease.near(address, {*pinned.get(name, ()), *learned.get(name, ())})
            return (name not in hinted, not near, name not in self.explicit, name)
        return sorted(names, key=rank)[:FOLLOW_CLAIM_NAMES]

    def claim(self, details, wait=FOLLOW_CLAIM_WAIT, hints=()):
        """The name a connection question (DETAILS: "address", "port", "ports", "host") is for when ADDRESS is one of a
        followed name's (on that port) - what it followed to, or this host's resolver's answer now (asked for the
        candidates at once, WAIT seconds at most) - else None. Its address is open on the name's ports then. A
        connection that names its server ("host") is that name's or none: another name is no claim."""
        if not self.active():
            return None
        try:
            address, port = str(ipaddress.ip_address(str(details.get("address")))), int(details.get("port"))
        except (ValueError, TypeError):
            return None
        if details.get("host"):
            # The connection names its server (TLS, a Host header): only that name may claim it. An address of
            # another followed name serves the agent's name too (one address, many sites): any name passed there
            # without a question (approvals reviews 2026-12-20, F3).
            host = question_name(details["host"]) if isinstance(details["host"], str) else None
            names = [host] if host and host in self.names(port) else []
        else:
            hint = details.get("dns_hint") if isinstance(details.get("dns_hint"), dict) else {}
            names = self.candidates(address, port, [h for h in [*hints, *(hint.get("names") or [])]
                                                    if isinstance(h, str)])
        if not names:
            return None
        with self.lock:
            known = next((name for name in names if address in self.learned.get(name, {})), None)
        if known is not None:
            return known if self.network.allows(address, port) else None
        if self.lookup is None:
            return None
        found, done = [], threading.Event()

        def look(name):
            answer = self.refresh(name) if self.due(name) else None
            if answer is None:  # (asked lately: HostLookups answers from what it keeps a minute)
                answer = self.looked_up(name, wait)
                if answer:
                    self.learn(name, answer, "resolver")
            if answer and address in answer and self.network.allows(address, port):
                found.append(name)
                done.set()
        threads = []
        for name in names:
            with contextlib.suppress(RuntimeError):
                thread = threading.Thread(target=look, args=(name,), name="follow-claim", daemon=True)
                thread.start()
                threads.append(thread)
        deadline = self.clock() + wait
        while not done.is_set() and any(thread.is_alive() for thread in threads) and self.clock() < deadline:
            done.wait(0.02)
        return found[0] if found else None

    def change(self, op, request):
        """`sandbox-ai net allow|revoke` (OP) of names that follow: REQUEST's "follow_names" (the names the human gave,
        HTTPS) and "follow_tcp" ({name: ports}). An allow adds them (their addresses opened on the new ports too); a
        revoke takes the ports back - a name's HTTPS alone for its --allow-host (review L5), each port given for its
        --allow-tcp -, a name with neither left is no name you gave, and one with no port left stops following (what it
        opened is closed)."""
        names = follow_names(request.get("follow_names"))
        tcp = follow_ports(request.get("follow_tcp"))
        if op == "allow":
            with self.lock:
                self.explicit |= set(names) | set(tcp)
                self.hosts_given |= set(names)
                self.revoked -= set(names)
                for name, ports in tcp.items():
                    self.tcp.setdefault(name, set()).update(ports)
                again = {name: list(self.learned.get(name, {})) for name in tcp if self.learned.get(name)}
            for name, found in again.items():  # (on the ports just added)
                with self.lock:
                    for address in found:
                        self.learned[name].pop(address, None)
                self.learn(name, found, "resolver")
            return
        with self.lock:
            for name, ports in tcp.items():
                left = self.tcp.get(name, set()) - set(ports)
                if left:
                    self.tcp[name] = left
                else:
                    self.tcp.pop(name, None)
            self.hosts_given -= set(names)
            self.revoked |= set(names)
            for name in {*names, *tcp}:
                if name not in self.tcp and name not in self.hosts_given:
                    self.explicit.discard(name)
        for name in {*names, *tcp}:
            self.forget(name)
        self.prune()

    def forget(self, name, gone=False):
        """Close what NAME followed to on the ports it no longer follows on (all of them when GONE: revoked)."""
        ports = set() if gone else self.ports(name)
        with self.lock:
            learned = list(self.learned.get(name, {}))
            if not ports:
                self.learned.pop(name, None)
                self.seen.pop(name, None)
        dropped = self.network.drop_followed(name, keep_ports=ports)
        if learned and not ports:
            for listener in list(self.listeners):
                with contextlib.suppress(Exception):
                    listener(name, [], learned)
        return dropped

    def prune(self):
        """What followed for a name that no longer follows (taken out of /etc/hosts, its port revoked) is closed;
        everything when following stopped (a stricter mode, paranoid). The names closed."""
        if not self.active():
            with self.lock:
                names = list(self.learned)
                self.learned, self.seen = {}, {}
            if names or getattr(self.network, "followed", None):
                self.network.drop_followed(None)
            return names
        pinned = self.pinned()
        with self.lock:
            names = list(self.learned)
        gone = []
        for name in names:
            if not self.ports(name, pinned) and not self.udp.get(name):
                self.forget(name)
                gone.append(name)
        return gone

    def watch(self, stop, every=FOLLOW_WATCH):
        """Until STOP: prune whenever /etc/hosts or the mode changed (net revoke, an answered lookup, sandbox-ai mode);
        close what the human denied since (drop_denied) and what no answer gave a name for FOLLOW_KEEP (expire)."""
        seen = None
        while not stop.is_set():
            with contextlib.suppress(Exception):
                now = (self.pinned(), self.active(), getattr(self.network, "mode_serial", 0))
                if now != seen:
                    self.prune()
                    seen = now
            with contextlib.suppress(Exception):
                self.drop_denied()
            with contextlib.suppress(Exception):
                self.expire()
            stop.wait(every)

    def shown(self):
        """[{"name", "ports", "explicit", "pinned", "followed": [{"address", "proof"}]}] of every name that follows
        to an address beyond its pins or was given with ports (net show: "NAME -> addresses, followed")."""
        pinned = self.pinned()
        with self.lock:
            names = sorted(set(self.learned) | set(self.tcp))
            learned = {name: dict(self.learned.get(name, {})) for name in names}
        return [{"name": name, "ports": sorted(self.ports(name, pinned)), "explicit": name in self.explicit,
                 "pinned": sorted(pinned.get(name) or []),
                 "followed": [{"address": address, "proof": proof} for address, proof in sorted(learned[name].items())]}
                for name in names]


def follow_names(value):
    """The names of a "follow_names" list (lower case, no trailing dot); ValueError for anything but host names."""
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > 256:
        raise ValueError("follow_names: a list of at most 256 host names")
    names = []
    for item in value:
        name = str(item).lower().rstrip(".") if isinstance(item, str) else ""
        if not REMEMBERED_NAME.fullmatch(name) or maybe_address(name):
            raise ValueError(f"follow_names: not a host name: {printable_text(str(item), 100)}")
        names.append(name)
    return names


def follow_ports(value):
    """{name: {ports}} of a "follow_tcp" (or "udp") object {NAME: [PORT, ...]}; ValueError for anything else."""
    if value is None:
        return {}
    if not isinstance(value, dict) or len(value) > 256:
        raise ValueError("follow_tcp: {NAME: [PORT, ...]}, at most 256 names")
    found = {}
    for name, ports in value.items():
        key = follow_names([name])[0]
        if not isinstance(ports, list) or not 1 <= len(ports) <= 64 or \
                not all(isinstance(p, int) and not isinstance(p, bool) and 1 <= p <= 65535 for p in ports):
            raise ValueError(f"follow_tcp: {key}: a list of 1 to 64 ports")
        found.setdefault(key, set()).update(ports)
    return found


# --- claude.ai's connectors (security review 2026-12-21, G-05: the connection proxy's layer) ---------------------------
#
# Claude Code's claude.ai connectors (Gmail, Drive, Calendar, Claude Docs, artifacts) reach their services through
# claude.ai's MCP proxy, past sandbox-ai's MCP gateway. Off by default: Claude Code's managed settings pin
# ENABLE_CLAUDEAI_MCP_SERVERS=false (the launcher's first layer). This one holds even for a program that ignores them:
# while they are off, the proxy (and the DNS stub's question) refuses the MCP proxy's name - by its name only: its
# addresses are api.anthropic.com's. The switch is the managed settings file (the session's, read-only in the
# sandbox): `sandbox-ai kits connectors START on|off` rewrites it, and this side reads it again when it changed.
CLAUDE_CONNECTOR_HOSTS = ("mcp-proxy.anthropic.com",)
CLAUDE_CONNECTORS_ENV = "ENABLE_CLAUDEAI_MCP_SERVERS"
CLAUDE_CONNECTORS_REASON = ("claude.ai connectors are off here (they bypass sandbox-ai's MCP rules): on with "
                            "--claude-connectors, or sandbox-ai kits connectors START on")


def claude_connectors_on(document, default):
    """Whether Claude Code's managed settings DOCUMENT leave the connectors on (no ENABLE_CLAUDEAI_MCP_SERVERS=false
    in its "env"); DEFAULT for a document that is not such settings."""
    env = document.get("env") if isinstance(document, dict) else None
    if not isinstance(env, dict):
        return bool(default)
    return str(env.get(CLAUDE_CONNECTORS_ENV, "")).strip().lower() not in ("false", "0", "no", "off")


def connectors_refusal(host, on):
    """Why a connection or lookup of HOST is refused while the connectors are not ON (CLAUDE_CONNECTORS_REASON), or
    None: another name, or they are on."""
    name = question_name(host)
    return CLAUDE_CONNECTORS_REASON if not on and name in CLAUDE_CONNECTOR_HOSTS else None


class ClaudeConnectors:
    """The connectors' switch as the proxy and the supervisor read it: CONFIG {"on": the start's --claude-connectors,
    "settings": Claude Code's managed settings in the sandbox, when it runs there}. The file, read again when it
    changed, decides; one that cannot be read leaves the start's setting."""

    def __init__(self, config):
        config = config if isinstance(config, dict) else {}
        self.default = config.get("on") is True
        self.settings = Path(config["settings"]) if isinstance(config.get("settings"), str) else None
        self.lock, self.seen, self.on = threading.Lock(), None, self.default

    def enabled(self):
        if self.settings is None:
            return self.default
        with self.lock:
            try:
                stamp = written_anew(self.settings, self.seen)
                if stamp is not None:
                    data = self.settings.read_bytes()[:1 << 20]
                    self.on, self.seen = claude_connectors_on(json.loads(data), self.default), stamp
            except (OSError, ValueError, RecursionError):
                self.on, self.seen = self.default, None
            return self.on

    def refusal(self, host):
        return connectors_refusal(host, self.enabled()) if question_name(host) in CLAUDE_CONNECTOR_HOSTS else None


# --- the DNS stub over TCP (127.0.0.1:53/tcp beside dns_logger's UDP; Pentest Mode review P2-A, the user 2026-12-30) ---
#
# A truncated answer's retry, `dig +tcp`, a zone transfer (AXFR, IXFR): over TCP to the resolver resolv.conf names - the
# stub's address. Each message (two bytes of length, RFC 1035 4.2.2) is judged as the UDP stub judges it: outside the
# mode open it is asked of the UDP stub itself (its pins, wildcards, questions, canaries, blocklists, logs) and its
# answer goes back over TCP. In the mode open (Pentest Mode: OPENED) every query goes on over TCP to the nameservers
# DNS was allowed to (FORWARD), each answer back as it came - several for a transfer -, every name it holds looked at for
# a canary token and on the DNS blocklists (telemetry stays off: refused, said), each forwarded one logged (dns.jsonl).
DNS_TCP_CONNECTIONS = 32   # clients served at once
DNS_TCP_IDLE = 30.0        # seconds a client's or a nameserver's connection may be silent
# {port: attribution}: the TCP front's own UDP sockets that ask the UDP stub now, each with who asked over TCP (its
# client's process). The stub names that process, not the supervisor that holds the socket (review 0.2.92 network r1:
# every lookup over TCP - dig +tcp, a truncated answer's retry - was recorded, asked about and its canary alarm raised
# as the supervisor's own). Only the supervisor binds these ports (127.0.0.1, without SO_REUSEPORT): nobody else's
# datagram comes from one while it is listed.
DNS_TCP_ASKERS = {}
DNS_TCP_ASKERS_LOCK = threading.Lock()


class DnsRelayedWho:
    """WHO (an Attribution) as the UDP stub asks it: a datagram from one of the TCP front's sockets (DNS_TCP_ASKERS) is
    the TCP client's, whose process the front looked up."""

    def __init__(self, who):
        self.who = who

    def lookup(self, protocol, address, port):
        if protocol == "udp" and str(address) == "127.0.0.1":
            with DNS_TCP_ASKERS_LOCK:
                relayed = DNS_TCP_ASKERS.get(int(port))
            if relayed is not None:
                return relayed
        return self.who.lookup(protocol, address, port)

    def __getattr__(self, name):
        return getattr(self.who, name)


DNS_NAME_HOPS = 16  # compression pointers one name of a query may follow (a loop of them ends there)
DNS_QUESTIONS_READ = 4096  # questions of a query the mode open forwards as it came that are read (all: 5+ bytes each)


def dns_wire_name(packet, pos, hops=DNS_NAME_HOPS):
    """(labels, position after the name at POS of the DNS PACKET, whole): its labels as text, compression pointers
    followed (at most HOPS: a loop ends) - as a nameserver reads the name; WHOLE False where the name cannot be read to
    its end (cut, a label of no kind, too many pointers - a loop): LABELS are then those read before its first pointer."""
    labels, end, jumps, before = [], None, 0, None
    while pos < len(packet):
        size = packet[pos]
        if size == 0:
            return labels, (end if end is not None else pos + 1), True
        if size & 0xC0 == 0xC0:
            if pos + 1 >= len(packet) or jumps >= hops:
                break
            end, before = (pos + 2, len(labels)) if end is None else (end, before)
            pos, jumps = ((size & 0x3F) << 8) | packet[pos + 1], jumps + 1
            continue
        if size & 0xC0:
            break
        labels.append(packet[pos + 1:pos + 1 + size].decode("ascii", "replace"))
        pos += 1 + size
    return labels[:before] if before is not None else labels, (end if end is not None else len(packet)), False


# The UDP size a query over TCP asks the nameservers for through the UDP stub: what they answer over UDP unfragmented
# (DNS flag day 2020; forward_dns reads 4096). A larger answer still needs TCP to the nameserver, which the stub has not.
DNS_TCP_EDNS = 1232


def dns_edns_widened(query, size=DNS_TCP_EDNS):
    """(QUERY with an EDNS UDP size of SIZE at least, added): what the TCP front asks the UDP stub, which asks the
    nameservers over UDP with the query's own size - a truncated answer's retry over TCP then got the same truncated
    answer (glibc sends no EDNS at all: 512 bytes). ADDED: QUERY had no OPT record, one was put in (dns_edns_stripped
    takes it out of the answer again). A larger size and the OPT record's flags (DO) are kept; a query the stub does
    not take as it is (dns_query_fault) goes as it came."""
    if dns_query_fault(query):
        return query, False
    end = dns_name_end(query, 12) + 4
    if struct.unpack("!H", query[10:12])[0]:  # (the one OPT record right after the question: dns_query_fault)
        current = struct.unpack("!H", query[end + 3:end + 5])[0]
        return (query, False) if current >= size else \
            (query[:end + 3] + struct.pack("!H", size) + query[end + 5:], False)
    return query[:10] + struct.pack("!H", 1) + query[12:] + b"\0" + struct.pack("!HHIH", 41, size, 0, 0), True


def dns_edns_stripped(answer):
    """ANSWER without the EDNS OPT record of its additional section (for a client that sent none: dns_edns_widened);
    as it is where it holds none or cannot be read."""
    try:
        qdcount, ancount, nscount, arcount = struct.unpack("!HHHH", answer[4:12])
        pos = 12
        for _ in range(qdcount):
            pos = dns_name_end(answer, pos) + 4
        for index in range(ancount + nscount + arcount):
            start, pos = pos, dns_name_end(answer, pos)
            kind, _, _, length = struct.unpack("!HHIH", answer[pos:pos + 10])
            pos += 10 + length
            if pos > len(answer):
                break
            if index >= ancount + nscount and kind == 41:
                return answer[:10] + struct.pack("!H", arcount - 1) + answer[12:start] + answer[pos:]
    except (IndexError, ValueError, struct.error):
        pass
    return answer


def dns_tcp_read(sock):
    """One DNS message of the TCP stream SOCK (without its length), or None at its end."""
    head = b""
    while len(head) < 2:
        chunk = sock.recv(2 - len(head))
        if not chunk:
            return None
        head += chunk
    size, body = struct.unpack("!H", head)[0], b""
    while len(body) < size:
        chunk = sock.recv(size - len(body))
        if not chunk:
            return None
        body += chunk
    return body


def dns_tcp_send(sock, message, lock=None):
    with lock or contextlib.nullcontext():
        sock.sendall(struct.pack("!H", len(message)) + message)


def dns_tcp_front(port=53, stop=None, forward=None, opened=None, canaries=None, blocklists=None, who=None,
                  upstream_port=53, ask_port=None):
    """The DNS stub's TCP side on 127.0.0.1:PORT (see above). ASK_PORT: the UDP stub's port (PORT by default)."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", port))
    listener.listen(16)
    listener.settimeout(0.2)
    slots = threading.BoundedSemaphore(DNS_TCP_CONNECTIONS)

    def refused_names(query, found):
        """Why QUERY is not forwarded in the mode open (a canary token the run keeps, a name on a blocklist), else None.
        Every question is read (DNS_QUESTIONS_READ), compression pointers followed (dns_query_names)."""
        for name in dns_query_names(query, limit=DNS_QUESTIONS_READ):
            if canaries is not None and canaries.lookup(name, found):
                return "a canary token"
            listed = blocklists.find(name) if blocklists else None
            if listed:
                return blocklists.reason(listed)
        return None

    def via_udp(query, found):
        """The UDP stub's answer to QUERY, asked from a socket listed with FOUND (who asked over TCP: DNS_TCP_ASKERS)."""
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.settimeout(DNS_TCP_IDLE)
            client.bind(("127.0.0.1", 0))
            mine = client.getsockname()[1]
            with DNS_TCP_ASKERS_LOCK:
                DNS_TCP_ASKERS[mine] = found
            try:
                # (asked with a UDP size of 1232 at least: the client's own would bring back the truncated answer it
                # retries)
                asked, added = dns_edns_widened(query)
                client.sendto(asked, ("127.0.0.1", ask_port or port))
                while True:
                    answer = client.recv(65535)
                    if answer[:2] == query[:2]:
                        return dns_edns_stripped(answer) if added else answer
            finally:
                with DNS_TCP_ASKERS_LOCK:
                    DNS_TCP_ASKERS.pop(mine, None)

    def serve(client, peer):
        upstream, lock, server = None, threading.Lock(), None
        try:
            client.settimeout(DNS_TCP_IDLE)
            found = who.lookup("tcp", peer[0], peer[1]) if who is not None else {}
            while stop is None or not stop.is_set():
                query = dns_tcp_read(client)
                if query is None or len(query) < 12:
                    return
                servers = forward() if forward is not None and opened is not None and opened() else []
                if not servers:
                    dns_tcp_send(client, via_udp(query, found), lock)
                    continue
                why = refused_names(query, found)
                names = dns_query_names(query)
                if why:
                    log_event("egress-denied.jsonl", {**({"host": names[0]} if names else {}), "reason": why,
                                                      "tcp": True, **found})
                    dns_tcp_send(client, dns_refusal(query, 5), lock)
                    continue
                if upstream is None:
                    for each in servers:
                        with contextlib.suppress(OSError):
                            upstream = socket.create_connection((each, upstream_port), timeout=5)
                            server = each
                            break
                    if upstream is None:
                        dns_tcp_send(client, dns_refusal(query, 2), lock)
                        continue
                    upstream.settimeout(DNS_TCP_IDLE)
                    threading.Thread(target=answers, args=(upstream, client, lock), daemon=True,
                                     name="dns-tcp-answers").start()
                log_event("dns.jsonl", {"host": names[0] if names else None, "forwarded": server, "tcp": True, **found})
                dns_tcp_send(upstream, query)
        except (OSError, ValueError, struct.error, RuntimeError):
            pass
        finally:
            for sock in (client, upstream):
                if sock is not None:
                    with contextlib.suppress(OSError):
                        sock.close()
            slots.release()

    def answers(upstream, client, lock):
        """The nameserver's answers to the client, each message as it came (a transfer: many)."""
        with contextlib.suppress(OSError, ValueError, struct.error):
            while True:
                message = dns_tcp_read(upstream)
                if message is None:
                    break
                dns_tcp_send(client, message, lock)
        with contextlib.suppress(OSError):
            client.shutdown(socket.SHUT_WR)
    try:
        while stop is None or not stop.is_set():
            try:
                client, peer = listener.accept()
            except socket.timeout:
                continue
            if not slots.acquire(blocking=False):
                client.close()
                continue
            try:
                threading.Thread(target=serve, args=(client, peer), daemon=True, name="dns-tcp").start()
            except RuntimeError:
                slots.release()
                client.close()
    finally:
        listener.close()
