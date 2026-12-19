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
FOLLOW_TARGETS = 2048        # address and port pairs opened by following in one run at most (every name)
FOLLOW_PER_NAME = 64         # addresses one name is followed to at most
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


def follow_refusal(ip, explicit, own=()):
    """Why a followed name may not open the address IP (an ipaddress object), or None. EXPLICIT: the human gave the
    name by name (it may point into a private network); OWN: the sandbox's own networks and addresses."""
    if ip.version == 6 and ip.ipv4_mapped is not None:
        return "an IPv4-mapped address: never by name"
    if ip in FOLLOW_METADATA:
        return "a cloud's metadata service: never by name"
    if ip.version == 6 and any(ip in net for net in NAT64):
        return "a NAT64 translation (of any IPv4 address): never by name"
    if ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
        return "a loopback, link-local, multicast or reserved address: never by name"
    for net in own:
        with contextlib.suppress(TypeError, ValueError):
            if ip.version == net.version and ip in net:
                return "the sandbox's own network, address or gateway: never by name"
    if not public_address(ip):
        if not explicit:
            return ("not a public address: only a name you gave yourself follows into a private network (DNS "
                    "rebinding)")
        if not (ip.is_private or ip in CGNAT):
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
    SETTING: address_by_name (only "follow" follows)."""

    def __init__(self, network, explicit=(), tcp=None, udp=None, own=(), lookup=None, mode=None, setting="follow",
                 hosts_file=Path("/etc/hosts"), clock=time.monotonic, refresh=FOLLOW_REFRESH):
        self.network, self.lookup, self.mode, self.setting = network, lookup, mode, setting
        self.explicit = {str(name).lower().rstrip(".") for name in explicit}
        self.tcp = {str(name).lower().rstrip("."): set(ports) for name, ports in (tcp or {}).items()}
        self.udp = {str(name).lower().rstrip("."): set(ports) for name, ports in (udp or {}).items()}
        self.own = [ipaddress.ip_network(str(net), strict=False) for net in own]
        self.pins, self.clock, self.refresh_every = HostsPins(hosts_file), clock, refresh
        self.lock = threading.RLock()
        self.learned = {}     # {name: {address: proof}}: what it points to beyond its pins
        self.refreshed = {}   # {name: when this host was last asked about it}
        self.inflight = {}    # {name: Event}: a lookup of this host's under way
        self.slots = threading.BoundedSemaphore(FOLLOW_LOOKUPS)
        self.listeners = []   # callables (name, added, removed): the UDP relay follows the same addresses
        if network is not None:
            network.follow = self

    @classmethod
    def from_config(cls, cfg, network, lookup=None, mode=None, proc=Path("/proc")):
        """The run's NameFollow from config.json ("address_by_name", "follow": {"explicit", "tcp", "udp", "own"})."""
        given = cfg.get("follow") if isinstance(cfg.get("follow"), dict) else {}
        own = [*(given.get("own") or []), *own_routes(proc)]
        return cls(network, explicit=given.get("explicit") or (), tcp=follow_ports(given.get("tcp")),
                   udp=follow_ports(given.get("udp")), own=own, lookup=lookup, mode=mode,
                   setting=cfg.get("address_by_name", "follow"))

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
        """The TCP ports NAME follows on: its --allow-tcp NAME:PORT ports, and 443 while it is released for HTTPS."""
        with self.lock:
            found = set(self.tcp.get(name, ()))
        if self.https_released(name, pinned):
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
        return follow_refusal(ip, name in self.explicit, self.own)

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
                    if address in mine or address in known or address in admitted:
                        continue
                    if len(known) + len(admitted) >= FOLLOW_PER_NAME:
                        refused.append((address, f"{name} follows {FOLLOW_PER_NAME} addresses at most"))
                        continue
                    why = self.refusal(name, address)
                    (refused.append((address, why)) if why else admitted.append(address))
        pairs = []
        for address in admitted:
            for port in sorted(ports):
                cut = getattr(self.network, "cut_refusal", lambda *_: None)("connect", {"address": address,
                                                                                        "port": port})
                if not (isinstance(cut, str) and cut):
                    pairs.append((address, port))
        opened = []
        if pairs:
            try:
                opened = self.network.allow_followed(name, pairs)
            except (ValueError, OSError, subprocess.CalledProcessError) as exc:
                refused += [(address, printable_text(str(exc), 200)) for address in admitted]
                admitted = []
        # (an address is the name's once one of its pairs is open: opened now, or open already for another name)
        kept = [address for address in admitted if not ports or
                any(a == address and self.network.allows(a, p) for a, p in pairs)]
        if kept:
            with self.lock:
                self.learned.setdefault(name, {}).update({address: proof for address in kept})
            for listener in list(self.listeners):
                with contextlib.suppress(Exception):
                    listener(name, list(kept), [])
        if kept or refused:
            log_event("dns.jsonl", {"host": name, "followed": kept, "proof": proof, "ports": sorted(ports),
                                    **({"follow_refused": [{"address": a, "why": w} for a, w in refused[:8]]}
                                       if refused else {})})
        return opened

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
        """The name a connection question (DETAILS: "address", "port", "ports") is for when ADDRESS is one of a
        followed name's (on that port) - what it followed to, or this host's resolver's answer now (asked for the
        candidates at once, WAIT seconds at most) - else None. Its address is open on the name's ports then."""
        if not self.active():
            return None
        try:
            address, port = str(ipaddress.ip_address(str(details.get("address")))), int(details.get("port"))
        except (ValueError, TypeError):
            return None
        hint = details.get("dns_hint") if isinstance(details.get("dns_hint"), dict) else {}
        hints = [*hints, *(hint.get("names") or []), *([details["host"]] if isinstance(details.get("host"), str) else [])]
        names = self.candidates(address, port, [h for h in hints if isinstance(h, str)])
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
        revoke takes the ports back, and a name with none left stops following (what it opened is closed)."""
        names = follow_names(request.get("follow_names"))
        tcp = follow_ports(request.get("follow_tcp"))
        if op == "allow":
            with self.lock:
                self.explicit |= set(names) | set(tcp)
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
            for name in names:
                if name not in self.tcp:
                    self.explicit.discard(name)
        for name in {*names, *tcp}:
            self.forget(name, gone=names and name in names)
        self.prune()

    def forget(self, name, gone=False):
        """Close what NAME followed to on the ports it no longer follows on (all of them when GONE: revoked)."""
        ports = set() if gone else self.ports(name)
        with self.lock:
            learned = list(self.learned.get(name, {}))
            if not ports:
                self.learned.pop(name, None)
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
                self.learned = {}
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
        """Until STOP: prune whenever /etc/hosts or the mode changed (net revoke, an answered lookup, sandbox-ai mode)."""
        seen = None
        while not stop.is_set():
            with contextlib.suppress(Exception):
                now = (self.pinned(), self.active(), getattr(self.network, "mode_serial", 0))
                if now != seen:
                    self.prune()
                    seen = now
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
